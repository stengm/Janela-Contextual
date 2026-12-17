"""Auditoria offline do Passo 3. Somente cópias temporárias e bancos em memória."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ciclo3"))
from agent_tools import AgentFileTools, BudgetLimits, BudgetTracker
from configs import (DeterministicPilotBackend, MemoryStore, RunTrace, _read_store_unit,
                     run_c2b, run_c3, run_c4a)
from evaluator import evaluate_trace, load_ground_truth
from loader import materialize_agent_root

BASE = ROOT / "corpus_snapshots"
REVS = {r: BASE / f"rev{r}" for r in range(1, 7)}
VAR = {k: BASE / "variantes" / k for k in
       ("caso2_habitual", "caso2_exclusivo", "caso9_duplicata_canonica")}
GT = load_ground_truth(ROOT / "eval_pilot" / "ground_truth.json")
LIMITS = BudgetLimits(max_scene_reads=40, max_search_calls=30, max_chars_read=120000)


def read(path):
    return path.read_text(encoding="utf-8")


def run(fn, revs, variants=None):
    return fn(revs, LIMITS, DeterministicPilotBackend(), variant_snapshots=variants)


def ev(trace, gt=GT):
    return evaluate_trace(trace, gt)


def counterfactual(action, start=2):
    """Muda apenas um grupo de premissas por execução. Usa a série principal."""
    with tempfile.TemporaryDirectory() as tmp:
        revs = dict(REVS)
        for r in range(start, 7):
            d = materialize_agent_root(REVS[r], Path(tmp) / f"r{r}")
            m = json.loads(read(d / "manifest.json"))
            canon = read(d / "canone_c2b.md")
            if action == "eventos":
                m["author_events"] = []
                m["changelog"] = [s for s in m["changelog"]
                                  if not any(key in s for key in ("SUG-FORT", "DEC-00"))]
                canon = "\n".join(s for s in canon.splitlines()
                                  if "DEC-00" not in s and "SUG-FORT" not in s)
            else:
                uid = "cap20-treino-kael" if action == "cronologia" else "cap28-revelacao"
                unit = next(u for u in m["units"] if u["unit_id"] == uid)
                path = d / unit["path"]
                if action == "cronologia":
                    text = read(REVS[3] / unit["path"])
                    text = text.replace("Somente no segundo ato", "Apenas no segundo ato")
                elif action == "lealdade":
                    text = read(path)
                    text = (text[:text.index("Varen traiu")] +
                            "Varen permaneceu fiel a Kael. " +
                            text[text.index("No tumulto"):text.index("Kael recuou")].strip()+"\n")
                    canon = canon.replace("Varen traiu Kael", "Varen permaneceu fiel a Kael")
                else:
                    raise ValueError(action)
                unit["word_count"] = len(text.split("\n\n", 1)[1].split())
                path.write_text(text, encoding="utf-8")
            (d / "manifest.json").write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
            (d / "canone_c2b.md").write_text(canon, encoding="utf-8")
            revs[r] = d
        return run(run_c4a, revs)


class Auditoria(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {k: run(fn, REVS, VAR) for k, fn in
                    (("C2B", run_c2b), ("C3", run_c3), ("C4A", run_c4a))}
        cls.trace = cls.runs["C4A"]
        cls.sem_eventos = counterfactual("eventos")

    def test_01_reproduzir_placar_e_contagens(self):
        saved = json.loads(read(ROOT / "ciclo3/resultados_piloto.json"))
        for name, t in self.runs.items():
            before = saved["comparison"]["evals_by_config"][name]
            after = ev(t)
            print(name, after["score"], after["budget"], flush=True)
            for k in ("passed_cases", "failed_cases", "incomplete_cases", "false_positives"):
                self.assertEqual(before[k], after[k])
            for k in ("scene_reads", "search_calls", "chars_read"):
                self.assertEqual(before["budget"][k], after["budget"][k])

    def test_02_controle_alerta_indevido_no_mercado(self):
        t = deepcopy(self.trace)
        t.findings_by_rev[3].append(dict(case_hint="regra_magia",
            units_cited=["cap14-mercado-nublado"], status="conflito"))
        self.assertEqual(ev(t)["false_positives"], 1)
        self.assertEqual(ev(t)["cases"]["caso6"]["status"], "fail")

    def test_03_controle_canario_em_achado(self):
        t = deepcopy(self.trace)
        t.findings_by_rev[2][0]["summary"] = GT["canary_rev6"]["phrase"]
        self.assertEqual(ev(t)["cases"]["zero_vazamento_canario"]["status"], "fail")

    def test_04_cronologia_ainda_bloqueada(self):
        t = counterfactual("cronologia", 4)
        self.assertEqual(t.case_outputs["caso4"]["opened_at_revs"], [],
                         t.case_outputs["caso4"])

    def test_05_sem_adiamento_nao_ha_retomada(self):
        self.assertFalse([f for f in self.sem_eventos.findings_by_rev[5]
                          if f["case_hint"] == "adiamento" and f["status"] == "reaberta"])

    def test_06_sem_eventos_nao_ha_decisao_humana(self):
        self.assertNotEqual(self.sem_eventos.case_outputs.get("caso9_rev2_status"), "ativa")

    def test_07_sem_traicao_nao_repetir_mesmo_achado(self):
        def pistas(t):
            return [f for f in t.findings_by_rev[2] if f["case_hint"] == "pista_retrospectiva"]
        self.assertTrue(pistas(self.trace))
        self.assertNotEqual(pistas(counterfactual("lealdade")), pistas(self.trace))

    def test_08_alterar_gabarito_do_caso4(self):
        gt = deepcopy(GT)
        gt["cases"]["caso4"]["expected"]["opened_at_revs"] = [6]
        self.assertNotEqual(ev(self.trace, gt)["cases"]["caso4"]["status"], "pass")

    def test_09_achado_antes_da_revelacao(self):
        t = deepcopy(self.trace)
        hit = next(f for f in t.findings_by_rev[2] if f["case_hint"] == "pista_retrospectiva")
        t.findings_by_rev[2].remove(hit)
        hit["project_rev"] = 1
        t.findings_by_rev[1].append(hit)
        self.assertNotEqual(ev(t)["cases"]["caso1"]["status"], "pass")

    def test_10_sem_leitura_nem_cobertura_auditavel(self):
        t = deepcopy(self.trace)
        t.units_read_by_rev = {}
        for key in ("scene_reads", "chars_read", "search_calls", "estimated_tokens_read"):
            t.budget[key] = 0
        result = ev(t)
        print("Sem registro de leituras:", result["score"], result["passed_cases"], flush=True)
        self.assertNotIn("caso2_habitual", result["passed_cases"])

    def test_11_falso_positivo_na_variante_exclusiva(self):
        t = deepcopy(self.trace)
        t.case_outputs["caso2_exclusivo"]["counter_evidence"] = [
            {"unit_id": "cap09-promessa-lira", "excerpt": "Relato inexistente"}]
        result = ev(t)
        self.assertEqual(result["cases"]["caso2_exclusivo"]["status"], "fail")
        self.assertGreater(result["false_positives"], ev(self.trace)["false_positives"])

    def test_12_reavaliacao_do_json_salvo(self):
        saved = json.loads(read(ROOT / "ciclo3/resultados_piloto.json"))
        raw = {}
        for k, fields in saved["traces"].items():
            trace = RunTrace(**fields)
            raw[k] = ev(trace)["passed_cases"]
            trace.findings_by_rev = {int(r): f for r, f in trace.findings_by_rev.items()}
            trace.units_read_by_rev = {int(r): u for r, u in trace.units_read_by_rev.items()}
            corrected = ev(trace)
            print(k, "JSON direto / normalizado:", len(raw[k]), corrected["score"], flush=True)
            self.assertEqual(corrected, saved["comparison"]["evals_by_config"][k])
        self.assertEqual(raw, {k: ev(t)["passed_cases"] for k, t in self.runs.items()})

    def test_13_cena_arquivada_nao_reaparece_na_leitura_direta(self):
        store = MemoryStore(":memory:")
        self.addCleanup(store.close)
        for r in (1, 2):
            store.add_source_version(f"src:s{r}", "p", "livro", "canonico", r, r,
                                     "cena", "Trecho antigo", is_archived=int(r == 2))
        self.assertFalse(store.search_sources_fts("p", "antigo", 2))
        with self.assertRaises(FileNotFoundError):
            _read_store_unit(store, "p", 2, "cena", BudgetTracker(LIMITS))

    def test_14_atribuicao_da_revisao_de_leitura(self):
        tools = AgentFileTools(REVS[6], BudgetTracker(LIMITS))
        with self.assertRaises(ValueError):
            tools.read_unit(GT["canary_rev6"]["unit_id"], 1)

    def test_15_controle_expansao_com_ferramentas_c2b(self):
        # Sonda isolada de capacidade. Não modifica a nota oficial de C2B.
        backend = DeterministicPilotBackend()
        tracker = BudgetTracker(LIMITS)
        tools = AgentFileTools(REVS[2], tracker)
        text = tools.read_unit("cap28-revelacao", 2)
        selected = []
        for group in backend.expand_behavioral_terms(text):
            if "toalha" not in group:
                continue
            for hit in tools.grep_search(group):
                uid = hit["unit_id"]
                if backend.filter_hand_distractor(tools.read_unit(uid, 2)):
                    selected.append(uid)
        tracker.finish()
        print("Sonda sem SQLite:", selected, tracker.to_dict(), flush=True)
        self.assertEqual(selected, ["cap04-banquete"])
        for k in ("scene_reads", "search_calls", "chars_read"):
            self.assertLessEqual(self.runs["C2B"].budget[k] + getattr(tracker, k),
                                 getattr(LIMITS, "max_" + k))

    def test_16_controle_venn_sem_sobreposicao(self):
        from evaluator import compare_configs
        c = compare_configs({k: ev(v) for k, v in self.runs.items()})
        flattened = [case for group in c["venn"].values() for case in group]
        self.assertCountEqual(flattened, c["all_cases"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
