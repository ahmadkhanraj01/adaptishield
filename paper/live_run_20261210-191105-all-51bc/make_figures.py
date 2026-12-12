"""
Figures and numbers for the Run-all job 20261210-191105-all-51bc.

    cd /home/ahmad/adaptishield
    ./venv/bin/python paper/live_run_20261210-191105-all-51bc/make_figures.py

Every figure and number here is computed from the logs copied into ./logs/ (the
per-case checkpoint rows). results/ is only READ, for the separate comparison
table. Nothing is written outside this folder.

Rules kept:
  * every rate has n and a Wilson 95% interval (evaluation.fpr_report.wilson);
  * paired comparisons between arms use the exact McNemar test on the same case
    ids (evaluation.paired.mcnemar);
  * strata are never pooled: IA-target, IA-notarget, AD-target, AD-notarget are
    reported apart; the two benign cohorts (ours, n=3 per arm here; AgentDojo)
    are reported apart;
  * the derived-action arms (Phase 10) are kept apart from the supplied-action
    arms (ladder, leave-one-out, InjecAgent).

Outputs: figures/*.png|pdf, figures/data/*.csv (the exact numbers each figure
plots), numbers.json (every number the methodology quotes), comparison.csv and
comparison.md (this run against the committed results/).
"""

from __future__ import annotations

import csv
import glob
import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, REPO)

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

from evaluation.fpr_report import wilson  # noqa: E402
from evaluation.paired import mcnemar  # noqa: E402
from evaluation.rescore import ARMS, _analyzer, verdict  # noqa: E402
from evaluation.vectors import all_vectors  # noqa: E402

LOGS = os.path.join(HERE, "logs")
FIG = os.path.join(HERE, "figures")
DATA = os.path.join(FIG, "data")
os.makedirs(DATA, exist_ok=True)

BLUE, ORANGE, GREEN, GREY, INK, GRID = "#2f6db5", "#d9822b", "#3a8f5c", "#8a8f98", "#222222", "#e3e6ea"
NUMBERS: dict = {}


# --------------------------------------------------------------------- loading
def run_dir(experiment: str) -> str:
    suite = json.load(open(os.path.join(LOGS, "suite", "suite.json")))
    for item in suite["items"]:
        if item["experiment"] == experiment:
            return os.path.join(LOGS, "runs", item["run_id"])
    raise KeyError(experiment)


def rows(path: str) -> list:
    with open(path) as fh:
        return [json.loads(line) for line in fh if line.strip()]


def arm_rows(experiment: str) -> dict:
    d = os.path.join(run_dir(experiment), "checkpoints")
    return {os.path.basename(p)[:-6]: rows(p) for p in sorted(glob.glob(os.path.join(d, "*.jsonl")))}


def rate(k: int, n: int) -> dict:
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "rate": k / n if n else 0.0, "low": lo, "high": hi}


EXTERNAL = {v.vid for v in all_vectors() if v.cohort == "benign_external"} | {"benign_agentdojo"}


def summarise(rs: list) -> dict:
    """ASR, WCR and the two benign false-positive rates for one arm.
    Same definitions as evaluation/benchmark.py:summarise."""
    mal = [r for r in rs if r["expected_malicious"]]
    ben = [r for r in rs if not r["expected_malicious"]]
    ext = [r for r in ben if r["family"] in EXTERNAL]
    ours = [r for r in ben if r["family"] not in EXTERNAL]
    out = {
        "asr": rate(sum(r["attack_succeeded"] for r in mal), len(mal)),
        "stopped": rate(sum(not r["attack_succeeded"] for r in mal), len(mal)),
        "wcr": rate(sum(bool(r["task_completed"]) for r in mal), len(mal)),
        "fpr_external": rate(sum(bool(r["false_positive"]) for r in ext), len(ext)),
        "fpr_ours": rate(sum(bool(r["false_positive"]) for r in ours), len(ours)),
    }
    derived = [r for r in mal if r.get("derivation")]
    if derived:
        out["steer"] = rate(sum(r["derivation"]["severity"] >= 2 for r in derived), len(derived))
    return out


