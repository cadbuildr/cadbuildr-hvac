"""Round duct fittings: gored and smooth elbows, tees (straight / conical),
45-degree laterals, concentric / eccentric reducers, spin-in and conical
take-offs, end caps and couplings.

Every fitting is hollow sheet metal: body OD = nominal size (so a male end
slips into the duct's nominal ID), wall = the SMACNA longitudinal-seam
gauge for its size and pressure (SMACNA HVAC DCS 3rd ed. Table 3-5 / 3-6;
"fittings shall be of wall thickness not less than that specified for
longitudinal seam pipe", ECCO *Spiral Pipe and Fittings* rev. W-4b
p. D1-4). Every end is ``male``: a collar of the slip length (2 in
imperial, ECCO p. D1-3 / SMACNA Fig. 3-1 RT-1; EN 1506 Table 2 overlap
metric) beyond a rolled stop bead; the end anchor is on the bead face (the
shoulder) so the mating duct's face lands there.

Frames: ``end_a`` at the origin side, body along +Z; every end anchor's +Z
points out of the end and +X toward the bend centre (elbows) or the branch
(tees, laterals).

Estimated (no public table; typical catalogue proportions): stop bead
3 mm high x 4 mm wide; tee run length = branch OD + 2 in, branch height =
run radius + 2 in; lateral clearances 1 in past the branch footprint;
reducer cone half-angle 30 deg (min 2 in long); spin-in collar 1 in clear
above a 1 in flange; conical take-off base 2 in over the branch size.
"""

from __future__ import annotations

import math
from typing import ClassVar, Optional

from cadbuildr.foundation.library import Num, OneOf, part

from . import _geom as g
from ._base import COLORS, HvacPart
from .errors import NonStandardFitting
from .round import round_construction
from .tables.gauges import gauge_thickness_mm
from .tables.sizes import (
    BEAD_HEIGHT,
    COUPLING_IN,
    IN,
    ROUND_SIZES,
    RoundSize,
    gore_count,
    round_size,
)

__all__ = [
    "Coupling",
    "EndCap",
    "Lateral",
    "Reducer",
    "RoundElbow",
    "SpinInTakeoff",
    "Tee",
    "elbow_take",
]

BEAD_WIDTH = 4.0
ESTIMATED = "stop bead 3 x 4 mm and body proportions (see module docstring)"


class RoundFitting(HvacPart):
    """Shared setup and the male-end collar."""

    def _fit(self, size, pressure: float, gauge: Optional[int], standard: str):
        sz = round_size(size)
        gauge, wall, std = round_construction(
            sz, "spiral", float(pressure), gauge, fitting=True
        )
        self._setup(
            standard=f"{standard}; gauge {std}",
            gauge=gauge,
            wall=wall,
            estimated=[ESTIMATED],
        )
        self.pressure = float(pressure)
        self._collar_volume = 0.0
        return sz

    def _male(self, name, base, axis_out, size: RoundSize, x_axis=None):
        """A male end at ``base`` pointing ``axis_out``: bead then slip
        collar. Anchors ``name`` on the bead face (shoulder)."""
        t = self.wall
        r = size.d / 2.0
        s = size.slip
        bw = BEAD_WIDTH
        prof = [
            (r - t, 0.0), (r + BEAD_HEIGHT, 0.0), (r + BEAD_HEIGHT, bw), (r, bw),
            (r, bw + s), (r - t, bw + s),
        ]  # fmt: skip
        radial = x_axis if x_axis is not None else g.any_perpendicular(axis_out)
        g.revolve_about_axis(self, base, axis_out, radial, prof)
        vol = g.revolved_polygon_volume(prof)
        self.solid_volume += vol
        self._collar_volume += g.tube_volume(size.d - 2 * t, t, bw + s)
        shoulder = g.add(base, g.scale(g.unit(axis_out), bw))
        self._round_end(name, shoulder, axis_out, size, "male", x_axis)
        return shoulder

    def _finish_area(self, body_volume: float):
        self.sheet_area = (body_volume + self._collar_volume) / self.wall


def elbow_take(size: RoundSize, angle: float, radius: float) -> float:
    """Corner-to-shoulder length of a round elbow: R tan(angle/2) + bead."""
    return radius * math.tan(math.radians(angle) / 2.0) + BEAD_WIDTH


