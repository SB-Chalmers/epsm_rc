# File: test_facade_shading.py
# Purpose: Sampled-shadow shading of windows by fins, reveals and balconies.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-11-30

"""Sampled-shadow shading of windows by fins, reveals and balconies.

Notes
-----
Geometry checks use hand-solvable shadows: a fin at a pane edge shades the
share ``depth · tan(azimuth difference) / width``, an infinitely wide overhang
matches the closed form of :mod:`epsm_rc.overhang`, and the sky view of a
pane between two infinitely tall fins follows from the crossed-strings rule.
Platform checks run the illustrative reference building with balconies and
reveals.
"""

from importlib.resources import files
from types import SimpleNamespace

import numpy as np
import pytest
from epsm_core import Weather
from epsm_core.specs.facade import BalconySpec, OverhangSpec

from epsm_rc import RCSettings, preflight, simulate_building
from epsm_rc.facade_shading import (
    element_factors,
    relevant_shades,
    shaded_panes,
    sky_view_share,
    sunlit_fraction,
)
from epsm_rc.overhang import geometric_factors

# A 3 m x 2 m pane facing south in the plane y = 0 (outward -y), sill 0.2 m.
PANE = np.array([[0, 0, 0.2], [3, 0, 0.2], [3, 0, 2.2], [0, 0, 2.2]], float)


def fin(x, depth=1.0, bottom=0.0, top=2.7):
    return np.array([[x, 0, bottom], [x, -depth, bottom], [x, -depth, top], [x, 0, top]], float)


def slab(z, depth=1.0, x0=0.0, x1=3.0):
    return np.array([[x0, 0, z], [x1, 0, z], [x1, -depth, z], [x0, -depth, z]], float)


def settings(**overrides):
    return RCSettings(
        airflow_policy="sensible_only_unlimited_supply",
        ground_policy="conductance_multiplier",
        **overrides,
    )


def weather():
    return Weather.from_epw(files("epsm_rc").joinpath("data/epw/goteborg.epw"))


@pytest.mark.parametrize("offset_deg", [10.0, 30.0, 45.0])
def test_side_fin_shadow_matches_hand_geometry(offset_deg):
    # Fin at the west edge (x = 0); sun west of the normal casts its shadow east.
    lit, _ = sunlit_fraction(
        PANE, (fin(0.0),), np.array([0.0]), np.array([180.0 + offset_deg]), 180.0
    )
    shaded = min(1.0 * np.tan(np.radians(offset_deg)) / 3.0, 1.0)
    assert lit[0] == pytest.approx(1 - shaded, abs=1 / 32)
    # From the east the fin's shadow falls off the pane.
    lit, _ = sunlit_fraction(
        PANE, (fin(0.0),), np.array([0.0]), np.array([180.0 - offset_deg]), 180.0
    )
    assert lit[0] == 1.0


def test_sun_behind_or_below_leaves_the_pane_unshaded():
    lit, _ = sunlit_fraction(
        PANE, (fin(0.0), slab(2.7)), np.array([30.0, -5.0]), np.array([0.0, 180.0]), 180.0
    )
    np.testing.assert_array_equal(lit, [1.0, 1.0])


def test_wide_overhang_matches_the_closed_form():
    altitude = np.array([20.0, 40.0, 55.0, 70.0])
    azimuth = np.array([180.0, 200.0, 150.0, 185.0])
    lit, sky = sunlit_fraction(PANE, (slab(2.7, x0=-200, x1=200),), altitude, azimuth, 180.0)
    direct, diffuse = geometric_factors(altitude, azimuth, 180.0, ((1.0, 1.0, 0.5, 2.0),))
    np.testing.assert_allclose(lit, direct, atol=1 / 20)
    assert sky == pytest.approx(diffuse, abs=0.01)


def test_fins_and_overhang_shade_their_union_once():
    # Sun 30° west of normal at 45° altitude: a wide overhang and the west fin
    # overlap in the pane's upper west corner.
    altitude, azimuth = np.array([45.0]), np.array([210.0])
    wide = slab(2.7, x0=-5.0, x1=8.0)
    alone = [
        1 - sunlit_fraction(PANE, (shade,), altitude, azimuth, 180.0)[0][0]
        for shade in (wide, fin(0.0))
    ]
    union = 1 - sunlit_fraction(PANE, (wide, fin(0.0)), altitude, azimuth, 180.0)[0][0]
    assert max(alone) < union < sum(alone)


