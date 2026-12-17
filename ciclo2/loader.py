"""Carregador de snapshots versionados para MemoryStore e raízes isoladas."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional


_CICLO1_DIR = Path(__file__).resolve().parent.parent / "ciclo1"
if str(_CICLO1_DIR) not in sys.path:
    sys.path.insert(0, str(_CICLO1_DIR))

from engine import MemoryStore, _normalize_hash  # noqa: E402


def _resolve_within_root(root: Path, rel_path: str) -> Path:
    candidate = (root / rel_path).resolve()
    if not candidate.is_relative_to(root):
        raise ValueError(f"Caminho fora da raiz do snapshot: {rel_path}")
    return candidate


def load_revision_into_store(
    snapshot_dir: Path,
    store: MemoryStore,
    project_id: Optional[str] = None,
    only_changed: bool = True,
    complete_snapshot: bool = True,
) -> Dict[str, Any]:
    """Carrega um snapshot de forma atômica em `sources_versions` (Camada 0 + FTS5)."""
    snapshot_root = snapshot_dir.resolve()
    manifest_path = snapshot_root / "manifest.json"
    if not manifest_path.is_file():
        raise ValueError(f"Snapshot inválido (manifest.json ausente): {snapshot_dir}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    pid = project_id or manifest["project_id"]
    rev = int(manifest["project_rev"])

    # Pré-valida e lê todos os arquivos declarados antes de iniciar transação no SQLite
    staged_units: List[Dict[str, Any]] = []
    for unit in manifest["units"]:
        unit_file = _resolve_within_root(snapshot_root, unit["path"])
        if not unit_file.is_file():
            raise FileNotFoundError(f"Arquivo declarado ausente no snapshot: {unit['path']}")
        content = unit_file.read_text(encoding="utf-8")
        staged_units.append(
            {
                "unit_id": unit["unit_id"],
                "document_id": unit["document_id"],
                "source_role": unit["source_role"],
                "title": unit["title"],
                "entities_hint": unit.get("entities_hint", []),
                "content": content,
                "content_hash": _normalize_hash(content),
            }
        )

    inserted_ids: List[str] = []
    archived_ids: List[str] = []
    skipped_unchanged = 0
    canonical_count = 0
    draft_count = 0
    present_keys = set()

    with store._transaction():
        for item in staged_units:
            unit_id = item["unit_id"]
            doc_id = item["document_id"]
            role = item["source_role"]
            title = item["title"]
            entities_hint = item["entities_hint"]
            content = item["content"]
            content_hash = item["content_hash"]
            present_keys.add((doc_id, role, unit_id))

            if role == "canonico":
                canonical_count += 1
            elif role == "rascunho":
                draft_count += 1

            hints_json = json.dumps(entities_hint, ensure_ascii=False, sort_keys=True)
            prev = store.conn.execute(
                """
                SELECT doc_rev, title, content_hash, entities_hint_json, is_archived
                FROM sources_versions
                WHERE project_id = ? AND document_id = ? AND source_role = ? AND unit_id = ?
                  AND project_rev <= ?
                ORDER BY project_rev DESC, doc_rev DESC
                LIMIT 1
                """,
                (pid, doc_id, role, unit_id, rev),
            ).fetchone()

            if (
                only_changed
                and prev is not None
                and prev["is_archived"] == 0
                and prev["title"] == title
                and prev["content_hash"] == content_hash
                and prev["entities_hint_json"] == hints_json
            ):
                skipped_unchanged += 1
                continue

            next_doc_rev = (prev["doc_rev"] + 1) if prev is not None else 1
            source_version_id = f"src:{pid}:{doc_id}:{role}:{unit_id}:r{rev}"
            store.add_source_version(
                source_version_id=source_version_id,
                project_id=pid,
                document_id=doc_id,
                source_role=role,
                project_rev=rev,
                doc_rev=next_doc_rev,
                unit_id=unit_id,
                content=content,
                title=title,
                entities_hint=entities_hint,
            )
            inserted_ids.append(source_version_id)

        if complete_snapshot:
            active_now = store._get_active_sources(
                pid, rev, source_role=None, include_archived=False
            )
            for row in active_now:
                key = (row["document_id"], row["source_role"], row["unit_id"])
                if key in present_keys:
                    continue
                arch_id = (
                    f"src:{pid}:{row['document_id']}:{row['source_role']}:{row['unit_id']}"
                    f":r{rev}:archived"
                )
                store.add_source_version(
                    source_version_id=arch_id,
                    project_id=pid,
                    document_id=row["document_id"],
                    source_role=row["source_role"],
                    project_rev=rev,
                    doc_rev=row["doc_rev"] + 1,
                    unit_id=row["unit_id"],
                    content=row["content"],
                    title=row["title"],
                    is_archived=1,
                    entities_hint=json.loads(row["entities_hint_json"]),
                )
                archived_ids.append(arch_id)

    return {
        "project_id": pid,
        "project_rev": rev,
        "canonical_count": canonical_count,
        "draft_count": draft_count,
        "inserted_count": len(inserted_ids),
        "archived_count": len(archived_ids),
        "skipped_unchanged": skipped_unchanged,
        "source_ids": inserted_ids,
    }


def materialize_agent_root(
    snapshot_dir: Path, target_dir: Path, overwrite: bool = False
) -> Path:
    """Cria uma cópia isolada contendo somente os arquivos autorizados do manifesto."""
    snapshot_root = snapshot_dir.resolve()
    manifest_path = snapshot_root / "manifest.json"
    if not manifest_path.is_file():
        raise ValueError(f"Snapshot inválido (manifest.json ausente): {snapshot_dir}")

    if target_dir.exists():
        if any(target_dir.iterdir()):
            if not overwrite:
                raise FileExistsError(f"Diretório de destino não vazio: {target_dir}")
            shutil.rmtree(target_dir)

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    authorized_rel_paths: List[str] = ["manifest.json"]
    if (snapshot_root / "canone_c2b.md").is_file():
        authorized_rel_paths.append("canone_c2b.md")
    for unit in manifest.get("units", []):
        authorized_rel_paths.append(unit["path"])

    staged_pairs: List[tuple[Path, Path]] = []
    target_root = target_dir.resolve()
    for rel in authorized_rel_paths:
        src = _resolve_within_root(snapshot_root, rel)
        if not src.is_file():
            raise ValueError(f"Arquivo autorizado ausente no snapshot: {rel}")
        dst = (target_root / rel).resolve()
        if not dst.is_relative_to(target_root):
            raise ValueError(f"Destino fora da raiz isolada: {rel}")
        staged_pairs.append((src, dst))

    target_root.mkdir(parents=True, exist_ok=True)
    for src, dst in staged_pairs:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    return target_dir
