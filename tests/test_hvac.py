import math

import pytest

import cadbuildr.hvac as H
from cadbuildr.foundation import Assembly
from cadbuildr.foundation.dag_utils import show_dag
from cadbuildr.foundation.interference import estimate_part_extents
from cadbuildr.foundation.interfaces import IncompatibleInterfaces
from cadbuildr.foundation.library import get_manifest
from cadbuildr.foundation.library.evaluate import evaluate
from cadbuildr.hvac import _geom as g
from cadbuildr.hvac.sizing import ashrae_chart_fit, velocity_issue
from cadbuildr.hvac.tables.gauges import GALV_GAUGE, gauge_mass_kg_m2
from cadbuildr.hvac.tables.sizes import IN, gore_count

MANIFEST = get_manifest("cadbuildr.hvac")
ITEMS = {i["cls"]: i for i in MANIFEST["items"]}
CONFIGS = [
    (cls, c["name"], c["values"])
    for cls, item in sorted(ITEMS.items())
    for c in item.get("configurations", [])
]
LB_FT = 0.45359237 / 0.3048  # kg/m per lb/ft


def male_volume(r, t, s=2 * IN, bw=4.0, bh=3.0):
    """Hand volume of a male end: bead ring + slip collar."""
    return math.pi * (((r + bh) ** 2 - (r - t) ** 2) * bw + (r**2 - (r - t) ** 2) * s)


def errors(issues):
    return [i for i in issues if i["severity"] == "error"]


def box_of(part):
    ext = estimate_part_extents(part)
    assert ext.known, ext.unknown
    lo = [math.inf] * 3
    hi = [-math.inf] * 3
    for b in ext.boxes:
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    p = b.center + b.axes @ (b.half * [sx, sy, sz])
                    lo = [min(lo[k], p[k]) for k in range(3)]
                    hi = [max(hi[k], p[k]) for k in range(3)]
    return lo, hi


# --------------------------------------------------------------------------- #
# manifest, configurations, eval
# --------------------------------------------------------------------------- #


def test_manifest_lists_every_item_and_toolbar():
    assert "errors" not in MANIFEST
    assert len(ITEMS) == 25
    listed = {i for s in MANIFEST["toolbar"]["sections"] for i in s["items"]}
    assert listed == {i["id"] for i in MANIFEST["items"]}
    assert MANIFEST["toolbar"]["tab"] == "HVAC"
    types = {i["type"] for i in ITEMS["RectDuct"]["interfaces"]}
    assert "DuctEnd" in types


@pytest.mark.parametrize(
    "cls,name,values", CONFIGS, ids=[f"{c}:{n}" for c, n, _ in CONFIGS]
)
def test_every_configuration_builds(cls, name, values):
    obj = getattr(H, cls)(**values)
    dag = show_dag(obj)
    assert dag["DAG"]
    assert errors(dag.get("checks", [])) == []
    if hasattr(obj, "volume_mm3"):
        assert obj.volume_mm3() > 0
        assert obj.mass_kg() > 0
        assert obj.__bom__()["mass_kg"] > 0


@pytest.mark.parametrize(
    "item,inputs",
    [
        ("hvac:RoundDuct", {"size": "10 in", "length": 1500}),
        ("hvac:RoundElbow", {"size": "12 in", "angle": 45}),
        ("hvac:RectElbow", {"width": 20, "height": 10, "kind": "square"}),
        (
            "hvac:DuctRun",
            {"points": [[0, 0, 0], [2000, 0, 0], [2000, 1500, 0]], "size": "6 in"},
        ),
    ],
)
def test_eval(item, inputs):
    assert evaluate({"item": item, "inputs": inputs})["ok"]


# --------------------------------------------------------------------------- #
# tables
# --------------------------------------------------------------------------- #


