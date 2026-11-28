"""Demo: a small office supply system.

AHU supply collar -> rectangular trunk (equal-friction sized) with one
bottom tap per section -> spin-in take-off with damper -> round drop
(equal-friction sized) -> 4-way ceiling diffuser. Everything is placed
with ``ground`` / ``connect`` on the library interfaces, so ``check()``
sees a fully connected tree, plus the velocity and aspect-ratio checks.
"""

from __future__ import annotations

from typing import Any, Dict, List

from cadbuildr.foundation import Assembly
from cadbuildr.foundation.library import Num, OneOf, assembly

from . import _geom as g
from ._base import bom_of
from .envelopes import AHUSupplyEnvelope
from .errors import DuctError
from .rect import RectDuct, RectEndCap
from .round import RoundDuct
from .round_fittings import SpinInTakeoff
from .sizing import size_rect, size_round, velocity_issue
from .tables.sizes import IN
from .terminals import FACES_IN, SquareCeilingDiffuser

__all__ = ["OfficeSupplySystem"]

W_DIR = (0.0, 1.0, 0.0)  # trunk width horizontal (world +Y)


@assembly(
    category="HVAC/Demos",
    name="Office supply system",
    standard="SMACNA HVAC DCS construction; ASHRAE Fundamentals Ch. 21 equal friction",
    description="AHU collar, equal-friction rectangular trunk, four spin-in branches with dampers and 24 in ceiling diffusers, all connected.",
    configurations={
        "4 x 250 cfm": dict(diffusers=4, airflow=250),
        "3 x 180 cfm, 0.1 in/100 ft": dict(diffusers=3, airflow=180, friction=0.1),
    },
    example={"diffusers": 4, "airflow": 250},
)
class OfficeSupplySystem(Assembly):
    """Office supply: trunk along +X at the origin height, branches down.

    Args:
        diffusers: number of branches / diffusers (1-8).
        airflow: airflow per diffuser, cfm.
        friction: equal-friction design rate, in. wg / 100 ft.
        spacing: trunk section length = diffuser spacing (mm).
        drop: round drop length from spin-in to diffuser (mm).
        trunk_height: trunk inside height, in (width is sized).
        face: diffuser face size.
    """

    def __init__(
        self,
        diffusers: Num(min=1, max=8, step=1) = 4,
        airflow: Num(min=50, max=600, step=10) = 250,
        friction: Num(min=0.04, max=0.2, step=0.01) = 0.08,
        spacing: Num(min=1500, max=6000, step=100) = 3000.0,
        drop: Num(min=300, max=3000, step=50) = 600.0,
        trunk_height: Num(min=6, max=24, step=1) = 10,
        face: OneOf[list(FACES_IN)] = "24 in",
    ):
        n = int(diffusers)
        if not 1 <= n <= 8:
            raise DuctError(f"OfficeSupplySystem: {diffusers} diffusers; make 1-8")
        q = float(airflow)
        self.airflow_total = q * n
        self.trunk_sizing = size_rect(self.airflow_total, friction, trunk_height)
        self.branch_sizing = size_round(q, friction)
        W = round(self.trunk_sizing.width_mm / IN)
        H = float(trunk_height)
        bsize = self.branch_sizing.size
        self.ahu = AHUSupplyEnvelope(W, H)
        self.ground(self.ahu, z_axis=(1.0, 0.0, 0.0), x_axis=W_DIR, at=(0.0, 0.0, 0.0))
        prev = self.ahu.interface("supply")
        self.trunk: List[RectDuct] = []
        self.branches: List[Dict[str, Any]] = []
        for k in range(n):
            sec = RectDuct(
                W, H, float(spacing), taps=[(float(spacing) / 2, "bottom", bsize)]
            )
            self.connect(
                sec.interface("end_a"), prev, roll=g.roll_to(self, prev, W_DIR)
            )
            prev = sec.interface("end_b")
            self.trunk.append(sec)
            spin = SpinInTakeoff(bsize, damper=True)
            self.connect(spin.interface("base"), sec.interface("tap_0"))
            duct = RoundDuct(bsize, float(drop))
            self.connect(duct.interface("end_a"), spin.interface("end"))
            diff = SquareCeilingDiffuser(face, bsize, airflow_cfm=q)
            self.connect(diff.interface("neck"), duct.interface("end_b"))
            self.branches.append({"takeoff": spin, "duct": duct, "diffuser": diff})
        self.cap = RectEndCap(W, H)
        self.connect(
            self.cap.interface("end_a"), prev, roll=g.roll_to(self, prev, W_DIR)
        )

    def parts(self) -> List[Any]:
        out: List[Any] = [self.ahu, *self.trunk, self.cap]
        for b in self.branches:
            out += [b["takeoff"], b["duct"], b["diffuser"]]
        return out

    def bom(self) -> List[Dict[str, Any]]:
        return bom_of(self.parts())

    def summary(self) -> Dict[str, Any]:
        return {
            "airflow_cfm": self.airflow_total,
            "trunk": f"{self.trunk[0].describe()} (De {self.trunk_sizing.equivalent_diameter_mm / IN:.1f} in)",
            "trunk_velocity_fpm": round(self.trunk_sizing.velocity_fpm),
            "branch": self.branch_sizing.size,
            "branch_velocity_fpm": round(self.branch_sizing.velocity_fpm),
            "branch_friction_inwg_100ft": round(
                self.branch_sizing.friction.inwg_per_100ft, 3
            ),
        }

    def __checks__(self):
        out = []
        for role, v in (
            ("main", self.trunk_sizing.velocity_fpm),
            ("branch", self.branch_sizing.velocity_fpm),
        ):
            found = velocity_issue(v, role, where="office supply ")
            if found:
                out.append(found)
        return out
