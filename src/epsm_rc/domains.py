# File: domains.py
# Purpose: Prepare and combine coupled main/conditioned-basement 5R1C domains.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-10-29

"""Prepare and combine coupled main/conditioned-basement 5R1C domains.

Notes
-----
Domain use, airflow, reference areas and schedules come from Core's public
resolved snapshot. A physical internal floor is installed once: its existing
room-side active capacity is shared equally between the two reduced domains.
The layer resistance plus declared combined surface resistance connects air nodes.

Examples
--------
See ``docs/roofs-and-basements.md`` for a complete building::

    building.zone_uses = (ZoneUseSpec(zone_kind="basement", use=basement_use, source="..."),)
    result = simulate_building(building, weather=weather, settings=settings)
    result.hourly["basement_indoor_temperature_c"]
"""

import hashlib
import json

import numpy as np

from ._forcing import (  # noqa: F401 - re-exported for existing imports
    DomainSelection,
    HourlyInputs,
    PreparedDomain,
    _immutable_columns,
    _immutable_series,
)
from ._logging import bind_context
from ._results import add_delivery


def _use(zone, validated):
    """A zone's UseSpec, validated once per resolved use ID (Core schema 2)."""
    from epsm_core.specs import UseSpec

    identity = zone.get("operation_id")
    if identity is None:
        return UseSpec.model_validate(zone["operation"])
    if identity not in validated:
        validated[identity] = UseSpec.model_validate(zone["operation"])
    return validated[identity]


def select_domains(building, resolved, settings):
    """Select exactly main and basement, retaining all declared controls and areas."""
    from epsm_core.specs import AirflowSpec

    grouped = {"main": [], "basement": []}
    for zone in resolved.zones.values():
        if not zone["conditioned"]:
            if zone.get("physical_zone_kind") != "attic":
                raise ValueError("RC supports only cold attics outside its conditioned domains")
            continue
        kind = zone.get("physical_zone_kind")
        # A conditioned attic is a heated room of the main space.
        kind = "main" if kind == "attic" else kind
        if kind not in grouped or zone.get("zone_kind") in {"common", "stairwell", "dwelling"}:
            raise ValueError(
                "Coupled RC requires separately resolved main and basement controls; "
                "use per-storey zoning without apartment/common-space controls"
            )
        grouped[kind].append(zone)
    if any(not values for values in grouped.values()):
        raise ValueError("Coupled RC requires explicit main and conditioned-basement domains")
    interfaces = [
        element
        for element in building.elements
        if element.facade_id is None
        and element.elevation_m == 0
        and element.identifier.endswith(".ground_floor")
        and element.boundary == "Internal"
    ]
    if not interfaces:
        raise ValueError("Conditioned basement requires an explicit separating physical floor")
    basement = [
        element
        for element in building.elements
        if element.role.value == "BASEMENT_WALL" or element.identifier.endswith(".basement_floor")
    ]
    base_ids = {element.identifier for element in basement}
    selected_elements = {
        "main": tuple(e for e in building.elements if e.identifier not in base_ids),
        "basement": tuple(basement + interfaces),
    }
    capacity_weights = {element.identifier: 0.5 for element in interfaces}
    selections = []
    validated = {}
    for name, zones in grouped.items():
        uses = [_use(zone, validated) for zone in zones]
        flows = [AirflowSpec.model_validate(zone["airflow"]) for zone in zones]
        if any(use != uses[0] for use in uses) or any(flow != flows[0] for flow in flows):
            raise ValueError(
                f"Coupled RC currently requires uniform operation and airflow within {name}"
            )
        selections.append(
            DomainSelection(
                name,
                sum(zone["floor_area_m2"] for zone in zones),
                sum(zone["volume_m3"] for zone in zones),
                sum(zone["load_reference_area_m2"] for zone in zones),
                uses[0],
                flows[0],
                selected_elements[name],
                capacity_weights,
            )
        )
    conductance = 0.0
    for element in interfaces:
        layer_resistance = sum(
            slot.layer.r_value
            for component in element.construction.components
            for slot in component.layers
        )
        conductance += element.area_m2 / (
            layer_resistance + settings.interzone_floor_surface_resistance_m2_k_w
        )
    report = {
        "method": "two_coupled_5r1c_domains",
        "domains": [selection.identity() for selection in selections],
        "interzone_floor_area_m2": sum(element.area_m2 for element in interfaces),
        "interzone_floor_conductance_w_k": conductance,
        "interzone_surface_resistance_m2_k_w": settings.interzone_floor_surface_resistance_m2_k_w,
        "interzone_capacity": "existing_one_room_side_active_capacity_split_equally_between_domains",
        "interzone_heat_exchange": "symmetric_air_node_conductance_equal_and_opposite",
        "interzone_floor_thermal_bridge_uplift": "not_applied_to_internal_boundary",
    }
    return selections, conductance, report


