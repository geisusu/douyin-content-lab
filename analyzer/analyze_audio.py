#!/usr/bin/env python3
"""本地客观测量（librosa）：时长、整体响度、8 秒窗口的音高范围/起音密度/间隔不均匀度。
依赖见 requirements.txt。用法: python3 analyze_audio.py <audio.mp3>
"""
import sys, json
import numpy as np
import librosa

path = sys.argv[1]
y, sr = librosa.load(path, sr=22050, mono=True)
dur = librosa.get_duration(y=y, sr=sr)
onset_times = librosa.onset.onset_detect(y=y, sr=sr, units="time")

def stats(t0, t1):
    i0, i1 = int(t0 * sr), int(t1 * sr)
    seg = y[i0:i1]
    if len(seg) < sr // 2:
        return None
    rms = float(np.sqrt(np.mean(seg ** 2)))
    ot = onset_times[(onset_times >= t0) & (onset_times < t1)]
    ioi = np.diff(ot)
    cv = float(np.std(ioi) / np.mean(ioi)) if len(ioi) > 3 else None
    return {"t": f"{t0:.0f}-{t1:.0f}s", "rms": round(rms, 3),
            "onsets_per_sec": round(len(ot) / max(t1 - t0, 0.1), 2),
            "ioi_cv": round(cv, 2) if cv else None}

windows = []
t = 0.0
while t < dur:
    s = stats(round(t, 1), round(min(t + 8, dur), 1))
    if s:
        windows.append(s)
    t += 8
print(json.dumps({"duration_s": round(float(dur), 1),
                  "total_onsets": int(len(onset_times)),
                  "windows": windows}, ensure_ascii=False, indent=1))
