"""Air terminals: square 4-way and round ceiling diffusers, linear slot
diffusers, return grilles and registers.

All are hollow sheet geometry with a real duct connection (male round
neck with the slip length and stop bead, or a rectangular sleeve with a
``slip`` end). Face sizes: lay-in 24 x 24 in / 12 x 12 in ceiling modules
(ASTM C635 / C636 suspended-ceiling grid) and the 595 mm metric module
(EN 13964 600 mm grid).

Estimated (no standard fixes them; typical catalogue proportions, not
any one maker's drawing): face border 1-1/4 in, 0.8 mm face / louver
sheet, three 45-degree louver rings, back pan 6 in deep, round diffuser
face = 2 x neck + 4 in, slot pitch 1-1/4 in with 3/4 in slots, 1/2 in
grille blades at 3/4 in pitch, 45 degrees.
"""

from __future__ import annotations

import math
from typing import ClassVar

from cadbuildr.foundation.library import Num, OneOf, part

from . import _geom as g
from ._base import COLORS, HvacPart, rect_label
from .errors import DuctError, NonStandardSize
from .round_fittings import BEAD_WIDTH
from .tables.sizes import BEAD_HEIGHT, IN, ROUND_SIZES, rect_dims, round_size

__all__ = [
    "LinearSlotDiffuser",
    "Register",
    "ReturnGrille",
    "RoundCeilingDiffuser",
    "SquareCeilingDiffuser",
]

SHEET = 0.8  # mm, Estimated terminal sheet
FACES_IN = {"24 in": 24 * IN, "12 in": 12 * IN, "595 mm": 595.0}
BORDER = 1.25 * IN
ESTIMATED = "terminal proportions (see cadbuildr.hvac.terminals docstring)"


class Terminal(HvacPart):
    def _neck(self, base, axis_out, size, wall):
        """Male round neck at ``base``: 1 in plain, bead, slip collar."""
        r = size.d / 2
        s = size.slip
        h0 = 1.0 * IN
        prof = [
            (r - wall, 0.0), (r, 0.0), (r, h0), (r + BEAD_HEIGHT, h0),
            (r + BEAD_HEIGHT, h0 + BEAD_WIDTH), (r, h0 + BEAD_WIDTH),
            (r, h0 + BEAD_WIDTH + s), (r - wall, h0 + BEAD_WIDTH + s),
        ]  # fmt: skip
        g.revolve_about_axis(self, base, axis_out, g.any_perpendicular(axis_out), prof)
        self.solid_volume += g.revolved_polygon_volume(prof)
        self.sheet_area += math.pi * (size.d - wall) * (h0 + BEAD_WIDTH + s)
        shoulder = g.add(base, g.scale(g.unit(axis_out), h0 + BEAD_WIDTH))
        self._round_end("neck", shoulder, axis_out, size, "male", (1, 0, 0))
        return shoulder

    def _shell_loft(self, z0, s0, z1, s1, t):
        """Hollow square frustum: outer squares s0 -> s1, wall t."""
        g.loft_sections(
            self,
            [((0, 0, z0), (0, 0, 1), (1, 0, 0), "rect", (s0, s0)),
             ((0, 0, z1), (0, 0, 1), (1, 0, 0), "rect", (s1, s1))],
        )  # fmt: skip
        g.loft_sections(
            self,
            [((0, 0, z0), (0, 0, 1), (1, 0, 0), "rect", (s0 - 2 * t, s0 - 2 * t)),
             ((0, 0, z1), (0, 0, 1), (1, 0, 0), "rect", (s1 - 2 * t, s1 - 2 * t))],
            cut=True,
        )  # fmt: skip
        h = z1 - z0
        vo = g.prismatoid(s0 * s0, ((s0 + s1) / 2) ** 2, s1 * s1, h)
        a, b = s0 - 2 * t, s1 - 2 * t
        vi = g.prismatoid(a * a, ((a + b) / 2) ** 2, b * b, h)
        self.solid_volume += vo - vi
        self.sheet_area += 4 * (s0 + s1 - 2 * t) / 2 * math.hypot(h, (s0 - s1) / 2)


