"""Smart Filter query language parser for Review & Explorer modes (Qt-free).

Supports queries like:
  label:car AND status:done
  shapes>2 AND split:train
  name:scene_001
  NOT status:todo
"""

from __future__ import annotations

import re

from annota.core.models import ImageEntry

_TOKEN_RE = re.compile(r'([a-zA-Z_]+)(:|>=|<=|>|<|=)([^\s]+)|(\S+)')


def _match_clause(entry: ImageEntry, field: str, op: str, val: str) -> bool:
    f = field.lower()
    v = val.strip().strip('"').strip("'")
    vl = v.lower()

    if f == "label":
        return any(vl in lb.lower() for lb in entry.labels)
    if f == "status":
        return entry.status.value.lower() == vl
    if f == "split":
        return entry.split.lower() == vl
    if f in ("name", "path", "file"):
        return vl in entry.rel_path.lower()
    if f in ("shapes", "count", "shape_count"):
        try:
            num = float(v)
        except ValueError:
            return False
        sc = float(entry.shape_count)
        if op in (":", "="):
            return sc == num
        if op == ">":
            return sc > num
        if op == ">=":
            return sc >= num
        if op == "<":
            return sc < num
        if op == "<=":
            return sc <= num
    if f in ("width", "w"):
        try:
            num = float(v)
            return entry.width > num if op == ">" else (entry.width < num if op == "<" else entry.width == num)
        except ValueError:
            return False
    return vl in entry.rel_path.lower()


def filter_entries(entries: list[ImageEntry], query: str) -> list[ImageEntry]:
    """Filter ImageEntry list using a human-friendly Smart Filter query."""
    q = query.strip()
    if not q:
        return list(entries)

    parts = [p.strip() for p in re.split(r'\s+AND\s+', q, flags=re.IGNORECASE) if p.strip()]
    out: list[ImageEntry] = []
    for entry in entries:
        ok = True
        for part in parts:
            negate = False
            if part.upper().startswith("NOT "):
                negate = True
                part = part[4:].strip()
            m = _TOKEN_RE.fullmatch(part)
            if m and m.group(1):
                matched = _match_clause(entry, m.group(1), m.group(2), m.group(3))
            else:
                ql = part.lower()
                matched = ql in entry.rel_path.lower() or any(ql in lb.lower() for lb in entry.labels)
            if negate:
                matched = not matched
            if not matched:
                ok = False
                break
        if ok:
            out.append(entry)
    return out
