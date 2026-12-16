# File: test_basement_walls_above_grade.py
# Purpose: Unconditioned basements whose walls stand partly above grade (epsm_rc#150).
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-12-15

"""Unconditioned basements whose walls stand partly above grade (epsm_rc#150)."""

from importlib.resources import files

import numpy as np
import pytest
from epsm_core import Building, Footprint, Weather
from epsm_core.specs import GeometrySpec, UnconditionedExchangeSpec

from epsm_rc import RCSettings, preflight, simulate_building

if "basement_wall_above_grade_m" not in GeometrySpec.model_fields:
    pytest.skip("Core without basement walls above grade", allow_module_level=True)

ISO13370 = dict(
    ground_policy="iso13370_periodic_approximation",
    iso13370_wall_thickness_m=0.3,
    iso13370_wall_thickness_source="assumed for the test",
)


@pytest.fixture(scope="module")
def weather():
    return Weather.from_epw(files("epsm_rc").joinpath("data/epw/goteborg.epw"))


def settings(**changes):
    values = dict(
        airflow_policy="sensible_only_unlimited_supply",
        ground_policy="conductance_multiplier",
        self_shadowing_policy="ignore",
    )
    return RCSettings(**{**values, **changes})


def house(above_grade, *, conditioned=False):
    building = Building(
        preset="illustrative-reference",
        geometry=GeometrySpec.from_footprint(
            Footprint.rectangle(10, 8),
            storeys=2,
            storey_height_m=3,
            basement_depth_m=2.5,
            basement_conditioned=conditioned,
            basement_wall_above_grade_m=above_grade,
        ),
    )
    if not conditioned:
        building.unconditioned_exchange = (
            UnconditionedExchangeSpec(
                zone_kind="basement", outdoor_air_ach=0.3, source="declared for the test"
            ),
        )
    return building


def test_walls_above_grade_are_ready_and_reported(weather):
    building = house(1.0)
    assert preflight(building, weather=weather, settings=settings())["ready"]
    result = simulate_building(building, weather=weather, settings=settings())
    report = result.diagnostics["basement_reduction"]["basements"][0]
    assert report["ground_area_m2"] == pytest.approx(80 + 36 * 1.5)
    assert report["exposed_wall_area_m2"] == pytest.approx(36)
    assert report["exposed_wall_conductance_w_k"] > 0
    assert np.isfinite(result.hourly["basement_air_temperature_c"]).all()


def test_fully_buried_basement_reports_no_exposed_walls(weather):
    result = simulate_building(house(0.0), weather=weather, settings=settings())
    report = result.diagnostics["basement_reduction"]["basements"][0]
    assert "exposed_wall_area_m2" not in report
    assert report["ground_area_m2"] == pytest.approx(80 + 36 * 2.5)


def test_iso13370_uses_only_the_depth_below_grade(weather):
    result = simulate_building(house(1.0), weather=weather, settings=settings(**ISO13370))
    report = result.diagnostics["basement_reduction"]["basements"][0]["ground_reduction"]
    inputs = report["physical_inputs"]
    assert inputs["basement_depth_m"] == pytest.approx(1.5)
    assert inputs["basement_wall_above_grade_m"] == pytest.approx(1.0)
    assert inputs["buried_wall_area_m2"] == pytest.approx(36 * 1.5)


def test_exposed_walls_get_solar_gains(weather, monkeypatch):
    """Sun on the walls above grade warms the basement in summer."""
    from epsm_rc import platform

    sunny = simulate_building(house(1.0), weather=weather, settings=settings())
    original = platform._prepare_radiation

    def without_basement_sun(*args, **kwargs):
        return original(*args, **{**kwargs, "irradiance_only": ()})

    monkeypatch.setattr(platform, "_prepare_radiation", without_basement_sun)
    dark = simulate_building(house(1.0), weather=weather, settings=settings())
    summer = slice(24 * 152, 24 * 243)
    warm = sunny.hourly["basement_air_temperature_c"][summer].mean()
    cold = dark.hourly["basement_air_temperature_c"][summer].mean()
    assert warm > cold + 0.1


@pytest.mark.parametrize("conditioned", [False, True])
def test_more_exposed_wall_needs_more_heating(weather, conditioned):
    low, high = (
        simulate_building(house(a, conditioned=conditioned), weather=weather, settings=settings())
        for a in (0.0, 1.0)
    )
    assert high.scalars["space_heating_demand_kwh"] > low.scalars["space_heating_demand_kwh"]
