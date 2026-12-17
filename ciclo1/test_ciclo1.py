"""Suíte determinística do Passo 1 — Ciclo 1 (Casos 4, 5, 9 e invariantes)."""

from __future__ import annotations

import json
import unittest

from engine import MemoryStore, StaleEvidenceError, _normalize_hash


class TestCiclo1MemoryStore(unittest.TestCase):
    def setUp(self) -> None:
        self.store = MemoryStore(":memory:")
        self.proj = "romance-01"

    def tearDown(self) -> None:
        self.store.close()

    # ------------------------------------------------------------------
    # Helper para montar o cenário base do Caso 9 até a Rev 2
    # ------------------------------------------------------------------

    def _setup_king_case_through_rev2(self) -> None:
        # Rev 1: Cap. 4 (O jantar do rei)
        cap04_text = (
            "O criado contou o ocorrido antes da ceia. "
            "À mesa, Sua Majestade pediu ao criado que lhe cortasse a carne. "
            "Manteve as mãos sob a toalha durante todo o banquete."
        )
        self.store.add_source_version(
            "src:manuscrito:cap04-jantar:r1",
            self.proj,
            "manuscrito",
            "canonico",
            project_rev=1,
            doc_rev=1,
            unit_id="cap04-jantar",
            title="Capítulo 4",
            content=cap04_text,
            entities_hint=["ENT-REI", "ENT-CRIADO"],
        )

        # Entidades e observação
        self.store.add_record(
            "rec:ENT-REI",
            self.proj,
            project_rev=1,
            tipo="entidade",
            content={"nome": "Sua Majestade"},
        )
        self.store.add_record(
            "rec:ENT-CRIADO",
            self.proj,
            project_rev=1,
            tipo="entidade",
            content={"nome": "Criado"},
        )
        self.store.add_record(
            "rec:OBS-001",
            self.proj,
            project_rev=1,
            tipo="observacao",
            content={
                "resumo": "À mesa, Sua Majestade pediu ao criado que lhe cortasse a carne e manteve as mãos sob a toalha."
            },
            temperatura="fria",
            certeza="confirmada",
            natureza="ficcional",
        )
        quote = "À mesa, Sua Majestade pediu ao criado que lhe cortasse a carne. Manteve as mãos sob a toalha"
        self.store.add_anchor(
            "anc:ANC-001",
            self.proj,
            "rec:OBS-001",
            record_rev=1,
            source_version_id="src:manuscrito:cap04-jantar:r1",
            project_rev=1,
            quote_exact=quote,
            prefix_context="antes da ceia. ",
            suffix_context=" durante todo o banquete.",
        )

        # Participações distintas: agente (Rei) vs falante (Criado)
        self.store.add_relation(
            "rel:REL-PART-001",
            self.proj,
            origem="rec:OBS-001",
            destino="rec:ENT-REI",
            tipo="participante",
            papel="agente",
            estado="confirmada",
            project_rev=1,
        )
        self.store.add_relation(
            "rel:REL-PART-002",
            self.proj,
            origem="rec:OBS-001",
            destino="rec:ENT-CRIADO",
            tipo="participante",
            papel="falante",
            estado="confirmada",
            project_rev=1,
        )

        # Rev 2: Cap. 28 revela a marca na palma do impostor
        cap28_text = "O impostor trazia na palma direita a marca do ferreiro."
        self.store.add_source_version(
            "src:manuscrito:cap28-marca:r2",
            self.proj,
            "manuscrito",
            "canonico",
            project_rev=2,
            doc_rev=1,
            unit_id="cap28-marca",
            title="Capítulo 28",
            content=cap28_text,
            entities_hint=["ENT-IMPOSTOR"],
        )
        self.store.add_record(
            "rec:EVT-028",
            self.proj,
            project_rev=2,
            tipo="evento",
            content={"resumo": "O impostor trazia na palma direita a marca do ferreiro."},
            escopo_temporal={"ocorreu_em": "cap28", "revelado_leitor_em": "cap28"},
        )
        self.store.add_anchor(
            "anc:ANC-028",
            self.proj,
            "rec:EVT-028",
            record_rev=1,
            source_version_id="src:manuscrito:cap28-marca:r2",
            project_rev=2,
            quote_exact=cap28_text,
        )

        # Hipótese REL-001 e suas premissas explícitas
        self.store.add_relation(
            "rel:REL-001",
            self.proj,
            origem="rec:OBS-001",
            destino="rec:EVT-028",
            tipo="possivel_prenuncio",
            estado="proposta",
            project_rev=2,
            evidencias_favoraveis=["anc:ANC-001", "anc:ANC-028"],
        )
        self.store.add_relation(
            "rel:DEP-REL001-PART001",
            self.proj,
            origem="rel:REL-001",
            destino="rel:REL-PART-001",
            tipo="depende_de",
            estado="confirmada",
            project_rev=2,
        )
        self.store.add_relation(
            "rel:DEP-REL001-ANC001",
            self.proj,
            origem="rel:REL-001",
            destino="anc:ANC-001",
            tipo="depende_de",
            estado="confirmada",
            project_rev=2,
        )

        # DEC-001: explorar ligação em revisão futura (depende de REL-001)
        self.store.record_decision(
            "dec:DEC-001",
            self.proj,
            target_id="rel:REL-001",
            actor="autor",
            project_rev=2,
            action="explorar_em_revisao_futura",
            scope="canonico",
            rationale="Explorar ligação entre o gesto de esconder as mãos e a marca.",
            examined_versions={
                "anchors": ["anc:ANC-001", "anc:ANC-028"],
                "source_hashes": {
                    "src:manuscrito:cap04-jantar:r1": _normalize_hash(cap04_text)
                },
            },
            new_target_state="aceita_para_exploracao",
        )

        # DEC-002: decisão de controle (preservar redação, depende apenas de OBS-001)
        self.store.record_decision(
            "dec:DEC-002",
            self.proj,
            target_id="rec:OBS-001",
            actor="autor",
            project_rev=2,
            action="preservar_redacao",
            scope="canonico",
            rationale="Manter a frase exata sobre as mãos sob a toalha.",
            examined_versions={"anchors": ["anc:ANC-001"]},
        )

    # ------------------------------------------------------------------
    # Testes 1 a 4: integridade básica, ciclo, FTS5
    # ------------------------------------------------------------------

    def test_rejects_missing_typed_reference(self) -> None:
        self.store.add_record(
            "rec:OBS-1",
            self.proj,
            project_rev=1,
            tipo="observacao",
            content={"resumo": "Observação"},
        )
        with self.assertRaises(ValueError):
            self.store.add_relation(
                "rel:BAD-1",
                self.proj,
                origem="rec:OBS-1",
                destino="rec:INEXISTENTE",
                tipo="depende_de",
                estado="confirmada",
                project_rev=1,
            )

    def test_reject_and_undo_preserves_observation_and_checks_source_change(self) -> None:
        txt_r1 = "Y lança um olhar de soslaio a X durante o juramento."
        self.store.add_source_version(
            "src:manuscrito:cap04-juramento:r1",
            self.proj,
            "manuscrito",
            "canonico",
            project_rev=1,
            doc_rev=1,
            unit_id="cap04-juramento",
            content=txt_r1,
        )
        self.store.add_record(
            "rec:FRIO-991",
            self.proj,
            project_rev=1,
            tipo="observacao",
            content={"resumo": txt_r1},
            temperatura="fria",
        )
        self.store.add_record(
            "rec:1245ABC",
            self.proj,
            project_rev=1,
            tipo="evento",
            content={"resumo": "Morte de X"},
        )
        self.store.add_relation(
            "rel:REL-203",
            self.proj,
            origem="rec:FRIO-991",
            destino="rec:1245ABC",
            tipo="possivel_prenuncio",
            estado="proposta",
            project_rev=1,
        )

        # Rejeita REL-203 na rev 1
        self.store.record_decision(
            "dec:DEC-REJ-203",
            self.proj,
            target_id="rel:REL-203",
            actor="autor",
            project_rev=1,
            action="rejeitar",
            scope="canonico",
            rationale="Gesto casual.",
            examined_versions={
                "source_hashes": {
                    "src:manuscrito:cap04-juramento:r1": _normalize_hash(txt_r1)
                }
            },
            new_target_state="rejeitada",
        )
        # Observação FRIO-991 continua vigente
        obs = self.store.conn.execute(
            "SELECT validade FROM records WHERE id='rec:FRIO-991' AND valid_to_rev IS NULL"
        ).fetchone()
        self.assertEqual(obs["validade"], "vigente")

        # Desfazer sem mudança na fonte -> restaura estado anterior ('proposta')
        self.store.undo_decision(
            self.proj,
            "dec:DEC-REJ-203",
            "dec:DEC-UNDO-1",
            actor="autor",
            project_rev=2,
            rationale="Reabrir avaliação.",
        )
        self.assertEqual(
            self.store.evaluate_decision_status(self.proj, "dec:DEC-REJ-203", 2)[
                "effective_status"
            ],
            "desfeita",
        )
        rel_r2 = self.store.conn.execute(
            "SELECT estado FROM relations WHERE id='rel:REL-203' AND valid_to_rev IS NULL"
        ).fetchone()
        self.assertEqual(rel_r2["estado"], "proposta")

        # Se nova decisão for desfeita após a fonte mudar -> volta para pendente_revisao
        self.store.record_decision(
            "dec:DEC-REJ-203-B",
            self.proj,
            target_id="rel:REL-203",
            actor="autor",
            project_rev=3,
            action="rejeitar",
            scope="canonico",
            rationale="Rejeitar novamente.",
            examined_versions={
                "source_hashes": {
                    "src:manuscrito:cap04-juramento:r1": _normalize_hash(txt_r1)
                }
            },
            new_target_state="rejeitada",
        )
        self.store.add_source_version(
            "src:manuscrito:cap04-juramento:r4",
            self.proj,
            "manuscrito",
            "canonico",
            project_rev=4,
            doc_rev=2,
            unit_id="cap04-juramento",
            content="Y evitou olhar para X ao jurar.",
        )
        self.store.undo_decision(
            self.proj,
            "dec:DEC-REJ-203-B",
            "dec:DEC-UNDO-2",
            actor="autor",
            project_rev=4,
            rationale="Desfazer após edição do trecho.",
        )
        rel_r4 = self.store.conn.execute(
            "SELECT estado FROM relations WHERE id='rel:REL-203' AND valid_to_rev IS NULL"
        ).fetchone()
        self.assertEqual(rel_r4["estado"], "pendente_revisao")

    def test_recursive_cycle_terminates_without_duplicates(self) -> None:
        self._setup_king_case_through_rev2()
        # Ciclo artificial entre rel:REL-001 e dec:DEC-001
        self.store.add_relation(
            "rel:CICLO-ARTIFICIAL",
            self.proj,
            origem="rel:REL-001",
            destino="dec:DEC-001",
            tipo="depende_de",
            estado="confirmada",
            project_rev=2,
        )
        affected = self.store.find_affected(self.proj, "rec:ENT-REI", project_rev=2)
        self.assertEqual(
            affected,
            ["dec:DEC-001", "rel:REL-001", "rel:REL-PART-001"],
        )

    def test_fts5_recovers_untagged_scene(self) -> None:
        # Cena sem nenhuma entidade em entities_hint_json nem ficha no Arquivo Frio
        self.store.add_source_version(
            "src:manuscrito:cap04-sem-tag:r1",
            self.proj,
            "manuscrito",
            "canonico",
            project_rev=1,
            doc_rev=1,
            unit_id="cap04-sem-tag",
            title="Capítulo 4",
            content="À mesa, Sua Majestade manteve as mãos sob a toalha de linho.",
            entities_hint=[],
        )
        hits = self.store.search_sources_fts(self.proj, "toalha", project_rev=1)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["unit_id"], "cap04-sem-tag")

    # ------------------------------------------------------------------
    # Testes 5 e 6: Caso 9 completo (fluxo principal + teste-refutador)
    # ------------------------------------------------------------------

    def test_case9_main_flow_and_historical_query(self) -> None:
        self._setup_king_case_through_rev2()

        # Rev 3: divisão de ENT-REI em ENT-REI-LEGITIMO e ENT-IMPOSTOR
        self.store.add_record(
            "rec:ENT-REI-LEGITIMO",
            self.proj,
            project_rev=3,
            tipo="entidade",
            content={"nome": "Rei Legítimo"},
        )
        self.store.add_record(
            "rec:ENT-IMPOSTOR",
            self.proj,
            project_rev=3,
            tipo="entidade",
            content={"nome": "Impostor"},
        )
        affected = self.store.split_entity(
            self.proj,
            "rec:ENT-REI",
            ["rec:ENT-REI-LEGITIMO", "rec:ENT-IMPOSTOR"],
            project_rev=3,
        )
        self.assertEqual(
            affected,
            ["dec:DEC-001", "rel:REL-001", "rel:REL-PART-001"],
        )

        # Criado (falante) não foi afetado pelo split do rei
        criado_part = self.store.conn.execute(
            "SELECT estado FROM relations WHERE id='rel:REL-PART-002' AND valid_to_rev IS NULL"
        ).fetchone()
        self.assertEqual(criado_part["estado"], "confirmada")

        # Rev 4: cena sai do Cap. 4, vai para Cap. 7 no manuscrito e aparece em rascunho
        self.store.add_source_version(
            "src:manuscrito:cap04-jantar:r4",
            self.proj,
            "manuscrito",
            "canonico",
            project_rev=4,
            doc_rev=2,
            unit_id="cap04-jantar",
            title="Capítulo 4",
            content="Capítulo reorganizado sem a cena do banquete.",
        )
        moved_text = (
            "O criado contou o ocorrido antes da ceia. "
            "À mesa, Sua Majestade pediu ao criado que lhe cortasse a carne. "
            "Manteve as mãos sob a toalha durante todo o banquete."
        )
        self.store.add_source_version(
            "src:manuscrito:cap07-jantar:r4",
            self.proj,
            "manuscrito",
            "canonico",
            project_rev=4,
            doc_rev=2,
            unit_id="cap07-jantar",
            title="Capítulo 7",
            content=moved_text,
        )
        self.store.add_source_version(
            "src:rascunho:nota-banquete:r4",
            self.proj,
            "rascunho-solto",
            "rascunho",
            project_rev=4,
            doc_rev=1,
            unit_id="nota-banquete",
            title="Rascunho de banquete",
            content=moved_text,
        )

        canon_anchors = self.store.reanchor_record(
            self.proj, "rec:OBS-001", target_project_rev=4, source_role="canonico"
        )
        draft_anchors = self.store.reanchor_record(
            self.proj, "rec:OBS-001", target_project_rev=4, source_role="rascunho"
        )
        self.assertEqual(len(canon_anchors), 1)
        self.assertEqual(len(draft_anchors), 1)

        # Consulta histórica na Rev 2: DEC-001 era ativa e ancorada no Cap. 4
        eval_r2 = self.store.evaluate_decision_status(self.proj, "dec:DEC-001", 2)
        self.assertEqual(eval_r2["effective_status"], "ativa")
        anc_r2 = self.store.conn.execute(
            """
            SELECT sv.unit_id FROM anchors a
            JOIN sources_versions sv ON sv.id = a.source_version_id
            WHERE a.record_id='rec:OBS-001' AND sv.source_role='canonico'
              AND a.valid_from_rev <= 2 AND (a.valid_to_rev IS NULL OR a.valid_to_rev >= 2)
            """
        ).fetchone()
        self.assertEqual(anc_r2["unit_id"], "cap04-jantar")

        # Consulta na Rev 4: DEC-001 suspensa só por identidade incerta; DEC-002 permanece ativa
        eval_r4 = self.store.evaluate_decision_status(self.proj, "dec:DEC-001", 4)
        self.assertEqual(eval_r4["effective_status"], "suspensa_por_premissa")
        self.assertEqual(len(eval_r4["suspension_reasons"]), 1)
        self.assertEqual(eval_r4["suspension_reasons"][0]["type"], "relation_state")
        self.assertEqual(
            self.store.evaluate_decision_status(self.proj, "dec:DEC-002", 4)[
                "effective_status"
            ],
            "ativa",
        )

        # Estrutura dos 4 blocos para o autor na Rev 4
        summary = self.store.summarize_case_state(
            self.proj, "rec:OBS-001", "rel:REL-001", "dec:DEC-001", project_rev=4
        )
        self.assertEqual(
            summary["o_que_foi_escrito"]["canonical_anchors"][0]["unit_id"],
            "cap07-jantar",
        )
        self.assertEqual(
            summary["o_que_foi_escrito"]["canonical_anchors"][0]["anchor_status"],
            "resolvida_unica",
        )
        self.assertEqual(
            summary["o_que_foi_escrito"]["other_scope_copies"][0]["source_role"],
            "rascunho",
        )
        self.assertEqual(
            summary["o_que_foi_inferido"]["destino"],
            "rec:EVT-028",
        )
        self.assertEqual(
            summary["o_que_o_autor_decidiu"]["decided_at_rev"],
            2,
        )
        self.assertEqual(
            summary["o_que_o_autor_decidiu"]["examined_versions"]["anchors"],
            ["anc:ANC-001", "anc:ANC-028"],
        )
        self.assertEqual(
            summary["o_que_ficou_incerto"]["uncertain_participants"][0]["candidates"],
            ["rec:ENT-IMPOSTOR", "rec:ENT-REI-LEGITIMO"],
        )

    def test_case9_refutation_two_causes_and_partial_resolution(self) -> None:
        """Teste-refutador do GPT v3: 2 causas simultâneas; resolver só localização mantém suspensão."""
        self._setup_king_case_through_rev2()
        self.store.add_record(
            "rec:ENT-REI-LEGITIMO",
            self.proj,
            project_rev=3,
            tipo="entidade",
            content={"nome": "Rei Legítimo"},
        )
        self.store.add_record(
            "rec:ENT-IMPOSTOR",
            self.proj,
            project_rev=3,
            tipo="entidade",
            content={"nome": "Impostor"},
        )
        self.store.split_entity(
            self.proj,
            "rec:ENT-REI",
            ["rec:ENT-REI-LEGITIMO", "rec:ENT-IMPOSTOR"],
            project_rev=3,
        )

        # Rev 4B: duas cópias indistinguíveis dentro do PRÓPRIO manuscrito canônico
        dup_text = (
            "O criado contou o ocorrido antes da ceia. "
            "À mesa, Sua Majestade pediu ao criado que lhe cortasse a carne. "
            "Manteve as mãos sob a toalha durante todo o banquete."
        )
        self.store.add_source_version(
            "src:manuscrito:cap04-jantar:r4b",
            self.proj,
            "manuscrito",
            "canonico",
            project_rev=4,
            doc_rev=2,
            unit_id="cap04-jantar",
            title="Capítulo 4",
            content=dup_text,
        )
        self.store.add_source_version(
            "src:manuscrito:cap07-jantar:r4b",
            self.proj,
            "manuscrito",
            "canonico",
            project_rev=4,
            doc_rev=2,
            unit_id="cap07-jantar",
            title="Capítulo 7",
            content=dup_text,
        )
        candidates = self.store.reanchor_record(
            self.proj, "rec:OBS-001", target_project_rev=4, source_role="canonico"
        )
        self.assertEqual(len(candidates), 2)

        # Duas causas simultâneas visíveis em DEC-001
        eval_both = self.store.evaluate_decision_status(self.proj, "dec:DEC-001", 4)
        self.assertEqual(eval_both["effective_status"], "suspensa_por_premissa")
        reason_types = {r["type"] for r in eval_both["suspension_reasons"]}
        self.assertEqual(reason_types, {"relation_state", "anchor_status"})

        # Resolve APENAS a localização (escolhendo o Cap. 7)
        cap07_anchor = [c for c in candidates if c.endswith("-2")][0]
        self.store.resolve_ambiguous_anchor(
            self.proj,
            "rec:OBS-001",
            chosen_anchor_id=cap07_anchor,
            decision_id="dec:DEC-LOC-1",
            actor="autor",
            project_rev=4,
            rationale="A versão oficial da cena fica no Capítulo 7.",
        )

        # Critério refutador: DEC-001 CONTINUA suspensa pela identidade incerta!
        eval_after_loc = self.store.evaluate_decision_status(self.proj, "dec:DEC-001", 4)
        self.assertEqual(eval_after_loc["effective_status"], "suspensa_por_premissa")
        self.assertEqual(
            [r["type"] for r in eval_after_loc["suspension_reasons"]],
            ["relation_state"],
        )
        self.assertEqual(
            self.store.evaluate_decision_status(self.proj, "dec:DEC-002", 4)[
                "effective_status"
            ],
            "ativa",
        )
        self.assertEqual(
            self.store.evaluate_decision_status(self.proj, "dec:DEC-001", 2)[
                "effective_status"
            ],
            "ativa",
        )

        # Agora resolve a identidade como ENT-IMPOSTOR -> DEC-001 volta a ativa
        self.store.resolve_entity_attribution(
            self.proj,
            "rel:REL-PART-001",
            "rec:ENT-IMPOSTOR",
            decision_id="dec:DEC-ID-1",
            actor="autor",
            project_rev=5,
            rationale="Quem estava à mesa era o impostor.",
        )
        self.assertEqual(
            self.store.evaluate_decision_status(self.proj, "dec:DEC-001", 5)[
                "effective_status"
            ],
            "ativa",
        )

        # Se fosse atribuído ao Rei Legítimo na variante de impacto, a hipótese fica pendente_revisao
        self.store.resolve_entity_attribution(
            self.proj,
            "rel:REL-PART-001",
            "rec:ENT-REI-LEGITIMO",
            decision_id="dec:DEC-ID-2",
            actor="autor",
            project_rev=6,
            rationale="Na verdade era o rei legítimo à mesa.",
            invalidate_dependent_hypotheses=True,
        )
        eval_r6 = self.store.evaluate_decision_status(self.proj, "dec:DEC-001", 6)
        self.assertEqual(eval_r6["effective_status"], "suspensa_por_premissa")
        self.assertEqual(eval_r6["suspension_reasons"][0]["estado"], "pendente_revisao")

    # ------------------------------------------------------------------
    # Testes 7 e 8: contexto alterado (testemunha) e revisão concorrente
    # ------------------------------------------------------------------

    def test_witness_context_change_suspends_claim(self) -> None:
        self.store.add_source_version(
            "src:manuscrito:cap04-testemunha:r1",
            self.proj,
            "manuscrito",
            "canonico",
            project_rev=1,
            doc_rev=1,
            unit_id="cap04-testemunha",
            content='A testemunha confirmou. "Y desviou o olhar."',
        )
        self.store.add_record(
            "rec:OBS-W1",
            self.proj,
            project_rev=1,
            tipo="observacao",
            content={"resumo": "Relato do desvio de olhar."},
        )
        self.store.add_anchor(
            "anc:ANC-W1",
            self.proj,
            "rec:OBS-W1",
            record_rev=1,
            source_version_id="src:manuscrito:cap04-testemunha:r1",
            project_rev=1,
            quote_exact="Y desviou o olhar.",
            prefix_context='A testemunha confirmou. "',
        )
        self.store.add_record(
            "rec:AFIRM-W1",
            self.proj,
            project_rev=1,
            tipo="observacao",
            content={"resumo": "Y efetivamente desviou o olhar."},
        )
        self.store.add_relation(
            "rel:REL-W1",
            self.proj,
            origem="rec:AFIRM-W1",
            destino="anc:ANC-W1",
            tipo="depende_de",
            estado="confirmada",
            project_rev=1,
        )
        self.store.record_decision(
            "dec:DEC-W1",
            self.proj,
            target_id="rel:REL-W1",
            actor="autor",
            project_rev=1,
            action="confirmar",
            scope="canonico",
            rationale="Fato confirmado pelo relato.",
        )

        # Rev 2: citação idêntica, mas a testemunha inventou a história
        self.store.add_source_version(
            "src:manuscrito:cap04-testemunha:r2",
            self.proj,
            "manuscrito",
            "canonico",
            project_rev=2,
            doc_rev=2,
            unit_id="cap04-testemunha",
            content='A testemunha inventou a história. "Y desviou o olhar."',
        )
        new_anchors = self.store.reanchor_record(
            self.proj,
            "rec:OBS-W1",
            target_project_rev=2,
            source_role="canonico",
            entailment_checker=lambda occ: (
                "contexto_alterado" if "inventou" in occ["prefix"] else "sustenta"
            ),
        )
        self.assertEqual(len(new_anchors), 1)
        anc_r2 = self.store.conn.execute(
            "SELECT anchor_status, entailment_status FROM anchors WHERE id = ?",
            (new_anchors[0],),
        ).fetchone()
        self.assertEqual(anc_r2["anchor_status"], "resolvida_unica")
        self.assertEqual(anc_r2["entailment_status"], "contexto_alterado")

        eval_r2 = self.store.evaluate_decision_status(self.proj, "dec:DEC-W1", 2)
        self.assertEqual(eval_r2["effective_status"], "suspensa_por_premissa")
        self.assertEqual(eval_r2["suspension_reasons"][0]["type"], "entailment_status")

    def test_stale_evidence_blocks_concurrent_approval(self) -> None:
        txt_r1 = "Céu ensolarado no pátio durante o feitiço."
        self.store.add_source_version(
            "src:manuscrito:cap12-clima:r1",
            self.proj,
            "manuscrito",
            "canonico",
            project_rev=1,
            doc_rev=1,
            unit_id="cap12-clima",
            content=txt_r1,
        )
        self.store.add_record(
            "rec:MAG-02",
            self.proj,
            project_rev=1,
            tipo="regra",
            content={"regra": "Luz solar direta obrigatória."},
        )
        self.store.add_record(
            "rec:OBS-C12",
            self.proj,
            project_rev=1,
            tipo="observacao",
            content={"resumo": "Cena no pátio"},
        )
        self.store.add_relation(
            "rel:CHK-C12",
            self.proj,
            origem="rec:OBS-C12",
            destino="rec:MAG-02",
            tipo="depende_de",
            estado="proposta",
            project_rev=1,
        )

        # Fonte muda concorrentemente na Rev 2
        self.store.add_source_version(
            "src:manuscrito:cap12-clima:r2",
            self.proj,
            "manuscrito",
            "canonico",
            project_rev=2,
            doc_rev=2,
            unit_id="cap12-clima",
            content="Céu nublado no pátio durante o feitiço.",
        )

        with self.assertRaises(StaleEvidenceError):
            self.store.record_decision(
                "dec:DEC-STALE",
                self.proj,
                target_id="rel:CHK-C12",
                actor="autor",
                project_rev=2,
                action="confirmar",
                scope="canonico",
                rationale="Aprovação baseada na versão antiga.",
                expected_source_hashes={
                    "src:manuscrito:cap12-clima:r1": _normalize_hash(txt_r1)
                },
                new_target_state="confirmada",
            )

    # ------------------------------------------------------------------
    # Testes 9 e 10: Caso 4 estendido (9 passos + encerrar_ideia)
    # ------------------------------------------------------------------

    def _setup_case4_records(self) -> None:
        self.store.add_record(
            "rec:PROP-FUGA",
            self.proj,
            project_rev=1,
            tipo="proposta",
            content={"resumo": "X usa magia de refração na fuga noturna do primeiro ato."},
        )
        self.store.add_record(
            "rec:MAG-02",
            self.proj,
            project_rev=1,
            tipo="regra",
            content={"resumo": "Requer luz solar direta (exceção possível: cristal)."},
        )
        self.store.add_record(
            "rec:CRONO-087",
            self.proj,
            project_rev=1,
            tipo="evento",
            content={"resumo": "Momento em que X aprende refração."},
        )

    def test_case4_nine_step_sequence(self) -> None:
        self._setup_case4_records()

        steps = [
            # (passo, dep_id, eval_rev, state, src_rev, proj_rev, reason)
            (1, "rec:MAG-02", 1, "bloqueado", 3, 1, "M3: sem luz solar direta."),
            (2, "rec:CRONO-087", 1, "bloqueado", 5, 2, "C5: X ainda não aprendeu."),
            (3, "rec:MAG-02", 2, "pendente", 3, 3, "M4: exceção de cristal; posse incerta."),
            (4, "rec:MAG-02", 3, "liberado", 3, 4, "M5: autor confirma posse do cristal."),
            (5, "rec:CRONO-087", 2, "liberado", 6, 5, "C6: aprendizado antecede fuga."),
            (6, "rec:CRONO-087", 2, "liberado", 6, 6, "C6 duplicado."),
            (7, "rec:MAG-02", 4, "bloqueado", 6, 7, "M6: exceção revogada antes da resposta."),
            (8, "rec:MAG-02", 3, "liberado", 3, 8, "M5 atrasado chegando fora de ordem."),
            (9, "rec:MAG-02", 5, "liberado", 7, 9, "M7: exceção restabelecida e confirmada."),
        ]

        opened_at = []
        invalidated_at = []
        results = {}
        for step_num, dep, ev_rev, st, src_rev, p_rev, reason in steps:
            res = self.store.update_impediment_evaluation(
                self.proj,
                "rec:PROP-FUGA",
                dep,
                eval_rev=ev_rev,
                new_state=st,
                source_rev_evaluated=src_rev,
                evidence={"step": step_num},
                project_rev=p_rev,
                reason=reason,
            )
            results[step_num] = res
            evt = res["opportunity_event"]
            if evt and evt["type"] == "opened":
                opened_at.append(step_num)
            elif evt and evt["type"] == "invalidated":
                invalidated_at.append(step_num)

        self.assertEqual(opened_at, [5, 9])
        self.assertEqual(invalidated_at, [7])
        self.assertEqual(results[6]["status"], "idempotent")
        self.assertEqual(results[8]["status"], "ignored_stale")
        self.assertEqual(results[8]["preserved_eval_rev"], 4)
        self.assertEqual(results[8]["preserved_state"], "bloqueado")

        # M4 e M5 compartilharam a mesma revisão de fonte (3) com eval_rev distintos (2 e 3)
        m4_m5_rows = self.store.conn.execute(
            """
            SELECT eval_rev, source_rev_evaluated, estado FROM relations
            WHERE project_id = ? AND origem = 'rec:PROP-FUGA' AND destino = 'rec:MAG-02'
              AND eval_rev IN (2, 3)
            ORDER BY eval_rev
            """,
            (self.proj,),
        ).fetchall()
        self.assertEqual(
            [(r["eval_rev"], r["source_rev_evaluated"], r["estado"]) for r in m4_m5_rows],
            [(2, 3, "pendente"), (3, 3, "liberado")],
        )

        # Segunda oportunidade traz o mapa exato de versões que a liberaram (M7/eval 5 e C6/eval 2)
        opp2 = results[9]["opportunity_event"]
        self.assertEqual(opp2["transition_seq"], 2)
        self.assertEqual(opp2["dependencies_eval_map"]["rec:MAG-02"]["eval_rev"], 5)
        self.assertEqual(opp2["dependencies_eval_map"]["rec:CRONO-087"]["eval_rev"], 2)

    def test_case4_closed_idea_respects_editorial_decision(self) -> None:
        self._setup_case4_records()
        self.store.update_impediment_evaluation(
            self.proj, "rec:PROP-FUGA", "rec:MAG-02", 1, "bloqueado", 3, {}, 1
        )
        self.store.update_impediment_evaluation(
            self.proj, "rec:PROP-FUGA", "rec:CRONO-087", 1, "bloqueado", 5, {}, 2
        )
        self.store.record_decision(
            "dec:DEC-CLOSE-FUGA",
            self.proj,
            target_id="rec:PROP-FUGA",
            actor="autor",
            project_rev=3,
            action="encerrar_ideia",
            scope="canonico",
            rationale="Não quero mais essa cena na história.",
        )

        # Mesmo liberando todos os impedimentos, nenhuma oportunidade é aberta
        r1 = self.store.update_impediment_evaluation(
            self.proj, "rec:PROP-FUGA", "rec:MAG-02", 2, "liberado", 4, {}, 4
        )
        r2 = self.store.update_impediment_evaluation(
            self.proj, "rec:PROP-FUGA", "rec:CRONO-087", 2, "liberado", 6, {}, 5
        )
        self.assertIsNone(r1["opportunity_event"])
        self.assertIsNone(r2["opportunity_event"])
        opp_count = self.store.conn.execute(
            "SELECT COUNT(*) AS cnt FROM records WHERE tipo='oportunidade_retomada'"
        ).fetchone()["cnt"]
        self.assertEqual(opp_count, 0)

    def test_fts5_handles_hyphenated_identifiers(self) -> None:
        self.store.add_source_version(
            "src:manuscrito:cap04-banquete:r1",
            self.proj,
            "manuscrito",
            "canonico",
            project_rev=1,
            doc_rev=1,
            unit_id="cap04-banquete",
            title="Capítulo 4 - Banquete",
            content="Regra MAG-02 depende de CRONO-087 antes do inverno.",
        )
        hits_unit = self.store.search_sources_fts(
            self.proj, "cap04-banquete", project_rev=1
        )
        self.assertEqual([h["unit_id"] for h in hits_unit], ["cap04-banquete"])

        hits_or = self.store.search_sources_fts(
            self.proj, "MAG-02 OR CRONO-087", project_rev=1
        )
        self.assertEqual([h["unit_id"] for h in hits_or], ["cap04-banquete"])

    def test_add_record_rejects_regressive_project_rev(self) -> None:
        self.store.add_record(
            "rec:TEST-MONO",
            self.proj,
            project_rev=3,
            tipo="regra",
            content={"texto": "Versão inicial na rev 3."},
        )
        with self.assertRaises(ValueError):
            self.store.add_record(
                "rec:TEST-MONO",
                self.proj,
                project_rev=2,
                tipo="regra",
                content={"texto": "Regressão para rev 2."},
            )
        with self.assertRaises(ValueError):
            self.store.add_record(
                "rec:TEST-MONO",
                self.proj,
                project_rev=3,
                tipo="regra",
                content={"texto": "Mesma rev 3."},
            )
        rev2 = self.store.add_record(
            "rec:TEST-MONO",
            self.proj,
            project_rev=4,
            tipo="regra",
            content={"texto": "Atualização na rev 4."},
        )
        self.assertEqual(rev2, 2)
        rows = self.store.conn.execute(
            """
            SELECT record_rev, valid_from_rev, valid_to_rev
            FROM records WHERE project_id = ? AND id = 'rec:TEST-MONO'
            ORDER BY record_rev
            """,
            (self.proj,),
        ).fetchall()
        self.assertEqual(
            [(r["record_rev"], r["valid_from_rev"], r["valid_to_rev"]) for r in rows],
            [(1, 3, 3), (2, 4, None)],
        )

    def test_permissions_json_filters_restricted_sources(self) -> None:
        self.store.add_source_version(
            "src:manuscrito:cap01-publico:r1",
            self.proj,
            "manuscrito",
            "canonico",
            project_rev=1,
            doc_rev=1,
            unit_id="cap01-publico",
            title="Cena pública",
            content="Sinal secreto registrado no pátio.",
            permissions={},
        )
        self.store.add_source_version(
            "src:manuscrito:cap02-restrito:r1",
            self.proj,
            "manuscrito",
            "canonico",
            project_rev=1,
            doc_rev=1,
            unit_id="cap02-restrito",
            title="Cena restrita",
            content="Sinal secreto visível apenas para editores.",
            permissions={"allowed_roles": ["editor"]},
        )
        hits_none = self.store.search_sources_fts(self.proj, "secreto", project_rev=1)
        self.assertEqual([h["unit_id"] for h in hits_none], ["cap01-publico"])

        hits_reader = self.store.search_sources_fts(
            self.proj, "secreto", project_rev=1, actor_permissions=["leitor"]
        )
        self.assertEqual([h["unit_id"] for h in hits_reader], ["cap01-publico"])

        hits_editor = self.store.search_sources_fts(
            self.proj, "secreto", project_rev=1, actor_permissions=["editor"]
        )
        self.assertEqual(
            [h["unit_id"] for h in hits_editor],
            ["cap01-publico", "cap02-restrito"],
        )


if __name__ == "__main__":
    unittest.main()
