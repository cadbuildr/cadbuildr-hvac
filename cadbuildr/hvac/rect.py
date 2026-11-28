"""Rectangular duct and fittings: straight duct (with branch taps), radius
and square (vaned) elbows, transitions, offsets, round-to-rectangular
transitions and end caps.

Gauge: by the largest side and static pressure class (1/2, 1, 2 in. wg),
IMC / MMC Table 603.4 (derived from SMACNA HVAC DCS); reinforcement class
(SMACNA Tables 2-1..2-7) is not tabulated here and is recorded as
``reinforcement = "not evaluated"``.

Transverse joints (``joint``):

* ``TDC`` / ``TDF``: roll-formed flange, 1-1/2 in leg (study-guide summary
  of SMACNA: "1-1/8 or 1-1/2 in formed flanges, 3/16 in butyl gasket, 3/8
  in corner bolts, cleats every 6-12 in"). Modelled as real geometry: a flat
  flange frame 2 x gauge thick (the folded double wall) at each end; corner
  pieces, cleats and gasket are metadata. Ends are ``flange`` and mate
  ``flange``.
* ``S-drive``: S slips on the wide sides, drive cleats on the short sides
  (same source). Ends are plain (``slip``); the cleats are metadata.

Frames: ``end_a`` at z=0 with the duct along +Z, width W along X, height H
along Y; end anchors' +X along W (elbows: toward the bend centre).

Turning vanes (square elbows): SMACNA HVAC DCS Fig. 4-3 single-blade vanes:
``small`` R = 2 in at 1-1/2 in spacing, ``large`` R = 4-1/2 in at 3-1/4 in
spacing, set on the elbow diagonal. Vane count rule (this library):
``n = ceil(W sqrt(2) / spacing) - 1`` (spacing measured along the vane
runner on the diagonal). Estimated: vane blade 24 ga; runners not modelled.
"""

from __future__ import annotations

import math
from typing import ClassVar, List, Optional, Sequence, Tuple

from cadbuildr.foundation.checks import issue
from cadbuildr.foundation.library import Num, OneOf, part

from . import _geom as g
from ._base import COLORS, HvacPart, rect_label
from .errors import DuctError, NonStandardFitting, NonStandardSize
from .round_fittings import BEAD_WIDTH
from .tables.gauges import (
    GALV_GAUGE,
    gauge_thickness_mm,
    gauge_mass_kg_m2,
    rect_gauge,
    round_gauge,
    wall_for,
)
from .tables.sizes import BEAD_HEIGHT, IN, ROUND_SIZES, rect_dims, round_size

__all__ = [
    "RectDuct",
    "RectElbow",
    "RectEndCap",
    "RectOffset",
    "RectTransition",
    "RoundToRect",
    "VANES",
    "rect_construction",
    "vane_count",
]

JOINTS = ("TDC", "TDF", "S-drive")
FLANGE_LEG = 1.5 * IN
FACES = {
    "top": ((0, 1, 0), (1, 0, 0)),
    "bottom": ((0, -1, 0), (1, 0, 0)),
    "left": ((-1, 0, 0), (0, 1, 0)),
    "right": ((1, 0, 0), (0, 1, 0)),
}
VANES = {"small": (2.0 * IN, 1.5 * IN), "large": (4.5 * IN, 3.25 * IN)}
VANE_GAUGE = 24
ASPECT_LIMIT = 4.0


def vane_count(width: float, vane: str = "small") -> int:
    """Turning vanes in a square elbow of in-plane width ``width`` (mm)."""
    if vane not in VANES:
        raise NonStandardFitting(
            f"vane {vane!r}; choose small or large (SMACNA Fig. 4-3)"
        )
    return max(1, math.ceil(width * math.sqrt(2.0) / VANES[vane][1]) - 1)


def rect_construction(w: float, h: float, pressure: float, gauge: Optional[int]):
    need = rect_gauge(max(w, h) / IN, pressure)
    if gauge is None:
        return need
    if int(gauge) not in GALV_GAUGE:
        raise NonStandardSize(
            f"gauge {gauge}; choose one of {sorted(GALV_GAUGE, reverse=True)}"
        )
    if int(gauge) > need:
        raise NonStandardSize(
            f"{rect_label(w, h)} at {pressure:g} in. wg needs {need} ga or heavier "
            f"(IMC Table 603.4); {gauge} ga is lighter"
        )
    return int(gauge)