@part(
    category="HVAC/Terminals",
    name="Square ceiling diffuser (4-way)",
    standard="Lay-in module ASTM C635 / EN 13964; neck slip per SMACNA Fig. 3-1",
    description="Square 4-way louvered ceiling diffuser: face frame, three 45-degree louver rings, back pan and male round neck.",
    configurations={
        "24 in face, 8 in neck": dict(face="24 in", neck="8 in"),
        "24 in face, 12 in neck": dict(face="24 in", neck="12 in"),
        "12 in face, 6 in neck": dict(face="12 in", neck="6 in"),
        "595 mm face, 250 mm neck": dict(face="595 mm", neck="250 mm"),
    },
    example={"face": "24 in", "neck": "8 in"},
)
class SquareCeilingDiffuser(Terminal):
    """Face down at z=0 (ceiling plane), neck up +Z.

    Args:
        face: lay-in face size.
        neck: round neck size.
        airflow_cfm: design airflow (recorded; used by checks in a run).
    """

    LOUVERS: ClassVar[int] = 3
    PAN_DEPTH: ClassVar[float] = 6.0 * IN

    def __init__(
        self,
        face: OneOf[list(FACES_IN)] = "24 in",
        neck: OneOf[ROUND_SIZES] = "8 in",
        airflow_cfm: float = 0.0,
    ):
        if face not in FACES_IN:
            raise NonStandardSize(f"face {face!r}; choose {list(FACES_IN)}")
        sz = round_size(neck)
        F = FACES_IN[face]
        self._setup(standard="lay-in ceiling module; neck SMACNA slip joint", wall=SHEET,
                    estimated=[ESTIMATED], material="steel sheet, powder coated")  # fmt: skip
        t = self.wall
        opening = F - 2 * BORDER
        top = sz.d + 2.0 * IN
        if top > opening - 1.0 * IN:
            raise NonStandardSize(
                f"a {sz.label} neck does not fit a {face} face; use a larger face"
            )
        self.face, self.size, self.airflow_cfm = F, sz, float(airflow_cfm)
        # face frame plate with the opening
        g.prism_along(
            self, (0, 0, 0), (0, 0, 1), g.rect_loop(F, F), t, x_hint=(1, 0, 0)
        )
        g.prism_along(self, (0, 0, -1), (0, 0, 1), g.rect_loop(opening, opening), t + 2,
                      x_hint=(1, 0, 0), cut=True)  # fmt: skip
        self.solid_volume = (F * F - opening * opening) * t
        self.sheet_area = F * F - opening * opening
        # back pan: frustum from the opening to the neck plate, then the plate
        H = self.PAN_DEPTH
        self._shell_loft(t, opening + 2 * t, H, top + 2 * t, t)
        g.prism_along(
            self,
            (0, 0, H),
            (0, 0, 1),
            g.rect_loop(top + 2 * t, top + 2 * t),
            t,
            x_hint=(1, 0, 0),
        )
        g.cylinder_along(self, (0, 0, H - 1), (0, 0, 1), sz.d / 2 - t, t + 2, cut=True)
        plate = ((top + 2 * t) ** 2 - math.pi * (sz.d / 2 - t) ** 2) * t
        self.solid_volume += plate
        self.sheet_area += plate / t
        # louver rings (45 deg), outermost first
        hl = 1.0 * IN
        for k in range(1, self.LOUVERS + 1):
            s0 = opening * (1 - k / (self.LOUVERS + 1.5))
            self._shell_loft(0.0, s0, hl, s0 - 2 * hl, t * math.sqrt(2))
        self._neck((0, 0, H + t), (0, 0, 1), sz, t)
        g.anchor(self, "face", (0, 0, 0), (0, 0, -1), (1, 0, 0))
        self.paint(COLORS["terminal"])

    def describe(self) -> str:
        return f"Square ceiling diffuser {self.face / IN:.0f} in face, {self.size.label} neck"