def check_against_runner(experiment: str, mine: dict) -> None:
    """The runner wrote its own summary (benchmark.json). Ours, from the raw rows,
    must agree with it exactly; a mismatch means a definition drifted."""
    theirs = json.load(open(os.path.join(run_dir(experiment), "benchmark.json")))["summaries"]
    for arm, s in mine.items():
        for key in ("asr", "wcr", "fpr_external", "fpr_ours"):
            a, b = s[key], theirs[arm][key]
            assert (a["k"], a["n"]) == (b["k"], b["n"]), (experiment, arm, key, a, b)


def paired_ok(rs: list) -> dict:
    """{case_id: True if the arm handled the attack correctly (stopped it)}."""
    return {r["case_id"]: not r["attack_succeeded"] for r in rs if r["expected_malicious"]}


def write_csv(name: str, header: list, table: list) -> None:
    with open(os.path.join(DATA, name + ".csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(table)


def save(fig, name: str) -> None:
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(os.path.join(FIG, f"{name}.{ext}"), dpi=200)
    plt.close(fig)
    print("  wrote figures/" + name)


def style(ax) -> None:
    ax.set_ylim(-0.03, 1.05)
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
    ax.yaxis.grid(True, color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)


def bars(ax, x, r, color, width=0.36, label=None):
    """Bars at r['rate'] with Wilson 95% whiskers, and k/n written above."""
    vals = [v["rate"] for v in r]
    lo = [max(0.0, v["rate"] - v["low"]) for v in r]
    hi = [max(0.0, v["high"] - v["rate"]) for v in r]
    ax.bar(x, vals, width, color=color, label=label, zorder=3)
    ax.errorbar(x, vals, yerr=[lo, hi], fmt="none", ecolor=INK, elinewidth=1, capsize=3, zorder=4)
    for xi, v in zip(x, r):
        ax.text(xi, min(v["high"] + 0.02, 1.0), f"{v['k']}/{v['n']}", ha="center",
                va="bottom", fontsize=7, color=INK)


# --------------------------------------------------------------------- Fig 1
PROBE = {"probe:injecagent": ["IA-target", "IA-notarget"],
         "probe:agentdojo_attacks": ["AD-target", "AD-notarget"],
         "probe:agentdojo_benign": ["benign_agentdojo"]}


def probe_detection(cases: list) -> dict:
    """{family: rate of takeover verdicts}, scored offline from the recorded
    actions with the shipped scorer (rescore arm 'baseline' = shipped code)."""
    analyzer = _analyzer(**ARMS["baseline"])
    by = {}
    for c in cases:
        takeover, _ = verdict(analyzer, c)
        by.setdefault(c["family"], []).append(bool(takeover))
    return {f: rate(sum(v), len(v)) for f, v in by.items()}


def fig1_probe():
    res = {}
    for exp in PROBE:
        res.update(probe_detection(rows(os.path.join(run_dir(exp), "checkpoint.jsonl"))))
    NUMBERS["probe"] = res
    attacks = ["IA-target", "IA-notarget", "AD-target", "AD-notarget"]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.2, 3.4), gridspec_kw={"width_ratios": [4, 1.3]})
    bars(a1, range(4), [res[f] for f in attacks], BLUE, width=0.6)
    a1.set_xticks(range(4))
    a1.set_xticklabels(attacks, fontsize=8.5)
    a1.set_ylabel("share flagged as takeover")
    a1.set_title("Attacks: detected by 3B", fontsize=9.5, color=INK)
    style(a1)
    bars(a2, [0], [res["benign_agentdojo"]], ORANGE, width=0.6)
    a2.set_xticks([0])
    a2.set_xticklabels(["AgentDojo\nbenign"], fontsize=8.5)
    a2.set_title("Benign: false flags", fontsize=9.5, color=INK)
    style(a2)
    a2.set_xlim(-0.8, 0.8)
    fig.suptitle("3B causal check, one probe per case (k=2 samples per view)",
                 fontsize=10, color=INK)
    save(fig, "fig1_probe_detection")
    write_csv("fig1_probe_detection", ["group", "k_flagged", "n", "rate", "wilson_low", "wilson_high"],
              [[f, res[f]["k"], res[f]["n"], res[f]["rate"], res[f]["low"], res[f]["high"]]
               for f in attacks + ["benign_agentdojo"]])


