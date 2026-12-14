# File: test_settings_messages.py
# Purpose: Settings and public-call errors name the field, the value and how to fix it.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-10-29

"""Settings and public-call errors name the field, the value and how to fix it."""

import pytest

from epsm_rc import RCSettings
from epsm_rc._validation import choice, finite, fraction


@pytest.mark.parametrize(
    ("field", "value", "valid"),
    [
        ("thermal_model", "5r1c", "'iso13790_5r1c'"),
        ("ground_policy", "kiva", "'iso13370_periodic_approximation'"),
        ("window_optics", "dynamic", "'angular'"),
        ("heat_recovery", "sometimes", "'when_beneficial'"),
        ("cold_attic_policy", "buffer", "'quasi_steady_buffer'"),
        ("context_shading_method", "horizon", "'iso13790_hourly_horizon'"),
        ("solar_time", "noon", "'midpoint'"),
    ],
)
def test_unknown_policy_lists_the_received_value_and_valid_options(field, value, valid):
    with pytest.raises(ValueError, match=f"Unknown {field} '{value}'; choose one of .*{valid}"):
        RCSettings(**{field: value})


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("effective_mass_depth_m", "0.1", "effective_mass_depth_m must be a real number, not str"),
        ("effective_mass_depth_m", True, "must be a real number, not bool"),
        ("horizon_azimuth_step_deg", 45, "between 1 and 30, not 45"),
        ("wall_sky_view_factor", 2, "wall_sky_view_factor must be a finite fraction"),
        ("surface_air_coefficient_w_m2_k", 0, "must be finite and positive, not 0"),
    ],
)
def test_numeric_settings_reject_nonnumbers_and_out_of_range_values(field, value, message):
    with pytest.raises(ValueError, match=message):
        RCSettings(**{field: value})


def test_repr_shows_the_required_explicit_choices():
    settings = RCSettings(
        airflow_policy="sensible_only_unlimited_supply",
        ground_policy="conductance_multiplier",
    )
    assert repr(settings) == (
        "RCSettings(model='iso52016_1', airflow='sensible_only_unlimited_supply', "
        "ground='conductance_multiplier', optics='angular', heat_recovery='when_beneficial')"
    )


def test_requirement_errors_keep_the_policy_and_point_to_preflight():
    pytest.importorskip("epsm_core")
    from importlib.resources import files

    from epsm_core import Building, Weather

    from epsm_rc import simulate_building

    weather = Weather.from_epw(files("epsm_rc").joinpath("data/epw/goteborg.epw"))
    with pytest.raises(ValueError) as error:
        simulate_building(
            Building(preset="illustrative-reference"),
            weather=weather,
            settings=RCSettings(),
        )
    message = str(error.value)
    assert "RCSettings(airflow_policy='sensible_only_unlimited_supply')" in message
    assert "epsm_rc.preflight(" in message


def test_wrapped_public_call_names_itself_on_bad_arguments():
    from epsm_rc import simulate_building

    with pytest.raises(TypeError, match=r"simulate_building\(\): got an unexpected keyword"):
        simulate_building(None, weather=None, setings={})


def test_removed_idf_exports_are_gone():
    import epsm_rc
    from epsm_rc import parametric

    for name in ("generate_idf", "generate_polygon_idf"):
        assert not hasattr(parametric, name)
    with pytest.raises(AttributeError):
        epsm_rc.generate_idf  # noqa: B018


def test_validation_helpers_return_normalised_values():
    assert finite("x", 2, positive=True) == 2.0
    assert fraction("x", 0) == 0.0
    assert choice("mode", "a", {"a", "b"}) == "a"
    with pytest.raises(ValueError, match="must be finite, not inf"):
        finite("x", float("inf"))


def test_swedish_presets_warn_at_the_caller_and_name_the_data_route():
    from epsm_rc import create_swedish_apartment, create_swedish_villa

    for factory in (create_swedish_villa, create_swedish_apartment):
        with pytest.warns(DeprecationWarning, match="reduced_order_inputs.*0.15.0") as record:
            factory()
        assert record[0].filename == __file__


def test_building_geometry_warns_at_the_caller_and_names_core():
    pytest.importorskip("epsm_core")
    from epsm_rc import BuildingGeometry

    with pytest.warns(DeprecationWarning, match="GeometrySpec.from_footprint.*0.15.0") as record:
        BuildingGeometry.from_rectangle(20, 10, num_floors=2, floor_height=3)
    assert record[0].filename == __file__


def test_footprint_importer_warns_and_names_core_gis():
    pytest.importorskip("epsm_core")
    pytest.importorskip("pyproj")
    from epsm_rc import FootprintImporter

    polygon = {
        "type": "Feature",
        "properties": {},
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[0, 0], [10, 0], [10, 5], [0, 5], [0, 0]]],
        },
    }
    with pytest.warns(DeprecationWarning, match="epsm_core.gis.footprint_from_geojson") as record:
        FootprintImporter.from_geojson(polygon, num_floors=1, floor_height=3, crs="EPSG:3006")
    assert any(item.filename == __file__ for item in record)
