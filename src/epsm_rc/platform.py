# File: platform.py
# Purpose: Reduce shared Core Buildings to hourly ISO 52016-1 or 5R1C evaluations.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-10-14

# Research attribution: Existing numerical solver credits are retained in iso13790.py.
# Changelog:
#   2026-11-13 - Named option enums with EnergyPlus-matching defaults; ISO 52016-1
#                model; heat recovery only when beneficial.
#   2026-10-19 - Preserve conditioned-basement controls and finite cold-attic buffers.
#   2026-10-14 - Add the Core adapter with explicit reduction and delivery assumptions.
#   2026-10-14 - Use the common solver with sensible recovery applied once.
"""Reduce a Core Building to independent hourly ISO 52016-1 or 5R1C evaluations.

Notes
-----
The reduction prepares each conditioned thermal domain once. Material
inventory remains in Core; only transport/storage equivalents enter this model.
Solar radiation uses actual facade azimuths and Perez irradiance with the supplied
scalar window shading factor. Context buildings use the ISO 13790 hourly
average-horizon approximation, with geometry-only preparation reuse.
Core's physical element boundaries determine exposure. Adiabatic/shared and
internal opaque elements retain their depth-limited thermal storage but contribute
no outdoor transmission, absorbed solar radiation or sky exchange.
Self-shadowing for courtyards, concave footprints or multiple parts requires an
explicit omission policy, reported in diagnostics and calculation identity.
Weather is read explicitly; optional output writes hourly arrays. No catalogue loads occur
on import. Sensible recovery uses the common standalone solver implementation.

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
    result.scalars["space_heating_demand_kwh"]
"""

from __future__ import annotations

import hashlib
import json
import threading
import warnings
from dataclasses import asdict, dataclass, replace
from datetime import timedelta, timezone
from io import StringIO
from pathlib import Path

import numpy as np
import pandas as pd
from pvlib import atmosphere, irradiance, solarposition
from shapely.geometry import Polygon

from epsm_rc._logging import bind_context, context_logger
from epsm_rc._logging import operation as logged_operation

from ._forcing import (
    DomainSelection,
    HourlyInputs,
    PreparedDomain,
    _immutable_columns,
    _immutable_series,
)
from ._identity import implementation_identity
from ._results import DomainReduction, add_delivery
from ._validation import finite, fraction
from .domains import select_domains, simulate_conditioned_domains, simulate_operating_zones
from .iso13790 import Building5R1C, Construction, ConstructionLayer
from .optics import SimpleGlazingOptics
from .options import (
    LEGACY_PROFILES,
    AirflowPolicy,
    ColdAtticPolicy,
    ContextShading,
    ContextSkyDiffuse,
    ControlTemperature,
    FacadeShading,
    GroundPolicy,
    HeatRecovery,
    InteriorSolarDistribution,
    OverhangShading,
    SelfShadowingPolicy,
    SolarTime,
    ThermalModel,
    WindowOptics,
)
from .preparation import PreparationCache
from .radiation import plane_irradiance
from .topology import select_topology

logger = context_logger(__name__)

# Valid selections for each explicit reduction policy field of RCSettings.
# Renamed RCSettings keywords, accepted with a DeprecationWarning.
_RENAMED_FIELDS = {
    "window_optics_method": "window_optics",
    "solar_time_reference": "solar_time",
    "heat_recovery_control": "heat_recovery",
    "iso52016_control_temperature": "control_temperature",
}
PREFLIGHT_HINT = (
    " Run epsm_rc.preflight(building, weather=weather, settings=settings) to list every"
    " unmet requirement at once."
)


