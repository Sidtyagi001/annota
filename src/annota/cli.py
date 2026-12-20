"""Command-line interface for ANNOTA:
  annota                — launch desktop studio
  annota qc <folder>    — run QC and print health score (+ optional --html out.html)
  annota batch <recipe> <folder> [--apply] — dry-run or execute a batch YAML recipe
  annota demo [folder]  — generate a sample dataset
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from annota.core.batch import load_recipe_yaml, run_batch
from annota.core.index import DatasetIndex
from annota.core.qc import export_qc_html, run_qc
from annota.core.safety import BackupStore


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="annota", description="ANNOTA CV annotation & QC studio")
    sub = parser.add_subparsers(dest="cmd")

    p_qc = sub.add_parser("qc", help="Run automated dataset QC")
    p_qc.add_argument("folder", type=Path)
    p_qc.add_argument("--html", type=Path, default=None, help="Export HTML report path")

    p_batch = sub.add_parser("batch", help="Run a batch YAML recipe")
    p_batch.add_argument("recipe", type=Path)
    p_batch.add_argument("folder", type=Path)
    p_batch.add_argument("--apply", action="store_true", help="Apply changes (default is dry-run)")

    p_demo = sub.add_parser("demo", help="Generate sample dataset")
    p_demo.add_argument("folder", type=Path, nargs="?", default=Path("sample_dataset"))
    p_demo.add_argument("--count", type=int, default=12)

    args = parser.parse_args(argv)

    if args.cmd == "qc":
        idx = DatasetIndex(args.folder)
        entries = idx.scan()
        cfg = idx.load_project_config()
        rep = run_qc(entries, cfg)
        sev = rep.counts_by_severity()
        print(f"Health Score: {rep.health_score}/100")
        print(f"Images: {rep.total_images} (labeled: {rep.labeled_images}) | Shapes: {rep.total_shapes}")
        print(f"Issues: {len(rep.issues)} (critical={sev['critical']}, high={sev['high']}, medium={sev['medium']}, low={sev['low']})")
        for it in rep.issues[:25]:
            print(f"  [{it.severity.upper():8s}] {it.code:20s} {it.rel_path} — {it.message}")
        if args.html:
            out = export_qc_html(rep, args.html, dataset_name=args.folder.name)
            print(f"Exported HTML report: {out}")
        return 0

    if args.cmd == "batch":
        steps = load_recipe_yaml(args.recipe)
        store = BackupStore(args.folder / ".annota") if args.apply else None
        res = run_batch(args.folder, steps, dry_run=not args.apply, backup_store=store)
        mode = "APPLIED" if args.apply else "DRY-RUN"
        print(f"[{mode}] Scanned {res.files_scanned} files, {res.files_changed} changed, {res.shapes_modified} modified, {res.shapes_removed} removed")
        for line in res.changes_preview[:50]:
            print(f"  {line}")
        return 0

    if args.cmd == "demo":
        scripts_dir = str(Path(__file__).resolve().parents[2] / "scripts")
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        from generate_sample import generate_sample_dataset
        out = generate_sample_dataset(args.folder, count=args.count)
        print(f"Generated sample dataset at: {out.resolve()}")
        return 0

    # Default: launch GUI
    from annota.app import launch_app
    return launch_app()


if __name__ == "__main__":
    raise SystemExit(main())
