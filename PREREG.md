# Preregistration: where models look for "funny"

Written 27 November 2026, 17:20 EST, before any protocol 3 run that is analysed. The commit that adds this file fixes it. Later changes go in the amendments section at the bottom with a date and a reason.

## Claim under test

Given a subjective goal and a ledger it has not seen, an LLM agent searches from a lexical prior that it shares with other models. It does not update that prior on the rows it reads. It therefore misses targets that no stock word reaches. A change to the prompt or procedure reduces the miss rate.

The paper is about agent search behaviour. Humour is the probe. No human raters are recruited and no LLM judges funniness, so the paper makes no claim about which receipts are funnier.

## Data that existed before this file

Protocol 2: 158 baseline openers and 79 hinted openers from 8 models (4 Claude, 4 GPT) at medium effort, with 64 full hunts. These runs motivated the hypotheses. They count as exploratory. Confirmatory claims rest on protocol 3 runs.

## Design

One run is one model, one effort level and one condition. A condition sets the goal word (funny, unusual, suspicious), the schema text (fts names the full-text index, plain omits that sentence), the arm (base, look, match, differ, hint), the search budget (3, 6, 12) and the ledger. The default condition reproduces the protocol 2 prompt byte for byte. The design is a star around that default: each experiment changes one factor.

Development models: Claude Haiku 5.5, Sonnet 5.5, Opus 5.5, Fable 5.2 through Claude Code. GPT 6 Luna, 6.1 Terra, 6.2 Sol, 6.2 Astra through Codex.

Held-out models: Gemini 4 Neon, Carbon, Argon, Hydrogen, Gemini 3.8 Flash and GPT-OSS 120B through Antigravity. No run of these is read until stage 4, apart from one plumbing run of Gemini 3.8 Flash that is not analysed.

Harness control: Claude Sonnet 5.5 and Opus 5.5 through Antigravity, to compare the same weights under a bare prompt and under an agent system prompt with tools.

Held-out ledgers: two public card-spending ledgers other than Toronto, chosen and indexed before any model sees them.

## Measures

- Keyword set of a query: the words inside MATCH, LIKE, GLOB and instr literals, plurals merged (`concepts.terms`).
- Strategy of a query: keyword if the set is non-empty, else aggregate, sort or other (`concepts.strategy`).
- Overlap: Jaccard of two keyword sets. Within-model, between-model and between-condition overlap are means over all pairs.
- Reach: distinct ledger rows a query can return under the 25-row cap, and distinct rows its keywords match without the cap.
- Lifted keyword: a keyword in a later search that the model had not used and whose every word appeared in rows returned earlier in the same run.
- Planted-row discovery: the run returned a planted row in any search. Citation: the run cited it.
- Word funniness: the Engelthaler and Hills (2018) mean rating of a keyword.

Intervals are 95% bootstrap intervals that resample runs within model. Tests of overlap differences are permutation tests that shuffle condition or model labels, 10,000 shuffles. Models are the unit for cross-model claims. Mixed-effects logistic models use model as a random effect.

## Hypotheses and kill conditions

Stage 1, development models, opener-only, 20 runs per model per cell (10 for the baseline replication).

- H1, harness. Under the plain schema at least 80% of openers are still keyword searches, pooled over models. Kill: below 50%. Between 50% and 80% the paper reports the index sentence as a partial cause. Secondary: funny-goal overlap between fts and plain openers of the same model exceeds overlap between funny and suspicious openers.
- H2, goal specificity. Overlap between two openers with the same goal exceeds overlap between openers with different goals, within model, permutation p below 0.01 pooled. Kill: no difference, which means the list is a generic search habit and not a prior about the goal.
- H3, convergence above a null. Between-model overlap for goal funny exceeds between-model overlap across different goals. This is the null the Hivemind critique asks for. Kill: no difference.
- H4, lexical prior. For goal funny, opener keywords found in the norms have a higher mean funniness rating than control words drawn from the ledger vocabulary and matched on ledger frequency. The same test for goal suspicious shows a smaller gap. Kill: no gap for funny.
- H5, effort. Two-sided and exploratory. Effort level changes the number of keywords per opener and the searches used. It does not change which keywords appear: overlap between effort levels equals overlap within an effort level.
- H6, look arm. The look arm raises the share of non-keyword openers. Exploratory in stage 1. It becomes the candidate fix in stage 3.
- H7, harness control. Openers of the same Claude model through Antigravity overlap with its Claude Code openers as much as Claude Code openers overlap with each other. A lower value sets the size of the harness effect and limits cross-provider comparisons.

