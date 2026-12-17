"""Motor mínimo de memória estruturada por etiquetas (Ciclo 1)."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence, Tuple


SCHEMA_PATH = Path(__file__).with_name("schema.sql")

_TYPED_ID_TABLE = {
    "src": "sources_versions",
    "rec": "records",
    "anc": "anchors",
    "rel": "relations",
    "dec": "decisions",
    "run": "audit_runs",
}

_SUSPENDING_REL_STATES = (
    "atribuicao_incerta",
    "pendente_revisao",
    "rejeitada",
    "invalidada",
)


class StaleEvidenceError(Exception):
    """Levantada ao tentar decidir sobre evidência ou versão já superada."""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_hash(text: str) -> str:
    normalized = " ".join(text.split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _short_id(typed_id: str) -> str:
    return typed_id.split(":", 1)[1] if ":" in typed_id else typed_id


def _sanitize_fts5_query(query: str) -> str:
    """Protege tokens com hífen fora de aspas para evitar erro de coluna no FTS5."""
    parts = re.split(r'("[^"]*")', query)
    for idx in range(0, len(parts), 2):
        parts[idx] = re.sub(
            r'(?<![\w"])([\w]+(?:-[\w]+)+)(?![\w"])',
            r'"\1"',
            parts[idx],
        )
    return "".join(parts)


def _source_allows_actor(
    permissions_json: str,
    actor_permissions: Optional[Sequence[str]],
) -> bool:
    """Avalia se a fonte permite acesso às credenciais informadas."""
    try:
        perms = json.loads(permissions_json or "{}")
    except (TypeError, ValueError):
        return False
    if not isinstance(perms, dict) or not perms:
        return True

    allowed_keys = ("allowed_roles", "allowed_actors", "allowed_scopes")
    allowed_union = set()
    has_allow_list = False
    for key in allowed_keys:
        vals = perms.get(key)
        if isinstance(vals, (list, tuple, set)) and len(vals) > 0:
            has_allow_list = True
            allowed_union.update(str(v) for v in vals)

    req_vals = perms.get("required_scopes")
    req_set = (
        {str(v) for v in req_vals}
        if isinstance(req_vals, (list, tuple, set)) and len(req_vals) > 0
        else set()
    )
    is_restricted = bool(perms.get("restricted")) or has_allow_list or bool(req_set)
    if not is_restricted:
        return True

    if actor_permissions is None:
        return False

    actor_set = {str(p) for p in actor_permissions}
    if req_set and not req_set.issubset(actor_set):
        return False
    if has_allow_list:
        return bool(actor_set & allowed_union)
    return bool(req_set)


class MemoryStore:
    """Persistência e consultas determinísticas sobre as 6 tabelas de domínio em SQLite."""

    def __init__(self, db_path: str = ":memory:") -> None:
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self.conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))

    def close(self) -> None:
        self.conn.close()

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        """Garante isolamento de escrita imediato e rollback completo em falhas."""
        if self.conn.in_transaction:
            yield
            return
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield
        except Exception:
            self.conn.rollback()
            raise
        else:
            self.conn.commit()

    # ------------------------------------------------------------------
    # Validação de IDs tipados
    # ------------------------------------------------------------------

    def _assert_typed_id_exists(self, project_id: str, typed_id: str) -> None:
        if ":" not in typed_id:
            raise ValueError(f"ID sem prefixo tipado: {typed_id}")
        prefix = typed_id.split(":", 1)[0]
        table = _TYPED_ID_TABLE.get(prefix)
        if not table:
            raise ValueError(f"Prefixo tipado desconhecido em {typed_id}")
        row = self.conn.execute(
            f"SELECT 1 FROM {table} WHERE project_id = ? AND id = ? LIMIT 1",
            (project_id, typed_id),
        ).fetchone()
        if not row:
            raise ValueError(
                f"Referência tipada inexistente no projeto '{project_id}': {typed_id}"
            )

    # ------------------------------------------------------------------
    # Fontes versionadas e busca FTS5
    # ------------------------------------------------------------------

    def add_source_version(
        self,
        source_version_id: str,
        project_id: str,
        document_id: str,
        source_role: str,
        project_rev: int,
        doc_rev: int,
        unit_id: str,
        content: str,
        title: str = "",
        is_archived: int = 0,
        permissions: Optional[Dict[str, Any]] = None,
        entities_hint: Optional[List[str]] = None,
        created_at: Optional[str] = None,
    ) -> str:
        """Registra uma versão de unidade textual na Camada 0 e no índice FTS5."""
        if not source_version_id.startswith("src:"):
            raise ValueError(f"source_version_id deve iniciar com 'src:': {source_version_id}")

        content_hash = _normalize_hash(content)
        ts = created_at or _now_iso()
        with self._transaction():
            self.conn.execute(
                """
                INSERT INTO sources_versions (
                    id, project_id, document_id, source_role, is_archived,
                    project_rev, doc_rev, unit_id, title, content, content_hash,
                    permissions_json, entities_hint_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    source_version_id,
                    project_id,
                    document_id,
                    source_role,
                    is_archived,
                    project_rev,
                    doc_rev,
                    unit_id,
                    title,
                    content,
                    content_hash,
                    _dumps(permissions or {}),
                    _dumps(entities_hint or []),
                    ts,
                ),
            )
            self.conn.execute(
                """
                INSERT INTO sources_fts (
                    source_version_id, project_id, project_rev, source_role,
                    unit_id, title, content
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    source_version_id,
                    project_id,
                    project_rev,
                    source_role,
                    unit_id,
                    title,
                    content,
                ),
            )
        return source_version_id

    def _get_active_sources(
        self,
        project_id: str,
        project_rev: int,
        source_role: Optional[str] = None,
        include_archived: bool = False,
        actor_permissions: Optional[Sequence[str]] = None,
    ) -> List[sqlite3.Row]:
        sql = """
            WITH ranked AS (
                SELECT *,
                       ROW_NUMBER() OVER (
                           PARTITION BY document_id, source_role, unit_id
                           ORDER BY project_rev DESC, doc_rev DESC
                       ) AS rn
                FROM sources_versions
                WHERE project_id = ? AND project_rev <= ?
            )
            SELECT * FROM ranked
            WHERE rn = 1
        """
        params: List[Any] = [project_id, project_rev]
        if not include_archived:
            sql += " AND is_archived = 0"
        if source_role is not None:
            sql += " AND source_role = ?"
            params.append(source_role)
        sql += " ORDER BY document_id, unit_id"
        rows = self.conn.execute(sql, params).fetchall()
        return [
            r
            for r in rows
            if _source_allows_actor(r["permissions_json"], actor_permissions)
        ]

    def search_sources_fts(
        self,
        project_id: str,
        query: str,
        project_rev: int,
        source_role: Optional[str] = "canonico",
        include_archived: bool = False,
        actor_permissions: Optional[Sequence[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Executa busca lexical FTS5 isolada estatisticamente às fontes vigentes em `project_rev`."""
        active = self._get_active_sources(
            project_id,
            project_rev,
            source_role=source_role,
            include_archived=include_archived,
            actor_permissions=actor_permissions,
        )
        if not active:
            return []
        active_by_id = {row["id"]: row for row in active}
        safe_query = _sanitize_fts5_query(query)

        fts_conn = sqlite3.connect(":memory:")
        try:
            fts_conn.execute(
                "CREATE VIRTUAL TABLE local_fts USING fts5("
                "source_version_id UNINDEXED, unit_id, title, content)"
            )
            fts_conn.executemany(
                "INSERT INTO local_fts (source_version_id, unit_id, title, content) VALUES (?, ?, ?, ?)",
                [(r["id"], r["unit_id"], r["title"], r["content"]) for r in active],
            )
            rows = fts_conn.execute(
                """
                SELECT source_version_id, bm25(local_fts) AS rank
                FROM local_fts
                WHERE local_fts MATCH ?
                ORDER BY rank ASC, source_version_id ASC
                """,
                (safe_query,),
            ).fetchall()
        finally:
            fts_conn.close()

        results: List[Dict[str, Any]] = []
        for src_id, rank in rows:
            src = active_by_id[src_id]
            results.append(
                {
                    "source_version_id": src["id"],
                    "document_id": src["document_id"],
                    "source_role": src["source_role"],
                    "unit_id": src["unit_id"],
                    "project_rev": src["project_rev"],
                    "title": src["title"],
                    "content": src["content"],
                    "rank": rank,
                }
            )
        return results

    # ------------------------------------------------------------------
    # Registros e Âncoras
    # ------------------------------------------------------------------

    def add_record(
        self,
        record_id: str,
        project_id: str,
        project_rev: int,
        tipo: str,
        content: Dict[str, Any],
        perspectiva: str = "narrador",
        escopo_temporal: Optional[Dict[str, Any]] = None,
        temperatura: str = "fria",
        certeza: str = "confirmada",
        natureza: str = "ficcional",
        ativacao: Optional[List[str]] = None,
        validade: str = "vigente",
        autoridade: str = "documento",
    ) -> int:
        """Cria uma nova revisão de registro e encerra a revisão anterior vigente."""
        if not record_id.startswith("rec:"):
            raise ValueError(f"record_id deve iniciar com 'rec:': {record_id}")

        with self.conn:
            prev = self.conn.execute(
                """
                SELECT record_rev, valid_from_rev
                FROM records
                WHERE project_id = ? AND id = ?
                ORDER BY record_rev DESC
                LIMIT 1
                """,
                (project_id, record_id),
            ).fetchone()
            if prev is not None and project_rev <= prev["valid_from_rev"]:
                raise ValueError(
                    f"project_rev deve ser estritamente crescente para {record_id}: "
                    f"{project_rev} <= {prev['valid_from_rev']}"
                )
            next_rev = (prev["record_rev"] + 1) if prev else 1

            self.conn.execute(
                """
                UPDATE records
                SET valid_to_rev = ?
                WHERE project_id = ? AND id = ? AND valid_to_rev IS NULL
                """,
                (project_rev - 1, project_id, record_id),
            )
            self.conn.execute(
                """
                INSERT INTO records (
                    id, record_rev, project_id, valid_from_rev, valid_to_rev,
                    tipo, content_json, perspectiva, escopo_temporal_json,
                    temperatura, certeza, natureza, ativacao_json,
                    validade, autoridade
                ) VALUES (?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record_id,
                    next_rev,
                    project_id,
                    project_rev,
                    tipo,
                    _dumps(content),
                    perspectiva,
                    _dumps(escopo_temporal or {}),
                    temperatura,
                    certeza,
                    natureza,
                    _dumps(ativacao or ["explicita"]),
                    validade,
                    autoridade,
                ),
            )
        return next_rev

    def add_anchor(
        self,
        anchor_id: str,
        project_id: str,
        record_id: str,
        record_rev: int,
        source_version_id: str,
        project_rev: int,
        quote_exact: str,
        prefix_context: str = "",
        suffix_context: str = "",
        anchor_status: str = "resolvida_unica",
        entailment_status: str = "sustenta",
        parent_anchor_id: Optional[str] = None,
    ) -> str:
        """Associa uma âncora textual versionada a um registro."""
        if not anchor_id.startswith("anc:"):
            raise ValueError(f"anchor_id deve iniciar com 'anc:': {anchor_id}")
        self._assert_typed_id_exists(project_id, record_id)
        self._assert_typed_id_exists(project_id, source_version_id)

        with self.conn:
            self.conn.execute(
                """
                INSERT INTO anchors (
                    id, project_id, record_id, record_rev, source_version_id,
                    project_rev, valid_from_rev, valid_to_rev,
                    quote_exact, prefix_context, suffix_context,
                    anchor_status, entailment_status, parent_anchor_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?)
                """,
                (
                    anchor_id,
                    project_id,
                    record_id,
                    record_rev,
                    source_version_id,
                    project_rev,
                    project_rev,
                    quote_exact,
                    prefix_context,
                    suffix_context,
                    anchor_status,
                    entailment_status,
                    parent_anchor_id,
                ),
            )
        return anchor_id

    def _find_quote_occurrences(
        self,
        sources: Sequence[sqlite3.Row],
        quote_exact: str,
        prefix_context: str,
        suffix_context: str,
    ) -> List[Dict[str, Any]]:
        occurrences: List[Dict[str, Any]] = []
        for src in sources:
            text = src["content"]
            start = 0
            while True:
                idx = text.find(quote_exact, start)
                if idx == -1:
                    break
                actual_prefix = text[max(0, idx - 60) : idx]
                end = idx + len(quote_exact)
                actual_suffix = text[end : end + 60]
                occurrences.append(
                    {
                        "source": src,
                        "prefix": actual_prefix,
                        "suffix": actual_suffix,
                    }
                )
                start = idx + 1

        if len(occurrences) <= 1:
            return occurrences

        # Desempate pelo contexto imediato apenas quando houver contexto prévio informado
        if prefix_context or suffix_context:
            filtered = [
                occ
                for occ in occurrences
                if (not prefix_context or occ["prefix"].endswith(prefix_context))
                and (not suffix_context or occ["suffix"].startswith(suffix_context))
            ]
            if len(filtered) == 1:
                return filtered
        return occurrences

    def _collect_anchor_lineage_ids(
        self, project_id: str, anchor_ids: Sequence[str]
    ) -> List[str]:
        """Percorre `parent_anchor_id` para trás para localizar dependências em ancestrais."""
        lineage: List[str] = []
        seen = set()
        stack = list(anchor_ids)
        while stack:
            aid = stack.pop()
            if not aid or aid in seen:
                continue
            seen.add(aid)
            lineage.append(aid)
            row = self.conn.execute(
                "SELECT parent_anchor_id FROM anchors WHERE project_id = ? AND id = ?",
                (project_id, aid),
            ).fetchone()
            if row and row["parent_anchor_id"]:
                stack.append(row["parent_anchor_id"])
        return lineage

    def _context_matches_sustained_ancestor(
        self,
        project_id: str,
        start_anchor_id: Optional[str],
        actual_prefix: str,
        actual_suffix: str,
    ) -> bool:
        """Verifica se o contexto imediato é idêntico ao da última âncora sustentada na linhagem."""
        seen = set()
        cur_id = start_anchor_id
        while cur_id and cur_id not in seen:
            seen.add(cur_id)
            row = self.conn.execute(
                """
                SELECT a.*, sv.content
                FROM anchors a
                JOIN sources_versions sv ON sv.id = a.source_version_id
                WHERE a.project_id = ? AND a.id = ?
                """,
                (project_id, cur_id),
            ).fetchone()
            if not row:
                return False
            if row["entailment_status"] == "sustenta":
                occs = self._find_quote_occurrences(
                    [row],
                    row["quote_exact"],
                    row["prefix_context"],
                    row["suffix_context"],
                )
                if len(occs) != 1:
                    return False
                return (
                    occs[0]["prefix"] == actual_prefix
                    and occs[0]["suffix"] == actual_suffix
                )
            cur_id = row["parent_anchor_id"]
        return False

    def _version_anchor_dependencies(
        self,
        project_id: str,
        old_anchor_ids: Sequence[str],
        new_anchor_id: str,
        project_rev: int,
    ) -> None:
        if not old_anchor_ids:
            return
        placeholders = ",".join("?" for _ in old_anchor_ids)
        deps = self.conn.execute(
            f"""
            SELECT * FROM relations
            WHERE project_id = ?
              AND tipo = 'depende_de'
              AND destino IN ({placeholders})
              AND valid_from_rev <= ?
              AND (valid_to_rev IS NULL OR valid_to_rev >= ?)
            """,
            [project_id, *old_anchor_ids, project_rev, project_rev],
        ).fetchall()
        for dep in deps:
            self._insert_next_relation_rev(
                dep,
                project_rev=project_rev,
                destino=new_anchor_id,
            )

    def reanchor_record(
        self,
        project_id: str,
        record_id: str,
        target_project_rev: int,
        source_role: str = "canonico",
        entailment_checker: Optional[Callable[[Dict[str, Any]], str]] = None,
    ) -> List[str]:
        """Reancora um registro na revisão alvo mantendo a âncora anterior no histórico."""
        rec_row = self.conn.execute(
            """
            SELECT record_rev FROM records
            WHERE project_id = ? AND id = ?
              AND valid_from_rev <= ?
              AND (valid_to_rev IS NULL OR valid_to_rev >= ?)
            ORDER BY record_rev DESC LIMIT 1
            """,
            (project_id, record_id, target_project_rev, target_project_rev),
        ).fetchone()
        if not rec_row:
            raise ValueError(f"Registro {record_id} não está vigente em rev {target_project_rev}")

        prior_same_role = self.conn.execute(
            """
            SELECT a.* FROM anchors a
            JOIN sources_versions sv ON sv.id = a.source_version_id
            WHERE a.project_id = ? AND a.record_id = ? AND sv.source_role = ?
            ORDER BY a.project_rev DESC, a.id DESC LIMIT 1
            """,
            (project_id, record_id, source_role),
        ).fetchone()
        prior = prior_same_role or self.conn.execute(
            """
            SELECT * FROM anchors
            WHERE project_id = ? AND record_id = ?
            ORDER BY project_rev DESC, id DESC LIMIT 1
            """,
            (project_id, record_id),
        ).fetchone()
        if not prior:
            raise ValueError(f"Registro {record_id} não possui âncora prévia para reancorar")

        sources = self._get_active_sources(
            project_id, target_project_rev, source_role=source_role, include_archived=False
        )
        matches = self._find_quote_occurrences(
            sources,
            prior["quote_exact"],
            prior["prefix_context"],
            prior["suffix_context"],
        )

        # Fecha âncoras anteriormente vigentes desse registro no mesmo source_role
        open_same_role_rows = self.conn.execute(
            """
            SELECT a.id FROM anchors a
            JOIN sources_versions sv ON sv.id = a.source_version_id
            WHERE a.project_id = ? AND a.record_id = ?
              AND sv.source_role = ? AND a.valid_to_rev IS NULL
            """,
            (project_id, record_id, source_role),
        ).fetchall()
        closed_ids = [r["id"] for r in open_same_role_rows]

        created_ids: List[str] = []
        base_name = re.sub(
            r"(?:-(?:canonico|rascunho|alternativo))?-r\d+(?:-\d+|-missing)?$",
            "",
            _short_id(prior["id"]),
        )

        with self.conn:
            for anc_id in closed_ids:
                self.conn.execute(
                    "UPDATE anchors SET valid_to_rev = ? WHERE id = ?",
                    (target_project_rev - 1, anc_id),
                )

            if len(matches) == 1:
                match = matches[0]
                if entailment_checker is not None:
                    entailment = entailment_checker(match)
                elif self._context_matches_sustained_ancestor(
                    project_id,
                    prior["id"],
                    match["prefix"],
                    match["suffix"],
                ):
                    entailment = "sustenta"
                else:
                    entailment = "nao_verificada"
                new_id = f"anc:{base_name}-{source_role}-r{target_project_rev}"
                self.conn.execute(
                    """
                    INSERT INTO anchors (
                        id, project_id, record_id, record_rev, source_version_id,
                        project_rev, valid_from_rev, valid_to_rev,
                        quote_exact, prefix_context, suffix_context,
                        anchor_status, entailment_status, parent_anchor_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, 'resolvida_unica', ?, ?)
                    """,
                    (
                        new_id,
                        project_id,
                        record_id,
                        rec_row["record_rev"],
                        match["source"]["id"],
                        target_project_rev,
                        target_project_rev,
                        prior["quote_exact"],
                        match["prefix"],
                        match["suffix"],
                        entailment,
                        prior["id"],
                    ),
                )
                created_ids.append(new_id)
                if source_role == "canonico":
                    lineage_ids = self._collect_anchor_lineage_ids(project_id, closed_ids)
                    self._version_anchor_dependencies(
                        project_id, lineage_ids, new_id, target_project_rev
                    )
            elif len(matches) >= 2:
                for idx, match in enumerate(matches, start=1):
                    new_id = f"anc:{base_name}-{source_role}-r{target_project_rev}-{idx}"
                    self.conn.execute(
                        """
                        INSERT INTO anchors (
                            id, project_id, record_id, record_rev, source_version_id,
                            project_rev, valid_from_rev, valid_to_rev,
                            quote_exact, prefix_context, suffix_context,
                            anchor_status, entailment_status, parent_anchor_id
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, 'candidata_ambigua', 'nao_verificada', ?)
                        """,
                        (
                            new_id,
                            project_id,
                            record_id,
                            rec_row["record_rev"],
                            match["source"]["id"],
                            target_project_rev,
                            target_project_rev,
                            prior["quote_exact"],
                            match["prefix"],
                            match["suffix"],
                            prior["id"],
                        ),
                    )
                    created_ids.append(new_id)
            else:
                new_id = f"anc:{base_name}-{source_role}-r{target_project_rev}-missing"
                self.conn.execute(
                    """
                    INSERT INTO anchors (
                        id, project_id, record_id, record_rev, source_version_id,
                        project_rev, valid_from_rev, valid_to_rev,
                        quote_exact, prefix_context, suffix_context,
                        anchor_status, entailment_status, parent_anchor_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, '', '', 'nao_encontrada', 'nao_verificada', ?)
                    """,
                    (
                        new_id,
                        project_id,
                        record_id,
                        rec_row["record_rev"],
                        prior["source_version_id"],
                        target_project_rev,
                        target_project_rev,
                        prior["quote_exact"],
                        prior["id"],
                    ),
                )
                created_ids.append(new_id)

        return created_ids

    def resolve_ambiguous_anchor(
        self,
        project_id: str,
        record_id: str,
        chosen_anchor_id: str,
        decision_id: str,
        actor: str,
        project_rev: int,
        rationale: str,
        verified_entailment: Optional[str] = None,
    ) -> str:
        """Escolhe uma âncora dentre candidatas preservando o histórico de revisões anteriores."""
        chosen = self.conn.execute(
            """
            SELECT a.*, sv.source_role
            FROM anchors a
            JOIN sources_versions sv ON sv.id = a.source_version_id
            WHERE a.project_id = ? AND a.id = ? AND a.record_id = ?
              AND a.valid_from_rev <= ?
              AND (a.valid_to_rev IS NULL OR a.valid_to_rev >= ?)
            """,
            (project_id, chosen_anchor_id, record_id, project_rev, project_rev),
        ).fetchone()
        if not chosen:
            raise ValueError(f"Âncora candidata não encontrada/vigente: {chosen_anchor_id}")

        open_candidates = self.conn.execute(
            """
            SELECT a.id FROM anchors a
            JOIN sources_versions sv ON sv.id = a.source_version_id
            WHERE a.project_id = ? AND a.record_id = ? AND sv.source_role = ?
              AND a.valid_to_rev IS NULL
            """,
            (project_id, record_id, chosen["source_role"]),
        ).fetchall()
        open_ids = [r["id"] for r in open_candidates]
        other_ids = [aid for aid in open_ids if aid != chosen_anchor_id]

        if verified_entailment is not None:
            resolved_entailment = verified_entailment
        elif chosen["entailment_status"] != "nao_verificada":
            resolved_entailment = chosen["entailment_status"]
        elif self._context_matches_sustained_ancestor(
            project_id,
            chosen["parent_anchor_id"],
            chosen["prefix_context"],
            chosen["suffix_context"],
        ):
            resolved_entailment = "sustenta"
        else:
            resolved_entailment = "nao_verificada"

        base_resolved = f"anc:{_short_id(chosen_anchor_id)}-resolved-r{project_rev}"
        new_anchor_id = base_resolved
        suffix_idx = 2
        while self.conn.execute(
            "SELECT 1 FROM anchors WHERE id = ?", (new_anchor_id,)
        ).fetchone():
            new_anchor_id = f"{base_resolved}-{suffix_idx}"
            suffix_idx += 1

        with self._transaction():
            for oid in open_ids:
                self.conn.execute(
                    "UPDATE anchors SET valid_to_rev = ? WHERE id = ?",
                    (project_rev - 1, oid),
                )
            self.conn.execute(
                """
                INSERT INTO anchors (
                    id, project_id, record_id, record_rev, source_version_id,
                    project_rev, valid_from_rev, valid_to_rev,
                    quote_exact, prefix_context, suffix_context,
                    anchor_status, entailment_status, parent_anchor_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, 'resolvida_unica', ?, ?)
                """,
                (
                    new_anchor_id,
                    project_id,
                    record_id,
                    chosen["record_rev"],
                    chosen["source_version_id"],
                    project_rev,
                    project_rev,
                    chosen["quote_exact"],
                    chosen["prefix_context"],
                    chosen["suffix_context"],
                    resolved_entailment,
                    chosen_anchor_id,
                ),
            )
            self._insert_decision_row(
                decision_id=decision_id,
                project_id=project_id,
                target_id=new_anchor_id,
                target_rev=1,
                actor=actor,
                project_rev=project_rev,
                action="resolver_localizacao",
                scope=chosen["source_role"],
                rationale=rationale,
                examined_versions={
                    "chosen_candidate": chosen_anchor_id,
                    "resolved_anchor": new_anchor_id,
                    "discarded_candidates": other_ids,
                },
                previous_decision_id=None,
            )
            if chosen["source_role"] == "canonico":
                lineage_ids = self._collect_anchor_lineage_ids(project_id, open_ids)
                self._version_anchor_dependencies(
                    project_id, lineage_ids, new_anchor_id, project_rev
                )
        return decision_id

    # ------------------------------------------------------------------
    # Relações, divisão de entidades e travessia recursiva
    # ------------------------------------------------------------------

    def _insert_next_relation_rev(
        self,
        current_row: sqlite3.Row,
        project_rev: int,
        **overrides: Any,
    ) -> int:
        next_rev = current_row["rel_rev"] + 1
        self.conn.execute(
            """
            UPDATE relations SET valid_to_rev = ?
            WHERE project_id = ? AND id = ? AND rel_rev = ?
            """,
            (project_rev - 1, current_row["project_id"], current_row["id"], current_row["rel_rev"]),
        )
        self.conn.execute(
            """
            INSERT INTO relations (
                id, rel_rev, project_id, origem, destino, tipo, papel, estado,
                evidencias_favoraveis_json, evidencias_contrarias_json,
                coverage_json, source_rev_evaluated, eval_rev,
                release_condition_json, valid_from_rev, valid_to_rev,
                supersedes_rel_rev
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?)
            """,
            (
                current_row["id"],
                next_rev,
                current_row["project_id"],
                overrides.get("origem", current_row["origem"]),
                overrides.get("destino", current_row["destino"]),
                overrides.get("tipo", current_row["tipo"]),
                overrides.get("papel", current_row["papel"]),
                overrides.get("estado", current_row["estado"]),
                overrides.get(
                    "evidencias_favoraveis_json", current_row["evidencias_favoraveis_json"]
                ),
                overrides.get(
                    "evidencias_contrarias_json", current_row["evidencias_contrarias_json"]
                ),
                overrides.get("coverage_json", current_row["coverage_json"]),
                overrides.get("source_rev_evaluated", current_row["source_rev_evaluated"]),
                overrides.get("eval_rev", current_row["eval_rev"]),
                overrides.get(
                    "release_condition_json", current_row["release_condition_json"]
                ),
                project_rev,
                current_row["rel_rev"],
            ),
        )
        return next_rev

    def _add_relation_no_tx(
        self,
        relation_id: str,
        project_id: str,
        origem: str,
        destino: str,
        tipo: str,
        estado: str,
        project_rev: int,
        papel: str = "",
        evidencias_favoraveis: Optional[List[Any]] = None,
        evidencias_contrarias: Optional[List[Any]] = None,
        coverage: Optional[Dict[str, Any]] = None,
        source_rev_evaluated: Optional[int] = None,
        eval_rev: int = 1,
        release_condition: Optional[Dict[str, Any]] = None,
    ) -> int:
        if not relation_id.startswith("rel:"):
            raise ValueError(f"relation_id deve iniciar com 'rel:': {relation_id}")
        self._assert_typed_id_exists(project_id, origem)
        self._assert_typed_id_exists(project_id, destino)

        existing = self.conn.execute(
            """
            SELECT * FROM relations
            WHERE project_id = ? AND id = ?
            ORDER BY rel_rev DESC LIMIT 1
            """,
            (project_id, relation_id),
        ).fetchone()
        if existing:
            return self._insert_next_relation_rev(
                existing,
                project_rev=project_rev,
                origem=origem,
                destino=destino,
                tipo=tipo,
                papel=papel,
                estado=estado,
                evidencias_favoraveis_json=_dumps(evidencias_favoraveis or []),
                evidencias_contrarias_json=_dumps(evidencias_contrarias or []),
                coverage_json=_dumps(coverage or {}),
                source_rev_evaluated=source_rev_evaluated,
                eval_rev=eval_rev,
                release_condition_json=_dumps(release_condition or {}),
            )

        self.conn.execute(
            """
            INSERT INTO relations (
                id, rel_rev, project_id, origem, destino, tipo, papel, estado,
                evidencias_favoraveis_json, evidencias_contrarias_json,
                coverage_json, source_rev_evaluated, eval_rev,
                release_condition_json, valid_from_rev, valid_to_rev,
                supersedes_rel_rev
            ) VALUES (?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL)
            """,
            (
                relation_id,
                project_id,
                origem,
                destino,
                tipo,
                papel,
                estado,
                _dumps(evidencias_favoraveis or []),
                _dumps(evidencias_contrarias or []),
                _dumps(coverage or {}),
                source_rev_evaluated,
                eval_rev,
                _dumps(release_condition or {}),
                project_rev,
            ),
        )
        return 1

    def add_relation(
        self,
        relation_id: str,
        project_id: str,
        origem: str,
        destino: str,
        tipo: str,
        estado: str,
        project_rev: int,
        papel: str = "",
        evidencias_favoraveis: Optional[List[Any]] = None,
        evidencias_contrarias: Optional[List[Any]] = None,
        coverage: Optional[Dict[str, Any]] = None,
        source_rev_evaluated: Optional[int] = None,
        eval_rev: int = 1,
        release_condition: Optional[Dict[str, Any]] = None,
    ) -> int:
        """Cria ou versiona uma relação validando ambos os extremos tipados."""
        with self._transaction():
            return self._add_relation_no_tx(
                relation_id=relation_id,
                project_id=project_id,
                origem=origem,
                destino=destino,
                tipo=tipo,
                estado=estado,
                project_rev=project_rev,
                papel=papel,
                evidencias_favoraveis=evidencias_favoraveis,
                evidencias_contrarias=evidencias_contrarias,
                coverage=coverage,
                source_rev_evaluated=source_rev_evaluated,
                eval_rev=eval_rev,
                release_condition=release_condition,
            )

    def find_affected(
        self, project_id: str, changed_id: str, project_rev: int
    ) -> List[str]:
        """Localiza todos os nós afetados via índice reverso recursivo por tipo de vínculo."""
        rows = self.conn.execute(
            """
            WITH RECURSIVE afetados(id) AS (
                SELECT ?
                UNION
                SELECT CASE WHEN r.tipo = 'participante' THEN r.id ELSE r.origem END
                FROM relations AS r
                JOIN afetados AS a ON r.destino = a.id
                WHERE r.project_id = ?
                  AND r.tipo IN ('participante', 'depende_de')
                  AND r.valid_from_rev <= ?
                  AND (r.valid_to_rev IS NULL OR r.valid_to_rev >= ?)
            )
            SELECT id FROM afetados
            WHERE id != ?
            ORDER BY id
            """,
            (changed_id, project_id, project_rev, project_rev, changed_id),
        ).fetchall()
        return [r["id"] for r in rows]

    def split_entity(
        self,
        project_id: str,
        old_entity_id: str,
        new_entity_ids: Sequence[str],
        project_rev: int,
    ) -> List[str]:
        """Divide uma entidade de forma atômica preservando o texto e suspendendo participações."""
        with self._transaction():
            self._assert_typed_id_exists(project_id, old_entity_id)
            for nid in new_entity_ids:
                self._assert_typed_id_exists(project_id, nid)

            for nid in new_entity_ids:
                split_id = f"rel:SPLIT-{_short_id(old_entity_id)}-TO-{_short_id(nid)}-r{project_rev}"
                self._add_relation_no_tx(
                    relation_id=split_id,
                    project_id=project_id,
                    origem=old_entity_id,
                    destino=nid,
                    tipo="split_into",
                    estado="confirmada",
                    project_rev=project_rev,
                )

            participants = self.conn.execute(
                """
                SELECT * FROM relations
                WHERE project_id = ? AND tipo = 'participante' AND destino = ?
                  AND valid_from_rev <= ?
                  AND (valid_to_rev IS NULL OR valid_to_rev >= ?)
                """,
                (project_id, old_entity_id, project_rev, project_rev),
            ).fetchall()

            for part in participants:
                self._insert_next_relation_rev(
                    part,
                    project_rev=project_rev,
                    estado="atribuicao_incerta",
                )

        return self.find_affected(project_id, old_entity_id, project_rev)

    def resolve_entity_attribution(
        self,
        project_id: str,
        participant_rel_id: str,
        chosen_entity_id: str,
        decision_id: str,
        actor: str,
        project_rev: int,
        rationale: str,
        invalidate_dependent_hypotheses: bool = False,
    ) -> List[str]:
        """Resolve quem participou de um registro após divisão de entidade."""
        self._assert_typed_id_exists(project_id, chosen_entity_id)
        part = self.conn.execute(
            """
            SELECT * FROM relations
            WHERE project_id = ? AND id = ? AND tipo = 'participante'
              AND valid_from_rev <= ?
              AND (valid_to_rev IS NULL OR valid_to_rev >= ?)
            ORDER BY rel_rev DESC LIMIT 1
            """,
            (project_id, participant_rel_id, project_rev, project_rev),
        ).fetchone()
        if not part:
            raise ValueError(f"Relação participante vigente não encontrada: {participant_rel_id}")

        affected_hypotheses: List[str] = []
        with self.conn:
            self._insert_decision_row(
                decision_id=decision_id,
                project_id=project_id,
                target_id=participant_rel_id,
                target_rev=part["rel_rev"],
                actor=actor,
                project_rev=project_rev,
                action="resolver_identidade",
                scope="canonico",
                rationale=rationale,
                examined_versions={
                    "previous_entity": part["destino"],
                    "chosen_entity": chosen_entity_id,
                },
                previous_decision_id=None,
            )
            self._insert_next_relation_rev(
                part,
                project_rev=project_rev,
                destino=chosen_entity_id,
                estado="confirmada",
            )
            if invalidate_dependent_hypotheses:
                affected = self.find_affected(project_id, participant_rel_id, project_rev)
                for aid in affected:
                    if not aid.startswith("rel:"):
                        continue
                    rel_row = self.conn.execute(
                        """
                        SELECT * FROM relations
                        WHERE project_id = ? AND id = ?
                          AND valid_from_rev <= ?
                          AND (valid_to_rev IS NULL OR valid_to_rev >= ?)
                        ORDER BY rel_rev DESC LIMIT 1
                        """,
                        (project_id, aid, project_rev, project_rev),
                    ).fetchone()
                    if rel_row and rel_row["tipo"] != "depende_de":
                        self._insert_next_relation_rev(
                            rel_row,
                            project_rev=project_rev,
                            estado="pendente_revisao",
                        )
                        affected_hypotheses.append(aid)

        return affected_hypotheses

    # ------------------------------------------------------------------
    # Decisões imutáveis e avaliação de vigência por revisão
    # ------------------------------------------------------------------

    def _insert_decision_row(
        self,
        decision_id: str,
        project_id: str,
        target_id: str,
        target_rev: int,
        actor: str,
        project_rev: int,
        action: str,
        scope: str,
        rationale: str,
        examined_versions: Dict[str, Any],
        previous_decision_id: Optional[str],
        created_at: Optional[str] = None,
    ) -> None:
        self.conn.execute(
            """
            INSERT INTO decisions (
                id, project_id, target_id, target_rev, actor, created_at,
                project_rev, action, scope, rationale,
                examined_versions_json, previous_decision_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                decision_id,
                project_id,
                target_id,
                target_rev,
                actor,
                created_at or _now_iso(),
                project_rev,
                action,
                scope,
                rationale,
                _dumps(examined_versions),
                previous_decision_id,
            ),
        )

    def _check_fresh_sources(
        self,
        project_id: str,
        expected_source_hashes: Dict[str, str],
        max_project_rev: Optional[int] = None,
    ) -> None:
        for src_id, expected_hash in expected_source_hashes.items():
            row = self.conn.execute(
                "SELECT document_id, source_role, unit_id, content_hash FROM sources_versions WHERE project_id = ? AND id = ?",
                (project_id, src_id),
            ).fetchone()
            if not row:
                raise StaleEvidenceError(f"Fonte examinada não encontrada: {src_id}")

            sql = """
                SELECT id, content_hash FROM sources_versions
                WHERE project_id = ? AND document_id = ? AND source_role = ? AND unit_id = ?
            """
            params: List[Any] = [
                project_id,
                row["document_id"],
                row["source_role"],
                row["unit_id"],
            ]
            if max_project_rev is not None:
                sql += " AND project_rev <= ?"
                params.append(max_project_rev)
            sql += " ORDER BY project_rev DESC, doc_rev DESC LIMIT 1"

            latest = self.conn.execute(sql, params).fetchone()
            if not latest or latest["id"] != src_id or latest["content_hash"] != expected_hash:
                raise StaleEvidenceError(
                    f"Revisão concorrente detectada para '{row['unit_id']}': "
                    f"esperada {src_id}, vigente {latest['id'] if latest else 'ausente'}."
                )

    def record_decision(
        self,
        decision_id: str,
        project_id: str,
        target_id: str,
        actor: str,
        project_rev: int,
        action: str,
        scope: str,
        rationale: str,
        examined_versions: Optional[Dict[str, Any]] = None,
        target_rev: int = 1,
        previous_decision_id: Optional[str] = None,
        expected_source_hashes: Optional[Dict[str, str]] = None,
        link_dependency: bool = True,
        new_target_state: Optional[str] = None,
        created_at: Optional[str] = None,
    ) -> str:
        """Grava uma decisão humana append-only na mesma transação que o efeito no alvo."""
        if not decision_id.startswith("dec:"):
            raise ValueError(f"decision_id deve iniciar com 'dec:': {decision_id}")

        with self._transaction():
            self._assert_typed_id_exists(project_id, target_id)
            if previous_decision_id:
                self._assert_typed_id_exists(project_id, previous_decision_id)

            if expected_source_hashes:
                self._check_fresh_sources(
                    project_id, expected_source_hashes, max_project_rev=None
                )

            self._insert_decision_row(
                decision_id=decision_id,
                project_id=project_id,
                target_id=target_id,
                target_rev=target_rev,
                actor=actor,
                project_rev=project_rev,
                action=action,
                scope=scope,
                rationale=rationale,
                examined_versions=examined_versions or {},
                previous_decision_id=previous_decision_id,
                created_at=created_at,
            )
            if link_dependency:
                dep_id = f"rel:DEP-{_short_id(decision_id)}-TO-{_short_id(target_id)}"
                self.conn.execute(
                    """
                    INSERT INTO relations (
                        id, rel_rev, project_id, origem, destino, tipo, papel, estado,
                        evidencias_favoraveis_json, evidencias_contrarias_json,
                        coverage_json, source_rev_evaluated, eval_rev,
                        release_condition_json, valid_from_rev, valid_to_rev,
                        supersedes_rel_rev
                    ) VALUES (?, 1, ?, ?, ?, 'depende_de', '', 'confirmada', '[]', '[]', '{}', NULL, 1, '{}', ?, NULL, NULL)
                    """,
                    (dep_id, project_id, decision_id, target_id, project_rev),
                )
            if new_target_state and target_id.startswith("rel:"):
                rel_row = self.conn.execute(
                    """
                    SELECT * FROM relations
                    WHERE project_id = ? AND id = ?
                      AND valid_from_rev <= ?
                      AND (valid_to_rev IS NULL OR valid_to_rev >= ?)
                    ORDER BY rel_rev DESC LIMIT 1
                    """,
                    (project_id, target_id, project_rev, project_rev),
                ).fetchone()
                if rel_row:
                    self._insert_next_relation_rev(
                        rel_row,
                        project_rev=project_rev,
                        estado=new_target_state,
                    )
        return decision_id

    def undo_decision(
        self,
        project_id: str,
        decision_id: str,
        new_decision_id: str,
        actor: str,
        project_rev: int,
        rationale: str,
    ) -> str:
        """Desfaz uma decisão preservando a trilha histórica e verificando mudanças nas fontes."""
        orig = self.conn.execute(
            "SELECT * FROM decisions WHERE project_id = ? AND id = ?",
            (project_id, decision_id),
        ).fetchone()
        if not orig:
            raise ValueError(f"Decisão não encontrada: {decision_id}")

        examined = json.loads(orig["examined_versions_json"])
        source_hashes = examined.get("source_hashes") or {}
        source_changed = False
        if source_hashes:
            try:
                self._check_fresh_sources(
                    project_id, source_hashes, max_project_rev=project_rev
                )
            except StaleEvidenceError:
                source_changed = True

        with self.conn:
            self._insert_decision_row(
                decision_id=new_decision_id,
                project_id=project_id,
                target_id=orig["target_id"],
                target_rev=orig["target_rev"],
                actor=actor,
                project_rev=project_rev,
                action="desfazer",
                scope=orig["scope"],
                rationale=rationale,
                examined_versions={
                    "undone_decision": decision_id,
                    "source_changed_since_decision": source_changed,
                },
                previous_decision_id=decision_id,
            )
            if orig["target_id"].startswith("rel:"):
                current_rel = self.conn.execute(
                    """
                    SELECT * FROM relations
                    WHERE project_id = ? AND id = ?
                      AND valid_from_rev <= ?
                      AND (valid_to_rev IS NULL OR valid_to_rev >= ?)
                    ORDER BY rel_rev DESC LIMIT 1
                    """,
                    (project_id, orig["target_id"], project_rev, project_rev),
                ).fetchone()
                if current_rel:
                    if source_changed:
                        restored_state = "pendente_revisao"
                    elif current_rel["supersedes_rel_rev"] is not None:
                        prev_rel = self.conn.execute(
                            """
                            SELECT estado FROM relations
                            WHERE project_id = ? AND id = ? AND rel_rev = ?
                            """,
                            (
                                project_id,
                                orig["target_id"],
                                current_rel["supersedes_rel_rev"],
                            ),
                        ).fetchone()
                        restored_state = prev_rel["estado"] if prev_rel else "proposta"
                    else:
                        restored_state = "proposta"
                    self._insert_next_relation_rev(
                        current_rel,
                        project_rev=project_rev,
                        estado=restored_state,
                    )
        return new_decision_id

    def evaluate_decision_status(
        self, project_id: str, decision_id: str, project_rev: int
    ) -> Dict[str, Any]:
        """Calcula vigência operacional e todas as causas ativas de suspensão na revisão dada."""
        dec = self.conn.execute(
            "SELECT * FROM decisions WHERE project_id = ? AND id = ?",
            (project_id, decision_id),
        ).fetchone()
        if not dec:
            raise ValueError(f"Decisão não encontrada: {decision_id}")

        if dec["project_rev"] > project_rev:
            return {
                "decision_id": decision_id,
                "project_rev": project_rev,
                "effective_status": "nao_existia",
                "suspension_reasons": [],
                "is_historical_preserved": True,
            }

        follow_up = self.conn.execute(
            """
            SELECT id, action FROM decisions
            WHERE project_id = ? AND previous_decision_id = ? AND project_rev <= ?
            ORDER BY project_rev DESC LIMIT 1
            """,
            (project_id, decision_id, project_rev),
        ).fetchone()
        if follow_up:
            status = "desfeita" if follow_up["action"] == "desfazer" else "superada"
            return {
                "decision_id": decision_id,
                "project_rev": project_rev,
                "effective_status": status,
                "suspension_reasons": [],
                "is_historical_preserved": True,
            }

        downstream_rows = self.conn.execute(
            """
            WITH RECURSIVE premissas(id) AS (
                SELECT ?
                UNION
                SELECT r.destino
                FROM relations AS r
                JOIN premissas AS p
                  ON (r.origem = p.id OR (r.id = p.id AND r.tipo = 'depende_de'))
                WHERE r.project_id = ?
                  AND r.tipo = 'depende_de'
                  AND r.valid_from_rev <= ?
                  AND (r.valid_to_rev IS NULL OR r.valid_to_rev >= ?)
            )
            SELECT id FROM premissas WHERE id != ? ORDER BY id
            """,
            (decision_id, project_id, project_rev, project_rev, decision_id),
        ).fetchall()
        downstream_ids = [r["id"] for r in downstream_rows]
        if dec["target_id"] not in downstream_ids:
            downstream_ids.insert(0, dec["target_id"])

        reasons: List[Dict[str, Any]] = []
        seen_keys = set()
        record_ids_to_check_anchors = set()

        def _add_reason(key: Tuple[str, str], payload: Dict[str, Any]) -> None:
            if key not in seen_keys:
                seen_keys.add(key)
                reasons.append(payload)

        for nid in downstream_ids:
            if nid.startswith("rel:"):
                rel = self.conn.execute(
                    """
                    SELECT * FROM relations
                    WHERE project_id = ? AND id = ?
                      AND valid_from_rev <= ?
                      AND (valid_to_rev IS NULL OR valid_to_rev >= ?)
                    ORDER BY rel_rev DESC LIMIT 1
                    """,
                    (project_id, nid, project_rev, project_rev),
                ).fetchone()
                if not rel:
                    continue
                if rel["estado"] in _SUSPENDING_REL_STATES:
                    _add_reason(
                        ("rel", nid),
                        {
                            "type": "relation_state",
                            "id": nid,
                            "rel_tipo": rel["tipo"],
                            "estado": rel["estado"],
                        },
                    )
                if rel["tipo"] == "participante" and rel["origem"].startswith("rec:"):
                    record_ids_to_check_anchors.add(rel["origem"])
            elif nid.startswith("rec:"):
                rec = self.conn.execute(
                    """
                    SELECT * FROM records
                    WHERE project_id = ? AND id = ?
                      AND valid_from_rev <= ?
                      AND (valid_to_rev IS NULL OR valid_to_rev >= ?)
                    ORDER BY record_rev DESC LIMIT 1
                    """,
                    (project_id, nid, project_rev, project_rev),
                ).fetchone()
                if rec and rec["validade"] in ("pendente_revisao", "obsoleta"):
                    _add_reason(
                        ("rec", nid),
                        {
                            "type": "record_validity",
                            "id": nid,
                            "validade": rec["validade"],
                        },
                    )
                record_ids_to_check_anchors.add(nid)
            elif nid.startswith("anc:"):
                anc = self.conn.execute(
                    """
                    SELECT a.*, sv.source_role
                    FROM anchors a
                    JOIN sources_versions sv ON sv.id = a.source_version_id
                    WHERE a.project_id = ? AND a.id = ?
                    """,
                    (project_id, nid),
                ).fetchone()
                if anc:
                    record_ids_to_check_anchors.add(anc["record_id"])
                    is_active = anc["valid_from_rev"] <= project_rev and (
                        anc["valid_to_rev"] is None or anc["valid_to_rev"] >= project_rev
                    )
                    if is_active:
                        self._collect_anchor_reasons(anc, _add_reason)

        scope_role = "rascunho" if dec["scope"] == "rascunho" else "canonico"
        for rec_id in sorted(record_ids_to_check_anchors):
            anc_rows = self.conn.execute(
                """
                SELECT a.*, sv.source_role
                FROM anchors a
                JOIN sources_versions sv ON sv.id = a.source_version_id
                WHERE a.project_id = ? AND a.record_id = ? AND sv.source_role = ?
                  AND a.valid_from_rev <= ?
                  AND (a.valid_to_rev IS NULL OR a.valid_to_rev >= ?)
                ORDER BY a.id
                """,
                (project_id, rec_id, scope_role, project_rev, project_rev),
            ).fetchall()
            for anc in anc_rows:
                self._collect_anchor_reasons(anc, _add_reason)

        effective_status = "suspensa_por_premissa" if reasons else "ativa"
        return {
            "decision_id": decision_id,
            "project_rev": project_rev,
            "effective_status": effective_status,
            "suspension_reasons": reasons,
            "is_historical_preserved": True,
        }

    def _collect_anchor_reasons(
        self,
        anc: sqlite3.Row,
        add_reason: Callable[[Tuple[str, str], Dict[str, Any]], None],
    ) -> None:
        if anc["anchor_status"] in ("candidata_ambigua", "nao_encontrada"):
            add_reason(
                ("anc_loc", anc["id"]),
                {
                    "type": "anchor_status",
                    "id": anc["id"],
                    "source_version_id": anc["source_version_id"],
                    "anchor_status": anc["anchor_status"],
                },
            )
        if (
            anc["entailment_status"] in ("contexto_alterado", "contradiz")
            or (
                anc["anchor_status"] == "resolvida_unica"
                and anc["entailment_status"] == "nao_verificada"
            )
        ):
            add_reason(
                ("anc_ent", anc["id"]),
                {
                    "type": "entailment_status",
                    "id": anc["id"],
                    "source_version_id": anc["source_version_id"],
                    "entailment_status": anc["entailment_status"],
                },
            )

    def summarize_case_state(
        self,
        project_id: str,
        observation_id: str,
        hypothesis_id: str,
        decision_id: str,
        project_rev: int,
    ) -> Dict[str, Any]:
        """Devolve os 4 blocos exigidos para explicação auditável ao autor."""
        obs = self.conn.execute(
            """
            SELECT * FROM records
            WHERE project_id = ? AND id = ?
              AND valid_from_rev <= ?
              AND (valid_to_rev IS NULL OR valid_to_rev >= ?)
            ORDER BY record_rev DESC LIMIT 1
            """,
            (project_id, observation_id, project_rev, project_rev),
        ).fetchone()
        anchors = self.conn.execute(
            """
            SELECT a.*, sv.source_role, sv.unit_id, sv.document_id
            FROM anchors a
            JOIN sources_versions sv ON sv.id = a.source_version_id
            WHERE a.project_id = ? AND a.record_id = ?
              AND a.valid_from_rev <= ?
              AND (a.valid_to_rev IS NULL OR a.valid_to_rev >= ?)
            ORDER BY sv.source_role, a.id
            """,
            (project_id, observation_id, project_rev, project_rev),
        ).fetchall()

        hyp = self.conn.execute(
            """
            SELECT * FROM relations
            WHERE project_id = ? AND id = ?
              AND valid_from_rev <= ?
              AND (valid_to_rev IS NULL OR valid_to_rev >= ?)
            ORDER BY rel_rev DESC LIMIT 1
            """,
            (project_id, hypothesis_id, project_rev, project_rev),
        ).fetchone()

        dec = self.conn.execute(
            "SELECT * FROM decisions WHERE project_id = ? AND id = ? AND project_rev <= ?",
            (project_id, decision_id, project_rev),
        ).fetchone()
        dec_eval = self.evaluate_decision_status(project_id, decision_id, project_rev)

        participants = self.conn.execute(
            """
            SELECT * FROM relations
            WHERE project_id = ? AND origem = ? AND tipo = 'participante'
              AND valid_from_rev <= ?
              AND (valid_to_rev IS NULL OR valid_to_rev >= ?)
            ORDER BY id
            """,
            (project_id, observation_id, project_rev, project_rev),
        ).fetchall()

        uncertain_participants = []
        for p in participants:
            if p["estado"] == "atribuicao_incerta":
                candidates = self.conn.execute(
                    """
                    SELECT destino FROM relations
                    WHERE project_id = ? AND origem = ? AND tipo = 'split_into'
                      AND valid_from_rev <= ?
                      AND (valid_to_rev IS NULL OR valid_to_rev >= ?)
                    ORDER BY destino
                    """,
                    (project_id, p["destino"], project_rev, project_rev),
                ).fetchall()
                uncertain_participants.append(
                    {
                        "relation_id": p["id"],
                        "papel": p["papel"],
                        "original_entity": p["destino"],
                        "candidates": [c["destino"] for c in candidates],
                    }
                )

        canonical_anchors = [
            {
                "anchor_id": a["id"],
                "unit_id": a["unit_id"],
                "quote_exact": a["quote_exact"],
                "anchor_status": a["anchor_status"],
                "entailment_status": a["entailment_status"],
            }
            for a in anchors
            if a["source_role"] == "canonico"
        ]
        draft_copies = [
            {
                "anchor_id": a["id"],
                "document_id": a["document_id"],
                "unit_id": a["unit_id"],
                "source_role": a["source_role"],
            }
            for a in anchors
            if a["source_role"] != "canonico"
        ]

        return {
            "project_rev": project_rev,
            "o_que_foi_escrito": {
                "record_id": observation_id,
                "validade": obs["validade"] if obs else None,
                "content": json.loads(obs["content_json"]) if obs else None,
                "canonical_anchors": canonical_anchors,
                "other_scope_copies": draft_copies,
            },
            "o_que_foi_inferido": {
                "relation_id": hypothesis_id,
                "tipo": hyp["tipo"] if hyp else None,
                "estado": hyp["estado"] if hyp else None,
                "destino": hyp["destino"] if hyp else None,
            },
            "o_que_o_autor_decidiu": {
                "decision_id": decision_id,
                "action": dec["action"] if dec else None,
                "decided_at_rev": dec["project_rev"] if dec else None,
                "examined_versions": (
                    json.loads(dec["examined_versions_json"]) if dec else None
                ),
                "effective_status": dec_eval["effective_status"],
            },
            "o_que_ficou_incerto": {
                "suspension_reasons": dec_eval["suspension_reasons"],
                "uncertain_participants": uncertain_participants,
            },
        }

    # ------------------------------------------------------------------
    # Caso 4 estendido: Impedimentos e períodos de viabilidade
    # ------------------------------------------------------------------

    def update_impediment_evaluation(
        self,
        project_id: str,
        proposal_id: str,
        dependency_id: str,
        eval_rev: int,
        new_state: str,
        source_rev_evaluated: int,
        evidence: Dict[str, Any],
        project_rev: int,
        reason: str = "",
        relation_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Atualiza avaliação de impedimento com ordenação monotônica e gera oportunidades por transição."""
        self._assert_typed_id_exists(project_id, proposal_id)
        self._assert_typed_id_exists(project_id, dependency_id)

        rel_id = relation_id or f"rel:IMP-{_short_id(proposal_id)}-{_short_id(dependency_id)}"
        current = self.conn.execute(
            """
            SELECT * FROM relations
            WHERE project_id = ? AND origem = ? AND destino = ? AND tipo = 'impedimento'
              AND valid_from_rev <= ?
              AND (valid_to_rev IS NULL OR valid_to_rev >= ?)
            ORDER BY rel_rev DESC LIMIT 1
            """,
            (project_id, proposal_id, dependency_id, project_rev, project_rev),
        ).fetchone()

        if current:
            if eval_rev < current["eval_rev"]:
                return {
                    "status": "ignored_stale",
                    "preserved_eval_rev": current["eval_rev"],
                    "preserved_state": current["estado"],
                    "opportunity_event": None,
                }
            if eval_rev == current["eval_rev"]:
                if (
                    new_state == current["estado"]
                    and source_rev_evaluated == current["source_rev_evaluated"]
                ):
                    return {
                        "status": "idempotent",
                        "eval_rev": current["eval_rev"],
                        "state": current["estado"],
                        "opportunity_event": None,
                    }
                raise ValueError(
                    f"Avaliação contraditória para eval_rev={eval_rev}: "
                    f"estado atual='{current['estado']}' (src={current['source_rev_evaluated']}), "
                    f"recebido='{new_state}' (src={source_rev_evaluated})."
                )

        ev_payload = [{"reason": reason, **evidence}]
        with self.conn:
            if current:
                self._insert_next_relation_rev(
                    current,
                    project_rev=project_rev,
                    estado=new_state,
                    evidencias_favoraveis_json=_dumps(ev_payload),
                    source_rev_evaluated=source_rev_evaluated,
                    eval_rev=eval_rev,
                )
            else:
                self.conn.execute(
                    """
                    INSERT INTO relations (
                        id, rel_rev, project_id, origem, destino, tipo, papel, estado,
                        evidencias_favoraveis_json, evidencias_contrarias_json,
                        coverage_json, source_rev_evaluated, eval_rev,
                        release_condition_json, valid_from_rev, valid_to_rev,
                        supersedes_rel_rev
                    ) VALUES (?, 1, ?, ?, ?, 'impedimento', '', ?, ?, '[]', '{}', ?, ?, '{}', ?, NULL, NULL)
                    """,
                    (
                        rel_id,
                        project_id,
                        proposal_id,
                        dependency_id,
                        new_state,
                        _dumps(ev_payload),
                        source_rev_evaluated,
                        eval_rev,
                        project_rev,
                    ),
                )

            opportunity_event = self._reconcile_proposal_opportunity(
                project_id=project_id,
                proposal_id=proposal_id,
                project_rev=project_rev,
                trigger_eval_rev=eval_rev,
                trigger_dependency_id=dependency_id,
            )

        return {
            "status": "updated",
            "eval_rev": eval_rev,
            "state": new_state,
            "opportunity_event": opportunity_event,
        }

    def _is_proposal_closed(self, project_id: str, proposal_id: str, project_rev: int) -> bool:
        closed_dec = self.conn.execute(
            """
            SELECT id FROM decisions
            WHERE project_id = ? AND target_id = ? AND action = 'encerrar_ideia'
              AND project_rev <= ?
            ORDER BY project_rev DESC LIMIT 1
            """,
            (project_id, proposal_id, project_rev),
        ).fetchone()
        if not closed_dec:
            return False
        undone = self.conn.execute(
            """
            SELECT 1 FROM decisions
            WHERE project_id = ? AND previous_decision_id = ?
              AND action = 'desfazer' AND project_rev <= ?
            """,
            (project_id, closed_dec["id"], project_rev),
        ).fetchone()
        return undone is None

    def _reconcile_proposal_opportunity(
        self,
        project_id: str,
        proposal_id: str,
        project_rev: int,
        trigger_eval_rev: int,
        trigger_dependency_id: str,
    ) -> Optional[Dict[str, Any]]:
        impediments = self.conn.execute(
            """
            SELECT * FROM relations
            WHERE project_id = ? AND origem = ? AND tipo = 'impedimento'
              AND valid_from_rev <= ?
              AND (valid_to_rev IS NULL OR valid_to_rev >= ?)
            ORDER BY destino
            """,
            (project_id, proposal_id, project_rev, project_rev),
        ).fetchall()
        all_liberated = bool(impediments) and all(
            imp["estado"] == "liberado" for imp in impediments
        )

        active_opp = self.conn.execute(
            """
            SELECT * FROM records
            WHERE project_id = ? AND tipo = 'oportunidade_retomada'
              AND validade = 'vigente' AND valid_to_rev IS NULL
              AND id LIKE ?
            ORDER BY record_rev DESC LIMIT 1
            """,
            (project_id, f"rec:OPP-{_short_id(proposal_id)}-T%"),
        ).fetchone()

        if all_liberated:
            if self._is_proposal_closed(project_id, proposal_id, project_rev):
                return None
            if active_opp:
                return None

            existing_count = self.conn.execute(
                """
                SELECT COUNT(DISTINCT id) AS cnt FROM records
                WHERE project_id = ? AND tipo = 'oportunidade_retomada' AND id LIKE ?
                """,
                (project_id, f"rec:OPP-{_short_id(proposal_id)}-T%"),
            ).fetchone()["cnt"]
            next_seq = existing_count + 1
            opp_id = f"rec:OPP-{_short_id(proposal_id)}-T{next_seq}"
            eval_map = {
                imp["destino"]: {
                    "eval_rev": imp["eval_rev"],
                    "source_rev_evaluated": imp["source_rev_evaluated"],
                }
                for imp in impediments
            }

            self.conn.execute(
                """
                INSERT INTO records (
                    id, record_rev, project_id, valid_from_rev, valid_to_rev,
                    tipo, content_json, perspectiva, escopo_temporal_json,
                    temperatura, certeza, natureza, ativacao_json,
                    validade, autoridade
                ) VALUES (?, 1, ?, ?, NULL, 'oportunidade_retomada', ?, 'sistema', '{}',
                          'quente', 'confirmada', 'ficcional', '["deterministica"]', 'vigente', 'sistema')
                """,
                (
                    opp_id,
                    project_id,
                    project_rev,
                    _dumps(
                        {
                            "proposal_id": proposal_id,
                            "transition_seq": next_seq,
                            "dependencies_eval_map": eval_map,
                        }
                    ),
                ),
            )
            dep_rel_id = f"rel:DEP-{_short_id(opp_id)}"
            self.conn.execute(
                """
                INSERT INTO relations (
                    id, rel_rev, project_id, origem, destino, tipo, papel, estado,
                    evidencias_favoraveis_json, evidencias_contrarias_json,
                    coverage_json, source_rev_evaluated, eval_rev,
                    release_condition_json, valid_from_rev, valid_to_rev,
                    supersedes_rel_rev
                ) VALUES (?, 1, ?, ?, ?, 'depende_de', '', 'confirmada', '[]', '[]', '{}', NULL, ?, '{}', ?, NULL, NULL)
                """,
                (dep_rel_id, project_id, opp_id, proposal_id, trigger_eval_rev, project_rev),
            )
            self._log_audit_run(
                project_id=project_id,
                project_rev=project_rev,
                method="impediment_reconcile",
                findings=[
                    {
                        "event": "opened",
                        "opportunity_id": opp_id,
                        "transition_seq": next_seq,
                        "trigger_dependency": trigger_dependency_id,
                    }
                ],
            )
            return {
                "type": "opened",
                "transition_seq": next_seq,
                "opportunity_id": opp_id,
                "dependencies_eval_map": eval_map,
            }

        # Algum impedimento não está liberado -> invalida oportunidade aberta se existir
        if active_opp:
            next_rev = active_opp["record_rev"] + 1
            self.conn.execute(
                """
                UPDATE records SET valid_to_rev = ?
                WHERE project_id = ? AND id = ? AND record_rev = ?
                """,
                (project_rev - 1, project_id, active_opp["id"], active_opp["record_rev"]),
            )
            self.conn.execute(
                """
                INSERT INTO records (
                    id, record_rev, project_id, valid_from_rev, valid_to_rev,
                    tipo, content_json, perspectiva, escopo_temporal_json,
                    temperatura, certeza, natureza, ativacao_json,
                    validade, autoridade
                ) VALUES (?, ?, ?, ?, NULL, 'oportunidade_retomada', ?, 'sistema', '{}',
                          'fria', 'confirmada', 'ficcional', '["deterministica"]', 'obsoleta', 'sistema')
                """,
                (
                    active_opp["id"],
                    next_rev,
                    project_id,
                    project_rev,
                    active_opp["content_json"],
                ),
            )
            self._log_audit_run(
                project_id=project_id,
                project_rev=project_rev,
                method="impediment_reconcile",
                findings=[
                    {
                        "event": "invalidated",
                        "opportunity_id": active_opp["id"],
                        "trigger_dependency": trigger_dependency_id,
                    }
                ],
            )
            return {
                "type": "invalidated",
                "opportunity_id": active_opp["id"],
                "trigger_dependency": trigger_dependency_id,
            }

        return None

    def _log_audit_run(
        self,
        project_id: str,
        project_rev: int,
        method: str,
        findings: List[Dict[str, Any]],
    ) -> str:
        cnt = self.conn.execute(
            "SELECT COUNT(*) AS cnt FROM audit_runs WHERE project_id = ?",
            (project_id,),
        ).fetchone()["cnt"]
        run_id = f"run:{project_id}-{cnt + 1:04d}"
        self.conn.execute(
            """
            INSERT INTO audit_runs (
                id, project_id, project_rev, authorization, method,
                budget_json, usage_json, coverage_json, findings_json, created_at
            ) VALUES (?, ?, ?, 'auto_reconcile', ?, '{}', '{}', '{}', ?, ?)
            """,
            (run_id, project_id, project_rev, method, _dumps(findings), _now_iso()),
        )
        return run_id
