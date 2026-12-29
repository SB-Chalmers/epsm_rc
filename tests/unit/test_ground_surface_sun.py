# File: test_ground_surface_sun.py
# Purpose: ISO 13370's external environment is the sol-air temperature of the ground surface.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-12-15

"""ISO 13370's external environment is the sol-air temperature of the ground surface (#199)."""

from importlib.resources import files

import numpy as np
import pytest
from epsm_core import Building, Footprint, Weather
from epsm_core.specs import GeometrySpec, UnconditionedExchangeSpec

from epsm_rc import RCSettings, simulate_building
from epsm_rc.ground import GroundCoefficients, unheated_basement_temperatures

ISO13370 = dict(
    airflow_policy="sensible_only_unlimited_supply",
    ground_policy="iso13370_periodic_approximation",
    iso13370_wall_thickness_m=0.3,
    iso13370_wall_thickness_source="assumed for the test",
    self_shadowing_policy="ignore",
)
AIR = dict(iso13370_ground_solar_absorptance=0.0, iso13370_ground_thermal_emittance=0.0)


@pytest.fixture(scope="module")
def weather():
    return Weather.from_epw(files("epsm_rc").joinpath("data/epw/goteborg.epw"))


def basement_house():
    building = Building(
        preset="illustrative-reference",
        geometry=GeometrySpec.from_footprint(
            Footprint.rectangle(10, 8), storeys=2, storey_height_m=3, basement_depth_m=2.5
        ),
    )
    building.unconditioned_exchange = (
        UnconditionedExchangeSpec(
            zone_kind="basement", outdoor_air_ach=0.3, source="declared for the test"
        ),
    )
    return building


def ground_report(result):
    return result.diagnostics["basement_reduction"]["basements"][0]["ground_reduction"]


def test_sun_warms_the_ground_and_the_basement_in_summer(weather):
    sunny = simulate_building(basement_house(), weather=weather, settings=RCSettings(**ISO13370))
    air = simulate_building(
        basement_house(), weather=weather, settings=RCSettings(**ISO13370, **AIR)
    )
    report = ground_report(sunny)
    assert report["ground_surface_basis"] == "sol_air"
    surface = np.array(report["monthly_ground_surface_c"])
    outdoor = np.array(report["monthly_outdoor_reference_c"])
    # Sun dominates in summer, sky loss in midwinter.
    assert surface[5] > outdoor[5] + 3 and surface[11] < outdoor[11]
    assert ground_report(air)["ground_surface_basis"] == "outdoor_air"
    assert "monthly_ground_surface_c" not in ground_report(air)
    summer = slice(24 * 152, 24 * 243)
    warm = sunny.hourly["basement_air_temperature_c"][summer].mean()
    cold = air.hourly["basement_air_temperature_c"][summer].mean()
    assert warm > cold + 1.0


def test_sol_air_follows_the_declared_surface_and_sky_settings(weather):
    settings = RCSettings(**ISO13370, iso13370_ground_thermal_emittance=0.0)
    report = ground_report(simulate_building(basement_house(), weather=weather, settings=settings))
    surface = np.array(report["monthly_ground_surface_c"])
    outdoor = np.array(report["monthly_outdoor_reference_c"])
    # Without sky loss the surface is never colder than the air.
    assert (surface >= outdoor - 1e-9).all()


@pytest.mark.parametrize(
    "name", ["iso13370_ground_solar_absorptance", "iso13370_ground_thermal_emittance"]
)
def test_absorptances_are_fractions(name):
    with pytest.raises(ValueError):
        RCSettings(**{name: 1.5})


def test_basement_balance_uses_air_for_exchange_and_surface_for_ground():
    coefficients = GroundCoefficients(
        steady_conductance_w_k=35.0,
        periodic_internal_w_k=34.0,
        periodic_external_w_k=20.0,
        floor_u_w_m2k=0.16,
        wall_u_w_m2k=0.25,
        characteristic_dimension_m=4.4,
        equivalent_floor_thickness_m=7.3,
        equivalent_wall_thickness_m=4.8,
        penetration_depth_m=4.7,
        area_m2=80.0,
        exposed_perimeter_m=36.0,
        basement_depth_m=2.5,
        junction_conductance_w_k=0.0,
    )
    outdoor = [1, 0, 2, 7, 12, 16, 18, 17, 14, 10, 5, 3]
    indoor = [21] * 12
    plain = unheated_basement_temperatures(coefficients, 19.0, [20.0] * 12, outdoor, indoor)
    same = unheated_basement_temperatures(
        coefficients,
        19.0,
        [20.0] * 12,
        outdoor,
        indoor,
        ground_surface_monthly_temperatures_c=outdoor,
    )
    warmer = unheated_basement_temperatures(
        coefficients,
        19.0,
        [20.0] * 12,
        outdoor,
        indoor,
        ground_surface_monthly_temperatures_c=[t + 2 for t in outdoor],
    )
    assert same == pytest.approx(plain)
    assert all(w > p for w, p in zip(warmer, plain))