@dataclass(frozen=True)
class RCSettings:
    """Inspectable reduction assumptions; these are not catalogue evidence.

    Parameters
    ----------
    effective_mass_depth_m : float
        Positive room-side active construction depth in metres; default 0.1.
    ground_coupling_factor : float
        Conductance multiplier in [0, 1] for the explicitly selected
        ``conductance_multiplier`` ground policy; baseline value 0.5.
    ground_reflectance : float
        Solar ground albedo in [0, 1]; default 0.2.
    airflow_policy : AirflowPolicy or str
        ``reject`` (default) rejects unsupported latent recovery and supply
        temperature limits, including Core's default limits. Select
        ``sensible_only_unlimited_supply`` to explicitly omit these fields.
        Omitted requested values are retained in result diagnostics.
    thermal_model : ThermalModel or str
        ``iso52016_1`` (default): ISO 52016-1 Clause 6.5 with node chains per
        element. ``iso13790_5r1c``: the ISO 13790 5R1C network. Preparation,
        solar, gains, airflow and ground reductions are shared; the 5R1C mass and
        coupling coefficients are inactive under ISO 52016-1. Under ISO 52016-1 a
        conditioned basement and cold attics are zones of one multi-zone network,
        coupled through their separating floor and ceiling node chains.
    control_temperature : ControlTemperature or str
        ``air`` (default), as EnergyPlus ideal loads, or ``operative``, as
        ISO 52016-1 specifies. Used by ISO 52016-1; 5R1C always controls air.
    heat_recovery : HeatRecovery or str
        ``when_beneficial`` (default) recovers sensible heat only when it reduces
        the load: in heating mode with outdoor air colder than the zone, or
        cooling mode with outdoor air warmer. ISO 52016-1 takes the mode within
        the hour, as EnergyPlus ideal loads do (the hour solved with the
        exchanger bypassed); 5R1C takes it from the previous hour's HVAC power
        or air temperature against the setpoints. Other hours
        bypass the exchanger, so summer ventilation cools freely, as EnergyPlus
        ideal loads do. ``always`` recovers in every hour.
    interior_solar_distribution : InteriorSolarDistribution or str
        ISO 52016-1 only; ISO 13790 5R1C has no floor surface and ignores it.
        ``beam_to_floor`` (default) puts the transmitted beam radiation on the
        floor surfaces, as EnergyPlus ``FullExterior`` solar distribution does,
        and spreads the diffuse and inward-absorbed parts by area. It meets the
        40 ASHRAE 140 acceptance criteria of the 26-case suite in
        ``benchmarks/bestest`` and agrees slightly better with EnergyPlus in
        ``benchmarks/iso52016``. ``area_weighted`` (ISO 52016-1
        as written) spreads all window solar gain over the zone's inside
        surfaces in proportion to area, windows included. The convective
        fraction goes to the air in both. A zone without a floor surface keeps
        area weighting.
    internal_surface_area_factor, mass_area_factors : float or tuple
        Ratios to conditioned floor area. Mass-area factors correspond to
        construction capacities below, between and above the two thresholds.
    mass_capacity_thresholds_j_m2_k : tuple
        Ordered construction-capacity thresholds in J/(m² K).
    convective_internal_gains_fraction : float
        Fraction of sensible internal gains delivered to the air node.
    surface_air_coefficient_w_m2_k, mass_surface_coefficient_w_m2_k : float
        Positive node transfer coefficients in W/(m² K).
    air_volumetric_heat_capacity_j_m3_k : float
        Positive air volumetric heat capacity used for airflow conductance.
    outside_wall_resistance_m2_k_w, outside_roof_resistance_m2_k_w : float
        Nonnegative outside film resistances used for opaque solar and sky gains.
    sky_radiation_coefficient_w_m2_k, sky_air_temperature_difference_k : float
        Nonnegative sky exchange coefficient and fixed sky-air difference.
    wall_sky_view_factor, roof_sky_view_factor : float
        Sky view fractions in [0, 1]. These are model assumptions.
    ground_policy : str
        ``reject`` rejects unsupported foundation methods such as Kiva.
        Select ``conductance_multiplier`` or ``prescribed_monthly_temperature``
        to explicitly approximate an unsupported foundation. The opt-in
        ``iso13370_periodic_approximation`` derives slab/heated-basement ground
        conductance and monthly annual-periodic forcing from geometry, material
        resistance and soil properties. Its monthly indoor reference is the
        heating setpoint; it is not a detailed hourly ground solver.
    iso13370_wall_thickness_m : float or None
        Explicit full wall thickness at ground level, in metres, for ISO 13370.
        Required by the ISO policy; footing-block width is not wall thickness.
    iso13370_wall_thickness_source : str or None
        Evidence or explicit assumption for that wall thickness.
    iso13370_ground_solar_absorptance, iso13370_ground_thermal_emittance : float
        Solar absorptance and long-wave emittance of the ground surface around
        the building, in [0, 1]. ISO 13370's external environment is then the
        monthly sol-air temperature of that surface, ``Te + R_se (a GHI - e h_r
        dT_er)`` with ``outside_roof_resistance_m2_k_w``,
        ``sky_radiation_coefficient_w_m2_k`` and
        ``sky_air_temperature_difference_k``, instead of outdoor air. Default
        0.9 and 0.9, the values Core writes for EnergyPlus Kiva. Both 0 give
        outdoor air.
    monthly_ground_temperatures_c : tuple or None
        Twelve finite Celsius boundary values for an explicitly selected
        monthly approximation. A source must also be supplied.
    monthly_ground_temperature_source : str or None
        Source or assumption identifying the supplied monthly boundary.
    self_shadowing_policy : SelfShadowingPolicy or str
        Shading of the envelope by the building's own wings, courtyards and
        parts. ``hourly_sunlit_fraction`` (default) scales each receiver's direct
        radiation by its hourly sunlit share and its sky diffuse radiation by the
        sky view it keeps, from a sampled horizon profile of the building's own
        faces. ``iso13790_hourly_horizon`` treats those faces as ISO 13790 Annex
        G.5.4.2 obstacles (one average angle, direct radiation only).
        ``ignore`` omits self-shading and records the omission; ``reject``
        refuses concave, courtyard and multi-part geometry. Convex single-part
        buildings are unchanged by every choice.
    solar_time : SolarTime or str
        ``midpoint`` (default) samples solar position half an hour into each
        weather interval without changing result labels; ``hour_start`` samples
        it at the start.
    window_optics : WindowOptics or str
        ``angular`` (default) selects the documented specular equivalent-layer
        approximation with beam/diffuse optics and nominal inward absorption;
        ``constant_shgc`` applies the normal-incidence SHGC in every hour.
    context_shading_method : str
        ``iso13790_hourly_horizon`` (default) applies Annex G.5.4.2 equation G.3
        using a representative point and average front-horizon angle per receiver.
        Only direct radiation is reduced. ``reject`` retains an explicit refusal
        of context buildings.
    context_sky_diffuse : str
        ``unobstructed`` (default) keeps equation G.3, where neighbours remove
        direct radiation only. ``isotropic_horizon`` also removes the sky-diffuse
        radiation hidden behind each receiver's average horizon angle, assuming an
        isotropic sky and a uniform horizon: the remaining fraction is
        ``1 - sin(alpha)`` for walls and windows and ``cos(alpha)**2`` for
        horizontal roofs. This extends ISO 13790, which leaves diffuse unchanged.
    overhang_shading_method : str
        ``iso13790_hourly_overhang`` (default) applies Annex G.5.4.3 equations
        G.4 to G.6 to each window pane below a Core overhang: beam radiation is
        reduced from the solar height and the overhang angle, sky-diffuse
        radiation by the overhang angle, and ground-reflected radiation is
        unchanged. ``geometric_profile_angle`` instead shades beam radiation by the
        exact shadow of an infinitely wide overhang, from the profile angle and
        each pane's head gap and height, and keeps the isotropic sky view factor
        of sky-diffuse radiation. In the ASHRAE 140 overhang cases it matches
        EnergyPlus transmitted solar within 1 %, where G.4-G.6 give 8 % less
        (``benchmarks/bestest``). ``reject`` refuses overhangs.
    facade_shading_method : str
        ``sampled_shadow`` (default) shades each window pane on a facade with
        reveals or balconies (slabs and side or front screens, which also
        represent side fins) by the union of that facade's shading polygons,
        overhangs included: beam radiation by the sunlit share of a grid of
        pane points, from every polygon projected along the sun's rays, and
        sky-diffuse radiation by the share of the isotropic sky view the pane
        keeps. Ground-reflected radiation and opaque walls are unchanged. On
        those windows it replaces ``overhang_shading_method``. In the ASHRAE
        140 fin cases (630, 930) it gives annual loads within the example-result
        range (``benchmarks/bestest``). ``reject`` refuses reveals and balconies.
    horizon_azimuth_step_deg : float
        Maximum midpoint-quadrature spacing for the average horizon angle,
        between 1 and 30 degrees; default 10. Numerical choice, not an ISO requirement.

    cold_attic_policy : str
        ``unconditioned_zone`` (default; ISO 52016-1) models each cold attic as
        an unconditioned zone with its own air node, shell node chains, solar
        and the declared outdoor exchange, coupled through the ceiling.
        ``quasi_steady_buffer`` (5R1C) uses the same exchange and physical
        shell/ceiling conductances in steady state, retaining shell solar/sky but
        omitting shell storage. ``reject`` refuses cold attics. Every option
        needs the attic outdoor exchange declared on the Building.
    interzone_floor_surface_resistance_m2_k_w : float
        Positive combined room-side films for the main/basement separating floor,
        in m² K/W; initial assumption 0.27 (0.17 + 0.10).

    Notes
    -----
    Every choice is a string enum in ``epsm_rc.options``; ``list(WindowOptics)``
    shows the options and plain strings are accepted. Defaults are the options
    that agreed best with EnergyPlus (``benchmarks/iso52016``). The keywords
    ``window_optics_method``, ``solar_time_reference``, ``heat_recovery_control``
    and ``iso52016_control_temperature``, ``from_policy`` and the ``policy_version``
    keyword of settings saved by RC 0.11 are deprecated aliases.
    These values describe reduction assumptions rather than material evidence.
    Main and conditioned basement may have distinct resolved controls. Reveals,
    balconies and side fins are shaded with ``facade_shading_method``. With
    ISO 52016-1 an unconditioned basement or detached building part is a
    free-floating zone, and zones with their own use or airflow (``zone_uses``)
    are operating zones of one network. Detailed HVAC remains unsupported.

    Examples
    --------
    >>> from epsm_rc import RCSettings
    >>> RCSettings(effective_mass_depth_m=0.08).effective_mass_depth_m
    0.08
    """

    effective_mass_depth_m: float = 0.1
    ground_coupling_factor: float = 0.5
    ground_reflectance: float = 0.2
    airflow_policy: AirflowPolicy = AirflowPolicy.REJECT
    internal_surface_area_factor: float = 4.5
    convective_internal_gains_fraction: float = 0.5
    mass_capacity_thresholds_j_m2_k: tuple[float, float] = (165_000.0, 260_000.0)
    mass_area_factors: tuple[float, float, float] = (2.5, 3.0, 3.5)
    surface_air_coefficient_w_m2_k: float = 3.45
    mass_surface_coefficient_w_m2_k: float = 9.1
    air_volumetric_heat_capacity_j_m3_k: float = 1200.0
    outside_wall_resistance_m2_k_w: float = 0.04
    outside_roof_resistance_m2_k_w: float = 0.04
    sky_radiation_coefficient_w_m2_k: float = 5.0
    sky_air_temperature_difference_k: float = 11.0
    wall_sky_view_factor: float = 0.5
    roof_sky_view_factor: float = 1.0
    ground_policy: GroundPolicy = GroundPolicy.REJECT
    iso13370_wall_thickness_m: float | None = None
    iso13370_wall_thickness_source: str | None = None
    iso13370_ground_solar_absorptance: float = 0.9
    iso13370_ground_thermal_emittance: float = 0.9
    monthly_ground_temperatures_c: tuple[float, ...] | None = None
    monthly_ground_temperature_source: str | None = None
    self_shadowing_policy: SelfShadowingPolicy = SelfShadowingPolicy.HOURLY_SUNLIT_FRACTION
    solar_time: SolarTime = SolarTime.MIDPOINT
    window_optics: WindowOptics = WindowOptics.ANGULAR
    cold_attic_policy: ColdAtticPolicy = ColdAtticPolicy.UNCONDITIONED_ZONE
    interzone_floor_surface_resistance_m2_k_w: float = 0.27
    context_shading_method: ContextShading = ContextShading.ISO13790_HOURLY_HORIZON
    horizon_azimuth_step_deg: float = 10.0
    context_sky_diffuse: ContextSkyDiffuse = ContextSkyDiffuse.UNOBSTRUCTED
    overhang_shading_method: OverhangShading = OverhangShading.ISO13790_HOURLY_OVERHANG
    facade_shading_method: FacadeShading = FacadeShading.SAMPLED_SHADOW
    thermal_model: ThermalModel = ThermalModel.ISO52016_1
    control_temperature: ControlTemperature = ControlTemperature.AIR
    heat_recovery: HeatRecovery = HeatRecovery.WHEN_BENEFICIAL
    interior_solar_distribution: InteriorSolarDistribution = InteriorSolarDistribution.BEAM_TO_FLOOR

    def __post_init__(self):
        finite("effective_mass_depth_m", self.effective_mass_depth_m, positive=True)
        fraction("ground_coupling_factor", self.ground_coupling_factor)
        fraction("ground_reflectance", self.ground_reflectance)
        for name, kind in (
            ("airflow_policy", AirflowPolicy),
            ("ground_policy", GroundPolicy),
            ("self_shadowing_policy", SelfShadowingPolicy),
            ("cold_attic_policy", ColdAtticPolicy),
            ("context_shading_method", ContextShading),
            ("context_sky_diffuse", ContextSkyDiffuse),
            ("overhang_shading_method", OverhangShading),
            ("facade_shading_method", FacadeShading),
            ("thermal_model", ThermalModel),
            ("control_temperature", ControlTemperature),
            ("heat_recovery", HeatRecovery),
            ("solar_time", SolarTime),
            ("window_optics", WindowOptics),
            ("interior_solar_distribution", InteriorSolarDistribution),
        ):
            object.__setattr__(self, name, kind.parse(getattr(self, name), name))
        positive = (
            "internal_surface_area_factor",
            "surface_air_coefficient_w_m2_k",
            "mass_surface_coefficient_w_m2_k",
            "air_volumetric_heat_capacity_j_m3_k",
        )
        nonnegative = (
            "outside_wall_resistance_m2_k_w",
            "outside_roof_resistance_m2_k_w",
            "sky_radiation_coefficient_w_m2_k",
            "sky_air_temperature_difference_k",
        )
        for name in positive:
            finite(name, getattr(self, name), positive=True)
        for name in nonnegative:
            finite(name, getattr(self, name), nonnegative=True)
        for name in (
            "convective_internal_gains_fraction",
            "wall_sky_view_factor",
            "roof_sky_view_factor",
            "iso13370_ground_solar_absorptance",
            "iso13370_ground_thermal_emittance",
        ):
            fraction(name, getattr(self, name))
        for name, size in (("mass_capacity_thresholds_j_m2_k", 2), ("mass_area_factors", 3)):
            values = tuple(getattr(self, name))
            if len(values) != size:
                raise ValueError(f"{name} requires {size} positive finite values")
            for value in values:
                finite(name, value, positive=True)
            object.__setattr__(self, name, values)
        if self.mass_capacity_thresholds_j_m2_k[0] >= self.mass_capacity_thresholds_j_m2_k[1]:
            raise ValueError("Mass capacity thresholds must be strictly increasing")
        if max(self.mass_area_factors) > self.internal_surface_area_factor:
            raise ValueError("Effective mass area cannot exceed the internal surface area")
        if self.ground_policy == "iso13370_periodic_approximation":
            width = self.iso13370_wall_thickness_m
            if isinstance(width, bool) or width is None or not np.isfinite(width) or width <= 0:
                raise ValueError("ISO 13370 ground policy requires positive wall thickness")
            if not isinstance(self.iso13370_wall_thickness_source, str) or not (
                self.iso13370_wall_thickness_source.strip()
            ):
                raise ValueError(
                    "ISO 13370 wall thickness requires an explicit source or assumption"
                )
        elif self.iso13370_wall_thickness_m is not None or (
            self.iso13370_wall_thickness_source is not None
        ):
            raise ValueError("Select ISO 13370 ground policy for its wall-thickness inputs")
        if self.ground_policy == "prescribed_monthly_temperature":
            values = tuple(self.monthly_ground_temperatures_c or ())
            if len(values) != 12 or any(not np.isfinite(value) for value in values):
                raise ValueError("Monthly ground boundary requires 12 finite temperatures")
            if not isinstance(self.monthly_ground_temperature_source, str) or not (
                self.monthly_ground_temperature_source.strip()
            ):
                raise ValueError(
                    "Monthly ground boundary requires an explicit source or assumption"
                )
            object.__setattr__(self, "monthly_ground_temperatures_c", values)
        elif self.monthly_ground_temperatures_c is not None or (
            self.monthly_ground_temperature_source is not None
        ):
            raise ValueError(
                "Select ground_policy='prescribed_monthly_temperature' for monthly inputs"
            )
        finite(
            "interzone_floor_surface_resistance_m2_k_w",
            self.interzone_floor_surface_resistance_m2_k_w,
            positive=True,
        )
        finite("horizon_azimuth_step_deg", self.horizon_azimuth_step_deg, minimum=1, maximum=30)

    def __repr__(self):
        return (
            f"RCSettings(model={self.thermal_model.value!r}, "
            f"airflow={self.airflow_policy.value!r}, ground={self.ground_policy.value!r}, "
            f"optics={self.window_optics.value!r}, heat_recovery={self.heat_recovery.value!r})"
        )

    __str__ = __repr__

    def summary(self) -> dict:
        """Return detached settings and method assumptions without I/O.

        Examples
        --------
        >>> RCSettings().summary()["coefficients"]["effective_mass_depth_m"]
        0.1
        """
        return self.effective_configuration()

    @classmethod
    def from_policy(cls, name: str, **overrides) -> RCSettings:
        """Deprecated: expand a former named profile into explicit choices.

        ``epsm_rc_5r1c_v1`` is 5R1C with constant SHGC, hour-start solar time and
        recovery in every hour; ``epsm_rc_5r1c_v2`` uses angular optics and
        midpoint solar time. Set the choices directly instead.
        """
        if name not in LEGACY_PROFILES:
            valid = ", ".join(repr(option) for option in LEGACY_PROFILES)
            raise ValueError(f"Unknown policy {name!r}; choose one of {valid}")
        warnings.warn(
            f"RCSettings.from_policy({name!r}) is deprecated; pass thermal_model, "
            "window_optics, solar_time and heat_recovery to RCSettings directly",
            DeprecationWarning,
            stacklevel=2,
        )
        return cls(**{**LEGACY_PROFILES[name], **overrides})

    def effective_configuration(self) -> dict:
        """Return model assumptions, distinct from the supplied physical evidence."""
        if self.thermal_model == ThermalModel.ISO52016_1:
            return self._iso52016_configuration()
        coefficients = asdict(self)
        # ISO 52016-1 only: 5R1C has no floor surface, so it is not part of a 5R1C run.
        coefficients.pop("interior_solar_distribution")
        return {
            "origin": "explicit_reduction_policy",
            "coefficients": coefficients,
            "model_constants": {
                "timestep_hours": 1.0,
                "crank_nicolson_weight": 0.5,
                "load_interpolation_test_power_w_m2": 10.0,
                "load_interpolation_temperature_tolerance_k": 1e-6,
            },
            "methods": {
                "mass_capacity": "room_side_depth_limited_constructions",
                "mass_area": "construction_capacity_thresholds",
                "solar": "perez_with_exact_zero_diffuse_limit",
                "glazing": self.window_optics.value,
                "solar_time": self.solar_time.value,
                "heat_recovery": self.heat_recovery.value,
                "occupant_gains": "all_activity_treated_as_sensible",
                "fan_heat": "omitted",
                "thermal_domain": "one_conditioned_domain",
                "boundaries": "core_physical_element_boundaries",
                "initial_temperature": "first_hour_heating_setpoint",
                "integration": "hourly_crank_nicolson",
                "control": "air_temperature",
                "gain_partition": "area_ratios_with_nonnegative_surface_fraction",
                "load_interpolation": "linear_unlimited_load_interpolation",
                "mass_exterior_coupling": "series_inverse_conductance_with_opaque_fallback",
                "self_shadowing": "geometry_capability_gate_with_explicit_omission",
                "context_shading": self.context_shading_method,
                "context_sky_diffuse": self.context_sky_diffuse,
                "overhang_shading": self.overhang_shading_method,
                "facade_shading": self.facade_shading_method,
            },
        }

    def _iso52016_configuration(self) -> dict:
        """ISO 52016-1 assumptions; 5R1C node coefficients are listed as inactive."""
        from . import iso52016

        coefficients = asdict(self)
        return {
            "origin": "explicit_reduction_policy",
            "coefficients": coefficients,
            "inactive_coefficients": [
                "effective_mass_depth_m",
                "internal_surface_area_factor",
                "mass_capacity_thresholds_j_m2_k",
                "mass_area_factors",
                "surface_air_coefficient_w_m2_k",
                "mass_surface_coefficient_w_m2_k",
                "convective_internal_gains_fraction",
                "outside_wall_resistance_m2_k_w",
                "outside_roof_resistance_m2_k_w",
                "sky_radiation_coefficient_w_m2_k",
            ],
            "model_constants": {
                "timestep_hours": 1.0,
                "table25_h_ci_w_m2_k": dict(iso52016.H_CI),
                "table25_h_ri_w_m2_k": iso52016.H_RI,
                "table25_h_ce_w_m2_k": iso52016.H_CE,
                "table25_h_re_w_m2_k": iso52016.H_RE,
                "internal_gain_convective_fraction": iso52016.F_INT_C,
                "window_solar_convective_fraction": iso52016.F_SOL_C,
                "hvac_convective_fraction": iso52016.F_HC_C,
                "internal_capacity_j_m2_k": iso52016.INTERNAL_CAPACITY_J_M2_K,
                "warmup_passes": 1,
            },
            "methods": {
                "thermal_model": self.thermal_model.value,
                "element_nodes": "five_node_opaque_two_node_window",
                "mass_distribution": "clause_6_5_7_2_class_from_layer_sequence",
                "solar": "perez_with_exact_zero_diffuse_limit",
                "glazing": self.window_optics.value,
                "solar_time": self.solar_time.value,
                "heat_recovery": self.heat_recovery.value,
                "opaque_solar": "absorbed_at_exterior_node",
                "sky_radiation": "per_element_exterior_node",
                "internal_radiation": "area_weighted_mean_radiant_temperature",
                "occupant_gains": "all_activity_treated_as_sensible",
                "fan_heat": "omitted",
                # Each run replaces this with its zones, e.g. main+basement+1_attic.
                "thermal_domain": "iso52016_1_zones:main",
                "boundaries": "core_physical_element_boundaries",
                "internal_elements": "midplane_split_adiabatic",
                "initial_temperature": "one_year_warmup_from_first_hour_heating_setpoint",
                "integration": "hourly_backward_euler",
                "control": self.control_temperature.value,
                "load_interpolation": "exact_linear_response",
                "self_shadowing": "geometry_capability_gate_with_explicit_omission",
                "context_shading": self.context_shading_method,
                "context_sky_diffuse": self.context_sky_diffuse,
                "overhang_shading": self.overhang_shading_method,
                "facade_shading": self.facade_shading_method,
                "interior_solar_distribution": self.interior_solar_distribution.value,
            },
        }


