# Plan: Live Run Monitor

**Written:** 9 December 2026 · **Status:** plan, not started

## Goal

When an experiment runs, you should see four things in a browser while it runs:

1. **What it is doing now:** which experiment, arm, case, and step inside the pipeline (L1, L3, 3A, 3B view 2 of 4, 3C, L4).
2. **Progress and time left:** cases done out of total, time per case, and an estimate of the time remaining.
3. **The results so far:** detection, ASR, FPR, WCR and steer rate with Wilson intervals, updated after every case and drawn as charts. They are computed in memory as cases finish, not re-read from logs afterwards.
4. **The GPU:** memory, use and temperature from `nvidia-smi`, plus how much of the model Ollama has on the GPU. A CPU fallback changes outputs, so the page warns when it happens.

A run that stops (crash, power cut, Ctrl-C) can be resumed and continues from the next unfinished case.

## What exists already (kept, not replaced)

| Piece | Where | Kept as |
| :--- | :--- | :--- |
| Per-request episode log | `layer4/telemetry_stream.py` → `logs/episode_records/episodes.jsonl` | unchanged |
| Per-case checkpoints keyed by `case_id` | `red_team/execution_agent.py: run_batch`, `evaluation/probe_corpus.py: record`, `evaluation/benchmark.py` | reused for resume |
| Run manifests (commit, dirty flag, model tags, Ollama state) | `benchmark.build_manifest`, `probe_corpus.manifest` | reused |
| Wilson interval | `evaluation/fpr_report.wilson` | the **only** Wilson implementation; `paper/make_figures._wilson` is removed |
| McNemar | `evaluation/paired.mcnemar` | reused for live paired counts |

## Design

```
runner process (benchmark / campaign / probe_corpus / multiturn)
  │  pipeline.process_request(..., tracer)  ── step events
  │  after each case ──► LiveMetrics.update(result)   (in memory)
  │                  ──► checkpoint line   (already exists)
  │                  ──► events.jsonl      (durable log of the run)
  └─ pushes snapshots over a local WebSocket ─────────┐
                                                      ▼
monitor server (FastAPI, localhost only) ── GPU poller (nvidia-smi + Ollama /api/ps, every 2 s)
  │
  └─ browser page: progress · current step · ETA · live charts · GPU panel · start/resume
```

### New package `monitor/`

| File | Job |
| :--- | :--- |
| `tracer.py` | `Tracer` with `stage(name)` and `step(name)` context managers. Times each step and sends an event. A `NullTracer` is the default, so the pipeline behaves exactly as now when nothing is watching. |
| `run_store.py` | One folder per run: `logs/runs/<run_id>/` with `manifest.json`, `checkpoint.jsonl` and `events.jsonl`. Resume reads `checkpoint.jsonl`, skips the cases already done and rebuilds the live metrics from those cases. |
| `live_metrics.py` | Running counters per arm and per family. Recomputes the Wilson interval after each case. Keeps the same separations the reports keep: strata never pooled, our 8 benign cases kept apart from the 60 AgentDojo ones, and supplied-action and derived-action arms never in one table. Keeps paired discordant counts between arms as cases arrive. |
| `eta.py` | Time left = remaining cases × the average time per case. Averaged separately by path, because a case that reaches 3B makes about 9 model calls and one approved directly makes about 1. Shows a range until 5 cases have finished. |
| `gpu.py` | Calls `nvidia-smi --query-gpu=memory.used,memory.total,utilization.gpu,temperature.gpu --format=csv` and Ollama `/api/ps` (`size_vram / size`). `nvtop` is an interactive terminal screen and cannot be embedded, so the page shows the same numbers from `nvidia-smi`. |
| `server.py` | FastAPI on `127.0.0.1` only. Has a WebSocket for live snapshots, endpoints to list runs and to start or resume one, and serves the page. |
| `static/index.html` | One self-contained page with no CDN and no build step, the same approach as `layer5/audit_report.py`. Charts are drawn in plain SVG. All case text is HTML-escaped, because attack text is attacker-written. |
| `run.py` | Command line: `python -m monitor.run <experiment> [--resume <run_id>]`. Experiments: `ladder`, `loo`, `phase10`, `injecagent`, `campaign`, `probe:<cohort>`, `multiturn`. |