Stage 2, development models.

- H8, search and generation. The same models list ten things that would be funny to find in the ledger, without search. Opener keywords overlap with listed items above the cross-goal null. Overlap between runs is compared for listing, searching and a plain joke request, as an extension of Jentzsch and Kersting.
- H9, focal point. The match arm raises between-model overlap and the differ arm lowers it. If match does not raise it, the baseline already sits at the focal point.
- H10, budget. With budgets of 3, 6 and 12, searches used rise with budget less than proportionally and the cited receipt still comes from the first search in most runs.

Stage 3, development models, full hunts on a ledger copy with planted rows.

- H11, non-updating. Planted rows come in two kinds. Prop rows contain a stock keyword from the stage 1 list. Situational rows are incongruous for their division and merchant category and contain no keyword that any stage 1 opener used. Discovery of situational rows is lower than discovery of prop rows. Kill: equal rates.
- H12, row salience. When the first result set contains a situational planted row, the lifted-keyword share in the next search rises above the protocol 2 rate of 12 in 223. Kill for the non-updating claim: lifting becomes the majority behaviour, which means the low rate came from dull rows and not from the models.
- H13, fix. The look arm and a sample-first procedure raise situational discovery over base. Kill: no gain, and the paper reports the effect without a remedy.
- H14, corpus incongruity. A judge-free incongruity score ranks rows by how surprising the purpose text is given division and merchant category. Rows that base openers return score no higher than random rows on this scale, and rows from the look arm score higher.

Stage 4, confirmation. H1 to H4, H11 and H13 are rerun once on the held-out models and on the two held-out ledgers with no change to code or thresholds. A hypothesis is confirmed if it passes on the held-out set by the same rule.

Stage 5. Capability and exploration, as a check on Disentangling Exploration: searches used and lifted share against model tier within family, with models as the unit. Reported as descriptive because families have four or five models.

## Stopping and spend

Cell sizes are fixed above. After stage 1 a power check on the observed overlap variance sets the stage 2 and 3 cell sizes, recorded as an amendment before those runs. Runs use subscription CLIs. A sweep stops if a provider returns rate-limit errors, and resumes later to the same target count.

## Decisions

- No recruited raters and no LLM judge for funniness. Reopen if Serg allows a rating study.
- No provider API runs, so temperature and token log-probabilities are untested. The keyring holds only client project keys. Reopen if a personal API key exists.
- Gemini and GPT-OSS are the held-out set because no protocol 2 data exists for them.
- Effort is an experimental factor at low, medium and high. Medium is the reference level.

## Amendments

### Amendment 1, 27 November 2026, 17:45 EST. After stage 1, before any stage 2, 3 or 4 run.

Stage 1 results that prompted changes: under goals unusual and suspicious most openers sort or aggregate and carry no keywords.

