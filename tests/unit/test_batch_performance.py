# File: test_batch_performance.py
# Purpose: Result-preserving reductions of deterministic trial and preparation work.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-10-29

"""Result-preserving reductions of deterministic trial and preparation work."""

from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest

from epsm_rc import Building5R1C, PreparationCache
from epsm_rc.options import LEGACY_PROFILES


@pytest.mark.parametrize("temperature,heating,cooling", [(-20, 0, 0), (45, np.inf, 0)])
def test_unavailable_conditioning_keeps_exact_free_state_with_one_step(
    temperature, heating, cooling, monkeypatch
):
    model = Building5R1C(floor_area_m2=100, ventilation_behaviour=0)
    model._prepare_deterministic_hourly()
    if temperature > 30:
        model.t_m = model.t_air = model.t_s = 35.0
    expected = deepcopy(model)
    expected.step(temperature, internal_gains=100)
    calls = []
    original = model.step

    def tracked(*args, **kwargs):
        calls.append(kwargs.get("energy_demand", 0.0))
        return original(*args, **kwargs)

    monkeypatch.setattr(model, "step", tracked)
    power = model.calc_heating_demand(
        temperature, internal_gains=100, max_heating_power=heating, max_cooling_power=cooling
    )
    assert power == 0
    assert (model.t_air, model.t_s, model.t_m) == (expected.t_air, expected.t_s, expected.t_m)
    assert calls == [0.0]


def test_readonly_preparation_shares_arrays_without_exposing_mutable_storage():
    cache = PreparationCache(max_entries=1)
    source = np.arange(12.0).reshape(3, 4)
    first = cache._get_or_compute_readonly("arrays", {}, lambda: {"channels": (source,)})
    source[:] = 99
    second = cache._get_or_compute_readonly("arrays", {}, lambda: pytest.fail("cache miss"))
    array = second["channels"][0]
    assert first is second
    np.testing.assert_array_equal(array, np.arange(12.0).reshape(3, 4))
    with pytest.raises(TypeError):
        second["channels"] = ()
    with pytest.raises(ValueError):
        array[0] = 2
    with pytest.raises(ValueError):
        array.setflags(write=True)
    with pytest.raises(ValueError):
        array.base.setflags(write=True)
    cache.get_or_compute("mutable", {}, lambda: [1])
    assert len(cache) == 1
    cache.clear()
    assert len(cache) == cache.hits == cache.misses == 0


def test_readonly_preparation_rejects_mutable_object_arrays():
    cache = PreparationCache()
    with pytest.raises(TypeError, match="object"):
        cache._get_or_compute_readonly("objects", {}, lambda: np.array([{}], dtype=object))
    assert len(cache) == 0


def test_mutable_and_readonly_cache_entries_cannot_alias():
    cache = PreparationCache()
    ordinary = cache.get_or_compute("array", {}, lambda: np.array([1.0]))
    shared = cache._get_or_compute_readonly("array", {}, lambda: np.array([2.0]))
    ordinary[0] = 9
    assert shared[0] == 2
    assert cache.get_or_compute("array", {}, lambda: None)[0] == 1


