# ANNOTA — Architecture & Milestone Plan

> Offline-first desktop annotation & dataset-review studio for computer-vision data.
> Design north star: **Figma + Linear + VS Code** for CV data — fast, safe, never crashes, never loses an annotation, usable in 5 minutes.

## 1. Architecture

Strict separation between Qt-free core logic and PySide6 UI widgets:

```
annota/
├── pyproject.toml
├── requirements.txt
├── requirements-dev.txt
├── PLAN.md
├── PROGRESS.md
├── README.md
├── plugins/                    # Drop-in user/example plugins (.py)
├── scripts/
│   ├── generate_sample.py      # Rich demo dataset generator
│   └── build_exe.py            # PyInstaller build helper
├── src/annota/
│   ├── __main__.py
│   ├── app.py                  # Qt app entry, global crash hook, exception dialog
│   ├── cli.py                  # CLI: `annota qc <folder>`, `annota batch <recipe.yaml>`, `annota convert`, `annota demo`
│   ├── core/                   # 100% Qt-free, fully unit-tested
│   │   ├── models.py           # Shape, AnnotationDoc, ImageEntry, LabelConfig, ReviewItem, ProjectConfig
│   │   ├── safety.py           # Atomic writes (temp+fsync+rename), compressed deduplicated SQLite backup DB, trash folder, external-edit detection
│   │   ├── undo.py             # Command-pattern UndoStack with batch/macro grouping
│   │   ├── formats/
│   │   │   ├── labelme.py      # 100% round-trip labelme JSON (preserves unknown keys, flags, group_id, description, imageData)
│   │   │   ├── yolo.py         # YOLO det + seg + data.yaml
│   │   │   ├── coco.py         # COCO JSON import/export
│   │   │   ├── voc.py          # Pascal VOC XML import/export
│   │   │   ├── csv_fmt.py      # CSV import/export
│   │   │   └── detect.py       # Auto-detect dataset layout on folder open/drop
│   │   ├── geometry.py         # Shapely boolean toolkit (union, subtract, intersect, xor, split, slice grid, merge overlaps, fill gaps, expand/shrink, smooth, simplify, hull, bbox, mirror/rotate/scale, convert rect<->poly<->mask)
│   │   ├── index.py            # <dataset>/.annota/index.sqlite (metadata, status, stats, embeddings, issues, reviews, time-machine history, saved views, label brain)
│   │   ├── qc.py               # Auto QC engine (validation, label hygiene, fuzzy match, overlaps, outliers, split leakage with perceptual hash, image quality, health score 0-100, HTML/Markdown report)
│   │   ├── review.py           # Review state, threaded comments, diff & IoU agreement (Cohen-like), QC sampling with Wilson CI & PASS/FAIL verdict
│   │   ├── filter_lang.py      # Smart Filter query parser ("label:car AND area<500 AND status:flagged")
│   │   ├── explorer.py         # Feature embeddings (PCA/projection), similarity search, near-duplicates, coverage map, co-occurrence matrix, per-class histograms
│   │   ├── batch.py            # Visual batch recipes (YAML/JSON), dry-run diff preview, undoable execution
│   │   ├── video.py            # Frame extractor (optional cv2), timeline interpolation, keyframe tracking
│   │   ├── label_brain.py      # Online classifier predicting likely next label from shape size/aspect/position
│   │   ├── project_pack.py     # Portable .annota zip pack export/import
│   │   ├── plugins.py          # Plugin API loader (tools, QC checks, exporters)
│   │   └── settings.py         # Theme, keybindings, recent projects, preferences
│   └── ui/                     # PySide6 widgets
│       ├── theme.py            # Design tokens, dark/light QSS, accent color, color-blind safe palettes
│       ├── icons.py            # Crisp procedural SVG icon generator
│       ├── main_window.py      # Shell: top breadcrumb + mode switch, left tool rail, center stack, right inspector, bottom filmstrip, status bar
│       ├── canvas.py           # QGraphicsView (optional OpenGL viewport), zoom/pan 60fps, polygon/rect/circle/ellipse/line/polyline/point/brush, magnetic edge snap, loupe cursor, ghost layer, live boolean preview
│       ├── inspector.py        # Labels, attributes, layers, smart inspector hover stats, label brain suggestions
│       ├── filmstrip.py        # Lazy virtualized thumbnail bar with status dots
│       ├── command_palette.py  # Ctrl+K searchable command palette
│       ├── overlays.py         # Shortcut cheat-sheet (?), first-run tour, crash recovery dialog, diff preview dialog
│       ├── modes/
│       │   ├── home.py         # Health Board home screen (recent projects, health score, next actions)
│       │   ├── review_mode.py  # Virtualized Review Grid, accept/reject/comment, side-by-side diff, QC sampling
│       │   ├── qc_mode.py      # Ranked issues list, jump-to-shape, one-click fix preview, HTML report export
│       │   ├── explorer_mode.py# Embeddings scatter map, similarity search, histograms, coverage & co-occurrence heatmaps
│       │   ├── batch_mode.py   # No-code batch recipe builder with live dry-run diff
│       │   └── video_mode.py   # Timeline scrubber, keyframes, onion-skin, interpolation, frame extraction
│       └── dialogs.py          # Label config editor, format converter, time machine scrubber, shape library, dataset cinema, annotator scorecard
└── tests/                      # Comprehensive pytest suite for core/ + smoke UI tests
```

