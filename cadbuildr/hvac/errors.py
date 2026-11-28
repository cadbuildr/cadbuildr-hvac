"""Named errors. Every message says what was wrong and how to fix it."""

from __future__ import annotations

__all__ = [
    "DuctError",
    "EndMismatch",
    "NonStandardFitting",
    "NonStandardSize",
    "PressureClassError",
    "RoutingError",
    "SizingError",
]


class DuctError(ValueError):
    """Base of every cadbuildr.hvac error."""


class NonStandardSize(DuctError):
    """A duct size, gauge or wall the cited tables do not list."""


class PressureClassError(DuctError):
    """A static pressure outside the tabulated construction classes."""


class NonStandardFitting(DuctError):
    """A fitting the standard does not define (bad angle, radius, branch)."""


class RoutingError(DuctError):
    """A polyline that cannot be ducted (short leg, reversal, bad corner)."""


class SizingError(DuctError):
    """A sizing request with no answer (airflow, friction or limits)."""


class EndMismatch(DuctError):
    """Two duct ends that cannot be joined (shape, size, gender, joint)."""
