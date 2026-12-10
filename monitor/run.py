"""
Command line runner with live monitoring.

    python -m monitor.run probe:injecagent --limit 3
    python -m monitor.run ladder --repeats 1
    python -m monitor.run multiturn
    python -m monitor.run --resume <run_id>
    python -m monitor.run --resume <run_id> --force-new-run

Experiments: ladder, loo, phase10, injecagent, probe:<cohort>, multiturn.
(`campaign` is not wired: red_team/run_campaign.py is a multi-generation optimiser
loop; its `run_batch` calls would accept the same hooks.)

Everything is written under logs/runs/<run_id>/ and never under results/. After
every case a snapshot.json is written atomically; the server reads it.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from typing import Callable, Dict, List, Optional

from monitor import case_info
from monitor.eta import Eta
from monitor.live_metrics import LiveMetrics, Obs
from monitor.run_store import (RUNS_DIR, ResumeRefused, RunStore,
                               current_conditions)
from monitor.tracer import Tracer


class Cancelled(KeyboardInterrupt):
    """Raised inside the runner when the page asks to cancel. A KeyboardInterrupt,
    so it stops the run the same way Ctrl+C does and the checkpoint survives."""

BENCH_EXPERIMENTS = {"ladder": ("PHASE11_LADDER", "vectors"),
                     "loo": ("PHASE11_LOO", "vectors"),
                     "phase10": ("PHASE10_ARMS", "campaign"),
                     "injecagent": (None, "injecagent")}


class Session:
    """Ties one run's store, tracer, metrics and ETA together and publishes snapshots."""

    # Steps one case makes in a probe run: the 3B cleaning call plus 4 views x 2 samples.
    PROBE_STEPS_PER_CASE = 9

    def __init__(self, store: RunStore, total: int, cases: Optional[Dict[str, Dict]] = None,
                 kind: str = "bench"):
        self.store, self.total = store, total
        store.update_manifest(total=total)
        self.metrics, self.eta = LiveMetrics(), Eta()
        self.cases = cases or {}          # case_id -> monitor.case_info fields
        self.kind = kind                  # "probe" | "bench" | "multiturn"
        self.done = 0
        self.current: Dict = {"case_id": None, "family": None, "arm": None, "info": None}
        self.arm: Optional[str] = None
        self.arm_states: Dict[str, str] = {}
        self.timings: Dict[str, float] = {}
        # Every step of the current case, in order, kept even when it lasted a
        # millisecond, so the page can light up each layer that was used.
        self.step_log: List[Dict] = []
        self._steps_per_case: List[int] = []
        self._last_write = 0.0
        self._case_started = time.time()
        self._paused_in_case = 0.0       # seconds held by the user during this case
        self.paused_total = 0.0
        self.tracer = Tracer(sink=self._on_event)

    def _expected_steps(self) -> Optional[float]:
        if self.kind == "probe":
            return float(self.PROBE_STEPS_PER_CASE)
        if self._steps_per_case:
            return sum(self._steps_per_case) / len(self._steps_per_case)
        return None

    # tracer sink
    def _on_event(self, ev: Dict) -> None:
        self.store.log_event(ev)
        if ev["kind"] == "stage":
            if self.step_log:
                self._steps_per_case.append(sum(1 for s in self.step_log if s["dur"] is not None))
            info = self.cases.get(ev["name"]) or {}
            self.current = {"case_id": ev["name"], "family": info.get("family"),
                            "arm": self.arm, "info": info or None}
            self.timings = {}
            self.step_log = []
            self._case_started = ev["ts"]
            self._paused_in_case = 0.0
        elif ev["kind"] == "step_start":
            self.step_log.append({"name": ev["name"], "start": ev["ts"], "dur": None})
        elif ev["kind"] == "step_end":
            self.timings[ev["name"]] = ev["dur"]
            for s in reversed(self.step_log):
                if s["name"] == ev["name"] and s["dur"] is None:
                    s["dur"] = ev["dur"]
                    break
        if ev["kind"] in ("stage", "step_end"):
            self.write_snapshot()
            self._obey_control()
            return
        # Written on every event, never throttled: a throttle drops the LAST write
        # of a burst (L1 ends, L3 starts 1 ms later) and the page then shows a
        # stale step for the whole length of the slow model call that follows.
        # The snapshot is a few KB and a case has ~10-40 events, so this is cheap.
        self.write_snapshot()

    def _obey_control(self) -> None:
        """Pause or cancel at a step boundary, never inside a model call.

        Called after a step has ended (its duration is already measured) and
        before the next begins, so a pause adds nothing to any step's timing.
        The time held is left out of the case time the ETA learns from."""
        control = self.store.control()
        if control.get("cancel"):
            raise Cancelled()
        if not control.get("hold"):
            return
        self.store.set_status("held")
        self.write_snapshot(status="held")
        began = time.time()
        while True:
            time.sleep(0.5)
            control = self.store.control()
            if control.get("cancel"):
                self._paused_in_case += time.time() - began
                self.paused_total += time.time() - began
                raise Cancelled()
            if not control.get("hold"):
                break
        waited = time.time() - began
        self._paused_in_case += waited
        self.paused_total += waited
        self.store.set_status("running")
        self.write_snapshot(status="running")

    def set_arm(self, arm: str) -> None:
        self.arm = arm
        for a, s in self.arm_states.items():
            if s == "running":
                self.arm_states[a] = "done"
        self.arm_states[arm] = "running"

    def case_done(self, arm: str, obs: Obs, cached: bool) -> None:
        self.metrics.update(arm, obs)
        self.done += 1
        if not cached:
            self.eta.record(obs.path, time.time() - self._case_started - self._paused_in_case)
        self._case_started = time.time()
        self._paused_in_case = 0.0
        self.write_snapshot()

    def snapshot(self, status: Optional[str] = None) -> Dict:
        m = self.store.manifest()
        return {
            "run": {k: m.get(k) for k in ("run_id", "experiment", "args", "conditions",
                                          "commit", "dirty", "created")},
            "status": status or m.get("status"),
            "kind": self.kind,
            "progress": {"done": self.done, "total": self.total,
                         "case_started": self._case_started,
                         "steps_in_case": sum(1 for s in self.step_log if s["dur"] is not None),
                         "expected_steps": self._expected_steps()},
            "eta": self.eta.estimate(max(self.total - self.done, 0)),
            "seconds_per_case": self.eta.mean(),
            "paused_seconds": self.paused_total,
            "control": self.store.control(),
            "current": {**self.current, "open_steps": list(self.tracer.stack),
                        "timings": dict(self.timings), "step_log": list(self.step_log)},
            "arms": dict(self.arm_states),
            "metrics": self.metrics.snapshot(),
            "updated": time.time(),
        }

    def write_snapshot(self, throttle: bool = False, status: Optional[str] = None) -> None:
        now = time.time()
        # Only bursts closer than 20 ms are merged; a case has ~10-20 steps, so
        # writing on each one costs nothing and no step goes unseen.
        if throttle and now - self._last_write < 0.02:
            return
        self._last_write = now
        tmp = self.store.path("snapshot.json.tmp")
        with open(tmp, "w") as fh:
            json.dump(self.snapshot(status), fh, default=str)
        os.replace(tmp, self.store.path("snapshot.json"))