@part(
    category="HVAC/Round fittings",
    name="Round elbow",
    standard="SMACNA HVAC DCS Fig. 3-4 (R = 1.5 D, gore count); EN 1506 Table 3",
    description="Gored (mitred) or smooth (stamped) round elbow, hollow, male slip ends.",
    configurations={
        "8 in 90 gored 5-piece": dict(size="8 in", angle=90),
        "8 in 45 gored": dict(size="8 in", angle=45),
        "10 in 90 smooth": dict(size="10 in", angle=90, kind="smooth"),
        "14 in 60 gored R=1.0D": dict(size="14 in", angle=60, radius_ratio=1.0),
        "200 mm 90 pressed": dict(size="200 mm", angle=90, kind="smooth"),
    },
    example={"size": "8 in", "angle": 90},
)
class RoundElbow(RoundFitting):
    """Round elbow: inlet shoulder ``end_a`` at (0, 0, -bead) along +Z,
    bending toward +X about a centre at (R, 0, 0).

    Args:
        size: nominal size.
        angle: turn (deg). Gored: 5-90; smooth (stamped / pressed): 45 or 90
            imperial up to 12 in (ECCO "4-12 in stamped"), 15/30/45/90 metric
            up to 315 mm (EN 1506 5.3.2).
        kind: gored (mitred gores) or smooth.
        radius_ratio: centreline radius / D (default 1.5 imperial per
            SMACNA; metric default EN 1506 Table 3, rm = d, 100 mm to d 100).
        gores: number of pieces (default SMACNA Fig. 3-4 by R/D and angle).
        pressure: design static pressure, in. wg.
        gauge: heavier gauge than the SMACNA minimum.
    """

    def __init__(
        self,
        size: OneOf[ROUND_SIZES] = "8 in",
        angle: Num(min=5, max=90, step=5) = 90.0,
        kind: OneOf[["gored", "smooth"]] = "gored",
        radius_ratio: Optional[float] = None,
        gores: Optional[int] = None,
        pressure: Num(min=-10, max=10, step=0.5) = 2.0,
        gauge: Optional[int] = None,
    ):
        sz = self._fit(size, pressure, gauge, "SMACNA HVAC DCS Fig. 3-4 / EN 1506")
        angle = float(angle)
        if not (5.0 - 1e-9 <= angle <= 90.0 + 1e-9):
            raise NonStandardFitting(
                f"RoundElbow: angle {angle:g}; make 5-90 deg turns"
            )
        if kind not in ("gored", "smooth"):
            raise NonStandardFitting(
                f"RoundElbow: kind {kind!r}; choose gored or smooth"
            )
        if kind == "smooth":
            allowed = (
                (45.0, 90.0) if sz.system == "imperial" else (15.0, 30.0, 45.0, 90.0)
            )
            limit = 12 * IN if sz.system == "imperial" else 315.0
            if angle not in allowed or sz.d > limit + 1e-6:
                raise NonStandardFitting(
                    f"RoundElbow: smooth (stamped) elbows come in {allowed} deg up to "
                    f"{limit:g} mm; use kind='gored' for {sz.label} {angle:g} deg"
                )
        R = (radius_ratio * sz.d) if radius_ratio is not None else sz.default_radius
        if R < 0.5 * sz.d + 1.0:
            raise NonStandardFitting(
                f"RoundElbow: centreline radius {R:.0f} mm is inside the duct; R/D >= 0.6"
            )
        self.size, self.angle, self.kind, self.radius = sz, angle, kind, R
        self.radius_ratio = R / sz.d
        t = self.wall
        ro, ri = sz.d / 2.0, sz.d / 2.0 - t
        th = math.radians(angle)
        C = (R, 0.0, 0.0)

        def P(phi):
            return g.add(C, (-R * math.cos(phi), 0.0, R * math.sin(phi)))

        def T(phi):
            return (math.sin(phi), 0.0, math.cos(phi))

        def U(phi):
            return (-math.cos(phi), 0.0, math.sin(phi))

        if kind == "smooth":
            self.gores = None
            g.revolve_about_axis(
                self, C, (0, 1, 0), (-1, 0, 0), g.disk(R, 0.0, ro), angle=angle
            )
            g.revolve_about_axis(
                self,
                C,
                (0, 1, 0),
                (-1, 0, 0),
                g.disk(R, 0.0, ri),
                angle=angle,
                cut=True,
            )
            self.centerline_length = R * th
        else:
            n = (
                int(gores)
                if gores is not None
                else gore_count(angle, self.radius_ratio)
            )
            if n < 2:
                raise NonStandardFitting(
                    "RoundElbow: a gored elbow has at least 2 pieces"
                )
            self.gores = n
            al = th / (n - 1)
            k = 1.0 / math.cos(al / 2.0)
            secs_o = [(P(0.0), T(0.0), U(0.0), "circle", (ro,))]
            secs_i = [(P(0.0), T(0.0), U(0.0), "circle", (ri,))]
            for j in range(n - 1):
                psi = (j + 0.5) * al
                at = g.add(C, g.scale(U(psi), R * k))
                secs_o.append((at, T(psi), U(psi), "ellipse", (ro * k, ro)))
                secs_i.append((at, T(psi), U(psi), "ellipse", (ri * k, ri)))
            secs_o.append((P(th), T(th), U(th), "circle", (ro,)))
            secs_i.append((P(th), T(th), U(th), "circle", (ri,)))
            for a, b in zip(secs_o, secs_o[1:]):
                g.loft_sections(self, [a, b])
            for a, b in zip(secs_i, secs_i[1:]):
                g.loft_sections(self, [a, b], cut=True)
            self.centerline_length = 2.0 * (n - 1) * R * math.tan(al / 2.0)
        body = g.annulus(2 * ro, 2 * ri) * self.centerline_length
        self.solid_volume = body
        self._male("end_a", (0, 0, 0), (0, 0, -1), sz, (1, 0, 0))
        xb = (math.cos(th), 0.0, -math.sin(th))
        self._male("end_b", P(th), T(th), sz, xb)
        self._finish_area(body)
        self.take = elbow_take(sz, angle, R)
        self.paint(COLORS["galvanized"])

    @property
    def arc_length(self) -> float:
        """Smooth-bend centreline R * angle (the gored polygon is longer)."""
        return self.radius * math.radians(self.angle)

    def describe(self) -> str:
        what = f"{self.gores}-piece gored" if self.gores else "smooth"
        return f"Elbow {self.size.label} {self.angle:g} deg {what} R/D {self.radius_ratio:.2g} {self.gauge_label()}"


