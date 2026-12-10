import json
from collections import defaultdict
D="/tmp/claude/culprit-2564/data"
runs=json.load(open(f"{D}/train-runs.json"))
passed=defaultdict(list); alone_fail=defaultdict(list); seen=defaultdict(list)
for r in runs:
    for rd in r["riders"]:
        k=(rd["pr"],rd["head"]); seen[k].append(r)
        if r["concl"]=="success": passed[k].append(r["created"])
        elif len(r["riders"])==1: alone_fail[k].append(r["created"])
prs={p["number"]:p for p in json.load(open(f"{D}/prs.json"))}
def label(k,t):
    p=[x for x in passed[k] if x>t]; a=[x for x in alone_fail[k] if x>=t]
    if p and a: return "flaky-blamed"   # failed alone at this head, later passed at the same head
    if p: return "innocent"
    if a: return "culprit"
    return "unknown"
events=[]
for r in runs:
    if r["concl"]!="failure" or len(r["riders"])<2: continue
    labs={rd["pr"]:label((rd["pr"],rd["head"]),r["created"]) for rd in r["riders"]}
    heads={rd["pr"]:rd["head"] for rd in r["riders"]}
    changed=True
    while changed:
        changed=False
        for q in runs:
            if q["concl"]!="failure" or q["created"]<r["created"]: continue
            mem=[(x["pr"],x["head"]) for x in q["riders"]]
            if not mem or any(heads.get(p)!=h for p,h in mem): continue
            unk=[p for p,h in mem if labs[p] in ("unknown",)]
            if len(unk)==1 and all(labs[p] in ("innocent","flaky-blamed") for p,h in mem if p!=unk[0]):
                labs[unk[0]]="culprit-implied"; changed=True
    labs={p:("culprit" if l=="culprit-implied" else l) for p,l in labs.items()}
    vals=set(labs.values())
    if "culprit" in vals: kind="culprit"
    elif vals<= {"innocent","flaky-blamed"}: kind="no-culprit"
    else: kind="unresolved"
    events.append(dict(run=r["run"],branch=r["branch"],created=r["created"],base=r["base"],
        riders=r["riders"],labels=labs,kind=kind))
json.dump(events,open(f"{D}/events.json","w"),indent=1)
from collections import Counter
print(len(events),Counter(e["kind"] for e in events))
print(Counter(v for e in events for v in e["labels"].values()))
print(Counter(len(e["riders"]) for e in events))
print(Counter(sum(v=="culprit" for v in e["labels"].values()) for e in events if e["kind"]=="culprit"))