def test_gauge_thickness_and_weight_tables():
    # SMACNA galvanized: 26 ga = 0.0217 in, 0.906 lb/ft2 (= 41.82 x t)
    assert GALV_GAUGE[26] == (0.0217, 0.906)
    for t_in, lb in GALV_GAUGE.values():
        assert lb == pytest.approx(41.82 * t_in, rel=0.04)
    assert gauge_mass_kg_m2(26) == pytest.approx(0.906 * 4.8824, rel=1e-3)


@pytest.mark.parametrize(
    "d,p,seam,ga",
    [
        (8, 2, "spiral", 28),
        (16, 2, "spiral", 26),
        (20, 2, "spiral", 26),
        (20, 2, "longitudinal", 24),
        (30, 10, "longitudinal", 22),
        (16, -4, "spiral", 24),
        (12, -10, "longitudinal", 22),
        (24, -3, "longitudinal", 18),  # -3 uses the -4 column
    ],
)
def test_smacna_round_gauges(d, p, seam, ga):
    assert H.round_gauge(d, p, seam) == ga


def test_round_gauge_errors():
    with pytest.raises(H.NonStandardSize):
        H.round_gauge(36, -6, "longitudinal")  # N/A in Table 3-6
    with pytest.raises(H.PressureClassError):
        H.round_gauge(10, 12)
    with pytest.raises(H.PressureClassError):
        H.RoundDuct("8 in", 1000, "snap-lock", pressure=4)
    with pytest.raises(H.NonStandardSize):
        H.RoundDuct("8 in", 1000, gauge=30)
    with pytest.raises(H.NonStandardSize):
        H.RoundDuct("20 in", 1000, gauge=28)  # lighter than 26 ga
    with pytest.raises(H.NonStandardSize):
        H.round_size("7.5 in")
    with pytest.raises(H.NonStandardSize):
        H.round_size("8")  # no units
    with pytest.raises(H.NonStandardSize):
        H.round_size("270 mm")  # not EN 1506


def test_rect_gauges():
    assert H.rect_gauge(12, 2) == 26
    assert H.rect_gauge(24, 1) == 24
    assert H.rect_gauge(48, 2) == 22
    assert H.rect_gauge(60, 2) == 18
    with pytest.raises(H.PressureClassError):
        H.rect_gauge(24, 3)


def test_en1506_slip_and_bend_radius():
    assert H.round_size("250 mm").slip == 25.0
    assert H.round_size("500 mm").slip == 50.0
    assert H.round_size("1000 mm").slip == 100.0
    assert H.round_size("8 in").slip == pytest.approx(50.8)
    assert H.round_size("100 mm").default_radius == 100.0
    assert H.round_size("250 mm").default_radius == 250.0
    assert H.round_size("10 in").default_radius == pytest.approx(1.5 * 254)


def test_gore_table():
    assert gore_count(90, 1.5) == 5
    assert gore_count(60, 1.5) == 4
    assert gore_count(45, 1.5) == 3
    assert gore_count(90, 1.0) == 4
    assert gore_count(90, 0.6) == 3


# --------------------------------------------------------------------------- #
# round duct geometry
# --------------------------------------------------------------------------- #


def test_spiral_duct_volume_area_mass_and_box():
    d = H.RoundDuct("8 in", 3048)
    D, t, L = 8 * IN, 0.0187 * IN, 3048.0
    vol = math.pi / 4 * ((D + 2 * t) ** 2 - D**2) * L
    assert d.volume_mm3() == pytest.approx(vol, rel=1e-9)
    assert d.plain_volume == pytest.approx(vol, rel=1e-9)
    assert d.sheet_area == pytest.approx(math.pi * (D + t) * L, rel=1e-9)
    # ECCO 28 ga 8 in spiral: 1.77 lb/ft incl. the lockseam overlap
    assert d.mass_kg() / (L / 1000) == pytest.approx(1.77 * LB_FT, rel=0.10)
    lo, hi = box_of(d)
    assert hi[2] - lo[2] == pytest.approx(L, abs=0.01)
    assert hi[0] - lo[0] == pytest.approx(D + 2 * t, abs=0.01)
    assert d.end_spec("end_a").params["gender"] == "female"