def _run_coupled_domains(prepared, conductance):
    """Use native loops only when both prepared models retain their equations."""
    from .iso13790 import _can_use_native

    count = len(prepared[0].time_axis)
    if any(
        domain.forcing is None
        or not _can_use_native(domain.model, needs_demand=True, prepared=True)
        for domain in prepared
    ):
        from .coupled import step_domains

        powers, temperatures, exchanges = (np.zeros((2, count)) for _ in range(3))
        residuals = np.zeros(count)
        models = [domain.model for domain in prepared]
        for hour in range(count):
            solution = step_domains(
                models,
                [domain.input_at(hour) for domain in prepared],
                conductance,
                heating_limit_w=[domain.heating_limits_w[hour] for domain in prepared],
                cooling_limit_w=[domain.cooling_limits_w[hour] for domain in prepared],
            )
            for model, power in zip(models, solution.power_w):
                model._last_hvac_power = float(power)  # heat-recovery bypass mode
            powers[:, hour] = solution.power_w
            temperatures[:, hour] = solution.temperature_c
            exchanges[:, hour] = solution.exchange_w
            residuals[hour] = solution.balance_residual_w
        return powers, temperatures, exchanges, residuals

    from ._core_rs import run_coupled_domains_hourly

    limits = [
        np.asarray(limit, dtype=np.float64)
        for domain in prepared
        for limit in (domain.heating_limits_w, domain.cooling_limits_w)
    ]
    return run_coupled_domains_hourly(
        prepared[0].model,
        prepared[1].model,
        prepared[0].forcing,
        prepared[1].forcing,
        *limits,
        conductance_w_k=float(conductance),
    )


def simulate_conditioned_domains(preparation, prepare_domain):
    """Run conservative coupled controls from one captured building preparation.

    ``prepare_domain(preparation, domain=selection)`` reduces each selected domain;
    the platform adapter supplies it, so this module never imports the adapter.
    """
    building, settings = preparation.building, preparation.settings
    selections, conductance, reduction = select_domains(building, preparation.resolved, settings)
    prepared = [prepare_domain(preparation, domain=selection) for selection in selections]
    count = len(prepared[0].time_axis)
    network_run = None
    if prepared[0].iso52016 is not None:
        # ISO 52016-1: both domains (and any cold attic) are zones of one network.
        from ._iso52016_platform import run_network

        network_run = run_network(prepared)
        powers = np.ascontiguousarray(network_run.power[:, :2].T)
        temperatures = np.ascontiguousarray(network_run.air[:, :2].T)
        exchanges, residuals = network_run.exchanges, np.zeros(count)
    else:
        powers, temperatures, exchanges, residuals = _run_coupled_domains(prepared, conductance)
    # ISO 52016-1 runs already name their zones, e.g. main+basement+1_attic.
    thermal_domain = None if network_run is not None else "coupled_main_and_conditioned_basement"
    coupling = (
        [
            "Two coupled conditioned domains with separately resolved main and basement schedules",
            "Main and basement are zones of one ISO 52016-1 network with separate schedules",
            "The separating floor is one five-node chain with Table 25 films on both faces",
        ]
        if network_run is not None
        else [
            "Two coupled conditioned domains with separately resolved main and basement schedules",
            "Separating floor layer resistance plus declared surface films connects the air nodes",
            "Separating floor active storage is divided equally, preserving existing one-side total capacity",
        ]
    )
    return _assemble(
        preparation,
        prepared,
        powers,
        temperatures,
        exchanges,
        residuals,
        network_run,
        reduction,
        thermal_domain,
        coupling,
    )


