# File: test_slab_edge.py
# Purpose: Slab-edge linear transmittance and its place in the ISO 13370 ground loss.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-12-15

"""Slab-edge linear transmittance and its place in the ISO 13370 ground loss."""

from importlib.resources import files

import pytest
from epsm_core import Building, Footprint, Weather
from epsm_core.specs import GeometrySpec

from epsm_rc import RCSettings, simulate_building
from epsm_rc.ground import _floor_u
from epsm_rc.slab_edge import edge_heat_flow_w_mk, slab_edge_psi_w_mk

SOIL = 1.73
REFERENCE_SLAB = [(0.15, 1.4), (0.15, 0.04)]  # concrete on insulation


@pytest.mark.parametrize("dimension", [4.0, 8.0, 16.0])
@pytest.mark.parametrize("layer", [(0.02, SOIL), (0.1, 0.04)])
def test_two_dimensional_solution_reproduces_iso13370_without_an_edge_bridge(dimension, layer):
    """A wall of soil conductivity inside the external dimension is the standard's own case."""
    wall = 0.3
    flow = edge_heat_flow_w_mk(
        dimension / 2 - wall, [layer], SOIL, wall_width_m=wall, wall_conductivity_w_mk=SOIL
    )
    resistance = layer[0] / layer[1]
    iso = _floor_u(SOIL, dimension, wall + SOIL * (0.17 + resistance + 0.04))
    assert flow == pytest.approx(0.5 * dimension * iso, rel=0.04)


def test_concrete_edge_bridges_the_floor_insulation():
    def psi(dimension, layers=REFERENCE_SLAB, **options):
        plain = _floor_u(SOIL, dimension, 0.3 + SOIL * (0.17 + 0.15 / 1.4 + 0.15 / 0.04 + 0.04))
        return slab_edge_psi_w_mk(dimension, plain, layers, SOIL, **options)

    reference = psi(4.444)
    assert reference == pytest.approx(0.466, abs=0.01)
    # A property of the edge, not of the floor size.
    assert psi(12.0) == pytest.approx(reference, abs=0.03)
    # An insulating wall block closes most of the bridge.
    assert psi(4.444, wall_conductivity_w_mk=0.04) < 0.5 * reference


def test_declared_foundation_wall_replaces_the_default_block():
    plain = _floor_u(SOIL, 4.444, 0.3 + SOIL * (0.17 + 0.15 / 1.4 + 0.15 / 0.04 + 0.04))

    def psi(**options):
        return slab_edge_psi_w_mk(4.444, plain, REFERENCE_SLAB, SOIL, **options)

    default = psi()
    # The default block as one declared layer is the same section.
    assert psi(wall_layers=[(0.3, 1.95)]) == pytest.approx(default, rel=1e-9)
    # An insulated edge beam (ubem_v1 single-family: concrete with 100 mm EPS outside,
    # 0.3 m below the slab) closes about half the bridge; the extra depth helps too.
    shallow = psi(wall_layers=[(0.15, 1.4), (0.1, 0.036)])
    beam = psi(wall_layers=[(0.15, 1.4), (0.1, 0.036)], wall_depth_below_slab_m=0.3)
    assert beam < shallow < 0.65 * default
    assert beam == pytest.approx(0.21, abs=0.02)
    # A deeper uninsulated block barely changes the edge.
    assert psi(wall_depth_below_slab_m=0.3) == pytest.approx(default, abs=0.01)


def test_invalid_edge_inputs_are_rejected():
    with pytest.raises(ValueError, match="positive"):
        edge_heat_flow_w_mk(2.0, [], SOIL)
    with pytest.raises(ValueError, match="positive"):
        edge_heat_flow_w_mk(2.0, [(0.1, 0.0)], SOIL)
    with pytest.raises(ValueError, match="deeper"):
        edge_heat_flow_w_mk(2.0, [(50.0, 1.0)], SOIL)
    with pytest.raises(ValueError, match="positive"):
        edge_heat_flow_w_mk(2.0, [(0.1, 1.0)], SOIL, wall_layers=[])
    with pytest.raises(ValueError, match="positive"):
        edge_heat_flow_w_mk(2.0, [(0.1, 1.0)], SOIL, wall_depth_below_slab_m=-0.1)
    with pytest.raises(ValueError, match="deeper"):
        edge_heat_flow_w_mk(2.0, [(0.1, 1.0)], SOIL, wall_depth_below_slab_m=45.0)


def house(**geometry):
    options = dict(storeys=1, storey_height_m=3)
    options.update(geometry)
    return Building(
        preset="illustrative-reference",
        geometry=GeometrySpec.from_footprint(Footprint.rectangle(10, 8), **options),
    )