_dataclass_init = RCSettings.__init__


def _init_with_renamed_keywords(self, *args, **kwargs):
    profile = {}
    if "policy_version" in kwargs:
        # Settings saved by RC 0.11 and earlier carry the profile name; expand it
        # so a stored v1/v2 dictionary keeps its 5R1C physics instead of failing
        # or silently adopting the newer defaults.
        name = kwargs.pop("policy_version")
        if name not in LEGACY_PROFILES:
            valid = ", ".join(repr(option) for option in LEGACY_PROFILES)
            raise ValueError(f"Unknown policy_version {name!r}; choose one of {valid}")
        warnings.warn(
            f"RCSettings(policy_version={name!r}) is deprecated; pass thermal_model, "
            "window_optics, solar_time and heat_recovery directly",
            DeprecationWarning,
            stacklevel=2,
        )
        profile = LEGACY_PROFILES[name]
    for old, new in _RENAMED_FIELDS.items():
        if old in kwargs:
            if new in kwargs:
                raise TypeError(f"Pass {new!r} or the deprecated {old!r}, not both")
            warnings.warn(
                f"RCSettings({old}=...) is deprecated; use {new}=...",
                DeprecationWarning,
                stacklevel=2,
            )
            value = kwargs.pop(old)
            if value is not None:
                kwargs[new] = value
    _dataclass_init(self, *args, **{**profile, **kwargs})


_init_with_renamed_keywords.__doc__ = _dataclass_init.__doc__
_init_with_renamed_keywords.__signature__ = __import__("inspect").signature(_dataclass_init)
RCSettings.__init__ = _init_with_renamed_keywords


def _airflow_capabilities(airflow, settings: RCSettings) -> dict:
    """Reject unsupported requests or record the caller-selected omission."""
    omitted = {
        "maximum_heating_supply_temperature_c": airflow.maximum_heating_supply_temperature_c,
        "minimum_cooling_supply_temperature_c": airflow.minimum_cooling_supply_temperature_c,
    }
    if airflow.latent_recovery_effectiveness:
        omitted["latent_recovery_effectiveness"] = airflow.latent_recovery_effectiveness
    if settings.airflow_policy == "reject":
        raise ValueError(
            f"epsm_rc does not support airflow fields: {', '.join(omitted)}. "
            "To acknowledge their omission, set airflow_policy='sensible_only_unlimited_supply', "
            "for example RCSettings(airflow_policy='sensible_only_unlimited_supply'). When simulating through the "
            "epsm platform, pass these RC settings explicitly." + PREFLIGHT_HINT
        )
    return {"effective_model": settings.airflow_policy, "omitted_inputs": omitted}


def _gain_inputs(use, reference_area, year, settings):
    """Resolve supplied heat channels or the explicitly selected legacy RC policy."""

    def annual(schedule):
        return np.asarray(schedule.hourly(year), dtype=float)

    partitions = use.gain_partitions
    if partitions is not None and partitions.policy == "explicit":
        from epsm_core.gains import resolve_internal_gains

        channels = resolve_internal_gains(use, reference_area_m2=reference_area, calendar_year=year)
        if any(channels.unresolved_people_w):
            raise ValueError(
                "epsm_rc requires an explicit people sensible heat fraction for active people gains"
            )
        if any(channels.return_air_w):
            raise ValueError("epsm_rc does not support active lighting return-air heat")
        convective = np.asarray(channels.convective_w)
        radiant = np.asarray(channels.radiant_w)
        report = {
            "policy": "shared_explicit",
            "aggregate_split_applied": False,
            "supplied_partitions": partitions.model_dump(mode="json"),
            "visible_lighting_treatment": "radiant_heat_deposited_on_room_surfaces",
            "latent_treatment": "excluded_from_sensible_thermal_network",
            "channel_energy_kwh": {
                name: sum(getattr(channels, name)) / 1000
                for name in ("convective_w", "radiant_w", "latent_w", "lost_w", "return_air_w")
            },
        }
        return convective + radiant, convective, radiant, report

    activity = (
        annual(use.occupant_activity_schedule)
        if use.occupant_activity_schedule
        else use.occupant_activity_w
    )
    heat = (
        annual(use.equipment_heat_fraction_schedule)
        if use.equipment_heat_fraction_schedule
        else use.equipment_heat_fraction
    )
    gains = reference_area * (
        use.occupant_density_per_m2 * activity * annual(use.occupancy_fraction)
        + use.equipment_gain_w_m2 * heat * annual(use.equipment_fraction)
        + use.lighting_gain_w_m2 * annual(use.lighting_fraction)
    )
    convective = gains * settings.convective_internal_gains_fraction
    return (
        gains,
        convective,
        gains - convective,
        {
            "policy": "legacy_sensible_from_explicit_rc_policy",
            "aggregate_split_applied": True,
            "core_policy": partitions.policy if partitions is not None else "legacy_default",
            "occupant_treatment": "all_activity_treated_as_sensible",
        },
    )


def _ground_reduction(
    envelope,
    settings: RCSettings,
    *,
    building=None,
    spec=None,
    resolved=None,
    domain=None,
    outdoor_temperatures=None,
    time_axis=None,
    ground_irradiance=None,
) -> tuple[tuple | None, float, dict]:
    """Preserve prescribed monthly boundaries or require an explicit approximation."""
    requested = envelope.foundation.model_dump(mode="json")
    boundary = envelope.ground_temperature
    report = {"requested_foundation": requested, "requested_policy": settings.ground_policy}
    if boundary is not None:
        if settings.monthly_ground_temperatures_c is not None:
            raise ValueError("Two monthly ground boundaries supplied; select one source explicitly")
        months = tuple(boundary.monthly_temperatures_c)
        source = boundary.source
    elif settings.ground_policy == "prescribed_monthly_temperature":
        months = settings.monthly_ground_temperatures_c
        source = settings.monthly_ground_temperature_source
    elif settings.ground_policy == "conductance_multiplier":
        report.update(
            effective_method="conductance_multiplier",
            effective_multiplier=settings.ground_coupling_factor,
            monthly_temperatures_c=None,
            boundary_source="caller-selected conductance multiplier approximation",
        )
        return None, settings.ground_coupling_factor, report
    elif settings.ground_policy == "iso13370_periodic_approximation":
        return _iso13370_reduction(
            report,
            building=building,
            spec=spec,
            resolved=resolved,
            settings=settings,
            domain=domain,
            outdoor_temperatures=outdoor_temperatures,
            time_axis=time_axis,
            ground_irradiance=ground_irradiance,
        )
    else:
        raise ValueError(
            f"epsm_rc does not implement {requested['method']} foundations. Select an explicit "
            "ground_policy='conductance_multiplier', 'prescribed_monthly_temperature' or "
            "'iso13370_periodic_approximation' "
            "in RCSettings to acknowledge the approximation." + PREFLIGHT_HINT
        )
    report.update(
        effective_method="prescribed_monthly_temperature",
        effective_multiplier=1.0,
        monthly_temperatures_c=months,
        boundary_source=source,
    )
    return months, 1.0, report


