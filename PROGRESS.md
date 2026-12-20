# ANNOTA — Progress Log

Use this file to resume work from any milestone.

## Status Summary
- **Current Milestone**: M3 (Starting)
- **Completed**: M1, M2
- **Workspace**: `c:\Users\Tyagi\Documents\annodata\annota`
- **Python**: CPython 3.11.16 (`.venv`)

## Checklist
- [x] M1: Scaffold, git, venv, PLAN/PROGRESS, theme system, canvas (zoom/pan), open folder, polygon + rect tools, labelme JSON round-trip, atomic saves + backups, trash, crash hook, sample dataset generator.
- [x] M2: Full shape tools, vertex editing, magnetic snapping, Shapely Boolean Toolkit (union, subtract, intersect, xor, split, grid slice, merge overlaps, fill gaps, expand/shrink, smooth, simplify, hull, bbox, rect→poly).
- [ ] M3: QC Engine + QC Mode + HTML report; Review Mode + Smart Filter + Diff + QC Sampling.
- [ ] M4: Data Explorer + Batch Mode + CLI.
- [ ] M5: YOLO/COCO/VOC/CSV formats + Video Mode (keyframes, interpolation, onion-skin).
- [ ] M6: Signature features (Time Machine, Ghost Layers, Flow Mode, Label Brain, Smart Cursor, Shape Library, Dataset Cinema, Scorecard, Project Packs, Plugin API + 3 plugins).
- [ ] M7: Command Palette, Shortcut Cheat-sheet, First-run Tour, Health Board Home, PyInstaller script, README + screenshots.

## Notes
- Single project folder strictly enforced at `c:\Users\Tyagi\Documents\annodata\annota`.
- All core logic lives under `src/annota/core/` (zero Qt imports).
