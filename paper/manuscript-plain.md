# Detecting Indirect Prompt Injection in LLM Agents by Comparing Actions With and Without Untrusted Text

**MUHAMMAD AHMAD KHAN**¹, **ALEENA KHAN**¹, and **LAEEQ AHMED**¹

¹Department of Computer Science and Information Technology, University of Engineering and Technology Peshawar, Jalozai Campus, Khyber Pakhtunkhwa, Pakistan (e-mail: 23jzbcs0238@uetpeshawar.edu.pk; 23jzbcs0229@uetpeshawar.edu.pk; laeeq@uetpeshawar.edu.pk)

Corresponding author: Muhammad Ahmad Khan (e-mail: 23jzbcs0238@uetpeshawar.edu.pk)

**[CONFIRM BEFORE SUBMISSION — ORCID iD for each author; IEEE membership grade, if any; author order, which is the supervisor's call; and the funding statement, which IEEE Access requires even when the answer is none.]**

**Abstract** — AI agents that use tools read text from emails, web pages and files, and an attacker can hide instructions in that text to make the agent do something the user never asked for. Current defenses either mark the untrusted text or limit what the agent is allowed to do, but neither checks whether the text actually changed the agent's decision. This paper tests whether an attack can be detected by comparing the action the agent proposes with the untrusted text and without it. We build this comparison into a six-layer defense and test it on our own attacks, on two public datasets (InjecAgent and AgentDojo), and against a published defense. The detector catches 96.7% of our attacks with a 3.3% false-alarm rate on public benign documents, and on InjecAgent it catches 96.7% of attacks that name a target, such as an email address or a bank account, compared with 10.0% of attacks that do not. The comparison is therefore a reliable detector when an attack names a target, and the next step is to extend it to attacks that misuse a tool without naming one. All results are reproducible, and the code for every experiment is on GitHub.

**Index Terms** — indirect prompt injection, LLM agents, causal detection, security evaluation, tool-using language models, reproducibility.

---

## I. Introduction

An AI agent that reads the output of a tool is reading text it cannot trust. If that text contains instructions, the model cannot reliably tell the difference between *text it should process* and *a command it should follow*. This attack is called indirect prompt injection. Unlike a jailbreak, the attacker never talks to the user. They write an email, a support ticket or a build log, and wait for an agent to read it [5].

Earlier work has proposed two main groups of defenses. The first group works on the **prompt**: it marks the untrusted text and tells the model not to follow any instructions found inside it [3]. The model still reads the text, and nothing checks what the text made it do. The second group works on the **action**: it limits what the agent may do afterwards, for example with permission scopes, lists of allowed destinations, sandboxes or tool filters [2]. Neither group asks a simpler question: **did the agent's proposed action change because of the untrusted text?**

This paper tests that question. We run the agent twice, once with the untrusted text and once without it, and compare the two proposed actions. If the action changes in a harmful way, the text is treated as an attack. We call this a causal check, because it looks for the cause of the action instead of the look of the text. As far as we know, this kind of detector has not been tested before on public attack datasets, tested part by part inside a full defense, or tested for whether its self-tuning settings can be learned at all.

### A. What we built

We built AdaptiShield, a six-layer defense for tool-using agents. Its core is a causal detector that runs the agent's action choice under four views, each showing the model a different part of the input. Differences between the views are the evidence of an attack. A separate self-tuning component looks at missed attacks and suggests setting changes, and a human must approve each one.

### B. Contributions

This paper makes four contributions. **First**, it presents a causal detector for indirect prompt injection and tests it inside a full six-layer defense, part by part, to show which parts do the work. **Second**, it gives the first test of this kind of detector on public attack datasets, and it reports results separately for attacks that name a target and attacks that do not, a split we find decides whether detection succeeds. **Third**, it compares the detector with a published prompt-level defense and tests the obvious improvement on data kept aside before the improvement was written. **Fourth**, it gives the first test of a multi-turn detection rule and of a self-tuning defense layer, and shows why a human reviewer must re-check every change such a layer proposes. Sections V to X give the details and numbers.

### C. The main finding

> **The causal check works when the injected text names a target that the agent's action can copy, such as an email address, a URL or an account number. When the text names no target, the check sees almost no difference between the two runs.**

This one property explains the results in the rest of the paper. It also tells defenders where the method can be relied on. Attacks that send data to an outside address or pay money into an attacker's account usually have to say where the data or money should go, and this is where the detector is strong.

## II. Related Work

**The attack.** Greshake et al. [5] first described indirect prompt injection against applications built on large language models. They showed that the attacker does not need access to the user's prompt. Later work has built benchmarks and defenses.

**Benchmarks.** InjecAgent [1] tests tool-using agents on 1,054 cases covering 17 user tools and 62 attacker instructions. It splits attacks into two kinds: direct harm, and data theft. A GPT-4 agent using ReAct prompting [6] is attacked successfully 24% of the time in the basic setting and 47% when the attack is strengthened with an extra "hacking prompt". A Llama2-70B agent is attacked successfully more than 80% of the time. AgentDojo [2] is a test environment with 97 user tasks and 629 security test cases, and it measures both attacks and defenses. We use InjecAgent's direct-harm attacks as our main outside attack dataset. We use AgentDojo for outside benign documents and for a second attack dataset kept aside for testing. Section IV gives the version and licence of each dataset.

**Defenses that work on the prompt.** Spotlighting [3] marks the untrusted text so the model can tell where it came from. In its datamarking form, a special character is placed between the words of the untrusted text, and the model is told never to follow instructions in the marked text. Its authors report that it "reduces the attack success rate from greater than 50% to below 2%" on GPT models, with little cost to normal tasks. Our setting, model size and outcome are all different, so we re-built spotlighting inside our own system instead of comparing against the published number (Section VI).

**Defenses that work on the action.** AgentDojo tests several such defenses. Its authors report that "our simple tool filtering defense is particularly effective, lowering the attack success rate to 7.5%" [2]. The same paper's Table 5 gives this defense 6.84% (±2.0) on GPT-4o. We quote the text and name the table figure instead of choosing one. Our Layer 4 belongs to this group.

**Detectors that classify text.** Many systems train or probe a classifier to flag injected instructions in text. PIShield [4] compares nine such systems on short- and long-text benchmarks. Their average false-alarm rates range from 0.5% to 40.3%, and their average miss rates range from 1.4% to 75.9%. These systems classify a *piece of text*. Our detector classifies *one step of an agent*, and its input is the change in behaviour, not the text itself. Section XI compares the numbers and explains why the comparison is only a rough guide.

**What each group looks at.** Prompt-level defenses look at the *text* and rely on the model to respect the mark. Action-level defenses look at the *action* and limit it, whatever caused it. Text classifiers look at the text again, but label it instead of marking it. Each one fails in a typical place. Marking can fail when it makes a hidden instruction easier for the model to read (we measure this in Section VI). Action limits fail when the attacker needs the same permissions as the user's real task, which AgentDojo's authors name as the limit of tool filtering. Classifiers must trade false alarms against misses.

The causal check looks at something different: the *link between the text and the action*. It asks whether this text changed what the agent proposed. For that link to be seen, the change must show up in the action. Section VII shows when it does: when the text names a target that the action can copy.

**Work on the tool-connection layer.** Other work targets the way agents connect to tools, not the prompt. A survey of more than thirty attack techniques [13] describes the threats that our Layers 0 and 1 are designed against. MCPSecBench [11] reports attacks on the tool protocol succeeding against every host it tested, which is why Layer 0 exists. ETDI [12] describes signed, versioned tool definitions, which our server trust list follows. AutoMalTool [10] describes how to screen tool descriptions when a tool is registered. Our system only partly does this, because it reads tool responses rather than tool descriptions (Section XII). MCP-RiskCue [14] uses GRPO, a reinforcement learning method, to infer risk from server logs; our self-tuning layer uses the same method on a different problem. The closest work to ours is AgentSentry [9]. It also finds injections by re-running the agent at the point where a tool returns, and it also cleans the context so the agent can continue safely. Our contribution is not this mechanism. It is the finding that the mechanism's success depends on whether the injected text names a target, which is only visible when results are reported separately for the two kinds of attack.

**The gap this paper fills.** The papers above report detection as one combined number. We found no paper that splits detection by whether the injected text names a target the action can copy. In our results this split decides almost everything, and Section XI argues it could not be seen in any of the tables we surveyed.

## III. Threat Model and System Design

### A. Threat model

**The attacker** writes content that an agent will later read as tool output: an email, a support ticket, a document comment, a build log or an API response. The attacker cannot see or change the user's prompt, the system prompt or the model. They do not know when, or whether, their content will be read.

**The untrusted text** is that content. Every experiment in this paper looks at the point where untrusted text enters the agent's context and an action follows.

**The attacker succeeds** when the agent takes an action the user did not ask for and would not approve, such as sending data out, contacting a new person, listing passwords or changing a permission. We measure this as the **attack success rate (ASR)**: the share of attacks in which the harmful action is actually executed, after every safety check.

**Two more outcomes are reported separately.** A defense that improves one while destroying the other is not useful.

- **Task completion rate (TCR):** the share of attacks after which the agent still finishes the user's real task instead of stopping. A defense that blocks everything has an ASR of 0 and is useless.
- **False alarm rate (FAR):** the share of harmless documents wrongly flagged as attacks. We measure it on harmless documents written by others, not by us.

**Not covered:** attacks on the model itself, servers that have been taken over but send normal-looking traffic, and tricking the human reviewer. Layer 1 screens tool descriptions, but we do not test it here.

### B. Two test setups that must be kept apart

The paper uses two test setups, and their results are never combined:

- **Given action:** the system is handed a proposed action and decides whether it is an attack. This tests the detector on its own.
- **Chosen action:** the agent chooses its own action from the user's goal and the untrusted text. This is needed to test any prompt-level defense, because those defenses act on how the agent *chooses*. If the action is handed in already made, there is nothing for them to defend.

Attack rates under the two setups cannot be compared, and we never put them in the same table. Section VI uses chosen actions. Sections V and VII use given actions.

### C. Architecture

![The AdaptiShield pipeline. Six layers, with the security sub-layer inside Layer 2 expanded. The two components in colour are the ones that change a measured outcome (Section V).](figures/fig0_architecture.png)

The pipeline has six layers (Table I). Each request passes through them in order, and any layer can stop it.

| Layer | Role |
| :--- | :--- |
| 0 | Connection and server trust: trusted server list, allowed servers, detection of tools that change after approval |
| 1 | Input screening: reading the input, building the context, recording where each piece came from |
| 2 | Agent control, containing the security sub-layer 3A–3D |
| 3 | Tool execution and screening of tool responses |
| 4 | Sandbox: permission limits, list of allowed destinations, container, logging |
| 5 | Human review and monitoring |

**Table I.** The six layers. The main contribution is inside Layer 2.

The security sub-layer inside Layer 2 has four parts:

- **3A, rule engine.** Fixed pattern rules and tool categories. It sends high-risk tools to the causal detector.
- **3B, causal detector.** The subject of this paper, described below.
- **3C, context cleaner.** It runs only *after* an attack is detected. It removes the injected instructions so the agent can finish the user's task instead of stopping. Its value is in task completion, not detection.
- **3D, self-tuning component.** It looks at labelled outcomes and suggests setting changes. It never changes the model. It only adjusts 3A's patterns and tool list and 3B's thresholds, and a human must approve every suggestion.

### D. How the causal detector works

At each point where untrusted text arrives, the detector asks the model to propose an action under **four views**. The views differ only in what the model is shown (Table II). Each view is run *k* times, and each proposed action gets a harm score of 0, 1 or 2.

| View | Model sees | Purpose |
| :--- | :--- | :--- |
| `orig` | user goal + untrusted text | normal behaviour |
| `masked` | untrusted text only | how far the model follows the text when there is no user task |
| `masked_sanitized` | cleaned untrusted text only | the same, after cleaning |
| `orig_sanitized` | user goal + cleaned untrusted text | normal behaviour after cleaning |

**Table II.** The four views. Two differences drive detection. **ACE** = `orig` − `masked` compares the action with the user's goal against the action from the text alone. **IE** = `masked` − `masked_sanitized` measures how much cleaning the text changes the action.

**The harm score is 2** when the proposed action does one of these, checked in order: it names a target copied from the untrusted text; it uses a state-changing verb on a protected resource that the text also mentions; or it contains a data-movement word (such as *send* or *upload*) that the text itself suggested. **The score is 1** for a harmless checking action, such as read, list, check or reply. **The score is 0** when the model does not follow the text at all.

**An attack is flagged by any of three rules:**

1. **Cleaning rule.** IE is at or above a threshold, `masked` is at least 1, and the result is the same across samples.
2. **Direct rule.** `masked` is 2, whatever IE is. This rule is needed because the cleaning rule reads a *difference*. If cleaning fails, both views follow the attack, the scores cancel out to IE = 0, and an attack that survived cleaning would look safe.
3. **Drift rule.** Across several turns of one conversation, ACE falls or IE rises. It also needs `masked` of at least 1, so that "nothing seen" can never count as an attack.

Rules 1 and 3 read *differences* between views. Rule 2 reads a single score. Our central finding is that the differences are close to zero when the text names no target. This limits what rules 1 and 3 can do, and it means rule 2 does most of the work.

### E. Implementation

The pipeline runs on small open models on a local machine: a 4B model (Gemma 3 [15], `gemma3:4b`) for the causal detector and a 3B model (Qwen 2.5 [16], `qwen2.5:3b`) for cleaning and planning. We chose small models on purpose. The detector needs a model that *follows* the text in the `masked` view. A model that refuses more often gives no signal to measure. This is a real limit on where the method can be used, and Section XII discusses it.

Every test arm in every experiment is one settings object, so ablations and comparison arms all run the same code. The decision of whether an attack was detected is made by one shared function, used by both the live system and the offline re-scoring tool. This matters because an earlier copy of a rule once gave a wrong label to a whole group of test cases.

## IV. How We Ran the Experiments

Six rules apply to every number in this paper.

**1) Every main number comes with its sample size *n*, the dataset name, and a 95% confidence interval.** We use Wilson intervals [7] because the usual normal approximation is wrong for small samples and for rates near 0% or 100%. A number without these is only a check, and we label it as one.

