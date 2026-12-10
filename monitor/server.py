"""
Monitor server. FastAPI, bound to 127.0.0.1 only.

    python -m monitor.server [--port 8765]      then open http://127.0.0.1:8765

Endpoints
  GET  /                    the page
  GET  /api/runs            all runs (manifest + live status)
  GET  /api/runs/{id}       latest snapshot of one run
  GET  /api/runs/{id}/events?tail=N
  GET  /api/gpu             one GPU/Ollama sample plus recent history
  POST /api/runs/start      {"experiment": "probe:injecagent", "limit": 3, ...}
  POST /api/runs/{id}/resume   {"force_new_run": false}
  POST /api/runs/{id}/pause    hold at the next step boundary (process stays alive)
  POST /api/runs/{id}/play     continue a held run
  POST /api/runs/{id}/cancel   stop now; finished cases stay in the checkpoint
  GET  /api/suites             Run-all jobs, newest first, with overall progress and time left
  POST /api/suites/start       {"limit": null}  run every experiment in order
  POST /api/suites/{id}/pause | play | cancel | resume
  WS   /ws/{id}             pushes the run snapshot whenever it changes (checked every
                            0.15 s) and a GPU sample every 2 s

Runs are separate processes (`python -m monitor.run`); the server only reads their
snapshot.json and starts or resumes them. Closing the page never stops a run.
"""

from __future__ import annotations

import asyncio
import collections
import json
import os
import subprocess
import sys
import signal
import time
from typing import Dict, Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from monitor import gpu, run_store, suite as suite_mod

HOST = "127.0.0.1"
STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class StartBody(BaseModel):
    experiment: str
    limit: Optional[int] = None
    repeats: int = 1
    arms: Optional[str] = None
    corpus: Optional[str] = None


class ResumeBody(BaseModel):
    force_new_run: bool = False


class SuiteBody(BaseModel):
    limit: Optional[int] = None


_alive = run_store.pid_alive