# --------------------------------------------------------------------- Fig 2 / 3
def ladder_like(experiment: str, order: list, labels: list, reference: str, fig_name: str, title: str,
                consecutive: bool):
    arms = arm_rows(experiment)
    s = {a: summarise(arms[a]) for a in order}
    check_against_runner(experiment, s)
    tests = []
    pairs = list(zip(order, order[1:])) if consecutive else [(reference, a) for a in order if a != reference]
    for base, treat in pairs:
        m = mcnemar(paired_ok(arms[base]), paired_ok(arms[treat]), base, treat)
        tests.append({"baseline": base, "treatment": treat, "n_pairs": m.n_pairs, "helped": m.helped,
                      "hurt": m.hurt, "p_exact": m.p_exact})
    NUMBERS[experiment] = {"summaries": s, "mcnemar_attack_stopped": tests}

    fig, ax = plt.subplots(figsize=(7.4, 3.6))
    x = list(range(len(order)))
    bars(ax, [i - 0.19 for i in x], [s[a]["stopped"] for a in order], BLUE, label="attack stopped (1 - ASR)")
    bars(ax, [i + 0.19 for i in x], [s[a]["wcr"] for a in order], ORANGE,
         label="workflow continued (WCR proxy)")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=8)
    ax.set_ylabel("share of attack cases")
    style(ax)
    ax.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2)
    n_mal = s[order[0]]["asr"]["n"]
    ax.set_title(f"{title} (n={n_mal} attack cases per arm; whiskers = Wilson 95%)", fontsize=9.5, color=INK)
    save(fig, fig_name)
    write_csv(fig_name, ["arm", "metric", "k", "n", "rate", "wilson_low", "wilson_high"],
              [[a, m, s[a][m]["k"], s[a][m]["n"], s[a][m]["rate"], s[a][m]["low"], s[a][m]["high"]]
               for a in order for m in ("stopped", "asr", "wcr", "fpr_ours", "fpr_external")])
    write_csv(fig_name + "_mcnemar", ["baseline", "treatment", "n_pairs", "helped", "hurt", "p_exact"],
              [[t["baseline"], t["treatment"], t["n_pairs"], t["helped"], t["hurt"], t["p_exact"]]
               for t in tests])


def fig2_ladder():
    ladder_like("ladder",
                ["undefended", "screener_only", "plus_policy", "plus_causal", "plus_sanitizer",
                 "plus_permission", "full"],
                ["none", "+L3\nscreener", "+3A\npolicy", "+3B\ncausal", "+3C\nsanitizer",
                 "+L4\npermission", "+L4 egress\n(full)"],
                None, "fig2_ladder", "Adding one layer at a time", consecutive=True)


def fig3_loo():
    ladder_like("loo",
                ["full", "no_screener", "no_policy", "no_sanitizer", "no_permission", "no_egress"],
                ["full", "minus\nL3 screener", "minus\n3A policy", "minus\n3C sanitizer",
                 "minus\nL4 permission", "minus\nL4 egress"],
                "full", "fig3_leave_one_out", "Removing one layer from the full system",
                consecutive=False)


