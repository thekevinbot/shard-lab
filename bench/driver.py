"""Runs a benchmark: dispatches bench.yml for each strategy, round robin, one run at a time.

State lives in GitHub's run history, so a restart resumes where it left off. results/<label>.csv is
rewritten from that history after every run and is only an output.

    python3 bench/driver.py run bench/strategies/<label>.json
    python3 bench/driver.py report bench/strategies/<label>.json   # CSV only, no dispatch
"""

import csv
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

REPO = os.environ.get("SHARD_LAB_REPO", "thekevinbot/shard-lab")
# Shares the account's runner pool. Dispatch only while it is idle, and redo a run it overlapped.
NEIGHBOUR = os.environ.get("SHARD_LAB_NEIGHBOUR", "thekevinbot/twilightfactory")
ACTIVE = {"queued", "in_progress", "waiting", "pending", "requested"}
POLL = 90
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Steps whose failure is a test result; a failure anywhere else is infrastructure and the run is redone.
TEST_STEPS = {"suite", "budget"}
TITLE = re.compile(r"^(?P<label>\S+) n=(?P<n>\d+) w=(?P<w>\d+)$")
FIELDS = [
    "label", "shards", "workers", "jobs", "run_id", "valid", "reason", "conclusion",
    "created_at", "first_job_started", "last_job_completed",
    "wall_s", "queue_s", "runner_min", "slowest_job_s", "slowest_suite_s",
    "failed_tests", "overlaps",
]


def log(msg):
    print(f"{datetime.now().isoformat(timespec='seconds')} {msg}", flush=True)


def gh(*args):
    for attempt in range(6):
        p = subprocess.run(["gh", *args], capture_output=True, text=True)
        if p.returncode == 0:
            return p.stdout
        log(f"gh {' '.join(args[:2])} failed ({attempt}): {p.stderr.strip()[:200]}")
        time.sleep(60 * (attempt + 1))
    raise RuntimeError("gh failed repeatedly")


def api(path):
    return json.loads(gh("api", path))


def api_pages(path, key):
    sep = "&" if "?" in path else "?"
    out = []
    page = 1
    while True:
        items = api(f"{path}{sep}per_page=100&page={page}")[key]
        out += items
        if len(items) < 100:
            return out
        page += 1


def ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def iso(d):
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def bench_runs(label):
    runs = api_pages(f"repos/{REPO}/actions/workflows/bench.yml/runs?event=workflow_dispatch", "workflow_runs")
    out = []
    for r in runs:
        m = TITLE.match(r["display_title"])
        if m and m["label"] == label:
            out.append({**r, "shards": int(m["n"]), "workers": int(m["w"])})
    return sorted(out, key=lambda r: r["created_at"])


def neighbour_overlaps(start, end):
    """Neighbour runs that held a runner during [start, end]. Skipped runs hold none."""
    window = f"{iso(start - timedelta(minutes=80))}..{iso(end)}"
    runs = api_pages(f"repos/{NEIGHBOUR}/actions/runs?created={window}", "workflow_runs")
    hits = []
    for r in runs:
        if r["conclusion"] == "skipped":
            continue
        r_start = ts(r.get("run_started_at") or r["created_at"])
        r_end = ts(r["updated_at"]) if r["status"] == "completed" else datetime.now(timezone.utc)
        if r_start < end and r_end > start:
            hits.append(r["id"])
    return hits


_records = {}