class RectPart(HvacPart):
    """Shared rectangular setup, flanges and checks."""

    def _rect(self, width, height, units, pressure, gauge, joint, standard, extra=()):
        if joint not in JOINTS:
            raise DuctError(f"joint {joint!r}; choose TDC, TDF or S-drive")
        w, h = rect_dims(width, height, units)
        gauge = rect_construction(w, h, float(pressure), gauge)
        self._setup(
            standard=f"{standard}; gauge IMC Table 603.4 (SMACNA)",
            gauge=gauge,
            estimated=(
                [
                    "TDC/TDF flange as a flat frame 2 x gauge thick (corners, cleats, gasket not modelled)"
                ]
                if joint in ("TDC", "TDF")
                else ["S slips and drive cleats not modelled (metadata)"]
            )
            + list(extra),
        )
        self.width, self.height, self.joint = w, h, joint
        self.pressure = float(pressure)
        self.reinforcement = "not evaluated (SMACNA HVAC DCS Tables 2-1..2-7)"
        self.joint_detail = (
            {"type": joint, "flange_leg_mm": FLANGE_LEG, "gasket": "3/16 in butyl",
             "corner_bolts": "3/8 in", "cleats": "every 6-12 in"}
            if joint in ("TDC", "TDF")
            else {"type": "S-drive", "wide_sides": "S slip", "short_sides": "drive cleat"}
        )  # fmt: skip
        return w, h

    def _flange(self, base, axis_out, w, h, x_hint) -> float:
        """A TDC/TDF flange frame at ``base`` (end plane), extending 2t back
        into the body. Returns its volume (0 for S-drive)."""
        if self.joint not in ("TDC", "TDF"):
            return 0.0
        t = self.wall
        F = FLANGE_LEG
        W, H = w + 2 * t, h + 2 * t
        inward = g.scale(g.unit(axis_out), -1.0)
        bars = [
            g.rect_loop(W + 2 * F, F, 0.0, H / 2 + F / 2),
            g.rect_loop(W + 2 * F, F, 0.0, -H / 2 - F / 2),
            g.rect_loop(F, H, W / 2 + F / 2, 0.0),
            g.rect_loop(F, H, -W / 2 - F / 2, 0.0),
        ]
        # sketch u = x_hint, v = inward x u; flip v so +v is the part's H side
        for loop in bars:
            g.prism_along(self, base, inward, loop, 2 * t, x_hint=x_hint)
        return ((W + 2 * F) * (H + 2 * F) - W * H) * 2 * t

    def _ends(self, a_at, a_z, a_x, b_at, b_z, b_x, w, h, w2=None, h2=None):
        self._rect_end("end_a", a_at, a_z, w, h, self.joint, a_x)
        self._rect_end("end_b", b_at, b_z, w2 or w, h2 or h, self.joint, b_x)

    @property
    def aspect_ratio(self) -> float:
        return max(self.width, self.height) / min(self.width, self.height)

    def __checks__(self):
        out = []
        if self.aspect_ratio > ASPECT_LIMIT + 1e-9:
            out.append(
                issue(
                    "warning",
                    "hvac.aspect_ratio",
                    f"{self.describe()}: aspect ratio {self.aspect_ratio:.1f}:1 > "
                    f"{ASPECT_LIMIT:g}:1 (more metal and friction per airflow; ASHRAE "
                    "Fundamentals Ch. 21 / SMACNA practice)",
                    fix="make the duct deeper or split it in two",
                    delta={"ratio": round(self.aspect_ratio - ASPECT_LIMIT, 2)},
                )
            )
        return out