def iso_settings(**overrides):
    return RCSettings(
        airflow_policy="sensible_only_unlimited_supply",
        ground_policy="iso13370_periodic_approximation",
        iso13370_wall_thickness_m=0.3,
        iso13370_wall_thickness_source="test",
        **overrides,
    )


@pytest.fixture(scope="module")
def weather():
    return Weather.from_epw(files("epsm_rc") / "data/epw/goteborg.epw")


@pytest.mark.parametrize("thermal_model", ["iso52016_1", "iso13790_5r1c"])
def test_slab_on_ground_carries_the_edge_loss(weather, thermal_model, monkeypatch):
    chosen = iso_settings(thermal_model=thermal_model)
    with_edge = simulate_building(house(), weather=weather, settings=chosen)
    report = with_edge.diagnostics["ground_reduction"]
    edge = report["slab_edge"]
    assert edge["method"] == "two_dimensional_steady_edge_iso10211"
    assert edge["slabs"][0]["exposed_perimeter_m"] == pytest.approx(36)
    assert report["slab_edge_conductance_w_k"] == pytest.approx(36 * edge["slabs"][0]["psi_w_mk"])
    assert report["slab_edge_conductance_w_k"] == pytest.approx(16.8, abs=0.3)

    import epsm_rc.ground_inputs as ground_inputs

    monkeypatch.setattr(
        ground_inputs.ResolvedGroundInputs, "slab_edge", lambda self: (0.0, {"method": "off"})
    )
    without = simulate_building(house(), weather=weather, settings=chosen)
    extra = (
        with_edge.scalars["space_heating_demand_kwh"] - without.scalars["space_heating_demand_kwh"]
    )
    # 16.8 W/K over a Gothenburg heating season is roughly 1400 kWh.
    assert 1000 < extra < 1800


def test_edge_reaches_the_monthly_ground_environment(weather, monkeypatch):
    """The edge is an ISO 13370 junction: a perimeter strip to the lagged monthly environment."""
    from epsm_rc import _iso52016_platform as adapter
    from epsm_rc.ground import external_phase_lag_months

    captured = {}
    original = adapter.reduce_elements

    def capture(*args, **kwargs):
        result = original(*args, **kwargs)
        captured["elements"] = result[0]
        captured["bridge"] = result[3]
        return result

    monkeypatch.setattr(adapter, "reduce_elements", capture)
    result = simulate_building(house(), weather=weather, settings=iso_settings())
    report = result.diagnostics["ground_reduction"]
    edge = report["slab_edge_conductance_w_k"]
    # The illustrative house declares no foundation wall: Table H.2, no edge insulation.
    assert report["edge_insulation"]["placement"] == "none"
    assert report["external_lag_months"] == external_phase_lag_months("slab_on_ground") == 1.0
    (strip,) = [e for e in captured["elements"] if e.name == "ground:slab_edge:ground_monthly"]
    assert strip.boundary == "ground"
    assert strip.area_m2 == pytest.approx(0.5 * 36)
    conductance = strip.area_m2 / (
        adapter.R_SI["downwards"] + strip.resistance_m2_k_w + strip.boundary_resistance_m2_k_w
    )
    assert conductance == pytest.approx(edge, rel=1e-6)
    # The monthly environment carries floor and edge together.
    floor = report["steady_conductance_w_k"]
    indoor, ground = report["monthly_indoor_reference_c"], report["monthly_temperatures_c"]
    flows = [(floor + edge) * (ti - tg) for ti, tg in zip(indoor, ground)]
    assert flows.index(max(flows)) != report["monthly_outdoor_reference_c"].index(
        min(report["monthly_outdoor_reference_c"])
    )


def test_edge_loss_is_only_for_iso13370_slabs(weather):
    multiplier = RCSettings(
        airflow_policy="sensible_only_unlimited_supply", ground_policy="conductance_multiplier"
    )
    plain = simulate_building(house(), weather=weather, settings=multiplier)
    assert "slab_edge_conductance_w_k" not in plain.diagnostics["ground_reduction"]

    basement = simulate_building(
        house(basement_depth_m=2.5, basement_conditioned=True),
        weather=weather,
        settings=iso_settings(),
    )
    reductions = [
        domain["ground_reduction"]
        for domain in basement.diagnostics.get("domains", {}).values()
        if isinstance(domain, dict) and "ground_reduction" in domain
    ] or [basement.diagnostics["ground_reduction"]]
    assert all(r.get("slab_edge_conductance_w_k", 0.0) == 0.0 for r in reductions)
