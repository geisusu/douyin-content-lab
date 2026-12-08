#!/bin/bash
# 抖音音频一键分析：取原声 -> (Gemini 听 + 本地测量 并行) -> report.md
# 用法: bash dy.sh "<抖音链接>" [给Gemini的提示词文件]
set -e
cd "$(dirname "$0")"
LINK="$1"
PROMPT_FILE="${2:-}"
[ -z "$LINK" ] && { echo "用法: bash dy.sh <抖音链接> [提示词文件]"; exit 1; }

START=$(date +%s)
META=$(python3 fetch_audio.py "$LINK")
echo "$META"
AUDIO=$(echo "$META" | python3 -c "import json,sys; print(json.load(sys.stdin)['audio_path'])")
OUTDIR=$(dirname "$AUDIO")
echo "音频: $AUDIO"

# 并行：Gemini 听 + 本地测量（Gemini 必须带文案上下文锚定，否则会误听）
export DY_CONTEXT=$(echo "$META" | python3 -c "import json,sys; m=json.load(sys.stdin); print(m.get('desc','') + ' | 作者: ' + m.get('author','') + ' | 原声: ' + m.get('music_title',''))")
if [ -n "$PROMPT_FILE" ]; then
  python3 listen_gemini.py "$AUDIO" "$PROMPT_FILE" > "$OUTDIR/gemini.txt" 2>"$OUTDIR/gemini.err" &
else
  python3 listen_gemini.py "$AUDIO" > "$OUTDIR/gemini.txt" 2>"$OUTDIR/gemini.err" &
fi
GPID=$!
python3 analyze_audio.py "$AUDIO" > "$OUTDIR/local.json" 2>/dev/null &
APID=$!
wait $GPID || echo "(Gemini 听失败，看 gemini.err)"
wait $APID || echo "(本地测量失败)"

{
  echo "# 抖音音频分析报告"
  echo
  echo '```json'; cat "$OUTDIR/meta.json" 2>/dev/null || echo "$META"; echo '```'
  echo; echo "## Gemini 听感"; echo; cat "$OUTDIR/gemini.txt"
  echo; echo "## 本地客观测量"; echo; echo '```json'; cat "$OUTDIR/local.json"; echo '```'
} > "$OUTDIR/report.md"

echo "报告: $OUTDIR/report.md"
echo "总耗时: $(( $(date +%s) - START )) 秒"