def _iso13370_reduction(
    report,
    *,
    building,
    spec,
    resolved,
    settings,
    domain,
    outdoor_temperatures,
    time_axis,
    ground_irradiance=None,
):
    """Map an explicit physical foundation to monthly equivalent ground forcing.

    The ISO coefficient refers to the internal/external environments, not a
    measured outside-slab soil temperature. Never apply it to a separately
    prescribed soil boundary. Existing prescribed boundaries take precedence in
    ``_ground_reduction`` and retain their original raw assembly conductance.
    """
    from .ground import external_phase_lag_months, monthly_ground_temperatures
    from .ground_inputs import resolve_ground_inputs

    if building is None or spec is None or resolved is None:
        raise ValueError("ISO 13370 requires resolved physical foundation inputs")
    inputs = resolve_ground_inputs(building, spec, resolved, settings, domain=domain)
    report.update(
        effective_method="iso13370_periodic_approximation",
        effective_multiplier=1.0,
        boundary_source="ISO 13370 equivalent environment; not prescribed outside-slab soil",
        monthly_temperatures_c=None,
        junction_psi_w_mk=0.0,
        thermal_bridge_method="Core equivalent material resistance before ground calculation",
        forcing_limitations=[
            "Monthly annual-periodic approximation; not a detailed hourly soil solver",
            "External periodic term lagged by the ISO 13370 slab phase difference; internal phase offset omitted",
            "Monthly indoor reference is the supplied heating-setpoint average",
            "Within-month indoor changes and free-floating temperatures retain 5R1C coupling",
            "Slab-edge loss joins the ISO 13370 terms and the same monthly ground environment",
        ],
    )
    if inputs is None:
        report.update(ground_contact=False, steady_conductance_w_k=0.0)
        return None, 1.0, report
    coefficients = inputs.coefficients()
    edge_w_k, edge_report = inputs.slab_edge()
    # The slab edge is a ground junction (ISO 13370 psi_g): it joins the steady
    # and periodic terms, so its loss lags outdoor air with the floor's.
    forcing_coefficients = (
        replace(
            coefficients,
            steady_conductance_w_k=coefficients.steady_conductance_w_k + edge_w_k,
            periodic_internal_w_k=coefficients.periodic_internal_w_k + edge_w_k,
            periodic_external_w_k=coefficients.periodic_external_w_k + edge_w_k,
        )
        if edge_w_k
        else coefficients
    )
    report.update(
        slab_edge=edge_report,
        slab_edge_conductance_w_k=edge_w_k,
        ground_contact=True,
        physical_inputs=inputs.report,
        coefficients=asdict(coefficients),
        steady_conductance_w_k=coefficients.steady_conductance_w_k,
    )
    # Preflight validates geometry/materials without parsing weather or starting
    # a thermal model. Execution supplies the already-captured annual buffers.
    if outdoor_temperatures is None and time_axis is None:
        return None, 1.0, report
    if outdoor_temperatures is None or time_axis is None:
        raise ValueError("ISO 13370 forcing needs both weather and its calendar")
    temperatures = np.asarray(outdoor_temperatures, dtype=float)
    months = pd.DatetimeIndex(time_axis).month.to_numpy()
    if temperatures.shape != months.shape or not np.isfinite(temperatures).all():
        raise ValueError("ISO 13370 weather must be finite and match the annual calendar")
    use = domain.use if domain is not None else spec.use
    indoor = np.asarray(use.heating_setpoint.hourly(spec.climate.calendar_year), dtype=float)
    if indoor.shape != months.shape or not np.isfinite(indoor).all():
        raise ValueError("ISO 13370 indoor reference must match the annual calendar")
    weights = [int(np.count_nonzero(months == m)) for m in range(1, 13)]
    if not all(weights):
        raise ValueError("ISO 13370 forcing needs all twelve calendar months")
    outdoor_monthly = tuple(float(temperatures[months == m].mean()) for m in range(1, 13))
    indoor_monthly = tuple(float(indoor[months == m].mean()) for m in range(1, 13))
    surface_monthly = outdoor_monthly
    absorptance = settings.iso13370_ground_solar_absorptance
    emittance = settings.iso13370_ground_thermal_emittance
    if ground_irradiance is not None and (absorptance or emittance):
        # The soil around the building is warmed by sun on the ground surface and
        # cooled by long-wave loss to the sky, as Kiva's ground surface is. Its
        # monthly sol-air temperature is ISO 13370's external environment.
        ghi = np.asarray(ground_irradiance, dtype=float)
        if ghi.shape != months.shape or not np.isfinite(ghi).all():
            raise ValueError("ISO 13370 ground irradiance must match the annual calendar")
        sky = (
            emittance
            * settings.sky_radiation_coefficient_w_m2_k
            * settings.sky_air_temperature_difference_k
        )
        surface_monthly = tuple(
            t
            + settings.outside_roof_resistance_m2_k_w
            * (absorptance * float(ghi[months == m].mean()) - sky)
            for t, m in zip(outdoor_monthly, range(1, 13))
        )
        report.update(
            ground_surface_basis="sol_air",
            ground_surface_solar_absorptance=absorptance,
            ground_surface_thermal_emittance=emittance,
            monthly_ground_surface_c=surface_monthly,
        )
    else:
        report["ground_surface_basis"] = "outdoor_air"
    reference = getattr(domain, "monthly_reference_c", None)
    if reference is None and getattr(domain, "conditioned", True) is False:
        # A detached unconditioned part follows outdoor air on a monthly average.
        indoor_monthly = outdoor_monthly
        report["monthly_indoor_reference_basis"] = "outdoor_air_for_unconditioned_part"
    if reference is not None:
        # An unconditioned zone has no setpoint: its own monthly temperature,
        # from its heat balance against the heated space above, is the reference.
        indoor_monthly = reference(
            coefficients, outdoor_monthly, indoor_monthly, weights, months, surface_monthly
        )
        report["monthly_indoor_reference_basis"] = "unheated_basement_heat_balance"
    # Basements keep the unlagged forcing; the ISO slab phase applies to slabs.
    lag = 0.0 if coefficients.basement_depth_m else external_phase_lag_months(coefficients)
    ground = tuple(
        monthly_ground_temperatures(
            forcing_coefficients,
            surface_monthly,
            indoor_monthly,
            month_weights=weights,
            external_lag_months=lag,
        )
    )
    report.update(
        external_lag_months=lag,
        monthly_temperatures_c=ground,
        monthly_outdoor_reference_c=outdoor_monthly,
        monthly_indoor_reference_c=indoor_monthly,
        month_weights_hours=weights,
    )
    return ground, 1.0, report


SELF_SHADING_METHODS = (
    SelfShadowingPolicy.HOURLY_SUNLIT_FRACTION,
    SelfShadowingPolicy.ISO13790_HOURLY_HORIZON,
)


def _self_shadowing_capabilities(geometry, settings: RCSettings) -> dict:
    """Gate geometry that can occlude its own facades before irradiance calculation."""
    affected = []
    if len(geometry.parts) > 1:
        affected.append("multiple building parts")
    for part in geometry.parts:
        if part.footprint.holes:
            affected.append(f"courtyard in part {part.identifier}")
        exterior = Polygon(part.footprint.exterior)
        if not exterior.equals(exterior.convex_hull):
            affected.append(f"concave footprint in part {part.identifier}")
    if affected and settings.self_shadowing_policy == "reject":
        raise ValueError(
            f"epsm_rc does not model self-shadowing for {', '.join(affected)}. "
            "Select self_shadowing_policy='ignore' in RCSettings to acknowledge its omission."
            + PREFLIGHT_HINT
        )
    calculated = settings.self_shadowing_policy in SELF_SHADING_METHODS
    return {
        "policy": settings.self_shadowing_policy,
        "omitted": bool(affected) and not calculated,
        "affected_geometry": affected,
        "geometry_occlusion_applied": bool(affected) and calculated,
    }


def _implementation_identity() -> dict:
    """Return detached calculation identity captured lazily once per process."""
    return implementation_identity()


WEATHER_NAMESPACES = frozenset(
    {"weather_calendar", "weather_data", "solar_geometry", "plane_irradiance"}
)
"""Preparation that depends only on the weather file, calendar, location and settings."""

_DEFAULT_WEATHER_CACHE = PreparationCache(max_entries=64)
_DEFAULT_WEATHER_LOCK = threading.Lock()


def clear_default_weather_cache() -> None:
    """Drop the weather preparation that runs without a ``PreparationCache`` share."""
    with _DEFAULT_WEATHER_LOCK:
        _DEFAULT_WEATHER_CACHE.clear()


@dataclass
class _BuildingPreparation:
    """Owned inputs shared by all domains of one captured building."""

    building: object
    spec: object
    resolved: object
    weather: object
    settings: RCSettings
    cache: PreparationCache | None
    implementation: dict
    physical_hash: str
    values: dict
    axis: np.ndarray | None = None
    data: dict | None = None

    def prepared(self, namespace, inputs, compute, *, readonly=False):
        key = (namespace, json.dumps(inputs, sort_keys=True, allow_nan=False), readonly)
        if key not in self.values:
            if self.cache is None and namespace in WEATHER_NAMESPACES:
                # Without a caller cache, share weather-only preparation across runs in
                # this process. Keys hold the weather checksum, calendar, climate,
                # settings and implementation, and values are read-only, so a run
                # never sees another file's or setting's preparation.
                with _DEFAULT_WEATHER_LOCK:
                    value = _DEFAULT_WEATHER_CACHE._get_or_compute_readonly(
                        namespace, inputs, compute
                    )
            elif self.cache is None:
                value = compute()
            elif readonly:
                value = self.cache._get_or_compute_readonly(namespace, inputs, compute)
            else:
                value = self.cache.get_or_compute(namespace, inputs, compute)
            self.values[key] = value
        return self.values[key]


def _unconditioned_basement(geometry):
    """Whether the geometry has a basement outside the conditioned volume."""
    return bool(
        geometry is not None and geometry.basement_depth_m and not geometry.basement_conditioned
    )


FACADE_SHADING_RESTRICTION = "epsm_rc does not model explicit facade shading geometry"
UNCONDITIONED_BASEMENT_RESTRICTION = "epsm_rc cannot aggregate an unconditioned basement"
UNCONDITIONED_PART_RESTRICTION = "epsm_rc requires conditioned above-grade parts"
MEASURED_WINDOW_RESTRICTION = "epsm_rc does not read measured windows yet"
CONDITIONED_ATTIC_RESTRICTION = "epsm_rc does not model conditioned attics yet"
CONTEXT_SHADING_RESTRICTION = "epsm_rc does not model explicit context shading"


def _has_facade_details(facade):
    """Whether the facade carries reveals or balconies."""
    if facade is None:
        return False
    return bool(
        facade.balconies or facade.reveal_depth_m or any(o.reveal_depth_m for o in facade.overrides)
    )


def _rc_models_facade_shading(facade, settings):
    """Whether RC models every shading detail of a facade that has any."""
    details, overhangs = _has_facade_details(facade), _has_overhang(facade)
    if not (details or overhangs):
        return False
    if details and settings.facade_shading_method == FacadeShading.REJECT:
        return False
    return not overhangs or settings.overhang_shading_method != OverhangShading.REJECT


def _rc_owned_restrictions(building, settings):
    """Core readiness messages for capabilities RC itself now implements."""
    owned = set()
    if building.context.buildings:
        owned.add(CONTEXT_SHADING_RESTRICTION)
    if settings is not None and _rc_models_facade_shading(building.facade, settings):
        owned.add(FACADE_SHADING_RESTRICTION)
    if (
        settings is not None
        and settings.thermal_model == ThermalModel.ISO52016_1
        and _unconditioned_basement(building.geometry)
    ):
        # ISO 52016-1 keeps the basement as a free-floating zone of the network.
        owned.add(UNCONDITIONED_BASEMENT_RESTRICTION)
    if (
        settings is not None
        and settings.thermal_model == ThermalModel.ISO52016_1
        and building.geometry is not None
        and any(not part.conditioned for part in building.geometry.parts)
    ):
        owned.add(UNCONDITIONED_PART_RESTRICTION)
    if building.facade is not None and building.facade.measured_windows:
        # Core's element inventory and resolved openings already carry measured windows.
        owned.add(MEASURED_WINDOW_RESTRICTION)
    if building.geometry is not None and any(
        building.geometry.roof_for(part).topology == "conditioned_attic"
        for part in building.geometry.parts
    ):
        # The attic room is conditioned space under the roof shell Core resolves.
        owned.add(CONDITIONED_ATTIC_RESTRICTION)
    return owned


def _rc_readiness_engine(building, weather, settings=None):
    """Hand Core only the readiness restrictions RC does not implement itself.

    Core reports a blanket restriction for context buildings (older releases),
    facade shading geometry and unconditioned basements because RC did not
    model them. RC now owns context shading and, unless ``overhang_shading_method`` or
    ``facade_shading_method`` rejects them, overhangs, reveals and balconies; with
    ISO 52016-1 it also owns unconditioned basements and building parts. Remove only those exact
    restrictions, require all remaining missing/unsupported checks, then use
    Core's generic physical resolution. Otherwise keep Core's RC route.
    """
    owned = _rc_owned_restrictions(building, settings)
    if owned:
        report = building.readiness(engine="epsm_rc", weather=weather)
        if owned & set(report.unsupported):
            replace(
                report,
                unsupported=tuple(issue for issue in report.unsupported if issue not in owned),
            ).require()
            return None
    return "epsm_rc"


def _settings(settings):
    if settings is None:
        raise ValueError("epsm_rc requires explicit settings or a named reduction policy")
    settings = RCSettings(**settings) if isinstance(settings, dict) else settings
    if not isinstance(settings, RCSettings):
        raise TypeError("settings must be RCSettings or an explicit settings dictionary")
    return settings


def _authoring_checks(building, settings):
    """Keep settings-dependent authoring gates shared by inspection and execution."""
    if building.context.buildings and settings.context_shading_method == "reject":
        yield "rc_context", "settings.context_shading_method", lambda: _reject_context()
    if settings.overhang_shading_method == OverhangShading.REJECT and _has_overhang(
        building.facade
    ):
        # Core 0.10.1+ no longer reports overhangs as unsupported for RC, so the
        # explicit refusal must come from RC itself.
        yield "rc_overhang", "settings.overhang_shading_method", lambda: _reject_overhang()
    if settings.facade_shading_method == FacadeShading.REJECT and _has_facade_details(
        building.facade
    ):
        yield "rc_facade_shading", "settings.facade_shading_method", lambda: _reject_details()
    if building.hvac is not None:
        yield (
            "rc_airflow",
            "settings.airflow_policy",
            lambda: _airflow_capabilities(building.hvac.airflow, settings),
        )
    if building.geometry is not None:
        yield (
            "rc_self_shadowing",
            "settings.self_shadowing_policy",
            lambda: _self_shadowing_capabilities(building.geometry, settings),
        )


def _has_overhang(facade):
    """Whether the facade or any override carries an overhang with depth."""
    if facade is None:
        return False
    return bool(facade.overhang.depth_m) or any(
        o.overhang is not None and o.overhang.depth_m for o in facade.overrides
    )


def _reject_overhang():
    raise ValueError(
        f"{FACADE_SHADING_RESTRICTION}: overhang_shading_method='reject' refuses overhangs; "
        "select 'iso13790_hourly_overhang' to model them"
    )


def _reject_details():
    raise ValueError(
        f"{FACADE_SHADING_RESTRICTION}: facade_shading_method='reject' refuses reveals and "
        "balconies; select 'sampled_shadow' to model them"
    )


def _reject_context():
    raise ValueError("Context buildings require context_shading_method='iso13790_hourly_horizon'")