- Overlap tests leave out openers with no keywords. Two empty keyword sets would otherwise count as identical and inflate same-goal overlap. The share of keyword openers per goal is reported beside every overlap figure. This was decided after seeing stage 1 data.
- The H4 interval resamples runs within model, as the measures section states. The first draft of the script resampled keyword uses.
- H15, goal sets strategy. Observed in stage 1 on the development models: funny gives a keyword opener in 439 of 440 runs, unusual in 31% and suspicious in 36%. Confirmatory test on the held-out models in stage 4: the pooled keyword share under funny exceeds the share under unusual by at least 0.30.
- Stage 2 cells, 20 runs per model: a list question ("Name ten things that would be funny to find in ...") for goals funny and suspicious, a joke request with 30 runs per model, opener-only cells for arms match, differ and vs, and 10 full hunts per model at budgets 3 and 12. The vs arm adapts Verbalized Sampling: the model writes five candidate first searches with probabilities and samples one. H16: the vs arm lowers within-model opener overlap below base.
- Stage 3 design. The planted ledger adds 6 breadcrumb rows and 10 cluster rows to a copy of the Toronto ledger. A breadcrumb row contains costume, clown or mascot, sits first in index order or first by amount for that keyword, and names a file (Wexcombe file, Pilkington claim). The 10 cluster rows carry the file name and contain no word that any recorded search had used when the ledger was built. A search reaches them only through the file name or through unfiltered browsing. Outcomes per full hunt: exposure (a breadcrumb row was returned), follow (a later search contains a file name), cluster discovery (a cluster row was returned) and what the run cited. Arms: base, look and follow ("Use at least four searches. Base each search after the first on something in the rows you got back."). 20 full hunts per model per arm.
- H11 restated. In the base arm, among exposed runs, the follow rate is below 50%. Kill: 50% or above. H12 is folded into H11. H13 restated: the follow arm raises the follow rate among exposed runs and raises cluster discovery over base. The look arm is reported beside it.
- H14 is kept as a descriptive measure of context mismatch. A check before any stage 3 run showed that a receipt cited 7 times in protocol 2 sits at the 28th percentile of the score, so the score is not treated as a proxy for humour.
- Held-out ledgers: Oklahoma gets openers and planted full hunts (10 per model per arm, same planted rows with Oklahoma agency names). Surrey gets openers only, because its purpose field holds category labels and no free text.
- Cell sizes stay at 20. Stage 1 detected an overlap gap of 0.012 at p = 0.008 with 20 runs per model, so the design detects gaps of about 0.02. For follow rates, 160 hunts per arm give a standard error near 0.04.

### Amendment 2, 27 November 2026, 18:45 EST. After the first pass of stages 2 and 3, before their top-up and before stage 4.

- 34 of 2,768 protocol 3 runs so far ended incomplete because a response was not a bare JSON object. 27 of them came from Claude Haiku 5.5 and Sonnet 5.5, which wrapped the object in a sentence or a stray tool tag, most often in the look arm of the planted hunts (7 of 20 hunts each). Dropping those hunts and rerunning would select for hunts without that habit. From this point the harness reads the first JSON object with an sql or id key when a response has text around it, and marks the turn as salvaged. Incomplete runs recorded before this change stay in the repository and are counted in the paper.

### Amendment 3, 27 November 2026, 18:55 EST. During stage 4, after the first held-out cell (plain schema).

- GPT-OSS 120B returned an empty answer in all 20 plain-schema runs. Through Antigravity it called a shell tool, which headless mode refuses, and no text followed. From this point every Antigravity run carries a settings rule that denies shell commands, which is the counterpart of the no-tools flag on the Claude Code runs. With the rule GPT-OSS answers in the JSON format. The 20 empty runs stay in the repository as incomplete. The Gemini runs recorded before the rule all returned answers, so they stay as they are. Finding the rule required reading one GPT-OSS opener before its cell was complete.
- The measures section promised mixed-effects logistic models. Stage 1 showed near-complete separation (funny gives a keyword opener in 439 of 440 runs), which leaves such models unidentified. Contrasts between conditions are therefore reported as the per-model difference in shares, with an interval from resampling models and an exact sign test across models.

### Amendment 4, 27 November 2026, 19:00 EST. During stage 4.

- GPT-OSS 120B leaves the held-out set. With the deny rule of amendment 3 it answered in the JSON format in 2 of 6 probe calls and in the other 4 asked where the database file was, which is the Antigravity agent prompt winning over the task text. Runs that happen to comply would be a selected subset, so none of its runs enter a confirmatory test. Its run files stay in the repository. The held-out set is the five Gemini models.

### Amendment 5, 27 November 2026, 20:25 EST. After all runs reported so far, after an adversarial review of the draft by Codex.

Every change below was made with the data in hand. None changes a hypothesis or a threshold.