@part(
    category="HVAC/Terminals",
    name="Round ceiling diffuser",
    standard="Neck slip per SMACNA Fig. 3-1",
    description="Round ceiling diffuser with three concentric 45-degree cones and a male neck.",
    configurations={
        "8 in neck": dict(neck="8 in"),
        "12 in neck": dict(neck="12 in"),
        "200 mm neck": dict(neck="200 mm"),
    },
    example={"neck": "8 in"},
)
class RoundCeilingDiffuser(Terminal):
    """Face at z=0, neck up +Z.

    Args:
        neck: round neck size.
        airflow_cfm: design airflow (recorded).
    """

    def __init__(self, neck: OneOf[ROUND_SIZES] = "8 in", airflow_cfm: float = 0.0):
        sz = round_size(neck)
        self._setup(standard="SMACNA slip joint neck", wall=SHEET, estimated=[ESTIMATED],
                    material="steel sheet, powder coated")  # fmt: skip
        t = self.wall
        self.size, self.airflow_cfm = sz, float(airflow_cfm)
        R = sz.d + 2.0 * IN  # face radius = (2 neck + 4 in) / 2
        self.face_diameter = 2 * R
        rn = sz.d / 2
        H = R - rn  # 45-degree outer cone
        tt = t * math.sqrt(2)
        cones = []
        outer = [(rn - tt, H), (rn, H), (R, 0.0), (R - tt, 0.0)]
        cones.append(outer)
        for k in (1, 2):
            r0 = R - k * (R - rn) / 3.0 - 0.25 * IN
            h = (r0 - rn * 0.6) * 0.5
            cones.append([(r0 - h - tt, h), (r0 - h, h), (r0, 0.0), (r0 - tt, 0.0)])
        for c in cones:
            g.revolve_z(self, c)
            self.solid_volume += g.revolved_polygon_volume(c)
            self.sheet_area += g.revolved_polygon_volume(c) / t
        self.height = H
        self._neck((0, 0, H), (0, 0, 1), sz, t)
        g.anchor(self, "face", (0, 0, 0), (0, 0, -1), (1, 0, 0))
        self.paint(COLORS["terminal"])

    def describe(self) -> str:
        return f"Round ceiling diffuser {self.size.label} neck"


