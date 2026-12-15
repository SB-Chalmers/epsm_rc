# File: conftest.py
# Purpose: Explicit coordinated Core reference inputs for RC integration regressions.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-10-29

"""Explicit coordinated Core reference inputs for RC integration regressions."""

from datetime import datetime, timedelta

import pytest


@pytest.fixture(autouse=True)
def _fresh_default_weather_cache():
    """Start each test without weather preparation shared from an earlier test.

    Several tests replace a weather or irradiance step to observe or stub it; a
    value cached by another test would hide that step from them.
    """
    try:
        from epsm_rc.platform import clear_default_weather_cache
    except ImportError:  # platform extras not installed
        yield
        return
    clear_default_weather_cache()
    yield
    clear_default_weather_cache()


@pytest.fixture
def reference_building():
    from epsm_core import Building

    return Building(preset="illustrative-reference")


@pytest.fixture(scope="session")
def synthetic_weather(tmp_path_factory):
    """Complete controlled EPW for software balances, not a climate validation input."""
    path = tmp_path_factory.mktemp("controlled-weather") / "synthetic.epw"
    headers = [
        "LOCATION,Unit test,Test,SWE,SYNTHETIC,000000,57,12,1,20",
        "DESIGN CONDITIONS,0",
        "TYPICAL/EXTREME PERIODS,0",
        "GROUND TEMPERATURES,0",
        "HOLIDAYS/DAYLIGHT SAVINGS,No,0,0,0",
        "COMMENTS 1,Controlled integration weather",
        "COMMENTS 2,Not measured weather",
        "DATA PERIODS,1,1,Data,Sunday,1/1,12/31",
    ]
    with path.open("w") as stream:
        stream.write("\n".join(headers) + "\n")
        for hour in range(8760):
            stamp = datetime(2023, 1, 1) + timedelta(hours=hour)
            row = ["0"] * 35
            row[:10] = [
                "2023",
                str(stamp.month),
                str(stamp.day),
                str(stamp.hour + 1),
                "60",
                "?",
                "10",
                "5",
                "70",
                "101325",
            ]
            row[12] = "300"
            row[20:22] = ["180", "2"]
            stream.write(",".join(row) + "\n")
    return path
