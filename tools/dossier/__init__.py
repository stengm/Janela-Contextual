"""Optional domain-agnostic dossier builder (v4.2) with directed spans and session dedup."""

from .builder import (
    DossierBudget,
    DossierBuilder,
    DossierResult,
    DossierScene,
    QuerySpec,
    SpanDelivery,
    SpanRequest,
)
from .evidence import (
    EvidenceState,
    QueryCoverage,
    audit_query_coverage,
    verify_evidence_fts5,
)
from .intervals import (
    count_rendered_chars,
    extract_scene_date,
    fts5_matches_text,
    locate_anchor_span,
    locate_anchor_span_with_reason,
    merge_intervals,
    render_intervals,
    resolve_directed_span,
    split_paragraphs,
    subtract_intervals,
)
from .renderer import measure_markdown_accounting, render_dossier_markdown
from .session import SessionSpanLedger

__all__ = [
    "DossierBudget",
    "DossierBuilder",
    "DossierResult",
    "DossierScene",
    "EvidenceState",
    "QueryCoverage",
    "QuerySpec",
    "SessionSpanLedger",
    "SpanDelivery",
    "SpanRequest",
    "audit_query_coverage",
    "count_rendered_chars",
    "extract_scene_date",
    "fts5_matches_text",
    "locate_anchor_span",
    "locate_anchor_span_with_reason",
    "measure_markdown_accounting",
    "merge_intervals",
    "render_dossier_markdown",
    "render_intervals",
    "resolve_directed_span",
    "split_paragraphs",
    "subtract_intervals",
    "verify_evidence_fts5",
]