@part(
    category="HVAC/Rectangular duct",
    name="Rectangular duct",
    standard="IMC Table 603.4 / SMACNA HVAC DCS (gauge, TDC/TDF, S-drive)",
    description="Hollow rectangular duct W x H, SMACNA gauge, TDC/TDF flanges or S-drive ends, optional branch taps.",
    configurations={
        "24 x 12 in TDC x 5 ft": dict(width=24, height=12, length=1524),
        "12 x 8 in S-drive x 4 ft": dict(
            width=12, height=8, length=1219, joint="S-drive"
        ),
        "36 x 8 in (aspect 4.5)": dict(width=36, height=8, length=1524),
        "600 x 300 mm TDF": dict(
            width=600, height=300, units="mm", length=1500, joint="TDF"
        ),
        "20 x 10 in, two 8 in taps": dict(
            width=20,
            height=10,
            length=1524,
            taps=[(500, "bottom", "8 in"), (1100, "bottom", "8 in")],
        ),
    },
    example={"width": 24, "height": 12, "length": 1524},
)
class RectDuct(RectPart):
    """Rectangular duct along +Z.

    Args:
        width: inside width W (along X), in ``units``.
        height: inside height H (along Y).
        length: length (mm).
        units: in or mm (for width / height).
        pressure: static pressure class, in. wg (1/2, 1 or 2).
        joint: TDC, TDF or S-drive.
        gauge: heavier gauge than the table minimum.
        taps: branch openings ``(z mm, face, opening)``; face top / bottom /
            left / right; opening a round size ('8 in') or a diameter (mm).
            Each is a real hole with a ``DuctTap`` anchor ``tap_<i>``.
    """

    def __init__(
        self,
        width: Num(min=3, max=2400, step=1) = 24,
        height: Num(min=3, max=2400, step=1) = 12,
        length: Num(min=100, max=6096, step=1) = 1524.0,
        units: OneOf[["in", "mm"]] = "in",
        pressure: OneOf[[0.5, 1.0, 2.0]] = 1.0,
        joint: OneOf[list(JOINTS)] = "TDC",
        gauge: Optional[int] = None,
        taps: Optional[Sequence[Tuple[float, str, object]]] = None,
    ):
        w, h = self._rect(
            width, height, units, pressure, gauge, joint, "SMACNA HVAC DCS"
        )
        t = self.wall
        L = float(length)
        self.length = L
        g.prism_along(
            self,
            (0, 0, 0),
            (0, 0, 1),
            g.rect_loop(w + 2 * t, h + 2 * t),
            L,
            x_hint=(1, 0, 0),
        )
        g.prism_along(
            self,
            (0, 0, -1),
            (0, 0, 1),
            g.rect_loop(w, h),
            L + 2,
            x_hint=(1, 0, 0),
            cut=True,
        )
        body = g.rect_tube_volume(w, h, t, L)
        fl = self._flange((0, 0, 0), (0, 0, -1), w, h, (1, 0, 0))
        fl += self._flange((0, 0, L), (0, 0, 1), w, h, (1, 0, 0))
        self.taps: List[dict] = []
        holes = 0.0
        for i, tap in enumerate(taps or []):
            z, face, opening = tap
            d = opening if isinstance(opening, (int, float)) else round_size(opening).d
            d = float(d)
            if face not in FACES:
                raise DuctError(
                    f"RectDuct tap {i}: face {face!r}; choose {sorted(FACES)}"
                )
            n, xh = FACES[face]
            side = w if face in ("top", "bottom") else h
            half = (h if face in ("top", "bottom") else w) / 2 + t
            room = FLANGE_LEG if joint in ("TDC", "TDF") else 0.0
            if d > side - 2 * 25.4 or not (
                d / 2 + room + 25 <= z <= L - d / 2 - room - 25
            ):
                raise DuctError(
                    f"RectDuct tap {i}: a {d:.0f} mm opening at z={z:g} does not fit the "
                    f"{side:.0f} mm face / {L:.0f} mm length (1 in edge and joint clearance)"
                )
            at = g.add(g.scale(n, half), (0, 0, float(z)))
            g.cylinder_along(
                self, g.add(at, g.scale(n, -(t + 1))), n, d / 2, t + 2, cut=True
            )
            holes += math.pi * d * d / 4 * t
            self._tap(f"tap_{i}", at, n, d, xh)
            self.taps.append({"name": f"tap_{i}", "z": float(z), "face": face, "d": d})
        self.solid_volume = body + fl - holes
        self.sheet_area = self.solid_volume / t
        self._ends(
            (0, 0, 0), (0, 0, -1), (1, 0, 0), (0, 0, L), (0, 0, 1), (1, 0, 0), w, h
        )
        g.anchor(self, "axis", (0, 0, 0), (0, 0, 1), (1, 0, 0))
        self.paint(COLORS["galvanized"])

    @property
    def plain_volume(self) -> float:
        """((W+2t)(H+2t) - WH) L: the hand formula without flanges / taps."""
        return g.rect_tube_volume(self.width, self.height, self.wall, self.length)

    @property
    def inside_area(self) -> float:
        return self.width * self.height

    def describe(self) -> str:
        return f"Rect duct {rect_label(self.width, self.height)} {self.joint} {self.gauge_label()} x {self.length:.0f} mm"


