# File: slab_edge.py
# Purpose: Linear thermal transmittance of a slab-on-ground edge from a 2D steady calculation.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-12-15

"""Linear thermal transmittance of a slab-on-ground edge.

ISO 13370 gives the heat loss of a slab whose insulation is unbroken. Where the
slab and the foundation wall bridge that insulation at the perimeter, the
standard adds a linear transmittance from a numerical calculation (ISO 10211).
This module does that calculation for the foundation Core hands to EnergyPlus
Kiva: the layered slab ends at a foundation wall block as deep as the slab,
with the building wall standing on it and soil outside.

The model is a vertical section through the edge. Steady conduction is solved
on a rectilinear grid by finite volumes. It has no time dependence, no solar
gain on the ground and no three-dimensional corners.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

FOUNDATION_WALL_WIDTH_M = 0.3
"""Width (m) of the foundation wall EnergyPlus Kiva assumes when none is declared."""

FOUNDATION_WALL_CONDUCTIVITY_W_MK = 1.95
"""Conductivity (W/(m·K)) of that default poured-concrete wall."""

FINEST_CELL_M = 0.02
"""Cell size (m) at material boundaries; Core's Kiva minimum cell dimension."""

CELL_GROWTH = 1.3
"""Ratio between neighbouring cell sizes away from a material boundary."""


def _axis(breaks):
    """Cell edges that are finest at every break and grow geometrically between them."""
    breaks = sorted(set(breaks))
    edges = [breaks[0]]
    for start, end in zip(breaks, breaks[1:]):
        left, right, step = [start], [end], FINEST_CELL_M
        while right[-1] - left[-1] > 2 * step:
            left.append(left[-1] + step)
            right.append(right[-1] - step)
            step *= CELL_GROWTH
        gap = right[-1] - left[-1]
        middle = [left[-1] + gap / 2] if gap > step else []
        edges += (left + middle + right[::-1])[1:]
    return np.array(edges)