def simulate_operating_zones(preparation, prepare_domain, topology, ground_reduction):
    """Run several operating zones and unconditioned parts as one ISO 52016-1 network.

    Parameters
    ----------
    preparation : object
        The captured building, weather and settings.
    prepare_domain : callable
        ``prepare_domain(preparation, domain=selection)``, supplied by the platform adapter.
    topology : epsm_rc.topology.Topology
        Operating zones and the constructions between them.
    ground_reduction : callable
        The platform's ground reduction, for an unconditioned basement.

    Returns
    -------
    epsm_core.results.SimulationResult
        Building totals, ``<zone>_indoor_temperature_c`` and
        ``<zone>_space_heating_demand_kwh`` per conditioned zone, and
        ``<zone>_air_temperature_c`` per unconditioned part, attic and basement.
    """
    from dataclasses import replace

    from ._iso52016_platform import run_network
    from .basement import reduce_basements

    prepared = [prepare_domain(preparation, domain=selection) for selection in topology.domains]
    basement = reduce_basements(
        preparation.building,
        preparation.spec,
        preparation.settings,
        preparation.resolved,
        ground_reduction,
        outdoor_temperatures=preparation.data["temp_air"],
        time_axis=preparation.axis,
    )
    prepared[0].iso52016 = replace(
        prepared[0].iso52016,
        basements=basement.zones,
        links=topology.links,
        physical=tuple(preparation.building.elements),
    )
    run = run_network(prepared)
    conditioned = [i for i, selection in enumerate(topology.domains) if selection.conditioned]
    powers = np.ascontiguousarray(run.power[:, conditioned].T)
    temperatures = np.ascontiguousarray(run.air[:, conditioned].T)
    count = len(conditioned)
    result = _assemble(
        preparation,
        [prepared[i] for i in conditioned],
        powers,
        temperatures,
        None,
        np.zeros(powers.shape[1]),
        run,
        topology.report,
        run.zone_label(),
        [
            f"{count} conditioned operating zone{'s' if count != 1 else ''} of one "
            "ISO 52016-1 network, each with its own schedules, gains, airflow and thermostat",
            "Core zones with the same use and airflow are merged into one operating zone",
            "Constructions between operating zones are five-node chains with a face in each zone",
        ],
    )
    for index, selection in enumerate(topology.domains):
        if not selection.conditioned:
            key = f"{selection.name}_air_temperature_c"
            result.hourly[key] = run.air[:, index].copy()
            result.units[key] = "C"
    for key, values in run.basement_hourly().items():
        result.hourly[key] = values
        result.units[key] = "C"
    if basement.zones:
        result.diagnostics["basement_reduction"] = basement.diagnostics
    return result


