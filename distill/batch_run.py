#!/usr/bin/env python3
"""抖音喜欢+收藏全量音频分析（可断点续跑）。
- 名单：douyin-archive organized 两个目录里 /share/video/ 的 ItemId，去重，保留来源。
- 每条：fetch_audio.py -> listen_gemini.py（分类提示词+文案上下文）-> analyze_audio.py
- 状态：full/results.jsonl 逐条落盘，已完成的跳过；progress.json 实时计数。
- Gemini 503 重试 3 次（20/60/120 秒）；429 视为额度墙：停派新条，收尾退出，状态记 quota_stop，下次运行自动续。
- 并发 3。
用法: python3 batch_run.py [--limit N]
"""
import json, os, re, subprocess, sys, time, threading
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE = os.path.dirname(os.path.abspath(__file__))
ANALYZER = os.environ.get("ANALYZER_DIR", os.path.normpath(os.path.join(BASE, "..", "analyzer")))
PROMPTS = os.environ.get("PROMPTS_DIR", os.path.normpath(os.path.join(BASE, "..", "prompts")))
FULL = os.path.join(BASE, "full")
os.makedirs(FULL, exist_ok=True)
RESULTS = os.path.join(FULL, "results.jsonl")
PROGRESS = os.path.join(FULL, "progress.json")
VENV_PY = os.environ.get("ANALYZER_PYTHON", "python3")
CATALOGS = [
    ("收藏", os.environ.get("CATALOG_FAVORITES","catalog_favorites.md")),
    ("喜欢", os.environ.get("CATALOG_LIKES","catalog_likes.md")),
]
stop_flag = threading.Event()
lock = threading.RLock()  # 必须可重入：run_one 的 finally 持锁调用 save_progress，后者也取锁，普通 Lock 会自死锁（2026-12-05 实测卡死后改）
counters = {"done": 0, "fetch_ok": 0, "fetch_fail": 0, "gemini_ok": 0, "gemini_fail": 0,
            "quota_stop": False, "audio_tokens": 0}

def build_list():
    items = {}
    for src, path in CATALOGS:
        txt = open(os.path.expanduser(path), encoding="utf-8", errors="ignore").read()
        for m in re.finditer(r"ItemId：(\d+).*?/share/video/", txt):
            items.setdefault(m.group(1), set()).add(src)
        # ItemId 与链接同一行，上面正则已覆盖同行情况；再补一遍按行解析
        for line in txt.splitlines():
            mid = re.search(r"ItemId：(\d+)", line)
            if mid and "/share/video/" in line:
                items.setdefault(mid.group(1), set()).add(src)
    return [{"id": k, "sources": sorted(v)} for k, v in items.items()]

def load_done():
    done = set()
    if os.path.exists(RESULTS):
        for line in open(RESULTS, encoding="utf-8"):
            try:
                done.add(json.loads(line)["id"])
            except Exception:
                pass
    return done

def save_progress(total):
    with lock:
        p = dict(counters, total=total, updated=time.strftime("%Y-%m-%d %H:%M:%S"))
    with open(PROGRESS, "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False, indent=1)

def run_one(item, total):
    if stop_flag.is_set():
        return
    aweme_id = item["id"]
    outdir = os.path.join(FULL, "items", aweme_id)
    rec = {"id": aweme_id, "sources": item["sources"], "fetch_ok": False, "gemini_ok": False}
    t0 = time.time()
    try:
        r = subprocess.run([sys.executable, os.path.join(ANALYZER, "fetch_audio.py"), aweme_id, outdir],
                           capture_output=True, text=True, timeout=600)
        if r.returncode != 0:
            rec["error"] = (r.stderr or r.stdout)[-300:]
            with lock:
                counters["fetch_fail"] += 1
            return rec
        meta = json.loads(open(os.path.join(outdir, "meta.json"), encoding="utf-8").read())
        rec["fetch_ok"] = True
        rec["duration_s"] = meta.get("duration_s")
        with lock:
            counters["fetch_ok"] += 1
        audio = os.path.join(outdir, "audio.mp3")
        ctx = f"{meta.get('desc','')} | 作者: {meta.get('author','')} | 原声: {meta.get('music_title','')}"
        env = dict(os.environ, DY_CONTEXT=ctx)
        # Gemini with 503 retry; 429 = quota wall
        for attempt, wait in enumerate([0, 20, 60, 120]):
            if wait:
                time.sleep(wait)
            g = subprocess.run([sys.executable, os.path.join(ANALYZER, "listen_gemini.py"), audio,
                                os.path.join(PROMPTS, "classify_prompt.txt")],
                               capture_output=True, text=True, timeout=600, env=env)
            if g.returncode == 0:
                rec["gemini_ok"] = True
                rec["gemini_text"] = g.stdout[:4000]
                m = re.search(r"'modality': 'AUDIO', 'tokenCount': (\d+)", g.stderr)
                if m:
                    rec["audio_tokens"] = int(m.group(1))
                    with lock:
                        counters["audio_tokens"] += int(m.group(1))
                break
            rec["gemini_error"] = (g.stdout or g.stderr)[-300:]
            if "429" in (g.stdout + g.stderr):
                with lock:
                    counters["quota_stop"] = True
                stop_flag.set()
                break
            if "503" not in (g.stdout + g.stderr):
                break
        with lock:
            counters["gemini_ok" if rec["gemini_ok"] else "gemini_fail"] += 1
        # local measurement (best effort)
        try:
            a = subprocess.run([VENV_PY, os.path.join(ANALYZER, "analyze_audio.py"), audio],
                               capture_output=True, text=True, timeout=300)
            if a.returncode == 0:
                rec["local"] = json.loads(a.stdout)
        except Exception:
            pass
    except Exception as e:
        rec["error"] = f"{type(e).__name__}: {e}"[:300]
    finally:
        rec["seconds"] = round(time.time() - t0, 1)
        with lock:
            counters["done"] += 1
            with open(RESULTS, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            save_progress(total)
    return rec

def main():
    limit = None
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    items = build_list()
    done = load_done()
    todo = [it for it in items if it["id"] not in done]
    if limit:
        todo = todo[:limit]
    print(f"名单总数 {len(items)}，已完成 {len(done)}，本轮待跑 {len(todo)}", flush=True)
    with ThreadPoolExecutor(max_workers=2) as ex:  # 2026-12-06 li 令降并发防 OOM（原 3 并发被系统杀过）
        futs = [ex.submit(run_one, it, len(items)) for it in todo]
        for _ in as_completed(futs):
            pass
    save_progress(len(items))
    print(json.dumps(counters, ensure_ascii=False), flush=True)
    print("QUOTA_STOP" if counters["quota_stop"] else "BATCH_DONE", flush=True)

if __name__ == "__main__":
    main()