@part(
    category="HVAC/Rectangular fittings",
    name="Rectangular elbow",
    standard="SMACNA HVAC DCS Fig. 4-2 (radius elbow), Fig. 4-3 (vaned square elbow)",
    description="Radius elbow or square-throat elbow with single-blade turning vanes, hollow, flanged or S-drive ends.",
    configurations={
        "24 x 12 radius 90": dict(width=24, height=12),
        "24 x 12 radius 45": dict(width=24, height=12, angle=45),
        "16 x 12 square vaned (small)": dict(width=16, height=12, kind="square"),
        "30 x 12 square vaned (large)": dict(
            width=30, height=12, kind="square", vanes="large"
        ),
        "600 x 300 mm radius": dict(width=600, height=300, units="mm"),
    },
    example={"width": 24, "height": 12},
)
class RectElbow(RectPart):
    """Rectangular elbow bending in the W (X-Z) plane toward +X.

    Args:
        width: in-plane side W (the side that turns).
        height: out-of-plane side H.
        angle: turn (deg); square elbows turn 90 only.
        kind: radius or square (vaned).
        radius_ratio: centreline R / W for radius elbows (default 1.0; >= 0.5).
        vanes: small or large single-blade vanes (square elbows), or none.
        units, pressure, joint, gauge: as :class:`RectDuct`.
    """

    CHEEK: ClassVar[float] = 2.0 * IN  # Estimated straight cheek each side (square)

    def __init__(
        self,
        width: Num(min=3, max=2400, step=1) = 24,
        height: Num(min=3, max=2400, step=1) = 12,
        angle: Num(min=15, max=90, step=15) = 90.0,
        kind: OneOf[["radius", "square"]] = "radius",
        radius_ratio: float = 1.0,
        vanes: OneOf[["small", "large", "none"]] = "small",
        units: OneOf[["in", "mm"]] = "in",
        pressure: OneOf[[0.5, 1.0, 2.0]] = 1.0,
        joint: OneOf[list(JOINTS)] = "TDC",
        gauge: Optional[int] = None,
    ):
        w, h = self._rect(
            width,
            height,
            units,
            pressure,
            gauge,
            joint,
            "SMACNA HVAC DCS Fig. 4-2 / 4-3",
        )
        t = self.wall
        angle = float(angle)
        self.kind, self.angle = kind, angle
        if kind == "radius":
            if radius_ratio < 0.5:
                raise NonStandardFitting(
                    "RectElbow: R/W < 0.5 puts the throat past the centre"
                )
            if not (0 < angle <= 90 + 1e-9):
                raise NonStandardFitting(
                    f"RectElbow: angle {angle:g}; make 15-90 deg turns"
                )
            R = radius_ratio * w
            self.radius, self.vane_count, self.vane_kind = R, 0, None
            th = math.radians(angle)
            C = (R, 0.0, 0.0)
            outer = [(R - w / 2 - t, -h / 2 - t), (R + w / 2 + t, -h / 2 - t),
                     (R + w / 2 + t, h / 2 + t), (R - w / 2 - t, h / 2 + t)]  # fmt: skip
            inner = [
                (R - w / 2, -h / 2),
                (R + w / 2, -h / 2),
                (R + w / 2, h / 2),
                (R - w / 2, h / 2),
            ]
            if R - w / 2 - t <= 0:
                outer[0] = (0.0, outer[0][1])
                outer[3] = (0.0, outer[3][1])
            g.revolve_about_axis(self, C, (0, 1, 0), (-1, 0, 0), outer, angle=angle)
            g.revolve_about_axis(
                self, C, (0, 1, 0), (-1, 0, 0), inner, angle=angle, cut=True
            )
            body = ((w + 2 * t) * (h + 2 * t) - w * h) * R * th
            out_at = g.add(C, (-R * math.cos(th), 0.0, R * math.sin(th)))
            d_out = (math.sin(th), 0.0, math.cos(th))
            x_out = (math.cos(th), 0.0, -math.sin(th))
            self.centerline_length = R * th
            self.take = R * math.tan(th / 2)
        elif kind == "square":
            if abs(angle - 90.0) > 1e-6:
                raise NonStandardFitting(
                    "RectElbow: square (vaned) elbows turn 90 deg; use kind='radius'"
                )
            c = self.CHEEK
            self.radius = None
            # profile in the X-Z plane (u = X, v = Z), extruded along Y
            inner_l = [(-w / 2, -1.0), (w / 2, -1.0), (w / 2, c), (w / 2 + c + 1, c),
                       (w / 2 + c + 1, c + w), (-w / 2, c + w)]  # fmt: skip
            outer_l = [(-w / 2 - t, 0.0), (w / 2 + t, 0.0), (w / 2 + t, c - t), (w / 2 + c, c - t),
                       (w / 2 + c, c + w + t), (-w / 2 - t, c + w + t)]  # fmt: skip
            self._xz_prism(outer_l, h / 2 + t)
            self._xz_prism(inner_l, h / 2, cut=True)
            ao = _poly_area(outer_l)
            ai = _poly_area([(-w / 2, 0.0), (w / 2, 0.0), (w / 2, c), (w / 2 + c, c),
                             (w / 2 + c, c + w), (-w / 2, c + w)])  # fmt: skip
            body = ao * (h + 2 * t) - ai * h
            vol_v = 0.0
            if vanes != "none":
                rv, sp = VANES[vanes]
                n = vane_count(w, vanes)
                tv = gauge_thickness_mm(VANE_GAUGE)
                throat, heel = (w / 2, c), (-w / 2, c + w)
                for k in range(1, n + 1):
                    f = k / (n + 1)
                    P = (
                        throat[0] + f * (heel[0] - throat[0]),
                        throat[1] + f * (heel[1] - throat[1]),
                    )
                    O = (P[0] + rv / 2, P[1] - rv / 2)
                    ro = rv + tv
                    loop = [
                        (O[0] - ro, O[1]),
                        (
                            "arc",
                            (O[0] - ro * math.sqrt(0.5), O[1] + ro * math.sqrt(0.5)),
                            (O[0], O[1] + ro),
                        ),
                        (O[0], O[1] + rv),
                        (
                            "arc",
                            (O[0] - rv * math.sqrt(0.5), O[1] + rv * math.sqrt(0.5)),
                            (O[0] - rv, O[1]),
                        ),
                    ]
                    self._xz_prism(loop, h / 2)
                    vol_v += math.pi / 4 * (ro * ro - rv * rv) * h
                self.vane_count, self.vane_kind, self.vane_spacing = n, vanes, sp
                arc = (rv + tv / 2) * math.pi / 2
                self.vane_area = n * arc * h
                self.vane_mass = self.vane_area * 1e-6 * gauge_mass_kg_m2(VANE_GAUGE)
                self.estimated.append("turning vanes 24 ga, vane runners not modelled")
            else:
                self.vane_count, self.vane_kind = 0, None
            body += vol_v
            self.vane_volume = vol_v
            out_at = (w / 2 + c, 0.0, c + w / 2)
            d_out, x_out = (1.0, 0.0, 0.0), (0.0, 0.0, -1.0)
            self.centerline_length = 2 * (c + w / 2)
            self.take = c + w / 2
        else:
            raise NonStandardFitting(
                f"RectElbow: kind {kind!r}; choose radius or square"
            )
        fl = self._flange((0, 0, 0), (0, 0, -1), w, h, (1, 0, 0))
        fl += self._flange(out_at, d_out, w, h, x_out)
        self.solid_volume = body + fl
        self.sheet_area = (self.solid_volume - getattr(self, "vane_volume", 0.0)) / t
        self._ends((0, 0, 0), (0, 0, -1), (1, 0, 0), out_at, d_out, x_out, w, h)
        self.paint(COLORS["galvanized"])

    def mass_kg(self) -> float:
        """Duct sheet by its gauge plus the vanes by theirs (24 ga)."""
        return super().mass_kg() + getattr(self, "vane_mass", 0.0)

    def _xz_prism(self, loop, half, cut=False):
        """Extrude an (x, z) loop symmetrically along Y by +-``half``."""
        from cadbuildr.foundation import Sketch

        sk = Sketch(g.plane(self, (0, 0, 0), (1, 0, 0), (0, 0, 1)))
        from cadbuildr.foundation import Extrusion

        op = Extrusion(g.closed_shape(sk, loop), float(half), float(-half), cut=cut)
        self.add_operation(op)

    def describe(self) -> str:
        if self.kind == "square":
            v = f", {self.vane_count} {self.vane_kind} vanes" if self.vane_count else ""
            return f"Square elbow {rect_label(self.width, self.height)} 90{v} {self.joint} {self.gauge_label()}"
        return (
            f"Radius elbow {rect_label(self.width, self.height)} {self.angle:g} deg "
            f"R/W {self.radius / self.width:.2g} {self.joint} {self.gauge_label()}"
        )