def _assemble(
    preparation,
    prepared,
    powers,
    temperatures,
    exchanges,
    residuals,
    network_run,
    reduction,
    thermal_domain,
    coupling,
):
    """Combine the solved conditioned domains into one building result."""
    from epsm_core.results import SimulationResult

    building, settings = preparation.building, preparation.settings
    count = len(prepared[0].time_axis)
    results = [
        domain.finish(powers[index], temperatures[index]) for index, domain in enumerate(prepared)
    ]
    if any(
        result.diagnostics["physical_inputs_sha256"]
        != results[0].diagnostics["physical_inputs_sha256"]
        for result in results
    ):
        raise ValueError("Coupled domains consumed different physical Building inputs")
    hourly = {}
    for key in dict.fromkeys(key for result in results for key in result.hourly):
        if key == "indoor_temperature_c":
            hourly[key] = sum(
                result.hourly[key] * domain.volume_m3 for result, domain in zip(results, prepared)
            ) / sum(domain.volume_m3 for domain in prepared)
        else:
            hourly[key] = sum(result.hourly.get(key, np.zeros(count)) for result in results)
    for index, domain in enumerate(prepared):
        hourly[f"{domain.name}_indoor_temperature_c"] = temperatures[index]
        hourly[f"{domain.name}_space_heating_demand_kwh"] = np.maximum(powers[index], 0) / 1000
        if exchanges is not None:
            hourly[f"interzone_heat_to_{domain.name}_w"] = exchanges[index]
    if network_run is not None:
        hourly.update(network_run.attic_hourly())
    scalars = {key: float(values.sum()) for key, values in hourly.items() if key.endswith("kwh")}
    units = {
        key: "kWh" if key.endswith("kwh") else "W" if key.endswith("_w") else "C" for key in hourly
    }
    diagnostics = dict(results[0].diagnostics)
    # The cold attics are reduced with the one domain that hosts them.
    diagnostics["attic_reduction"] = next(
        (
            result.diagnostics["attic_reduction"]
            for result in results
            if result.diagnostics["attic_reduction"]["effective_method"] != "not_required"
        ),
        diagnostics["attic_reduction"],
    )
    diagnostics["accepted"] = all(result.diagnostics["accepted"] for result in results)
    if thermal_domain is not None:
        diagnostics["effective_configuration"] = {
            **diagnostics["effective_configuration"],
            "methods": {
                **diagnostics["effective_configuration"]["methods"],
                "thermal_domain": thermal_domain,
            },
        }
    diagnostics["domain_reduction"] = {
        **reduction,
        "maximum_control_balance_residual_w": float(residuals.max()),
        "maximum_interzone_exchange_sum_w": (
            float(np.max(np.abs(exchanges.sum(axis=0)))) if exchanges is not None else 0.0
        ),
    }
    diagnostics["domains"] = {
        domain.name: result.diagnostics for domain, result in zip(prepared, results)
    }
    if settings.ground_policy == "iso13370_periodic_approximation" and any(
        result.diagnostics["ground_reduction"]["effective_method"]
        == "iso13370_periodic_approximation"
        for result in results
    ):
        diagnostics["ground_reduction"] = {
            "requested_policy": settings.ground_policy,
            "effective_method": "iso13370_periodic_approximation",
            "effective_multiplier": 1.0,
            "steady_conductance_w_k": sum(
                result.diagnostics["ground_reduction"].get("steady_conductance_w_k", 0.0)
                for result in results
            ),
            "per_domain": {
                domain.name: result.diagnostics["ground_reduction"]
                for domain, result in zip(prepared, results)
            },
        }
    numeric_properties = [
        "internal_surface_area_m2",
        "effective_mass_area_m2",
        "thermal_capacitance_j_k",
        "surface_air_conductance_w_k",
        "mass_surface_conductance_w_k",
        "opaque_transmission_conductance_w_k",
        "effective_ground_conductance_w_k",
        "mass_exterior_conductance_w_k",
        "sky_radiation_loss_w",
    ]
    diagnostics["reduced_properties"] = {
        key: sum(result.diagnostics["reduced_properties"][key] for result in results)
        for key in numeric_properties
    }
    diagnostics["reduced_properties"]["mass_exterior_coupling_fallback"] = any(
        result.diagnostics["reduced_properties"]["mass_exterior_coupling_fallback"]
        for result in results
    )
    diagnostics["boundary_reduction"] = {
        **diagnostics["boundary_reduction"],
        **{
            key: sum(result.diagnostics["boundary_reduction"][key] for result in results)
            for key in (
                "outdoor_opaque_area_m2",
                "ground_area_m2",
                "ground_floor_area_m2",
                "ground_wall_area_m2",
                "conditioned_basement_floor_area_m2",
                "outdoor_window_area_m2",
                "adiabatic_opaque_area_m2",
            )
        },
    }
    diagnostics["boundary_reduction"]["internal_opaque_area_m2"] = sum(
        element.area_m2
        for element in building.elements
        if element.boundary == "Internal" and hasattr(element.construction, "components")
    )
    diagnostics["approximations"] = [
        *coupling,
        *[
            item
            for item in diagnostics["approximations"]
            if item != "One aggregated conditioned thermal domain"
        ],
    ]
    run_id = hashlib.sha256(
        json.dumps(
            {"domain_runs": [result.run_id for result in results], "coupling": reduction},
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
    ).hexdigest()
    bind_context(run_id=run_id)
    result = SimulationResult(run_id, scalars, hourly, units, diagnostics, {}, results[0].time_axis)
    return add_delivery(result, preparation.spec, prepared, temperatures)
