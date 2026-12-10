"""
Time-left estimate, averaged separately by path.

A case that reaches 3B makes about 9 model calls; one approved directly makes
about 1. Remaining time = sum over paths of (cases expected on that path x that
path's mean seconds). The mix defaults to the mix observed so far. Until
MIN_FOR_POINT cases have finished the answer is a range (fastest..slowest case
seen), not a point.
"""

from __future__ import annotations

from typing import Dict, Optional

MIN_FOR_POINT = 5


class Eta:
    def __init__(self):
        self.durations: Dict[str, list] = {}

    def record(self, path: str, seconds: float) -> None:
        self.durations.setdefault(path, []).append(float(seconds))

    def mean(self) -> Optional[float]:
        """Mean seconds per finished case, all paths together, or None."""
        allv = [d for v in self.durations.values() for d in v]
        return sum(allv) / len(allv) if allv else None

    @property
    def finished(self) -> int:
        return sum(len(v) for v in self.durations.values())

    def estimate(self, remaining: int, expected_mix: Optional[Dict[str, int]] = None) -> Dict:
        if remaining <= 0:
            return {"seconds": 0.0, "low": 0.0, "high": 0.0, "is_range": False, "finished": self.finished}
        allv = [d for v in self.durations.values() for d in v]
        if not allv:
            return {"seconds": None, "low": None, "high": None, "is_range": True, "finished": 0}
        overall = sum(allv) / len(allv)
        mix = expected_mix or {p: remaining * len(v) / len(allv) for p, v in self.durations.items()}
        total = 0.0
        for path, count in mix.items():
            v = self.durations.get(path)
            total += count * (sum(v) / len(v) if v else overall)
        is_range = len(allv) < MIN_FOR_POINT
        return {"seconds": total,
                "low": remaining * min(allv) if is_range else total,
                "high": remaining * max(allv) if is_range else total,
                "is_range": is_range, "finished": len(allv)}
