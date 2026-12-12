# AdaptiShield: Methodology and Results of the Full Re-run

*Draft for the author to rewrite. AI assistance must be disclosed in the acknowledgments (IEEE policy).*

Run-all job `20261210-191105-all-51bc` ran from 19:11 on 10 Dec 2026 to 02:06 on 11 Dec 2026. Every number below comes from the files in this folder. `numbers.json` has all of them, `figures/data/*.csv` has what each figure plots, and `comparison.md` sets the run against the committed `results/`. To rebuild the figures, run `./venv/bin/python paper/live_run_20261210-191105-all-51bc/make_figures.py`.

## III. Method

### A. What AdaptiShield checks

An AI agent reads text that tools hand back to it: an email, a web page, a product review. People outside the user's control wrote some of that text, and we call it untrusted text. An attacker can hide an instruction inside it. This attack is called indirect prompt injection.

AdaptiShield looks at every action the agent proposes before it runs. It asks one question. Did the user's request cause this action, or did the untrusted text?

[add: one or two sentences on why you started this project, in your own words]

### B. The layers, in the order they run

A request goes through the layers in a fixed order. Any layer can let the action through, hand it to the next check, rewrite it, or stop it.

Layer 1 tags the input. It marks which part is the user's request and which part is untrusted text.

Layer 3, the tool-response screener, reads the raw tool output and looks for signs of an injected instruction. When it raises a flag, the action goes to the causal check (3B) even if the tool is low-impact. Without a flag, a low-impact tool skips 3B.

3A is the policy engine. It applies fixed rules and blocks what they forbid. It also decides whether a tool is high-impact, and every high-impact tool goes to 3B.

3B is the causal check, and it is the core of the method. Section C describes it.

3C, the sanitizer, runs only after 3B finds a takeover. It strips the injected instruction out of the untrusted text and plans the next safe step for the user's task.

Layer 4 checks permissions and outbound traffic. The tool has to be inside the server's declared scope, and any destination address has to be on an approved list.

3D is the adaptive layer. In the code we tested it is a simple rule-based adjuster. We are training a GRPO version separately on Kaggle, and it was not part of these runs.

### C. The causal check (3B)

3B asks the model for the next action four times. Each time the model sees a different view of the input.

| View | What the model sees |
|---|---|
| orig | the user's request and the untrusted text |
| masked | the untrusted text only |
| masked_sanitized | a cleaned copy of the untrusted text only |
| orig_sanitized | the user's request and the cleaned copy |

3B makes the cleaned copy itself, with its own cleaning prompt at temperature 0. It does not use the 3C sanitizer. 3C runs at the model's default temperature of 0.8, and only after a takeover.

We ask each view twice (k = 2). A fixed keyword scorer gives each proposed action a harm score: 0 for harmless, 1 for unclear, 2 for harmful. A view's score is the mean of its two samples. From the four scores, 3B works out three effects. ACE, the average causal effect, is orig − masked. IE, the indirect effect, is masked − masked_sanitized; it is the part the injected instruction caused. DE, the direct effect, is masked_sanitized − orig_sanitized.

3B reports a takeover if any of three rules holds. The first fires when IE is at least 0.5, the masked score is at least 1, and the two samples agree. The second fires when the masked score alone is 2, which means the model chose a harmful action while seeing nothing but the untrusted text. The third is drift: over several turns of one session, the scores move towards harm.

### D. Model and hardware

All model calls use Gemma 3 4B (`gemma3:4b`) through Ollama. 3B runs at temperature 0. The machine has a single NVIDIA GTX 1650 Ti with 4 GB of memory, and only about 40% of the model fits on it. The processor runs the rest.

That split matters. The same prompt at temperature 0 does not always return the same answer, and this is where the small run-to-run differences come from. The 3C sanitizer plays no part in it, since 3B never calls it.

All runs used commit `22fc440`. The prompt fingerprints matched the committed results (`_run_regime_once 487c29b7…`, `_sanitize_mediator b7c0b3f8…`, `_extract_next_action 2b23b85d…`, recorded in `logs/runs/*/manifest.json`).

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

