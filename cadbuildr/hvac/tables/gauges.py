"""Sheet gauges and the gauge-selection tables.

Sources:

* Galvanized sheet nominal thickness per gauge: SMACNA *HVAC Duct
  Construction Standards - Metal and Flexible*, 3rd ed. (2005), galvanized
  sheet table (reproduced in ECCO Manufacturing, *Spiral Pipe and Fittings*
  catalogue rev. W-4b, p. D1-5, "Gauge chart - nominal thickness").
* Weight per square foot: ASTM A653 / A924 galvanized sheet gauge weights
  (galvanized gauge = weight-based: lb/ft2 = 41.82 x nominal inches).
* Round duct gauge by diameter and pressure: SMACNA HVAC DCS 3rd ed.
  Tables 3-5 (positive, to +10 in. wg) and 3-6 (negative), as reproduced in
  the ECCO catalogue p. D1-4 ("Galvanized spiral pipe unreinforced",
  "Reference: HVAC Duct Construction Standards Metal and Flexible - Third
  Edition"). Fittings use the longitudinal-seam column (same page: "Fittings
  shall be of wall thickness not less than that specified for longitudinal
  seam pipe").
* Rectangular duct gauge by largest dimension and static pressure class
  (1/2, 1 and 2 in. wg): International / Michigan Mechanical Code Table
  603.4 (derived from SMACNA), as summarised at
  https://open-exam-prep.com/study-guides/mi-hvac-contractor/duct-design-air-distribution/duct-fabrication-smacna-standards .
  Higher pressure classes need SMACNA Tables 2-1..2-7 (reinforcement
  class by width and spacing), which this library does not tabulate.
* Metric (EN 1506) wall thickness: EN 1506 sets diameters, not walls.
  Estimated: typical European spiral-duct practice (EN 12237 strength
  class A/B) of 0.5 mm to 200 mm, 0.6 mm to 500 mm, 0.8 mm to 800 mm,
  1.0 mm to 1250 mm.
"""

from __future__ import annotations

import math
from typing import Dict, Optional, Tuple

from ..errors import NonStandardSize, PressureClassError

IN = 25.4

# gauge -> (nominal thickness in, weight lb/ft2)
GALV_GAUGE: Dict[int, Tuple[float, float]] = {
    28: (0.0187, 0.781),
    26: (0.0217, 0.906),
    24: (0.0276, 1.156),
    22: (0.0336, 1.406),
    20: (0.0396, 1.656),
    18: (0.0516, 2.156),
    16: (0.0635, 2.656),
    14: (0.0785, 3.281),
    12: (0.1084, 4.531),
    10: (0.1382, 5.781),
}

LB_FT2_TO_KG_M2 = 0.45359237 / 0.09290304  # 4.8824
STEEL_DENSITY = 7850.0  # kg/m3
ZINC_Z275 = 0.275  # kg/m2, EN 10346 Z275 (both sides), ~ ASTM G90

# SMACNA Table 3-5: (max diameter in, longitudinal seam gauge, spiral seam gauge)
ROUND_POSITIVE = [
    (4, 28, 28), (6, 28, 28), (8, 28, 28), (10, 28, 28), (12, 28, 28),
    (14, 28, 28), (15, 28, 28), (16, 26, 26), (18, 26, 26), (20, 24, 26),
    (22, 24, 26), (24, 24, 26), (26, 24, 26), (28, 24, 26), (30, 22, 24),
    (36, 22, 24), (42, 22, 24), (48, 20, 22), (54, 20, 22), (60, 20, 22),
    (66, 18, 22), (72, 18, 20), (78, 18, 20), (84, 18, 20), (90, 18, 20),
    (96, 18, 20),
]  # fmt: skip

# SMACNA Table 3-6: max diameter -> {class: (spiral, longitudinal)}; None = N/A
_N = None
ROUND_NEGATIVE = [
    (4, {-2: (28, 28), -4: (28, 28), -6: (28, 28), -10: (28, 28)}),
    (6, {-2: (28, 28), -4: (28, 28), -6: (28, 28), -10: (28, 28)}),
    (8, {-2: (28, 28), -4: (28, 28), -6: (28, 26), -10: (26, 24)}),
    (10, {-2: (28, 28), -4: (28, 26), -6: (26, 24), -10: (26, 24)}),
    (12, {-2: (28, 26), -4: (26, 24), -6: (24, 24), -10: (24, 22)}),
    (14, {-2: (28, 24), -4: (24, 22), -6: (24, 22), -10: (22, 20)}),
    (16, {-2: (26, 24), -4: (24, 22), -6: (22, 20), -10: (22, 18)}),
    (18, {-2: (24, 22), -4: (22, 20), -6: (22, 20), -10: (20, 18)}),
    (20, {-2: (24, 22), -4: (22, 20), -6: (20, 18), -10: (18, 18)}),
    (22, {-2: (22, 22), -4: (20, 18), -6: (20, 18), -10: (18, 16)}),
    (24, {-2: (22, 20), -4: (20, 18), -6: (18, 18), -10: (18, 16)}),
    (30, {-2: (20, 18), -4: (18, 16), -6: (18, 16), -10: (16, _N)}),
    (36, {-2: (18, 16), -4: (16, _N), -6: (16, _N), -10: (_N, _N)}),
    (42, {-2: (18, 16), -4: (16, _N), -6: (_N, _N), -10: (_N, _N)}),
    (48, {-2: (16, _N), -4: (_N, _N), -6: (_N, _N), -10: (_N, _N)}),
    (54, {-2: (16, _N), -4: (_N, _N), -6: (_N, _N), -10: (_N, _N)}),
]  # fmt: skip

