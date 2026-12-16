# File: basement.py
# Purpose: Unconditioned basements resolved from Core's physical zones.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-12-14

"""Unconditioned basements resolved from Core's physical zones.

An unconditioned basement is a free-floating zone of the ISO 52016-1 network,
as it is a zone without HVAC in EnergyPlus. Its slab and buried walls keep
their node chains and the selected ground boundary, the floor above it is one
element with a face in each zone, and its air node takes the outdoor exchange
declared on the Building (none when nothing is declared).

Notes
-----
Core owns the zones, areas and element ownership. One network zone is formed
per building part. The ISO 13790 5R1C model has no node for such a zone, so it
refuses the building.

With ``ground_policy="iso13370_periodic_approximation"`` the equivalent monthly
ground temperature needs the basement's own temperature, which is a result.
ISO 13370:2017 7.4 solves the same problem for an unheated basement with a
steady heat balance of the basement air; here that balance is solved for each
month with the periodic terms of the monthly method
(:func:`epsm_rc.ground.unheated_basement_temperatures`).

Examples
--------
Example::

    geometry = GeometrySpec.from_footprint(
        Footprint.rectangle(10, 8), storeys=2, storey_height_m=3, basement_depth_m=2.5
    )
    building = Building(preset="illustrative-reference", geometry=geometry)
    building.unconditioned_exchange = (
        UnconditionedExchangeSpec(zone_kind="basement", outdoor_air_ach=0.3, source="..."),
    )
    result = simulate_building(building, weather=weather, settings=settings)
    result.hourly["basement_air_temperature_c"]
"""

from dataclasses import dataclass, field
from math import isclose

import numpy as np

CEILING_SURFACE_RESISTANCE_M2_K_W = 0.17
"""ISO 6946 downward-flow film (m² K/W), used on both faces of the floor above."""


@dataclass(frozen=True)
class BasementReduction:
    """Unconditioned basement zones of one building.

    ``element_ids`` are the physical elements inside those zones (slab, buried
    walls, partitions); they leave the conditioned domain. ``zones`` holds one
    record per network zone and ``diagnostics`` what a result reports.
    """

    element_ids: frozenset = frozenset()
    zones: tuple = ()
    diagnostics: dict = field(default_factory=lambda: {"effective_method": "not_required"})


@dataclass(frozen=True)
class _GroundScope:
    """The part of a building that one unconditioned basement puts on the ground."""

    elements: tuple
    use: object
    ceiling_w_k: float
    ventilation_w_k: np.ndarray
    exposed_wall_w_k: float = 0.0
    unconditioned: bool = True

    def monthly_reference_c(
        self, coefficients, outdoor, indoor, weights, months, surface=None, external_lag_months=0.0
    ):
        """Monthly basement air temperatures (°C) for the ISO 13370 boundary."""
        from .ground import unheated_basement_temperatures

        ventilation = [
            float(self.ventilation_w_k[months == m].mean()) + self.exposed_wall_w_k
            for m in range(1, 13)
        ]
        return unheated_basement_temperatures(
            coefficients,
            self.ceiling_w_k,
            ventilation,
            outdoor,
            indoor,
            weights,
            ground_surface_monthly_temperatures_c=surface,
            external_lag_months=external_lag_months,
        )


def _layer_resistance(construction):
    return sum(
        slot.layer.r_value for component in construction.components for slot in component.layers
    )


