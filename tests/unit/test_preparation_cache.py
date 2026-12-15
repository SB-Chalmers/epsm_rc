# File: test_preparation_cache.py
# Purpose: Preparation reuse must never reuse a thermal state or conceal input edits.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-10-29

"""Preparation reuse must never reuse a thermal state or conceal input edits."""

from contextlib import nullcontext
from dataclasses import replace
from importlib.resources import files

import numpy as np
import pytest
from epsm_core import Weather
from epsm_core.specs import ScheduleSpec

from epsm_rc import PreparationCache, RCSettings, simulate_building
from epsm_rc.options import SolarTime


def settings():
    return RCSettings(
        thermal_model="iso13790_5r1c",
        window_optics="constant_shgc",
        solar_time="hour_start",
        heat_recovery="always",
        airflow_policy="sensible_only_unlimited_supply",
        ground_policy="conductance_multiplier",
    )


def assert_same(a, b):
    assert a.run_id == b.run_id
    assert a.scalars == b.scalars
    assert a.diagnostics == b.diagnostics
    for key in a.hourly:
        np.testing.assert_array_equal(a.hourly[key], b.hourly[key])


def test_preparation_reuses_work_but_not_thermal_state(reference_building):
    weather = Weather.from_epw(files("epsm_rc").joinpath("data/epw/goteborg.epw"))
    cache = PreparationCache(max_entries=32)
    expected = simulate_building(reference_building, weather=weather, settings=settings())
    for _ in range(2):
        actual = simulate_building(
            reference_building, weather=weather, settings=settings(), preparation_cache=cache
        )
        assert_same(expected, actual)
    assert cache.hits > 0
    assert len(cache) <= cache.max_entries
    reference_building.operation = reference_building.operation.updated(
        heating_setpoint=ScheduleSpec.constant(24)
    )
    edited = simulate_building(
        reference_building, weather=weather, settings=settings(), preparation_cache=cache
    )
    assert_same(edited, simulate_building(reference_building, weather=weather, settings=settings()))
    assert edited.run_id != expected.run_id
    cache.clear()
    assert len(cache) == cache.hits == cache.misses == 0


def test_preparation_cache_rejects_changed_weather(reference_building, synthetic_weather, tmp_path):
    path = tmp_path / "captured.epw"
    path.write_bytes(synthetic_weather.read_bytes())
    weather = Weather.from_epw(path)
    cache = PreparationCache()
    simulate_building(
        reference_building, weather=weather, settings=settings(), preparation_cache=cache
    )
    path.write_text(path.read_text().replace("COMMENTS 1,", "COMMENTS 1,Changed ", 1))
    with pytest.raises(ValueError, match="contents changed"):
        simulate_building(
            reference_building, weather=weather, settings=settings(), preparation_cache=cache
        )


def test_preparation_cache_is_bounded_and_copies_arrays():
    cache = PreparationCache(max_entries=1)
    first = cache.get_or_compute("example", {"input": 1}, lambda: np.array([1.0]))
    first[0] = 99
    assert cache.get_or_compute("example", {"input": 1}, lambda: None)[0] == 1
    cache.get_or_compute("example", {"input": 2}, lambda: np.array([2.0]))
    assert len(cache) == 1
    assert cache.misses == 2
    for size in (0, -1, True, 1.5):
        with pytest.raises(ValueError):
            PreparationCache(max_entries=size)


@pytest.mark.parametrize("batch", [False, True])
def test_identity_is_reported_without_discarding_identical_weather(
    reference_building, synthetic_weather, monkeypatch, batch
):
    from epsm_rc import platform

    weather = Weather.from_epw(synthetic_weather)
    cache = PreparationCache()
    with cache.batch() if batch else nullcontext():
        first = simulate_building(
            reference_building, weather=weather, settings=settings(), preparation_cache=cache
        )
        misses = cache.misses
        original = platform._implementation_identity()
        monkeypatch.setattr(
            platform,
            "_implementation_identity",
            lambda *args: original | {"test_source": "changed"},
        )
        second = simulate_building(
            reference_building, weather=weather, settings=settings(), preparation_cache=cache
        )
    assert second.run_id != first.run_id
    assert cache.misses >= misses


def test_runs_without_a_cache_share_weather_preparation(reference_building, synthetic_weather):
    from epsm_rc import platform

    weather = Weather.from_epw(files("epsm_rc").joinpath("data/epw/goteborg.epw"))
    shared = platform._DEFAULT_WEATHER_CACHE
    platform.clear_default_weather_cache()
    cold = simulate_building(reference_building, weather=weather, settings=settings())
    misses = shared.misses
    assert misses >= 3  # calendar, weather arrays and solar geometry
    warm = simulate_building(reference_building, weather=weather, settings=settings())
    assert_same(cold, warm)
    assert shared.misses == misses and shared.hits >= 3

    # Another weather file, or a setting the solar geometry depends on, misses.
    other = Weather.from_epw(synthetic_weather)
    simulate_building(reference_building, weather=other, settings=settings())
    assert shared.misses > misses
    misses = shared.misses
    midpoint = replace(settings(), solar_time=SolarTime.MIDPOINT)
    simulate_building(reference_building, weather=weather, settings=midpoint)
    assert shared.misses > misses

    # Values are read-only, so a run cannot change what the next one sees.
    for value in shared._entries.values():
        for array in value.values() if hasattr(value, "values") else value:
            if isinstance(array, np.ndarray):
                assert not array.flags.writeable

    platform.clear_default_weather_cache()
    assert len(shared) == 0
    assert_same(cold, simulate_building(reference_building, weather=weather, settings=settings()))
