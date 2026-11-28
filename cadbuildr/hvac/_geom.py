"""Small geometry layer: vectors, sketch planes, revolves, extrusions and
lofts placed by direction, anchors, assembly frames, and the closed-form
areas / volumes the tests and the BOM use."""

from __future__ import annotations

import math
from typing import List, Optional, Sequence, Tuple, Union

from cadbuildr.foundation import (
    Arc,
    Axis,
    Circle,
    CustomClosedShape,
    Ellipse,
    Extrusion,
    Lathe,
    Line,
    Loft,
    Point,
    Sketch,
    make_anchor,
)
from cadbuildr.foundation.helpers import plane_from_normal

Vec = Tuple[float, float, float]
Vertex = Union[
    Tuple[float, float], Tuple[str, Tuple[float, float], Tuple[float, float]]
]

# --------------------------------------------------------------------------- #
# vectors
# --------------------------------------------------------------------------- #


def add(a, b) -> Vec:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a, b) -> Vec:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def scale(a, k: float) -> Vec:
    return (a[0] * k, a[1] * k, a[2] * k)


def dot(a, b) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b) -> Vec:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def norm(a) -> float:
    return math.sqrt(dot(a, a))


def unit(a) -> Vec:
    n = norm(a)
    if n < 1e-12:
        raise ValueError("zero-length direction")
    return scale(a, 1.0 / n)


def any_perpendicular(a) -> Vec:
    a = unit(a)
    ref = (1.0, 0.0, 0.0) if abs(a[0]) < 0.9 else (0.0, 1.0, 0.0)
    return unit(cross(cross(a, ref), a))


def rotate_xz(v: Tuple[float, float], ang: float) -> Tuple[float, float]:
    c, s = math.cos(ang), math.sin(ang)
    return (v[0] * c - v[1] * s, v[0] * s + v[1] * c)


# --------------------------------------------------------------------------- #
# sketches and solids
# --------------------------------------------------------------------------- #


def plane(part, origin, x_dir, y_dir):
    """Sketch plane through ``origin`` with sketch u = ``x_dir``, v = ``y_dir``."""
    normal = unit(cross(x_dir, y_dir))
    return plane_from_normal(part, tuple(origin), normal, tuple(unit(x_dir)))


def closed_shape(sketch: Sketch, loop: Sequence[Vertex]) -> CustomClosedShape:
    """A closed sketch shape from straight vertices and 3-point arcs."""
    first = loop[0]
    start = Point(sketch, float(first[0]), float(first[1]))
    current = start
    prims: List = []
    f0 = (float(first[0]), float(first[1]))

    def point(uv):
        if abs(uv[0] - f0[0]) < 1e-9 and abs(uv[1] - f0[1]) < 1e-9:
            return start
        return Point(sketch, float(uv[0]), float(uv[1]))

    for vertex in list(loop[1:]):
        if isinstance(vertex[0], str):
            _, mid, end = vertex
            m = Point(sketch, float(mid[0]), float(mid[1]))
            e = point(end)
            prims.append(Arc(current, m, e))
        else:
            e = point(vertex)
            prims.append(Line(current, e))
        current = e
    if current is not start:
        prims.append(Line(current, start))
    return CustomClosedShape(prims)


def rect_loop(w: float, h: float, cx: float = 0.0, cy: float = 0.0):
    return [
        (cx - w / 2, cy - h / 2),
        (cx + w / 2, cy - h / 2),
        (cx + w / 2, cy + h / 2),
        (cx - w / 2, cy + h / 2),
    ]


def revolve_about_axis(
    part,
    base,
    axis,
    radial,
    profile: Sequence[Vertex],
    *,
    cut: bool = False,
    angle: Optional[float] = None,
) -> Lathe:
    """Revolve a profile given as (r, z) about the line ``base + t * axis``;
    ``radial`` is the half-plane it is drawn in, ``angle`` (deg) the sweep."""
    a = unit(axis)
    r = unit(sub(radial, scale(a, dot(radial, a))))
    sk = Sketch(plane(part, base, r, a))
    shape = closed_shape(sk, profile)
    zs = [v[1] if not isinstance(v[0], str) else v[2][1] for v in profile]
    top = max(max(zs), 1.0)
    ax = Axis(Line(Point(sk, 0.0, 0.0), Point(sk, 0.0, top)))
    kwargs = {"cut": cut}
    if angle is not None and abs(angle - 360.0) > 1e-9:
        kwargs["angle"] = float(angle)
    op = Lathe(shape, ax, **kwargs)
    part.add_operation(op)
    return op


def revolve_z(part, profile, *, cut: bool = False) -> Lathe:
    return revolve_about_axis(
        part, (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0), profile, cut=cut
    )


def frame_of(axis, x_hint=None) -> Tuple[Vec, Vec]:
    """(u, v) sketch axes perpendicular to ``axis`` (u along ``x_hint``)."""
    a = unit(axis)
    if x_hint is None:
        u = any_perpendicular(a)
    else:
        u = unit(sub(x_hint, scale(a, dot(x_hint, a))))
    return u, cross(a, u)


def cylinder_along(part, base, axis, radius, length, *, cut=False, start=0.0):
    """A circle of ``radius`` at ``base`` extruded along ``axis`` from
    ``start`` to ``length``."""
    u, v = frame_of(axis)
    sk = Sketch(plane(part, base, u, v))
    op = Extrusion(
        Circle(Point(sk, 0.0, 0.0), float(radius)),
        float(length),
        float(start),
        cut=cut,
    )
    part.add_operation(op)
    return op


