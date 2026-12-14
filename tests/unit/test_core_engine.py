# File: test_core_engine.py
# Purpose: epsm_rc behind Core's shared engine interface.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-12-14

"""epsm_rc behind Core's shared engine interface."""

from importlib.resources import files

import numpy as np
import pytest

core = pytest.importorskip("epsm_core")
if not hasattr(core, "engine"):
    pytest.skip("needs Core with the engine interface", allow_module_level=True)

from epsm_core import Building, Engine, Weather, engine  # noqa: E402

from epsm_rc import RCSettings, simulate_building  # noqa: E402
from epsm_rc.engine import DEFAULT_SETTINGS, RCEngine  # noqa: E402

WEATHER = files("epsm_rc").joinpath("data/epw/goteborg.epw")


def test_rc_engine_satisfies_the_core_interface_with_default_settings():
    rc = RCEngine()
    assert isinstance(rc, Engine)
    assert rc.name == "epsm_rc"
    assert rc.settings == RCSettings(**DEFAULT_SETTINGS)
    assert "ground policy: conductance_multiplier" in rc.assumptions
    assert (
        RCEngine(
            settings=dict(DEFAULT_SETTINGS, thermal_model="iso13790_5r1c")
        ).settings.thermal_model.value
        == "iso13790_5r1c"
    )


def test_core_finds_rc_through_its_entry_point():
    try:
        found = engine("rc")
    except ValueError:
        pytest.skip("epsm_rc is not installed with its entry-point metadata")
    assert isinstance(found, RCEngine)
    assert isinstance(engine("epsm_rc"), RCEngine)


def test_check_reports_readiness_without_requiring_weather():
    rc = RCEngine()
    building = Building(preset="illustrative-reference")
    assert rc.check(building)
    assert rc.check(building.snapshot())
    assert rc.check(building, weather=Weather.from_epw(WEATHER))
    empty = rc.check(Building.empty())
    assert not empty and "geometry" in empty.missing


def test_run_matches_simulate_building_and_refuses_unready_buildings():
    rc = RCEngine()
    building = Building(preset="illustrative-reference")
    weather = Weather.from_epw(WEATHER)
    result = rc.run(building, weather=weather)
    direct = simulate_building(building, weather=weather, settings=rc.settings)
    np.testing.assert_array_equal(
        result.hourly["space_heating_demand_kwh"], direct.hourly["space_heating_demand_kwh"]
    )
    assert result.run_id == direct.run_id
    with pytest.raises(ValueError):
        rc.run(Building.empty(), weather=weather)