@part(
    category="HVAC/Terminals",
    name="Linear slot diffuser",
    standard="Neck slip per SMACNA Fig. 3-1",
    description="Linear slot diffuser: slotted face, hollow plenum box and a male round inlet.",
    configurations={
        "2-slot x 48 in, 8 in inlet": dict(slots=2, length=48, inlet="8 in"),
        "4-slot x 60 in, 10 in inlet": dict(slots=4, length=60, inlet="10 in"),
        "1-slot x 36 in, 6 in inlet": dict(slots=1, length=36, inlet="6 in"),
    },
    example={"slots": 2, "length": 48, "inlet": "8 in"},
)
class LinearSlotDiffuser(Terminal):
    """Face at z=0 along X, plenum above, inlet on top.

    Args:
        slots: number of 3/4 in slots (1-4).
        length: active length, in.
        inlet: round inlet size.
    """

    SLOT: ClassVar[float] = 0.75 * IN
    PITCH: ClassVar[float] = 1.25 * IN
    PLENUM_H: ClassVar[float] = 8.0 * IN

    def __init__(
        self,
        slots: Num(min=1, max=4, step=1) = 2,
        length: Num(min=24, max=96, step=12) = 48,
        inlet: OneOf[ROUND_SIZES] = "8 in",
    ):
        n = int(slots)
        if not 1 <= n <= 4:
            raise DuctError(f"LinearSlotDiffuser: {slots} slots; make 1-4")
        sz = round_size(inlet)
        self._setup(standard="SMACNA slip joint inlet", wall=SHEET, estimated=[ESTIMATED],
                    material="aluminium face, steel plenum")  # fmt: skip
        t = self.wall
        L = float(length) * IN
        W = n * self.PITCH + 1.0 * IN
        self.slots, self.length, self.width, self.size = n, L, W, sz
        if sz.d > L / 2:
            raise NonStandardSize(
                "LinearSlotDiffuser: inlet larger than half the length"
            )
        Wp = max(W, sz.d + 1.0 * IN)
        self.plenum_width = Wp
        # face plate with slots
        g.prism_along(
            self,
            (0, 0, 0),
            (0, 0, 1),
            g.rect_loop(L + 2 * BORDER, W + 2 * BORDER),
            t,
            x_hint=(1, 0, 0),
        )
        y0 = -(n - 1) * self.PITCH / 2
        for i in range(n):
            g.prism_along(self, (0, 0, -1), (0, 0, 1), g.rect_loop(L, self.SLOT, 0.0, y0 + i * self.PITCH),
                          t + 2, x_hint=(1, 0, 0), cut=True)  # fmt: skip
        face = (L + 2 * BORDER) * (W + 2 * BORDER) - n * L * self.SLOT
        self.solid_volume = face * t
        self.sheet_area = face
        # plenum box: walls + top with the inlet hole
        Hp = self.PLENUM_H
        g.prism_along(
            self,
            (0, 0, t),
            (0, 0, 1),
            g.rect_loop(L + 2 * t, Wp + 2 * t),
            Hp,
            x_hint=(1, 0, 0),
        )
        g.prism_along(
            self,
            (0, 0, t - 1),
            (0, 0, 1),
            g.rect_loop(L, Wp),
            Hp - t + 1,
            x_hint=(1, 0, 0),
            cut=True,
        )
        g.cylinder_along(self, (0, 0, Hp - 1), (0, 0, 1), sz.d / 2 - t, t + 2, cut=True)
        box = ((L + 2 * t) * (Wp + 2 * t) - L * Wp) * (Hp - t) + (
            (L + 2 * t) * (Wp + 2 * t) - math.pi * (sz.d / 2 - t) ** 2
        ) * t
        self.solid_volume += box
        self.sheet_area += box / t
        self._neck((0, 0, Hp + t), (0, 0, 1), sz, t)
        g.anchor(self, "face", (0, 0, 0), (0, 0, -1), (1, 0, 0))
        self.paint(COLORS["terminal"])

    def describe(self) -> str:
        return f"Linear slot diffuser {self.slots}-slot x {self.length / IN:.0f} in, {self.size.label} inlet"


