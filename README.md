# ANNOTA

> Offline-first desktop annotation, boolean geometry, and dataset-review studio for computer-vision data.
> Built with Python 3.11+, PySide6 (Qt6), Shapely, and SQLite.

![ANNOTA Annotate Studio](screenshots/annotate.png)

## Why ANNOTA?

- **Zero data loss by design**: Atomic writes (`temp + fsync + os.replace`), compressed content-addressed SQLite backup store (Time Machine), trash folder instead of hard deletes, external-edit detection, autosave, and a global crash-recovery hook.
- **100% Labelme JSON round-trip**: Preserves unknown top-level & per-shape keys, `flags`, `group_id`, `description`, `mask`, and `imageData`.
- **Signature Shapely Boolean Toolkit**: Union, Subtract (with holes!), Intersect, XOR, Split cutting-line, Grid Slice, Merge Same-Label Overlaps, Fill Gaps, Expand/Shrink, Chaikin Smooth, Douglas-Peucker Simplify, Convex Hull, Bounding-Box-from-Polygon, and Rect→Polygon.
- **Complete Studio Modes**: Home Health Board, Annotate, Review Grid, QC Engine, Data Explorer, Batch Builder, and Video / Dataset Cinema.
- **Offline-first & lightweight**: Runs cleanly without GPU or PyTorch.

## Quick Start

```bash
cd annota
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"

# Generate a demo dataset and launch ANNOTA
python scripts/generate_sample.py
python -m annota sample_dataset
```

## CLI Usage

```bash
# Run automated dataset QC and export an HTML report
annota qc sample_dataset --html qc_report.html

# Dry-run or apply a YAML batch recipe
annota batch recipe.yaml sample_dataset
annota batch recipe.yaml sample_dataset --apply

# Generate a fresh demo dataset
annota demo my_demo --count 20
```

## Screenshots

| Home Health Board | Annotate Studio |
|---|---|
| ![Home](screenshots/home.png) | ![Annotate](screenshots/annotate.png) |

| QC Engine | Review Grid |
|---|---|
| ![QC](screenshots/qc.png) | ![Review](screenshots/review.png) |

| Data Explorer | Batch Builder |
|---|---|
| ![Explorer](screenshots/explorer.png) | ![Batch](screenshots/batch.png) |

## Feature Matrix

| Category | Features |
|---|---|
| **Annotate Tools** | Select/Vertex edit, Polygon (auto-close, holes), Rectangle (live W×H readout), Circle, Ellipse, Line, Polyline, Point/Keypoints, Freehand Lasso (Douglas-Peucker simplify), Split line, Magnetic Edge Snapping, Smart Cursor Loupe (`Z`), Ghost Layer (`G`), Arrow-key nudge |
| **Boolean Toolkit** | Union, Subtract, Intersect, XOR, Split, Grid Slice, Merge Same-Label Overlaps, Fill Gaps, Expand/Shrink, Smooth, Simplify, Convex Hull, To BBox, Rect→Poly |
| **Safety** | Atomic writes, deduplicated zlib SQLite backups, Time Machine restore, Trash folder, external-edit guard, autosave, global exception hook + crash logs |
| **Review Mode** | Annotated thumbnail grid, Smart Filter query language (`label:car AND shapes>2 AND split:train`), Accept/Flag/Reject, QC Sampling with 95% Wilson CI |
| **QC Engine** | Broken JSON, missing/corrupt image, self-intersecting polygons, out-of-bounds, tiny/zero-area shapes, duplicate shapes (IoU), fuzzy label typos, split leakage (SHA-256 + dHash), blur/exposure checks, Health Score (0–100), HTML report, one-click typo fix |
| **Data Explorer** | 2D PCA embeddings scatter map (click to jump), 8×8 spatial coverage heatmap, class distribution chart |
| **Batch & CLI** | Visual recipe builder, dry-run diff preview, YAML export/import, `annota qc` & `annota batch` CLI |
| **Formats** | Labelme JSON (native), YOLO det/seg + `data.yaml`, COCO JSON, Pascal VOC XML, CSV |
| **Video & Extras** | Timeline scrubber, Dataset Cinema auto-play QC, keyframe interpolation, Label Brain, `.annota` Project Packs, Plugin API with 3 example plugins (`plugins/`) |

## Tests

```bash
pytest -v
```

## License

MIT
