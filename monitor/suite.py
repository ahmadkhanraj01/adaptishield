"""
Run all: every experiment, one after another, as one resumable job.

    python -m monitor.suite                     start all experiments
    python -m monitor.suite --limit 3           first 3 cases of each (a quick check)
    python -m monitor.suite --resume <suite_id> continue a stopped suite

One experiment runs at a time, because the 4 GB card holds one model and two runs
at once push it onto the CPU, which changes its answers.

Each experiment is a normal monitored run (`monitor.run`) with its own folder under
logs/runs/, so it can be watched, paused and resumed like any other. The suite only
keeps the list, in logs/suites/<suite_id>/suite.json, and moves to the next item
when one finishes. Settings match the committed runs in results/ (see SUITE).

Stopping: Cancel on the page cancels the current run and the suite. Resume continues
the unfinished run from its checkpoint, then the rest of the list.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import uuid
from typing import Dict, List, Optional

from monitor import run_store

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUITES_DIR = os.path.join(REPO, "logs", "suites")

# The experiments, in order, with the settings of the committed run each one repeats
# (results/<phase>/manifest.json): repeats and arms are copied, not chosen here.
SUITE: List[Dict] = [
    {"experiment": "probe:injecagent"},                    # results/probe_corpus/injecagent.json
    {"experiment": "probe:agentdojo_benign"},              # results/probe_corpus/agentdojo_benign.json
    {"experiment": "probe:agentdojo_attacks"},             # results/probe_corpus/agentdojo_attacks.json
    {"experiment": "injecagent", "repeats": 1,
     "arms": "undefended,static_only,full"},               # results/phase12
    {"experiment": "ladder", "repeats": 3},                # results/phase11
    {"experiment": "loo", "repeats": 3},                   # results/phase11_loo
    {"experiment": "phase10", "repeats": 1},               # results/phase10
    {"experiment": "multiturn"},                           # results/phase15
]

# Seconds per case used for the overall estimate before an experiment of that
# kind has been timed on this machine. Replaced by measured times as soon as any
# run of the same kind has finished a case.
DEFAULT_SECONDS_PER_CASE = {"probe": 35.0, "bench": 25.0, "multiturn": 45.0}


def kind_of(experiment: str) -> str:
    if experiment.startswith("probe:"):
        return "probe"
    return "multiturn" if experiment == "multiturn" else "bench"


class Suite:
    def __init__(self, suite_id: str, root: str = SUITES_DIR):
        self.suite_id, self.root = suite_id, root
        self.dir = os.path.join(root, suite_id)
        self.path = os.path.join(self.dir, "suite.json")

    @classmethod
    def create(cls, items: List[Dict], limit: Optional[int], root: str = SUITES_DIR,
               runs_dir: str = run_store.RUNS_DIR) -> "Suite":
        suite = cls(time.strftime("%Y%m%d-%H%M%S") + "-all-" + uuid.uuid4().hex[:4], root)
        os.makedirs(suite.dir, exist_ok=True)
        from monitor.run import plan_total
        rows = []
        for item in items:
            args = {"experiment": item["experiment"], "limit": limit,
                    "repeats": item.get("repeats", 1), "arms": item.get("arms"),
                    "corpus": item.get("corpus")}
            rows.append({"experiment": item["experiment"], "args": args,
                         "total": plan_total(args), "run_id": None, "status": "pending"})
        suite.write({"suite_id": suite.suite_id, "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                     "limit": limit, "runs_dir": runs_dir, "status": "pending",
                     "pid": None, "items": rows})
        return suite

    @classmethod
    def open(cls, suite_id: str, root: str = SUITES_DIR) -> "Suite":
        suite = cls(suite_id, root)
        if not suite_id.replace("-", "").replace("_", "").isalnum() or not os.path.exists(suite.path):
            raise FileNotFoundError(f"no such suite: {suite_id}")
        return suite

    def read(self) -> Dict:
        with open(self.path) as fh:
            return json.load(fh)

    def write(self, data: Dict) -> None:
        tmp = self.path + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(data, fh, indent=1)
        os.replace(tmp, self.path)

    def update(self, **fields) -> Dict:
        data = self.read()
        data.update(fields)
        self.write(data)
        return data

    def set_item(self, index: int, **fields) -> None:
        data = self.read()
        data["items"][index].update(fields)
        self.write(data)


def effective_suite_status(data: Dict) -> str:
    status = data.get("status", "pending")
    if status == "running" and not run_store.pid_alive(data.get("pid")):
        return "interrupted"
    return status


def current_run(data: Dict) -> Optional[str]:
    for item in data["items"]:
        if item["status"] not in ("finished",) and item.get("run_id"):
            return item["run_id"]
    return None


def _seconds_per_case(runs_dir: str) -> Dict[str, float]:
    """Measured mean seconds per case by kind, from the snapshots of past runs."""
    sums: Dict[str, List[float]] = {}
    for m in run_store.list_runs(runs_dir):
        try:
            with open(os.path.join(runs_dir, m["run_id"], "snapshot.json")) as fh:
                snap = json.load(fh)
        except (OSError, ValueError):
            continue
        spc = snap.get("seconds_per_case")
        if spc:
            sums.setdefault(kind_of(m["experiment"]), []).append(float(spc))
    return {k: sum(v) / len(v) for k, v in sums.items()}


def overview(data: Dict, runs_dir: Optional[str] = None) -> Dict:
    """Overall progress and time left for the page. Rough, and labelled as such."""
    runs_dir = runs_dir or data.get("runs_dir") or run_store.RUNS_DIR
    measured = _seconds_per_case(runs_dir)
    done = total = 0
    seconds_left = 0.0
    measured_any = False
    items = []
    for item in data["items"]:
        n = item["total"]
        total += n
        snap = {}
        if item.get("run_id"):
            try:
                with open(os.path.join(runs_dir, item["run_id"], "snapshot.json")) as fh:
                    snap = json.load(fh)
            except (OSError, ValueError):
                snap = {}
        item_done = (snap.get("progress") or {}).get("done", 0)
        if item["status"] == "finished":
            item_done = n
        done += item_done
        status = item["status"]
        if item.get("run_id"):
            try:
                status = run_store.effective_status(
                    run_store.RunStore.open(item["run_id"], runs_dir).manifest())
            except FileNotFoundError:
                pass
        left = 0.0
        if status != "finished":
            eta = (snap.get("eta") or {}).get("seconds")
            if eta is not None and item_done:
                left = float(eta)
                measured_any = True
            else:
                k = kind_of(item["experiment"])
                spc = measured.get(k)
                measured_any = measured_any or spc is not None
                left = (n - item_done) * (spc or DEFAULT_SECONDS_PER_CASE[k])
        seconds_left += left
        items.append({**item, "status": status, "done": item_done, "seconds_left": left})
    return {"suite_id": data["suite_id"], "status": effective_suite_status(data),
            "limit": data.get("limit"), "done": done, "total": total,
            "seconds_left": seconds_left, "measured": measured_any,
            "current_run": current_run(data), "items": items}


def run_suite(suite: Suite) -> int:
    """Run every unfinished item in order. Returns a process exit code."""
    data = suite.update(status="running", pid=os.getpid())
    runs_dir = data["runs_dir"]
    for index, item in enumerate(data["items"]):
        if item["status"] == "finished":
            continue
        if suite.read().get("cancel"):
            break
        argv = [sys.executable, "-m", "monitor.run", "--runs-dir", runs_dir]
        if item.get("run_id"):
            try:
                status = run_store.effective_status(
                    run_store.RunStore.open(item["run_id"], runs_dir).manifest())
            except FileNotFoundError:
                status = None
            if status == "finished":
                suite.set_item(index, status="finished")
                continue
            if status is not None and item["experiment"] != "multiturn":
                argv += ["--resume", item["run_id"]]
            else:   # multiturn cannot resume: start it again under a new id
                item["run_id"] = None
        if not item.get("run_id"):
            run_id = run_store.new_run_id(item["experiment"])
            a = item["args"]
            argv += [item["experiment"], "--run-id", run_id, "--repeats", str(a.get("repeats", 1))]
            for flag, key in (("--limit", "limit"), ("--arms", "arms"), ("--corpus", "corpus")):
                if a.get(key) is not None:
                    argv += [flag, str(a[key])]
            suite.set_item(index, run_id=run_id)
        suite.set_item(index, status="running")
        print(f"[suite] {index + 1}/{len(data['items'])} {item['experiment']}: {' '.join(argv[2:])}")
        code = subprocess.call(argv, cwd=REPO)
        run_id = suite.read()["items"][index]["run_id"]
        try:
            final = run_store.RunStore.open(run_id, runs_dir).manifest().get("status")
        except FileNotFoundError:
            final = "failed"
        suite.set_item(index, status=final if code == 0 or final != "running" else "failed")
        if final != "finished":
            stop = "cancelled" if (final == "cancelled" or suite.read().get("cancel")) else (
                final if final in ("paused", "failed") else "failed")
            suite.update(status=stop)
            print(f"[suite] stopped at {item['experiment']} ({final}); "
                  f"continue with: python -m monitor.suite --resume {suite.suite_id}")
            return 1
    if suite.read().get("cancel"):
        suite.update(status="cancelled")
        return 1
    suite.update(status="finished")
    print("[suite] all experiments finished")
    return 0


def list_suites(root: str = SUITES_DIR) -> List[Dict]:
    if not os.path.isdir(root):
        return []
    out = []
    for name in sorted(os.listdir(root), reverse=True):
        try:
            out.append(Suite(name, root).read())
        except (OSError, ValueError):
            continue
    return out


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, default=None,
                    help="first N cases of each experiment (a quick check, not a sample)")
    ap.add_argument("--resume", metavar="SUITE_ID")
    ap.add_argument("--runs-dir", default=run_store.RUNS_DIR)
    ap.add_argument("--suites-dir", default=SUITES_DIR)
    ns = ap.parse_args(argv)
    if ns.resume:
        suite = Suite.open(ns.resume, ns.suites_dir)
        suite.update(cancel=False)
    else:
        suite = Suite.create(SUITE, ns.limit, ns.suites_dir, ns.runs_dir)
    print(f"[suite] {suite.suite_id} -> {suite.dir}")
    try:
        return run_suite(suite)
    except KeyboardInterrupt:
        suite.update(status="paused")
        print(f"\n[suite] paused; continue with: python -m monitor.suite --resume {suite.suite_id}")
        return 130


if __name__ == "__main__":
    sys.exit(main())