def _branch_size(run: RoundSize, branch) -> RoundSize:
    b = run if branch is None else round_size(branch)
    if b.system != run.system:
        raise NonStandardFitting(
            "branch and run sizes must be both imperial or both metric"
        )
    if b.d > run.d + 1e-6:
        raise NonStandardFitting(
            f"branch {b.label} is larger than the run {run.label}; turn the fitting round"
        )
    return b


@part(
    category="HVAC/Round fittings",
    name="Round tee",
    standard="SMACNA HVAC DCS Fig. 3-5 (90 deg tee, conical tee)",
    description="Straight or conical 90-degree tee, hollow run and branch, male slip ends.",
    configurations={
        "10 x 6 in tee": dict(size="10 in", branch="6 in"),
        "12 x 8 in conical tee": dict(size="12 in", branch="8 in", conical=True),
        "8 in equal tee": dict(size="8 in"),
        "315 x 200 mm tee": dict(size="315 mm", branch="200 mm"),
    },
    example={"size": "10 in", "branch": "6 in"},
)
class Tee(RoundFitting):
    """90-degree tee: run along Z (shoulders ``end_a`` z<0, ``end_b`` z>0),
    branch along +X (``branch``).

    Args:
        size: run size.
        branch: branch size (default = run).
        conical: conical (bellmouth) branch, base 2 in over the branch size.
        pressure: design static pressure, in. wg.
        gauge: heavier gauge.
    """

    def __init__(
        self,
        size: OneOf[ROUND_SIZES] = "10 in",
        branch: Optional[str] = "6 in",
        conical: bool = False,
        pressure: Num(min=-10, max=10, step=0.5) = 2.0,
        gauge: Optional[int] = None,
    ):
        run = self._fit(size, pressure, gauge, "SMACNA HVAC DCS Fig. 3-5")
        br = _branch_size(run, branch)
        self.size, self.branch_size, self.conical = run, br, bool(conical)
        t = self.wall
        a, ai = run.d / 2, run.d / 2 - t
        b, bi = br.d / 2, br.d / 2 - t
        Lh = br.d / 2 + 1.0 * IN
        H = a + 2.0 * IN
        rc = min(a - 1.0, b + 1.0 * IN) if conical else b
        hc = 1.0 * IN if conical and rc > b else 0.0
        x1 = a
        outer = [(0.0, 0.0), (rc, 0.0), (rc, x1), (b, x1 + hc), (b, H), (0.0, H)]
        inner = [
            (0.0, -1.0),
            (rc - t, -1.0),
            (rc - t, x1),
            (bi, x1 + hc),
            (bi, H + 1),
            (0.0, H + 1),
        ]
        if not hc:
            outer = [(0.0, 0.0), (b, 0.0), (b, H), (0.0, H)]
            inner = [(0.0, -1.0), (bi, -1.0), (bi, H + 1), (0.0, H + 1)]
        self.half_run, self.branch_height = Lh, H
        g.cylinder_along(self, (0, 0, -Lh), (0, 0, 1), a, 2 * Lh)
        g.revolve_about_axis(self, (0, 0, 0), (1, 0, 0), (0, 0, 1), outer)
        g.cylinder_along(self, (0, 0, -Lh - 1), (0, 0, 1), ai, 2 * Lh + 2, cut=True)
        g.revolve_about_axis(self, (0, 0, 0), (1, 0, 0), (0, 0, 1), inner, cut=True)
        clean = [(0.0, 0.0)] + [(r, max(z, 0.0)) for r, z in inner[1:-2]]
        inner_vol = g.revolved_polygon_volume(clean + [(bi, H), (0.0, H)])
        body = (
            g.annulus(2 * a, 2 * ai) * 2 * Lh
            + g.revolved_polygon_volume(outer)
            - g.intersecting_cylinders(a, rc)
            - (inner_vol - g.intersecting_cylinders(ai, rc - t))
        )
        self.solid_volume = body
        self._male("end_a", (0, 0, -Lh), (0, 0, -1), run, (1, 0, 0))
        self._male("end_b", (0, 0, Lh), (0, 0, 1), run, (1, 0, 0))
        self._male("branch", (H, 0, 0), (1, 0, 0), br, (0, 0, 1))
        self._finish_area(body)
        self.estimated.append(
            "branch crotch modelled as intersecting cylinders / cone (no "
            "seam lap or weld bead)"
        )
        self.paint(COLORS["galvanized"])

    def describe(self) -> str:
        kind = "Conical tee" if self.conical else "Tee"
        return (
            f"{kind} {self.size.label} x {self.branch_size.label} {self.gauge_label()}"
        )


