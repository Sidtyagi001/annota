"""Signature Features (Qt-free):
- LabelBrain: learns from past annotations and predicts likely next label by size/aspect/position
- ProjectPack: export/import portable .annota zip bundles
- Plugin API: drop a .py file into plugins/ to register custom QC checks or exporters
"""

from __future__ import annotations

import importlib.util
import math
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from annota.core.models import Shape


# ---------------------------------------------------------------------------
# Label Brain (nearest-centroid online predictor)
# ---------------------------------------------------------------------------

class LabelBrain:
    """Predicts the most likely label from a shape's normalized size, aspect & position."""

    def __init__(self) -> None:
        self._samples: dict[str, list[tuple[float, float, float, float]]] = {}

    def _feat(self, s: Shape, iw: float, ih: float) -> tuple[float, float, float, float]:
        iw = max(1.0, float(iw or 1))
        ih = max(1.0, float(ih or 1))
        xmin, ymin, xmax, ymax = s.bbox()
        bw, bh = max(1.0, xmax - xmin), max(1.0, ymax - ymin)
        area_n = (bw * bh) / (iw * ih)
        aspect = math.log(max(0.05, min(20.0, bw / bh)))
        cx_n = ((xmin + xmax) / 2.0) / iw
        cy_n = ((ymin + ymax) / 2.0) / ih
        return (area_n, aspect, cx_n, cy_n)

    def observe(self, s: Shape, iw: float, ih: float) -> None:
        if not s.label:
            return
        self._samples.setdefault(s.label, []).append(self._feat(s, iw, ih))

    def predict(self, s: Shape, iw: float, ih: float, top_k: int = 3) -> list[tuple[str, float]]:
        if not self._samples:
            return []
        f = self._feat(s, iw, ih)
        scores: list[tuple[str, float]] = []
        for lb, pts in self._samples.items():
            mean = [sum(p[i] for p in pts) / len(pts) for i in range(4)]
            dist = math.sqrt(sum((f[i] - mean[i]) ** 2 for i in range(4)))
            conf = 1.0 / (1.0 + dist)
            scores.append((lb, round(conf, 3)))
        scores.sort(key=lambda x: -x[1])
        return scores[:top_k]


# ---------------------------------------------------------------------------
# Project Packs (.annota portable zip archive)
# ---------------------------------------------------------------------------

def export_project_pack(folder: Path, out_file: Path) -> Path:
    """Package images + JSON + .annota config into one portable .annota zip file."""
    folder = Path(folder)
    out_file = Path(out_file)
    if out_file.suffix.lower() != ".annota":
        out_file = out_file.with_suffix(".annota")
    out_file.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_file, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in folder.rglob("*"):
            if not p.is_file():
                continue
            rel = p.relative_to(folder)
            if "trash" in rel.parts or rel.name.endswith(".tmp"):
                continue
            zf.write(p, arcname=str(rel).replace("\\", "/"))
    return out_file


def import_project_pack(pack_file: Path, dest_dir: Path) -> Path:
    pack_file = Path(pack_file)
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(pack_file, "r") as zf:
        zf.extractall(dest_dir)
    return dest_dir


# ---------------------------------------------------------------------------
# Plugin API
# ---------------------------------------------------------------------------

@dataclass
class PluginRegistry:
    qc_checks: list[tuple[str, Callable]] = field(default_factory=list)
    exporters: list[tuple[str, Callable]] = field(default_factory=list)
    actions: list[tuple[str, Callable]] = field(default_factory=list)

    def register_qc_check(self, name: str, fn: Callable) -> None:
        self.qc_checks.append((name, fn))

    def register_exporter(self, name: str, fn: Callable) -> None:
        self.exporters.append((name, fn))

    def register_action(self, name: str, fn: Callable) -> None:
        self.actions.append((name, fn))


def load_plugins(plugins_dir: Path) -> tuple[PluginRegistry, list[str]]:
    """Discover and load all *.py plugins in `plugins_dir`."""
    reg = PluginRegistry()
    loaded: list[str] = []
    plugins_dir = Path(plugins_dir)
    if not plugins_dir.exists():
        return reg, loaded
    for py_file in sorted(plugins_dir.glob("*.py")):
        if py_file.name.startswith("_"):
            continue
        try:
            spec = importlib.util.spec_from_file_location(f"annota_plugin_{py_file.stem}", py_file)
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                if hasattr(mod, "register"):
                    mod.register(reg)
                loaded.append(py_file.stem)
        except Exception:
            continue
    return reg, loaded