def edge_heat_flow_w_mk(
    half_width_m: float,
    layers: Sequence[tuple[float, float]],
    soil_conductivity_w_mk: float,
    *,
    far_field_width_m: float = 40.0,
    deep_ground_depth_m: float = 40.0,
    rsi_m2k_w: float = 0.17,
    rse_m2k_w: float = 0.04,
    wall_width_m: float = FOUNDATION_WALL_WIDTH_M,
    wall_conductivity_w_mk: float = FOUNDATION_WALL_CONDUCTIVITY_W_MK,
) -> float:
    """Return the steady heat flow from the room to outdoors through one slab edge.

    Parameters
    ----------
    half_width_m : float
        Floor width in the section, in metres: half the characteristic
        dimension ``B'`` of ISO 13370.
    layers : sequence of (float, float)
        Slab layers from the room side down, each ``(thickness in m,
        conductivity in W/(m·K))``.
    soil_conductivity_w_mk : float
        Soil conductivity in W/(m·K).
    far_field_width_m, deep_ground_depth_m : float
        Soil extent beyond the wall and below grade, in metres. Both outer
        boundaries carry no heat. Default: 40.0, Core's Kiva defaults.
    rsi_m2k_w, rse_m2k_w : float
        Surface resistances of the floor and of the ground outside, in
        m²K/W. Default: 0.17 and 0.04 (ISO 6946).
    wall_width_m, wall_conductivity_w_mk : float
        Foundation wall block beside the slab, as deep as the slab; its top is
        closed by the building wall. Default: the EnergyPlus Kiva default wall.

    Returns
    -------
    float
        Heat flow per metre of edge and per kelvin between room and outdoor
        air, in W/(m·K).

    Raises
    ------
    ValueError
        A dimension, conductivity or resistance is not positive, or there are
        no layers.
    """
    from scipy.sparse import coo_matrix
    from scipy.sparse.linalg import spsolve

    values = [half_width_m, soil_conductivity_w_mk, far_field_width_m, deep_ground_depth_m]
    values += [rsi_m2k_w, rse_m2k_w, wall_width_m, wall_conductivity_w_mk]
    values += [number for layer in layers for number in layer]
    if not layers or not all(np.isfinite(v) and v > 0 for v in values):
        raise ValueError("Slab-edge calculation needs positive dimensions and conductivities")
    depths = np.cumsum([thickness for thickness, _ in layers])
    if depths[-1] >= deep_ground_depth_m:
        raise ValueError("Slab is thicker than the soil domain")
    outside = half_width_m + wall_width_m
    x = _axis([0.0, half_width_m, outside, outside + far_field_width_m])
    z = _axis([0.0, *depths, deep_ground_depth_m])  # positive downwards
    dx, dz = np.diff(x), np.diff(z)
    xc, zc = (x[:-1] + x[1:]) / 2, (z[:-1] + z[1:]) / 2
    conductivity = np.full((len(zc), len(xc)), float(soil_conductivity_w_mk))
    top = 0.0
    for thickness, value in layers:
        conductivity[np.ix_((zc > top) & (zc < top + thickness), xc < half_width_m)] = value
        top += thickness
    in_wall = (xc > half_width_m) & (xc < outside)
    conductivity[np.ix_(zc < depths[-1], in_wall)] = wall_conductivity_w_mk

    index = np.arange(conductivity.size).reshape(conductivity.shape)
    diagonal = np.zeros(conductivity.size)
    rows, columns, entries = [], [], []

    def couple(first, second, conductance):
        first, second, conductance = first.ravel(), second.ravel(), conductance.ravel()
        rows.extend([first, second])
        columns.extend([second, first])
        entries.extend([-conductance, -conductance])
        np.add.at(diagonal, first, conductance)
        np.add.at(diagonal, second, conductance)

    k = conductivity
    couple(
        index[:, :-1],
        index[:, 1:],
        dz[:, None] / (dx[None, :-1] / (2 * k[:, :-1]) + dx[None, 1:] / (2 * k[:, 1:])),
    )
    couple(
        index[:-1],
        index[1:],
        dx[None, :] / (dz[:-1, None] / (2 * k[:-1]) + dz[1:, None] / (2 * k[1:])),
    )
    room = xc < half_width_m
    surface = dx / (np.where(room, rsi_m2k_w, rse_m2k_w) + dz[0] / (2 * k[0]))
    surface[in_wall] = 0.0
    diagonal[index[0]] += surface
    right = np.zeros(conductivity.size)
    right[index[0]] = surface * room  # room at 1 K, outdoors at 0 K
    cells = np.arange(conductivity.size)
    matrix = coo_matrix(
        (
            np.concatenate([*entries, diagonal]),
            (np.concatenate([*rows, cells]), np.concatenate([*columns, cells])),
        ),
        shape=(conductivity.size, conductivity.size),
    ).tocsr()
    temperature = spsolve(matrix, right)
    return float(np.sum(surface[room] * (1.0 - temperature[index[0]][room])))


def slab_edge_psi_w_mk(
    characteristic_dimension_m: float,
    floor_u_w_m2k: float,
    layers: Sequence[tuple[float, float]],
    soil_conductivity_w_mk: float,
    **options,
) -> float:
    """Return the linear transmittance of a slab edge, in W/(m·K).

    Parameters
    ----------
    characteristic_dimension_m : float
        ISO 13370 characteristic floor dimension ``B'`` in metres.
    floor_u_w_m2k : float
        ISO 13370 thermal transmittance of the same floor without an edge
        effect, in W/(m²K).
    layers : sequence of (float, float)
        Slab layers from the room side down, ``(thickness m, conductivity
        W/(m·K))``.
    soil_conductivity_w_mk : float
        Soil conductivity in W/(m·K).
    **options
        Passed to :func:`edge_heat_flow_w_mk`.

    Returns
    -------
    float
        ``L2D - 0.5 B' U``: the two-dimensional heat flow less the part the
        ISO 13370 floor transmittance already holds. Not below zero.
    """
    half_width = 0.5 * characteristic_dimension_m
    flow = edge_heat_flow_w_mk(half_width, layers, soil_conductivity_w_mk, **options)
    return max(flow - half_width * floor_u_w_m2k, 0.0)