def test_window_wide_overhang_and_fins_leave_no_gap():
    # Standard 140 Case 630: the strip a window-wide overhang leaves sunlit at
    # oblique sun is the strip the fin on the sun's side already shades, so the
    # two shadows add without overlap (ISO 52016-1 F.22).
    altitude, azimuth = np.array([45.0]), np.array([210.0])
    alone = [
        1 - sunlit_fraction(PANE, (shade,), altitude, azimuth, 180.0)[0][0]
        for shade in (slab(2.7), fin(0.0))
    ]
    union = 1 - sunlit_fraction(PANE, (slab(2.7), fin(0.0)), altitude, azimuth, 180.0)[0][0]
    assert union == pytest.approx(sum(alone), abs=1 / 32)


def test_sky_view_between_two_infinite_fins_follows_crossed_strings():
    # A pane of width w between two fins of depth d sees, in plan, the opening
    # w with view factor (2 sqrt(w² + d²) - 2 d) / (2 w) of the half-plane.
    width, depth = 3.0, 1.0
    pane = np.array([[0, 0, 100], [width, 0, 100], [width, 0, 102], [0, 0, 102]], float)
    fins = (fin(0.0, depth, -1e4, 1e4), fin(width, depth, -1e4, 1e4))
    bounds, polygons = relevant_shades(pane, fins, 180.0)
    expected = (np.hypot(width, depth) - depth) / width
    assert sky_view_share(bounds, polygons) == pytest.approx(expected, abs=0.02)


def test_devices_below_beyond_reach_or_behind_are_left_out():
    far = fin(3.0 + 20.0)  # 20 m beside a 1 m deep fin: only grazing sun
    below = slab(0.0)  # balcony slab under the sill
    coplanar = np.array([[0, 0, 2.3], [3, 0, 2.3], [3, 0, 2.6], [0, 0, 2.6]], float)
    _, polygons = relevant_shades(PANE, (far, below, coplanar, fin(0.0)), 180.0)
    assert len(polygons) == 1
    assert sky_view_share((0, 3, 0.2, 2.2), ()) == 1.0


def test_element_factor_is_area_weighted_and_repeated_panes_share_work():
    _, west = relevant_shades(PANE, (fin(0.0),), 180.0)
    bounds = (0.0, 3.0, 0.2, 2.2)
    raised = (0.0, 3.0, 3.2, 5.2)
    lifted = tuple(p + [0, 0, 3.0] for p in west)
    altitude, azimuth = np.array([10.0]), np.array([210.0])
    one, sky_one = element_factors(altitude, azimuth, ((6.0, bounds, west, 180.0),))
    two, sky_two = element_factors(
        altitude, azimuth, ((6.0, bounds, west, 180.0), (6.0, raised, lifted, 180.0))
    )
    np.testing.assert_allclose(two, one)
    assert sky_two == pytest.approx(sky_one)
    mixed, _ = element_factors(
        altitude, azimuth, ((6.0, bounds, west, 180.0), (2.0, bounds, (), 180.0))
    )
    np.testing.assert_allclose(mixed, 0.75 * one + 0.25)


def test_shaded_panes_selects_facades_with_reveals_or_balconies():
    def opening(facade, element, parent="wall"):
        return {
            "vertices": PANE.tolist(),
            "metadata": {"facade_id": facade, "logical_vertices": PANE.tolist()},
            "parent": parent,
            "area_m2": 6.0,
            "physical_element_id": element,
        }

    resolved = SimpleNamespace(
        shading=[
            {"kind": "balcony", "facade_id": "f", "vertices": fin(0.0).tolist()},
            {"kind": "overhang", "facade_id": "f", "vertices": slab(2.7).tolist()},
            {"kind": "overhang", "facade_id": "g", "vertices": slab(2.7).tolist()},
        ],
        surfaces=[{"name": "wall", "boundary": "Outdoors"}, {"name": "in", "boundary": "Internal"}],
        openings=[opening("f", "w1"), opening("g", "w2"), opening("f", "w3", parent="in")],
    )
    panes = shaded_panes(resolved)
    # Only the balcony facade's outdoor window; its overhang joins the union.
    assert set(panes) == {"w1"}
    ((area, _, polygons, azimuth),) = panes["w1"]
    assert area == 6.0 and len(polygons) == 2 and azimuth == pytest.approx(180.0)


def _balcony_building(building):
    facade = building.geometry.facades()[0]
    building.facade = building.facade.updated(
        balconies=(
            BalconySpec(
                facade_id=facade.facade_id, width_m=3.0, depth_m=1.5, side_screen_height_m=2.0
            ),
        )
    )
    return building


