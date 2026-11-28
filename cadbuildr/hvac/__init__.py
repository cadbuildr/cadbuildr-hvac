"""cadbuildr-hvac: ductwork and air distribution as real hollow sheet metal.

* Round duct (:mod:`.round`): spiral and snap-lock, 4-24 in and EN 1506
  80-1250 mm, SMACNA HVAC DCS Table 3-5 / 3-6 gauges.
* Round fittings (:mod:`.round_fittings`): gored / smooth elbows, tees,
  laterals, reducers, spin-in / conical take-offs, caps, couplings; male
  ends with the real slip length.
* Rectangular duct and fittings (:mod:`.rect`): IMC 603.4 / SMACNA gauges,
  TDC / TDF flanges or S-drive, taps, radius and vaned square elbows,
  transitions, offsets, round-to-rectangular lofts, caps.
* Terminals (:mod:`.terminals`) and equipment envelopes (:mod:`.envelopes`).
* ``DuctRun`` (:mod:`.routing`), sizing (:mod:`.sizing`) and the
  ``OfficeSupplySystem`` demo (:mod:`.demos`).

Every end carries a ``DuctEnd`` interface (:mod:`.interfaces`) and
``assembly.connect`` refuses ends that do not join.
"""

LIBRARY_ID = "hvac"
LIBRARY_NAME = "HVAC ductwork"
LIBRARY_TAB = "HVAC"

from . import interfaces  # noqa: E402,F401  (registers the mate rules)
from .errors import (  # noqa: E402
    DuctError,
    EndMismatch,
    NonStandardFitting,
    NonStandardSize,
    PressureClassError,
    RoutingError,
    SizingError,
)
from .interfaces import (
    DuctEnd,
    DuctTap,
    TapCollar,
    check_ends,
    end_mismatch,
)  # noqa: E402
from .round import RoundDuct  # noqa: E402
from .round_fittings import (  # noqa: E402
    Coupling,
    EndCap,
    Lateral,
    Reducer,
    RoundElbow,
    SpinInTakeoff,
    Tee,
)
from .rect import (  # noqa: E402
    RectDuct,
    RectElbow,
    RectEndCap,
    RectOffset,
    RectTransition,
    RoundToRect,
    vane_count,
)
from .terminals import (  # noqa: E402
    LinearSlotDiffuser,
    Register,
    ReturnGrille,
    RoundCeilingDiffuser,
    SquareCeilingDiffuser,
)
from .envelopes import (  # noqa: E402
    AHUSupplyEnvelope,
    FireDamperEnvelope,
    VAVBoxEnvelope,
    VolumeDamperEnvelope,
)
from .sizing import (  # noqa: E402
    equivalent_diameter,
    friction_rate,
    size_rect,
    size_round,
)
from .routing import DuctRun, route  # noqa: E402
from .demos import OfficeSupplySystem  # noqa: E402
from .tables.gauges import rect_gauge, round_gauge  # noqa: E402
from .tables.sizes import ROUND_SIZES, round_size  # noqa: E402

TOOLBAR = {
    "tab": LIBRARY_TAB,
    "sections": [
        {"id": "round", "label": "Round duct", "items": [
            "RoundDuct", "RoundElbow", "Tee", "Lateral", "Reducer", "SpinInTakeoff",
            "EndCap", "Coupling"]},
        {"id": "rect", "label": "Rectangular duct", "items": [
            "RectDuct", "RectElbow", "RectTransition", "RectOffset", "RoundToRect",
            "RectEndCap"]},
        {"id": "terminals", "label": "Terminals", "items": [
            "SquareCeilingDiffuser", "RoundCeilingDiffuser", "LinearSlotDiffuser",
            "ReturnGrille", "Register"]},
        {"id": "equipment", "label": "Dampers and equipment", "items": [
            "VolumeDamperEnvelope", "FireDamperEnvelope", "VAVBoxEnvelope",
            "AHUSupplyEnvelope"]},
        {"id": "systems", "label": "Runs and systems", "items": [
            "DuctRun", "OfficeSupplySystem"]},
    ],
}  # fmt: skip

__all__ = [
    "LIBRARY_ID",
    "AHUSupplyEnvelope",
    "Coupling",
    "DuctEnd",
    "DuctError",
    "DuctRun",
    "DuctTap",
    "EndCap",
    "EndMismatch",
    "FireDamperEnvelope",
    "Lateral",
    "LinearSlotDiffuser",
    "NonStandardFitting",
    "NonStandardSize",
    "OfficeSupplySystem",
    "PressureClassError",
    "ROUND_SIZES",
    "RectDuct",
    "RectElbow",
    "RectEndCap",
    "RectOffset",
    "RectTransition",
    "Reducer",
    "Register",
    "ReturnGrille",
    "RoundCeilingDiffuser",
    "RoundDuct",
    "RoundElbow",
    "RoundToRect",
    "RoutingError",
    "SizingError",
    "SpinInTakeoff",
    "SquareCeilingDiffuser",
    "TapCollar",
    "Tee",
    "VAVBoxEnvelope",
    "VolumeDamperEnvelope",
    "check_ends",
    "end_mismatch",
    "equivalent_diameter",
    "friction_rate",
    "rect_gauge",
    "round_gauge",
    "round_size",
    "route",
    "size_rect",
    "size_round",
    "vane_count",
]
