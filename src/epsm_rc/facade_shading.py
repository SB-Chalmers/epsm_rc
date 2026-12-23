# File: facade_shading.py
# Purpose: Sampled-shadow shading of windows by side fins, reveals and balconies.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-11-30

"""Sampled-shadow shading of windows by side fins, reveals and balconies.

Notes
-----
Core resolves window reveals, balcony slabs and balcony side and front screens
as flat convex shading polygons in front of a facade. ISO 13790:2008 Annex
G.5.4.3 gives fin and overhang factors only for idealised infinite devices and
multiplies them, which counts the corner a fin and an overhang both cover
twice. This module instead shades each window pane with the union of the
actual polygons:

- Beam. Each pane is sampled with a grid of points. In every hour with the sun
  in front of the facade, every shading polygon is projected along the sun's
  rays onto the window plane, and a point is shaded when it falls inside any
  projected polygon. The pane keeps the sunlit share of its points.
- Sky diffuse. The same test runs once for a fixed set of sky directions in
  front of the pane. Each direction is weighted by its cosine to the pane and
  its solid angle, which gives the share of the isotropic sky view factor the
  pane keeps behind the devices. With the Perez sky the circumsolar part takes
  the beam factor and the horizon band its own share of low directions; only
  the isotropic part takes the sky view share.
- Ground-reflected radiation is unchanged, as in EnergyPlus without reflection
  calculations.

Every overhang on the same facade joins the union, so a window with a
balcony or fins and an overhang is shaded by all of them together. A polygon
only takes part when it can shade the pane at an incidence angle below
``CUTOFF_INCIDENCE_DEG``: one whose vertical gap above the pane head or whose
lateral gap beyond the pane side exceeds its depth divided by
``cos(CUTOFF_INCIDENCE_DEG)`` is left out, because it could only shade beam
radiation arriving within 5 degrees of the facade plane. Opaque walls are not
shaded, as for overhangs. Geometry is never intersected inside the hourly
recurrence; pane geometry depends only on the building and is cached by the
caller, and panes with the same device arrangement share one result.

Examples
--------
Example::

    import numpy as np
    from epsm_rc.facade_shading import sunlit_fraction

    # A 1 m x 1 m pane facing south (+y is north), with a 1 m deep fin at its
    # west edge from the ground to 3 m.
    pane = np.array([[0, 0, 0], [1, 0, 0], [1, 0, 1], [0, 0, 1.0]])
    fin = np.array([[0, 0, 0], [0, -1, 0], [0, -1, 3], [0, 0, 3.0]])
    # Sun due south-west at 0 degrees altitude, 45 degrees off the facade normal:
    # the fin's shadow covers the whole pane.
    lit, _ = sunlit_fraction(pane, (fin,), np.array([0.0]), np.array([225.0]), 180.0)
    assert lit[0] == 0.0
"""

from __future__ import annotations

import numpy as np

#: Target spacing of the pane sample grid, in metres.
SAMPLE_SPACING_M = 0.1
#: Bounds of the number of samples along each pane axis.
MIN_SAMPLES_PER_AXIS, MAX_SAMPLES_PER_AXIS = 8, 32
#: Devices that can only shade beam radiation beyond this incidence are dropped.
CUTOFF_INCIDENCE_DEG = 85.0
#: Sky directions for the diffuse view: altitude bands and relative azimuths.
SKY_ALTITUDE_BANDS, SKY_AZIMUTH_BANDS = 18, 36
#: Altitude of the Perez horizon band's directions, in degrees.
HORIZON_ALTITUDE_DEG = 1.0
#: Hours projected per vectorised block.
HOUR_BLOCK = 256
TOLERANCE_M = 1e-6


def _frame(azimuth_deg):
    """Horizontal along-facade unit vector and outward normal of a facade."""
    azimuth = np.radians(azimuth_deg)
    outward = np.array([np.sin(azimuth), np.cos(azimuth), 0.0])
    # Core's convention: outward = along x up, so along = up x outward.
    return np.cross([0.0, 0.0, 1.0], outward), outward


def _local(points, origin, along, outward):
    """Along-facade, outward and vertical coordinates of points."""
    relative = np.asarray(points, float) - origin
    return relative @ along, relative @ outward, relative[..., 2] + origin[2]