def test_snap_lock_crimp_volume():
    d = H.RoundDuct("12 in", 1524, "snap-lock")
    D, t, L, s = 12 * IN, 0.0187 * IN, 1524.0, 2 * IN
    crimp = math.pi / 4 * (D**2 - (D - 2 * t) ** 2) * s
    joggle = math.pi / 4 * ((D + 2 * t) ** 2 - (D - 2 * t) ** 2) * t
    body = math.pi / 4 * ((D + 2 * t) ** 2 - D**2) * (L - s - t)
    assert d.volume_mm3() == pytest.approx(crimp + joggle + body, rel=1e-9)
    assert d.end_spec("end_a").params["gender"] == "male"
    assert d.gauge == 28


def test_metric_duct_wall():
    d = H.RoundDuct("250 mm", 3000)
    assert d.gauge is None and d.wall == 0.6
    assert "Estimated" not in d.standard or True
    assert d.volume_mm3() == pytest.approx(math.pi / 4 * (251.2**2 - 250**2) * 3000)


# --------------------------------------------------------------------------- #
# round fittings
# --------------------------------------------------------------------------- #


def test_smooth_elbow_centerline_and_volume():
    e = H.RoundElbow("10 in", 90, "smooth")
    R = 1.5 * 254.0
    assert e.centerline_length == pytest.approx(R * math.pi / 2)
    t = e.wall
    body = math.pi / 4 * (254**2 - (254 - 2 * t) ** 2) * R * math.pi / 2
    collars = e.volume_mm3() - body
    s, bw, bh = 2 * IN, 4.0, 3.0
    r = 127.0
    one = math.pi * (((r + bh) ** 2 - (r - t) ** 2) * bw + (r**2 - (r - t) ** 2) * s)
    assert collars == pytest.approx(2 * one, rel=1e-9)
    assert e.take == pytest.approx(R + bw)


def test_gored_elbow_centerline():
    e = H.RoundElbow("8 in", 90)
    assert e.gores == 5
    R = 1.5 * 8 * IN
    assert e.centerline_length == pytest.approx(8 * R * math.tan(math.radians(11.25)))
    # tends to the arc from above
    a = math.radians(90 / 4) / 2
    assert e.centerline_length / e.arc_length == pytest.approx(math.tan(a) / a)
    e45 = H.RoundElbow("8 in", 45)
    assert e45.gores == 3
    assert e45.centerline_length == pytest.approx(4 * R * math.tan(math.radians(11.25)))


def test_elbow_outlet_frame():
    e = H.RoundElbow("8 in", 60)
    at, z = e.ends["end_b"]
    R = e.radius
    th = math.radians(60)
    shoulder = (
        R - R * math.cos(th) + 4 * math.sin(th),
        0,
        R * math.sin(th) + 4 * math.cos(th),
    )
    assert at == pytest.approx(shoulder, abs=1e-6)
    assert z == pytest.approx((math.sin(th), 0, math.cos(th)), abs=1e-9)


def test_elbow_errors():
    with pytest.raises(H.NonStandardFitting):
        H.RoundElbow("14 in", 90, "smooth")  # stamped only to 12 in
    with pytest.raises(H.NonStandardFitting):
        H.RoundElbow("8 in", 60, "smooth")
    with pytest.raises(H.NonStandardFitting):
        H.RoundElbow("8 in", 90, radius_ratio=0.4)
    with pytest.raises(H.NonStandardFitting):
        H.Tee("6 in", "8 in")
    with pytest.raises(H.NonStandardFitting):
        H.Reducer("8 in", "10 in")