def preflight(building, *, weather=None, settings=None):
    """Inspect physical inputs and explicit RC policies without running a solver.

    Parameters
    ----------
    building : epsm_core.Building
        Authoring inputs to inspect; they are not changed.
    weather : epsm_core.Weather or path-like, optional
        Explicit annual EPW. A path is inspected; a Weather object's file
        checksum/calendar is verified. Missing weather remains a diagnostic.
    settings : RCSettings or dict, optional
        Explicit versioned reduction policies. Missing/invalid choices produce
        diagnostics instead of silently choosing approximations.

    Returns
    -------
    dict
        ``ready``, ``engine``, structured ``diagnostics`` (code, field, message,
        severity), and effective ``settings``. A ready report means these
        input/capability checks passed; it does not assert scientific accuracy
        or successful engine output. No thermal model or solver is initialized.

    Examples
    --------
    >>> from epsm_core import Building
    >>> from epsm_rc import preflight
    >>> preflight(Building())["ready"]
    False
    """
    from epsm_core import Building, Weather
    from epsm_core.resolved import resolve_snapshot_inputs

    diagnostics = []

    def issue(code, field, message):
        diagnostics.append(dict(code=code, field=field, message=str(message), severity="error"))

    def check(code, field, operation):
        try:
            return operation()
        except (ValueError, TypeError, OSError) as error:
            issue(code, field, error)
            return None

    if not isinstance(building, Building):
        issue("invalid_input", "building", "building must be an epsm_core.Building")
        return dict(ready=False, engine="epsm_rc", diagnostics=diagnostics, settings=None)
    settings = check("rc_settings", "settings", lambda: _settings(settings))
    report = building.readiness(engine="epsm_rc", weather=weather)
    for field in report.missing:
        issue("missing_input", field, f"Required input is missing: {field}")
    owned = _rc_owned_restrictions(building, settings)
    for message in report.unsupported:
        # RC owns context and overhang shading while Core still reports them.
        if message in owned:
            continue
        issue("unsupported_input", "building", message)
    if weather is None:
        issue("missing_input", "weather", "Explicit annual weather is required")
    elif not isinstance(weather, Weather):
        weather = check("weather", "weather", lambda: Weather.from_epw(weather))
    if weather is not None:
        check("weather", "weather", weather.validate)
    if settings is not None:
        for code, field, operation in _authoring_checks(building, settings):
            check(code, field, operation)
    physical_issues = any(
        row["code"] in {"missing_input", "unsupported_input", "weather"} for row in diagnostics
    )
    if settings is not None and not physical_issues:
        inputs = check(
            "physical_inputs",
            "building",
            lambda: resolve_snapshot_inputs(
                building.snapshot(),
                weather,
                engine=_rc_readiness_engine(building, weather, settings),
            ),
        )
        if inputs is not None:
            spec = inputs.spec
            topology = check(
                "rc_topology",
                "zone_uses",
                lambda: select_topology(inputs.building, spec, inputs.resolved, settings),
            )
            if not _unconditioned_basement(spec.geometry):
                # An unconditioned basement owns all ground contact; rc_basement checks it.
                check(
                    "rc_ground",
                    "settings.ground_policy",
                    lambda: _ground_reduction(
                        spec.envelope,
                        settings,
                        building=inputs.building,
                        spec=spec,
                        resolved=inputs.resolved,
                    ),
                )
            check(
                "rc_gains",
                "operation",
                lambda: _gain_inputs(
                    spec.use,
                    spec.load_reference_area_m2 or spec.geometry.conditioned_floor_area_m2,
                    spec.climate.calendar_year,
                    settings,
                ),
            )
            from .attic import reduce_attics

            check(
                "rc_attic",
                "settings.cold_attic_policy",
                lambda: reduce_attics(
                    inputs.building, spec, weather, settings, resolved=inputs.resolved
                ),
            )
            from .basement import reduce_basements

            check(
                "rc_basement",
                "settings.thermal_model",
                lambda: reduce_basements(
                    inputs.building, spec, settings, inputs.resolved, _ground_reduction
                ),
            )
            if spec.geometry.basement_conditioned and topology is None:
                check(
                    "rc_domains",
                    "zone_uses",
                    lambda: select_domains(inputs.building, inputs.resolved, settings),
                )
    return dict(
        ready=not diagnostics,
        engine="epsm_rc",
        diagnostics=diagnostics,
        settings=settings.effective_configuration() if settings is not None else None,
    )


def _prepare_building(building, weather, settings, preparation_cache):
    """Capture and check a building once, with fresh state reserved for each domain."""
    from epsm_core import Building, Weather
    from epsm_core.resolved import resolve_snapshot_inputs
    from epsm_core.weather import hourly_axis, validate_epw_calendar

    settings = _settings(settings)
    if preparation_cache is not None and not isinstance(preparation_cache, PreparationCache):
        raise TypeError("preparation_cache must be a PreparationCache")
    if not isinstance(building, Building):
        raise TypeError("building must be an epsm_core.Building")
    for _, _, operation in _authoring_checks(building, settings):
        operation()
    snapshot = building.snapshot()
    inputs = resolve_snapshot_inputs(
        snapshot,
        weather,
        engine=_rc_readiness_engine(building, weather, settings),
        geometry_cache=preparation_cache.geometry_cache if preparation_cache is not None else None,
    )
    weather = weather if isinstance(weather, Weather) else Weather(inputs.spec.climate)
    # Bind calendar validation and parsed arrays to precisely these captured bytes.
    # A later edit cannot alter the inputs used by this run.
    raw_weather = weather.path.read_bytes()
    if hashlib.sha256(raw_weather).hexdigest() != weather.sha256:
        raise ValueError("EPW contents changed after Weather was created")
    weather_text = raw_weather.decode("utf-8-sig")
    preparation = _BuildingPreparation(
        inputs.building,
        inputs.spec,
        inputs.resolved,
        weather,
        settings,
        preparation_cache,
        _implementation_identity(),
        inputs.resolved.source_spec_hash,
        {},
    )
    key = {"weather_sha256": weather.sha256, "year": weather.calendar_year}
    preparation.prepared(
        "weather_calendar",
        key,
        lambda: validate_epw_calendar(StringIO(weather_text), weather.calendar_year),
    )

    def weather_arrays():
        from .weather import read_captured_epw

        columns = {
            "temp_air": "dry_bulb",
            "wind_speed": "wind_speed",
            "dni": "dni",
            "ghi": "ghi",
            "dhi": "dhi",
        }
        frame = read_captured_epw(weather, require=tuple(columns.values()))
        data = {name: frame[column].to_numpy(dtype=float) for name, column in columns.items()}
        for name, values in data.items():
            if not np.isfinite(values).all():
                raise ValueError(f"EPW {name} must be finite")
            if name in {"dni", "ghi", "dhi"} and ((values < 0) | (values >= 9999)).any():
                raise ValueError(f"EPW {name} must be complete and nonnegative")
        return data

    preparation.data = preparation.prepared("weather_data", key, weather_arrays, readonly=True)
    preparation.axis = hourly_axis(weather.calendar_year)
    logger.debug(
        "Prepared one captured building",
        extra={
            "epsm_details": {
                "domains": 2 if inputs.spec.geometry.basement_conditioned else 1,
                "hours": len(preparation.axis),
                "physical_inputs_sha256": preparation.physical_hash,
            }
        },
    )
    return preparation


def _context_horizons(preparation, elements, attic, facades):
    """Prepare cached ISO 13790 G.5.4.2 horizon angles and their report."""
    spec, settings, prepared = preparation.spec, preparation.settings, preparation.prepared
    horizons, context_shading = (
        {},
        {
            "method": settings.context_shading_method,
            "applied": bool(spec.context.buildings),
            "standard": "ISO 13790:2008 11.4.4 and Annex G.5.4.2, equation G.3",
            "obstacle_count": len(spec.context.buildings),
            "horizon_azimuth_step_deg": settings.horizon_azimuth_step_deg,
            "receiving_point": "area_weighted_resolved_face_or_pane_centroid_per_physical_element",
            "horizon_average": "uniform_azimuth_midpoints_over_facade_front_half_plane",
            "horizontal_surface_extension": "full_360_degree_average_horizon",
            "inclined_surface_extension": "front_azimuth_half_plane_average_horizon",
            "diffuse_and_ground_reflection": (
                "unchanged_ISO_horizon_approximation"
                if settings.context_sky_diffuse == ContextSkyDiffuse.UNOBSTRUCTED
                else "sky_diffuse_isotropic_behind_average_horizon_ground_unchanged"
            ),
            "sky_diffuse": settings.context_sky_diffuse,
            "self_shadowing_included": False,
            "horizon_angles_deg": {},
        },
    )
    if spec.context.buildings:
        from .shading import context_edges, prepare_horizons, receiver_points

        orientations = {}
        for element in elements:
            role = element.role.value
            if element.identifier in attic.shell_element_ids or element.boundary != "Outdoors":
                continue
            if role in {"ROOF", "TOP_FLOOR"}:
                # Anchor full-horizon quadrature to the scene so rotating the
                # entire scene does not change its numerical sampling error.
                orientations[element.identifier] = (0, spec.geometry.orientation_deg)
            elif role == "WINDOW" or role.startswith("EXT_WALL"):
                orientations[element.identifier] = (90, facades[element.facade_id].azimuth_deg)
        receivers = receiver_points(preparation.resolved, orientations, attic.shell_terms)
        horizon_key = {
            "receivers": receivers,
            "context": spec.context.model_dump(mode="json", exclude={"generation"}),
            "origin_m": list(preparation.resolved.geometry["origin_m"]),
            "orientation_deg": spec.geometry.orientation_deg,
            "step_deg": settings.horizon_azimuth_step_deg,
            "method": settings.context_shading_method,
            "implementation": preparation.implementation,
        }
        horizons = prepared(
            "context_horizon",
            horizon_key,
            lambda: prepare_horizons(
                receivers,
                context_edges(
                    spec.context,
                    preparation.resolved.geometry["origin_m"],
                    spec.geometry.orientation_deg,
                ),
                settings.horizon_azimuth_step_deg,
            ),
        )
        context_shading["horizon_angles_deg"] = dict(horizons)
    return horizons, context_shading


def _self_shading_receivers(preparation, elements, attic, facades):
    """Cached own-geometry shading data per receiver, empty when nothing can shade."""
    spec, settings = preparation.spec, preparation.settings
    if settings.self_shadowing_policy not in SELF_SHADING_METHODS:
        return {}
    if not _self_shadowing_capabilities(spec.geometry, settings)["affected_geometry"]:
        return {}
    from .self_shading import prepare_receivers

    orientations = {}
    for element in elements:
        role = element.role.value
        if element.identifier in attic.shell_element_ids or element.boundary != "Outdoors":
            continue
        if role in {"ROOF", "TOP_FLOOR"}:
            orientations[element.identifier] = (0, spec.geometry.orientation_deg)
        elif role == "WINDOW" or role.startswith("EXT_WALL"):
            orientations[element.identifier] = (90, facades[element.facade_id].azimuth_deg)
    key = {
        "geometry": spec.geometry.model_dump(mode="json"),
        "facade": spec.facade.model_dump(mode="json"),
        "attic": [term["surface_name"] for term in attic.shell_terms],
        "method": settings.self_shadowing_policy,
        "implementation": preparation.implementation,
    }
    return preparation.prepared(
        "self_shading",
        key,
        lambda: prepare_receivers(
            preparation.resolved,
            orientations,
            attic.shell_terms,
            method=settings.self_shadowing_policy,
        ),
    )


