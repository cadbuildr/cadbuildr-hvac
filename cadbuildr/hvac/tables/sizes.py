"""Round duct sizes, slip / overlap lengths and bend radii.

* Imperial: 4-24 in nominal (inside) diameter in 1 in steps, the stock
  spiral / snap-lock range (ECCO *Spiral Pipe and Fittings* rev. W-4b,
  pp. D1-5..D1-10 list every inch 4-24).
* Metric: EN 1506:2007 Table 1, recommended sizes (ISO 7807) 63-1250 mm
  and additional sizes 150-1120 mm; this library starts at 80 mm.
* Slip length (insertion of a fitting's male end into a duct):
  imperial 2 in (ECCO p. D1-3: "Standard end connection shall be 2 in. in
  length and is considered to be the sleeve for slip joint assembly",
  SMACNA HVAC DCS Fig. 3-1 RT-1 slip joint); metric EN 1506 Table 2 overlap
  >= 25 mm (63-315), >= 50 mm (>315-800), >= 100 mm (>800-1250).
* Couplings: 4-1/4 in long (ECCO p. D1-12, spiral pipe couplings).
* Bend radius: imperial centreline R = 1.5 D (SMACNA HVAC DCS Fig. 3-4,
  ECCO E-5-90 "R = 1.5 x A"); metric EN 1506 Table 3: rm = 100 mm for
  d <= 100, rm = d above.
* Gores (mitred pieces) per elbow angle, by R/D (ECCO p. D1-24, "Source:
  SMACNA HVAC Pipe Construction Standards"): R/D 0.6 -> 3/2/2 pieces for
  90/60/45 deg, 1.0 -> 4/3/2, 1.5 -> 5/4/3.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Dict, List, Tuple

from ..errors import NonStandardSize

IN = 25.4

IMPERIAL_IN = list(range(4, 25))
EN1506_RECOMMENDED = [
    63,
    80,
    100,
    125,
    160,
    200,
    250,
    315,
    400,
    500,
    630,
    800,
    1000,
    1250,
]
EN1506_ADDITIONAL = [150, 300, 355, 450, 560, 710, 900, 1120]
METRIC_MM = sorted(d for d in EN1506_RECOMMENDED + EN1506_ADDITIONAL if d >= 80)

ROUND_SIZES: List[str] = [f"{d} in" for d in IMPERIAL_IN] + [
    f"{d} mm" for d in METRIC_MM
]

SLIP_IN = 2.0  # in
COUPLING_IN = 4.25  # in
BEAD_HEIGHT = 3.0  # mm, Estimated: rolled stop bead on fitting male ends
CRIMP_DEPTH = None  # crimp is modelled as an OD step of one wall

# R/D -> pieces for 90, 60, 45 degrees (SMACNA via ECCO p. D1-24)
GORES = {
    0.6: {90: 3, 60: 2, 45: 2},
    1.0: {90: 4, 60: 3, 45: 2},
    1.5: {90: 5, 60: 4, 45: 3},
}
# velocity (fpm) -> R/D the same table recommends
GORE_VELOCITY = [(1000.0, 0.6), (1500.0, 1.0), (math.inf, 1.5)]


@dataclass(frozen=True)
class RoundSize:
    """A parsed round nominal size. ``d`` is the nominal (inside) diameter, mm."""

    label: str
    d: float
    system: str  # "imperial" | "metric"
    nominal: float  # in or mm

    @property
    def d_in(self) -> float:
        return self.d / IN

    @property
    def slip(self) -> float:
        """Insertion of a male end into a female end (mm)."""
        if self.system == "imperial":
            return SLIP_IN * IN
        if self.d <= 315:
            return 25.0
        if self.d <= 800:
            return 50.0
        return 100.0

    @property
    def default_radius(self) -> float:
        """Default elbow centreline radius (mm)."""
        if self.system == "imperial":
            return 1.5 * self.d
        return 100.0 if self.d <= 100 else self.d


_RX = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(in|mm|\"|)\s*$")


def round_size(size) -> RoundSize:
    """Parse ``"8 in"`` / ``"250 mm"`` (or a RoundSize)."""
    if isinstance(size, RoundSize):
        return size
    m = _RX.match(str(size))
    if not m or m.group(2) == "":
        raise NonStandardSize(
            f"round size {size!r}: write it with units, e.g. '8 in' or '250 mm'"
        )
    value = float(m.group(1))
    if m.group(2) in ("in", '"'):
        if value not in IMPERIAL_IN:
            raise NonStandardSize(
                f"round size {value:g} in: stock sizes are 4-24 in in 1 in steps"
            )
        return RoundSize(f"{int(value)} in", value * IN, "imperial", value)
    if value not in METRIC_MM:
        raise NonStandardSize(
            f"round size {value:g} mm is not an EN 1506 Table 1 size from 80 mm: {METRIC_MM}"
        )
    return RoundSize(f"{int(value)} mm", value, "metric", value)


def gore_count(angle: float, r_over_d: float) -> int:
    """Pieces of a gored elbow: SMACNA's table for 90/60/45 deg, otherwise
    scaled from the 90 deg count (at least 2 pieces)."""
    key = min(GORES, key=lambda k: abs(k - r_over_d))
    row = GORES[key]
    a = int(round(angle))
    if a in row:
        return row[a]
    return max(2, int(math.ceil(row[90] * angle / 90.0)))


def r_over_d_for_velocity(fpm: float) -> float:
    for vmax, rd in GORE_VELOCITY:
        if fpm <= vmax:
            return rd
    return 1.5


# Rectangular sizes are any whole inch / 10 mm; parse helpers:
def rect_dims(width, height, units: str = "in") -> Tuple[float, float]:
    k = IN if units == "in" else 1.0
    if units not in ("in", "mm"):
        raise NonStandardSize(f"units {units!r}; choose in or mm")
    w, h = float(width) * k, float(height) * k
    if w < 75 or h < 75:
        raise NonStandardSize(
            f"rectangular duct {width} x {height} {units}: sides under 3 in / 75 mm are not fabricated"
        )
    return w, h


SIZE_TABLE: Dict[str, RoundSize] = {s: round_size(s) for s in ROUND_SIZES}
