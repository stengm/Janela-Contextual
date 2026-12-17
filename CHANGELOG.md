# Changelog

All notable changes to **Janela Contextual** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [4.0.0] - 2026-12-17

### Added
- **Cycle 1 Reference Engine (`ciclo1/`):** 6-table SQLite + FTS5 schema (`sources_versions`, `records`, `anchors`, `relations`, `decisions`, `audit_runs`), revision-isolated `bm25` ranking, atomic `split_entity`, lineage-preserving `reanchor_record`, monotonic impediment reopening, and 13 unit tests + 11 independent audit checks.
- **Cycle 2 Deterministic Corpus (`ciclo2/`, `corpus_snapshots/`, `eval_pilot/`):** Six-revision synthetic narrative corpus (*As Cinzas de Valdris*), three controlled variants, public scoring data isolated from agent workspaces (`eval_pilot/`), and 11 unit tests + 14 independent SHA-256 audit checks.
- **Cycle 3 Comparative Harness (`ciclo3/`):** Offline evaluation comparing file search (`C2B`), structured memory without retrospective search (`C3`), and structured memory with retrospective search (`C4A`), plus 8 harness tests + 16 independent audit checks (**73/73 total passing tests**).
- **Hardened Engine & Accounting:** FTS5 hyphenated identifier sanitization (`cap04-banquete`, `MAG-02`, `CRONO-087`), `actor_permissions` enforcement on `permissions_json`, strictly monotonic `project_rev` checks in `add_record`, isolated variant read tracking in `BudgetTracker`, and symmetric `rev2` search parity between `C2B` and `C4A` (`33` reads, `4` searches, `27,258` chars for `C4A`).
- **Documentation & Repository Scaffolding:** English Formal Proposal (`docs/Formal-Proposal-Janela-Contextual-v4-EN.md` and `.pdf`), full Technical Specification (`docs/Janela-Contextual-v4-EN.md`) with the two-phase LLM evaluation protocol (`C2C` vs. `C4A`, `C1` tokenizer gating, Stale Decision Rate rubric, and inter-annotator agreement criteria), Apache-2.0 license, `CITATION.cff`, and GitHub Actions CI.
