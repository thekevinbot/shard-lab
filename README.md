# shard-lab

Benchmarks CI test-sharding strategies (N shard jobs x W vitest workers per job) on GitHub-hosted runners, with a synthetic vitest suite shaped like [thekevinbot/twilightfactory](https://github.com/thekevinbot/twilightfactory)'s. It shares no code with that repo, so claims about its CI can be tested here without touching it.

A new question is a strategies file plus one driver run.

## Layout

- `calibration/files.tsv`: one row per real spec file: path, test count, duration in ms at 2 workers. `scripts/gen.mjs` writes one synthetic spec per row at the same path, so vitest's `--shard` splits it the way it splits the real suite.
- `calibration/budget.tsv`: the same for tf's `tests/budget/` files, which run after the suite, one file at a time.
- `calibration/model.json`: how a test spends its time (below).
- `lib/`: the work a test does. `lib/burn.mjs` is a fixed CPU loop; a test sized at 150 ms or more runs it in a child process, as tf specs launch tf.
- `docker/Dockerfile`, `scripts/run.sh`, `.github/actions/setup`: the same container, image cache, pnpm store cache and in-container install as tf's `tests/docker` and `setup-tests`.
- `.github/workflows/bench.yml`: one run of one strategy, by `workflow_dispatch` inputs `shards`, `shard_list`, `workers`, `label`. Each matrix job runs `vitest --shard=i/N`, then its share of the budgets (`SUITE=budget --shard=i/N`), then uploads vitest's JSON as an artifact. The upload step is extra over tf's job; its seconds are a column, so it can be subtracted.
- `bench/driver.py`: runs a strategies file round robin, one run at a time, and records everything about each run.
- `bench/plot.py`: graphs a results CSV.

## The model

Each synthetic test has a target duration T: its share of the real file's time on a 4-vCPU runner at 2 workers. It spends `cpuFraction` of T on CPU and the rest asleep (waiting on a screen, a subprocess, a poll). The CPU part is a fixed amount of work, measured in "idle ms" by timing the loop on the runner before the suite starts (`[rate]` in the log). It is `T * cpuFraction / w2Slowdown` idle ms, so on the reference runner at 2 workers it takes about `T * cpuFraction`, and more workers stretch it through real contention instead of through a formula. While the child runs, the worker polls every `pollMs` (curtaincall's 100 ms). Each spec file also pays `setupCpuMs` + `setupSleepMs` in a setup file, for tf's per-file proxy and certificate setup.

Timing-sensitive specs:

- `tests/specs/timing/timing-*.test.ts` (`timing.files` of them, in the main suite): three operations of `timing.opMs` idle ms each; fails if any takes more than `timing.factor` times its idle time. These stand in for the tf spec that missed its budget at 3 workers (#274).
- `tests/budget/*`: the budget files, each test a series of `budget.opMs` operations; fails if the median is over `budget.factor`. They run alone, so they fail only on a noisy runner.

Each logs its ratios (`[timing]`, `[budget]`), so factors can be set from real numbers.

## Calibration and sources

Refresh these by repeating the reads below (read-only `gh` against twilightfactory) and replacing the TSVs.

CALIBRATION_TABLE

## Running a benchmark

Write `bench/strategies/<label>.json`:

```json
{"label": "w3-flakes", "rounds": 10, "strategies": [{"shards": 1, "workers": 2}, {"shards": 1, "workers": 3}]}
```

Run it so it outlives the shell. It needs `gh` on PATH, `GH_TOKEN`, and `GIT_SSH_COMMAND` if git pushes need it:

```sh
systemd-run --user --unit=shard-lab -p MemoryMax=1G -E GH_TOKEN -E GIT_SSH_COMMAND -E PATH -E HOME \
  --working-directory=$PWD -- python3 bench/driver.py run bench/strategies/<label>.json
journalctl --user -u shard-lab -f
```

The driver runs one run at a time, round robin: round 1 of every strategy in file order, then round 2, until each strategy has `rounds` valid runs. A run is invalid, and redone, when it was cancelled or failed outside the `suite` and `budget` steps. It reads which strategies still need runs from this repo's run history (runs are named `<label> n=<N> w=<W>`), so a restart resumes.

It does not wait for other CI. The only other CI on the account is thekevinbot/twilightfactory, and its jobs only change queue time.

### What gets recorded

Everything raw, per run, in `results/raw/<run_id>/`, committed and pushed as each run lands:

- `run.json`: the run.
- `jobs.json`: every job with created, started and completed times, runner name, and every step with its start, end and conclusion.
- `annotations.json`: check-run annotations per job. Failing test names come from these (vitest's `github-actions` reporter).
- `artifacts/vitest-shard-<i>/`: vitest's JSON reporter output for the suite and the budgets, per shard.
- `logs.zip`: the full logs.
- `neighbour_runs.json`, `neighbour_jobs.json`: twilightfactory's runs created from 90 minutes before the run to its end, and the jobs of every run that wasn't skipped (read only).

`python3 bench/driver.py report bench/strategies/<label>.json` saves anything missing and rewrites the CSVs, which are derived from the raw files only:

- `results/<label>-jobs.csv`, per job: run created, job created, started, completed; queue and execution seconds; setup, suite, budget and upload step seconds; runner name; failing tests. Plus `neighbour_jobs` and `neighbour_overlap_s`: how many twilightfactory jobs were queued or running during this job's queue and execution span (created to completed), and the seconds of overlap summed.
- `results/<label>-runs.csv`, per run. Headline: `critical_path_s`, the slowest job's execution time (started to completed), which is the run's time if every shard got a runner at once; and `runner_min`, the sum of job execution times. Also recorded: `queue_s` (run created to first job start), `max_job_queue_s`, `wall_s` (run created to last job end), and `clean`, 1 when no job overlapped any twilightfactory job. Wall and queue time count only for clean runs.

Graph it:

```sh
uv run bench/plot.py results/<label>-runs.csv
```

It writes `results/<label>-runs.png`: critical path vs N (median and mean per worker count, runs as dots), runner minutes vs N, pass rate per strategy, and train runs per hour the account can sustain, `floor(20 / jobs per run) * 60 / median critical-path minutes`. 20 is GitHub Free's limit of concurrent standard hosted-runner jobs ([docs](https://docs.github.com/en/actions/reference/limits#job-concurrency-limits-for-github-hosted-runners)); thekevinbot is a Free account. It also prints a table with clean runs' median wall time.

## Known gaps

- tf's suite runs under docker compose with a proxy sidecar, and a progress reporter posts a check run while it goes. Here it is a plain `docker run --network none`, and there is no progress poster.
- tf restores a compile cache and built packages (about 5 MB each) before the suite. Not modelled.
- The real suite's own flakes, other than timing, are not modelled: a failure here is a timing miss.
- Shards here run the budgets after their own share of the suite. tf runs one job today, so there is no tf data on how it would place budgets with N > 1.