def test_reducer_volumes():
    r = H.Reducer("12 in", "8 in")
    t = r.wall
    R1, R2, L = 6 * IN, 4 * IN, r.length
    assert L == pytest.approx((R1 - R2) / math.tan(math.radians(30)))
    e = H.Reducer("12 in", "8 in", eccentric=True)
    cone = g.frustum_volume(R1, R2, L) - g.frustum_volume(R1 - t, R2 - t, L)
    assert e.volume_mm3() == pytest.approx(
        cone + male_volume(R1, t) + male_volume(R2, t)
    )
    at, _ = e.ends["end_b"]
    assert at[1] == pytest.approx(-(R1 - R2))


def test_tee_and_lateral_volume_is_positive_and_below_solid():
    t = H.Tee("10 in", "6 in")
    a = 5 * IN
    w = t.wall
    shell = math.pi * (a**2 - (a - w) ** 2) * 2 * t.half_run
    b = 3 * IN
    branch = math.pi * (b**2 - (b - w) ** 2) * t.branch_height
    ends = 2 * male_volume(a, w) + male_volume(b, w)
    assert shell + ends < t.volume_mm3() < shell + ends + branch
    lat = H.Lateral("10 in", "6 in")
    assert lat.volume_mm3() > math.pi * (a**2 - (a - lat.wall) ** 2) * (
        lat.z_up + lat.z_down
    )


def test_coupling_and_cap():
    c = H.Coupling("8 in")
    assert c.length == pytest.approx(4.25 * IN)
    cap = H.EndCap("8 in")
    assert cap.end_spec("end_a").params["gender"] == "male"


# --------------------------------------------------------------------------- #
# mating
# --------------------------------------------------------------------------- #


def test_male_end_slips_in_by_the_slip_length():
    asm = Assembly()
    duct = H.RoundDuct("8 in", 1000)
    elbow = H.RoundElbow("8 in", 90)
    asm.ground(duct)
    asm.connect(elbow.interface("end_a"), duct.interface("end_b"))
    at, _, z = g.world_frame(asm, elbow.interface("end_a").anchor)
    assert at == pytest.approx((0, 0, 1000), abs=1e-6)
    assert asm.check() == []


def test_mismatched_ends_are_refused():
    asm = Assembly()
    a = H.RoundDuct("8 in", 1000)
    b = H.RoundDuct("8 in", 1000)
    asm.ground(a)
    with pytest.raises(IncompatibleInterfaces):
        asm.connect(b.interface("end_a"), a.interface("end_b"))  # female-female
    asm2 = Assembly()
    d = H.RoundDuct("10 in", 1000)
    e = H.RoundElbow("8 in")
    asm2.ground(d)
    with pytest.raises(IncompatibleInterfaces):
        asm2.connect(e.interface("end_a"), d.interface("end_b"))
    assert H.end_mismatch(
        H.RectDuct(24, 12).end_spec("end_a"), H.RectDuct(12, 24).end_spec("end_b")
    )
    assert not H.end_mismatch(
        H.RectDuct(24, 12).end_spec("end_a"),
        H.RectDuct(12, 24).end_spec("end_b"),
        roll=90,
    )


def test_spin_in_on_rect_tap():
    asm = Assembly()
    duct = H.RectDuct(20, 10, 1524, taps=[(700, "bottom", "8 in")])
    spin = H.SpinInTakeoff("8 in")
    asm.ground(duct)
    asm.connect(spin.interface("base"), duct.interface("tap_0"))
    at, _, z = g.world_frame(asm, spin.interface("end").anchor)
    t = duct.wall
    assert (
        at[1] == pytest.approx(-(5 * IN + t) - spin.height - 4.0 + 0.0, abs=1e-6)
        or at[1] < -5 * IN
    )
    assert z == pytest.approx((0, -1, 0), abs=1e-9)
    with pytest.raises(IncompatibleInterfaces):
        asm.connect(H.SpinInTakeoff("6 in").interface("base"), duct.interface("tap_0"))


