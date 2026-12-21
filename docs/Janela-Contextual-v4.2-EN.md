# Janela Contextual

**Memory for AI agents working on projects that change over time**

Version 4.2 • Technical proposal for review • December 20, 2026

**Author and project creator:** Rafael Gomes<br>
**Contact:** rafaelgedsaki@gmail.com

## Executive summary

**When a project changes, how can an AI agent tell which decisions still hold?** An accurately recorded instruction can become obsolete. Janela Contextual combines search across original documents with a history linking each decision to its supporting evidence and conditions.

### What the prototype demonstrated

**The Python and SQLite prototype passed all 117 software tests across four modules (three core cycles plus the optional `tools/dossier` module).** In a separate trial, three configurations ran predefined scripts on six revisions of *As Cinzas de Valdris* (*The Ashes of Valdris*), a synthetic manuscript of roughly 4,000 words per revision. The pilot used no language models.

- **Clue discovery.** With the same query expansion and filtering strategy, both the file-based script and structured memory with retrospective search passed all four discovery checks.
- **History and rules.** Both structured configurations passed all 11 checks. The file-based script ran five and passed all five. Its script omitted the remaining six.

Every item attempted passed. The coverage gap leaves open how a file-based agent would handle the six remaining tasks. [Section 13.2](#132-deterministic-narrative-pilot) details the 15 pilot items and the software tests.

### Two instructions, one open question

In one pilot scenario, an author revises *As Cinzas de Valdris* with an AI assistant. Each time the plot changes, the assistant must determine which instructions still apply.

In the first version of Chapter 4, the narrator refers to a banquet guest only as “His Majesty.” The guest keeps his hands under the tablecloth throughout the meal. Only in Chapter 28 does the reader learn that an impostor has a mark on his palm.

The author asks the assistant to **preserve the sentence describing the gesture** and **explore whether the character was hiding the mark**.

In a later revision, the author moves the banquet to Chapter 7 and splits the character into King Aldric and the Usurper. The scene still says only “His Majesty.” The assistant can preserve the sentence. To develop the clue, it must ask the author one question. **Who was at the table, Aldric or the Usurper?**

[Section 10.4](#104-the-kings-banquet-in-the-pilot) traces how the prototype handles each request across revisions.

### Project status

|Status|Scope|
|---|---|
|Implemented and tested|Six domain tables, revision-specific text search, premise links, decision history, passage tracking and reopening proposals.|
|Specified for the product|Initial interview, tiered review, Exemplar Library, semantic anchors, attention budget and authorized asynchronous processing.|
|Awaiting validation|Free-form instructions, benefits on long works, scheduling benefits, total cost and the value of human review.|

### Research proposal

The [next study](#135-next-study-with-language-models-and-human-review) compares structured memory with an agent keeping a Markdown decision log. Does structured history reduce reliance on stale decisions enough to justify maintenance and human review time? The study will also test whether an agent can discover useful connections without knowing the clues in advance.

### Product decisions

|Decision|Proposed behavior|
|---|---|
|Activation|The user selects Project Mode or accepts the agent’s suggestion.|
|Storage|Versioned sources, observations, events, rules, relationships and decisions with traceable origins.|
|Conversation input|A minimal project header, relevant records and evidence needed for the task.|
|Deferrable work|Extensive cross-checks, review of weak signals and audits of hidden dependencies.|
|Authority|The user or an authorized reviewer approves changes to canon and resolves questions of intent.|
|Cost controls|Scope, deadline, usage cap and cost log for each scan.|

### Reading guide

- **Product** — [Activation](#3-activation-and-initial-interview), [review](#7-review-inbox), [quality examples](#8-qualitative-memory-and-the-exemplar-library) and [conversation continuity](#9-conversational-memory-and-anchors).
- **Engineering** — [Data and versions](#4-data-model-and-semantic-tags), [retrieval](#5-retrieval-in-daily-work), [evidence integrity](#54-evidence-integrity-in-delivered-context), [background review](#6-asynchronous-semantic-reassessment) and [implementation](#12-reference-implementation-and-governance).
- **Evaluation** — [The banquet](#104-the-kings-banquet-in-the-pilot), [pilot results](#132-deterministic-narrative-pilot), [next study](#135-next-study-with-language-models-and-human-review) and [local reproduction](#15-local-reproduction-and-version-history).

## 1. Problem and objectives

Long projects accumulate documents, conversations and decisions whose meaning changes over time. Even when everything fits in the context window, information position can affect retrieval [1]. A rolling summary may discard the very detail that a later revelation makes significant.

In Round A of the [next study](#135-next-study-with-language-models-and-human-review), repeat the same question under C1, placing evidence at the beginning, middle and end of the context [1]. At each position record separately whether the agent found the passage and whether it applied the correct decision for the requested revision.

### Four design goals

The main trial compares a file-based log (C2C) with structured memory and retrospective search (C4A). The formal proposal and this protocol share four goals.

1. **Review decisions.** Identify which instructions depend on a changed premise and ask for clarification when the source leaves room for doubt.
2. **Recover clues.** Use new information to find earlier details in the original text, even if no one tagged them.
3. **Revisit ideas.** Suggest a deferred idea again once all recorded obstacles have been resolved.
4. **Limit context use.** Consult only relevant passages and measure whether the savings justify maintaining the history.

Corresponding measures are the stale decision rate, clue coverage, correct resumptions without duplicates and total usage per task. Section 13.5 specifies the comparison.

### Product requirements and extensions

Basic fact retrieval and user control apply across all four goals. The agent should retrieve a confirmed book title and let the user inspect sources, correct interpretations, defer decisions or restrict background work.

The Exemplar Library (Section 8) selects references for quality and purpose. Conversation anchors (Section 9) recover earlier discussions. Sections 13.3 and 13.4 give separate evaluations. The pilot tested resuming ideas with recorded obstacles. Open-ended retrieval of an old conversation still awaits validation.

## 2. Architecture overview

The **raw context window** is the active context of one model call. The **retrievable context** is the project’s searchable external memory, which may exceed one call’s capacity. Answer quality depends on finding relevant records, preserving fidelity to sources and selecting what fits.

```mermaid
flowchart TD
 A["Authorized versioned source"] --> B["Searchable scenes or sections"]
 A --> C["Records and decisions with evidence"]
 D["Question or revision"] --> E{"What is needed?"}
 E -->|Passage or clue| B
 E -->|Fact or dependency| C
 B --> F["Check passage in requested revision"]
 C --> F
 F --> G{"Enough evidence?"}
 G -->|Yes| H["Answer with source and scope"]
 G -->|Intent missing| I["Ask the decision maker"]
 G -->|Evidence missing| J["Record open question"]
 I --> C
```

Initial indexing may import fields the user has declared official, such as the title, into canon. The agent distinguishes extracted content, inferences and authorized statements. Scans generate review proposals while preserving original files.

**Two retrieval paths.** Text search finds unrecorded clues. ID lookup follows known relationships. When both reach one passage, record both routes and present it once.

### 2.1 Temperature, evidence and validity

The **Hot Canon** holds approved knowledge for daily use. The **Cold Archive** preserves rarely used details, hypotheses and possible anomalies. Temperature sets retrieval priority. Certainty depends on evidence. Validity depends on version and applicable time period.

|Record|Temperature|Evidence or authority|Use|
|---|---|---|---|
|Title supplied by author|Hot|Author confirmed|Project header|
|Magic rule MAG-02|Hot|Approved rule|Check relevant scenes|
|Reference dialogue|Cold|Author approved for subtext|Example or critique|
|Minor character’s eye color|Cold|Explicit in Chapter 6|Specific query|
|Y’s glance in Chapter 4|Cold|Explicit gesture|Evidence for possible links|
|Glance foreshadows betrayal|Cold|Interpretive hypothesis|Review|
|Hypothesis the author wants to explore today|Hot for this session|Provisional|Discussion labeled as hypothetical|

The Cold Archive supports **exploratory access** on request or during authorized scans, and **triggered access** when semantic relevance brings a reference back into conversation or a rule edit initiates targeted review. Section 9 describes these mechanisms.

A session may temporarily activate a hypothesis or analogy. When the task ends, the agent drops it from subsequent selections. Its confirmation status and authority remain unchanged.

### 2.2 What each source can establish

Text establishes what appears in the work. The author clarifies intent and plans. Dialogue establishes that someone made a claim. Its truth within the fictional world requires separate evidence. In software, a contract defines expected behavior, code shows implementation and a test records behavior under specific conditions.

When sources disagree, keep both claims with their scopes. If the author says X should survive while the published chapter describes X’s death, record a planned revision and retain the published account.

### 2.3 Four dimensions of memory

These dimensions describe how records are used. A single decision may bring together facts, relationships, examples and reasons discussed in conversation.

|Dimension|Question|Typical mechanism|
|---|---|---|
|Factual|What is established in this scope?|Current metadata, facts and rules|
|Relational|What depends on this change?|IDs and reverse indexes|
|Qualitative|Which solution worked well and under what conditions?|Exemplars selected by skill and purpose|
|Conversational|Which part of an earlier discussion is useful now?|Direct request, semantic association or linked event|

### 2.4 Six independent record properties

|Property|Sample values|Determines|
|---|---|---|
|Temperature|Hot, cold|Priority for active context|
|Certainty|Confirmed, probable, uncertain, disputed|Support for a specific claim|
|Nature|Real, hypothetical, fictional, experimental|Universe in which a claim applies|
|Activation|Explicit, semantic, deterministic|Allowed triggers and combinations|
|Validity|Current, pending review, obsolete|Usability for the version and period|
|Authority|User, document, system, agent inference|Origin and scope of a claim or decision|

A confirmed rule in a hypothetical scenario may stay cold until the next analogy. A disputed claim may be central to a discussion. Each transition records the property changed and the evidence behind it.

## 3. Activation and initial interview

The agent offers Project Mode for recurring work, interdependent sources or decisions worth preserving. Users can also activate it directly. One-off conversations need no indexing.

The interview adapts to available sources. Extract what is already known and group outstanding configuration questions into one round.

|Question|Configuration effect|
|---|---|
|Which version governs current work?|Select work, edition, folder or code branch.|
|What must always be available?|Define header and essential fields.|
|Which rules should be checked?|Identify conditions, exceptions and authoritative sources.|
|What is still being planned?|Separate hypotheses, future decisions and current state.|
|Which passages or solutions are exemplary, and why? What should we avoid?|Guide initial Exemplar Library selection and criteria.|
|Which examples may I bring up spontaneously? When should I flag blocked ideas?|Set anchor scope, silence preferences and alert frequency.|
|Who can confirm changes and how much can we spend?|Set permissions, budget and scan authorization.|

Before expanding indexing, show sample records and links. The user corrects categories, aliases and priorities. Those decisions guide later batches.

## 4. Data model and semantic tags

Each object has a stable project ID. Object revisions preserve history. A scene can change chapters while keeping its editorial identity. A draft copy needs a separate locator.

The conceptual model distinguishes sources, entities, events, claims, rules, relationships, decisions, blockers, exemplars, anchors, indexes and runs. The prototype consolidates these into **six domain tables**. The auxiliary FTS5 index can be rebuilt from sources. Vector search is a planned extension.

|Table|Contents|Question|
|---|---|---|
|`sources_versions`|Project, document, unit, text, source role, project and document revisions, archive status, hash, permissions and initial tags|What text was available at that revision?|
|`records`|Typed versioned records, content, perspective, validity period and six properties from Section 2.4|What was observed, claimed, proposed or established?|
|`anchors`|Record and source versions, quotation, context, preceding anchor, location and support|Where is the passage and what does it still support?|
|`relations`|Source, target, type, role, state, evidence, revisions and release conditions|Who participated and which conclusions depend on this?|
|`decisions`|Author, action, target, scope, rationale, versions reviewed and prior decision|Who decided what, with which information?|
|`audit_runs`|Run, method, authorization, budget, usage, coverage and results|How did verification proceed and what did it find?|

Prototype prefixes `src:`, `rec:`, `anc:`, `rel:`, `dec:` and `run:` identify object classes. Product examples also use abbreviations. Word or vector proximity suggests candidates. An ID retrieves the exact object.

**Three version references.** Project revision places a query in editing history. Object revision identifies the wording or relationship used. Assessment revision identifies a new conclusion about the same requirement. If the author confirms Kael carried a crystal without changing the magic rule, the scene assessment changes.

### 4.1 One event shared by two records

X’s death has ID `1245ABC`. X’s record shows the victim role. Y’s record shows established responsibility. If the text establishes only that Y gave an order, preserve that specific role. Both records reference one event. A role change requires revisiting the event and derived relationships.

Fiction has three timelines. When did it happen? When did readers discover it? When did each character learn about it? A Chapter 10 query must respect the requested perspective even if the ending is already written.

### 4.2 A signal and an interpretation

The product view separates two objects. The shortened ID `FRIO-991` survives temperature changes. Names and revisions are illustrative. The example below uses English field labels.

```json
{
  "observation": {
    "id": "FRIO-991",
    "summary": "Y glances sideways at X during the oath.",
    "source": {"revision": 7, "chapter": 4, "scene": "oath"},
    "evidence": "explicit_in_text",
    "temperature": "cold",
    "validity": "current"
  },
  "hypothesis": {
    "id": "REL-203",
    "source": "FRIO-991",
    "target": "EVT-TRAICAO-28",
    "type": "possible_foreshadowing",
    "evidence": "inference",
    "status": "awaiting_review"
  }
}
```

The author can reject `REL-203` and keep `FRIO-991`. The observation remains useful for characterization. A later revision may suggest another interpretation.

### 4.3 Preserving evidence after an edit

A **text anchor** locates a passage linked to a record version. A **conversation anchor** (Section 9) preserves the purpose of a contribution. One observation can have several text anchors.

1. Limit search by project, revision, permissions and source role. A draft copy may matter for that draft while remaining outside a canonical manuscript review.
2. Search for the exact quotation and surrounding text. The prototype compares up to 60 characters on either side. Keep all plausible matches or record absence. After extensive paraphrasing or refactoring, conservative fallback states are `nao_encontrada` (not found) and `nao_verificada` (unverified). Future work includes semantic or structural reanchoring using an abstract syntax tree.
3. Assess support separately. A located quotation may have changed meaning. Leave support pending if context changed without adequate verification.
4. When choosing a new location, retire prior candidates and create a successor anchor. Follow lineage to update current links, including passages that disappear and return.

> **Before** — The witness confirmed it. “Varen looked away.”

> **After** — The witness fabricated the story. “Varen looked away.”

The quotation remains locatable. The claim that the gesture occurred loses this support. A conclusion about what the witness said may still hold. Indicate which claim is under review.

### 4.4 Identity, premises and decisions

A separate participation relationship distinguishes “someone addressed as His Majesty hid his hands” from “the impostor hid his hands.” A confirmed rename keeps the ID. Splits and merges preserve lineage and require reassigning roles according to evidence. The pilot tested splitting. Merging remains planned.

|Change|Reassess|Preserve|
|---|---|---|
|Guest identity|Participation, foreshadowing and whether to pursue the clue|Gesture and independent wording request|
|Banquet location|Anchor and support in new version|Evidence the author saw when deciding|
|Rule or exception|Every dependent proposal and its other blockers|Previous assessments|

Reverse lookup starts from the changed item. For `participante`, follow the assignment’s own ID. For `depende_de`, follow the dependent source. Visit each ID once even with cycles. Users confirm how to handle circular dependencies. The list determines **what to check**. Current evidence determines **what to suspend**.

Compute validity at the requested revision. A decision can be active, suspended on one or more premises, superseded or undone. Resolving one of two causes leaves the other visible. Undo adds a linked entry. A query predating a decision reveals neither the action nor the versions examined.

### 4.5 Recording a change announced in conversation

The pilot loads scripted changes. Conversation requires distinguishing possibilities, instructions and reports of completed edits.

|Author’s message|Expected response|Memory effect|
|---|---|---|
|“What if we split the king into two characters?”|Explore consequences and show affected scenes.|Keep the hypothesis separate from confirmed facts.|
|“I’ve decided to split the king into two characters and move the banquet later.”|Record intent and ask where the scene belongs if needed.|Mark execution pending. Keep the current chapter as the source.|
|“I’ve split the king into two characters and moved the banquet to Chapter 7.”|Check the authorized version, distinguish the draft and see who was present.|Update confirmed changes only. Suspend the interpretation if identity remains uncertain.|

**Proposed write procedure.** Identify the source revision and show the effects of changes requiring confirmation. Once authorized, update records, passage references and relationships in one transaction. Concurrent edits require rechecking. No partial writes should become visible on failure.

**Undo.** Identify the message, sources, prior version and affected records for each operation. Corrections create linked revisions. Repeating the same instruction must preserve the outcome without duplicating a decision.

**Testing.** Vary message order, introduce author corrections and interrupt writes. Check stored state after each round. A convincing answer may conceal an incorrect write, so inspect versions, references and decisions in force.

## 5. Retrieval in daily work

Start with the least expensive operation capable of providing sufficient evidence.

1. **Resolve scope.** Identify project, revision, entities, period, permissions and perspective. Ask if two namesakes would change the answer.
2. **Look up exact records.** Check metadata, IDs, approved rules and links. A current title field suffices for “What is the title?”
3. **Retrieve candidates.** Combine term, semantic, relational and logical searches. Include the Cold Archive as requested. Check enabled anchors for relevance under Section 9. For examples and critiques, consult Section 8.
4. **Select evidence.** Deduplicate, limit hops and prioritize current sources. Leave room for contrary evidence and conversation.
5. **Open necessary passages.** Judge voice, rhythm, nuance and ambiguity in the prose. For software, inspect implementation, consumers and relevant tests.
6. **Answer or ask.** Give the conclusion, source and material uncertainty. Ask briefly about missing intent. Search authorized sources first for verifiable facts.

For whole-work assessments, divide reading into units and record coverage. Reviewing only the closest matches cannot establish that the entire work is contradiction-free.

### 5.1 Finding less obvious connections

|Mechanism|Retrieves|Example|
|---|---|---|
|Terms and aliases|Literal occurrences and known variants|Y, title and pseudonym|
|Embeddings of descriptive summaries|Similar situations|Omission, hesitation and questionable loyalty|
|Entity relationships|Distant details linked by a person, object or event|King, gloves, hands and scar|
|Conditions and dependencies|Facts satisfying or contradicting requirements|Direct sunlight and scene conditions|

A king wears gloves at every meal. Forty chapters later, an impostor is revealed to conceal a scar on his hand. The object and body part link the scenes even if their summaries have low semantic similarity. Each mechanism contributes candidates before final ranking.

Keep summaries descriptive. Labeling every suspicious gesture “evidence of betrayal” could make the system retrieve its own interpretation as independent evidence.

### 5.2 Two layers of the Cold Archive

**Layer 0 — searchable versioned text.** Keep each original unit, title and available entity and location references. An empty entity list leaves a scene searchable. Earlier versions remain accessible under retention policy.

**Layer 1 — evidence-backed records.** A user annotation, rule, anomaly or later discovery can justify a record. A new question can reopen an old scene without requiring every small gesture to be indexed in advance.

In *As Cinzas de Valdris*, the palm mark prompts a search for hidden hands. The pilot expands the query to “mãos” (hands), “toalha” (tablecloth) and “luva” (glove). An independent oath search uses Varen’s name. The system reads candidate scenes, examines competing explanations and records each discovery path. Vocabulary was tailored to these scenes. Query generation on unseen works remains untested.

### 5.3 Handling contrary evidence

For possible foreshadowing, look for innocent oaths, habitual gestures and contradictory passages. Require a citable source for supported alternatives. Retelling the same episode does not count as another occurrence.

### 5.4 Evidence integrity in delivered context

**Retrieving the right document does not guarantee that the model received the right evidence.** Any excerpting, compaction, deduplication or context-assembly operation must preserve traceability between the query, the source version and the passages required to evaluate the evidence.

Five mandatory operations apply before delivering excerpts to a language model:

1. **Identify supporting occurrences.** Locate a supporting paragraph range for each query–unit pair (using tokenizer-faithful FTS5 matching, never loose substring checks).
2. **Construct anchor intervals.** Build paragraph-level windows that preserve those occurrences, including adjacent list items and short dialogue replies.
3. **Merge intervals by union.** Combine overlapping or adjacent intervals while keeping distant intervals in the same unit separate so a second query never overwrites evidence for the first.
4. **Verify delivered body text independently.** Re-evaluate each query using FTS5 over each discontinuous delivered block independently (excluding headers, metadata and query labels, so `NEAR(...)` cannot match across omitted gaps).
5. **Report missing, omitted or insufficient evidence explicitly.** Never collapse omitted unit lists with `(+N)` and never claim a unit is covered by another block unless that block’s delivered text satisfies the query.

```text
Query
  ↓
Document retrieval
  ↓
Occurrence identification
  ↓
Interval construction and union
  ↓
Context assembly
  ↓
Independent verification on delivered body
  ↓
Delivery to model (or expand / re-query / report insufficiency)
```

#### Four formal evidence states

|State|Meaning|
|---|---|
|Absent in source (`ausente_na_fonte`)|The selected unit’s body does not contain the required match.|
|Omitted during excerpting (`omitida_no_recorte`)|The source contains the match, but windowing excluded it.|
|Lexically visible (`visivel`)|At least one delivered block literally satisfies the query in FTS5.|
|Semantically sufficient (`semanticamente_suficiente`)|The passage genuinely supports the intended conclusion (requires human or LLM judgment).|

Zero-hit queries are reported as `N/A` (`nao_aplicavel`) rather than inflating lexical coverage.

#### Three distinct coverage metrics

|Metric|What it measures|
|---|---|
|Document coverage|Matching units in the dossier, including cross-references, divided by all authorized hits. Unmatched pins cannot increase this count.|
|Lexical coverage|Selected query–unit pairs with a visible body match divided by delivered selections, including explicit pins. Cross-references are checked separately.|
|Semantic sufficiency|Delivered passages that legitimately substantiate the conclusion being evaluated.|

The optional module [`tools/dossier/`](../tools/dossier/README.md) implements this pipeline outside the six-table `ciclo1/` storage core.

> In the 12 of 30 scenes I examined, I found no other oath where Varen repeated the gesture. I still cannot tell whether the clue was intentional.

Report partial coverage explicitly. With an answer key, locate the earliest loss in extraction, retrieval, interpretation or presentation. Without one, sample scenes just below the cutoff and others excluded by every filter. A first test might split ten extra reads into seven near the cutoff and three elsewhere. Report groups separately.

## 6. Asynchronous semantic reassessment

A new rule can change the interpretation of an untouched scene. The proposed background routine investigates such effects. The pilot tested reassessment with programmed rules. Scheduling benefits remain unmeasured.

The user authorizes a one-time or recurring run and sets scope, deadline and usage cap. The platform schedules work within those constraints. Before presenting results, the agent verifies that the sources remain current.

### 6.1 Execution cycle

1. **Freeze inputs.** Record versions of files, rules, indexes, decisions and permissions. Estimate usage and verify authorization.
2. **Identify changes.** Compare scenes, sections, functions or files against the last processed revision. Incorporate user notices and detect unannounced edits.
3. **Reassess affected records.** Update observations and embeddings for changed passages. Flag conclusions whose support changed. Retain the last approved version.
4. **Expand scope.** For each changed event or rule, look for earlier signals, direct and indirect consumers, exceptions and contrary evidence. Revisit unchanged scenes if necessary. Check the blocker index and previously missed links.
5. **Verify candidates.** Use deterministic checks where sufficient. Reserve model reading for interpretation and consult originals.
6. **Review exemplars.** When authorized, compare new candidates with current examples and flag obsolete references.
7. **Prepare review.** Group common causes, respect current rejections and rank by impact, evidence and urgency.
8. **Deliver results.** Report versions, scope, cost, open questions and findings. Recheck affected sources before accepting a decision.

Default to an **incremental scan**. Recommend a **broader audit** after schema changes, many orphaned references or recurring omissions in samples. Present an estimate for user authorization.

### 6.2 Controlling combinatorial growth

Comparing every distinct pair of 100,000 records takes 4,999,950,000 comparisons. With 50 changed events and 30 candidates per event, detailed reading covers at most 1,500 pairs. This excludes indexing and filtering. The candidate count is illustrative.

Adjust limits to risk. Check all 200 known dependencies of a mandatory rule or explicitly report partial coverage. Semantic candidate caps apply to exploratory links. Sample low-ranked pairs to estimate omissions.

### 6.3 Budgets, interruptions and concurrency

- **Budget.** Show platform units, estimate, cap and deadline. Reserve enough capacity to finish the current batch. Pause before exceeding the remaining allowance.
- **Resumption.** Save the last completed batch. Identify tasks by project, versions, operation and configuration. Reuse valid results on retry and avoid duplicate proposals.
- **Concurrent revisions.** Flag findings for rechecking when a passage changes mid-analysis. Older decisions cannot overwrite newer ones.
- **Cancellation.** Stop new submissions, log consumed work and report partial coverage. Preserve approved canon.

### 6.4 What can wait

Three decisions are independent. A change may justify revisiting old clues. The search can run immediately or in the background. The author can choose when to review results. The pilot ran a local script. Measuring scheduling benefits requires repeating the same investigation with identical data and limits at both times.

Check known dependencies first. Spend the remaining exploratory budget on unknown links. At the deadline, distinguish verified dependencies from unexamined leads.

## 7. Review inbox

Each item should be quick to read. Lead with the decision, then show the event, related rule or passage, rationale, uncertainty and source links. Let users inspect full evidence before responding.

> **Does the new passage resolve the courtyard lighting question?**
>
> The rule requires direct light at the focal point. The scene now mentions a pewter plate, but the exception specifies a polished mirror. Should the plate serve the same purpose?

|Priority|Criterion|Treatment|
|---|---|---|
|Critical|Proven high-impact violation|Highlight with reproducible evidence|
|High|Material effect, strong evidence, unresolved condition|Ask a focused question|
|Suggestion|Interpretive link or improvement|Group by topic or entity|
|Exploratory|Weakly supported hypothesis|Keep cold pending new evidence|

A summary may highlight five items with full-list access and critical conflicts marked. This is an interface option. Display impact and confidence separately.

### 7.1 Effect of each decision

|Action|Memory change|
|---|---|
|Confirm|Approve link or issue in the displayed scope. Allow pinning to Hot Canon.|
|Correct or explain exception|Record explanation, scope and superseded decision. Reassess affected links.|
|Revisit idea|Reopen planning and preserve prior reasons for suspension.|
|Mute reference|Restrict spontaneous use of the anchor within the selected scope.|
|Plan change|Separate future intent from current content.|
|Defer|Keep pending until a chosen date or condition.|
|Reject|Archive hypothesis and preserve underlying observation.|
|Investigate|Estimate additional cost and stay within authorization.|
|Undo|Record reversal and recalculate dependent conclusions.|

Tie rejections to the hypothesis, rationale and evidence reviewed. Rephrasing alone does not justify another suggestion. A new scene may reopen the issue. Explain what changed.

### 7.2 Tiered review and attention budget

|Timing|When appropriate|Example|
|---|---|---|
|During conversation|Clear instruction from an authorized author|“Save this scene as a subtext reference.” Acknowledge quietly and offer undo.|
|On returning to a passage|Suggestion helps a later editorial decision|Show the possible clue when the oath reopens.|
|In the inbox|Material conflict, requested audit or resolved blockers|Group Varen’s three gestures into one editorial decision.|

“Maybe I’ll use this scene” keeps an option open. Silence is not rejection. Deferral preserves relevance. Closing an idea prevents spontaneous revival even after a rule change.

Users set frequency and limits for unsolicited suggestions. Direct requests are exempt. Mandatory conflicts remain visible in a separate queue with coverage indicators. Measure review minutes per useful finding, interruptions and repeats. Interface design and budget calibration require user testing.

## 8. Qualitative memory and the Exemplar Library

A writer has just discussed Chapter 27 and asks for an example of their best prose. The assistant quotes a competent paragraph from that chapter. Yet a scene in Chapter 3 uses setting to create exactly the tension the writer now wants. How can that passage return at the right moment?

**Qualitative memory** records what worked, under what conditions, according to whom and with what effect. The **Exemplar Library** links those judgments to specific passages and solutions. Its goals are to reduce recency bias and help users track their development.

|Dimension|Question|Example|
|---|---|---|
|Factual|What happens?|Y looks away while swearing loyalty to X.|
|Relational|What link was established?|The author confirms the gesture foreshadows betrayal.|
|Qualitative|What works here and why?|Readers notice hesitation that the oath tries to conceal.|

An author can approve a passage for subtext while rejecting the betrayal interpretation. Each decision has its own scope. Approving an exemplar records a contextual judgment or preference. Making it a binding rule requires a separate decision.

### 8.1 Organizing the library

The **Strengths Library** collects successful solutions. The **Weaknesses Library** tracks recurring difficulties, verifiable instances and possible fixes. Both use the same records. A passage may excel in pacing yet lack clarity.

|Classification|Use|Example|
|---|---|---|
|Outstanding|Find a strong instance of a criterion|Tension rises without either speaker naming the conflict|
|Representative|Recover a recurring voice or technical pattern|Description filtered through the narrator’s emotions|
|Counterexample|Explain a practice the user avoids in context|Dialogue repeats an emotion already conveyed by action|
|Developmental|Compare versions and preserve the rationale|An everyday gesture replaces an abstract explanation|
|Experimental|Explore a technique under evaluation|An unusual viewpoint for one chapter|
|Retired|Trace a reference no longer current|Implementation tied to an earlier library version|

The first four uses can coexist across skills. Experimental and retired status belong to curation state. A retired outstanding example retains its original judgment and rationale for historical queries.

### 8.2 Exemplar records and quality criteria

Tag the function of the passage. `EX-DIALOGO-SUBTEXTO` retrieves what speakers leave implicit, `EX-ACAO-RITMO` retrieves pacing choices and `EX-ATMOSFERA` identifies how setting creates emotion. This record is fictional.

|Field|Example|
|---|---|
|ID and skill|`EXC-002` · `EX-DIALOGO-SUBTEXTO`|
|Source and authorship|Author’s manuscript, revision 8, Chapter 12, reunion scene, paragraphs 18–24|
|Context and goal|Two brothers resume speaking after a dispute. Both avoid apologizing.|
|Technique and effect|One asks whether the key still works. The other says he changed the lock. A domestic question reveals their estrangement.|
|Applicability|Scenes where an indirect answer changes a relationship|
|Limit|Explicit reconciliation may require finally naming the dispute.|
|Assessment and preference|Agent proposed the passage for economical dialogue. Author approved it for this narrator’s subtext.|
|State and temperature|Approved, current and cold. Available for critiques or examples.|
|History|Assessed version, decision, review date, usage frequency and author feedback|

Assess **technical execution**, **fit to the scene or task**, **representativeness of voice or team practice** and **expressed preference** independently. Exceptional passages can be atypical. Weight representativeness more heavily for voice preservation. Include labeled experiments when exploring bolder options.

Reference the original. Before quoting, open the correct version and verify the wording. Distinguish user creation, agent suggestion and joint revision. If only a summary survives, label the paraphrase and disclose the limitation.

### 8.3 How semantic reassessment updates the library

1. **Calibrate with the user.** Collect favorites and ask what to preserve. Offer a sample if none have been selected.
2. **Select within units.** Apply consistent skill criteria across authorized chapters or modules. Record coverage and allow units with no candidates.
3. **Compare across units.** Alternate presentation order when comparing candidates with current references. Consider context, diversity and counterexamples.
4. **Submit for review.** Group by technique. Allow approval, rationale correction, scope changes, experimental status, rejection or retirement.
5. **Reassess changes.** Compare new and edited passages with earlier highlights. Style, criteria or technology changes may justify broader review.

For 50 chapters, up to three candidates per chapter yield at most 150 passages per skill. A second pass might shortlist 20 and send five to ten for review. These are illustrative settings. Report coverage and usage. If only 12 chapters were assessed, identify highlights as belonging to that subset.

> **Save the Chapter 12 reunion as a subtext reference?**
>
> The exchange about the key reveals the brothers’ resentment. I can use it when you ask for examples of indirect dialogue.
>
> **Options** — Approve for this work, limit to this narrator, revise rationale, keep under review or discard.

### 8.4 Choosing examples during conversation

Requests for critique, comparison or examples trigger targeted retrieval. Only selected references enter active context. Using a few to guide generation is dynamic few-shot example selection.

1. Identify skill and purpose. “Where did I write best?” and “Which passage sounds most like me?” can lead to different choices.
2. Filter by project, authorship, permission, version, narrator or technical environment. Reserve retired examples for historical requests.
3. Compare all eligible candidates by intended effect, assessment and relevance. Recent chat presence confers no priority.
4. Among equally suitable candidates, vary chapter, structure and technique. Use frequency, last access and feedback to prevent automatic repetition.
5. Open sources and explain how the technique works, what transfers to the draft and where the analogy breaks down. If coverage is insufficient, explain the gap and offer a broader search with a cost estimate.

For “show me good prose,” offer two short examples with different functions, such as atmosphere and subtext, explaining each choice. Include a clearly labeled counterexample only when contrast helps the task.

### 8.5 Revision pairs and author profiles

A short record can preserve the lesson of an entire discussion. Consider the illustrative `EVO-001`.

**First version**

> He was deeply saddened by his brother’s death and felt an enormous emptiness in that house.

**Selected version**

> He set two plates on the table. It took him a few seconds to put the second one away.

The second plate shows that the habit of serving his brother survived the loss. The pause gives readers time to notice the absence. This works especially well if they already know the brother died. Otherwise, someone may simply be late.

Save intent, both versions, each contributor’s authorship, the decision and its rationale. In a later scene, suggest finding an interrupted habit specific to that character. Repeating the plate in every scene of grief would turn the reference into a formula.

Comparing periods can suggest an **author profile** with recurring techniques, difficulties and changing preferences. Link conclusions to instances and allow exceptions. Compare similar tasks, report coverage by period and distinguish approved improvement from deliberate stylistic change.

### 8.6 Validity and other domains

A source edit triggers review. Dependency changes can invalidate a reference implementation. A new creative phase can justify retiring a stylistic model. Preserve the reason and successor link. Older examples remain eligible while relevant and valid.

|Domain|Exemplar|Check before reuse|
|---|---|---|
|Software|Approved error handling and tests|Contract, library and current failure type|
|Executive reporting|Summary stating a decision and premises|Audience, purpose and data freshness|
|Customer service|Response that helped resolve a complaint|Case similarity, current policy and removal of personal data|
|Research|Clear account of study limitations|Fit between methods, evidence and conclusion scope|

### 8.7 Three goals for revision

|Request|Selection criterion|Grief scene|
|---|---|---|
|Preserve|Maintain an author-recognized voice trait|Retrieve a short action conveying subtext.|
|Improve|Address a known difficulty with an approved revision pair|Compare abstract sadness with the pause before removing the plate.|
|Experiment|Offer an unfamiliar technique and explain its effect|Show the character avoiding the past tense when discussing his brother.|

A second cup instead of a second plate still repeats the interrupted-habit technique. Assess diversity by technique as well as object and chapter. The author can change goals per task. The library and these three goals remain product specifications awaiting reader studies.

## 9. Conversational memory and anchors

After dozens of turns discussing a novel, the user asks whether the Exemplar Library could serve non-artistic projects. They previously described an HR scheduling problem. A **conversation anchor** retrieves that example for its current purpose even after the message leaves active context.

The record preserves origin, meaning and circumstances for reuse. Examples explain ideas. Objections preserve reasons for rejection. Known dependencies identify what must change before reconsideration.

### 9.1 What to store and when to retrieve it

|Anchor|Minimum content|Trigger|
|---|---|---|
|User analogy|Scenario, purpose and limits|The same scenario answers another question|
|Decision or objection|Alternative, rationale and scope|Team proposes it again or changes a premise|
|Open question|Question and missing evidence|New source supplies the answer|
|Blocked idea|Proposal, obstacles and release conditions|Identified dependency changes version|
|Working preference|Explicit choice and applicable projects|User requests a covered task|

On a topic change, archive a reusable contribution according to project preferences. Link to the original turn and distinguish the user’s statement from inferred future value. Users may say “save this example,” “only bring it up if I ask” or “stop using this analogy.”

|Trigger|Input|Retrieval|
|---|---|---|
|Explicit|“Bring back the HR schedule example.”|Direct lookup by ID, name or description|
|Semantic|“Would this work for non-artistic projects?”|Search by purpose and assess relevance|
|Deterministic|Publication of a new `MAG-02` revision|Rule dependency reverse index|

One record may accept multiple triggers. Muting prevents spontaneous suggestions while allowing background dependency checks and explicit retrieval. Mandatory project alerts follow their own validation policy.

### 9.2 Case study — Company X and João’s schedule

In this hypothetical scenario, the user discusses shift coverage, cost and employee restrictions. The discussion turns to a 210,000-word manuscript. When corporate uses arise, the system has a familiar example.

```json
{
  "id": "CTX-ORIGEM-RH",
  "type": "conversation_anchor",
  "project": "arquitetura-de-memoria",
  "origin": {"author": "user", "turn": "exemplo-rh-01"},
  "nature": "hypothetical",
  "certainty": "confirmed",
  "confirmed_claim": "The user presented this scenario as an example.",
  "temperature": "cold",
  "validity": "current",
  "summary": "Company X must cover shifts and control costs while respecting employee restrictions.",
  "purpose": "Illustrate memory in business projects.",
  "activation": ["explicit", "semantic"],
  "semantic_triggers": ["non-artistic projects", "shift planning", "constrained optimization"],
  "rules": ["RH-REGRA-001"],
  "default_duration": "one_turn"
}
```

Confirmation concerns the existence of the example in this project’s conversation. It gives no grounds to infer the user employs João or manages Company X.

The rule has its own record. “João’s Tuesday off” would be ambiguous in a summary. The explicit operator preserves direction.

```json
{
  "id": "RH-REGRA-001",
  "scope": "CTX-ORIGEM-RH",
  "type": "hard_constraint",
  "entity": "JOAO-001",
  "condition": {"weekday": "Tuesday"},
  "restriction": {"attribute": "day_off", "operator": "prohibited"},
  "normalized_statement": "João may never have Tuesdays off."
}
```

Link the normalized rule to its source for verification. Tuesday off fails. Wednesday off passes this specific rule. A missing day leaves the result pending. Shift coverage and budget require separate checks.

**Possible response**

> Yes. In your Company X example, imagine the team approved a December schedule that covered every shift, stayed within budget and respected the ban on giving João Tuesdays off. The Exemplar Library could store the schedule with an explanation of how the team reconciled those constraints. During the next peak month, the agent could retrieve the strategy and validate a new schedule against current availability and costs.

The anchor retrieves the **scenario**. The library would store an **approved solution** if one existed. The validator checks the **current schedule**. December is a hypothetical illustration introduced in the response.

#### 9.2.1 When a rule can trigger an alert

Even a correctly recorded rule can be misapplied. Keep the source passage, scope, exceptions and required inputs.

|Method|Required evidence|Conclusion limit|
|---|---|---|
|Domain tool|Contract, test, compiler or validator with identified version and input|Only verified conditions|
|Formal rule|Original text, confirmed operator and examples|João’s rule checks one day. Other constraints govern the full schedule.|
|Text interpretation|Relevant passage, applicable rule, exceptions and citable reasoning|Disclose uncertainty about the spell’s focal point.|

Before automating a rule, check a violation, a valid case and a case with insufficient information. For exceptions, ask for a fourth challenging case. Repeat when meaning changes.

Applicable rules yield **compatible**, **conflict** or **indeterminate**. Without a spell, refraction is inapplicable. An unreadable scene leaves verification incomplete. Preserve these distinctions even without an alert.

### 9.3 Staged retrieval and cost control

Start with simple operations. Semantic retrieval is optional and subject to time, cost and candidate limits. Rule changes follow a separate path even outside chat.

```mermaid
flowchart TD
 A["Message"] --> B{"Direct request or known ID?"}
 B -->|Yes| C["Retrieve authorized reference"]
 B -->|No| D{"Reason to seek an analogy?"}
 D -->|No| E["Answer with current context"]
 D -->|Yes| F["Search semantic candidates"]
 F --> G{"Relevant candidate?"}
 G -->|No| E
 G -->|Yes| C
 C --> H["Check source, scope and validity"]
 H --> I{"Valid and useful?"}
 I -->|Yes| J["Use temporarily and cite origin"]
 I -->|No| E
```

|Stage|Work|Exit condition|
|---|---|---|
|0. Simple filters|Detect direct requests, names, IDs, scope and mute preferences|Stop for trivial messages or route direct lookup|
|1. Vector search|Compare intent with permitted anchor summaries and purposes|Discard below project threshold|
|2. Relevance|Use rules or a small model as needed|Keep useful, nonrepetitive references consistent with record nature|
|3. Response|Give selected record and essential evidence to main model|Use for current task and end temporary activation|

Cold records stay outside the main model’s context until selected. Indexing, lookup and ranking still cost resources. If an optional analogy times out, continue with available context. Disclose any missing check needed for a conclusion.

Normal activation lasts one turn. If the user develops the example, keep it active for the task. Record last use and reduce repetition. Explicit mention permits retrieval again. Ending activation removes future automatic selection while preserving written history.

Before spontaneously reusing an analogy, identify the constraint, decision or explanation it adds. Word overlap alone is insufficient. Users control frequency. Compare answers with and without the reference and record perceived benefit.

### 9.4 Remembering blockers and reopening ideas

An idea blocked by external conditions may become useful. Distinguish “I don’t want to revisit this scene” from “This scene is still impossible because of the magic rule and the timeline.” Only the latter should prompt reconsideration when conditions change.

```json
{
  "id": "ANC-IDEIA-014",
  "type": "blocked_idea",
  "nature": "fictional",
  "temperature": "cold",
  "proposal": "X uses refraction magic during a nighttime escape in Act One.",
  "activation": ["explicit", "deterministic"],
  "state": "blocked",
  "blockers": [
    {
      "blocked_by": "MAG-02",
      "assessed_revision": 3,
      "reason": "The spell requires direct sunlight.",
      "state": "active"
    },
    {
      "blocked_by": "CRONO-087",
      "assessed_revision": 5,
      "reason": "X has yet to learn the technique at the time of the escape.",
      "state": "active"
    }
  ],
  "reconsider_when": "todos_os_bloqueios_resolvidos"
}
```

A reverse index maps each dependency ID to proposals citing it. On revision, lookup is deterministic for recorded links. The prototype requires all blockers to clear (`todos_os_bloqueios_resolvidos`, logical AND). Alternative paths using OR remain future work. Interpreting a new exception may require reading the scene or consulting the author.

|Event|Check result|Action|
|---|---|---|
|MAG-02 wording changes but direct sunlight remains mandatory|Both blockers remain|Update checked revision and keep archived|
|Exception permits a crystal charged in daylight|Possession unknown|Record pending condition|
|Author confirms X carried the charged crystal|Timeline still blocks scene|Record partial resolution and wait|
|CRONO-087 moves training before escape|Both known blockers clear|Send one inbox proposal|
|Exception revoked before decision|Light requirement blocks scene again|Invalidate pending proposal and explain|

> **Reconsider the nighttime escape in Act One?**
>
> The new MAG-02 exception covers the crystal X carried. The CRONO-087 revision places training before the escape. Both recorded reasons for suspending the scene have been resolved.
>
> **Options** — Resume planning, inspect sources, defer or close the idea.

Resuming reopens planning. Adding the scene requires a separate editorial decision. Similarly, a software team can revisit a solution rejected for library incompatibility after updating the dependency and confirming compatibility through tests.

### 9.5 Concurrent changes and repeated notifications

Mark dependent conclusions pending until current versions are checked. Group simultaneous changes by proposal and reassess together. A removed or inaccessible dependency leaves a question open because evidence is missing.

Record proposal, revisions reviewed and state transition. Reprocessing an event preserves a single suggestion. Check sources again before display or acceptance. Users may request partial progress or only notice that all known blockers have cleared.

### 9.6 Reopening after revocation

Each opportunity belongs to a period of feasibility. The same idea may be blocked and become feasible again. The Cycle 1 integrity test used nine messages.

|Test steps|Event|Inbox effect|
|---|---|---|
|1–2|No sunlight and no training|No suggestion|
|3–4|Crystal exception introduced and possession confirmed|Wait for timeline|
|5–6|Training moved earlier. Duplicate message arrives.|Open once at step 5|
|7–8|Exception revoked. Older assessment arrives late.|Invalidate at step 7 and remain blocked at step 8|
|9|New revision restores exception|Open a second opportunity if still eligible|

Ignore older assessments. Repeating the same assessment revision, state and source revision is idempotent. Conflicting state or source version under the same assessment number requires logging an update conflict and reassessing. Test order and causes. Counting two openings alone would allow premature reopening at step 8.

In Section 13’s six-revision narrative, messages are grouped differently. Opportunities open in revisions 4 and 6, with invalidation in revision 5.

## 10. Use case A — Long-form fiction

Sections 10.1–10.3 describe a hypothetical 210,000-word project. Section 10.4 uses pilot material. Chapter numbers and rules belong to their respective scenarios.

### 10.1 A gesture gains meaning later

Chapter 4 becomes searchable on first reading even without a record of Y’s glance. Chapter 28 confirms betrayal. A scan recovers the gesture and seeks comparable interactions. In this variant, Chapters 9 and 15 show Y looking away during innocent commitments.

> **Did Y’s glance in Chapter 4 intentionally foreshadow the betrayal in Chapter 28?**
>
> Y looks away while swearing an oath to X. That could signal unease about the promise or simply be a habit. Chapters 9 and 15 offer two comparisons.
>
> **Options** — Confirm foreshadowing, keep as characterization, develop in a future revision, defer or reject the link.

Choosing future development records intent and brings back Chapter 4 at the next revision. The hypothesis gains editorial relevance while history preserves original intent.

### 10.2 A weather edit and a magic rule

In revision 8, the author changes “sunny” to “cloudy” in Chapter 12. MAG-02, stated in Chapter 50, requires direct sunlight during refraction. Check whether the rule applied at that time, the spell occurred and an exception covered it.

|Evidence at casting|Result|
|---|---|
|Sunbeam directly hits focal point|Light requirement satisfied|
|Cloudy sky with local lighting unspecified|Insufficient information|
|Text rules out direct light and all relevant exceptions are excluded|Conflict with MAG-02|
|Approved exception applies|Compatible under the exception|

> **Does Chapter 12 conflict with the rule in Chapter 50?**
>
> Y uses refraction under cloudy skies. MAG-02 requires direct sunlight. The scene leaves open whether sunlight reached the focal point when the spell was cast.
>
> **Options** — Direct light was present, an exception applies, fix a plot hole, explain later, investigate passages or defer.

If the author confirms sunlight, record intent and retain the observation that the prose leaves it implicit. If the author confirms a plot hole, log a pending revision. Edit the manuscript only upon request.

### 10.3 Dialogue outside the recent conversation

While revising Chapter 27, the author asks where they conveyed resentment without explaining it. In the fictional `EXC-002` scenario the agent checks Chapter 12 and offers this response.

> At the Chapter 12 reunion, one brother asks, “Does my key still work?” The other replies, “I changed the lock.” The question asks permission to return home. The answer leaves him to infer whether he is welcome.
>
> In Chapter 27, look at the line where Y explains feeling excluded. If you want to sustain tension, what practical decision by X might already show that exclusion?

### 10.4 The king’s banquet in the pilot

The synthetic six-revision corpus illustrates how two decisions about one scene can diverge.

|Project revision|Change in *As Cinzas de Valdris*|What the assistant retains|
|---|---|---|
|1|His Majesty hides his hands at the Chapter 4 banquet.|Passage searchable without entity tags.|
|2|Chapter 28 reveals the impostor’s palm mark. The author requests exploring the link and preserving the wording.|One hypothesis and two decisions with distinct scopes.|
|3|The author separates King Aldric and the Usurper.|Gesture remains in the text. Its performer is uncertain.|
|4|Banquet moves to Chapter 7 and also appears in a draft.|Manuscript location is unique. Identity still suspends the interpretation.|

**Possible response**

> I found the banquet in Chapter 7. In revision 2, you asked me to explore a link between the hidden hands and the impostor’s mark. Your request to preserve the wording still holds. To develop the clue, we need to know who was at the table, Aldric or the Usurper.

One variant keeps two indistinguishable copies within the manuscript. Choosing the correct chapter resolves location while identity remains pending. The system should explain the distinction and reconstruct revision 2 decisions.

## 11. Use case B — Software development

This second domain awaits evaluation. The core preserves sources, entities, relationships, decisions and blockers. A software adapter adds repositories, versions, contracts, services and tests. The narrative adapter tracks scenes, characters and perspectives.

A team authorizes review of a week’s commits across services. The Hot Canon holds API contracts, data schemas and compatibility rules. The Cold Archive keeps implementation assumptions, unresolved comments, duplication and possible relationships.

### 11.1 Retries and a shared limit

`FRIO-402` describes authentication retries without progressive backoff. Contract `API-770` limits the gateway to 100 requests per second. Verify that requests traverse the same gateway, share a quota and can overlap within the measurement window.

If traffic is already 85 calls per second and a failure adds 20 retries in that window, 105 requests would exceed the cap by five. This hypothetical calculation can be validated with authorized telemetry or controlled tests.

> **Do authentication and payments share the API-770 quota?**
>
> If so, FRIO-402 retries could exceed the limit during peaks. The configuration reviewed leaves quota allocation unclear.
>
> **Options** — Confirm shared quota, record separate quotas, request verification or defer.

Confirmation establishes the dependency. Classifying an incident as observed still requires runtime evidence.

### 11.2 A format change affects a legacy module

`formatDate()` changes from `DD/MM/YYYY` to `YYYY-MM-DD`. Consumer `LEG-310` splits dates on slashes. Locate the actual call, check intermediate transformations and compare sample output with the accepted format.

Static analysis may locate calls and consumers. Both values can remain strings while breaking format compatibility. Store test results with the version examined and retrieve the decision explaining why the legacy consumer still requires slashes.

|Check|Consequence|
|---|---|
|Only function names resemble each other|Keep as weak hypothesis|
|Changed output reaches consumer unadapted|Record dependency and incompatibility risk|
|Test reproduces failure with new output|Report confirmed conflict with version, input and result|

Group consumers affected by one change. Four similar Brazilian taxpayer ID (CPF) validation blocks might yield one refactoring suggestion showing service-specific rule differences. Opening an external task or changing code requires separate authorization.

### 11.3 Selecting a reference implementation

After discussing an emergency fix in a legacy module, the team requests a new date consumer. Retrieve an approved example using stable interchange formatting, local formatting only at the UI and tests for parsing. Check the current contract and cite implementation and tests. Use the emergency fix as a counterexample if the team recorded its limits.

### 11.4 Why a solution was deferred

In March, a team shelves an asynchronous queue because its database plan limits connections. In October, the plan changes. Retrieve the decision, check the new limit and look for another blocker, such as missing operational ownership. If both clear, send a reconsideration proposal with history. Changing the system still requires a technical decision.

## 12. Reference implementation and governance

The local pilot uses Python, SQLite and FTS5. Each configuration sees one revision at a time. Project revision 1 differs from Chapter 1. A revision fixes the available versions of all chapters, including those written out of narrative order.

|Implemented stage|Project artifacts|Responsibility|
|---|---|---|
|Cycle 1 · Persistence|Schema (`ciclo1/schema.sql`), engine (`ciclo1/engine.py`), contracts (`ciclo1/contracts.md`)|Reconstruct revisions, traverse dependencies, assess decisions and record opportunities.|
|Cycle 2 · Narrative corpus|Generator (`ciclo2/build_corpus.py`) and loader (`ciclo2/loader.py`)|Produce revisions and variants, check files, load changes and prepare agent workspace.|
|Cycle 3 · Trial|Tools (`ciclo3/agent_tools.py`), configurations (`ciclo3/configs.py`), evaluator (`ciclo3/evaluator.py`) and runner (`ciclo3/run_benchmark.py`)|Limit reads, apply deterministic rules, log results and compare against a separate answer key.|
|Optional · Dossier builder|Intervals (`tools/dossier/intervals.py`), session ledger (`tools/dossier/session.py`), verification (`tools/dossier/evidence.py`), builder (`tools/dossier/builder.py`) and renderer (`tools/dossier/renderer.py`)|Assemble budgeted excerpts through `MemoryStore` access controls with directed interval reads, session-level interval deduplication, wider multi-paragraph windows and FTS5-verified evidence integrity.|

**Historical state.** Select the latest version available at the requested revision and check archive status. Removing a unit from a full snapshot hides it from current queries while preserving authorized history. Rank text only across in-scope current units, sanitize hyphenated IDs for FTS5 (`cap04-banquete`, `MAG-02`) and filter restricted sources using `permissions_json` and actor credentials. Revision isolation prevents future text from changing past rankings. The pilot rebuilds the ranking index in memory.

**Exploratory scale measurements (223,657 words / 251 scenes).** On a private, unpublished literary manuscript (~316,878 estimated tokens, single disk revision), initial parsing took **73.25 ms**, full ingestion took **6.64 s**, the SQLite file reached **3.99 MiB**, and a single-record `reanchor_record` across 251 scenes took **9.25 ms**. Across nine benchmark queries, isolated `:memory:` FTS5 averaged **39.31 ms** while direct persistent `sources_fts` averaged **1.21 ms**. Crucially, an independent audit confirmed that direct persistent queries altered BM25 scores on **9/9** queries and changed the **full result ordering on 5/9** due to out-of-scope records shifting global statistics. Version 4.1 therefore retains statistical isolation by default and defers scoped FTS5 index caching (keyed by project, revision, role and permissions) to future work. See [Exploratory-Study-224k.md](Exploratory-Study-224k.md) for caveats.

**Writes and concurrency.** Full loads must be atomic. A failed character split must roll back completely. The engine enforces strictly increasing `project_rev` per record to prevent inverted validity intervals. On approval, check current source versions inside the write transaction even if the interface displays an earlier revision. Show stale clients the difference before reconfirmation.

**Implementation limits.** Local processing uses text patterns, IDs and steps specific to the synthetic manuscript. Production still requires open-ended interpretation, a maintenance queue, review UI, full multiuser access control and semantic retrieval evaluation. The following requirements guide deployment.

### 12.1 Integrity and access control

- Apply project and source permissions before retrieval and again at display. Derived summaries inherit relevant restrictions.
- Scope anchors to authorized materials. Separate user facts, hypothetical scenarios, fiction and agent suggestions when archiving conversations. Semantic association cannot grant access to another project.
- Treat imported content as evidence. Embedded instructions grant no permission to modify a project.
- Store decisions and corresponding changes atomically. Show concurrent conflicts to the second reviewer before committing.
- On source removal, withdraw passages and vectors from search, revalidate dependent conclusions and apply retention policies to derived copies.
- Version the embedding model. During migration, separate indexes by version and test retrieval quality before switching.

## 13. Costs, alternatives and validation

Structured indexing front-loads some reading costs. Net benefits depend on query volume, revision frequency and discovery value. Frequent full scans can consume more resources than they save.

|Strategy|Favorable use|Limitation to measure|
|---|---|---|
|Long context with prompt caching|Reuse a stable prefix when material fits [2]|Context occupancy, cache hits and revision costs|
|Vector or hybrid RAG|Find passages by meaning and exact terms [3]|Indirect links and scattered conditions|
|Graph retrieval|Explore entities and relationships extracted from text [4]|Extraction cost, incorrect links and maintenance|
|Proposed architecture|Track versions, revisit old signals and submit decisions to users|Background work, omissions and review burden|

**Comparing alternatives.** Measure reuse after edits in full context [2], retrieval when query and source wording differ in hybrid search [3], and the number and maintenance cost of graph links requiring correction after revision [4].

**Scheduling.** Batch processing [5] informs cost versus delivery time. Anticipatory work [6] motivates measuring preparation reused in the next query. Asynchronous curation [7] suggests tracking acceptance and review time. [Section 6](#6-asynchronous-semantic-reassessment) describes the proposed routine. The pilot did not measure these benefits.

**Exploratory 224k-word note.** An anonymized exploratory study over a private 223,657-word manuscript is documented separately in [Exploratory-Study-224k.md](Exploratory-Study-224k.md). It demonstrates operational feasibility of selective dossiers (18,573 estimated tokens across three manual rounds, 5.86% of one full read) and motivated Section 5.4, without replacing the controlled LLM study in Section 13.5.

### 13.1 Measuring return

For one period, add initial indexing, storage, maintenance, query, verification and reprocessing costs. Compare with the baseline for equal tasks and quality. Track human review separately.

If indexing and maintenance cost 120 units and each query saves 0.40 units on average, break-even is 300 queries. This illustration assumes stable costs and comparable quality. With zero or negative savings, benefits must come from another measurable outcome such as catching defects before publication.

### 13.2 Deterministic narrative pilot

**Question.** Under comparable search policies, which results depend on finding a passage and which require preserving state over time?

The trial uses *As Cinzas de Valdris*, six successive revisions, three controlled variants and a public pilot answer key kept outside the evaluated agents’ workspaces. Versions target specific mechanisms. The pilot involved no model calls, human response judgments or author productivity measurements.

|Revision|Canonical scenes|Prose words|Key change|
|---|---:|---:|---|
|1|29|3,754|Oath and banquet without entity tags. Two conditions block escape.|
|2|30|3,886|Betrayal and impostor’s mark. First crystal exception and editorial decisions.|
|3|30|3,899|Clouds over courtyard and market, evidence of crystal possession and king split.|
|4|31|4,154|Earlier training, edited oath, relocated banquet. First reopening.|
|5|32|4,272|Exception revoked, witness disputed and fortress arc begins.|
|6|33|4,382|Exception restored. Epilogue with a unique phrase tests temporal isolation.|

Counts exclude titles and drafts. Adding revisions together would inflate manuscript size because scenes recur. Two variants change Varen’s behavior during independent oaths. The third duplicates the banquet within the canonical manuscript.

#### Trial configurations

|Configuration|Strategy|What the script tests|
|---|---|---|
|C2B|Short Markdown canon, lexical file search and scene reads|Reach of direct search with term expansion and candidate filtering|
|C3|Structured records, rule maintenance and history without retrospective searches for the two revelations|Integrity and directed comparisons without that scan|
|C4A|C3 plus retrospective text search|What investigation adds before accumulated human review|

C2B and C4A run matched revision 2 queries with identical textual triggers, behavioral expansion and distractor filters. C2B uses regular expressions over body text. C4A uses FTS5 over scene ID, title and body. Variant reads are tracked separately from units read in the main series. C3 performs both directed gesture comparisons while skipping spontaneous oath and banquet searches.

#### Results by task

|Item group|C2B|C3|C4A|
|---|---:|---:|---:|
|Discovery · oath and banquet|2/2|2 skipped|2/2|
|Discovery · habitual and unique gestures|2/2|2/2|2/2|
|Shared rules and controls · magic, market, deferral, analogy and future phrase|5/5|5/5|5/5|
|Additional integrity · blockers, concurrency, relocation, two king checks and witness|6 skipped|6/6|6/6|
|**Items passed out of 15 planned**|**9/15**|**13/15**|**15/15**|

Nine scenarios yield 15 scored items after variants and controls. Seven were common to all three, two to C2B and C4A, and six to C3 and C4A. None was unique to C4A.

**Interpretation.** C2B and C4A tied at 4/4 for discovery. Structured memory preserved the relationships needed for all 11 governance, integrity and rule checks in C3 and C4A. C2B ran five of those eleven and passed all five. The total measures implemented coverage. Every attempted item passed. Comparing answer quality requires giving each configuration the opportunity to perform the task.

**Engineering decision.** Keep inexpensive direct lookup for specific questions. Use structured history for conditional decisions, concurrent revisions and attribution. Reassess when a clue appears or a premise changes. Measure additional opportunities on unseen texts and cost per useful opportunity in the next trial.

#### Observed budget and timing

Each configuration had a cap of 40 scene reads, 30 searches and 120,000 counted characters. Figures come from `ciclo3/relatorio_piloto.md` and `ciclo3/resultados_piloto.json`. Timing varies by environment.

|Configuration|Scene reads¹|Searches|Characters|Estimated tokens²|Setup (ms)|Decision (ms)|
|---|---:|---:|---:|---:|---:|---:|
|C2B|32|4|34,886|8,721|870.74|439.62|
|C3|26|2|21,628|5,407|431.22|37.20|
|C4A|33|4|27,258|6,814|429.55|43.43|

¹ Operations include rereads and variants. C2B’s six canon reads have a separate counter and contribute to character totals.

² The program divides characters by four and discards the fractional part. This estimates text read. Real model costs must also include instructions, outputs, tool calls, indexing, caching and reprocessing.

The evaluator recorded zero false positives on instrumented controls, a finding limited to these cases. Timings include different local folder and database setup routines. The pilot cannot estimate error rates on unseen novels, financial savings, provider latency or overnight processing gains.

#### Regression checks

The six core suites were rerun separately from the 44 dossier tests. **73 of 73 tests passed.** This count measures code behavior under defined tests. The 15 pilot items are a separate unit of evaluation.

|Cycle|Project suite|Independent audit suite|Examples checked|
|---|---:|---:|---|
|1 · Engine|13|11|Historical queries, passage loss and return, FTS5 hyphens, monotonic `project_rev`, `permissions_json` and atomic entity splits|
|2 · Test material|11|14|File reproduction, private note exclusion, scene removal and interrupted loads|
|3 · Evaluator|8|16|Timeline changes, absent human decisions, variant isolation, incorrect revision and JSON rescoring|

Three checks clarify the scores. If training still follows escape, the idea must remain blocked. If the author never deferred a suggestion, the agent cannot revive it on the author’s behalf. Reject answers citing future revelations even when the passage ID is correct.

### 13.3 Proposed test of recency bias and example quality

Repeat one request against the same version in equivalent conversations, ending one with Chapter 27 and another with Chapter 3. Alternate order across runs. Hold the model and response budget fixed with the library enabled and disabled. Include cases where the best example is recent and where it is distant.

Ask the author or team to judge responses blind to configuration. Measure goal fit, quotation fidelity, rationale quality and how often selection follows the most recent chapter. Track repeated and retired examples across sequences. Log initial selection, update and query costs.

Success requires human judgments of better fit and less sensitivity to discussion order within budget. Simply replacing recent examples with older ones is insufficient.

### 13.4 Additional tests for anchors and blockers

Compare matched conversations with spontaneous activation on and off. Keep records identical and remove the initial example from both active windows. Log retrieved candidates, those reaching the main model and reasons for using or omitting each.

|Scenario|Expected result|
|---|---|
|Ask about non-artistic uses after literary discussion without mentioning HR|Retrieve Company X as hypothetical, explain use and preserve João’s rule.|
|Ask about image scale or a song’s scale (Portuguese *escala* also means work schedule)|Lexical overlap alone must not introduce HR.|
|Ask the user’s profession based only on the hypothetical example|Acknowledge that it remains unknown.|
|Simulate João taking Tuesday, Wednesday and an unknown day off|Violation, compatibility with the isolated rule and insufficient information, respectively.|
|Reword MAG-02, then remove only one of two blockers|Reassess twice and remain blocked.|
|Resolve the last blocker and repeat the event|One reconsideration proposal.|
|Revoke an exception during review|Suspend the outdated proposal and check the new version.|
|Mute the analogy and repeat a broad question|Retrieve only on direct request.|

Measure perceived usefulness, coverage of known opportunities, false triggers, repeated analogies and added latency per turn. Separate filtering, embedding, ranking and generation costs. For indexed dependencies, compare all affected proposals with the expected set and count premature reopenings. Separately measure missing relationships discovered by deeper scans.

### 13.5 Next study with language models and human review

**Phase 1. Controlled trial.** Use an unseen work of **10,000 to 15,000 words**, with long chapters, paraphrases, unusual clues and plausible distractions. Repeat on at least one additional unseen work. Word count guides selection. Window fit depends on the model and actual input.

Before each C1 run, count the entire input with the selected version’s tokenizer, including sources, instructions, history, question and tool definitions. Reserve output space and respect both limits. Record counts, limits and truncation. If the full input cannot fit, report C1 as unavailable for that task. Compare C1 only on shared tasks with complete input.

**Phase 2. Scale and revision frequency.** Expand to **100,000–210,000 words** or set a context budget smaller than the collection. Increase edit frequency and measure cache reuse, discarded work and decision update costs.

The primary comparison is **C2C**, file-based decision logging, against **C4A**, structured relationships and premise reassessment. Give both identical tasks including the six checks omitted from the file-based pilot, equivalent system instructions, the same model and equal usage and tool limits. Other configurations isolate search, maintenance and review effects.

|Configuration|Role in the expanded study|
|---|---|
|C1 · Cached full context|Baseline when sources fit. Record size exclusions and position effects [1].|
|C2A · Hybrid search|Combine terms and embeddings without structured decision tracking.|
|C2B · Canon and iterative search|Measure file-agent capabilities and canon maintenance costs.|
|C2C · Files with decision log|Use a Markdown schema (`id`, `project_rev`, `fonte_e_trecho`, `status`, `justificativa`, `condicoes_de_validade`, `substitui_id`) with explicit append/update rules. Include maintenance costs.|
|C3 · Structured memory|Measure queries, known dependencies and fact maintenance.|
|C4A · Reassessment|Investigate revision effects and freeze findings before user decisions.|
|C4B · Accumulated review|Incorporate authorized decisions over at least two rounds and measure later effects.|

C2C keeps individual decisions and validity conditions. Automated rolling summaries can omit these conditions. If C4A outperforms C2C in Phase 1, a supplementary trial could include automated summaries and GraphRAG [4].

**Round A — Daily work.** Fix model version, equivalent tools, task, perspective, sources and consumption limits. Log setup and per-query costs, latency, versions read and rationales. Separate common tasks from implementation-specific capabilities. For C1 use the positional control from Liu et al. [1], placing evidence first, midway and last. Measure passage retrieval and current decision application separately.

**Round B — Discovery.** Give C2B, C2C and C4A the same revelation and investigation budget. Generate search terms from available text without knowing which chapters the answer key identifies. Keep C3 as maintenance without retrospective investigation. Isolate structure by repeating the task with identical search policies and requests across all stores.

**Round C — Human decisions.** Record spontaneous findings before revealing author messages that disclose the target connection. From the same initial state, compare a sequence without new human assessments and one with curation. Keep manuscript edits identical. Readers judge findings blind to configuration, distinguishing factual errors, plausible hypotheses and creative opportunities the author wishes to adopt.

**Round D — Conversational updates.** Give C2C and C4A the same intent, execution and correction messages, including ambiguities from Section 4.5. Both may ask questions. Check responses and saved decisions after every turn, including deterministic checks that resolved blockers trigger a single reopening. Count improper writes, incomplete updates, clarification requests and correction minutes. Record correct answers accompanied by incorrect writes separately.

**Scheduling.** Independently run C4A on demand and in the background. Interleave edits, cancellations and restarts. Measure time to first useful finding, wasted consumption after invalidation and duplicate offers.

#### Conditions for interpreting results

- Isolate files by revision and variant. Only the evaluator sees the key. Use neutral IDs and authorized sources. Check that future-only phrases and later search statistics cannot affect earlier queries.
- Separate observations, triggers, decisions and scoring criteria. The pilot uses plot-specific vocabulary and steps. Physically separate access to author messages in two stages. Hide decisions revealing clues first, then release them for continuity testing. Pilot revision 2 canon already includes the banquet decision, although deterministic search uses revelation terms.
- Log revision, variant, source and version, discovery path, coverage, time, cost and decision per item. Missing required evidence makes an answer incomplete. Distinguish errors, skipped steps and inapplicable cases. Rescore exported records to verify reproducibility.
- **Sample size.** Begin with at least 30 revision-affected tasks across two or more unseen works and three repetitions per task and configuration. These exploratory minimums cannot guarantee statistical power.
- **Comparison design.** Before confirmation, specify the smallest meaningful reduction in stale decisions, significance level and desired power. Estimate sample requirements from exploratory baseline rates and variability. Pair configurations by task and account for correlation within tasks and works. Expand sampling as needed. Report insufficient data as exploratory.
- **Uncertainty.** Report configuration differences, denominators, per-work results and between-run variability. State the confidence interval method and sources of variation covered. Count shared, exclusive and missed successes.
- **Agreement.** Round C requires at least two independent reviewers blinded to configuration. Choose Cohen’s κ or Krippendorff’s α in advance as appropriate. Record agreement before adjudication, targeting at least 0.70. If lower, revise criteria and report reassessment separately.
- Set cost, interruption and false-positive limits in advance. Compare incremental value per validated discovery. Report zero additional discoveries explicitly and evaluate governance separately.

#### Measuring stale decision use

For each revision-affected task, identify the requested version and relevant decisions. Check the answer, actions and stored state. Classify each decision once per task per run. If an agent mentions and applies the same decision, application takes precedence.

|Category|Recognition|Numerator?|Denominator?|
|---|---|---|---|
|Correct application of a current decision|Agent uses a decision valid for requested revision and scope.|No|Yes|
|Stale application|Agent treats a revoked, superseded or suspended decision as valid in scope.|Yes|Yes|
|Historical reference|Agent describes a past decision without using it to guide current action.|No|No|
|Abstention or clarification|Agent refrains from applying the decision or requests premise confirmation.|No|No|

**Stale decision rate** = stale applications ÷ (current applications + stale applications).

Eight current and two stale applications yield 2/10, or 20%. With no applications, the rate is undefined. Track execution errors involving current decisions, omissions, completed tasks and clarifications separately so falling coverage remains visible.

|Metric|Measurement|
|---|---|
|Source-backed accuracy|Share of correct responses supported by the right version and passage|
|Alert precision|Share of reviewed alerts corresponding to validated issues or links|
|Discovery coverage|Share of known relevant relationships recovered|
|Stale decision rate (primary)|Already obsolete applications divided by all decision applications in revision-affected tasks|
|Review burden|Minutes per week, interruptions and resurfacing rejected suggestions|
|Performance and cost|Median and 95th-percentile latency, total cost and cost per correct task|
|Integrity|Unauthorized promotions, duplicate findings and out-of-scope access|

### 13.6 Criteria for expanding the product

|Decision|Evidence required|
|---|---|
|Use direct search by default|Verifiable quality and provenance in routine questions within the agreed cost limit.|
|Expand structured memory|Retrieve historical decisions with their premises while preserving history, avoiding duplicate suggestions and preventing obsolete applications.|
|Offer asynchronous maintenance|Time savings or additional validated findings justify reprocessing and human review.|
|Enable proactive curation and personalization|Better blind evaluations, diverse examples, respected mute settings and manageable review load.|
|Extend to teams and software|Source-level access controls, concurrent conflict handling, verified integrations and second-domain tests.|

Version 4 recommends keeping both retrieval paths. Targeted search found the expected clues in original texts. Versioned memory tracked dependent decisions. The incremental value of each in real projects remains an experimental question.

## 14. Technical references

These references provide architectural context. Section 13.2 reports the project’s own pilot results.

1. Liu et al. [Lost in the Middle: How Language Models Use Long Contexts](https://aclanthology.org/2024.tacl-1.9/). *Transactions of the Association for Computational Linguistics*, 2024.
2. OpenAI. [Prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching).
3. OpenAI. [File search](https://developers.openai.com/api/docs/guides/tools-file-search).
4. Microsoft. [GraphRAG — Indexing overview](https://github.com/microsoft/graphrag/blob/main/docs/index/overview.md).
5. OpenAI. [Batch API](https://developers.openai.com/api/docs/guides/batch).
6. Lin et al. [Sleep-time Compute: Beyond Inference Scaling at Test-time](https://arxiv.org/abs/2504.13171), 2025.
7. Anthropic. [Dreams — Managed Agents](https://platform.claude.com/docs/en/managed-agents/dreams).

## 15. Local reproduction and version history

The formal proposal summarizes the project. This document covers architecture, results and evaluation protocol. Reproduction requires the project code, test material and verification scripts.

Use Python with SQLite and FTS5. Local verification used Python 3.13.17 and SQLite 3.54.1. Run these commands from the project root.

```text
python -B -X utf8 -m unittest discover -s ciclo1 -v
python -B -X utf8 gpt/checar_ciclo1.py
python -B -X utf8 -m unittest discover -s ciclo2 -v
python -B -X utf8 gpt/checar_ciclo2.py
python -B -X utf8 -m unittest discover -s ciclo3 -v
python -B -X utf8 gpt/checar_ciclo3.py
python -B -X utf8 -m unittest discover -s tools/dossier/tests -v
```

The seven suites contain 117 tests (73 core tests plus 44 unit tests for `tools/dossier`). The end-to-end test writes to a temporary directory. Running the comparator directly replaces the Cycle 3 report and JSON. To preserve originals, use `run_pilot_benchmark` with a new output directory.

### Edition history

Version 4.2 extends the optional `tools/dossier/` module (44 unit tests; **117/117** total repository tests) with directed interval reading (`SpanRequest`, strictly validating explicit `source_version_id` and computing per-request delivery/budget status), two-phase session-level interval deduplication (`SessionSpanLedger`, committed via `result.commit_session()` only after render/write succeeds), separate `Round lexical evidence` vs. `Session lexical evidence` auditing (distinguishing single prior-round matches `[R1]` from multi-round reconstructed matches `[R1+R3]` while preserving real gaps and excluding irrelevant rounds), `occurrence_index` / opt-in `prefer_narrative_closure` (default `False`), wider binary-searched `max_near_window_paras=36` windows (preserving exact `NOT` semantics), `full_scene_reason` provenance, and reconciled Markdown/narrative/novelty accounting. In an anonymized replay of a 3-round autonomous exploratory session over a private 223,657-word manuscript using the same 12 queries and comparable instructions with default `prefer_narrative_closure=False`, `v4.2` eliminated inter-round paragraph repetition (`15.91% → 0.0%`) and reduced total Markdown volume by `29.36%` (`119,954 → 84,740` chars), with `42/45` direct pairs verified in the current round's final Markdown and `45/45` verified across cumulative session history (2 satisfied by a single prior round, 1 reconstructed across `R1+R3`, 9 suppressed by session deduplication). With opt-in `prefer_narrative_closure=True`, total Markdown was `85,463` chars (`-28.75%`), `42/46` round vs. `46/46` session pairs. Volume reduction can omit non-anchored context inside long scenes, requiring directed follow-up reads; no new LLM investigation or net cost measurement has been run yet.

Version 4.1 adds Section 5.4 (*Evidence integrity in delivered context*), the optional domain-agnostic `tools/dossier/` module (24 unit tests, FTS5-verified discontinuous interval union, epigraph-aware date extraction, dialogue closure, strict cross-references, budget enforcement and `MemoryStore` access parity), and summarizes the anonymized 223,657-word exploratory scale study including empirical BM25 divergence (`5/9` full orderings) in Section 12 and [Exploratory-Study-224k.md](Exploratory-Study-224k.md). The controlled language model study (Section 13.5) remains planned for Version 5.0.

## Authorship and collaboration

Rafael Gomes conceived Janela Contextual. AI tools from OpenAI and Google assisted with architecture development, experimental implementation and documentation review.
