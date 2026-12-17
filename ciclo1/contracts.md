# Cycle 1 Contracts — Versioned Storage Engine

## Overview

Minimal reference implementation for deterministic validation of revision integrity and dependency tracking (in particular **Case 4** and **Case 9** defined in the specification).

- **Database:** SQLite (`PRAGMA foreign_keys = ON`) + auxiliary `sources_fts` table (`FTS5`).
- **Engine:** `ciclo1/engine.py` (`MemoryStore`).
- **Schema:** `ciclo1/schema.sql` (strictly 6 domain tables).

---

## Typed ID Prefixes

| Prefix | Source Table | Example |
|---|---|---|
| `src:` | `sources_versions` | `src:manuscrito:cap04-jantar:r1` |
| `rec:` | `records` | `rec:OBS-001`, `rec:ENT-REI`, `rec:PROP-FUGA` |
| `anc:` | `anchors` | `anc:ANC-001` |
| `rel:` | `relations` | `rel:REL-001`, `rel:REL-PART-001` |
| `dec:` | `decisions` | `dec:DEC-001` |
| `run:` | `audit_runs` | `run:RUN-001` |

Every write to `relations` and `decisions` validates the prior existence of `origem`, `destino`, or `target_id` within the project scope.

---

## The 6 Domain Tables

1. **`sources_versions`**: Stores each version of a text unit with `source_role` (`canonico`, `rascunho`, `alternativo`), `is_archived`, `project_rev` (monotonic logical clock), `content_hash` (normalized SHA-256), `permissions_json`, and `entities_hint_json` (lightweight Layer 0 hints).
2. **`records`**: Versioned records (`PRIMARY KEY (id, record_rev)`) with `valid_from_rev` / `valid_to_rev`, perspective, temporal scope, and the 6 orthogonal properties (`temperatura`, `certeza`, `natureza`, `ativacao_json`, `validade`, `autoridade`).
3. **`anchors`**: `1:N` relationship with `records`, storing `source_version_id`, context (`quote_exact`, `prefix_context`, `suffix_context`), `parent_anchor_id`, and two independent status fields:
   - `anchor_status` (`resolvida_unica`, `candidata_ambigua`, `nao_encontrada`)
   - `entailment_status` (`sustenta`, `contexto_alterado`, `contradiz`, `nao_verificada`)
4. **`relations`**: Versioned edges (`PRIMARY KEY (id, rel_rev)`) with `origem`, `destino`, `tipo`, `papel`, `estado`, evidence, `source_rev_evaluated`, and `eval_rev` (independent of each other). Supports reverse-index lookup `(project_id, destino, tipo, estado, valid_from_rev, valid_to_rev)`.
5. **`decisions`**: Strictly *append-only* audit trail. Effective status (`effective_status`) and all active blockers (`suspension_reasons`) are computed per `project_rev` via `evaluate_decision_status`.
6. **`audit_runs`**: Execution log storing method, authorization, budget, consumption, coverage, and findings/transitions.

---

## Primary API (`MemoryStore`)

- `add_source_version(...)` / `search_sources_fts(...)` (statistically isolated `bm25` ranking over active, authorized sources at `project_rev`; sanitizes hyphenated identifiers for FTS5; enforces `permissions_json` filtering via `actor_permissions`; breaks ties deterministically by `source_version_id`)
- `add_record(...)` (enforces strictly increasing `project_rev` per `record_id`, preventing inverted validity intervals) / `add_anchor(...)`
- `reanchor_record(...)` / `resolve_ambiguous_anchor(...)` (history-immutable; without an external verifier, confirms `sustenta` only when immediate context matches the last sustained ancestor in the lineage—otherwise marks `nao_verificada` and suspends dependent decisions; dependency updates traverse the full `parent_anchor_id` lineage)
- `add_relation(...)` / `split_entity(...)` (single atomic transaction with full rollback on failure) / `resolve_entity_attribution(...)`
- `find_affected(project_id, changed_id, project_rev)` (deduplicates visited IDs to guarantee termination in cyclic graphs)
- `record_decision(...)` (verifies current sources in the database inside the transaction, rejecting clients with stale `project_rev`) / `undo_decision(...)` / `evaluate_decision_status(...)`
- `summarize_case_state(...)` (filters decisions by `project_rev <= queried_rev` to prevent future leakage)
- `update_impediment_evaluation(...)` (raises `ValueError` on conflicting state/source revision for the same `eval_rev`)

---

## Running Cycle 1 Tests

```bash
python -B -X utf8 -m unittest discover -s ciclo1 -v
python -B -X utf8 gpt/checar_ciclo1.py
```