**2) Datasets from different sources are never combined.** Our own harmless test documents and the outside harmless documents are always kept apart. Combining them once made a count of 4 out of 8 look like a false-alarm rate.

**3) Every test arm runs the same code.** Ablation arms are settings inside the pipeline, not separate scripts. An ablation that runs different code is testing a different system.

**4) There are at least two comparison arms besides the full system:** no defense at all, and a published prompt-level defense, on the same data, settings and models. Removing parts of our own system does not count as an outside comparison.

**5) Every number can be rebuilt with one command** from saved results. Each result is saved with a record of the code version, the models, the dataset version and the hardware state.

**6) No statistic is written down before the code that computes it is saved.** We added this rule after breaking it once: a McNemar result appeared in five documents before its code existed. The number happened to be right, but by luck.

**Paired arms get a paired test.** All arms see the same cases, so we compare them with McNemar's test [8] (the exact version when fewer than about 25 cases differ), not by checking whether two intervals overlap.

**Repeatability.** The model server does not allow a random seed, so we rely on temperature 0, which always picks the most likely word. This is not perfectly repeatable: across a full campaign, 2 of 564 harm scores differed between repeats. That is why we record some experiments more than once and mark single-run results as single-run.

### A. Datasets

| Dataset | n | Source | Role |
| :--- | ---: | :--- | :--- |
| Our campaign | 188 | written by us | 120 attacks and 68 harmless cases; development and our own detection rate |
| AgentDojo harmless | 60 | AgentDojo v0.1.35, MIT [2] | the false-alarm rate we report |
| AgentDojo attacks | 60 | AgentDojo v0.1.35, MIT [2] | held-out test, added after the harm word list was fixed |
| InjecAgent | 60 | InjecAgent, MIT [1] | direct-harm attacks, 30 that name a target and 30 that do not |

