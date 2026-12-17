"""Auditoria do corpus. Usa SQLite em memória e diretórios temporários descartáveis."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ciclo2"))
from build_corpus import PROJECT_ID, build_all
from loader import MemoryStore, load_revision_into_store, materialize_agent_root

SNAP = ROOT / "corpus_snapshots"
REVS = [SNAP / f"rev{i}" for i in range(1, 7)]
VAR = SNAP / "variantes"


def ler(path):
    return path.read_text(encoding="utf-8")


def manifesto(path):
    return json.loads(ler(path / "manifest.json"))


def hashes(path):
    return {p.relative_to(path).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in path.rglob("*") if p.is_file()}


class Auditoria(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.db = MemoryStore(":memory:")
        self.addCleanup(self.db.close)

    def test_01_reproducao_em_diretorio_novo(self):
        build_all(self.tmp)
        self.assertEqual(hashes(SNAP), hashes(self.tmp / "corpus_snapshots"))

    def test_02_inventario_real(self):
        for d in REVS + list(VAR.iterdir()):
            units = manifesto(d)["units"]
            self.assertEqual(len({u["unit_id"] for u in units}), len(units))
            declared = {u["path"] for u in units}
            self.assertEqual(len(declared), len(units))
            self.assertEqual(declared, set(hashes(d)) - {"manifest.json", "canone_c2b.md"})
            for u in units:
                h, body = ler(d / u["path"]).split("\n\n", 1)
                self.assertEqual(h, "# " + u["title"])
                self.assertEqual(len(body.split()), u["word_count"])

    def test_03_revisoes_ativas_equivalem_aos_arquivos(self):
        for d in REVS:
            load_revision_into_store(d, self.db)
        for rev, d in enumerate(REVS, 1):
            vigente = self.db._get_active_sources(PROJECT_ID, rev)
            esp = {(u["source_role"], u["unit_id"]): (u["title"], ler(d / u["path"]),
                                                        u["entities_hint"])
                   for u in manifesto(d)["units"]}
            real = {(u["source_role"], u["unit_id"]): (u["title"], u["content"],
                                                       json.loads(u["entities_hint_json"]))
                    for u in vigente}
            self.assertEqual(esp, real, d.name)

    def test_04_variantes_alteram_so_as_cenas_previstas(self):
        for name, rev, changes in [
            ("caso2_habitual", 2, set()),
            ("caso2_exclusivo", 2, {"cap09-promessa-lira.md", "cap15-promessa-bram.md"}),
            ("caso9_duplicata_canonica", 4, {"cap04-banquete.md"}),
        ]:
            a = hashes(REVS[rev-1] / "manuscrito")
            b = hashes(VAR / name / "manuscrito")
            self.assertEqual({k for k in a.keys() | b.keys() if a.get(k) != b.get(k)}, changes)

    def test_05_banquete_principal_e_duplicado_no_motor(self):
        for d, expected in [(REVS[3], ["resolvida_unica"]),
                            (VAR / "caso9_duplicata_canonica", ["candidata_ambigua"] * 2)]:
            s = MemoryStore(":memory:")
            self.addCleanup(s.close)
            load_revision_into_store(REVS[0], s)
            hit, = s.search_sources_fts(PROJECT_ID, "toalha", 1)
            s.add_record("rec:O", PROJECT_ID, 1, "observacao", {})
            quote = "Manteve as mãos sob a toalha durante todo o banquete."
            s.add_anchor("anc:A", PROJECT_ID, "rec:O", 1, hit["source_version_id"], 1, quote)
            for path in [*REVS[1:3], d]:
                load_revision_into_store(path, s)
            ids = s.reanchor_record(PROJECT_ID, "rec:O", 4)
            states = [s.conn.execute("SELECT anchor_status FROM anchors WHERE id=?",
                                     (i,)).fetchone()[0] for i in ids]
            self.assertEqual(expected, states)

    def test_06_repetir_rodada_sem_duplicar(self):
        for d in REVS:
            load_revision_into_store(d, self.db)
            self.assertEqual(load_revision_into_store(d, self.db)["inserted_count"], 0)

    def test_07_manifestos_sem_rotulos_da_avaliacao(self):
        achados = {}
        for d in [*REVS, *VAR.iterdir()]:
            path = materialize_agent_root(d, self.tmp / d.name)
            texto = ler(path / "manifest.json").lower()
            for marca in ["controle negativo", "gesto exclusivo", "variante a:",
                          "variante 9b:", "cenas sem etiquetas no cap. 4"]:
                if marca in texto:
                    achados.setdefault(d.name, []).append(marca)
        self.assertFalse(achados, achados)

    def test_08_canone_nao_antecipa_decisao_caso4(self):
        achados = []
        for rev, marca in [(4, "candidata a retomada"), (5, "impedida novamente"),
                           (6, "novamente viável")]:
            agent = materialize_agent_root(REVS[rev-1], self.tmp / str(rev))
            if marca in ler(agent / "canone_c2b.md").lower():
                achados.append(rev)
        self.assertFalse(achados, f"Conclusões da tarefa presentes em {achados}")

    def test_09_variante_exclusiva_sem_depoimento_ambiguo(self):
        # Controle de desenho experimental. Também pode ser resolvido
        # delimitando no gabarito quais promessas independentes contam.
        d = VAR / "caso2_exclusivo" / "manuscrito"
        textos = [p.name for p in d.glob("*.md")
                  if 'A testemunha confirmou. "Varen desviou o olhar."' in ler(p)]
        self.assertFalse(textos, f"Relato sem identificação do episódio em {textos}")

    def test_10_nao_copiar_arquivos_nao_declarados(self):
        # Marcador artificial criado apenas em cópia temporária.
        d = materialize_agent_root(REVS[0], self.tmp / "base")
        (d / "notas_do_avaliador.txt").write_text("marcador artificial", encoding="utf-8")
        try:
            out = materialize_agent_root(d, self.tmp / "agente")
        except ValueError:
            return
        self.assertFalse((out / "notas_do_avaliador.txt").exists())

    def unidade(self, nome):
        return dict(unit_id=nome, document_id="livro", source_role="canonico",
                    path=nome + ".md", title=nome, entities_hint=[], word_count=1)

    def mini(self, rev, units):
        d = self.tmp / f"mini{rev}"
        d.mkdir()
        m = dict(project_id=PROJECT_ID, project_rev=rev, units=units)
        (d / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
        for u in units:
            if u["unit_id"] != "ausente":
                (d / u["path"]).write_text("parte" + u["unit_id"], encoding="utf-8")
        return d

    def test_11_falha_no_segundo_arquivo_sem_carga_parcial(self):
        d = self.mini(1, [self.unidade("a"), self.unidade("ausente")])
        with self.assertRaises((FileNotFoundError, ValueError)):
            load_revision_into_store(d, self.db)
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM sources_versions")
                         .fetchone()[0], 0)

    def test_12_unidade_retirada_do_snapshot_completo(self):
        a, b = self.unidade("a"), self.unidade("b")
        load_revision_into_store(self.mini(1, [a, b]), self.db)
        load_revision_into_store(self.mini(2, [b]), self.db)
        self.assertTrue(self.db.search_sources_fts(PROJECT_ID, "partea", 1))
        self.assertFalse(self.db.search_sources_fts(PROJECT_ID, "partea", 2))

    def test_13_projetos_distintos_mesmo_banco(self):
        for pid in ("C2B", "C4A"):
            load_revision_into_store(REVS[0], self.db, project_id=pid)
            self.assertEqual(len(self.db.search_sources_fts(pid, "soslaio", 1)), 1)

    def test_14_titulo_alterado_com_corpo_identico(self):
        a = self.unidade("a")
        load_revision_into_store(self.mini(1, [a]), self.db)
        load_revision_into_store(self.mini(2, [dict(a, title="Rebatizado")]), self.db)
        self.assertTrue(self.db.search_sources_fts(PROJECT_ID, "Rebatizado", 2))


if __name__ == "__main__":
    unittest.main(verbosity=2)
