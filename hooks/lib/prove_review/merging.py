"""Turn several reports of one defect into one finding."""

from __future__ import annotations

from dataclasses import replace

from .models import Finding


def apply_groups(findings: list[Finding], groups: list[list[int]]) -> list[Finding]:
    """Merge by index groups. An index no group names keeps its own finding."""
    seen: set[int] = set()
    merged = []
    for group in groups + [[i] for i in range(len(findings))]:
        fresh = [i for i in dict.fromkeys(group) if 0 <= i < len(findings) and i not in seen]
        if fresh:
            seen.update(fresh)
            merged.append(_combine([findings[i] for i in fresh]))
    return merged


def _combine(same: list[Finding]) -> Finding:
    best = max(same, key=lambda f: (f.kind == "bug", f.confidence))
    finders = tuple(dict.fromkeys(name for f in same for name in f.found_by))
    return replace(best, found_by=finders)
