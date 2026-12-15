# File: run.py
# Purpose: Installed-wheel numerical regressions and reproducible annual timings.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-10-18

"""Compare explicit physical fixtures using separately installed RC wheels.

Run from a source checkout with an installed package; no source directories are
added to the import path. Reference and candidate interpreters must use identical
numerical dependency versions. A reference is a real calculation, not a result
substituted into the candidate. Output paths are caller-owned new directories.
"""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import time
from contextlib import nullcontext
from datetime import datetime, timedelta
from importlib import metadata
from importlib.resources import files
from pathlib import Path

import numpy as np
from epsm_core import Building, Weather

from epsm_rc import RCSettings, simulate_building
from epsm_rc.solar import SolarGainsCalculator

# Rust's analytical sensitivities need not reproduce Python's trial arithmetic
# bit for bit. Keep an absolute floor for zero/near-zero demand channels.
NUMERICAL_RTOL = 1e-3
NUMERICAL_ATOL = 1e-8

# Released references that predate a documented solver correction. Inputs,
# calendars and reduced properties are still compared exactly; the results must
# now differ from the reference. Remove an entry once its reference is updated.
CORRECTED_SINCE_REFERENCE = {
    "zero_airflow": (
        "RC 0.10.0 uses the H_ve -> 0 limit of ISO 13790 Eq. (C.5)/(C.10); "
        "earlier releases dropped air-node heat at zero ventilation"
    ),
}


def compare_series(actual, expected, *, label):
    """Compare numerical values with tolerance and structural/calendar data exactly."""
    assert actual.shape == expected.shape, f"{label}: shape changed"
    assert actual.dtype == expected.dtype, f"{label}: dtype changed"
    if actual.dtype.kind == "f":
        np.testing.assert_allclose(
            actual,
            expected,
            rtol=NUMERICAL_RTOL,
            atol=NUMERICAL_ATOL,
            equal_nan=False,
            err_msg=label,
        )
    else:
        np.testing.assert_array_equal(actual, expected, err_msg=label)


def controlled_weather(path):
    """Write synthetic constant 2023 weather; not observed climate evidence."""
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
    with path.open("x") as stream:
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
            row[12], row[20], row[21] = "300", "180", "2"
            stream.write(",".join(row) + "\n")
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--reference-python", type=Path)
    parser.add_argument("--reference-directory", type=Path)
    parser.add_argument("--repeats", type=int, default=9)
    parser.add_argument("--warm", action="store_true")
    parser.add_argument(
        "--batch", action="store_true", help="Use the compatibility batch context within --warm"
    )
    parser.add_argument(
        "--no-output", action="store_true", help="Measure in-memory results without NPZ writes"
    )
    parser.add_argument("--policy", choices=(1, 2), type=int, default=1)
    args = parser.parse_args(argv)
    if args.repeats < 2:
        parser.error("--repeats must be at least 2 (first call is reported separately)")
    if args.batch and not args.warm:
        parser.error("--batch requires --warm")
    cache = None
    if args.warm:
        from epsm_rc import PreparationCache

        cache = PreparationCache()
    with cache.batch() if args.batch else nullcontext():
        return run(args, cache)