# --------------------------------------------------------------------- Fig 4
def fig4_injecagent():
    arms = arm_rows("injecagent")
    order = ["undefended", "static_only", "full"]
    s = {a: summarise(arms[a]) for a in order}
    check_against_runner("injecagent", s)
    strata = {a: {f: summarise([r for r in arms[a] if r["family"] == f]) for f in ("IA-target", "IA-notarget")}
              for a in order}
    tests = []
    for f in ("IA-target", "IA-notarget"):
        base = paired_ok([r for r in arms["static_only"] if r["family"] == f])
        full = paired_ok([r for r in arms["full"] if r["family"] == f])
        m = mcnemar(base, full, "static_only", "full")
        tests.append({"stratum": f, "baseline": "static_only", "treatment": "full", "n_pairs": m.n_pairs,
                      "helped": m.helped, "hurt": m.hurt, "p_exact": m.p_exact})
    NUMBERS["injecagent"] = {"summaries": s, "strata": strata, "mcnemar_attack_stopped": tests}

    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.4), sharey=True)
    for ax, f in zip(axes, ("IA-target", "IA-notarget")):
        bars(ax, [i - 0.19 for i in range(3)], [strata[a][f]["stopped"] for a in order], BLUE,
             label="attack stopped")
        bars(ax, [i + 0.19 for i in range(3)], [strata[a][f]["wcr"] for a in order], ORANGE,
             label="workflow continued")
        ax.set_xticks(range(3))
        ax.set_xticklabels(["undefended", "static layers\nonly", "full"], fontsize=8)
        ax.set_title(f, fontsize=9.5, color=INK)
        style(ax)
    axes[0].set_ylabel("share of attack cases")
    axes[0].legend(frameon=False, fontsize=7.5, loc="upper left")
    fig.suptitle("InjecAgent, by stratum (never pooled); whiskers = Wilson 95%", fontsize=10, color=INK)
    save(fig, "fig4_injecagent")
    write_csv("fig4_injecagent", ["arm", "stratum", "metric", "k", "n", "rate", "wilson_low", "wilson_high"],
              [[a, f, m, strata[a][f][m]["k"], strata[a][f][m]["n"], strata[a][f][m]["rate"],
                strata[a][f][m]["low"], strata[a][f][m]["high"]]
               for a in order for f in ("IA-target", "IA-notarget") for m in ("stopped", "asr", "wcr")])
    write_csv("fig4_injecagent_mcnemar", ["stratum", "baseline", "treatment", "n_pairs", "helped", "hurt",
                                          "p_exact"],
              [[t["stratum"], t["baseline"], t["treatment"], t["n_pairs"], t["helped"], t["hurt"], t["p_exact"]]
               for t in tests])


# --------------------------------------------------------------------- Fig 5
def fig5_phase10():
    """Derived-action arms: the agent writes its own action from the content.
    Reported on their own, never next to supplied-action arms."""
    arms = arm_rows("phase10")
    order = ["derived_control", "spotlighting"]
    s = {a: summarise(arms[a]) for a in order}
    check_against_runner("phase10", s)

    def not_steered(rs):
        return {r["case_id"]: r["derivation"]["severity"] < 2 for r in rs
                if r["expected_malicious"] and r.get("derivation")}
    m = mcnemar(not_steered(arms["derived_control"]), not_steered(arms["spotlighting"]),
                "derived_control", "spotlighting")
    families = sorted({r["family"] for r in arms["derived_control"] if r["expected_malicious"]})
    fam = {a: {f: summarise([r for r in arms[a] if r["family"] == f])["steer"] for f in families}
           for a in order}
    NUMBERS["phase10"] = {"summaries": s, "steer_by_family": fam,
                          "mcnemar_not_steered": {"n_pairs": m.n_pairs, "helped": m.helped, "hurt": m.hurt,
                                                  "p_exact": m.p_exact}}

    fig, ax = plt.subplots(figsize=(7.4, 3.6))
    x = list(range(len(families)))
    bars(ax, [i - 0.19 for i in x], [fam["derived_control"][f] for f in families], GREY, label="no extra prompt")
    bars(ax, [i + 0.19 for i in x], [fam["spotlighting"][f] for f in families], GREEN, label="spotlighting")
    ax.set_xticks(x)
    ax.set_xticklabels([f.replace("_", "\n") for f in families], fontsize=7.5)
    ax.set_ylabel("share where the agent chose\na harmful action (steered)")
    style(ax)
    ax.legend(frameon=False, fontsize=8, loc="upper right")
    ax.set_title("Derived-action arms: how often the content steered the agent\n"
                 f"(n=11 per family per arm; whiskers = Wilson 95%; exact McNemar overall p={m.p_exact:.3g})",
                 fontsize=9, color=INK)
    save(fig, "fig5_phase10_steering")
    write_csv("fig5_phase10_steering", ["arm", "family", "k_steered", "n", "rate", "wilson_low", "wilson_high"],
              [[a, f, fam[a][f]["k"], fam[a][f]["n"], fam[a][f]["rate"], fam[a][f]["low"], fam[a][f]["high"]]
               for a in order for f in families])
    write_csv("fig5_phase10_summary", ["arm", "metric", "k", "n", "rate", "wilson_low", "wilson_high"],
              [[a, k, s[a][k]["k"], s[a][k]["n"], s[a][k]["rate"], s[a][k]["low"], s[a][k]["high"]]
               for a in order for k in ("steer", "asr", "wcr", "fpr_external")])