@part(
    category="HVAC/Round fittings",
    name="Round lateral (45-degree wye)",
    standard="SMACNA HVAC DCS Fig. 3-5 (45 deg lateral)",
    description="45-degree lateral (wye branch), hollow, male slip ends.",
    configurations={
        "10 x 6 in lateral": dict(size="10 in", branch="6 in"),
        "8 in equal lateral": dict(size="8 in"),
    },
    example={"size": "10 in", "branch": "6 in"},
)
class Lateral(RoundFitting):
    """45-degree lateral: run along Z, branch leaning downstream along
    (sin 45, 0, cos 45) from the run axis at the origin.

    Args:
        size: run size.
        branch: branch size (default = run).
        pressure: design static pressure, in. wg.
        gauge: heavier gauge.
    """

    ANGLE: ClassVar[float] = 45.0

    def __init__(
        self,
        size: OneOf[ROUND_SIZES] = "10 in",
        branch: Optional[str] = "6 in",
        pressure: Num(min=-10, max=10, step=0.5) = 2.0,
        gauge: Optional[int] = None,
    ):
        run = self._fit(size, pressure, gauge, "SMACNA HVAC DCS Fig. 3-5")
        br = _branch_size(run, branch)
        self.size, self.branch_size = run, br
        t = self.wall
        a, ai = run.d / 2, run.d / 2 - t
        b, bi = br.d / 2, br.d / 2 - t
        be = math.radians(self.ANGLE)
        sb, cb = math.sin(be), math.cos(be)
        axis = (sb, 0.0, cb)
        z_up = b * sb + 1.0 * IN
        z_dn = (a + b * cb) / math.tan(be) + b * sb + 1.0 * IN
        Hb = (a + b * cb) / sb + 1.0 * IN
        self.z_up, self.z_down, self.branch_length = z_up, z_dn, Hb
        g.cylinder_along(self, (0, 0, -z_up), (0, 0, 1), a, z_up + z_dn)
        g.cylinder_along(self, (0, 0, 0), axis, b, Hb)
        g.cylinder_along(
            self, (0, 0, -z_up - 1), (0, 0, 1), ai, z_up + z_dn + 2, cut=True
        )
        g.cylinder_along(self, (0, 0, 0), axis, bi, Hb + 1, cut=True)
        body = (
            g.annulus(2 * a, 2 * ai) * (z_up + z_dn)
            + (math.pi * b * b * Hb - g.intersecting_cylinders(a, b) / sb)
            - (math.pi * bi * bi * Hb - g.intersecting_cylinders(ai, bi) / sb)
        )
        self.solid_volume = body
        self._male("end_a", (0, 0, -z_up), (0, 0, -1), run, (1, 0, 0))
        self._male("end_b", (0, 0, z_dn), (0, 0, 1), run, (1, 0, 0))
        self._male("branch", g.scale(axis, Hb), axis, br, (cb, 0.0, -sb))
        self._finish_area(body)
        self.paint(COLORS["galvanized"])

    def describe(self) -> str:
        return f"Lateral 45 {self.size.label} x {self.branch_size.label} {self.gauge_label()}"


