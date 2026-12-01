# File: test_overhang_shading.py
# Purpose: Independent G.4-G.6 balances and overhang-to-RC integration.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-11-13

"""Independent G.4-G.6 balances and overhang-to-RC integration."""

from importlib.resources import files
from types import SimpleNamespace

import numpy as np
import pytest
from epsm_core import Weather
from epsm_core.specs.facade import OverhangSpec

from epsm_rc import RCSettings, preflight, simulate_building
from epsm_rc.overhang import (
    geometric_factors,
    overhang_angle_deg,
    overhang_factors,
    overhang_geometry,
    overhang_panes,
    shade_irradiance,
)


def settings(**overrides):
    return RCSettings(
        airflow_policy="sensible_only_unlimited_supply",
        ground_policy="conductance_multiplier",
        **overrides,
    )


def weather():
    return Weather.from_epw(files("epsm_rc").joinpath("data/epw/goteborg.epw"))


def channels(direct, sky, ground):
    direct, sky, ground = (np.asarray(v, dtype=float) for v in (direct, sky, ground))
    return {
        "poa_direct": direct,
        "poa_sky_diffuse": sky,
        "poa_ground_diffuse": ground,
        "poa_diffuse": sky + ground,
        "poa_global": direct + sky + ground,
    }


def pane(z_bottom, z_top, facade="f", x0=0.0, x1=4.0):
    # A south-facing pane in the plane y = 0; Core's outward normal is along × up = -y.
    vertices = ((x0, 0, z_bottom), (x1, 0, z_bottom), (x1, 0, z_top), (x0, 0, z_top))
    return {"vertices": vertices, "metadata": {"facade_id": facade, "logical_vertices": vertices}}


def overhang(z, depth, facade="f", x0=-1.0, x1=5.0):
    return {
        "kind": "overhang",
        "facade_id": facade,
        "vertices": ((x0, 0, z), (x1, 0, z), (x1, -depth, z), (x0, -depth, z)),
    }


def test_g4_g5_g6_hand_balance():
    # alpha = 45 deg: tan(alpha) = 1. G.4 at Sh = 30 deg: 1 - 0.5 tan(30) = 0.7113.
    # G.5: 1 - 45/90 = 0.5. Ground reflection is unchanged (G.6).
    original = channels([400.0, 400.0, 0.0], [90.0, 90.0, 0.0], [10.0, 10.0, 0.0])
    result = shade_irradiance(original, np.array([30.0, 70.0, -5.0]), ((1.0, 45.0),))
    f_dir_30 = 1 - 0.5 * np.tan(np.radians(30))
    f_dir_70 = max(0.0, 1 - 0.5 * np.tan(np.radians(70)))
    np.testing.assert_allclose(result["poa_direct"], [400 * f_dir_30, 400 * f_dir_70, 0.0])
    np.testing.assert_allclose(result["poa_sky_diffuse"], [45.0, 45.0, 0.0])
    np.testing.assert_array_equal(result["poa_ground_diffuse"], original["poa_ground_diffuse"])
    np.testing.assert_allclose(
        result["poa_global"],
        result["poa_direct"] + result["poa_sky_diffuse"] + result["poa_ground_diffuse"],
    )
    assert np.isfinite(result["poa_global"]).all()
    # The input is not mutated.
    np.testing.assert_array_equal(original["poa_direct"], [400.0, 400.0, 0.0])


def test_g6_total_factor_matches_standard_form():
    # Fov = (Fdir Rdir + Fdif Rdif + 1 - Rtot) / Rtot with R as fractions of the total.
    direct, sky, ground, altitude, alpha = 300.0, 120.0, 30.0, 40.0, 20.0
    result = shade_irradiance(
        channels([direct], [sky], [ground]), np.array([altitude]), ((1, alpha),)
    )
    total = direct + sky + ground
    f_dir = 1 - 0.5 * np.tan(np.radians(alpha)) / np.tan(np.radians(90 - altitude))
    f_dif = 1 - alpha / 90
    expected = (f_dir * direct / total + f_dif * sky / total + ground / total) * total
    assert result["poa_global"][0] == pytest.approx(expected)


def test_zero_angle_is_identity_and_element_factor_is_area_weighted():
    original = channels([200.0], [50.0], [10.0])
    unshaded = shade_irradiance(original, np.array([35.0]), ((2.0, 0.0),))
    for name in original:
        np.testing.assert_allclose(unshaded[name], original[name])
    direct, diffuse = overhang_factors(np.array([35.0]), ((1.0, 30.0), (3.0, 0.0)))
    single_direct, single_diffuse = overhang_factors(np.array([35.0]), ((1.0, 30.0),))
    assert direct[0] == pytest.approx(0.25 * single_direct[0] + 0.75)
    assert diffuse == pytest.approx(0.25 * single_diffuse + 0.75)


