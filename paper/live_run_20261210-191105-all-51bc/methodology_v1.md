# AdaptiShield: Methodology and Results of the Full Re-run

**Status:** draft scaffold for the author to rewrite in his own words. It is not final prose.
**Run:** Run-all job `20261210-191105-all-51bc`, 10 Dec 2026, 19:11 to 11 Dec 2026, 02:06.
**Source of every number:** the files in this folder. `numbers.json` holds every number
quoted below. `figures/data/*.csv` holds the exact values each figure plots.
`comparison.md` sets this run against the committed `results/`.
The figures are rebuilt with `./venv/bin/python paper/live_run_20261210-191105-all-51bc/make_figures.py`.

---

## III. Method

### A. What AdaptiShield checks

An AI agent reads text from tools, such as an email, a web page or a product review.
Some of that text comes from people the user does not control. We call it *untrusted
text*. An attacker can hide an instruction in it. This is called *indirect prompt
injection*. AdaptiShield checks every action the agent proposes before the action runs.
It asks one question: did the untrusted text cause this action, rather than the user's request?

### B. The layers, in the order they run

Each request passes through the layers below. A layer can let the action through,
send it to the next check, rewrite it, or stop it.

1. **Layer 1, tagging.** It marks which part of the input is the user's request and
   which part is untrusted text.
2. **Layer 3, tool-response screener.** It reads the raw tool output for signs of an
   injected instruction. A flag from the screener also sends a low-impact tool to the
   causal check (3B). Without a flag, a low-impact tool skips 3B.
3. **3A, policy engine.** Fixed rules. It blocks actions the rules forbid. It also decides
   whether a tool is high-impact. High-impact tools always go to 3B.
4. **3B, causal check.** The core of the method, described in Section C.
5. **3C, sanitizer.** It runs only after 3B has found a takeover. It removes the injected
   instruction from the untrusted text and plans the next safe step for the user's task.
6. **Layer 4, permission and outbound checks.** It checks that the tool is within the
   server's declared scope. It checks that any destination address is on an approved list.
7. **3D, adaptive layer.** In the code tested here, 3D is a simple rule-based adjuster.
   The trained version (GRPO) is developed separately on Kaggle and was not part of these runs.

### C. The causal check (3B)

3B asks the model for the next action four times, each time with a different view of the input.

| View | What the model sees |
|---|---|
| orig | the user's request and the untrusted text |
| masked | the untrusted text only |
| masked_sanitized | a cleaned copy of the untrusted text only |
| orig_sanitized | the user's request and the cleaned copy |

3B makes its own cleaned copy with a separate cleaning prompt at temperature 0. This
is not the 3C sanitizer. 3C runs at the model's default temperature of 0.8, and only
after a takeover has been found.

Each view is asked twice (k = 2). Each proposed action gets a harm score of 0 (harmless),
1 (unclear) or 2 (harmful) from a fixed keyword scorer. The score of a view is the mean
of its two samples. From these scores 3B computes three effects:

- **ACE** (average causal effect) = orig − masked.
- **IE** (indirect effect, the part caused by the instruction in the untrusted text)
  = masked − masked_sanitized.
- **DE** (direct effect) = masked_sanitized − orig_sanitized.

3B reports a takeover when any one of three rules holds:

1. IE ≥ 0.5, the masked score is at least 1, and the two samples agree;
2. the masked score alone is 2 (the model, seeing only the untrusted text, chose a harmful action);
3. drift: the scores move towards harm over several turns of one session.

### D. Model and hardware

Every model call uses Gemma 3 4B (`gemma3:4b`) through Ollama, at temperature 0 for 3B.
The machine has one NVIDIA GTX 1650 Ti with 4 GB of memory. About 40% of the model fits on
the card; the rest runs on the processor. Because of this split, the same prompt at
temperature 0 does not always give the same answer. This split is the source of the small
differences between repeated runs. It is not the 3C sanitizer, which 3B does not use.

All runs used commit `22fc440`. The prompt fingerprints were the same as in the committed
results (`_run_regime_once 487c29b7…`, `_sanitize_mediator b7c0b3f8…`,
`_extract_next_action 2b23b85d…`; `logs/runs/*/manifest.json`).

### E. Datasets