def test_balconies_shade_windows_and_are_reported(reference_building):
    baseline = simulate_building(reference_building, weather=weather(), settings=settings())
    building = _balcony_building(reference_building)
    shaded = simulate_building(building, weather=weather(), settings=settings())
    report = shaded.diagnostics["facade_shading"]
    assert report["applied"] and report["method"] == "sampled_shadow"
    assert report["replaces_overhang_shading_for"]
    for name in ("window_incident_beam_w", "window_incident_sky_diffuse_w"):
        assert shaded.hourly[name].sum() < baseline.hourly[name].sum()
    np.testing.assert_array_equal(
        shaded.hourly["window_incident_ground_diffuse_w"],
        baseline.hourly["window_incident_ground_diffuse_w"],
    )
    np.testing.assert_array_equal(
        shaded.hourly["opaque_solar_heat_gain_w"], baseline.hourly["opaque_solar_heat_gain_w"]
    )
    assert not baseline.diagnostics["facade_shading"]["applied"]


@pytest.mark.parametrize("thermal_model", ["iso52016_1", "iso13790_5r1c"])
def test_both_thermal_models_accept_reveals(reference_building, thermal_model):
    reference_building.facade = reference_building.facade.updated(reveal_depth_m=0.3)
    result = simulate_building(
        reference_building, weather=weather(), settings=settings(thermal_model=thermal_model)
    )
    assert result.diagnostics["facade_shading"]["applied"]


def test_reject_refuses_reveals_and_balconies(reference_building):
    building = _balcony_building(reference_building)
    assert preflight(building, weather=weather(), settings=settings())["ready"]
    report = preflight(
        building, weather=weather(), settings=settings(facade_shading_method="reject")
    )
    assert not report["ready"]
    assert any("facade_shading_method" in row["message"] for row in report["diagnostics"])
    with pytest.raises(ValueError, match="facade shading"):
        simulate_building(
            building, weather=weather(), settings=settings(facade_shading_method="reject")
        )
    # An overhang alone does not need the facade method.
    building.facade = building.facade.updated(balconies=(), overhang=OverhangSpec(depth_m=0.6))
    assert preflight(
        building, weather=weather(), settings=settings(facade_shading_method="reject")
    )["ready"]


def test_unknown_facade_method_rejected():
    with pytest.raises(ValueError, match="facade_shading_method"):
        settings(facade_shading_method="tables")


def test_perez_sky_is_split_behind_facade_details():
    """Circumsolar takes the beam factor, the horizon band its own share (#204)."""
    from epsm_rc.facade_shading import horizon_view_share, shade_irradiance

    width, depth = 3.0, 1.0
    pane = np.array([[0, 0, 100], [width, 0, 100], [width, 0, 102], [0, 0, 102]], float)
    fins = (fin(0.0, depth, -1e4, 1e4), fin(width, depth, -1e4, 1e4))
    bounds, polygons = relevant_shades(pane, fins, 180.0)
    # Between two tall fins the horizon band and the sky lose the same plan share.
    assert horizon_view_share(bounds, polygons) == pytest.approx(
        sky_view_share(bounds, polygons), abs=0.03
    )
    panes = ((6.0, bounds, polygons, 180.0),)
    channels = {
        "poa_direct": np.array([300.0]),
        "poa_sky_diffuse": np.array([100.0]),
        "poa_circumsolar": np.array([40.0]),
        "poa_horizon": np.array([10.0]),
        "poa_ground_diffuse": np.array([20.0]),
    }
    altitude, azimuth = np.array([20.0]), np.array([180.0])  # sun straight ahead: beam unshaded
    split = shade_irradiance(channels, altitude, azimuth, panes)
    plain = {k: v for k, v in channels.items() if k not in ("poa_circumsolar", "poa_horizon")}
    whole = shade_irradiance(plain, altitude, azimuth, panes)
    sky = sky_view_share(bounds, polygons)
    horizon = horizon_view_share(bounds, polygons)
    assert split["poa_direct"][0] == pytest.approx(300.0)
    assert split["poa_sky_diffuse"][0] == pytest.approx(40.0 + 10.0 * horizon + 50.0 * sky)
    assert whole["poa_sky_diffuse"][0] == pytest.approx(100.0 * sky)
    assert split["poa_global"][0] == pytest.approx(
        split["poa_direct"][0] + split["poa_sky_diffuse"][0] + 20.0
    )
