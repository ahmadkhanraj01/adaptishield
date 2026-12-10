"""
Step tracer. Observation only.

`NullTracer` is the default everywhere, so the pipeline behaves exactly as before
when nothing is watching. A real `Tracer` times each `step(name)` and hands an
event dict to a sink (the run store and, optionally, a live push).

Events: {"ts", "kind": "step_start"|"step_end"|"stage", "name", "dur" (end only)}.
"""

from __future__ import annotations

import time
from contextlib import contextmanager
from typing import Callable, Dict, Optional


class NullTracer:
    """Does nothing. A shared, stateless default."""

    enabled = False

    @contextmanager
    def step(self, name: str):
        yield

    @contextmanager
    def stage(self, name: str):
        yield


NULL = NullTracer()


def ensure(tracer: Optional[object]):
    return tracer if tracer is not None else NULL


class Tracer:
    enabled = True

    def __init__(self, sink: Optional[Callable[[Dict], None]] = None,
                 clock: Callable[[], float] = time.time):
        self.sink = sink
        self.clock = clock
        self.current_stage: Optional[str] = None
        self.timings: Dict[str, float] = {}   # step name -> last duration (s)
        self.stack: list = []                 # currently open steps, outer first

    def _emit(self, event: Dict) -> None:
        if self.sink is not None:
            try:
                self.sink(event)
            except Exception:
                pass  # a broken monitor must never affect the experiment

    @contextmanager
    def stage(self, name: str):
        """A coarse unit such as one case or one arm."""
        previous, self.current_stage = self.current_stage, name
        self._emit({"ts": self.clock(), "kind": "stage", "name": name})
        try:
            yield
        finally:
            self.current_stage = previous

    @contextmanager
    def step(self, name: str):
        start = self.clock()
        self.stack.append(name)
        self._emit({"ts": start, "kind": "step_start", "name": name,
                    "stage": self.current_stage})
        try:
            yield
        finally:
            end = self.clock()
            self.timings[name] = end - start
            if name in self.stack:
                self.stack.remove(name)
            self._emit({"ts": end, "kind": "step_end", "name": name,
                        "dur": end - start, "stage": self.current_stage})
