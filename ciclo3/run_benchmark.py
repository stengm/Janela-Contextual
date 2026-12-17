"""Orquestrador do ensaio comparativo do Passo 3 (C2B vs. C3 vs. C4A)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict

from agent_tools import BudgetLimits
from configs import DeterministicPilotBackend, run_c2b, run_c3, run_c4a
from evaluator import compare_configs, load_ground_truth, render_markdown_report


def run_pilot_benchmark(base_dir: Path, output_dir: Path) -> Dict[str, object]:
    snapshots_root = base_dir / "corpus_snapshots"
    snapshots_by_rev: Dict[int, Path] = {
        rev: snapshots_root / f"rev{rev}" for rev in range(1, 7)
    }
    variant_snapshots: Dict[str, Path] = {
        "caso2_habitual": snapshots_root / "variantes" / "caso2_habitual",
        "caso2_exclusivo": snapshots_root / "variantes" / "caso2_exclusivo",
        "caso9_duplicata_canonica": snapshots_root / "variantes" / "caso9_duplicata_canonica",
    }

    limits = BudgetLimits(max_scene_reads=40, max_search_calls=30, max_chars_read=120_000)
    backend = DeterministicPilotBackend()
    gt = load_ground_truth(base_dir / "eval_pilot" / "ground_truth.json")

    traces = {
        "C2B": run_c2b(snapshots_by_rev, limits, backend, variant_snapshots=variant_snapshots),
        "C3": run_c3(snapshots_by_rev, limits, backend, variant_snapshots=variant_snapshots),
        "C4A": run_c4a(snapshots_by_rev, limits, backend, variant_snapshots=variant_snapshots),
    }

    from evaluator import evaluate_trace

    evals = {cfg: evaluate_trace(trace, gt) for cfg, trace in traces.items()}
    comparison = compare_configs(evals)

    output_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "backend": backend.description,
        "limits": {
            "max_scene_reads": limits.max_scene_reads,
            "max_search_calls": limits.max_search_calls,
            "max_chars_read": limits.max_chars_read,
        },
        "comparison": comparison,
        "traces": {cfg: t.to_dict() for cfg, t in traces.items()},
    }
    (output_dir / "resultados_piloto.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    report_md = render_markdown_report(comparison, backend.description)
    (output_dir / "relatorio_piloto.md").write_text(report_md, encoding="utf-8")
    return payload


if __name__ == "__main__":
    ciclo3_dir = Path(__file__).resolve().parent
    result = run_pilot_benchmark(ciclo3_dir.parent, ciclo3_dir)
    comp = result["comparison"]
    for cfg in ("C2B", "C3", "C4A"):
        ev = comp["evals_by_config"][cfg]
        print(f"{cfg}: {ev['score']}/{ev['total']} | budget={ev['budget']}")
    print("Venn:", json.dumps(comp["venn"], ensure_ascii=False))
