"""Revisão independente do Passo 1. Execute diretamente com Python 3 e SQLite FTS5."""
import hashlib
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ciclo1"))
from engine import MemoryStore, StaleEvidenceError


class RevisaoCiclo1(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(":memory:")
        self.addCleanup(self.s.close)
        self.p = "romance"
        self.txt = "O rei escondeu as mãos."
        self.fonte(1, "jantar", self.txt)
        self.s.add_record("rec:O", self.p, 1, "observacao",
                          {"fato_na_historia": self.txt, "escopo": "gesto ocorrido"})
        self.s.add_anchor("anc:A", self.p, "rec:O", 1, "src:jantar:1", 1, self.txt)
        self.s.add_record("rec:E", self.p, 2, "evento", {"texto": "Revelação"})
        self.s.add_relation("rel:H", self.p, origem="rec:O", destino="rec:E",
                            tipo="possivel_prenuncio", estado="proposta", project_rev=2)
        self.s.add_relation("rel:D", self.p, origem="rel:H", destino="anc:A",
                            tipo="depende_de", estado="confirmada", project_rev=2)
        self.s.record_decision("dec:D", self.p, "rel:H", "autor", 2,
                               "explorar_em_revisao_futura", "canonico", "Rever.")

    def fonte(self, rev, unidade, texto):
        self.s.add_source_version(f"src:{unidade}:{rev}", self.p, "livro",
                                  "canonico", rev, rev, unidade, texto)

    def estado(self, rev):
        return self.s.evaluate_decision_status(self.p, "dec:D", rev)

    def test_01_resumo_sem_decisao_futura(self):
        resumo = self.s.summarize_case_state(self.p, "rec:O", "rel:H", "dec:D", 1)
        d = resumo.get("o_que_o_autor_decidiu") or {}
        self.assertFalse(d.get("action") or d.get("decided_at_rev") or
                         d.get("examined_versions"), d)

    def test_02_historico_estavel_apos_resolver_localizacao(self):
        self.fonte(3, "copia", self.txt)
        ids = self.s.reanchor_record(self.p, "rec:O", 3)
        self.assertEqual(len(ids), 2)
        antes = self.estado(3)
        self.assertEqual(antes["effective_status"], "suspensa_por_premissa")
        self.s.resolve_ambiguous_anchor(self.p, "rec:O", ids[0], "dec:L",
                                        "autor", 4, "Esta é a localização.")
        self.assertEqual(antes, self.estado(3))

    def test_03_sem_confirmacao_automatica_de_contexto_invertido(self):
        self.fonte(3, "jantar", "O narrador inventou a seguinte mentira: " + self.txt)
        self.s.reanchor_record(self.p, "rec:O", 3)
        self.assertNotEqual(self.estado(3)["effective_status"], "ativa")

    def test_04_dependencia_depois_de_perder_e_reencontrar(self):
        self.fonte(3, "jantar", "A sala estava vazia.")
        self.s.reanchor_record(self.p, "rec:O", 3)
        self.assertEqual(self.estado(3)["effective_status"], "suspensa_por_premissa")
        self.fonte(4, "jantar", self.txt)
        nova, = self.s.reanchor_record(self.p, "rec:O", 4,
                                       entailment_checker=lambda _: "sustenta")
        self.assertIn("dec:D", self.s.find_affected(self.p, nova, 4))
        self.assertNotIn("dec:D", self.s.find_affected(self.p, "anc:A", 4))

    def test_05_cliente_com_revisao_defasada(self):
        self.fonte(3, "jantar", "A cena foi reescrita.")
        # A interface ainda conhece só a revisão 2, inclusive no parâmetro project_rev.
        with self.assertRaises((StaleEvidenceError, ValueError)):
            self.s.record_decision("dec:T", self.p, "rel:H", "autor", 2,
                                   "confirmar", "canonico", "Aprovar.",
                                   expected_source_hashes={"src:jantar:1":
                                       hashlib.sha256(self.txt.encode()).hexdigest()})

    def test_06_conflito_na_mesma_avaliacao(self):
        self.s.add_record("rec:P", self.p, 2, "proposta", {})
        self.s.add_record("rec:R", self.p, 2, "regra", {})
        def avaliar(rev, estado):
            return self.s.update_impediment_evaluation(
                self.p, "rec:P", "rec:R", 1, estado, 2, {}, rev)
        avaliar(2, "bloqueado")
        try:
            avaliar(3, "liberado")
        except (ValueError, StaleEvidenceError):
            pass
        qtd = self.s.conn.execute("""SELECT COUNT(*) FROM records
            WHERE tipo='oportunidade_retomada' AND validade='vigente'
              AND valid_to_rev IS NULL""").fetchone()[0]
        self.assertEqual(qtd, 0, "Uma avaliação contraditória abriu a proposta.")

    def test_07_indice_historico_sem_influencia_do_futuro(self):
        self.fonte(2, "a", "barco barco barco barco")
        self.fonte(2, "b", "ponte rio margem sul")
        def ordem():
            return [r["unit_id"] for r in self.s.search_sources_fts(
                self.p, "barco OR ponte", 2)]
        antes = ordem()
        self.assertEqual(set(antes), {"a", "b"})
        termo = "barco"
        for i in range(10):
            self.fonte(6, f"extra{i}", termo)
        self.assertEqual(antes, ordem(), "Cenas futuras alteraram o ranking histórico.")

    def test_08_divisao_atomica(self):
        for nome in ("rei", "legitimo", "impostor"):
            self.s.add_record("rec:" + nome, self.p, 2, "entidade", {})
        # Falha local e intencional no segundo vínculo. O banco é exclusivo deste teste.
        self.s.conn.execute("""CREATE TEMP TRIGGER falha_teste BEFORE INSERT ON relations
            WHEN NEW.tipo='split_into' AND NEW.destino='rec:impostor'
            BEGIN SELECT RAISE(ABORT, 'interrupcao simulada'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.s.split_entity(self.p, "rec:rei", ["rec:legitimo", "rec:impostor"], 3)
        self.assertEqual(self.s.conn.execute(
            "SELECT COUNT(*) FROM relations WHERE tipo='split_into'").fetchone()[0], 0)

    def test_09_controle_reancoragem_direta(self):
        self.fonte(3, "jantar", "Durante a ceia. " + self.txt)
        nova, = self.s.reanchor_record(self.p, "rec:O", 3,
                                       entailment_checker=lambda _: "sustenta")
        self.assertIn("dec:D", self.s.find_affected(self.p, nova, 3))
        self.assertNotIn("dec:D", self.s.find_affected(self.p, "anc:A", 3))
        self.assertIn("dec:D", self.s.find_affected(self.p, "anc:A", 2))

    def test_10_controle_fonte_futura_fora_dos_resultados(self):
        self.fonte(6, "epilogo", "A esmeralda apareceu.")
        self.assertFalse(self.s.search_sources_fts(self.p, "esmeralda", 2))
        self.assertEqual(len(self.s.search_sources_fts(self.p, "esmeralda", 6)), 1)

    def test_11_reinicio_e_reenvio_apos_gravacao(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / "piloto.sqlite")
            args = (self.p, "rec:P", "rec:R", 2, "liberado", 2, {}, 3)
            s = MemoryStore(db)
            try:
                s.add_record("rec:P", self.p, 1, "proposta", {})
                s.add_record("rec:R", self.p, 1, "regra", {})
                s.update_impediment_evaluation(self.p, "rec:P", "rec:R", 1,
                                               "bloqueado", 1, {}, 2)
                s.update_impediment_evaluation(*args)
            finally:
                s.close()
            s = MemoryStore(db)
            try:
                self.assertIsNone(s.update_impediment_evaluation(*args)["opportunity_event"])
                qtd = s.conn.execute("""SELECT COUNT(*) FROM records
                    WHERE tipo='oportunidade_retomada' AND validade='vigente'
                    AND valid_to_rev IS NULL""").fetchone()[0]
                self.assertEqual(qtd, 1)
            finally:
                s.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
