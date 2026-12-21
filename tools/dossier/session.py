"""Session-level ledger tracking delivered paragraph intervals and cumulative metrics."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .intervals import merge_intervals, subtract_intervals


def _ledger_key(project_id: str, source_version_id: str, coverage_id: str) -> str:
    return f"{project_id}|{source_version_id}|{coverage_id}"


@dataclass
class SessionSpanLedger:
    """Tracks already-delivered 0-based paragraph intervals within an investigation session."""

    delivered_by_key: Dict[str, List[Tuple[int, int]]] = field(default_factory=dict)
    delivered_entries_by_key: Dict[str, List[Tuple[int, int, int]]] = field(
        default_factory=dict
    )
    rounds: int = 0
    cumulative_markdown_chars: int = 0
    cumulative_narrative_chars: int = 0
    cumulative_novel_chars: int = 0
    cumulative_repeated_chars: int = 0
    cumulative_marker_chars: int = 0
    cumulative_metadata_chars: int = 0

    def clone(self) -> "SessionSpanLedger":
        """Return an independent deep copy of this ledger."""
        return SessionSpanLedger(
            delivered_by_key={k: list(v) for k, v in self.delivered_by_key.items()},
            delivered_entries_by_key={
                k: list(v) for k, v in self.delivered_entries_by_key.items()
            },
            rounds=self.rounds,
            cumulative_markdown_chars=self.cumulative_markdown_chars,
            cumulative_narrative_chars=self.cumulative_narrative_chars,
            cumulative_novel_chars=self.cumulative_novel_chars,
            cumulative_repeated_chars=self.cumulative_repeated_chars,
            cumulative_marker_chars=self.cumulative_marker_chars,
            cumulative_metadata_chars=self.cumulative_metadata_chars,
        )

    def get_delivered(
        self,
        project_id: str,
        source_version_id: str,
        coverage_id: str,
    ) -> List[Tuple[int, int]]:
        key = _ledger_key(project_id, source_version_id, coverage_id)
        return list(self.delivered_by_key.get(key, ()))

    def get_delivered_by_round(
        self,
        project_id: str,
        source_version_id: str,
        coverage_id: str,
    ) -> Dict[int, List[Tuple[int, int]]]:
        """Return merged 0-based paragraph intervals grouped by ascending round number."""
        key = _ledger_key(project_id, source_version_id, coverage_id)
        grouped: Dict[int, List[Tuple[int, int]]] = {}
        for rnum, lo, hi in self.delivered_entries_by_key.get(key, ()):
            grouped.setdefault(int(rnum), []).append((int(lo), int(hi)))
        return {r: merge_intervals(ivs) for r, ivs in sorted(grouped.items())}

    def get_prior_rounds(
        self,
        project_id: str,
        source_version_id: str,
        coverage_id: str,
    ) -> List[int]:
        """Return sorted unique round numbers recorded for this source unit."""
        key = _ledger_key(project_id, source_version_id, coverage_id)
        return sorted({int(rnum) for rnum, _, _ in self.delivered_entries_by_key.get(key, ())})

    def subtract(
        self,
        project_id: str,
        source_version_id: str,
        coverage_id: str,
        requested: Sequence[Tuple[int, int]],
    ) -> Tuple[List[Tuple[int, int]], List[Tuple[int, int]]]:
        """Return ``(novel_intervals, repeated_intervals)`` relative to session history."""
        prior = self.get_delivered(project_id, source_version_id, coverage_id)
        return subtract_intervals(requested, prior)

    def record_delivery(
        self,
        project_id: str,
        source_version_id: str,
        coverage_id: str,
        intervals: Sequence[Tuple[int, int]],
        *,
        round_num: Optional[int] = None,
    ) -> None:
        if not intervals:
            return
        merged = merge_intervals(list(intervals))
        key = _ledger_key(project_id, source_version_id, coverage_id)
        combined = list(self.delivered_by_key.get(key, ())) + merged
        self.delivered_by_key[key] = merge_intervals(combined)
        rnum = int(round_num) if round_num is not None else (self.rounds + 1)
        entries = list(self.delivered_entries_by_key.get(key, ()))
        for lo, hi in merged:
            entries.append((rnum, int(lo), int(hi)))
        self.delivered_entries_by_key[key] = entries

    def record_round_metrics(
        self,
        *,
        markdown_chars: int,
        narrative_chars: int,
        novel_chars: int,
        repeated_chars: int,
        marker_chars: int,
        metadata_chars: int,
    ) -> None:
        self.rounds += 1
        self.cumulative_markdown_chars += markdown_chars
        self.cumulative_narrative_chars += narrative_chars
        self.cumulative_novel_chars += novel_chars
        self.cumulative_repeated_chars += repeated_chars
        self.cumulative_marker_chars += marker_chars
        self.cumulative_metadata_chars += metadata_chars

    @property
    def cumulative_repetition_pct(self) -> float:
        if self.cumulative_narrative_chars <= 0:
            return 0.0
        return round(
            (self.cumulative_repeated_chars / self.cumulative_narrative_chars) * 100.0,
            2,
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "delivered_by_key": {
                k: [[lo, hi] for lo, hi in v]
                for k, v in sorted(self.delivered_by_key.items())
            },
            "delivered_entries_by_key": {
                k: [[rnum, lo, hi] for rnum, lo, hi in v]
                for k, v in sorted(self.delivered_entries_by_key.items())
            },
            "rounds": self.rounds,
            "cumulative_markdown_chars": self.cumulative_markdown_chars,
            "cumulative_narrative_chars": self.cumulative_narrative_chars,
            "cumulative_novel_chars": self.cumulative_novel_chars,
            "cumulative_repeated_chars": self.cumulative_repeated_chars,
            "cumulative_marker_chars": self.cumulative_marker_chars,
            "cumulative_metadata_chars": self.cumulative_metadata_chars,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SessionSpanLedger":
        delivered = {
            str(k): [(int(pair[0]), int(pair[1])) for pair in pairs]
            for k, pairs in (data.get("delivered_by_key") or {}).items()
        }
        raw_entries = data.get("delivered_entries_by_key") or {}
        entries = {
            str(k): [(int(t[0]), int(t[1]), int(t[2])) for t in triples]
            for k, triples in raw_entries.items()
        }
        return cls(
            delivered_by_key=delivered,
            delivered_entries_by_key=entries,
            rounds=int(data.get("rounds", 0)),
            cumulative_markdown_chars=int(data.get("cumulative_markdown_chars", 0)),
            cumulative_narrative_chars=int(data.get("cumulative_narrative_chars", 0)),
            cumulative_novel_chars=int(data.get("cumulative_novel_chars", 0)),
            cumulative_repeated_chars=int(data.get("cumulative_repeated_chars", 0)),
            cumulative_marker_chars=int(data.get("cumulative_marker_chars", 0)),
            cumulative_metadata_chars=int(data.get("cumulative_metadata_chars", 0)),
        )
