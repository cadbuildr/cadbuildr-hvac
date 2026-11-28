---
name: cadbuildr-hvac
description: Model HVAC ductwork with cadbuildr.hvac — SMACNA-gauged hollow round duct (spiral, snap-lock; 4-24 in and EN 1506 mm), gored/smooth elbows, tees, laterals, reducers, spin-in take-offs, caps, couplings, rectangular duct with TDC/TDF flanges and taps, radius and vaned square elbows, transitions, offsets, round-to-rect lofts, ceiling diffusers, grilles, registers, damper/VAV/AHU envelopes, DuctRun polyline routing with cut list and mass, and equal-friction duct sizing with velocity and aspect-ratio checks.
---

# cadbuildr-hvac

Use it for **any duct or air-distribution model**. Never draw a duct as a
solid box or guess a gauge, slip length or vane count: the library takes
them from SMACNA / EN 1506 / IMC tables, makes the parts hollow at the real
wall, and every end carries a `DuctEnd` interface so `connect` assembles
them (and refuses a wrong size, gender or shape). Needs only
`cadbuildr-foundation`.

```python
from cadbuildr.foundation import show
from cadbuildr.hvac import DuctRun, size_round

s = size_round(250, 0.08)                 # 250 cfm @ 0.08 in. wg/100 ft -> s.size == '9 in'
run = DuctRun([(0, 0, 0), (3000, 0, 0), (3000, 2000, 0)], size=s.size, airflow=250)
run.cut_list(); run.sheet_by_gauge(); run.bom()    # lengths, m2/kg per gauge, grouped parts
assert run.check() == []                  # connected, velocity <= 900 fpm
show(run)
```

## Sizes, gauges, ends

- Round sizes are strings with units: `'4 in'..'24 in'`, EN 1506 `'80 mm'..'1250 mm'`.
  A bare number raises `NonStandardSize`.
- Round gauge: SMACNA Table 3-5/3-6 by diameter, `pressure` (in. wg, +10..-10)
  and seam (`RoundDuct(construction='spiral'|'snap-lock')`); fittings use the
  longitudinal-seam column. Metric walls are estimated (0.5-1.0 mm).
- Rect gauge: IMC 603.4 by the largest side at 0.5 / 1 / 2 in. wg; higher
  classes raise `PressureClassError`.
- Ends: spiral duct = `female` both ends; every round fitting / terminal /
  damper = `male` (2 in slip, EN 1506 overlap). Male goes into female.
  Rect ends = `flange` (TDC/TDF) or `slip` (S-drive), same W x H; at
  `roll=90` W meets H.

```python
from cadbuildr.foundation import Assembly
from cadbuildr.hvac import RoundDuct, RoundElbow, RectDuct, SpinInTakeoff, SquareCeilingDiffuser
asm = Assembly()
trunk = RectDuct(20, 10, 1524, taps=[(700, "bottom", "8 in")])   # real hole + DuctTap "tap_0"
asm.ground(trunk)
spin = SpinInTakeoff("8 in", damper=True); asm.connect(spin.interface("base"), trunk.interface("tap_0"))
drop = RoundDuct("8 in", 600);             asm.connect(drop.interface("end_a"), spin.interface("end"))
diff = SquareCeilingDiffuser("24 in", "8 in"); asm.connect(diff.interface("neck"), drop.interface("end_b"))
assert asm.check() == []
```

## Parts

| Need | Use |
|---|---|
| straight round | `RoundDuct(size, length, construction, pressure)` |
| round elbow | `RoundElbow(size, angle, kind='gored'|'smooth', radius_ratio=1.5)` (gores from SMACNA table) |
| branch | `Tee(size, branch, conical=)`, `Lateral(size, branch)` (45 deg), `SpinInTakeoff(size, conical=, damper=)` |
| size change | `Reducer(size, small, eccentric=)`, `RectTransition(...)`, `RoundToRect(w, h, size)` |
| close / join | `EndCap`, `Coupling`, `RectEndCap` |
| rect | `RectDuct(w, h, length, units, pressure, joint, taps=)`, `RectElbow(w, h, angle, kind='radius'|'square', vanes='small'|'large')`, `RectOffset` |
| terminals | `SquareCeilingDiffuser(face, neck)`, `RoundCeilingDiffuser`, `LinearSlotDiffuser`, `ReturnGrille`, `Register` |
| equipment | `VolumeDamperEnvelope`, `FireDamperEnvelope`, `VAVBoxEnvelope`, `AHUSupplyEnvelope` (`.clearance` = access zone) |
| a whole run | `DuctRun(points, shape='round'|'rect', size, sizes=[per leg], elbow=, airflow=, role='branch'|'main', end='cap')` |
| a demo system | `OfficeSupplySystem(diffusers=4, airflow=250)` |

Each part has `volume_mm3()` (closed form), `sheet_area`, `mass_kg()` (gauge
weight) and `__bom__()`. `RectElbow(kind='square')` vane count =
`ceil(W sqrt2 / spacing) - 1` (SMACNA small 2 in R / 1.5 in, large 4.5 in R / 3.25 in).

## Sizing and checks

```python
from cadbuildr.hvac import friction_rate, size_round, size_rect, equivalent_diameter
friction_rate(800, 14 * 25.4).inwg_per_100ft        # Darcy-Weisbach + Colebrook, eps 0.09 mm
size_round(1000, 1.0, units="m3/h", friction_units="Pa/m", series="metric").size
size_rect(1000, 0.08, height=10).width_mm            # fixed height, Huebscher De
```

Checks (`check()` / `show_dag(...)["checks"]`): `hvac.velocity` (branch
> 900 fpm, main > 1500 fpm, or `max_velocity_fpm`), `hvac.aspect_ratio`
(> 4:1 on any rect part), `hvac.transition_slope` (info, > 30 deg/side).

## Errors

`NonStandardSize`, `PressureClassError`, `NonStandardFitting` (bad angle,
radius, branch > run, smooth elbow too big), `RoutingError` (short leg,
corner > 90 deg, diagonal rect turn), `SizingError`, `EndMismatch`; mates
that do not join raise foundation's `IncompatibleInterfaces`.

## Limits

Spiral lockseam helix, crimp corrugations, TDC corners / cleats, vane
runners and damper linkages are metadata, not geometry. `DuctRun` round runs
are spiral duct with male fittings. Rect reinforcement (SMACNA Tables
2-1..2-7) is not evaluated.
