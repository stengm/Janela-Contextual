# Janela Contextual

**Technical proposal for review • Version 4.2 • December 20, 2026**

> Versioned memory for AI agents working on long-term projects

**Author and project creator:** Rafael Gomes<br>
**Contact:** rafaelgedsaki@gmail.com

## Executive summary

An assistant can retrieve the right instruction and apply it at the wrong time. When a rule changes, which earlier decisions still hold? Janela Contextual combines search across original documents with a history that links each decision to the evidence and conditions that justified it.

**The Python and SQLite prototype passed all 117 software tests (73 core tests plus 44 tests for the optional `tools/dossier` module).** In a pilot covering six revisions of a synthetic manuscript, file search and structured memory with retrospective search both passed all four discovery checks. The structured approach also ran six history and rule checks omitted from the file-based script. The pilot used programmed rules and no language models.

## What changes after a revision

In a manuscript, the king keeps his hands under the tablecloth throughout a banquet. Chapters later, the reader learns that an impostor has a mark on his palm. The author asks the assistant to preserve the sentence and explore the gesture as a possible clue.

In a later revision, the author splits the character into two and moves the banquet from Chapter 4 to Chapter 7. The assistant can still preserve the sentence. Before interpreting the gesture as an attempt to hide the mark, it needs to confirm who was at the table. The change affects only one of the two instructions.

## Four design goals

**Review decisions.** Identify which instructions depend on a changed premise and ask for clarification when the source leaves room for doubt.

**Recover clues.** Use new information to find earlier details in the original text, even if no one tagged them.

**Revisit ideas.** Suggest a deferred idea again once all recorded obstacles have been resolved.

**Limit context use.** Consult only relevant passages and measure whether the savings justify maintaining the history.

The Exemplar Library and conversation retrieval using semantic anchors will undergo separate evaluations.

# Architecture and experimental evidence

## How the prototype tracks changes

The prototype uses Python, SQLite and the FTS5 full-text index. Six tables store source versions, observations, passage references, relationships between records, decisions and audit runs. Search can retrieve a passage even if it has never been tagged.

When a premise changes, the system follows recorded links and reassesses affected decisions. In the banquet scene, the location of the passage and the identity of the character are separate questions. Confirming the first allows the assistant to update the chapter reference while leaving the second open.

## Pilot design

The study used six revisions of As Cinzas de Valdris, a synthetic manuscript of about 4,000 words per revision, and three controlled variants. Nine scenarios yielded 15 evaluation items. All configurations used programmed rules without calling a language model.

|Configuration|Discovery|History and rules|Skipped|
|---|---:|---:|---:|
|File search (C2B)|4 of 4|5 of 11|6|
|Memory without retrospective search (C3)|2 of 4|11 of 11|2|
|Memory with retrospective search (C4A)|4 of 4|11 of 11|0|

Each fraction shows items passed out of all planned items in that category. The last column counts items omitted from the script.

## Interpreting the results

With the same query expansion and filtering criteria, C2B and C4A found the same four results. Both structured configurations ran six additional history and rule checks. Every item attempted passed. The scores measure script coverage. How a file-based agent would perform on those same six tasks remains an open question.

In a separate verification, all 117 software tests passed (73 core tests across three development cycles plus 44 tests in the optional `tools/dossier` module). They cover version reconstruction, source isolation, result scoring, FTS5-verified evidence integrity, directed interval reads and two-phase session-level deduplication. The quality of natural language responses remains untested.

## Exploratory scale study (224k words)

An anonymized exploratory test ingested a private, unpublished 223,657-word manuscript (251 scenes) into the unmodified SQLite/FTS5 engine (**3.99 MiB** database, **6.64 s** ingestion, **39.31 ms** mean isolated FTS5 search, **9.25 ms** single-record reanchoring). An independent audit confirmed that skipping statistical isolation altered BM25 scores on **9/9** queries and full result ordering on **5/9**. Three manual dossier rounds used **18,573** estimated tokens (**5.86%** of one full read) and surfaced a core architectural requirement now formalized in Section 5.4: **retrieving the right document does not guarantee delivering the right evidence**. See `Exploratory-Study-224k.md` for full caveats and non-claims.

## Limits of the comparison

The scripts used search terms selected for this manuscript. A further study must establish whether a model can formulate useful queries for an unseen work without knowing the relevant clues in advance.

# Independent evaluation

## What decision history adds

The table shows how the proposal complements other approaches. The pilot covered only a subset of them.

|Approach|Typical use|Proposed contribution|
|---|---|---|
|Full context with caching|Reuse content that fits in the model’s window.|Select passages by revision and keep history outside the window.|
|Rolling summary|Condense facts and preferences for the next conversation.|Preserve the original text to recover details omitted from the summary.|
|Vector or lexical search|Locate passages related to a question.|Check whether the premises of a retrieved decision still hold.|
|Graph retrieval (GraphRAG)|Explore entities and relationships extracted from text.|Track premise versions and review affected decisions while preserving history.|

## Potential applications

**Writing and editing.** Maintain narrative continuity after changes to characters.

**Software engineering.** Revisit technical decisions when a service they depend on changes.

**Legal and compliance.** Link each opinion to the contract version on which it relied.

**Research.** Reconsider discarded hypotheses when new evidence emerges.

## Next study

The study will compare structured memory (C4A) with an agent keeping a Markdown decision log (C2C) that records version, source, rationale and validity conditions. Both will use the same model, equivalent budgets and identical sources and tasks, including the six checks omitted from the file-based pilot script.

**Phase 1.** Agents will devise queries without seeing the answer key for at least two unseen works, the first 10,000 to 15,000 words long. The model’s tokenizer will determine whether the full input fits with room for a response. The full-context baseline (C1) will enter comparisons only when no truncation occurs.

**Phase 2.** The team will test collections larger than the context window or restrict available context under frequent revisions. In both phases, the team will check responses and saved records. Independent reviewers will assess findings without knowing which configuration produced them.

The stale decision rate is the share of all decision applications that relied on obsolete decisions. Historical references and abstentions are excluded. The team will also measure coverage, cost and correction time. Exploratory data will inform the sample size needed to detect the smallest meaningful improvement.

## Review requested

We invite the research team to assess the fairness of the comparison, the metrics and the feasibility of the study. If a file-based log delivers equivalent results at lower cost, we recommend adopting it.

See `Janela-Contextual-v4.2-EN.md` (Sections 4.3–4.5, 5.4, 12, 13.2, 13.5 and 15) and `Exploratory-Study-224k.md` for the full technical specification and scale study.

## Authorship and collaboration

Rafael Gomes conceived Janela Contextual. AI tools from OpenAI and Google assisted with architecture development, experimental implementation and documentation review.
