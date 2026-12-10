import json, sys, statistics as st
res=json.load(open(sys.argv[1]))
keys=["runs","last_innocent_min","mean_innocent_min","culprits_min","false_named","missed_suspect","innocent_suspects"]
print("| strategy | events | "+" | ".join(keys)+" |"); print("|---"*(len(keys)+2)+"|")
for name,rows in res.items():
    print(f"| {name} | {len(rows)} | "+" | ".join(f"{st.mean(r[k] for r in rows):.2f}" for k in keys)+" |")