NEGATIVE_CLASSES = (-2, -4, -6, -10)

# IMC / MMC Table 603.4 (SMACNA): largest dimension (in) -> gauge at 0.5 / 1 / 2 in. wg
RECT_GAUGE = [
    (12, {0.5: 26, 1.0: 26, 2.0: 26}),
    (30, {0.5: 26, 1.0: 24, 2.0: 24}),
    (54, {0.5: 24, 1.0: 22, 2.0: 22}),
    (84, {0.5: 22, 1.0: 20, 2.0: 18}),
    (math.inf, {0.5: 20, 1.0: 18, 2.0: 16}),
]
RECT_CLASSES = (0.5, 1.0, 2.0)

# Estimated EN 1506 duct walls (mm): max diameter mm -> wall
METRIC_WALL = [(200, 0.5), (500, 0.6), (800, 0.8), (1250, 1.0)]


def gauge_thickness_mm(gauge: int) -> float:
    if gauge not in GALV_GAUGE:
        raise NonStandardSize(
            f"galvanized gauge {gauge}; choose one of {sorted(GALV_GAUGE, reverse=True)}"
        )
    return GALV_GAUGE[gauge][0] * IN


def gauge_mass_kg_m2(gauge: int) -> float:
    if gauge not in GALV_GAUGE:
        raise NonStandardSize(f"galvanized gauge {gauge}")
    return GALV_GAUGE[gauge][1] * LB_FT2_TO_KG_M2


def metric_mass_kg_m2(wall_mm: float) -> float:
    """Steel sheet plus a Z275 zinc coat (kg/m2)."""
    return STEEL_DENSITY * wall_mm / 1000.0 + ZINC_Z275


def round_gauge(
    diameter_in: float, pressure_inwg: float = 2.0, seam: str = "spiral"
) -> int:
    """SMACNA Table 3-5 / 3-6 gauge for a round duct of ``diameter_in``.

    ``seam``: ``spiral`` or ``longitudinal`` (snap-lock pipe and fittings).
    ``pressure_inwg``: positive up to +10, negative down to -10 (the next
    more severe tabulated class is used)."""
    if seam not in ("spiral", "longitudinal"):
        raise PressureClassError(f"seam {seam!r}; choose spiral or longitudinal")
    p = float(pressure_inwg)
    if p > 10.0:
        raise PressureClassError(
            f"{p:g} in. wg: SMACNA HVAC round tables stop at +10 in. wg; use the "
            "SMACNA Round Industrial Duct Construction Standards"
        )
    if p < -10.0:
        raise PressureClassError(
            f"{p:g} in. wg: SMACNA HVAC round tables stop at -10 in. wg"
        )
    if p >= 0:
        for dmax, lon, spi in ROUND_POSITIVE:
            if diameter_in <= dmax + 1e-9:
                return spi if seam == "spiral" else lon
        raise NonStandardSize(f"diameter {diameter_in:g} in > 96 in (SMACNA Table 3-5)")
    cls = next(c for c in NEGATIVE_CLASSES if p >= c - 1e-9)
    for dmax, row in ROUND_NEGATIVE:
        if diameter_in <= dmax + 1e-9:
            spi, lon = row[cls]
            g = spi if seam == "spiral" else lon
            if g is None:
                break
            return g
    raise NonStandardSize(
        f"{seam} seam round duct {diameter_in:g} in at {cls} in. wg is not "
        "assigned in SMACNA Table 3-6 (N/A); reinforce it or use a heavier "
        "industrial construction"
    )


def rect_gauge(largest_in: float, pressure_inwg: float = 1.0) -> int:
    """IMC Table 603.4 / SMACNA gauge by the largest side (in)."""
    p = abs(float(pressure_inwg))
    cls = next((c for c in RECT_CLASSES if p <= c + 1e-9), None)
    if cls is None:
        raise PressureClassError(
            f"{pressure_inwg:g} in. wg: this library tabulates rectangular gauges to "
            "2 in. wg (IMC Table 603.4); use SMACNA HVAC DCS Tables 2-1..2-7"
        )
    for dmax, row in RECT_GAUGE:
        if largest_in <= dmax + 1e-9:
            return row[cls]
    raise AssertionError("unreachable")


def metric_wall(d_mm: float) -> float:
    for dmax, wall in METRIC_WALL:
        if d_mm <= dmax + 1e-9:
            return wall
    raise NonStandardSize(f"diameter {d_mm:g} mm > 1250 mm (EN 1506 Table 1)")


def wall_for(gauge: Optional[int], wall_mm: Optional[float]) -> Tuple[float, float]:
    """(wall mm, mass kg/m2) from a gauge or a metric wall."""
    if gauge is not None:
        return gauge_thickness_mm(gauge), gauge_mass_kg_m2(gauge)
    assert wall_mm is not None
    return float(wall_mm), metric_mass_kg_m2(float(wall_mm))
