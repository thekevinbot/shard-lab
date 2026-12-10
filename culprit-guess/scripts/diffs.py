import json, subprocess
G="/tmp/claude/culprit-2564/tf.git"; D="/tmp/claude/culprit-2564/data"
def git(*a): return subprocess.run(["git","-C",G,*a],capture_output=True,text=True).stdout.strip()
runs=json.load(open(f"{D}/train-runs.json"))
out={}
for r in runs:
    if not r["base"]: continue
    for rd in r["riders"]:
        k=f"{rd['pr']}@{rd['head']}"
        if k in out: continue
        mb=git("merge-base",rd["head"],r["base"])
        files=git("diff","--name-status","--no-renames",mb,rd["head"]).splitlines()
        subj=git("log","--format=%s","--no-merges",f"{mb}..{rd['head']}").splitlines()
        out[k]=dict(files=[f.split("\t",1) for f in files],commits=subj[:15])
json.dump(out,open(f"{D}/diffs.json","w"))
print(len(out))