def _overhang_shading(preparation):
    """Per-element ISO 13790 G.5.4.3 overhang panes and their report."""
    spec, settings = preparation.spec, preparation.settings
    panes = {}
    if settings.overhang_shading_method != OverhangShading.REJECT:
        from .overhang import overhang_panes

        # Angles depend only on the resolved geometry and facade shading inputs.
        key = {
            "geometry": spec.geometry.model_dump(mode="json"),
            "facade": spec.facade.model_dump(mode="json"),
            "method": settings.overhang_shading_method,
            "implementation": preparation.implementation,
        }
        if settings.overhang_shading_method == OverhangShading.GEOMETRIC_PROFILE_ANGLE:
            from .overhang import overhang_pane_geometry

            panes = preparation.prepared(
                "overhang_pane_geometry",
                key,
                lambda: overhang_pane_geometry(preparation.resolved),
            )
        else:
            panes = preparation.prepared(
                "overhang_panes", key, lambda: overhang_panes(preparation.resolved)
            )
    if settings.overhang_shading_method == OverhangShading.GEOMETRIC_PROFILE_ANGLE:
        return panes, {
            "method": settings.overhang_shading_method,
            "applied": bool(panes),
            "standard": "geometric shadow of an infinitely wide overhang (EPSM extension)",
            "direct": "sunlit pane fraction from the profile angle, head gap and pane height",
            "sky_diffuse": "isotropic view factor averaged over the pane height",
            "overhang_width": "infinite; side extension and end effects not resolved",
            "ground_reflection": "unchanged",
            "receivers": "windows_only",
            "overhang_geometry_m": {
                element: [[round(v, 6) for v in row[1:]] for row in rows]
                for element, rows in panes.items()
            },
        }
    report = {
        "method": settings.overhang_shading_method,
        "applied": bool(panes),
        "standard": "ISO 13790:2008 Annex G.5.4.3, equations G.4 to G.6 (hourly method)",
        "overhang_angle": "from_pane_mid_height_to_nearest_core_overhang_edge_above",
        "element_factor": "area_weighted_mean_of_pane_factors",
        "overhang_width": "infinite_as_in_standard_side_extension_not_resolved",
        "ground_reflection": "unchanged",
        "receivers": "windows_only",
        "overhang_angles_deg": {
            element: [round(alpha, 6) for _, alpha in rows] for element, rows in panes.items()
        },
    }
    return panes, report


def _facade_detail_shading(preparation):
    """Per-element sampled-shadow panes for windows with reveals or balconies."""
    spec, settings = preparation.spec, preparation.settings
    if settings.facade_shading_method == FacadeShading.REJECT or not _has_facade_details(
        spec.facade
    ):
        return {}, {"method": settings.facade_shading_method, "applied": False}
    from . import facade_shading

    key = {
        "geometry": spec.geometry.model_dump(mode="json"),
        "facade": spec.facade.model_dump(mode="json"),
        "method": settings.facade_shading_method,
        "implementation": preparation.implementation,
    }
    panes = preparation.prepared(
        "facade_shading_panes", key, lambda: facade_shading.shaded_panes(preparation.resolved)
    )
    return panes, {
        "method": settings.facade_shading_method,
        "applied": bool(panes),
        "standard": "sampled shadow of Core shading polygons (EPSM extension)",
        "direct": "sunlit share of a pane point grid; polygons projected along the sun's rays",
        "sky_diffuse": "isotropic view share over a fixed set of sky directions",
        "devices": "reveals, balcony slabs and screens, and overhangs on the same facade",
        "incidence_cutoff_deg": facade_shading.CUTOFF_INCIDENCE_DEG,
        "ground_reflection": "unchanged",
        "receivers": "windows_only",
        "replaces_overhang_shading_for": sorted(panes),
        "shading_polygons_per_pane": {
            element: [len(row[2]) for row in rows] for element, rows in panes.items()
        },
    }


def _prepare_radiation(
    preparation, model, elements, attic, areas, optical_models, element_irradiance=None
):
    """Prepare solar and sky forcing using the building's captured weather buffers."""
    from epsm_core.bridges import thermal_bridge_uplifts
    from epsm_core.geometry import facade_catalog

    spec, settings = preparation.spec, preparation.settings
    uplifts = thermal_bridge_uplifts(spec)
    year = spec.climate.calendar_year
    data, axis = preparation.data, preparation.axis
    prepared = preparation.prepared
    preparation_key = {
        "weather_sha256": preparation.weather.sha256,
        "year": year,
        "climate": spec.climate.model_dump(mode="json"),
        "implementation": preparation.implementation,
        "solar_time": settings.solar_time.value,
    }
    ghi = data["ghi"]
    if not np.isfinite(ghi).all() or ((ghi < 0) | (ghi >= 9999)).any():
        raise ValueError("EPW global horizontal radiation must be complete and nonnegative")
    axis = preparation.axis
    times = pd.DatetimeIndex(axis).tz_localize(
        timezone(timedelta(hours=spec.climate.time_zone_hours))
    )

    sun_times = (
        times + pd.Timedelta(minutes=30) if settings.solar_time == SolarTime.MIDPOINT else times
    )
    if settings.window_optics == WindowOptics.ANGULAR:
        for name in ("dni", "dhi"):
            values = data[name]
            if not np.isfinite(values).all() or ((values < 0) | (values >= 9999)).any():
                raise ValueError(f"EPW {name} must be complete and nonnegative for angular optics")

    def solar_geometry():
        position = solarposition.get_solarposition(
            sun_times,
            spec.climate.latitude_deg,
            spec.climate.longitude_deg,
            spec.climate.elevation_m,
        )
        return (
            position.apparent_zenith.to_numpy(),
            position.azimuth.to_numpy(),
            np.asarray(irradiance.get_extra_radiation(sun_times)),
            np.asarray(atmosphere.get_relative_airmass(position.apparent_zenith)),
        )

    zenith, sun_azimuth, extra, air_mass = prepared(
        "solar_geometry", preparation_key, solar_geometry, readonly=True
    )
    dni, dhi = data["dni"], data["dhi"]
    facades = {f.facade_id: f for f in facade_catalog(spec.geometry)}
    horizons, context_shading = _context_horizons(preparation, elements, attic, facades)
    overhangs, overhang_shading = _overhang_shading(preparation)
    detailed, facade_shading = _facade_detail_shading(preparation)

    sky_diffuse = settings.context_sky_diffuse == ContextSkyDiffuse.ISOTROPIC_HORIZON
    own = _self_shading_receivers(preparation, elements, attic, facades)

    def shaded(channels, identifier, tilt_deg=90.0, azimuth_deg=180.0):
        if identifier in own:
            from .self_shading import shade_irradiance as shade_own

            channels = shade_own(
                channels, 90 - zenith, sun_azimuth, own[identifier], tilt_deg, azimuth_deg
            )
        if not horizons:
            return channels
        from .shading import shade_irradiance

        return shade_irradiance(
            channels,
            90 - zenith,
            horizons[identifier],
            tilt_deg=tilt_deg if sky_diffuse else None,
        )

    solar, opaque = np.zeros(len(axis)), np.zeros(len(axis))
    # Transmitted beam part of ``solar``, for ISO 52016-1 beam_to_floor distribution.
    solar_beam = np.zeros(len(axis))
    orientation_irradiance = {}
    from ._results import ANGULAR_WINDOW_OUTPUTS

    radiation_hourly = (
        {name: np.zeros(len(axis)) for name in ANGULAR_WINDOW_OUTPUTS}
        if settings.window_optics == WindowOptics.ANGULAR
        else {}
    )
    # Windows of one glazing on one facade share incidence angles and optical
    # properties, so each (orientation, glazing) pair is evaluated once.
    window_optics = {}
    for element in elements:
        if element.identifier in attic.shell_element_ids:
            continue
        role = element.role.value
        if element.boundary != "Outdoors":
            continue
        if role not in {"WINDOW", "ROOF", "TOP_FLOOR"} and not role.startswith("EXT_WALL"):
            continue
        roof = role in {"ROOF", "TOP_FLOOR"}
        azimuth = 180 if roof else facades[element.facade_id].azimuth_deg
        orientation = (0 if roof else 90, azimuth)
        if orientation in orientation_irradiance:
            channels = orientation_irradiance[orientation]
        else:
            radiation_key = {
                **preparation_key,
                "tilt": orientation[0],
                "azimuth": azimuth,
                "albedo": settings.ground_reflectance,
            }

            def calculate_plane(tilt=orientation[0], direction=azimuth):
                return plane_irradiance(
                    tilt,
                    direction,
                    zenith,
                    sun_azimuth,
                    dni,
                    ghi,
                    dhi,
                    dni_extra=extra,
                    airmass=air_mass,
                    albedo=settings.ground_reflectance,
                )

            channels = prepared("plane_irradiance", radiation_key, calculate_plane, readonly=True)
            orientation_irradiance[orientation] = channels
        channels = shaded(channels, element.identifier, orientation[0], azimuth)
        if role == "WINDOW" and element.identifier in detailed:
            from .facade_shading import shade_irradiance as shade_details

            # The union of the facade's polygons already includes its overhangs.
            channels = shade_details(
                channels, 90 - zenith, sun_azimuth, detailed[element.identifier]
            )
        elif role == "WINDOW" and element.identifier in overhangs:
            if settings.overhang_shading_method == OverhangShading.GEOMETRIC_PROFILE_ANGLE:
                from .overhang import shade_irradiance_geometric

                channels = shade_irradiance_geometric(
                    channels, 90 - zenith, sun_azimuth, azimuth, overhangs[element.identifier]
                )
            else:
                from .overhang import shade_irradiance as shade_overhang

                channels = shade_overhang(channels, 90 - zenith, overhangs[element.identifier])
        poa = channels["poa_global"]
        if element_irradiance is not None and role != "WINDOW":
            element_irradiance[element.identifier] = poa
        if role == "WINDOW":
            if settings.window_optics == WindowOptics.CONSTANT_SHGC:
                factor = (
                    element.area_m2 * element.construction.shgc * spec.facade.solar_shading_factor
                )
                solar += poa * factor
                # A constant SHGC cannot separate transmission from absorption,
                # so the beam share carries the whole beam heat gain. A provider
                # without a beam channel leaves it all area weighted.
                solar_beam += channels.get("poa_direct", 0.0) * factor
            else:
                glazing = (element.construction.u_value, element.construction.shgc)
                optics = optical_models[glazing]
                if (orientation, glazing) not in window_optics:
                    # At night solar geometry remains finite and incident beam is zero.
                    incidence = irradiance.aoi(orientation[0], azimuth, zenith, sun_azimuth)
                    bt, _, ba = optics.beam_properties(incidence)
                    dt, _, da = optics.diffuse_properties()
                    window_optics[orientation, glazing] = bt, ba, dt, da
                bt, ba, dt, da = window_optics[orientation, glazing]
                beam = channels["poa_direct"]
                sky, reflected = channels["poa_sky_diffuse"], channels["poa_ground_diffuse"]
                diffuse = sky + reflected
                area, shade = element.area_m2, spec.facade.solar_shading_factor
                transmitted = (beam * bt + diffuse * dt) * area * shade
                solar_beam += beam * bt * area * shade
                absorbed = (beam * ba + diffuse * da) * optics.inward_fraction * area * shade
                solar += transmitted + absorbed
                radiation_hourly["window_incident_beam_w"] += beam * area
                radiation_hourly["window_incident_sky_diffuse_w"] += sky * area
                radiation_hourly["window_incident_ground_diffuse_w"] += reflected * area
                radiation_hourly["window_transmitted_solar_w"] += transmitted
                radiation_hourly["window_inward_absorbed_solar_w"] += absorbed
        else:
            outside = element.construction.components[0].layers[0].layer
            alpha = sum(m.area_fraction * m.material.solar_absorptance for m in outside.materials)
            outside_resistance = (
                settings.outside_roof_resistance_m2_k_w
                if roof
                else settings.outside_wall_resistance_m2_k_w
            )
            opaque += (
                poa
                * element.area_m2
                * element.construction.u_value
                * alpha
                * outside_resistance
                * (1 + uplifts["top" if roof else "wall"])
            )
    for term in attic.shell_terms:
        orientation = (term["tilt_deg"], term["azimuth_deg"])
        channels = orientation_irradiance.get(orientation)
        if channels is None:
            radiation_key = {
                **preparation_key,
                "tilt": orientation[0],
                "azimuth": orientation[1],
                "albedo": settings.ground_reflectance,
            }
            channels = prepared(
                "plane_irradiance",
                radiation_key,
                lambda tilt=orientation[0], direction=orientation[1]: plane_irradiance(
                    tilt,
                    direction,
                    zenith,
                    sun_azimuth,
                    dni,
                    ghi,
                    dhi,
                    dni_extra=extra,
                    airmass=air_mass,
                    albedo=settings.ground_reflectance,
                ),
            )
            orientation_irradiance[orientation] = channels
        channels = shaded(channels, term["surface_name"], term["tilt_deg"], term["azimuth_deg"])
        if element_irradiance is not None:
            element_irradiance[("attic", term["surface_name"])] = channels["poa_global"]
        opaque += (
            channels["poa_global"] * term["solar_coefficient_m2"] * term["transmission_fraction"]
        )
    if radiation_hourly:
        radiation_hourly["window_solar_heat_gain_w"] = solar.copy()
        radiation_hourly["opaque_solar_heat_gain_w"] = opaque.copy()
        radiation_hourly["sky_radiation_loss_w"] = np.full(
            len(axis), model.calc_sky_radiation_loss()
        )
    return (
        solar,
        solar_beam,
        opaque,
        radiation_hourly,
        times,
        context_shading,
        overhang_shading,
        facade_shading,
    )