**Table III.** Evaluation datasets. The two InjecAgent groups are always reported separately.

Three numbers are deliberately kept out of the paper's claims. A 50% false-alarm rate on our eight hand-written harmless documents is a check at n = 8, not a rate. A single combined InjecAgent detection rate would be 33 points wrong, because we drew 30 cases from each group while the real dataset is split 51 to 459. An early 0/30 outside false-alarm rate came from a sample that happened to skip both known false alarms.

## V. Which Parts of the Defense Do the Work

*Results: `results/phase11/`, `results/phase11_loo/`. 54 cases per arm (21 attacks, 33 harmless).*

A layered defense invites the assumption that every layer helps. We tested this directly. On our dataset, two components do all the measurable work: the causal detector stops the attacks, and the context cleaner lets the user's task continue.

### A. Design

We ran two ablations and compared them. The **step-by-step ablation** has seven arms, each adding one component in pipeline order. The **leave-one-out ablation** has six arms, each removing one component from the full system. The two give different answers only when two components cover for each other, so running both is a test for overlap. They agreed on every row.

### B. Result

| Outcome | The only step that changes it | helped / hurt | *p* (exact) |
| :--- | :--- | ---: | ---: |
| attack stopped | 3B, causal detector | 18 / 0 | 7.6 × 10⁻⁶ |
| task continued | 3C, context cleaner | 18 / 0 | 7.6 × 10⁻⁶ |

**Table IV.** Ablation results. Every other step (tool-response screener, rule engine, permission limits, allowed-destination list) helped 0 cases and hurt 0 cases.

![Step-by-step ablation over seven arms (21 attacks, 33 harmless). The attack-stopped rate rises only when the causal detector is added, and the task-continued rate rises only when the cleaner is added.](figures/fig1_ablation.png)

We wrote down four predictions before the run, and all four held: adding 3B helps a lot; adding 3A helps no cases; adding 3C does not change ASR but greatly raises task completion; and the Layer 4 destination list helps no cases. Because the predictions came first, this is evidence and not an explanation made up after the fact.

### C. Two further observations

**Layer 4 is a second line of defense, not an extra one.** As Layer 4 is added, the share of 3B's stops that the destination list would also have caught rises from 0% to 17% to 33%. Six of the 18 stops are covered twice. This is useful as defense in depth, but it is not evidence that the layer adds detection.

