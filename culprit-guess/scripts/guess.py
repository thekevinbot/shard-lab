"""Name suspects for each root failed train: a Haiku guess and a file-match heuristic.

Haiku sees only what tf would have at the moment the train failed: the failing tests and messages
from that run, and each rider's title, commits and changed files. Nothing from later runs.
"""
import json, os, re, subprocess, sys

D = "/tmp/claude/culprit-2564/data"
OUT = f"{D}/guesses"
os.makedirs(OUT, exist_ok=True)

SYSTEM = """You triage failed CI batches. A batch merged several pull requests onto main and ran the test suite once. It failed.
Name the pull requests most likely to have caused the failures. A failure can also be a flaky test or a bug already on main, in which case no pull request is to blame.
Answer with JSON only, no prose around it:
{"suspects": [<pull request numbers>], "flake_or_main": <true|false>, "confidence": <0..1>, "reason": "<one sentence>"}
Keep suspects short: list only pull requests you think are likely culprits, most likely first. An empty list means none stands out."""

prs = {p["number"]: p for p in json.load(open(f"{D}/prs.json"))}
diffs = json.load(open(f"{D}/diffs.json"))


def failures(run):
    f = f"{D}/fails/{run}.json"
    if not os.path.exists(f):
        return None
    jobs = json.load(open(f))
    tests, summ = [], []
    for j in jobs:
        tests += j["fails"]
        summ += [s for s in j["summary"] if s.startswith(("Test Files", "Tests "))]
        if not j["fails"]:
            summ += [f"job {j['name']} failed at step: {', '.join(j['failsteps'])}"]
    return tests, summ


def spec_file(test_id):
    return test_id.split(" > ")[0].strip()


def prompt(e):
    tests, summ = failures(e["run"])
    seen, lines = set(), []
    for t in tests:
        if t["id"] in seen:
            continue
        seen.add(t["id"])
        lines.append(f"- {t['id']}\n  {t['msg'][:400].replace(chr(10), chr(10) + '  ')}")
    body = "\n".join(lines[:25])
    if len(lines) > 25:
        body += f"\n... and {len(lines) - 25} more failing tests"
    parts = [f"Failing tests ({len(seen)}):\n{body or '(no test failures parsed)'}", "Summary: " + "; ".join(summ[:8])]
    parts.append("Pull requests in the batch:")
    for r in e["riders"]:
        d = diffs.get(f"{r['pr']}@{r['head']}", {"files": [], "commits": []})
        files = [f"{x[0]} {x[1]}" for x in d["files"] if len(x) == 2]
        more = f" (+{len(files) - 40} more)" if len(files) > 40 else ""
        parts.append(
            f"#{r['pr']}: {prs.get(r['pr'], {}).get('title', '?')}\n  commits: {' | '.join(d['commits'][:8])}\n  files: {', '.join(files[:40])}{more}"
        )
    return "\n\n".join(parts)


def heuristic(e):
    tests, _ = failures(e["run"])
    specs = {spec_file(t["id"]) for t in tests}
    sus = []
    for r in e["riders"]:
        d = diffs.get(f"{r['pr']}@{r['head']}", {"files": []})
        touched = {x[1] for x in d["files"] if len(x) == 2}
        if specs & touched:
            sus.append(r["pr"])
    return sus


def haiku(e):
    f = f"{OUT}/{e['run']}.json"
    if os.path.exists(f):
        return json.load(open(f))
    p = prompt(e)
    out = subprocess.run(
        ["claude", "-p", "--model", "haiku", "--tools", "", "--no-session-persistence", "--system-prompt", SYSTEM, p],
        capture_output=True, text=True, cwd="/tmp/claude/culprit-2564", timeout=300, stdin=subprocess.DEVNULL,
    )
    m = re.search(r"\{.*\}", out.stdout, re.S)
    try:
        g = json.loads(m.group(0)) if m else {}
    except Exception:
        g = {}
    g["raw"] = out.stdout[-2000:]
    g["prompt_chars"] = len(p)
    json.dump(g, open(f, "w"), indent=1)
    return g


if __name__ == "__main__":
    events = json.load(open(sys.argv[1]))
    for e in events:
        if failures(e["run"]) is None:
            print("no fails", e["run"]); continue
        e["suspects"] = e.get("suspects", {})
        e["suspects"]["heuristic"] = heuristic(e)
        g = haiku(e)
        e["suspects"]["haiku"] = [int(x) for x in g.get("suspects", []) if str(x).isdigit()]
        e["haiku_flake"] = g.get("flake_or_main")
        print(e["run"], len(e["riders"]), "guilty", e["guilty"], "heur", e["suspects"]["heuristic"], "haiku", e["suspects"]["haiku"], flush=True)
    json.dump(events, open(sys.argv[2], "w"), indent=1)