## 2. Milestones & Acceptance Tests

| Milestone | Scope | Acceptance Tests |
|---|---|---|
| **M1** | Project scaffold, git, venv, theme system (dark/light), main window shell, canvas with zoom/pan, open folder (drag-drop), polygon + rectangle tools, labelme JSON read/write with atomic saves, compressed deduplicated backups, trash, external-edit detection, global crash hook, sample dataset generator. | `pytest` passes for labelme round-trip (unknown keys preserved), atomic write + backup dedupe, trash delete, external-edit mtime check, undo/redo. App launches cleanly, opens sample dataset, draws/saves shapes, screenshot inspected. |
| **M2** | Full Annotate toolkit: vertex drag/insert/delete, holes, freehand lasso + Douglas-Peucker simplify, rotated rectangle, circle/ellipse/line/polyline/point/keypoints, brush mask, **Shapely Boolean Toolkit** (union, subtract, intersect, xor, split, grid slice, merge overlaps, fill gaps, expand/shrink, smooth, simplify, hull, bbox, mirror/rotate/scale, convert) with ghost preview, magnetic edge snap. | Unit tests for every boolean op, degenerate polygon handling, hole preservation, undo/redo of compound ops. Screenshot of Annotate mode with inspector & filmstrip. |
| **M3** | **QC Mode** (validation, fuzzy label hygiene, overlaps, duplicates, aspect/z-score outliers, split leakage via perceptual hash, image quality, health score 0-100, one-click fixes, HTML report) & **Review Mode** (virtualized grid, smart filter parser, accept/reject/comments, side-by-side diff + IoU + agreement score, QC sampling with Wilson CI). | Unit tests for every QC rule, auto-fix preview, smart filter AST, Cohen-like agreement, Wilson CI. Screenshots of QC Mode & Review Mode. |
| **M4** | **Data Explorer** (PCA embeddings map, similarity search, near-duplicates, coverage map, co-occurrence matrix, size/aspect histograms), **Batch Mode** (visual recipe builder, dry-run diff, undoable apply), **CLI** (`annota qc`, `annota batch`, `annota convert`, `annota demo`). | Unit tests for explorer math, batch dry-run & execution, CLI invocation. Screenshots of Data Explorer & Batch Mode. |
| **M5** | **Formats & Convert** (YOLO det/seg + data.yaml, COCO, VOC XML, CSV, auto-detect layout, round-trip report) & **Video Mode** (frame extractor, timeline scrubber, keyframes, linear interpolation, onion-skin). | Round-trip tests for YOLO, COCO, VOC, CSV. Layout auto-detection tests. Keyframe interpolation tests. |
| **M6** | **Signature Features**: Time Machine (history scrubber + shape restore + replay), Ghost Layers (G/Space), Flow Mode (speed meter + auto-advance), Label Brain, Smart Cursor (magnifier loupe + edge hint), Shape Library (stamp templates), Dataset Cinema (slideshow QC), Annotator Scorecard, Confidence Paint overlay, Project Packs (`.annota`), Plugin API + 3 example plugins. | Unit tests for Time Machine snapshot/restore, Label Brain prediction, Project Pack round-trip, Plugin loader with 3 plugins. |
| **M7** | **Polish**: Command palette (`Ctrl+K`), shortcut cheat-sheet (`?`), interactive first-run tour, Health Board home screen, PyInstaller build script, `README.md` with screenshots & feature matrix. | Offscreen/desktop screenshots of all modes reviewed; all unit & UI smoke tests green; clean git history. |

## 3. Non-Negotiable Safety Rules
1. Native format = labelme-compatible JSON with 100% round-trip fidelity.
2. Atomic write: temp file in same dir → `flush()` + `os.fsync()` → `os.replace()`.
3. Backup before every overwrite in compressed (zlib) content-addressed SQLite store.
4. Deletes go to `.annota/trash/`, never hard-deleted.
5. Never modify image files.
6. External edits detected by mtime/hash before saving; reload prompted rather than silent overwrite.
7. Global `sys.excepthook` captures crash log, attempts emergency autosave, shows friendly dialog.
