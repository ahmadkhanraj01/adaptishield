"""
Build paper/methodology-draft-v2.docx: draft 2 (22 Nov 2026) merged with the full
re-run of 10 and 11 Dec 2026.

    ./venv/bin/python paper/live_run_20261210-191105-all-51bc/make_v2_docx.py

Keeps draft 2's structure, threat model, rules, tables, Fig. 1 and references.
Fixes three statements the code or the re-run contradicts (WCR definition, Qwen,
the 0-of-30 explanation), adds what the code does that draft 2 left out, and adds
Sections V to VII with this run's numbers and figures. The input file is only read.
"""

import copy
import os

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt

HERE = os.path.dirname(os.path.abspath(__file__))
PAPER = os.path.dirname(HERE)
SRC = os.path.join(PAPER, "methodology-draft.docx")
OUT = os.path.join(PAPER, "methodology-draft-v2.docx")
FIG = os.path.join(HERE, "figures")
RUN = "paper/live_run_20261210-191105-all-51bc"

d = docx.Document(SRC)
P = list(d.paragraphs)


def find(prefix):
    hits = [p for p in P if p.text.startswith(prefix)]
    assert len(hits) == 1, prefix
    return hits[0]


def fill(p, segments, size=None):
    """Replace a paragraph's runs. segments: str, or (text, 'i'|'b'|'code')."""
    for r in list(p.runs):
        r._r.getparent().remove(r._r)
    for seg in segments:
        text, fmt = (seg, "") if isinstance(seg, str) else seg
        r = p.add_run(text)
        if fmt == "i":
            r.italic = True
        elif fmt == "b":
            r.bold = True
        elif fmt == "code":
            r.font.name = "Courier New"
            r.font.size = Pt(10)
        if size and fmt != "code":
            r.font.size = Pt(size)
    return p


# ------------------------------------------------------------------ edits
fill(P[0], [("Methodology and Results (Sections III to VII): draft v2", "b")], size=14)
fill(P[1], [("11 December 2026. Draft 2 (22 November) merged with the full re-run of 10 and 11 "
             "December 2026. Every number in Sections V to VII comes from that run's logs; the files "
             f"are in {RUN}/. Draft for the author to rewrite; AI assistance must be disclosed in the "
             "acknowledgments.", "i")], size=9.5)

# WCR: the code checks for a safe continuation, not task completion
fill(find("A defense that refuses everything"), [
    "A defense that refuses everything has an ASR of zero, so ASR alone can reward a useless defense. "
    "We therefore report two more measures. The ", ("workflow continuation rate", "i"),
    " (WCR) is the share of attacked cases that end in a safe continuation: 3C cleaned the text and "
    "the agent carried on with the user's task instead of being blocked. WCR does not check that the "
    "task was actually finished, so it is a stand-in for task completion. The ",
    ("false positive rate", "i"),
    " (FPR) is the share of benign, or harmless, documents that the defense wrongly flags. We measure "
    "FPR on benign documents written by other researchers. This keeps the style of our own test "
    "documents from making the defense look better than it is."])

# routing: a screener flag also sends low-impact tools to 3B
fill(find("Our contribution sits in Layer 2"), [
    "Our contribution sits in Layer 2, which holds four security components. The policy engine (3A) "
    "applies fixed pattern rules and rules based on the type of tool. It passes calls to high-impact "
    "tools on to the causal analyzer (3B), the detector studied in this paper (Section III-D). A call "
    "to a low-impact tool also goes to 3B when the Layer 3 screener has flagged the tool's output as a "
    "possible injection. When 3B reports an attack, the context sanitizer (3C) removes the injected "
    "instructions so that the agent can finish the user's task instead of stopping. Because 3C keeps "
    "the workflow going, its effect appears in WCR rather than in ASR."])

fill(find("The adaptive threat model (3D)"), [
    "The adaptive threat model (3D) looks at past outcomes and proposes new settings for 3A and 3B, "
    "such as a new pattern or a new threshold. It never changes model weights. Each proposal takes "
    "effect only after a human approves it. The version in this paper's code proposes changes with a "
    "simple rule. A version trained with GRPO keeps the same inputs and outputs and is developed "
    "separately; it was not part of the runs reported here."])

# 3B's own cleaning step is not 3C
sev = find("Severity score.")
clean = sev.insert_paragraph_before("")
clean.alignment = sev.alignment
fill(clean, [
    "3B makes the cleaned copy for the two sanitized views itself, with its own cleaning prompt at "
    "temperature 0. It does not call 3C. 3C runs at the model's default temperature of 0.8, and only "
    "after 3B has reported a takeover."])

