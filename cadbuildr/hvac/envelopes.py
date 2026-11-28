"""Equipment envelopes: volume dampers, fire dampers, VAV boxes and an
air-handler supply section, each with REAL connection collars (the same
male / flange ends the duct library mates) and a named access-clearance
keep-out.

These are ``...Envelope`` parts: the casing / actuator / access zones are
keep-out boxes by design (sized for coordination), not the maker's
internals. The clearance is both a box on the part (``clearance`` anchor
at its centre) and ``part.clearance`` = {side, depth, width, height, source}.

Sources:

* Fire dampers: UL 555 (fire dampers), NFPA 90A 5.4.8 / IMC 607.4
  (access door at every fire damper); Estimated: curtain-type sleeve
  16 in long, curtain housing 2-1/2 in, 18 in access clearance.
* VAV boxes: controls enclosure working space NEC (NFPA 70) 110.26(A):
  36 in deep x 30 in wide in front of the controls; casing size Estimated
  (typical single-duct terminal proportions by inlet size); inlet collar
  male round with the duct slip length; outlet rectangular ``slip``.
* Volume dampers: SMACNA HVAC DCS Fig. 7-4 (round butterfly damper);
  Estimated: length max(12 in, D + 2 slips), 2 in handle clearance box.
"""

from __future__ import annotations

import math
from typing import Dict

from cadbuildr.foundation.library import Num, OneOf, part

from . import _geom as g
from ._base import COLORS, HvacPart, rect_label
from .errors import NonStandardSize
from .rect import RectPart
from .round import round_construction
from .round_fittings import BEAD_WIDTH, RoundFitting
from .tables.gauges import gauge_thickness_mm
from .tables.sizes import BEAD_HEIGHT, IN, ROUND_SIZES, round_size

__all__ = [
    "AHUSupplyEnvelope",
    "FireDamperEnvelope",
    "VAVBoxEnvelope",
    "VolumeDamperEnvelope",
]


def _box(part, center, size, x_hint=(1, 0, 0)):
    """An axis-aligned keep-out box (solid) centred at ``center``."""
    sx, sy, sz = size
    base = (center[0], center[1], center[2] - sz / 2)
    g.prism_along(
        part, base, (0, 0, 1), g.rect_loop(sx, sy, 0.0, 0.0), sz, x_hint=x_hint
    )
    return sx * sy * sz


def _clearance(part, side, center, size, source):
    sx, sy, sz = size
    part.clearance = {
        "side": side,
        "box_mm": (sx, sy, sz),
        "center": tuple(center),
        "source": source,
    }
    g.anchor(part, "clearance", center, (0, 0, 1), (1, 0, 0))


@part(
    category="HVAC/Envelopes",
    name="Volume damper envelope (round)",
    standard="SMACNA HVAC DCS Fig. 7-4 (round volume damper)",
    description="Round butterfly volume damper: real hollow body with male slip ends, blade, axle, and a handle keep-out.",
    configurations={
        "8 in": dict(size="8 in"),
        "14 in": dict(size="14 in"),
        "250 mm": dict(size="250 mm"),
    },
    example={"size": "8 in"},
)
class VolumeDamperEnvelope(RoundFitting):
    """Damper body along Z, male ``end_a`` (z<0) / ``end_b`` (z>L).

    Args:
        size: nominal size.
        pressure: design static pressure, in. wg.
    """

    def __init__(
        self,
        size: OneOf[ROUND_SIZES] = "8 in",
        pressure: Num(min=-10, max=10, step=0.5) = 2.0,
    ):
        sz = self._fit(size, pressure, None, "SMACNA HVAC DCS Fig. 7-4")
        self.size = sz
        t = self.wall
        r = sz.d / 2
        L = max(12 * IN - 2 * (sz.slip + BEAD_WIDTH), sz.d * 0.5 + 2 * IN)
        self.length = L
        body = [(r - t, 0.0), (r, 0.0), (r, L), (r - t, L)]
        g.revolve_z(self, body)
        vb = g.revolved_polygon_volume(body)
        self.solid_volume = vb
        bt = gauge_thickness_mm(20)
        g.cylinder_along(self, (0, -bt / 2, L / 2), (0, 1, 0), r - t - 1.0, bt)
        g.cylinder_along(self, (-r - 30.0, 0, L / 2), (1, 0, 0), 5.0, 2 * r + 60.0)
        self.solid_volume += math.pi * (r - t - 1) ** 2 * bt + math.pi * 25 * (
            2 * r + 60
        )
        hb = (2 * IN, 3 * IN, 2 * IN)
        self.solid_volume += _box(self, (r + 30 + hb[0] / 2, 0, L / 2), hb)
        _clearance(
            self,
            "+X (handle)",
            (r + 30 + hb[0] / 2, 0, L / 2),
            hb,
            "Estimated handle / quadrant reach",
        )
        self._male("end_a", (0, 0, 0), (0, 0, -1), sz, (1, 0, 0))
        self._male("end_b", (0, 0, L), (0, 0, 1), sz, (1, 0, 0))
        self._finish_area(vb)
        self.estimated.append("blade 20 ga, 10 mm axle, handle as a keep-out box")
        self.paint(COLORS["envelope"])

    def describe(self) -> str:
        return f"Volume damper {self.size.label}"


