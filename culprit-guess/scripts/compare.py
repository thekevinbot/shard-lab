import json, sys, statistics as st
res=json.load(open(sys.argv[1])); base={r["run"]:r for r in res["halve"]}
def bucket(n): return "2" if n==2 else "3-4" if n<=4 else "5-9" if n<=9 else "10+"
print("| strategy | size | events | runs (halve) | runs | last innocent min (halve) | last innocent min | culprits named min (halve) | culprits named min |")
print("|---|---|---|---|---|---|---|---|---|")
for name in [k for k in res if k!="halve"]:
    for b in ("2","3-4","5-9","10+"):
        rows=[r for r in res[name] if bucket(r["n"])==b]
        if not rows: continue
        h=[base[r["run"]] for r in rows]
        m=lambda xs,k: st.mean(x[k] for x in xs)
        print(f"| {name} | {b} | {len(rows)} | {m(h,'runs'):.1f} | {m(rows,'runs'):.1f} | {m(h,'last_innocent_min'):.0f} | {m(rows,'last_innocent_min'):.0f} | {m(h,'culprits_min'):.0f} | {m(rows,'culprits_min'):.0f} |")
print()
print("| strategy | faster to land innocents | slower | more runs | fewer runs |")
print("|---|---|---|---|---|")
for name in [k for k in res if k!="halve"]:
    rs=res[name]; b=[base[r["run"]] for r in rs]
    f=sum(r["last_innocent_min"]<x["last_innocent_min"]-1 for r,x in zip(rs,b)); s=sum(r["last_innocent_min"]>x["last_innocent_min"]+1 for r,x in zip(rs,b))
    mo=sum(r["runs"]>x["runs"]+0.01 for r,x in zip(rs,b)); fe=sum(r["runs"]<x["runs"]-0.01 for r,x in zip(rs,b))
    print(f"| {name} | {f} | {s} | {mo} | {fe} |")