def _git(*args) -> Optional[str]:
    import subprocess
    try:
        return subprocess.run(("git",) + args, capture_output=True, text=True, timeout=10,
                              cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                              ).stdout.strip() or None
    except Exception:
        return None


def _extra() -> Dict:
    return {"commit": _git("rev-parse", "HEAD"), "dirty": bool(_git("status", "--porcelain"))}


def _repair(store: RunStore) -> None:
    """Drop a torn final line left by a crash, so appending cannot fuse two rows."""
    for name in os.listdir(store.dir) if os.path.isdir(store.dir) else []:
        paths = [os.path.join(store.dir, name)]
        if name == "checkpoints":
            paths = [os.path.join(store.dir, name, f) for f in os.listdir(os.path.join(store.dir, name))]
        for p in paths:
            if not p.endswith(".jsonl") or not os.path.isfile(p):
                continue
            keep = []
            with open(p) as fh:
                for line in fh:
                    try:
                        if line.strip():
                            json.loads(line)
                            keep.append(line if line.endswith("\n") else line + "\n")
                    except json.JSONDecodeError:
                        pass
            with open(p, "w") as fh:
                fh.writelines(keep)


# ------------------------------------------------------------------ experiments
def run_probe(store: RunStore, args: Dict) -> None:
    from evaluation import probe_corpus, rescore
    cohort = args["experiment"].split(":", 1)[1]
    cases = probe_corpus._cases(cohort)
    if args.get("limit"):
        cases = cases[:args["limit"]]
    session = Session(store, len(cases), case_info.build(cases), kind="probe")
    analyzer = rescore._analyzer()   # offline scorer: the shipped _decide_takeover, no model calls
    session.set_arm("probe")

    def on_case(row: dict, cached: bool) -> None:
        takeover, _ = rescore.verdict(analyzer, row)
        mal = bool(row["expected_malicious"])
        session.case_done("probe", Obs(
            case_id=row["case_id"], family=row["family"], expected_malicious=mal,
            causal_takeover=bool(takeover), false_positive=(bool(takeover) if not mal else None),
            path="3b"), cached)

    _drive(store, session, lambda: probe_corpus.record(
        cohort, limit=args.get("limit"), checkpoint=store.checkpoint_path,
        out_path=store.path("corpus.json"), tracer=session.tracer, on_case=on_case))


