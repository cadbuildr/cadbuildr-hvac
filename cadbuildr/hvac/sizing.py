"""Duct sizing: friction loss, equal-friction sizing, equivalent diameter
and velocity limits.

Method (ASHRAE Handbook - Fundamentals, Ch. 21 "Duct Design"):

* Darcy-Weisbach: dp/L = (f / D) * rho V^2 / 2;
* Colebrook: 1/sqrt(f) = -2 log10(eps / (3.7 D) + 2.51 / (Re sqrt(f))),
  solved by fixed-point iteration;
* Re = rho V D / mu; standard air rho = 1.204 kg/m3, mu = 1.81e-5 Pa s
  (20 C, 101.325 kPa);
* roughness: galvanized steel, eps = 0.09 mm (0.0003 ft, the handbook's
  "medium smooth" category for galvanized round and rectangular duct);
* Huebscher equivalent diameter of a rectangular duct:
  De = 1.30 (a b)^0.625 / (a + b)^0.25.

Equal friction: the smallest standard size whose friction at the design
airflow does not exceed the target (e.g. 0.08 in. wg / 100 ft), optionally
also under a velocity cap.

Cross-checks in the tests: the ASHRAE friction chart curve fit
dh = 0.109136 q^1.9 / d^5.02 (in. wg/100 ft, cfm, in; Engineering Toolbox,
"Air Ducts - Friction Loss Diagram"), and a worked example (800 cfm in a
14 in galvanized duct: V = 748 fpm, 0.06 in. wg / 100 ft with eps =
0.0005 ft; aircondlounge.com "Duct Friction Loss Formula", citing ASHRAE
Fundamentals).

Velocity limits (``__checks__`` of :class:`~cadbuildr.hvac.routing.DuctRun`
and the demo): branch ducts warn above 900 fpm (ACCA Manual D supply
branch limit); mains above 1500 fpm (Estimated: typical low-velocity
commercial main limit; ASHRAE Fundamentals Ch. 21 leaves the choice to
the acoustic design). Both are inputs.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

from cadbuildr.foundation.checks import issue

from .errors import SizingError
from .tables.sizes import IMPERIAL_IN, IN, METRIC_MM

__all__ = [
    "BRANCH_VELOCITY_FPM",
    "MAIN_VELOCITY_FPM",
    "FrictionResult",
    "RectSizing",
    "RoundSizing",
    "airflow_m3s",
    "ashrae_chart_fit",
    "equivalent_diameter",
    "friction_rate",
    "size_rect",
    "size_round",
    "velocity_issue",
]

RHO = 1.204
MU = 1.81e-5
EPS_GALV = 0.09  # mm
PA_PER_INWG = 249.08891
M_PER_100FT = 30.48
CFM = 0.00047194745  # m3/s
FPM = 0.00508  # m/s
INWG100 = PA_PER_INWG / M_PER_100FT  # Pa/m per in. wg/100 ft (8.172)

BRANCH_VELOCITY_FPM = 900.0
MAIN_VELOCITY_FPM = 1500.0


def airflow_m3s(airflow: float, units: str = "cfm") -> float:
    if units == "cfm":
        return float(airflow) * CFM
    if units in ("m3/h", "m³/h"):
        return float(airflow) / 3600.0
    if units in ("m3/s", "m³/s"):
        return float(airflow)
    if units in ("L/s", "l/s"):
        return float(airflow) / 1000.0
    raise SizingError(f"airflow units {units!r}; choose cfm, m3/h, m3/s or L/s")


def _friction_units(value: float, units: str) -> float:
    """Target friction to Pa/m."""
    if units in ("in.wg/100ft", "in/100ft"):
        return float(value) * INWG100
    if units == "Pa/m":
        return float(value)
    raise SizingError(f"friction units {units!r}; choose in.wg/100ft or Pa/m")


def colebrook(re: float, rel_rough: float) -> float:
    if re < 2300:
        return 64.0 / max(re, 1e-9)
    f = 0.02
    for _ in range(60):
        nf = (-2.0 * math.log10(rel_rough / 3.7 + 2.51 / (re * math.sqrt(f)))) ** -2
        if abs(nf - f) < 1e-12:
            break
        f = nf
    return f


@dataclass(frozen=True)
class FrictionResult:
    diameter_mm: float
    airflow_m3s: float
    velocity_ms: float
    velocity_fpm: float
    reynolds: float
    friction_factor: float
    pa_per_m: float
    inwg_per_100ft: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def friction_rate(
    airflow: float,
    diameter_mm: float,
    units: str = "cfm",
    roughness_mm: float = EPS_GALV,
    rho: float = RHO,
    mu: float = MU,
) -> FrictionResult:
    """Friction loss of ``airflow`` in a round duct of inside diameter
    ``diameter_mm`` (Darcy-Weisbach + Colebrook)."""
    q = airflow_m3s(airflow, units)
    d = float(diameter_mm) / 1000.0
    if q <= 0 or d <= 0:
        raise SizingError("friction_rate: airflow and diameter must be positive")
    v = q / (math.pi * d * d / 4.0)
    re = rho * v * d / mu
    f = colebrook(re, roughness_mm / 1000.0 / d)
    dpl = f / d * rho * v * v / 2.0
    return FrictionResult(
        diameter_mm=float(diameter_mm),
        airflow_m3s=q,
        velocity_ms=v,
        velocity_fpm=v / FPM,
        reynolds=re,
        friction_factor=f,
        pa_per_m=dpl,
        inwg_per_100ft=dpl / INWG100,
    )


def ashrae_chart_fit(q_cfm: float, d_in: float) -> float:
    """Curve fit of the ASHRAE friction chart, in. wg / 100 ft."""
    return 0.109136 * q_cfm**1.9 / d_in**5.02


def _solve_diameter(
    q_m3s: float, target_pa_m: float, eps: float, rho: float, mu: float
) -> float:
    """Exact round diameter (mm) giving ``target_pa_m`` (bisection)."""
    lo, hi = 10.0, 5000.0

    def fr(dmm):
        return friction_rate(q_m3s, dmm, "m3/s", eps, rho, mu).pa_per_m

    if fr(hi) > target_pa_m:
        raise SizingError("airflow too large for a 5 m duct at that friction rate")
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        if fr(mid) > target_pa_m:
            lo = mid
        else:
            hi = mid
    return hi


@dataclass(frozen=True)
class RoundSizing:
    size: str
    diameter_mm: float
    exact_diameter_mm: float
    friction: FrictionResult
    target_pa_per_m: float
    method: str = (
        "equal friction, Darcy-Weisbach + Colebrook (ASHRAE Fundamentals Ch. 21)"
    )

    @property
    def velocity_fpm(self) -> float:
        return self.friction.velocity_fpm

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["friction"] = self.friction.to_dict()
        return d


def size_round(
    airflow: float,
    friction: float = 0.08,
    units: str = "cfm",
    friction_units: str = "in.wg/100ft",
    series: str = "imperial",
    max_velocity_fpm: Optional[float] = None,
    roughness_mm: float = EPS_GALV,
    rho: float = RHO,
    mu: float = MU,
) -> RoundSizing:
    """Equal-friction round duct: the smallest stock size (4-24 in, or EN
    1506 80-1250 mm) with friction <= ``friction`` (and velocity <=
    ``max_velocity_fpm`` when given)."""
    q = airflow_m3s(airflow, units)
    target = _friction_units(friction, friction_units)
    if target <= 0 or q <= 0:
        raise SizingError("size_round: airflow and friction must be positive")
    exact = _solve_diameter(q, target, roughness_mm, rho, mu)
    if series == "imperial":
        cands = [(f"{d} in", d * IN) for d in IMPERIAL_IN]
    elif series == "metric":
        cands = [(f"{d} mm", float(d)) for d in METRIC_MM]
    else:
        raise SizingError(f"series {series!r}; choose imperial or metric")
    for label, dmm in cands:
        fr = friction_rate(q, dmm, "m3/s", roughness_mm, rho, mu)
        if fr.pa_per_m <= target * (1 + 1e-9) and (
            max_velocity_fpm is None or fr.velocity_fpm <= max_velocity_fpm
        ):
            return RoundSizing(label, dmm, exact, fr, target)
    raise SizingError(
        f"size_round: {airflow:g} {units} needs a {exact:.0f} mm duct, larger than the "
        f"largest {series} stock size; split the airflow or use rectangular duct"
    )


def equivalent_diameter(a: float, b: float) -> float:
    """Huebscher circular equivalent of an a x b rectangular duct (same units)."""
    return 1.30 * (a * b) ** 0.625 / (a + b) ** 0.25


@dataclass(frozen=True)
class RectSizing:
    width_mm: float
    height_mm: float
    equivalent_diameter_mm: float
    exact_equivalent_mm: float
    friction: FrictionResult
    velocity_fpm: float
    aspect_ratio: float
    warnings: List[str]

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["friction"] = self.friction.to_dict()
        return d


def size_rect(
    airflow: float,
    friction: float = 0.08,
    height: float = 12.0,
    units: str = "cfm",
    friction_units: str = "in.wg/100ft",
    dim_units: str = "in",
    max_aspect: float = 4.0,
    roughness_mm: float = EPS_GALV,
) -> RectSizing:
    """Equal-friction rectangular duct of fixed ``height``: the narrowest
    whole-inch (or 25 mm) width whose Huebscher De meets the target.
    ``warnings`` lists an aspect ratio over ``max_aspect``."""
    q = airflow_m3s(airflow, units)
    target = _friction_units(friction, friction_units)
    step = IN if dim_units == "in" else 25.0
    h = float(height) * (IN if dim_units == "in" else 1.0)
    exact = _solve_diameter(q, target, roughness_mm, RHO, MU)
    for k in range(3, int(100 * IN / step)):
        w = k * step
        de = equivalent_diameter(w, h)
        if de >= exact - 1e-9:
            fr = friction_rate(q, de, "m3/s", roughness_mm)
            v = q / (w * h * 1e-6) / FPM
            ar = max(w, h) / min(w, h)
            warn = []
            if ar > max_aspect + 1e-9:
                warn.append(
                    f"aspect ratio {ar:.1f}:1 > {max_aspect:g}:1; increase the height"
                )
            return RectSizing(w, h, de, exact, fr, v, ar, warn)
    raise SizingError("size_rect: no width up to 100 in meets the friction target")


def velocity_issue(
    velocity_fpm: float,
    role: str = "branch",
    limit_fpm: Optional[float] = None,
    where: str = "",
    components=(),
) -> Optional[Dict[str, Any]]:
    """A ``hvac.velocity`` warning when ``velocity_fpm`` exceeds the limit."""
    limit = (
        limit_fpm
        if limit_fpm is not None
        else (BRANCH_VELOCITY_FPM if role == "branch" else MAIN_VELOCITY_FPM)
    )
    if velocity_fpm <= limit + 0.5:  # round to the fpm
        return None
    src = (
        "ACCA Manual D branch limit"
        if role == "branch"
        else "low-velocity main limit (Estimated)"
    )
    return issue(
        "warning",
        "hvac.velocity",
        f"{where}{role} velocity {velocity_fpm:.0f} fpm > {limit:.0f} fpm ({src})",
        components=components,
        fix="use the next larger size or lower the airflow",
        delta={"fpm": round(velocity_fpm - limit, 1)},
    )