@part(
    category="HVAC/Envelopes",
    name="Fire damper envelope",
    standard="UL 555; access per NFPA 90A / IMC 607.4",
    description="Curtain fire damper: real rectangular sleeve with flanged ends, curtain housing keep-out and access clearance.",
    configurations={
        "24 x 12 in": dict(width=24, height=12),
        "12 x 12 in S-drive": dict(width=12, height=12, joint="S-drive"),
    },
    example={"width": 24, "height": 12},
)
class FireDamperEnvelope(RectPart):
    """Sleeve along Z (``end_a`` z=0, ``end_b`` z=L), curtain housing on top.

    Args:
        width, height: duct size.
        units: in or mm.
        joint: TDC, TDF or S-drive.
    """

    def __init__(
        self,
        width: Num(min=6, max=48, step=1) = 24,
        height: Num(min=6, max=48, step=1) = 12,
        units: OneOf[["in", "mm"]] = "in",
        joint: OneOf[["TDC", "TDF", "S-drive"]] = "TDC",
    ):
        w, h = self._rect(width, height, units, 2.0, None, joint, "UL 555 / NFPA 90A",
                          extra=["sleeve 16 in, curtain housing 2-1/2 in, 18 in access (Estimated)"])  # fmt: skip
        t = self.wall
        L = 16 * IN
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
        hz = 2.5 * IN
        house = _box(self, (0, h / 2 + t + hz / 2, L / 2), (w + 2 * t, hz, 4 * IN))
        self.solid_volume = body + fl + house
        self.sheet_area = (body + fl) / t
        acc = (w + 2 * t, 18 * IN, L)
        _clearance(self, "+Y (access door side)", (0, h / 2 + t + hz + acc[1] / 2, L / 2), acc,
                   "NFPA 90A / IMC 607.4 access door; depth Estimated")  # fmt: skip
        self._ends(
            (0, 0, 0), (0, 0, -1), (1, 0, 0), (0, 0, L), (0, 0, 1), (1, 0, 0), w, h
        )
        self.paint(COLORS["envelope"])

    def describe(self) -> str:
        return f"Fire damper {rect_label(self.width, self.height)} {self.joint}"


# inlet size (in) -> casing (length, width, height) in (Estimated)
VAV_CASING: Dict[int, tuple] = {
    6: (15.5, 12.0, 10.0),
    8: (15.5, 12.0, 10.0),
    10: (15.5, 14.0, 12.5),
    12: (17.5, 16.0, 15.0),
    14: (19.5, 20.0, 17.5),
    16: (19.5, 24.0, 18.0),
}


