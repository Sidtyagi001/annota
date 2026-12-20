"""Example Plugin 2: Export a quick JSON class summary report."""

import json
from collections import Counter
from pathlib import Path


def export_summary(doc, out_path: Path):
    counts = Counter(s.label for s in doc.shapes)
    Path(out_path).write_text(json.dumps(dict(counts), indent=2), encoding="utf-8")


def register(registry):
    registry.register_exporter("Label Count Summary JSON", export_summary)
