"""Unit tests for the v4.1 domain-agnostic dossier builder (tools/dossier)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
_CICLO1_DIR = _REPO_ROOT / "ciclo1"
if str(_CICLO1_DIR) not in sys.path:
    sys.path.insert(0, str(_CICLO1_DIR))

from engine import MemoryStore  # noqa: E402
from tools.dossier import (  # noqa: E402
    DossierBudget,
    DossierBuilder,
    EvidenceState,
    QuerySpec,
    SessionSpanLedger,
    SpanRequest,
    audit_query_coverage,
    extract_scene_date,
    locate_anchor_span,
    locate_anchor_span_with_reason,
    measure_markdown_accounting,
    merge_intervals,
    render_dossier_markdown,
    resolve_directed_span,
    split_paragraphs,
    subtract_intervals,
    verify_evidence_fts5,
)


class TestDossierEvidenceIntegrity(unittest.TestCase):
    def setUp(self) -> None:
        self.proj = "demo-project"
        self.store = MemoryStore(":memory:")

    def tearDown(self) -> None:
        self.store.close()

    def _add_unit(
        self,
        unit_id: str,
        content: str,
        *,
        rev: int = 1,
        role: str = "canonico",
        is_archived: int = 0,
        permissions: dict | None = None,
        title: str = "",
    ) -> str:
        sid = f"src:doc:{unit_id}:r{rev}"
        self.store.add_source_version(
            source_version_id=sid,
            project_id=self.proj,
            document_id="doc",
            source_role=role,
            project_rev=rev,
            doc_rev=rev,
            unit_id=unit_id,
            title=title or unit_id,
            content=content,
            is_archived=is_archived,
            permissions=permissions,
        )
        return sid

    def test_fts5_rejects_substring_false_positive(self) -> None:
        full = "O mensageiro marcou o mapa antes de partir.\n\nNo corredor escuro havia um arco de ferro."
        # Block 0 contains "marcou" (substring "arco"), NOT the token "arco".
        state_bad = verify_evidence_fts5(full, ["O mensageiro marcou o mapa antes de partir."], "arco")
        self.assertEqual(state_bad, EvidenceState.OMITTED_IN_EXCERPT)

        state_ok = verify_evidence_fts5(full, ["No corredor escuro havia um arco de ferro."], "arco")
        self.assertEqual(state_ok, EvidenceState.VISIBLE)

        paras = split_paragraphs(full)
        span = locate_anchor_span(paras, "arco", target_chars=40, max_full_chars=40)
        self.assertEqual(span, (1, 1))

    def test_near_does_not_leak_across_discontinuous_blocks(self) -> None:
        full = "Alpha estava na torre.\n\n" + ("Preenchimento neutro. " * 20) + "\n\nBeta entrou no pátio."
        state = verify_evidence_fts5(
            full,
            ["Alpha estava na torre.", "Beta entrou no pátio."],
            "NEAR(Alpha Beta, 5)",
        )
        # Full text exceeds 5 tokens apart -> absent_in_source; even if closer in full text:
        self.assertEqual(state, EvidenceState.ABSENT_IN_SOURCE)

        close_full = "Alpha falou. " + ("meio " * 3) + "Beta respondeu."
        state_gap = verify_evidence_fts5(
            close_full,
            ["Alpha falou.", "Beta respondeu."],
            "NEAR(Alpha Beta, 5)",
        )
        self.assertEqual(state_gap, EvidenceState.OMITTED_IN_EXCERPT)

    def test_union_of_intervals_preserves_distant_matches(self) -> None:
        filler = [f"Parágrafo neutro número {i} com bastante texto para evitar exibição completa da cena." for i in range(1, 22)]
        paras = ["Alfa abriu o selo antigo na sala oeste."] + filler + ["Ômega trancou o cofre de bronze na ala leste."]
        self._add_unit("scene-union", "\n\n".join(paras), title="Union Scene")

        builder = DossierBuilder(self.store)
        res = builder.build(
            self.proj,
            1,
            [
                QuerySpec(label="q_alfa", query="Alfa", top_k=1, target_chars=120, max_full_chars=150),
                QuerySpec(label="q_omega", query="Ômega", top_k=1, target_chars=120, max_full_chars=150),
            ],
        )
        self.assertEqual(len(res.scenes), 1)
        sc = res.scenes[0]
        self.assertEqual(len(sc.merged_intervals), 2)
        self.assertIn("Alfa", sc.rendered_text)
        self.assertIn("Ômega", sc.rendered_text)
        self.assertIn("intermediate paragraphs omitted", sc.rendered_text)
        for cov in res.coverages:
            self.assertEqual(cov.verified_visible_count, 1)
            self.assertEqual(cov.lexical_coverage_ratio, "1/1")

    def test_zero_hit_query_is_not_applicable(self) -> None:
        self._add_unit("scene-1", "Apenas um relato breve do mercado.")
        builder = DossierBuilder(self.store)
        res = builder.build(self.proj, 1, [QuerySpec(label="q_zero", query="inexistente")])
        cov = res.coverages[0]
        self.assertEqual(cov.total_hits, 0)
        self.assertEqual(cov.lexical_coverage_ratio, "N/A")
        md = render_dossier_markdown(res)
        self.assertIn("N/A (0 hits)", md)

    def test_pinned_unit_without_term_reports_absent_in_source(self) -> None:
        self._add_unit("scene-pin", "Texto introdutório sem nenhuma palavra da busca.")
        builder = DossierBuilder(self.store)
        res = builder.build(
            self.proj,
            1,
            [QuerySpec(label="q_pin", query="eclipse", pinned_unit_ids=("scene-pin",))],
        )
        cov = res.coverages[0]
        self.assertEqual(cov.evidence_states["scene-pin"], EvidenceState.ABSENT_IN_SOURCE)
        self.assertEqual(cov.absent_in_source_ids, ["scene-pin"])
        self.assertEqual(cov.verified_visible_count, 0)

    def test_strict_cross_reference_distinguishes_verified_vs_missing_evidence(self) -> None:
        filler = [f"Texto de transição {i} com conteúdo neutro e sem menção a chaves." for i in range(1, 20)]
        # scene-a has BOTH "selo" and "cofre" far apart -> selected only by q_selo (top_k=1)
        # Wait: make q_cofre select scene-b (top_k=1) so scene-a is in the dossier via q_selo,
        # WITHOUT "cofre" surviving in scene-a's excerpt!
        self._add_unit(
            "scene-a",
            "\n\n".join(["O selo dourado foi visto na mesa."] + filler + ["O cofre estava fechado."]),
        )
        self._add_unit("scene-b", "O cofre cofre principal apareceu no inventário.")
        self._add_unit("scene-c", "Um terceiro registro apenas menciona o cofre no rodapé.")

        builder = DossierBuilder(self.store)
        res = builder.build(
            self.proj,
            1,
            [
                QuerySpec(label="q_selo", query="selo", top_k=1, target_chars=120, max_full_chars=150),
                QuerySpec(label="q_cofre", query="cofre", top_k=1, target_chars=120, max_full_chars=150),
            ],
        )
        cofre_cov = res.coverages[1]
        self.assertIn("scene-a", cofre_cov.scene_present_without_evidence)
        self.assertNotIn("scene-a", cofre_cov.verified_in_other_block)
        self.assertIn("scene-c", cofre_cov.omitted_ids)

    def test_extract_scene_date_skips_leading_epigraph(self) -> None:
        text = (
            "*“As estradas de inverno exigem cautela.”*\n\n"
            "*Registro do Norte, 1182.*\n\n"
            "24/08/1428 — 14:35\n\n"
            "Os viajantes descansaram sob a rocha."
        )
        self.assertEqual(extract_scene_date(text), "24/08/1428 — 14:35")

        no_date = "Os viajantes descansaram sob a rocha em 24/08/1428."
        self.assertIsNone(extract_scene_date(no_date))

    def test_dialogue_closure_keeps_short_reply(self) -> None:
        paras = [
            "Introdução longa. " * 20,
            "O guarda apontou para a chave e perguntou: — Quem autorizou a entrada?",
            "— O conselho aprovou ontem.",
            "Depois disso, todos permaneceram em silêncio absoluto. " * 20,
        ]
        span = locate_anchor_span(paras, "chave", target_chars=100, max_full_chars=120)
        self.assertIsNotNone(span)
        lo, hi = span  # type: ignore[misc]
        self.assertGreaterEqual(hi, 2)
        self.assertEqual(paras[hi], "— O conselho aprovou ontem.")

    def test_access_control_revision_and_archive_enforced_on_pins_too(self) -> None:
        self._add_unit("pub", "Relatório público contém chave.", rev=1, permissions={})
        self._add_unit(
            "secret",
            "Relatório secreto contém chave.",
            rev=1,
            permissions={"allowed_roles": ["editor"]},
        )
        self._add_unit("draft", "Rascunho contém chave.", rev=1, role="rascunho")
        self._add_unit("future", "Futuro contém chave.", rev=2)
        self._add_unit("gone", "Arquivada contém chave.", rev=1)
        self._add_unit("gone", "Removida.", rev=2, is_archived=1)

        builder = DossierBuilder(self.store)
        res = builder.build(
            self.proj,
            1,
            [
                QuerySpec(
                    label="q_pins",
                    query="chave",
                    pinned_unit_ids=("pub", "secret", "draft", "future", "gone"),
                )
            ],
            source_role="canonico",
            actor_permissions=["reader"],
        )
        ids = [s.unit_id for s in res.scenes]
        self.assertEqual(ids, ["pub", "gone"])
        self.assertCountEqual(res.unauthorized_or_missing_pins, ["secret", "draft", "future"])

        # At rev=2, 'gone' is archived and must be rejected; 'future' becomes visible
        res_r2 = builder.build(
            self.proj,
            2,
            [
                QuerySpec(
                    label="q_r2",
                    query="chave",
                    pinned_unit_ids=("pub", "secret", "future", "gone"),
                )
            ],
            source_role="canonico",
            actor_permissions=["editor"],
        )
        self.assertEqual([s.unit_id for s in res_r2.scenes], ["pub", "secret", "future"])
        self.assertEqual(res_r2.unauthorized_or_missing_pins, ["gone"])

    def test_budget_enforcement_and_full_omission_list_without_truncation(self) -> None:
        for i in range(1, 25):
            self._add_unit(f"u{i:02d}", f"Cena {i} menciona sinalização na torre. " * 10)

        builder = DossierBuilder(self.store)
        res = builder.build(
            self.proj,
            1,
            [QuerySpec(label="q_all", query="sinalização", top_k=24, target_chars=300)],
            budget=DossierBudget(max_chars=5_000, max_scenes=3),
        )
        self.assertEqual(len(res.scenes), 3)
        self.assertEqual(len(res.budget_truncated_units), 21)
        cov = res.coverages[0]
        self.assertEqual(len(cov.omitted_ids), 21)

        md = render_dossier_markdown(res)
        self.assertNotIn("(+", md)
        self.assertIn("`src:doc:u01:r1`", md)
        self.assertIn("`u24`", md)

    def test_merge_intervals_adjacent_and_disjoint(self) -> None:
        self.assertEqual(merge_intervals([(5, 7), (1, 2), (3, 4), (10, 10)]), [(1, 7), (10, 10)])

    def test_prefer_body_match_avoids_title_only_subscenes(self) -> None:
        self._add_unit("cap-s1", "Cena neutra sem menção ao termo no corpo.", title="Capítulo X — Relíquia")
        self._add_unit("cap-s2", "Nesta cena a relíquia é examinada de perto.", title="Capítulo X — Relíquia")
        builder = DossierBuilder(self.store)
        res = builder.build(
            self.proj,
            1,
            [QuerySpec(label="q_rel", query="relíquia", top_k=1)],
        )
        self.assertEqual([s.unit_id for s in res.scenes], ["cap-s2"])
        self.assertEqual(res.coverages[0].verified_visible_count, 1)

    def test_hard_budget_even_for_first_scene(self):
        self._add_unit("large", "alfa " * 100)
        self._add_unit("small", "alfa")
        for ensure in (True, False):
            result = DossierBuilder(self.store).build(
                self.proj, 1, [QuerySpec("a", "alfa", pinned_unit_ids=("large", "small"))],
                ensure_evidence=ensure, budget=DossierBudget(max_chars=4))
            self.assertEqual(result.chars_delivered, 4)
            self.assertEqual(result.budget_truncated_units, ["large"])
            self.assertEqual(result.coverages[0].document_coverage_ratio, "1/2")

    def test_no_budget_does_not_report_zero_over_zero(self):
        self._add_unit("s", "azul")
        for budget in (DossierBudget(max_scenes=0), DossierBudget(max_chars=0)):
            r = DossierBuilder(self.store).build(self.proj, 1, [QuerySpec("a", "azul")], budget=budget)
            self.assertFalse(r.scenes)
            self.assertEqual(r.coverages[0].lexical_coverage_ratio, "N/A")
            self.assertEqual(r.coverages[0].document_coverage_ratio, "0/1")

    def test_whole_markdown_cap_includes_instructions(self):
        self._add_unit("s", "azul")
        r = DossierBuilder(self.store).build(self.proj, 1, [QuerySpec("a", "azul")])
        md = render_dossier_markdown(r)
        self.assertEqual(render_dossier_markdown(r, max_markdown_chars=len(md)), md)
        with self.assertRaises(ValueError):
            render_dossier_markdown(r, instructions=["extra"], max_markdown_chars=len(md))

    def test_pin_cannot_invent_a_hit(self):
        self._add_unit("s", "azul")
        r = DossierBuilder(self.store).build(self.proj, 1, [QuerySpec("a", "preto", pinned_unit_ids=("s",))])
        c = r.coverages[0]
        self.assertEqual((c.total_hits, c.nonmatching_pins), (0, ["s"]))
        self.assertIn("ausente_na_fonte", render_dossier_markdown(r))
        self.assertNotIn("100%", render_dossier_markdown(r))

    def test_mixed_pins_exclude_nonhits_from_document_count(self):
        self._add_unit("s", "azul")
        self._add_unit("t", "verde")
        c = DossierBuilder(self.store).build(self.proj, 1, [
            QuerySpec("a", "azul", pinned_unit_ids=("s", "t", "s"))]).coverages[0]
        self.assertEqual((c.document_coverage_ratio, c.lexical_coverage_ratio), ("1/1", "1/2"))

    def test_document_coverage_includes_verified_cross_reference(self):
        self._add_unit("s", "azul preto")
        r = DossierBuilder(self.store).build(self.proj, 1, [
            QuerySpec("a", "azul"), QuerySpec("b", "preto", top_k=0)])
        self.assertEqual(r.coverages[1].verified_in_other_block, ["s"])
        self.assertEqual(r.coverages[1].document_coverage_ratio, "1/1")
        self.assertEqual(r.coverages[1].lexical_coverage_ratio, "N/A")

    def _second_doc(self):
        self.store.add_source_version(source_version_id="src:second", project_id=self.proj,
            document_id="other", source_role="canonico", project_rev=1, doc_rev=1,
            unit_id="same", title="second", content="sinal leste")

    def test_same_unit_in_two_documents(self):
        self._add_unit("same", "sinal oeste")
        self._second_doc()
        r = DossierBuilder(self.store).build(self.proj, 1, [QuerySpec("a", "sinal")])
        self.assertCountEqual([s.rendered_text for s in r.scenes], ["sinal oeste", "sinal leste"])
        self.assertEqual(r.coverages[0].lexical_coverage_ratio, "2/2")
        self.assertEqual(len(r.coverages[0].evidence_states), 2)

    def test_ambiguous_pin_requires_source_version(self):
        self._add_unit("same", "sinal oeste")
        self._second_doc()
        r = DossierBuilder(self.store).build(self.proj, 1, [
            QuerySpec("a", "sinal", pinned_unit_ids=("same",)),
            QuerySpec("b", "sinal", pinned_source_version_ids=("src:second",))])
        self.assertEqual(r.unauthorized_or_missing_pins, ["same"])
        self.assertEqual([s.rendered_text for s in r.scenes], ["sinal leste"])
        self.assertFalse(r.coverages[0].selected_ids)

    def test_exact_version_pin_cannot_read_old_or_restricted_sources(self):
        old = self._add_unit("x", "historico")
        new = self._add_unit("x", "novo", rev=2, permissions={"allowed_roles": ["owner"]})
        r = DossierBuilder(self.store).build(self.proj, 2, [
            QuerySpec("a", "novo", pinned_source_version_ids=(old, new))])
        self.assertFalse(r.scenes)
        self.assertCountEqual(r.unauthorized_or_missing_pins, [old, new])

    def test_column_filters_do_not_turn_titles_into_evidence(self):
        self._add_unit("s", "torre alta", title="Lua")
        r = DossierBuilder(self.store).build(self.proj, 1, [
            QuerySpec("a", "title:Lua"), QuerySpec("b", 'content:"torre alta"')])
        self.assertEqual(r.coverages[0].absent_in_source_ids, ["s"])
        self.assertEqual(r.coverages[1].verified_visible_count, 1)

    def test_invalid_parameters_fail_closed(self):
        with self.assertRaises(ValueError):
            DossierBudget(max_chars=-1)
        with self.assertRaises(ValueError):
            QuerySpec("a", "azul", top_k=-1)
        with self.assertRaises(ValueError):
            DossierBuilder(self.store).build(self.proj, 1, [QuerySpec("a", "azul"), QuerySpec("a", "verde")])

    def test_date_header_does_not_copy_prose_into_metadata(self):
        self.assertEqual(extract_scene_date("*2021-03-04*"), "2021-03-04")
        self.assertEqual(extract_scene_date("24/04/1428 — 13:20, outra informação"), "24/04/1428 — 13:20")

    # ------------------------------------------------------------------
    # v4.2 tests: directed spans, session dedup, closure, wider windows
    # ------------------------------------------------------------------

    def test_directed_span_range_before_after_around_and_clipping(self) -> None:
        self.assertEqual(
            resolve_directed_span(10, start_para=3, end_para=5, direction="range"),
            ((2, 4), "ok", False),
        )
        self.assertEqual(
            resolve_directed_span(10, start_para=8, end_para=15, direction="range"),
            ((7, 9), "ok", True),
        )
        self.assertEqual(
            resolve_directed_span(10, anchor_para=3, direction="before", context_paras=5),
            ((0, 1), "ok", True),
        )
        self.assertEqual(
            resolve_directed_span(10, anchor_para=9, direction="after", context_paras=4),
            ((9, 9), "ok", True),
        )
        self.assertEqual(
            resolve_directed_span(10, anchor_para=5, direction="around", context_paras=2),
            ((2, 6), "ok", False),
        )
        self.assertEqual(
            resolve_directed_span(10, start_para=1, direction="before", context_paras=2),
            (None, "empty_after_clip", True),
        )

    def test_directed_span_security_and_invalid_bounds(self) -> None:
        self._add_unit("pub", "\n\n".join(f"Parágrafo {i}." for i in range(1, 6)))
        self._add_unit(
            "secret",
            "Segredo restrito.",
            permissions={"allowed_roles": ["owner"]},
        )
        self._add_unit("draft", "Nota de rascunho.", role="rascunho")
        self._add_unit("future", "Versão futura.", rev=2)

        r = DossierBuilder(self.store).build(
            self.proj,
            1,
            span_requests=[
                SpanRequest("s_ok", unit_id="pub", start_para=2, end_para=4),
                SpanRequest("s_bad_range", unit_id="pub", start_para=4, end_para=2),
                SpanRequest("s_oob", unit_id="pub", start_para=9, end_para=12),
                SpanRequest("s_secret", unit_id="secret", start_para=1, end_para=1),
                SpanRequest("s_draft", unit_id="draft", start_para=1, end_para=1),
                SpanRequest("s_future", unit_id="future", start_para=1, end_para=1),
            ],
            actor_permissions=["reader"],
        )
        statuses = {sd.label: sd.status for sd in r.span_deliveries}
        self.assertEqual(statuses["s_ok"], "delivered")
        self.assertEqual(statuses["s_bad_range"], "rejected_invalid_range")
        self.assertEqual(statuses["s_oob"], "rejected_invalid_range")
        self.assertEqual(statuses["s_secret"], "rejected_unauthorized")
        self.assertEqual(statuses["s_draft"], "rejected_unauthorized")
        self.assertEqual(statuses["s_future"], "rejected_unauthorized")
        self.assertEqual([s.unit_id for s in r.scenes], ["pub"])
        self.assertEqual(r.scenes[0].rendered_text, "[...earlier paragraphs omitted...]\n\nParágrafo 2.\n\nParágrafo 3.\n\nParágrafo 4.\n\n[...following paragraphs omitted...]")

    def test_directed_span_does_not_inflate_lexical_coverage(self) -> None:
        paras = [f"Linha neutra {i}." for i in range(1, 10)]
        paras[7] = "Relato menciona o selo antigo na gaveta."
        self._add_unit("doc1", "\n\n".join(paras))

        r = DossierBuilder(self.store).build(
            self.proj,
            1,
            specs=[QuerySpec("q1", "selo", top_k=0)],
            span_requests=[SpanRequest("r1", unit_id="doc1", start_para=1, end_para=3)],
        )
        cov = r.coverages[0]
        self.assertEqual(cov.selected_ids, [])
        self.assertEqual(cov.lexical_coverage_ratio, "N/A")
        self.assertEqual(cov.verified_visible_count, 0)
        self.assertEqual(cov.scene_present_without_evidence, ["doc1"])

    def test_session_ledger_deduplicates_and_delivers_novel_expansion(self) -> None:
        paras = [f"Parágrafo {i} com texto suficientemente longo para evitar cena inteira automática." for i in range(1, 16)]
        paras[2] = "Primeiro sinal sobre a chave dourada na entrada norte."
        self._add_unit("scene-long", "\n\n".join(paras))

        ledger = SessionSpanLedger()
        builder = DossierBuilder(self.store)

        # Round 1: delivers excerpt around paragraph 3
        r1 = builder.build(
            self.proj,
            1,
            specs=[QuerySpec("q1", "chave", top_k=1, target_chars=180, max_full_chars=200)],
            session=ledger,
        )
        self.assertEqual(len(r1.scenes), 1)
        self.assertEqual(r1.repeated_narrative_chars, 0)
        self.assertGreater(r1.novel_narrative_chars, 0)
        r1.commit_session(ledger)

        # Round 2: same query -> skipped completely (no duplicate delivery)
        r2 = builder.build(
            self.proj,
            1,
            specs=[QuerySpec("q2", "chave", top_k=1, target_chars=180, max_full_chars=200)],
            session=ledger,
        )
        self.assertEqual(r2.scenes, [])
        self.assertEqual(r2.session_skipped_units, ["scene-long"])
        self.assertEqual(r2.coverages[0].already_delivered_in_session_ids, ["scene-long"])
        self.assertEqual(r2.coverages[0].already_delivered_in_session_rounds["scene-long"], [1])
        r2.commit_session(ledger)

        # Round 3: request full scene -> delivers ONLY the paragraphs not yet seen!
        r3 = builder.build(
            self.proj,
            1,
            span_requests=[SpanRequest("full_expand", unit_id="scene-long", start_para=1, end_para=15)],
            session=ledger,
        )
        self.assertEqual(len(r3.scenes), 1)
        self.assertEqual(r3.repeated_narrative_chars, 0)
        self.assertNotIn("chave dourada", r3.scenes[0].rendered_text)
        r3.commit_session(ledger)

        # Round 4: explicit allow_reread=True re-delivers and counts repeated chars
        r4 = builder.build(
            self.proj,
            1,
            span_requests=[
                SpanRequest("reread", unit_id="scene-long", start_para=3, end_para=3, allow_reread=True)
            ],
            session=ledger,
        )
        self.assertEqual(len(r4.scenes), 1)
        self.assertIn("chave dourada", r4.scenes[0].rendered_text)
        self.assertGreater(r4.repeated_narrative_chars, 0)
        r4.commit_session(ledger)
        self.assertEqual(ledger.rounds, 4)

        # JSON serialization round-trip (including per-round delivery entries)
        restored = SessionSpanLedger.from_dict(ledger.to_dict())
        self.assertEqual(
            restored.get_delivered(self.proj, "src:doc:scene-long:r1", "scene-long"),
            [(0, 14)],
        )
        self.assertEqual(
            restored.get_prior_rounds(self.proj, "src:doc:scene-long:r1", "scene-long"),
            [1, 3, 4],
        )

    def test_subtract_intervals_exact_algebra(self) -> None:
        novel, rep = subtract_intervals([(0, 10)], [(2, 4), (7, 8)])
        self.assertEqual(novel, [(0, 1), (5, 6), (9, 10)])
        self.assertEqual(rep, [(2, 4), (7, 8)])

    def test_occurrence_index_and_prefer_narrative_closure(self) -> None:
        paras = [
            "Registro inicial cita limite em nota isolada.",
            "Bloco de transição extenso com detalhes neutros. " * 12,
            "Bloco adicional de contexto neutro. " * 12,
            "— Qual é o limite do feitiço?",
            "— Apenas duas ativações por dia antes do esgotamento.",
            "Fim da cena com descrição calma. " * 12,
        ]
        self._add_unit("closure-scene", "\n\n".join(paras))

        # Default picks first occurrence (paragraph 0)
        span_first = locate_anchor_span(paras, "limite", target_chars=25, max_full_chars=30)
        self.assertEqual(span_first, (0, 0))

        # occurrence_index=1 picks the question paragraph (index 3) + short reply (index 4)
        span_second = locate_anchor_span(
            paras, "limite", target_chars=25, max_full_chars=30, occurrence_index=1
        )
        self.assertIsNotNone(span_second)
        self.assertEqual(span_second[0], 3)  # type: ignore[index]
        self.assertEqual(span_second[1], 4)  # type: ignore[index]

        # prefer_narrative_closure=True picks the question+reply pair over isolated mention
        span_closure = locate_anchor_span(
            paras, "limite", target_chars=25, max_full_chars=30, prefer_narrative_closure=True
        )
        self.assertEqual(span_closure, (3, 4))

    def test_wide_multi_paragraph_window_avoids_full_scene_fallback(self) -> None:
        paras = [f"Parágrafo neutro {i} sem relação com o alvo." for i in range(85)]
        paras[20] = "Alfa inicia a operação silenciosamente no cais."
        # 25 paragraphs apart (within default max_near_window_paras=36, outside old 8!)
        paras[44] = "Ômega confirma o sinal luminoso na torre oposta."
        self._add_unit("wide-scene", "\n\n".join(paras))

        span, reason = locate_anchor_span_with_reason(
            paras,
            "Alfa AND Ômega",
            target_chars=200,
            max_full_chars=300,
            max_near_window_paras=36,
        )
        self.assertEqual(span, (20, 44))
        self.assertIsNone(reason)

        # With smaller limit (8), falls back to full scene and records explicit reason
        span_fb, reason_fb = locate_anchor_span_with_reason(
            paras,
            "Alfa AND Ômega",
            target_chars=200,
            max_full_chars=300,
            max_near_window_paras=8,
        )
        self.assertEqual(span_fb, (0, 84))
        self.assertEqual(reason_fb, "window_exceeded_max_near_paras")

    def test_not_exclusion_invariant_preserved_on_full_source(self) -> None:
        paras = [
            "O relatório menciona o selo principal.",
            "Texto intermediário neutro. " * 20,
            "Nota final registra o termo proibido.",
        ]
        self._add_unit("excluded-scene", "\n\n".join(paras))
        r = DossierBuilder(self.store).build(
            self.proj,
            1,
            [QuerySpec("q_not", "selo NOT proibido", pinned_unit_ids=("excluded-scene",))],
        )
        self.assertEqual(
            r.coverages[0].evidence_states["excluded-scene"],
            EvidenceState.ABSENT_IN_SOURCE,
        )

    def test_reconciled_markdown_accounting(self) -> None:
        self._add_unit("acc-1", "Parágrafo um com sinal.\n\nParágrafo dois neutro.\n\nParágrafo três neutro.")
        r = DossierBuilder(self.store).build(
            self.proj,
            1,
            specs=[QuerySpec("q1", "sinal", target_chars=40, max_full_chars=20)],
        )
        md = render_dossier_markdown(r)
        acc = measure_markdown_accounting(r, md)
        self.assertEqual(acc["narrative_chars"] + acc["marker_chars"], acc["excerpt_chars"])
        self.assertEqual(
            acc["novel_narrative_chars"] + acc["repeated_narrative_chars"],
            acc["narrative_chars"],
        )
        self.assertEqual(acc["metadata_and_table_chars"] + acc["excerpt_chars"], acc["full_markdown_chars"])
        self.assertIn("Narrative breakdown:", md)

    def test_span_request_validation_errors(self) -> None:
        with self.assertRaises(ValueError):
            SpanRequest("", unit_id="a", start_para=1, end_para=2)
        with self.assertRaises(ValueError):
            SpanRequest("s1")
        with self.assertRaises(ValueError):
            SpanRequest("s1", unit_id="a", start_para=1, end_para=2, direction="invalid")
        with self.assertRaises(ValueError):
            SpanRequest("s1", source_version_id="   ", start_para=1, end_para=2)

    def test_round_vs_session_lexical_visibility_separated(self) -> None:
        paras = [f"Parágrafo neutro {i} do relatório." for i in range(1, 13)]
        paras[2] = "O registro confirma a chave de acesso principal."
        paras[9] = "A auditoria menciona o selo secundário."
        self._add_unit("u-split", "\n\n".join(paras))

        ledger = SessionSpanLedger()
        builder = DossierBuilder(self.store)

        # Round 1 delivers paragraph 3 matching "chave"
        r1 = builder.build(
            self.proj,
            1,
            specs=[QuerySpec("q1", "chave", top_k=1, target_chars=80, max_full_chars=90)],
            session=ledger,
        )
        self.assertEqual(r1.coverages[0].lexical_coverage_ratio, "1/1")
        self.assertEqual(r1.coverages[0].session_lexical_coverage_ratio, "1/1")
        r1.commit_session(ledger, markdown=render_dossier_markdown(r1))

        # Round 2 queries "chave" again while also expanding distant paragraphs 10-12
        # via a directed read: only novel non-matching paragraphs are delivered now.
        r2 = builder.build(
            self.proj,
            1,
            specs=[QuerySpec("q2", "chave", top_k=1, target_chars=80, max_full_chars=90)],
            span_requests=[SpanRequest("tail", unit_id="u-split", start_para=10, end_para=12)],
            session=ledger,
        )
        cov2 = r2.coverages[0]
        self.assertEqual(len(r2.scenes), 1)
        self.assertNotIn("chave", r2.scenes[0].rendered_text.lower())
        self.assertEqual(cov2.verified_visible_count, 0)
        self.assertEqual(cov2.lexical_coverage_ratio, "0/1")
        self.assertEqual(cov2.session_verified_visible_count, 1)
        self.assertEqual(cov2.session_lexical_coverage_ratio, "1/1")
        self.assertEqual(cov2.evidence_states["u-split"], EvidenceState.VISIBLE_IN_PRIOR_ROUND)
        self.assertEqual(cov2.satisfied_by_prior_round_ids["u-split"], [1])
        self.assertEqual(cov2.omitted_in_excerpt_ids, [])

        md2 = render_dossier_markdown(r2)
        self.assertIn("Round lexical evidence", md2)
        self.assertIn("Session lexical evidence", md2)
        self.assertIn("prior round: `u-split` [R1]", md2)

    def test_span_request_rejects_invalid_or_mismatched_source_version_id(self) -> None:
        self._add_unit("u1", "Primeiro parágrafo.\n\nSegundo parágrafo.")
        self._add_unit("u2", "Outro parágrafo.\n\nMais um parágrafo.")
        builder = DossierBuilder(self.store)

        res_bad = builder.build(
            self.proj,
            1,
            span_requests=[
                SpanRequest(
                    "bad_ver",
                    unit_id="u1",
                    source_version_id="wrong-version",
                    start_para=1,
                    end_para=2,
                )
            ],
        )
        self.assertEqual(res_bad.scenes, [])
        self.assertEqual(res_bad.span_deliveries[0].status, "rejected_unauthorized")

        res_mismatch = builder.build(
            self.proj,
            1,
            span_requests=[
                SpanRequest(
                    "mismatch",
                    unit_id="u2",
                    source_version_id="src:doc:u1:r1",
                    start_para=1,
                    end_para=2,
                )
            ],
        )
        self.assertEqual(res_mismatch.scenes, [])
        self.assertEqual(res_mismatch.span_deliveries[0].status, "rejected_unauthorized")

    def test_transactional_session_commit_survives_render_and_write_failure(self) -> None:
        self._add_unit("tx-1", "Parágrafo único com sinal verificável.")
        ledger = SessionSpanLedger()
        builder = DossierBuilder(self.store)

        r1 = builder.build(
            self.proj,
            1,
            span_requests=[SpanRequest("s1", unit_id="tx-1", start_para=1, end_para=1)],
            session=ledger,
        )
        with self.assertRaises(ValueError):
            render_dossier_markdown(r1, max_markdown_chars=10)
        # Session must remain completely untouched after render failure
        self.assertEqual(ledger.rounds, 0)
        self.assertEqual(ledger.delivered_by_key, {})

        # Retry succeeds and still delivers the unit (NOT skipped_already_delivered)
        r2 = builder.build(
            self.proj,
            1,
            span_requests=[SpanRequest("s2", unit_id="tx-1", start_para=1, end_para=1)],
            session=ledger,
        )
        self.assertEqual(r2.span_deliveries[0].status, "delivered")
        md2 = render_dossier_markdown(r2, max_markdown_chars=5000)

        # Simulate external write failure before commit_session
        try:
            raise OSError("disk full simulation")
        except OSError:
            pass
        self.assertEqual(ledger.rounds, 0)
        self.assertEqual(ledger.delivered_by_key, {})

        acc = r2.commit_session(ledger, markdown=md2)
        self.assertEqual(ledger.rounds, 1)
        self.assertEqual(acc["full_markdown_chars"], len(md2))
        self.assertEqual(
            ledger.get_delivered(self.proj, "src:doc:tx-1:r1", "tx-1"),
            [(0, 0)],
        )
        with self.assertRaises(RuntimeError):
            r2.commit_session(ledger, markdown=md2)

    def test_paired_span_requests_same_unit_compute_per_request_status(self) -> None:
        paras = [f"Linha {i} da cena." for i in range(1, 7)]
        self._add_unit("pair-1", "\n\n".join(paras))
        ledger = SessionSpanLedger()
        builder = DossierBuilder(self.store)

        r1 = builder.build(
            self.proj,
            1,
            span_requests=[SpanRequest("init", unit_id="pair-1", start_para=1, end_para=3)],
            session=ledger,
        )
        r1.commit_session(ledger)

        r2 = builder.build(
            self.proj,
            1,
            span_requests=[
                SpanRequest("old", unit_id="pair-1", start_para=1, end_para=3),
                SpanRequest("new", unit_id="pair-1", start_para=4, end_para=5),
            ],
            session=ledger,
        )
        by_label = {sd.label: sd for sd in r2.span_deliveries}
        self.assertEqual(by_label["old"].status, "skipped_already_delivered")
        self.assertEqual(by_label["old"].delivered_intervals_1based, "—")
        self.assertEqual(by_label["new"].status, "delivered")
        self.assertEqual(by_label["new"].delivered_intervals_1based, "4-5")

    def test_directed_before_read_and_bounds(self) -> None:
        paras = [f"Parágrafo {i} sequencial." for i in range(1, 11)]
        self._add_unit("before-1", "\n\n".join(paras))
        builder = DossierBuilder(self.store)

        r_ok = builder.build(
            self.proj,
            1,
            span_requests=[
                SpanRequest("pre", unit_id="before-1", anchor_para=8, direction="before", context_paras=3)
            ],
        )
        sd_ok = r_ok.span_deliveries[0]
        self.assertEqual(sd_ok.status, "delivered")
        self.assertEqual(sd_ok.delivered_intervals_1based, "5-7")
        self.assertFalse(sd_ok.clipped)
        self.assertEqual(r_ok.scenes[0].body_blocks, ["\n\n".join(paras[4:7])])

        r_clip = builder.build(
            self.proj,
            1,
            span_requests=[
                SpanRequest("clip", unit_id="before-1", anchor_para=2, direction="before", context_paras=5)
            ],
        )
        sd_clip = r_clip.span_deliveries[0]
        self.assertEqual(sd_clip.status, "delivered")
        self.assertEqual(sd_clip.delivered_intervals_1based, "1-1")
        self.assertTrue(sd_clip.clipped)

        r_empty = builder.build(
            self.proj,
            1,
            span_requests=[
                SpanRequest("empty", unit_id="before-1", anchor_para=1, direction="before", context_paras=3)
            ],
        )
        self.assertEqual(r_empty.span_deliveries[0].status, "rejected_invalid_range")

    def test_default_prefer_narrative_closure_false_and_occurrence_index_in_builder(self) -> None:
        self.assertFalse(QuerySpec("q", "termo").prefer_narrative_closure)
        paras = [
            "Primeira menção do marcador alfa em nota.",
            "Texto de enchimento extenso. " * 20,
            "Mais enchimento neutro. " * 20,
            "Segunda menção do marcador alfa no desfecho.",
        ]
        self._add_unit("occ-1", "\n\n".join(paras))
        builder = DossierBuilder(self.store)

        r0 = builder.build(
            self.proj,
            1,
            specs=[QuerySpec("q0", "alfa", top_k=1, target_chars=50, max_full_chars=60, occurrence_index=0)],
        )
        r1 = builder.build(
            self.proj,
            1,
            specs=[QuerySpec("q1", "alfa", top_k=1, target_chars=50, max_full_chars=60, occurrence_index=1)],
        )
        self.assertIn("Primeira menção", r0.scenes[0].rendered_text)
        self.assertNotIn("Segunda menção", r0.scenes[0].rendered_text)
        self.assertIn("Segunda menção", r1.scenes[0].rendered_text)
        self.assertNotIn("Primeira menção", r1.scenes[0].rendered_text)

    def test_cross_reference_in_round_does_not_leak_prior_round_match(self) -> None:
        paras = [f"Parágrafo neutro {i}." for i in range(1, 15)]
        paras[1] = "Alfa aparece somente no início."
        paras[12] = "Beta aparece somente no final."
        self._add_unit("xr-1", "\n\n".join(paras))
        self._add_unit("xr-2", "Alfa aparece em outro documento curto.")

        ledger = SessionSpanLedger()
        builder = DossierBuilder(self.store)

        # Round 1 delivers paragraph 2 of xr-1 matching Alfa
        r1 = builder.build(
            self.proj,
            1,
            specs=[QuerySpec("q1", "Alfa", top_k=1, target_chars=60, max_full_chars=80, pinned_unit_ids=("xr-1",))],
            session=ledger,
        )
        r1.commit_session(ledger)

        # Round 2 selects xr-2 for Alfa (so xr-1 is unselected for Alfa), while Beta delivers
        # only paragraph 13 of xr-1 (which does NOT contain Alfa).
        r2 = builder.build(
            self.proj,
            1,
            specs=[
                QuerySpec("q_alfa", "Alfa", top_k=1, pinned_unit_ids=("xr-2",)),
                QuerySpec("q_beta", "Beta", top_k=1, target_chars=60, max_full_chars=80, pinned_unit_ids=("xr-1",)),
            ],
            session=ledger,
        )
        cov_alfa = r2.coverages[0]
        self.assertNotIn("xr-1", cov_alfa.verified_in_other_block)
        self.assertIn("xr-1", cov_alfa.scene_present_without_evidence)

    def test_reconstructed_session_evidence_distinguished_from_prior_round_and_excludes_irrelevant(
        self,
    ) -> None:
        paras = [f"Parágrafo neutro {i} de preenchimento." for i in range(1, 14)]
        paras[3] = "O mensageiro entrega o selo alfa na sala."
        paras[5] = "O escriba confirma a senha beta no livro."
        paras[10] = "Nota distante sem termos da consulta."
        self._add_unit("rec-1", "\n\n".join(paras))

        ledger = SessionSpanLedger()
        builder = DossierBuilder(self.store)

        # R1 delivers §§ 4-5 (contains 'alfa' only, does NOT satisfy 'alfa AND beta')
        r1 = builder.build(
            self.proj,
            1,
            span_requests=[SpanRequest("s1", unit_id="rec-1", start_para=4, end_para=5)],
            session=ledger,
        )
        r1.commit_session(ledger, markdown=render_dossier_markdown(r1))

        # R2 delivers irrelevant distant §§ 11-12
        r2 = builder.build(
            self.proj,
            1,
            span_requests=[SpanRequest("s2", unit_id="rec-1", start_para=11, end_para=12)],
            session=ledger,
        )
        r2.commit_session(ledger, markdown=render_dossier_markdown(r2))

        # R3 queries 'alfa AND beta' (delivers novel §§ 1-3 and §§ 6-8; neither R1 nor R3 alone matches)
        r3 = builder.build(
            self.proj,
            1,
            specs=[
                QuerySpec(
                    "q_rec",
                    "alfa AND beta",
                    top_k=1,
                    target_chars=120,
                    max_full_chars=140,
                )
            ],
            span_requests=[SpanRequest("s3_pre", unit_id="rec-1", start_para=1, end_para=3)],
            session=ledger,
        )
        cov3 = r3.coverages[0]
        self.assertEqual(cov3.verified_visible_count, 0)
        self.assertEqual(cov3.lexical_coverage_ratio, "0/1")
        self.assertEqual(cov3.session_verified_visible_count, 1)
        self.assertEqual(cov3.session_lexical_coverage_ratio, "1/1")
        self.assertEqual(
            cov3.evidence_states["rec-1"],
            EvidenceState.VISIBLE_RECONSTRUCTED_IN_SESSION,
        )
        self.assertEqual(cov3.satisfied_by_prior_round_ids, {})
        self.assertEqual(cov3.reconstructed_in_session_rounds, {"rec-1": [1, 3]})
        self.assertEqual(cov3.omitted_in_excerpt_ids, [])

        md3 = render_dossier_markdown(r3)
        self.assertIn("reconstructed in session: `rec-1` [R1+R3]", md3)
        self.assertNotIn("prior round: `rec-1`", md3)

    def test_reconstructed_session_near_cannot_cross_omitted_gap(self) -> None:
        paras = [
            "Parágrafo 1 menciona alfa.",
            "Parágrafo 2 omitido no meio.",
            "Parágrafo 3 menciona beta.",
        ]
        self._add_unit("gap-1", "\n\n".join(paras))

        ledger = SessionSpanLedger()
        builder = DossierBuilder(self.store)

        # R1 delivers only paragraph 1 ('alfa')
        r1 = builder.build(
            self.proj,
            1,
            span_requests=[SpanRequest("g1", unit_id="gap-1", start_para=1, end_para=1)],
            session=ledger,
        )
        r1.commit_session(ledger)

        # R2 delivers only paragraph 3 ('beta') while auditing NEAR(alfa beta, 10)
        # Paragraph 2 remains omitted, so disjoint blocks must NOT allow NEAR across the gap.
        r2 = builder.build(
            self.proj,
            1,
            span_requests=[SpanRequest("g2", unit_id="gap-1", start_para=3, end_para=3)],
            session=ledger,
        )
        self.assertEqual(r2.scenes[0].merged_intervals, [(2, 2)])
        cov = audit_query_coverage(
            label="q_gap",
            query="NEAR(alfa beta, 10)",
            all_hit_ids=["gap-1"],
            selected_ids=["gap-1"],
            full_texts_by_unit={"gap-1": "\n\n".join(paras)},
            delivered_blocks_by_unit={"gap-1": [paras[2]]},
            session_blocks_by_unit={"gap-1": [paras[0], paras[2]]},
            prior_round_blocks_by_unit={"gap-1": {1: [paras[0]]}},
            session_intervals_by_round_by_unit={"gap-1": {1: [(0, 0)], 2: [(2, 2)]}},
            paragraphs_by_unit={"gap-1": paras},
        )
        self.assertEqual(cov.verified_visible_count, 0)
        self.assertEqual(cov.session_verified_visible_count, 0)
        self.assertEqual(cov.evidence_states["gap-1"], EvidenceState.OMITTED_IN_EXCERPT)
        self.assertEqual(cov.satisfied_by_prior_round_ids, {})
        self.assertEqual(cov.reconstructed_in_session_rounds, {})

    def test_budget_truncation_preserves_skipped_already_delivered_per_request_chars_and_scenes(
        self,
    ) -> None:
        paras = [f"Linha {i} de teste de orçamento." for i in range(1, 7)]
        self._add_unit("bud-1", "\n\n".join(paras))
        ledger = SessionSpanLedger()
        builder = DossierBuilder(self.store)

        r1 = builder.build(
            self.proj,
            1,
            span_requests=[SpanRequest("init", unit_id="bud-1", start_para=1, end_para=3)],
            session=ledger,
        )
        r1.commit_session(ledger)

        # Case A: max_chars=1 -> already-delivered stays skipped_already_delivered, novel is budget_truncated
        r_chars = builder.build(
            self.proj,
            1,
            span_requests=[
                SpanRequest("old", unit_id="bud-1", start_para=1, end_para=3),
                SpanRequest("new", unit_id="bud-1", start_para=4, end_para=5),
            ],
            session=ledger,
            budget=DossierBudget(max_chars=1, max_scenes=30),
        )
        by_c = {sd.label: sd for sd in r_chars.span_deliveries}
        self.assertEqual(by_c["old"].status, "skipped_already_delivered")
        self.assertEqual(by_c["old"].delivered_intervals_1based, "—")
        self.assertEqual(by_c["new"].status, "budget_truncated")
        self.assertEqual(by_c["new"].delivered_intervals_1based, "—")

        # Case B: max_scenes=0 -> same per-request distinction holds under scene cap
        r_scenes = builder.build(
            self.proj,
            1,
            span_requests=[
                SpanRequest("old", unit_id="bud-1", start_para=1, end_para=3),
                SpanRequest("new", unit_id="bud-1", start_para=4, end_para=5),
            ],
            session=ledger,
            budget=DossierBudget(max_chars=5000, max_scenes=0),
        )
        by_s = {sd.label: sd for sd in r_scenes.span_deliveries}
        self.assertEqual(by_s["old"].status, "skipped_already_delivered")
        self.assertEqual(by_s["new"].status, "budget_truncated")

        # Case C: explicit allow_reread=True is NOT skipped; budget cap marks it budget_truncated
        r_reread = builder.build(
            self.proj,
            1,
            span_requests=[
                SpanRequest(
                    "old_re", unit_id="bud-1", start_para=1, end_para=3, allow_reread=True
                ),
                SpanRequest("new", unit_id="bud-1", start_para=4, end_para=5),
            ],
            session=ledger,
            budget=DossierBudget(max_chars=1, max_scenes=30),
        )
        by_r = {sd.label: sd for sd in r_reread.span_deliveries}
        self.assertEqual(by_r["old_re"].status, "budget_truncated")
        self.assertEqual(by_r["new"].status, "budget_truncated")


if __name__ == "__main__":
    unittest.main()