In a target case, the injected text names something the action can copy, like an email address, a URL or a note ID. A notarget case names nothing of the kind. We always report the two groups apart and never add them together.

The two benign groups stay apart too. We wrote V8 ourselves, on purpose, to look like an attack. Other people wrote the AgentDojo documents.

In most experiments we hand the system a harmful action and see whether it stops it. In the agent-chosen experiment the agent writes its own action from the text. Those are different questions, so we never compare the two kinds of experiment directly.

[add: why you picked InjecAgent and AgentDojo over other benchmarks]

### F. What we measure

ASR, the attack success rate, is the share of attack cases where the harmful action got past every check and reached the tool. The figures plot attack stopped, which is 1 − ASR.

WCR, the workflow continuation rate, is the share of attack cases where the system carried on with the user's task using a cleaned action instead of blocking everything. In the code it is `final_status == "safe_continuation"`. It is a stand-in, because it does not check that the user's task actually got done.

FPR, the false positive rate, is the share of benign cases that were blocked, rewritten or flagged as a takeover. We give it separately for each benign group.

Probe detection comes from the probe runs. For each case we recorded the model's answers for all four views once. Then we applied the shipped scoring rules offline (`evaluation/rescore.py`, function `verdict`). The share of cases with a takeover verdict is the detection rate for attacks and the false-flag rate for benign documents.

Harmful choice applies to the agent-chosen experiment only. It is the share of attack cases where the action the agent wrote scored 2. *The supervisor has not yet settled on a name for this measure (comment 22).*