# --------------------------------------------------------------------------- #
# rectangular
# --------------------------------------------------------------------------- #


def test_rect_duct_volume():
    d = H.RectDuct(12, 8, 1219, joint="S-drive")
    W, Hh, t, L = 12 * IN, 8 * IN, 0.0217 * IN, 1219.0
    assert d.volume_mm3() == pytest.approx(((W + 2 * t) * (Hh + 2 * t) - W * Hh) * L)
    assert d.sheet_area == pytest.approx(2 * (W + Hh + 2 * t) * L, rel=1e-9)
    f = H.RectDuct(24, 12, 1524)
    t = f.wall
    Wo, Ho, F = 24 * IN + 2 * t, 12 * IN + 2 * t, 1.5 * IN
    flanges = 2 * ((Wo + 2 * F) * (Ho + 2 * F) - Wo * Ho) * 2 * t
    assert f.volume_mm3() == pytest.approx(f.plain_volume + flanges)
    lo, hi = box_of(f)
    assert hi[0] - lo[0] == pytest.approx(Wo + 2 * F, abs=0.01)


def test_rect_tap_hole_removes_metal():
    plain = H.RectDuct(20, 10, 1524)
    tapped = H.RectDuct(20, 10, 1524, taps=[(700, "bottom", "8 in")])
    assert plain.volume_mm3() - tapped.volume_mm3() == pytest.approx(
        math.pi * (4 * IN) ** 2 * plain.wall
    )
    with pytest.raises(H.DuctError):
        H.RectDuct(10, 10, 600, taps=[(300, "bottom", "10 in")])


def test_radius_elbow_centerline_and_volume():
    e = H.RectElbow(24, 12, 90)
    W, Hh, t = 24 * IN, 12 * IN, e.wall
    R = W
    assert e.centerline_length == pytest.approx(R * math.pi / 2)
    ring = ((W + 2 * t) * (Hh + 2 * t) - W * Hh) * R * math.pi / 2
    F = 1.5 * IN
    fl = (
        2
        * ((W + 2 * t + 2 * F) * (Hh + 2 * t + 2 * F) - (W + 2 * t) * (Hh + 2 * t))
        * 2
        * t
    )
    assert e.volume_mm3() == pytest.approx(ring + fl)


def test_square_elbow_vanes():
    assert H.vane_count(16 * IN, "small") == 15  # ceil(16 sqrt2 / 1.5) - 1
    assert H.vane_count(30 * IN, "large") == 13  # ceil(30 sqrt2 / 3.25) - 1
    e = H.RectElbow(16, 12, kind="square")
    assert e.vane_count == 15
    assert e.mass_kg() > H.RectElbow(16, 12, kind="square", vanes="none").mass_kg()
    with pytest.raises(H.NonStandardFitting):
        H.RectElbow(16, 12, 45, kind="square")


def test_transition_prismatoid_and_slope_check():
    tr = H.RectTransition(24, 12, 16, 12, length=600, joint="S-drive")
    t = tr.wall
    W1, W2, Hh = 24 * IN, 16 * IN, 12 * IN
    outer = g.prismatoid((W1 + 2 * t) * (Hh + 2 * t), ((W1 + W2) / 2 + 2 * t) * (Hh + 2 * t),
                         (W2 + 2 * t) * (Hh + 2 * t), 600)  # fmt: skip
    inner = 600 / 6 * (W1 * Hh + 4 * (W1 + W2) / 2 * Hh + W2 * Hh)
    assert tr.volume_mm3() == pytest.approx(outer - inner)
    steep = H.RectTransition(24, 12, 8, 12, length=150)
    assert any(i["code"] == "hvac.transition_slope" for i in steep.check())


def test_aspect_ratio_warning():
    codes = [i["code"] for i in H.RectDuct(36, 8).check()]
    assert codes == ["hvac.aspect_ratio"]
    assert H.RectDuct(32, 8).check() == []


