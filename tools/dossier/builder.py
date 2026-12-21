"""Domain-agnostic v4.2 dossier builder: directed spans, session dedup, and evidence integrity."""

from __future__ import annotations

import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

_CICLO1_DIR = Path(__file__).resolve().parents[2] / "ciclo1"
if str(_CICLO1_DIR) not in sys.path:
    sys.path.insert(0, str(_CICLO1_DIR))

from engine import MemoryStore  # noqa: E402

from .evidence import QueryCoverage, audit_query_coverage
from .intervals import (
    count_rendered_chars,
    extract_scene_date,
    fts5_matches_text,
    locate_anchor_span_with_reason,
    merge_intervals,
    render_intervals,
    resolve_directed_span,
    split_paragraphs,
)
from .session import SessionSpanLedger

_VALID_DIRECTIONS = ("range", "before", "after", "around")


@dataclass(frozen=True)
class QuerySpec:
    """Single retrieval specification inside a dossier build."""

    label: str
    query: str
    top_k: int = 5
    pinned_unit_ids: Sequence[str] = ()
    target_chars: int = 900
    max_full_chars: int = 1600
    force_full: bool = False
    pinned_source_version_ids: Sequence[str] = ()
    occurrence_index: Optional[int] = None
    prefer_narrative_closure: bool = False
    max_near_window_paras: int = 36

    def __post_init__(self) -> None:
        if not self.label.strip() or not self.query.strip():
            raise ValueError("Each query needs a label and a non-empty FTS5 expression")
        if min(self.top_k, self.target_chars, self.max_full_chars, self.max_near_window_paras) < 0:
            raise ValueError("Query limits must be non-negative")
        if isinstance(self.pinned_unit_ids, str) or isinstance(self.pinned_source_version_ids, str):
            raise TypeError("Provide pins as a sequence of IDs, not a single string")


@dataclass(frozen=True)
class SpanRequest:
    """Directed interval read request (does NOT inflate FTS5 lexical coverage)."""

    label: str
    unit_id: Optional[str] = None
    source_version_id: Optional[str] = None
    start_para: Optional[int] = None
    end_para: Optional[int] = None
    anchor_para: Optional[int] = None
    direction: str = "range"
    context_paras: int = 5
    allow_reread: bool = False

    def __post_init__(self) -> None:
        if not self.label.strip():
            raise ValueError("SpanRequest needs a non-empty label")
        if self.unit_id is not None and not self.unit_id.strip():
            raise ValueError("unit_id cannot be empty or whitespace")
        if self.source_version_id is not None and not self.source_version_id.strip():
            raise ValueError("source_version_id cannot be empty or whitespace")
        if not self.unit_id and not self.source_version_id:
            raise ValueError("SpanRequest needs either unit_id or source_version_id")
        if self.direction not in _VALID_DIRECTIONS:
            raise ValueError(f"direction must be one of {_VALID_DIRECTIONS}")


@dataclass
class SpanDelivery:
    """Audit outcome of a single directed interval read request."""

    label: str
    requested_target: str
    coverage_id: Optional[str]
    unit_id: Optional[str]
    source_version_id: Optional[str]
    requested_range_1based: str
    delivered_intervals_1based: str
    status: str  # delivered | skipped_already_delivered | rejected_unauthorized | rejected_invalid_range | budget_truncated
    clipped: bool = False
    novel_chars: int = 0
    repeated_chars: int = 0
    detail: str = ""


@dataclass(frozen=True)
class DossierBudget:
    """Hard delivery budget applied to rendered scene body text."""

    max_chars: int = 48_000
    max_scenes: int = 30

    def __post_init__(self) -> None:
        if min(self.max_chars, self.max_scenes) < 0:
            raise ValueError("Budget limits must be non-negative")


@dataclass
class DossierScene:
    """Rendered unique source unit with provenance and merged paragraph scope."""

    unit_id: str
    source_version_id: str
    document_id: str
    source_role: str
    project_rev: int
    title: str
    date_explicit: Optional[str]
    matched_labels: List[str]
    merged_intervals: List[Tuple[int, int]]
    scope_label: str
    rendered_text: str
    body_blocks: List[str]
    chars_delivered: int
    coverage_id: str
    span_labels: List[str] = field(default_factory=list)
    full_scene_reason: Optional[str] = None
    narrative_chars: int = 0
    marker_chars: int = 0
    novel_narrative_chars: int = 0
    repeated_narrative_chars: int = 0


