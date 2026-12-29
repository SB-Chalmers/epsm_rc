# File: ground_inputs.py
# Purpose: Resolve explicitly scoped ISO 13370 inputs from Core's physical snapshot.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-10-29

"""Resolve explicitly scoped ISO 13370 inputs from Core's physical snapshot.

Notes
-----
This adapter never changes an installed construction. Core's conductivity-based
bridge convention is applied to material resistance before the soil calculation;
nominal material storage remains the responsibility of the ordinary RC adapter.

Examples
--------
Example::

    from importlib.resources import files
    from epsm_core import Building, Weather
    from epsm_rc import RCSettings, simulate_building

    weather = Weather.from_epw(files("epsm_rc") / "data/epw/goteborg.epw")
    settings = RCSettings(
        airflow_policy="sensible_only_unlimited_supply",
        ground_policy="conductance_multiplier",
    )
    building = Building(preset="illustrative-reference")
    from dataclasses import replace

    iso = replace(
        settings,
        ground_policy="iso13370_periodic_approximation",
        iso13370_wall_thickness_m=0.3,
        iso13370_wall_thickness_source="assumed for the example",
    )
    result = simulate_building(building, weather=weather, settings=iso)
    result.diagnostics["ground_reduction"]["steady_conductance_w_k"]
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isclose, isfinite


@dataclass(frozen=True)
class ResolvedGroundInputs:
    kind: str
    area_m2: float
    exposed_perimeter_m: float
    wall_thickness_m: float
    floor_resistance_m2k_w: float
    soil_conductivity_w_mk: float
    soil_volumetric_heat_capacity_j_m3k: float
    basement_depth_m: float
    basement_wall_resistance_m2k_w: float | None
    report: dict
    slabs: tuple = ()
    share: float = 1.0
    floor_layers: tuple = ()
    far_field_width_m: float = 40.0
    deep_ground_depth_m: float = 40.0
    foundation_wall_layers: tuple | None = None
    foundation_wall_depth_below_slab_m: float = 0.0

    def slab_edge(self):
        """Return the edge loss of a slab on ground and how it was derived.

        Returns
        -------
        tuple of (float, dict)
            Conductance in W/K between the room and outdoor air through the
            slab edges (scaled by ``share``), and a report with the linear
            transmittance of each slab. A basement returns ``(0.0, {...})``:
            its walls are part of the ISO 13370 coefficients.
        """
        from .ground import ground_coefficients
        from .slab_edge import (
            FOUNDATION_WALL_CONDUCTIVITY_W_MK,
            FOUNDATION_WALL_WIDTH_M,
            slab_edge_psi_w_mk,
        )

        if self.basement_depth_m or not self.floor_layers:
            return 0.0, {
                "method": "not_applied",
                "reason": "basement walls are in the ISO 13370 terms",
            }
        inputs = self.coefficient_inputs()
        slabs = self.slabs or ((self.area_m2, self.exposed_perimeter_m),)
        rows, total = [], 0.0
        for area, perimeter in slabs:
            plain = ground_coefficients(
                **{**inputs, "area_m2": area, "exposed_perimeter_m": perimeter}
            )
            psi = slab_edge_psi_w_mk(
                plain.characteristic_dimension_m,
                plain.floor_u_w_m2k,
                self.floor_layers,
                self.soil_conductivity_w_mk,
                far_field_width_m=self.far_field_width_m,
                deep_ground_depth_m=self.deep_ground_depth_m,
                wall_layers=self.foundation_wall_layers,
                wall_depth_below_slab_m=self.foundation_wall_depth_below_slab_m,
            )
            total += psi * perimeter
            rows.append(
                {
                    "characteristic_dimension_m": plain.characteristic_dimension_m,
                    "exposed_perimeter_m": perimeter,
                    "psi_w_mk": psi,
                    "conductance_w_k": psi * perimeter,
                }
            )
        return total * self.share, {
            "method": "two_dimensional_steady_edge_iso10211",
            "slab_layers_room_side_down_m_w_mk": [list(layer) for layer in self.floor_layers],
            **self._foundation_wall_report(
                FOUNDATION_WALL_WIDTH_M, FOUNDATION_WALL_CONDUCTIVITY_W_MK
            ),
            "boundary": "outdoor air, hourly",
            "slabs": rows,
            "operating_zone_share": self.share,
            "conductance_w_k": total * self.share,
        }

    def edge_insulation(self):
        """Return the edge-insulation placement for ISO 13370 Table H.2, and how it was found.

        Returns
        -------
        tuple of (str, dict)
            ``"vertical"`` when a slab on ground has a declared foundation wall
            whose thermal resistance exceeds that of the soil it displaces
            (ISO 13370's additional edge-insulation resistance R' is positive),
            otherwise ``"none"``. Core declares no horizontal edge insulation,
            so ``"internal_horizontal"`` and ``"external_horizontal"`` do not
            arise. Insulation under the whole slab is all-over insulation, not
            edge insulation. A basement returns ``"none"``: Table H.2 does not
            separate basements by insulation.
        """
        if self.basement_depth_m or self.foundation_wall_layers is None:
            source = "basement" if self.basement_depth_m else "no foundation wall declared"
            return "none", {"placement": "none", "source": source}
        width = sum(thickness for thickness, _ in self.foundation_wall_layers)
        resistance = sum(t / conductivity for t, conductivity in self.foundation_wall_layers)
        additional = resistance - width / self.soil_conductivity_w_mk
        placement = "vertical" if additional > 0 else "none"
        return placement, {
            "placement": placement,
            "source": "Core FoundationSpec.footing_wall",
            "foundation_wall_resistance_m2k_w": resistance,
            "additional_resistance_m2k_w": additional,
            "rule": "vertical edge insulation when R' = R_wall - width / soil conductivity > 0",
        }

    def _foundation_wall_report(self, default_width, default_conductivity):
        if self.foundation_wall_layers is None:
            return {
                "foundation_wall_width_m": default_width,
                "foundation_wall_conductivity_w_mk": default_conductivity,
                "foundation_wall_depth_below_slab_m": self.foundation_wall_depth_below_slab_m,
                "foundation_wall_source": "EnergyPlus Kiva default wall; Core declares none",
            }
        return {
            "foundation_wall_width_m": sum(t for t, _ in self.foundation_wall_layers),
            "foundation_wall_layers_slab_side_out_m_w_mk": [
                list(layer) for layer in self.foundation_wall_layers
            ],
            "foundation_wall_depth_below_slab_m": self.foundation_wall_depth_below_slab_m,
            "foundation_wall_source": "Core FoundationSpec.footing_wall, as given to Kiva",
        }

    def coefficients(self):
        """Return ISO 13370 coefficients, summed over separate slabs when there are several.

        Returns
        -------
        GroundCoefficients
            One slab's coefficients, or the sum over ``slabs`` (area m², exposed
            perimeter m), each slab keeping its own characteristic dimension.
            When ``share`` is below one, the conductances, area and perimeter
            are scaled by it: the part of the slab inside one operating zone.
        """
        from dataclasses import replace

        from .ground import combine_ground_coefficients, ground_coefficients

        inputs = self.coefficient_inputs()
        if len(self.slabs) <= 1:
            whole = ground_coefficients(**inputs)
        else:
            whole = combine_ground_coefficients(
                [
                    ground_coefficients(
                        **{**inputs, "area_m2": area, "exposed_perimeter_m": perimeter}
                    )
                    for area, perimeter in self.slabs
                ]
            )
        if self.share == 1.0:
            return whole
        scaled = (
            "steady_conductance_w_k",
            "periodic_internal_w_k",
            "periodic_external_w_k",
            "area_m2",
            "exposed_perimeter_m",
            "junction_conductance_w_k",
        )
        return replace(whole, **{name: getattr(whole, name) * self.share for name in scaled})

    def coefficient_inputs(self):
        """Return independent keyword inputs for ``ground.ground_coefficients``."""
        return {
            name: getattr(self, name)
            for name in (
                "area_m2",
                "exposed_perimeter_m",
                "wall_thickness_m",
                "floor_resistance_m2k_w",
                "soil_conductivity_w_mk",
                "soil_volumetric_heat_capacity_j_m3k",
                "basement_depth_m",
                "basement_wall_resistance_m2k_w",
            )
        }


def _resistance(element, uplift):
    from epsm_core.building_adapter import thermal_construction
    from epsm_core.constructions import bridge_equivalent

    nominal = thermal_construction(element.construction)
    applied = bridge_equivalent(nominal, uplift)

    def layer_r(assembly):
        return sum(
            layer.thickness_m / layer.material.conductivity_w_mk for layer in assembly.layers
        )

    original_r, equivalent_r = layer_r(nominal), layer_r(applied)
    return equivalent_r, {
        "physical_element_id": element.identifier,
        "area_m2": element.area_m2,
        "nominal_layer_resistance_m2k_w": original_r,
        "equivalent_layer_resistance_m2k_w": equivalent_r,
        "construction_surface_resistance_m2k_w": nominal.surface_resistance_m2k_w,
        "nominal_reporting_u_w_m2k": nominal.u_value_w_m2k,
        "equivalent_reporting_u_w_m2k": applied.u_value_w_m2k,
        "thermal_bridge_uplift_fraction": uplift,
        "method": "Core bridge_equivalent before soil calculation; nominal storage retained",
    }


def _layers_room_side_down(element):
    """Material layers of a ground floor as ``(thickness m, conductivity W/(m·K))``."""
    from epsm_core.building_adapter import thermal_construction

    layers = thermal_construction(element.construction).layers
    # Core lists a construction from its outside layer, here the soil side.
    return tuple(
        (layer.thickness_m, layer.material.conductivity_w_mk) for layer in reversed(layers)
    )


def _wall_layers_slab_side_out(construction):
    """Layers of a declared foundation wall as ``(thickness m, conductivity W/(m·K))``."""
    # Core, like Kiva, lists the wall from its outside (soil) layer in.
    return tuple(
        (layer.thickness_m, layer.material.conductivity_w_mk)
        for layer in reversed(construction.layers)
    )


def _uniform_resistance(elements, uplift, label):
    values = [_resistance(element, uplift) for element in elements]
    reference = values[0][0]
    if any(not isclose(value, reference, rel_tol=1e-9, abs_tol=1e-12) for value, _ in values):
        raise ValueError(f"ISO13370 currently requires uniform {label} material resistance")
    return reference, [report for _, report in values]


def _floor_polygon(face):
    from shapely.geometry import Polygon

    return Polygon([(point[0], point[1]) for point in face["vertices"]])


SNAP_TOLERANCE_M = 0.02
"""Gap (m) below which the ground floors of two building parts count as touching."""

MINIMUM_JOINED_EDGE_M = 0.1
"""Edge length (m) two parts must run side by side, within the snap, to join one slab."""


def _closed(polygons, tolerance):
    """Union of polygons with gaps narrower than ``2 * tolerance`` closed (mitred buffers)."""
    from shapely.ops import unary_union

    grown = unary_union([polygon.buffer(tolerance, join_style="mitre") for polygon in polygons])
    return grown.buffer(-tolerance, join_style="mitre")


def _multipart_slabs(part_floors, tolerance=SNAP_TOLERANCE_M, joined=MINIMUM_JOINED_EDGE_M):
    """Group coplanar part floors into slabs and measure each slab's outer edge.

    Parameters
    ----------
    part_floors : list of shapely.geometry.Polygon
        One ground floor per building part, in local metres.
    tolerance : float
        Snap distance. Footprints traced separately rarely share an edge exactly:
        neighbours are often apart by floating-point noise up to about a
        centimetre, or meet at one corner while their walls diverge slightly.
    joined : float
        Two parts join when either one has at least this much boundary within
        ``tolerance`` of the other. Parts that meet only at a corner do not.

    Returns
    -------
    tuple of (float, float, int)
        Per slab: exact floor area (m²), outer perimeter (m) of the snapped union,
        and the number of parts. Area is the parts' own area, not the snapped
        shape's, so closing a hairline gap adds no floor.

    Notes
    -----
    ISO 13370 characterises a floor by B' = A / (0.5 P) of the whole slab, so
    the edges joined parts share are not exposed perimeter. Separate slabs keep
    their own B' and their coefficients are summed, which is exact for the
    monthly method because its heat flows are linear in the coefficients.
    """
    count = len(part_floors)
    for floor in part_floors:
        if floor.geom_type != "Polygon":
            raise ValueError("ISO13370 building part floor cannot contain disconnected pieces")
        if floor.interiors:
            raise ValueError("ISO13370 foundation floor cannot contain holes")
    group = list(range(count))

    def root(index):
        while group[index] != index:
            group[index] = group[group[index]]
            index = group[index]
        return index

    for i in range(count):
        for j in range(i + 1, count):
            a, b = part_floors[i], part_floors[j]
            if a.distance(b) > tolerance:
                continue
            side_by_side = max(
                a.boundary.intersection(b.buffer(tolerance)).length,
                b.boundary.intersection(a.buffer(tolerance)).length,
            )
            if side_by_side >= joined:
                group[root(i)] = root(j)
    members = {}
    for index in range(count):
        members.setdefault(root(index), []).append(part_floors[index])
    slabs = []
    for floors in members.values():
        if len(floors) == 1:
            slabs.append((floors[0].area, floors[0].exterior.length, 1))
            continue
        shape = _closed(floors, tolerance)
        if shape.geom_type != "Polygon":
            raise ValueError("ISO13370 joined building parts do not form one slab")
        if shape.interiors:
            raise ValueError("ISO13370 foundation floor cannot contain holes")
        slabs.append((sum(floor.area for floor in floors), shape.exterior.length, len(floors)))
    return tuple(slabs)


def resolve_ground_inputs(building, spec, resolved, settings, *, domain=None):
    """Resolve one slab or basement, or None for a domain without soil.

    Supported foundations have coplanar floors without holes and uniform
    floor/buried-wall material resistances. With several building parts, parts
    whose floors run side by side within ``SNAP_TOLERANCE_M`` form one slab whose
    exposed perimeter excludes the edges they share; parts that do not (apart,
    or meeting only at a corner) are separate slabs whose coefficients are summed.
    A basement must belong to a single building part; an unconditioned one is
    resolved for its own zone (``domain.unconditioned``) with the same geometry. A
    declared foundation wall and its depth below the slab enter the slab-edge
    loss of a slab on ground. Footing blocks, nonzero plinths, declared walls
    under a basement and groundwater assumptions are rejected rather than silently
    discarded. Required wall width and its source are independent of Core's
    footing-block width field.

    A party wall is an adiabatic contact above grade. It leaves the exposed
    perimeter and the buried walls as they are, the same as Core's Kiva
    foundation, because nothing is known about the soil below the neighbour. Use
    ``FoundationSpec.exposed_perimeter_fraction`` to leave out a slab edge along a
    heated neighbour.
    """
    selected = (
        domain.elements if domain is not None and hasattr(domain, "elements") else building.elements
    )
    ground = tuple(
        element
        for element in selected
        if element.boundary == "Ground" and hasattr(element.construction, "components")
    )
    if not ground:
        return None
    # An operating zone may hold only part of a slab. ISO 13370 characterises the
    # whole slab, so resolve the whole elements and give the zone its floor-area share.
    whole = {element.identifier: element for element in building.elements}
    floor_roles = {"GROUND_FLOOR", "BASEMENT_FLOOR"}
    own_floor_area = sum(e.area_m2 for e in ground if e.role.value in floor_roles)
    ground = tuple(whole[element.identifier] for element in ground)
    whole_floor_area = sum(e.area_m2 for e in ground if e.role.value in floor_roles)
    share = own_floor_area / whole_floor_area if whole_floor_area else 1.0

    foundation = spec.envelope.foundation
    if foundation.method != "kiva" or spec.envelope.ground_temperature is not None:
        raise ValueError(
            "ISO13370 ground policy cannot combine with prescribed ground temperatures"
        )
    if getattr(settings, "monthly_ground_temperatures_c", None) is not None:
        raise ValueError("ISO13370 ground policy cannot add a second monthly soil boundary")
    width = getattr(settings, "iso13370_wall_thickness_m", None)
    source = getattr(settings, "iso13370_wall_thickness_source", None)
    if width is None or not isfinite(width) or width <= 0:
        raise ValueError("ISO13370 requires explicit positive iso13370_wall_thickness_m")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("ISO13370 requires an explicit iso13370_wall_thickness_source")
    unheated = bool(getattr(domain, "unconditioned", False))
    if spec.geometry.basement_depth_m and not spec.geometry.basement_conditioned and not unheated:
        raise ValueError("ISO13370 resolves an unconditioned basement only as its own zone")
    if foundation.footing_material is not None:
        raise ValueError("ISO13370 explicit footing blocks are not yet supported")
    if foundation.wall_height_above_grade_m:
        raise ValueError("ISO13370 nonzero foundation plinth is not supported")
    if spec.geometry.basement_depth_m and (
        foundation.footing_wall is not None or foundation.wall_depth_below_slab_m
    ):
        raise ValueError("ISO13370 declared foundation walls are supported for slab-on-ground only")
    if foundation.deep_ground_boundary != "ZeroFlux":
        raise ValueError("ISO13370 flowing/deep groundwater treatment is not supported")

    floors = tuple(
        element for element in ground if element.role.value in {"GROUND_FLOOR", "BASEMENT_FLOOR"}
    )
    walls = tuple(element for element in ground if element.role.value == "BASEMENT_WALL")
    if not floors or len(floors) + len(walls) != len(ground):
        raise ValueError("ISO13370 requires explicit physical soil-contact floor/wall ownership")
    ids = {element.identifier for element in floors}
    faces = [
        face
        for face in resolved.surfaces
        if face["kind"] == "Floor"
        and face["boundary"] == "Ground"
        and face["physical_element_id"] in ids
    ]
    if not faces:
        raise ValueError("ISO13370 soil floor is absent from resolved Core geometry")
    parts = len(spec.geometry.parts)
    if parts > 1 and spec.geometry.basement_depth_m:
        raise ValueError("ISO13370 heated basements are supported under one building part only")
    heights = {round(point[2], 8) for face in faces for point in face["vertices"]}
    if len(heights) != 1:
        raise ValueError("ISO13370 ground floor must be coplanar")

    from shapely.geometry import shape
    from shapely.ops import unary_union

    pieces = [_floor_polygon(face) for face in faces]
    union = unary_union(pieces)
    if not isclose(union.area, sum(piece.area for piece in pieces), rel_tol=1e-9, abs_tol=1e-7):
        raise ValueError("ISO13370 resolved foundation floors overlap")
    area = union.area
    if not isclose(area, sum(element.area_m2 for element in floors), rel_tol=1e-9, abs_tol=1e-6):
        raise ValueError("ISO13370 physical/resolved foundation floor areas disagree")
    if parts == 1:
        if union.geom_type != "Polygon":
            raise ValueError("ISO13370 foundation floor cannot contain disconnected pieces")
        if union.interiors:
            raise ValueError("ISO13370 foundation floor cannot contain holes")
        footprints = [shape(footprint) for footprint in resolved.geometry["local_footprints"]]
        exterior = unary_union(footprints).boundary
        # Match Core Kiva's resolved exterior, without treating zone partitions as exposure.
        geometric_perimeter = min(exterior.intersection(union.buffer(1e-8)).length, union.length)
        slabs = ((area, geometric_perimeter, 1),)
    else:
        by_element = {}
        for face, piece in zip(faces, pieces):
            by_element.setdefault(face["physical_element_id"], []).append(piece)
        part_floors = [unary_union(group) for group in by_element.values()]
        slabs = _multipart_slabs(part_floors)
        geometric_perimeter = sum(perimeter for _, perimeter, _ in slabs)
    perimeter = geometric_perimeter * foundation.exposed_perimeter_fraction
    if not isfinite(perimeter) or perimeter <= 0:
        raise ValueError("ISO13370 requires a positive exposed foundation perimeter")
    slab_report = [
        {
            "building_parts": count,
            "area_m2": slab_area,
            "geometric_exterior_perimeter_m": slab_perimeter,
            "exposed_perimeter_m": slab_perimeter * foundation.exposed_perimeter_fraction,
        }
        for slab_area, slab_perimeter, count in slabs
    ]
    # Basement walls may stand above grade (Core's basement_wall_above_grade_m):
    # only the part below grade is in soil, and that depth enters ISO 13370.
    above_grade = float(getattr(spec.geometry, "basement_wall_above_grade_m", 0.0) or 0.0)
    grade = -above_grade
    depth = max(0.0, grade - next(iter(heights)))
    expected_depth = (
        spec.geometry.basement_depth_m - above_grade
        if spec.geometry.basement_conditioned or unheated
        else 0.0
    )
    if not isclose(depth, expected_depth, abs_tol=1e-7):
        raise ValueError("ISO13370 resolved ground depth differs from declared basement depth")

    from epsm_core.bridges import thermal_bridge_uplifts

    uplifts = thermal_bridge_uplifts(spec)
    floor_r, floor_reports = _uniform_resistance(floors, uplifts["ground"], "slab")
    wall_r, wall_reports = None, []
    if depth:
        if not walls or not isclose(foundation.exposed_perimeter_fraction, 1.0, abs_tol=1e-12):
            raise ValueError("ISO13370 currently requires a fully exposed basement")
        wall_ids = {element.identifier for element in walls}
        wall_faces = [
            face
            for face in resolved.surfaces
            if face["kind"] == "Wall"
            and face["boundary"] == "Ground"
            and face["physical_element_id"] in wall_ids
        ]
        if not wall_faces or any(
            not isclose(min(point[2] for point in face["vertices"]), grade - depth, abs_tol=1e-7)
            or not isclose(max(point[2] for point in face["vertices"]), grade, abs_tol=1e-7)
            for face in wall_faces
        ):
            raise ValueError("ISO13370 requires uniform full-depth heated-basement walls")
        wall_area = sum(element.area_m2 for element in walls)
        if not isclose(wall_area, geometric_perimeter * depth, rel_tol=1e-8, abs_tol=1e-5):
            raise ValueError("ISO13370 partly buried/nonuniform basement walls are not supported")
        wall_r, wall_reports = _uniform_resistance(walls, uplifts["basement_wall"], "basement wall")
    elif walls:
        raise ValueError("ISO13370 slab-on-ground cannot include buried wall elements")

    report = {
        "source": "Core resolved physical ground geometry and nominal material assemblies",
        "kind": (
            "unheated_basement"
            if depth and unheated
            else "heated_basement"
            if depth
            else "slab_on_ground"
        ),
        "operating_zone_share": share,
        "share_treatment": "Coefficients of the whole slab scaled by this zone's floor-area share",
        "building_parts": parts,
        "part_treatment": (
            "Parts side by side within the snap tolerance form one slab whose shared "
            "edges are not exposed; other parts are separate slabs with summed coefficients"
        ),
        "snap_tolerance_m": SNAP_TOLERANCE_M,
        "slabs": slab_report,
        "foundation_method_requested": foundation.method,
        "floor_area_m2": area,
        "geometric_exterior_perimeter_m": geometric_perimeter,
        "exposed_perimeter_fraction": foundation.exposed_perimeter_fraction,
        "exposed_perimeter_m": perimeter,
        "characteristic_dimension_m": area / (0.5 * perimeter),
        "basement_depth_m": depth,
        "buried_wall_area_m2": sum(element.area_m2 for element in walls),
        "wall_thickness_m": width,
        "wall_thickness_source": source,
        "wall_width_not_inferred_from": "footing_width_m or above-grade facade retrofit layers",
        "floor_material_resistances": floor_reports,
        "basement_wall_material_resistances": wall_reports,
        "bridge_treatment": "Core equivalent material resistance applied once before soil; no final ground-H uplift",
        "storage_treatment": "Nominal installed material storage retained by ordinary RC preparation",
        "junction_psi_w_mk": 0.0,
        "junction_scope": "Slab-edge loss is a separate conductance to outdoor air (slab_edge), not part of these coefficients",
        "dimension_scope": "Core resolved metric floor/exterior footprint dimensions; explicit wall thickness supplied independently",
        "ground_boundary_scope": "ISO soil reduction/periodic approximation; no independent prescribed slab-outside temperature",
        "foundation_wall_treatment": (
            "Declared foundation wall (layers, depth below slab) is in the two-dimensional "
            "slab-edge loss, not in these coefficients"
        ),
        "kiva_details_not_reproduced": [
            "Finite deep/far-field boundaries and multidimensional local surface exchange",
            "Concave-footprint boundary-layer adjustment and declared footing blocks",
        ],
    }
    if spec.geometry.party_walls:
        report["party_wall_treatment"] = (
            "Party walls are adiabatic above grade; the foundation keeps its whole "
            "exposed perimeter, as in Core's Kiva foundation"
        )
    if above_grade:
        report["basement_wall_above_grade_m"] = above_grade
        report["above_grade_wall_treatment"] = (
            "Basement wall above grade is an ordinary wall to outdoor air, outside ISO 13370"
        )
    return ResolvedGroundInputs(
        report["kind"],
        area,
        perimeter,
        float(width),
        floor_r,
        foundation.soil_conductivity_w_mk,
        foundation.soil_density_kg_m3 * foundation.soil_specific_heat_j_kgk,
        depth,
        wall_r,
        report,
        tuple((slab["area_m2"], slab["exposed_perimeter_m"]) for slab in slab_report),
        share,
        _layers_room_side_down(floors[0]),
        foundation.far_field_width_m,
        foundation.deep_ground_depth_m,
        (
            _wall_layers_slab_side_out(foundation.footing_wall)
            if foundation.footing_wall is not None
            else None
        ),
        foundation.wall_depth_below_slab_m,
    )
