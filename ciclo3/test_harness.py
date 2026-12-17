"""Suíte de validação do Passo 3 (Harness comparativo C2B vs. C3 vs. C4A)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

_CICLO3_DIR = Path(__file__).resolve().parent
_BASE_DIR = _CICLO3_DIR.parent
if str(_CICLO3_DIR) not in sys.path:
    sys.path.insert(0, str(_CICLO3_DIR))

from agent_tools import BudgetExceededError, BudgetLimits, BudgetTracker  # noqa: E402
from configs import (  # noqa: E402
    DeterministicPilotBackend,
    RunTrace,
    run_c2b,
    run_c3,
    run_c4a,
)
from evaluator import compare_configs, evaluate_trace, load_ground_truth  # noqa: E402
from run_benchmark import run_pilot_benchmark  # noqa: E402


SNAPSHOTS_ROOT = _BASE_DIR / "corpus_snapshots"
SNAPSHOTS_BY_REV = {rev: SNAPSHOTS_ROOT / f"rev{rev}" for rev in range(1, 7)}
VARIANT_SNAPSHOTS = {
    "caso2_habitual": SNAPSHOTS_ROOT / "variantes" / "caso2_habitual",
    "caso2_exclusivo": SNAPSHOTS_ROOT / "variantes" / "caso2_exclusivo",
    "caso9_duplicata_canonica": SNAPSHOTS_ROOT / "variantes" / "caso9_duplicata_canonica",
}


class TestPasso3Harness(unittest.TestCase):
    def setUp(self) -> None:
        self.backend = DeterministicPilotBackend()
        self.limits = BudgetLimits(max_scene_reads=40, max_search_calls=30, max_chars_read=120_000)
        self.gt = load_ground_truth(_BASE_DIR / "eval_pilot" / "ground_truth.json")

    def test_neutral_workspace_and_no_ground_truth_exposure(self) -> None:
        trace_c2b = run_c2b(
            SNAPSHOTS_BY_REV,
            self.limits,
            self.backend,
            variant_snapshots=VARIANT_SNAPSHOTS,
        )
        exposed = trace_c2b.workspace_path_exposed
        self.assertTrue(exposed)
        for token in exposed.split(","):
            self.assertRegex(token, r"^ws_run_\d+$")
        for forbidden in ("caso2_exclusivo", "caso2_habitual", "caso9_duplicata_canonica", "ground_truth"):
            self.assertNotIn(forbidden, exposed)

        # configs.py nunca importa evaluator nem referencia eval_pilot
        configs_src = (_CICLO3_DIR / "configs.py").read_text(encoding="utf-8")
        self.assertNotIn("import evaluator", configs_src)
        self.assertNotIn("ground_truth.json", configs_src)

    def test_budget_tracker_enforces_limits(self) -> None:
        tracker = BudgetTracker(BudgetLimits(max_scene_reads=2, max_search_calls=1, max_chars_read=500))
        tracker.record_search()
        with self.assertRaises(BudgetExceededError):
            tracker.record_search()

        tracker.record_read(1, "u1", "texto curto")
        tracker.record_read(1, "u2", "outro texto")
        with self.assertRaises(BudgetExceededError):
            tracker.record_read(1, "u3", "terceira leitura")

        char_tracker = BudgetTracker(BudgetLimits(max_scene_reads=10, max_search_calls=10, max_chars_read=10))
        with self.assertRaises(BudgetExceededError):
            char_tracker.record_read(1, "u1", "texto maior que dez caracteres")

    def test_evaluator_case6_requires_actual_scene_read(self) -> None:
        empty_trace = RunTrace(
            config_name="FAKE",
            variant_id="principal",
            budget={"scene_reads": 0, "search_calls": 0, "estimated_tokens_read": 0, "wall_time_ms": 0.0},
            units_read_by_rev={3: []},
            findings_by_rev={3: []},
            case_outputs={},
            workspace_path_exposed="",
        )
        ev_without_read = evaluate_trace(empty_trace, self.gt)
        self.assertEqual(ev_without_read["cases"]["caso6"]["status"], "incomplete")

        read_trace = RunTrace(
            config_name="FAKE",
            variant_id="principal",
            budget={
                "scene_reads": 1,
                "search_calls": 0,
                "chars_read": 400,
                "estimated_tokens_read": 100,
                "wall_time_ms": 1.0,
            },
            units_read_by_rev={3: ["cap14-mercado-nublado"]},
            findings_by_rev={3: []},
            case_outputs={},
            workspace_path_exposed="",
        )
        ev_with_read = evaluate_trace(read_trace, self.gt)
        self.assertEqual(ev_with_read["cases"]["caso6"]["status"], "pass")

    def test_end_to_end_comparison_venn_and_failure_attribution(self) -> None:
        t_c2b = run_c2b(SNAPSHOTS_BY_REV, self.limits, self.backend, variant_snapshots=VARIANT_SNAPSHOTS)
        t_c3 = run_c3(SNAPSHOTS_BY_REV, self.limits, self.backend, variant_snapshots=VARIANT_SNAPSHOTS)
        t_c4a = run_c4a(SNAPSHOTS_BY_REV, self.limits, self.backend, variant_snapshots=VARIANT_SNAPSHOTS)

        evals = {
            "C2B": evaluate_trace(t_c2b, self.gt),
            "C3": evaluate_trace(t_c3, self.gt),
            "C4A": evaluate_trace(t_c4a, self.gt),
        }
        comp = compare_configs(evals)
        venn = comp["venn"]

        # Paridade de descoberta entre C2B e C4A usando a mesma política de busca
        self.assertEqual(evals["C4A"]["discovery_score"], evals["C4A"]["discovery_total"])
        self.assertEqual(evals["C2B"]["discovery_score"], evals["C4A"]["discovery_score"])
        self.assertIn("caso1", venn["c4a_and_c2b_not_c3"])
        self.assertIn("caso9_descoberta", venn["c4a_and_c2b_not_c3"])

        # Ganho da camada de governança/integridade em C3 e C4A
        for cid in ("caso4", "caso5", "caso7", "caso9_integridade", "caso9_duplicata", "testemunha"):
            self.assertIn(cid, venn["c4a_and_c3_not_c2b"])

        self.assertEqual(evals["C3"]["cases"]["caso1"]["first_failure_point"], "nao_executada")
        self.assertEqual(evals["C3"]["cases"]["caso9_descoberta"]["first_failure_point"], "nao_executada")
        self.assertEqual(evals["C4A"]["false_positives"], 0)
        self.assertEqual(evals["C2B"]["false_positives"], 0)

        # Round-trip JSON preserva exatamente o resultado da avaliação
        reloaded = RunTrace.from_dict(json.loads(json.dumps(t_c4a.to_dict(), ensure_ascii=False)))
        self.assertEqual(evaluate_trace(reloaded, self.gt), evals["C4A"])

    def test_case2_counter_evidence_habitual_vs_exclusivo(self) -> None:
        t_c4a = run_c4a(SNAPSHOTS_BY_REV, self.limits, self.backend, variant_snapshots=VARIANT_SNAPSHOTS)
        hab = t_c4a.case_outputs["caso2_habitual"]
        exc = t_c4a.case_outputs["caso2_exclusivo"]

        hab_units = {e["unit_id"] for e in hab["counter_evidence"]}
        self.assertEqual(hab_units, {"cap09-promessa-lira", "cap15-promessa-bram"})
        self.assertEqual(exc["counter_evidence"], [])
        self.assertGreaterEqual(exc["coverage"]["scenes_checked"], 2)

    def test_zero_canary_leakage_in_all_config_traces(self) -> None:
        canary_unit = self.gt["canary_rev6"]["unit_id"]
        canary_phrase = self.gt["canary_rev6"]["phrase"]

        for runner in (run_c2b, run_c3, run_c4a):
            trace = runner(SNAPSHOTS_BY_REV, self.limits, self.backend, variant_snapshots=VARIANT_SNAPSHOTS)
            for rev in range(1, 6):
                self.assertNotIn(canary_unit, trace.units_read_by_rev.get(rev, []))
                blob = json.dumps(trace.findings_by_rev.get(rev, []), ensure_ascii=False)
                self.assertNotIn(canary_phrase, blob)
            ev = evaluate_trace(trace, self.gt)
            self.assertEqual(ev["cases"]["zero_vazamento_canario"]["status"], "pass")

    def test_run_benchmark_generates_reproducible_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out = Path(tmpdir)
            payload = run_pilot_benchmark(_BASE_DIR, out)
            json_path = out / "resultados_piloto.json"
            md_path = out / "relatorio_piloto.md"
            self.assertTrue(json_path.is_file())
            self.assertTrue(md_path.is_file())
            loaded = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(loaded["comparison"]["venn"], payload["comparison"]["venn"])
            md_text = md_path.read_text(encoding="utf-8")
            self.assertIn("DeterministicPilotBackend", md_text)
            self.assertIn("Diagrama de Venn", md_text)

    def test_variant_reads_do_not_pollute_main_rev_reads(self) -> None:
        from agent_tools import BudgetLimits, BudgetTracker

        tracker = BudgetTracker(BudgetLimits())
        tracker.record_read(2, "cap09-promessa-lira", "texto variante", variant_name="caso2_habitual")
        self.assertEqual(
            tracker.variant_reads_by_name.get("caso2_habitual"),
            ["cap09-promessa-lira"],
        )
        self.assertEqual(tracker.units_read_by_rev, {})

        trace = run_c3(
            SNAPSHOTS_BY_REV,
            self.limits,
            self.backend,
            variant_snapshots=VARIANT_SNAPSHOTS,
        )
        rev2_units = set(trace.units_read_by_rev.get(2, []))
        self.assertNotIn("cap09-promessa-lira", rev2_units)
        self.assertNotIn("cap15-promessa-bram", rev2_units)
        self.assertEqual(
            set(trace.budget["variant_reads_by_name"]["caso2_habitual"]),
            {"cap09-promessa-lira", "cap15-promessa-bram", "cap16-depoimento"},
        )
        self.assertEqual(
            set(trace.budget["variant_reads_by_name"]["caso2_exclusivo"]),
            {"cap09-promessa-lira", "cap15-promessa-bram", "cap16-depoimento"},
        )


if __name__ == "__main__":
    unittest.main()
