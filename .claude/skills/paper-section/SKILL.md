---
name: paper-section
description: Write, revise or self-review one section of the AdaptiShield journal paper the way the supervisor asked (plain words, contribution first, short sentences, every number traced to results/). Use for the abstract, introduction, related work, methodology, results, discussion or conclusion, and for answering supervisor or reviewer comments.
---

# Writing a paper section the supervisor's way

The supervisor reviewed the abstract and introduction in September 2026 (24 comments,
recorded verbatim in `paper/paper-writing-plan.md`). This skill turns those comments,
the journal rules and a humanizer pass into one repeatable process. It also borrows
the outline, related-work and self-review structure from Google's PaperOrchestra
(github.com/google-research/paper-orchestra, Apache-2.0), without its automation.

## Inputs, in order of authority

1. `results/` and its `README.md`: the only source of numbers. Nothing else counts.
2. `paper/paper-writing-plan.md`: the supervisor's comments and the open decisions.
3. `writeup/0X-*.md`: the bullets for the section, each with its number and source.
4. `writeup/rules/journal-paper-rules.md` and `Rules.md` §7: statistics and provenance.
5. `paper/manuscript.md`: the old draft. Reuse facts from it, never its wording.

If a 💬 item in the plan (framing of negative results, "steering rate", where the
adaptive layer goes) is still undecided, write around it and flag it. Do not decide it.

## The supervisor's rules (from the 24 comments)

1. **Plain words.** A new reader must follow every sentence. Use *dataset* not corpus,
   *untrusted text* not mediator, *a target the action can copy* not liftable target,
   *marking the untrusted text* not spotlighting. Never invent a label ("third framing").
   Define a necessary term once, in a plain sentence, at first use.
2. **Contribution first.** Open with what works. State a boundary as a scope condition
   ("works when the text names a target"), never as a confession. No "negative results"
   in the abstract or contributions until the supervisor decides otherwise.
3. **Short sentences.** One idea each, about 25 words at most. Split anything longer.
4. **Precise English.** "from X to Y", never "from X" alone. Articles ("a tool").
   Say exactly what a method does (comment 19: "ignores the details" vs "does not check").
5. **Own voice, no filler.** Comment 16: "all the results are reproducible as all the code
   is on GitHub" beats "regenerable by a committed command over a released artifact".
6. **Right detail in the right place.** Contributions are one paragraph of one-line
   headlines. Numbers and experimental detail go to the experiment sections.
7. **Abstract = six sentences:** problem/gap, why it matters, objective, method (one
   clause), result with "from X to Y", implication. Written last.

## Workflow

### 1. Plan (PaperOrchestra's outline step)
Write a short outline before any prose. For each subsection list:
- `points`: what it must say, each pointing to a file (`writeup/03-methodology.md` Part C,
  `results/phase12/manifest.json`). "Describe the detector" is too vague; "define the
  four views from Table II" is right.
- `citations`: one entry for **every** dataset, model, metric, statistical test and
  baseline mentioned (AgentDojo, InjecAgent, Gemma 3, Qwen 2.5, Llama 3.2, Wilson,
  McNemar, spotlighting). Use "Author (Exact Title)" only when known; otherwise
  "paper introducing '<name>'". Never guess an author or a year.
- `figures/tables`: which ones, cited in the text before they appear.

### 2. Draft
Write from the outline, section by section. Section patterns:
- **Introduction:** hook (the threat) → gap (what existing defenses do not check) →
  objective → what we built → contributions paragraph → main finding stated as a scope.
  Scope every claim to the datasets actually tested; do not imply generalization.
- **Related work (PaperOrchestra's structure):** 2 to 4 groups of prior defenses. For
  each: what the group does, the limitation (cited to a paper that documents it), and
  how our method addresses that limitation. Synthesize; do not list papers one by one.
- **Methodology:** enough to reproduce. Define ASR, WCR, FPR, ACE, IE once here.
- **Results:** for each experiment, the result first, then n, interval and source, then
  what it means. Lead with what works; give the boundary as a scope condition.
- **Limitations:** stays, and stays honest. A journal requires it (this is where this
  skill deliberately departs from PaperOrchestra, whose refiner says never state one).

### 3. Humanizer pass
Remove, in this order: "not X but Y" contrasts; one-line closers that repeat the point;
staged openers ("Here's the thing"); forced triads; em and en dashes; stacked hedges;
inflated words (crucial, key, robust as praise, pivotal, delve, showcase, highlight,
underscore, leverage, serves as); decorative bold; sentences about the document itself.
Then check that no number, name, citation or claim changed.

### 4. Self-review (PaperOrchestra's reviewer rubric)
Score the draft 1 to 4 on each and fix anything below 3 before sending it:
- **Clarity:** could a new reader follow every sentence without help?
- **Soundness:** does every number carry n, dataset, 95% interval and a source file?
- **Positioning:** is it clear how this differs from each named prior method?
- **Organization:** does each paragraph follow from the last, with the point first?
- **Evidence:** is every figure and table cited, explained and correctly numbered?
- **Consistency:** one term per concept, one spelling system (American), same numbers
  as every other section (watch InjecAgent 93.3% vs 96.7%).
Also grep for every supervisor comment's trigger word (corpus, spotlighting, widening,
harm taxonomy, third framing, steering rate, negative results) and confirm none remain.

### 5. Worklog for the supervisor (PaperOrchestra's refinement worklog)
For a revision, keep a table: comment # → what changed → where. This becomes the
point-by-point response the supervisor (and later the journal reviewers) will read.
Never answer a comment by promising an experiment that has not been run.

## Output
- One `.docx` per section in `paper/` (python-docx; Times New Roman 11 pt, A4,
  IEEE-style captions: tables above, figures below; Roman table numbers, Arabic figure
  numbers). Render it to PDF and look at every page before reporting it done.
- Report: what changed, open questions for the supervisor, missing citations.

## Authorship
The supervisor flagged AI-sounding writing. A draft from this skill is a scaffold for
the author to rewrite in his own words, sentence by sentence. IEEE requires AI-generated
text to be disclosed in the acknowledgments. Never present a draft as final prose.
