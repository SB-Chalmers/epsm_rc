# File: ground.py
# Purpose: Explicit ISO 13370 ground coefficients and a monthly boundary approximation.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-10-29

"""Explicit ISO 13370 ground coefficients and a monthly boundary approximation.

Notes
-----
Steady slab and heated-basement coefficients follow ISO 13370:2017, 7.1/7.3.
Periodic coefficients use the all-over-insulation formulae in Annex H (Annex F,
F.4/F.7 in the 2007 edition). No edge insulation, moving groundwater or
partially heated basement model is implemented here. An unheated basement
uses the heated-basement coefficients with its own monthly air temperature
(:func:`unheated_basement_temperatures`).

The monthly heat-flow equation (C.4) can lag its external periodic term by the
phase difference beta of Annex H, Table H.2 (:func:`external_phase_lag_months`);
the internal lead alpha is zero for every floor type. Its equivalent boundary reproduces that equation *at the
declared monthly indoor reference temperatures*. Feeding this boundary into
an hourly 5R1C model is an approximation: its instantaneous indoor response and
surface/mass node are not the ISO 13370 dynamic model in Annex F. The boundary
is an equivalent environment temperature, not a measured soil temperature.

Sources: https://www.iso.org/standard/65716.html ; ISO 13370:2007 F.4/F.7;
https://www.gov.uk/government/publications/home-energy-model-technical-documentation

Examples
--------
Example::

    from epsm_rc.ground import ground_coefficients, monthly_ground_temperatures

    slab = ground_coefficients(
        area_m2=100, exposed_perimeter_m=40, wall_thickness_m=0.3,
        floor_resistance_m2k_w=3.0, soil_conductivity_w_mk=2.0,
        soil_volumetric_heat_capacity_j_m3k=2.0e6,
    )
    outdoor = [-2, -2, 1, 6, 11, 15, 17, 16, 12, 8, 3, 0]
    boundary = monthly_ground_temperatures(slab, outdoor, [20.0] * 12)
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import exp, fsum, isfinite, log1p, pi, sqrt


@dataclass(frozen=True)
class GroundCoefficients:
    """Whole-foundation coefficients, in SI units; positive flow is heat loss.

    Floor/wall U values are approximate allocations of the coupled basement
    heat flow, not separately resolved physical surface conductances.
    """

    steady_conductance_w_k: float
    periodic_internal_w_k: float
    periodic_external_w_k: float
    floor_u_w_m2k: float
    wall_u_w_m2k: float
    characteristic_dimension_m: float
    equivalent_floor_thickness_m: float
    equivalent_wall_thickness_m: float | None
    penetration_depth_m: float
    area_m2: float
    exposed_perimeter_m: float
    basement_depth_m: float
    junction_conductance_w_k: float


def _number(name: str, value: float, *, positive: bool = False) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a finite number")
    try:
        result = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{name} must be a finite number") from error
    if not isfinite(result) or (result <= 0 if positive else result < 0):
        qualifier = "positive" if positive else "nonnegative"
        raise ValueError(f"{name} must be finite and {qualifier}")
    return result


def _floor_u(conductivity: float, dimension: float, thickness: float) -> float:
    if thickness < dimension:
        return 2 * conductivity / (pi * dimension + thickness) * log1p(pi * dimension / thickness)
    return conductivity / (0.457 * dimension + thickness)


def _periodic_internal(area: float, conductivity: float, thickness: float, delta: float):
    return area * conductivity / thickness * sqrt(2 / ((1 + delta / thickness) ** 2 + 1))


def ground_coefficients(
    *,
    area_m2: float,
    exposed_perimeter_m: float,
    wall_thickness_m: float,
    floor_resistance_m2k_w: float,
    soil_conductivity_w_mk: float,
    soil_volumetric_heat_capacity_j_m3k: float,
    basement_depth_m: float = 0.0,
    basement_wall_resistance_m2k_w: float | None = None,
    rsi_floor_m2k_w: float = 0.17,
    rsi_wall_m2k_w: float = 0.13,
    rse_m2k_w: float = 0.04,
    junction_psi_w_mk: float = 0.0,
) -> GroundCoefficients:
    """Calculate a slab or fully heated basement with uniform constructions.

    ``area_m2`` is footprint floor area; ``exposed_perimeter_m`` excludes shared
    heated party walls. ``wall_thickness_m`` is the *full* wall thickness at
    grade. Construction resistances contain material layers only, without
    surface films or soil resistance. The defaults are downward floor Rsi,
    horizontal wall Rsi and outdoor-air Rse from ISO 6946. If external *ground
    surface* temperatures replace outdoor air, callers must set Rse to zero.

    Soil properties and dimensions are explicit; no TABULA calibration or
    arbitrary conductance multiplier is used. Junction psi is a separate
    linear bridge correction, added once to all three coefficients. A caller
    that already represents bridges in material R must leave psi at zero.
    """
    area = _number("area_m2", area_m2, positive=True)
    perimeter = _number("exposed_perimeter_m", exposed_perimeter_m, positive=True)
    width = _number("wall_thickness_m", wall_thickness_m, positive=True)
    floor_r = _number("floor_resistance_m2k_w", floor_resistance_m2k_w)
    conductivity = _number("soil_conductivity_w_mk", soil_conductivity_w_mk, positive=True)
    capacity = _number(
        "soil_volumetric_heat_capacity_j_m3k", soil_volumetric_heat_capacity_j_m3k, positive=True
    )
    depth = _number("basement_depth_m", basement_depth_m)
    floor_film = _number("rsi_floor_m2k_w", rsi_floor_m2k_w)
    wall_film = _number("rsi_wall_m2k_w", rsi_wall_m2k_w)
    outdoor_film = _number("rse_m2k_w", rse_m2k_w)
    # Negative junction corrections are meaningful, but total coefficients
    # must still represent a passive heat-transfer path.
    try:
        psi = float(junction_psi_w_mk)
    except (TypeError, ValueError) as error:
        raise ValueError("junction_psi_w_mk must be finite") from error
    if isinstance(junction_psi_w_mk, bool) or not isfinite(psi):
        raise ValueError("junction_psi_w_mk must be finite")
    dimension = 2 * area / perimeter
    floor_thickness = width + conductivity * (floor_film + floor_r + outdoor_film)
    # The standard uses 3.15e7 seconds for an annual cycle.
    delta = sqrt(conductivity * 3.15e7 / (pi * capacity))
    floor_u = _floor_u(conductivity, dimension, floor_thickness + 0.5 * depth)
    wall_u = 0.0
    wall_thickness = None
    internal = _periodic_internal(area, conductivity, floor_thickness, delta)
    external = 0.37 * perimeter * conductivity * log1p(delta / floor_thickness)
    if depth > 0:
        if basement_wall_resistance_m2k_w is None:
            raise ValueError("A heated basement requires basement_wall_resistance_m2k_w")
        wall_r = _number("basement_wall_resistance_m2k_w", basement_wall_resistance_m2k_w)
        wall_thickness = conductivity * (wall_film + wall_r + outdoor_film)
        if wall_thickness <= 0:
            raise ValueError("Basement wall resistance plus surface films must be positive")
        limited_floor = min(floor_thickness, wall_thickness)
        wall_u = (
            2
            * conductivity
            / (pi * depth)
            * (1 + 0.5 * limited_floor / (limited_floor + depth))
            * log1p(depth / wall_thickness)
        )
        internal += _periodic_internal(depth * perimeter, conductivity, wall_thickness, delta)
        attenuation = exp(-depth / delta)
        external = (
            0.37
            * perimeter
            * conductivity
            * (
                attenuation * log1p(delta / floor_thickness)
                + 2 * (1 - attenuation) * log1p(delta / wall_thickness)
            )
        )
    elif basement_wall_resistance_m2k_w is not None:
        _number("basement_wall_resistance_m2k_w", basement_wall_resistance_m2k_w)
    junction = perimeter * psi
    steady = area * floor_u + depth * perimeter * wall_u + junction
    internal += junction
    external += junction
    if steady <= 0 or internal < 0 or external < 0:
        raise ValueError("Junction correction produces nonpositive ground conductance")
    return GroundCoefficients(
        steady_conductance_w_k=steady,
        periodic_internal_w_k=internal,
        periodic_external_w_k=external,
        floor_u_w_m2k=floor_u,
        wall_u_w_m2k=wall_u,
        characteristic_dimension_m=dimension,
        equivalent_floor_thickness_m=floor_thickness,
        equivalent_wall_thickness_m=wall_thickness,
        penetration_depth_m=delta,
        area_m2=area,
        exposed_perimeter_m=perimeter,
        basement_depth_m=depth,
        junction_conductance_w_k=junction,
    )


def combine_ground_coefficients(slabs: Sequence[GroundCoefficients]) -> GroundCoefficients:
    """Sum the coefficients of separate slabs on ground into one set.

    Parameters
    ----------
    slabs : sequence of GroundCoefficients
        Slabs on ground (no basement) with the same construction and soil,
        each calculated with its own area and exposed perimeter.

    Returns
    -------
    GroundCoefficients
        Steady, periodic and junction conductances summed. Area and perimeter
        are totals, the floor U value is area-weighted and the characteristic
        dimension is ``2 A / P`` of the totals, for reporting only.

    Notes
    -----
    ISO 13370:2017 C.4 monthly heat flows are linear in the three coefficients,
    so summing them gives the sum of each slab's heat flow exactly.
    """
    slabs = tuple(slabs)
    if not slabs:
        raise ValueError("At least one slab is required")
    if any(slab.basement_depth_m for slab in slabs):
        raise ValueError("Only slabs on ground can be combined")
    first = slabs[0]
    for name in ("equivalent_floor_thickness_m", "penetration_depth_m"):
        if any(
            not isfinite(getattr(slab, name))
            or abs(getattr(slab, name) - getattr(first, name)) > 1e-9
            for slab in slabs
        ):
            raise ValueError("Combined slabs need the same construction and soil")
    area = fsum(slab.area_m2 for slab in slabs)
    perimeter = fsum(slab.exposed_perimeter_m for slab in slabs)
    return GroundCoefficients(
        steady_conductance_w_k=fsum(slab.steady_conductance_w_k for slab in slabs),
        periodic_internal_w_k=fsum(slab.periodic_internal_w_k for slab in slabs),
        periodic_external_w_k=fsum(slab.periodic_external_w_k for slab in slabs),
        floor_u_w_m2k=fsum(slab.floor_u_w_m2k * slab.area_m2 for slab in slabs) / area,
        wall_u_w_m2k=0.0,
        characteristic_dimension_m=2 * area / perimeter,
        equivalent_floor_thickness_m=first.equivalent_floor_thickness_m,
        equivalent_wall_thickness_m=None,
        penetration_depth_m=first.penetration_depth_m,
        area_m2=area,
        exposed_perimeter_m=perimeter,
        basement_depth_m=0.0,
        junction_conductance_w_k=fsum(slab.junction_conductance_w_k for slab in slabs),
    )


def _months(name: str, values: Sequence[float]) -> tuple[float, ...]:
    try:
        result = tuple(float(value) for value in values)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{name} must contain 12 finite numbers") from error
    if len(result) != 12 or not all(isfinite(value) for value in result):
        raise ValueError(f"{name} must contain 12 finite numbers")
    return result


FLOOR_TYPES = ("slab_on_ground", "suspended_floor", "heated_basement", "unheated_basement")
"""Floor types of ISO 13370:2017 Table H.2 (both basement kinds share one row)."""

EDGE_INSULATION_PLACEMENTS = ("none", "internal_horizontal", "vertical", "external_horizontal")
"""Edge-insulation placements that Table H.2 distinguishes for a slab on ground."""


def external_phase_lag_months(floor_type: str, edge_insulation: str = "none") -> float:
    """Return the lag (months) of the external periodic ground term behind outdoor air.

    Parameters
    ----------
    floor_type : str
        One of :data:`FLOOR_TYPES`.
    edge_insulation : str, optional
        One of :data:`EDGE_INSULATION_PLACEMENTS`. Only a slab on ground uses
        it. Default: ``"none"``.

    Returns
    -------
    float
        The phase difference beta of ISO 13370:2017 Annex H, Table H.2: 1 month
        for a slab on ground with no edge insulation or with internal horizontal
        edge insulation, 2 with vertical or external horizontal edge insulation,
        0 for a suspended floor and 1 for a heated or unheated basement.

    Notes
    -----
    Table H.2 gives the internal lead alpha as 0 for every floor type, so only
    the external term is lagged. H.3 notes that the precise value does not
    significantly affect energy results.
    """
    if floor_type not in FLOOR_TYPES:
        raise ValueError(f"floor_type must be one of {FLOOR_TYPES}")
    if edge_insulation not in EDGE_INSULATION_PLACEMENTS:
        raise ValueError(f"edge_insulation must be one of {EDGE_INSULATION_PLACEMENTS}")
    if floor_type == "suspended_floor":
        return 0.0
    if floor_type == "slab_on_ground" and edge_insulation in ("vertical", "external_horizontal"):
        return 2.0
    return 1.0


def _lagged_months(values: tuple[float, ...], lag: float) -> tuple[float, ...]:
    """Delay twelve monthly values by ``lag`` months, interpolating a fractional lag."""
    lag = float(lag)
    if not isfinite(lag) or lag < 0 or lag >= 12:
        raise ValueError("external_lag_months must be a finite number in [0, 12)")
    whole, part = int(lag), lag - int(lag)
    return tuple(
        (1 - part) * values[(month - whole) % 12] + part * values[(month - whole - 1) % 12]
        for month in range(12)
    )


def monthly_ground_heat_flows(
    coefficients: GroundCoefficients,
    outdoor_monthly_temperatures_c: Sequence[float],
    indoor_monthly_temperatures_c: Sequence[float],
    month_weights: Sequence[float] | None = None,
    external_lag_months: float = 0.0,
) -> tuple[float, ...]:
    """Return 12 monthly mean heat losses (W).

    Uses ISO 13370:2017 C.4. ``month_weights`` should be actual hours in each
    month of the weather calendar. Equal-month weighting is used only when
    weights are omitted. Annual means and periodic deviations use the same
    weights, preserving the annual mean heat-flow identity.

    ``external_lag_months`` delays the external periodic term: month ``m``
    uses the outdoor deviation of month ``m - lag``, interpolated linearly
    between months for a fractional lag. The soil's heat capacity makes the
    ground loss lag outdoor air. Default: 0.0, no lag. The internal term has no
    lag. A lag leaves the annual mean loss unchanged.
    """
    outdoor = _months("outdoor_monthly_temperatures_c", outdoor_monthly_temperatures_c)
    indoor = _months("indoor_monthly_temperatures_c", indoor_monthly_temperatures_c)
    weights = (1.0,) * 12 if month_weights is None else _months("month_weights", month_weights)
    if any(weight <= 0 for weight in weights):
        raise ValueError("month_weights must contain 12 positive numbers")
    total_weight = fsum(weights)
    mean_outdoor = fsum(t * w for t, w in zip(outdoor, weights)) / total_weight
    mean_indoor = fsum(t * w for t, w in zip(indoor, weights)) / total_weight
    annual = coefficients.steady_conductance_w_k * (mean_indoor - mean_outdoor)
    lagged = _lagged_months(outdoor, external_lag_months)
    return tuple(
        annual
        + coefficients.periodic_internal_w_k * (ti - mean_indoor)
        - coefficients.periodic_external_w_k * (te - mean_outdoor)
        for ti, te in zip(indoor, lagged)
    )


def monthly_ground_temperatures(
    coefficients: GroundCoefficients,
    outdoor_monthly_temperatures_c: Sequence[float],
    indoor_monthly_temperatures_c: Sequence[float],
    month_weights: Sequence[float] | None = None,
    external_lag_months: float = 0.0,
) -> tuple[float, ...]:
    """Equivalent monthly environments matching the declared reference flux.

    ``H_g * (T_indoor_reference - T_equivalent)`` equals the monthly ISO heat
    flow. These temperatures are a forcing approximation for an hourly 5R1C
    solver, not the Annex F dynamic method or physical interface temperatures.
    Free-floating or intermittent indoor temperatures need special caution:
    their instantaneous coupling is H_g, not the periodic internal coefficient.
    ``external_lag_months`` is passed to :func:`monthly_ground_heat_flows`.
    """
    indoor = _months("indoor_monthly_temperatures_c", indoor_monthly_temperatures_c)
    flows = monthly_ground_heat_flows(
        coefficients, outdoor_monthly_temperatures_c, indoor, month_weights, external_lag_months
    )
    return tuple(
        temperature - flow / coefficients.steady_conductance_w_k
        for temperature, flow in zip(indoor, flows)
    )


def unheated_basement_temperatures(
    coefficients: GroundCoefficients,
    ceiling_w_k: float,
    ventilation_monthly_w_k: Sequence[float],
    outdoor_monthly_temperatures_c: Sequence[float],
    indoor_monthly_temperatures_c: Sequence[float],
    month_weights: Sequence[float] | None = None,
    ground_surface_monthly_temperatures_c: Sequence[float] | None = None,
    external_lag_months: float = 0.0,
) -> tuple[float, ...]:
    """Return 12 monthly air temperatures (°C) of an unheated basement.

    Parameters
    ----------
    coefficients : GroundCoefficients
        Coefficients of the basement's slab and buried walls, calculated as for
        a heated basement (ISO 13370:2017 7.3).
    ceiling_w_k : float
        Conductance (W/K) of the floor between the heated space and the
        basement, air to air.
    ventilation_monthly_w_k : sequence of float
        Monthly mean conductance (W/K) of the basement's outdoor-air exchange.
    outdoor_monthly_temperatures_c, indoor_monthly_temperatures_c : sequence of float
        Monthly mean outdoor air and heated-space temperatures (°C).
    month_weights : sequence of float, optional
        Hours in each month; equal months when omitted.
    ground_surface_monthly_temperatures_c : sequence of float, optional
        Monthly external environment of the ground terms, such as the sol-air
        temperature of the ground surface; outdoor air when omitted. Air
        exchange always uses outdoor air.
    external_lag_months : float, optional
        Lag of the external periodic ground term, as in
        :func:`monthly_ground_heat_flows`. The air exchange follows outdoor air
        without lag. Default: 0.0.

    Returns
    -------
    tuple of float
        The temperatures at which, in every month, the heat entering through
        the floor above equals the heat leaving to the ground and by air exchange.

    Notes
    -----
    ISO 13370:2017 7.4 gives the steady balance of an unheated basement. This
    is the same balance with the monthly ground heat flow of C.4, whose
    periodic terms couple the months through the annual mean, so the twelve
    temperatures come from one linear system.
    """
    outdoor = _months("outdoor_monthly_temperatures_c", outdoor_monthly_temperatures_c)
    indoor = _months("indoor_monthly_temperatures_c", indoor_monthly_temperatures_c)
    ventilation = _months("ventilation_monthly_w_k", ventilation_monthly_w_k)
    weights = (1.0,) * 12 if month_weights is None else _months("month_weights", month_weights)
    surface = (
        outdoor
        if ground_surface_monthly_temperatures_c is None
        else _months("ground_surface_monthly_temperatures_c", ground_surface_monthly_temperatures_c)
    )
    ceiling = _number("ceiling_w_k", ceiling_w_k, positive=True)
    if any(weight <= 0 for weight in weights) or any(value < 0 for value in ventilation):
        raise ValueError("Month weights must be positive and ventilation nonnegative")
    total = fsum(weights)
    share = [weight / total for weight in weights]
    mean_surface = fsum(t * w for t, w in zip(surface, share))
    lagged = _lagged_months(surface, external_lag_months)
    steady = coefficients.steady_conductance_w_k
    internal = coefficients.periodic_internal_w_k
    external = coefficients.periodic_external_w_k
    # Row m: (Hc + Hv + Hpi) Tb_m + (Hg - Hpi) mean(Tb) = Hc Ti_m + Hv Te_m
    #        + Hg mean(Ts) + Hpe (Ts_{m - beta} - mean(Ts)), Ts the ground's external
    #        environment.
    matrix = [[(steady - internal) * share[n] for n in range(12)] for _ in range(12)]
    right = []
    for m in range(12):
        matrix[m][m] += ceiling + ventilation[m] + internal
        right.append(
            ceiling * indoor[m]
            + ventilation[m] * outdoor[m]
            + steady * mean_surface
            + external * (lagged[m] - mean_surface)
        )
    return _solve(matrix, right)


def _solve(matrix, right):
    """Solve a small dense linear system by Gaussian elimination with pivoting."""
    size = len(right)
    rows = [list(row) + [value] for row, value in zip(matrix, right)]
    for column in range(size):
        pivot = max(range(column, size), key=lambda row: abs(rows[row][column]))
        if abs(rows[pivot][column]) < 1e-12:
            raise ValueError("Unheated basement heat balance is singular")
        rows[column], rows[pivot] = rows[pivot], rows[column]
        for row in range(column + 1, size):
            factor = rows[row][column] / rows[column][column]
            for k in range(column, size + 1):
                rows[row][k] -= factor * rows[column][k]
    result = [0.0] * size
    for row in reversed(range(size)):
        rest = fsum(rows[row][k] * result[k] for k in range(row + 1, size))
        result[row] = (rows[row][size] - rest) / rows[row][row]
    return tuple(result)