@part(
    category="HVAC/Envelopes",
    name="VAV box envelope",
    standard="NEC 110.26(A) controls working space; collars SMACNA slip joints",
    description="Single-duct VAV terminal: real round male inlet collar, rectangular slip outlet, casing and controls keep-outs.",
    configurations={
        "8 in inlet": dict(inlet="8 in"),
        "12 in inlet": dict(inlet="12 in"),
    },
    example={"inlet": "8 in"},
)
class VAVBoxEnvelope(HvacPart):
    """Inlet collar along -Z at the origin side, casing from z=0 to z=L,
    rectangular outlet at z=L. Controls on the +X side.

    Args:
        inlet: round inlet size (6-16 in).
    """

    def __init__(self, inlet: OneOf[[f"{k} in" for k in VAV_CASING]] = "8 in"):
        sz = round_size(inlet)
        if int(sz.nominal) not in VAV_CASING:
            raise NonStandardSize(
                f"VAV inlet {inlet!r}; choose {[f'{k} in' for k in VAV_CASING]}"
            )
        gauge, wall, std = round_construction(sz, "spiral", 2.0, None, fitting=True)
        self._setup(standard=f"NEC 110.26(A); collar {std}", gauge=gauge,
                    estimated=["casing proportions by inlet size (typical single-duct terminal)"])  # fmt: skip
        t = self.wall
        Lc, Wc, Hc = (v * IN for v in VAV_CASING[int(sz.nominal)])
        self.size, self.casing = sz, (Lc, Wc, Hc)
        r = sz.d / 2
        # real inlet collar: 4 in plain, bead, slip
        h0 = 4 * IN
        prof = [(r - t, 0.0), (r, 0.0), (r, h0), (r + BEAD_HEIGHT, h0), (r + BEAD_HEIGHT, h0 + BEAD_WIDTH),
                (r, h0 + BEAD_WIDTH), (r, h0 + BEAD_WIDTH + sz.slip), (r - t, h0 + BEAD_WIDTH + sz.slip)]  # fmt: skip
        g.revolve_about_axis(self, (0, 0, 0), (0, 0, -1), (1, 0, 0), prof)
        coll = g.revolved_polygon_volume(prof)
        self.solid_volume = coll + _box(self, (0, 0, Lc / 2), (Wc, Hc, Lc))
        # real rectangular outlet sleeve (slip end)
        ow, oh = Wc - 2 * t, Hc - 2 * t
        g.prism_along(
            self,
            (0, 0, Lc),
            (0, 0, 1),
            g.rect_loop(ow + 2 * t, oh + 2 * t),
            2 * IN,
            x_hint=(1, 0, 0),
        )
        g.prism_along(
            self,
            (0, 0, Lc - 1),
            (0, 0, 1),
            g.rect_loop(ow, oh),
            2 * IN + 2,
            x_hint=(1, 0, 0),
            cut=True,
        )
        self.solid_volume += g.rect_tube_volume(ow, oh, t, 2 * IN)
        self.sheet_area = (coll + g.rect_tube_volume(ow, oh, t, 2 * IN)) / t
        # controls enclosure + NEC working space
        ce = (6 * IN, 10 * IN, 8 * IN)
        self.solid_volume += _box(self, (Wc / 2 + ce[0] / 2, 0, Lc / 2), ce)
        ws = (36 * IN, 30 * IN, max(Lc, 30 * IN))
        _clearance(self, "+X (controls)", (Wc / 2 + ce[0] + ws[0] / 2, 0, Lc / 2), ws,
                   "NEC 110.26(A): 36 in deep, 30 in wide working space")  # fmt: skip
        self.outlet = (ow, oh)
        self._round_end(
            "inlet", (0, 0, -(h0 + BEAD_WIDTH)), (0, 0, -1), sz, "male", (1, 0, 0)
        )
        self._rect_end(
            "outlet", (0, 0, Lc + 2 * IN), (0, 0, 1), ow, oh, "S-drive", (1, 0, 0)
        )
        self.paint(COLORS["envelope"])

    def describe(self) -> str:
        return f"VAV box {self.size.label} inlet"


@part(
    category="HVAC/Envelopes",
    name="AHU supply section envelope",
    standard="Supply collar per SMACNA TDC/TDF; service clearance Estimated",
    description="Air-handler supply section keep-out with a real flanged rectangular supply collar.",
    configurations={
        "24 x 12 in collar": dict(width=24, height=12),
        "36 x 16 in collar": dict(width=36, height=16),
    },
    example={"width": 24, "height": 12},
)
class AHUSupplyEnvelope(RectPart):
    """Casing behind z=0, supply collar along +Z ending in a flanged
    ``supply`` end at z = 6 in.

    Args:
        width, height: supply collar inside size.
        units: in or mm.
        joint: collar joint (TDC, TDF or S-drive).
    """

    def __init__(
        self,
        width: Num(min=8, max=96, step=1) = 24,
        height: Num(min=6, max=96, step=1) = 12,
        units: OneOf[["in", "mm"]] = "in",
        joint: OneOf[["TDC", "TDF", "S-drive"]] = "TDC",
    ):
        w, h = self._rect(width, height, units, 2.0, None, joint, "SMACNA HVAC DCS",
                          extra=["casing 1.5 x collar + 12 in each way, 36 in service side (Estimated)"])  # fmt: skip
        t = self.wall
        C = 6 * IN
        g.prism_along(
            self,
            (0, 0, 0),
            (0, 0, 1),
            g.rect_loop(w + 2 * t, h + 2 * t),
            C,
            x_hint=(1, 0, 0),
        )
        g.prism_along(
            self,
            (0, 0, -1),
            (0, 0, 1),
            g.rect_loop(w, h),
            C + 2,
            x_hint=(1, 0, 0),
            cut=True,
        )
        body = g.rect_tube_volume(w, h, t, C)
        fl = self._flange((0, 0, C), (0, 0, 1), w, h, (1, 0, 0))
        cw, ch, cl = 1.5 * w + 24 * IN, 1.5 * h + 24 * IN, 48 * IN
        casing = _box(self, (0, 0, -cl / 2), (cw, ch, cl))
        self.casing = (cw, ch, cl)
        self.solid_volume = body + fl + casing
        self.sheet_area = (body + fl) / t
        _clearance(self, "+X (service)", (cw / 2 + 18 * IN, 0, -cl / 2), (36 * IN, ch, cl),
                   "Estimated 36 in service clearance (coil pull / filter access)")  # fmt: skip
        self._rect_end("supply", (0, 0, C), (0, 0, 1), w, h, joint, (1, 0, 0))
        self.paint(COLORS["envelope"])

    def describe(self) -> str:
        return f"AHU supply section {rect_label(self.width, self.height)} collar"
