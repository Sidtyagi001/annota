<div align="center">
  <img src="src/annota/ui/assets/annota.png" alt="ANNOTA Logo" width="84" height="84" />
  <h1>ANNOTA</h1>
  <p><strong>Modern, Offline-First Computer Vision Annotation &amp; Dataset QC Studio</strong></p>
  <p>
    A fast, crash-safe Python desktop image labeling tool built with PySide6 (Qt6), Shapely, and SQLite.
    <br />
    100% Labelme-compatible JSON &bull; Shapely Boolean Polygon Toolkit &bull; Automated QC Engine &bull; YOLO / COCO / VOC / CSV Export
  </p>
  <p>
    <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python 3.11+" />
    <img src="https://img.shields.io/badge/GUI-PySide6%20(Qt6)-41CD52?logo=qt&logoColor=white" alt="PySide6 Qt6" />
    <img src="https://img.shields.io/badge/Geometry-Shapely%202.x-3B82F6" alt="Shapely 2.x" />
    <img src="https://img.shields.io/badge/Tests-23%20passed-10B981" alt="Tests Passing" />
    <img src="https://img.shields.io/badge/License-MIT-F59E0B" alt="MIT License" />
    <img src="https://img.shields.io/badge/Mode-100%25%20Offline--First-6366F1" alt="Offline First" />
  </p>
</div>

---

![ANNOTA Annotate Studio](screenshots/annotate.png)

**ANNOTA** is an open-source, offline-first **image annotation software**, **polygon editor**, and **computer-vision dataset quality control (QC) studio** for Windows, macOS, and Linux. Designed as a modern alternative to **Labelme**, **CVAT**, and **Label Studio** for local workflows, it combines Figma-style vector editing, Linear-fast triage, and VS Code-style command navigation—with **zero data loss by design**.

---

## Table of Contents

