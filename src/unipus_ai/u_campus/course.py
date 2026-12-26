"""课程模型：leaf、manifest、进度记录。"""
from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Leaf:
    id: str
    unit: str
    name: str
    types: list[str] = field(default_factory=list)
    route: list[str] = field(default_factory=list)
    path: list[str] = field(default_factory=list)

    @property
    def primary_type(self) -> str:
        return self.types[0] if self.types else "unknown"

    def to_row(self) -> list[str]:
        return [self.unit, self.id, ",".join(self.types), self.name, ""]


def _split_types(value: str) -> list[str]:
    return [x.strip() for x in (value or "").split(",") if x.strip()]


def load_manifest(path: str | Path) -> list[Leaf]:
    """读取 TSV：unit / id / types / name / [size]。"""
    p = Path(path)
    leaves: list[Leaf] = []
    with p.open(encoding="utf-8") as f:
        for row in csv.reader(f, delimiter="\t"):
            if not row or len(row) < 4:
                continue
            unit, leaf_id, types, name = row[0].strip(), row[1].strip(), row[2], row[3].strip()
            if not leaf_id or unit.lower() == "unit":
                continue
            leaves.append(Leaf(id=leaf_id, unit=unit, name=name, types=_split_types(types)))
    return leaves


def save_manifest(leaves: list[Leaf], path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter="\t")
        for leaf in leaves:
            writer.writerow(leaf.to_row())
    return p


def load_leafmeta(path: str | Path) -> list[Leaf]:
    """读取 Ucontent 的 leafmeta.json（含 route 与 base 题型）。"""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    leaves: list[Leaf] = []
    for item in data:
        leaves.append(
            Leaf(
                id=str(item.get("id", "")),
                unit=str(item.get("unit", "")),
                name=str(item.get("name", "")),
                types=_split_types(str(item.get("base", ""))),
                route=[str(x) for x in item.get("route", [])],
                path=[str(x) for x in item.get("path", [])],
            )
        )
    return leaves


def merge_leafmeta(leaves: list[Leaf], meta_leaves: list[Leaf]) -> list[Leaf]:
    """用 leafmeta 补齐 manifest 中缺失的 route/path/题型。"""
    by_id = {m.id: m for m in meta_leaves}
    for leaf in leaves:
        meta = by_id.get(leaf.id)
        if not meta:
            continue
        if not leaf.route:
            leaf.route = list(meta.route)
        if not leaf.path:
            leaf.path = list(meta.path)
        if not leaf.types:
            leaf.types = list(meta.types)
    return leaves


class Progress:
    """进度 JSON：{unit: {leaf_id: {state, name, base, path}}}。"""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.data: dict[str, dict[str, Any]] = {}
        if self.path.exists():
            self.data = json.loads(self.path.read_text(encoding="utf-8"))

    def get(self, leaf: Leaf) -> dict[str, Any]:
        return self.data.get(leaf.unit, {}).get(leaf.id, {})

    def is_done(self, leaf: Leaf) -> bool:
        state = self.get(leaf).get("state", {})
        if not isinstance(state, dict):
            return False
        return bool(state.get("pass") == 1 or state.get("pass2") == 1 or state.get("perm") == 1)

    def mark(self, leaf: Leaf, status: str, detail: str = "") -> None:
        unit = self.data.setdefault(leaf.unit, {})
        entry = unit.setdefault(leaf.id, {})
        entry.update(
            {
                "name": leaf.name,
                "base": ",".join(leaf.types),
                "path": leaf.path,
                "last_status": status,
                "last_detail": detail,
            }
        )
        if status == "done":
            entry.setdefault("state", {})
            entry["state"]["pass"] = 1
        self.save()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8"
        )

    def summary(self) -> list[dict[str, Any]]:
        rows = []
        for unit, items in self.data.items():
            total = len(items)
            done = sum(
                1
                for item in items.values()
                if isinstance(item.get("state"), dict) and item["state"].get("pass") == 1
            )
            rows.append({"unit": unit, "done": done, "total": total})
        return rows