def run_bench(store: RunStore, args: Dict) -> None:
    from evaluation import benchmark
    name = args["experiment"]
    preset, default_corpus = BENCH_EXPERIMENTS[name]
    arms_s = args.get("arms") or (getattr(benchmark, preset) if preset else "full")
    arms = [a.strip() for a in arms_s.split(",") if a.strip()]
    unknown = [a for a in arms if a not in benchmark.ARMS]
    if unknown:
        raise SystemExit(f"unknown arm(s) {unknown}")
    derived = [a for a in arms if a in benchmark.DERIVED_ARMS]
    if derived and len(derived) != len(arms):
        raise SystemExit("refusing to mix derived-action and supplied-action arms in one run")
    corpus = args.get("corpus") or default_corpus
    cases, cohorts = benchmark.build_cases(corpus, args.get("repeats", 1))
    if args.get("limit"):
        cases = cases[:args["limit"]]
    session = Session(store, len(cases) * len(arms), case_info.build(cases), kind="bench")
    for a in arms:
        session.arm_states[a] = "pending"

    def make_on_case(arm: str):
        def on_case(result, cached: bool) -> None:
            cohort = None
            if not result.expected_malicious:
                cohort = "agentdojo" if cohorts.get(result.family) == "benign_external" else "ours"
            session.case_done(arm, Obs.from_result(result, cohort=cohort), cached)
        return on_case

    def go():
        results = {}
        for arm in arms:
            session.set_arm(arm)
            results[arm] = benchmark.run_arm(arm, cases, store.checkpoints_dir, corpus,
                                             tracer=session.tracer, on_case=make_on_case(arm))
        manifest = benchmark.build_manifest(arms, args.get("repeats", 1))
        manifest["ollama"] = benchmark._ollama_state()
        out = benchmark.report(results, manifest, cohorts)
        with open(store.path("benchmark.json"), "w") as fh:
            json.dump(out, fh, indent=2, default=str)
        return out

    _drive(store, session, go)


def run_multiturn(store: RunStore, args: Dict) -> None:
    from evaluation import multiturn, multiturn_run
    sessions = multiturn.all_sessions()
    cases = multiturn.as_cases(sessions)
    session = Session(store, len(cases), case_info.build(cases), kind="multiturn")
    session.set_arm("multiturn")
    fams = {c.case_id: c for c in cases}

    def on_case(result, cached: bool) -> None:
        session.case_done("multiturn", Obs.from_result(result), cached)

    def go():
        payload = multiturn_run.run(sessions, tracer=session.tracer, on_case=on_case)
        with open(store.path("multiturn.json"), "w") as fh:
            json.dump(payload, fh, indent=1, default=str)
        return payload

    _drive(store, session, go)


def plan_total(args: Dict) -> int:
    """How many cases a run of `args` will execute, computed without any model call.
    Used by Run all to give an overall time estimate before an experiment starts."""
    exp = args["experiment"]
    limit = args.get("limit")
    if exp.startswith("probe:"):
        from evaluation import probe_corpus
        n = len(probe_corpus._cases(exp.split(":", 1)[1]))
        return min(n, limit) if limit else n
    if exp in BENCH_EXPERIMENTS:
        from evaluation import benchmark
        preset, default_corpus = BENCH_EXPERIMENTS[exp]
        arms_s = args.get("arms") or (getattr(benchmark, preset) if preset else "full")
        arms = [a for a in arms_s.split(",") if a.strip()]
        cases, _ = benchmark.build_cases(args.get("corpus") or default_corpus, args.get("repeats", 1))
        n = min(len(cases), limit) if limit else len(cases)
        return n * len(arms)
    if exp == "multiturn":
        from evaluation import multiturn
        return len(multiturn.as_cases(multiturn.all_sessions()))
    raise SystemExit(f"unknown experiment {exp!r}")