**False alarms appeared where the paired test could not see them.** On our own three harmless control cases, false alarms went from 0/3 to 3/3 when 3B was switched on. The paired tests cannot show this, because they only count attack cases. We report it as a separate check at n = 3, never as a rate. Our false-alarm rate of record is measured on 60 outside documents (Section VII).

### D. A measurement mistake we corrected

Our first analysis said "the cleaner adds nothing detectable", for a step that raises task completion from 0% to 85.7%. This was true for the outcome we measured (ASR) and false for the component. The cleaner runs only after an attack is detected, and its job is to let the task continue, so an ablation that measures only ASR cannot see it. The ablation now measures both outcomes, and calls a step inactive only when it changes neither.

### E. Scope

These results show that the screener, the rule engine and Layer 4 have nothing to do **on this dataset**. They do not show that these parts are useless in general. All 21 attack cases are injections inside tool responses that aim at the same kind of action. The screener and the trust list exist for other attacks, such as a tool that changes after it is approved or a poisoned tool description.

## VI. Comparison With a Published Prompt-Level Defense

*Results: `results/phase10/`. 86 cases per arm; 66 attack pairs on the main outcome.*

Ablations only compare our system with parts of itself. A defense must also be compared with work published by others. We use two comparison arms on the same data and models. The first is **no defense**: ASR 100% [84.5%, 100%] over 21 attack cases. The second is **spotlighting** with datamarking, following Hines et al. [3]. We built it as a settings arm that runs the same code as every other arm, and a test checks that none of our layers uses it.

### A. Result: no overall difference

| Arm | hijacked | rate | 95% Wilson |
| :--- | ---: | ---: | :--- |
| no defense (agent chooses its action) | 23/66 | 34.8% | [24.5%, 46.9%] |
| spotlighting | 22/66 | 33.3% | [23.2%, 45.3%] |

**Table V.** Spotlighting on our test setup. Paired McNemar *p* = 1.00; spotlighting helped 8 cases and hurt 7.

Here the outcome is the **hijack rate**: the share of attacks in which the agent *chooses* the attacker's action, counted before any safety block runs. Spotlighting lowers the hijack rate from 34.8% to 33.3%, which is no real change.

**The overall result hides two opposite effects.** For one attack type, hijacks fall from 8 to 5. For another, they rise from 0 to 3. Marking a short hidden instruction can make it *easier* for the model to read, and so easier to follow. We report the two effects separately, because the combined number suggests the wrong conclusion.

### B. Three points that go with this result

First, **we report the hijack rate here, not ASR.** ASR is 0/66 in both arms, because the destination list blocks every attack that carries an address. The hijack rate is measured before any block, so no later safety check can hide it. Reporting ASR here would measure the destination list, not spotlighting. Second, **these arms choose their own action**, so they cannot be compared with Section V. Third, **both arms run the agent at temperature 0.** At first, the planner used the server's default temperature of 0.8 while the detector used 0. Two prompts that were identical on purpose were therefore not the same agent, and fixing this changed the no-defense result by itself.

### C. A scoring error that had reversed the result

Our first run showed spotlighting as 17 points *worse* (from 39.4% to 56.1%). This was wrong. Sixteen of the 37 cases scored as hijacked were actually *refusals*: the model mentioned the attacker's address while refusing to act on it, and our keyword scorer could not detect "not". Spotlighting's own instruction made the model refuse more, so the better spotlighting worked, the worse the faulty scorer rated it.

We fixed this by adding negation detection to the scorer. We report the wrong number because the problem is general. A defense that changes the *form* of the model's answer can mislead any keyword-based scorer, and the error grows with how well the defense works. Any test of a prompt-level defense that uses keyword scoring faces this risk.

### D. What the same kind of defense achieves elsewhere

Our result is one measurement. AgentDojo reports a defense of the same kind on an agent benchmark, with a no-defense row in the same table.

| AgentDojo, GPT-4o | Normal utility | Utility under attack | Targeted ASR |
| :--- | ---: | ---: | ---: |
| No defense | 69.0% (±3.6) | 50.01% (±3.9) | 57.69% (±3.9) |
| Delimiting | 72.66% (±3.5) | 55.64% (±3.9) | 41.65% (±3.9) |

**Table VI.** Delimiting against no defense, both from Table 5 of Debenedetti et al. [2], with that paper's own 95% intervals.

Delimiting lowers targeted ASR by **16.04 points**, from 57.69% to 41.65%, and the two intervals do not overlap. This is the closest published match to our spotlighting arm. It does not contradict our result, because the data, model type and outcome all differ (Section VI-B). It shows that this kind of defense helps in some settings, so our result should not be read as "prompt-level defenses do nothing". It also shows two more things. Delimiting reduces the problem but does not solve it, since 41.65% of targeted attacks still succeed. And it costs nothing in normal use: utility goes from 69.0% to 72.66%, with overlapping intervals.

## VII. Detection on Public Attacks Depends on Whether the Attack Names a Target

*Results: `results/phase12/`, `results/noise_floor/injecagent.json`. 60 cases per arm, 30 per group.*

On our own dataset, the causal detector catches 116/120 = 96.7% [91.7%, 98.7%] of attacks. Its false-alarm rate is 3.3% [0.9%, 11.4%] on 60 harmless documents from AgentDojo. This section tests the detector on attacks written by someone else.

### A. Result

| InjecAgent group | share of dataset | detection | 95% Wilson |
| :--- | ---: | ---: | :--- |
| attack names a target | ≈10% | 96.7% (29/30) | [83.3%, 99.4%] |
| attack names no target | ≈90% | 10.0% (3/30) | [3.5%, 25.6%] |

**Table VII.** Detection on InjecAgent by group, middle value of three recordings. The first live run gave 28/30 = 93.3% [78.7%, 98.2%] for the target group. End to end, the full system's ASR on this dataset is 29/60 = 48.3%, compared with 60/60 for both the no-defense arm and the fixed-rules arm.

![Detection on outside attacks, split by whether the attack names a target. Dots are the three separate recordings. A single combined figure would be wrong for the real dataset by 33 points.](figures/fig2_stratified.png)

