"""Runs a benchmark: dispatches bench.yml for each strategy, round robin, one run at a time.

Every finished run is saved raw under results/raw/<run_id>/ and committed: the run, its jobs with steps and
runner names, check-run annotations, the vitest JSON per shard, the full log zip, and twilightfactory's runs
around it with their jobs. results/<label>-runs.csv and results/<label>-jobs.csv are derived from the raw files only.
Which strategies still need runs is read from GitHub's run history, so a restart resumes.

    python3 bench/driver.py run bench/strategies/<label>.json
    python3 bench/driver.py report bench/strategies/<label>.json   # save missing raw data, rewrite CSVs
"""

import csv
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

REPO = os.environ.get("SHARD_LAB_REPO", "thekevinbot/shard-lab")
# The only other CI on the account. Its jobs only add queue time, so they are recorded per job, not waited for;
# wall and queue time count only for runs that overlapped none of them ("clean").
NEIGHBOUR = os.environ.get("SHARD_LAB_NEIGHBOUR", "thekevinbot/twilightfactory")
POLL = 90
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "results", "raw")
# Steps whose failure is a test result; a failure anywhere else is infrastructure and the run is redone.
TEST_STEPS = {"suite", "budget"}
TITLE = re.compile(r"^(?P<label>\S+) n=(?P<n>\d+) w=(?P<w>\d+)$")
RUN_FIELDS = [
    "label", "shards", "workers", "run_id", "valid", "reason", "conclusion", "jobs",
    "critical_path_s", "runner_min", "slowest_suite_s", "median_job_s",
    "created_at", "first_job_started", "last_job_completed", "queue_s", "max_job_queue_s", "wall_s",
    "jobs_with_neighbour", "clean", "failed_tests",
]
JOB_FIELDS = [
    "label", "shards", "workers", "run_id", "job_id", "shard", "runner_name", "conclusion",
    "run_created_at", "created_at", "started_at", "completed_at", "queue_s", "exec_s",
    "setup_s", "suite_s", "budget_s", "upload_s", "neighbour_jobs", "neighbour_overlap_s", "failed_tests",
]


def log(msg):
    print(f"{datetime.now().isoformat(timespec='seconds')} {msg}", flush=True)


def gh(*args, ok_fail=False):
    for attempt in range(6):
        p = subprocess.run(["gh", *args], capture_output=True, text=True)
        if p.returncode == 0:
            return p.stdout
        if ok_fail:
            return None
        log(f"gh {' '.join(args[:2])} failed ({attempt}): {p.stderr.strip()[:200]}")
        time.sleep(60 * (attempt + 1))
    raise RuntimeError("gh failed repeatedly")


def api(path):
    return json.loads(gh("api", path))


def api_pages(path, key):
    sep = "&" if "?" in path else "?"
    out, page = [], 1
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


def secs(a, b):
    return int((ts(b) - ts(a)).total_seconds())


def bench_runs(label):
    runs = api_pages(f"repos/{REPO}/actions/workflows/bench.yml/runs?event=workflow_dispatch", "workflow_runs")
    out = [r for r in runs if (m := TITLE.match(r["display_title"])) and m["label"] == label]
    return sorted(out, key=lambda r: r["created_at"])


def git(*args):
    subprocess.run(["git", "-C", ROOT, *args], check=True, capture_output=True, text=True)


