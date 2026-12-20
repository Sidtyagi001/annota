"""Tests for QC engine, Smart Filter, Review diff/sampling, Explorer, Batch, Formats, LabelBrain, ProjectPack, and Plugins."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

from annota.core.batch import BatchStep, run_batch, save_recipe_yaml, load_recipe_yaml
from annota.core.explorer import compute_explorer_stats
from annota.core.extras import LabelBrain, export_project_pack, import_project_pack, load_plugins
from annota.core.filter_lang import filter_entries
from annota.core.formats.convert import export_coco, export_csv, export_voc, export_yolo
from annota.core.formats.labelme import write_labelme
from annota.core.index import DatasetIndex
from annota.core.models import AnnotationDoc, ImageStatus, Shape
from annota.core.qc import export_qc_html, run_qc
from annota.core.review import compare_docs, qc_sample_verdict
from annota.core.safety import BackupStore
from annota.core.video import interpolate_shape


def _make_mini_dataset(root: Path) -> DatasetIndex:
    for i in range(4):
        p = root / ("train" if i < 3 else "val") / f"img_{i}.png"
        p.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (200, 150), (30 + i * 25, 60, 120)).save(p)
        label = "carr" if i == 1 else "car"
        shapes = [
            Shape(label=label, points=[[20, 20], [100, 90]], shape_type="rectangle"),
        ]
        if i == 2:
            shapes.append(Shape(label="car", points=[[1, 1], [3, 3]], shape_type="rectangle"))
        doc = AnnotationDoc(image_path=p.name, image_width=200, image_height=150, shapes=shapes)
        write_labelme(doc, p.with_suffix(".json"))
    return DatasetIndex(root)


def test_qc_detects_typo_tiny_and_exports_html(tmp_path: Path):
    idx = _make_mini_dataset(tmp_path)
    entries = idx.scan()
    rep = run_qc(entries)
    codes = {it.code for it in rep.issues}
    assert "LABEL_TYPO" in codes
    assert "TINY_SHAPE" in codes
    assert 0 <= rep.health_score <= 100
    assert rep.typo_map.get("carr") == "car"

    out_html = export_qc_html(rep, tmp_path / "report.html", "mini")
    assert out_html.exists()
    assert "ANNOTA QC Health Report" in out_html.read_text(encoding="utf-8")


def test_smart_filter_query_language(tmp_path: Path):
    idx = _make_mini_dataset(tmp_path)
    entries = idx.scan()
    assert len(filter_entries(entries, "split:val")) == 1
    assert len(filter_entries(entries, "shapes>1")) == 1
    assert len(filter_entries(entries, "label:carr AND split:train")) == 1
    assert len(filter_entries(entries, "NOT split:val")) == 3


def test_review_diff_and_wilson_ci():
    a = AnnotationDoc(shapes=[Shape(label="car", points=[[0, 0], [50, 50]], shape_type="rectangle")])
    b = AnnotationDoc(shapes=[Shape(label="car", points=[[2, 2], [50, 50]], shape_type="rectangle")])
    diff = compare_docs(a, b)
    assert len(diff.matched) == 1
    assert diff.mean_iou > 0.85
    assert diff.agreement_score == 1.0

    verdict = qc_sample_verdict(errors=0, sample_size=100, max_error_rate=0.05)
    assert verdict["verdict"] == "PASS"


def test_explorer_stats(tmp_path: Path):
    idx = _make_mini_dataset(tmp_path)
    entries = idx.scan()
    st = compute_explorer_stats(entries)
    assert st.total_images == 4
    assert st.total_shapes == 5
    assert len(st.points_2d) == 4
    assert len(st.coverage_grid) == 8


def test_batch_recipe_dry_run_and_apply(tmp_path: Path):
    _make_mini_dataset(tmp_path)
    recipe_path = tmp_path / "recipe.yaml"
    steps = [
        BatchStep("rename_label", {"from": "carr", "to": "car"}),
        BatchStep("filter_min_area", {"min_area": 50}),
    ]
    save_recipe_yaml(steps, recipe_path)
    loaded = load_recipe_yaml(recipe_path)
    assert len(loaded) == 2

    dry = run_batch(tmp_path, loaded, dry_run=True)
    assert dry.files_changed == 2
    assert dry.shapes_removed == 1

    store = BackupStore(tmp_path / ".annota")
    applied = run_batch(tmp_path, loaded, dry_run=False, backup_store=store)
    assert applied.files_changed == 2
    assert store.stats()["snapshots"] == 2


def test_format_exports(tmp_path: Path):
    ds = tmp_path / "ds"
    _make_mini_dataset(ds)

    yolo = export_yolo(ds, tmp_path / "yolo")
    assert yolo["files"] == 4
    assert (tmp_path / "yolo" / "data.yaml").exists()

    coco = export_coco(ds, tmp_path / "coco.json")
    assert coco["images"] == 4
    data = json.loads((tmp_path / "coco.json").read_text(encoding="utf-8"))
    assert len(data["annotations"]) == 5

    voc = export_voc(ds, tmp_path / "voc")
    assert voc["files"] == 4

    csv_res = export_csv(ds, tmp_path / "out.csv")
    assert csv_res["rows"] == 5


def test_video_interpolate_label_brain_pack_and_plugins(tmp_path: Path):
    s1 = Shape(label="car", points=[[0, 0], [100, 100]], shape_type="rectangle")
    s2 = Shape(label="car", points=[[20, 40], [120, 140]], shape_type="rectangle")
    mid = interpolate_shape(s1, s2, 0.5)
    assert mid is not None
    assert mid.points == [[10.0, 20.0], [110.0, 120.0]]

    brain = LabelBrain()
    brain.observe(s1, 640, 480)
    preds = brain.predict(s1, 640, 480)
    assert preds[0][0] == "car"

    ds = tmp_path / "ds"
    _make_mini_dataset(ds)
    pack = export_project_pack(ds, tmp_path / "bundle.annota")
    assert pack.exists()
    unpacked = import_project_pack(pack, tmp_path / "restored")
    assert (unpacked / "train" / "img_0.png").exists()

    plugins_dir = Path(__file__).resolve().parents[1] / "plugins"
    reg, loaded = load_plugins(plugins_dir)
    assert len(loaded) >= 3
    assert len(reg.qc_checks) >= 1
    assert len(reg.exporters) >= 1
    assert len(reg.actions) >= 1
