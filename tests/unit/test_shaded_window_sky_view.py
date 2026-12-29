# File: test_shaded_window_sky_view.py
# Purpose: Facade shading devices hide the cold sky from windows at night too.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-12-15

"""Facade shading devices hide the cold sky from windows at night too (#206)."""

from importlib.resources import files

import numpy as np
import pytest
from epsm_core import Building, Weather
from epsm_core.specs.facade import OverhangSpec

from epsm_rc import RCSettings, platform, simulate_building

SETTINGS = dict(
    airflow_policy="sensible_only_unlimited_supply",
    ground_policy="conductance_multiplier",
    self_shadowing_policy="ignore",
    overhang_shading_method="iso13790_hourly_overhang",
)


@pytest.fixture(scope="module")
def weather():
    return Weather.from_epw(files("epsm_rc").joinpath("data/epw/goteborg.epw"))


def test_iso_overhang_share_is_the_g5_factor():
    panes = [(1.0, 45.0), (1.0, 30.0)]
    share = platform._window_sky_share("w", {}, {"w": panes}, 180.0, RCSettings(**SETTINGS))
    assert share == pytest.approx(1 - (45 + 30) / 2 / 90)
    assert platform._window_sky_share("other", {}, {"w": panes}, 180.0, RCSettings()) == 1.0


def test_sheltered_windows_lose_less_heat_to_the_sky_at_night(weather, monkeypatch):
    building = Building(preset="illustrative-reference")
    building.facade = building.facade.updated(overhang=OverhangSpec(depth_m=1.0))
    settings = RCSettings(**SETTINGS)
    sheltered = simulate_building(building, weather=weather, settings=settings)
    monkeypatch.setattr(platform, "_window_sky_share", lambda *args: 1.0)
    open_sky = simulate_building(building, weather=weather, settings=settings)
    night = np.asarray(sheltered.hourly["window_incident_beam_w"]) == 0
    heat = np.asarray(sheltered.hourly["space_heating_demand_kwh"])
    reference = np.asarray(open_sky.hourly["space_heating_demand_kwh"])
    assert heat[night].sum() < reference[night].sum()
    assert (
        sheltered.scalars["space_heating_demand_kwh"] < open_sky.scalars["space_heating_demand_kwh"]
    )
