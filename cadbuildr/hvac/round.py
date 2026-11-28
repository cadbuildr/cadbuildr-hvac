"""Round duct: spiral lockseam and snap-lock (longitudinal seam) pipe.

Sizes: 4-24 in (stock range) and EN 1506:2007 Table 1 (80-1250 mm); the
size is the nominal inside diameter. Gauge: SMACNA HVAC Duct Construction
Standards 3rd ed. Table 3-5 (positive, to +10 in. wg) / Table 3-6
(negative), spiral or longitudinal-seam column (:mod:`.tables.gauges`).
Metric walls are estimated (EN 1506 sets no wall).

Geometry: a hollow lathe body along +Z, wall = gauge thickness.

* spiral: plain ends, both ``female`` (fittings, couplings and caps slip
  in; ECCO catalogue p. D1-3: 2 in fitting end = the slip sleeve). The
  lockseam helix is metadata (``seam``), not modelled.
* snap-lock: a crimped ``male`` end at ``end_a`` (one wall smaller, slip
  length long, square joggle at the shoulder) and a plain ``female`` bell at
  ``end_b``; button-punch snap-lock is limited to 2 in. wg.
"""

from __future__ import annotations

from typing import Optional

from cadbuildr.foundation.library import Num, OneOf, part

from . import _geom as g
from ._base import COLORS, HvacPart
from .errors import DuctError, NonStandardSize, PressureClassError
from .tables.gauges import GALV_GAUGE, metric_wall, round_gauge
from .tables.sizes import ROUND_SIZES, RoundSize, round_size

__all__ = ["RoundDuct", "round_construction"]

CONSTRUCTIONS = ("spiral", "snap-lock")
SPIRAL_STRIP = 137.0  # mm, Estimated: 5-1/2 in strip -> lockseam pitch
SNAP_LOCK_MAX_WG = 2.0  # button-punch snap lock: to 2 in. wg (see module doc)


def round_construction(
    size: RoundSize,
    construction: str = "spiral",
    pressure: float = 2.0,
    gauge: Optional[int] = None,
    fitting: bool = False,
):
    """(gauge or None, wall mm, standard text) for a round duct or fitting.

    Fittings take the longitudinal-seam column (SMACNA via ECCO p. D1-4)."""
    if construction not in CONSTRUCTIONS:
        raise DuctError(f"construction {construction!r}; choose spiral or snap-lock")
    if construction == "snap-lock" and pressure > SNAP_LOCK_MAX_WG:
        raise PressureClassError(
            f"snap-lock pipe at {pressure:g} in. wg: button-punch snap lock is for "
            f"<= {SNAP_LOCK_MAX_WG:g} in. wg; use spiral duct"
        )
    if size.system == "metric":
        if gauge is not None:
            raise NonStandardSize(
                f"{size.label}: EN 1506 sizes take a metric wall, not a gauge"
            )
        return None, metric_wall(size.d), "EN 1506:2007 (wall estimated)"
    seam = "longitudinal" if (fitting or construction == "snap-lock") else "spiral"
    need = round_gauge(size.d_in, pressure, seam)
    if gauge is None:
        gauge = need
    elif int(gauge) not in GALV_GAUGE:
        raise NonStandardSize(
            f"gauge {gauge}; choose one of {sorted(GALV_GAUGE, reverse=True)}"
        )
    elif int(gauge) > need:
        raise NonStandardSize(
            f"{size.label} {seam} seam at {pressure:g} in. wg needs {need} ga or heavier "
            f"(SMACNA HVAC DCS Table 3-{5 if pressure >= 0 else 6}); {gauge} ga is lighter"
        )
    return (
        int(gauge),
        None,
        f"SMACNA HVAC DCS 3rd ed. Table 3-{5 if pressure >= 0 else 6}",
    )