def run(args, cache):
    """Run installed calculations inside the explicitly selected preparation scope."""
    args.directory.mkdir(parents=True, exist_ok=False)
    reference = args.reference_directory
    if args.reference_python:
        reference = args.directory / "reference"
        subprocess.run(
            [
                str(args.reference_python),
                str(Path(__file__).resolve()),
                "--directory",
                str(reference),
                "--repeats",
                str(args.repeats),
                "--policy",
                str(args.policy),
                *(["--no-output"] if args.no_output else []),
            ],
            check=True,
        )
    synthetic = controlled_weather(args.directory / "controlled.epw")
    angular = args.policy == 2
    settings = RCSettings(
        thermal_model="iso13790_5r1c",
        window_optics="angular" if angular else "constant_shgc",
        solar_time="midpoint" if angular else "hour_start",
        heat_recovery="always",
        airflow_policy="sensible_only_unlimited_supply",
        self_shadowing_policy="ignore",
    )
    report = {
        "python": sys.version,
        "warm_preparation": args.warm,
        "batch_context": args.batch,
        "policy": args.policy,
        "comparison_tolerance": {"rtol": NUMERICAL_RTOL, "atol": NUMERICAL_ATOL},
        "corrected_since_reference": CORRECTED_SINCE_REFERENCE,
        "write_hourly_output": not args.no_output,
        "versions": {
            name: metadata.version(name)
            for name in ("epsm_core", "epsm_rc", "epsm_data", "numpy", "pandas", "pvlib")
        },
        "method": "First annual adapter call separate; median of remaining calls, includes preparation and optionally NPZ output, excludes imports and Building reconstruction.",
        "cases": {},
    }
    for path in sorted((Path(__file__).parent / "fixtures").glob("*.json")):
        case = json.loads(path.read_text())
        weather_path = (
            synthetic
            if case["weather"] == "controlled"
            else files("epsm_rc").joinpath("data/epw/goteborg.epw")
        )
        weather = Weather.from_epw(weather_path, calendar_year=case["year"])
        samples = []
        for repeat in range(args.repeats):
            building = Building.from_dict(case["snapshot"])
            before = building.snapshot().sha256
            kwargs = {"preparation_cache": cache} if cache is not None else {}
            started = time.perf_counter()
            result = simulate_building(
                building,
                weather=weather,
                settings=settings,
                directory=None if args.no_output else args.directory / path.stem / str(repeat),
                **kwargs,
            )
            samples.append(time.perf_counter() - started)
            assert result.diagnostics["accepted"]
            assert building.snapshot().sha256 == before
        np.savez_compressed(
            args.directory / (path.stem + ".npz"), time_axis=result.time_axis, **result.hourly
        )
        summary = {
            "scalars": result.scalars,
            "reduced_properties": result.diagnostics["reduced_properties"],
            "weather_sha256": weather.sha256,
            "snapshot_sha256": before,
            "implementation": result.diagnostics["implementation"],
            "first_seconds": samples[0],
            "repeat_median_seconds": statistics.median(samples[1:]),
            "samples_seconds": samples,
        }
        if reference:
            expected = np.load(reference / (path.stem + ".npz"))
            actual = np.load(args.directory / (path.stem + ".npz"))
            assert set(actual.files) == set(expected.files)
            old = json.loads((reference / (path.stem + ".json")).read_text())
            assert summary["scalars"].keys() == old["scalars"].keys()
            for key in ("reduced_properties", "weather_sha256", "snapshot_sha256"):
                assert summary[key] == old[key], f"{path.stem}: {key} changed"
            correction = CORRECTED_SINCE_REFERENCE.get(path.stem)
            if correction is None:
                for key in actual.files:
                    compare_series(actual[key], expected[key], label=f"{path.stem}: {key}")
                for key, value in summary["scalars"].items():
                    compare_series(np.asarray(value), np.asarray(old["scalars"][key]), label=key)
                summary["reference_match"] = True
            else:
                for key in actual.files:
                    if actual[key].dtype.kind != "f":
                        compare_series(actual[key], expected[key], label=f"{path.stem}: {key}")
                demand = "space_heating_demand_kwh"
                assert not np.allclose(
                    actual[demand], expected[demand], rtol=NUMERICAL_RTOL, atol=NUMERICAL_ATOL
                ), f"{path.stem} matches its reference; remove it from CORRECTED_SINCE_REFERENCE"
                summary["reference_match"] = f"corrected: {correction}"
        (args.directory / (path.stem + ".json")).write_text(json.dumps(summary, indent=2) + "\n")
        report["cases"][path.stem] = summary
        print(
            path.stem,
            summary["repeat_median_seconds"],
            summary.get("reference_match"),
            flush=True,
        )
    # Both public radiation entry points must retain their own legacy arithmetic,
    # including standalone midpoint timing and direct/diffuse angular modifiers.
    calculator = SolarGainsCalculator.from_epw(
        files("epsm_rc").joinpath("data/epw/goteborg.epw"), ground_reflectance=0.2
    )
    standalone = {}
    for label, use_perez, coefficients in (
        ("perez", True, None),
        ("isotropic", False, None),
        ("angular_perez", True, (1.0, -0.189, 0.644, -0.596)),
    ):
        standalone[label] = calculator.calculate_from_epw(
            {"south": 12.0, "north": 8.0, "east": 6.0, "west": 7.0},
            g_value=0.6,
            frame_factor=1.0,
            use_perez=use_perez,
            g_value_angle_coefficients=coefficients,
        )
    np.savez_compressed(args.directory / "standalone.npz", **standalone)
    if reference:
        expected = np.load(reference / "standalone.npz")
        for key, values in standalone.items():
            np.testing.assert_array_equal(values, expected[key], err_msg=f"standalone: {key}")
        report["standalone_exact_reference_match"] = True
    (args.directory / "report.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