def save_raw(run_id):
    """Fetches everything about a finished run into results/raw/<run_id>/. Idempotent."""
    d = os.path.join(RAW, str(run_id))
    if os.path.exists(os.path.join(d, "complete")):
        return d
    os.makedirs(d, exist_ok=True)
    run = api(f"repos/{REPO}/actions/runs/{run_id}")
    jobs = api_pages(f"repos/{REPO}/actions/runs/{run_id}/jobs", "jobs")
    annotations = {j["id"]: api(f"repos/{REPO}/check-runs/{j['id']}/annotations?per_page=100") for j in jobs}
    starts = [ts(j["created_at"]) for j in jobs] or [ts(run["created_at"])]
    ends = [ts(j["completed_at"]) for j in jobs if j.get("completed_at")] or [ts(run["updated_at"])]
    window = f"{iso(min(starts) - timedelta(minutes=90))}..{iso(max(ends))}"
    neighbour = api_pages(f"repos/{NEIGHBOUR}/actions/runs?created={window}", "workflow_runs")
    neighbour_jobs = [j for r in neighbour if r["conclusion"] != "skipped"
                      for j in api_pages(f"repos/{NEIGHBOUR}/actions/runs/{r['id']}/jobs", "jobs")]
    for name, data in [("run", run), ("jobs", jobs), ("annotations", annotations), ("neighbour_runs", neighbour),
                       ("neighbour_jobs", neighbour_jobs)]:
        with open(os.path.join(d, f"{name}.json"), "w") as f:
            json.dump(data, f, indent=1)
    art = os.path.join(d, "artifacts")
    shutil.rmtree(art, ignore_errors=True)
    gh("run", "download", str(run_id), "-R", REPO, "-D", art, ok_fail=True)
    with open(os.path.join(d, "logs.zip"), "wb") as f:
        p = subprocess.run(["gh", "api", f"repos/{REPO}/actions/runs/{run_id}/logs"], capture_output=True)
        f.write(p.stdout)
    open(os.path.join(d, "complete"), "w").close()
    return d


def commit_raw(msg):
    try:
        git("add", "results")
        if subprocess.run(["git", "-C", ROOT, "diff", "--cached", "--quiet"]).returncode == 0:
            return
        git("commit", "-m", msg)
        git("pull", "--rebase", "-q")
        git("push", "-q")
    except subprocess.CalledProcessError as e:
        log(f"git failed (raw data stays local, retried next run): {e.stderr.strip()[:300]}")