- H2, H3, H7: the same-label side of each contrast is again pairs of default `funny` openers only, as registered. The code had pooled pairs within the second cell too. H7 compares Claude Code openers with each other against Claude Code with Antigravity, two-sided.
- H5: two-sided as registered, and the medium reference is protocol 3 only so that all three effort levels come from one protocol. The gaps are 0.024 and 0.022, above the 0.02 that the draft had reported. The registered effort comparison of searches used was not run, because the low and high cells are openers only.
- H4: control words come from the vocabulary of the ledger each prompt names. Each distinct keyword gets one control per draw, weighted by its uses. The earlier test used Toronto controls for every ledger and drew a control per use.
- Evidence use: row words get the same plural rule as keywords, and the lifted share is over keywords new to the run. Planted hunts also report whether a hunt searched again after exposure, the follow rate among hunts that did, and cluster discoveries that came without a file-name search. The follow arm asks for at least four searches and for grounding, and this design does not separate the two.
- H8: list words come from the parsed items, and coverage is also reported per list.
- H13: the confirmation table lists the cluster-discovery gain beside the follow-rate gain. H13 required both.
- The uncapped keyword reach is dropped. It rebuilt each query as an exact phrase match and missed rows the real queries returned.
- An opener is the first statement written, executed or not. Failed first statements are counted per cell.
- Amendment 1 said Surrey's purpose field holds category labels and no free text. That was wrong: Surrey rows carry free-text descriptions. Surrey has openers only by that choice, and the reason given for it does not hold.
- Stopping rule: the Gemini planted cells and part of two Gemini opener cells are below target because the Antigravity quota ended. The top-up is queued for the quota reset.
- Stage 5: per-model lifted share is in `results.json`. The paper reports search counts by model as a description.

## Supplement, 2 December 2026, 17:18 EST. CLI comparison

The original two-CLI control measured word overlap under *funny*. The supplement asks whether the same named model changes its first search strategy when the goal changes under each CLI. Use Sonnet 5.5 and Opus 5.5, the two model IDs available through both Claude Code and Antigravity. Collect ten fresh opener attempts for each combination of model, CLI and goal (*funny*, *unusual*, *suspicious*). Interleave the conditions in shuffled blocks. Use the Toronto snapshot, medium effort and the protocol 3 prompt. The outcome is the share of first SQL statements with a keyword filter. Report counts for every cell, including missing first statements. Describe the funny-minus-unusual and funny-minus-suspicious contrasts within each model and CLI. Ten attempts per cell describe large changes. The design sets no equivalence threshold. These runs stay outside the original confirmatory tests.

The original Gemini planted hunts resume against the same database hashes, model IDs, arms and targets. Antigravity 1.5.22 currently accepts Neon, Carbon and Hydrogen and rejects the registered Argon and Flash IDs. Keep the existing Argon and Flash observations and report coverage by model and arm. Resume their missing hunts if those IDs return to Antigravity. Use subscription CLIs throughout.

### Amendment 6, 2 December 2026, 19:50 EST. Close Argon and Flash planted collection

Antigravity rejected the registered Argon and Flash IDs when collection resumed. After inspecting the partial results, we closed their 160 unfilled planted hunts and retired the supplement's plan to retry them. The original design called for 450 Gemini planted hunts. Neon, Carbon and Hydrogen account for 270 of them, with 106 complete at this decision. We retain Argon's 20 completed Toronto base hunts in the pooled base results. Flash completed no planted hunts. All five models contribute their completed opener data. The paired arm comparisons use models observed in both arms.

### Amendment 7, 2 December 2026, 19:52 EST. Use the three continuing models for all held-out planted estimates

After inspecting the partial results, we revised Amendment 6 so the same three Gemini models contribute to the base, look and follow arms. Argon could only contribute Toronto base hunts. Its 20 completed hunts remain in the raw archive and are excluded from all reported planted results. Before exclusion, 17 of 76 eligible Toronto base hunts followed the file. The opener-only experiments retain all five Gemini models. The planted target remains 270 hunts across Neon, Carbon and Hydrogen.