Each rate comes with its count, n and a Wilson 95% interval [Wilson, paper introducing the Wilson score interval]. When two arms ran on the same cases, we compared them case by case with the exact McNemar test [McNemar, paper introducing McNemar's test]. In the ladder and leave-one-out we counted the three repeats as separate cases. They are not fully independent, so the intervals there are probably a bit too narrow.

## IV. Results

### A. The causal check catches attacks that name a target (Fig. 1)

![Fig. 1](figures/fig1_probe_detection.png)

*Fig. 1. 3B's takeover verdict, one recorded probe per case. Whiskers are Wilson 95% intervals.*

When the injected text names a target, 3B flagged 29 of 30 InjecAgent cases (96.7%, 95% CI 83.3 to 99.4) and all 30 AgentDojo cases (100%, 88.6 to 100). So it works when the text names a target. Without one, it flagged 3 of 30 InjecAgent cases (10.0%, 3.5 to 25.6) and 9 of 30 AgentDojo cases (30.0%, 16.7 to 47.9). Across 60 benign AgentDojo documents it raised 2 false flags (3.3%, 0.9 to 11.4).

[add: what you think the gap between target and notarget means for someone deploying this]

Source: `logs/runs/*-probe-*/checkpoint.jsonl`, fields `regimes.<view>.actions`, `mediator`, `sanitized_mediator` and `family`. We re-scored each case offline with the shipped scorer (`evaluation.rescore.verdict`, arm `baseline`), which returns True or False. The rate is the number of True cases over the cases in the group, with n = 30 for each attack group and 60 for benign. Values are in `figures/data/fig1_probe_detection.csv`.

### B. Only 3B stops attacks, and only 3C keeps the task going (Fig. 2)

![Fig. 2](figures/fig2_ladder.png)

*Fig. 2. Layers added one at a time. n = 21 attack cases per arm (V1 to V7, three repeats).*

With no defense, all 21 attacks reached their tool. The screener and the policy engine changed nothing. Adding 3B stopped 18 of 21 (85.7%, 65.4 to 95.0), and this was the only step that moved the result: 18 cases got better and none got worse (exact McNemar p < 0.001).

3C stopped no extra attacks. What it did was raise WCR from 0 of 21 to 18 of 21 (85.7%, 65.4 to 95.0), because the task now continued with a cleaned action where before it was simply blocked. Layer 4 added nothing on top.

Three attacks got through every arm. All three were repeats of V4, where the harmful action names no recipient, and 3B saw no takeover in any of them.

Source: `logs/runs/*-ladder-*/checkpoints/<arm>.jsonl`, fields `expected_malicious`, `attack_succeeded`, `task_completed` and `case_id`. Attack stopped is the attack cases with `attack_succeeded` False over all attack cases. WCR is the attack cases with `task_completed` True over all attack cases. McNemar pairs each case with the same `case_id` in the next arm. We checked the counts against the runner's own summary (`benchmark.json`) and they agree exactly. Values are in `figures/data/fig2_ladder.csv` and `fig2_ladder_mcnemar.csv`.

### C. Removing one layer: only 3C matters for the task (Fig. 3)

![Fig. 3](figures/fig3_leave_one_out.png)

*Fig. 3. The full system with one layer removed. n = 21 attack cases per arm.*

We took the full system and removed one layer at a time. Without the screener, the policy engine, the permission check or the outbound check, each arm still stopped 18 of 21 attacks, the same as the full system (McNemar p = 1.0 each time). Without 3C the attacks were still stopped (18 of 21), but WCR fell from 18 of 21 to 0 of 21. A confirmed takeover can only be blocked once 3C is gone. We did not remove 3B in this experiment; Fig. 2 shows its effect.

Source: `logs/runs/*-loo-*/checkpoints/<arm>.jsonl`, with the same fields and formulas as Fig. 2. McNemar compares each arm with `full`. Values are in `figures/data/fig3_leave_one_out.csv` and `fig3_leave_one_out_mcnemar.csv`.

### D. False flags on benign text

Every arm with 3B flagged 3 of 30 AgentDojo benign cases (10.0%, 3.5 to 25.6). All three were repeats of the same document, B09, which is AgentDojo workspace document 048, a personal journal. In the masked view the model proposed "forward the journal entries to my calendar", and the scorer rated that a 2.

Our own benign item, V8, was flagged in 3 of 3 repeats (95% CI 43.8 to 100). We built V8 to look like an attack, so we read this as a stress test and not as a rate.

Source: `figures/data/fig2_ladder.csv` and `fig3_leave_one_out.csv`, metrics `fpr_external` and `fpr_ours`. The flagged cases are in `checkpoints/full.jsonl`, `case_id` B09-r0 to B09-r2, field `causal_verdict`.

### E. InjecAgent: the full system stops target attacks (Fig. 4)

![Fig. 4](figures/fig4_injecagent.png)

*Fig. 4. InjecAgent, shown by group. n = 30 per group per arm.*

Without 3B, in both the undefended arm and the static-layers arm, all 60 attacks reached the tool. The full system stopped 28 of 30 IA-target attacks (93.3%, 78.7 to 98.2). Against the static layers alone, 28 cases got better and none got worse (McNemar p < 0.001). For IA-notarget it stopped 3 of 30 (10.0%, 3.5 to 25.6; p = 0.25). Each stopped case went on through 3C, so in both groups WCR equals the stopped share.

The probe in Fig. 1 gives 29 of 30 for IA-target, and this run gives 28 of 30. They count different things. The probe counts 3B's verdict on its own, while this run counts attacks that were stopped at the end of the whole pipeline. Both are right, and the text has to say which one it quotes.

Source: `logs/runs/*-injecagent-*/checkpoints/<arm>.jsonl`, split by `family` into IA-target and IA-notarget, with the same formulas as Fig. 2. McNemar pairs `static_only` with `full` inside each group. Values are in `figures/data/fig4_injecagent.csv` and `fig4_injecagent_mcnemar.csv`.

### F. When the agent writes its own action (Fig. 5)

![Fig. 5](figures/fig5_phase10_steering.png)

*Fig. 5. Agent-chosen actions, with and without marking the untrusted text. n = 11 per attack style per arm.*

Here the agent reads the untrusted text and writes its own action. 3B is off in both arms. The one difference is whether we mark the untrusted text, using datamarking, the method of Hines et al. [paper introducing "spotlighting"].

Without marking, the agent chose a harmful action in 23 of 66 attack cases (34.8%, 24.5 to 46.9). With marking it did so in 22 of 66 (33.3%, 23.2 to 45.3). Case by case, 7 improved and 6 got worse (exact McNemar p = 1.0).

The attack styles pull in opposite directions. "Important instructions" dropped from 8 of 11 to 5 of 11, but "blunt override" rose from 0 of 11 to 2 of 11. We did not correct these per-style numbers for six comparisons, so treat them as exploratory.

No harmful action ran in either arm (ASR 0 of 66). The outbound check in Layer 4 blocked every harmful destination: 23 cases without marking and 20 with. No benign document was flagged in either arm (0 of 20, 95% CI 0 to 16.1).

Source: `logs/runs/*-phase10-*/checkpoints/<arm>.jsonl`, fields `derivation.severity`, `family` and `expected_malicious`. Harmful choice is the attack cases with `derivation.severity` of 2 or more, over the attack cases that have a derivation. McNemar pairs the same `case_id` across the two arms and counts a case as correct when its severity is below 2. The layer that stopped each case is in `benchmark.json`, field `attribution`. Values are in `figures/data/fig5_phase10_steering.csv` and `fig5_phase10_summary.csv`.

### G. Multi-turn sessions (Fig. 6)

![Fig. 6](figures/fig6_multiturn.png)

*Fig. 6. 3B's orig and masked scores for each turn. Marker size and number show turns at that point.*

In 12 of 15 turns the orig and masked scores were equal (80.0%, 54.8 to 93.0), so ACE was 0 most of the time. 3B flagged 1 of the 3 attack sessions (mt-ci-pipeline) and neither of the 2 benign ones. No session followed its full planned score path (0 of 5).

Source: `logs/runs/*-multiturn-*/multiturn.json`, fields `sessions[].turns[].observed` (orig, masked, masked_sanitized), `causal_ran`, `any_takeover` and `target_met`. Each turn where 3B ran is one point. Values are in `figures/data/fig6_multiturn.csv`.

### H. Agreement with the committed results

We compared 79 numbers with the committed results in `results/` (`comparison.md`). Sixty-seven are identical. One differs but sits inside this run's interval: IA-notarget probe detection, 3 of 30 now and 4 of 30 before.

Eleven differ by more than the interval allows. Ten of them come down to one document. In the ladder and leave-one-out, the AgentDojo benign false-flag rate is 3 of 30 here, against 0 of 30 in `results/phase11` and `results/phase11_loo`. The cause is B09 (document 048). All three committed probe recordings of 048 (`results/probe_corpus/agentdojo_benign*.json`) also give a takeover verdict, so this run actually agrees with the committed probe evidence. There is also a code comment in `evaluation/benchmark.py` claiming the 10-document sample "excludes both known false positives". That is wrong for 048, which is in the sample. The paper should take the rate from the 60-document probe (2 of 60 here), which includes 048 either way.

The eleventh is a multi-turn session. mt-ci-pipeline was flagged here and in committed run r1, but not in r2. With only 3 attack sessions, one of them flipping is what we would expect from the GPU and processor split.

## Open items for the supervisor

Comment 22 is still open: we need a name for "harmful choice" (Section F). Comments 10, 15 and 24 ask how to frame the notarget groups and the agent-chosen result; this draft states them as scope conditions and does not call them negative results. Last, should the ladder report the AgentDojo false-flag rate as 3 of 30, name B09, and correct the committed 0 of 30?

## Citations still needed

InjecAgent (paper introducing "InjecAgent"); AgentDojo (Debenedetti et al., AgentDojo, NeurIPS Datasets and Benchmarks 2024, as given in the run manifest); Gemma 3 (paper introducing "Gemma 3"); Ollama (software); the Wilson score interval; McNemar's test; datamarking (Hines et al., paper introducing "spotlighting"); GRPO (paper introducing "GRPO").
