# Changelog

All notable changes to `cadbuildr-hvac` are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-11-28

### Added

- Round duct: spiral and snap-lock, 4-24 in and EN 1506 80-1250 mm, gauges
  from SMACNA HVAC DCS 3rd ed. Tables 3-5 / 3-6 (positive and negative
  pressure, spiral and longitudinal seam).
- Round fittings: gored and smooth elbows (SMACNA gore count, R = 1.5 D;
  EN 1506 Table 3), straight and conical tees, 45-degree laterals,
  concentric / eccentric reducers, spin-in and conical take-offs (optional
  damper), end caps, couplings; male slip ends (2 in / EN 1506 Table 2).
- Rectangular duct (IMC 603.4 / SMACNA gauges, TDC/TDF flanges or S-drive,
  branch taps), radius and vaned square elbows, transitions, offsets,
  round-to-rectangular lofts, end caps.
- Terminals: square 4-way and round ceiling diffusers, linear slot
  diffusers, return grilles, registers.
- Envelopes: volume damper, fire damper (UL 555), VAV box (NEC 110.26
  working space), AHU supply section; real collars, access clearance.
- `DuctRun` polyline routing with cut list, sheet area / mass by gauge,
  BOM and velocity checks; equal-friction sizing (Darcy-Weisbach +
  Colebrook, Huebscher De); `OfficeSupplySystem` demo.
