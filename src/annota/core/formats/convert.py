"""Dataset format converters: Labelme <-> YOLO, COCO, Pascal VOC, CSV (100% Qt-free)."""

from __future__ import annotations

import csv
import json
import xml.etree.ElementTree as ET
from pathlib import Path

from annota.core.formats.detect import list_images
from annota.core.formats.labelme import read_labelme
from annota.core.models import AnnotationDoc


def _collect_classes(folder: Path) -> list[str]:
    labels: set[str] = set()
    for img in list_images(folder):
        jf = img.with_suffix(".json")
        if jf.exists():
            try:
                doc = read_labelme(jf)
                for s in doc.shapes:
                    if s.label:
                        labels.add(s.label)
            except Exception:
                pass
    return sorted(labels)


def export_yolo(folder: Path, out_dir: Path, segmentation: bool = False) -> dict:
    """Export a Labelme folder to YOLO det (or seg) txt files + data.yaml."""
    folder = Path(folder)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    classes = _collect_classes(folder)
    cls_to_id = {c: i for i, c in enumerate(classes)}
    files_written = 0
    shapes_written = 0

    for img in list_images(folder):
        jf = img.with_suffix(".json")
        if not jf.exists():
            continue
        doc = read_labelme(jf)
        iw = max(1.0, float(doc.image_width or 1))
        ih = max(1.0, float(doc.image_height or 1))
        lines: list[str] = []
        for s in doc.shapes:
            if s.label not in cls_to_id or not s.points:
                continue
            cid = cls_to_id[s.label]
            if segmentation and s.shape_type == "polygon" and len(s.points) >= 3:
                coords = " ".join(
                    f"{max(0.0, min(1.0, p[0]/iw)):.6f} {max(0.0, min(1.0, p[1]/ih)):.6f}"
                    for p in s.points
                )
                lines.append(f"{cid} {coords}")
            else:
                xmin, ymin, xmax, ymax = s.bbox()
                xc = ((xmin + xmax) / 2.0) / iw
                yc = ((ymin + ymax) / 2.0) / ih
                bw = (xmax - xmin) / iw
                bh = (ymax - ymin) / ih
                lines.append(f"{cid} {xc:.6f} {yc:.6f} {bw:.6f} {bh:.6f}")
            shapes_written += 1

        out_txt = out_dir / f"{img.stem}.txt"
        out_txt.write_text("\n".join(lines), encoding="utf-8")
        files_written += 1

    yaml_lines = [
        f"path: {out_dir.resolve()}",
        f"nc: {len(classes)}",
        "names:",
    ] + [f"  {i}: {name}" for i, name in enumerate(classes)]
    (out_dir / "data.yaml").write_text("\n".join(yaml_lines) + "\n", encoding="utf-8")
    return {"format": "yolo", "files": files_written, "shapes": shapes_written, "classes": classes}


def export_coco(folder: Path, out_json: Path) -> dict:
    """Export a Labelme folder to a single COCO JSON file."""
    folder = Path(folder)
    out_json = Path(out_json)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    classes = _collect_classes(folder)
    cat_id = {c: i + 1 for i, c in enumerate(classes)}

    coco = {
        "images": [],
        "annotations": [],
        "categories": [{"id": i + 1, "name": c, "supercategory": "none"} for i, c in enumerate(classes)],
    }
    ann_id = 1
    for img_id, img in enumerate(list_images(folder), start=1):
        jf = img.with_suffix(".json")
        if not jf.exists():
            continue
        doc = read_labelme(jf)
        rel = str(img.relative_to(folder)).replace("\\", "/")
        coco["images"].append({
            "id": img_id,
            "file_name": rel,
            "width": int(doc.image_width),
            "height": int(doc.image_height),
        })
        for s in doc.shapes:
            if s.label not in cat_id:
                continue
            xmin, ymin, xmax, ymax = s.bbox()
            bw, bh = max(0.0, xmax - xmin), max(0.0, ymax - ymin)
            seg = []
            if s.shape_type == "polygon" and len(s.points) >= 3:
                flat = []
                for p in s.points:
                    flat.extend([round(p[0], 2), round(p[1], 2)])
                seg = [flat]
            coco["annotations"].append({
                "id": ann_id,
                "image_id": img_id,
                "category_id": cat_id[s.label],
                "bbox": [round(xmin, 2), round(ymin, 2), round(bw, 2), round(bh, 2)],
                "area": round(s.area_approx() or (bw * bh), 2),
                "segmentation": seg,
                "iscrowd": 0,
            })
            ann_id += 1

    out_json.write_text(json.dumps(coco, indent=2), encoding="utf-8")
    return {"format": "coco", "images": len(coco["images"]), "annotations": len(coco["annotations"]), "classes": classes}


def export_voc(folder: Path, out_dir: Path) -> dict:
    """Export a Labelme folder to Pascal VOC XML files."""
    folder = Path(folder)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files_written = 0
    objs_written = 0
    for img in list_images(folder):
        jf = img.with_suffix(".json")
        if not jf.exists():
            continue
        doc = read_labelme(jf)
        root = ET.Element("annotation")
        ET.SubElement(root, "filename").text = img.name
        size = ET.SubElement(root, "size")
        ET.SubElement(size, "width").text = str(int(doc.image_width))
        ET.SubElement(size, "height").text = str(int(doc.image_height))
        ET.SubElement(size, "depth").text = "3"
        for s in doc.shapes:
            xmin, ymin, xmax, ymax = s.bbox()
            obj = ET.SubElement(root, "object")
            ET.SubElement(obj, "name").text = s.label
            bnd = ET.SubElement(obj, "bndbox")
            ET.SubElement(bnd, "xmin").text = str(int(round(xmin)))
            ET.SubElement(bnd, "ymin").text = str(int(round(ymin)))
            ET.SubElement(bnd, "xmax").text = str(int(round(xmax)))
            ET.SubElement(bnd, "ymax").text = str(int(round(ymax)))
            objs_written += 1
        ET.ElementTree(root).write(out_dir / f"{img.stem}.xml", encoding="utf-8", xml_declaration=True)
        files_written += 1
    return {"format": "voc", "files": files_written, "objects": objs_written}


def export_csv(folder: Path, out_csv: Path) -> dict:
    """Export all bounding boxes to a flat CSV table."""
    folder = Path(folder)
    out_csv = Path(out_csv)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    rows = 0
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["image", "label", "shape_type", "xmin", "ymin", "xmax", "ymax", "area", "width", "height"])
        for img in list_images(folder):
            jf = img.with_suffix(".json")
            if not jf.exists():
                continue
            doc = read_labelme(jf)
            rel = str(img.relative_to(folder)).replace("\\", "/")
            for s in doc.shapes:
                xmin, ymin, xmax, ymax = s.bbox()
                w.writerow([
                    rel, s.label, s.shape_type,
                    round(xmin, 2), round(ymin, 2), round(xmax, 2), round(ymax, 2),
                    round(s.area_approx(), 2), doc.image_width, doc.image_height,
                ])
                rows += 1
    return {"format": "csv", "rows": rows}
