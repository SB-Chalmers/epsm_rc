# File: test_core_readiness_parity.py
# Purpose: RC accepts what EnergyPlus accepts, apart from Core's documented exceptions.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-12-14

"""RC accepts what EnergyPlus accepts, apart from Core's documented exceptions."""

from importlib.resources import files

import pytest

parity = pytest.importorskip("epsm_core.parity")

from epsm_core import Weather, engine  # noqa: E402

from epsm_rc.engine import RCEngine  # noqa: E402


def test_rc_refuses_nothing_energyplus_accepts_beyond_documented_exceptions():
    weather = Weather.from_epw(files("epsm_rc").joinpath("data/epw/goteborg.epw"))
    gaps = parity.readiness_gaps(engine("energyplus"), RCEngine(), weather=weather)
    undocumented = [(gap.case, gap.message) for gap in gaps if gap.exception is None]
    assert not undocumented, (
        "RC refuses buildings EnergyPlus accepts; fix RC or document the case in "
        f"epsm_core.parity.READINESS_EXCEPTIONS: {undocumented}"
    )
