# Methodology draft: worklog

**File:** `paper/methodology-draft.docx`, draft 2 (Sections III and IV, 6 pages, Fig. 1, Tables I to III, Eqs. 1 to 3, references).
**Made with:** the `paper-section` skill, 22 November 2026. A scaffold to rewrite in the author's own words.

## 1. Sources for every claim

| Subsection | Points | Source |
| :--- | :--- | :--- |
| III-A Threat model and measures | attacker, untrusted text, boundary, ASR, WCR, FPR, out of scope | `writeup/03-methodology.md` Part A |
| III-B Two test setups | supplied vs derived action; which section uses which | Part A; `paper/manuscript.md` §III-B |
| III-C Architecture | six layers, 3A to 3D, four end states | Part B; `paper/figures/fig0_architecture.png` |
| III-D Causal analyzer | four views, k = 2, severity tests, view score = mean of samples | Part C; `layer2/security_sublayer/causal_analyzer.py:806-811` |
| III-D Eqs. 1-2, names | ACE = Average Causal Effect, IE = Indirect Effect | `Research/01 Foundations/ACE IE DE.md`; `causal_analyzer.py:910` |
| III-D rule parameters | IE ≥ 0.5; masked = 2.0; drift window 3, risk ≥ 0.6, Eq. 3 | `causal_analyzer.py:73-89, 972-1032` |
| III-D AgentSentry credit | run-twice idea and cleaning are theirs; three rules and per-group testing are ours | `writeup/07-how-my-research-differs.md` §4.1 |
| III-E Implementation | `gemma3:4b`, `qwen2.5:3b`, 4 GB GPU, one verdict function, offline re-scoring | Part D |
| IV-A Datasets | 188 / 60 / 60 / 60; AgentDojo v0.1.35; 51 and 459 available; 30 per group; 33-point pooling error; no pooling of origins | Part F; `results/phase12/manifest.json` |
| IV-B Compared systems | one code path; undefended agent; spotlighting | Part E rules 3-4; manuscript §VI |
| IV-C Statistics | Wilson; McNemar exact below ~25; 2 of 564; k = 2 kept for comparability | Part E; `results/README.md` line 59; `causal_analyzer.py:55-63` |
| IV-D Reproducibility | one command per number; run record; statistic only with committed code | Part E rules 5-6 |

## 2. Citations

| Item | Reference | Status |
| :--- | :--- | :--- |
| InjecAgent, AgentDojo, spotlighting, Wilson, McNemar, AgentSentry | [1] [2] [3] [7] [8] [9] | already in the manuscript |
| Gemma 3 | [15] Gemma Team, "Gemma 3 technical report," arXiv:2503.19786, 2025 | **new**, checked on arXiv; add to `manuscript.md` |
| Qwen 2.5 | [16] Qwen Team (A. Yang et al.), "Qwen2.5 technical report," arXiv:2412.15115, 2024 | **new**, checked on arXiv; add to `manuscript.md` |
| Llama 3.2 | none yet | used in §VII-E, not in Methodology; still needs a citation |

## 3. What draft 2 changed from draft 1

- **Section IV reorganized** from a list of six rules into the usual journal order:
  A. Datasets, B. Compared systems, C. Statistical analysis, D. Reproducibility. Every rule kept,
  each moved to where a reader looks for it.
- **Formal definitions:** Eqs. 1-3; ACE and IE named in full (from the vault note).
- **Parameter values a reviewer needs:** view score is the mean of k samples; IE threshold 0.5;
  standalone threshold 2 and why it is not lowered; drift window of three boundaries, risk ≥ 0.6.
- **New term "boundary"** defined once in III-A, used by the drift rule.
- **"Benign"** chosen over "harmless" (the standard term), glossed once at first use.
- **Seed sentence corrected:** "the model server does not allow a seed" became "we did not set a
  seed". Ollama does accept a `seed` option, so the old claim was likely wrong (see §5).
- **Honest note on k = 2:** at temperature 0 the two samples are usually identical; k = 2 is
  kept for comparability with earlier runs (from the code's own design note).
- **"The code is on GitHub"** stated in IV-D, as the supervisor suggested in comment 16.
- Longest sentence 26 words, mean 12; no em or en dashes; no stock AI words.

## 4. Supervisor's comments applied to this section

| Comment | Rule | What changed in Methodology |
| :--- | :--- | :--- |
| 7, 21 | "corpus" → simple word | "dataset" throughout |
| 11 | "spotlighting" is unclear | named once with a citation and one sentence on what it does |
| 1, 2, 4, 12, 13 | no unexplained jargon | "mediator" → "untrusted text"; "regime" → "view"; "liftable target" → "a target the action can copy"; ACE, IE, takeover, boundary, arm defined at first use |
| 9, 10, 15 | do not lead with weaknesses | removed the old §IV opener "Because the majority of our results are negative…" |
| 14 | break long sentences | longest now 26 words |
| 16 | own voice; "code is on GitHub" | IV-D says so directly |

## 5. Self-review (1 to 4)

| Criterion | Score | Note |
| :--- | :---: | :--- |
| Clarity | 3 | every term defined once; equations make ACE and IE exact |
| Soundness | 4 | every number and parameter traced (table 1); diagnostics labeled |
| Positioning | 3 | AgentSentry credit explicit |
| Organization | 4 | Section IV now in standard journal order |
| Evidence | 4 | Fig. 1 regenerated 22 Nov with the new terms (untrusted text, views, sanitizer, adaptive threat model, drift rule) |
| Consistency | 3 | American spelling; "benign" here; check the other sections match |

## 6. Open questions for the author / supervisor

1. ~~Regenerate Fig. 1~~ Done 22 Nov. InjecAgent figure settled at 96.7% (see `paper-writing-plan.md`).
2. The seeding claim in `results/README.md` line 57 and the manifests ("Ollama exposes none")
   is probably wrong; Ollama has a `seed` option. Correct the wording there too.
3. Is the GitHub repository public, and will a tagged release be linked? IV-D assumes yes.
4. Keep or cut the last paragraph of IV-A (three numbers left out), pending the framing decision
   (comments 10, 15, 24).
5. Section cross-references (V, VI, VII, XII) assume the current structure; recheck if the
   adaptive layer moves to paper 2.
