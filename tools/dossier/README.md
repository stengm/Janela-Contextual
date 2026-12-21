# Optional Dossier Builder (`tools/dossier`)

Domain-agnostic, zero-dependency context assembly module introduced in **v4.1** and extended in **Janela Contextual v4.2**. It sits cleanly outside the six-table `ciclo1/` storage core and implements the **Evidence Integrity** requirement from [Section 5.4](../../docs/Janela-Contextual-v4.2-EN.md#54-evidence-integrity-in-delivered-context).

## What `v4.2` Adds

1. **Directed interval reading (`SpanRequest`):** Fetch explicit 1-based paragraph ranges (`range`), preceding context (`before`), following context (`after`), or bilateral context (`around`) with the exact same `MemoryStore` revision, role, archive, and permission checks as FTS5 searches. Explicit `source_version_id` values are strictly validated and never fall back to `unit_id` when invalid or mismatched. Directed reads never inflate lexical coverage numerators, and per-request `SpanDelivery` status is computed by intersection with actually delivered paragraphs.
2. **Two-phase session-level interval deduplication (`SessionSpanLedger`):** Tracks delivered 0-based paragraph intervals **and origin round numbers** keyed by `(project_id, source_version_id, coverage_id)` so subsequent rounds avoid re-sending already delivered paragraphs while returning novel expansions and honoring explicit `allow_reread=True`. `DossierBuilder.build()` keeps the caller's ledger strictly read-only; callers invoke `result.commit_session(ledger, markdown=md)` only after rendering (including `max_markdown_chars`) and external writes succeed.
3. **Separate round vs. session lexical visibility:** `Round lexical evidence` checks FTS5 strictly against the current round's contiguous rendered body blocks (never merged with session history, and never leaking prior-round matches into current-round cross-references). `Session lexical evidence` separately distinguishes single prior-round matches (`visivel_em_rodada_anterior`, e.g. `prior round: \`u\` [R1]`) from multi-round reconstructed matches (`visivel_na_sessao_reconstruida`, e.g. `reconstructed in session: \`u\` [R1+R3]`), preserving real gaps between non-adjacent intervals and excluding irrelevant rounds.
4. **Occurrence selection & wider multi-paragraph windows:** Adds `occurrence_index`, opt-in `prefer_narrative_closure` (default `False`; favors question+reply pairs and dialogue with attribution when enabled), and wider binary-searched `max_near_window_paras=36` (with linear fallback when `NOT` is present to preserve exact exclusion semantics). Records `full_scene_reason` whenever a full unit is returned.
5. **Reconciled Markdown accounting (`measure_markdown_accounting`):** Separates full Markdown chars, metadata/table chars, excerpt chars, narrative chars (`novel` vs. `repeated`), and omission/separator chars.

## Core Guarantees (from `v4.1`)

- **Access & revision parity:** All searches, pins, and directed reads flow exclusively through `MemoryStore._get_active_sources` and `MemoryStore.search_sources_fts`.
- **FTS5-faithful anchoring & verification:** Evaluates ephemeral `:memory:` FTS5 per contiguous delivered block so substring false positives are eliminated and `NEAR(...)` cannot leak across omitted gaps. Note: `Round lexical evidence` / `Session lexical evidence` guarantee **reproducible lexical matching in body text**, not referential identity or semantic sufficiency.
- **Standard date-absence label:** Uses `no header detected` when no leading explicit date header appears in the first scanned paragraphs (skipping optional leading italicized epigraphs).
- **Zero truncation:** Never collapses omitted unit lists with `(+N)` and reports zero-hit queries as `N/A`.

## Running Unit Tests (44 tests)

```bash
python -B -X utf8 -m unittest discover -s tools/dossier/tests -v
```
