# File: test_overhang_circumsolar.py
# Purpose: Overhangs shade the circumsolar sky like the beam, as EnergyPlus does.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-12-15

"""Overhangs shade the circumsolar sky like the beam, as EnergyPlus does (#101)."""

import numpy as np
import pytest

from epsm_rc.overhang import shade_irradiance, shade_irradiance_geometric
from epsm_rc.radiation import plane_irradiance


def winter_noon():
    # A clear winter noon at 57 °N on a south facade: low sun, bright circumsolar sky.
    return plane_irradiance(
        90,
        180,
        np.array([80.0]),
        np.array([180.0]),
        np.array([600.0]),
        np.array([160.0]),
        np.array([60.0]),
        albedo=0.2,
        dni_extra=np.array([1400.0]),
        airmass=np.array([5.6]),
    )


def test_perez_channels_carry_the_circumsolar_and_horizon_parts():
    channels = winter_noon()
    assert channels["poa_circumsolar"][0] > 0
    isotropic = channels["poa_sky_diffuse"] - channels["poa_circumsolar"] - channels["poa_horizon"]
    assert isotropic[0] > 0
    isotropic_model = plane_irradiance(
        90,
        180,
        np.array([80.0]),
        np.array([180.0]),
        np.array([600.0]),
        np.array([160.0]),
        np.array([60.0]),
        albedo=0.2,
        model="isotropic",
    )
    assert "poa_circumsolar" not in isotropic_model


def test_only_the_isotropic_sky_sees_the_view_factor():
    channels = winter_noon()
    # Pane 0.2 m below a 1 m deep overhang, 1.2 m tall.
    panes = [(1.0, 1.0, 0.2, 1.2)]
    shaded = shade_irradiance_geometric(channels, np.array([10.0]), np.array([180.0]), 180, panes)
    plain = {k: v for k, v in channels.items() if k not in ("poa_circumsolar", "poa_horizon")}
    old = shade_irradiance_geometric(plain, np.array([10.0]), np.array([180.0]), 180, panes)
    # The low sun is under the overhang, so circumsolar light is kept.
    assert shaded["poa_direct"][0] == pytest.approx(channels["poa_direct"][0])
    assert shaded["poa_sky_diffuse"][0] > old["poa_sky_diffuse"][0]
    assert shaded["poa_global"][0] == pytest.approx(
        shaded["poa_direct"][0] + shaded["poa_sky_diffuse"][0] + channels["poa_ground_diffuse"][0]
    )


def test_iso_method_shades_circumsolar_with_the_beam_factor():
    channels = winter_noon()
    shaded = shade_irradiance(channels, np.array([60.0]), [(1.0, 60.0)])
    # G.4 at 60° solar height and a 60° overhang angle: 1 - 0.5 tan²60 < 0, so 0.
    assert shaded["poa_direct"][0] == 0
    assert shaded["poa_circumsolar"][0] == 0
    isotropic = channels["poa_sky_diffuse"] - channels["poa_circumsolar"] - channels["poa_horizon"]
    expected = channels["poa_horizon"] + isotropic / 3
    assert shaded["poa_sky_diffuse"][0] == pytest.approx(expected[0])