@part(
    category="HVAC/Round duct",
    name="Round duct",
    standard="SMACNA HVAC DCS Tables 3-5 / 3-6 gauges; EN 1506 sizes",
    description="Spiral or snap-lock round duct, hollow, wall = SMACNA gauge, slip ends.",
    configurations={
        "8 in spiral x 10 ft": dict(size="8 in", length=3048),
        "12 in snap-lock x 5 ft": dict(
            size="12 in", length=1524, construction="snap-lock"
        ),
        "20 in spiral -2 in. wg": dict(size="20 in", length=3048, pressure=-2),
        "250 mm spiral x 3 m": dict(size="250 mm", length=3000),
    },
    example={"size": "8 in", "length": 3048},
)
class RoundDuct(HvacPart):
    """Round duct along +Z, ``end_a`` at z=0, ``end_b`` at z=length.

    Args:
        size: nominal inside diameter ('8 in', '250 mm').
        length: overall length (mm).
        construction: spiral (lockseam, female both ends) or snap-lock
            (crimped male end_a, female end_b).
        pressure: design static pressure, in. wg (+10 .. -10).
        gauge: heavier gauge than the SMACNA minimum (default: the minimum).
    """

    def __init__(
        self,
        size: OneOf[ROUND_SIZES] = "8 in",
        length: Num(min=100, max=6096, step=1) = 3048.0,
        construction: OneOf[list(CONSTRUCTIONS)] = "spiral",
        pressure: Num(min=-10, max=10, step=0.5) = 2.0,
        gauge: Optional[int] = None,
    ):
        sz = round_size(size)
        gauge, wall, std = round_construction(sz, construction, float(pressure), gauge)
        self._setup(
            standard=std,
            gauge=gauge,
            wall=wall,
            estimated=(
                ["spiral lockseam helix not modelled (seam metadata)"]
                if construction == "spiral"
                else ["crimp corrugations modelled as a one-wall OD step"]
            ),
        )
        t = self.wall
        L = float(length)
        self.size, self.length, self.construction = sz, L, construction
        self.pressure = float(pressure)
        r = sz.d / 2.0
        s = sz.slip
        if construction == "snap-lock":
            if L < 2 * s + 2 * t:
                raise DuctError(f"RoundDuct: {L:g} mm is shorter than the crimp + bell")
            profile = [
                (r - t, 0.0), (r, 0.0), (r, s), (r + t, s), (r + t, L), (r, L),
                (r, s + t), (r - t, s + t),
            ]  # fmt: skip
            a_gender, a_at = "male", (0.0, 0.0, s)
            self.seam = {"type": "longitudinal snap lock (button punch)"}
        else:
            profile = [(r, 0.0), (r + t, 0.0), (r + t, L), (r, L)]
            a_gender, a_at = "female", (0.0, 0.0, 0.0)
            self.seam = {
                "type": "spiral lockseam (4-ply)",
                "pitch_mm": SPIRAL_STRIP,
                "estimated": True,
            }
        self.profile = profile
        g.revolve_z(self, profile)
        self.solid_volume = g.revolved_polygon_volume(profile)
        self.sheet_area = self.solid_volume / t
        self._round_end("end_a", a_at, (0, 0, -1), sz, a_gender, (1, 0, 0))
        self._round_end("end_b", (0, 0, L), (0, 0, 1), sz, "female", (1, 0, 0))
        g.anchor(self, "axis", (0, 0, 0), (0, 0, 1), (1, 0, 0))
        self.paint(COLORS["galvanized"])

    @property
    def plain_volume(self) -> float:
        """pi/4 ((D+2t)^2 - D^2) L: the hand formula for a plain tube."""
        return g.tube_volume(self.size.d, self.wall, self.length)

    @property
    def inside_area(self) -> float:
        """Airway cross-section, mm2."""
        import math

        return math.pi * self.size.d**2 / 4.0

    def describe(self) -> str:
        return f"Round duct {self.size.label} {self.construction} {self.gauge_label()} x {self.length:.0f} mm"