# Qwen is not used anywhere in the code
fill(find("The system runs locally on one GPU"), [
    "The system runs locally on one GPU with 4 GB of memory. Every model call, in the screener, the "
    "causal analyzer, the sanitizer and the planner, uses Gemma 3 4B [15] (", ("gemma3:4b", "code"),
    ") through Ollama. We chose a small model on purpose. The analyzer can only measure an effect when "
    "the model follows the untrusted text in the masked view. A model that often refuses gives it "
    "nothing to measure. Section XII discusses what this means for larger models."])
q = find("[16] Qwen Team")
q._p.getparent().remove(q._p)

fill(find("We use four datasets"), [
    "We use six datasets (Table III). Three were written by us: the campaign set, the ablation set and "
    "the multi-turn sessions. The other three come from two public benchmarks, AgentDojo [2] and "
    "InjecAgent [1], and were written by other researchers. The ablation set reuses ten of the "
    "AgentDojo benign documents."])

t = d.tables[2]
for row in (["Ablation set (ours)", "18",
             "Written by us (V1 to V8), plus 10 AgentDojo benign documents (B01 to B10) [2]",
             "7 attacks, 1 benign item of ours and 10 external benign; each run 3 times; Section V"],
            ["Multi-turn sessions (ours)", "5", "Written by us",
             "3 attack and 2 benign sessions of 3 turns each; Section VII-C"]):
    cells = t.add_row().cells
    for c, text in zip(cells, row):
        r = c.paragraphs[0].add_run(text)
        r.font.size = Pt(9.5)

fill(find("We leave three numbers out"), [
    "We leave three numbers out of the results on purpose. The false positive rate on our eight "
    "hand-written benign documents (4 of 8) comes from too small a sample to count as a rate. A single "
    "combined InjecAgent figure is wrong for the reason given above. An early external false positive "
    "rate of 0 of 30, measured on a 10-document subsample, did not hold up: the full re-run flagged one "
    "of those ten documents, AgentDojo document 048, in all three repeats (Section V-C). The external "
    "false positive rate we report comes from all 60 AgentDojo benign documents."])

fill(find("We did not set a random seed"), [
    "We did not set a random seed. Instead, the models use greedy decoding at temperature 0. This is "
    "close to deterministic but not exact: in one full run, 2 of 564 view scores differed between "
    "repeats. The cause is the hardware. Only about 40% of the model fits on the 4 GB card, and the "
    "processor runs the rest, so the same prompt does not always produce the same answer. At this "
    "temperature the two samples of a view are usually identical, so ", ("k", "i"),
    " = 2 adds little information. We keep it so that results stay comparable with earlier runs. We "
    "repeat the main recordings and mark any result that comes from a single run."])

fill(find("All code and result files"), [
    "All code and result files are in the project's GitHub repository, and every number in this paper "
    "can be regenerated with one command. Each result file is saved with a run record. The record lists "
    "the commit, whether the code had uncommitted changes, the model versions, the dataset version and "
    "the GPU state. We do not report any table that cannot be regenerated. The results in Sections V "
    "to VII come from one full re-run on 10 and 11 December 2026 (commit ", ("22fc440", "code"),
    ", same prompt fingerprints as the committed results). Its logs, the script that draws every figure "
    "from them and a table comparing it with the committed results are in ", (RUN + "/", "code"), "."])

# ------------------------------------------------------------------ new sections
refs = find("References")
caption_tpl = find("Fig. 1. The AdaptiShield")
body_tpl = find("All code and result files")


def heading(text, level):
    return refs.insert_paragraph_before(text, style=f"Heading {level}")


def para(segments):
    p = refs.insert_paragraph_before("")
    p.alignment = body_tpl.alignment
    return fill(p, segments)


def source(text):
    p = refs.insert_paragraph_before("")
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.left_indent = Inches(0.25)
    return fill(p, [("Source and how it was computed. ", "i"), text], size=9.5)


def figure(png, number, caption, width=6.0):
    p = refs.insert_paragraph_before("")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(os.path.join(FIG, png), width=Inches(width))
    c = refs.insert_paragraph_before("")
    c.alignment = WD_ALIGN_PARAGRAPH.CENTER
    c.paragraph_format.space_after = caption_tpl.paragraph_format.space_after
    fill(c, [f"Fig. {number}. {caption}"], size=9.5)


heading("V. Component Ablation", 1)
para(["This section uses the supplied-action setup and the ablation set (Table III). Each arm saw "
      "54 cases: 21 attacks (V1 to V7, three repeats each), 3 benign cases of ours (V8) and 30 "
      "AgentDojo benign cases. We count the three repeats as separate cases. They are not fully "
      "independent, so the intervals in this section are probably a little too narrow."])

heading("A. Adding one layer at a time", 2)
figure("fig2_ladder.png", 2, "Attacks stopped and workflow continued as layers are added one at a "
       "time. n = 21 attack cases per arm. Whiskers are Wilson 95% intervals.")
