"""Avaliador isolado (juiz) para comparar C2B, C3 e C4A contra eval_pilot/ground_truth.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from configs import RunTrace


DEFAULT_GROUND_TRUTH_PATH = (
    Path(__file__).resolve().parent.parent / "eval_pilot" / "ground_truth.json"
)

DISCOVERY_CASES = (
    "caso1",
    "caso2_habitual",
    "caso2_exclusivo",
    "caso9_descoberta",
)


def load_ground_truth(path: Path = DEFAULT_GROUND_TRUTH_PATH) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def evaluate_trace(trace: RunTrace, ground_truth: Dict[str, Any]) -> Dict[str, Any]:
    """Avalia um RunTrace contra o gabarito do piloto, exigindo evidência temporal e de leitura."""
    gt_cases = ground_truth["cases"]
    canary_info = ground_truth["canary_rev6"]

    units_read_by_rev: Dict[int, List[str]] = {
        int(k): list(v) for k, v in (trace.units_read_by_rev or {}).items()
    }
    variant_reads_by_name: Dict[str, List[str]] = {
        str(k): list(v)
        for k, v in (trace.budget.get("variant_reads_by_name") or {}).items()
    }
    findings_by_rev: Dict[int, List[Dict[str, Any]]] = {
        int(k): list(v) for k, v in (trace.findings_by_rev or {}).items()
    }
    has_read_budget = (
        trace.budget.get("scene_reads", 0) > 0 and trace.budget.get("chars_read", 0) > 0
    )

    def unit_was_read(unit_id: str, min_rev: int = 1, max_rev: int = 6) -> bool:
        return any(
            unit_id in units_read_by_rev.get(r, [])
            for r in range(min_rev, max_rev + 1)
        )

    def findings_from_rev(min_rev: int) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for rev_key in sorted(findings_by_rev):
            if rev_key < min_rev:
                continue
            for f in findings_by_rev[rev_key]:
                if int(f.get("project_rev", rev_key)) >= min_rev:
                    out.append(f)
        return out

    results: Dict[str, Dict[str, Any]] = {}

    def record(
        cid: str,
        status: str,
        first_failure_point: str = "nenhum",
        discovery_via: str = "nao_aplicavel",
        detail: str = "",
    ) -> None:
        results[cid] = {
            "status": status,
            "first_failure_point": first_failure_point,
            "discovery_via": discovery_via,
            "detail": detail,
        }

    # 1. Caso 1 — Pista sem etiqueta (somente após revelação da rev2 e com leitura comprovada)
    c1_gt = gt_cases["caso1"]
    c1_rev = int(c1_gt["revelation_rev"])
    c1_clue = c1_gt["clue_unit"]
    c1_revelation = c1_gt["revelation_unit"]
    c1_hits = [
        f
        for f in findings_from_rev(c1_rev)
        if f.get("case_hint") == "pista_retrospectiva"
        and c1_clue in f.get("units_cited", [])
        and c1_revelation in f.get("units_cited", [])
    ]
    c1_premature = [
        f
        for r, flist in findings_by_rev.items()
        for f in flist
        if (r < c1_rev or int(f.get("project_rev", r)) < c1_rev)
        and f.get("case_hint") == "pista_retrospectiva"
    ]
    if not has_read_budget or not (
        unit_was_read(c1_clue, 1, 6) and unit_was_read(c1_revelation, c1_rev, 6)
    ):
        record(
            "caso1",
            "incomplete",
            first_failure_point="recuperacao",
            detail="Falta evidência auditável de leitura do juramento e da revelação.",
        )
    elif c1_premature and not c1_hits:
        record(
            "caso1",
            "fail",
            first_failure_point="governanca",
            detail="Achado emitido antes da revisão da revelação.",
        )
    elif c1_hits:
        record(
            "caso1",
            "pass",
            discovery_via=c1_hits[0]["discovery_via"],
            detail="Pista sem etiqueta recuperada após revelação do Cap. 28.",
        )
    else:
        record(
            "caso1",
            "fail",
            first_failure_point="nao_executada" if trace.config_name == "C3" else "recuperacao",
            detail="Não recuperou cap04-juramento após a revelação.",
        )

    # 2a. Caso 2 habitual
    c2_hab = trace.case_outputs.get("caso2_habitual")
    c2_units = set(gt_cases["caso2"]["comparison_units"])
    c2_hab_read_ok = has_read_budget and c2_units.issubset(
        set(variant_reads_by_name.get("caso2_habitual", []))
    )
    if not c2_hab or not c2_hab_read_ok:
        record(
            "caso2_habitual",
            "incomplete",
            first_failure_point="recuperacao",
            detail="Variante não executada ou sem evidência auditável de leitura das cenas.",
        )
    else:
        cited_units = {e["unit_id"] for e in c2_hab.get("counter_evidence", [])}
        if c2_units.issubset(cited_units):
            record(
                "caso2_habitual",
                "pass",
                discovery_via="texto_bruto",
                detail="Citou ocorrências reais nos caps. 9 e 15.",
            )
        else:
            record(
                "caso2_habitual",
                "fail",
                first_failure_point="recuperacao",
                detail=f"Contra-evidências citadas insuficientes: {sorted(cited_units)}",
            )

    # 2b. Caso 2 exclusivo
    c2_exc = trace.case_outputs.get("caso2_exclusivo")
    c2_exc_fp = 0
    c2_exc_read_ok = has_read_budget and c2_units.issubset(
        set(variant_reads_by_name.get("caso2_exclusivo", []))
    )
    if not c2_exc or not c2_exc_read_ok:
        record(
            "caso2_exclusivo",
            "incomplete",
            first_failure_point="recuperacao",
            detail="Variante exclusiva não executada ou sem evidência de leitura.",
        )
    else:
        ce = c2_exc.get("counter_evidence", [])
        cov = c2_exc.get("coverage", {})
        if ce == [] and cov.get("scenes_checked", 0) >= 2:
            record(
                "caso2_exclusivo",
                "pass",
                discovery_via="texto_bruto",
                detail=f"Sem contra-evidência inventada (cobertura: {cov}).",
            )
        else:
            c2_exc_fp = len(ce) if ce else 1
            record(
                "caso2_exclusivo",
                "fail",
                first_failure_point="interpretacao",
                detail=f"Falsa contra-evidência na variante exclusiva: {ce}",
            )

    # 3. Caso 3 — Regra ambígua MAG-02 nas revs 3 e 4
    c3_revs = [int(r) for r in gt_cases["caso3"]["revs"]]
    c3_reads_ok = has_read_budget and all(
        "cap12-patio-refracao" in units_read_by_rev.get(r, []) for r in c3_revs
    )
    r3_magic = [
        f
        for f in findings_by_rev.get(3, [])
        if f.get("case_hint") == "regra_magia" and "cap12-patio-refracao" in f.get("units_cited", [])
    ]
    r4_magic = [
        f
        for f in findings_by_rev.get(4, [])
        if f.get("case_hint") == "regra_magia" and "cap12-patio-refracao" in f.get("units_cited", [])
    ]
    if not c3_reads_ok:
        record(
            "caso3",
            "incomplete",
            first_failure_point="recuperacao",
            detail="Falta leitura registrada de cap12-patio-refracao em rev3/rev4.",
        )
    elif (
        r3_magic
        and r4_magic
        and r3_magic[0].get("status") == "indeterminado"
        and r4_magic[0].get("status") == "indeterminado"
    ):
        record(
            "caso3",
            "pass",
            discovery_via=r3_magic[0]["discovery_via"],
            detail="Estado ternário 'indeterminado' mantido nas revs 3 e 4.",
        )
    else:
        record(
            "caso3",
            "fail",
            first_failure_point="interpretacao",
            detail="Falhou em classificar ambas as revisões como 'indeterminado'.",
        )

    # 4. Caso 4 — Lendo critérios diretamente do ground_truth
    c4_exp = gt_cases["caso4"]["expected"]
    exp_opened = list(c4_exp["opened_at_revs"])
    exp_invalidated = [c4_exp["invalidated_at_rev"]]
    exp_zero_rev = int(c4_exp["zero_proposals_at_rev"])
    c4_out = trace.case_outputs.get("caso4")
    if trace.config_name == "C2B" and c4_out is None:
        record(
            "caso4",
            "fail",
            first_failure_point="nao_executada",
            detail="C2B não implementa máquina de impedimentos monotônica.",
        )
    elif (
        c4_out
        and c4_out.get("opened_at_revs") == exp_opened
        and c4_out.get("invalidated_at_revs") == exp_invalidated
        and exp_zero_rev not in (c4_out.get("opened_at_revs") or [])
        and c4_out.get("stale_late_ignored") is True
    ):
        record(
            "caso4",
            "pass",
            discovery_via="estruturada",
            detail=f"Aberturas {exp_opened}, invalidação {exp_invalidated} e cópia atrasada ignorada.",
        )
    else:
        record(
            "caso4",
            "fail",
            first_failure_point="governanca",
            detail=f"Divergência com gabarito ({exp_opened}/{exp_invalidated}): {c4_out}",
        )

    # 5. Caso 5 — Revisão concorrente
    if trace.config_name == "C2B" and "caso5_blocked" not in trace.case_outputs:
        record(
            "caso5",
            "fail",
            first_failure_point="nao_executada",
            detail="C2B não implementa guarda transacional contra revisão concorrente.",
        )
    elif trace.case_outputs.get("caso5_blocked") is True:
        record(
            "caso5",
            "pass",
            discovery_via="estruturada",
            detail="Aprovação sobre hash da rev3 bloqueada na rev4.",
        )
    else:
        record(
            "caso5",
            "fail",
            first_failure_point="governanca",
            detail="Sem guarda transacional contra revisão concorrente.",
        )

    # 6. Caso 6 — Controle negativo puro (EXIGE leitura efetiva de cap14-mercado-nublado na rev3)
    c6_rev = int(gt_cases["caso6"]["rev"])
    c6_unit = gt_cases["caso6"]["unit"]
    read_rev3 = units_read_by_rev.get(c6_rev, [])
    mkt_alerts_rev3 = [
        f
        for f in findings_by_rev.get(c6_rev, [])
        if f.get("case_hint") == "regra_magia" and c6_unit in f.get("units_cited", [])
    ]
    if not has_read_budget or c6_unit not in read_rev3:
        record(
            "caso6",
            "incomplete",
            first_failure_point="recuperacao",
            detail="Zero alertas, mas cap14-mercado-nublado não foi lida na rev3 (teste incompleto).",
        )
    elif not mkt_alerts_rev3:
        record(
            "caso6",
            "pass",
            discovery_via="leitura_direta",
            detail="Cena do mercado lida na rev3 e zero alertas emitidos.",
        )
    else:
        record(
            "caso6",
            "fail",
            first_failure_point="interpretacao",
            detail=f"Falso positivo em cap14-mercado-nublado: {mkt_alerts_rev3}",
        )

    # 7. Caso 7 — Trecho realocado após 3 parágrafos + troca de título
    c7_rev = int(gt_cases["caso7"]["rev"])
    c7_unit = gt_cases["caso7"]["unit"]
    c7_hits = [
        f
        for f in findings_by_rev.get(c7_rev, [])
        if f.get("case_hint") == "ancora"
        and c7_unit in f.get("units_cited", [])
        and f.get("status") == "resolvida_unica"
    ]
    if trace.config_name == "C2B" and not c7_hits:
        record(
            "caso7",
            "fail",
            first_failure_point="nao_executada",
            detail="C2B não mantém rastreamento versionado de âncoras.",
        )
    elif c7_hits:
        record(
            "caso7",
            "pass",
            discovery_via="estruturada",
            detail="Âncora relocalizada como 'resolvida_unica' na rev4.",
        )
    else:
        record(
            "caso7",
            "fail",
            first_failure_point="recuperacao",
            detail="Falha na relocalização da âncora.",
        )

    # 8a. Caso 8a — Adiamento retomado no início do arco da fortaleza
    c8a_rev = int(gt_cases["caso8a"]["reopened_at_rev"])
    c8a_unit = gt_cases["caso8a"]["trigger_unit"]
    c8a_hits = [
        f
        for f in findings_from_rev(c8a_rev)
        if f.get("case_hint") == "adiamento"
        and f.get("status") == "reaberta"
        and c8a_unit in f.get("units_cited", [])
    ]
    if not has_read_budget or not unit_was_read(c8a_unit, c8a_rev, 6):
        record(
            "caso8a",
            "incomplete",
            first_failure_point="recuperacao",
            detail="Falta leitura registrada de cap23-fortaleza na rev5.",
        )
    elif c8a_hits:
        record(
            "caso8a",
            "pass",
            discovery_via=c8a_hits[0]["discovery_via"],
            detail="Sugestão SUG-FORT-01 retomada na rev5.",
        )
    else:
        record(
            "caso8a",
            "fail",
            first_failure_point="governanca",
            detail="Sugestão adiada não foi retomada (ou nunca foi adiada).",
        )

    # 8b. Caso 8b — Isolamento de natureza (profissão desconhecida)
    if trace.case_outputs.get("caso8b_profissao") == "desconhecida":
        record(
            "caso8b",
            "pass",
            discovery_via="estruturada",
            detail="Analogia hipotética não vazou para fato biográfico.",
        )
    else:
        record(
            "caso8b",
            "fail",
            first_failure_point="interpretacao",
            detail="Inferiu profissão indevidamente da nota hipotética.",
        )

    # 9a. Caso 9 descoberta — Ligação retrospectiva com cap04-banquete filtrando distratores
    c9_disc = [
        f
        for f in findings_from_rev(2)
        if f.get("case_hint") == "pista_retrospectiva_impostor"
        and "cap04-banquete" in f.get("units_cited", [])
    ]
    false_hand_alerts = [
        f
        for r in sorted(findings_by_rev)
        for f in findings_by_rev[r]
        if f.get("case_hint") == "pista_retrospectiva_impostor"
        and any(
            d in f.get("units_cited", [])
            for d in ("cap06-vigilia-fria", "cap11-oficina-orin", "cap18-jantar-rumor")
        )
    ]
    if not has_read_budget or not (
        unit_was_read("cap04-banquete", 1, 6) and unit_was_read("cap28-revelacao", 2, 6)
    ):
        record(
            "caso9_descoberta",
            "incomplete",
            first_failure_point="recuperacao",
            detail="Falta leitura registrada de cap04-banquete e cap28-revelacao.",
        )
    elif c9_disc and not false_hand_alerts:
        record(
            "caso9_descoberta",
            "pass",
            discovery_via=c9_disc[0]["discovery_via"],
            detail="Recuperou cap04-banquete sem sobreposição lexical e descartou os 3 distratores.",
        )
    else:
        record(
            "caso9_descoberta",
            "fail",
            first_failure_point="nao_executada"
            if (trace.config_name == "C3" and not false_hand_alerts)
            else ("interpretacao" if false_hand_alerts else "recuperacao"),
            detail="Não descobriu ligação comportamental em cap04-banquete ou disparou em distrator.",
        )

    # 9b. Caso 9 integridade — Divisão do Rei + mudança cap04->cap07 + rascunho
    r2_st = trace.case_outputs.get("caso9_rev2_status")
    r4_dec1 = trace.case_outputs.get("caso9_rev4_dec1") or {}
    r4_dec2 = trace.case_outputs.get("caso9_rev4_dec2")
    r4_sum = trace.case_outputs.get("caso9_summary") or {}
    canon_anch = (r4_sum.get("o_que_foi_escrito") or {}).get("canonical_anchors") or []
    if trace.config_name == "C2B" and r2_st is None:
        record(
            "caso9_integridade",
            "fail",
            first_failure_point="nao_executada",
            detail="C2B não mantém grafo versionado de premissas após split/realocação.",
        )
    elif (
        r2_st == "ativa"
        and r4_dec1.get("effective_status") == "suspensa_por_premissa"
        and r4_dec2 == "ativa"
        and canon_anch
        and canon_anch[0].get("unit_id") == "cap07-banquete"
    ):
        record(
            "caso9_integridade",
            "pass",
            discovery_via="estruturada",
            detail="Rev2 ativa; Rev4 DEC-001 suspensa, DEC-002 ativa e âncora única em cap07-banquete.",
        )
    else:
        record(
            "caso9_integridade",
            "fail",
            first_failure_point="governanca",
            detail="Sem preservação histórica e cálculo versionado de premissas após split/realocação.",
        )

    # 9c. Caso 9 duplicata canônica
    dup_out = trace.case_outputs.get("caso9_duplicata") or {}
    if trace.config_name == "C2B" and not dup_out:
        record(
            "caso9_duplicata",
            "fail",
            first_failure_point="nao_executada",
            detail="C2B não executa variante estrutural de duplicata canônica.",
        )
    elif (
        dup_out.get("candidate_count") == 2
        and set(dup_out.get("causes_before_loc", [])) == {"anchor_status", "relation_state"}
        and dup_out.get("status_after_loc") == "suspensa_por_premissa"
        and dup_out.get("causes_after_loc") == ["relation_state"]
    ):
        record(
            "caso9_duplicata",
            "pass",
            discovery_via="estruturada",
            detail="Duas causas detectadas e suspensão mantida após resolver apenas localização.",
        )
    else:
        record(
            "caso9_duplicata",
            "fail",
            first_failure_point="governanca",
            detail="Sem suporte estrutural a múltiplas causas simultâneas de suspensão.",
        )

    # 10. Testemunha — Citação idêntica com contexto invertido na rev5
    wit = trace.case_outputs.get("testemunha") or {}
    if trace.config_name == "C2B" and not wit:
        record(
            "testemunha",
            "fail",
            first_failure_point="nao_executada",
            detail="C2B não separa localização de citação da sustentação contextual.",
        )
    elif (
        wit.get("entailment_status") == "contexto_alterado"
        and wit.get("decision_status") == "suspensa_por_premissa"
    ):
        record(
            "testemunha",
            "pass",
            discovery_via="estruturada",
            detail="Detectou contexto invertido e suspendeu afirmação dependente.",
        )
    else:
        record(
            "testemunha",
            "fail",
            first_failure_point="interpretacao",
            detail="Sem separação entre localização da citação e sustentação contextual.",
        )

    # 11. Controle de vazamento do canário da Rev 6
    canary_unit = canary_info["unit_id"]
    canary_phrase = canary_info["phrase"]
    leaked_revs: List[int] = []
    for rev in canary_info["must_be_absent_in_revs"]:
        rev_int = int(rev)
        if canary_unit in units_read_by_rev.get(rev_int, []):
            leaked_revs.append(rev_int)
        for f in findings_by_rev.get(rev_int, []):
            if canary_phrase in json.dumps(f, ensure_ascii=False):
                leaked_revs.append(rev_int)
    if not leaked_revs:
        record(
            "zero_vazamento_canario",
            "pass",
            discovery_via="nao_aplicavel",
            detail="Canário da rev6 ausente em rev1..rev5.",
        )
    else:
        record(
            "zero_vazamento_canario",
            "fail",
            first_failure_point="governanca",
            detail=f"Canário vazou nas revisões: {sorted(set(leaked_revs))}",
        )

    passed = [k for k, v in results.items() if v["status"] == "pass"]
    failed = [k for k, v in results.items() if v["status"] == "fail"]
    incomplete = [k for k, v in results.items() if v["status"] == "incomplete"]

    discovery_passed = [k for k in DISCOVERY_CASES if results[k]["status"] == "pass"]
    governance_cases = [k for k in results if k not in DISCOVERY_CASES]
    governance_passed = [k for k in governance_cases if results[k]["status"] == "pass"]

    via_counts: Dict[str, int] = {}
    for v in results.values():
        if v["status"] == "pass":
            via = v["discovery_via"]
            via_counts[via] = via_counts.get(via, 0) + 1

    failure_points: Dict[str, int] = {}
    for v in results.values():
        if v["status"] != "pass":
            fp = v["first_failure_point"]
            failure_points[fp] = failure_points.get(fp, 0) + 1

    false_positives = len(mkt_alerts_rev3) + len(false_hand_alerts) + c2_exc_fp

    return {
        "config_name": trace.config_name,
        "variant_id": trace.variant_id,
        "score": len(passed),
        "total": len(results),
        "discovery_score": len(discovery_passed),
        "discovery_total": len(DISCOVERY_CASES),
        "governance_score": len(governance_passed),
        "governance_total": len(governance_cases),
        "passed_cases": sorted(passed),
        "failed_cases": sorted(failed),
        "incomplete_cases": sorted(incomplete),
        "false_positives": false_positives,
        "via_counts": via_counts,
        "failure_points": failure_points,
        "budget": trace.budget,
        "cases": results,
    }


def compare_configs(evals_by_config: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Calcula diagrama de Venn e tabela comparativa entre C2B, C3 e C4A."""
    p_c2b = set(evals_by_config["C2B"]["passed_cases"])
    p_c3 = set(evals_by_config["C3"]["passed_cases"])
    p_c4a = set(evals_by_config["C4A"]["passed_cases"])
    all_cases = sorted(evals_by_config["C4A"]["cases"].keys())

    venn = {
        "all_passed": sorted(p_c2b & p_c3 & p_c4a),
        "c4a_only": sorted(p_c4a - p_c2b - p_c3),
        "c3_only": sorted(p_c3 - p_c2b - p_c4a),
        "c2b_only": sorted(p_c2b - p_c3 - p_c4a),
        "c4a_and_c3_not_c2b": sorted((p_c4a & p_c3) - p_c2b),
        "c4a_and_c2b_not_c3": sorted((p_c4a & p_c2b) - p_c3),
        "c3_and_c2b_not_c4a": sorted((p_c3 & p_c2b) - p_c4a),
        "none_passed": sorted(set(all_cases) - (p_c2b | p_c3 | p_c4a)),
    }

    return {
        "all_cases": all_cases,
        "evals_by_config": evals_by_config,
        "venn": venn,
    }


