"""Tests for Labelme round-trip fidelity, atomic writes, backups, trash, undo, and index."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from annota.core.formats.labelme import (
    is_externally_modified,
    read_labelme,
    write_labelme,
)
from annota.core.index import DatasetIndex
from annota.core.models import AnnotationDoc, ImageStatus, Shape
from annota.core.safety import (
    BackupStore,
    ExternalModificationError,
    atomic_write_text,
    move_to_trash,
)
from annota.core.undo import UndoCommand, UndoStack


def test_labelme_roundtrip_preserves_unknown_keys(tmp_path: Path):
    payload = {
        "version": "5.4.1",
        "flags": {"night": True},
        "custom_top_key": {"nested": [1, 2, 3]},
        "shapes": [
            {
                "label": "car",
                "points": [[10.0, 20.0], [100.0, 20.0], [100.0, 80.0], [10.0, 80.0]],
                "group_id": 7,
                "description": "blue sedan",
                "shape_type": "polygon",
                "flags": {"occluded": False},
                "mask": None,
                "unknown_shape_key": "keep_me",
            }
        ],
        "imagePath": "frame_001.png",
        "imageData": None,
        "imageHeight": 480,
        "imageWidth": 640,
    }
    jf = tmp_path / "frame_001.json"
    jf.write_text(json.dumps(payload), encoding="utf-8")

    doc = read_labelme(jf)
    assert doc.extra["custom_top_key"] == {"nested": [1, 2, 3]}
    assert doc.flags == {"night": True}
    assert doc.shapes[0].extra["unknown_shape_key"] == "keep_me"
    assert doc.shapes[0].group_id == 7
    assert doc.shapes[0].description == "blue sedan"

    write_labelme(doc, jf)
    reloaded = json.loads(jf.read_text(encoding="utf-8"))
    assert reloaded["custom_top_key"] == {"nested": [1, 2, 3]}
    assert reloaded["shapes"][0]["unknown_shape_key"] == "keep_me"
    assert reloaded["shapes"][0]["group_id"] == 7
    assert reloaded["flags"] == {"night": True}


def test_atomic_write_and_deduplicated_backup(tmp_path: Path):
    annota_dir = tmp_path / ".annota"
    store = BackupStore(annota_dir)
    target = tmp_path / "a.json"

    atomic_write_text(target, '{"v": 1}', backup_store=store, base_dir=tmp_path)
    atomic_write_text(target, '{"v": 2}', backup_store=store, base_dir=tmp_path)
    # Writing identical content should not bloat backups
    atomic_write_text(target, '{"v": 2}', backup_store=store, base_dir=tmp_path)
    # Back to v1 should deduplicate the blob
    atomic_write_text(target, '{"v": 1}', backup_store=store, base_dir=tmp_path)

    stats = store.stats()
    assert stats["snapshots"] == 2
    assert stats["blobs"] == 2
    snaps = store.list_snapshots("a.json")
    assert len(snaps) == 2
    restored = store.get_snapshot_bytes(snaps[0]["id"])
    assert restored == b'{"v": 2}'


def test_external_modification_detected(tmp_path: Path):
    jf = tmp_path / "img.json"
    doc = AnnotationDoc(image_path="img.png", image_width=100, image_height=100)
    doc.shapes.append(Shape(label="cat", points=[[1, 1], [20, 20]], shape_type="rectangle"))
    write_labelme(doc, jf)

    # Simulate external editor modifying file
    jf.write_text('{"version":"5.4.1","shapes":[],"imagePath":"img.png"}', encoding="utf-8")
    assert is_externally_modified(doc, jf) is True

    with pytest.raises(ExternalModificationError):
        write_labelme(doc, jf, check_external=True)


def test_move_to_trash(tmp_path: Path):
    f = tmp_path / "secret.json"
    f.write_text("hello", encoding="utf-8")
    trashed = move_to_trash(f, tmp_path / ".annota")
    assert not f.exists()
    assert trashed.exists()
    assert trashed.read_text(encoding="utf-8") == "hello"


def test_undo_redo_stack():
    state = [0]
    stack = UndoStack()
    stack.push(UndoCommand("inc", lambda: state.__setitem__(0, 1), lambda: state.__setitem__(0, 0)))
    assert state[0] == 1
    assert stack.can_undo()
    stack.undo()
    assert state[0] == 0
    assert stack.can_redo()
    stack.redo()
    assert state[0] == 1


def test_dataset_index_scan_and_status(tmp_path: Path):
    from PIL import Image

    img_path = tmp_path / "train" / "s1.png"
    img_path.parent.mkdir(parents=True)
    Image.new("RGB", (64, 48), (10, 20, 30)).save(img_path)
    doc = AnnotationDoc(
        image_path="s1.png",
        image_width=64,
        image_height=48,
        shapes=[Shape(label="car", points=[[5, 5], [30, 30]], shape_type="rectangle")],
    )
    write_labelme(doc, img_path.with_suffix(".json"))

    idx = DatasetIndex(tmp_path)
    entries = idx.scan()
    assert len(entries) == 1
    assert entries[0].split == "train"
    assert entries[0].shape_count == 1
    assert entries[0].status == ImageStatus.DONE

    idx.set_status(entries[0].rel_path, ImageStatus.FLAGGED)
    counts = idx.summary_counts()
    assert counts["flagged"] == 1
    assert counts["total"] == 1