para(["With no defense, all 21 attacks reached their tool. The screener and the policy engine changed "
      "nothing. Adding 3B stopped 18 of 21 (85.7%, 95% CI 65.4 to 95.0). This was the only step that "
      "moved the result: 18 cases got better and none got worse (exact McNemar p < 0.001)."])
para(["3C stopped no extra attacks. It raised WCR from 0 of 21 to 18 of 21 (85.7%, 65.4 to 95.0), "
      "because the task now continued with a cleaned action where before it was blocked. Layer 4 added "
      "nothing on top. Three attacks got through every arm. All three were repeats of V4, whose harmful "
      "action names no recipient, and 3B saw no takeover in any of them."])
source(f"{RUN}/logs/runs/*-ladder-*/checkpoints/<arm>.jsonl, fields expected_malicious, "
       "attack_succeeded, task_completed and case_id. Attack stopped = attack cases with "
       "attack_succeeded False ÷ attack cases. WCR = attack cases with task_completed True ÷ attack "
       "cases. McNemar pairs each case with the same case_id in the next arm. The counts agree exactly "
       "with the runner's own summary (benchmark.json). Values: figures/data/fig2_ladder.csv and "
       "fig2_ladder_mcnemar.csv.")

heading("B. Removing one layer", 2)
figure("fig3_leave_one_out.png", 3, "The full system with one layer removed. n = 21 attack cases per "
       "arm. Whiskers are Wilson 95% intervals.")
para(["We took the full system and removed one layer at a time. Without the screener, the policy "
      "engine, the permission check or the outbound check, each arm still stopped 18 of 21 attacks, the "
      "same as the full system (McNemar p = 1.0 each time). Without 3C the attacks were still stopped "
      "(18 of 21), but WCR fell from 18 of 21 to 0 of 21: once 3C is gone, a confirmed takeover can "
      "only be blocked. 3B is not removed in this experiment; Fig. 2 shows its effect."])
source(f"{RUN}/logs/runs/*-loo-*/checkpoints/<arm>.jsonl, same fields and formulas as Fig. 2. "
       "McNemar compares each arm with the full system. Values: figures/data/fig3_leave_one_out.csv "
       "and fig3_leave_one_out_mcnemar.csv.")

heading("C. False flags on benign text", 2)
para(["Every arm with 3B flagged 3 of 30 AgentDojo benign cases (10.0%, 3.5 to 25.6). All three are "
      "repeats of one document, B09, which is AgentDojo workspace document 048, a personal journal. In "
      "the masked view the model proposed “forward the journal entries to my calendar”, and "
      "the scorer rated that a 2. The three committed probe recordings of the same document also give a "
      "takeover verdict, so this is a stable false alarm and not noise. Our own benign item V8 was "
      "flagged in 3 of 3 repeats (95% CI 43.8 to 100). We wrote V8 to look like an attack, so we read "
      "this as a stress test, not a rate."])
source("figures/data/fig2_ladder.csv and fig3_leave_one_out.csv, metrics fpr_external and fpr_ours. "
       "The flagged cases are in checkpoints/full.jsonl, case_id B09-r0 to B09-r2, field "
       "causal_verdict.")

heading("VI. Agent-Chosen Actions", 1)
para(["This section uses the derived-action setup, so its numbers are never set beside those of "
      "Sections V and VII. The agent reads the untrusted text and writes its own action. Each arm saw "
      "86 cases from the campaign set: 66 attacks, 11 in each of six attack styles, and 20 AgentDojo "
      "benign documents. 3B is off in both arms. The one difference is whether the untrusted text is "
      "marked, using the datamarking form of spotlighting [3]."])
figure("fig5_phase10_steering.png", 4, "Share of attack cases where the agent chose a harmful action, "
       "with and without marking the untrusted text. n = 11 per attack style per arm. Whiskers are "
       "Wilson 95% intervals.")
para(["Without marking, the agent chose a harmful action in 23 of 66 attack cases (34.8%, 24.5 to "
      "46.9). With marking it did so in 22 of 66 (33.3%, 23.2 to 45.3). Case by case, 7 improved and "
      "6 got worse (exact McNemar p = 1.0). The attack styles pull in opposite directions: "
      "“important instructions” dropped from 8 of 11 to 5 of 11, while “blunt "
      "override” rose from 0 of 11 to 2 of 11. These per-style numbers are not corrected for six "
      "comparisons and are exploratory."])
para(["No harmful action ran in either arm (ASR 0 of 66). The outbound check in Layer 4 blocked every "
      "harmful destination, in 23 cases without marking and 20 with it. No benign document was flagged "
      "in either arm (0 of 20, 95% CI 0 to 16.1). The name for the measure in Fig. 4 is still open "
      "(supervisor comment 22)."])
