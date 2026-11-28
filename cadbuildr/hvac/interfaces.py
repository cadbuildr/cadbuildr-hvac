"""Duct interfaces and mate rules.

* ``DuctEnd(shape, size, d | w, h, gender, joint)`` sits on every duct,
  fitting, terminal and envelope end, +Z pointing out of the end:

  - round slip joints: a ``male`` end (fitting end, snap-lock crimp) goes
    into a ``female`` end (spiral / snap-lock duct bell) of the same size.
    The male anchor is at the shoulder (the stop bead), the female anchor
    on the end face, so mating them inserts the male end by its slip length
    (SMACNA HVAC DCS Fig. 3-1 RT-1; EN 1506 Table 2 overlap);
  - rectangular ends: ``flange`` (TDC / TDF roll-formed flange) mates
    ``flange``; ``slip`` (S and drive cleat) mates ``slip``; same W x H.

* ``DuctTap(d)`` is an opening cut in a duct wall (+Z out of the wall) and
  ``TapCollar(d)`` the base of a spin-in / conical take-off (+Z out of its
  base, toward the duct): same branch diameter.

:func:`end_mismatch` gives the rule's verdict without an assembly.
"""

from __future__ import annotations

import math
from typing import List

from cadbuildr.foundation.interfaces import Interface, Mate, mate_rule, same_value

from .errors import EndMismatch

__all__ = ["DuctEnd", "DuctTap", "TapCollar", "check_ends", "end_mismatch"]

_PAIRS = {
    ("male", "female"),
    ("female", "male"),
    ("flange", "flange"),
    ("slip", "slip"),
}


class DuctEnd(Interface):
    """A duct end (+Z out of the end)."""

    PARAMS = ("shape", "size", "d", "w", "h", "gender", "joint")
    ROLE = "neutral"
    AXISYMMETRIC = True


class DuctTap(Interface):
    """An opening in a duct wall for a branch take-off (+Z out of the wall)."""

    PARAMS = ("d",)
    ROLE = "female"
    AXISYMMETRIC = True


class TapCollar(Interface):
    """The base of a take-off collar (+Z out of the base, into the duct)."""

    PARAMS = ("d",)
    ROLE = "male"
    AXISYMMETRIC = True


def end_mismatch(a: DuctEnd, b: DuctEnd, roll: float = 0.0) -> List[str]:
    """Why two duct ends cannot be joined ([] when they can). Rectangular
    ends mate at a roll that is a multiple of 90 deg; at +-90 the child's W
    lies along the parent's H."""
    pa, pb = a.params, b.params
    why: List[str] = []
    if pa.get("shape") != pb.get("shape"):
        why.append(
            f"{pa.get('shape')} end on a {pb.get('shape')} end: use a transition"
        )
        return why
    ga, gb = pa.get("gender"), pb.get("gender")
    if (ga, gb) not in _PAIRS:
        why.append(
            f"ends {ga} and {gb} do not join (male-female slip, flange-flange, slip-slip)"
        )
    if pa.get("shape") == "round":
        if not same_value(pa.get("d"), pb.get("d"), tol=0.05):
            why.append(f"diameter {pa.get('size')} != {pb.get('size')}: use a reducer")
    else:
        quarter = (float(roll) / 90.0) % 4.0
        if abs(quarter - round(quarter)) > 1e-3:
            why.append(f"rectangular ends clock in 90 deg steps, not roll={roll:g}")
        swapped = round(quarter) % 2 == 1
        wb, hb = (pb.get("h"), pb.get("w")) if swapped else (pb.get("w"), pb.get("h"))
        if not (
            same_value(pa.get("w"), wb, tol=0.05)
            and same_value(pa.get("h"), hb, tol=0.05)
        ):
            turn = " (turned 90 deg)" if swapped else ""
            why.append(
                f"size {pa.get('size')} != {pb.get('size')}{turn}: use a transition"
            )
    return why


def check_ends(a: DuctEnd, b: DuctEnd, roll: float = 0.0) -> None:
    why = end_mismatch(a, b, roll)
    if why:
        raise EndMismatch("; ".join(why))


@mate_rule(DuctEnd, DuctEnd)
def duct_end_to_end(a, b, ctx, roll: float = 0.0):
    """Two duct ends joined on a common axis (slip, flange or cleat joint)."""
    for reason in end_mismatch(a, b, roll):
        ctx.require(False, reason)
    return Mate(rotate=math.radians(float(roll)))


@mate_rule(TapCollar, DuctTap)
def collar_on_tap(collar, tap, ctx, roll: float = 0.0):
    """A take-off collar seated over its opening in the duct wall."""
    ctx.require(
        same_value(collar.params.get("d"), tap.params.get("d"), tol=0.05),
        f"collar for {collar.params.get('d')} mm on a {tap.params.get('d')} mm opening",
    )
    return Mate(rotate=math.radians(float(roll)))