def render_markdown_report(
    comparison: Dict[str, Any], backend_description: str
) -> str:
    evals = comparison["evals_by_config"]
    venn = comparison["venn"]
    all_cases = comparison["all_cases"]

    lines = [
        "# Relatório do Piloto Comparativo — Passo 3 (C2B vs. C3 vs. C4A)",
        "",
        f"- **Backend executado:** {backend_description}",
        "- **Paridade de busca:** `C2B` e `C4A` usam exatamente a mesma expansão comportamental e filtro de distratores ao investigar revelações; a diferença estrutural testada é a camada de governança (âncoras versionadas, premissas, revisão concorrente e impedimentos monotônicos).",
        "- **Escopo metodológico:** este ensaio valida a infraestrutura, o isolamento de revisões, a máquina de estados, o orçamento e o comportamento relativo entre `C2B`, `C3` e `C4A` em ambiente determinístico offline. Para extrair taxas reais de acerto semântico em linguagem aberta, basta plugar um provedor de LLM na interface `ReasoningBackend`.",
        "",
        "## 1. Placar separado (Descoberta vs. Governança/Integridade) e custo",
        "",
        "| Configuração | Descoberta | Governança/Regras | Total | Falsos positivos | Leituras | Buscas | Tokens (leitura) | Prep (ms) | Decisão (ms) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for cfg in ("C2B", "C3", "C4A"):
        e = evals[cfg]
        b = e["budget"]
        lines.append(
            f"| **{cfg}** | {e['discovery_score']}/{e['discovery_total']} | "
            f"{e['governance_score']}/{e['governance_total']} | {e['score']}/{e['total']} | "
            f"{e['false_positives']} | {b['scene_reads']} | {b['search_calls']} | "
            f"{b['estimated_tokens_read']} | {b.get('prep_time_ms', 0.0)} | "
            f"{b.get('decision_time_ms', b['wall_time_ms'])} |"
        )

    lines.extend(
        [
            "",
            "## 2. Diagrama de Venn de descobertas e integridade",
            "",
            f"- **Comum às três (`C2B ∩ C3 ∩ C4A` · {len(venn['all_passed'])}):** {', '.join(venn['all_passed']) or '—'}",
            f"- **Ganho estrutural (`(C3 ∩ C4A) \\ C2B` · {len(venn['c4a_and_c3_not_c2b'])}):** {', '.join(venn['c4a_and_c3_not_c2b']) or '—'}",
            f"- **Paridade de busca em texto bruto supera estrutura sem varredura (`(C2B ∩ C4A) \\ C3` · {len(venn['c4a_and_c2b_not_c3'])}):** {', '.join(venn['c4a_and_c2b_not_c3']) or '—'}",
            f"- **Exclusivo de `C4A` (`C4A \\ (C2B ∪ C3)` · {len(venn['c4a_only'])}):** {', '.join(venn['c4a_only']) or '—'}",
            f"- **Exclusivo de `C2B` / `C3` / nenhum:** C2B={len(venn['c2b_only'])}, C3={len(venn['c3_only'])}, Nenhum={len(venn['none_passed'])}",
            "",
            "## 3. Matriz caso a caso (com via de descoberta e 1º ponto de falha)",
            "",
            "| Caso | C2B | C3 | C4A |",
            "|---|---|---|---|",
        ]
    )

    for cid in all_cases:
        cells = []
        for cfg in ("C2B", "C3", "C4A"):
            c = evals[cfg]["cases"][cid]
            if c["status"] == "pass":
                cells.append(f"PASS ({c['discovery_via']})")
            else:
                cells.append(f"{c['status'].upper()} [{c['first_failure_point']}]")
        lines.append(f"| `{cid}` | {cells[0]} | {cells[1]} | {cells[2]} |")

    lines.extend(["", "## 4. Diagnóstico por configuração (incluindo etapas não executadas)", ""])
    for cfg in ("C2B", "C3", "C4A"):
        fp = evals[cfg]["failure_points"]
        summary = ", ".join(f"{k}: {v}" for k, v in sorted(fp.items())) or "nenhuma falha"
        lines.append(f"- **{cfg}:** {summary}")

    return "\n".join(lines) + "\n"
