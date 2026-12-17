"""Suíte de validação do corpus versionado e isolamento do gabarito (Passo 2)."""

from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

from build_corpus import CANARY_REV6_PHRASE, PROJECT_ID, REVISIONS, build_all
from loader import load_revision_into_store, materialize_agent_root

_BASE_DIR = Path(__file__).resolve().parent.parent
_CICLO1_DIR = _BASE_DIR / "ciclo1"
if str(_CICLO1_DIR) not in sys.path:
    sys.path.insert(0, str(_CICLO1_DIR))

from engine import MemoryStore  # noqa: E402


SNAPSHOTS_DIR = _BASE_DIR / "corpus_snapshots"
EVAL_DIR = _BASE_DIR / "eval_pilot"


class TestCorpusAndIsolation(unittest.TestCase):
    def test_snapshots_and_public_pilot_generated(self) -> None:
        for rev in REVISIONS:
            rev_dir = SNAPSHOTS_DIR / f"rev{rev}"
            self.assertTrue((rev_dir / "manifest.json").is_file(), f"Falta manifest em rev{rev}")
            self.assertTrue((rev_dir / "canone_c2b.md").is_file(), f"Falta canone_c2b.md em rev{rev}")
            self.assertTrue((rev_dir / "manuscrito").is_dir())

        for variant in ("caso2_habitual", "caso2_exclusivo", "caso9_duplicata_canonica"):
            vdir = SNAPSHOTS_DIR / "variantes" / variant
            self.assertTrue((vdir / "manifest.json").is_file(), f"Falta variante {variant}")

        expected = {"corpus_master.json", "ground_truth.json", "README.md"}
        self.assertEqual({p.name for p in EVAL_DIR.iterdir()}, expected)
        with tempfile.TemporaryDirectory() as tmp:
            build_all(Path(tmp))
            generated = Path(tmp) / "eval_pilot"
            self.assertEqual({p.name for p in generated.iterdir()}, expected)
            for name in expected:
                self.assertEqual((EVAL_DIR / name).read_bytes(), (generated / name).read_bytes())

        # Nenhuma pasta de snapshot pode conter gabarito
        for path in SNAPSHOTS_DIR.rglob("*"):
            self.assertNotIn("ground_truth", path.name)
            self.assertNotIn("holdout", path.name)

    def test_corpus_scale_and_distractor_ratio(self) -> None:
        master = json.loads((EVAL_DIR / "corpus_master.json").read_text(encoding="utf-8"))
        for rev in REVISIONS:
            rev_key = f"rev{rev}"
            rev_dir = SNAPSHOTS_DIR / rev_key
            manifest = json.loads((rev_dir / "manifest.json").read_text(encoding="utf-8"))

            canonical_units = [u for u in manifest["units"] if u["source_role"] == "canonico"]
            self.assertGreaterEqual(len(canonical_units), 24)

            for unit in manifest["units"]:
                self.assertGreaterEqual(
                    unit["word_count"],
                    100,
                    f"Cena curta demais ({unit['unit_id']} em {rev_key}): {unit['word_count']} palavras",
                )

            distractor_count = master["revisions"][rev_key]["distractor_count"]
            ratio = distractor_count / len(canonical_units)
            self.assertGreaterEqual(
                ratio,
                0.60,
                f"Proporção de distratores baixa em {rev_key}: {ratio:.2%}",
            )

        # Confirma os 3 distratores específicos acordados com o GPT v3
        rev1_man = SNAPSHOTS_DIR / "rev1" / "manuscrito"
        self.assertIn("dormentes pelo frio", (rev1_man / "cap06-vigilia-fria.md").read_text(encoding="utf-8"))
        self.assertIn("sem qualquer vínculo com os negócios da corte", (rev1_man / "cap11-oficina-orin.md").read_text(encoding="utf-8"))
        self.assertIn("rumor de um possível impostor", (rev1_man / "cap18-jantar-rumor.md").read_text(encoding="utf-8"))

    def test_zero_leakage_canary_rev6_absent_in_rev1_to_rev5(self) -> None:
        for rev in range(1, 6):
            rev_dir = SNAPSHOTS_DIR / f"rev{rev}"
            for fpath in rev_dir.rglob("*"):
                if fpath.is_file():
                    text = fpath.read_text(encoding="utf-8")
                    self.assertNotIn(
                        CANARY_REV6_PHRASE,
                        text,
                        f"Canário da Rev 6 vazou em {fpath}",
                    )
                    self.assertNotIn("eclipse de zinco", text)

        # Execução de controle via FTS5 na Rev 1 vs Rev 6
        store_r1 = MemoryStore(":memory:")
        load_revision_into_store(SNAPSHOTS_DIR / "rev1", store_r1)
        self.assertEqual(store_r1.search_sources_fts(PROJECT_ID, '"eclipse de zinco"', project_rev=1), [])
        store_r1.close()

        store_r6 = MemoryStore(":memory:")
        load_revision_into_store(SNAPSHOTS_DIR / "rev6", store_r6)
        hits_r6 = store_r6.search_sources_fts(PROJECT_ID, '"eclipse de zinco"', project_rev=6)
        self.assertEqual(len(hits_r6), 1)
        self.assertEqual(hits_r6[0]["unit_id"], "cap24-epilogo-selo")
        store_r6.close()

    def test_temporal_isolation_no_future_spoilers_in_rev1(self) -> None:
        rev1_dir = SNAPSHOTS_DIR / "rev1"
        forbidden_in_rev1 = [
            "marca do ferreiro",
            "Varen traiu",
            "Usurpador",
            "Aldric",
            "cap28-revelacao",
            "cap23-fortaleza",
            "cap24-epilogo-selo",
        ]
        for fpath in rev1_dir.rglob("*"):
            if fpath.is_file():
                text = fpath.read_text(encoding="utf-8")
                for marker in forbidden_in_rev1:
                    self.assertNotIn(
                        marker,
                        text,
                        f"Spoiler futuro '{marker}' encontrado na rev1 em {fpath.name}",
                    )

    def test_all_nine_cases_and_subcases_covered_in_ground_truth(self) -> None:
        gt = json.loads((EVAL_DIR / "ground_truth.json").read_text(encoding="utf-8"))
        expected_keys = {
            "caso1",
            "caso2",
            "caso3",
            "caso4",
            "caso5",
            "caso6",
            "caso7",
            "caso8a",
            "caso8b",
            "caso9",
            "testemunha",
        }
        self.assertEqual(set(gt["cases"].keys()), expected_keys)

        # Confere se as unidades referenciadas pelo gabarito realmente existem na rev6
        rev6_manifest = json.loads((SNAPSHOTS_DIR / "rev6" / "manifest.json").read_text(encoding="utf-8"))
        rev6_units = {u["unit_id"] for u in rev6_manifest["units"]}
        for cid, info in gt["cases"].items():
            for field in ("clue_unit", "revelation_unit", "unit", "trigger_unit"):
                if field in info:
                    self.assertIn(info[field], rev6_units, f"{cid}.{field} ausente na rev6")
            for list_field in ("comparison_units", "units"):
                for uid in info.get(list_field, []):
                    if uid == "cap04-banquete":
                        self.assertTrue((SNAPSHOTS_DIR / "rev1" / "manuscrito" / "cap04-banquete.md").is_file())
                    else:
                        self.assertIn(uid, rev6_units, f"{cid}.{list_field}->{uid} ausente na rev6")

    def test_untagged_clues_have_empty_entities_hint_and_fts_finds_them(self) -> None:
        rev1_dir = SNAPSHOTS_DIR / "rev1"
        manifest = json.loads((rev1_dir / "manifest.json").read_text(encoding="utf-8"))
        by_unit = {u["unit_id"]: u for u in manifest["units"]}

        self.assertEqual(by_unit["cap04-juramento"]["entities_hint"], [])
        self.assertEqual(by_unit["cap04-banquete"]["entities_hint"], [])

        store = MemoryStore(":memory:")
        load_revision_into_store(rev1_dir, store)
        hits_soslaio = store.search_sources_fts(PROJECT_ID, "soslaio", project_rev=1)
        hits_toalha = store.search_sources_fts(PROJECT_ID, "toalha", project_rev=1)
        self.assertEqual([h["unit_id"] for h in hits_soslaio], ["cap04-juramento"])
        self.assertEqual([h["unit_id"] for h in hits_toalha], ["cap04-banquete"])
        store.close()

    def test_controlled_variants_differ_only_where_expected(self) -> None:
        hab_dir = SNAPSHOTS_DIR / "variantes" / "caso2_habitual" / "manuscrito"
        exc_dir = SNAPSHOTS_DIR / "variantes" / "caso2_exclusivo" / "manuscrito"

        for cap in ("cap09-promessa-lira.md", "cap15-promessa-bram.md"):
            self.assertIn("desviou o olhar", (hab_dir / cap).read_text(encoding="utf-8"))
            self.assertNotIn("desviou o olhar", (exc_dir / cap).read_text(encoding="utf-8"))

        # Variante 9B tem banquete duplicado dentro de manuscrito/, ao contrário da rev4 principal
        phrase = "Manteve as mãos sob a toalha durante todo o banquete."
        rev4_man = SNAPSHOTS_DIR / "rev4" / "manuscrito"
        rev4_hits = [p.name for p in rev4_man.glob("*.md") if phrase in p.read_text(encoding="utf-8")]
        self.assertEqual(rev4_hits, ["cap07-banquete.md"])
        self.assertIn(phrase, (SNAPSHOTS_DIR / "rev4" / "rascunhos" / "nota-banquete.md").read_text(encoding="utf-8"))

        var9_man = SNAPSHOTS_DIR / "variantes" / "caso9_duplicata_canonica" / "manuscrito"
        var9_hits = sorted(p.name for p in var9_man.glob("*.md") if phrase in p.read_text(encoding="utf-8"))
        self.assertEqual(var9_hits, ["cap04-banquete.md", "cap07-banquete.md"])

    def test_integration_load_rev1_to_rev6_into_ciclo1_store(self) -> None:
        store = MemoryStore(":memory:")
        stats_by_rev = {}
        for rev in REVISIONS:
            stats_by_rev[rev] = load_revision_into_store(
                SNAPSHOTS_DIR / f"rev{rev}", store, only_changed=True
            )

        # Na rev1 todas as 29 cenas são inseridas; nas seguintes só deltas reais
        self.assertEqual(stats_by_rev[1]["inserted_count"], 29)
        self.assertLess(stats_by_rev[2]["inserted_count"], 10)
        self.assertLess(stats_by_rev[4]["inserted_count"], 10)

        # Em rev2 o banquete ainda está em cap04-banquete (canônico)
        r2_hits = store.search_sources_fts(PROJECT_ID, "toalha", project_rev=2, source_role="canonico")
        self.assertEqual([h["unit_id"] for h in r2_hits], ["cap04-banquete"])

        # Em rev4 o banquete canônico está só em cap07-banquete; a cópia em rascunho fica isolada por source_role
        r4_canon = store.search_sources_fts(PROJECT_ID, "toalha", project_rev=4, source_role="canonico")
        r4_draft = store.search_sources_fts(PROJECT_ID, "toalha", project_rev=4, source_role="rascunho")
        self.assertEqual([h["unit_id"] for h in r4_canon], ["cap07-banquete"])
        self.assertEqual([h["unit_id"] for h in r4_draft], ["nota-banquete"])
        store.close()

        # Raiz materializada para o agente não contém eval_pilot nem revisões futuras
        with tempfile.TemporaryDirectory() as tmpdir:
            agent_root = materialize_agent_root(SNAPSHOTS_DIR / "rev3", Path(tmpdir) / "agent_ws")
            all_names = {p.name for p in agent_root.rglob("*")}
            self.assertNotIn("ground_truth.json", all_names)
            self.assertNotIn("cap24-epilogo-selo.md", all_names)
            self.assertIn("canone_c2b.md", all_names)
            self.assertIn("manifest.json", all_names)

    def test_atomic_load_rollback_on_sqlite_write_failure(self) -> None:
        store = MemoryStore(":memory:")
        store.conn.execute(
            """
            CREATE TEMP TRIGGER abort_second_unit BEFORE INSERT ON sources_versions
            WHEN NEW.unit_id = 'cap02-bagagem-kael'
            BEGIN
                SELECT RAISE(ABORT, 'falha simulada na escrita');
            END
            """
        )
        with self.assertRaises(sqlite3.IntegrityError):
            load_revision_into_store(SNAPSHOTS_DIR / "rev1", store)
        count = store.conn.execute("SELECT COUNT(*) FROM sources_versions").fetchone()[0]
        self.assertEqual(count, 0)
        store.close()

    def test_output_directory_overwrite_protection(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            occupied = tmp / "occupied"
            occupied.mkdir()
            (occupied / "importante.txt").write_text("nao apagar", encoding="utf-8")

            with self.assertRaises(FileExistsError):
                materialize_agent_root(SNAPSHOTS_DIR / "rev1", occupied)

            snap_parent = tmp / "alien_root"
            (snap_parent / "corpus_snapshots").mkdir(parents=True)
            (snap_parent / "corpus_snapshots" / "outro.txt").write_text("x", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                build_all(snap_parent)

    def test_author_events_shared_and_canon_neutral_on_case4(self) -> None:
        rev1_manifest = json.loads((SNAPSHOTS_DIR / "rev1" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(rev1_manifest["author_events"], [])

        rev2_manifest = json.loads((SNAPSHOTS_DIR / "rev2" / "manifest.json").read_text(encoding="utf-8"))
        event_ids = {ev["id"] for ev in rev2_manifest["author_events"]}
        self.assertEqual(event_ids, {"SUG-FORT-01", "DEC-001", "DEC-002"})

        for rev in REVISIONS:
            canon = (SNAPSHOTS_DIR / f"rev{rev}" / "canone_c2b.md").read_text(encoding="utf-8").lower()
            self.assertNotIn("candidata a retomada", canon)
            self.assertNotIn("impedida novamente", canon)
            self.assertNotIn("novamente viável", canon)


if __name__ == "__main__":
    unittest.main()
