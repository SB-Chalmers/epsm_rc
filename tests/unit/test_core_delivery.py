# File: test_core_delivery.py
# Purpose: PV, FVP and heating delivery run through Core's shared delivery step.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-12-14

"""PV, FVP and heating delivery run through Core's shared delivery step."""

from importlib.resources import files

import numpy as np
import pytest

core = pytest.importorskip("epsm_core")
if not hasattr(core, "apply_delivery"):
    pytest.skip("needs Core with apply_delivery", allow_module_level=True)

from epsm_core import Building, Footprint, Weather  # noqa: E402
from epsm_core.outputs import delivery_output_capabilities  # noqa: E402
from epsm_core.specs import DeliverySpec, FVPSpec, GeometrySpec, PVSpec, RenewablesSpec  # noqa: E402

from epsm_rc import RCSettings, simulate_building  # noqa: E402

CAPACITY_KW = 4.0


def with_fvp_and_pv(building, capacity_kw=CAPACITY_KW):
    hvac = building.hvac
    building.assign_inputs(
        hvac=hvac.with_changes(
            airflow=hvac.airflow.updated(topology="F", sensible_recovery_effectiveness=0),
            delivery=DeliverySpec(fvp=FVPSpec(cop=3, capacity_kw=capacity_kw)),
            renewables=RenewablesSpec(
                pv_systems=(PVSpec(dc_capacity_kw=5), PVSpec(dc_capacity_kw=3, azimuth_deg=90))
            ),
        )
    )
    return building


@pytest.fixture
def fake_pvwatts(monkeypatch):
    """Count PVWatts calls; PV physics is Core's (SAM) and is tested there."""
    import epsm_core.pv

    calls = []

    def run(pv, climate):
        calls.append(pv.dc_capacity_kw)
        return {"pv_hourly_kwh": np.full(climate.hours_in_year, pv.dc_capacity_kw / 10)}

    monkeypatch.setattr(epsm_core.pv, "run_pvwatts", run)
    return calls


def simulate(building, **settings):
    return simulate_building(
        building,
        weather=Weather.from_epw(files("epsm_rc").joinpath("data/epw/goteborg.epw")),
        settings=RCSettings(
            airflow_policy="sensible_only_unlimited_supply",
            ground_policy="conductance_multiplier",
            **settings,
        ),
    )


def delivery_fields(building):
    return {
        row["name"]
        for row in delivery_output_capabilities(building)
        if row["available"] and row["resolution"] == "hourly"
    }


def test_fvp_and_pv_buildings_run_with_the_energyplus_result_fields(fake_pvwatts):
    building = with_fvp_and_pv(Building(preset="illustrative-reference"))
    result = simulate(building)
    fields = delivery_fields(building)
    assert fields == {
        "fvp_heat_kwh",
        "fvp_electricity_kwh",
        "backup_input_kwh",
        "fvp_extracted_heat_kwh",
        "pv_generation_kwh",
    }
    assert fields <= set(result.hourly)
    for name in fields:
        assert result.units[name] == "kWh"
        assert result.scalars[name] == pytest.approx(result.hourly[name].sum())
    assert fake_pvwatts == [5, 3]
    np.testing.assert_allclose(result.hourly["pv_generation_kwh"], 0.8)
    heat = result.hourly["fvp_heat_kwh"]
    assert (heat <= CAPACITY_KW + 1e-12).all()
    fvp = building.hvac.delivery.fvp
    np.testing.assert_allclose(
        heat + result.hourly["backup_input_kwh"] * fvp.backup_efficiency,
        result.hourly["space_heating_demand_kwh"] + result.hourly["dhw_load_kwh"],
    )


def test_coupled_basement_counts_fvp_capacity_and_pv_once(fake_pvwatts):
    building = Building(
        preset="illustrative-reference",
        geometry=GeometrySpec.from_footprint(
            Footprint.rectangle(10, 8),
            storeys=3,
            storey_height_m=3,
            basement_depth_m=2.5,
            basement_conditioned=True,
        ),
    )
    building.facade = building.facade.updated(default_wwr=0)
    # A small heat pump binds in many hours: summing domains would double it.
    with_fvp_and_pv(building, capacity_kw=1.0)
    result = simulate(building, thermal_model="iso13790_5r1c", self_shadowing_policy="ignore")
    assert fake_pvwatts == [5, 3]
    np.testing.assert_allclose(result.hourly["pv_generation_kwh"], 0.8)
    assert (result.hourly["fvp_heat_kwh"] <= 1.0 + 1e-12).all()
    assert result.hourly["fvp_heat_kwh"].max() == pytest.approx(1.0)


def test_rc_holds_no_pv_or_heat_pump_delivery_code():
    import epsm_rc

    source = "\n".join(
        path.read_text() for path in files(epsm_rc).iterdir() if path.name.endswith(".py")
    )
    for name in ("PySAM", "Pvwatts", "fvp_delivery", "heating_delivery_for_domain"):
        assert name not in source