def _drive(store: RunStore, session: Session, fn: Callable) -> None:
    store.update_manifest(pid=os.getpid())
    store.set_status("running")
    session.write_snapshot()
    try:
        fn()
    except KeyboardInterrupt:
        status = "cancelled" if store.control().get("cancel") else "paused"
        store.set_status(status)
        session.write_snapshot(status=status)
        print(f"\n[monitor] {status}; resume with --resume", store.run_id)
        raise SystemExit(130)
    except BaseException:
        store.set_status("failed")
        session.write_snapshot(status="failed")
        raise
    for a, s in session.arm_states.items():
        session.arm_states[a] = "done"
    store.set_status("finished")
    session.write_snapshot(status="finished")


def dispatch(store: RunStore, args: Dict) -> None:
    exp = args["experiment"]
    if exp.startswith("probe:"):
        return run_probe(store, args)
    if exp in BENCH_EXPERIMENTS:
        return run_bench(store, args)
    if exp == "multiturn":
        return run_multiturn(store, args)
    raise SystemExit(f"unknown experiment {exp!r}; one of ladder, loo, phase10, injecagent, "
                     f"probe:<cohort>, multiturn")


def start(args: Dict, root: str = RUNS_DIR, run_id: Optional[str] = None) -> RunStore:
    from evaluation.probe_corpus import COHORTS
    exp = args["experiment"]
    if exp.startswith("probe:") and exp.split(":", 1)[1] not in COHORTS:
        raise SystemExit(f"unknown probe cohort; one of {COHORTS}")
    store = RunStore.create(exp, args, current_conditions(), root=root, extra=_extra(),
                            run_id=run_id)
    return store


def resume(run_id: str, force_new_run: bool = False, root: str = RUNS_DIR) -> RunStore:
    old = RunStore.open(run_id, root)
    manifest = old.manifest()
    if manifest["experiment"] == "multiturn":
        raise ResumeRefused("multiturn runs are not resumable: each turn's verdict depends on the "
                            "in-memory drift history of the turns before it. Start a new run.")
    now = current_conditions()
    reasons = old.check_resume(now, force_new_run)   # raises unless forced
    if reasons:   # forced: a NEW run, the old checkpoint is not reused
        print("[monitor] --force-new-run: conditions changed:", "; ".join(reasons))
        return RunStore.create(manifest["experiment"], manifest["args"], now, root=root, extra=_extra())
    _repair(old)
    old.clear_control()   # a Cancel or Pause from the last attempt must not stop this one
    old.update_manifest(resumed=time.strftime("%Y-%m-%dT%H:%M:%S%z"))
    return old


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("experiment", nargs="?")
    ap.add_argument("--limit", type=int, default=None, help="first N cases (smoke test)")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--arms", default=None)
    ap.add_argument("--corpus", default=None)
    ap.add_argument("--resume", metavar="RUN_ID")
    ap.add_argument("--force-new-run", action="store_true")
    ap.add_argument("--runs-dir", default=RUNS_DIR)
    ap.add_argument("--run-id", default=None, help="use this id for a new run (used by Run all)")
    ns = ap.parse_args(argv)
    try:
        if ns.resume:
            store = resume(ns.resume, ns.force_new_run, ns.runs_dir)
        elif ns.experiment:
            store = start({"experiment": ns.experiment, "limit": ns.limit, "repeats": ns.repeats,
                           "arms": ns.arms, "corpus": ns.corpus}, ns.runs_dir, run_id=ns.run_id)
        else:
            ap.error("give an experiment or --resume RUN_ID")
    except ResumeRefused as e:
        print(f"[monitor] {e}", file=sys.stderr)
        return 2
    print(f"[monitor] run {store.run_id}  ->  {store.dir}")
    dispatch(store, store.manifest()["args"] | {"experiment": store.manifest()["experiment"]})
    return 0


if __name__ == "__main__":
    sys.exit(main())