def test_overhang_angle_from_pane_mid_height_to_nearest_edge_above():
    # Pane 1.0-2.0 m (mid 1.5 m); overhang 0.5 m deep at 2.0 m: tan(alpha) = 0.5 / 0.5.
    assert overhang_angle_deg(pane(1.0, 2.0), [overhang(2.0, 0.5)]) == pytest.approx(45.0)
    # Offset above the head, as Figure G.2 measures from mid-height: tan = 0.5 / 1.0.
    assert overhang_angle_deg(pane(1.0, 2.0), [overhang(2.5, 0.5)]) == pytest.approx(
        np.degrees(np.arctan(0.5))
    )
    # The nearest overhang above wins over a deeper, higher one.
    nearest = [overhang(2.0, 0.5), overhang(4.0, 2.0)]
    assert overhang_angle_deg(pane(1.0, 2.0), nearest) == pytest.approx(45.0)


@pytest.mark.parametrize(
    "shade",
    [
        overhang(0.9, 0.5),  # below the pane head
        overhang(2.0, 0.5, facade="other"),  # another facade
        overhang(2.0, 0.5, x0=5.0, x1=8.0),  # does not span the pane centre
    ],
)
def test_overhangs_that_do_not_cover_the_pane_are_ignored(shade):
    assert overhang_angle_deg(pane(1.0, 2.0), [shade]) == 0.0


def test_overhang_panes_keeps_uncovered_panes_for_exact_weighting():
    covered, bare = pane(1.0, 2.0), pane(1.0, 2.0, facade="g")
    resolved = SimpleNamespace(
        shading=[overhang(2.0, 0.5), {"kind": "reveal", "facade_id": "g", "vertices": ()}],
        surfaces=[
            {"name": "wall", "boundary": "Outdoors"},
            {"name": "inner", "boundary": "Internal"},
        ],
        openings=[
            {**covered, "parent": "wall", "area_m2": 4.0, "physical_element_id": "w1"},
            {**bare, "parent": "wall", "area_m2": 2.0, "physical_element_id": "w1"},
            {**bare, "parent": "wall", "area_m2": 2.0, "physical_element_id": "w2"},
            {**covered, "parent": "inner", "area_m2": 4.0, "physical_element_id": "w3"},
        ],
    )
    panes = overhang_panes(resolved)
    assert set(panes) == {"w1"}
    np.testing.assert_allclose(panes["w1"], ((4.0, 45.0), (2.0, 0.0)))


def test_overhang_reduces_window_gain_and_cooling_and_reports_angles(reference_building):
    baseline = simulate_building(reference_building, weather=weather(), settings=settings())
    reference_building.facade = reference_building.facade.updated(
        overhang=OverhangSpec(depth_m=0.6)
    )
    before = reference_building.snapshot().sha256
    shaded = simulate_building(reference_building, weather=weather(), settings=settings())
    assert reference_building.snapshot().sha256 == before
    report = shaded.diagnostics["overhang_shading"]
    assert report["applied"] and report["method"] == "iso13790_hourly_overhang"
    angles = [a for rows in report["overhang_angles_deg"].values() for a in rows]
    assert angles and all(0 < a < 90 for a in angles)
    for name in (
        "window_incident_beam_w",
        "window_incident_sky_diffuse_w",
        "window_solar_heat_gain_w",
    ):
        assert shaded.hourly[name].sum() < baseline.hourly[name].sum()
    np.testing.assert_array_equal(
        shaded.hourly["window_incident_ground_diffuse_w"],
        baseline.hourly["window_incident_ground_diffuse_w"],
    )
    np.testing.assert_array_equal(
        shaded.hourly["opaque_solar_heat_gain_w"], baseline.hourly["opaque_solar_heat_gain_w"]
    )
    assert shaded.scalars["space_heating_demand_kwh"] > baseline.scalars["space_heating_demand_kwh"]
    assert shaded.run_id != baseline.run_id


def test_deeper_overhang_shades_more(reference_building):
    gains = []
    for depth in (0.3, 0.6, 1.2):
        reference_building.facade = reference_building.facade.updated(
            overhang=OverhangSpec(depth_m=depth)
        )
        result = simulate_building(reference_building, weather=weather(), settings=settings())
        gains.append(result.hourly["window_solar_heat_gain_w"].sum())
    assert gains[0] > gains[1] > gains[2]


@pytest.mark.parametrize("thermal_model", ["iso52016_1", "iso13790_5r1c"])
def test_both_thermal_models_accept_overhangs(reference_building, thermal_model):
    reference_building.facade = reference_building.facade.updated(
        overhang=OverhangSpec(depth_m=0.6)
    )
    result = simulate_building(
        reference_building, weather=weather(), settings=settings(thermal_model=thermal_model)
    )
    assert result.diagnostics["overhang_shading"]["applied"]