- [Key Features](#key-features)
- [Screenshots](#screenshots)
- [Installation Guide (Windows, macOS, Linux)](#installation-guide)
- [How to Open & Quick Start (5-Minute Guide)](#how-to-open--quick-start)
- [User Guide: Tools & Studio Modes](#user-guide-tools--studio-modes)
- [Polygon Editing & Boolean Toolkit](#polygon-editing--boolean-toolkit)
- [Frame Batch Operations & Continuity Check](#frame-batch-operations--continuity-check)
- [Keyboard Shortcuts](#keyboard-shortcuts)
- [CLI Usage](#cli-usage)
- [Supported Formats & Export](#supported-formats--export)
- [Safety & Data Integrity Guarantees](#safety--data-integrity-guarantees)
- [Plugin API](#plugin-api)
- [Project Architecture & Development](#project-architecture--development)
- [FAQ](#faq)
- [License](#license)

---

## Key Features

- **100% Labelme JSON Round-Trip** — Reads and writes native Labelme-compatible `.json` files while preserving unknown keys, `flags`, `group_id`, `description`, `mask`, and `imageData`.
- **Interactive Polygon & Vector Editing** — Click any edge on a selected polygon to **add a vertex**; Shift+Click or Right-Click any vertex to **remove it**; drag vertices, draw holes, use freehand lasso (Douglas-Peucker simplification), magnetic edge snapping, and infinite crosshairs in rectangle mode.
- **Shapely Boolean Geometry Toolkit** — Union, Subtract (with cut-out holes), Intersect, XOR, Split with a cutting line, Grid Slice, Merge Same-Label Overlaps, Fill Gaps, Expand/Shrink, Chaikin Smooth, Simplify, Convex Hull, To BBox, and Rect → Polygon.
- **Never Lose a Single Annotation** — Atomic writes (`temp file + fsync + os.replace`), compressed content-addressed SQLite backup DB (**Time Machine** restore), Trash folder instead of hard deletes, external-edit detection, autosave, and global crash recovery dialog with crash logs.
- **Automated Dataset QC Engine** — Detects broken JSON, missing/corrupt images, self-intersecting polygons, out-of-bounds coords, tiny/zero-area shapes, duplicate shapes (IoU), fuzzy label typos (`carr` → `car` with one-click rename), split leakage across `train`/`val`/`test` (SHA-256 + perceptual dHash), blurry/dark/overexposed images, and area z-score outliers. Outputs a **0–100 Health Score** and exportable **HTML QC Report**.
- **Review Grid & Smart Filter** — Burned-in thumbnail review grid with query language (`label:car AND status:done AND split:train`), Accept/Flag/Reject verdicts, side-by-side IoU diff helper, and QC sampling with **95% Wilson confidence intervals**.
- **Data Explorer** — Zero-dependency 2D PCA embeddings scatter map (click any dot to open), 8×8 spatial object coverage heatmap, and class distribution bar chart.
- **Frame Batch & Motion QC** — Copy/delete matching annotations across frames or upcoming frames (configurable Match Padding px & IoU), Static Annotation Continuity Check (gaps & misses), Merge/Segregate `Images`/`Jsons` folders, `.txt` label allowlist validation, and frame-to-frame Motion Complexity Assessment.
- **No-Code Batch Builder & CLI** — Save/load reusable YAML batch recipes with mandatory dry-run diff preview.
- **Video & Dataset Cinema** — Timeline scrubber, auto-play slideshow QC, and linear keyframe interpolation.
- **Dark & Light Themes** — Custom QSS design system, procedural SVG icons, multi-resolution taskbar icon, `Ctrl+K` Command Palette, `?` Shortcut Cheat-Sheet, and `F1` Quick Tour.
- **Runs Completely Offline (No GPU Required)** — Lightweight pure Python/Qt/NumPy stack; optional extras for video (`opencv-python-headless`), data (`pandas`, `scikit-learn`), and AI (`onnxruntime`).

---

## Screenshots

| Home Health Board | Annotate Studio (Light Theme) |
| :---: | :---: |
| ![ANNOTA Home Health Board](screenshots/home.png) | ![ANNOTA Annotate Studio](screenshots/annotate.png) |

| Review Grid & Smart Filter | Data Explorer (PCA & Coverage Map) |
| :---: | :---: |
| ![ANNOTA Review Grid](screenshots/review.png) | ![ANNOTA Data Explorer](screenshots/explorer.png) |

| Dataset QC Engine | Video & Dataset Cinema |
| :---: | :---: |
| ![ANNOTA QC Engine](screenshots/qc.png) | ![ANNOTA Video Cinema](screenshots/video.png) |

---

## Installation Guide

### Prerequisites

- **Python 3.11 or newer** (recommended: 3.11 or 3.12)
- **Git** (optional, to clone the repository)
- **OS**: Windows 10/11, macOS 12+, or Linux (Ubuntu 22.04+ / Debian / Fedora)

### 1. Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/annota.git
cd annota
```

### 2. Create a Virtual Environment & Install

#### Windows (PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e .
```

#### macOS / Linux (Bash / Zsh)
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e .
```

### 3. Optional Extras

Install only what you need:

```bash
# Development & testing (pytest, PyInstaller)
pip install -e ".[dev]"

# Video frame extraction (OpenCV)
pip install -e ".[video]"

# Data / ML utilities (pandas, scikit-learn)
pip install -e ".[data]"

# ONNX runtime for local AI models
pip install -e ".[ai]"

# Everything
pip install -e ".[all]"
```

### Troubleshooting Installation

- **PowerShell execution policy error**: Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` or invoke `.\.venv\Scripts\python.exe` directly without activating.
- **Linux Qt platform plugin missing**: Install `sudo apt install libxcb-cursor0 libegl1 libxkbcommon-x11-0`.

---

## How to Open & Quick Start

### Launch the Desktop App

```bash
# From inside the annota folder (with venv active)
python -m annota
```

Or open a specific dataset folder immediately:

```bash
python -m annota path/to/your/dataset
```

Or use the installed console entry point:

```bash
annota
```

### Try the Built-In Demo Dataset in 10 Seconds

```bash
# Generates 12 synthetic street scenes with train/val splits and intentional QC issues
python scripts/generate_sample.py

# Launch ANNOTA directly on the demo dataset
python -m annota sample_dataset
```

You can also click **Open Demo Dataset** right on the **Home Health Board** screen when ANNOTA opens.

### Opening Your Own Dataset

1. Click **Open** (or press `Ctrl+O`) and select your dataset folder.
2. **Or simply drag & drop** a folder onto the ANNOTA window.
3. ANNOTA automatically detects the layout:
   - **Labelme JSON** beside images (`.jpg`, `.jpeg`, `.png`, `.bmp`, `.webp`, `.tif`, `.tiff`)
   - **YOLO** (`data.yaml` or `.txt` beside images)
   - **COCO** (`instances.json` / `annotations.json`)
   - **Pascal VOC** (`.xml`)
   - **Raw image folder** (ready to annotate from scratch)

---

## User Guide: Tools & Studio Modes

Switch modes anytime from the **top tab bar** or press `Ctrl+Alt+M`. Press **`Ctrl+K`** to open the searchable **Command Palette**.

| Mode | Purpose |
| :--- | :--- |
| **HOME** | Health Board showing recent projects, image counts (Total / Done / Flagged / Todo), QC Health Score, and quick actions. |
| **ANNOTATE** | Full vector annotation studio with left tool rail, zoom/pan canvas, right inspector (labels, layers, polygon point controls, boolean toolkit, frame batch tools), and bottom lazy thumbnail filmstrip. |
| **REVIEW** | Virtualized grid of thumbnails with burned-in annotations, **Smart Filter** bar, Accept/Flag/Reject buttons, and **QC Sample** with 95% Wilson CI. |
| **QC** | Automated dataset health scanner ranked worst-first. Double-click any issue to jump straight to the image/shape. One-click typo fix & standalone **Export HTML Report**. |
| **EXPLORER** | Interactive 2D PCA embeddings scatter map (click dots to jump), 8×8 spatial object coverage heatmap, and class distribution chart. |
| **BATCH** | No-code recipe builder (`rename_label`, `delete_label`, `filter_min_area`, `strip_image_data`, `flatten_groups`, `fix_image_paths`, `scale_shapes`). Supports YAML save, mandatory dry-run diff preview, and backed-up apply. |
| **VIDEO** | Timeline scrubber & **Dataset Cinema** auto-play slideshow for ultra-fast eyeball QC (`Flag Frame` without stopping). |

---

## Polygon Editing & Boolean Toolkit

### Add or Remove Polygon Points

1. Switch to **Select** (`V`) and click a polygon to select it.
2. **Add a vertex**: Hover over any edge—a green **`+`** indicator appears. **Click** directly on the edge to insert a new vertex (and drag immediately if desired), or **Right-Click → Add Vertex Here**, or click **`+ Add Point`** in the right inspector.
3. **Remove a vertex**: **Shift+Click** any vertex handle, or **Right-Click → Remove Vertex #N**, or click **`− Remove Point`** in the right inspector (keeps a minimum of 3 points for polygons).

### Drawing Tools

- **Polygon (`P`)**: Click to place vertices, click the first point (or press `Enter` / double-click / right-click) to close, `Backspace` to undo the last point.
- **Rectangle (`R`)**: Drag or two-click mode, with **infinite 1px dashed crosshairs** and live pixel size readout (`W × H px`).
- **Circle (`C`)**, **Ellipse (`E`)**, **Line (`L`)**, **Polyline (`Shift+L`)**, **Point/Keypoint (`K`)**, **Freehand Lasso (`Q`, Douglas-Peucker auto-simplify)**, **Split Shape (`S`)**.
- **Magnetic Edge Snapping**: Snaps new vertices to existing neighboring vertices/edges so adjacent polygons share gap-free borders.
- **Smart Cursor Loupe (`Z`)**: Floating pixel magnifier with crosshair.
- **Ghost Layer (`G`)**: Faint overlay toggle for comparison.

### Shapely Boolean Toolkit (Right Inspector)

Select 1 or 2+ shapes and click:
- **Union** (merge shapes), **Subtract** (cut 2nd shape out of 1st—creates clean polygon holes!), **Intersect**, **XOR**
- **Smooth** (Chaikin corner cutting), **Simplify** (Douglas-Peucker), **Hull** (convex hull), **To BBox**, **Expand +6px**, **Shrink -6px**, **Merge Dup** (merge same-label overlaps), **Rect → Poly**

---

## Frame Batch Operations & Continuity Check

Available in the right inspector under **FRAME BATCH & TOOLS** (with configurable **Match Pad `px`** and IoU ≥ 0.40 matching; all edits are automatically backed up):

- **Copy (`Ctrl+C`) / Paste (`Ctrl+V`)** selected shapes across frames.
- **Copy → All / Copy → Next**: Propagate selected static annotations to all or upcoming frames without creating duplicates.
- **Del → All / Del → Next**: Remove matching annotations across all or upcoming frames, with **Restore Del** recovery.
- **Label → All**: Relabel every matching shape across the dataset.
- **Continuity**: Checks same-folder frames for missing static annotations and classifies them as `MISSING`, internal `GAPS` (between first & last occurrence), or `REVIEW` (overlap mismatch). Choose to paste into gaps only or all missing.
- **Organize**: `MERGE` (`Images/` & `Jsons/` subfolders up to parent) or `SEGREGATE` (split images and JSONs into separate subfolders).
- **TXT Check**: Validate all dataset labels against a `.txt` allowlist file.
- **Motion QC**: Frame-to-frame object-level complexity assessment with Basic / Average / Complex thresholds and final verdict.

---

## Keyboard Shortcuts

Press **`?`** inside ANNOTA anytime to view the interactive shortcut cheat-sheet.

| Shortcut | Action |
| :--- | :--- |
| `Ctrl+O` | Open dataset folder |
| `Ctrl+S` | Save current annotations (atomic + backup) |
| `Ctrl+K` | Open searchable Command Palette |
| `Ctrl+Z` / `Ctrl+Shift+Z` | Undo / Redo |
| `Ctrl+C` / `Ctrl+V` | Copy / Paste selected shapes |
| `Ctrl+E` | Quick Edit Label dialog (searchable) |
| `V` | Select / Move / Edit vertices |
| `P` | Polygon tool |
| `R` | Rectangle tool (with infinite crosshairs) |
| `C` / `E` | Circle / Ellipse tool |
| `L` / `Shift+L` | Line / Polyline tool |
| `K` | Point / Keypoint tool |
| `Q` | Freehand Lasso (auto-simplify) |
| `S` | Split polygon cutting line |
| `A` / `D` | Previous / Next image |
| `Ctrl+Enter` | Mark Done & advance |
| `F` | Flag image for review |
| `Z` | Toggle magnifier loupe |
| `G` | Toggle ghost layer |
| `0` | Fit image to view |
| `Arrow` / `Shift+Arrow` | Nudge selected shape 1px / 10px |
| `Alt+Drag` / `Middle-Drag` | Pan canvas |
| `Shift+Click` vertex | Remove polygon vertex |
| `Delete` | Delete selected shape(s) |
| `Ctrl+Shift+T` | Toggle Dark / Light theme |
| `Ctrl+Alt+M` | Cycle studio mode |
| `?` | Shortcut cheat-sheet |
| `F1` | Help & quick tour |

---

## CLI Usage

ANNOTA includes a headless CLI for CI/CD pipelines and automated dataset auditing:

```bash
# Run automated QC and print Health Score + ranked issues
annota qc path/to/dataset

# Export a standalone HTML QC report
annota qc path/to/dataset --html qc_report.html

# Dry-run a batch YAML recipe (safe preview, no files modified)
annota batch recipe.yaml path/to/dataset

# Apply a batch YAML recipe (with automatic compressed backups)
annota batch recipe.yaml path/to/dataset --apply

# Generate a synthetic demo dataset
annota demo my_demo --count 20
```

Example `recipe.yaml`:

```yaml
steps:
  - op: rename_label
    from: carr
    to: car
  - op: filter_min_area
    min_area: 100
  - op: fix_image_paths
  - op: strip_image_data
```

---

## Supported Formats & Export

Open the exporter anytime via **Command Palette (`Ctrl+K`) → Export Dataset**:

- **Labelme JSON** (native read/write, 100% round-trip)
- **YOLO Detection** (normalized `.txt` + `data.yaml`)
- **YOLO Segmentation** (polygon `.txt` + `data.yaml`)
- **COCO JSON** (single `annotations_coco.json`)
- **Pascal VOC XML** (per-image `.xml`)
- **CSV** (flat table with `image, label, shape_type, xmin, ymin, xmax, ymax, area, width, height`)

---

## Safety & Data Integrity Guarantees

1. **Atomic Writes**: Every save writes to a temporary file in the same directory, calls `flush()` + `os.fsync()`, and atomically replaces the target via `os.replace()`.
2. **Compressed Deduplicated Backups (Time Machine)**: Before overwriting any JSON, the original bytes are stored zlib-compressed and SHA-256 deduplicated in `<dataset>/.annota/backups.sqlite`. Restore any snapshot via `Ctrl+K → Time Machine`.
3. **Safe Trash**: Deletes move files to `<dataset>/.annota/trash/` instead of permanently deleting them.
4. **Never Modifies Images**: Original image files are strictly read-only.
5. **External-Edit Detection**: Detects if another program modified the JSON on disk before overwriting and prompts to reload.
6. **Global Crash Hook**: Catches unexpected exceptions, attempts emergency autosave, writes a timestamped crash log, and shows a friendly recovery dialog instead of hard-crashing.

---

## Plugin API

Drop any `.py` file with a `register(registry)` function into `plugins/` to extend ANNOTA with custom QC checks, exporters, or actions. Three example plugins are included:

- [`plugins/aspect_ratio_qc.py`](plugins/aspect_ratio_qc.py) — flags extreme aspect-ratio bounding boxes.
- [`plugins/summary_exporter.py`](plugins/summary_exporter.py) — exports a JSON count summary per label.
- [`plugins/vertex_counter.py`](plugins/vertex_counter.py) — counts total vertices in the current document.

---

## Project Architecture & Development

```text
annota/
├── pyproject.toml
├── requirements.txt
├── plugins/                     # Drop-in Python plugins
├── scripts/
│   ├── generate_sample.py       # Synthetic demo dataset generator
│   ├── capture_screenshots.py   # Offscreen UI screenshot generator
│   └── build_exe.py             # PyInstaller executable builder
├── src/annota/
│   ├── app.py                   # Qt entry point, taskbar icon, crash hook
│   ├── cli.py                   # Headless CLI (qc, batch, demo)
│   ├── core/                    # 100% Qt-free logic (fully unit-tested)
│   │   ├── formats/             # Labelme round-trip, layout detect, YOLO/COCO/VOC/CSV export
│   │   ├── geometry.py          # Shapely boolean toolkit & snapping
│   │   ├── safety.py            # Atomic writes, SQLite backup DB, trash, crash logs
│   │   ├── index.py             # SQLite dataset index (<dataset>/.annota/)
│   │   ├── qc.py                # Automated QC engine & HTML report generator
│   │   ├── review.py            # IoU diff, agreement score, Wilson CI sampling
│   │   ├── filter_lang.py       # Smart Filter query parser
│   │   ├── explorer.py          # PCA embeddings, coverage map, class stats
│   │   ├── batch.py             # YAML batch recipe engine
│   │   ├── pro_tools.py         # Frame batch ops, continuity check, motion QC, organize
│   │   ├── video.py             # Keyframe interpolation & optional cv2 frame extractor
│   │   └── extras.py            # Label Brain, .annota Project Packs, Plugin loader
│   └── ui/                      # PySide6 widgets, theme tokens, SVG icons & studio modes
└── tests/                       # 23 pytest unit tests
```

### Run Tests

```bash
pytest -v
```

### Build Standalone Executable (PyInstaller)

```bash
python scripts/build_exe.py
```

---

## FAQ

**Does ANNOTA require internet access or an API key?**
No. ANNOTA is 100% offline-first. All annotations, indexes, and backups stay on your local machine.

**Does ANNOTA modify my original Labelme JSON structure?**
No. Unknown top-level and per-shape keys, `flags`, `group_id`, `description`, `mask`, and `imageData` are preserved verbatim.

**Can I run ANNOTA without a GPU or PyTorch?**
Yes. Core annotation, boolean geometry, QC, review, explorer, batch, and format conversion run smoothly on CPU with zero PyTorch dependency.

---

## License

Released under the **MIT License**. Ideas inspired by Labelme, CVAT, Label Studio, and FiftyOne — implemented cleanly from scratch.