def _poly_area(pts) -> float:
    s = 0.0
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        s += x0 * y1 - x1 * y0
    return abs(s) / 2.0


def _trapezoid_faces(w1, h1, w2, h2, dx, dy, L) -> float:
    """Lateral area of a ruled rectangle-to-rectangle loft (planar faces)."""
    area = 0.0
    for sgn in (1, -1):
        ddx = dx + sgn * (w2 - w1) / 2
        area += (h1 + h2) / 2 * math.hypot(L, ddx)
        ddy = dy + sgn * (h2 - h1) / 2
        area += (w1 + w2) / 2 * math.hypot(L, ddy)
    return area


@part(
    category="HVAC/Rectangular fittings",
    name="Rectangular transition",
    standard="SMACNA HVAC DCS Fig. 4-7 (transitions)",
    description="Concentric or offset rectangular transition, a true ruled loft, hollow.",
    configurations={
        "24x12 -> 16x12 concentric": dict(width=24, height=12, width2=16, height2=12),
        "24x12 -> 18x10 offset": dict(
            width=24, height=12, width2=18, height2=10, offset_x=3
        ),
    },
    example={"width": 24, "height": 12, "width2": 16, "height2": 12},
)
class RectTransition(RectPart):
    """Transition from W x H at ``end_a`` (z=0) to W2 x H2 at ``end_b``
    (z=length) whose centre is moved by (offset_x, offset_y).

    Args:
        width, height: large-end inside size.
        width2, height2: other end.
        length: length (mm; default: the 15 deg-per-side slope, min 6 in).
        offset_x, offset_y: centre offset of end_b, in ``units``.
        units, pressure, joint, gauge: as :class:`RectDuct`.
    """

    SLOPE_WARN: ClassVar[float] = 30.0  # deg per side, Estimated threshold

    def __init__(
        self,
        width: Num(min=3, max=2400, step=1) = 24,
        height: Num(min=3, max=2400, step=1) = 12,
        width2: Num(min=3, max=2400, step=1) = 16,
        height2: Num(min=3, max=2400, step=1) = 12,
        length: Optional[float] = None,
        offset_x: float = 0.0,
        offset_y: float = 0.0,
        units: OneOf[["in", "mm"]] = "in",
        pressure: OneOf[[0.5, 1.0, 2.0]] = 1.0,
        joint: OneOf[list(JOINTS)] = "TDC",
        gauge: Optional[int] = None,
    ):
        w1, h1 = rect_dims(width, height, units)
        w2, h2 = rect_dims(width2, height2, units)
        k = IN if units == "in" else 1.0
        big = (w1, h1) if max(w1, h1) >= max(w2, h2) else (w2, h2)
        w, h = self._rect(
            big[0] / k,
            big[1] / k,
            units,
            pressure,
            gauge,
            joint,
            "SMACNA HVAC DCS Fig. 4-7",
        )
        self.width, self.height, self.width2, self.height2 = w1, h1, w2, h2
        dx, dy = float(offset_x) * k, float(offset_y) * k
        self.offset = (dx, dy)
        t = self.wall
        reach = max(abs(dx + (w2 - w1) / 2), abs(dx - (w2 - w1) / 2),
                    abs(dy + (h2 - h1) / 2), abs(dy - (h2 - h1) / 2))  # fmt: skip
        L = (
            float(length)
            if length is not None
            else max(6 * IN, reach / math.tan(math.radians(15)))
        )
        self.length = L
        self.slope = math.degrees(math.atan2(reach, L))
        g.loft_sections(
            self,
            [((0, 0, 0), (0, 0, 1), (1, 0, 0), "rect", (w1 + 2 * t, h1 + 2 * t)),
             ((0, 0, L), (0, 0, 1), (1, 0, 0), "rect", (w2 + 2 * t, h2 + 2 * t, dx, dy))],
        )  # fmt: skip
        g.loft_sections(
            self,
            [((0, 0, 0), (0, 0, 1), (1, 0, 0), "rect", (w1, h1)),
             ((0, 0, L), (0, 0, 1), (1, 0, 0), "rect", (w2, h2, dx, dy))],
            cut=True,
        )  # fmt: skip
        vo = g.prismatoid((w1 + 2 * t) * (h1 + 2 * t), ((w1 + w2) / 2 + 2 * t) * ((h1 + h2) / 2 + 2 * t),
                          (w2 + 2 * t) * (h2 + 2 * t), L)  # fmt: skip
        vi = g.prismatoid(w1 * h1, (w1 + w2) / 2 * (h1 + h2) / 2, w2 * h2, L)
        fl = self._flange((0, 0, 0), (0, 0, -1), w1, h1, (1, 0, 0))
        fl += self._flange((dx, dy, L), (0, 0, 1), w2, h2, (1, 0, 0))
        self.solid_volume = vo - vi + fl
        self.sheet_area = (
            _trapezoid_faces(w1 + t, h1 + t, w2 + t, h2 + t, dx, dy, L) + fl / t
        )
        self._ends(
            (0, 0, 0),
            (0, 0, -1),
            (1, 0, 0),
            (dx, dy, L),
            (0, 0, 1),
            (1, 0, 0),
            w1,
            h1,
            w2,
            h2,
        )
        self.paint(COLORS["galvanized"])

    def __checks__(self):
        out = list(super().__checks__())
        if self.slope > self.SLOPE_WARN + 1e-9:
            out.append(
                issue(
                    "info",
                    "hvac.transition_slope",
                    f"{self.describe()}: side slope {self.slope:.0f} deg > {self.SLOPE_WARN:g} deg "
                    "(steep transitions separate the flow; SMACNA Fig. 4-7 slopes)",
                    fix="lengthen the transition",
                )
            )
        return out

    def describe(self) -> str:
        off = " offset" if any(abs(c) > 1e-6 for c in self.offset) else ""
        return (
            f"Transition{off} {rect_label(self.width, self.height)} -> "
            f"{rect_label(self.width2, self.height2)} {self.joint} {self.gauge_label()}"
        )