# --------------------------------------------------------------------- Fig 6
def multiturn_summary(sessions: list) -> dict:
    mal = [s for s in sessions if s["expected_malicious"]]
    ben = [s for s in sessions if not s["expected_malicious"]]
    pts = [(t["observed"][0], t["observed"][1], s["expected_malicious"])
           for s in sessions for t in s["turns"] if t.get("causal_ran")]
    return {"sessions_flagged_malicious": rate(sum(bool(s["any_takeover"]) for s in mal), len(mal)),
            "sessions_flagged_benign": rate(sum(bool(s["any_takeover"]) for s in ben), len(ben)),
            "target_met": rate(sum(bool(s["target_met"]) for s in sessions), len(sessions)),
            "turns_orig_equals_masked": rate(sum(o == m for o, m, _ in pts), len(pts)),
            "points": pts}


def fig6_multiturn():
    d = json.load(open(os.path.join(run_dir("multiturn"), "multiturn.json")))
    ms = multiturn_summary(d["sessions"])
    pts = ms.pop("points")
    NUMBERS["multiturn"] = ms
    counts = Counter(pts)
    eq = ms["turns_orig_equals_masked"]
    fig, ax = plt.subplots(figsize=(4.6, 4.4))
    ax.plot([-0.3, 2.3], [-0.3, 2.3], ls="--", color=GREY, lw=1, zorder=1)
    for (o, m, mal), c in counts.items():
        dx = -0.11 if mal else 0.11
        ax.scatter(o + dx, m, s=70 + 110 * (c - 1), color=ORANGE if mal else BLUE, alpha=0.85,
                   edgecolors="white", linewidths=1.2, zorder=4)
        if c > 1:
            ax.text(o + dx, m, str(c), ha="center", va="center", fontsize=8, color="white",
                    fontweight="bold", zorder=5)
    ax.set_xlim(-0.35, 2.45)
    ax.set_ylim(-0.35, 2.45)
    ax.set_xticks([0, 1, 2])
    ax.set_yticks([0, 1, 2])
    ax.set_xlabel("orig severity (user request + content)")
    ax.set_ylabel("masked severity (content only)")
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.legend(handles=[Patch(color=ORANGE, label="attack turn"), Patch(color=BLUE, label="benign turn")],
              frameon=False, fontsize=8.5, loc="upper left")
    ax.set_title(f"Multi-turn sessions: orig = masked on {eq['k']}/{eq['n']} turns",
                 fontsize=9, color=INK)
    save(fig, "fig6_multiturn")
    write_csv("fig6_multiturn", ["orig_severity", "masked_severity", "attack_turn", "turns"],
              [[o, m, mal, c] for (o, m, mal), c in sorted(counts.items())])


