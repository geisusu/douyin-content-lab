#!/usr/bin/env python3
"""Recompute QC metrics + rule flags from fact_points.jsonl. Stdlib only.
Rule flags only flag for human review; they never change a verdict."""
import json, re, collections, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent
rows = [json.loads(l) for l in (ROOT/"fact_points.jsonl").read_text().splitlines() if l.strip()]
def base(v): return v.split("（")[0].split("/")[0]
verdicts = collections.Counter(base(r["verdict"]) for r in rows)
n = len(rows)
correct = verdicts.get("正确",0); partial = verdicts.get("部分正确",0)
attr = collections.Counter()
for r in rows:
    for s in "ABC":
        if s in (r["attribution"] or ""): attr[s]+=1
FLAGS = {
 "absolute": r"所有|全部|都是|任何|绝不|已不|唯一|覆盖全",
 "danger_reassurance": r"多数没事|不用管|没事|无需就医|不用就医",
 "strong_claim": r"加速|避免|证明|推荐.*核心|根治|治愈",
 "numeric": r"\d|三两|6两|一斤|小数点后",
}
flagged=[]
for i,r in enumerate(rows,1):
    hits=[k for k,p in FLAGS.items() if re.search(p,r["fact"])]
    if hits: flagged.append({"idx":i,"fact":r["fact"],"flags":hits,"verdict":r["verdict"]})
out={
 "n_fact_points":n,
 "verdicts":dict(verdicts),
 "strict_accuracy":f"{correct}/{n}={correct/n:.1%}",
 "loose_accuracy":f"{correct+partial}/{n}={(correct+partial)/n:.1%}",
 "dangerous":verdicts.get("危险错误",0),
 "attribution_label_events":dict(attr),
 "evidence_coverage":f"{sum(1 for r in rows if r['evidence'])}/{n}",
 "rule_flagged_for_human_review":len(flagged),
 "flagged":flagged,
}
print(json.dumps(out,ensure_ascii=False,indent=2))
if "--check" in sys.argv:  # regression gate: headline numbers must reproduce
    assert (n,correct,correct+partial)==(128,80,117), "headline metrics drifted"
    print("CHECK OK: 128 points, strict 80/128, loose 117/128",file=sys.stderr)
