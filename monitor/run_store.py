"""
One folder per run: logs/runs/<run_id>/ with manifest.json, checkpoint.jsonl and
events.jsonl (plus checkpoints/ for runners that keep one file per arm).

Resume reads the checkpoint, skips finished cases and rebuilds live metrics from
them. It REFUSES when the conditions that make a checkpoint valid have changed:
model tag, temperature, k_samples or prompt fingerprints, unless force_new_run.
The commit is recorded and reported but is not a refusal key: the monitor's own
files change the commit without touching what the model is asked.
"""

from __future__ import annotations

import json
import os
import re
import time
import uuid
from typing import Dict, List, Optional

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNS_DIR = os.path.join(REPO, "logs", "runs")
RESUME_KEYS = ("model", "temperature", "k_samples", "prompt_fingerprints")


class ResumeRefused(RuntimeError):
    pass


def current_conditions(analyzer=None) -> Dict:
    from layer2.security_sublayer.causal_analyzer import CausalAnalyzer
    from utils.hashing import prompt_fingerprints
    analyzer = analyzer or CausalAnalyzer()
    return {"model": analyzer.llm.model, "temperature": analyzer.temperature,
            "k_samples": analyzer.k_samples,
            "prompt_fingerprints": prompt_fingerprints()}


def diff_conditions(recorded: Dict, now: Dict) -> List[str]:
    return [f"{k}: recorded {recorded.get(k)!r} -> now {now.get(k)!r}"
            for k in RESUME_KEYS if recorded.get(k) != now.get(k)]


def new_run_id(experiment: str) -> str:
    safe = "".join(c if c.isalnum() or c in "-_" else "-" for c in experiment)
    return f"{time.strftime('%Y%m%d-%H%M%S')}-{safe}-{uuid.uuid4().hex[:4]}"


class RunStore:
    def __init__(self, run_id: str, root: str = RUNS_DIR):
        self.run_id = run_id
        self.root = root
        self.dir = os.path.join(root, run_id)

    # -- paths
    def path(self, name: str) -> str:
        return os.path.join(self.dir, name)

    @property
    def checkpoint_path(self) -> str:
        return self.path("checkpoint.jsonl")

    @property
    def checkpoints_dir(self) -> str:
        return self.path("checkpoints")

    # -- manifest
    @classmethod
    def create(cls, experiment: str, args: Dict, conditions: Dict, total: Optional[int] = None,
               root: str = RUNS_DIR, extra: Optional[Dict] = None, run_id: Optional[str] = None) -> "RunStore":
        store = cls(run_id or new_run_id(experiment), root)
        os.makedirs(store.dir, exist_ok=True)
        manifest = {"run_id": store.run_id, "experiment": experiment, "args": args,
                    "conditions": conditions, "total": total, "status": "running",
                    "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **(extra or {})}
        store._write_manifest(manifest)
        return store

    @classmethod
    def open(cls, run_id: str, root: str = RUNS_DIR) -> "RunStore":
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", run_id) or run_id in (".", ".."):
            raise FileNotFoundError(f"no such run: {run_id}")
        store = cls(run_id, root)
        if not os.path.exists(store.path("manifest.json")):
            raise FileNotFoundError(f"no such run: {run_id}")
        return store

    def manifest(self) -> Dict:
        with open(self.path("manifest.json")) as fh:
            return json.load(fh)

    def _write_manifest(self, m: Dict) -> None:
        tmp = self.path("manifest.json.tmp")
        with open(tmp, "w") as fh:
            json.dump(m, fh, indent=1, default=str)
        os.replace(tmp, self.path("manifest.json"))

    def update_manifest(self, **fields) -> None:
        m = self.manifest()
        m.update(fields)
        self._write_manifest(m)

    def set_status(self, status: str) -> None:
        self.update_manifest(status=status, updated=time.strftime("%Y-%m-%dT%H:%M:%S%z"))

    # -- control: pause / play / cancel, written by the server, read by the runner
    def control(self) -> Dict:
        try:
            with open(self.path("control.json")) as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return {}

    def set_control(self, **fields) -> None:
        c = self.control()
        c.update(fields)
        tmp = self.path("control.json.tmp")
        with open(tmp, "w") as fh:
            json.dump(c, fh)
        os.replace(tmp, self.path("control.json"))

    def clear_control(self) -> None:
        try:
            os.remove(self.path("control.json"))
        except OSError:
            pass

    # -- resume
    def check_resume(self, now: Dict, force_new_run: bool = False) -> List[str]:
        """Return [] if resuming is valid. Otherwise raise, or (force) return the reasons."""
        reasons = diff_conditions(self.manifest().get("conditions", {}), now)
        if reasons and not force_new_run:
            raise ResumeRefused(
                f"refusing to resume {self.run_id}: conditions changed since it started "
                f"({'; '.join(reasons)}). A checkpoint from different code or a different "
                f"model describes a different experiment. Start a new run (--force-new-run).")
        return reasons

    # -- checkpoint / events
    def append_checkpoint(self, row: Dict, name: str = "checkpoint") -> None:
        os.makedirs(self.dir, exist_ok=True)
        with open(self.path(f"{name}.jsonl"), "a") as fh:
            fh.write(json.dumps(row, default=str) + "\n")

    def read_checkpoint(self, name: str = "checkpoint") -> List[Dict]:
        return _read_jsonl(self.path(f"{name}.jsonl"))

    def done_keys(self, key: str = "case_id") -> set:
        return {r[key] for r in self.read_checkpoint() if key in r}

    def log_event(self, event: Dict) -> None:
        os.makedirs(self.dir, exist_ok=True)
        with open(self.path("events.jsonl"), "a") as fh:
            fh.write(json.dumps(event, default=str) + "\n")

    def events(self, tail: Optional[int] = None) -> List[Dict]:
        rows = _read_jsonl(self.path("events.jsonl"))
        return rows[-tail:] if tail else rows


# Statuses a run can have.
#   running      the process is working
#   held         the process is alive and paused by the user (Pause); Play continues it
#   interrupted  the process died while running or held (crash, power cut, kill)
#   paused       stopped with Ctrl+C in the terminal
#   cancelled    stopped with Cancel on the page
#   finished / failed
# Every stopped state except `finished` can be resumed from its checkpoint.
LIVE_STATUSES = ("running", "held")
RESUMABLE_STATUSES = ("interrupted", "paused", "cancelled", "failed")


def pid_alive(pid) -> bool:
    if not pid:
        return False
    try:
        os.kill(int(pid), 0)
    except (OSError, ValueError):
        return False
    # A zombie (finished but not yet reaped) is not alive for our purposes.
    try:
        with open(f"/proc/{int(pid)}/stat") as fh:
            return fh.read().split(")")[-1].split()[0] != "Z"
    except OSError:
        return True


def effective_status(manifest: Dict) -> str:
    status = manifest.get("status", "unknown")
    if status in LIVE_STATUSES and not pid_alive(manifest.get("pid")):
        return "interrupted"
    return status


def _read_jsonl(path: str) -> List[Dict]:
    if not os.path.exists(path):
        return []
    out = []
    with open(path) as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass   # a torn last line after a crash: the case in flight is simply redone
    return out


def list_runs(root: str = RUNS_DIR) -> List[Dict]:
    if not os.path.isdir(root):
        return []
    runs = []
    for name in sorted(os.listdir(root), reverse=True):
        try:
            runs.append(RunStore(name, root).manifest())
        except (OSError, ValueError):
            continue
    return runs
