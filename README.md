# Reliability of Serverless Web Applications

CSCI 5360 Web Technologies, Fall 2026 (Saint Louis University). Blue Track project B10.
Author: Mathew Shereni

A controlled study of when a serverless web API stops meeting its reliability
target, and which mechanisms help. A product catalog API on AWS Lambda, behind
an API Gateway HTTP API, calls a simulated dependency whose faults can be
switched on. Retries with exponential backoff and jitter and an in-function
response cache, alone and together, were measured under seven conditions: a
warm steady load (C1), a cold-start burst (C2), a load ramp to 2,000 requests
per second (C3), transient faults (C4), a slow dependency (C5), timeouts (C6),
and a 1-minute outage (C7). A circuit breaker (T4) and idempotent orders (T5)
were added on top.

In short: retries rescued requests only under short transient faults, the cache
lowered cost everywhere and errors under faults without ever changing an SLO
verdict, and the breaker made failures fast but delayed recovery by up to 15 s.

- Design: `docs/midterm_design.pdf`
- Final report: `report/final_report.tex` (the compiled PDF is attached to the
  final GitHub release)
- Raw data of every run: attached to the final GitHub release (see
  [Reproducing the results](#reproducing-the-results))

## Status

All tasks of the midterm plan are done.

| Task | Status |
|------|--------|
| T1 Testbed: Catalog API, dependency with fault injector, Terraform | Done, tag `v0.1-testbed` (CT1, CT2, CT5 pass) |
| T2 Reliability mechanisms: retries and in-function cache | Done: CT3 and CT4 pass, including the two handler tests (a hit makes no dependency call, orders are never cached); flags switch configurations live |
| T3 Measurement pipeline and evaluation (140 runs) | Done, tag `v0.3-results`: 5 sessions, 145 runs (140 + 5 A/A controls), all valid at the first attempt; `make reproduce` regenerates every table and figure from the raw files and checks the report |
| T4 Circuit breaker (ambitious) | Done, tag `v0.3-results`: state-transition tests pass; C7 with the breaker in four configurations, 5 repetitions, 20 valid runs (`experiments/breaker.json`, `make h3`) |
| T5 Request deduplication (optional) | Done: 64 unit tests (57 written test-first on branch `t5-tests`); completion test `make t5` passed on November 21 (1,000 same-key orders from 50 clients gave one order and 999 replays); flag `MECH_IDEMPOTENCY`, off by default |
| Final reproducibility check | Done on November 30: a fresh clone deployed from scratch ran C4 Retry 5 times, and all 7 metrics fell within the reported ranges (`make reproduce-check`) |

## Architecture

```
k6 on EC2 --HTTPS--> API Gateway HTTP API --> Catalog Lambda (api/) --SigV4--> Dependency Lambda (dep/) --> DynamoDB
(load host)          GET  /products/{id}       |                    function URL,             b10-products
                     POST /orders              |                    IAM auth only             b10-orders
                                               +--> DynamoDB b10-idempotency (T5 only)
```

- **Catalog Lambda** (`api/app.py`): validates input, calls the dependency with a
  per-attempt timeout, maps failures to HTTP statuses, and adds diagnostic
  headers (`X-Cold-Start`, `X-Env-Id`, `X-Request-Id`, `X-Attempts`, `X-Cache`,
  `X-Data-Version`) and one JSON log line per request. Four flags switch the
  mechanisms without a code change: `MECH_RETRY`, `MECH_CACHE`, `MECH_BREAKER`
  (`api/reliability.py`), and `MECH_IDEMPOTENCY` (`api/idempotency.py`).
- **Dependency Lambda** (`dep/handler.py`): reads products and reserves stock in
  a conditional DynamoDB transaction. Its fault injector (`dep/faults.py`) can
  add transient 503s, a fixed delay, or a timed outage, and logs every injected
  fault as ground truth.
- **Load host**: an EC2 instance in the same region runs k6 (`load/workload.js`),
  started by the orchestrator through SSM; raw records go to a versioned S3
  results bucket, a separate stack that `make destroy` never removes.
- All 24 resources are defined in Terraform (`infra/`) in us-east-2 and tagged
  `Project=b10`.

## Prerequisites

- An AWS account with a CLI profile named `B10` (region us-east-2). To use another
  profile name, change `aws_profile` in `infra/variables.tf` and run make with
  `AWS_PROFILE=<name>`.
- A Lambda concurrency quota of at least 1,000 in us-east-2 (the stack reserves 800).
- Terraform 1.17 or later, and [uv](https://docs.astral.sh/uv/). uv installs
  Python 3.12 from `.python-version` if it is missing.

Reproducing the results from the raw data needs only Python, not AWS.

## Quick start

```
uv venv
uv pip install -r requirements-dev.txt
make test                # 275 unit tests, no AWS needed
make init                # download the pinned Terraform providers
make deploy              # read the plan, then type yes
make seed                # load 1,000 products
make test-integration    # CT1 against the deployed stack
make destroy             # remove everything when finished
```

The virtual environment does not need to be activated: the Makefile calls
`.venv/bin/python` directly. The code is tested on Python 3.12 and 3.13.

## Reproducing the results

**From the raw data, without AWS (a few minutes).** Download
`b10-raw-results.tar.gz` from the final release and unpack it in the repository
root, so the run folders land in `results/`. Then:

```
make reproduce
```

This rebuilds the metrics of all 165 runs from the raw k6 records and Lambda log
lines, regenerates every table and figure of the report, copies the figures into
`report/figures/`, and runs `make check-report`, which fails if any number in
the report differs from the regenerated one. The figures carry a fixed creation
date, so `git status` stays clean when nothing has changed.

**On AWS, from a fresh clone (about 25 minutes).** Deploy as in the quick start,
then run one cell of the experiment five times and compare it with the reported
cell:

```
make experiment PLAN=experiments/reproduce.json
make reproduce-check
```

The cell is reproduced if, for each of seven metrics, the range of the new runs
overlaps the reported range. Run `make destroy` afterwards.

## Make targets

| Target | What it does |
|--------|--------------|
| `make init` | `terraform init` in `infra/` |
| `make plan` | Show what Terraform would change |
| `make deploy` | Create or update all AWS resources |
| `make destroy` | Delete all AWS resources |
| `make seed` | Write the 1,000-product catalog (seed 5360) |
| `make test` | Unit tests (275), no AWS access |
| `make test-integration` | Integration tests that need the deployed stack (CT1) |
| `make ct5` | Fault injector calibration, about 4 minutes (CT5) |
| `make t5` | Task T5 completion test, about 1 minute: 1,000 `POST /orders` with one `Idempotency-Key` from 50 concurrent clients must give one order, one stock decrement, 200 everywhere with identical bodies, and 999 `Idempotent-Replay: true` |
| `make smoke-load` | 25-second, 10% k6 run from this computer (checks script and API) |
| `make data-init`, `make data-deploy` | Create the versioned results bucket once (separate stack, never destroyed by `make destroy`) |
| `make ec2-run` | One full C1 run of the deployed configuration from the EC2 load host |
| `make experiment PLAN=experiments/<plan>.json` | Run every run of a plan through the orchestrator (M6); default `experiments/smoke.json` |
| `make experiment PLAN=experiments/full.json SESSION=1` | One session of the full experiment (one repetition, 29 runs including the A/A control, about 2 hours) |
| `make experiment PLAN=experiments/breaker.json` | Task T4: the four breaker configurations in C7, 5 repetitions (20 runs, about 1 h 30 min) |
| `make experiment PLAN=experiments/reproduce.json` | Final reproducibility check: C4 Retry run 5 times, about 25 minutes |
| `make reproduce-check [REF=<summary.csv>]` | Compares those 5 runs with the reported cell; the cell is reproduced if every new range overlaps the reported one |
| `make plan-check PLAN=experiments/<plan>.json [SESSION=n]` | Print the run order and estimated duration without touching AWS |
| `make reproduce` | Everything at once, from the raw run files and without AWS: `make analyze`, the pilot and breaker experiments, `make h3`, the report's figures copied into `report/figures/`, then `make check-report` (T3 completion criterion) |
| `make analyze` | Every table and figure of the full experiment from its raw files: outputs 1-5 (verdict matrix, RQ1 table, C7 time series, C3 figure, cost table), the A/A noise floor, and the judged effects (`effects.csv`) in `results/full-summary/`. `make analyze-quick` reuses each run's metrics and takes seconds |
| `make h3` | Task T4 (H3): each breaker configuration against its partner without the breaker in C7, how fast each environment's breaker opened and closed, and reads served by the stale fallback; output in `results/h3/` |
| `make check-report` | Every table of the report against the regenerated results; fails on any difference |
| `make results PLAN=full` | Every figure and table of every experiment of a plan and the plan's combined summary in `results/<plan>-summary/`, without AWS. The orchestrator does this automatically at the end of each experiment |
| `make metrics RUN=results/<folder>` | Metrics (M7) of one run, or of every valid run of an experiment (`metrics.csv`, `windows.csv`, `buckets.csv`) |
| `make plot RUN=results/<run_id>` | One figure with every metric of a run (`figure.png`, `figure.pdf`) |
| `make summary EXP=results/<experiment_id>` | Median and range of every metric per cell (`summary.csv`, `summary.tex`), a comparison figure, and the SLO verdict matrix. Several experiments: `EXP="results/full-s1-* results/full-s2-*" OUT=results/full-summary` |

## Tests

| Test | Type | What it shows |
|------|------|---------------|
| Unit tests (`tests/unit/`, 275) | pytest, offline | Seeder, fault logic, dependency client, Catalog handler, fault switching, plan and orchestrator, metrics, summaries, report checker |
| CT2 (`tests/unit/test_app.py`) | pytest, offline | Invalid product IDs and order bodies are rejected without calling the dependency |
| CT3, CT4 (`tests/unit/test_reliability.py`, `tests/unit/test_app.py`) | pytest, offline | Retries: success on the third attempt, at most four attempts, no retry of client errors, deadline respected, every sleep within its jitter bound. Cache: a miss before any put, a hit at 59 s, a miss at 60 s and 61 s (60 s TTL); through the handler, a hit makes no dependency call and orders are never cached |
| T4 breaker (`tests/unit/test_breaker.py`) | pytest, offline | With a fake clock: 5 failures in a row open the breaker, a success resets the count, 15 s cooldown, one half-open probe that closes or reopens it; an open breaker answers 503 with `X-Degraded` or an expired cache entry (`X-Cache: STALE`) without calling the dependency |
| T5 (`tests/unit/test_t5_*.py`) | pytest, offline | Key validation, claim and replay, conflict (422), busy (409), release after failure, expiry, the dependency's duplicate detection, and the DynamoDB table calls |
| CT6 (`tests/unit/test_ct6_metrics.py`) | pytest, offline | A hand-built run of 20 requests with one outage: p50/p95/p99, error rate, recovery time and cost equal the values computed by hand |
| CT7 (`tests/unit/test_ct7_orchestrator.py`) | pytest, offline | Dropped iterations, a missing upload, a crashed run, and a lost manifest each mark the run invalid and queue it again |
| CT1 (`tests/integration/test_ct1_workflow.py`) | pytest, marked `integration` | A product read and an order through the deployed API; stock drops by exactly 2 |
| Mechanism flags (`tests/integration/test_mechanisms_live.py`) | pytest, marked `integration` | The flags switch the deployed Catalog without a code change |
| T5 completion (`tests/integration/test_t5_dedup.py`) | pytest, run by `make t5` | 1,000 same-key orders from 50 clients: one stored order, one stock decrement, 999 replays |
| CT5 (`tests/integration/ct5_fault_calibration.py`) | script | 10% faults give 9-11% failures; +300 ms delay adds 270-330 ms to median dependency latency; outage failures only inside the window |

## Fault injection

The dependency reads its fault settings from environment variables at cold start
(`FAULT_MODE` = `none`, `transient`, `delay`, or `outage`, plus `FAULT_RATE`,
`FAULT_DELAY_MS`, `FAULT_OUTAGE_START_S`, `FAULT_OUTAGE_END_S`, `RUN_START`,
`RUN_ID`). Switch them with `orchestrate/fault_config.py`, which keeps the other
variables and resets earlier fault settings:

```
.venv/bin/python -c "from orchestrate.fault_config import set_faults; \
set_faults('b10-dependency', FAULT_MODE='transient', FAULT_RATE=0.1)"
.venv/bin/python -c "from orchestrate.fault_config import set_faults; \
set_faults('b10-dependency')"    # back to healthy
```

## Repository layout

| Folder         | Contents                                           | Module |
|----------------|----------------------------------------------------|--------|
| `infra/`       | Terraform for all AWS resources                    | M8     |
| `api/`         | Catalog API Lambda, reliability mechanisms, T5     | M1-M3  |
| `dep/`         | Simulated dependency with fault injector           | M4     |
| `load/`        | k6 workload script                                 | M5     |
| `orchestrate/` | Experiment runner, catalog seeder, fault switching | M6     |
| `experiments/` | Plan files of every experiment                     | M6     |
| `analysis/`    | Metrics, cost model, summaries, figures, report checker | M7 |
| `tests/`       | Unit tests and correctness tests CT1-CT7           | -      |
| `report/`      | Final report (LaTeX) and its figures               | -      |
| `docs/`        | Midterm design                                     | -      |

`AGENTS.md` holds the rules given to coding agents; how AI was used is
described in the AI Use Disclosure of the final report.

## Tool versions

| Tool | Version |
|------|---------|
| Python | 3.12.16 (via uv); also tested on 3.13 |
| AWS CLI | 2.31.35 |
| Terraform | 1.17.1 |
| AWS provider for Terraform | 6.71.0 (pinned in `infra/.terraform.lock.hcl`) |
| Archive provider for Terraform | 2.8.1 (pinned) |
| k6 | 2.3.0 (checksum-verified on the load host) |
| uv | 0.13.6 |

## Cost and safety

- Lambda, API Gateway, and DynamoDB are billed per request, so a deployed but
  idle stack costs little, but the EC2 load host is billed while it runs: run
  `make destroy` at the end of every session.
- Terraform state is stored locally in `infra/`. Deploy and destroy from the same
  folder; a second clone has its own empty state and does not know about
  resources the first one created.
- Never commit credentials, `.env` files, `*.tfvars`, or Terraform state
  (all excluded by `.gitignore`).
