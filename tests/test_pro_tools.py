"""Tests for AnnotationEditorPro ported tools (pro_tools.py) and polygon vertex editing."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from annota.core.formats.labelme import read_labelme, write_labelme
from annota.core.index import DatasetIndex
from annota.core.models import AnnotationDoc, Shape
from annota.core.pro_tools import (
    apply_label_to_matching_entries,
    categorize_motion,
    check_continuity,
    copy_shapes_to_entries,
    count_object_level_differences,
    delete_matching_from_entries,
    merge_dataset_folders,
    run_motion_quality_report,
    segregate_dataset,
    shapes_match,
    validate_labels_allowlist,
)
from annota.core.safety import BackupStore


def _make_seq(root: Path, n: int = 4) -> list:
    for i in range(n):
        p = root / f"f_{i:02d}.png"
        Image.new("RGB", (200, 150), (20, 30, 40)).save(p)
        shapes = []
        # Static sign present in frame 0 and 2 (gap at frame 1, missing at frame 3)
        if i in (0, 2):
            shapes.append(Shape(label="sign", points=[[10, 10], [50, 50]], shape_type="rectangle"))
        shapes.append(Shape(label="car", points=[[60 + i * 10, 60], [120 + i * 10, 100]], shape_type="rectangle"))
        write_labelme(
            AnnotationDoc(image_path=p.name, image_width=200, image_height=150, shapes=shapes),
            p.with_suffix(".json"),
        )
    idx = DatasetIndex(root)
    return idx.scan()


def test_shapes_match_with_padding():
    a = Shape(label="sign", points=[[10, 10], [50, 50]], shape_type="rectangle")
    b = Shape(label="sign", points=[[12, 11], [52, 49]], shape_type="rectangle")
    c = Shape(label="sign", points=[[100, 100], [140, 140]], shape_type="rectangle")
    assert shapes_match(a, b, pad=5.0)
    assert not shapes_match(a, c, pad=5.0)


def test_continuity_copy_delete_and_apply_label(tmp_path: Path):
    entries = _make_seq(tmp_path, 4)
    store = BackupStore(tmp_path / ".annota")
    sign = Shape(label="sign", points=[[10, 10], [50, 50]], shape_type="rectangle")

    rep = check_continuity(entries, [sign], pad=10.0)
    assert rep.frames_checked == 4
    assert len(rep.missing_all) == 2
    assert len(rep.gaps) == 1  # frame f_01.png is between f_00 and f_02!

    cnt, affected = copy_shapes_to_entries(entries, [sign], pad=10.0, backup_store=store, base_dir=tmp_path)
    assert cnt == 2
    assert len(affected) == 2

    cnt_lbl, _ = apply_label_to_matching_entries(entries, sign, "sign", "stop_sign", pad=10.0, backup_store=store, base_dir=tmp_path)
    assert cnt_lbl == 4

    stop_sign = sign.clone()
    stop_sign.label = "stop_sign"
    cnt_del, deleted = delete_matching_from_entries(entries, [stop_sign], pad=10.0, backup_store=store, base_dir=tmp_path)
    assert cnt_del == 4
    assert len(deleted) == 4


def test_motion_quality_and_allowlist(tmp_path: Path):
    entries = _make_seq(tmp_path, 4)
    diffs = count_object_level_differences([{"a": 1}], [{"a": 2}])
    assert diffs == 1
    assert categorize_motion(diffs, 8, 25) == "Basic"

    rep = run_motion_quality_report(entries, t_basic=8, t_avg=25, t_comp_thresh=55.0)
    assert rep["total_transitions"] == 3
    assert rep["basic"] == 3

    findings = validate_labels_allowlist(entries, {"car"})
    assert len(findings) == 2  # the two 'sign' shapes


def test_segregate_and_merge_dataset(tmp_path: Path):
    _make_seq(tmp_path, 2)
    moved_sep = segregate_dataset(tmp_path)
    assert moved_sep == 4
    assert (tmp_path / "Images" / "f_00.png").exists()
    assert (tmp_path / "Jsons" / "f_00.json").exists()

    moved_mrg = merge_dataset_folders(tmp_path)
    assert moved_mrg == 4
    assert (tmp_path / "f_00.png").exists()
    assert (tmp_path / "f_00.json").exists()
