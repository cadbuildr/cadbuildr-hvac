# cadbuildr-hvac

## Summary

HVAC ductwork and air distribution as a CADbuildr library
(`pip install cadbuildr-hvac`, `import cadbuildr.hvac`, library id `hvac`).
Every part is hollow sheet metal whose wall is the real gauge, every end has
a `DuctEnd` interface, so `assembly.connect` builds duct systems and
refuses ends that do not join.

- **Round duct** (`RoundDuct`): spiral (lockseam, female both ends) and
  snap-lock (crimped male end, to 2 in. wg); 4-24 in and EN 1506:2007
  Table 1 sizes (80-1250 mm). Gauge from SMACNA *HVAC Duct Construction
  Standards* 3rd ed. Table 3-5 (positive, to +10 in. wg) / 3-6 (negative).
- **Round fittings**: `RoundElbow` gored (SMACNA gore count by R/D) or
  smooth/stamped, R = 1.5 D (EN 1506 Table 3 metric); `Tee` (straight or
  conical), `Lateral` (45-degree wye), `Reducer` (concentric / eccentric),
  `SpinInTakeoff` (straight or conical, optional damper), `EndCap`,
  `Coupling` (4-1/4 in). Male ends have the real slip length (2 in; EN 1506
  Table 2 overlap) beyond a stop bead.
- **Rectangular**: `RectDuct` (IMC 603.4 / SMACNA gauge, TDC / TDF flanges
  as geometry or S-drive, branch `taps=` cut as real holes), `RectElbow`
  (radius, or square with SMACNA single-blade turning vanes and a vane count
  rule), `RectTransition`, `RectOffset`, `RoundToRect` (true ruled loft),
  `RectEndCap`.
- **Terminals**: `SquareCeilingDiffuser` (4-way, louver rings, back pan),
  `RoundCeilingDiffuser`, `LinearSlotDiffuser`, `ReturnGrille`, `Register`
  (opposed-blade damper).
- **Envelopes** (keep-outs with real collars and access clearance):
  `VolumeDamperEnvelope`, `FireDamperEnvelope` (UL 555, NFPA 90A access),
  `VAVBoxEnvelope` (NEC 110.26 working space), `AHUSupplyEnvelope`.
- **Routing**: `DuctRun(points, size=...)` puts elbows at corners,
  reducers / transitions at size changes and straight duct between; gives
  `cut_list()`, `lengths_by_size()`, `sheet_by_gauge()`, `mass_kg`, `bom()`
  and velocity `__checks__`.
- **Sizing** (`sizing.py`, ASHRAE Fundamentals Ch. 21): Darcy-Weisbach +
  Colebrook `friction_rate`, equal-friction `size_round` / `size_rect`,
  Huebscher `equivalent_diameter`; checks `hvac.velocity` (branch > 900 fpm)
  and `hvac.aspect_ratio` (> 4:1).
- **Demo**: `OfficeSupplySystem` (AHU collar, sized trunk, 4 spin-in
  branches with dampers, ceiling diffusers).

```python
from cadbuildr.foundation import show
from cadbuildr.hvac import DuctRun, size_round

s = size_round(250, 0.08)            # 250 cfm at 0.08 in. wg/100 ft -> '9 in'
run = DuctRun([(0, 0, 0), (3000, 0, 0), (3000, 2000, 0)], size=s.size, airflow=250)
print(run.cut_list(), run.sheet_by_gauge())
assert run.check() == []
show(run)
```

```bash
python -m cadbuildr.foundation.library manifest cadbuildr.hvac
echo '{"item": "hvac:RoundElbow", "inputs": {"size": "12 in", "angle": 45}}' | python -m cadbuildr.foundation.library eval
```

Agent recipes: [`SKILL.md`](SKILL.md) (mirror:
`threepointo/skills/libraries/cadbuildr_hvac.md`). Content plan:
`docs/specs/plan_library-content_00003/packages/hvac.md`.

## Tags

cad, python, library, hvac, ductwork, smacna, sheet-metal, air-distribution, duct-sizing

## Status

yellow

## Guidelines

- Every number comes from a cited table (`tables/`) or is listed under
  `Estimated:` in the docstring; fail with named errors (`NonStandardSize`,
  `PressureClassError`, `NonStandardFitting`, `RoutingError`, `SizingError`,
  `EndMismatch`) whose message says the fix.
- Parts are hollow and the wall is the gauge; closed-form `volume_mm3()`,
  `sheet_area` and gauge-weight `mass_kg()` are kept next to the geometry.
- Everything that mates carries `DuctEnd` / `DuctTap` / `TapCollar`;
  assemblies use `ground` / `connect`, never transforms.
- Self-contained (move-ready): depends only on `cadbuildr-foundation`.

## Dependencies

### Upstream

- `cadbuildr-foundation` (library configurables, interfaces, anchors, ops, checks)

### Downstream

- None yet (planned: piping / building-services coordination, architecture MEP zones).
