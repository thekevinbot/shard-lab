"""Write the labeled dataset as one JSON line per failed train."""
import json, sys
D = "/tmp/claude/culprit-2564/data"
events = json.load(open(sys.argv[1]))
prs = {p["number"]: p for p in json.load(open(f"{D}/prs.json"))}
diffs = json.load(open(f"{D}/diffs.json"))
with open(sys.argv[2], "w") as out:
    for e in events:
        try:
            jobs = json.load(open(f"{D}/fails/{e['run']}.json"))
        except FileNotFoundError:
            jobs = []
        g = {}
        try:
            g = json.load(open(f"{D}/guesses/{e['run']}.json"))
        except FileNotFoundError:
            pass
        out.write(json.dumps(dict(
            run=e["run"], branch=e["branch"], created=e["created"], base=e["base"],
            kind=e["kind"], tier=e.get("tier"), guilty=e.get("guilty", []),
            riders=[dict(pr=r["pr"], head=r["head"], title=prs.get(r["pr"], {}).get("title"),
                         label=e["labels"][str(r["pr"])] if str(r["pr"]) in e["labels"] else e["labels"].get(r["pr"]),
                         files=diffs.get(f"{r['pr']}@{r['head']}", {}).get("files", []),
                         commits=diffs.get(f"{r['pr']}@{r['head']}", {}).get("commits", []))
                    for r in e["riders"]],
            failing_tests=[t for j in jobs for t in j["fails"]],
            failed_jobs=[dict(name=j["name"], steps=j["failsteps"], summary=j["summary"]) for j in jobs],
            evidence=e.get("evidence", {}),
            heuristic=e.get("suspects", {}).get("heuristic"),
            haiku=dict(suspects=g.get("suspects"), flake_or_main=g.get("flake_or_main"),
                       confidence=g.get("confidence"), reason=g.get("reason")) if g else None,
        )) + "\n")
