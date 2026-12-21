"""Paragraph-level FTS5 anchoring, directed spans, interval algebra, and date extraction."""

from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

_CICLO1_DIR = Path(__file__).resolve().parents[2] / "ciclo1"
if str(_CICLO1_DIR) not in sys.path:
    sys.path.insert(0, str(_CICLO1_DIR))

from engine import _sanitize_fts5_query  # noqa: E402

_DATE_PATTERNS = (
    re.compile(r"\b(\d{1,2}/\d{1,2}/\d{4}(?:\s*[—–-]\s*\d{1,2}:\d{2})?)\b"),
    re.compile(r"\b(\d{4}-\d{2}-\d{2}(?:[ T]\d{1,2}:\d{2})?)\b"),
)
_EPIGRAPH_ATTR_RE = re.compile(r"^\*[^*]+\*\.?$")
_SPEECH_PREFIXES = ("—", "-", '"', "“")
_NOT_TOKEN_RE = re.compile(r"\bNOT\b")


def split_paragraphs(content: str) -> List[str]:
    """Split text into non-empty stripped paragraphs."""
    return [p.strip() for p in content.splitlines() if p.strip()]


def extract_scene_date(
    content: str,
    max_scan_paragraphs: int = 6,
) -> Optional[str]:
    """Extract an explicit leading date header, skipping optional epigraph blocks."""
    paras = split_paragraphs(content)
    for para in paras[:max_scan_paragraphs]:
        stripped = para.strip()
        header = stripped.strip("*_ ").strip()
        for pat in _DATE_PATTERNS:
            m = pat.match(header)
            if m:
                return m.group(1)
        if stripped.startswith("*“") or stripped.startswith('*"'):
            continue
        if _EPIGRAPH_ATTR_RE.match(stripped) and len(stripped) <= 160:
            continue
        break
    return None


