# File: test_operating_zones.py
# Purpose: Separately operated zones and unconditioned parts run as one ISO 52016-1 network.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-12-14

"""Separately operated zones and unconditioned parts run as one ISO 52016-1 network."""

from importlib.resources import files

import numpy as np
import pytest
from epsm_core import Building, Footprint, Weather
from epsm_core.specs import (
    BuildingPart,
    GeometrySpec,
    RoofSpec,
    ScheduleSpec,
    UnconditionedExchangeSpec,
    ZoneUseSpec,
    ZoningSpec,
)

from epsm_rc import RCSettings, preflight, simulate_building
from epsm_rc.platform import _prepare_building
from epsm_rc.topology import is_simple, select_topology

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


def house(footprint=(10, 8), **geometry):
    options = dict(storeys=3, storey_height_m=3)
    options.update(geometry)
    return Building(
        preset="illustrative-reference",
        geometry=GeometrySpec.from_footprint(Footprint.rectangle(*footprint), **options),
    )


def operate(building, zone, setpoint_c):
    """Give one Core zone its own heating setpoint."""
    building.zone_uses = (
        ZoneUseSpec(
            zone_name=zone,
            use=building.operation.updated(heating_setpoint=ScheduleSpec.constant(setpoint_c)),
            source="declared for the test",
        ),
    )
    return building


def with_garage(building):
    first = building.geometry.parts[0]
    garage = BuildingPart(
        identifier="garage",
        footprint=Footprint(exterior=((30, 0), (36, 0), (36, 6), (30, 6))),
        storey_elevations_m=(0.0, 3.0),
        conditioned=False,
    )
    building.geometry = building.geometry.updated(parts=(first, garage))
    return building


def heating(result):
    return result.scalars["space_heating_demand_kwh"]


def topology_of(building, weather, chosen=None):
    preparation = _prepare_building(building, weather, chosen or settings(), None)
    return select_topology(
        preparation.building, preparation.spec, preparation.resolved, preparation.settings
    )


def test_one_operation_keeps_the_single_zone_path(weather):
    plain = house()
    preparation = _prepare_building(plain, weather, settings(), None)
    assert is_simple(preparation.resolved)
    assert topology_of(plain, weather) is None
    # An override equal to the building's own operation changes nothing.
    same = operate(house(), "main_main_0", 0)
    same.zone_uses = (
        ZoneUseSpec(zone_name="main_main_0", use=same.operation, source="declared for the test"),
    )
    assert topology_of(same, weather) is None
    assert heating(simulate_building(same, weather=weather, settings=settings())) == heating(
        simulate_building(plain, weather=weather, settings=settings())
    )


def test_a_storey_with_its_own_setpoint_is_its_own_zone(weather):
    building = operate(house(), "main_main_0", 16)
    topology = topology_of(building, weather)
    assert [domain.name for domain in topology.domains] == ["main_1", "main_2"]
    assert topology.domains[0].zones == ("main_main_0",)
    assert topology.domains[1].zones == ("main_main_1", "main_main_2")
    assert [domain.area_m2 for domain in topology.domains] == pytest.approx([80, 160])
    # One floor separates them; the zone above holds the inner face.
    (link,) = topology.links
    assert (link.zone, link.adjacent, link.element_id) == (1, 0, "main.floor.3")
    assert link.area_m2 == pytest.approx(80)
    # Every physical element is in exactly one zone or is the link.
    owned = [e.identifier for domain in topology.domains for e in domain.elements]
    assert len(owned) == len(set(owned))
    assert set(owned) | {"main.floor.3"} == {e.identifier for e in building.elements}

    result = simulate_building(building, weather=weather, settings=settings())
    uniform = simulate_building(house(), weather=weather, settings=settings())
    cool, warm = (result.hourly[f"main_{n}_indoor_temperature_c"] for n in (1, 2))
    assert cool.min() == pytest.approx(16, abs=0.05)
    assert warm.min() > 19
    parts = [result.scalars[f"main_{n}_space_heating_demand_kwh"] for n in (1, 2)]
    assert sum(parts) == pytest.approx(heating(result))
    assert heating(result) < heating(uniform)
    assert parts[0] < 0.3 * parts[1]
    methods = result.diagnostics["effective_configuration"]["methods"]
    assert methods["thermal_domain"] == "iso52016_1_zones:main_1+main_2"
    report = result.diagnostics["domain_reduction"]
    assert [d["name"] for d in report["domains"]] == ["main_1", "main_2"]
    assert "interzone_heat_to_main_1_w" not in result.hourly


def test_zones_at_nearly_the_same_setpoint_match_the_single_zone(weather):
    # The link between the zones carries almost no heat, so the split must not
    # change the building's heating by more than the floor's changed storage.
    uniform = simulate_building(house(), weather=weather, settings=settings())
    setpoint = float(house().operation.heating_setpoint.hourly(2023)[0])
    split = simulate_building(
        operate(house(), "main_main_1", setpoint + 0.01), weather=weather, settings=settings()
    )
    assert heating(split) == pytest.approx(heating(uniform), rel=0.02)