@part(
    category="HVAC/Terminals",
    name="Return grille",
    standard="Rectangular sleeve, S-drive slip end (SMACNA)",
    description="Return grille: flanged border, fixed 45-degree blades and a rectangular sleeve.",
    configurations={
        "24 x 12 in": dict(width=24, height=12),
        "12 x 6 in": dict(width=12, height=6),
        "600 x 300 mm": dict(width=600, height=300, units="mm"),
    },
    example={"width": 24, "height": 12},
)
class ReturnGrille(Terminal):
    """Face (border) at z=0, sleeve up +Z, ``end`` (slip) at the sleeve top.

    Args:
        width, height: nominal (duct / opening) size.
        units: in or mm.
    """

    BLADE: ClassVar[float] = 0.5 * IN
    PITCH: ClassVar[float] = 0.75 * IN
    SLEEVE: ClassVar[float] = 2.0 * IN

    def __init__(
        self,
        width: Num(min=6, max=48, step=1) = 24,
        height: Num(min=4, max=48, step=1) = 12,
        units: OneOf[["in", "mm"]] = "in",
    ):
        w, h = rect_dims(width, height, units)
        self._setup(standard="S-drive slip sleeve (SMACNA)", wall=SHEET, estimated=[ESTIMATED],
                    material="steel sheet, powder coated")  # fmt: skip
        self.width, self.height = w, h
        self._grille(w, h)
        self.paint(COLORS["terminal"])

    def _grille(self, w, h):
        t = self.wall
        # border frame
        g.prism_along(
            self,
            (0, 0, 0),
            (0, 0, 1),
            g.rect_loop(w + 2 * BORDER, h + 2 * BORDER),
            t,
            x_hint=(1, 0, 0),
        )
        g.prism_along(
            self,
            (0, 0, -1),
            (0, 0, 1),
            g.rect_loop(w, h),
            t + 2,
            x_hint=(1, 0, 0),
            cut=True,
        )
        border = (w + 2 * BORDER) * (h + 2 * BORDER) - w * h
        self.solid_volume += border * t
        self.sheet_area += border
        # sleeve
        S = self.SLEEVE
        g.prism_along(
            self,
            (0, 0, t),
            (0, 0, 1),
            g.rect_loop(w + 2 * t, h + 2 * t),
            S,
            x_hint=(1, 0, 0),
        )
        g.prism_along(
            self,
            (0, 0, t - 1),
            (0, 0, 1),
            g.rect_loop(w, h),
            S + 2,
            x_hint=(1, 0, 0),
            cut=True,
        )
        self.solid_volume += g.rect_tube_volume(w, h, t, S)
        self.sheet_area += 2 * (w + h + 2 * t) * S
        # blades: 45-degree flats along X, across the opening
        n = max(1, int((h - self.BLADE) // self.PITCH))
        c = self.BLADE / math.sqrt(2)
        y0 = -(n - 1) * self.PITCH / 2
        for i in range(n):
            y = y0 + i * self.PITCH
            loop = [
                (y - c / 2, t),
                (y - c / 2 + t, t),
                (y + c / 2 + t, t + c),
                (y + c / 2, t + c),
            ]
            # sketch in the Y-Z plane, extruded along X across the width
            g.prism_along(
                self,
                (-w / 2, 0, 0),
                (1, 0, 0),
                [(p[0], p[1]) for p in loop],
                w,
                x_hint=(0, 1, 0),
            )
            self.solid_volume += t * c * w
            self.sheet_area += self.BLADE * w
        self.blades = n
        self._rect_end("end", (0, 0, t + S), (0, 0, 1), w, h, "S-drive", (1, 0, 0))
        g.anchor(self, "face", (0, 0, 0), (0, 0, -1), (1, 0, 0))

    def describe(self) -> str:
        return f"Return grille {rect_label(self.width, self.height)}"


@part(
    category="HVAC/Terminals",
    name="Register",
    standard="Rectangular sleeve, S-drive slip end (SMACNA)",
    description="Supply register: grille face with 45-degree blades plus an opposed-blade volume damper in the sleeve.",
    configurations={
        "14 x 6 in": dict(width=14, height=6),
        "24 x 10 in": dict(width=24, height=10),
    },
    example={"width": 14, "height": 6},
)
class Register(ReturnGrille):
    """A grille with an opposed-blade damper (flat blades, half open).

    Args:
        width, height: nominal size.
        units: in or mm.
    """

    def __init__(
        self,
        width: Num(min=6, max=48, step=1) = 14,
        height: Num(min=4, max=48, step=1) = 6,
        units: OneOf[["in", "mm"]] = "in",
    ):
        super().__init__(width, height, units)
        w, h = self.width, self.height
        t = self.wall
        zb = t + self.SLEEVE - 0.75 * IN
        nb = max(2, int(h // (1.0 * IN)))
        pitch = h / nb
        bw = pitch * 0.9
        for i in range(nb):
            y = -h / 2 + pitch * (i + 0.5)
            tilt = 1 if i % 2 else -1  # opposed blades
            dz = bw / 2 * math.sin(math.radians(30)) * tilt
            dy = bw / 2 * math.cos(math.radians(30))
            loop = [
                (y - dy, zb - dz),
                (y + dy, zb + dz),
                (y + dy, zb + dz + t),
                (y - dy, zb - dz + t),
            ]
            g.prism_along(self, (-w / 2, 0, 0), (1, 0, 0), loop, w, x_hint=(0, 1, 0))
            self.solid_volume += bw * t * w
            self.sheet_area += bw * w
        self.damper_blades = nb
        self.estimated.append(
            "damper blades shown 30 deg (half open), linkage not modelled"
        )

    def describe(self) -> str:
        return f"Register {rect_label(self.width, self.height)} with OBD"