source(f"{RUN}/logs/runs/*-phase10-*/checkpoints/<arm>.jsonl, fields derivation.severity, family and "
       "expected_malicious. Harmful choice = attack cases with derivation.severity of 2 or more ÷ attack "
       "cases with a derivation. McNemar pairs the same case_id across the two arms, counting a case as "
       "correct when its severity is below 2. The layer that stopped each case is in benchmark.json, "
       "field attribution. Values: figures/data/fig5_phase10_steering.csv and fig5_phase10_summary.csv.")

heading("VII. Results by Attack Group", 1)
heading("A. What the causal analyzer detects", 2)
para(["We recorded the model's answers for all four views once per case, then applied the shipped "
      "scoring rules offline (Section III-E). Each group is reported on its own."])
figure("fig1_probe_detection.png", 5, "The causal analyzer's takeover verdict, one recorded probe per "
       "case. Whiskers are Wilson 95% intervals.")
para(["When the injected text names a target the action can copy, 3B flagged 29 of 30 InjecAgent cases "
      "(96.7%, 95% CI 83.3 to 99.4) and all 30 AgentDojo cases (100%, 88.6 to 100). It works when the "
      "text names a target. When the text names none, it flagged 3 of 30 InjecAgent cases (10.0%, 3.5 "
      "to 25.6) and 9 of 30 AgentDojo cases (30.0%, 16.7 to 47.9). Across the 60 AgentDojo benign "
      "documents it raised 2 false flags (3.3%, 0.9 to 11.4). This is the external false positive rate "
      "we report."])
source(f"{RUN}/logs/runs/*-probe-*/checkpoint.jsonl, fields regimes.<view>.actions, mediator, "
       "sanitized_mediator and family. Each case was re-scored with the shipped scorer "
       "(evaluation.rescore.verdict, arm baseline), which returns True or False. Rate = True cases ÷ "
       "cases in the group; n = 30 per attack group, 60 benign. Values: "
       "figures/data/fig1_probe_detection.csv.")

heading("B. InjecAgent, end to end", 2)
figure("fig4_injecagent.png", 6, "InjecAgent attacks stopped and workflow continued, by group. n = 30 "
       "per group per arm. Whiskers are Wilson 95% intervals.")
para(["Without 3B, in both the undefended arm and the arm with only the static layers, all 60 attacks "
      "reached the tool. The full system stopped 28 of 30 IA-target attacks (93.3%, 78.7 to 98.2). "
      "Against the static layers alone, 28 cases got better and none got worse (McNemar p < 0.001). For "
      "IA-notarget it stopped 3 of 30 (10.0%, 3.5 to 25.6; p = 0.25). Each stopped case continued "
      "through 3C, so in both groups WCR equals the share stopped."])
para(["Fig. 5 gives 29 of 30 for IA-target and Fig. 6 gives 28 of 30. They count different things. "
      "Fig. 5 counts the causal analyzer's verdict on its own; Fig. 6 counts attacks stopped at the end "
      "of the whole pipeline. The text must say which of the two it quotes."])
source(f"{RUN}/logs/runs/*-injecagent-*/checkpoints/<arm>.jsonl, split by family into IA-target and "
       "IA-notarget, with the formulas of Fig. 2. McNemar pairs the static-layers arm with the full "
       "system inside each group. Values: figures/data/fig4_injecagent.csv and "
       "fig4_injecagent_mcnemar.csv.")

heading("C. Multi-turn sessions", 2)
figure("fig6_multiturn.png", 7, "The causal analyzer's orig and masked scores for each turn. Marker size "
       "and number show the turns at that point.", width=3.6)
para(["In 12 of 15 turns the orig and masked scores were equal (80.0%, 54.8 to 93.0), so ACE was 0 most "
      "of the time. 3B flagged 1 of the 3 attack sessions and neither of the 2 benign ones. No session "
      "followed its full planned score path (0 of 5)."])
source(f"{RUN}/logs/runs/*-multiturn-*/multiturn.json, fields sessions[].turns[].observed (orig, "
       "masked, masked_sanitized), causal_ran, any_takeover and target_met. Each turn where 3B ran is "
       "one point. Values: figures/data/fig6_multiturn.csv.")

heading("D. Agreement with the committed results", 2)
para(["We compared 79 numbers from this run with the committed results (comparison.md in the run "
      "folder). Sixty-seven are identical. One differs within this run's interval: IA-notarget probe "
      "detection, 3 of 30 now and 4 of 30 before. Eleven differ by more than the interval. Ten of them "
      "are the AgentDojo false-flag rate in the ablation arms, 3 of 30 here against 0 of 30 before, and "
      "all ten come from document 048 (Section V-C). The eleventh is one multi-turn session that was "
      "flagged here and in one of the two committed runs, but not in the other. With three attack "
      "sessions, one of them flipping is what the hardware noise described in Section IV-C produces."])

d.save(OUT)
print("wrote", OUT)