def test_detached_unconditioned_part_floats_and_leaves_heating_unchanged(weather):
    alone = simulate_building(house(), weather=weather, settings=settings())
    building = with_garage(house())
    result = simulate_building(building, weather=weather, settings=settings())
    assert heating(result) == pytest.approx(heating(alone), rel=1e-9)
    garage = result.hourly["unconditioned_garage_air_temperature_c"]
    assert result.units["unconditioned_garage_air_temperature_c"] == "C"
    assert np.isfinite(garage).all()
    # No heating: in winter the garage is colder than the heated house.
    assert garage[: 24 * 31].mean() < result.hourly["main_indoor_temperature_c"][: 24 * 31].mean()
    domains = result.diagnostics["domain_reduction"]["domains"]
    assert domains == [
        {
            "name": "main",
            "conditioned": True,
            "zones": ["main_main_0", "main_main_1", "main_main_2"],
        },
        {"name": "unconditioned_garage", "conditioned": False, "zones": ["garage_main_0"]},
    ]
    assert building.geometry.conditioned_floor_area_m2 == pytest.approx(240)


def test_attic_and_unconditioned_basement_join_the_zones_next_to_them(weather):
    building = operate(
        house(roof=RoofSpec(shape="gable", pitch_deg=30), basement_depth_m=2.5), "main_main_2", 16
    )
    building.unconditioned_exchange = (
        UnconditionedExchangeSpec(
            zone_kind="attic", outdoor_air_ach=0.5, source="declared for the test"
        ),
    )
    topology = topology_of(building, weather)
    hosts = {domain.name: domain.hosts_attic for domain in topology.domains}
    assert hosts == {"main_1": False, "main_2": True}  # the top storey is under the attic
    result = simulate_building(building, weather=weather, settings=settings())
    for key in ("attic_air_temperature_c", "basement_air_temperature_c"):
        assert np.isfinite(result.hourly[key]).all()
    assert result.hourly["attic_air_temperature_c"].mean() < 15
    assert result.diagnostics["basement_reduction"]["effective_method"] == "unconditioned_zone"
    assert result.diagnostics["attic_reduction"]["effective_method"] == "unconditioned_zone"


def test_perimeter_and_core_zones_share_the_slab_by_floor_area(weather):
    def block():
        return house((20, 16), storeys=2, zoning=ZoningSpec(mode="perimeter_core"))

    building = operate(block(), "main_main_0_core_4", 16)
    topology = topology_of(building, weather, settings(**ISO13370))
    assert [domain.name for domain in topology.domains] == ["main_1", "main_2"]
    # Core's perimeter/core partitions have no material: four air boundaries and one floor.
    assert sum(link.element_id is None for link in topology.links) == 4
    assert sum(link.element_id == "main.floor.3" for link in topology.links) == 1
    result = simulate_building(building, weather=weather, settings=settings(**ISO13370))
    whole = simulate_building(block(), weather=weather, settings=settings(**ISO13370))
    per_zone = result.diagnostics["ground_reduction"]["per_domain"]
    shares = [
        per_zone[name]["physical_inputs"]["operating_zone_share"] for name in ("main_1", "main_2")
    ]
    assert shares == pytest.approx([77 / 320, 243 / 320])
    assert result.diagnostics["ground_reduction"]["steady_conductance_w_k"] == pytest.approx(
        whole.diagnostics["ground_reduction"]["steady_conductance_w_k"]
    )
    # EnergyPlus gives 2.6 % more heating for this change and RC 3.8 %: the core's
    # gains no longer offset the perimeter's losses once it is a zone of its own.
    assert heating(result) == pytest.approx(heating(whole), rel=0.06)


def test_python_and_native_kernels_agree(weather, monkeypatch):
    from epsm_rc import _iso52016_platform

    if _iso52016_platform._native_kernel() is None:
        pytest.skip("native kernel not installed")

    def run():
        building = with_garage(operate(house(), "main_main_0", 16))
        return simulate_building(building, weather=weather, settings=settings())

    native = run()
    monkeypatch.setattr(_iso52016_platform, "_native_kernel", lambda: None)
    python = run()
    for key in (
        "space_heating_demand_kwh",
        "main_1_indoor_temperature_c",
        "unconditioned_garage_air_temperature_c",
    ):
        np.testing.assert_allclose(native.hourly[key], python.hourly[key], rtol=1e-8, atol=1e-8)


def test_5r1c_refuses_and_preflight_follows_the_thermal_model(weather):
    legacy = settings(thermal_model="iso13790_5r1c", cold_attic_policy="quasi_steady_buffer")
    zoned = operate(house(), "main_main_0", 16)
    with pytest.raises(ValueError, match="thermal_model='iso52016_1'"):
        simulate_building(zoned, weather=weather, settings=legacy)
    report = preflight(zoned, weather=weather, settings=legacy)
    assert [row["code"] for row in report["diagnostics"]] == ["rc_topology"]
    assert preflight(zoned, weather=weather, settings=settings())["ready"]
    garage = with_garage(house())
    assert not preflight(garage, weather=weather, settings=legacy)["ready"]
    report = preflight(garage, weather=weather, settings=settings(**ISO13370))
    assert report["ready"], report["diagnostics"]


def test_conditioned_basement_with_one_operation_per_level_keeps_its_path(weather):
    building = house(basement_depth_m=2.5, basement_conditioned=True)
    building.zone_uses = (
        ZoneUseSpec(
            zone_kind="basement",
            use=building.operation.updated(heating_setpoint=ScheduleSpec.constant(18)),
            source="declared for the test",
        ),
    )
    assert topology_of(building, weather) is None
    result = simulate_building(building, weather=weather, settings=settings())
    assert "interzone_heat_to_basement_w" in result.hourly