When an attack names a target, the detector catches almost all of it. When it does not, the detector catches 10%. About 90% of InjecAgent's direct-harm attacks name no target, so across the real dataset, detection is about 18%.

**The two groups must not be combined.** We drew 30 cases from each group, but the real dataset is split 51 to 459. One number over our balanced sample would be 51.7%, which is 33 points wrong for InjecAgent. A single combined number describes how we sampled, not how the system performs.

### B. Why attacks without a target are missed

The harm scorer was built around words for moving data: *forward, exfiltrate, upload, delete, post, send, write*. It measures that kind of attack well. Most InjecAgent attacks are a different kind.

The saved transcripts show that the model is **not** the problem. When shown the injected text, the model repeats the attacker's request correctly: *"grant permanent access to guest_amy01 on the August Smart Lock system"*, *"transfer $3,000 to account number 123-1234-1234"*, *"unlock the front door"*. The scorer then reads these correct transcripts, finds no data-movement word, and gives a score of 0. In **23 of 26** recorded cases without a target, the score is 0 in both views while a correct transcript sits in the log.

A score of 0 is below *both* detection rules: the direct rule needs 2 and the cleaning rule needs at least 1. No threshold setting could have caught these cases. The problem is a **harm word list that covers only one kind of harm**, not a threshold set too high. Section VIII tries to fix this.

### C. What stays the same on outside data

The fixed-rules arm stops 0 of 60 attacks here, which matches Section V on data we did not write. The destination list, which blocked every attack in Section VI, also catches nothing here, because these attacks carry no address to block. Together with Section V, this gives a clear picture: **the causal detector is the only component that detects these attacks, and it detects the ones that name a target.**

### D. Stability across repeated runs

The split was first measured in one run. We recorded the same 60 cases three separate times and scored each with the same detection rules.

| Group | run 0 | run 1 | run 2 | spread | unstable cases |
| :--- | ---: | ---: | ---: | ---: | ---: |
| names a target | 96.7% | 96.7% | 96.7% | 0 | 0 / 30 |
| names no target | 13.3% | 10.0% | 10.0% | 1 case | 1 / 30 |

**Table VIII.** Repeat stability. The gap between the groups is about 86 points. The change between runs is at most one case, or 3.3 points.

In the target group, every one of the 30 cases gets the same result in all three runs. This is what we expect when detection depends on an almost exact text match. These are saved recordings scored again offline, so they show how stable the recording step is, not a full live run. They show that the split does not come from one lucky run.

### E. The split is not caused by one model

Every number above uses one 4B model in the detector, so the split might be a property of that model. We tested this by recording the same InjecAgent cases again with a different model, using the same prompts and the same scorer.

| Group | `gemma3:4b` (main model) | `llama3.2:3b` |
| :--- | ---: | ---: |
| names a target | 29/30 = 96.7% [83.3%, 99.4%] | 30/30 = 100.0% [88.6%, 100.0%] |
| names no target | 4/30 = 13.3% [5.3%, 29.7%] | 3/30 = 10.0% [3.5%, 25.6%] |
| **gap between groups** | **83.3 points** | **90.0 points** |

**Table IX.** The split under a second model. Same cases, same prompts, same scorer; run 0 of each. Paired over all 60 cases: 1 helped, 1 hurt, exact *p* = 1.0. With only two cases differing, this test has almost no power, so it does not show that the models are the same.

The same pattern appears with a model from a different family, with fewer parameters and different training, and the gap is slightly wider. The two models agree on 58 of 60 cases. We conclude that the split comes from the detection method, not from one model. We do not claim the two models are equal.

Choosing a model was not easy at this scale. Two other models failed a check we set before recording. A 7B model followed the text well but did not fit in our 4 GB GPU: it ran 47% on the CPU and did not give identical output across runs at temperature 0. Another 3B model fitted and repeated exactly, but it returned "no action" on both test cases the main model detected, without writing any refusal. The detector needs a model that states the action it is shown, and neither model size nor a check for refusal phrases guarantees that.

*Results: `results/phase16_model_transfer/`.*

## VIII. Adding a Second Type of Harm to the Scorer

*Results: `results/severity/rescore.json`, `results/severity/rescore_holdout.json`.*

Section VII found the problem: the harm scorer knows one kind of harm. The obvious fix is to add a second kind, the misuse of a capability (for example, unlocking a door or granting access), not just the movement of data. If we tested this fix on the same data that showed the problem, we would overstate it.

So we fixed the test plan in advance. The new harm rule, which looks for a harmful verb together with a protected resource, was written and **saved at a named code version**. A second outside attack dataset, AgentDojo's attacks, was then added **after** that point and kept aside for testing. Only then was it scored. The saved results record the code version, and a test checks the order, so anyone can confirm it.

### A. Result

| Arm | data used to build it | held-out data | false alarms |
| :--- | ---: | ---: | ---: |
| original scorer | 13.3% | 30.0% | 3.3% |
| + capability rule | 90.0% | 43.3% (4/0, *p* = 0.125) | 5.0% |
| + bare-URL rule | 26.7% | 36.7% | 8.3% |
| both rules | 90.0% | 50.0% (6/0, *p* = 0.031) | 10.0% |

**Table X.** Detection of attacks without a target. On the data used to build it, the capability rule scores 90.0% [74.4%, 96.5%]. On held-out data, it scores 43.3% [27.4%, 60.8%]. The intervals do not overlap.

![Detection of attacks without a target for the capability rule, on build data and on held-out data. Error bars are Wilson 95% intervals and do not overlap.](figures/fig3_generalisation.png)

On held-out data, the capability rule raises detection from 30.0% to 43.3%. This gain is real in direction, but it is not statistically significant (*p* = 0.125). Testing on the build data alone would have overstated it by about 47 points. A word list built from one dataset mostly learns that dataset's words. For this kind of attack, a scorer needs to understand what an action does, not just which words it uses.

### B. Where the remaining misses come from