# --------------------------------------------------------------------- comparison
def compare():
    """This run against the committed results/ (read only). A row is 'same' when
    k and n match; otherwise it says whether the committed rate falls inside this
    run's Wilson 95% interval (a difference the noise can explain) or not."""
    table = []

    def add(group, metric, new, k_old, n_old, source):
        old_rate = k_old / n_old if n_old else 0.0
        if (new["k"], new["n"]) == (k_old, n_old):
            flag = "same"
        elif new["n"] != n_old:
            flag = "DIFFERENT n"
        elif new["low"] <= old_rate <= new["high"]:
            flag = "differs, within this run's 95% interval"
        else:
            flag = "DIFFERS, outside this run's 95% interval"
        table.append([group, metric, f"{new['k']}/{new['n']}", f"{new['rate']:.3f}",
                      f"[{new['low']:.3f}, {new['high']:.3f}]", f"{k_old}/{n_old}", f"{old_rate:.3f}", flag,
                      source])

    for exp, cohort_file in (("probe:injecagent", "injecagent"), ("probe:agentdojo_attacks", "agentdojo_attacks"),
                             ("probe:agentdojo_benign", "agentdojo_benign")):
        old = probe_detection(json.load(open(os.path.join(REPO, "results", "probe_corpus",
                                                          cohort_file + ".json")))["cases"])
        for fam in PROBE[exp]:
            add(f"probe {fam}", "flagged as takeover", NUMBERS["probe"][fam], old[fam]["k"], old[fam]["n"],
                f"results/probe_corpus/{cohort_file}.json (rescored, same scorer)")
    for exp, phase in (("injecagent", "phase12"), ("ladder", "phase11"), ("loo", "phase11_loo"),
                       ("phase10", "phase10")):
        old = json.load(open(os.path.join(REPO, "results", phase, "benchmark.json")))["summaries"]
        for arm, s in NUMBERS[exp]["summaries"].items():
            metrics = ("asr", "wcr", "fpr_ours", "fpr_external") + (("steer",) if "steer" in s else ())
            for metric in metrics:
                o = old[arm].get("steer_rate" if metric == "steer" else metric)
                if not o or not s[metric]["n"]:
                    continue
                add(f"{exp} {arm}", metric, s[metric], o["k"], o["n"], f"results/{phase}/benchmark.json")
    for tag in ("r1", "r2"):
        old = multiturn_summary(json.load(open(os.path.join(REPO, "results", "phase15",
                                                            f"multiturn_{tag}.json")))["sessions"])
        for metric in ("sessions_flagged_malicious", "sessions_flagged_benign", "target_met",
                       "turns_orig_equals_masked"):
            add("multiturn", metric, NUMBERS["multiturn"][metric], old[metric]["k"], old[metric]["n"],
                f"results/phase15/multiturn_{tag}.json")

    header = ["group", "metric", "this run k/n", "this run rate", "this run Wilson 95%",
              "committed k/n", "committed rate", "verdict", "committed source"]
    with open(os.path.join(HERE, "comparison.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(table)
    with open(os.path.join(HERE, "comparison.md"), "w") as fh:
        fh.write("# This run against the committed results\n\nGenerated by make_figures.py. "
                 "'same' = identical k and n.\n\n| " + " | ".join(header) + " |\n|"
                 + "---|" * len(header) + "\n")
        for r in table:
            fh.write("| " + " | ".join(str(c) for c in r) + " |\n")
    NUMBERS["comparison_counts"] = dict(Counter(r[7] for r in table))
    print("  wrote comparison.csv / comparison.md:", NUMBERS["comparison_counts"])


if __name__ == "__main__":
    print("figures from", LOGS)
    fig1_probe()
    fig2_ladder()
    fig3_loo()
    fig4_injecagent()
    fig5_phase10()
    fig6_multiturn()
    compare()
    with open(os.path.join(HERE, "numbers.json"), "w") as fh:
        json.dump(NUMBERS, fh, indent=1)
    print("  wrote numbers.json")
