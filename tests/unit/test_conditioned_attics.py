# File: test_conditioned_attics.py
# Purpose: Core's conditioned attics run in RC as heated space under the roof shell.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-12-14

"""Core's conditioned attics run in RC as heated space under the roof shell."""

from importlib.resources import files

import pytest
from epsm_core import Building, Footprint, Weather
from epsm_core.specs import GeometrySpec, RoofSpec

from epsm_rc import RCSettings, preflight, simulate_building


def settings(**overrides):
    return RCSettings(
        airflow_policy="sensible_only_unlimited_supply",
        ground_policy="conductance_multiplier",
        **overrides,
    )


@pytest.fixture(scope="module")
def weather():
    return Weather.from_epw(files("epsm_rc") / "data/epw/goteborg.epw")


def building(roof=None, **geometry):
    options = dict(storeys=2, storey_height_m=3)
    options.update(geometry)
    if roof is not None:
        options["roof"] = roof
    return Building(
        preset="illustrative-reference",
        geometry=GeometrySpec.from_footprint(Footprint.rectangle(10, 8), **options),
    )


HEATED_ATTIC = RoofSpec(shape="gable", pitch_deg=35, topology="conditioned_attic")


@pytest.mark.parametrize("thermal_model", ["iso52016_1", "iso13790_5r1c"])
def test_conditioned_attic_is_heated_space(weather, thermal_model):
    attic = building(HEATED_ATTIC)
    flat = building()
    resolved = attic.snapshot().resolve(weather)
    zones = [zone for zone in resolved.zones.values() if zone["conditioned"]]
    # The attic room adds a third heated floor and its volume under the roof.
    assert attic.geometry.conditioned_floor_area_m2 == pytest.approx(240)
    assert attic.geometry.conditioned_floor_area_m2 == pytest.approx(
        sum(zone["floor_area_m2"] for zone in zones)
    )
    assert attic.geometry.conditioned_volume_m3 == pytest.approx(
        sum(zone["volume_m3"] for zone in zones)
    )

    chosen = settings(thermal_model=thermal_model)
    assert preflight(attic, weather=weather, settings=chosen)["ready"]
    heated = simulate_building(attic, weather=weather, settings=chosen)
    reference = simulate_building(flat, weather=weather, settings=chosen)
    assert "attic_air_temperature_c" not in heated.hourly
    assert heated.diagnostics["attic_reduction"]["effective_method"] == "not_required"
    # More heated envelope than the same house with a flat roof.
    assert (
        heated.scalars["space_heating_demand_kwh"] > reference.scalars["space_heating_demand_kwh"]
    )


def test_conditioned_attic_with_conditioned_basement_and_zone_use(weather):
    from epsm_core.specs import ScheduleSpec, ZoneUseSpec

    both = building(HEATED_ATTIC, basement_depth_m=2.5, basement_conditioned=True)
    assert preflight(both, weather=weather, settings=settings())["ready"]
    coupled = simulate_building(both, weather=weather, settings=settings())
    assert coupled.scalars["space_heating_demand_kwh"] > 0

    zoned = building(HEATED_ATTIC)
    attic_zone = next(
        name
        for name, zone in zoned.snapshot().resolve(weather).zones.items()
        if zone.get("physical_zone_kind") == "attic"
    )
    zoned.zone_uses = (
        ZoneUseSpec(
            zone_name=attic_zone,
            use=zoned.operation.updated(heating_setpoint=ScheduleSpec.constant(16)),
            source="test attic room kept cooler",
        ),
    )
    result = simulate_building(zoned, weather=weather, settings=settings())
    plain = simulate_building(building(HEATED_ATTIC), weather=weather, settings=settings())
    assert {"main_1_indoor_temperature_c", "main_2_indoor_temperature_c"} <= set(result.hourly)
    assert result.scalars["space_heating_demand_kwh"] < plain.scalars["space_heating_demand_kwh"]