def test_no_overhang_keeps_existing_results(reference_building):
    plain = simulate_building(reference_building, weather=weather(), settings=settings())
    rejected = simulate_building(
        reference_building,
        weather=weather(),
        settings=settings(overhang_shading_method="reject"),
    )
    assert not plain.diagnostics["overhang_shading"]["applied"]
    for name in plain.hourly:
        np.testing.assert_array_equal(plain.hourly[name], rejected.hourly[name])


def test_reject_refuses_overhangs_and_reveals_follow_facade_method(reference_building):
    reference_building.facade = reference_building.facade.updated(
        overhang=OverhangSpec(depth_m=0.6)
    )
    report = preflight(
        reference_building, weather=weather(), settings=settings(overhang_shading_method="reject")
    )
    assert not report["ready"]
    assert any("facade shading" in row["message"] for row in report["diagnostics"])
    assert preflight(reference_building, weather=weather(), settings=settings())["ready"]
    # Reveals are shaded by facade_shading_method (test_facade_shading.py),
    # and refused with it, with or without an overhang.
    reference_building.facade = reference_building.facade.updated(reveal_depth_m=0.2)
    assert preflight(reference_building, weather=weather(), settings=settings())["ready"]
    rejected = settings(facade_shading_method="reject")
    report = preflight(reference_building, weather=weather(), settings=rejected)
    assert not report["ready"]
    assert any("facade shading" in row["message"] for row in report["diagnostics"])
    with pytest.raises(ValueError, match="facade shading"):
        simulate_building(reference_building, weather=weather(), settings=rejected)


def test_unknown_overhang_method_rejected():
    with pytest.raises(ValueError, match="overhang_shading_method"):
        settings(overhang_shading_method="tables")


def test_geometric_beam_follows_the_shadow_edge():
    # 1 m deep overhang 0.5 m above a 2 m pane facing south (azimuth 180).
    panes = ((1.0, 1.0, 0.5, 2.0),)
    altitude = np.degrees(np.arctan([0.4, 1.0, 1.5, 3.0]))
    direct, _ = geometric_factors(altitude, np.full(4, 180.0), 180.0, panes)
    # Shadow edge d·tan(profile) below the overhang; shaded = (edge - gap) / height.
    np.testing.assert_allclose(direct, [1.0, 0.75, 0.5, 0.0])


def test_geometric_beam_uses_the_profile_angle_off_normal():
    panes = ((1.0, 1.0, 0.5, 2.0),)
    # 45° altitude, sun 60° off the facade normal: tan(profile) = 1 / cos(60°) = 2.
    direct, _ = geometric_factors(np.array([45.0]), np.array([240.0]), 180.0, panes)
    np.testing.assert_allclose(direct, [1 - (2.0 - 0.5) / 2.0])
    behind, _ = geometric_factors(np.array([45.0]), np.array([0.0]), 180.0, panes)
    np.testing.assert_allclose(behind, [1.0])


def test_geometric_sky_diffuse_is_the_isotropic_view_factor():
    d, g, h = 1.0, 0.5, 2.0
    _, diffuse = geometric_factors(np.array([30.0]), np.array([180.0]), 180.0, ((1.0, d, g, h),))
    # Mean over the pane of y / sqrt(y² + d²), checked by quadrature.
    y = np.linspace(g, g + h, 200001)
    assert diffuse == pytest.approx(np.trapezoid(y / np.hypot(y, d), y) / h, rel=1e-9)
    _, uncovered = geometric_factors(np.array([30.0]), np.array([180.0]), 180.0, ((1.0, 0, 0, 1),))
    assert uncovered == 1.0


def test_overhang_geometry_reports_depth_gap_and_height():
    assert overhang_geometry(pane(1.0, 2.0), [overhang(2.5, 0.8)]) == pytest.approx((0.8, 0.5, 1.0))
    assert overhang_geometry(pane(1.0, 2.0), [overhang(0.5, 0.8)]) is None


def test_geometric_method_shades_less_than_g4_g5_in_winter(reference_building):
    reference_building.facade = reference_building.facade.updated(
        overhang=OverhangSpec(depth_m=0.6)
    )
    iso = simulate_building(reference_building, weather=weather(), settings=settings())
    geometric = simulate_building(
        reference_building,
        weather=weather(),
        settings=settings(overhang_shading_method="geometric_profile_angle"),
    )
    report = geometric.diagnostics["overhang_shading"]
    assert report["applied"] and report["method"] == "geometric_profile_angle"
    geometry = [row for rows in report["overhang_geometry_m"].values() for row in rows]
    assert geometry and any(depth > 0 for depth, _, _ in geometry)
    winter = slice(0, 24 * 59)
    assert (
        geometric.hourly["window_solar_heat_gain_w"][winter].sum()
        > iso.hourly["window_solar_heat_gain_w"][winter].sum()
    )
