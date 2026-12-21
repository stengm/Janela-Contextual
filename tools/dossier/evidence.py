"""Formal evidence-state classification and two-level coverage auditing via FTS5."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from .intervals import fts5_matches_text, merge_intervals


class EvidenceState:
    """Evidence-state taxonomy separating round, prior-round, and reconstructed visibility."""

    ABSENT_IN_SOURCE = "ausente_na_fonte"
    OMITTED_IN_EXCERPT = "omitida_no_recorte"
    VISIBLE = "visivel"
    VISIBLE_IN_PRIOR_ROUND = "visivel_em_rodada_anterior"
    VISIBLE_RECONSTRUCTED_IN_SESSION = "visivel_na_sessao_reconstruida"
    SEMANTICALLY_SUFFICIENT = "semanticamente_suficiente"
    NOT_APPLICABLE = "nao_aplicavel"


@dataclass
class QueryCoverage:
    """Two-level coverage separating current-round vs. cumulative session lexical visibility."""

    label: str
    query: str
    total_hits: int
    selected_ids: List[str]
    evidence_states: Dict[str, str] = field(default_factory=dict)
    verified_visible_count: int = 0
    session_verified_visible_count: int = 0
    satisfied_by_prior_round_ids: Dict[str, List[int]] = field(default_factory=dict)
    reconstructed_in_session_rounds: Dict[str, List[int]] = field(default_factory=dict)
    absent_in_source_ids: List[str] = field(default_factory=list)
    omitted_in_excerpt_ids: List[str] = field(default_factory=list)
    verified_in_other_block: List[str] = field(default_factory=list)
    scene_present_without_evidence: List[str] = field(default_factory=list)
    already_delivered_in_session_ids: List[str] = field(default_factory=list)
    already_delivered_in_session_rounds: Dict[str, List[int]] = field(default_factory=dict)
    omitted_ids: List[str] = field(default_factory=list)
    budget_truncated_ids: List[str] = field(default_factory=list)
    nonmatching_pins: List[str] = field(default_factory=list)

    @property
    def document_coverage_ratio(self) -> str:
        if not self.total_hits:
            return "N/A"
        covered = (
            self.total_hits
            - len(self.omitted_ids)
            - len(self.already_delivered_in_session_ids)
        )
        return f"{covered}/{self.total_hits}"

    @property
    def document_coverage_applicable(self) -> bool:
        return self.total_hits > 0

    @property
    def lexical_coverage_ratio(self) -> str:
        if not self.selected_ids or not self.total_hits:
            return "N/A"
        return f"{self.verified_visible_count}/{len(self.selected_ids)}"

    @property
    def session_lexical_coverage_ratio(self) -> str:
        if not self.selected_ids or not self.total_hits:
            return "N/A"
        return f"{self.session_verified_visible_count}/{len(self.selected_ids)}"


def verify_evidence_fts5(
    full_source_text: str,
    delivered_blocks: Sequence[str],
    query: str,
) -> str:
    """Classify a single scene's evidence state strictly using FTS5 on body text only.

    Each discontinuous block is tested independently so ``NEAR(...)`` cannot match
    across omitted gaps, and headers/metadata are never passed into FTS5.
    """
    if not fts5_matches_text(full_source_text, query):
        return EvidenceState.ABSENT_IN_SOURCE
    if any(fts5_matches_text(blk, query) for blk in delivered_blocks):
        return EvidenceState.VISIBLE
    return EvidenceState.OMITTED_IN_EXCERPT


def _find_reconstructed_contributing_rounds(
    paras: Sequence[str],
    intervals_by_round: Dict[int, Sequence[Tuple[int, int]]],
    query: str,
) -> List[int]:
    """Identify minimal contributing rounds whose merged contiguous block matches ``query``.

    Real gaps between non-adjacent intervals are always preserved via ``merge_intervals``,
    so ``NEAR(...)`` cannot match across omitted paragraphs and irrelevant rounds are excluded.
    """
    all_ivs = [iv for ivs in intervals_by_round.values() for iv in ivs]
    if not all_ivs or not paras:
        return []
    merged_all = merge_intervals(all_ivs)
    contributing: set[int] = set()

    for m_lo, m_hi in merged_all:
        block_text = "\n\n".join(paras[m_lo : m_hi + 1])
        if not fts5_matches_text(block_text, query):
            continue
        # Rounds whose intervals overlap this matching contiguous block
        overlapping: List[int] = []
        clipped_by_round: Dict[int, List[Tuple[int, int]]] = {}
        for rnum, ivs in sorted(intervals_by_round.items()):
            ov = []
            for lo, hi in ivs:
                c_lo = max(lo, m_lo)
                c_hi = min(hi, m_hi)
                if c_lo <= c_hi:
                    ov.append((c_lo, c_hi))
            if ov:
                overlapping.append(rnum)
                clipped_by_round[rnum] = merge_intervals(ov)

        # Prune any round that is not necessary to preserve the match in this block
        essential = list(overlapping)
        for cand in list(essential):
            if len(essential) <= 1:
                break
            remaining = [r for r in essential if r != cand]
            rem_ivs = merge_intervals(
                [iv for r in remaining for iv in clipped_by_round[r]]
            )
            if any(
                fts5_matches_text("\n\n".join(paras[lo : hi + 1]), query)
                for lo, hi in rem_ivs
            ):
                essential = remaining
        contributing.update(essential)

    return sorted(contributing)


def audit_query_coverage(
    label: str,
    query: str,
    all_hit_ids: Sequence[str],
    selected_ids: Sequence[str],
    full_texts_by_unit: Dict[str, str],
    delivered_blocks_by_unit: Dict[str, Sequence[str]],
    budget_truncated_ids: Sequence[str] = (),
    already_delivered_in_session_ids: Sequence[str] = (),
    *,
    session_blocks_by_unit: Optional[Dict[str, Sequence[str]]] = None,
    prior_round_blocks_by_unit: Optional[Dict[str, Dict[int, Sequence[str]]]] = None,
    session_intervals_by_round_by_unit: Optional[
        Dict[str, Dict[int, Sequence[Tuple[int, int]]]]
    ] = None,
    paragraphs_by_unit: Optional[Dict[str, Sequence[str]]] = None,
    already_delivered_in_session_rounds: Optional[Dict[str, Sequence[int]]] = None,
) -> QueryCoverage:
    """Compute round lexical coverage and (separately) cumulative session coverage."""
    sel_list = list(dict.fromkeys(map(str, selected_ids)))
    sel_set = set(sel_list)
    all_list = list(dict.fromkeys(map(str, all_hit_ids)))
    hit_set = set(all_list)
    session_skip_set = set(map(str, already_delivered_in_session_ids))

    states: Dict[str, str] = {}
    visible_count = 0
    session_visible_count = 0
    satisfied_by_prior: Dict[str, List[int]] = {}
    reconstructed_in_session: Dict[str, List[int]] = {}
    absent_ids: List[str] = []
    omitted_excerpt_ids: List[str] = []

    for uid in sel_list:
        full_txt = full_texts_by_unit.get(uid, "")
        blocks = delivered_blocks_by_unit.get(uid, ())
        st_round = verify_evidence_fts5(full_txt, blocks, query)
        if st_round == EvidenceState.VISIBLE:
            states[uid] = EvidenceState.VISIBLE
            visible_count += 1
            session_visible_count += 1
        elif st_round == EvidenceState.ABSENT_IN_SOURCE:
            states[uid] = EvidenceState.ABSENT_IN_SOURCE
            absent_ids.append(uid)
        else:
            # Check separately whether a single prior round OR multi-round reconstruction satisfies query.
            sess_blocks = (
                session_blocks_by_unit.get(uid)
                if session_blocks_by_unit is not None
                else None
            )
            if (
                sess_blocks is not None
                and verify_evidence_fts5(full_txt, sess_blocks, query)
                == EvidenceState.VISIBLE
            ):
                session_visible_count += 1
                per_round = (
                    prior_round_blocks_by_unit.get(uid, {})
                    if prior_round_blocks_by_unit is not None
                    else {}
                )
                matched_rounds = sorted(
                    rnum
                    for rnum, rblocks in per_round.items()
                    if any(fts5_matches_text(rb, query) for rb in rblocks)
                )
                if matched_rounds:
                    states[uid] = EvidenceState.VISIBLE_IN_PRIOR_ROUND
                    satisfied_by_prior[uid] = matched_rounds
                else:
                    states[uid] = EvidenceState.VISIBLE_RECONSTRUCTED_IN_SESSION
                    if (
                        session_intervals_by_round_by_unit is not None
                        and paragraphs_by_unit is not None
                        and uid in session_intervals_by_round_by_unit
                        and uid in paragraphs_by_unit
                    ):
                        contrib = _find_reconstructed_contributing_rounds(
                            paragraphs_by_unit[uid],
                            session_intervals_by_round_by_unit[uid],
                            query,
                        )
                    else:
                        contrib = []
                    reconstructed_in_session[uid] = contrib
            else:
                states[uid] = EvidenceState.OMITTED_IN_EXCERPT
                omitted_excerpt_ids.append(uid)

    verified_other: List[str] = []
    present_without_ev: List[str] = []
    already_session: List[str] = []
    already_session_rounds: Dict[str, List[int]] = {}
    omitted_ids: List[str] = []
    truncated_here = list(dict.fromkeys(map(str, budget_truncated_ids)))

    for uid in all_list:
        if uid in sel_set:
            continue
        if uid in delivered_blocks_by_unit:
            # Cross-reference checks strictly inspect current-round blocks ONLY.
            st_other = verify_evidence_fts5(
                full_texts_by_unit.get(uid, ""),
                delivered_blocks_by_unit[uid],
                query,
            )
            if st_other == EvidenceState.VISIBLE:
                verified_other.append(uid)
            else:
                present_without_ev.append(uid)
        elif uid in session_skip_set:
            already_session.append(uid)
            if already_delivered_in_session_rounds and uid in already_delivered_in_session_rounds:
                already_session_rounds[uid] = sorted(
                    int(r) for r in already_delivered_in_session_rounds[uid]
                )
        else:
            omitted_ids.append(uid)

    return QueryCoverage(
        label=label,
        query=query,
        total_hits=len(all_list),
        nonmatching_pins=[u for u in sel_list if u not in hit_set],
        selected_ids=sel_list,
        evidence_states=states,
        verified_visible_count=visible_count,
        session_verified_visible_count=session_visible_count,
        satisfied_by_prior_round_ids=satisfied_by_prior,
        reconstructed_in_session_rounds=reconstructed_in_session,
        absent_in_source_ids=absent_ids,
        omitted_in_excerpt_ids=omitted_excerpt_ids,
        verified_in_other_block=verified_other,
        scene_present_without_evidence=present_without_ev,
        already_delivered_in_session_ids=already_session,
        already_delivered_in_session_rounds=already_session_rounds,
        omitted_ids=omitted_ids,
        budget_truncated_ids=truncated_here,
    )
