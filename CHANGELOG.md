# Changelog

All notable changes to **Janela Contextual** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [4.2.0] - 2026-12-21

### Added
- **Directed Interval Reading (`SpanRequest` / `SpanDelivery`):** Supports `range`, `before`, `after`, and `around` 1-based paragraph requests with full `MemoryStore` revision, role, archive, and permission enforcement—never inflating FTS5 lexical coverage numerators. Explicit `source_version_id` values are strictly validated (never falling back to `unit_id` when invalid or mismatched), and per-request `SpanDelivery` status is computed by intersection with actually delivered intervals.
- **Two-Phase Session-Level Interval Deduplication (`SessionSpanLedger`):** Tracks delivered 0-based paragraph intervals and origin round numbers keyed by `(project_id, source_version_id, coverage_id)` with backwards-compatible JSON persistence (`to_dict`/`from_dict`), suppressing redundant deliveries while returning novel expansions and honoring explicit `allow_reread=True`. `DossierBuilder.build()` keeps the caller's ledger strictly read-only; callers call `result.commit_session(ledger, markdown=md)` only after rendering (`max_markdown_chars`) and external writes succeed.
- **Separate Round vs. Session Lexical Visibility:** Reports `Round lexical evidence` strictly over the current round's contiguous rendered body blocks (never merged with session history and never leaking prior-round matches into current-round cross-references), alongside a separate `Session lexical evidence` column that distinguishes single prior-round matches (`visivel_em_rodada_anterior`, `[R1]`) from multi-round reconstructed matches (`visivel_na_sessao_reconstruida`, `[R1+R3]`), preserving real gaps between intervals and excluding irrelevant rounds.
- **Anchoring & Multi-Paragraph Windows:** Adds `occurrence_index`, opt-in `prefer_narrative_closure` (default `False`; question+reply and dialogue-attribution scoring when enabled), wider binary-searched `max_near_window_paras=36` (preserving linear scan for `NOT` queries), and `full_scene_reason` provenance.
- **Reconciled Accounting (`measure_markdown_accounting`):** Separates full Markdown, metadata/table, excerpt, narrative (`novel` vs. `repeated`), and omission/separator counts.
- **Unit Tests (`tools/dossier/tests/`):** 20 new synthetic tests raising the total from **97 to 117 passing tests** across 7 suites (73 core + 44 dossier).

### Validated (Private Exploratory Replay)
- Replayed a frozen 3-round autonomous exploratory session over the private 223,657-word manuscript using the same 12 queries and comparable instructions with default `prefer_narrative_closure=False`: inter-round paragraph repetition dropped from `15.91% → 0.0%` and total Markdown volume dropped `29.36%` (`119,954 → 84,740` chars). Re-executing FTS5 independently over each contiguous block of the final rendered Markdown matched `DossierBuilder` at `42/45` round lexical pairs (`45/45` cumulative session lexical pairs: 2 satisfied by a single prior round, 1 reconstructed across `R1+R3`, and 9 suppressed by session deduplication). With opt-in `prefer_narrative_closure=True`, total Markdown was `85,463` chars (`-28.75%`), `42/46` round vs. `46/46` session pairs (3 prior-round, 1 reconstructed across `R1+R3`, 8 suppressed).
- **Honest scope limits:** The 4 requested continuation intervals (`~1,439` est. narrative tokens) were delivered via explicit directed reads in a separate check. Volume reduction can omit non-anchored surrounding context within long scenes, requiring directed follow-up reads; no new LLM investigation or net token/cost evaluation has been run yet.

## 4.1 — Internal milestone included in 4.2.0 (2026-12-20)

### Added
- **Section 5.4 — Evidence Integrity in Delivered Context:** Formalized the principle that *retrieving the right document does not guarantee delivering the right evidence*, the five-step context-assembly pipeline, the four evidence states (`ausente_na_fonte`, `omitida_no_recorte`, `visivel`, `semanticamente_suficiente`), and three coverage metrics (document, lexical, semantic).
- **Optional Module (`tools/dossier/`):** Domain-agnostic, zero-dependency dossier builder preserving `ciclo1/`’s six-table core while adding per-interval FTS5 evidence verification (rejecting substring false positives and preventing `NEAR` leakage across omitted gaps), union-of-intervals deduplication, `prefer_body_match` prioritization, epigraph-aware date extraction, dialogue closure, strict cross-reference validation, hard excerpt budgets, `source_version_id` provenance, zero `(+N)` omission truncation, and `MemoryStore` access/revision parity.
- **Unit Tests (`tools/dossier/tests/`):** 24 new tests raising the repository total from **73 to 97 passing tests** across 7 suites (CI updated accordingly).
- **Exploratory Scale Study (`docs/Exploratory-Study-224k.md`):** Anonymized measurements on a private 223,657-word / 251-scene manuscript (`3.99 MiB` SQLite DB, `6.64 s` ingest, `39.31 ms` isolated FTS5 vs. `1.21 ms` persistent, `9.25 ms` reanchor, BM25 ordering divergence in `5/9` queries), plus `v4.1` regression (`28/29`, one source lacked the term) and additional query (`19/21`, two title-only matches) validation summaries.

### Security & Hygiene
- Hardened `.gitignore` to exclude `*.sqlite`, `*.db`, `teste_manuscrito/`, and `notas tecnicas/`.

## [4.0.0] - 2026-12-17

### Added
- **Cycle 1 Reference Engine (`ciclo1/`):** 6-table SQLite + FTS5 schema (`sources_versions`, `records`, `anchors`, `relations`, `decisions`, `audit_runs`), revision-isolated `bm25` ranking, atomic `split_entity`, lineage-preserving `reanchor_record`, monotonic impediment reopening, and 13 unit tests + 11 independent audit checks.
- **Cycle 2 Deterministic Corpus (`ciclo2/`, `corpus_snapshots/`, `eval_pilot/`):** Six-revision synthetic narrative corpus (*As Cinzas de Valdris*), three controlled variants, public scoring data isolated from agent workspaces (`eval_pilot/`), and 11 unit tests + 14 independent SHA-256 audit checks.
- **Cycle 3 Comparative Harness (`ciclo3/`):** Offline evaluation comparing file search (`C2B`), structured memory without retrospective search (`C3`), and structured memory with retrospective search (`C4A`), plus 8 harness tests + 16 independent audit checks (**73/73 total passing tests**).
- **Hardened Engine & Accounting:** FTS5 hyphenated identifier sanitization (`cap04-banquete`, `MAG-02`, `CRONO-087`), `actor_permissions` enforcement on `permissions_json`, strictly monotonic `project_rev` checks in `add_record`, isolated variant read tracking in `BudgetTracker`, and symmetric `rev2` search parity between `C2B` and `C4A` (`33` reads, `4` searches, `27,258` chars for `C4A`).
- **Documentation & Repository Scaffolding:** English Formal Proposal (`docs/Formal-Proposal-Janela-Contextual-v4-EN.md` and `.pdf`), full Technical Specification (`docs/Janela-Contextual-v4-EN.md`) with the two-phase LLM evaluation protocol (`C2C` vs. `C4A`, `C1` tokenizer gating, Stale Decision Rate rubric, and inter-annotator agreement criteria), Apache-2.0 license, `CITATION.cff`, and GitHub Actions CI.
