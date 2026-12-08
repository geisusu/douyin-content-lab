#!/usr/bin/env python3
import json, subprocess, time, os

CLI = os.path.expanduser("~/.local/bin/douyin-open-cli")
BASE = os.environ.get("DOUYIN_ARCHIVE_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"))

def load(kind):
    pages = json.load(open(os.path.join(BASE, f"{kind}_pages.json")))
    ids, have = [], set()
    for p in pages:
        d = p["data"]["data"]
        ids += [str(x) for x in (d.get("ItemIds") or [])]
        for it in (d.get("Items") or d.get("AwemeList") or []):
            have.add(str(it.get("ItemInfo", {}).get("BaseInfo", {}).get("Id")))
    return ids, have

missing = []
seen = set()
for kind in ["favorites", "likes"]:
    ids, have = load(kind)
    for i in ids:
        if i not in have and i not in seen:
            seen.add(i)
            missing.append(i)
print(f"missing unique ids to enrich: {len(missing)}", flush=True)

outfile = os.path.join(BASE, "video_get_batches.json")
results = {}
if os.path.exists(outfile):
    results = json.load(open(outfile))
todo = [i for i in missing if i not in results]
print(f"already done: {len(results)}, todo: {len(todo)}", flush=True)

def fetch(batch):
    data = json.dumps({"VideoIds": [int(x) for x in batch]})
    for attempt in range(3):
        try:
            r = subprocess.run([CLI, "video", "get", "--data", data], capture_output=True, text=True, timeout=120)
            d = json.loads(r.stdout)
            if d.get("ok"):
                return d
            print(f"  attempt {attempt+1} not ok: {json.dumps(d.get('error'), ensure_ascii=False)[:200]}", flush=True)
        except Exception as e:
            print(f"  attempt {attempt+1} exc: {e}", flush=True)
        time.sleep(3)
    return None

for b in range(0, len(todo), 20):
    batch = todo[b:b+20]
    d = fetch(batch)
    if d is None:
        for i in batch:
            results[i] = {"error": "fetch_failed_after_retries"}
    else:
        vi = (d.get("data", {}).get("data", {}) or {}).get("VideoInfo", {}) or {}
        notexist = {str(x) for x in (d.get("data", {}).get("data", {}) or {}).get("NotExistVideos", []) or []}
        for i in batch:
            if i in vi:
                results[i] = vi[i]
            elif i in notexist:
                results[i] = {"not_exist": True}
            else:
                results[i] = {"error": "not_in_response"}
    json.dump(results, open(outfile, "w"), ensure_ascii=False)
    got = sum(1 for i in batch if i in results and "ItemInfo" in results[i])
    print(f"batch {b//20+1}: {len(batch)} ids, {got} with info, total done {len(results)}", flush=True)
    time.sleep(1)

ok = sum(1 for v in results.values() if isinstance(v, dict) and "ItemInfo" in v)
ne = sum(1 for v in results.values() if isinstance(v, dict) and v.get("not_exist"))
err = len(results) - ok - ne
print(json.dumps({"enriched_ok": ok, "not_exist": ne, "error": err, "total": len(results)}, ensure_ascii=False), flush=True)