def relevant_shades(pane_vertices, shades, azimuth_deg):
    """Shading polygons that can shade a pane, in pane-local coordinates.

    Parameters
    ----------
    pane_vertices : array_like
        ``(4, 3)`` vertices of a vertical rectangular pane.
    shades : sequence of array_like
        ``(n, 3)`` vertices of flat convex shading polygons.
    azimuth_deg : float
        Outward facade normal, clockwise from north.

    Returns
    -------
    tuple
        ``(bounds, polygons)``: the pane's ``(a_min, a_max, z_min, z_max)`` in
        along-facade and vertical coordinates, and each relevant polygon as an
        ``(n, 3)`` array of along, outward and vertical coordinates.
    """
    pane = np.asarray(pane_vertices, float)
    origin = pane[0]
    along, outward = _frame(azimuth_deg)
    a, _, z = _local(pane, origin, along, outward)
    bounds = (float(a.min()), float(a.max()), float(z.min()), float(z.max()))
    reach = 1.0 / np.cos(np.radians(CUTOFF_INCIDENCE_DEG))
    polygons = []
    for shade in shades:
        sa, sd, sz = _local(shade, origin, along, outward)
        depth = float(sd.max())
        if depth <= TOLERANCE_M or sd.min() < -TOLERANCE_M:
            continue  # coplanar with or behind the window plane
        if sz.max() <= bounds[2] + TOLERANCE_M:
            continue  # below the pane: sun rays only rise from it
        above = float(sz.min()) - bounds[3]
        beside = max(float(sa.min()) - bounds[1], bounds[0] - float(sa.max()), 0.0)
        if above > reach * depth or beside > reach * depth:
            continue
        polygons.append(np.column_stack([sa, sd, sz]))
    return bounds, tuple(polygons)


def _sample_axes(bounds):
    """Cell-centre coordinates of the pane sample grid along and up the facade."""
    a0, a1, z0, z1 = bounds
    counts = [
        int(np.clip(np.ceil(size / SAMPLE_SPACING_M), MIN_SAMPLES_PER_AXIS, MAX_SAMPLES_PER_AXIS))
        for size in (a1 - a0, z1 - z0)
    ]
    along = a0 + (np.arange(counts[0]) + 0.5) * (a1 - a0) / counts[0]
    up = z0 + (np.arange(counts[1]) + 0.5) * (z1 - z0) / counts[1]
    return along, up


def _shaded_share(axes, polygons, direction):
    """Share of the pane sample grid shaded along each direction.

    ``axes`` holds the grid's along-facade and vertical cell centres;
    ``direction`` is ``(m, 3)`` unit vectors towards the source in local
    (along, outward, up) coordinates, all with a positive outward component.
    A projected convex polygon covers one vertical interval of every grid
    column, found from its edges; only (direction, polygon) pairs whose
    projected bounding box overlaps the grid are evaluated.
    """
    along, up = axes
    shares = np.zeros(len(direction))
    if not polygons or not len(direction):
        return shares
    for start in range(0, len(direction), HOUR_BLOCK):
        block = direction[start : start + HOUR_BLOCK]
        shaded = np.zeros((len(block), len(along), len(up)), bool)
        da = (block[:, 0] / block[:, 1])[:, None]
        dz = (block[:, 2] / block[:, 1])[:, None]
        for polygon in polygons:
            # Project every vertex along the ray back onto the window plane.
            pa = polygon[None, :, 0] - polygon[None, :, 1] * da
            pz = polygon[None, :, 2] - polygon[None, :, 1] * dz
            rows = np.flatnonzero(
                (pa.max(axis=1) > along[0])
                & (pa.min(axis=1) < along[-1])
                & (pz.max(axis=1) > up[0])
                & (pz.min(axis=1) < up[-1])
            )
            if not len(rows):
                continue
            a_start, z_start = pa[rows][:, :, None], pz[rows][:, :, None]
            a_end = np.roll(pa[rows], -1, axis=1)[:, :, None]
            z_end = np.roll(pz[rows], -1, axis=1)[:, :, None]
            # Edges crossing each column; vertical edges add nothing a
            # neighbouring edge does not, so they are skipped.
            crosses = (np.minimum(a_start, a_end) <= along) & (along < np.maximum(a_start, a_end))
            with np.errstate(divide="ignore", invalid="ignore"):
                z = z_start + (along - a_start) * (z_end - z_start) / (a_end - a_start)
            low = np.where(crosses, z, np.inf).min(axis=1)
            high = np.where(crosses, z, -np.inf).max(axis=1)
            shaded[rows] |= (up > low[:, :, None]) & (up < high[:, :, None])
        shares[start : start + len(block)] = shaded.mean(axis=(1, 2))
    return shares


