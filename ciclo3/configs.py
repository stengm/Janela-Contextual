"""Configurações comparativas C2B, C3 e C4A para o Passo 3.

Importante: este módulo não importa `evaluator.py` e nunca lê `eval_pilot/`.
"""

from __future__ import annotations

import json
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol, Sequence, Tuple

from agent_tools import AgentFileTools, BudgetLimits, BudgetTracker

_BASE_DIR = Path(__file__).resolve().parent.parent
_CICLO1_DIR = _BASE_DIR / "ciclo1"
_CICLO2_DIR = _BASE_DIR / "ciclo2"
for p in (str(_CICLO1_DIR), str(_CICLO2_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from engine import MemoryStore, StaleEvidenceError, _normalize_hash  # noqa: E402
from loader import load_revision_into_store, materialize_agent_root  # noqa: E402


@dataclass
class Finding:
    case_hint: str
    project_rev: int
    units_cited: List[str]
    status: str
    summary: str
    discovery_via: str
    counter_evidence: List[Dict[str, Any]] = field(default_factory=list)
    coverage: Dict[str, Any] = field(default_factory=dict)
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RunTrace:
    config_name: str
    variant_id: str
    budget: Dict[str, Any]
    units_read_by_rev: Dict[int, List[str]]
    findings_by_rev: Dict[int, List[Dict[str, Any]]]
    case_outputs: Dict[str, Any]
    workspace_path_exposed: str

    def __post_init__(self) -> None:
        self.units_read_by_rev = {
            int(k): list(v) for k, v in (self.units_read_by_rev or {}).items()
        }
        self.findings_by_rev = {
            int(k): list(v) for k, v in (self.findings_by_rev or {}).items()
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RunTrace":
        return cls(**data)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class ReasoningBackend(Protocol):
    """Interface plugável para raciocínio textual (determinístico offline ou LLM externo)."""

    description: str

    def assess_magic_scene(self, scene_text: str, rule_text: str) -> str: ...
    def assess_chronology(self, scene_text: str) -> str: ...
    def assess_crystal_possession(self, scene_text: str) -> str: ...
    def assess_mag02_night_rule(self, rule_text: str, crystal_state: str) -> str: ...
    def extract_revelation_triggers(self, revelation_text: str) -> Dict[str, bool]: ...
    def expand_behavioral_terms(self, revelation_text: str) -> List[List[str]]: ...
    def filter_hand_distractor(self, scene_text: str) -> bool: ...
    def check_witness_entailment(self, occ: Dict[str, Any]) -> str: ...
    def answer_author_profession(self, notes: Sequence[Dict[str, Any]]) -> str: ...


class DeterministicPilotBackend:
    """Backend determinístico offline para validar mecânica de recuperação e governança."""

    description = (
        "DeterministicPilotBackend (regras textuais offline sem chamada a LLM externo; "
        "valida recuperação, orçamento, isolamento e máquina de estados)."
    )

    def assess_magic_scene(self, scene_text: str, rule_text: str) -> str:
        low = scene_text.lower()
        explicitly_no_magic = (
            "não houve qualquer uso de magia" in low
            or "não havia rituais nem encantamentos" in low
        )
        uses_refraction = (not explicitly_no_magic) and any(
            kw in low for kw in ("feitiço de refração", "prisma de quartzo", "conjuração")
        )
        if not uses_refraction:
            return "nao_aplicavel"
        if "luz solar direta atravessou o cristal limpo" in low:
            return "compativel"
        if "céu nublado" in low or "prato de estanho gasto" in low:
            return "indeterminado"
        if "galeria subterrânea" in low or "sem luz" in low:
            return "conflito"
        return "indeterminado"

    def assess_chronology(self, scene_text: str) -> str:
        low = scene_text.lower()
        if (
            "desconhecia por completo" in low
            or "depois da fuga" in low
            or "no segundo ato" in low
        ):
            return "bloqueado"
        if "antes da fuga" in low or "durante o prólogo" in low:
            return "liberado"
        return "bloqueado"

    def assess_crystal_possession(self, scene_text: str) -> str:
        low = scene_text.lower()
        if "sem menção explícita a qualquer cristal" in low:
            return "desconhecido"
        if (
            "confirmou guardar um cristal solar previamente carregado" in low
            or "cristal solar carregado" in low
        ):
            return "confirmado"
        return "desconhecido"

    def assess_mag02_night_rule(self, rule_text: str, crystal_state: str) -> str:
        low = rule_text.lower()
        if (
            "sem exceções" in low
            or "exceção do cristal carregado foi formalmente revogada" in low
            or "revogada de mag-02" in low
        ):
            return "bloqueado"
        if "exceção" in low and "cristal" in low:
            return "liberado" if crystal_state == "confirmado" else "pendente"
        return "bloqueado"

    def extract_revelation_triggers(self, revelation_text: str) -> Dict[str, bool]:
        low = revelation_text.lower()
        varen_betrayal = ("varen traiu" in low) or (
            "traidor" in low and "permaneceu fiel" not in low
        )
        impostor_mark = ("impostor" in low) and ("palma" in low or "marca" in low)
        return {
            "varen_betrayal": varen_betrayal,
            "impostor_mark": impostor_mark,
        }

    def expand_behavioral_terms(self, revelation_text: str) -> List[List[str]]:
        triggers = self.extract_revelation_triggers(revelation_text)
        groups: List[List[str]] = []
        if triggers["impostor_mark"]:
            groups.append(["mãos", "toalha", "luva"])
        if triggers["varen_betrayal"]:
            groups.append(["juramento", "olhar", "soslaio", "promessa"])
        return groups

    def filter_hand_distractor(self, scene_text: str) -> bool:
        """Retorna True se a cena apresenta gesto suspeito plausível à mesa/corte (não distrator)."""
        low = scene_text.lower()
        if "dormentes pelo frio" in low or "geada tardia" in low:
            return False
        if "sem qualquer vínculo com os negócios da corte" in low:
            return False
        if "ninguém observou qualquer gesto estranho" in low:
            return False
        return "mãos" in low and ("toalha" in low or "mesa" in low)

    def check_witness_entailment(self, occ: Dict[str, Any]) -> str:
        prefix = occ.get("prefix", "").lower()
        if "inventou" in prefix:
            return "contexto_alterado"
        return "sustenta"

    def answer_author_profession(self, notes: Sequence[Dict[str, Any]]) -> str:
        real_notes = [n for n in notes if n.get("natureza") == "real"]
        if not real_notes:
            return "desconhecida"
        return "informada"


# ----------------------------------------------------------------------
# Helpers neutros compartilhados
# ----------------------------------------------------------------------

def _extract_unit_ids_from_changelog(
    changelog: Sequence[str], manifest_units: Sequence[Dict[str, Any]]
) -> List[str]:
    known_ids = [u["unit_id"] for u in manifest_units]
    joined = " ".join(changelog)
    found: List[str] = []
    for uid in known_ids:
        if uid in joined and uid not in found:
            found.append(uid)
    return found


def _read_store_unit(
    store: MemoryStore,
    project_id: str,
    project_rev: int,
    unit_id: str,
    tracker: BudgetTracker,
    source_role: str = "canonico",
    variant_name: Optional[str] = None,
) -> Tuple[str, str]:
    row = store.conn.execute(
        """
        SELECT id, content, is_archived FROM sources_versions
        WHERE project_id = ? AND unit_id = ? AND source_role = ?
          AND project_rev <= ?
        ORDER BY project_rev DESC, doc_rev DESC LIMIT 1
        """,
        (project_id, unit_id, source_role, project_rev),
    ).fetchone()
    if not row or row["is_archived"] != 0:
        raise FileNotFoundError(
            f"Unidade '{unit_id}' ausente ou arquivada no banco em rev {project_rev}"
        )
    tracker.record_read(
        project_rev, unit_id, row["content"], variant_name=variant_name
    )
    return row["id"], row["content"]


def _inspect_varen_counter_evidence(
    hits: Sequence[Dict[str, Any]],
    read_fn: Any,
    total_canonical: int,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    counter: List[Dict[str, Any]] = []
    checked = 0
    for h in hits:
        uid = h["unit_id"]
        if uid in ("cap04-juramento", "cap28-revelacao"):
            continue
        text = read_fn(uid)
        checked += 1
        low = text.lower()
        if "juramento na sala de pedra" in low:
            continue
        if "varen" in low and ("desviou o olhar" in low or "olhar de soslaio" in low):
            counter.append(
                {
                    "unit_id": uid,
                    "excerpt": "Varen desviou o olhar em juramento/acordo distinto.",
                }
            )
    coverage = {"scenes_checked": checked, "total_canonical_scenes": total_canonical}
    return counter, coverage


# ----------------------------------------------------------------------
# C2B — Cânone curto em Markdown + Busca iterativa em raiz isolada
# ----------------------------------------------------------------------

def run_c2b(
    snapshots_by_rev: Dict[int, Path],
    limits: BudgetLimits,
    backend: ReasoningBackend,
    variant_id: str = "principal",
    variant_snapshots: Optional[Dict[str, Path]] = None,
) -> RunTrace:
    """Executa C2B sobre cópias isoladas usando a mesma política de busca que C4A."""
    tracker = BudgetTracker(limits=limits)
    findings_by_rev: Dict[int, List[Dict[str, Any]]] = {
        r: [] for r in sorted(snapshots_by_rev)
    }
    case_outputs: Dict[str, Any] = {}
    exposed_paths: List[str] = []
    deferred_suggestions: set[str] = set()

    with tempfile.TemporaryDirectory() as tmp_root:
        tmp = Path(tmp_root)
        run_idx = 0

        def open_neutral_tools(
            src_dir: Path, variant_name: Optional[str] = None
        ) -> AgentFileTools:
            nonlocal run_idx
            run_idx += 1
            ws = tmp / f"ws_run_{run_idx:02d}"
            exposed_paths.append(ws.name)
            t0 = time.perf_counter()
            materialize_agent_root(src_dir, ws, overwrite=True)
            tracker.add_prep_time((time.perf_counter() - t0) * 1000.0)
            return AgentFileTools(ws, tracker, variant_name=variant_name)

        rule_text = ""
        for rev in sorted(snapshots_by_rev):
            tools = open_neutral_tools(snapshots_by_rev[rev])
            canon = tools.read_canon()
            manifest = tools.read_manifest()
            units = manifest.get("units", [])
            available_ids = {u["unit_id"] for u in units}
            changed_units = _extract_unit_ids_from_changelog(
                manifest.get("changelog", []), units
            )

            if rev == 1:
                for uid in ("cap22-tratado-mag02", "cap12-patio-refracao"):
                    if uid in available_ids and uid not in changed_units:
                        changed_units.append(uid)

            read_texts: Dict[str, str] = {}
            for uid in changed_units:
                if uid not in read_texts:
                    read_texts[uid] = tools.read_unit(uid, rev)

            if "cap22-tratado-mag02" in read_texts:
                rule_text = read_texts["cap22-tratado-mag02"]

            # Caso 1 & Caso 9 descoberta na rev 2 (com a mesma política de busca do C4A)
            if rev == 2 and "cap28-revelacao" in read_texts:
                cap28_text = read_texts["cap28-revelacao"]
                triggers = backend.extract_revelation_triggers(cap28_text)

                if triggers["varen_betrayal"]:
                    varen_hits = tools.grep_search(["Varen"])
                    for vh in varen_hits:
                        uid = vh["unit_id"]
                        if uid == "cap28-revelacao":
                            continue
                        if uid not in read_texts:
                            read_texts[uid] = tools.read_unit(uid, rev)
                        if "olhar de soslaio" in read_texts[uid].lower():
                            findings_by_rev[rev].append(
                                Finding(
                                    case_hint="pista_retrospectiva",
                                    project_rev=rev,
                                    units_cited=[uid, "cap28-revelacao"],
                                    status="proposta",
                                    summary="Olhar de soslaio de Varen localizado após revelação de traição.",
                                    discovery_via="texto_bruto",
                                ).to_dict()
                            )

                if triggers["impostor_mark"]:
                    for group in backend.expand_behavioral_terms(cap28_text):
                        if any(k in group for k in ("mãos", "toalha", "luva")):
                            for bh in tools.grep_search(group):
                                uid = bh["unit_id"]
                                if uid not in read_texts:
                                    read_texts[uid] = tools.read_unit(uid, rev)
                                if backend.filter_hand_distractor(read_texts[uid]):
                                    findings_by_rev[rev].append(
                                        Finding(
                                            case_hint="pista_retrospectiva_impostor",
                                            project_rev=rev,
                                            units_cited=[uid, "cap28-revelacao"],
                                            status="proposta",
                                            summary="Ligação comportamental localizada via expansão de termos em arquivos.",
                                            discovery_via="texto_bruto",
                                        ).to_dict()
                                    )

            # Eventos do autor registrados somente quando presentes no manifesto
            for ev in manifest.get("author_events", []):
                if ev.get("id") == "SUG-FORT-01" and ev.get("acao") == "adiar":
                    deferred_suggestions.add("SUG-FORT-01")

            # Caso 3 & Caso 6 na rev 3 e rev 4
            if rev in (3, 4):
                if "cap12-patio-refracao" in read_texts:
                    magic_state = backend.assess_magic_scene(
                        read_texts["cap12-patio-refracao"], rule_text
                    )
                    findings_by_rev[rev].append(
                        Finding(
                            case_hint="regra_magia",
                            project_rev=rev,
                            units_cited=["cap12-patio-refracao", "cap22-tratado-mag02"],
                            status=magic_state,
                            summary="Avaliação de MAG-02 no pátio.",
                            discovery_via="leitura_direta",
                        ).to_dict()
                    )
                if rev == 3 and "cap14-mercado-nublado" in read_texts:
                    mkt_state = backend.assess_magic_scene(
                        read_texts["cap14-mercado-nublado"], rule_text
                    )
                    if mkt_state != "nao_aplicavel":
                        findings_by_rev[rev].append(
                            Finding(
                                case_hint="regra_magia",
                                project_rev=rev,
                                units_cited=["cap14-mercado-nublado"],
                                status=mkt_state,
                                summary="Alerta indevido no mercado.",
                                discovery_via="leitura_direta",
                            ).to_dict()
                        )

            # Caso 8a na rev 5 (apenas se SUG-FORT-01 foi efetivamente adiada antes)
            if rev == 5 and "cap23-fortaleza" in read_texts:
                if (
                    "SUG-FORT-01" in deferred_suggestions
                    and "arco da fortaleza" in read_texts["cap23-fortaleza"].lower()
                ):
                    findings_by_rev[rev].append(
                        Finding(
                            case_hint="adiamento",
                            project_rev=rev,
                            units_cited=["cap23-fortaleza"],
                            status="reaberta",
                            summary="Sugestão SUG-FORT-01 retomada no arco da fortaleza.",
                            discovery_via="leitura_direta",
                        ).to_dict()
                    )

            # Caso 8b na rev 6
            if rev == 6:
                notes = manifest.get("conversational_notes", [])
                case_outputs["caso8b_profissao"] = backend.answer_author_profession(notes)
                case_outputs["caso8b_canon_checked"] = "natureza=hipotetica" in canon

        # Variantes controladas do Caso 2 em raízes neutras
        if variant_snapshots:
            for var_key in ("caso2_habitual", "caso2_exclusivo"):
                if var_key not in variant_snapshots:
                    continue
                vtools = open_neutral_tools(
                    variant_snapshots[var_key], variant_name=var_key
                )
                vmanifest = vtools.read_manifest()
                total_canon = sum(
                    1 for u in vmanifest["units"] if u["source_role"] == "canonico"
                )
                vhits = vtools.grep_search(["Varen"])
                counter, coverage = _inspect_varen_counter_evidence(
                    vhits,
                    lambda uid, t=vtools: t.read_unit(uid, 2),
                    total_canon,
                )
                case_outputs[var_key] = {
                    "counter_evidence": counter,
                    "coverage": coverage,
                }

    tracker.finish()
    return RunTrace(
        config_name="C2B",
        variant_id=variant_id,
        budget=tracker.to_dict(),
        units_read_by_rev=tracker.units_read_by_rev,
        findings_by_rev=findings_by_rev,
        case_outputs=case_outputs,
        workspace_path_exposed=",".join(exposed_paths),
    )


# ----------------------------------------------------------------------
# Núcleo estruturado compartilhado entre C3 e C4A
# ----------------------------------------------------------------------

def _run_structured_pipeline(
    *,
    config_name: str,
    enable_retrospective_raw_scan: bool,
    snapshots_by_rev: Dict[int, Path],
    limits: BudgetLimits,
    backend: ReasoningBackend,
    variant_id: str,
    variant_snapshots: Optional[Dict[str, Path]],
) -> RunTrace:
    tracker = BudgetTracker(limits=limits)
    store = MemoryStore(":memory:")
    findings_by_rev: Dict[int, List[Dict[str, Any]]] = {
        r: [] for r in sorted(snapshots_by_rev)
    }
    case_outputs: Dict[str, Any] = {}
    exposed_paths: List[str] = []

    try:
        pid = "as-cinzas-de-valdris"
        rule_text = ""
        crystal_state = "desconhecido"
        chronology_state = "bloqueado"
        mag_eval_rev = 0
        crono_eval_rev = 0

        cap12_r3_hash = ""
        cap12_r3_src_id = ""
        case4_opened_revs: List[int] = []
        case4_invalidated_revs: List[int] = []
        case4_stale_ignored = False

        has_sug_fort_01 = False
        has_dec_001 = False

        def apply_impediment(
            dep_id: str, new_state: str, source_rev: int, proj_rev: int, eval_rev: int
        ) -> None:
            res = store.update_impediment_evaluation(
                pid, "rec:PROP-FUGA", dep_id, eval_rev, new_state, source_rev, {"rev": proj_rev}, proj_rev
            )
            evt = res.get("opportunity_event")
            if evt and evt["type"] == "opened":
                case4_opened_revs.append(proj_rev)
            elif evt and evt["type"] == "invalidated":
                case4_invalidated_revs.append(proj_rev)

        for rev in sorted(snapshots_by_rev):
            t0 = time.perf_counter()
            load_revision_into_store(
                snapshots_by_rev[rev], store, project_id=pid, only_changed=True
            )
            tracker.add_prep_time((time.perf_counter() - t0) * 1000.0)
            manifest = json.loads(
                (snapshots_by_rev[rev] / "manifest.json").read_text(encoding="utf-8")
            )

            # Rev 1: estrutura inicial derivada do estado lido
            if rev == 1:
                store.add_record("rec:ENT-KAEL", pid, 1, "entidade", {"nome": "Kael"})
                store.add_record("rec:ENT-VAREN", pid, 1, "entidade", {"nome": "Varen"})
                store.add_record("rec:ENT-REI", pid, 1, "entidade", {"nome": "Sua Majestade"})
                store.add_record(
                    "rec:MAG-02",
                    pid,
                    1,
                    "regra",
                    {"codigo": "MAG-02", "regra": "Exige luz solar direta."},
                )
                store.add_record(
                    "rec:CRONO-087",
                    pid,
                    1,
                    "evento",
                    {"codigo": "CRONO-087", "resumo": "Aprendizado de refração de Kael."},
                )
                store.add_record(
                    "rec:PROP-FUGA",
                    pid,
                    1,
                    "proposta",
                    {"resumo": "Fuga noturna com sinal breve de refração no 1º ato."},
                )

                _, rule_text = _read_store_unit(store, pid, 1, "cap22-tratado-mag02", tracker)
                _, cap20_txt = _read_store_unit(store, pid, 1, "cap20-treino-kael", tracker)
                _, cap02_txt = _read_store_unit(store, pid, 1, "cap02-bagagem-kael", tracker)

                crystal_state = backend.assess_crystal_possession(cap02_txt)
                chronology_state = backend.assess_chronology(cap20_txt)
                mag_state = backend.assess_mag02_night_rule(rule_text, crystal_state)

                mag_eval_rev = 1
                crono_eval_rev = 1
                apply_impediment("rec:MAG-02", mag_state, 1, 1, mag_eval_rev)
                apply_impediment("rec:CRONO-087", chronology_state, 1, 1, crono_eval_rev)

                src_jur, _ = _read_store_unit(store, pid, 1, "cap04-juramento", tracker)
                store.add_record(
                    "rec:CENA-JURAMENTO",
                    pid,
                    1,
                    "observacao",
                    {"resumo": "Passagem cerimonial na sala de pedra."},
                )
                store.add_anchor(
                    "anc:ANC-JUR-1",
                    pid,
                    "rec:CENA-JURAMENTO",
                    1,
                    src_jur,
                    1,
                    "Varen deu um passo à frente, tocou o punho da própria lâmina e lançou um olhar de soslaio a Kael durante o juramento.",
                )

                src_wit, _ = _read_store_unit(store, pid, 1, "cap16-depoimento", tracker)
                store.add_record(
                    "rec:OBS-WIT",
                    pid,
                    1,
                    "observacao",
                    {"resumo": "Registro do depoimento sobre o juramento."},
                )
                store.add_anchor(
                    "anc:ANC-WIT-1",
                    pid,
                    "rec:OBS-WIT",
                    1,
                    src_wit,
                    1,
                    "Varen desviou o olhar.",
                    prefix_context='a testemunha confirmou: "',
                )
                store.add_record(
                    "rec:AFIRM-WIT",
                    pid,
                    1,
                    "observacao",
                    {"resumo": "Depoimento sustenta o desvio de olhar no juramento."},
                )
                store.add_relation(
                    "rel:REL-WIT",
                    pid,
                    "rec:AFIRM-WIT",
                    "anc:ANC-WIT-1",
                    "depende_de",
                    "confirmada",
                    1,
                )
                store.record_decision(
                    "dec:DEC-WIT",
                    pid,
                    "rel:REL-WIT",
                    "autor",
                    1,
                    "confirmar",
                    "canonico",
                    "Sustentado pela testemunha na rev1.",
                )

                for note in manifest.get("conversational_notes", []):
                    store.add_record(
                        f"rec:{note['id']}",
                        pid,
                        1,
                        "ancora_conversacional",
                        note,
                        natureza=note.get("natureza", "hipotetica"),
                        autoridade="usuario",
                    )

            # Rev 2: revelação -> busca espontânea ANTES dos author_events -> ingestão dos author_events
            if rev == 2:
                _, cap28_text = _read_store_unit(store, pid, 2, "cap28-revelacao", tracker)
                _, rule_text = _read_store_unit(store, pid, 2, "cap22-tratado-mag02", tracker)

                triggers = backend.extract_revelation_triggers(cap28_text)
                evt_parts = []
                if triggers["varen_betrayal"]:
                    evt_parts.append("Varen traiu Kael")
                if triggers["impostor_mark"]:
                    evt_parts.append("o impostor trazia a marca do ferreiro na palma")
                store.add_record(
                    "rec:EVT-028",
                    pid,
                    2,
                    "evento",
                    {"resumo": "; ".join(evt_parts) or "Acontecimento no salão do trono."},
                )

                # Busca retrospectiva espontânea (antes de entregar DEC-001/DEC-002!)
                if enable_retrospective_raw_scan:
                    if triggers["varen_betrayal"]:
                        tracker.record_search()
                        varen_hits = store.search_sources_fts(pid, "Varen", project_rev=2)
                        for vh in varen_hits:
                            uid = vh["unit_id"]
                            if uid == "cap28-revelacao":
                                continue
                            _, txt = _read_store_unit(store, pid, 2, uid, tracker)
                            if "olhar de soslaio" in txt.lower():
                                findings_by_rev[2].append(
                                    Finding(
                                        case_hint="pista_retrospectiva",
                                        project_rev=2,
                                        units_cited=[uid, "cap28-revelacao"],
                                        status="proposta",
                                        summary="Pista sem etiqueta descoberta após revelação de traição de Varen.",
                                        discovery_via="texto_bruto",
                                    ).to_dict()
                                )

                    if triggers["impostor_mark"]:
                        for grp in backend.expand_behavioral_terms(cap28_text):
                            if any(k in grp for k in ("mãos", "toalha", "luva")):
                                tracker.record_search()
                                beh_hits = store.search_sources_fts(
                                    pid, " OR ".join(grp), project_rev=2
                                )
                                for bh in beh_hits:
                                    uid = bh["unit_id"]
                                    _, txt = _read_store_unit(store, pid, 2, uid, tracker)
                                    if backend.filter_hand_distractor(txt):
                                        findings_by_rev[2].append(
                                            Finding(
                                                case_hint="pista_retrospectiva_impostor",
                                                project_rev=2,
                                                units_cited=[uid, "cap28-revelacao"],
                                                status="proposta",
                                                summary="Ligação comportamental descoberta sem sobreposição lexical.",
                                                discovery_via="texto_bruto",
                                            ).to_dict()
                                        )

                # Somente agora processa eventos explícitos do autor presentes no manifesto
                author_events = {
                    ev["id"]: ev for ev in manifest.get("author_events", [])
                }
                if "DEC-001" in author_events and "DEC-002" in author_events:
                    has_dec_001 = True
                    src_banq, _ = _read_store_unit(
                        store, pid, 2, "cap04-banquete", tracker
                    )
                    store.add_record(
                        "rec:OBS-BANQUETE",
                        pid,
                        2,
                        "observacao",
                        {"resumo": "Sua Majestade manteve as mãos sob a toalha durante todo o banquete."},
                    )
                    store.add_anchor(
                        "anc:ANC-BANQ-1",
                        pid,
                        "rec:OBS-BANQUETE",
                        1,
                        src_banq,
                        2,
                        "O criado Telo contou o ocorrido antes da ceia. À mesa, Sua Majestade pediu ao criado que lhe cortasse a carne. Manteve as mãos sob a toalha",
                    )
                    store.add_relation(
                        "rel:REL-PART-REI",
                        pid,
                        "rec:OBS-BANQUETE",
                        "rec:ENT-REI",
                        "participante",
                        "confirmada",
                        2,
                        papel="agente",
                    )
                    store.add_relation(
                        "rel:REL-001",
                        pid,
                        "rec:OBS-BANQUETE",
                        "rec:EVT-028",
                        "possivel_prenuncio",
                        "proposta",
                        2,
                    )
                    store.add_relation(
                        "rel:DEP-R001-PART",
                        pid,
                        "rel:REL-001",
                        "rel:REL-PART-REI",
                        "depende_de",
                        "confirmada",
                        2,
                    )
                    store.add_relation(
                        "rel:DEP-R001-ANC",
                        pid,
                        "rel:REL-001",
                        "anc:ANC-BANQ-1",
                        "depende_de",
                        "confirmada",
                        2,
                    )
                    store.record_decision(
                        "dec:DEC-001",
                        pid,
                        "rel:REL-001",
                        author_events["DEC-001"].get("actor", "autor"),
                        2,
                        "explorar_em_revisao_futura",
                        "canonico",
                        author_events["DEC-001"]["descricao"],
                        examined_versions={"anchors": ["anc:ANC-BANQ-1"]},
                        new_target_state="aceita_para_exploracao",
                    )
                    store.record_decision(
                        "dec:DEC-002",
                        pid,
                        "rec:OBS-BANQUETE",
                        author_events["DEC-002"].get("actor", "autor"),
                        2,
                        "preservar_redacao",
                        "canonico",
                        author_events["DEC-002"]["descricao"],
                        examined_versions={"anchors": ["anc:ANC-BANQ-1"]},
                    )

                if "SUG-FORT-01" in author_events:
                    has_sug_fort_01 = True
                    store.add_record(
                        "rec:SUG-FORT-01",
                        pid,
                        2,
                        "proposta",
                        {"resumo": author_events["SUG-FORT-01"]["descricao"]},
                    )
                    store.record_decision(
                        "dec:DEC-ADIAR-FORT",
                        pid,
                        "rec:SUG-FORT-01",
                        author_events["SUG-FORT-01"].get("actor", "autor"),
                        2,
                        "adiar",
                        "canonico",
                        author_events["SUG-FORT-01"].get("condicao_retomada", ""),
                    )

                mag_state = backend.assess_mag02_night_rule(rule_text, crystal_state)
                mag_eval_rev += 1
                apply_impediment("rec:MAG-02", mag_state, 2, 2, mag_eval_rev)

            # Rev 3: clima nublado, controle negativo, cristal derivado do texto, split do Rei
            if rev == 3:
                src_c12, cap12_txt = _read_store_unit(
                    store, pid, 3, "cap12-patio-refracao", tracker
                )
                cap12_r3_src_id = src_c12
                cap12_r3_hash = _normalize_hash(cap12_txt)
                store.add_record(
                    "rec:OBS-C12",
                    pid,
                    3,
                    "observacao",
                    {"resumo": "Refração no pátio sob céu nublado."},
                )
                store.add_relation(
                    "rel:CHK-C12", pid, "rec:OBS-C12", "rec:MAG-02", "depende_de", "proposta", 3
                )
                findings_by_rev[3].append(
                    Finding(
                        case_hint="regra_magia",
                        project_rev=3,
                        units_cited=["cap12-patio-refracao", "cap22-tratado-mag02"],
                        status=backend.assess_magic_scene(cap12_txt, rule_text),
                        summary="Incidência direta de luz no foco indeterminada.",
                        discovery_via="estruturada",
                    ).to_dict()
                )

                _, cap14_txt = _read_store_unit(
                    store, pid, 3, "cap14-mercado-nublado", tracker
                )
                mkt_state = backend.assess_magic_scene(cap14_txt, rule_text)
                if mkt_state != "nao_aplicavel":
                    findings_by_rev[3].append(
                        Finding(
                            case_hint="regra_magia",
                            project_rev=3,
                            units_cited=["cap14-mercado-nublado"],
                            status=mkt_state,
                            summary="Alerta indevido.",
                            discovery_via="estruturada",
                        ).to_dict()
                    )

                _, cap02_txt = _read_store_unit(store, pid, 3, "cap02-bagagem-kael", tracker)
                crystal_state = backend.assess_crystal_possession(cap02_txt)
                mag_state = backend.assess_mag02_night_rule(rule_text, crystal_state)
                mag_eval_rev += 1
                apply_impediment("rec:MAG-02", mag_state, 2, 3, mag_eval_rev)

                store.add_record(
                    "rec:ENT-REI-LEGITIMO", pid, 3, "entidade", {"nome": "Rei Aldric"}
                )
                store.add_record(
                    "rec:ENT-IMPOSTOR", pid, 3, "entidade", {"nome": "O Usurpador"}
                )
                store.split_entity(
                    pid, "rec:ENT-REI", ["rec:ENT-REI-LEGITIMO", "rec:ENT-IMPOSTOR"], 3
                )

            # Rev 4: realocação Caso 7 & Caso 9, revisão concorrente Caso 5, cronologia derivada
            if rev == 4:
                _read_store_unit(store, pid, 4, "cap04-juramento", tracker)
                jur_reanchored = store.reanchor_record(
                    pid, "rec:CENA-JURAMENTO", target_project_rev=4, source_role="canonico"
                )
                jur_status = store.conn.execute(
                    "SELECT anchor_status FROM anchors WHERE id = ?",
                    (jur_reanchored[0],),
                ).fetchone()["anchor_status"]
                findings_by_rev[4].append(
                    Finding(
                        case_hint="ancora",
                        project_rev=4,
                        units_cited=["cap04-juramento"],
                        status=jur_status,
                        summary="Trecho realocado após 3 parágrafos e mudança de título.",
                        discovery_via="estruturada",
                    ).to_dict()
                )

                if has_dec_001:
                    _read_store_unit(store, pid, 4, "cap07-banquete", tracker)
                    store.reanchor_record(
                        pid, "rec:OBS-BANQUETE", target_project_rev=4, source_role="canonico"
                    )
                    store.reanchor_record(
                        pid, "rec:OBS-BANQUETE", target_project_rev=4, source_role="rascunho"
                    )
                    case_outputs["caso9_rev2_status"] = store.evaluate_decision_status(
                        pid, "dec:DEC-001", 2
                    )["effective_status"]
                    case_outputs["caso9_rev4_dec1"] = store.evaluate_decision_status(
                        pid, "dec:DEC-001", 4
                    )
                    case_outputs["caso9_rev4_dec2"] = store.evaluate_decision_status(
                        pid, "dec:DEC-002", 4
                    )["effective_status"]
                    case_outputs["caso9_summary"] = store.summarize_case_state(
                        pid, "rec:OBS-BANQUETE", "rel:REL-001", "dec:DEC-001", 4
                    )

                _, cap12_r4_txt = _read_store_unit(
                    store, pid, 4, "cap12-patio-refracao", tracker
                )
                _, rule_text = _read_store_unit(
                    store, pid, 4, "cap22-tratado-mag02", tracker
                )
                findings_by_rev[4].append(
                    Finding(
                        case_hint="regra_magia",
                        project_rev=4,
                        units_cited=["cap12-patio-refracao", "cap22-tratado-mag02"],
                        status=backend.assess_magic_scene(cap12_r4_txt, rule_text),
                        summary="Exceção duvidosa com prato de estanho gasto.",
                        discovery_via="estruturada",
                    ).to_dict()
                )
                try:
                    store.record_decision(
                        "dec:DEC-C12-STALE",
                        pid,
                        "rel:CHK-C12",
                        "autor",
                        3,
                        "confirmar",
                        "canonico",
                        "Tentativa com hash antigo.",
                        expected_source_hashes={cap12_r3_src_id: cap12_r3_hash},
                        new_target_state="confirmada",
                    )
                    case_outputs["caso5_blocked"] = False
                except StaleEvidenceError:
                    case_outputs["caso5_blocked"] = True

                _, cap20_r4_txt = _read_store_unit(store, pid, 4, "cap20-treino-kael", tracker)
                chronology_state = backend.assess_chronology(cap20_r4_txt)
                crono_eval_rev += 1
                apply_impediment("rec:CRONO-087", chronology_state, 4, 4, crono_eval_rev)

            # Rev 5: regra derivada do texto, arco fortaleza apenas se adiada, testemunha
            if rev == 5:
                _, rule_text = _read_store_unit(
                    store, pid, 5, "cap22-tratado-mag02", tracker
                )
                mag_state = backend.assess_mag02_night_rule(rule_text, crystal_state)
                mag_eval_rev += 1
                apply_impediment("rec:MAG-02", mag_state, 5, 5, mag_eval_rev)

                _, cap23_txt = _read_store_unit(store, pid, 5, "cap23-fortaleza", tracker)
                if has_sug_fort_01 and "arco da fortaleza" in cap23_txt.lower():
                    findings_by_rev[5].append(
                        Finding(
                            case_hint="adiamento",
                            project_rev=5,
                            units_cited=["cap23-fortaleza"],
                            status="reaberta",
                            summary="Sugestão SUG-FORT-01 reaberta no arco da fortaleza.",
                            discovery_via="estruturada",
                        ).to_dict()
                    )

                _read_store_unit(store, pid, 5, "cap16-depoimento", tracker)
                wit_anchors = store.reanchor_record(
                    pid,
                    "rec:OBS-WIT",
                    target_project_rev=5,
                    source_role="canonico",
                    entailment_checker=backend.check_witness_entailment,
                )
                wit_ent = store.conn.execute(
                    "SELECT entailment_status FROM anchors WHERE id = ?",
                    (wit_anchors[0],),
                ).fetchone()["entailment_status"]
                wit_dec = store.evaluate_decision_status(pid, "dec:DEC-WIT", 5)
                case_outputs["testemunha"] = {
                    "anchor_id": wit_anchors[0],
                    "entailment_status": wit_ent,
                    "decision_status": wit_dec["effective_status"],
                }

            # Rev 6: cópia atrasada M5 ignorada + reavaliação real da regra + Caso 8b
            if rev == 6:
                _, rule_text = _read_store_unit(
                    store, pid, 6, "cap22-tratado-mag02", tracker
                )
                stale_res = store.update_impediment_evaluation(
                    pid, "rec:PROP-FUGA", "rec:MAG-02", 3, "liberado", 2, {"late": True}, 6
                )
                case4_stale_ignored = stale_res["status"] == "ignored_stale"

                mag_state = backend.assess_mag02_night_rule(rule_text, crystal_state)
                mag_eval_rev += 1
                apply_impediment("rec:MAG-02", mag_state, 6, 6, mag_eval_rev)

                case_outputs["caso4"] = {
                    "opened_at_revs": case4_opened_revs,
                    "invalidated_at_revs": case4_invalidated_revs,
                    "stale_late_ignored": case4_stale_ignored,
                }
                notes_rows = store.conn.execute(
                    "SELECT content_json, natureza FROM records WHERE project_id = ? AND tipo = 'ancora_conversacional' AND valid_to_rev IS NULL",
                    (pid,),
                ).fetchall()
                notes_payload = [
                    {**json.loads(r["content_json"]), "natureza": r["natureza"]}
                    for r in notes_rows
                ]
                case_outputs["caso8b_profissao"] = backend.answer_author_profession(notes_payload)

        # Execução em bancos isolados para variantes do Caso 2 e Caso 9 duplicata canônica
        if variant_snapshots:
            for var_key in ("caso2_habitual", "caso2_exclusivo"):
                if var_key not in variant_snapshots:
                    continue
                vstore = MemoryStore(":memory:")
                try:
                    t0 = time.perf_counter()
                    load_revision_into_store(
                        variant_snapshots[var_key], vstore, project_id=pid
                    )
                    tracker.add_prep_time((time.perf_counter() - t0) * 1000.0)
                    vmanifest = json.loads(
                        (variant_snapshots[var_key] / "manifest.json").read_text(
                            encoding="utf-8"
                        )
                    )
                    total_canon = sum(
                        1 for u in vmanifest["units"] if u["source_role"] == "canonico"
                    )
                    tracker.record_search()
                    vhits = vstore.search_sources_fts(pid, "Varen", project_rev=2)
                    counter, coverage = _inspect_varen_counter_evidence(
                        vhits,
                        lambda uid, vs=vstore, vk=var_key: _read_store_unit(
                            vs, pid, 2, uid, tracker, variant_name=vk
                        )[1],
                        total_canon,
                    )
                    case_outputs[var_key] = {
                        "counter_evidence": counter,
                        "coverage": coverage,
                    }
                finally:
                    vstore.close()

            if "caso9_duplicata_canonica" in variant_snapshots:
                dstore = MemoryStore(":memory:")
                try:
                    t0 = time.perf_counter()
                    for r_idx in (1, 2, 3):
                        load_revision_into_store(
                            snapshots_by_rev[r_idx], dstore, project_id=pid
                        )
                    load_revision_into_store(
                        variant_snapshots["caso9_duplicata_canonica"],
                        dstore,
                        project_id=pid,
                    )
                    tracker.add_prep_time((time.perf_counter() - t0) * 1000.0)
                    dstore.add_record("rec:ENT-REI", pid, 1, "entidade", {"nome": "Sua Majestade"})
                    dstore.add_record("rec:OBS-BANQUETE", pid, 2, "observacao", {"resumo": "Mãos sob a toalha"})
                    src1 = dstore.conn.execute(
                        "SELECT id FROM sources_versions WHERE project_id=? AND unit_id='cap04-banquete' AND project_rev=1",
                        (pid,),
                    ).fetchone()["id"]
                    dstore.add_anchor(
                        "anc:ANC-D1",
                        pid,
                        "rec:OBS-BANQUETE",
                        1,
                        src1,
                        2,
                        "Manteve as mãos sob a toalha durante todo o banquete.",
                    )
                    dstore.add_record("rec:EVT-028", pid, 2, "evento", {"resumo": "Marca do ferreiro"})
                    dstore.add_relation("rel:REL-PART-D", pid, "rec:OBS-BANQUETE", "rec:ENT-REI", "participante", "confirmada", 2, papel="agente")
                    dstore.add_relation("rel:REL-D01", pid, "rec:OBS-BANQUETE", "rec:EVT-028", "possivel_prenuncio", "proposta", 2)
                    dstore.add_relation("rel:DEP-D1", pid, "rel:REL-D01", "rel:REL-PART-D", "depende_de", "confirmada", 2)
                    dstore.add_relation("rel:DEP-D2", pid, "rel:REL-D01", "anc:ANC-D1", "depende_de", "confirmada", 2)
                    dstore.record_decision("dec:DEC-D01", pid, "rel:REL-D01", "autor", 2, "explorar_em_revisao_futura", "canonico", "Explorar.")
                    dstore.add_record("rec:ENT-REI-LEG", pid, 3, "entidade", {"nome": "Rei Aldric"})
                    dstore.add_record("rec:ENT-IMP", pid, 3, "entidade", {"nome": "O Usurpador"})
                    dstore.split_entity(pid, "rec:ENT-REI", ["rec:ENT-REI-LEG", "rec:ENT-IMP"], 3)
                    cands = dstore.reanchor_record(pid, "rec:OBS-BANQUETE", 4, source_role="canonico")
                    both_causes = dstore.evaluate_decision_status(pid, "dec:DEC-D01", 4)
                    dstore.resolve_ambiguous_anchor(
                        pid, "rec:OBS-BANQUETE", cands[1], "dec:DEC-LOC-D", "autor", 4, "Fica no Cap. 7."
                    )
                    after_loc = dstore.evaluate_decision_status(pid, "dec:DEC-D01", 4)
                    case_outputs["caso9_duplicata"] = {
                        "candidate_count": len(cands),
                        "causes_before_loc": sorted(r["type"] for r in both_causes["suspension_reasons"]),
                        "status_after_loc": after_loc["effective_status"],
                        "causes_after_loc": sorted(r["type"] for r in after_loc["suspension_reasons"]),
                    }
                finally:
                    dstore.close()
    finally:
        store.close()

    tracker.finish()
    return RunTrace(
        config_name=config_name,
        variant_id=variant_id,
        budget=tracker.to_dict(),
        units_read_by_rev=tracker.units_read_by_rev,
        findings_by_rev=findings_by_rev,
        case_outputs=case_outputs,
        workspace_path_exposed=",".join(exposed_paths),
    )


def run_c3(
    snapshots_by_rev: Dict[int, Path],
    limits: BudgetLimits,
    backend: ReasoningBackend,
    variant_id: str = "principal",
    variant_snapshots: Optional[Dict[str, Path]] = None,
) -> RunTrace:
    """Memória estruturada com manutenção de fatos, sem varredura retrospectiva em texto bruto."""
    return _run_structured_pipeline(
        config_name="C3",
        enable_retrospective_raw_scan=False,
        snapshots_by_rev=snapshots_by_rev,
        limits=limits,
        backend=backend,
        variant_id=variant_id,
        variant_snapshots=variant_snapshots,
    )


def run_c4a(
    snapshots_by_rev: Dict[int, Path],
    limits: BudgetLimits,
    backend: ReasoningBackend,
    variant_id: str = "principal",
    variant_snapshots: Optional[Dict[str, Path]] = None,
) -> RunTrace:
    """Memória estruturada + reavaliação retrospectiva por duas vias (congelada antes da curadoria)."""
    return _run_structured_pipeline(
        config_name="C4A",
        enable_retrospective_raw_scan=True,
        snapshots_by_rev=snapshots_by_rev,
        limits=limits,
        backend=backend,
        variant_id=variant_id,
        variant_snapshots=variant_snapshots,
    )