@dataclass
class DossierResult:
    """Complete audited dossier output returned by ``DossierBuilder.build``."""

    project_id: str
    project_rev: int
    source_role: Optional[str]
    scenes: List[DossierScene]
    coverages: List[QueryCoverage]
    budget: DossierBudget
    chars_delivered: int
    estimated_tokens_delivered: int
    corpus_chars: int
    corpus_estimated_tokens: int
    share_of_corpus_pct: float
    budget_truncated_units: List[str] = field(default_factory=list)
    unauthorized_or_missing_pins: List[str] = field(default_factory=list)
    span_deliveries: List[SpanDelivery] = field(default_factory=list)
    session_skipped_units: List[str] = field(default_factory=list)
    narrative_chars_delivered: int = 0
    marker_chars_delivered: int = 0
    novel_narrative_chars: int = 0
    repeated_narrative_chars: int = 0
    repetition_pct: float = 0.0
    pending_session_deliveries: List[Tuple[str, str, str, List[Tuple[int, int]]]] = field(
        default_factory=list
    )
    session_committed: bool = False

    def commit_session(
        self,
        ledger: SessionSpanLedger,
        *,
        markdown: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Apply pending deliveries and round metrics to ``ledger`` after render/write succeeds."""
        if self.session_committed:
            raise RuntimeError("DossierResult has already been committed to a session ledger.")
        next_round = ledger.rounds + 1
        for pid, src_ver_id, cov_id, intervals in self.pending_session_deliveries:
            ledger.record_delivery(
                pid,
                src_ver_id,
                cov_id,
                intervals,
                round_num=next_round,
            )
        if markdown is not None:
            full_chars = len(markdown)
            metadata_chars = max(0, full_chars - self.chars_delivered)
        else:
            full_chars = self.chars_delivered
            metadata_chars = 0
        ledger.record_round_metrics(
            markdown_chars=full_chars,
            narrative_chars=self.narrative_chars_delivered,
            novel_chars=self.novel_narrative_chars,
            repeated_chars=self.repeated_narrative_chars,
            marker_chars=self.marker_chars_delivered,
            metadata_chars=metadata_chars,
        )
        self.session_committed = True
        return {
            "full_markdown_chars": full_chars,
            "full_markdown_est_tokens": full_chars // 4,
            "metadata_and_table_chars": metadata_chars,
            "excerpt_chars": self.chars_delivered,
            "excerpt_est_tokens": self.estimated_tokens_delivered,
            "narrative_chars": self.narrative_chars_delivered,
            "marker_chars": self.marker_chars_delivered,
            "novel_narrative_chars": self.novel_narrative_chars,
            "repeated_narrative_chars": self.repeated_narrative_chars,
            "repetition_pct": self.repetition_pct,
        }


def _format_intervals_1based(intervals: Sequence[Tuple[int, int]]) -> str:
    if not intervals:
        return "—"
    return ", ".join(f"{lo + 1}-{hi + 1}" for lo, hi in intervals)


def _format_span_request_desc(req: SpanRequest) -> str:
    if req.direction == "range":
        return f"{req.start_para}-{req.end_para}"
    if req.direction == "before":
        ref = req.anchor_para if req.anchor_para is not None else req.start_para
        return f"before {ref} ({req.context_paras} paras)"
    if req.direction == "after":
        ref = req.anchor_para if req.anchor_para is not None else req.end_para
        return f"after {ref} ({req.context_paras} paras)"
    if req.anchor_para is not None:
        return f"around {req.anchor_para} (±{req.context_paras})"
    return f"around {req.start_para}-{req.end_para} (±{req.context_paras})"


class DossierBuilder:
    """Builds context dossiers strictly through ``MemoryStore`` authorized APIs."""

    def __init__(self, store: MemoryStore) -> None:
        self.store = store

    def build(
        self,
        project_id: str,
        project_rev: int,
        specs: Sequence[QuerySpec] = (),
        *,
        span_requests: Sequence[SpanRequest] = (),
        session: Optional[SessionSpanLedger] = None,
        dedup_session: bool = True,
        source_role: Optional[str] = "canonico",
        include_archived: bool = False,
        actor_permissions: Optional[Sequence[str]] = None,
        budget: Optional[DossierBudget] = None,
        ensure_evidence: bool = True,
        prefer_body_match: bool = True,
    ) -> DossierResult:
        """Retrieve, anchor, union-merge, session-dedup, budget-enforce, and FTS5-audit."""
        effective_budget = budget or DossierBudget()
        specs = tuple(specs)
        span_requests = tuple(span_requests)

        all_labels = [q.label for q in specs] + [s.label for s in span_requests]
        if len(set(all_labels)) != len(all_labels):
            raise ValueError("Labels must be unique across queries and span requests")

        active_rows = self.store._get_active_sources(
            project_id,
            project_rev,
            source_role=source_role,
            include_archived=include_archived,
            actor_permissions=actor_permissions,
        )
        counts = Counter(r["unit_id"] for r in active_rows)
        keys = {
            r["id"]: r["unit_id"] if counts[r["unit_id"]] == 1 else r["id"]
            for r in active_rows
        }
        if len(set(keys.values())) != len(keys):
            keys = {r["id"]: r["id"] for r in active_rows}
        unique_units = {
            r["unit_id"]: keys[r["id"]]
            for r in active_rows
            if counts[r["unit_id"]] == 1
        }
        active_by_unit = {keys[r["id"]]: dict(r) for r in active_rows}
        corpus_chars = sum(len(str(r["content"])) for r in active_rows)
        corpus_tokens = corpus_chars // 4

        unit_order: List[str] = []
        unit_intervals: Dict[str, List[Tuple[int, int]]] = {}
        unit_reread_intervals: Dict[str, List[Tuple[int, int]]] = {}
        unit_labels: Dict[str, List[str]] = {}
        unit_span_labels: Dict[str, List[str]] = {}
        unit_full_reason: Dict[str, Optional[str]] = {}

        spec_all_ids: List[List[str]] = []
        spec_selected_ids: List[List[str]] = []
        missing_pins: List[str] = []

        # 1. Process FTS5 QuerySpecs
        for spec in specs:
            hits = self.store.search_sources_fts(
                project_id,
                spec.query,
                project_rev=project_rev,
                source_role=source_role,
                include_archived=include_archived,
                actor_permissions=actor_permissions,
            )
            if any(h["source_version_id"] not in keys for h in hits):
                raise RuntimeError("Sources changed during retrieval. Rebuild the dossier.")
            hit_ids = [keys[h["source_version_id"]] for h in hits]
            spec_all_ids.append(hit_ids)

            if spec.pinned_unit_ids or spec.pinned_source_version_ids:
                chosen_ids: List[str] = []
                for pins, lookup in (
                    (spec.pinned_unit_ids, unique_units),
                    (spec.pinned_source_version_ids, keys),
                ):
                    for pid in pins:
                        if pid in lookup:
                            if lookup[pid] not in chosen_ids:
                                chosen_ids.append(lookup[pid])
                        elif pid not in missing_pins:
                            missing_pins.append(pid)
            else:
                if prefer_body_match:
                    body_hits = [
                        uid
                        for uid in hit_ids
                        if fts5_matches_text(str(active_by_unit[uid]["content"]), spec.query)
                    ]
                    body_set = set(body_hits)
                    title_only_hits = [uid for uid in hit_ids if uid not in body_set]
                    chosen_ids = (body_hits + title_only_hits)[: spec.top_k]
                else:
                    chosen_ids = hit_ids[: spec.top_k]

            spec_selected_ids.append(chosen_ids)

            for uid in chosen_ids:
                row = active_by_unit[uid]
                paras = split_paragraphs(str(row["content"]))
                span, reason = locate_anchor_span_with_reason(
                    paras,
                    spec.query,
                    target_chars=spec.target_chars,
                    max_full_chars=spec.max_full_chars,
                    force_full=spec.force_full,
                    max_near_window_paras=spec.max_near_window_paras,
                    occurrence_index=spec.occurrence_index,
                    prefer_narrative_closure=spec.prefer_narrative_closure,
                )
                if span is None and paras:
                    span = (0, 0)

                if uid not in unit_intervals:
                    unit_order.append(uid)
                    unit_intervals[uid] = []
                    unit_reread_intervals[uid] = []
                    unit_labels[uid] = []
                    unit_span_labels[uid] = []
                    unit_full_reason[uid] = None
                if span is not None:
                    unit_intervals[uid].append(span)
                if reason is not None:
                    unit_full_reason[uid] = reason
                if spec.label not in unit_labels[uid]:
                    unit_labels[uid].append(spec.label)

        # 2. Process directed SpanRequests (strictly authorized, zero lexical-coverage inflation)
        pending_span_records: List[Dict[str, object]] = []
        for req in span_requests:
            target_label = req.source_version_id or req.unit_id or ""
            req_desc = _format_span_request_desc(req)

            resolved_uid: Optional[str] = None
            reject_detail = "Unit missing, archived, unauthorized, out of revision, or ambiguous."
            if req.source_version_id is not None:
                if req.source_version_id not in keys:
                    reject_detail = (
                        f"Explicit source_version_id '{req.source_version_id}' is invalid, "
                        "missing, archived, unauthorized, or out of revision."
                    )
                else:
                    candidate_uid = keys[req.source_version_id]
                    if (
                        req.unit_id is not None
                        and str(active_by_unit[candidate_uid]["unit_id"]) != req.unit_id
                    ):
                        reject_detail = (
                            f"Mismatch between source_version_id '{req.source_version_id}' "
                            f"and unit_id '{req.unit_id}'."
                        )
                    else:
                        resolved_uid = candidate_uid
            elif req.unit_id is not None and req.unit_id in unique_units:
                resolved_uid = unique_units[req.unit_id]

            if resolved_uid is None:
                pending_span_records.append(
                    {
                        "req": req,
                        "target": target_label,
                        "req_desc": req_desc,
                        "coverage_id": None,
                        "status": "rejected_unauthorized",
                        "clipped": False,
                        "detail": reject_detail,
                    }
                )
                continue

            row = active_by_unit[resolved_uid]
            paras = split_paragraphs(str(row["content"]))
            span, st, clipped = resolve_directed_span(
                len(paras),
                start_para=req.start_para,
                end_para=req.end_para,
                anchor_para=req.anchor_para,
                direction=req.direction,
                context_paras=req.context_paras,
            )
            if span is None:
                pending_span_records.append(
                    {
                        "req": req,
                        "target": target_label,
                        "req_desc": req_desc,
                        "coverage_id": resolved_uid,
                        "status": "rejected_invalid_range",
                        "clipped": clipped,
                        "detail": f"Invalid or empty paragraph range ({st}) for {len(paras)} paragraphs.",
                    }
                )
                continue

            if resolved_uid not in unit_intervals:
                unit_order.append(resolved_uid)
                unit_intervals[resolved_uid] = []
                unit_reread_intervals[resolved_uid] = []
                unit_labels[resolved_uid] = []
                unit_span_labels[resolved_uid] = []
                unit_full_reason[resolved_uid] = None
            if req.allow_reread:
                unit_reread_intervals[resolved_uid].append(span)
            else:
                unit_intervals[resolved_uid].append(span)
            if req.label not in unit_span_labels[resolved_uid]:
                unit_span_labels[resolved_uid].append(req.label)

            pending_span_records.append(
                {
                    "req": req,
                    "target": target_label,
                    "req_desc": req_desc,
                    "coverage_id": resolved_uid,
                    "requested_span": span,
                    "status": "pending",
                    "clipped": clipped,
                    "detail": "clipped_to_bounds" if clipped else "",
                }
            )

        # 3. Apply session-level interval deduplication + hard budget enforcement
        final_scenes: List[DossierScene] = []
        budget_truncated: List[str] = []
        session_skipped: List[str] = []
        delivered_blocks_by_unit: Dict[str, List[str]] = {}
        delivered_intervals_by_unit: Dict[str, List[Tuple[int, int]]] = {}
        full_texts_by_unit: Dict[str, str] = {
            uid: str(row["content"]) for uid, row in active_by_unit.items()
        }

        chars_used = 0
        total_narrative = 0
        total_marker = 0
        total_novel = 0
        total_repeated = 0

        for uid in unit_order:
            row = active_by_unit[uid]
            src_ver_id = str(row["id"])
            paras = split_paragraphs(str(row["content"]))

            req_normal = merge_intervals(unit_intervals[uid])
            req_reread = merge_intervals(unit_reread_intervals[uid])

            if session is not None and dedup_session:
                novel_norm, rep_norm = session.subtract(
                    project_id, src_ver_id, uid, req_normal
                )
                novel_re, rep_re = session.subtract(
                    project_id, src_ver_id, uid, req_reread
                )
                to_deliver = merge_intervals(novel_norm + req_reread)
                novel_all = merge_intervals(novel_norm + novel_re)
                repeated_all = merge_intervals(rep_re)
                if not to_deliver:
                    session_skipped.append(uid)
                    continue
            else:
                to_deliver = merge_intervals(req_normal + req_reread)
                if session is not None:
                    novel_all, repeated_all = session.subtract(
                        project_id, src_ver_id, uid, to_deliver
                    )
                else:
                    novel_all = to_deliver
                    repeated_all = []

            if len(final_scenes) >= effective_budget.max_scenes:
                budget_truncated.append(uid)
                continue

            rendered, scope_label, body_blocks = render_intervals(paras, to_deliver)
            scene_chars = len(rendered)

            if chars_used + scene_chars > effective_budget.max_chars:
                # Hard budget cap is never bypassed, even for the first scene.
                budget_truncated.append(uid)
                continue

            narr_c, mark_c = count_rendered_chars(paras, to_deliver, rendered)
            # Compute novel/repeated chars strictly over paragraphs actually in to_deliver
            del_novel_set = {
                idx for lo, hi in novel_all for idx in range(lo, hi + 1)
            }
            del_idx_list = [idx for lo, hi in to_deliver for idx in range(lo, hi + 1)]
            sc_novel = sum(len(paras[idx]) for idx in del_idx_list if idx in del_novel_set)
            sc_rep = max(0, narr_c - sc_novel)

            chars_used += scene_chars
            total_narrative += narr_c
            total_marker += mark_c
            total_novel += sc_novel
            total_repeated += sc_rep

            delivered_blocks_by_unit[uid] = body_blocks
            delivered_intervals_by_unit[uid] = to_deliver

            reason = unit_full_reason[uid]
            if not (len(to_deliver) == 1 and to_deliver[0] == (0, len(paras) - 1)):
                reason = None

            final_scenes.append(
                DossierScene(
                    unit_id=str(row["unit_id"]),
                    coverage_id=uid,
                    source_version_id=src_ver_id,
                    document_id=str(row["document_id"]),
                    source_role=str(row["source_role"]),
                    project_rev=int(row["project_rev"]),
                    title=str(row["title"]),
                    date_explicit=extract_scene_date(str(row["content"])),
                    matched_labels=list(unit_labels[uid]),
                    span_labels=list(unit_span_labels[uid]),
                    merged_intervals=to_deliver,
                    scope_label=scope_label,
                    rendered_text=rendered,
                    body_blocks=body_blocks,
                    chars_delivered=scene_chars,
                    full_scene_reason=reason,
                    narrative_chars=narr_c,
                    marker_chars=mark_c,
                    novel_narrative_chars=sc_novel,
                    repeated_narrative_chars=sc_rep,
                )
            )

        # 4. Finalize SpanDelivery outcomes and update session ledger
        span_deliveries: List[SpanDelivery] = []
        for rec in pending_span_records:
            req: SpanRequest = rec["req"]  # type: ignore[assignment]
            cov_id = rec["coverage_id"]
            if rec["status"] != "pending" or cov_id is None:
                span_deliveries.append(
                    SpanDelivery(
                        label=req.label,
                        requested_target=str(rec["target"]),
                        coverage_id=str(cov_id) if cov_id else None,
                        unit_id=req.unit_id,
                        source_version_id=req.source_version_id,
                        requested_range_1based=str(rec["req_desc"]),
                        delivered_intervals_1based="—",
                        status=str(rec["status"]),
                        clipped=bool(rec["clipped"]),
                        detail=str(rec["detail"]),
                    )
                )
                continue

            row = active_by_unit[str(cov_id)]
            src_ver_id = str(row["id"])
            req_span: Tuple[int, int] = rec["requested_span"]  # type: ignore[assignment]
            req_already_delivered = False
            if session is not None and dedup_session and not req.allow_reread:
                novel_req, _ = session.subtract(
                    project_id, src_ver_id, str(cov_id), [req_span]
                )
                req_already_delivered = not novel_req

            if str(cov_id) in session_skipped or req_already_delivered:
                span_deliveries.append(
                    SpanDelivery(
                        label=req.label,
                        requested_target=str(rec["target"]),
                        coverage_id=str(cov_id),
                        unit_id=str(row["unit_id"]),
                        source_version_id=src_ver_id,
                        requested_range_1based=str(rec["req_desc"]),
                        delivered_intervals_1based="—",
                        status="skipped_already_delivered",
                        clipped=bool(rec["clipped"]),
                        detail="All requested paragraphs were already delivered in this session.",
                    )
                )
            elif str(cov_id) in budget_truncated:
                span_deliveries.append(
                    SpanDelivery(
                        label=req.label,
                        requested_target=str(rec["target"]),
                        coverage_id=str(cov_id),
                        unit_id=str(row["unit_id"]),
                        source_version_id=src_ver_id,
                        requested_range_1based=str(rec["req_desc"]),
                        delivered_intervals_1based="—",
                        status="budget_truncated",
                        clipped=bool(rec["clipped"]),
                        detail="Omitted because hard dossier budget was reached.",
                    )
                )
            else:
                paras = split_paragraphs(str(row["content"]))
                del_ivs = delivered_intervals_by_unit.get(str(cov_id), [])
                # Intersect requested span with actually delivered intervals
                ov_lo_hi: List[Tuple[int, int]] = []
                for d_lo, d_hi in del_ivs:
                    lo = max(req_span[0], d_lo)
                    hi = min(req_span[1], d_hi)
                    if lo <= hi:
                        ov_lo_hi.append((lo, hi))
                if not ov_lo_hi:
                    span_deliveries.append(
                        SpanDelivery(
                            label=req.label,
                            requested_target=str(rec["target"]),
                            coverage_id=str(cov_id),
                            unit_id=str(row["unit_id"]),
                            source_version_id=src_ver_id,
                            requested_range_1based=str(rec["req_desc"]),
                            delivered_intervals_1based="—",
                            status="budget_truncated",
                            clipped=bool(rec["clipped"]),
                            detail="Omitted because hard dossier budget was reached.",
                        )
                    )
                    continue
                if session is not None:
                    nov_i, rep_i = session.subtract(
                        project_id, src_ver_id, str(cov_id), ov_lo_hi
                    )
                else:
                    nov_i, rep_i = ov_lo_hi, []
                nov_c = sum(len(paras[idx]) for lo, hi in nov_i for idx in range(lo, hi + 1))
                rep_c = sum(len(paras[idx]) for lo, hi in rep_i for idx in range(lo, hi + 1))
                span_deliveries.append(
                    SpanDelivery(
                        label=req.label,
                        requested_target=str(rec["target"]),
                        coverage_id=str(cov_id),
                        unit_id=str(row["unit_id"]),
                        source_version_id=src_ver_id,
                        requested_range_1based=str(rec["req_desc"]),
                        delivered_intervals_1based=_format_intervals_1based(ov_lo_hi),
                        status="delivered",
                        clipped=bool(rec["clipped"]),
                        novel_chars=nov_c,
                        repeated_chars=rep_c,
                        detail=str(rec["detail"]),
                    )
                )

        pending_deliveries: List[Tuple[str, str, str, List[Tuple[int, int]]]] = [
            (project_id, sc.source_version_id, sc.coverage_id, list(sc.merged_intervals))
            for sc in final_scenes
        ]

        # 5. Audit FTS5 QuerySpecs ONLY (SpanRequests never inflate lexical coverage)
        # Keep caller's session read-only and separate current-round visibility from
        # cumulative session visibility (using a cloned provisional ledger).
        delivered_set = set(delivered_blocks_by_unit)
        session_skip_set = set(session_skipped)
        session_blocks_by_unit: Optional[Dict[str, List[str]]] = None
        prior_round_blocks_by_unit: Optional[Dict[str, Dict[int, List[str]]]] = None
        session_intervals_by_round_by_unit: Optional[
            Dict[str, Dict[int, List[Tuple[int, int]]]]
        ] = None
        paragraphs_by_unit: Optional[Dict[str, List[str]]] = None
        already_delivered_rounds: Dict[str, List[int]] = {}
        if session is not None and dedup_session:
            provisional = session.clone()
            provisional_round = provisional.rounds + 1
            for pid, src_ver_id, cov_id, intervals in pending_deliveries:
                provisional.record_delivery(
                    pid, src_ver_id, cov_id, intervals, round_num=provisional_round
                )
            session_blocks_by_unit = {}
            prior_round_blocks_by_unit = {}
            session_intervals_by_round_by_unit = {}
            paragraphs_by_unit = {}
            for uid in delivered_blocks_by_unit:
                row = active_by_unit[uid]
                src_ver_id = str(row["id"])
                paras = split_paragraphs(str(row["content"]))
                paragraphs_by_unit[uid] = paras
                prior_and_now = provisional.get_delivered(project_id, src_ver_id, uid)
                if prior_and_now:
                    session_blocks_by_unit[uid] = [
                        "\n\n".join(paras[lo : hi + 1]) for lo, hi in prior_and_now
                    ]
                by_round = session.get_delivered_by_round(project_id, src_ver_id, uid)
                if by_round:
                    prior_round_blocks_by_unit[uid] = {
                        rnum: ["\n\n".join(paras[lo : hi + 1]) for lo, hi in ivs]
                        for rnum, ivs in by_round.items()
                    }
                session_intervals_by_round_by_unit[uid] = (
                    provisional.get_delivered_by_round(project_id, src_ver_id, uid)
                )
            for uid in session_skipped:
                row = active_by_unit[uid]
                src_ver_id = str(row["id"])
                already_delivered_rounds[uid] = session.get_prior_rounds(
                    project_id, src_ver_id, uid
                )

        coverages: List[QueryCoverage] = []
        for spec, all_ids, sel_ids in zip(specs, spec_all_ids, spec_selected_ids):
            kept_sel = [u for u in sel_ids if u in delivered_set]
            skipped_here = [u for u in sel_ids if u in session_skip_set]
            trunc_here = [u for u in sel_ids if u in budget_truncated]
            cov = audit_query_coverage(
                label=spec.label,
                query=spec.query,
                all_hit_ids=all_ids,
                selected_ids=kept_sel,
                full_texts_by_unit=full_texts_by_unit,
                delivered_blocks_by_unit=delivered_blocks_by_unit,
                budget_truncated_ids=trunc_here,
                already_delivered_in_session_ids=skipped_here,
                session_blocks_by_unit=session_blocks_by_unit,
                prior_round_blocks_by_unit=prior_round_blocks_by_unit,
                session_intervals_by_round_by_unit=session_intervals_by_round_by_unit,
                paragraphs_by_unit=paragraphs_by_unit,
                already_delivered_in_session_rounds=already_delivered_rounds,
            )
            coverages.append(cov)

        est_tokens = chars_used // 4
        share_pct = (
            round((est_tokens / corpus_tokens) * 100.0, 2) if corpus_tokens > 0 else 0.0
        )
        rep_pct = (
            round((total_repeated / total_narrative) * 100.0, 2)
            if total_narrative > 0
            else 0.0
        )

        return DossierResult(
            project_id=project_id,
            project_rev=project_rev,
            source_role=source_role,
            scenes=final_scenes,
            coverages=coverages,
            budget=effective_budget,
            chars_delivered=chars_used,
            estimated_tokens_delivered=est_tokens,
            corpus_chars=corpus_chars,
            corpus_estimated_tokens=corpus_tokens,
            share_of_corpus_pct=share_pct,
            budget_truncated_units=budget_truncated,
            unauthorized_or_missing_pins=missing_pins,
            span_deliveries=span_deliveries,
            session_skipped_units=session_skipped,
            narrative_chars_delivered=total_narrative,
            marker_chars_delivered=total_marker,
            novel_narrative_chars=total_novel,
            repeated_narrative_chars=total_repeated,
            repetition_pct=rep_pct,
            pending_session_deliveries=pending_deliveries,
        )
