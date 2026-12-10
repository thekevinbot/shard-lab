import json, subprocess, time, os, re
D="/tmp/claude/culprit-2564/data"; R="repos/thekevinbot/twilightfactory"
os.makedirs(f"{D}/fails",exist_ok=True)
runs=[r for r in json.load(open(f"{D}/train-runs.json")) if r["concl"]=="failure" and r["riders"]]
ESC=re.compile(r"\x1b\[[0-9;]*m"); TS=re.compile(r"^\d{4}-\d\d-\d\dT[\d:.]+Z ?")
def api(p,raw=False):
    time.sleep(0.5)
    a=["gh","api",p]+(["--allow-escape-sequences"] if raw else [])
    out=subprocess.run(a,capture_output=True,text=True)
    if out.returncode: print("ERR",p,out.stderr[:200],flush=True); return None
    return out.stdout
def parse(log):
    lines=[TS.sub("",ESC.sub("",l)) for l in log.splitlines()]
    fails=[]; summ=[]
    for i,l in enumerate(lines):
        s=l.strip()
        if s.startswith("FAIL "):
            body=[]
            for k in lines[i+1:i+14]:
                ks=k.strip()
                if ks.startswith("FAIL ") or ks.startswith("⎯⎯"): break
                if ks: body.append(ks)
            fails.append(dict(id=s[5:].strip(),msg="\n".join(body)[:800]))
        elif s.startswith("Test Files") or s.startswith("Tests "): summ.append(s)
        elif re.search(r"##\[error\]",s): summ.append(s[:300])
    return fails,summ
roots={e["run"] for e in json.load(open(f"{D}/roots.json"))}
runs=sorted(runs,key=lambda r:(r["run"] not in roots, r["created"]),reverse=False)
runs=[r for r in runs if r["run"] in roots]+sorted([r for r in runs if r["run"] not in roots],key=lambda r:r["created"],reverse=True)
for n,r in enumerate(runs):
    f=f"{D}/fails/{r['run']}.json"
    if os.path.exists(f): continue
    js=api(f"{R}/actions/runs/{r['run']}/jobs?per_page=100")
    if js is None: continue
    res=[]
    for j in json.loads(js)["jobs"]:
        if j["conclusion"]!="failure" or j["name"]=="Train tests" and len(json.loads(js)["jobs"])>1 and any(x["name"].startswith("tests /") for x in json.loads(js)["jobs"]): continue
        failsteps=[s["name"] for s in j["steps"] if s["conclusion"]=="failure"]
        log=api(f"{R}/actions/jobs/{j['id']}/logs",raw=True) or ""
        fails,summ=parse(log)
        res.append(dict(job=j["id"],name=j["name"],failsteps=failsteps,fails=fails,summary=summ[-12:]))
    json.dump(res,open(f,"w"))
    print(n,r["run"],sum(len(x["fails"]) for x in res),flush=True)
print("done",flush=True)