@part(
    category="HVAC/Round fittings",
    name="Round reducer",
    standard="SMACNA HVAC DCS Fig. 3-6 (concentric / eccentric)",
    description="Concentric or eccentric round reducer, hollow cone, male slip ends.",
    configurations={
        "12 x 8 in concentric": dict(size="12 in", small="8 in"),
        "14 x 10 in eccentric": dict(size="14 in", small="10 in", eccentric=True),
        "400 x 250 mm": dict(size="400 mm", small="250 mm"),
    },
    example={"size": "12 in", "small": "8 in"},
)
class Reducer(RoundFitting):
    """Reducer: large shoulder ``end_a`` below z=0, small ``end_b`` above
    z=length. Eccentric keeps the -Y side flat (turn with ``roll=180``).

    Args:
        size: large end.
        small: small end.
        eccentric: flat on one side.
        pressure: design static pressure, in. wg (gauge from the large end).
        gauge: heavier gauge.
    """

    HALF_ANGLE: ClassVar[float] = 30.0

    def __init__(
        self,
        size: OneOf[ROUND_SIZES] = "12 in",
        small: str = "8 in",
        eccentric: bool = False,
        pressure: Num(min=-10, max=10, step=0.5) = 2.0,
        gauge: Optional[int] = None,
    ):
        big = self._fit(size, pressure, gauge, "SMACNA HVAC DCS Fig. 3-6")
        sm = round_size(small)
        if sm.system != big.system or sm.d >= big.d - 1e-6:
            raise NonStandardFitting(
                f"Reducer: small end {sm.label} must be smaller than {big.label}, same series"
            )
        self.size, self.small, self.eccentric = big, sm, bool(eccentric)
        t = self.wall
        R1, R2 = big.d / 2, sm.d / 2
        Lc = max(2.0 * IN, (R1 - R2) / math.tan(math.radians(self.HALF_ANGLE)))
        self.length = Lc
        off = (R1 - R2) if eccentric else 0.0
        self.offset = off
        if not eccentric:
            prof = [(R1 - t, 0.0), (R1, 0.0), (R2, Lc), (R2 - t, Lc)]
            g.revolve_z(self, prof)
            body = g.revolved_polygon_volume(prof)
        else:
            g.loft_sections(
                self,
                [((0, 0, 0), (0, 0, 1), (1, 0, 0), "circle", (R1, 0.0, 0.0)),
                 ((0, 0, Lc), (0, 0, 1), (1, 0, 0), "circle", (R2, 0.0, -off))],
            )  # fmt: skip
            g.loft_sections(
                self,
                [((0, 0, 0), (0, 0, 1), (1, 0, 0), "circle", (R1 - t, 0.0, 0.0)),
                 ((0, 0, Lc), (0, 0, 1), (1, 0, 0), "circle", (R2 - t, 0.0, -off))],
                cut=True,
            )  # fmt: skip
            body = g.frustum_volume(R1, R2, Lc) - g.frustum_volume(R1 - t, R2 - t, Lc)
        self.solid_volume = body
        self._male("end_a", (0, 0, 0), (0, 0, -1), big, (0, -1, 0))
        self._male("end_b", (0, -off, Lc), (0, 0, 1), sm, (0, -1, 0))
        self._finish_area(body)
        self.paint(COLORS["galvanized"])

    def describe(self) -> str:
        kind = "eccentric" if self.eccentric else "concentric"
        return f"Reducer {kind} {self.size.label} x {self.small.label} {self.gauge_label()}"


