# File: topology.py
# Purpose: Group Core's resolved zones into the zones of the ISO 52016-1 network.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-12-14

"""Group Core's resolved zones into the zones of the ISO 52016-1 network.

EnergyPlus runs every resolved zone with its own operation. RC keeps one
network zone per distinct operation instead: conditioned zones with the same
use and airflow form one operating zone, and each unconditioned above-grade
building part is a free-floating zone. Cold attics and unconditioned basements
keep their own modules (``attic``, ``basement``).

Notes
-----
Core's resolved surfaces say which zone each face of a physical element is in.
An element whose faces lie in several operating zones is divided by area. A
face between two operating zones becomes one element with a surface node in
each (:class:`ZoneLink`).

The common case, one operating zone above grade with or without a separately
controlled conditioned basement, is not handled here: :func:`select_topology`
returns ``None`` and the existing single-zone and main/basement paths run.

Examples
--------
Example::

    building.zone_uses = (
        ZoneUseSpec(zone_name="main_main_0", use=shop_use, source="..."),
    )
    result = simulate_building(building, weather=weather, settings=settings)
    result.hourly["main_1_indoor_temperature_c"]
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from math import isclose

from ._forcing import DomainSelection


@dataclass(frozen=True)
class ZoneLink:
    """One construction between two operating zones.

    ``zone`` holds the inner surface node and ``adjacent`` the outer one;
    both index the topology's domains. ``element_id`` names the physical
    element, or is ``None`` for a partition Core describes only by
    ``construction`` (a resolved-surface construction record). With neither,
    the link is an air boundary: Core's partition between a perimeter and a
    core zone, which has no material.
    """

    zone: int
    adjacent: int
    area_m2: float
    direction: str
    adjacent_direction: str
    element_id: str | None
    construction: dict | None


@dataclass(frozen=True)
class Topology:
    """Operating zones of one building, the links between them and a report."""

    domains: tuple
    links: tuple
    report: dict


def _plain(value):
    """Core's read-only records are mapping proxies and tuples; JSON needs dicts and lists."""
    if isinstance(value, tuple):
        return list(value)
    return dict(value)


def _signature(zone):
    # Core's resolved schema 2 gives each distinct use a content ID, so equal IDs
    # mean equal uses and the hourly schedules need not be encoded again.
    use = zone["operation_id"] if "operation_id" in zone else zone["operation"]
    return json.dumps([use, zone["airflow"]], sort_keys=True, default=_plain)


def _groups(resolved):
    """Ordered ``(kind, conditioned, zone names)`` groups; attics and cold basements excluded.

    Conditioned groups come first, each kind and group in the order of its first zone name.
    """
    groups = {}
    for name in sorted(resolved.zones):
        zone = resolved.zones[name]
        kind = zone.get("physical_zone_kind")
        if zone["conditioned"]:
            # A conditioned attic is a heated room: part of the main space.
            kind = "main" if kind == "attic" else kind
            key = (kind, True, _signature(zone))
        elif kind == "main":
            key = ("unconditioned", False, json.dumps(list(zone["part_ids"])))
        else:
            continue
        groups.setdefault(key, []).append(name)
    ordered = sorted(groups.items(), key=lambda item: not item[0][1])
    return [(key[0], key[1], tuple(names)) for key, names in ordered]


def is_simple(resolved):
    """Whether the single-zone or main/conditioned-basement path covers the building."""
    groups = _groups(resolved)
    kinds = [kind for kind, _, _ in groups]
    return all(conditioned for _, conditioned, _ in groups) and kinds in (
        ["main"],
        ["basement", "main"],
        ["main", "basement"],
    )


def _names(groups, resolved):
    counts = {}
    for kind, _, _ in groups:
        counts[kind] = counts.get(kind, 0) + 1
    seen, names = {}, []
    for kind, conditioned, zones in groups:
        if not conditioned:
            names.append("unconditioned_" + "_".join(resolved.zones[zones[0]]["part_ids"]))
        elif counts[kind] == 1:
            names.append(kind)
        else:
            seen[kind] = seen.get(kind, 0) + 1
            names.append(f"{kind}_{seen[kind]}")
    return names


