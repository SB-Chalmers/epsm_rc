# File: _results.py
# Purpose: Assemble owned RC numerical outputs and inspectable assumptions.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-10-29

"""Result accounting has no file access; the caller owns optional output writing.

Notes
-----
``finish_domain`` turns hourly HVAC power and air temperature of one
prepared domain into a ``SimulationResult``: demand and delivered energy in
kWh, airflow and fan energy, diagnostics and the run identity. It performs no
file access; ``simulate_building`` writes optional output afterwards.

Examples
--------
Example::

    from importlib.resources import files
    from epsm_core import Building, Weather
    from epsm_rc import RCSettings, simulate_building

    weather = Weather.from_epw(files("epsm_rc") / "data/epw/goteborg.epw")
    settings = RCSettings(
        airflow_policy="sensible_only_unlimited_supply",
        ground_policy="conductance_multiplier",
    )
    building = Building(preset="illustrative-reference")

    result = simulate_building(building, weather=weather, settings=settings)
    annual = result.scalars["space_heating_demand_kwh"]  # summed by finish_domain
"""

from dataclasses import asdict, dataclass, fields

import numpy as np

BASE_OUTPUT_UNITS = {
    "space_heating_demand_kwh": "kWh",
    "cooling_demand_kwh": "kWh",
    "indoor_temperature_c": "C",
    "internal_gains_convective_w": "W",
    "internal_gains_radiant_w": "W",
    "dhw_load_kwh": "kWh",
}
ANGULAR_WINDOW_OUTPUTS = (
    "window_incident_beam_w",
    "window_incident_sky_diffuse_w",
    "window_incident_ground_diffuse_w",
    "window_transmitted_solar_w",
    "window_inward_absorbed_solar_w",
)
ANGULAR_DERIVED_OUTPUTS = (
    "window_solar_heat_gain_w",
    "opaque_solar_heat_gain_w",
    "sky_radiation_loss_w",
)


def finish_domain(
    power,
    indoor,
    *,
    airflow_capabilities,
    areas,
    attic,
    axis,
    convective_gains,
    context_shading,
    overhang_shading,
    facade_shading,
    domain,
    effective_configuration,
    elements,
    gain_reduction,
    ground_multiplier,
    ground_reduction,
    grouped,
    implementation,
    model,
    optical_models,
    physical_hash,
    radiant_gains,
    radiation_hourly,
    reference_area,
    run_id,
    self_shadowing,
    settings,
    spec,
    use,
):
    """Assemble one domain result after the numerical recurrence has completed."""
    from epsm_core.results import SimulationResult

    hourly = {
        "space_heating_demand_kwh": np.maximum(power, 0) / 1000,
        "cooling_demand_kwh": np.maximum(-power, 0) / 1000,
        "indoor_temperature_c": indoor,
        "internal_gains_convective_w": convective_gains,
        "internal_gains_radiant_w": radiant_gains,
    }
    hourly.update(radiation_hourly)
    dhw = np.asarray(use.dhw_fraction.hourly(spec.climate.calendar_year), dtype=float)
    hourly["dhw_load_kwh"] = (
        dhw / dhw.sum() * use.dhw_kwh_m2_year * reference_area if dhw.sum() else dhw
    )
    scalars = {key: float(values.sum()) for key, values in hourly.items() if key.endswith("kwh")}
    units = {
        key: BASE_OUTPUT_UNITS.get(
            key, "kWh" if key.endswith("kwh") else "W" if key.endswith("_w") else "C"
        )
        for key in hourly
    }
    diagnostics = {
        "accepted": all(np.isfinite(v).all() for v in hourly.values()),
        "engine": "epsm_rc",
        "reduction": asdict(settings),
        "effective_configuration": effective_configuration,
        "gain_reduction": gain_reduction,
        "reduced_properties": {
            "internal_surface_area_m2": model._a_tot,
            "effective_mass_area_m2": model._mass_area,
            "thermal_capacitance_j_k": model._c_m,
            "surface_air_conductance_w_k": model._h_tr_is,
            "mass_surface_conductance_w_k": model._h_tr_ms,
            "opaque_transmission_conductance_w_k": model._h_tr_op,
            "effective_ground_conductance_w_k": model._h_tr_ground * ground_multiplier,
            "mass_exterior_conductance_w_k": model._h_tr_em,
            "mass_exterior_coupling_fallback": bool(
                model._h_tr_op > 0 and model._h_tr_ms > 0 and model._h_tr_op >= model._h_tr_ms
            ),
            "sky_radiation_loss_w": model.calc_sky_radiation_loss(),
        },
        "implementation": implementation,
        "physical_inputs_sha256": physical_hash,
        "boundary_reduction": {
            "source": "Core physical element boundaries",
            "outdoor_opaque_area_m2": areas["wall"] + areas["roof"],
            "ground_area_m2": areas["ground"],
            "ground_floor_area_m2": sum(
                e.area_m2 for e in grouped["ground"] if e.role.value != "BASEMENT_WALL"
            ),
            "ground_wall_area_m2": sum(
                e.area_m2 for e in grouped["ground"] if e.role.value == "BASEMENT_WALL"
            ),
            "conditioned_basement_floor_area_m2": (
                spec.geometry.footprint_area_m2
                if spec.geometry.basement_conditioned
                and (domain is None or domain.name == "basement")
                else 0.0
            ),
            "outdoor_window_area_m2": areas["window"],
            "adiabatic_opaque_area_m2": sum(
                element.area_m2
                for element in elements
                if element.boundary == "Adiabatic" and hasattr(element.construction, "components")
            ),
            "internal_opaque_area_m2": sum(
                element.area_m2
                for element in elements
                if element.boundary == "Internal" and hasattr(element.construction, "components")
            ),
            "opaque_capacity_basis": "one room-side effective depth per installed opaque element",
            "internal_active_depth_faces": 1,
            "neighbor_temperature_modelled": False,
        },
        "airflow_capabilities": airflow_capabilities,
        "ground_reduction": ground_reduction,
        "self_shadowing": self_shadowing,
        "context_shading": context_shading,
        "overhang_shading": overhang_shading,
        "facade_shading": facade_shading,
        "attic_reduction": attic.diagnostics,
        "approximations": [
            "One aggregated conditioned thermal domain",
            "Shared walls are adiabatic; shared/internal depth-limited opaque storage is retained",
            "Perez solar gains with scalar window shading and reported ISO hourly context horizon shading",
            "Room-side mass depth and construction-capacity mass-area rule from explicit policy",
            "Ground boundary or conductance multiplier explicitly selected and reported",
            (
                "Solar gains use fixed whole-window SHGC"
                if settings.window_optics == "constant_shgc"
                else "Solar gains use angular transmission and nominal inward absorption"
            ),
            "No fan heat feedback",
            "Explicit gain partitions use supplied sensible heat; legacy gain treatment is separately reported",
            "Internal area, gain split, node transfer and air heat capacity from explicit policy",
            "Fixed sky-air difference and sky exchange coefficients from explicit policy",
            "Heat recovery reduces mechanical conductance once; infiltration is unrecovered",
        ],
        "empirical_validation": "not_established_by_harmonisation",
    }
    if radiation_hourly:
        diagnostics["radiation"] = {
            "solar_time": settings.solar_time.value,
            "window_optics": settings.window_optics.value,
            "diffuse_optics": "isotropic_hemispherical_average_of_angular_model",
            "inward_absorption": "nominal_summer_inward_fraction",
            "longwave": "unchanged_fixed_sky_air_difference",
            "annual_kwh": {
                name: float(values.sum()) / 1000 for name, values in radiation_hourly.items()
            },
            "optical_models": [
                {
                    "u_value_w_m2k": u,
                    "shgc": g,
                    "normal_transmittance": optics.normal_transmittance,
                    "normal_reflectance": optics.normal_reflectance,
                    "inward_fraction": optics.inward_fraction,
                }
                for (u, g), optics in optical_models.items()
            ],
        }
    if not diagnostics["accepted"]:
        raise ValueError("RC calculation produced non-finite output")
    return SimulationResult(run_id, scalars, hourly, units, diagnostics, {}, axis)


