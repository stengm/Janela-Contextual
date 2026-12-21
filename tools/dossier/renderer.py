"""Markdown renderer and reconciled character/token accounting for ``DossierResult``."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from .builder import DossierResult


def measure_markdown_accounting(
    result: DossierResult,
    markdown: str,
) -> Dict[str, Any]:
    """Reconcile full Markdown size against excerpt, narrative, marker, and session novelty."""
    full_chars = len(markdown)
    metadata_chars = max(0, full_chars - result.chars_delivered)
    return {
        "full_markdown_chars": full_chars,
        "full_markdown_est_tokens": full_chars // 4,
        "metadata_and_table_chars": metadata_chars,
        "excerpt_chars": result.chars_delivered,
        "excerpt_est_tokens": result.estimated_tokens_delivered,
        "narrative_chars": result.narrative_chars_delivered,
        "marker_chars": result.marker_chars_delivered,
        "novel_narrative_chars": result.novel_narrative_chars,
        "repeated_narrative_chars": result.repeated_narrative_chars,
        "repetition_pct": result.repetition_pct,
    }


def render_dossier_markdown(
    result: DossierResult,
    *,
    title: str = "Context Dossier (Janela Contextual v4.2)",
    instructions: Sequence[str] = (),
    max_markdown_chars: Optional[int] = None,
) -> str:
    """Render a ``DossierResult`` with two-level coverage, directed reads, and full omissions."""
    lines: List[str] = [
        f"# {title}",
        "",
        (
            f"- **Scope:** `project_id={result.project_id}` · "
            f"`project_rev={result.project_rev}` · "
            f"`source_role={result.source_role or 'all'}`"
        ),
        (
            f"- **Excerpt budget (excludes headers and tables):** {result.chars_delivered:,} / {result.budget.max_chars:,} chars "
            f"(~{result.estimated_tokens_delivered:,} est. tokens = "
            f"**{result.share_of_corpus_pct}%** of {result.corpus_estimated_tokens:,} "
            f"authorized corpus tokens) · {len(result.scenes)} / {result.budget.max_scenes} scenes"
        ),
        (
            f"- **Narrative breakdown:** {result.narrative_chars_delivered:,} narrative chars "
            f"({result.novel_narrative_chars:,} novel, {result.repeated_narrative_chars:,} repeated = "
            f"{result.repetition_pct}%) · {result.marker_chars_delivered:,} omission/separator chars"
        ),
    ]
    if result.session_skipped_units:
        sk = ", ".join(f"`{u}`" for u in result.session_skipped_units)
        lines.append(f"- **Skipped (already delivered in session):** {sk}")
    if result.budget_truncated_units:
        trunc = ", ".join(f"`{u}`" for u in result.budget_truncated_units)
        lines.append(f"- **Budget-truncated units:** {trunc}")
    if result.unauthorized_or_missing_pins:
        miss = ", ".join(f"`{u}`" for u in result.unauthorized_or_missing_pins)
        lines.append(f"- **Unavailable or ambiguous pins:** {miss}")
    lines.append("")

    if instructions:
        lines.extend(instructions)
        lines.append("")

    if result.coverages:
        lines.append("## Two-Level Coverage & Verified Cross-References")
        lines.append("")
        lines.append(
            "| Query | Matching units included / hits | Round lexical evidence | Session lexical evidence | Other matching units |"
        )
        lines.append("|---|---:|---:|---:|---|")

        for cov in result.coverages:
            notes = []
            for name, ids in [
                ("ausente_na_fonte", cov.absent_in_source_ids),
                ("omitida_no_recorte", cov.omitted_in_excerpt_ids),
                ("pinned outside search hits", cov.nonmatching_pins),
            ]:
                if ids:
                    notes.append(name + ": " + ", ".join(f"`{u}`" for u in ids))
            if cov.satisfied_by_prior_round_ids:
                pr_items = []
                for u, rnums in cov.satisfied_by_prior_round_ids.items():
                    rtag = ",".join(f"R{r}" for r in rnums)
                    pr_items.append(f"`{u}` [{rtag}]" if rtag else f"`{u}`")
                notes.append("prior round: " + ", ".join(pr_items))
            if cov.reconstructed_in_session_rounds:
                rec_items = []
                for u, rnums in cov.reconstructed_in_session_rounds.items():
                    rtag = "+".join(f"R{r}" for r in rnums)
                    rec_items.append(f"`{u}` [{rtag}]" if rtag else f"`{u}`")
                notes.append("reconstructed in session: " + ", ".join(rec_items))
            round_ev_col = cov.lexical_coverage_ratio if cov.total_hits else "N/A (0 hits)"
            if notes:
                round_ev_col += " (" + "; ".join(notes) + ")"
            sess_ev_col = (
                cov.session_lexical_coverage_ratio if cov.total_hits else "N/A (0 hits)"
            )
            parts = []
            for name, ids in [
                ("verified in other block", cov.verified_in_other_block),
                ("present without this query's evidence", cov.scene_present_without_evidence),
                ("already delivered in session", cov.already_delivered_in_session_ids),
                ("omitted", cov.omitted_ids),
            ]:
                if ids:
                    if name == "already delivered in session" and cov.already_delivered_in_session_rounds:
                        formatted = []
                        for u in ids:
                            rnums = cov.already_delivered_in_session_rounds.get(u, ())
                            rtag = ",".join(f"R{r}" for r in rnums)
                            formatted.append(f"`{u}` [{rtag}]" if rtag else f"`{u}`")
                        parts.append(name + ": " + ", ".join(formatted))
                    else:
                        parts.append(name + ": " + ", ".join(f"`{u}`" for u in ids))
            other_col = "; ".join(parts) or "—"
            label = cov.label.replace("|", r"\|").replace("\n", " ")
            query = cov.query.replace("|", r"\|").replace("\n", " ")
            lines.append(
                f"| `{label}` · `{query}` | {cov.document_coverage_ratio} | {round_ev_col} | {sess_ev_col} | {other_col} |"
            )
        lines.append("")

    if result.span_deliveries:
        lines.append("## Directed Interval Reads")
        lines.append("")
        lines.append(
            "| Label | Target | Requested | Delivered (1-based) | Status | Detail |"
        )
        lines.append("|---|---|---|---|---|---|")
        for sd in result.span_deliveries:
            det = sd.detail or "—"
            lines.append(
                f"| `{sd.label}` | `{sd.requested_target}` | {sd.requested_range_1based} | "
                f"{sd.delivered_intervals_1based} | `{sd.status}` | {det} |"
            )
        lines.append("")

    lines.append(f"**Unique units delivered:** {len(result.scenes)}")
    lines.append("")
    lines.append("---")
    lines.append("")

    for sc in result.scenes:
        date_str = sc.date_explicit or "no header detected"
        sel_parts = [f"`{lb}`" for lb in sc.matched_labels] + [
            f"`span:{lb}`" for lb in sc.span_labels
        ]
        labels_str = ", ".join(sel_parts) or "—"
        reason_str = (
            f" | **Full-scene reason:** `{sc.full_scene_reason}`"
            if sc.full_scene_reason
            else ""
        )
        lines.append(f"### `{sc.unit_id}` — {sc.title}")
        lines.append(
            f"> **Source version:** `{sc.source_version_id}` (rev `{sc.project_rev}`, role `{sc.source_role}`) | "
            f"**Explicit date:** {date_str} | "
            f"**Selected by:** {labels_str} | "
            f"**Scope:** {sc.scope_label}{reason_str}"
        )
        lines.append("")
        lines.append(sc.rendered_text)
        lines.append("")

    markdown = "\n".join(lines).strip() + "\n"
    if max_markdown_chars is not None and len(markdown) > max_markdown_chars:
        raise ValueError(
            f"Complete dossier needs {len(markdown)} characters, limit {max_markdown_chars}"
        )
    return markdown