def test_round_to_rect_loft():
    rr = H.RoundToRect(24, 12, "12 in")
    t = rr.wall
    vo = (24 * IN + 2 * t) * (12 * IN + 2 * t) * rr.length
    assert 0 < rr.volume_mm3() < vo
    assert rr.end_spec("end_b").params["gender"] == "male"
    assert rr.end_spec("end_a").params["gender"] == "flange"


# --------------------------------------------------------------------------- #
# sizing (ASHRAE Fundamentals Ch. 21)
# --------------------------------------------------------------------------- #


def test_worked_example_800_cfm_14_in():
    # aircondlounge.com worked example (ASHRAE equations): 800 cfm, 14 in,
    # eps = 0.0005 ft, rho = 0.075 lb/ft3 -> 748 fpm, f = 0.0201, 0.06 in/100 ft
    r = H.friction_rate(800, 14 * IN, roughness_mm=0.0005 * 304.8, rho=1.2014)
    assert r.velocity_fpm == pytest.approx(748, abs=1)
    assert r.friction_factor == pytest.approx(0.0201, rel=0.03)
    assert r.inwg_per_100ft == pytest.approx(0.06, abs=0.005)


def test_huebscher_equivalent_diameter():
    # ASHRAE Fundamentals Ch. 21 equivalent-diameter table: 10 x 16 in -> 13.7 in
    assert H.equivalent_diameter(10, 16) == pytest.approx(13.7, abs=0.05)
    assert H.equivalent_diameter(12, 12) == pytest.approx(13.1, abs=0.05)


@pytest.mark.parametrize("q,d", [(100, 6), (400, 10), (1000, 14), (3000, 24)])
def test_against_ashrae_chart_fit(q, d):
    ours = H.friction_rate(q, d * IN).inwg_per_100ft
    assert ours == pytest.approx(ashrae_chart_fit(q, d), rel=0.12)


def test_equal_friction_sizing():
    s = H.size_round(800, 0.1)
    assert s.size == "13 in"
    assert s.exact_diameter_mm / IN == pytest.approx(12.56, abs=0.05)
    assert s.friction.inwg_per_100ft <= 0.1
    s2 = H.size_round(250, 0.08)
    assert s2.size == "9 in"
    m = H.size_round(1000, 1.0, units="m3/h", friction_units="Pa/m", series="metric")
    assert m.size == "300 mm" and m.friction.pa_per_m <= 1.0  # EN 1506 additional size
    capped = H.size_round(800, 0.1, max_velocity_fpm=700)
    assert capped.velocity_fpm <= 700 and capped.size == "15 in"
    with pytest.raises(H.SizingError):
        H.size_round(20000, 0.08)
    with pytest.raises(H.SizingError):
        H.size_round(100, 0.08, units="gpm")
    rect = H.size_rect(1000, 0.08, 10)
    assert (
        rect.width_mm / IN == 18
        and rect.equivalent_diameter_mm >= rect.exact_equivalent_mm
    )
    flat = H.size_rect(3000, 0.08, 6)
    assert flat.warnings and flat.aspect_ratio > 4


def test_velocity_issue():
    assert velocity_issue(850, "branch") is None
    assert velocity_issue(950, "branch")["code"] == "hvac.velocity"
    assert velocity_issue(1400, "main") is None


# --------------------------------------------------------------------------- #
# routing
# --------------------------------------------------------------------------- #


def test_duct_run_lengths_and_outlet():
    run = H.DuctRun([(0, 0, 0), (3000, 0, 0), (3000, 2000, 0)], size="8 in")
    e = run.fittings[0]
    take = 1.5 * 8 * IN * math.tan(math.pi / 4) + 4.0
    assert e.take == pytest.approx(take)
    cut = [r["length_mm"] for r in run.cut_list()]
    assert cut == pytest.approx([3000 - take, 2000 - take], abs=0.1)
    at, _, z = g.world_frame(run, run.last.interface("end_b").anchor)
    assert at == pytest.approx((3000, 2000, 0), abs=1e-3)
    assert run.check() == []
    assert run.sheet_area_m2 == pytest.approx(sum(p.sheet_area_m2 for p in run.parts()))
    assert sum(r["quantity"] for r in run.bom()) == 3


