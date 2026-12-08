#!/usr/bin/env python3
"""抖音音频一键提取（2026-12-05 实测跑通路线）。

路线：短链解析出 aweme_id -> 手机端 feed 接口（假设备参数，无需 cookie/签名）
-> 优先取 music.play_url 原声 mp3 直链；没有原声则取 video.play_addr 下载视频再 ffmpeg 抽音轨。
不要再走 yt-dlp / f2 / 网页详情接口：都要 cookie 或 X-Bogus 签名，实测全被 403/风控拦。

用法: python3 fetch_audio.py "<抖音链接或aweme_id>" [输出目录]
输出: <outdir>/audio.mp3 + meta.json，最后一行打印 JSON 摘要。
"""
import json, re, subprocess, sys, os
import urllib.request, urllib.error

UA_MOBILE = "com.ss.android.ugc.aweme/290100 (Linux; U; Android 13; zh_CN; 2304FPN6DC; Build/TKQ1.221114.001)"
UA_WEB = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15"

def resolve_id(raw):
    raw = raw.strip()
    if re.fullmatch(r"\d{15,}", raw):
        return raw
    m = re.search(r"/video/(\d+)", raw)
    if m:
        return m.group(1)
    # short link: follow redirects
    req = urllib.request.Request(raw, headers={"User-Agent": UA_WEB})
    with urllib.request.urlopen(req, timeout=30) as resp:
        final = resp.geturl()
    m = re.search(r"/video/(\d+)", final)
    if not m:
        raise SystemExit(f"无法从链接解析 aweme_id: {final}")
    return m.group(1)

def feed_detail(aweme_id):
    url = ("https://aweme.snssdk.com/aweme/v1/feed/?aweme_id=" + aweme_id +
           "&device_id=1234567890123&iid=1234567890123456&openudid=abc123" +
           "&device_platform=android&os_api=33&app_name=aweme&version_code=290100&aid=1128")
    last = None
    for attempt, wait in enumerate([0, 5, 15]):
        if wait:
            __import__("time").sleep(wait)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA_MOBILE})
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            lst = data.get("aweme_list") or []
            if not lst:
                raise SystemExit("feed 接口没返回 aweme_list（可能被风控或视频已删）")
            return lst[0]
        except SystemExit:
            raise
        except Exception as e:
            last = e
    raise SystemExit(f"feed 接口重试 3 次仍失败: {last}")

def download(url, path, ua=UA_MOBILE):
    # 试点教训：单次下载会 SSL 读超时（3/50 条中招），必须重试
    import time
    last = None
    for attempt, wait in enumerate([0, 5, 15, 30]):
        if wait:
            time.sleep(wait)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ua})
            with urllib.request.urlopen(req, timeout=60) as resp, open(path, "wb") as f:
                while True:
                    chunk = resp.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
            if os.path.getsize(path) > 0:
                return
            raise IOError("下载文件为空")
        except Exception as e:
            last = e
    raise SystemExit(f"下载重试 4 次仍失败: {last}")

def normalize_mp3(path):
    # 试点教训：部分「mp3」实为 M4A 容器，librosa 读不了。统一转码成真 mp3。
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0",
                              "-show_entries", "stream=codec_name", "-of", "csv=p=0", path],
                             capture_output=True, text=True, timeout=30)
        codec = (out.stdout or "").strip()
    except Exception:
        codec = ""
    if codec == "mp3":
        return
    tmp = path + ".norm.mp3"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", path, "-vn",
                    "-c:a", "libmp3lame", "-q:a", "2", tmp], check=True, timeout=300)
    os.replace(tmp, path)

def main():
    raw = sys.argv[1]
    outdir = sys.argv[2] if len(sys.argv) > 2 else None
    aweme_id = resolve_id(raw)
    outdir = outdir or os.path.join(os.path.dirname(os.path.abspath(__file__)), "out", aweme_id)
    os.makedirs(outdir, exist_ok=True)

    a = feed_detail(aweme_id)
    v = a.get("video") or {}
    music = a.get("music") or {}
    meta = {
        "aweme_id": aweme_id,
        "desc": a.get("desc", ""),
        "author": (a.get("author") or {}).get("nickname", ""),
        "duration_s": round((v.get("duration") or 0) / 1000, 1),
        "music_title": music.get("title", ""),
        "source": None,
    }
    audio_path = os.path.join(outdir, "audio.mp3")
    music_url = ((music.get("play_url") or {}).get("url_list") or [None])[0]
    if music_url:
        download(music_url, audio_path)
        normalize_mp3(audio_path)
        meta["source"] = "music.play_url（原声直链）"
    else:
        play = ((v.get("play_addr") or {}).get("url_list") or [None])[0]
        if not play:
            raise SystemExit("既无原声直链也无视频直链")
        video_path = os.path.join(outdir, "video.mp4")
        download(play, video_path)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", video_path,
                        "-vn", "-c:a", "libmp3lame", "-q:a", "2", audio_path], check=True)
        meta["source"] = "video.play_addr（视频抽音轨）"
    meta["audio_path"] = audio_path
    meta["audio_bytes"] = os.path.getsize(audio_path)
    with open(os.path.join(outdir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print(json.dumps(meta, ensure_ascii=False))

if __name__ == "__main__":
    main()