def select_topology(building, spec, resolved, settings):
    """Return the operating zones of a building, or ``None`` for the simple cases.

    Parameters
    ----------
    building : epsm_core.Building
        Physical elements and constructions.
    spec : epsm_core.specs.BuildingSpec
        Resolved inputs of the same building.
    resolved : epsm_core.resolved.ResolvedBuildingInput
        Core's zones, surfaces, openings and internal mass.
    settings : RCSettings
        Reduction policies; the thermal model must be ISO 52016-1.

    Returns
    -------
    Topology or None
        ``None`` when one operating zone above grade (with or without a
        conditioned basement of one operation) describes the building.

    Raises
    ------
    ValueError
        The building needs several operating zones and the thermal model is 5R1C.
    """
    from epsm_core.specs import AirflowSpec, UseSpec

    if is_simple(resolved):
        return None
    if getattr(settings.thermal_model, "value", settings.thermal_model) != "iso52016_1":
        raise ValueError(
            "Separately operated zones and unconditioned building parts are zones of their "
            "own and need thermal_model='iso52016_1'"
        )
    groups = _groups(resolved)
    names = _names(groups, resolved)
    group_of = {zone: index for index, (_, _, zones) in enumerate(groups) for zone in zones}
    elements = {element.identifier: element for element in building.elements}
    faces = {face["name"]: face for face in resolved.surfaces}
    openings = {}
    for opening in resolved.openings:
        openings.setdefault(opening["parent"], []).append(opening)
    shares = [{} for _ in groups]
    attic_area = [0.0 for _ in groups]
    links = {}

    def own(index, identifier, area):
        if identifier in elements and area > 0:
            shares[index][identifier] = shares[index].get(identifier, 0.0) + area

    for face in resolved.surfaces:
        index = group_of.get(face["zone"])
        if index is None:
            continue
        identifier = face["physical_element_id"]
        for opening in openings.get(face["name"], ()):
            own(index, opening["physical_element_id"], opening["area_m2"])
        if face["boundary"] != "Surface":
            own(index, identifier, face["net_area_m2"])
            continue
        other = faces[face["adjacent"]]
        neighbour = group_of.get(other["zone"])
        if neighbour is None:
            # Attic or unconditioned basement beyond: the element stays here and the
            # network joins it to that zone.
            own(index, identifier, face["net_area_m2"])
            if resolved.zones[other["zone"]].get("physical_zone_kind") == "attic":
                attic_area[index] += face["net_area_m2"]
            continue
        if face["name"] > face["adjacent"]:
            continue  # each pair of faces once
        if neighbour == index:
            own(index, identifier, face["net_area_m2"])
            continue
        if face["kind"] == "Wall":
            inner, outer, directions = index, neighbour, ("horizontal", "horizontal")
        else:
            # The zone above holds the inner node, as for the floor over a basement.
            upper = index if face["kind"] == "Floor" else neighbour
            inner, outer = upper, neighbour if upper == index else index
            directions = ("downwards", "downwards")
        key = (inner, outer, identifier, None if identifier in elements else face["name"])
        previous = links.get(key)
        links[key] = ZoneLink(
            inner,
            outer,
            face["net_area_m2"] + (previous.area_m2 if previous else 0.0),
            *directions,
            identifier if identifier in elements else None,
            None if identifier in elements else face["construction"],
        )
    for item in resolved.internal_mass:
        index = group_of.get(item["zone"])
        if index is not None:
            own(index, item["physical_element_id"], item["area_m2"])
    host = max(range(len(groups)), key=lambda index: (attic_area[index], -index))
    domains = []
    for index, ((_, conditioned, zones), name) in enumerate(zip(groups, names)):
        members = [resolved.zones[zone] for zone in zones]
        owned = tuple(
            element
            if isclose(share, element.area_m2, rel_tol=1e-9, abs_tol=1e-9)
            else replace(element, area_m2=share)
            for element in building.elements
            if (share := shares[index].get(element.identifier))
        )
        if not owned:
            raise ValueError(f"Operating zone {name!r} has no physical elements")
        area = sum(zone["floor_area_m2"] for zone in members)
        domains.append(
            DomainSelection(
                name,
                area,
                sum(zone["volume_m3"] for zone in members),
                sum(zone["load_reference_area_m2"] for zone in members) if conditioned else area,
                UseSpec.model_validate(members[0]["operation"]) if conditioned else spec.use,
                AirflowSpec.model_validate(members[0]["airflow"]) if conditioned else spec.airflow,
                owned,
                {},
                conditioned=conditioned,
                hosts_attic=index == host,
                zones=zones,
            )
        )
    ordered = tuple(links[key] for key in sorted(links, key=str))
    report = {
        "method": "iso52016_1_operating_zones",
        "domains": [
            {"name": domain.name, "conditioned": domain.conditioned, "zones": list(domain.zones)}
            for domain in domains
        ],
        "links": [
            {
                "between": [domains[link.zone].name, domains[link.adjacent].name],
                "area_m2": link.area_m2,
                "physical_element_id": link.element_id,
            }
            for link in ordered
        ],
    }
    return Topology(tuple(domains), ordered, report)