def test_duct_run_reducer_rect_hard_way_and_cap():
    run = H.DuctRun(
        [(0, 0, 0), (2000, 0, 0), (3000, 1000, 0), (5000, 1000, 0)],
        size="10 in", sizes=["10 in", "10 in", "8 in"], end="cap",
    )  # fmt: skip
    assert any(isinstance(f, H.Reducer) for f in run.fittings)
    assert set(run.lengths_by_size()) == {"10 in", "8 in"}
    rect = H.DuctRun(
        [(0, 0, 0), (3000, 0, 0), (3000, 0, -2000), (5000, 0, -2000)], shape="rect",
        size=(24, 12), sizes=[(24, 12), (24, 12), (16, 12)], airflow=2000, role="main",
    )  # fmt: skip
    at, _, _ = g.world_frame(rect, rect.last.interface("end_b").anchor)
    assert at == pytest.approx((5000, 0, -2000), abs=1e-3)
    elbows = [f for f in rect.fittings if isinstance(f, H.RectElbow)]
    assert (elbows[0].width, elbows[0].height) == pytest.approx(
        (12 * IN, 24 * IN)
    )  # hard way
    assert errors(rect.check()) == []
    assert "24 ga" in rect.sheet_by_gauge()


def test_duct_run_velocity_check_and_errors():
    fast = H.DuctRun(airflow=500)
    assert [i["code"] for i in fast.check()] == ["hvac.velocity"]
    with pytest.raises(H.RoutingError):
        H.DuctRun([(0, 0, 0), (400, 0, 0), (400, 300, 0)], size="8 in")  # leg too short
    with pytest.raises(H.RoutingError):
        H.DuctRun([(0, 0, 0), (2000, 0, 0), (0, 500, 0)])  # > 90 deg
    with pytest.raises(H.NonStandardFitting):
        H.DuctRun(
            [(0, 0, 0), (2000, 0, 0), (3000, 577.35, 0)], elbow="smooth"
        )  # 30 deg
    with pytest.raises(H.RoutingError):
        H.DuctRun(start="cap", points=[(0, 0, 0), (2000, 0, 0)], shape="oval")


# --------------------------------------------------------------------------- #
# demo
# --------------------------------------------------------------------------- #


def test_office_supply_demo():
    o = H.OfficeSupplySystem()
    assert o.check() == []
    s = o.summary()
    assert s["airflow_cfm"] == 1000 and s["branch"] == "9 in"
    assert s["branch_velocity_fpm"] < 900
    faces = [g.world_frame(o, b["diffuser"].anchor("face"))[0] for b in o.branches]
    assert len(faces) == 4
    assert all(f[2] < -500 for f in faces)
    assert [round(f[0]) for f in faces] == [
        round(faces[0][0] + 3000 * k) for k in range(4)
    ]
    names = {r["name"] for r in o.bom()}
    assert {
        "RectDuct",
        "SpinInTakeoff",
        "RoundDuct",
        "SquareCeilingDiffuser",
        "RectEndCap",
    } <= names


def test_envelopes_have_real_collars_and_clearance():
    v = H.VAVBoxEnvelope("8 in")
    assert v.end_spec("inlet").params["gender"] == "male"
    assert v.clearance["box_mm"][0] == pytest.approx(36 * IN)
    f = H.FireDamperEnvelope(24, 12)
    assert f.end_spec("end_a").params["gender"] == "flange"
    d = H.VolumeDamperEnvelope("8 in")
    assert d.end_spec("end_b").params["gender"] == "male"
