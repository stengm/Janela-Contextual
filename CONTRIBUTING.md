# Contributing

Thank you for reviewing or contributing to **Janela Contextual**.

## Areas Where Feedback Is Especially Valuable

1. **Experimental Protocol Review ([Section 13.5](docs/Janela-Contextual-v4.2-EN.md#135-next-study-with-language-models-and-human-review)):** Critiques of the `C2C` (Markdown decision log) vs. `C4A` (structured versioned memory) comparison, the `C1` tokenizer-gated baseline, sample-size targets, and the Stale Decision Rate rubric.
2. **Real LLM Backend Implementation:** Implementing the `ReasoningBackend` interface in [ciclo3/configs.py](ciclo3/configs.py) against live language model providers while respecting budget caps and `eval_pilot/` isolation.
3. **Second-Domain Adapters:** Testing the six-table core against software engineering or legal/compliance revision scenarios (Section 11).

## Project Invariants

Before opening a pull request, please preserve these core design constraints:

- **Six-table schema:** Keep `ciclo1/schema.sql` at exactly 6 domain tables (`sources_versions`, `records`, `anchors`, `relations`, `decisions`, `audit_runs`) plus the rebuildable FTS5 auxiliary index `sources_fts`.
- **Evaluation isolation:** Never expose `eval_pilot/` inside evaluated agent workspaces, prompts, or retrieval indexes. Keep unpublished test cases and their generators outside the repository. Use UTF-8 and LF for generated files on all platforms.
- **Deterministic snapshot reproducibility:** Keep `corpus_snapshots/` consistent with `ciclo2/build_corpus.py` (`gpt/checar_ciclo2.py` checks byte-for-byte SHA-256 parity).
- **Zero external runtime dependencies:** Keep the core prototype runnable on Python 3.11+ standard library only.

## Verification Before Submitting

Run all seven verification suites (**117/117 tests**) and ensure none fail or modify tracked corpus files:

```bash
python -B -X utf8 -m unittest discover -s ciclo1 -v
python -B -X utf8 gpt/checar_ciclo1.py
python -B -X utf8 -m unittest discover -s ciclo2 -v
python -B -X utf8 gpt/checar_ciclo2.py
python -B -X utf8 -m unittest discover -s ciclo3 -v
python -B -X utf8 gpt/checar_ciclo3.py
python -B -X utf8 -m unittest discover -s tools/dossier/tests -v
```