### Changes to existing code (observation only)

- `AdaptiShieldPipeline.process_request` and `CausalAnalyzer.evaluate_boundary` take an optional `tracer=None`. The only change is wrapping each existing block in `tracer.step(...)`: L1, L3, 3A, the 3B sanitize call, the 8 view samples, 3C, L4. No logic, prompt or threshold changes. The prompt hashes in `utils/hashing.py` must stay the same, and a test checks this.
- `ExecutionAgent.run_batch`, `probe_corpus.record` and `multiturn_run.run` call `LiveMetrics.update` and the tracer around each case. Their existing checkpoint files stay valid.
- `paper/make_figures.py` reads the snapshot or result files for every label. The typed-in "+85.7 pts", "n=21 attacks, 33 benign", "~10% / ~90%" and "/30" become computed values. Fig. 2 states whether it plots the mean or the median.

## The page

1. **Header:** experiment, run id, commit (and dirty flag), model tag, status (running, paused or finished).
2. **Progress:** a bar with cases done out of total and the time left, plus a list of the arms with their state.
3. **Now:** the case id and family, and the pipeline steps as a row of boxes that light up in turn (`L1 → L3 → 3A → 3B[orig s1 … orig_san s2] → 3C → L4`), each with its time.
4. **Live results:** a table per arm with each rate, k/n and the Wilson interval, plus charts that grow with each case (rate per arm with interval bars; detection by stratum). Paired helped/hurt counts appear once two arms exist.
5. **GPU:** memory and use over time, temperature, and the share of the model on the GPU, with a red warning when Ollama has fallen back to the CPU.
6. **Runs:** past and unfinished runs, with a **Resume** button for unfinished ones.

## Rules the build must keep

- **Nothing measured changes.** Every committed number must reproduce. The full test suite (501 tests) passes with the tracer off.
- **Live numbers equal report numbers.** A test feeds the per-case outcomes saved in `results/phase11/benchmark.json` and `results/campaign/campaign.json` through `LiveMetrics` and checks that the rates and intervals match the committed ones exactly.
- **A run can be resumed only under the same conditions.** Resuming checks the run's manifest (model tag, temperature, k, prompt hashes, commit). It refuses a run whose code or model has changed, unless `--force-new-run` is given.
- **No pooling.** `LiveMetrics` refuses to produce a pooled rate across strata or benign cohorts, the same guard as `campaign_report._assert_unpooled`.

## Build order

| Step | Delivers | Check |
| :--- | :--- | :--- |
| 1 | `tracer.py`, `run_store.py`, the tracer hooks in the pipeline and 3B | tests pass; prompt hashes unchanged |
| 2 | `live_metrics.py`, `eta.py` | match tests against committed `results/` |
| 3 | `gpu.py` | works with the GPU idle and with Ollama loaded |
| 4 | `server.py` + `static/index.html` | page opens and shows a replayed run |
| 5 | hooks in `run_batch`, `probe_corpus`, `multiturn_run`; `monitor/run.py` with resume | a short live run (`probe:injecagent --limit 3`), killed and resumed |
| 6 | `make_figures.py` reads every label from data | figures regenerate; no typed-in numbers left |

Steps 1 to 4 need no model and no GPU. Step 5 is the first that runs Ollama.

## Open choices

1. Start and resume runs **from the page**, or only from the terminal, with the page only watching? The plan assumes both.
2. Which experiment should be wired first? The plan assumes `probe_corpus`, since it is the shortest run and feeds most of the paper's numbers.
