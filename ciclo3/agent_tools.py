"""Ferramentas delimitadas e controle de orçamento comuns a C2B, C3 e C4A."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence


class BudgetExceededError(Exception):
    """Levantada quando uma configuração ultrapassa o teto de orçamento autorizado."""


@dataclass(frozen=True)
class BudgetLimits:
    max_scene_reads: int = 40
    max_search_calls: int = 30
    max_chars_read: int = 120_000


@dataclass
class BudgetTracker:
    limits: BudgetLimits = field(default_factory=BudgetLimits)
    scene_reads: int = 0
    search_calls: int = 0
    chars_read: int = 0
    canon_reads: int = 0
    units_read_by_rev: Dict[int, List[str]] = field(default_factory=dict)
    variant_reads_by_name: Dict[str, List[str]] = field(default_factory=dict)
    prep_time_ms: float = 0.0
    _start_time: float = field(default_factory=time.perf_counter, repr=False)
    wall_time_ms: float = 0.0

    def record_search(self) -> None:
        if self.search_calls + 1 > self.limits.max_search_calls:
            raise BudgetExceededError(
                f"Limite de buscas excedido ({self.limits.max_search_calls})."
            )
        self.search_calls += 1

    def record_read(
        self,
        project_rev: int,
        unit_id: str,
        text: str,
        variant_name: Optional[str] = None,
    ) -> None:
        next_reads = self.scene_reads + 1
        next_chars = self.chars_read + len(text)
        if next_reads > self.limits.max_scene_reads:
            raise BudgetExceededError(
                f"Limite de leituras de cenas excedido ({self.limits.max_scene_reads})."
            )
        if next_chars > self.limits.max_chars_read:
            raise BudgetExceededError(
                f"Limite de caracteres lidos excedido ({self.limits.max_chars_read})."
            )
        self.scene_reads = next_reads
        self.chars_read = next_chars
        if variant_name:
            vlist = self.variant_reads_by_name.setdefault(variant_name, [])
            if unit_id not in vlist:
                vlist.append(unit_id)
        else:
            rev_list = self.units_read_by_rev.setdefault(int(project_rev), [])
            if unit_id not in rev_list:
                rev_list.append(unit_id)

    def record_canon_read(self, text: str) -> None:
        next_chars = self.chars_read + len(text)
        if next_chars > self.limits.max_chars_read:
            raise BudgetExceededError(
                f"Limite de caracteres lidos excedido ({self.limits.max_chars_read})."
            )
        self.canon_reads += 1
        self.chars_read = next_chars

    def add_prep_time(self, elapsed_ms: float) -> None:
        self.prep_time_ms = round(self.prep_time_ms + elapsed_ms, 2)

    def finish(self) -> None:
        self.wall_time_ms = round((time.perf_counter() - self._start_time) * 1000.0, 2)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scene_reads": self.scene_reads,
            "search_calls": self.search_calls,
            "canon_reads": self.canon_reads,
            "chars_read": self.chars_read,
            "estimated_tokens_read": self.chars_read // 4,
            "prep_time_ms": self.prep_time_ms,
            "decision_time_ms": round(max(0.0, self.wall_time_ms - self.prep_time_ms), 2),
            "wall_time_ms": self.wall_time_ms,
            "variant_reads_by_name": {
                k: list(v) for k, v in sorted(self.variant_reads_by_name.items())
            },
        }


class AgentFileTools:
    """Interface somente-leitura confinada à raiz materializada da revisão atual."""

    def __init__(
        self,
        agent_root: Path,
        tracker: BudgetTracker,
        variant_name: Optional[str] = None,
    ) -> None:
        self.root = agent_root.resolve()
        self.tracker = tracker
        self.variant_name = variant_name
        manifest_path = self.root / "manifest.json"
        if not manifest_path.is_file():
            raise ValueError(f"Raiz do agente sem manifest.json: {agent_root}")
        self._manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.manifest_rev = int(self._manifest["project_rev"])
        self._unit_index = {
            (u["source_role"], u["unit_id"]): u for u in self._manifest.get("units", [])
        }
        self._by_unit_id: Dict[str, Dict[str, Any]] = {}
        for u in self._manifest.get("units", []):
            if u["unit_id"] not in self._by_unit_id or u["source_role"] == "canonico":
                self._by_unit_id[u["unit_id"]] = u

    def _safe_resolve(self, rel_path: str) -> Path:
        target = (self.root / rel_path).resolve()
        if not target.is_relative_to(self.root):
            raise ValueError(f"Acesso negado fora da raiz do agente: {rel_path}")
        return target

    def read_canon(self) -> str:
        canon_path = self._safe_resolve("canone_c2b.md")
        text = canon_path.read_text(encoding="utf-8")
        self.tracker.record_canon_read(text)
        return text

    def read_manifest(self) -> Dict[str, Any]:
        return json.loads(json.dumps(self._manifest))

    def list_units(self, source_role: Optional[str] = None) -> List[Dict[str, Any]]:
        units = self._manifest.get("units", [])
        if source_role is None:
            return list(units)
        return [u for u in units if u["source_role"] == source_role]

    def grep_search(
        self, terms: Sequence[str], source_role: Optional[str] = "canonico"
    ) -> List[Dict[str, Any]]:
        self.tracker.record_search()
        normalized_terms = [t.strip().lower() for t in terms if t.strip()]
        if not normalized_terms:
            return []

        hits: List[Dict[str, Any]] = []
        for u in self.list_units(source_role=source_role):
            text = self._safe_resolve(u["path"]).read_text(encoding="utf-8")
            lowered = text.lower()
            matched = [
                t
                for t in normalized_terms
                if re.search(rf"\b{re.escape(t)}\b", lowered)
            ]
            if matched:
                hits.append(
                    {
                        "unit_id": u["unit_id"],
                        "source_role": u["source_role"],
                        "title": u["title"],
                        "matched_terms": matched,
                    }
                )
        return hits

    def read_unit(
        self,
        unit_id: str,
        project_rev: Optional[int] = None,
        source_role: Optional[str] = None,
    ) -> str:
        if project_rev is not None and int(project_rev) != self.manifest_rev:
            raise ValueError(
                f"Revisão informada ({project_rev}) diverge do manifesto aberto ({self.manifest_rev})."
            )
        if source_role is not None:
            meta = self._unit_index.get((source_role, unit_id))
        else:
            meta = self._by_unit_id.get(unit_id)
        if not meta:
            raise FileNotFoundError(f"Unidade não encontrada no manifesto: {unit_id}")
        text = self._safe_resolve(meta["path"]).read_text(encoding="utf-8")
        self.tracker.record_read(
            self.manifest_rev, unit_id, text, variant_name=self.variant_name
        )
        return text