def prism_along(part, base, axis, loop, length, *, x_hint=None, cut=False, start=0.0):
    """A closed polygon (sketch u along ``x_hint``) extruded along ``axis``."""
    u, v = frame_of(axis, x_hint)
    sk = Sketch(plane(part, base, u, v))
    op = Extrusion(closed_shape(sk, loop), float(length), float(start), cut=cut)
    part.add_operation(op)
    return op


def loft_sections(part, sections, *, cut=False, ruled=True):
    """Ruled loft through ``sections``: each is (origin, axis, x_hint, kind,
    dims) with kind ``circle`` (r), ``ellipse`` (a, b) or ``rect`` (w, h,
    cx, cy)."""
    shapes = []
    for origin, axis, x_hint, kind, dims in sections:
        u, v = frame_of(axis, x_hint)
        sk = Sketch(plane(part, origin, u, v))
        if kind == "circle":
            r = dims[0]
            cx, cy = (dims[1], dims[2]) if len(dims) > 2 else (0.0, 0.0)
            shapes.append(Circle(Point(sk, cx, cy), float(r)))
        elif kind == "ellipse":
            shapes.append(Ellipse(Point(sk, 0.0, 0.0), float(dims[0]), float(dims[1])))
        elif kind == "rect":
            w, h = dims[0], dims[1]
            cx, cy = (dims[2], dims[3]) if len(dims) > 2 else (0.0, 0.0)
            shapes.append(closed_shape(sk, rect_loop(w, h, cx, cy)))
        else:  # pragma: no cover
            raise ValueError(kind)
    op = Loft(shapes, ruled=ruled, cut=cut)
    part.add_operation(op)
    return op


def anchor(part, name: str, at, z_axis, x_axis=None):
    z = unit(z_axis)
    x = unit(x_axis) if x_axis is not None else any_perpendicular(z)
    part.add_anchor(make_anchor(name, tuple(at), z_axis=z, x_axis=x))
    return part.anchor(name)


# --------------------------------------------------------------------------- #
# assembly frames
# --------------------------------------------------------------------------- #


def world_frame(asm, anchor_obj):
    """(origin, x axis, z axis) of ``anchor_obj`` in ``asm`` coordinates."""
    from cadbuildr.foundation.compute_functions import component_frames
    from cadbuildr.foundation.math_utils import quaternion_to_axes, tf_relative_to_frame

    t, q = tf_relative_to_frame(anchor_obj.frame, component_frames(asm))
    axes = quaternion_to_axes(q)
    return tuple(float(c) for c in t), tuple(axes[0]), tuple(axes[2])


def roll_to(asm, node, x_target) -> float:
    """``roll`` (deg) for ``connect(child, node, roll=...)`` that puts the
    child end's +X on ``x_target`` (a mate turns the child by ``roll``
    about +Z and flips it about X)."""
    _, x, z = world_frame(asm, node.anchor)
    y = cross(z, x)
    return math.degrees(math.atan2(dot(x_target, y), dot(x_target, x)))


# --------------------------------------------------------------------------- #
# closed-form areas and volumes
# --------------------------------------------------------------------------- #


def annulus(do: float, di: float) -> float:
    return math.pi / 4.0 * (do * do - di * di)


def tube_volume(di: float, t: float, length: float) -> float:
    """Hollow round tube of inside diameter ``di`` and wall ``t``."""
    return annulus(di + 2 * t, di) * length


def rect_tube_volume(w: float, h: float, t: float, length: float) -> float:
    """Rectangular tube of inside W x H and wall ``t`` (sharp corners)."""
    return ((w + 2 * t) * (h + 2 * t) - w * h) * length


def frustum_volume(r1: float, r2: float, h: float) -> float:
    return math.pi * h / 3.0 * (r1 * r1 + r1 * r2 + r2 * r2)


def frustum_lateral(r1: float, r2: float, h: float) -> float:
    return math.pi * (r1 + r2) * math.hypot(h, r1 - r2)


def revolved_polygon_volume(points) -> float:
    """Volume of a closed (r, z) polygon revolved 360 deg (Pappus)."""
    pts = list(points)
    area2 = 0.0
    cr = 0.0
    for (r0, z0), (r1, z1) in zip(pts, pts[1:] + pts[:1]):
        c = r0 * z1 - r1 * z0
        area2 += c
        cr += (r0 + r1) * c
    area = area2 / 2.0
    if abs(area) < 1e-12:
        return 0.0
    return abs(2 * math.pi * (cr / (6.0 * area)) * area)


def intersecting_cylinders(a: float, b: float, n: int = 400) -> float:
    """Volume of a branch cylinder (radius ``b``, axis perpendicular to and
    meeting the run axis) inside a run cylinder of radius ``a >= b`` on one
    side of the run axis (Simpson on 2 sqrt(b2-y2) sqrt(a2-y2))."""
    b = min(a, b)
    h = 2 * b / n
    total = 0.0
    for i in range(n + 1):
        y = -b + i * h
        f = 2 * math.sqrt(max(b * b - y * y, 0.0)) * math.sqrt(max(a * a - y * y, 0.0))
        w = 1 if i in (0, n) else (4 if i % 2 else 2)
        total += w * f
    return total * h / 3.0


def prismatoid(a1: float, am: float, a2: float, h: float) -> float:
    """Prismatoid rule (exact when the section area is quadratic in z)."""
    return h / 6.0 * (a1 + 4 * am + a2)


def disk(center_r: float, center_z: float, radius: float):
    """A full circle as a closed (r, z) profile (two 3-point arcs)."""
    return [
        (center_r + radius, center_z),
        ("arc", (center_r, center_z + radius), (center_r - radius, center_z)),
        ("arc", (center_r, center_z - radius), (center_r + radius, center_z)),
    ]