def add_delivery(result, spec, domains, indoor_temperatures):
    """Add Core's shared FVP, heating-delivery and PV energy to a whole-building result.

    Parameters
    ----------
    result : epsm_core.results.SimulationResult
        Whole-building RC result with hourly space-heating and DHW demand in kWh.
        Updated in place and returned.
    spec : epsm_core.specs.BuildingSpec
        Validated building input that declares delivery and PV systems.
    domains : sequence of PreparedDomain
        Every solved conditioned domain, each with its load reference area in
        square metres and its validated airflow.
    indoor_temperatures : sequence of numpy.ndarray
        Hourly air temperature of each domain in degrees Celsius, in the same order.

    Returns
    -------
    epsm_core.results.SimulationResult
        The same result with every delivery and PV field in kWh, hourly and annual.

    Notes
    -----
    RC holds no delivery or PV code. ``epsm_core.apply_delivery`` runs once for the
    whole building, so FVP capacity and PV systems are counted once. The exhaust-air
    temperature is the load-reference-area weighted domain air temperature.
    """
    from epsm_core import apply_delivery

    areas = [domain.reference_area_m2 for domain in domains]
    extra = apply_delivery(
        spec,
        space_heating_kwh=result.hourly["space_heating_demand_kwh"],
        dhw_kwh=result.hourly["dhw_load_kwh"],
        exhaust_temperature_c=np.average(indoor_temperatures, axis=0, weights=areas),
        reference_area_m2=sum(areas),
        airflows=[(domain.reference_area_m2, domain.airflow) for domain in domains],
    )
    result.hourly.update(extra)
    result.units.update({key: "kWh" for key in extra})
    result.scalars.update({key: float(values.sum()) for key, values in extra.items()})
    if spec.delivery.heating is not None:
        result.diagnostics["heating_delivery"] = spec.delivery.heating.model_dump(mode="json")
    return result


@dataclass(frozen=True)
class DomainReduction:
    """Everything one domain reduction produced that its results report.

    Built once by the platform adapter; ``finish`` assembles the owned result
    from the solved hourly power and indoor temperature.
    """

    airflow_capabilities: object
    areas: object
    attic: object
    axis: object
    convective_gains: object
    context_shading: object
    overhang_shading: object
    facade_shading: object
    domain: object
    effective_configuration: object
    elements: object
    gain_reduction: object
    ground_multiplier: object
    ground_reduction: object
    grouped: object
    implementation: object
    model: object
    optical_models: object
    physical_hash: object
    radiant_gains: object
    radiation_hourly: object
    reference_area: object
    run_id: object
    self_shadowing: object
    settings: object
    spec: object
    use: object

    def finish(self, power, indoor):
        return finish_domain(
            power, indoor, **{field.name: getattr(self, field.name) for field in fields(self)}
        )
