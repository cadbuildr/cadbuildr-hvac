"""Shared part behaviour: duct ends (anchor + ``DuctEnd``), sheet area,
closed-form volume, mass by gauge and the ``__bom__`` record."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

from cadbuildr.foundation import Part

from . import _geom as g
from .interfaces import DuctEnd, DuctTap, TapCollar
from .tables.gauges import wall_for
from .tables.sizes import RoundSize

COLORS = {
    "galvanized": "#a9b0b7",
    "terminal": "#eeeeec",
    "envelope": "#e0a030",
    "vane": "#8d949b",
}


class HvacPart(Part):
    """Base of every hvac part: call :meth:`_setup` first in ``__init__``."""

    def _setup(
        self,
        *,
        standard: str,
        gauge: Optional[int] = None,
        wall: Optional[float] = None,
        estimated: Sequence[str] = (),
        material: str = "galvanized steel (ASTM A653 G90)",
    ):
        self.standard = standard
        self.gauge = gauge
        self.wall, self.mass_per_area = wall_for(gauge, wall)
        self.material_name = material
        self.estimated: List[str] = list(estimated)
        self.ends: Dict[str, Tuple[Tuple[float, ...], Tuple[float, ...]]] = {}
        self.solid_volume = 0.0
        self.sheet_area = 0.0  # mm2 of sheet (one side)

    # -- ends ------------------------------------------------------------- #
    def _end(self, name, at, z_axis, x_axis=None, **params):
        z = g.unit(z_axis)
        x = g.unit(x_axis) if x_axis is not None else g.any_perpendicular(z)
        g.anchor(self, name, at, z, x)
        self.ends[name] = (tuple(float(v) for v in at), z)
        self.add_interface(DuctEnd(**params), name)
        return self.interface(name)

    def _round_end(self, name, at, z_axis, size: RoundSize, gender, x_axis=None):
        return self._end(
            name, at, z_axis, x_axis, shape="round", size=size.label, d=round(size.d, 3),
            gender=gender, joint="slip",
        )  # fmt: skip

    def _rect_end(self, name, at, z_axis, w, h, joint, x_axis=None, label=None):
        gender = "flange" if joint in ("TDC", "TDF") else "slip"
        return self._end(
            name, at, z_axis, x_axis, shape="rect", size=label or rect_label(w, h),
            w=round(w, 3), h=round(h, 3), gender=gender, joint=joint,
        )  # fmt: skip

    def _tap(self, name, at, z_axis, d, x_axis=None):
        g.anchor(self, name, at, z_axis, x_axis)
        self.add_interface(DuctTap(d=round(d, 3)), name)

    def _collar(self, name, at, z_axis, d, x_axis=None):
        g.anchor(self, name, at, z_axis, x_axis)
        self.add_interface(TapCollar(d=round(d, 3)), name)

    def end_spec(self, name: str) -> DuctEnd:
        return self.interface(name).spec

    # -- quantities ------------------------------------------------------- #
    def volume_mm3(self) -> float:
        """Closed-form solid (metal) volume of the modelled geometry, mm3."""
        return float(self.solid_volume)

    @property
    def sheet_area_m2(self) -> float:
        return self.sheet_area * 1e-6

    def mass_kg(self) -> float:
        """Sheet area x the gauge's weight per area (SMACNA weight basis)."""
        return self.sheet_area_m2 * self.mass_per_area

    def gauge_label(self) -> str:
        return f"{self.gauge} ga" if self.gauge is not None else f"{self.wall:g} mm"

    def __bom__(self) -> Dict[str, Any]:
        record = {
            "name": type(self).__name__,
            "description": self.describe(),
            "standard": self.standard,
            "material": self.material_name,
            "gauge": self.gauge_label(),
            "quantity": 1,
            "sheet_area_m2": round(self.sheet_area_m2, 4),
            "mass_kg": round(self.mass_kg(), 3),
            "mass_source": "computed",
        }
        if self.estimated:
            record["estimated"] = list(self.estimated)
        return record

    def describe(self) -> str:
        return type(self).__name__


def rect_label(w: float, h: float) -> str:
    wi, hi = w / 25.4, h / 25.4
    if abs(wi - round(wi)) < 1e-6 and abs(hi - round(hi)) < 1e-6:
        return f"{round(wi)}x{round(hi)} in"
    return f"{w:g}x{h:g} mm"


def bom_of(parts) -> List[Dict[str, Any]]:
    """Group part BOM records by description."""
    rows: Dict[str, Dict[str, Any]] = {}
    for p in parts:
        rec = p.__bom__()
        key = rec["description"]
        if key in rows:
            rows[key]["quantity"] += 1
            rows[key]["mass_kg"] = round(rows[key]["mass_kg"] + rec["mass_kg"], 3)
            rows[key]["sheet_area_m2"] = round(
                rows[key].get("sheet_area_m2", 0) + rec.get("sheet_area_m2", 0), 4
            )
        else:
            rows[key] = dict(rec)
    return list(rows.values())