@dataclass(frozen=True)
class _DomainScope:
    """Operating inputs and physical extent of one reduced domain."""

    use: object
    airflow: object
    reference_area: float
    area: float
    volume: float
    elements: tuple


def _domain_scope(building, spec, domain):
    """Select aggregate or per-domain use, airflow, extent and elements."""
    if domain is None:
        return _DomainScope(
            spec.use,
            spec.airflow,
            spec.load_reference_area_m2 or spec.geometry.conditioned_floor_area_m2,
            spec.geometry.conditioned_floor_area_m2,
            spec.geometry.conditioned_volume_m3,
            tuple(building.elements),
        )
    return _DomainScope(
        domain.use,
        domain.airflow,
        domain.reference_area_m2,
        domain.area_m2,
        domain.volume_m3,
        domain.elements,
    )


def _thermal_domain(settings, domain, attic):
    """Name the zones that one run solves, for the configuration and run identity.

    ISO 52016-1 puts a conditioned basement and each cold attic in one
    multi-zone network, e.g. ``iso52016_1_zones:main+basement+2_attics``.
    ISO 13790 5R1C solves one conditioned domain per run; a conditioned
    basement is a second, coupled run (see :mod:`epsm_rc.domains`).
    """
    if settings.thermal_model != ThermalModel.ISO52016_1:
        return "one_conditioned_domain"
    zones = ["main"]
    if domain is not None:
        zones.append("basement")
    attics = len(attic.zones) if attic is not None else 0
    if attics:
        zones.append(f"{attics}_attic" + ("s" if attics > 1 else ""))
    return "iso52016_1_zones:" + "+".join(zones)


