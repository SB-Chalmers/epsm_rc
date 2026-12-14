#!/usr/bin/env python3
# File: 10_osm_neighbourhood_simulation.py
# Purpose: Demo: simulate OpenStreetMap footprints as Core Buildings with RC.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-10-29
# Modified:
#   2026-12-14 - Read footprints with epsm_core.gis and run Core Buildings.

"""Simulate a few OpenStreetMap footprints as Core Buildings with RC.

The footprints come from ``epsm_core.gis.footprint_from_osm`` (one Overpass
request per building). Each footprint replaces the geometry of Core's
``illustrative-reference`` Building, whose constructions, glazing, HVAC and
operation are illustrative assumptions, not evidence about these buildings.
RC then runs each Building with explicit settings and the bundled Göteborg EPW.

For sourced constructions by archetype, use epsm_data's catalogue instead of the
preset; for a neighbourhood with shading between buildings, add the others as
``ContextSpec`` buildings.

Run with ``epsm_rc[platform,gis]`` installed (Core's ``gis`` extra brings pyproj).
It needs network access to the Overpass API and writes nothing.
"""

from __future__ import annotations

import time
from importlib.resources import files

from epsm_core import Building, Weather
from epsm_core.gis import footprint_from_osm

from epsm_rc import PreparationCache, RCSettings, simulate_building

# A small neighbourhood in Gothenburg (Majorna). ``storeys`` is an explicit
# illustrative assumption used when OSM has no building:levels tag.
BUILDINGS = [
    {"way_id": 90851303, "storeys": 3, "label": "A"},
    {"way_id": 90851304, "storeys": 3, "label": "B"},
    {"way_id": 90851305, "storeys": 2, "label": "C"},
]
STOREY_HEIGHT_M = 2.7


def main() -> None:
    weather = Weather.from_epw(files("epsm_rc").joinpath("data/epw/goteborg.epw"))
    settings = RCSettings(
        airflow_policy="sensible_only_unlimited_supply",
        ground_policy="conductance_multiplier",
    )
    cache = PreparationCache()
    print(f"{'':3}{'way':>10}{'floor area m²':>15}{'heating kWh/m²':>16}")
    for index, entry in enumerate(BUILDINGS):
        if index:
            time.sleep(2)  # Be polite to the public Overpass API.
        footprint = footprint_from_osm(way_id=entry["way_id"], target_crs="EPSG:3006")
        geometry = footprint.geometry(storeys=entry["storeys"], storey_height_m=STOREY_HEIGHT_M)
        building = Building(preset="illustrative-reference")
        building.geometry = geometry
        result = simulate_building(
            building, weather=weather, settings=settings, preparation_cache=cache
        )
        area = geometry.conditioned_floor_area_m2
        heating = result.scalars["space_heating_demand_kwh"] / area
        print(f"{entry['label']:3}{entry['way_id']:>10}{area:>15.0f}{heating:>16.1f}")


if __name__ == "__main__":
    main()
