"""Attach guilty sets to root events, with test-level evidence from culprits' lone runs."""
import json, os
D="/tmp/claude/culprit-2564/data"
roots=json.load(open(f"{D}/roots.json")); runs=json.load(open(f"{D}/train-runs.json"))
def specs(run):
    f=f"{D}/fails/{run}.json"
    if not os.path.exists(f): return None
    return {t["id"].split(" > ")[0].strip() for j in json.load(open(f)) for t in j["fails"]}
for e in roots:
    e["guilty"]=[p for p,l in e["labels"].items() if l=="culprit"]
    e["guilty"]=[int(p) for p in e["guilty"]]
    e["guilty_pess"]=[int(p) for p,l in e["labels"].items() if l in("culprit","unknown")]
    root_specs=specs(e["run"]) or set()
    ev={}
    for p in e["guilty"]:
        head=[r["head"] for r in e["riders"] if r["pr"]==p][0]
        alone=[r for r in runs if r["concl"]=="failure" and len(r["riders"])==1 and r["riders"][0]["head"]==head and r["created"]>=e["created"]]
        s=set()
        for r in alone: s|= (specs(r["run"]) or set())
        ev[p]=dict(alone_runs=[r["run"] for r in alone], overlap=sorted(s&root_specs), alone_specs=len(s))
    e["evidence"]=ev
    e["tier"]="confirmed" if ev and all(v["overlap"] for v in ev.values()) else "implied"
    e["root_specs"]=sorted(root_specs)
    e["unexplained_specs"]=sorted(root_specs-set().union(*[set(v["overlap"]) for v in ev.values()])) if ev else sorted(root_specs)
json.dump(roots,open(f"{D}/labeled.json","w"),indent=1)
