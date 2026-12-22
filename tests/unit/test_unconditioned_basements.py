# File: test_unconditioned_basements.py
# Purpose: Unconditioned basements run as free-floating zones of the ISO 52016-1 network.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-12-14

"""Unconditioned basements run as free-floating zones of the ISO 52016-1 network."""

from importlib.resources import files

import numpy as np
import pytest
from epsm_core import Building, Footprint, Weather
from epsm_core.specs import BuildingPart, GeometrySpec, UnconditionedExchangeSpec

from epsm_rc import RCSettings, output_capabilities, preflight, simulate_building
from epsm_rc.ground import GroundCoefficients, unheated_basement_temperatures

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


def house(*, depth=2.5, ach=None):
    building = Building(
        preset="illustrative-reference",
        geometry=GeometrySpec.from_footprint(
            Footprint.rectangle(10, 8), storeys=2, storey_height_m=3, basement_depth_m=depth
        ),
    )
    if ach is not None:
        building.unconditioned_exchange = (
            UnconditionedExchangeSpec(
                zone_kind="basement", outdoor_air_ach=ach, source="declared for the test"
            ),
        )
    return building


def heating(result):
    return result.scalars["space_heating_demand_kwh"]


def test_basement_is_a_free_floating_zone_between_house_and_ground(weather):
    building = house()
    before = building.snapshot().sha256
    result = simulate_building(building, weather=weather, settings=settings())
    assert building.snapshot().sha256 == before
    basement = result.hourly["basement_air_temperature_c"]
    assert result.units["basement_air_temperature_c"] == "C"
    assert np.isfinite(basement).all()
    outdoor = result.diagnostics["basement_reduction"]
    assert outdoor["effective_method"] == "unconditioned_zone"
    assert outdoor["exchange"] is None and outdoor["mean_outdoor_air_ach"] == 0
    report = outdoor["basements"][0]
    assert report["volume_m3"] == pytest.approx(200)
    assert report["ceiling_area_m2"] == pytest.approx(80)
    assert report["ground_area_m2"] == pytest.approx(80 + 36 * 2.5)
    # Colder than the heated rooms, warmer than the outdoor annual mean of Gothenburg.
    assert 8 < basement.mean() < result.hourly["indoor_temperature_c"].mean()
    # No basement area, volume or ground contact in the conditioned domain.
    assert building.geometry.conditioned_floor_area_m2 == pytest.approx(160)
    assert result.diagnostics["boundary_reduction"]["ground_area_m2"] == 0
    methods = result.diagnostics["effective_configuration"]["methods"]
    assert methods["thermal_domain"] == "iso52016_1_zones:main+unconditioned_basement"
    assert heating(result) > 0


def test_outdoor_exchange_cools_the_basement_and_raises_heating(weather):
    sealed, ventilated, open_air = (
        simulate_building(house(ach=ach), weather=weather, settings=settings())
        for ach in (None, 0.5, 200.0)
    )
    means = [r.hourly["basement_air_temperature_c"].mean() for r in (sealed, ventilated, open_air)]
    assert means[0] > means[1] > means[2]
    assert heating(sealed) < heating(ventilated) < heating(open_air)
    report = ventilated.diagnostics["basement_reduction"]
    assert report["mean_outdoor_air_ach"] == pytest.approx(0.5)
    assert report["exchange"]["zone_kind"] == "basement"
    # With very large exchange the basement air follows outdoor air.
    from pvlib.iotools import read_epw

    outdoor = read_epw(weather.path)[0]["temp_air"].to_numpy()
    difference = open_air.hourly["basement_air_temperature_c"] - outdoor
    assert np.sqrt(np.mean(difference**2)) < 1.0


def test_explicit_zero_exchange_equals_no_declaration(weather):
    declared = simulate_building(house(ach=0.0), weather=weather, settings=settings())
    absent = simulate_building(house(), weather=weather, settings=settings())
    assert heating(declared) == pytest.approx(heating(absent), rel=1e-12)


@pytest.mark.parametrize(
    "ground",
    [
        dict(ground_policy="conductance_multiplier", ground_coupling_factor=0.4),
        dict(
            ground_policy="prescribed_monthly_temperature",
            monthly_ground_temperatures_c=(8.0,) * 12,
            monthly_ground_temperature_source="declared for the test",
        ),
        ISO13370,
    ],
)
def test_every_ground_policy_reaches_the_basement_zone(weather, ground):
    result = simulate_building(house(ach=0.3), weather=weather, settings=settings(**ground))
    report = result.diagnostics["basement_reduction"]["basements"][0]["ground_reduction"]
    assert report["requested_policy"] == ground["ground_policy"]
    assert np.isfinite(result.hourly["basement_air_temperature_c"]).all()
    # The conditioned domain has no soil contact of its own.
    main = result.diagnostics["ground_reduction"]
    assert main.get("ground_contact", False) is False or main["effective_method"] != (
        "iso13370_periodic_approximation"
    )


def test_iso13370_uses_the_basement_heat_balance_as_reference(weather):
    result = simulate_building(house(ach=0.3), weather=weather, settings=settings(**ISO13370))
    ground = result.diagnostics["basement_reduction"]["basements"][0]["ground_reduction"]
    assert ground["physical_inputs"]["kind"] == "unheated_basement"
    assert ground["monthly_indoor_reference_basis"] == "unheated_basement_heat_balance"
    reference = np.array(ground["monthly_indoor_reference_c"])
    outdoor = np.array(ground["monthly_outdoor_reference_c"])
    assert (reference > outdoor.min()).all() and (reference < 21).all()
    # The hourly basement zone stays near the monthly balance it was linearised around.
    simulated = result.hourly["basement_air_temperature_c"].mean()
    assert simulated == pytest.approx(reference.mean(), abs=2.0)


