#!/usr/bin/env python3
"""把音频文件喂给 Gemini 真听并按提示词作答。
用法: python3 listen_gemini.py <audio.mp3> [提示词文件或提示词文本]
凭证: 环境变量 GEMINI_API_KEY（Google AI Studio 申请），不进代码、不进仓库。
模型: 环境变量 GEMINI_MODEL 可覆盖，默认 gemini-2.5-flash。
"""
import json, sys, base64, os
import urllib.request, urllib.error

HOST = "generativelanguage.googleapis.com"
DEFAULT_PROMPT = """请实际听这段音频后用中文回答：
1. 这是什么内容（说话/音乐/其他）？如果是说话，转写要点并总结；如果是音乐，描述乐器、风格、结构和段落变化。
2. 逐段（按时间）列出你听到的最明显的特征。
3. 有没有人声？说的是什么语言、大致内容？
4. 音质判断：像真实录音还是软件合成/渲染？
只写你真听到的，不要编造音频里没有的细节。"""

def main():
    audio_path = sys.argv[1]
    prompt = DEFAULT_PROMPT
    if len(sys.argv) > 2:
        p = sys.argv[2]
        prompt = open(p, encoding="utf-8").read() if os.path.isfile(p) else p
    # DY_CONTEXT: 视频文案等上下文。实测教训（2026-12-05）：不给上下文时
    # flash-lite 会把钢琴音频误听成 8-bit 芯片音乐；给文案锚定后听感准确。
    ctx = os.environ.get("DY_CONTEXT", "").strip()
    if ctx:
        prompt = f"背景信息（来自视频文案，仅作锚定，判断仍以你实际听到的为准）：\n{ctx}\n\n" + prompt
    audio = base64.b64encode(open(audio_path, "rb").read()).decode()
    payload = {"contents": [{"role": "user", "parts": [
        {"inlineData": {"mimeType": "audio/mpeg", "data": audio}},
        {"text": prompt}]}],
        "generationConfig": {"maxOutputTokens": 3000}}
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    url = "https://" + HOST + f"/v1beta/models/{model}:generateContent"
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST")
    req.add_header("Content-Type", "application/json")
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("缺少环境变量 GEMINI_API_KEY：请先在 Google AI Studio 申请并 export GEMINI_API_KEY=...", file=sys.stderr); sys.exit(2)
    req.add_header("x-goog-api-key", api_key)
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            out = json.loads(resp.read().decode("utf-8"))
        parts = out["candidates"][0]["content"]["parts"]
        print("".join(pt.get("text", "") for pt in parts))
        um = out.get("usageMetadata", {})
        print(f"\n[audio tokens: {um.get('promptTokensDetails')}]", file=sys.stderr)
    except urllib.error.HTTPError as e:
        print("HTTP", e.code, e.read().decode(errors="replace")[:1000]); sys.exit(1)

if __name__ == "__main__":
    main()
