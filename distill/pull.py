#!/usr/bin/env python3
import json, subprocess, time, sys, os

CLI = os.path.expanduser("~/.local/bin/douyin-open-cli")
OUT = os.environ.get("DOUYIN_ARCHIVE_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"))
os.makedirs(OUT, exist_ok=True)

def fetch(kind, max_time=None):
    cmd = [CLI, "user", kind, "--count", "30"]
    if max_time is not None:
        cmd += ["--max-time", str(max_time)]
    for attempt in range(3):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            d = json.loads(r.stdout)
            if d.get("ok") and d.get("data", {}).get("err_no") == 0:
                return d, None
            err = f"ok={d.get('ok')} err={json.dumps(d.get('error') or d.get('data'), ensure_ascii=False)[:300]}"
        except Exception as e:
            err = str(e)
        print(f"[{kind}] attempt {attempt+1} failed: {err}", flush=True)
        time.sleep(3)
    return None, err

def pull(kind):
    outfile = os.path.join(OUT, f"{kind}_pages.json")
    pages = []
    if os.path.exists(outfile):
        pages = json.load(open(outfile))
    seen_cursors = set()
    cursor = None
    if pages:
        last = pages[-1]["data"]["data"]
        if not last.get("HasMore"):
            print(f"[{kind}] already complete: {len(pages)} pages", flush=True)
            return {"kind": kind, "pages": len(pages), "complete": True, "break_cursor": None, "error": None}
        cursor = last.get("Cursor")
        seen_cursors = {p["data"]["data"].get("Cursor") for p in pages}
    complete = False
    error = None
    while True:
        d, err = fetch(kind, cursor)
        if d is None:
            error = err
            break
        data = d["data"]["data"]
        pages.append(d)
        json.dump(pages, open(outfile, "w"), ensure_ascii=False)
        new_cursor = data.get("Cursor")
        ids = data.get("ItemIds") or []
        print(f"[{kind}] page {len(pages)}: {len(ids)} items, HasMore={data.get('HasMore')}, Cursor={new_cursor}", flush=True)
        if not data.get("HasMore"):
            complete = True
            break
        if new_cursor is None or new_cursor in seen_cursors or new_cursor == cursor or not ids:
            print(f"[{kind}] cursor stalled at {new_cursor}, stop", flush=True)
            break
        seen_cursors.add(new_cursor)
        cursor = new_cursor
        time.sleep(1.5)
    last_cursor = pages[-1]["data"]["data"].get("Cursor") if pages else None
    return {"kind": kind, "pages": len(pages), "complete": complete, "break_cursor": last_cursor, "error": error}

results = []
for kind in ["favorites", "likes"]:
    results.append(pull(kind))
print(json.dumps(results, ensure_ascii=False, indent=2), flush=True)
json.dump(results, open(os.path.join(OUT, "pull_status.json"), "w"), ensure_ascii=False, indent=2)
