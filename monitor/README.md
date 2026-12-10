# Live run monitor

Observation only. It times the existing pipeline steps and shows results as cases finish. It changes no prompt, threshold, score or decision (a test pins `utils.hashing.prompt_fingerprints()`).

## Easiest: the script

```
./run-monitor.sh               # start the page if needed and open it in the browser
./run-monitor.sh all           # ... and run every experiment, one after another
./run-monitor.sh all 3         # ... first 3 cases of each (a quick check, not usable numbers)
./run-monitor.sh run ladder    # ... one experiment
./run-monitor.sh stop          # stop the page (experiments keep running)
```

## On the page

- **Run all experiments**: the eight experiments in order, with the settings of the committed
  runs in `results/` (`monitor/suite.py`, `SUITE`). One overall progress bar and time left; the
  time left starts as a first guess and uses measured times once cases have been timed.
- **Pause** holds at the next step boundary (a few seconds), never inside a model call.
  **Play** continues. Time paused is not counted in any step time or in the time left.
- **Cancel** stops now. Finished cases stay in the checkpoint; **Resume** continues from them
  (the case that was in flight is redone).
- Only one experiment at a time: starting a second one is refused, because two runs on the
  4 GB card push the model onto the CPU and change its answers.

Run statuses: `running`, `held` (paused by you), `interrupted` (the process died),
`paused` (Ctrl+C), `cancelled`, `finished`, `failed`. All but `finished` can be resumed.
Run-all jobs live in `logs/suites/<suite_id>/suite.json`; `python -m monitor.suite --resume <id>`
continues one from the terminal.

## Run it by hand

```
./venv/bin/python -m monitor.server              # then open http://127.0.0.1:8765   (--port to change)
./venv/bin/python -m monitor.run probe:injecagent --limit 3
./venv/bin/python -m monitor.run --resume <run_id>
./venv/bin/python -m monitor.run --resume <run_id> --force-new-run
```

The server binds 127.0.0.1 only. The page can start and resume runs (it launches `monitor.run` as a separate process) and watch any run; closing the page never stops a run.

Experiments: `ladder`, `loo`, `phase10`, `injecagent` (benchmark `run_batch` path), `probe:<cohort>` (`injecagent`, `agentdojo_benign`, `agentdojo_attacks`), `multiturn`. `campaign` (the optimiser loop in `red_team/run_campaign.py`) is not wired.

## Where things go

Everything is under `logs/runs/<run_id>/`: `manifest.json`, `checkpoint.jsonl` (probe) or `checkpoints/<arm>.jsonl` (benchmark), `events.jsonl`, `snapshot.json` (written after every case; the server reads it), and the run's own output (`corpus.json`, `benchmark.json`). A monitored run never writes under `results/`.

## Resume

Skips finished cases (keyed by `case_id`) and rebuilds live metrics from them. It refuses if the model tag, temperature, k_samples or prompt fingerprints changed since the run started; `--force-new-run` starts a fresh run instead. The commit is recorded and shown but is not a refusal key. `multiturn` is not resumable (each turn depends on in-memory drift history).

## Integrity rules kept

- Wilson comes from `evaluation.fpr_report.wilson`; paired counts from `evaluation.paired.mcnemar`.
- Strata and the two benign cohorts (ours n=8, agentdojo n=60) are never pooled; derived-action and supplied-action arms get separate tables and are never paired. `LiveMetrics.pooled_rate()` exists only to refuse.
- Tests: `tests/test_monitor.py` (parity against committed `results/`, no model or GPU needed).