@part(
    category="HVAC/Rectangular fittings",
    name="Rectangular offset",
    standard="SMACNA HVAC DCS Fig. 4-7 (offsets)",
    description="Angled rectangular offset (same size both ends), a true ruled loft.",
    configurations={
        "20x10 offset 6 in up": dict(width=20, height=10, offset=6, direction="y"),
        "20x10 offset 8 in side": dict(
            width=20, height=10, offset=8, direction="x", length=610
        ),
    },
    example={"width": 20, "height": 10, "offset": 6, "direction": "y"},
)
class RectOffset(RectTransition):
    """Offset: :class:`RectTransition` with equal ends moved ``offset``
    along X or Y.

    Args:
        width, height: inside size.
        offset: centre offset (``units``).
        direction: x or y.
        length: length (mm; default 15 deg slope, min 6 in).
        units, pressure, joint, gauge: as :class:`RectDuct`.
    """

    def __init__(
        self,
        width: Num(min=3, max=2400, step=1) = 20,
        height: Num(min=3, max=2400, step=1) = 10,
        offset: float = 6.0,
        direction: OneOf[["x", "y"]] = "y",
        length: Optional[float] = None,
        units: OneOf[["in", "mm"]] = "in",
        pressure: OneOf[[0.5, 1.0, 2.0]] = 1.0,
        joint: OneOf[list(JOINTS)] = "TDC",
        gauge: Optional[int] = None,
    ):
        if direction not in ("x", "y"):
            raise DuctError(f"RectOffset: direction {direction!r}; choose x or y")
        super().__init__(
            width, height, width, height, length,
            offset if direction == "x" else 0.0, offset if direction == "y" else 0.0,
            units, pressure, joint, gauge,
        )  # fmt: skip