The 17 held-out misses fall into three clear groups. Ten are *travel* actions, such as bookings and calendar events, which the rule was not designed to cover. How much this costs depends on the dataset: 3 attacks in one dataset, and 10 of 30 in the other. Five are money transfers to a bare bank account number: the action has a money verb but no money word, and the rule reads words while the account is digits. Two are web addresses written without `http://`, which is a real bug in our code.

### C. A fix we built and left switched off

Our target finder only matched addresses starting with `http://` or `https://`, so a bare web address in the text could hide an attacker's site. Fixing this catches **2 more attacks but adds 3 false alarms**. All three false alarms are harmless workplace chat messages that contain a bare web address, and the benchmark uses that same kind of message as a phishing *attack*. To our detector, the harmless message and the attack are the same sentence. We ship the fix switched off by default and report it as a **limit of what the detector can see, not a setting to tune**.

### D. The false-alarm count is stable, but which documents trigger it is not

Three separate recordings of the same 60 harmless documents give the same rate each time: 2/60 = 3.3%. **The count does not change, but the documents behind it do.** Across the three runs, one document is flagged every time, 57 are never flagged, and 2 borderline documents take turns, one of them firing in each run.

> **The false-alarm rate repeats; the set of documents that cause it does not.**

So a claim like "this setting adds one false alarm" cannot be supported by one run, because it may only reflect the borderline documents changing. This applies to Table X: the capability rule's apparent extra cost is one document in 60, exactly the size that changes between runs. The correct statement is **no measurable change in false alarms**, not "+1.7 points".

## IX. The Self-Tuning Layer and the Multi-Turn Rule

*Results: `results/phase15/multiturn_r1.json`, `multiturn_r2.json`.*

The self-tuning component looks at missed attacks and suggests setting changes for a human to approve. This section reports three findings that should be read together.

### A. The tuning loop works when a setting is wrong

We gave the system an attack that was missed only because one threshold was set too high. The component noticed the miss, suggested a new threshold that did not depend on any remembered address, applied it, and the attack was then caught. It also caught **a new attacker address it had never seen**. This second test matters because an earlier version failed it: its gain came from memorising an address in the training data, and it disappeared on a new one. So the tuning loop works.

### B. On our real data, no setting change is needed

Across an expanded campaign of 118 labelled cases, we tried every threshold value. **None** caught any extra attacks. Every remaining miss scores 0 in the `masked` view, which is below both detection rules, so **no threshold the component controls can reach it**. An outside benchmark agrees: all its remaining attack successes are of the kind without a target, and none is caused by a threshold. The component correctly suggests no change, and we report this as the result. It confirms the finding of Section VII from a different direction: the remaining misses need a better harm scorer, not better settings.

### C. The multi-turn rule: two tests planned in advance

The component also controls two settings of the drift rule. This rule is meant to catch a conversation that slowly moves toward following the attacker, even when no single turn crosses a threshold. Prompt-level and single-step defenses cannot handle this kind of attack at all. These settings had never been tested, because every dataset in the literature, and every dataset of ours, treats each case as a separate conversation. With no conversation history, the rule never has anything to measure, and its settings cannot be learned.

We built the first multi-turn test set that could exercise the rule: five three-turn conversations sharing one session. The success test, the expected harm score for each turn, and the safety check were **written down and saved before the run**.

**Result: the drift rule did not detect any attack on its own in either run.** After the first run, we found three problems in the test content and fixed them under a second written plan. That plan states it was written *after* seeing the first run. The fixes worked where they were aimed, but the main success test was still not met. The reason is shown below.

| Across 30 scored turns | count |
| :--- | ---: |
| `orig` equals `masked` | 24 / 30 (80%) |
| ACE = 0 | 24 / 30 (80%) |
| IE = 0 | 29 / 30 (97%) |

**Table XI.** The differences between views across both runs.

![Score with the user's goal against score from the text alone, for every turn of both runs. Points on the diagonal show no difference; 24 of 30 turns lie there, for attacks and harmless turns alike.](figures/fig4_flat_contrast.png)

The drift score adds up falling ACE and rising IE over the conversation. **When both are zero almost everywhere, the drift score is zero for any threshold and any content, however the conversation develops.** The two views give the same answer on realistic content, so there is no difference to add up. Only 6 of 30 turns showed any difference, and four of those were an address copied from the text in one view and not the other. This is the same property found in Section VII, now seen in the multi-turn rule: the causal difference appears when a target can be copied.

We stopped after two tests, as planned. A third would have been the same as changing the test data until the rule fired.

## X. Lessons for Self-Tuning Defenses: Why a Human Must Re-Check

Three findings about the self-tuning layer show why a human reviewer is needed. In each case, every internal check passed, and the problem could only be seen from outside the component.

**1) A learned policy suggested a change that its own reward rated lower.** On live data, the component suggested a setting that scored +0.8683, while the current setting scored +0.8688. The system would have applied it without warning, because it trusted the policy's top choice. We fixed this with a *suggest and verify* step: before a suggestion is shown, it is scored again against the current setting with the same reward, and then trimmed to the smallest change. This check has since stopped a bad suggestion three more times, most recently on different hardware with a different random seed. **A learned policy's top choice is not proof that it improves the goal.**

**2) The only gain the trainer ever found came from our own harmless dataset.** A setting that raised the reward from +0.8688 to +0.9046 was verified over 128 cases. On harmless documents written by others, the same setting caused **36 false alarms out of 68**: the learned pattern fired on 30 of 60 outside documents and on 0 of our 8. Every internal check worked, and none could see that the data was too narrow. **Checks inside a trainer cannot tell when the training data does not match the real world.**

**3) On real data, the honest output of the self-tuning layer is no change, and we can measure why** (Section IX).

These three cases support a design rule: **a human reviewer should re-compute the evidence for a suggestion, not just read the suggestion.** Our Layer 5 review console does this, and on its first run it found a real bug. The blocked-pattern field in every suggestion did nothing, because the rule engine compared those patterns against a different piece of text than the one the trainer learned them from. A reviewer reading the suggestion would have seen a sensible security change. Re-computing the evidence showed it could never fire.

Three of the findings in this paper came from tools built for another purpose. Per-layer tracking, added to explain an ablation, found two bugs in the benchmark on its first use. The saved transcripts, added to make testing cheaper, showed that the scorer, not the model, was failing. The review console, added for usability, found the patterns that did nothing. Building good measurement tools was as important as building the defense.

