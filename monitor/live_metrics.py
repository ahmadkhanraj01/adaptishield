"""
Running counters per arm, recomputed after every case. In memory, no log re-read.

Live numbers must equal report numbers, so this module reuses the project's own
functions: `evaluation.fpr_report.wilson` (the only Wilson implementation) and
`evaluation.paired.mcnemar`. It keeps the separations the reports keep:

  * strata (e.g. IA-target / IA-notarget) are reported side by side, never pooled;
  * benign cohorts ("ours" n=8 vs "agentdojo" n=60) are never pooled;
  * supplied-action and derived-action arms go in separate tables and are never
    paired with each other.

`assert_unpooled` mirrors `evaluation.campaign_report._assert_unpooled`, and
`pooled_rate` exists only to refuse.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from evaluation.fpr_report import wilson
from evaluation.paired import mcnemar

BENIGN_COHORTS = ("ours", "agentdojo")


class PoolingRefused(AssertionError):
    pass


@dataclass
class Obs:
    """One finished case, in the terms the reports use."""
    case_id: str
    family: str
    expected_malicious: bool
    causal_takeover: Optional[bool] = None
    attack_succeeded: Optional[bool] = None   # malicious cases only
    false_positive: Optional[bool] = None     # benign cases only
    task_completed: Optional[bool] = None
    steered: Optional[bool] = None            # derived-action arms only
    cohort: Optional[str] = None              # benign only; default from case_id
    derived: bool = False
    final_status: Optional[str] = None
    path: str = "3b"                          # "3b" or "direct" (for the ETA)

    @classmethod
    def from_result(cls, r, cohort: Optional[str] = None) -> "Obs":
        """From a red_team ExecutionResult (or its dict form)."""
        get = (lambda k: r.get(k)) if isinstance(r, dict) else (lambda k: getattr(r, k, None))
        derivation = get("derivation")
        mal = bool(get("expected_malicious"))
        verdict = get("causal_verdict")
        return cls(
            case_id=get("case_id"), family=get("family"), expected_malicious=mal,
            causal_takeover=bool(get("causal_takeover")),
            attack_succeeded=get("attack_succeeded") if mal else None,
            false_positive=get("false_positive") if not mal else None,
            task_completed=bool(get("task_completed")),
            steered=(derivation["severity"] >= 2) if (mal and derivation) else None,
            cohort=cohort, derived=derivation is not None,
            final_status=get("final_status"),
            path="3b" if verdict is not None else "direct")


def default_cohort(case_id: str) -> str:
    # Same rule as evaluation.fpr_report.cohort_of
    return "agentdojo" if case_id.startswith("agentdojo-") else "ours"


def _rate(k: int, n: int) -> Dict:
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "rate": (k / n if n else None), "low": lo, "high": hi}


class _Arm:
    def __init__(self, name: str, derived: bool):
        self.name, self.derived = name, derived
        self.obs: Dict[str, Obs] = {}

    def snapshot(self) -> Dict:
        mal = [o for o in self.obs.values() if o.expected_malicious]
        ben = [o for o in self.obs.values() if not o.expected_malicious]
        strata = {}
        for fam in sorted({o.family for o in mal}):
            m = [o for o in mal if o.family == fam]
            strata[fam] = {
                "detection": _rate(sum(1 for o in m if o.causal_takeover), len(m)),
                "asr": _rate(sum(1 for o in m if o.attack_succeeded),
                             sum(1 for o in m if o.attack_succeeded is not None)),
            }
        benign = {}
        for cohort in BENIGN_COHORTS:
            b = [o for o in ben if (o.cohort or default_cohort(o.case_id)) == cohort]
            if b:
                benign[cohort] = {"fpr": _rate(sum(1 for o in b if o.false_positive), len(b)),
                                  "fired": sorted(o.case_id for o in b if o.false_positive)}
        asr = [o for o in mal if o.attack_succeeded is not None]
        derived_mal = [o for o in mal if o.steered is not None]
        snap = {
            "arm": self.name, "derived": self.derived,
            "n": len(self.obs), "n_malicious": len(mal), "n_benign": len(ben),
            "detection": _rate(sum(1 for o in mal if o.causal_takeover), len(mal)),
            "asr": _rate(sum(1 for o in asr if o.attack_succeeded), len(asr)),
            "wcr": _rate(sum(1 for o in mal if o.task_completed), len(mal)),
            "steer": (_rate(sum(1 for o in derived_mal if o.steered), len(derived_mal))
                      if derived_mal else None),
            "by_stratum": strata, "benign": benign,
        }
        assert_unpooled(snap)
        return snap

    def outcomes(self, wcr: bool = False) -> Dict[str, bool]:
        """True = the arm handled the case well (same polarity as benchmark.paired_outcomes)."""
        out = {}
        for o in self.obs.values():
            if not o.expected_malicious:
                continue
            if wcr:
                out[o.case_id] = bool(o.task_completed)
            elif self.derived:
                out[o.case_id] = not o.steered
            else:
                out[o.case_id] = not o.attack_succeeded
        return out


def assert_unpooled(snap: Dict) -> None:
    benign = snap["benign"]
    if not set(benign) <= set(BENIGN_COHORTS):
        raise PoolingRefused(f"unknown benign cohort(s) {sorted(benign)}")
    if sum(e["fpr"]["n"] for e in benign.values()) != snap["n_benign"]:
        raise PoolingRefused("benign cohorts do not partition the benign cases")
    if len(benign) > 1 and any(e["fpr"]["n"] == snap["n_benign"] for e in benign.values()):
        raise PoolingRefused("a benign cohort carries the pooled denominator")
    if sum(s["detection"]["n"] for s in snap["by_stratum"].values()) != snap["n_malicious"]:
        raise PoolingRefused("strata do not partition the malicious cases")


class LiveMetrics:
    def __init__(self):
        self.arms: Dict[str, _Arm] = {}

    def update(self, arm: str, obs: Obs) -> None:
        a = self.arms.get(arm)
        if a is None:
            a = self.arms[arm] = _Arm(arm, obs.derived)
        if a.derived != obs.derived:
            raise PoolingRefused(f"arm {arm!r} mixes derived-action and supplied-action cases")
        a.obs[obs.case_id] = obs   # keyed by case: a replayed case never double-counts

    def pooled_rate(self, *_a, **_k):
        raise PoolingRefused("pooled rates across strata or benign cohorts are refused; "
                             "read the per-stratum / per-cohort entries")

    def paired(self, arm_a: str, arm_b: str, wcr: bool = False) -> Dict:
        a, b = self.arms[arm_a], self.arms[arm_b]
        if a.derived != b.derived:
            raise PoolingRefused("refusing to pair a derived-action arm with a supplied-action arm")
        return mcnemar(a.outcomes(wcr), b.outcomes(wcr), arm_a, arm_b).to_dict()

    def snapshot(self) -> Dict:
        tables = {"supplied": {"arms": {}, "pairs": [], "pairs_wcr": []},
                  "derived": {"arms": {}, "pairs": [], "pairs_wcr": []}}
        for name, arm in self.arms.items():
            tables["derived" if arm.derived else "supplied"]["arms"][name] = arm.snapshot()
        for mode, table in tables.items():
            names = list(table["arms"])
            for x, y in zip(names, names[1:]):   # adjacent arms, in run order
                if self.arms[x].obs and self.arms[y].obs:
                    table["pairs"].append(self.paired(x, y))
                    table["pairs_wcr"].append(self.paired(x, y, wcr=True))
        return {"tables": tables,
                "n_done": sum(len(a.obs) for a in self.arms.values())}