def fts5_matches_text(text: str, query: str) -> bool:
    """Evaluate an FTS5 query against a single text block using ephemeral :memory: FTS5."""
    if not text.strip() or not query.strip():
        return False
    safe_query = _sanitize_fts5_query(query)
    conn = sqlite3.connect(":memory:")
    try:
        conn.execute("CREATE VIRTUAL TABLE check_fts USING fts5(unit_id, title, content)")
        conn.execute("INSERT INTO check_fts (content) VALUES (?)", (text,))
        row = conn.execute(
            "SELECT 1 FROM check_fts WHERE check_fts MATCH ? LIMIT 1",
            (safe_query,),
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def _fts5_matching_row_ids(blocks: Sequence[str], query: str) -> List[int]:
    """Return 0-based indices of blocks matching `query` independently in FTS5."""
    if not blocks or not query.strip():
        return []
    safe_query = _sanitize_fts5_query(query)
    conn = sqlite3.connect(":memory:")
    try:
        conn.execute(
            "CREATE VIRTUAL TABLE check_fts USING fts5(idx UNINDEXED, unit_id, title, content)"
        )
        conn.executemany(
            "INSERT INTO check_fts (idx, content) VALUES (?, ?)",
            [(i, b) for i, b in enumerate(blocks)],
        )
        rows = conn.execute(
            "SELECT idx FROM check_fts WHERE check_fts MATCH ? ORDER BY idx ASC",
            (safe_query,),
        ).fetchall()
        return [int(r[0]) for r in rows]
    finally:
        conn.close()


def _window_width_hits(paras: Sequence[str], query: str, width: int) -> List[int]:
    candidates = [
        "\n\n".join(paras[i : i + width]) for i in range(0, len(paras) - width + 1)
    ]
    return _fts5_matching_row_ids(candidates, query)


def _find_shortest_multi_para_window(
    paras: Sequence[str],
    query: str,
    max_width: int,
) -> Optional[Tuple[int, int]]:
    """Find the shortest contiguous paragraph window matching `query` in FTS5.

    Uses binary search on width when the query has no ``NOT`` operator (monotonic).
    Falls back to linear scan when ``NOT`` is present to preserve exact semantics.
    """
    n = len(paras)
    limit = min(max_width, n)
    if limit < 2:
        return None

    has_not = bool(_NOT_TOKEN_RE.search(query))
    if has_not:
        for width in range(2, limit + 1):
            hits = _window_width_hits(paras, query, width)
            if hits:
                return (hits[0], hits[0] + width - 1)
        return None

    # First check upper bound quickly: if max_width doesn't match, no smaller width can.
    hi_hits = _window_width_hits(paras, query, limit)
    if not hi_hits:
        return None

    lo_w = 2
    hi_w = limit
    best = (hi_hits[0], hi_hits[0] + limit - 1)
    while lo_w <= hi_w:
        mid = (lo_w + hi_w) // 2
        mid_hits = _window_width_hits(paras, query, mid)
        if mid_hits:
            best = (mid_hits[0], mid_hits[0] + mid - 1)
            hi_w = mid - 1
        else:
            lo_w = mid + 1
    return best


def _score_closure_candidate(paras: Sequence[str], idx: int) -> Tuple[int, int]:
    """Deterministically favor question+reply, dialogue with attribution, and list lead-ins."""
    n = len(paras)
    p = paras[idx].rstrip()
    score = 0
    if p.endswith("?") and idx + 1 < n and paras[idx + 1].lstrip().startswith(_SPEECH_PREFIXES):
        score += 3
    if p.lstrip().startswith(_SPEECH_PREFIXES):
        if idx > 0 and not paras[idx - 1].lstrip().startswith(_SPEECH_PREFIXES):
            score += 2
        elif idx + 1 < n and not paras[idx + 1].lstrip().startswith(_SPEECH_PREFIXES):
            score += 1
    if p.endswith(":") or p.endswith(":*"):
        score += 1
    # Tie-break toward earlier occurrence
    return (score, -idx)


def locate_anchor_span_with_reason(
    paras: Sequence[str],
    query: str,
    target_chars: int = 900,
    max_full_chars: int = 1600,
    force_full: bool = False,
    max_near_window_paras: int = 36,
    occurrence_index: Optional[int] = None,
    prefer_narrative_closure: bool = False,
) -> Tuple[Optional[Tuple[int, int]], Optional[str]]:
    """Find the anchor paragraph span and explain any full-scene fallback.

    Returns ``(span_or_none, full_scene_reason_or_none)``.
    """
    n = len(paras)
    if n == 0:
        return None, None
    full_text = "\n\n".join(paras)
    if not fts5_matches_text(full_text, query):
        return None, None

    total_chars = sum(len(p) for p in paras)
    if force_full:
        return (0, n - 1), "force_full"
    if total_chars <= max_full_chars:
        return (0, n - 1), "within_max_full_chars"

    single_hits = _fts5_matching_row_ids(paras, query)
    if single_hits:
        if occurrence_index is not None:
            if 0 <= occurrence_index < len(single_hits):
                chosen = single_hits[occurrence_index]
            elif occurrence_index < 0 and abs(occurrence_index) <= len(single_hits):
                chosen = single_hits[occurrence_index]
            else:
                chosen = single_hits[-1]
        elif prefer_narrative_closure and len(single_hits) > 1:
            chosen = max(single_hits, key=lambda idx: _score_closure_candidate(paras, idx))
        else:
            chosen = single_hits[0]
        lo = hi = chosen
    else:
        found = _find_shortest_multi_para_window(paras, query, max_near_window_paras)
        if found is None:
            return (0, n - 1), "window_exceeded_max_near_paras"
        lo, hi = found

    cur_len = sum(len(paras[k]) for k in range(lo, hi + 1))

    # Expand symmetrically in whole paragraphs up to target_chars
    while cur_len < target_chars and (lo > 0 or hi < n - 1):
        expanded = False
        if lo > 0:
            lo -= 1
            cur_len += len(paras[lo])
            expanded = True
        if cur_len < target_chars and hi < n - 1:
            hi += 1
            cur_len += len(paras[hi])
            expanded = True
        if not expanded:
            break

    # Continue over lists immediately following ':' / ':*' or starting with '*'
    list_ext = 0
    while hi < n - 1 and list_ext < 10 and (
        paras[hi].rstrip().endswith(":")
        or paras[hi].rstrip().endswith(":*")
        or paras[hi + 1].lstrip().startswith("*")
    ):
        hi += 1
        list_ext += 1

    # Dialogue closure: avoid ending on a question/lead-in followed by a short reply
    dlg_ext = 0
    while (
        hi < n - 1
        and dlg_ext < 2
        and (paras[hi].rstrip().endswith("?") or paras[hi].rstrip().endswith(":"))
        and paras[hi + 1].lstrip().startswith(_SPEECH_PREFIXES)
        and len(paras[hi + 1]) <= 400
    ):
        hi += 1
        dlg_ext += 1

    return (lo, hi), None


def locate_anchor_span(
    paras: Sequence[str],
    query: str,
    target_chars: int = 900,
    max_full_chars: int = 1600,
    force_full: bool = False,
    max_near_window_paras: int = 36,
    occurrence_index: Optional[int] = None,
    prefer_narrative_closure: bool = False,
) -> Optional[Tuple[int, int]]:
    """Backward-compatible wrapper returning only the paragraph span."""
    span, _ = locate_anchor_span_with_reason(
        paras,
        query,
        target_chars=target_chars,
        max_full_chars=max_full_chars,
        force_full=force_full,
        max_near_window_paras=max_near_window_paras,
        occurrence_index=occurrence_index,
        prefer_narrative_closure=prefer_narrative_closure,
    )
    return span


def resolve_directed_span(
    total_paras: int,
    *,
    start_para: Optional[int] = None,
    end_para: Optional[int] = None,
    anchor_para: Optional[int] = None,
    direction: str = "range",
    context_paras: int = 5,
) -> Tuple[Optional[Tuple[int, int]], str, bool]:
    """Resolve a 1-based directed interval request into a 0-based inclusive span.

    Returns ``(span_0based_or_none, status, clipped)``.
    """
    if total_paras <= 0:
        return None, "invalid_range", False

    clipped = False
    if direction == "range":
        if start_para is None or end_para is None:
            return None, "invalid_range", False
        if start_para < 1 or end_para < start_para or start_para > total_paras:
            return None, "invalid_range", False
        lo_1 = start_para
        hi_1 = end_para
        if hi_1 > total_paras:
            hi_1 = total_paras
            clipped = True
        return (lo_1 - 1, hi_1 - 1), "ok", clipped

    if context_paras < 1:
        return None, "invalid_range", False

    if direction == "before":
        ref = anchor_para if anchor_para is not None else start_para
        if ref is None or ref < 1 or ref > total_paras:
            return None, "invalid_range", False
        hi_1 = ref - 1
        if hi_1 < 1:
            return None, "empty_after_clip", True
        lo_1 = hi_1 - context_paras + 1
        if lo_1 < 1:
            lo_1 = 1
            clipped = True
        return (lo_1 - 1, hi_1 - 1), "ok", clipped

    if direction == "after":
        ref = anchor_para if anchor_para is not None else end_para
        if ref is None or ref < 1 or ref > total_paras:
            return None, "invalid_range", False
        lo_1 = ref + 1
        if lo_1 > total_paras:
            return None, "empty_after_clip", True
        hi_1 = lo_1 + context_paras - 1
        if hi_1 > total_paras:
            hi_1 = total_paras
            clipped = True
        return (lo_1 - 1, hi_1 - 1), "ok", clipped

    if direction == "around":
        if anchor_para is not None:
            if anchor_para < 1 or anchor_para > total_paras:
                return None, "invalid_range", False
            base_lo = base_hi = anchor_para
        elif start_para is not None and end_para is not None:
            if start_para < 1 or end_para < start_para or start_para > total_paras:
                return None, "invalid_range", False
            base_lo, base_hi = start_para, min(end_para, total_paras)
            if end_para > total_paras:
                clipped = True
        else:
            return None, "invalid_range", False
        lo_1 = base_lo - context_paras
        hi_1 = base_hi + context_paras
        if lo_1 < 1:
            lo_1 = 1
            clipped = True
        if hi_1 > total_paras:
            hi_1 = total_paras
            clipped = True
        return (lo_1 - 1, hi_1 - 1), "ok", clipped

    return None, "invalid_direction", False


def merge_intervals(intervals: Sequence[Tuple[int, int]]) -> List[Tuple[int, int]]:
    """Merge overlapping or adjacent inclusive 0-based paragraph intervals."""
    if not intervals:
        return []
    ordered = sorted(intervals)
    merged: List[Tuple[int, int]] = [ordered[0]]
    for lo, hi in ordered[1:]:
        prev_lo, prev_hi = merged[-1]
        if lo <= prev_hi + 1:
            merged[-1] = (prev_lo, max(prev_hi, hi))
        else:
            merged.append((lo, hi))
    return merged


def subtract_intervals(
    requested: Sequence[Tuple[int, int]],
    delivered: Sequence[Tuple[int, int]],
) -> Tuple[List[Tuple[int, int]], List[Tuple[int, int]]]:
    """Split ``requested`` intervals into ``(novel_intervals, repeated_intervals)``."""
    req_m = merge_intervals(requested)
    del_m = merge_intervals(delivered)
    if not req_m:
        return [], []
    if not del_m:
        return req_m, []

    novel: List[Tuple[int, int]] = []
    repeated: List[Tuple[int, int]] = []
    for r_lo, r_hi in req_m:
        cur = r_lo
        for d_lo, d_hi in del_m:
            if d_hi < cur:
                continue
            if d_lo > r_hi:
                break
            if d_lo > cur:
                novel.append((cur, d_lo - 1))
            ov_lo = max(cur, d_lo)
            ov_hi = min(r_hi, d_hi)
            if ov_lo <= ov_hi:
                repeated.append((ov_lo, ov_hi))
            cur = ov_hi + 1
            if cur > r_hi:
                break
        if cur <= r_hi:
            novel.append((cur, r_hi))
    return merge_intervals(novel), merge_intervals(repeated)


def render_intervals(
    paras: Sequence[str],
    merged: Sequence[Tuple[int, int]],
    omitted_before: str = "[...earlier paragraphs omitted...]",
    omitted_between: str = "[...intermediate paragraphs omitted...]",
    omitted_after: str = "[...following paragraphs omitted...]",
) -> Tuple[str, str, List[str]]:
    """Render merged intervals and return ``(markdown_text, scope_label, body_blocks)``.

    ``body_blocks`` contains each contiguous delivered paragraph block independently
    so FTS5 verification cannot falsely match ``NEAR(...)`` across omitted gaps.
    """
    n = len(paras)
    if n == 0 or not merged:
        return "", "[EMPTY]", []

    body_blocks = ["\n\n".join(paras[lo : hi + 1]) for lo, hi in merged]
    if len(merged) == 1 and merged[0] == (0, n - 1):
        return body_blocks[0], f"[FULL SCENE · {n} paragraphs]", body_blocks

    chunks: List[str] = []
    labels: List[str] = []
    for idx, ((lo, hi), blk) in enumerate(zip(merged, body_blocks)):
        if idx == 0 and lo > 0:
            chunks.append(omitted_before)
        elif idx > 0:
            chunks.append(omitted_between)
        chunks.append(blk)
        labels.append(f"{lo + 1}-{hi + 1}")
    if merged[-1][1] < n - 1:
        chunks.append(omitted_after)

    return "\n\n".join(chunks), f"[PARAGRAPHS {', '.join(labels)} of {n}]", body_blocks


def count_rendered_chars(
    paras: Sequence[str],
    merged: Sequence[Tuple[int, int]],
    rendered_text: str,
) -> Tuple[int, int]:
    """Return ``(narrative_chars, marker_and_separator_chars)`` for a rendered unit."""
    narrative = sum(
        len(paras[idx]) for lo, hi in merged for idx in range(lo, hi + 1)
    )
    marker = max(0, len(rendered_text) - narrative)
    return narrative, marker
