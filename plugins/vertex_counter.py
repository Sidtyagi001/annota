"""Example Plugin 3: Quick action to count total vertices in the current image."""


def count_vertices(doc) -> int:
    return sum(len(s.points) for s in doc.shapes)


def register(registry):
    registry.register_action("Count Total Vertices", count_vertices)