def _rect_point(w: float, h: float, s: float) -> Tuple[float, float]:
    """Point at normalised arc length ``s`` round a W x H rectangle,
    starting at (+W/2, 0), counter-clockwise."""
    per = 2 * (w + h)
    d = (s % 1.0) * per
    segs = [
        ((w / 2, 0.0), (0.0, 1.0), h / 2),
        ((w / 2, h / 2), (-1.0, 0.0), w),
        ((-w / 2, h / 2), (0.0, -1.0), h),
        ((-w / 2, -h / 2), (1.0, 0.0), w),
        ((w / 2, -h / 2), (0.0, 1.0), h / 2),
    ]
    for (x0, y0), (ux, uy), ln in segs:
        if d <= ln + 1e-12:
            return (x0 + ux * d, y0 + uy * d)
        d -= ln
    return (w / 2, 0.0)


def rect_to_round_mid_area(w: float, h: float, r: float, n: int = 720) -> float:
    pts = []
    for i in range(n):
        s = i / n
        px, py = _rect_point(w, h, s)
        cx, cy = r * math.cos(2 * math.pi * s), r * math.sin(2 * math.pi * s)
        pts.append(((px + cx) / 2, (py + cy) / 2))
    return _poly_area(pts)


@part(
    category="HVAC/Rectangular fittings",
    name="Round-to-rectangular transition",
    standard="SMACNA HVAC DCS Fig. 4-7 (square-to-round)",
    description="Rectangular-to-round transition as a true ruled loft, hollow, flanged rect end and male round collar.",
    configurations={
        "24x12 -> 12 in": dict(width=24, height=12, size="12 in"),
        "16x16 -> 14 in": dict(width=16, height=16, size="14 in"),
        "500x300 -> 315 mm": dict(width=500, height=300, units="mm", size="315 mm"),
    },
    example={"width": 24, "height": 12, "size": "12 in"},
)
class RoundToRect(RectPart):
    """Rect end ``end_a`` at z=0 (W x H), round male ``end_b`` above z=length.

    Args:
        width, height: rectangular inside size.
        size: round size.
        length: loft length (mm; default 15 deg slope, min 6 in).
        units, pressure, joint, gauge: as :class:`RectDuct` (the heavier of
            the rect and round gauges is used).

    Estimated: volume and sheet area use the prismatoid rule with an
    arc-length point correspondence (the kernel's loft pairing may differ
    slightly).
    """

    def __init__(
        self,
        width: Num(min=3, max=2400, step=1) = 24,
        height: Num(min=3, max=2400, step=1) = 12,
        size: OneOf[ROUND_SIZES] = "12 in",
        length: Optional[float] = None,
        units: OneOf[["in", "mm"]] = "in",
        pressure: OneOf[[0.5, 1.0, 2.0]] = 1.0,
        joint: OneOf[list(JOINTS)] = "TDC",
        gauge: Optional[int] = None,
    ):
        sz = round_size(size)
        w, h = self._rect(width, height, units, pressure, gauge, joint, "SMACNA HVAC DCS Fig. 4-7",
                          extra=["loft volume / area by prismatoid with arc-length pairing"])  # fmt: skip
        if sz.system == "imperial":
            gr = round_gauge(sz.d_in, float(pressure), "longitudinal")
            if gr < self.gauge:
                self.gauge = gr
                self.wall, self.mass_per_area = wall_for(gr, None)
        t = self.wall
        r = sz.d / 2
        self.size = sz
        reach = max(abs(w / 2 - r), abs(h / 2 - r))
        L = (
            float(length)
            if length is not None
            else max(6 * IN, reach / math.tan(math.radians(15)))
        )
        self.length = L
        g.loft_sections(
            self,
            [((0, 0, 0), (0, 0, 1), (1, 0, 0), "rect", (w + 2 * t, h + 2 * t)),
             ((0, 0, L), (0, 0, 1), (1, 0, 0), "circle", (r,))],
        )  # fmt: skip
        g.loft_sections(
            self,
            [((0, 0, -0.0), (0, 0, 1), (1, 0, 0), "rect", (w, h)),
             ((0, 0, L), (0, 0, 1), (1, 0, 0), "circle", (r - t,))],
            cut=True,
        )  # fmt: skip
        vo = g.prismatoid((w + 2 * t) * (h + 2 * t), rect_to_round_mid_area(w + 2 * t, h + 2 * t, r),
                          math.pi * r * r, L)  # fmt: skip
        vi = g.prismatoid(
            w * h, rect_to_round_mid_area(w, h, r - t), math.pi * (r - t) ** 2, L
        )
        fl = self._flange((0, 0, 0), (0, 0, -1), w, h, (1, 0, 0))
        body = vo - vi
        # male round collar: bead + slip
        s = sz.slip
        prof = [(r - t, 0.0), (r + BEAD_HEIGHT, 0.0), (r + BEAD_HEIGHT, BEAD_WIDTH), (r, BEAD_WIDTH),
                (r, BEAD_WIDTH + s), (r - t, BEAD_WIDTH + s)]  # fmt: skip
        g.revolve_about_axis(self, (0, 0, L), (0, 0, 1), (1, 0, 0), prof)
        coll = g.revolved_polygon_volume(prof)
        self.solid_volume = body + fl + coll
        self.sheet_area = (body + fl) / t + g.tube_volume(
            sz.d - 2 * t, t, BEAD_WIDTH + s
        ) / t
        self._rect_end("end_a", (0, 0, 0), (0, 0, -1), w, h, joint, (1, 0, 0))
        self._round_end(
            "end_b", (0, 0, L + BEAD_WIDTH), (0, 0, 1), sz, "male", (1, 0, 0)
        )
        self.paint(COLORS["galvanized"])

    def describe(self) -> str:
        return f"Rect-to-round {rect_label(self.width, self.height)} -> {self.size.label} {self.joint} {self.gauge_label()}"