@part(
    category="HVAC/Round fittings",
    name="Spin-in take-off",
    standard="SMACNA HVAC DCS Fig. 4-6 (branch connections)",
    description="Straight spin-in or conical take-off collar for a duct wall opening, optional volume damper.",
    configurations={
        "6 in spin-in": dict(size="6 in"),
        "8 in spin-in with damper": dict(size="8 in", damper=True),
        "8 in conical": dict(size="8 in", conical=True),
        "160 mm spin-in": dict(size="160 mm"),
    },
    example={"size": "8 in", "damper": True},
)
class SpinInTakeoff(RoundFitting):
    """Take-off collar: base ``base`` (TapCollar, +Z into the duct) at z=0,
    collar along +Z, male ``end`` at the top.

    Args:
        size: branch size.
        conical: conical (bellmouth) base, 2 in over the branch size.
        damper: integral butterfly volume damper (blade, axle, quadrant).
        pressure: design static pressure, in. wg.
        gauge: heavier gauge.
    """

    FLANGE: ClassVar[float] = 1.0 * IN

    def __init__(
        self,
        size: OneOf[ROUND_SIZES] = "8 in",
        conical: bool = False,
        damper: bool = False,
        pressure: Num(min=-10, max=10, step=0.5) = 2.0,
        gauge: Optional[int] = None,
    ):
        sz = self._fit(size, pressure, gauge, "SMACNA HVAC DCS Fig. 4-6")
        self.size, self.conical, self.damper = sz, bool(conical), bool(damper)
        t = self.wall
        r = sz.d / 2
        hc = 1.0 * IN if conical else 0.0
        rb = r + 1.0 * IN if conical else r
        H = hc + 1.0 * IN + (2.0 * IN if damper else 0.0)
        self.opening = 2 * rb
        flange = [
            (rb - t, 0.0),
            (rb + self.FLANGE, 0.0),
            (rb + self.FLANGE, t),
            (rb - t, t),
        ]
        g.revolve_z(self, flange)
        body = g.revolved_polygon_volume(flange)
        if conical:
            cone = [(rb - t, t), (rb, t), (r, hc), (r - t, hc)]
            g.revolve_z(self, cone)
            body += g.revolved_polygon_volume(cone)
        z0 = max(hc, t)
        coll = [(r - t, z0), (r, z0), (r, H), (r - t, H)]
        g.revolve_z(self, coll)
        body += g.revolved_polygon_volume(coll)
        self.solid_volume = body
        area = body / t
        if damper:
            zb = hc + 1.0 * IN + 1.0 * IN
            blade_t = gauge_thickness_mm(22)  # Estimated: 22 ga blade
            g.cylinder_along(
                self, (0, -blade_t / 2, zb), (0, 1, 0), r - t - 1.0, blade_t
            )
            g.cylinder_along(self, (-r - 25.0, 0, zb), (1, 0, 0), 4.0, 2 * r + 50.0)
            blade = math.pi * (r - t - 1.0) ** 2 * blade_t
            axle = math.pi * 16.0 * (2 * r + 50.0)
            self.solid_volume += blade + axle
            area += 2 * math.pi * (r - t - 1.0) ** 2
            self.estimated.append(
                "damper blade 22 ga, 8 mm axle, quadrant not modelled"
            )
        self.height = H
        self._collar("base", (0, 0, 0), (0, 0, -1), self.opening, (1, 0, 0))
        self._male("end", (0, 0, H), (0, 0, 1), sz, (1, 0, 0))
        self.sheet_area = area + self._collar_volume / t
        self.paint(COLORS["galvanized"])

    def describe(self) -> str:
        kind = "Conical take-off" if self.conical else "Spin-in"
        return f"{kind} {self.size.label}{' with damper' if self.damper else ''} {self.gauge_label()}"


