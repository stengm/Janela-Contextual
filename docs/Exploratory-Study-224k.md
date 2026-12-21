# Evidence lost between retrieval and delivery

[Project overview](../README.md)

Technical note accompanying [v4.0.0](https://github.com/stengm/Janela-Contextual/releases/tag/v4.0.0) · Rafael Gomes · December 20, 2026

**A search returned eight matching scenes. Only five excerpts still contained the name that triggered the search.** This case study examines how much of the evidence survives when an agent receives short excerpts from a 223,657-word manuscript.

## Study design

The author used the unmodified [Cycle 1 engine](../ciclo1/engine.py) locally to index an unpublished Portuguese novel. A separate GPT conversation received three Markdown dossiers assembled locally. The model saw selected passages and instructions and had no direct access to the manuscript file or database. The author and scripts guided query and passage selection. Feedback from one round informed the next.

The manuscript, queries, database, assembly scripts and raw dossiers remain private. This note reports aggregate observations. The [public pilot](../eval_pilot/README.md) uses different, synthetic material. Its 73 software tests do not reproduce this case study.

## What reached the model

| Round | Material shown | Estimated tokens | Main change |
|---|---|---:|---|
| 1 | 7 chapter-level excerpts | 1,752 | Character windows around search terms |
| 2 | 22 distinct scenes | 8,901 | Whole paragraphs, scene dates and counts of selected vs. matching scenes |
| 3 | 23 distinct scenes | 7,920 | Per-query anchors, merged intervals and a lexical check after excerpting |
| **Total** | **Three dossiers** | **18,573** | |

The three dossiers together amounted to **5.86% of the canonical text** by estimated token count. Each estimate uses the character count divided by four, rounded down. The denominator is 1,267,515 characters of scene text, or 316,878 estimated tokens. Dossier counts include their instructions and tables. They exclude other conversation history, model responses and any repeated processing.

This ratio describes the amount of text selected. The study did not measure billed tokens, net savings or answer quality under equivalent workloads. The rounds addressed different questions and shared context.

## Where the evidence went missing

In round 2, all eight scenes matching a name appeared in the dossier, but three excerpts omitted that name. In a separate case, keeping just one excerpt per scene removed the passage needed for a second query. Round 3 merged adjacent or overlapping paragraph ranges and kept distant passages separate.

A separate local check compared the final round 3 excerpts with their source scenes. It excluded headings, query labels and metadata. It checked whole words and reran applicable FTS5 queries on each continuous fragment, so a gap could not create artificial proximity.

| Check | Builder report | Verified in the excerpts |
|---|---:|---:|
| Selected query–scene pairs with a visible match | 28/29 | **27/29 (93.1%)** |
| Additional cross-references that preserved the original match | 5 scenes listed elsewhere | **2/5** |

The 29 pairs cover 23 scenes because a scene can serve several queries. The five cross-references were checked separately. One of the two failed pairs lost a real match during excerpting. The builder accepted a substring inside a longer word. For the other pair, the required term was absent even from the full scene selected by ID. A wider excerpt could only fix the first case.

## Design requirements for the dossier builder

1. **Trace each selection.** Retain the query, authorized source version, scene ID and matching spans. Apply revision, role and permission checks to direct reads as well as search.
2. **Preserve distinct passages.** Merge overlapping or adjacent ranges within the same source version. Keep distant passages separate and mark gaps. Check dates after introductory epigraphs and flag incomplete dialogue.
3. **Verify the final text.** After applying the size limit, check the actual body of each excerpt, including cross-references. Preserve word boundaries, phrases, prefixes and `NEAR` distances. If a match is missing, expand the excerpt, repeat the search or report the omission.
4. **Report separate measures.** For each query, count included scenes out of matching scenes and visible matches out of selected query–scene pairs. Mark zero denominators as inapplicable. Assess whether the text supports a conclusion separately. Lexical visibility alone cannot establish semantic accuracy.

## Local replay with the 4.1 candidate

The [optional builder](../tools/dossier/README.md) was tested on a read-only copy of the same private database. The replay kept the original 29 query–scene pairs, including four manually selected pairs left out of an earlier 25-pair check. Queries and pair identities were held fixed for those pairs. Window sizes and the scope of additional cross-references could differ. We rechecked each continuous excerpt in the rendered Markdown with FTS5, excluding metadata.

| Check | Unique units | Visible / selected pairs | Missing in body | Lost in excerpt | Excerpt tokens¹ | Full Markdown tokens¹ |
|---|---:|---:|---:|---:|---:|---:|
| Round 3 replay | 23 | 28/29 | 1 | 0 | 5,398 | 7,677 |
| Five additional queries | 20 | 19/21 | 2 | 0 | 3,852 | 5,599 |

¹ Estimated as characters divided by four, rounded down. The full Markdown includes the tables and metadata from the default renderer. Extra instructions change the total. Neither run dropped a selected unit for budget reasons.

The replay recovered the match previously lost to a substring error. One manually selected scene lacked the term in its source. Two additional results matched only in their titles. The builder now distinguishes cross-references with a body match from scenes merely present elsewhere. These checks cover excerpt integrity on a familiar corpus. They provide no estimate of generalization or model answer quality.

## Local engine measurements

[Section 12](Janela-Contextual-v4.2-EN.md#12-reference-implementation-and-governance) identifies the cost of rebuilding the search index as an open question. The parser split 157 chapter-level units at 94 internal boundaries into **251 canonical scenes**. The database also contained seven canonical epigraphs and two noncanonical units. Only the 251 scenes contribute to the word and character counts above.

| Operation | Observation |
|---|---:|
| Parsing and segmentation | 73.25 ms |
| Ingestion of 260 units including indexing | 6.64 s |
| SQLite file alone | 3.99 MiB |
| Isolated search, mean of nine queries | 39.31 ms |
| Direct persistent index lookup, mean of the same nine queries | 1.21 ms |
| Reanchoring one record across 251 scenes after a simulated edit in memory | 9.25 ms |

Each query ran once per path on one stored revision. The isolated path selects authorized versions, rebuilds an index and returns source content. The direct path filters by project and role and returns IDs and scores. The timings cover different work. Hardware, cache state and run-to-run variation were not recorded. Two targeted checks found the control terms in their respective draft and alternate sources and neither in canonical results.

A separate replay returned the same result sets and the same first five results (or all available if fewer) for all nine queries. BM25 scores differed for all nine. **The full order differed for five.** Filtering results after indexing can leave out-of-scope material in the ranking statistics. The prototype retains isolated ranking. Any future index reuse should preserve the authorized set of source versions and ranking order.

## Limits and next experiment

This single case had no predefined answer key, matched baseline or independent assessment of narrative completeness. A future test should reserve new cases before development begins. The [controlled study in Section 13.5](Janela-Contextual-v4.2-EN.md#135-next-study-with-language-models-and-human-review) would compare structured memory with a Markdown decision log on identical tasks, adding full context when it fits. That study is still pending.

Rafael Gomes conducted the study. AI tools from OpenAI and Google assisted with scripting, checks and documentation review.
