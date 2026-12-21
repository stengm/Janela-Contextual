# Janela Contextual

[Português (Brasil)](README.pt-BR.md) · [Technical note on a 223,657-word manuscript](docs/Exploratory-Study-224k.md)

> Versioned external memory for AI agents working on long-term projects that change over time

**Version 4.0** · **Python 3.11+ (Standard Library Only: SQLite + FTS5)** · **73/73 Automated Tests** · **Apache-2.0 License**

---

## Overview

An AI assistant can retrieve the right instruction and apply it at the wrong time. In long-running projects—such as manuscripts, software codebases, contracts, or research programs—an accurately recorded instruction can silently become invalid when an earlier premise, identity, or rule changes.

**Janela Contextual** combines direct search over versioned source texts with a structured decision and premise history (`SQLite` + `FTS5`). In the prototype’s core scenario (*The King’s Banquet*), an author splits one character into two (*King Aldric* and *the Usurper*) and moves a banquet scene from Chapter 4 to Chapter 7. The system preserves the independent instruction to keep the scene's phrasing while suspending the clue-exploration decision until the author clarifies who was at the table.

---

## Documentation

| Document | Purpose | Length / Audience |
|---|---|---|
| [Formal Proposal (Markdown)](docs/Formal-Proposal-Janela-Contextual-v4-EN.md) · [PDF](docs/Formal-Proposal-Janela-Contextual-v4-EN.pdf) | Concise executive pitch, architecture summary, and proposed LLM evaluation study | 3 pages · Research & engineering leadership |
| [Full Technical Specification](docs/Janela-Contextual-v4-EN.md) | Complete architecture, data model, governance rules, pilot results, and Section 13.5 experimental protocol | Full spec · Applied research & systems engineers |
| [Exploratory study on 223,657 words](docs/Exploratory-Study-224k.md) | SQLite/FTS5 timings and evidence preserved in excerpts sent to GPT | Technical note · Engineering & evaluation |
| [Storage & API Contracts](ciclo1/contracts.md) | Six-table SQLite schema contract, typed IDs, and `MemoryStore` invariants | Technical reference |
| [Changelog](CHANGELOG.md) | Release notes for Version 4.0.0 | Release tracking |

---

## What the Prototype Demonstrates (and What Remains Open)

The **v4.0.0 pilot** used fixed rules and no language model. It covered six revisions of *As Cinzas de Valdris* (about 4,000 words each) and three controlled variants. Each configuration passed every check it attempted. Totals reflect differences in script coverage.

| Configuration | Discovery | History & Rules | Skipped | Total | Scene Reads¹ | Searches | Characters | Est. Tokens² |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **C2B** · File search | 4/4 | 5/11 | 6 | **9/15** | 32 | 4 | 34,886 | 8,721 |
| **C3** · Memory without retrospective scan | 2/4 | 11/11 | 2 | **13/15** | 26 | 2 | 21,628 | 5,407 |
| **C4A** · Memory with retrospective scan | 4/4 | 11/11 | 0 | **15/15** | 33 | 4 | 27,258 | 6,814 |

¹ Operation count including rereads and isolated variant checks (variant reads are tracked separately from main-series revision reads). `C2B`’s six canon reads also contribute to character totals.

² Character count divided by 4 (integer floor). Real LLM deployments must also account for prompts, tool calls, outputs, indexing, and caching.

**Methodological boundary:** The offline pilot validates version reconstruction, temporal isolation (`zero canary leakage`), budget accounting, and state-machine integrity under fixed rules. It does **not** yet measure natural-language query generation, extraction accuracy, or answer quality with a real language model.

### Which data are public?

The [pilot scoring key](eval_pilot/README.md) is public so reviewers can reproduce the results. The harness keeps it outside the agent workspace. Treat these cases as regression tests. A blind study requires new material and a separate answer key held outside this repository.

### Exploratory study with GPT

In a [separate study of an unpublished novel](docs/Exploratory-Study-224k.md), the author sent GPT three locally prepared dossiers drawn from a collection of 251 scenes. Together they totaled an estimated 18,573 tokens, **5.86% of the canonical text by estimated token count**. The study did not measure net token or cost savings.

A search found eight scenes containing a name, but only five excerpts preserved it. After changes to the builder, a check of the third dossier verified matches in **27 of 29 selected query–scene pairs** and **two of five additional cross-references**. These counts measure lexical visibility. Answer quality still requires controlled evaluation.

### Proposed Next Study (Section 13.5)

The formal evaluation protocol pairs **C4A** (structured versioned memory) against **C2C** (an agent maintaining an explicit Markdown decision log with identical tasks—including the 6 history/governance checks omitted from `C2B`—the same model, and equal budgets):