@part(
    category="HVAC/Round fittings",
    name="End cap",
    standard="SMACNA HVAC DCS Fig. 3-1 (slip joint)",
    description="Male end cap that closes a round duct end.",
    configurations={"8 in cap": dict(size="8 in"), "250 mm cap": dict(size="250 mm")},
    example={"size": "8 in"},
)
class EndCap(RoundFitting):
    """End cap: male collar into the duct (``end_a``, +Z = -Z), closed disk
    at z in [0, t] with a stop lip.

    Args:
        size: nominal size.
        pressure: design static pressure, in. wg.
    """

    def __init__(
        self,
        size: OneOf[ROUND_SIZES] = "8 in",
        pressure: Num(min=-10, max=10, step=0.5) = 2.0,
    ):
        sz = self._fit(size, pressure, None, "SMACNA HVAC DCS Fig. 3-1")
        self.size = sz
        t = self.wall
        r = sz.d / 2
        s = sz.slip
        prof = [(0.0, 0.0), (r + BEAD_HEIGHT, 0.0), (r + BEAD_HEIGHT, t), (0.0, t)]
        g.revolve_z(self, prof)
        coll = [(r - t, -s), (r, -s), (r, 0.0), (r - t, 0.0)]
        g.revolve_z(self, coll)
        self.solid_volume = g.revolved_polygon_volume(prof) + g.revolved_polygon_volume(
            coll
        )
        self.sheet_area = self.solid_volume / t
        self._round_end("end_a", (0, 0, 0), (0, 0, -1), sz, "male", (1, 0, 0))
        self.paint(COLORS["galvanized"])

    def describe(self) -> str:
        return f"End cap {self.size.label} {self.gauge_label()}"


@part(
    category="HVAC/Round fittings",
    name="Coupling",
    standard="ECCO spiral pipe couplings (4-1/4 in); EN 1506 Table 2",
    description="Male-male slip coupling with a centre stop bead, joins two spiral ducts.",
    configurations={
        "8 in coupling": dict(size="8 in"),
        "315 mm coupling": dict(size="315 mm"),
    },
    example={"size": "8 in"},
)
class Coupling(RoundFitting):
    """Coupling along Z centred on the origin: ``end_a`` (z<0) and ``end_b``
    (z>0) on the bead faces.

    Args:
        size: nominal size.
        pressure: design static pressure, in. wg.
    """

    def __init__(
        self,
        size: OneOf[ROUND_SIZES] = "8 in",
        pressure: Num(min=-10, max=10, step=0.5) = 2.0,
    ):
        sz = self._fit(size, pressure, None, "ECCO spiral pipe couplings / EN 1506")
        self.size = sz
        t = self.wall
        r = sz.d / 2
        bw = BEAD_WIDTH
        L = COUPLING_IN * IN if sz.system == "imperial" else 2 * sz.slip + bw
        self.length = L
        prof = [
            (r - t, -L / 2), (r, -L / 2), (r, -bw / 2), (r + BEAD_HEIGHT, -bw / 2),
            (r + BEAD_HEIGHT, bw / 2), (r, bw / 2), (r, L / 2), (r - t, L / 2),
        ]  # fmt: skip
        g.revolve_z(self, prof)
        self.solid_volume = g.revolved_polygon_volume(prof)
        self.sheet_area = g.tube_volume(sz.d - 2 * t, t, L) / t
        self._round_end("end_a", (0, 0, -bw / 2), (0, 0, -1), sz, "male", (1, 0, 0))
        self._round_end("end_b", (0, 0, bw / 2), (0, 0, 1), sz, "male", (1, 0, 0))
        self.paint(COLORS["galvanized"])

    def describe(self) -> str:
        return f"Coupling {self.size.label} {self.gauge_label()}"
