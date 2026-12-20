"""Example Plugin 1: Check for unusually wide/tall aspect-ratio bounding boxes."""


def check_extreme_aspect(doc):
    issues = []
    for s in doc.shapes:
        xmin, ymin, xmax, ymax = s.bbox()
        w, h = max(1.0, xmax - xmin), max(1.0, ymax - ymin)
        ratio = max(w / h, h / w)
        if ratio > 12.0:
            issues.append(f"Extreme aspect ratio {ratio:.1f}:1 on '{s.label}'")
    return issues


def register(registry):
    registry.register_qc_check("Extreme Aspect Ratio", check_extreme_aspect)
