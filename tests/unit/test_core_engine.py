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
    assert rc.settings.ground_policy.value == "iso13370_periodic_approximation"
    assert any(
        line.startswith("ground policy: iso13370_periodic_approximation (conductance_multiplier")
        for line in rc.assumptions
    )
    assert RCEngine(settings=DEFAULT_SETTINGS).fallback_settings is None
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


def test_default_engine_falls_back_where_iso13370_cannot_resolve_the_foundation():
    weather = Weather.from_epw(WEATHER)
    slab = Building(preset="illustrative-reference")
    plinth = Building(preset="illustrative-reference")
    plinth.foundation = plinth.foundation.model_copy(update={"wall_height_above_grade_m": 0.3})

    rc = RCEngine()
    usual = rc.run(slab, weather=weather)
    assert usual.diagnostics["ground_reduction"]["effective_method"] == (
        "iso13370_periodic_approximation"
    )
    assert usual.diagnostics["ground_reduction"]["slab_edge_conductance_w_k"] > 0

    assert rc.check(plinth, weather=weather)
    fallback = rc.run(plinth, weather=weather)
    assert fallback.diagnostics["ground_reduction"]["effective_method"] == "conductance_multiplier"

    # Explicit settings are a choice: no silent replacement.
    explicit = RCEngine(settings=DEFAULT_SETTINGS)
    assert not explicit.check(plinth, weather=weather)
    with pytest.raises(ValueError, match="ISO ?13370"):
        explicit.run(plinth, weather=weather)


@pytest.mark.parametrize("basement", [0, 2.4])
def test_each_party_wall_lowers_heating_with_the_same_ground_model(basement):
    from dataclasses import replace

    from epsm_core import Footprint
    from epsm_core.specs import GeometrySpec, PartyWall

    weather = Weather.from_epw(WEATHER)
    geometry = GeometrySpec.from_footprint(
        Footprint.rectangle(30, 12),
        storeys=3,
        storey_height_m=3,
        basement_depth_m=basement,
        basement_conditioned=bool(basement),
    )
    contacts = [
        PartyWall(
            facade_id=facade_id,
            neighbor_id=facade_id,
            neighbor_conditioning="unknown",
            contact_confirmed=True,
            assumption_source="Explicit test contact",
        )
        for facade_id in ("main.r0.e1", "main.r0.e3")
    ]
    heating = []
    for count in range(3):
        building = Building(
            preset="illustrative-reference",
            geometry=geometry.updated(party_walls=tuple(contacts[:count])),
        )
        # Without ground insulation, a change of ground model would hide the shared wall.
        for element in building.elements:
            if element.boundary != "Ground":
                continue
            component = element.construction.components[0]
            bare = [slot for slot in component.layers if "insul" not in slot.layer.name]
            assert len(bare) < len(component.layers)
            layers = tuple(replace(slot, position=i) for i, slot in enumerate(bare))
            building.assign_construction(
                replace(element.construction, components=(replace(component, layers=layers),)),
                element_ids=(element.identifier,),
            )
        result = RCEngine().run(building, weather=weather)
        assert result.diagnostics["ground_reduction"]["effective_method"] == (
            "iso13370_periodic_approximation"
        )
        heating.append(result.scalars["space_heating_demand_kwh"])
    assert heating[0] > heating[1] > heating[2]