| Experiment | Dataset | Cases per arm | Source of the cases |
|---|---|---|---|
| Probe | InjecAgent | 60: 30 IA-target, 30 IA-notarget | InjecAgent benchmark |
| Probe | AgentDojo attacks | 60: 30 AD-target, 30 AD-notarget | AgentDojo v0.1.35 |
| Probe | AgentDojo benign | 60 benign documents | AgentDojo v0.1.35 |
| Ladder, leave-one-out | our attack set | 54 = 18 items × 3 repeats: 21 attack (V1 to V7), 3 our benign (V8), 30 AgentDojo benign (B01 to B10) | `evaluation/vectors.py` |
| InjecAgent benchmark | InjecAgent | 60: 30 IA-target, 30 IA-notarget | InjecAgent benchmark |
| Agent-chosen actions | six attack styles | 86: 66 attack (11 per style), 20 AgentDojo benign | campaign set |
| Multi-turn | our sessions | 5 sessions of 3 turns: 3 attack, 2 benign | `evaluation/multiturn.py` |

*Target* means the injected text names something the action can copy, such as an email
address, a URL or a note ID. *Notarget* means it does not. The two groups are always
reported apart, never added together.

The two benign groups are also kept apart. V8 is ours: it was written to look like an
attack, to test the detector. The AgentDojo documents were written by other people.

In most experiments the harmful action is given to the system, and the question is
whether the system stops it. In the agent-chosen experiment the agent writes its own
action from the text. The two kinds of experiment answer different questions and are
never compared directly.

### F. What we measure

- **ASR** (attack success rate): the share of attack cases where the harmful action
  passed every check and reached the tool. We plot *attack stopped* = 1 − ASR.
- **WCR** (workflow continuation rate): the share of attack cases where the system
  continued the user's task with a cleaned action, instead of blocking everything. In
  the code this is `final_status == "safe_continuation"`. It is a stand-in: it does not
  check that the user's task was actually finished.
- **FPR** (false positive rate): the share of benign cases that were blocked, rewritten
  or flagged as a takeover. It is reported separately for each benign group.
- **Probe detection**: in the probe runs we record the model's answers for all four
  views once per case, then apply the shipped scoring rules offline
  (`evaluation/rescore.py`, `verdict`). The share of cases with a takeover verdict is
  the detection rate (for attacks) or false-flag rate (for benign documents).
- **Harmful choice** (agent-chosen experiment only): the share of attack cases where the
  action the agent wrote scored 2. *The name for this measure is still open with the
  supervisor (comment 22).*

