import json
from datetime import datetime, timedelta
from collections import Counter
D="/tmp/claude/culprit-2564/data"
ev=json.load(open(f"{D}/events.json"))
runs=json.load(open(f"{D}/train-runs.json"))
ts=lambda s: datetime.fromisoformat(s.replace("Z","+00:00"))
fails=[r for r in runs if r["concl"]=="failure" and r["riders"]]
roots=[]
for e in ev:
    me={(x["pr"],x["head"]) for x in e["riders"]}
    parent=False
    for r in fails:
        if r["created"]>=e["created"] or ts(e["created"])-ts(r["created"])>timedelta(hours=6): continue
        s={(x["pr"],x["head"]) for x in r["riders"]}
        if me<=s and me!=s: parent=True; break
        if me==s: parent=True; break   # a rerun of the same train
    if not parent: roots.append(e)
print("roots",len(roots),Counter(e["kind"] for e in roots), Counter(e["branch"]=="train" for e in roots))
json.dump(roots,open(f"{D}/roots.json","w"),indent=1)
# flake estimate: single-rider runs at heads that later passed alone or in any run
passed={}
for r in runs:
    if r["concl"]=="success":
        for x in r["riders"]: passed.setdefault((x["pr"],x["head"]),[]).append(r["created"])
n=f=0
for r in runs:
    if len(r["riders"])!=1: continue
    k=(r["riders"][0]["pr"],r["riders"][0]["head"])
    if any(t>=r["created"] for t in passed.get(k,[])) or r["concl"]=="success":
        n+=1; f+= r["concl"]=="failure"
print("single-rider runs at heads that pass:",n,"failed:",f)
for day in ("2026-12-09","2026-12-10T04"):
    pass