def _sun_local(altitude_deg, sun_azimuth_deg, azimuth_deg):
    altitude = np.radians(np.asarray(altitude_deg, float))
    relative = np.radians(np.asarray(sun_azimuth_deg, float) - azimuth_deg)
    return np.column_stack(
        [
            -np.cos(altitude) * np.sin(relative),
            np.cos(altitude) * np.cos(relative),
            np.sin(altitude),
        ]
    )


def sky_view_share(bounds, polygons):
    """Share of a vertical pane's isotropic sky view factor kept behind the devices.

    Parameters
    ----------
    bounds : tuple of float
        Pane bounds from :func:`relevant_shades`.
    polygons : tuple of ndarray
        Pane-local shading polygons from :func:`relevant_shades`.

    Returns
    -------
    float
        Cosine- and solid-angle-weighted unshaded share of the sky directions
        in front of the pane, in [0, 1].
    """
    if not polygons:
        return 1.0
    altitude = (np.arange(SKY_ALTITUDE_BANDS) + 0.5) * 90.0 / SKY_ALTITUDE_BANDS
    relative = -90.0 + (np.arange(SKY_AZIMUTH_BANDS) + 0.5) * 180.0 / SKY_AZIMUTH_BANDS
    alt, rel = (grid.ravel() for grid in np.meshgrid(altitude, relative, indexing="ij"))
    direction = _sun_local(alt, rel, 0.0)
    # cos(incidence) x solid angle (cos(altitude) dalt daz) per direction.
    weight = direction[:, 1] * np.cos(np.radians(alt))
    shaded = _shaded_share(_sample_axes(bounds), polygons, direction)
    return float(np.sum(weight * (1.0 - shaded)) / np.sum(weight))


def sunlit_fraction(pane_vertices, shades, solar_altitude_deg, solar_azimuth_deg, azimuth_deg):
    """Hourly sunlit share and sky view share of one vertical pane.

    Parameters
    ----------
    pane_vertices : array_like
        ``(4, 3)`` vertices of a vertical rectangular pane.
    shades : sequence of array_like
        ``(n, 3)`` vertices of flat convex shading polygons in front of it.
    solar_altitude_deg, solar_azimuth_deg : array_like
        Hourly solar position in degrees, azimuth clockwise from north.
    azimuth_deg : float
        Outward facade normal, clockwise from north.

    Returns
    -------
    direct : ndarray
        Hourly sunlit share of the pane; 1 when the sun is behind the facade
        or below the horizon, where there is no beam to shade.
    sky : float
        Share of the isotropic sky view factor the pane keeps.
    """
    bounds, polygons = relevant_shades(pane_vertices, shades, azimuth_deg)
    return _pane_factors(bounds, polygons, solar_altitude_deg, solar_azimuth_deg, azimuth_deg)


def _pane_factors(bounds, polygons, solar_altitude_deg, solar_azimuth_deg, azimuth_deg):
    altitude = np.asarray(solar_altitude_deg, float)
    direction = _sun_local(altitude, solar_azimuth_deg, azimuth_deg)
    lit = np.ones(len(direction))
    front = (direction[:, 1] > 1e-9) & (altitude >= 0.0)
    lit[front] = 1.0 - _shaded_share(_sample_axes(bounds), polygons, direction[front])
    return lit, sky_view_share(bounds, polygons)


def shaded_panes(resolved):
    """Window panes that a reveal or balcony polygon can shade, per physical element.

    Parameters
    ----------
    resolved : object
        Core resolved geometry with ``openings``, ``surfaces`` and ``shading``.

    Returns
    -------
    dict
        ``{physical_element_id: ((area_m2, bounds, polygons), ...)}`` for
        elements on a facade with at least one reveal or balcony polygon; the
        polygons are every relevant shading polygon of that facade, overhangs
        included. Elements whose panes no polygon reaches are left out.
    """
    shades = {}
    for shade in resolved.shading:
        shades.setdefault(shade.get("facade_id"), []).append(shade)
    detailed = {
        facade
        for facade, rows in shades.items()
        if any(row.get("kind") in {"reveal", "balcony"} for row in rows)
    }
    if not detailed:
        return {}
    outdoor = {face["name"]: face for face in resolved.surfaces if face["boundary"] == "Outdoors"}
    panes = {}
    for pane in resolved.openings:
        facade = pane["metadata"].get("facade_id")
        if facade not in detailed or pane["parent"] not in outdoor or pane["area_m2"] <= 0:
            continue
        logical = np.asarray(pane["metadata"]["logical_vertices"], float)
        along = logical[1] - logical[0]
        # Core's convention: outward = along x up.
        outward = np.cross(along, [0.0, 0.0, 1.0])
        azimuth = float(np.degrees(np.arctan2(outward[0], outward[1])) % 360.0)
        bounds, polygons = relevant_shades(
            pane["vertices"], [np.asarray(s["vertices"], float) for s in shades[facade]], azimuth
        )
        panes.setdefault(pane["physical_element_id"], []).append(
            (float(pane["area_m2"]), bounds, polygons, azimuth)
        )
    return {element: tuple(rows) for element, rows in panes.items() if any(row[2] for row in rows)}