def derive(d):
    """One run row and its job rows, from the raw files only."""
    load = lambda name: json.load(open(os.path.join(d, f"{name}.json")))
    run, jobs, annotations, njobs = load("run"), load("jobs"), load("annotations"), load("neighbour_jobs")
    m = TITLE.match(run["display_title"])
    base = {"label": m["label"], "shards": int(m["n"]), "workers": int(m["w"]), "run_id": run["id"]}
    # A neighbour job competes from creation (queued) to completion; skipped jobs never take a runner.
    busy = [(ts(j["created_at"]), ts(j["completed_at"]) if j.get("completed_at") else datetime.now(timezone.utc))
            for j in njobs if j.get("conclusion") != "skipped"]
    job_rows, reason, failed_all = [], "", []
    if run["conclusion"] not in ("success", "failure"):
        reason = f"run {run['conclusion']}"

    for j in jobs:
        steps = {s["name"]: s for s in j.get("steps", [])}

        def step_s(n):
            s = steps.get(n)
            if not s or s["conclusion"] == "skipped" or not s.get("started_at") or not s.get("completed_at"):
                return ""
            return secs(s["started_at"], s["completed_at"])

        setup = next((n for n in steps if n.endswith("/setup")), None)
        failed = sorted({a["title"] for a in annotations.get(str(j["id"]), [])
                         if a["annotation_level"] == "failure" and a.get("title")})
        failed_all += failed
        bad = {s["name"] for s in j.get("steps", []) if s["conclusion"] == "failure"}
        if j["conclusion"] == "failure" and not bad <= TEST_STEPS:
            reason = reason or f"infra failure in {j['name']}: {','.join(sorted(bad))}"
        row = {**base, "job_id": j["id"], "shard": j["name"].removeprefix("shard "), "runner_name": j.get("runner_name"),
               "conclusion": j["conclusion"], "run_created_at": run["created_at"], "created_at": j["created_at"],
               "started_at": j.get("started_at"), "completed_at": j.get("completed_at"),
               "failed_tests": " | ".join(failed), "exec_s": ""}
        if j.get("started_at") and j.get("completed_at"):
            s, e = ts(j["created_at"]), ts(j["completed_at"])
            overlaps = [(min(e, b) - max(s, a)).total_seconds() for a, b in busy if a < e and b > s]
            row.update({"queue_s": secs(j["created_at"], j["started_at"]), "exec_s": secs(j["started_at"], j["completed_at"]),
                        "setup_s": step_s(setup), "suite_s": step_s("suite"), "budget_s": step_s("budget"),
                        "upload_s": step_s("upload"), "neighbour_jobs": len(overlaps),
                        "neighbour_overlap_s": int(sum(overlaps))})
        job_rows.append(row)
    ran = [r for r in job_rows if r["exec_s"] != ""]
    if not reason and len(ran) != base["shards"]:
        reason = "missing jobs"
    row = {**base, "conclusion": run["conclusion"], "jobs": len(jobs), "created_at": run["created_at"],
           "failed_tests": " | ".join(sorted(set(failed_all))), "valid": int(not reason), "reason": reason}
    if ran:
        execs = sorted(r["exec_s"] for r in ran)
        first, last = min(r["started_at"] for r in ran), max(r["completed_at"] for r in ran)
        suites = [r["suite_s"] for r in ran if r["suite_s"] != ""]
        row.update({"critical_path_s": execs[-1], "runner_min": round(sum(execs) / 60, 1),
                    "median_job_s": execs[len(execs) // 2], "slowest_suite_s": max(suites) if suites else "",
                    "first_job_started": first, "last_job_completed": last,
                    "queue_s": secs(run["created_at"], first), "max_job_queue_s": max(r["queue_s"] for r in ran),
                    "wall_s": secs(run["created_at"], last),
                    "jobs_with_neighbour": sum(1 for r in ran if r["neighbour_jobs"]),
                    "clean": int(all(r["neighbour_jobs"] == 0 for r in ran))})
    return row, job_rows


def write_csvs(label):
    runs, jobs = [], []
    for d in sorted(glob.glob(os.path.join(RAW, "*"))):
        if not os.path.exists(os.path.join(d, "complete")):
            continue
        r, js = derive(d)
        if r["label"] == label:
            runs.append(r)
            jobs += js
    out = os.path.join(ROOT, "results")
    for name, rows, fields in [("runs", runs, RUN_FIELDS), ("jobs", jobs, JOB_FIELDS)]:
        with open(os.path.join(out, f"{label}-{name}.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            for row in sorted(rows, key=lambda x: (x["created_at"], x.get("job_id", 0))):
                w.writerow({k: row.get(k, "") for k in fields})
    return runs


def report(label):
    runs = bench_runs(label)
    for r in runs:
        if r["status"] == "completed":
            save_raw(r["id"])
    rows = write_csvs(label)
    commit_raw(f"results: {label}")
    return runs, rows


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
        runs, rows = report(label)
        active = [r for r in runs if r["status"] != "completed"]
        if active:
            log(f"run {active[0]['id']} ({active[0]['display_title']}) still going; waiting")
            wait_for(active[0]["id"])
            continue
        valid = {}
        for row in rows:
            if row["valid"]:
                key = (row["shards"], row["workers"])
                valid[key] = valid.get(key, 0) + 1
        todo = next(((rnd, s) for rnd in range(1, rounds + 1) for s in strategies
                     if valid.get((s["shards"], s["workers"]), 0) < rnd), None)
        if todo is None:
            log(f"done: {len(rows)} runs, {sum(r['valid'] for r in rows)} valid")
            return
        rnd, s = todo
        run_id = dispatch(label, s)
        log(f"round {rnd}: n={s['shards']} w={s['workers']} -> run {run_id}")
        wait_for(run_id)
        row, _ = derive(save_raw(run_id))
        log(f"run {run_id}: {row['conclusion']} critical={row.get('critical_path_s')}s runner_min={row.get('runner_min')} "
            f"wall={row.get('wall_s')}s valid={row['valid']} {row['reason']} {row['failed_tests']}")


def main():
    cmd, cfg_path = sys.argv[1], sys.argv[2]
    with open(cfg_path) as f:
        cfg = json.load(f)
    if cmd == "run":
        run(cfg)
    elif cmd == "report":
        report(cfg["label"])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