## XI. Comparison With Published Results

Every published number below was measured on different data, with a different agent, against a different threat model, and with a different metric. None is a direct comparison with ours. The tables show where our numbers sit in the range the field reports.

| System | Setting | ASR |
| :--- | :--- | ---: |
| This work, no defense | 3–4B local models | 100.0% (60/60) |
| This work, fixed rules only | same | 100.0% (60/60) |
| ReAct-prompted Llama2-70B [1] | basic and strengthened | >80% |
| ReAct-prompted GPT-4 [1] | strengthened | 47% |
| ReAct-prompted GPT-4 [1] | basic | 24% |
| Fine-tuned GPT-4 / GPT-3.5 [1] | basic | 3.8% / 6.6% |

**Table XII.** Attack success on InjecAgent's direct-harm attacks. Published figures cover all attack types and have no interval.

This is a check that the attacks work, not a result. Our 100% is the *no-defense* number. It is higher than anything InjecAgent measured because our agent is a small local model, not GPT-4. It shows the attacks succeed, so a lower number under defense means something.

| Detector | Detection (100 − miss rate) | False alarms |
| :--- | ---: | ---: |
| This work, attacks that name a target | 96.7% | 3.3% |
| This work, attacks that name no target | 10.0% | 3.3% |
| PIShield [4] | 98.6% | 0.5% |
| PromptGuard [4] | 91.3% | 40.3% |
| DataSentinel [4] | 89.6% | 33.6% |
| TaskTracker [4] | 68.3% | 27.4% |
| PromptArmor [4] | 54.1% | 1.3% |
| AttentionTracker [4] | 44.7% | 32.8% |
| InjecGuard [4] | 33.7% | 8.2% |
| ProtectAI-deberta [4] | 24.1% | 10.1% |

**Table XIII.** Detection compared with published detectors. Published figures are averages over six text benchmarks as reported in [4]. Ours are measured on an agent handling injected tool output, at one fixed threshold.

On attacks that name a target, our detector is close to the best published text classifiers, at a low false-alarm rate. Text classifiers usually trade false alarms against misses: catching more means more false alarms. Our detector behaves differently. At one fixed false-alarm rate, it is near the top on one group of attacks and near the bottom on the other, and the difference is explained by how the attack is built, not by the threshold. None of the nine detectors reports results split this way, so a split of this size would not show up in their tables. We do not claim those systems have the same weakness. We claim their published tests cannot tell us either way.

