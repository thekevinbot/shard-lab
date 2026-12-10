import csv, json, subprocess, sys, re
from datetime import datetime
G = "/tmp/claude/culprit-2564/tf.git"
D = "/tmp/claude/culprit-2564/data"
def git(*a): return subprocess.run(["git","-C",G,*a],capture_output=True,text=True).stdout
def ts(s): return datetime.fromisoformat(s.replace("Z","+00:00"))
rows=[]
for r in csv.reader(open(f"{D}/runs.tsv"),delimiter="\t"):
    rid,br,sha,ev,st,concl,created,started,updated,att,prs=r
    if not br.startswith("train") or concl not in ("failure","success"): continue
    riders=[]; base=None
    for line in git("log","--first-parent","--format=%H %P|%s","-60",sha).splitlines():
        h,rest=line.split(" ",1); parents,subj=rest.split("|",1); parents=parents.split()
        m=re.match(r"(?:Fix train|Train): pull request #(\d+)",subj)
        if m and len(parents)==2: riders.append({"pr":int(m.group(1)),"head":parents[1]})
        else: base=h; break
    rows.append(dict(run=int(rid),branch=br,sha=sha,concl=concl,created=created,updated=updated,
        dur_min=round((ts(updated)-ts(started)).total_seconds()/60,1),train_pr=prs,base=base,riders=riders[::-1]))
rows.sort(key=lambda x:x["created"])
json.dump(rows,open(f"{D}/train-runs.json","w"),indent=1)
print(len(rows))