def record(run):
    if run["id"] in _records:
        return _records[run["id"]]
    jobs = api_pages(f"repos/{REPO}/actions/runs/{run['id']}/jobs", "jobs")
    created = ts(run["created_at"])
    row = {
        "label": TITLE.match(run["display_title"])["label"], "shards": run["shards"], "workers": run["workers"],
        "jobs": len(jobs), "run_id": run["id"], "conclusion": run["conclusion"], "created_at": run["created_at"],
    }
    ran = [j for j in jobs if j.get("started_at") and j.get("completed_at")]
    reason = ""
    if run["conclusion"] not in ("success", "failure"):
        reason = f"run {run['conclusion']}"
    elif len(ran) != run["shards"]:
        reason = "missing jobs"
    failed_tests = []
    for j in jobs:
        if j["conclusion"] != "failure":
            continue
        bad = [s["name"] for s in j.get("steps", []) if s["conclusion"] == "failure"]
        if not set(bad) <= TEST_STEPS:
            reason = reason or f"infra failure in {j['name']}: {','.join(bad)}"
        for a in api(f"repos/{REPO}/check-runs/{j['id']}/annotations?per_page=100"):
            if a["annotation_level"] == "failure" and a.get("title"):
                failed_tests.append(a["title"])
    if ran:
        first = min(ts(j["started_at"]) for j in ran)
        last = max(ts(j["completed_at"]) for j in ran)
        suites = [ts(s["completed_at"]) - ts(s["started_at"]) for j in ran for s in j.get("steps", [])
                  if s["name"] == "suite" and s.get("started_at") and s.get("completed_at")]
        overlaps = neighbour_overlaps(created, last)
        if overlaps and not reason:
            reason = "overlap"
        row.update({
            "first_job_started": iso(first), "last_job_completed": iso(last),
            "wall_s": int((last - created).total_seconds()),
            "queue_s": int((first - created).total_seconds()),
            "runner_min": round(sum((ts(j["completed_at"]) - ts(j["started_at"])).total_seconds() for j in ran) / 60, 1),
            "slowest_job_s": int(max((ts(j["completed_at"]) - ts(j["started_at"])).total_seconds() for j in ran)),
            "slowest_suite_s": int(max(suites).total_seconds()) if suites else "",
            "overlaps": " ".join(map(str, overlaps)),
        })
    row["failed_tests"] = " | ".join(sorted(set(failed_tests)))
    row["valid"] = int(not reason)
    row["reason"] = reason
    _records[run["id"]] = row
    return row


def write_csv(label, rows):
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    path = os.path.join(ROOT, "results", f"{label}.csv")
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})
    return path


def report(label):
    runs = bench_runs(label)
    done = [r for r in runs if r["status"] == "completed"]
    rows = [record(r) for r in done]
    path = write_csv(label, rows)
    return runs, rows, path


def wait_for_quiet():
    waited = False
    while True:
        busy = [r["id"] for r in api(f"repos/{NEIGHBOUR}/actions/runs?per_page=50")["workflow_runs"] if r["status"] in ACTIVE]
        if not busy:
            if waited:
                log("neighbour idle")
            return
        if not waited:
            log(f"waiting: {NEIGHBOUR} has runs {busy}")
        waited = True
        time.sleep(POLL)


def wait_for(run_id):
    while True:
        r = api(f"repos/{REPO}/actions/runs/{run_id}")
        if r["status"] == "completed":
            return
        time.sleep(POLL)


def dispatch(label, s):
    shards, workers = s["shards"], s["workers"]
    before = datetime.now(timezone.utc) - timedelta(seconds=5)
    gh("workflow", "run", "bench.yml", "-R", REPO, "-f", f"shards={shards}", "-f", f"workers={workers}",
       "-f", f"shard_list={json.dumps(list(range(1, shards + 1)))}", "-f", f"label={label}")
    title = f"{label} n={shards} w={workers}"
    for _ in range(30):
        time.sleep(10)
        for r in api(f"repos/{REPO}/actions/workflows/bench.yml/runs?per_page=20")["workflow_runs"]:
            if r["display_title"] == title and ts(r["created_at"]) >= before:
                return r["id"]
    raise RuntimeError(f"dispatched {title} but never saw its run")


def run(cfg):
    label, rounds, strategies = cfg["label"], cfg["rounds"], cfg["strategies"]
    while True:
        runs, rows, path = report(label)
        for r in runs:
            if r["status"] != "completed":
                log(f"run {r['id']} ({r['display_title']}) still going; waiting")
                wait_for(r["id"])
                break
        else:
            valid = {}
            for row in rows:
                if row["valid"]:
                    key = (row["shards"], row["workers"])
                    valid[key] = valid.get(key, 0) + 1
            todo = next(((rnd, s) for rnd in range(1, rounds + 1) for s in strategies
                         if valid.get((s["shards"], s["workers"]), 0) < rnd), None)
            if todo is None:
                log(f"done: {len(rows)} runs, {sum(r['valid'] for r in rows)} valid; {path}")
                return
            rnd, s = todo
            wait_for_quiet()
            run_id = dispatch(label, s)
            log(f"round {rnd}: n={s['shards']} w={s['workers']} -> run {run_id}")
            wait_for(run_id)
            row = record({**api(f"repos/{REPO}/actions/runs/{run_id}"), **s})
            log(f"run {run_id}: {row['conclusion']} wall={row.get('wall_s')}s valid={row['valid']} {row['reason']} {row['failed_tests']}")


def main():
    cmd, cfg_path = sys.argv[1], sys.argv[2]
    with open(cfg_path) as f:
        cfg = json.load(f)
    if cmd == "run":
        run(cfg)
    elif cmd == "report":
        print(report(cfg["label"])[2])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