- **Phase 1 (Controlled LLM trial):** Two or more unseen works (first 10,000–15,000 words), tokenizer-verified full-context control (`C1` where no truncation occurs), blinded human review (`>= 2` reviewers, Cohen’s $\kappa$ or Krippendorff’s $\alpha \ge 0.70$), and deterministic state checks.
- **Phase 2 (Scale & revision frequency):** Larger collections (100,000–210,000 words) or constrained context budgets under frequent edits.
- **Primary metric:** **Stale Decision Rate** (obsolete applications divided by total current + stale applications, explicitly excluding historical citations and abstentions).

---

## Reproduce the synthetic pilot locally

No external packages or API keys are required. Only Python 3.11+ with built-in SQLite FTS5 support is needed (verified locally on **Python 3.13.17** and **SQLite 3.54.1**).

Run all six verification suites (**73 tests total**) from the repository root:

```bash
python -B -X utf8 -m unittest discover -s ciclo1 -v
python -B -X utf8 gpt/checar_ciclo1.py
python -B -X utf8 -m unittest discover -s ciclo2 -v
python -B -X utf8 gpt/checar_ciclo2.py
python -B -X utf8 -m unittest discover -s ciclo3 -v
python -B -X utf8 gpt/checar_ciclo3.py
```

On Windows PowerShell, if your default `python` points to a Store alias, invoke your Python interpreter explicitly (e.g., `& "C:\path\to\python.exe" -B -X utf8 ...`).

### Expected Suite Counts (73/73)

| Suite | Tests | Scope |
|---|---:|---|
| `ciclo1/test_ciclo1.py` | 13 | 6-table schema, Case 4 & Case 9 state machines, FTS5 hyphen sanitization, `project_rev` monotonicity, `permissions_json` filtering |
| `gpt/checar_ciclo1.py` | 11 | Independent Cycle 1 audit (historical isolation, entity splitting atomicity, delayed updates, stale client rejection) |
| `ciclo2/test_corpus_isolation.py` | 11 | Deterministic corpus generation, zero canary leakage, untagged clues, atomic SQLite rollback |
| `gpt/checar_ciclo2.py` | 14 | Independent Cycle 2 SHA-256 snapshot verification, variant isolation, manifest neutrality |
| `ciclo3/test_harness.py` | 8 | Budget caps, neutral agent roots, variant isolation in `BudgetTracker`, benchmark reproducibility |
| `gpt/checar_ciclo3.py` | 16 | Independent Cycle 3 audit (counterfactual premise edits, premature finding rejection, `C2B` search parity control) |

To run the benchmark comparator without overwriting the committed `ciclo3/resultados_piloto.json` and `ciclo3/relatorio_piloto.md`, call `run_pilot_benchmark` in [run_benchmark.py](ciclo3/run_benchmark.py) with a separate output directory (`pilot_out/` below):

```bash
python -B -X utf8 -c "import sys; sys.path.insert(0, 'ciclo3'); from pathlib import Path; from run_benchmark import run_pilot_benchmark; run_pilot_benchmark(Path('.'), Path('pilot_out'))"
```

---

## Repository Layout & Language Note

```text
.
├── docs/
│   ├── Estudo-Exploratorio-224k.md
│   ├── Exploratory-Study-224k.md
│   ├── Formal-Proposal-Janela-Contextual-v4-EN.md
│   ├── Formal-Proposal-Janela-Contextual-v4-EN.pdf
│   └── Janela-Contextual-v4-EN.md
├── ciclo1/                 # 6-table SQLite + FTS5 engine, contracts, and unit tests
├── ciclo2/                 # Deterministic synthetic corpus generator and revision loader
├── ciclo3/                 # Comparative offline harness (C2B vs. C3 vs. C4A), evaluator, and pilot outputs
├── corpus_snapshots/       # Generated 6-revision snapshots + 3 controlled variants (As Cinzas de Valdris)
├── eval_pilot/             # Public scoring key and revision metadata for the published pilot
├── gpt/                    # Independent verification audit scripts (checar_ciclo1..3.py)
├── .github/workflows/      # CI running all 73 tests across Python 3.11–3.13
├── README.md
├── README.pt-BR.md
├── CHANGELOG.md
├── CITATION.cff
├── CONTRIBUTING.md
└── LICENSE                 # Apache-2.0
```

**Language note:** The README and exploratory note are available in English and Brazilian Portuguese. The proposal, specification and storage contracts are in English. Internal module paths (`ciclo1/`, `ciclo2/`, `ciclo3/`, `gpt/checar_ciclo*.py`), code docstrings, enum literals, and the synthetic narrative corpus (*As Cinzas de Valdris*) retain their original Portuguese identifiers and text so that all Section 15 verification commands and SHA-256 snapshot checks reproduce verbatim.

---

## Authorship, Collaboration, Citation & License

- **Author and project creator:** Rafael Gomes (`rafaelgedsaki@gmail.com`)
- **Collaboration:** Rafael Gomes conceived Janela Contextual. AI tools from OpenAI and Google assisted with architecture development, experimental implementation, and documentation review.
- **Citation:** See [CITATION.cff](CITATION.cff).
- **License:** Distributed under the [Apache License 2.0](LICENSE).