def element_factors(solar_altitude_deg, solar_azimuth_deg, panes):
    """Area-weighted hourly sunlit share and sky view share of one element.

    Parameters
    ----------
    solar_altitude_deg, solar_azimuth_deg : array_like
        Hourly solar position in degrees, azimuth clockwise from north.
    panes : sequence of tuple
        One element's rows from :func:`shaded_panes`.

    Returns
    -------
    tuple
        ``(direct, sky)``: hourly beam factor and constant sky-diffuse factor.
    """
    areas = np.array([row[0] for row in panes], float)
    weights = areas / areas.sum()
    direct, sky, cache = 0.0, 0.0, {}
    for weight, (_, bounds, polygons, azimuth) in zip(weights, panes):
        # Panes with the same device arrangement relative to themselves share a result.
        a0, _, z0, _ = bounds
        shift = np.array([a0, 0.0, z0])
        key = (
            round(azimuth, 6),
            tuple(np.round(np.subtract(bounds, [a0, a0, z0, z0]), 6)),
            tuple(tuple(np.round(p - shift, 6).ravel()) for p in polygons),
        )
        if key not in cache:
            cache[key] = _pane_factors(
                bounds, polygons, solar_altitude_deg, solar_azimuth_deg, azimuth
            )
        lit, view = cache[key]
        direct = direct + weight * lit
        sky += weight * view
    return direct, sky


def horizon_view_share(bounds, polygons):
    """Share of the horizon band in front of a vertical pane kept behind the devices.

    The Perez horizon brightening comes from a thin band just above the
    horizon. Its directions (altitude ``HORIZON_ALTITUDE_DEG``) are weighted by
    their cosine to the pane, as in :func:`sky_view_share`.
    """
    if not polygons:
        return 1.0
    relative = -90.0 + (np.arange(SKY_AZIMUTH_BANDS) + 0.5) * 180.0 / SKY_AZIMUTH_BANDS
    altitude = np.full_like(relative, HORIZON_ALTITUDE_DEG)
    direction = _sun_local(altitude, relative, 0.0)
    weight = direction[:, 1]
    shaded = _shaded_share(_sample_axes(bounds), polygons, direction)
    return float(np.sum(weight * (1.0 - shaded)) / np.sum(weight))


def element_horizon_factor(panes):
    """Area-weighted :func:`horizon_view_share` of one element's panes."""
    areas = np.array([row[0] for row in panes], float)
    shares = [horizon_view_share(bounds, polygons) for _, bounds, polygons, _ in panes]
    return float(np.dot(areas / areas.sum(), shares))


def shade_irradiance(channels, solar_altitude_deg, solar_azimuth_deg, panes):
    """Apply :func:`element_factors` to one element's plane irradiance.

    With Perez channels (``poa_circumsolar``, ``poa_horizon``) the circumsolar
    sky takes the beam factor, the horizon band :func:`element_horizon_factor`
    and only the isotropic sky the sky view share, as in EnergyPlus.
    """
    direct_factor, sky_factor = element_factors(solar_altitude_deg, solar_azimuth_deg, panes)
    result = dict(channels)
    result["poa_direct"] = channels["poa_direct"] * direct_factor
    sky = channels["poa_sky_diffuse"]
    if "poa_circumsolar" in channels:
        circumsolar, horizon = channels["poa_circumsolar"], channels["poa_horizon"]
        isotropic = sky - circumsolar - horizon
        result["poa_sky_diffuse"] = (
            circumsolar * direct_factor
            + horizon * element_horizon_factor(panes)
            + isotropic * sky_factor
        )
        result["poa_circumsolar"] = circumsolar * direct_factor
    else:
        result["poa_sky_diffuse"] = sky * sky_factor
    result["poa_global"] = (
        result["poa_direct"] + result["poa_sky_diffuse"] + channels["poa_ground_diffuse"]
    )
    return result
