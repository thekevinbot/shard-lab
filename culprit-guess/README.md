# Guessing a failed train's culprits vs. halving it

Research for [twilightfactory#2564](https://github.com/thekevinbot/twilightfactory/issues/2564). When a train fails, tf splits its pull requests in half and recurses until one pull request is left (#1805). The question: does a Haiku agent that reads the failing tests and each pull request's diff, and names suspects, find culprits faster and land innocent pull requests sooner? And how good is Haiku at naming the culprit, scored against a labeled dataset?

First pass, built 2026-12-10 from twilightfactory's own history. Everything here is replay and simulation. Nothing ran in tf.

## Result

- **Haiku names the culprit well.** Its top guess is a culprit in 70% of failed trains (82% where the label is strongest). A culprit is somewhere in its suspects 86% of the time. Picking one pull request at random hits 38%.
- **It over-accuses a little and never says "no culprit".** It names 2.4 suspects on average and accuses a known-innocent pull request in a third of trains (9% of known-innocent pull requests). On the 5 failures that turned out to be flakes or main, it named a suspect every time.
- **Used to split trains, it saves about 10-15 minutes per failed train.** With suspects tested alone and the rest halved at once ("haiku+hedge"), innocent pull requests land in 54 minutes on average instead of 69, culprits are named in 58 instead of 71, and runs drop from 6.2 to 5.3. On today's small trains (2-5 pull requests) it is 34 minutes instead of 46.
- **A perfect guesser would save about twice that** (30 minutes to land, 3.0 runs). Most of the gap is multi-culprit trains and trains with many riders.
- **The file-match rule is not worth having.** Blaming the pull request whose diff touches the failing spec file finds a culprit in only 41% of top picks and is slower than halving overall.

Recommendation: worth building, as a narrow change. Test each suspect alone and halve the rest in the same round, capped at three suspects. When Haiku names nobody, halve as today. A suspect is still only named the culprit when its own run fails, so a wrong guess costs runs and time, never a false blame. Before shipping, fix the one clear weakness, flakes, by giving it each failing spec's recent history on other trains (below). Prompt optimization is the cheap next step after that. Fine-tuning and Jev are not worth it at this data size.

## Dataset

`dataset/cases.jsonl`, one line per failed train, 85 cases. Source: every "Train tests" run on a `train` or `train-fix-*` branch from 2026-12-09 00:38 to 2026-12-10 18:59 UTC (517 completed runs, `dataset/train-tests-runs.tsv`).

Each case has:

- `run`, `branch`, `created`, `base`: the failed run and the main commit its train was built on.
- `riders`: each pull request on the train, with its head, title, changed files (`git diff --name-status` from its merge base with `base`), commit subjects, and its `label`.
- `failing_tests`: each failing test's id (`file > describe > test`) and the first lines of its error, from the job logs. `failed_jobs` keeps the step that failed and vitest's summary lines.
- `kind`, `guilty`, `tier`, `evidence`: the ground truth, below.
- `heuristic`, `haiku`: each method's suspects, and Haiku's flake flag, confidence and one-line reason.

### How the cases and labels are built

1. **Riders.** A train head is a chain of `--no-ff` merges on main, each titled `Train: pull request #N` or `Fix train: pull request #N`. Walking the first-parent chain down to the first other commit gives the riders and their heads. Train PR bodies can't be used: each rebuild overwrites them.
2. **Cases.** A case is a failed run with two or more riders whose rider set isn't a subset of a failed run in the 6 hours before it. That drops fix trains that are halves of a failure already counted. 202 failed multi-rider runs give 85 cases.
3. **Rider labels**, from what happened to the same pull request at the same head afterwards:
   - `innocent`: passed in a later run.
   - `culprit`: failed alone in a later run and never passed at that head, or was the only unlabeled member of a later failed run whose other members are all innocent.
   - `flaky-blamed`: failed alone, then passed at the same head. Counted as innocent.
   - `unknown`: neither. Usually the agent pushed a new head before that head was tested alone.
4. **Case kind.** `culprit` when any rider is a culprit (64). `no-culprit` when every rider is innocent or flaky-blamed: the failure came from a flake or from main (5). `unresolved` otherwise (16), left out of the scores.
5. **Tier.** `confirmed` (34 of 64) when each culprit's own lone failure hit at least one spec file that failed on the train. `implied` otherwise.

Of 602 riders across the 85 cases: 253 innocent, 115 culprit, 14 flaky-blamed, 220 unknown.

### Rebuilding it from tf's local sync

Once issues (#2659) and Actions runs (#2688) sync into the tf folder and dirsql, the dataset is a few queries plus git:

- **runs**: `workflow = train-tests.yml`, `head_branch LIKE 'train%'`, conclusion `success` or `failure`, with `head_sha`, `created_at`, and failing tests with messages. #2688 plans to sync exactly these fields.
- **riders**: not in either sync. They come from git: the first-parent `Train:`/`Fix train:` merges under each `head_sha`. GitHub serves force-pushed train heads by sha (`git fetch origin <sha>`), but nothing promises it keeps them. If #2688 recorded each run's riders (pull request and head) when it syncs the run, the dataset would need no git at all.
- **diffs**: `git diff --name-status $(git merge-base head base) head` per rider.
- **labels**: steps 2-4 above. They need each run's riders and conclusion only.

The scripts in `scripts/` do this from `gh` and a blobless clone. Paths are hard-coded to `/tmp/claude/culprit-2564`. Order: `riders.py`, `truth.py`, `roots.py`, `fetchfails.py`, `diffs.py`, `label.py`, `guess.py`, `sim.py`, `score.py`.

## Scoring the guessers

Haiku (`claude -p --model haiku`, no tools, prompt in `scripts/guess.py`) sees only what tf has when the train fails: the failing tests with their first error lines (25 at most), vitest's summary, and each rider's title, commits and changed files. It answers with JSON: suspects in order, a flake/main flag, confidence and a reason. Prompts average 7 k characters, about 2 k tokens, so a guess costs well under a cent and takes seconds against a 32-minute run.

The heuristic suspects every rider whose diff touches a failing spec file.

Culprit cases (64; 34 confirmed):

| | top guess is a culprit | a culprit in suspects | every culprit in suspects | names nobody | accuses a known innocent | known innocents accused |
|---|---|---|---|---|---|---|
| Haiku, all | 70% | 86% | 58% | 3% | 33% | 23/249 (9%) |
| Haiku, confirmed | 82% | 94% | 82% | 6% | 35% | 13/115 (11%) |
| heuristic, all | 41% | 61% | 27% | 20% | 25% | 17/249 (7%) |
| heuristic, confirmed | 41% | 62% | 35% | 26% | 21% | 7/115 (6%) |
| random single pick | 38% | | | | | |

"Known innocent" excludes `unknown` riders. Counting them as innocent would put Haiku at 66% of cases accusing someone, but 55 of its 78 such accusations fall on unknown riders, many of which likely were culprits whose head changed before a lone run.

Flake or main cases (5), where the right answer is "no culprit": Haiku named a suspect in all 5 and set its flake flag in 1. The heuristic named nobody in 4, but only because no rider touched the failing spec. Five cases is too few to score; it shows the gap, not its size.

Full tables: `results/score.md`.

## Replaying the splits

`scripts/sim.py` replays each scored case (69) against an oracle: a run of a set of pull requests fails if the set holds a culprit, plus a flake rate per run. All fix trains started in a round run in parallel, and a round is 32 minutes. Strategies:

- **halve**: tf's `splitTrain` (sort ascending, first half gets the extra one), recursing on each failed half.
- **guess**: each suspect alone (up to 3; more go together as one train) plus the rest as one train, all at once. Any train that then fails is halved as tf does.
- **guess+hedge**: the same, but the rest is halved in the first round too when it has 4 or more members, so a missed culprit costs less.
- **haiku-top1**: only Haiku's first suspect.
- **oracle**: the true culprits as suspects. The ceiling.

Means per failed train, flake rate 0 (`results/summary-p0.md`):

| strategy | runs | last innocent lands (min) | mean innocent lands (min) | culprits named (min) |
|---|---|---|---|---|
| halve | 6.2 | 69 | 46 | 71 |
| heuristic | 6.0 | 70 | 49 | 72 |
| haiku | 5.3 | 60 | 44 | 64 |
| **haiku+hedge** | 5.3 | **54** | **39** | **58** |
| haiku-top1 | 5.9 | 71 | 52 | 75 |
| haiku-top1+hedge | 5.6 | 60 | 42 | 64 |
| oracle | 3.0 | 30 | 30 | 36 |

By train size, halve against haiku+hedge (`results/compare-p0.md`):

| riders | cases | runs | last innocent lands (min) | culprits named (min) |
|---|---|---|---|---|
| 2 | 15 | 2.0 / 2.0 | 32 / 32 | 23 / 23 |
| 3-4 | 25 | 3.5 / 3.3 | 42 / 35 | 52 / 42 |
| 5-9 | 16 | 6.0 / 5.4 | 80 / 60 | 84 / 62 |
| 10+ | 13 | 16.6 / 12.6 | 148 / 111 | 148 / 126 |

Two riders gain nothing: both strategies run each alone. The 14 cases since 04:00 UTC on 2026-12-10, when the suite became one ~30-minute job and trains got small: halving lands the last innocent in 46 minutes, haiku+hedge in 34, the oracle in 32.

**Cost of a wrong guess.** Haiku missed every culprit in 9 of 64 cases and missed at least one in 27. Then the rest train fails and halving starts a round late. Against halving, haiku+hedge was slower to land innocents in 4 of 69 cases, faster in 24, and spent more runs in 14 (fewer in 27). Plain haiku without the hedge was slower in 9. A suspect that is innocent costs one run, and it lands in the first round, so it is never slower for that pull request.

**Sensitivity.** A 5% flake rate per run changes no mean by more than a minute (`results/summary-p0.05.md`). Counting `unknown` riders as culprits instead of innocent (`results/summary-p0-unknown-guilty.md`): halving 63 min to land, haiku+hedge 52, oracle 27. The ranking holds.

## Caveats

- **The labels come from halving.** Culprits are what tf's splits named. A pull request named culprit because main was broken, with no flake on record, is labeled a culprit. The `confirmed` tier guards against that partly: there the culprit's lone run failed the same spec. Haiku scores higher on those.
- **Most cases are from one bad day.** 70 of 85 come from 2026-12-09 and the early hours of the 10th, when trains carried up to 33 pull requests, the suite ran in shards, and several pull requests often broke the same specs. Multi-culprit trains (29 of 64) are where halving and guessing both struggle. Today's trains are small, and there the gain is about 12 minutes per failed train.
- **The simulation is idealized.** Fix trains get runners at once, tf's one-minute tick and one start per tick (#2330) are ignored, main doesn't move, and no pull request pushes mid-split. Real splits take longer than these numbers. The comparison between strategies is fairer than the absolute minutes.
- **Interactions are modeled as one culprit.** A spec broken only by two pull requests together, as in "a new spec broken by another pull request that landed meanwhile", has its labels on whichever one failed alone.
- **Haiku ran once per case**, at default temperature. Expect a few points of run-to-run noise.
- **16 unresolved cases are left out.** Their riders were relabeled by pushes before any lone run.

## Doing better

Haiku's recall is good. Its weaknesses are naming suspects on flakes and main failures, and listing extra suspects. In order of cost:

1. **Give it the history it lacks. About a day; expected the largest gain on flakes.** For each failing spec, add whether it failed on other trains or fix trains in the last day, with which riders. A spec failing on three unrelated trains is a flake or main, and Haiku can say so. Also say which failing specs a rider added (the `A` status is there but easy to miss) and which source files each spec imports. #2688's synced runs make the history a single query.
2. **Prompt optimization with DSPy. A few hours and a few dollars.** Use these cases as the train and dev sets and the scores above as the metric: top-1 culprit, no innocent accused, "no culprit" on flakes. DSPy's MIPROv2 or GEPA (which rewrites the prompt from failure reflections) needs a few hundred Haiku calls at about 2 k tokens each, so under $5. Realistic gain on 69 cases: fewer extra suspects and a better flake flag, perhaps 5-10 points on top-1. Overfitting is the risk at this size, so hold out the newest cases.
3. **Jev, TypeSafe AI's "System 1" decision model. Not worth trying yet.** It returns a fixed structured answer, not generated text, and the vendor claims 70-500 ms latency and large cost cuts over an LLM ([overview](https://towardsdatascience.com/jev-vs-llms-when-ai-moves-from-generation-to-decision-making/), [comparison](https://arxiv.org/pdf/2610.06625)). Neither speed nor cost is the problem here: a Haiku guess takes seconds and costs under a cent, against a 32-minute run. Its answer here is also a variable subset of N pull requests, not a fixed label set. Its architecture isn't public, and independent results are single studies. Revisit only if it beats Haiku on this dataset, which the scripts can check.
4. **Fine-tuning. Not yet.** 69 scored cases is too few. At the rate of the last two days (85 cases in 42 hours) a few hundred cases take about a week, though fewer as trains get smaller. Haiku fine-tuning availability depends on the platform; a LoRA (low-rank adapter) on a small open model would work but needs GPU time and its own serving. The gain is uncertain while the labels are this noisy. Grow the dataset with #2659 and #2688 first, then compare against an optimized prompt.

Sources for Jev: [Towards Data Science](https://towardsdatascience.com/jev-vs-llms-when-ai-moves-from-generation-to-decision-making/), [JEV versus LLMs (arXiv 2610.06625)](https://arxiv.org/pdf/2610.06625), [LLM-as-Jev (arXiv 2610.02076)](https://arxiv.org/pdf/2610.02076), [Thoughtworks Radar: decision models](https://www.thoughtworks.com/radar/platforms/decision-models).