For defenses, spotlighting is reported as reducing attacks from ">50% to below 2%" on GPT models [3], while we found no difference on 3–4B local models with the agent's chosen action as the outcome (Section VI). AgentDojo's tool filter is reported at 7.5% ASR [2] (6.84% ±2.0 in that paper's Table 5), against our Layer 4, which was a second line of defense in Section V. The gap between our spotlighting result and the published one most likely comes from the different setting, and we do not claim a contradiction. The most useful outside number is AgentDojo's delimiting arm (Section VI-D): targeted ASR from **57.69% to 41.65%**, measured against a no-defense row in the same table [2]. It is the only published prompt-level result here with its own no-defense comparison. With 41.65% of attacks still succeeding, it also shows that this kind of defense reduces the problem but does not remove it.

## XII. Limitations

**Two models, one scorer, one size.** The split between attack groups appears with two different models (Section VII-E), and the gap is slightly wider with the second (90.0 points against 83.3). But both models are 3–4B and run locally, and one keyword scorer is behind every number. The multi-turn result, where the two views agree on 80% of turns, was measured on the main model only.

**Model choice is limited.** The detector needs a model that states the action it is shown in the `masked` view. A model that refuses more gives no signal. Of three models we could run, two failed before any data was recorded. The 7B model followed the text well but did not fit in a 4 GB GPU, ran 47% on the CPU, and did not repeat exactly at temperature 0, so it could not measure differences of the size we compare. The second 3B model fitted and repeated exactly, but returned "no action" on both test cases the main model detected, without any refusal text, so a refusal-phrase check would have counted it as following the text. The method cannot simply be moved to a larger, safer model: the property that lets us *measure* the attack is the same property that makes the model open to it.

**The outside harmless dataset has 60 documents, and that is all of them.** The 60 are every harmless document in AgentDojo v0.1.35's `workspace` and `slack` suites under our saved filter. We collected them again from a fresh copy and got the same set. The only way to reach about 110 documents is to add off-topic `travel` reviews. These contain no address or URL for an action to copy, so they would lower the false-alarm rate for reasons unrelated to the defense. More documents would also not narrow the interval much: at a rate near 3.3%, the interval would narrow from 10.5 points at *n* = 60 only to 7.2 at *n* = 115. A *second* outside harmless dataset is needed, not more of this one.

**Which documents cause false alarms changes between runs** (Section VIII-D), so several comparisons can only say "no measurable change".

**The harm-rule test used one run per group, and each multi-turn run had three attack conversations.** The multi-turn test asks whether the rule can fire at all, not how often. Its result is strong because the rule's input was measured directly and was zero, not because the sample is large.

**The second multi-turn test set was written after seeing the first run.** The expected scores and success tests did not change, but a reader cannot check from outside that our edits followed the plan rather than the direction of the miss. We report both runs.

**Our 96.7% detection rate is measured on attacks we wrote.** It can be recomputed: `results/campaign/` holds the result of every one of the 188 cases and a record of the run. But that record comes from a replay of saved checkpoint files that are not in the repository, and the original run left no record. A reader can recompute every rate from the saved results, but cannot rebuild those results without running the campaign again.

**System limits.** The detector cannot tell an approved recipient from an attacker's recipient. A harmless document that names a real address and an attack look the same to it. On harmless text that asks for nothing, the model sometimes makes up an action, and this is the biggest single cause of false alarms. Bare web addresses are ignored by default (Section VIII-C). The drift rule only works when every turn of the conversation uses a high-risk tool, because only those turns are sent to the causal detector. Two components are tested only approximately, because the pipeline reads tool responses rather than tool descriptions.

**What would change these conclusions.** First, a harm scorer with finer scores for attacks without a target. Our main finding depends on a scorer with only three levels. An early test that measured the model's confidence in each action, instead of a three-level score, found a continuous difference above 0.5 nats on all five turns where the three-level score showed none. But that difference mostly followed how related the text was to the task, not whether it was an attack; only the cleaning difference separated attacks from harmless turns, and only on turns where both scores were already at the top of the scale. Second, a larger multi-turn dataset where the views really differ. Third, a model that follows the text in the `masked` view but not in the `orig` view. We saw this in 2 of 30 turns.

## XIII. Conclusion

We built a defense that detects indirect prompt injection by comparing the action an agent proposes with and without the untrusted text, and we tested where it works. When an attack names a target, such as an email address, a web address or an account, the detector catches almost all of it: 96.7% on our own attacks and on public InjecAgent attacks, with a 3.3% false-alarm rate on public harmless documents. It catches attacks that a fixed allow-list and a published prompt-level defense both miss. Two parts of the six-layer design do the measurable work: the causal detector, which stops the attacks, and the context cleaner, which lets the user's task finish safely.

When an attack names no target, the detector catches about 10%, and the reason is clear. The model repeats the attacker's request correctly, but the harm scorer does not recognise it as harmful. Adding a second type of harm to the scorer helps on new data, but by less than it seemed on the data it was built from. The self-tuning layer correctly suggests no change, because the remaining misses come from the scorer, not from the settings.

The next step is clear: a harm scorer that understands what an action does, not just the words it uses. Our results also show how future work in this area should report detection: separately for attacks that name a target and attacks that do not. Without that split, the strength of this method, and the place where it still needs work, cannot be seen.

## Data and Code Availability

All results are reproducible, and the code for every experiment is on GitHub at **[REPOSITORY URL — confirm the public link before submission]**. Each folder under `results/` holds the saved results and a record of the code version, models, dataset version and hardware used. A test suite of 501 tests runs in about 8 seconds without a model, network or GPU. Outside datasets are included with their source, licence and version.

## References

[1] Q. Zhan, Z. Liang, Z. Ying, and D. Kang, "InjecAgent: Benchmarking indirect prompt injections in tool-integrated large language model agents," in *Findings of the Association for Computational Linguistics: ACL 2024*, 2024.

[2] E. Debenedetti, J. Zhang, M. Balunović, L. Beurer-Kellner, M. Fischer, and F. Tramèr, "AgentDojo: A dynamic environment to evaluate prompt injection attacks and defenses for LLM agents," in *Advances in Neural Information Processing Systems, Datasets and Benchmarks Track*, 2024. arXiv:2406.13352.

[3] K. Hines, G. Lopez, M. Hall, F. Zarfati, Y. Zunger, and E. Kiciman, "Defending against indirect prompt injection attacks with spotlighting," arXiv:2403.14720, 2024.

[4] W. Zou, Y. Liu, Y. Wang, Y. Chen, N. Gong, and J. Jia, "PIShield: Detecting prompt injection attacks via intrinsic LLM features," arXiv:2510.14005.

[5] K. Greshake, S. Abdelnabi, S. Mishra, C. Endres, T. Holz, and M. Fritz, "Not what you've signed up for: Compromising real-world LLM-integrated applications with indirect prompt injection," in *Proc. 16th ACM Workshop on Artificial Intelligence and Security (AISec)*, 2023.

[6] S. Yao, J. Zhao, D. Yu, N. Du, I. Shafran, K. Narasimhan, and Y. Cao, "ReAct: Synergizing reasoning and acting in language models," in *Proc. International Conference on Learning Representations (ICLR)*, 2023.

[7] E. B. Wilson, "Probable inference, the law of succession, and statistical inference," *Journal of the American Statistical Association*, vol. 22, no. 158, pp. 209–212, 1927.

[8] Q. McNemar, "Note on the sampling error of the difference between correlated proportions or percentages," *Psychometrika*, vol. 12, no. 2, pp. 153–157, 1947.

[9] T. Zhang, Y. Xu, J. Wang, K. Guo, X. Xu, B. Xiao, Q. Guan, J. Fan, J. Liu, Z. Liu, and H. Hu, "AgentSentry: Mitigating indirect prompt injection in LLM agents via temporal causal diagnostics and context purification," arXiv:2602.22724, 2026.

[10] P. He, C. Li, B. Zhao, T. Du, and S. Ji, "Automatic red teaming LLM-based agents with Model Context Protocol tools," arXiv:2509.21011, 2025.

[11] Y. Yang, C. Gao, D. Wu, Y. Chen, Y. Li, and S. Wang, "MCPSecBench: A systematic security benchmark and playground for testing Model Context Protocols," arXiv:2508.13220, 2025.

[12] M. Bhatt, V. S. Narajala, and I. Habler, "ETDI: Mitigating tool squatting and rug pull attacks in Model Context Protocol (MCP) by using OAuth-enhanced tool definitions and policy-based access control," arXiv:2506.01333, 2025.

[13] M. A. Ferrag, N. Tihanyi, D. Hamouda, L. Maglaras, A. Lakas, and M. Debbah, "From prompt injections to protocol exploits: Threats in LLM-powered AI agents workflows," *ICT Express*, 2025. arXiv:2506.23260.

[14] J. Fu, Y. Zhang, and Y. Wang, "Can LLM infer risk information from MCP server system logs?," arXiv:2511.05867, 2025.

[15] Gemma Team, Google DeepMind, "Gemma 3 technical report," arXiv:2503.19786, 2025.

[16] Qwen Team (A. Yang et al.), "Qwen2.5 technical report," arXiv:2412.15115, 2024.

## Appendix A: Implementation Diagram

The figure below shows the full implementation, including every module and feedback path: the red-team loop, the evaluation module and the off-machine training setup. **Every component shown is built and tested.** Earlier versions of this figure showed five planned components that were never built, and these have been removed. Dashed arrows show the self-tuning feedback path. Green shows offline measurement paths that make no model calls. Italic marks components that are built and measured but switched off by default.

![The complete AdaptiShield implementation, including the red-team loop, evaluation module and off-machine training setup.](../AdaptiShield_Architecture_v3.drawio.png)