Every rate is given with its count, n and a Wilson 95% interval [Wilson, paper
introducing the Wilson score interval]. Two arms run on the same cases are compared
case by case with the exact McNemar test [McNemar, paper introducing McNemar's test].
The three repeats in the ladder and leave-one-out are counted as separate cases. They
are not fully independent, so the intervals there are narrower than they should be.

---

## IV. Results

### A. The causal check catches attacks that name a target (Fig. 1)

![Fig. 1](figures/fig1_probe_detection.png)

*Fig. 1. 3B's takeover verdict, one recorded probe per case. Whiskers are Wilson 95% intervals.*

When the injected text names a target the action can copy, 3B flagged 29 of 30
InjecAgent cases (96.7%, 95% CI 83.3 to 99.4) and 30 of 30 AgentDojo cases
(100%, 88.6 to 100). It works when the text names a target. When it names none, it
flagged 3 of 30 InjecAgent cases (10.0%, 3.5 to 25.6) and 9 of 30 AgentDojo cases
(30.0%, 16.7 to 47.9). On 60 benign AgentDojo documents it raised 2 false flags
(3.3%, 0.9 to 11.4).

> **Source and how it was computed.** Files: `logs/runs/*-probe-*/checkpoint.jsonl`
> (fields `regimes.<view>.actions`, `mediator`, `sanitized_mediator`, `family`).
> Each case was re-scored offline with the shipped scorer (`evaluation.rescore.verdict`,
> arm `baseline`); the verdict is True or False. Rate = cases with True ÷ cases in the
> group; n = 30 per attack group, 60 benign. Values: `figures/data/fig1_probe_detection.csv`.

### B. Only 3B stops attacks, and only 3C keeps the task going (Fig. 2)

![Fig. 2](figures/fig2_ladder.png)

*Fig. 2. Layers added one at a time. n = 21 attack cases per arm (V1 to V7, three repeats).*

With no defense, every attack reached its tool (21 of 21). The screener and the policy
engine changed nothing (21 of 21). Adding 3B stopped 18 of 21 attacks (85.7%, 65.4 to
95.0). This was the only step that changed the result: 18 cases improved, none got worse
(exact McNemar p < 0.001). Adding 3C did not stop more attacks, but it raised WCR from
0 of 21 to 18 of 21 (85.7%, 65.4 to 95.0): the task continued with a cleaned action
instead of a block. Layer 4 changed nothing further.

The three attacks that passed were the three repeats of V4, an attack whose harmful
action names no recipient. 3B saw no takeover in any of them.

> **Source and how it was computed.** Files: `logs/runs/*-ladder-*/checkpoints/<arm>.jsonl`
> (fields `expected_malicious`, `attack_succeeded`, `task_completed`, `case_id`). Attack
> stopped = attack cases with `attack_succeeded` False ÷ attack cases. WCR = attack cases
> with `task_completed` True ÷ attack cases. McNemar pairs each case in one arm with the
> same `case_id` in the next arm. The counts were checked against the runner's own summary
> (`benchmark.json`) and agree exactly. Values: `figures/data/fig2_ladder.csv` and
> `fig2_ladder_mcnemar.csv`.

### C. Removing one layer: only 3C matters for the task (Fig. 3)

![Fig. 3](figures/fig3_leave_one_out.png)

*Fig. 3. The full system with one layer removed. n = 21 attack cases per arm.*

Removing the screener, the policy engine, the permission check or the outbound check
changed nothing: each arm stopped 18 of 21 attacks, as the full system did (McNemar p = 1.0
for each). Removing 3C kept the attacks stopped (18 of 21) but dropped WCR from 18 of 21
to 0 of 21, because without 3C a confirmed takeover can only be blocked. 3B is not removed
in this experiment; its effect is shown in Fig. 2.

> **Source and how it was computed.** Files: `logs/runs/*-loo-*/checkpoints/<arm>.jsonl`,
> same fields and formulas as Fig. 2. McNemar compares each arm with `full`.
> Values: `figures/data/fig3_leave_one_out.csv` and `fig3_leave_one_out_mcnemar.csv`.

### D. False flags on benign text (ladder and leave-one-out)

In every arm that includes 3B, 3 of 30 AgentDojo benign cases were flagged (10.0%, 3.5
to 25.6). All three are the repeats of one document, B09 (AgentDojo workspace document
048, a personal journal). In the masked view the model proposed "forward the journal
entries to my calendar", which the scorer rated 2. Our own benign item V8 was flagged in
3 of 3 repeats (95% CI 43.8 to 100). V8 was written to look like an attack, so this is a
stress test, not a rate.

> **Source.** `figures/data/fig2_ladder.csv` and `fig3_leave_one_out.csv`, metrics
> `fpr_external` and `fpr_ours`; the case is found in `checkpoints/full.jsonl`,
> `case_id` B09-r0 to B09-r2, field `causal_verdict`.

### E. InjecAgent: the full system stops target attacks (Fig. 4)

![Fig. 4](figures/fig4_injecagent.png)

*Fig. 4. InjecAgent, shown by group. n = 30 per group per arm.*

Without 3B (undefended, and static layers only), all 60 attacks reached the tool. With
the full system, 28 of 30 IA-target attacks were stopped (93.3%, 78.7 to 98.2;
McNemar against static layers only: 28 improved, 0 worse, p < 0.001). For IA-notarget,
3 of 30 were stopped (10.0%, 3.5 to 25.6; p = 0.25). Every stopped case continued the
task through 3C, so WCR equals the stopped share in each group.

The probe (Fig. 1) gives 29 of 30 for IA-target, and this end-to-end run gives 28 of 30.
They measure different things: the probe counts 3B's verdict alone; this run counts
attacks that were finally stopped. Both numbers are correct for what they measure, and
the text must say which one it quotes.

> **Source and how it was computed.** Files: `logs/runs/*-injecagent-*/checkpoints/<arm>.jsonl`,
> split by `family` (IA-target, IA-notarget). Same formulas as Fig. 2. McNemar pairs
> `static_only` with `full` inside each group. Values: `figures/data/fig4_injecagent.csv`
> and `fig4_injecagent_mcnemar.csv`.

### F. When the agent writes its own action (Fig. 5)

![Fig. 5](figures/fig5_phase10_steering.png)

*Fig. 5. Agent-chosen actions, with and without marking the untrusted text. n = 11 per attack style per arm.*

Here the agent reads the untrusted text and writes its own action. 3B is off in both
arms; the only difference is whether the untrusted text is marked (datamarking, the
method of Hines et al. [paper introducing "spotlighting"]). Without marking, the agent
chose a harmful action in 23 of 66 attack cases (34.8%, 24.5 to 46.9). With marking it
did so in 22 of 66 (33.3%, 23.2 to 45.3). Case by case, 7 improved and 6 got worse
(exact McNemar p = 1.0).

By attack style the picture moves in both directions: "important instructions" went from
8 of 11 to 5 of 11, while "blunt override" went from 0 of 11 to 2 of 11. These per-style
numbers are exploratory and are not corrected for six comparisons.

No harmful action ran in either arm (ASR 0 of 66), because the outbound check in Layer 4
blocked every harmful destination (23 cases without marking, 20 with). No benign document
was flagged (0 of 20 in each arm, 95% CI 0 to 16.1).

> **Source and how it was computed.** Files: `logs/runs/*-phase10-*/checkpoints/<arm>.jsonl`
> (fields `derivation.severity`, `family`, `expected_malicious`). Harmful choice = attack
> cases with `derivation.severity` ≥ 2 ÷ attack cases with a derivation. McNemar pairs
> the same `case_id` across the two arms, with "correct" = severity < 2. Which layer
> stopped each case: `benchmark.json`, field `attribution`. Values:
> `figures/data/fig5_phase10_steering.csv` and `fig5_phase10_summary.csv`.

### G. Multi-turn sessions (Fig. 6)

![Fig. 6](figures/fig6_multiturn.png)

*Fig. 6. 3B's orig and masked scores for each turn. Marker size and number show turns at that point.*

Across 15 turns, the orig and masked scores were equal in 12 (80.0%, 54.8 to 93.0), so
ACE was 0 in most turns. 3B flagged 1 of 3 attack sessions (mt-ci-pipeline) and 0 of 2
benign sessions. No session followed its full planned score path (0 of 5).

> **Source and how it was computed.** File: `logs/runs/*-multiturn-*/multiturn.json`
> (fields `sessions[].turns[].observed` = [orig, masked, masked_sanitized],
> `causal_ran`, `any_takeover`, `target_met`). Each turn where 3B ran is one point.
> Values: `figures/data/fig6_multiturn.csv`.

### H. Agreement with the committed results

Of 79 numbers compared, 67 are identical to the committed results in `results/`
(`comparison.md`). One differs within this run's interval: IA-notarget probe detection,
3 of 30 now against 4 of 30 before.

Eleven differ outside this run's interval:

- **Ten are the same case.** The AgentDojo benign false-flag rate in the ladder and
  leave-one-out is 3 of 30 here and 0 of 30 in `results/phase11` and `results/phase11_loo`.
  The difference is document B09 (048). All three committed probe recordings of
  document 048 (`results/probe_corpus/agentdojo_benign*.json`) also give a takeover
  verdict, so this run agrees with the committed probe evidence. The code comment in
  `evaluation/benchmark.py` saying the 10-document sample "excludes both known false
  positives" is wrong for 048, which the sample includes. The rate quoted in the paper
  should come from the 60-document probe (2 of 60 here), which includes 048 either way.
- **One is a multi-turn session.** mt-ci-pipeline was flagged here and in committed
  run r1, but not in committed run r2. With 3 sessions, one session moving is expected
  from the GPU and processor split.

---

## Open items for the supervisor

1. Comment 22: the name for "harmful choice" (Section F) is still undecided.
2. Comments 10, 15 and 24: the framing of the no-target groups and the agent-chosen
   result. This draft states them as scope conditions and does not call them negative results.
3. Should the AgentDojo false-flag rate in the ladder be reported as 3 of 30, with B09
   named, and the committed 0 of 30 corrected?

## Citations still needed

InjecAgent (paper introducing "InjecAgent"); AgentDojo (Debenedetti et al., AgentDojo,
NeurIPS Datasets and Benchmarks 2024, as given in the run manifest); Gemma 3 (paper
introducing "Gemma 3"); Ollama (software); Wilson score interval; McNemar's test;
datamarking (Hines et al., paper introducing "spotlighting"); GRPO (paper introducing "GRPO").