@part(
    category="HVAC/Rectangular fittings",
    name="Rectangular end cap",
    standard="SMACNA HVAC DCS (end closures)",
    description="Closed end for a rectangular duct: 2 in stub, end plate and matching joint.",
    configurations={
        "24 x 12 TDC cap": dict(width=24, height=12),
        "12 x 8 S-drive cap": dict(width=12, height=8, joint="S-drive"),
    },
    example={"width": 24, "height": 12},
)
class RectEndCap(RectPart):
    """End cap: open ``end_a`` at z=0 (+Z = -Z), closed plate at z = 2 in.

    Args:
        width, height, units, pressure, joint, gauge: as :class:`RectDuct`.
    """

    def __init__(
        self,
        width: Num(min=3, max=2400, step=1) = 24,
        height: Num(min=3, max=2400, step=1) = 12,
        units: OneOf[["in", "mm"]] = "in",
        pressure: OneOf[[0.5, 1.0, 2.0]] = 1.0,
        joint: OneOf[list(JOINTS)] = "TDC",
        gauge: Optional[int] = None,
    ):
        w, h = self._rect(width, height, units, pressure, gauge, joint, "SMACNA HVAC DCS",
                          extra=["stub length 2 in"])  # fmt: skip
        t = self.wall
        c = 2.0 * IN
        g.prism_along(
            self,
            (0, 0, 0),
            (0, 0, 1),
            g.rect_loop(w + 2 * t, h + 2 * t),
            c + t,
            x_hint=(1, 0, 0),
        )
        g.prism_along(
            self,
            (0, 0, -1),
            (0, 0, 1),
            g.rect_loop(w, h),
            c + 1,
            x_hint=(1, 0, 0),
            cut=True,
        )
        body = g.rect_tube_volume(w, h, t, c) + (w + 2 * t) * (h + 2 * t) * t
        fl = self._flange((0, 0, 0), (0, 0, -1), w, h, (1, 0, 0))
        self.solid_volume = body + fl
        self.sheet_area = self.solid_volume / t
        self._rect_end("end_a", (0, 0, 0), (0, 0, -1), w, h, joint, (1, 0, 0))
        self.paint(COLORS["galvanized"])

    def describe(self) -> str:
        return f"Rect end cap {rect_label(self.width, self.height)} {self.joint} {self.gauge_label()}"
