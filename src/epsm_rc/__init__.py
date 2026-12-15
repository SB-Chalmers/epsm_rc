# File: __init__.py
# Purpose: Deliberate public imports with lazy advanced and optional APIs.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-10-29

"""Hourly reduced thermal calculation from explicit physical or numerical inputs.

Notes
-----
Use ``epsm_core.engine("rc")``, an ``RCEngine``, to ``check`` and ``run`` a Core
Building. ``simulate_building`` and ``preflight`` are the functions behind it and
take explicit ``RCSettings``. ``Building5R1C`` and the named
standalone modules retain numerical experiments without Core. Advanced APIs load
only when requested; import performs no file access or model selection.

The numerical solver retains its DIBS (Dynamic ISO Building Simulator) attribution
and MIT terms in ``iso13790.py``. Radiation correlation notices remain packaged.

Examples
--------
>>> from epsm_rc import Building5R1C
>>> Building5R1C(floor_area_m2=100).floor_area_m2
100
"""

import logging as _stdlib_logging

from ._version import __version__ as __version__
from .iso13790 import Building5R1C

#: The short top level. Option enums are in ``epsm_rc.options``, the standalone
#: 5R1C helpers in ``epsm_rc.iso13790``, and solar, weather, TABULA and parametric
#: helpers in the modules of those names.
__all__ = [
    "RCEngine",
    "RCSettings",
    "simulate_building",
    "preflight",
    "output_capabilities",
    "PreparationCache",
    "Building5R1C",
    "EngineComparison",
    "prepare_engine_comparison",
]


# Platform integration imports Core only when explicitly requested.
def __getattr__(name):
    """Load advanced and optional public APIs only when explicitly requested."""
    from importlib import import_module

    modules = {
        "RCEngine": "engine",
        "PreparationCache": "preparation",
        "EngineComparison": "comparison",
        "prepare_engine_comparison": "comparison",
        "simulate_building": "platform",
        "preflight": "platform",
        "output_capabilities": "outputs",
        "RCSettings": "platform",
    }
    if name not in modules:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(f".{modules[name]}", __name__), name)
    globals()[name] = value
    return value


# A library emits no output until its host selects handlers.

_stdlib_logging.getLogger("epsm_rc").addHandler(_stdlib_logging.NullHandler())