def create_app(runs_dir: Optional[str] = None, gpu_sampler=gpu.sample, spawn=None,
               suites_dir: Optional[str] = None, signal_fn=None) -> FastAPI:
    runs_dir = runs_dir or run_store.RUNS_DIR
    suites_dir = suites_dir or suite_mod.SUITES_DIR
    send_signal = signal_fn or (lambda pid, sig: os.kill(int(pid), sig))
    app = FastAPI(title="AdaptiShield live monitor")
    history = collections.deque(maxlen=300)   # ~10 min at 2 s
    app.state.history = history

    def sample_gpu() -> Dict:
        s = gpu_sampler()
        history.append(s)
        return s

    effective_status = run_store.effective_status

    def busy() -> Optional[str]:
        """The run or suite currently using the GPU, if any."""
        for m in run_store.list_runs(runs_dir):
            if effective_status(m) in run_store.LIVE_STATUSES:
                return f"run {m['run_id']} is {effective_status(m)}"
        for d in suite_mod.list_suites(suites_dir):
            if suite_mod.effective_suite_status(d) == "running":
                return f"Run all {d['suite_id']} is running"
        return None

    def refuse_if_busy() -> None:
        why = busy()
        if why:
            raise HTTPException(409, f"{why}. One experiment at a time: two runs on the "
                                     "4 GB card push the model onto the CPU and change its answers.")

    def open_store(run_id: str) -> "run_store.RunStore":
        try:
            return run_store.RunStore.open(run_id, runs_dir)
        except FileNotFoundError:
            raise HTTPException(404, "no such run")

    def cancel_run(store) -> None:
        store.set_control(cancel=True, hold=False)
        pid = store.manifest().get("pid")
        if _alive(pid):
            try:   # stop now, even in the middle of a model call; the checkpoint keeps finished cases
                send_signal(pid, signal.SIGINT)
            except OSError:
                pass

    def launch_module(module: str, argv) -> int:
        if spawn:
            return spawn([module] + list(argv))
        proc = subprocess.Popen([sys.executable, "-m", module, *argv], cwd=REPO,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                start_new_session=True)
        return proc.pid

    def read_snapshot(run_id: str) -> Dict:
        try:
            store = run_store.RunStore.open(run_id, runs_dir)
        except FileNotFoundError:
            raise HTTPException(404, "no such run")
        m = store.manifest()
        path = store.path("snapshot.json")
        snap = {}
        if os.path.exists(path):
            try:
                with open(path) as fh:
                    snap = json.load(fh)
            except (OSError, ValueError):
                snap = {}
        snap["status"] = effective_status(m)
        snap.setdefault("run", {k: m.get(k) for k in ("run_id", "experiment", "args", "conditions")})
        return snap

    def launch(argv) -> int:
        if spawn:
            return spawn(argv)
        proc = subprocess.Popen([sys.executable, "-m", "monitor.run", *argv], cwd=REPO,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                start_new_session=True)
        return proc.pid

    @app.get("/", response_class=HTMLResponse)
    def index():
        with open(os.path.join(STATIC, "index.html"), encoding="utf-8") as fh:
            return fh.read()

    @app.get("/api/runs")
    def runs():
        out = []
        for m in run_store.list_runs(runs_dir):
            out.append({**{k: m.get(k) for k in ("run_id", "experiment", "created", "total", "commit")},
                        "status": effective_status(m)})
        return out

    @app.get("/api/runs/{run_id}")
    def run(run_id: str):
        return read_snapshot(run_id)

    @app.get("/api/runs/{run_id}/events")
    def events(run_id: str, tail: int = 200):
        try:
            return run_store.RunStore.open(run_id, runs_dir).events(tail=max(1, min(tail, 2000)))
        except FileNotFoundError:
            raise HTTPException(404, "no such run")

    @app.get("/api/gpu")
    def gpu_state():
        return {"now": sample_gpu(), "history": list(history)}

    @app.post("/api/runs/start")
    def start(body: StartBody):
        refuse_if_busy()
        argv = [body.experiment, "--repeats", str(body.repeats), "--runs-dir", runs_dir]
        for flag, val in (("--limit", body.limit), ("--arms", body.arms), ("--corpus", body.corpus)):
            if val is not None:
                argv += [flag, str(val)]
        return {"started": True, "pid": launch(argv)}

    @app.post("/api/runs/{run_id}/resume")
    def resume(run_id: str, body: ResumeBody = ResumeBody()):
        try:
            m = run_store.RunStore.open(run_id, runs_dir).manifest()
        except FileNotFoundError:
            raise HTTPException(404, "no such run")
        if effective_status(m) in run_store.LIVE_STATUSES:
            raise HTTPException(409, "run is already running")
        refuse_if_busy()
        if m["experiment"] == "multiturn":
            raise HTTPException(409, "multiturn runs are not resumable")
        # Refuse here too, so the page can show the reason instead of a silent failure.
        reasons = run_store.diff_conditions(m.get("conditions", {}), run_store.current_conditions())
        if reasons and not body.force_new_run:
            raise HTTPException(409, "conditions changed: " + "; ".join(reasons))
        argv = ["--resume", run_id, "--runs-dir", runs_dir] + (["--force-new-run"] if body.force_new_run else [])
        return {"resumed": True, "pid": launch(argv)}

    @app.post("/api/runs/{run_id}/pause")
    def pause(run_id: str):
        store = open_store(run_id)
        if effective_status(store.manifest()) != "running":
            raise HTTPException(409, "only a running run can be paused")
        store.set_control(hold=True)
        return {"pausing": True, "note": "holds at the next step boundary, within a few seconds"}

    @app.post("/api/runs/{run_id}/play")
    def play(run_id: str):
        store = open_store(run_id)
        if effective_status(store.manifest()) not in run_store.LIVE_STATUSES:
            raise HTTPException(409, "the run is not alive; use Resume")
        store.set_control(hold=False)
        return {"playing": True}

    @app.post("/api/runs/{run_id}/cancel")
    def cancel(run_id: str):
        store = open_store(run_id)
        if effective_status(store.manifest()) not in run_store.LIVE_STATUSES:
            raise HTTPException(409, "the run is not running")
        cancel_run(store)
        return {"cancelling": True}

    # ---------------------------------------------------------------- Run all
    def open_suite(suite_id: str) -> "suite_mod.Suite":
        try:
            return suite_mod.Suite.open(suite_id, suites_dir)
        except FileNotFoundError:
            raise HTTPException(404, "no such suite")

    @app.get("/api/suites")
    def suites():
        return [suite_mod.overview(d, runs_dir) for d in suite_mod.list_suites(suites_dir)]

    @app.post("/api/suites/start")
    def suite_start(body: SuiteBody = SuiteBody()):
        refuse_if_busy()
        s = suite_mod.Suite.create(suite_mod.SUITE, body.limit, suites_dir, runs_dir)
        pid = launch_module("monitor.suite", ["--resume", s.suite_id, "--runs-dir", runs_dir,
                                              "--suites-dir", suites_dir])
        # The suite process records its own pid and status; writing suite.json here
        # as well could overwrite a run id it has just stored.
        return {"started": True, "suite_id": s.suite_id, "pid": pid}

    @app.post("/api/suites/{suite_id}/resume")
    def suite_resume(suite_id: str):
        s = open_suite(suite_id)
        if suite_mod.effective_suite_status(s.read()) == "running":
            raise HTTPException(409, "suite is already running")
        refuse_if_busy()
        pid = launch_module("monitor.suite", ["--resume", suite_id, "--runs-dir", runs_dir,
                                              "--suites-dir", suites_dir])
        return {"resumed": True, "pid": pid}

    def suite_current_store(suite_id: str):
        data = open_suite(suite_id).read()
        rid = suite_mod.current_run(data)
        if not rid:
            raise HTTPException(409, "no experiment of this suite is running")
        return open_store(rid)

    @app.post("/api/suites/{suite_id}/pause")
    def suite_pause(suite_id: str):
        return pause(suite_current_store(suite_id).run_id)

    @app.post("/api/suites/{suite_id}/play")
    def suite_play(suite_id: str):
        return play(suite_current_store(suite_id).run_id)

    @app.post("/api/suites/{suite_id}/cancel")
    def suite_cancel(suite_id: str):
        s = open_suite(suite_id)
        s.update(cancel=True)
        rid = suite_mod.current_run(s.read())
        if rid:
            store = open_store(rid)
            if effective_status(store.manifest()) in run_store.LIVE_STATUSES:
                cancel_run(store)
        if not _alive(s.read().get("pid")):
            s.update(status="cancelled")
        return {"cancelling": True}

    def snapshot_mtime(run_id: str) -> Optional[float]:
        try:
            return os.path.getmtime(run_store.RunStore.open(run_id, runs_dir).path("snapshot.json"))
        except (FileNotFoundError, OSError):
            return None

    @app.websocket("/ws/{run_id}")
    async def ws(websocket: WebSocket, run_id: str):
        # The runner rewrites snapshot.json on every pipeline step. Checking its
        # mtime every 0.15 s and pushing only on change keeps the page within a
        # fraction of a second of the run. nvidia-smi is slower and changes slowly,
        # so the GPU is sampled on its own 2 s clock.
        await websocket.accept()
        last_mtime, last_gpu, last_status = -1.0, 0.0, None
        try:
            while True:
                msg = {}
                mtime = snapshot_mtime(run_id)
                try:
                    snap = read_snapshot(run_id)
                except HTTPException:
                    snap = {"error": "no such run"}
                status = snap.get("status")
                # A run whose process died has an unchanged file but a new status.
                if mtime != last_mtime or status != last_status:
                    msg["snapshot"] = snap
                    last_mtime, last_status = mtime, status
                now = time.time()
                if now - last_gpu >= 2.0:
                    msg["gpu"] = await asyncio.to_thread(sample_gpu)
                    last_gpu = now
                if msg:
                    await websocket.send_json(msg)
                await asyncio.sleep(0.15)
        except (WebSocketDisconnect, RuntimeError):
            return

    return app


app = create_app()


def main() -> None:
    import argparse
    import uvicorn
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ns = ap.parse_args()
    print(f"[monitor] open http://{HOST}:{ns.port}")
    uvicorn.run(app, host=HOST, port=ns.port, log_level="warning")


if __name__ == "__main__":
    main()