def _run_identity(preparation, settings, gain_reduction, domain, attic=None):
    """Return the effective reduction configuration and its run identity."""
    effective_configuration = settings.effective_configuration()
    effective_configuration["methods"]["thermal_domain"] = _thermal_domain(settings, domain, attic)
    effective_configuration["gain_reduction"] = gain_reduction
    if not gain_reduction["aggregate_split_applied"]:
        effective_configuration["inactive_coefficients"] = ["convective_internal_gains_fraction"]
        effective_configuration["methods"]["occupant_gains"] = "supplied_sensible_fraction"
        effective_configuration["methods"]["gain_partition"] = "shared_hourly_sensible_channels"
    run_id = hashlib.sha256(
        json.dumps(
            {
                "physical_inputs_sha256": preparation.physical_hash,
                "settings": effective_configuration,
                "implementation": preparation.implementation,
                **({"domain": domain.identity()} if domain is not None else {}),
            },
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
    ).hexdigest()
    return effective_configuration, run_id


def _angular_optics(elements, settings):
    """One equivalent-layer optics model per distinct outdoor glazing."""
    optical_models = {}
    if settings.window_optics == WindowOptics.ANGULAR:
        for element in elements:
            if (
                element.role.value == "WINDOW"
                and element.boundary == "Outdoors"
                and element.area_m2 > 0
            ):
                glass = element.construction
                key = (glass.u_value, glass.shgc)
                if key not in optical_models:
                    optical_models[key] = SimpleGlazingOptics(*key)
    return optical_models


def _envelope_groups(elements, attic, settings, domain):
    """Group heat-transfer elements and collect depth-limited storage constructions."""
    grouped = {"wall": [], "roof": [], "ground": [], "window": []}
    constructions = []
    for element in elements:
        if element.identifier in attic.shell_element_ids:
            continue
        role = element.role.value
        key = (
            "ground"
            if element.boundary == "Ground" and hasattr(element.construction, "components")
            else "wall"
            if role.startswith("EXT_WALL") or role == "BASEMENT_WALL"
            else "roof"
            if role in {"ROOF", "TOP_FLOOR"}
            else "ground"
            if role in {"GROUND_FLOOR", "BASEMENT_FLOOR"}
            else "window"
            if role == "WINDOW"
            else None
        )
        # The role selects the construction category; the boundary selects the
        # heat-transfer path. A shared facade keeps its physical construction
        # below, including mass, without becoming an outdoor wall in the RC model.
        if key and element.boundary == ("Ground" if key == "ground" else "Outdoors"):
            grouped[key].append(element)
        assembly = element.construction
        if assembly is None:
            raise ValueError(f"Missing construction for {element.identifier}")
        if not hasattr(assembly, "components"):
            continue
        # Parallel constituents retain separate physical quantities. Only heat
        # capacity per area is averaged here, following the same layer depth.
        layers = []
        for component in assembly.components:
            for slot in component.layers:
                layer = slot.layer
                capacity = (
                    sum(
                        m.area_fraction
                        * m.thickness
                        * m.material.density
                        * m.material.specific_heat
                        for m in layer.materials
                    )
                    / layer.thickness
                )
                layers.append(ConstructionLayer(layer.thickness, capacity, 1.0, layer.name))
        constructions.append(
            Construction(
                element.identifier,
                list(reversed(layers)),
                element.area_m2
                * (
                    domain.capacity_weights.get(element.identifier, 1.0)
                    if domain is not None
                    else 1.0
                ),
                settings.effective_mass_depth_m,
            )
        )
    areas = {key: sum(e.area_m2 for e in values) for key, values in grouped.items()}
    return grouped, constructions, areas


def _area_weighted_u(grouped, areas, key):
    """Area-weighted installed U-value of one element group."""
    return (
        sum(e.area_m2 * e.construction.u_value for e in grouped[key]) / areas[key]
        if areas[key]
        else 0.0
    )


def _reduced_model(
    spec,
    settings,
    scope,
    grouped,
    constructions,
    areas,
    attic,
    ground,
    ground_multiplier,
    ground_reduction,
    heat_set,
    cool_set,
):
    """Build and prepare the 5R1C model, applying Core's bridge uplift once."""
    from epsm_core.bridges import thermal_bridge_uplifts

    area, volume, airflow = scope.area, scope.volume, scope.airflow
    iso_ground = ground_reduction["effective_method"] == "iso13370_periodic_approximation"
    if iso_ground:
        # The floor and the slab edge reach the same monthly ground environment.
        ground_u = (
            (
                ground_reduction["steady_conductance_w_k"]
                + ground_reduction.get("slab_edge_conductance_w_k", 0.0)
            )
            / areas["ground"]
            if areas["ground"]
            else 0.0
        )
    else:
        ground_u = None

    def u_value(key):
        return _area_weighted_u(grouped, areas, key)

    capacity = sum(c.total_thermal_mass_j_k for c in constructions)
    if not constructions or not np.isfinite(capacity) or capacity <= 0:
        raise ValueError("RC reduction requires positive thermal mass from explicit constructions")
    capacity_per_area = capacity / area
    lower, upper = settings.mass_capacity_thresholds_j_m2_k
    mass_area_factor = settings.mass_area_factors[
        2 if capacity_per_area >= upper else 1 if capacity_per_area >= lower else 0
    ]
    model = Building5R1C(
        floor_area_m2=area,
        building_class=None,
        constructions=constructions,
        u_walls=u_value("wall"),
        u_roof=(
            u_value("roof") * areas["roof"] / (areas["roof"] + attic.ceiling_area_m2)
            if areas["roof"] + attic.ceiling_area_m2
            else 0.0
        ),
        u_floor=ground_u if iso_ground else u_value("ground"),
        u_windows=u_value("window"),
        wall_area_m2=areas["wall"],
        roof_area_m2=areas["roof"] + attic.ceiling_area_m2,
        floor_area_ground_m2=areas["ground"],
        window_area_m2=areas["window"],
        ceiling_height_m=volume / area,
        building_height_m=volume / area,
        ach_infiltration=0,
        ach_ventilation=0,
        heat_recovery_efficiency=airflow.sensible_recovery_effectiveness,
        internal_gains_w_per_m2=0,
        t_set_heating=float(heat_set[0]),
        t_set_cooling=float(cool_set[0]),
        thermal_bridge_class=None,
        ventilation_system=None,
        delta_u_thermal_bridge=0,
        ventilation_behaviour=0,
        temp_adj_ground=ground_multiplier,
        ground_temps_monthly=list(ground) if ground is not None else None,
        a_tot_surfaces_m2=settings.internal_surface_area_factor * area,
        mass_area_factor_override=mass_area_factor,
        convective_fraction_internal=settings.convective_internal_gains_fraction,
        h_is=settings.surface_air_coefficient_w_m2_k,
        h_ms=settings.mass_surface_coefficient_w_m2_k,
        air_volumetric_heat_capacity_j_m3_k=settings.air_volumetric_heat_capacity_j_m3_k,
        r_se_wall=settings.outside_wall_resistance_m2_k_w,
        r_se_roof=settings.outside_roof_resistance_m2_k_w,
        h_r=settings.sky_radiation_coefficient_w_m2_k,
        delta_theta_er=settings.sky_air_temperature_difference_k,
        form_factor_wall=settings.wall_sky_view_factor,
        form_factor_roof=settings.roof_sky_view_factor,
    )
    # Apply Core's declared thermal-bridge uplift to the opaque heat transfer,
    # without changing installed materials or thermal storage.
    uplifts = thermal_bridge_uplifts(spec)
    model.u_walls *= 1 + uplifts["wall"]
    model.u_roof *= 1 + uplifts["top"]
    if attic.ceiling_area_m2:
        model.u_roof += attic.equivalent_conductance_w_k / model.roof_area_m2
    if not iso_ground:
        model.u_floor *= 1 + uplifts["ground"]
    model._prepare_deterministic_hourly()
    # The finite attic node receives actual shell solar/sky forcing. A fictitious
    # exposed ceiling must not also receive the flat-roof sky term.
    if attic.ceiling_area_m2:
        model._prepared_sky = (
            settings.outside_wall_resistance_m2_k_w
            * model.u_walls
            * areas["wall"]
            * settings.sky_radiation_coefficient_w_m2_k
            * settings.sky_air_temperature_difference_k
            * settings.wall_sky_view_factor
            + settings.outside_roof_resistance_m2_k_w
            * u_value("roof")
            * (1 + uplifts["top"])
            * areas["roof"]
            * settings.sky_radiation_coefficient_w_m2_k
            * settings.sky_air_temperature_difference_k
            * settings.roof_sky_view_factor
            + sum(term["sky_loss_w"] * term["transmission_fraction"] for term in attic.shell_terms)
        )
    return model


def _month_hours(ground, times):
    """Month-start hour per step, encoding the calendar month for ground forcing."""
    if not ground:
        return None
    month_offsets = np.array(
        (0, 744, 1416, 2160, 2880, 3624, 4344, 5088, 5832, 6552, 7296, 8016),
        dtype=np.int64,
    )
    return np.ascontiguousarray(
        month_offsets[times.month.to_numpy(dtype=np.int64) - 1], dtype=np.int64
    )


def _domain_forcing(
    preparation,
    model,
    scope,
    gains,
    convective_gains,
    heat_set,
    cool_set,
    solar,
    opaque,
    month_hours,
    aggregate_split,
    annual,
    solar_beam=None,
):
    """Pack immutable hourly forcing and thermostat availability limits."""
    data = preparation.data
    airflow, reference_area, volume = scope.airflow, scope.reference_area, scope.volume
    infiltration = (
        airflow.infiltration_design_flow_m3_s(reference_area_m2=reference_area, volume_m3=volume)
        * 3600
        / volume
        * annual(airflow.infiltration_fraction)
    )
    wind = data["wind_speed"]
    ventilation = (
        airflow.mechanical_vent_l_s_m2
        * reference_area
        * 3.6
        / volume
        * annual(airflow.mechanical_vent_fraction)
    )
    natural = airflow.natural_exchange_ach * annual(airflow.natural_exchange_fraction)
    heating_on, cooling_on = (
        annual(airflow.heating_availability),
        annual(airflow.cooling_availability),
    )
    forcing = HourlyInputs(
        model,
        *_immutable_columns(
            data["temp_air"],
            gains,
            convective_gains,
            heat_set,
            cool_set,
            wind,
            infiltration,
            natural,
            ventilation,
            solar,
            opaque,
        ),
        _immutable_series(month_hours, np.int64) if month_hours is not None else None,
        airflow.infiltration_coefficients,
        aggregate_split,
        preparation.settings.heat_recovery == HeatRecovery.WHEN_BENEFICIAL,
        float(airflow.sensible_recovery_effectiveness),
        None if solar_beam is None else _immutable_series(solar_beam),
    )
    heating_limits_w = np.where(heating_on != 0.0, np.inf, 0.0)
    cooling_limits_w = (
        np.where(cooling_on != 0.0, -np.inf, 0.0)
        if scope.use.cooling_enabled
        else np.zeros(len(cooling_on), dtype=np.float64)
    )
    return forcing, _immutable_series(heating_limits_w), _immutable_series(cooling_limits_w)


def _prepare_domain(preparation, *, domain=None):
    """Reduce one domain from the already checked building without repeating I/O."""
    building, spec, weather, settings = (
        preparation.building,
        preparation.spec,
        preparation.weather,
        preparation.settings,
    )
    basement = None
    if domain is None:
        from .basement import reduce_basements

        basement = reduce_basements(
            building,
            spec,
            settings,
            preparation.resolved,
            _ground_reduction,
            outdoor_temperatures=preparation.data["temp_air"],
            time_axis=preparation.axis,
            ground_irradiance=preparation.data["ghi"],
        )
        if basement.zones:
            # The basement's slab, walls and partitions leave the conditioned domain.
            domain = DomainSelection(
                "main",
                spec.geometry.conditioned_floor_area_m2,
                spec.geometry.conditioned_volume_m3,
                spec.load_reference_area_m2 or spec.geometry.conditioned_floor_area_m2,
                spec.use,
                spec.airflow,
                tuple(e for e in building.elements if e.identifier not in basement.element_ids),
                {},
            )
    scope = _domain_scope(building, spec, domain)
    gains, convective_gains, radiant_gains, gain_reduction = _gain_inputs(
        scope.use,
        scope.reference_area,
        spec.climate.calendar_year,
        settings,
    )
    airflow_capabilities = _airflow_capabilities(scope.airflow, settings)
    ground, ground_multiplier, ground_reduction = _ground_reduction(
        spec.envelope,
        settings,
        building=building,
        spec=spec,
        resolved=preparation.resolved,
        domain=domain,
        outdoor_temperatures=preparation.data["temp_air"],
        time_axis=preparation.axis,
        ground_irradiance=preparation.data["ghi"],
    )
    self_shadowing = _self_shadowing_capabilities(spec.geometry, settings)
    year = spec.climate.calendar_year
    from .attic import reduce_attics

    attic = reduce_attics(
        building,
        spec,
        weather,
        settings,
        resolved=preparation.resolved,
        enabled=(
            domain is None
            or (domain.name == "main" if domain.hosts_attic is None else domain.hosts_attic)
        ),
    )
    effective_configuration, run_id = _run_identity(
        preparation, settings, gain_reduction, domain, attic
    )
    bind_context(run_id=run_id)
    optical_models = _angular_optics(scope.elements, settings)
    grouped, constructions, areas = _envelope_groups(scope.elements, attic, settings, domain)

    def annual(schedule):
        return np.asarray(schedule.hourly(year), dtype=float)

    heat_set, cool_set = annual(scope.use.heating_setpoint), annual(scope.use.cooling_setpoint)
    model = _reduced_model(
        spec,
        settings,
        scope,
        grouped,
        constructions,
        areas,
        attic,
        ground,
        ground_multiplier,
        ground_reduction,
        heat_set,
        cool_set,
    )
    iso52016_model = settings.thermal_model == ThermalModel.ISO52016_1
    element_irradiance = {} if iso52016_model else None
    (
        solar,
        solar_beam,
        opaque,
        radiation_hourly,
        times,
        context_shading,
        overhang_shading,
        facade_shading,
    ) = _prepare_radiation(
        preparation, model, scope.elements, attic, areas, optical_models, element_irradiance
    )
    model.t_m = model.t_air = model.t_s = float(heat_set[0])
    reduction = DomainReduction(
        airflow_capabilities=airflow_capabilities,
        areas=areas,
        attic=attic,
        axis=preparation.axis,
        convective_gains=convective_gains,
        context_shading=context_shading,
        overhang_shading=overhang_shading,
        facade_shading=facade_shading,
        domain=domain,
        effective_configuration=effective_configuration,
        elements=scope.elements,
        gain_reduction=gain_reduction,
        ground_multiplier=ground_multiplier,
        ground_reduction=ground_reduction,
        grouped=grouped,
        implementation=preparation.implementation,
        model=model,
        optical_models=optical_models,
        physical_hash=preparation.physical_hash,
        radiant_gains=radiant_gains,
        radiation_hourly=radiation_hourly,
        reference_area=scope.reference_area,
        run_id=run_id,
        self_shadowing=self_shadowing,
        settings=settings,
        spec=spec,
        use=scope.use,
    )
    forcing, heating_limits_w, cooling_limits_w = _domain_forcing(
        preparation,
        model,
        scope,
        gains,
        convective_gains,
        heat_set,
        cool_set,
        solar,
        opaque,
        _month_hours(ground, times),
        gain_reduction["aggregate_split_applied"],
        annual,
        solar_beam=solar_beam,
    )
    if domain is not None and not domain.conditioned:
        # A free-floating zone: no occupants, equipment, air exchange or HVAC.
        count = len(heating_limits_w)
        for name in ("gains", "convective", "infiltration", "natural", "ventilation"):
            setattr(forcing, name, _immutable_series(np.zeros(count)))
        heating_limits_w = cooling_limits_w = _immutable_series(np.zeros(count))
    iso52016_inputs = None
    if iso52016_model:
        from epsm_core.bridges import thermal_bridge_uplifts

        from ._iso52016_platform import ZonePart

        iso52016_inputs = ZonePart(
            name=domain.name if domain is not None else "main",
            elements=scope.elements,
            attic=attic,
            settings=settings,
            ground_reduction=ground_reduction,
            uplifts=thermal_bridge_uplifts(spec),
            element_irradiance=element_irradiance,
            floor_area_m2=scope.area,
            volume_m3=scope.volume,
            months=times.month.to_numpy(),
            monthly_ground=ground,
            basements=basement.zones if basement is not None else (),
            conditioned=domain is None or domain.conditioned,
        )
    return PreparedDomain(
        domain.name if domain is not None else "aggregate",
        model,
        forcing.at,
        reduction.finish,
        heating_limits_w,
        cooling_limits_w,
        preparation.axis,
        scope.reference_area,
        scope.volume,
        forcing=forcing,
        iso52016=iso52016_inputs,
        airflow=scope.airflow,
        basement=basement,
    )


def _run_domain(domain):
    """Advance a fresh prepared domain using the same forcing as coupled runs."""
    from .iso13790 import _can_use_native

    if domain.iso52016 is not None:
        from ._iso52016_platform import attach_zone_results, run_network

        run = run_network([domain])
        result = attach_zone_results(domain.finish(run.power[:, 0], run.air[:, 0]), run)
        if domain.basement is not None and domain.basement.zones:
            result.diagnostics["basement_reduction"] = domain.basement.diagnostics
            methods = result.diagnostics["effective_configuration"]["methods"]
            methods["thermal_domain"] = run.zone_label()
            result.diagnostics["approximations"].append(
                "Unconditioned basement is a free-floating zone with the declared outdoor exchange"
            )
        return result
    if domain.forcing is None or not _can_use_native(
        domain.model, needs_demand=True, prepared=True
    ):
        power, indoor = np.zeros(len(domain.time_axis)), np.zeros(len(domain.time_axis))
        calculate, advance = domain.model._calculate_demand, domain.model._step
        for hour in range(len(power)):
            power[hour] = calculate(
                **domain.input_at(hour),
                max_heating_power=domain.heating_limits_w[hour],
                max_cooling_power=domain.cooling_limits_w[hour],
                advance=advance,
            )
            domain.model._last_hvac_power = power[hour]
            indoor[hour] = domain.model.t_air
        return domain.finish(power, indoor)

    from ._core_rs import run_single_domain_hourly

    power, indoor = run_single_domain_hourly(
        domain.model,
        domain.forcing,
        heating_limits_w=np.ascontiguousarray(domain.heating_limits_w, dtype=np.float64),
        cooling_limits_w=np.ascontiguousarray(domain.cooling_limits_w, dtype=np.float64),
    )
    return domain.finish(power, indoor)


@logged_operation("energy.rc")
def simulate_building(building, *, weather, directory=None, settings=None, preparation_cache=None):
    """Calculate one full year from a Core physical Building.

    Parameters
    ----------
    building : epsm_core.Building
        Physical elements, constructions, HVAC and explicit operating schedules.
        Must pass readiness for ``epsm_rc``. The input is not mutated.
    weather : epsm_core.Weather or path-like
        Local complete hourly EPW. A Weather object preserves its selected
        calendar year and checksum; a path uses Core's default year, 2023.
    directory : path-like, optional
        If supplied, create this directory and write ``hourly.npz``. An existing
        file with that name is overwritten. The caller owns output locations.
    settings : RCSettings or dict
        Required explicit reduction assumptions. Physics choices default to the
        options closest to EnergyPlus; see ``epsm_rc.options``.
    preparation_cache : PreparationCache or None
        Explicit bounded preparation reuse across independent runs. Weather bytes are
        verified per building; each run creates fresh thermal state. Source identity
        is captured lazily once per process. Restart after installed code changes.
        ``batch()`` remains a compatibility context manager for this same cache.
        The default airflow policy rejects unsupported latent/supply controls.

    Returns
    -------
    epsm_core.results.SimulationResult
        Hourly heating/cooling demand and delivered carrier/fan energy in kWh,
        indoor air temperature in degrees Celsius, hour-start local-standard
        labels, annual energy sums, assumptions and artifact paths. No LCA runs.

    Raises
    ------
    ValueError
        Building or weather is incomplete/unsupported, the EPW checksum changed,
        or a numerical result is non-finite.
    OSError
        Weather cannot be read or the requested output cannot be written.

    Notes
    -----
    Run identity includes the complete physical inputs, weather checksum,
    reduction settings, installed package source hashes and numerical dependency
    versions. Installed Python sources are read lazily once per process.
    Restart after changing installed source or numerical dependencies.
    Each call creates fresh thermal state. Buildings without basements retain
    one conditioned domain (ISO 52016-1 by default, or 5R1C). Conditioned
    basements are a separately controlled domain: with ISO 52016-1 a zone of
    the same network, joined through the separating floor's node chain; with
    5R1C a coupled 5R1C domain with conservative physical floor exchange. Cold
    attics need the attic outdoor exchange: ISO 52016-1 models each as an
    unconditioned zone, 5R1C as a quasi-steady buffer without attic storage.
    An unconditioned basement is a free-floating zone of the ISO 52016-1
    network; 5R1C refuses it. All paths model sensible heat only. Heat recovery reduces
    mechanical conductance once; infiltration is never recovered. No weather
    padding, stochastic window opening or legacy construction presets are used.
    Standalone correctness fixes and migration details are recorded in the release notes.

    Examples
    --------
    Supply a complete local EPW; install this package's ``platform`` extra.

    The bundled Göteborg EPW is a teaching input, not measured-building validation.

    >>> from importlib.resources import files
    >>> from epsm_core import Building, Weather
    >>> from epsm_rc import RCSettings, simulate_building
    >>> weather = Weather.from_epw(files("epsm_rc") / "data/epw/goteborg.epw")
    >>> result = simulate_building(
    ...     Building(preset="illustrative-reference"),
    ...     weather=weather,
    ...     settings=RCSettings(
    ...         airflow_policy="sensible_only_unlimited_supply",
    ...         ground_policy="conductance_multiplier"))
    >>> result.scalars["space_heating_demand_kwh"] >= 0
    True
    """
    from epsm_core.specs.schedules import hourly_schedule_scope

    with hourly_schedule_scope():
        preparation = _prepare_building(building, weather, settings, preparation_cache)
        topology = select_topology(
            preparation.building, preparation.spec, preparation.resolved, preparation.settings
        )
        if topology is not None:
            result = simulate_operating_zones(
                preparation, _prepare_domain, topology, _ground_reduction
            )
        elif preparation.spec.geometry.basement_conditioned:
            result = simulate_conditioned_domains(preparation, _prepare_domain)
        else:
            domain = _prepare_domain(preparation)
            result = _run_domain(domain)
            add_delivery(
                result, preparation.spec, [domain], [result.hourly["indoor_temperature_c"]]
            )
    return _write_result(result, directory)


def _write_result(result, directory):
    """Write optional caller-owned output only after all domains have succeeded."""
    if directory is not None:
        output_directory = Path(directory)
        output_directory.mkdir(parents=True, exist_ok=True)
        path = output_directory / "hourly.npz"
        np.savez_compressed(path, **result.hourly, time_axis=result.time_axis)
        result.artifacts["hourly"] = str(path)
    return result
