"""``DuctRun``: duct a polyline.

The polyline is the duct centre line (mm). At every corner the run puts an
elbow whose corner-to-end length is taken off both legs; a size change at
a vertex (``sizes=`` per leg) puts a reducer (round) or transition (rect)
at the start of the new leg; straight duct fills the rest. Every piece is
placed by ``connect`` on its ``DuctEnd`` interfaces (elbows clocked with
``roll=``), so ``check()`` sees a connected run.

* round runs are spiral duct (female both ends) with male-ended fittings:
  gored elbows (any 5-90 deg corner; gore count SMACNA Fig. 3-4, R/D
  chosen from the velocity when ``airflow`` is given) or smooth elbows
  (45 / 90 only); terminations ``open`` or ``cap``;
* rectangular runs: radius or vaned square elbows, turning in whichever
  side lies in the bend plane (easy or hard way), transitions between
  sizes, terminations ``open`` or ``cap``.

Outputs: ``cut_list()`` (straight duct lengths per size), ``sheet_by_gauge()``
(m2 and kg per gauge), ``bom()``, ``mass_kg``.

``__checks__``: ``hvac.velocity`` (warning) when ``airflow`` gives a
velocity over the limit (branch 900 fpm, main 1500 fpm, or
``max_velocity_fpm``); the parts' own ``hvac.aspect_ratio`` warnings are
collected from the tree.
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any, Dict, List, Optional, Sequence, Tuple

from cadbuildr.foundation import Assembly
from cadbuildr.foundation.library import assembly

from . import _geom as g
from ._base import bom_of, rect_label
from .errors import NonStandardFitting, RoutingError
from .rect import RectDuct, RectElbow, RectEndCap, RectTransition
from .round import RoundDuct
from .round_fittings import BEAD_WIDTH, EndCap, Reducer, RoundElbow
from .sizing import airflow_m3s, velocity_issue
from .tables.sizes import IN, r_over_d_for_velocity, round_size

__all__ = ["DuctRun", "route"]

ANGLE_TOL = 0.5
MIN_DUCT = 2 * 2.0 * IN + 25.0  # two slip lengths + 1 in: shortest round piece
MIN_RECT = 50.0
SPACER = 150.0  # duct piece before a reducer (mm)


def _angle(a, b) -> float:
    return math.degrees(math.acos(max(-1.0, min(1.0, g.dot(a, b)))))


@assembly(
    category="HVAC/Routing",
    name="Duct run",
    standard="SMACNA HVAC DCS fittings; ASHRAE Fundamentals Ch. 21 velocities",
    description="Duct a polyline: elbows at corners, reducers / transitions at size changes, straight duct between, cut list, sheet area, mass and BOM.",
    configurations={
        "8 in round L": dict(
            points=[(0, 0, 0), (3000, 0, 0), (3000, 2000, 0)], size="8 in"
        ),
        "10 in round, 45 offset + reduce": dict(
            points=[(0, 0, 0), (2000, 0, 0), (3000, 1000, 0), (5000, 1000, 0)],
            size="10 in",
            sizes=["10 in", "10 in", "8 in"],
        ),
        "24x12 rect L (radius)": dict(
            points=[(0, 0, 0), (3000, 0, 0), (3000, 2500, 0)],
            shape="rect",
            size=(24, 12),
        ),
        "24x12 rect drop (square vaned)": dict(
            points=[(0, 0, 0), (2500, 0, 0), (2500, 0, -1500)],
            shape="rect",
            size=(24, 12),
            elbow="square",
        ),
    },
    example={"points": [(0, 0, 0), (3000, 0, 0), (3000, 2000, 0)], "size": "8 in"},
)
class DuctRun(Assembly):
    """A duct run along a polyline.

    Args:
        points: polyline vertices (x, y, z), mm: the duct centre line.
        shape: round or rect.
        size: round size ('8 in') or rect (W, H) in ``units`` (W horizontal).
        sizes: per-leg sizes (len = legs); a change inserts a reducer /
            transition at the start of that leg.
        elbow: round: gored or smooth; rect: radius or square.
        radius_ratio: elbow R/D (round) or R/W (rect radius elbows).
        units: in or mm for rect sizes.
        pressure: static pressure, in. wg.
        joint: rect transverse joint (TDC, TDF, S-drive).
        airflow: design airflow (for the velocity check and gore choice).
        airflow_units: cfm, m3/h, m3/s or L/s.
        role: branch or main (velocity limit 900 / 1500 fpm).
        max_velocity_fpm: explicit velocity limit.
        start, end: termination: open or cap.
    """

    def __init__(
        self,
        points: List[Tuple[float, float, float]] = (
            (0, 0, 0),
            (3000, 0, 0),
            (3000, 2000, 0),
        ),
        shape: str = "round",
        size: Any = "8 in",
        sizes: Optional[Sequence[Any]] = None,
        elbow: Optional[str] = None,
        radius_ratio: Optional[float] = None,
        units: str = "in",
        pressure: float = 2.0,
        joint: str = "TDC",
        airflow: Optional[float] = None,
        airflow_units: str = "cfm",
        role: str = "branch",
        max_velocity_fpm: Optional[float] = None,
        start: str = "open",
        end: str = "open",
    ):
        if shape not in ("round", "rect"):
            raise RoutingError(f"DuctRun: shape {shape!r}; choose round or rect")
        if role not in ("branch", "main"):
            raise RoutingError(f"DuctRun: role {role!r}; choose branch or main")
        self.shape, self.units, self.joint, self.role = shape, units, joint, role
        self.pressure = (
            float(pressure) if shape == "round" else min(2.0, abs(float(pressure)))
        )
        self.airflow, self.airflow_units = airflow, airflow_units
        self.max_velocity_fpm = max_velocity_fpm
        self.elbow_kind = elbow or ("gored" if shape == "round" else "radius")
        pts = [tuple(float(c) for c in p) for p in points]
        self.points = pts
        legs = self._legs(pts)
        n = len(legs)
        if sizes is None:
            sizes = [size] * n
        if len(sizes) != n:
            raise RoutingError(f"DuctRun: {len(sizes)} sizes for {n} legs")
        self.leg_sizes = [self._norm_size(s) for s in sizes]
        if shape == "round":
            if radius_ratio is None and airflow is not None:
                v = self._velocity_fpm(self.leg_sizes[0])
                radius_ratio = r_over_d_for_velocity(v)
            self.radius_ratio = radius_ratio
        else:
            self.radius_ratio = 1.0 if radius_ratio is None else float(radius_ratio)
        self.legs = legs
        self.pieces: List[Any] = []
        self.ducts: List[Any] = []
        self.fittings: List[Any] = []
        self._build(start, end)

    # -- sizes ---------------------------------------------------------------- #
    def _norm_size(self, s):
        if self.shape == "round":
            return round_size(s)
        if not (isinstance(s, (tuple, list)) and len(s) == 2):
            raise RoutingError(f"DuctRun: rect size {s!r}; give (W, H) in {self.units}")
        return (float(s[0]), float(s[1]))

    def _area_mm2(self, s) -> float:
        if self.shape == "round":
            return math.pi * s.d**2 / 4
        k = IN if self.units == "in" else 1.0
        return s[0] * s[1] * k * k

    def _velocity_fpm(self, s) -> float:
        q = airflow_m3s(self.airflow, self.airflow_units)
        return q / (self._area_mm2(s) * 1e-6) / 0.00508

    def _label(self, s) -> str:
        if self.shape == "round":
            return s.label
        k = IN if self.units == "in" else 1.0
        return rect_label(s[0] * k, s[1] * k)

    # -- planning ------------------------------------------------------------- #
    def _legs(self, pts):
        if len(pts) < 2:
            raise RoutingError("DuctRun: a run needs at least two points")
        legs = []
        for a, b in zip(pts, pts[1:]):
            v = g.sub(b, a)
            if g.norm(v) < 1e-6:
                raise RoutingError(f"DuctRun: zero-length segment at {a}")
            d = g.unit(v)
            if legs and _angle(legs[-1][2], d) < ANGLE_TOL:
                pa = legs[-1]
                legs[-1] = (pa[0], b, pa[2], pa[3] + g.norm(v))
                continue
            if legs and _angle(legs[-1][2], d) > 90.0 + ANGLE_TOL:
                raise RoutingError(
                    f"DuctRun: the corner at {a} turns {_angle(legs[-1][2], d):.0f} deg; "
                    "split it into two corners of at most 90 deg"
                )
            legs.append((a, b, d, g.norm(v)))
        return legs

    # -- piece makers --------------------------------------------------------- #
    def _duct(self, s, length):
        if self.shape == "round":
            return RoundDuct(s.label, length, "spiral", self.pressure)
        return RectDuct(s[0], s[1], length, self.units, self._rect_class(), self.joint)

    def _rect_class(self):
        p = abs(self.pressure)
        return 0.5 if p <= 0.5 else (1.0 if p <= 1.0 else 2.0)

    def _elbow(self, s, angle, in_plane_is_w=True):
        if self.shape == "round":
            if self.elbow_kind == "smooth" and angle not in (45.0, 90.0):
                raise NonStandardFitting(
                    f"DuctRun: a {angle:.0f} deg corner needs a gored elbow (smooth: 45 / 90)"
                )
            return RoundElbow(
                s.label, angle, self.elbow_kind, self.radius_ratio, None, self.pressure
            )
        w, h = (s[0], s[1]) if in_plane_is_w else (s[1], s[0])
        return RectElbow(w, h, angle, self.elbow_kind, self.radius_ratio, "small", self.units,
                         self._rect_class(), self.joint)  # fmt: skip

    # -- building ------------------------------------------------------------- #
    def _place(self, part, end_in, prev, x_target):
        if prev is None:
            d0 = self.legs[0][2]
            self.ground(part.interface(end_in), at=self._cursor, z_axis=g.scale(d0, -1.0),
                        x_axis=x_target)  # fmt: skip
        else:
            roll = g.roll_to(self, prev, x_target) if x_target is not None else 0.0
            self.connect(part.interface(end_in), prev, roll=roll)
        self.pieces.append(part)

    def _build(self, start, end):
        legs = self.legs
        corners = []
        for i in range(1, len(legs)):
            ang = _angle(legs[i - 1][2], legs[i][2])
            if (
                self.shape == "rect"
                and self.elbow_kind == "square"
                and abs(ang - 90) > ANGLE_TOL
            ):
                raise NonStandardFitting(
                    f"DuctRun: square elbows turn 90 deg; the corner at {legs[i][0]} turns {ang:.0f}"
                )
            if ang < 5.0 - 1e-9:
                raise RoutingError(
                    f"DuctRun: corner at {legs[i][0]} turns only {ang:.1f} deg"
                )
            d_in, d_out = legs[i - 1][2], legs[i][2]
            nrm = g.unit(g.sub(d_out, g.scale(d_in, g.dot(d_out, d_in))))
            corners.append({"angle": round(ang, 6), "n": nrm, "at": legs[i][0]})
        d0 = legs[0][2]
        up = (0.0, 0.0, 1.0)
        w_dir = (
            g.unit(g.cross(up, d0)) if abs(g.dot(up, d0)) < 0.99 else (1.0, 0.0, 0.0)
        )
        self._cursor = self.points[0]
        prev = None
        self.plan = []
        for i, (a, b, d, L) in enumerate(legs):
            s = self.leg_sizes[i]
            take_in = corners[i - 1]["take"] if i > 0 else 0.0
            items = []
            if i > 0 and self.leg_sizes[i] != self.leg_sizes[i - 1]:
                items.append(("change", self.leg_sizes[i - 1], s))
            # elbow at the end of this leg
            elbow_obj = None
            if i < len(corners):
                c = corners[i]
                if self.shape == "rect":
                    h_dir = g.cross(d, w_dir)
                    if abs(g.dot(w_dir, c["n"])) > 0.99:
                        in_w = True
                    elif abs(g.dot(h_dir, c["n"])) > 0.99:
                        in_w = False
                    else:
                        raise RoutingError(
                            f"DuctRun: the corner at {c['at']} turns diagonally to the duct sides; "
                            "rectangular elbows turn in the plane of W or H"
                        )
                    c["in_w"] = in_w
                elbow_obj = self._elbow(s, c["angle"], c.get("in_w", True))
                c["take"] = elbow_obj.take
            take_out = elbow_obj.take if elbow_obj is not None else 0.0
            # pieces for this leg
            straight = L - take_in - take_out
            change = None
            if items:
                _, old, new = items[0]
                if self.shape == "round":
                    big, small = (old, new) if old.d > new.d else (new, old)
                    change = Reducer(big.label, small.label, False, self.pressure)
                    spacer = SPACER + 2 * 2.0 * IN
                    straight -= change.length + 2 * BEAD_WIDTH + spacer
                    change_spec = (change, old, spacer, big is old)
                else:
                    change = RectTransition(old[0], old[1], new[0], new[1], None, 0, 0, self.units,
                                            self._rect_class(), self.joint)  # fmt: skip
                    straight -= change.length
                    change_spec = (change, old, 0.0, True)
            minimum = MIN_DUCT if self.shape == "round" else MIN_RECT
            has_before = i > 0 or change is not None
            if (
                straight < -1e-6
                or 1e-3 < straight < minimum
                or (
                    self.shape == "round"
                    and straight <= 1e-3
                    and has_before
                    and elbow_obj is not None
                )
            ):
                raise RoutingError(
                    f"DuctRun: leg {i} ({L:.0f} mm) leaves {straight:.0f} mm of straight duct after "
                    f"its fittings; it needs at least {minimum:.0f} mm (lengthen the leg)"
                )
            self.plan.append({"leg": i, "size": self._label(s), "straight": straight})
            # size change first
            if change is not None:
                ch, old, spacer, big_first = change_spec
                if self.shape == "round":
                    sp = self._duct(old, spacer)
                    prev = self._chain(sp, prev, w_dir)
                    self.ducts.append(sp)
                    a_end, b_end = (
                        ("end_a", "end_b") if big_first else ("end_b", "end_a")
                    )
                    self._place(ch, a_end, prev, None)
                    prev = ch.interface(b_end)
                else:
                    self._place(ch, "end_a", prev, w_dir)
                    prev = ch.interface("end_b")
                self.fittings.append(ch)
            if straight > 1e-3:
                du = self._duct(s, straight)
                prev = self._chain(du, prev, w_dir)
                self.ducts.append(du)
            if elbow_obj is not None:
                c = corners[i]
                self._place(elbow_obj, "end_a", prev, c["n"])
                self.fittings.append(elbow_obj)
                prev = elbow_obj.interface("end_b")
                if self.shape == "rect" and c["in_w"]:
                    # W turned with the bend: it now lies along the elbow's outlet +X
                    w_dir = g.world_frame(self, prev.anchor)[1]
        self.first, self.last = self.pieces[0], self.pieces[-1]
        self._terminate(start, "start")
        self._terminate(end, "end")

    def _chain(self, part, prev, w_dir):
        self._place(part, "end_a", prev, w_dir)
        return part.interface("end_b")

    def _terminate(self, kind, where):
        kind = str(kind).lower()
        if kind == "open":
            return
        if kind != "cap":
            raise RoutingError(
                f"DuctRun: {where} termination {kind!r}; choose open or cap"
            )
        piece = self.first if where == "start" else self.last
        name = "end_a" if where == "start" else "end_b"
        node = piece.interface(name)
        s = self.leg_sizes[0] if where == "start" else self.leg_sizes[-1]
        if self.shape == "round":
            if piece.end_spec(name).params.get("gender") != "female":
                raise RoutingError(
                    f"DuctRun: the {where} piece has a male end; caps fit ducts"
                )
            cap = EndCap(s.label, self.pressure)
        else:
            cap = RectEndCap(s[0], s[1], self.units, self._rect_class(), self.joint)
        self.connect(cap.interface("end_a"), node)
        self.fittings.append(cap)

    # -- outputs -------------------------------------------------------------- #
    @property
    def centerline_length(self) -> float:
        return sum(leg[3] for leg in self.legs)

    def parts(self) -> List[Any]:
        return list(self.ducts) + list(self.fittings)

    def cut_list(self) -> List[Dict[str, Any]]:
        """Straight duct pieces: mark, size, gauge, length (mm)."""
        return [
            {
                "mark": f"D{i}",
                "size": self._label(self._norm_back(p)),
                "gauge": p.gauge_label(),
                "length_mm": round(p.length, 1),
            }
            for i, p in enumerate(self.ducts, 1)
        ]

    def _norm_back(self, p):
        if self.shape == "round":
            return p.size
        k = IN if self.units == "in" else 1.0
        return (p.width / k, p.height / k)

    def lengths_by_size(self) -> Dict[str, float]:
        out: Dict[str, float] = defaultdict(float)
        for row in self.cut_list():
            out[row["size"]] += row["length_mm"]
        return dict(out)

    def sheet_by_gauge(self) -> Dict[str, Dict[str, float]]:
        out: Dict[str, Dict[str, float]] = {}
        for p in self.parts():
            key = p.gauge_label()
            row = out.setdefault(key, {"sheet_m2": 0.0, "mass_kg": 0.0})
            row["sheet_m2"] += p.sheet_area_m2
            row["mass_kg"] += p.mass_kg()
        return {k: {kk: round(vv, 4) for kk, vv in v.items()} for k, v in out.items()}

    @property
    def sheet_area_m2(self) -> float:
        return sum(p.sheet_area_m2 for p in self.parts())

    @property
    def mass_kg(self) -> float:
        return sum(p.mass_kg() for p in self.parts())

    def bom(self) -> List[Dict[str, Any]]:
        return bom_of(self.parts())

    def velocities(self) -> List[Tuple[str, float]]:
        if self.airflow is None:
            return []
        seen = []
        for s in self.leg_sizes:
            lab = self._label(s)
            if all(lab != x[0] for x in seen):
                seen.append((lab, self._velocity_fpm(s)))
        return seen

    def __checks__(self):
        out = []
        for lab, v in self.velocities():
            found = velocity_issue(
                v, self.role, self.max_velocity_fpm, where=f"{lab}: "
            )
            if found:
                out.append(found)
        return out


def route(points, size="8 in", **kwargs) -> DuctRun:
    """Shorthand for :class:`DuctRun`."""
    return DuctRun(points, size=size, **kwargs)
