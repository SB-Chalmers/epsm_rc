# File: _deprecation.py
# Purpose: Deprecation warnings attributed to the caller outside epsm_rc.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-12-14

"""Deprecation warnings attributed to the caller outside epsm_rc.

Python shows a ``DeprecationWarning`` by default only when it is attributed to
``__main__``. Deprecated entry points that call each other inside the package
would otherwise hide the warning, so :func:`warn_deprecated` walks past every
frame in this package.
"""

from __future__ import annotations

import os
import sys
import warnings

_PACKAGE = os.path.dirname(os.path.abspath(__file__)) + os.sep
REMOVAL_VERSION = "0.15.0"


def warn_deprecated(message: str) -> None:
    """Emit ``message`` as a DeprecationWarning at the first caller outside epsm_rc.

    Parameters
    ----------
    message : str
        What is deprecated and what replaces it. The removal version is appended.
    """
    frame = sys._getframe(1)
    level = 2  # stacklevel 2 is the immediate caller of warn_deprecated
    while frame is not None and os.path.abspath(frame.f_code.co_filename).startswith(_PACKAGE):
        frame = frame.f_back
        level += 1
    warnings.warn(
        f"{message} It will be removed in epsm_rc {REMOVAL_VERSION}.",
        DeprecationWarning,
        stacklevel=level,
    )
