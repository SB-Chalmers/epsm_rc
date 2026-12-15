# File: test_measured_windows.py
# Purpose: Measured window polygons from Core reach the RC models.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-12-14

"""Measured window polygons from Core reach the RC models.

Core's element inventory and resolved openings carry measured windows
(``FacadeSpec.measured_windows``). These tests check that RC accepts such a
building, uses the measured glazed area and shades the measured panes.
"""

import math
from importlib.resources import files

import numpy as np
import pytest
from epsm_core import Building, Footprint, Weather
from epsm_core.specs import GeometrySpec
from epsm_core.specs.facade import MeasuredWindow, OverhangSpec

from epsm_rc import RCSettings, preflight, simulate_building

SOUTH = "main.r0.e0"


def settings(**overrides):
    values = dict(
        airflow_policy="sensible_only_unlimited_supply",
        ground_policy="conductance_multiplier",
    )
    values.update(overrides)
    return RCSettings(**values)


@pytest.fixture(scope="module")
def weather():
    return Weather.from_epw(files("epsm_rc") / "data/epw/goteborg.epw")


def building(measured=()):
    result = Building(
        preset="illustrative-reference",
        geometry=GeometrySpec.from_footprint(
            Footprint.rectangle(10, 8), storeys=2, storey_height_m=3
        ),
    )
    if measured:
        result.facade = result.facade.updated(measured_windows=tuple(measured))
    return result


def arched_window():
    """Two-metre-wide window with a polygonal arch; not a rectangle."""
    arch = [
        (3 + math.cos(angle), 1.8 + 0.6 * math.sin(angle))
        for angle in np.linspace(0, math.pi, 7)[1:-1]
    ]
    vertices = [(2, 0.8), (4, 0.8), (4, 1.8), *arch, (2, 1.8)]
    return MeasuredWindow(facade_id=SOUTH, storey=0, vertices=tuple(vertices), identifier="arch")


def south_window_area(result):
    return sum(
        element.area_m2
        for element in result.elements
        if element.identifier.startswith(SOUTH) and element.identifier.endswith(".window")
    )


@pytest.mark.parametrize("thermal_model", ["iso52016_1", "iso13790_5r1c"])
def test_measured_arched_window_runs_with_its_measured_area(weather, thermal_model):
    arch = arched_window()
    measured = building([arch])
    generated = building()
    # The arch replaces the generated windows of its facade storey only.
    assert south_window_area(measured) == pytest.approx(arch.area_m2 + 6.0)
    assert south_window_area(generated) == pytest.approx(12.0)

    chosen = settings(thermal_model=thermal_model)
    assert preflight(measured, weather=weather, settings=chosen)["ready"]
    with_arch = simulate_building(measured, weather=weather, settings=chosen)
    reference = simulate_building(generated, weather=weather, settings=chosen)

    # Less south glazing transmits less sun and needs more heating.
    assert (
        with_arch.hourly["window_transmitted_solar_w"].sum()
        < reference.hourly["window_transmitted_solar_w"].sum()
    )
    assert (
        with_arch.scalars["space_heating_demand_kwh"]
        > reference.scalars["space_heating_demand_kwh"]
    )


def test_rectangular_measured_windows_match_the_generated_layout_area(weather):
    """Measured rectangles with the generated area give the same transmitted solar."""
    measured = building(
        [
            MeasuredWindow.rectangle(SOUTH, storey, start_m=2, sill_m=0.9, width_m=5, height_m=1.2)
            for storey in (0, 1)
        ]
    )
    generated = building()
    assert south_window_area(measured) == pytest.approx(south_window_area(generated))
    a = simulate_building(measured, weather=weather, settings=settings())
    b = simulate_building(generated, weather=weather, settings=settings())
    assert a.hourly["window_transmitted_solar_w"].sum() == pytest.approx(
        b.hourly["window_transmitted_solar_w"].sum(), rel=1e-6
    )
    assert a.scalars["space_heating_demand_kwh"] == pytest.approx(
        b.scalars["space_heating_demand_kwh"], rel=1e-6
    )


def test_overhang_shades_measured_panes(weather):
    arch = arched_window()
    plain = building([arch])
    shaded = building([arch])
    shaded.facade = shaded.facade.updated(overhang=OverhangSpec(depth_m=0.8))
    assert preflight(shaded, weather=weather, settings=settings())["ready"]
    a = simulate_building(plain, weather=weather, settings=settings())
    b = simulate_building(shaded, weather=weather, settings=settings())
    assert (
        b.hourly["window_transmitted_solar_w"].sum() < a.hourly["window_transmitted_solar_w"].sum()
    )