def reduce_basements(
    building,
    spec,
    settings,
    resolved,
    ground_reduction,
    *,
    outdoor_temperatures=None,
    time_axis=None,
    ground_irradiance=None,
):
    """Resolve unconditioned basements into free-floating network zones.

    Parameters
    ----------
    building : epsm_core.Building
        Physical elements and constructions.
    spec : epsm_core.specs.BuildingSpec
        Resolved inputs of the same building.
    settings : RCSettings
        Reduction policies; the thermal model must be ISO 52016-1.
    resolved : epsm_core.resolved.ResolvedBuildingInput
        Core's zones, surfaces and internal mass.
    ground_reduction : callable
        The platform's ground reduction, called once per basement zone.
    outdoor_temperatures, time_axis, ground_irradiance : array-like, optional
        Hourly outdoor air (°C) and its calendar. Without them only inputs are
        checked, as in preflight.

    Returns
    -------
    BasementReduction
        Empty when the building has no unconditioned basement.

    Raises
    ------
    ValueError
        The thermal model is 5R1C, the basement has windows or doors, meets
        outdoor air other than through walls or meets another unconditioned
        zone, or an element lies only partly in the basement.
    """
    from epsm_core.bridges import thermal_bridge_uplifts

    geometry = spec.geometry
    if not geometry.basement_depth_m or geometry.basement_conditioned:
        return BasementReduction()
    names = [
        name
        for name, zone in resolved.zones.items()
        if not zone["conditioned"] and zone.get("physical_zone_kind") == "basement"
    ]
    if not names:
        return BasementReduction()
    if getattr(settings.thermal_model, "value", settings.thermal_model) != "iso52016_1":
        raise ValueError(
            "An unconditioned basement is a zone of its own and needs thermal_model='iso52016_1'"
        )
    exchanges = [e for e in spec.unconditioned_exchange if e.zone_kind == "basement"]
    count = len(time_axis) if time_axis is not None else 0
    if exchanges:
        fraction = np.asarray(exchanges[0].fraction.hourly(spec.climate.calendar_year), float)
        ach = float(exchanges[0].outdoor_air_ach)
    else:
        fraction, ach = np.ones(count or 1), 0.0
    elements = {element.identifier: element for element in building.elements}
    uplift = thermal_bridge_uplifts(spec)["basement_ceiling"]
    groups = {}
    for name in names:
        groups.setdefault(tuple(resolved.zones[name]["part_ids"]), []).append(name)
    zones, owned, reports = [], set(), []
    for part_ids, members in groups.items():
        inside = set(members)
        faces = [face for face in resolved.surfaces if face["zone"] in inside]
        local, ceilings = {}, []
        for face in faces:
            identifier = face["physical_element_id"]
            if face["boundary"] == "Surface":
                adjacent = next(
                    (
                        other["zone"]
                        for other in resolved.surfaces
                        if other["name"] == face["adjacent"]
                    ),
                    None,
                )
                if adjacent in inside:
                    continue
                if (
                    adjacent is None
                    or resolved.zones[adjacent].get("physical_zone_kind") != "main"
                    or face["kind"] != "Ceiling"
                    or identifier not in elements
                ):
                    raise ValueError(
                        "An unconditioned basement may only meet the storey above it, through "
                        "the floor between them"
                    )
                ceilings.append((identifier, face["net_area_m2"]))
                continue
            if face["opening_area_m2"]:
                raise ValueError("Unconditioned basements with windows or doors are not supported")
            if face["boundary"] == "Outdoors" and face["kind"] != "Wall":
                raise ValueError("An unconditioned basement meets outdoor air only through walls")
            if identifier not in elements:
                raise ValueError("Basement faces need an explicit physical construction owner")
            local[identifier] = local.get(identifier, 0.0) + face["net_area_m2"]
        for identifier, area in local.items():
            if not isclose(area, elements[identifier].area_m2, rel_tol=1e-6, abs_tol=1e-6):
                raise ValueError(f"{identifier} lies only partly in the unconditioned basement")
        storage = {
            item["physical_element_id"]
            for item in resolved.internal_mass
            if item["zone"] in inside and item["physical_element_id"] in elements
        }
        if not ceilings or not any(elements[i].boundary == "Ground" for i in local):
            raise ValueError("An unconditioned basement needs a floor above it and ground contact")
        ceiling_ids = {identifier for identifier, _ in ceilings}
        for identifier in ceiling_ids:
            area = sum(a for i, a in ceilings if i == identifier)
            if not isclose(area, elements[identifier].area_m2, rel_tol=1e-6, abs_tol=1e-6):
                raise ValueError(f"{identifier} lies only partly above the unconditioned basement")
        volume = sum(resolved.zones[name]["volume_m3"] for name in members)
        floor_area = sum(resolved.zones[name]["floor_area_m2"] for name in members)
        ceiling_w_k = sum(
            area
            * (1 + uplift)
            / (
                _layer_resistance(elements[identifier].construction)
                + 2 * CEILING_SURFACE_RESISTANCE_M2_K_W
            )
            for identifier, area in ceilings
        )
        ventilation = settings.air_volumetric_heat_capacity_j_m3_k * ach * fraction * volume / 3600
        own = tuple(elements[identifier] for identifier in (*local, *sorted(storage - set(local))))
        # Walls above grade lose heat to outdoor air; the monthly ISO 13370
        # balance takes them as a steady conductance beside the air exchange.
        exposed = tuple(e for e in own if e.boundary == "Outdoors")
        exposed_wall_w_k = sum(
            e.area_m2 * e.construction.u_value * (1 + thermal_bridge_uplifts(spec)["wall"])
            for e in exposed
        )
        scope = _GroundScope(own, spec.use, ceiling_w_k, ventilation, exposed_wall_w_k)
        monthly, _, ground = ground_reduction(
            spec.envelope,
            settings,
            building=building,
            spec=spec,
            resolved=resolved,
            domain=scope,
            outdoor_temperatures=outdoor_temperatures,
            time_axis=time_axis,
            ground_irradiance=ground_irradiance,
        )
        name = "basement" if len(groups) == 1 else "basement:" + "+".join(part_ids)
        zones.append(
            {
                "name": name,
                "resolved_zones": tuple(members),
                "volume_m3": volume,
                "floor_area_m2": floor_area,
                "elements": own,
                "ceilings": tuple(
                    (identifier, area, uplift * area * elements[identifier].construction.u_value)
                    for identifier, area in ceilings
                ),
                "ventilation_w_k": ventilation,
                "ground_reduction": ground,
                "monthly_ground": monthly,
            }
        )
        owned.update(element.identifier for element in own)
        reports.append(
            {
                "zone": name,
                "resolved_zones": list(members),
                "volume_m3": volume,
                "floor_area_m2": floor_area,
                "ceiling_area_m2": sum(area for _, area in ceilings),
                "ceiling_conductance_w_k": ceiling_w_k,
                "ground_area_m2": sum(
                    area for i, area in local.items() if elements[i].boundary == "Ground"
                ),
                "ground_reduction": ground,
            }
        )
        if exposed:
            reports[-1]["exposed_wall_area_m2"] = sum(e.area_m2 for e in exposed)
            reports[-1]["exposed_wall_conductance_w_k"] = exposed_wall_w_k
    return BasementReduction(
        frozenset(owned),
        tuple(zones),
        {
            "effective_method": "unconditioned_zone",
            "exchange": exchanges[0].model_dump(mode="json") if exchanges else None,
            "mean_outdoor_air_ach": ach * float(np.mean(fraction)),
            "basements": reports,
            "storage": "iso52016_node_chains",
            "ceiling": "interzone_node_chain",
        },
    )