def test_python_and_native_kernels_agree(weather, monkeypatch):
    from epsm_rc import _iso52016_platform

    if _iso52016_platform._native_kernel() is None:
        pytest.skip("native kernel not installed")
    native = simulate_building(house(ach=0.3), weather=weather, settings=settings())
    monkeypatch.setattr(_iso52016_platform, "_native_kernel", lambda: None)
    python = simulate_building(house(ach=0.3), weather=weather, settings=settings())
    for key in ("space_heating_demand_kwh", "basement_air_temperature_c"):
        np.testing.assert_allclose(native.hourly[key], python.hourly[key], rtol=1e-8, atol=1e-8)


def test_detached_parts_get_one_basement_zone_each(weather):
    building = house()
    first = building.geometry.parts[0]
    second = BuildingPart(
        identifier="annex",
        footprint=Footprint(exterior=((30, 0), (36, 0), (36, 6), (30, 6))),
        storey_elevations_m=first.storey_elevations_m,
    )
    building.geometry = building.geometry.updated(parts=(first, second))
    result = simulate_building(building, weather=weather, settings=settings())
    assert {"basement_0_air_temperature_c", "basement_1_air_temperature_c"} <= set(result.hourly)
    zones = [item["zone"] for item in result.diagnostics["basement_reduction"]["basements"]]
    assert zones == ["basement:annex", "basement:main"]


def test_5r1c_refuses_and_preflight_follows_the_thermal_model(weather):
    building = house()
    legacy = settings(thermal_model="iso13790_5r1c", cold_attic_policy="quasi_steady_buffer")
    with pytest.raises(ValueError, match="unconditioned basement"):
        simulate_building(building, weather=weather, settings=legacy)
    assert not preflight(building, weather=weather, settings=legacy)["ready"]
    report = preflight(building, weather=weather, settings=settings())
    assert report["ready"], report["diagnostics"]
    assert preflight(house(ach=0.3), weather=weather, settings=settings(**ISO13370))["ready"]


def test_output_discovery_lists_the_basement_temperature():
    def available(building, chosen):
        rows = output_capabilities(building, settings=chosen)["outputs"]
        return next(r for r in rows if r["name"] == "basement_air_temperature_c")["available"]

    assert available(house(), settings())
    assert not available(house(depth=0), settings())
    assert not available(house(), settings(thermal_model="iso13790_5r1c"))


def test_monthly_balance_reduces_to_the_steady_unheated_basement():
    # Periodic coefficients equal to the steady one make every month independent:
    # Tb = (Hc Ti + (Hv + Hg) Te) / (Hc + Hv + Hg), the ISO 13370 7.4 balance.
    steady = 30.0
    coefficients = GroundCoefficients(
        steady, steady, steady, 0.2, 0.3, 8.0, 1.0, 1.0, 3.0, 80.0, 36.0, 2.5, 0.0
    )
    outdoor = [-3, -2, 1, 6, 11, 15, 17, 16, 12, 7, 3, -1]
    indoor = [20.0] * 12
    ventilation = [10.0] * 12
    result = unheated_basement_temperatures(coefficients, 40.0, ventilation, outdoor, indoor)
    expected = [(40 * 20 + (10 + steady) * t) / (40 + 10 + steady) for t in outdoor]
    assert result == pytest.approx(expected)
    # Heat entering through the floor above equals the monthly loss in every month.
    damped = GroundCoefficients(
        steady, 45.0, 12.0, 0.2, 0.3, 8.0, 1.0, 1.0, 3.0, 80.0, 36.0, 2.5, 0.0
    )
    weights = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    basement = unheated_basement_temperatures(damped, 40.0, ventilation, outdoor, indoor, weights)
    from epsm_rc.ground import monthly_ground_heat_flows

    flows = monthly_ground_heat_flows(damped, outdoor, basement, weights)
    for tb, te, flow in zip(basement, outdoor, flows):
        assert 40 * (20 - tb) == pytest.approx(flow + 10 * (tb - te))


def test_unheated_basement_balance_uses_the_lagged_external_term():
    from epsm_rc.ground import monthly_ground_heat_flows

    damped = GroundCoefficients(
        30.0, 45.0, 12.0, 0.2, 0.3, 8.0, 1.0, 1.0, 3.0, 80.0, 36.0, 2.5, 0.0
    )
    outdoor = [-3, -2, 1, 6, 11, 15, 17, 16, 12, 7, 3, -1]
    indoor = [20.0] * 12
    ventilation = [10.0] * 12
    plain = unheated_basement_temperatures(damped, 40.0, ventilation, outdoor, indoor)
    basement = unheated_basement_temperatures(
        damped, 40.0, ventilation, outdoor, indoor, external_lag_months=1.0
    )
    assert basement != pytest.approx(plain)
    flows = monthly_ground_heat_flows(damped, outdoor, basement, external_lag_months=1.0)
    # The floor above still balances the lagged ground loss plus the unlagged air exchange.
    for tb, te, flow in zip(basement, outdoor, flows):
        assert 40 * (20 - tb) == pytest.approx(flow + 10 * (tb - te))