def test_process_identity_is_lazy_detached_and_does_not_watch_sources(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from epsm_rc import _identity

    root = tmp_path / "package"
    root.mkdir()
    source = root / "__init__.py"
    source.write_text("value = 1\n")
    _identity._process_identity.cache_clear()
    try:
        monkeypatch.setattr(
            _identity, "import_module", lambda name: SimpleNamespace(__file__=source)
        )
        first = _identity.implementation_identity()
        source.write_text("value = 2\n")

        def forbidden(*args, **kwargs):
            pytest.fail("Subsequent runs must not inspect installed sources or versions")

        monkeypatch.setattr(Path, "read_bytes", forbidden)
        monkeypatch.setattr(_identity.metadata, "version", forbidden)
        assert _identity.implementation_identity() == first
        changed = _identity.implementation_identity()
        changed["source_sha256"].clear()
        assert _identity.implementation_identity() == first
    finally:
        _identity._process_identity.cache_clear()


def test_native_binary_changes_implementation_identity(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from epsm_rc import _identity

    source = tmp_path / "__init__.py"
    source.write_text("value = 1\n")
    native = tmp_path / "_core_rs.so"
    native.write_bytes(b"first native kernel")
    monkeypatch.setattr(
        _identity,
        "import_module",
        lambda name: SimpleNamespace(__file__=native if name.endswith("._core_rs") else source),
    )
    _identity._process_identity.cache_clear()
    try:
        first = _identity.implementation_identity()
        native.write_bytes(b"second native kernel")
        _identity._process_identity.cache_clear()
        second = _identity.implementation_identity()
        assert first["source_sha256"] == second["source_sha256"]
        assert first["native_sha256"] != second["native_sha256"]
    finally:
        _identity._process_identity.cache_clear()


def test_batch_context_preserves_preparation_after_failure():
    cache = PreparationCache()
    with pytest.raises(RuntimeError), cache.batch() as active:
        assert active is cache
        cache.get_or_compute("value", {}, lambda: 1)
        with cache.batch() as nested:
            assert nested is cache
        raise RuntimeError("interrupted batch")
    assert cache.get_or_compute("value", {}, lambda: pytest.fail("lost preparation")) == 1


@pytest.mark.parametrize("prepared,windows,steps", [(False, 0, 3), (True, 1, 2)])
def test_trial_shortcut_does_not_change_standalone_or_window_opening(
    prepared, windows, steps, monkeypatch
):
    model = Building5R1C(floor_area_m2=100, ventilation_behaviour=windows)
    if prepared:
        model._prepare_deterministic_hourly()
    original = model.step
    calls = []

    def tracked(*args, **kwargs):
        calls.append(kwargs.get("energy_demand", 0.0))
        return original(*args, **kwargs)

    monkeypatch.setattr(model, "step", tracked)
    assert model.calc_heating_demand(-20, max_heating_power=0) == 0
    assert len(calls) == steps


@pytest.mark.parametrize("policy", ["epsm_rc_5r1c_v1", "epsm_rc_5r1c_v2"])
def test_batch_retains_exact_results_after_building_and_result_edits(reference_building, policy):
    from importlib.resources import files

    from epsm_core import Weather
    from epsm_core.specs import ScheduleSpec

    from epsm_rc import RCSettings, simulate_building

    weather = Weather.from_epw(files("epsm_rc").joinpath("data/epw/goteborg.epw"))
    settings = RCSettings(
        **LEGACY_PROFILES[policy],
        airflow_policy="sensible_only_unlimited_supply",
        ground_policy="conductance_multiplier",
    )
    cache = PreparationCache()
    with cache.batch():
        for setpoint in (20, 24, 20):
            reference_building.operation = reference_building.operation.updated(
                heating_setpoint=ScheduleSpec.constant(setpoint)
            )
            actual = simulate_building(
                reference_building, weather=weather, settings=settings, preparation_cache=cache
            )
            expected = simulate_building(reference_building, weather=weather, settings=settings)
            assert actual.run_id == expected.run_id
            assert actual.diagnostics == expected.diagnostics
            assert actual.scalars == expected.scalars
            for key in actual.hourly:
                np.testing.assert_array_equal(actual.hourly[key], expected.hourly[key])
                actual.hourly[key][:] = 0
        cache.clear()
        assert len(cache) == cache.hits == cache.misses == 0


def test_batch_still_rejects_changed_weather(reference_building, tmp_path, synthetic_weather):
    from epsm_core import Weather

    from epsm_rc import RCSettings, simulate_building

    path = tmp_path / "weather.epw"
    path.write_bytes(synthetic_weather.read_bytes())
    weather = Weather.from_epw(path)
    settings = RCSettings(
        airflow_policy="sensible_only_unlimited_supply", ground_policy="conductance_multiplier"
    )
    with PreparationCache().batch() as cache:
        simulate_building(
            reference_building, weather=weather, settings=settings, preparation_cache=cache
        )
        path.write_text(path.read_text().replace("COMMENTS 1,", "COMMENTS 1,Changed ", 1))
        with pytest.raises(ValueError, match="contents changed"):
            simulate_building(
                reference_building, weather=weather, settings=settings, preparation_cache=cache
            )


@pytest.mark.parametrize("policy", ["epsm_rc_5r1c_v1", "epsm_rc_5r1c_v2"])
@pytest.mark.parametrize("conditioned_basement", [False, True])
def test_adapter_uses_prepared_calculations_without_public_dispatch(
    reference_building, synthetic_weather, policy, conditioned_basement, monkeypatch
):
    """Prepared execution preserves results without re-entering the editable API."""
    from epsm_core import Weather

    from epsm_rc import RCSettings, simulate_building

    if conditioned_basement:
        reference_building.geometry = reference_building.geometry.updated(
            basement_depth_m=2.5, basement_conditioned=True
        )
    weather = Weather.from_epw(synthetic_weather)
    settings = RCSettings(
        **LEGACY_PROFILES[policy],
        airflow_policy="sensible_only_unlimited_supply",
        ground_policy="conductance_multiplier",
        self_shadowing_policy="ignore",
    )
    before = reference_building.snapshot().sha256
    expected = simulate_building(reference_building, weather=weather, settings=settings)

    def forbidden(*args, **kwargs):
        pytest.fail("Prepared adapter execution re-entered a public calculation method")

    monkeypatch.setattr(Building5R1C, "step", forbidden)
    monkeypatch.setattr(Building5R1C, "calc_heating_demand", forbidden)
    actual = simulate_building(reference_building, weather=weather, settings=settings)

    assert reference_building.snapshot().sha256 == before
    assert actual.run_id == expected.run_id
    assert actual.diagnostics == expected.diagnostics
    assert actual.scalars == expected.scalars
    assert actual.hourly.keys() == expected.hourly.keys()
    for key in actual.hourly:
        np.testing.assert_array_equal(actual.hourly[key], expected.hourly[key])
