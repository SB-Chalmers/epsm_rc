# File: compare_runtime.py
# Purpose: Annual runtime per building for RC (Rust and Python kernels) and EnergyPlus.
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sanjay Somanath
# License: MIT; see the project-root LICENSE for the full permission and warranty terms.
# Author: Sanjay Somanath <sanjay.somanath@chalmers.se>
# Project PI: Alexander Hollberg
# Computational Sustainable Design Group
# Research Area of Sustainable Built Environments
# Chalmers University of Technology, Gothenburg
# Date created: 2026-12-15

"""Annual runtime per building for RC and EnergyPlus on the same Core buildings.

Two sets of buildings:

* the reference houses from the ground-agreement table in ``docs/ground.rst``
  (illustrative-reference preset, rectangles of one to six storeys, four
  Swedish climates);
* every seventh catalogue stand-in from ``benchmarks/catalogue`` (21 of 144,
  covering every cohort and renovation state).

Each building runs once through EnergyPlus 24.2 (Core's ``EnergyPlusRunner``,
which writes the model, runs EnergyPlus and reads the results back), and then through
``RCEngine`` three ways: the first call with the Rust kernel (it includes
preparing the building), a repeat call with the Rust kernel, and one call with
the pure-Python kernel. Everything runs one building at a time in one process,
so the times are per building on one core. The Rust and Python heating totals
must agree, which is checked and recorded.

Usage::

    python benchmarks/speed/compare_runtime.py --directory outputs/speed \\
        --energyplus /path/to/energyplus
    python benchmarks/speed/compare_runtime.py --summarise outputs/speed \\
        --figure docs/assets/rc-energyplus-runtime.png

Needs epsm (with ``record_assembly``), epsm_db, the Rust extension and
EnergyPlus 24.2.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import statistics
import time
from importlib.resources import files
from pathlib import Path

REFERENCE_HOUSES = (
    ("goteborg", 10, 8, 1),
    ("goteborg", 10, 8, 2),
    ("goteborg", 10, 8, 3),
    ("goteborg", 10, 8, 6),
    ("goteborg", 20, 16, 1),
    ("goteborg", 6, 6, 2),
    ("goteborg", 40, 12, 3),
    ("kiruna", 10, 8, 1),
    ("kiruna", 10, 8, 3),
    ("malmo", 10, 8, 2),
    ("stockholm", 20, 16, 1),
)
STAND_IN_STRIDE = 7


def _catalogue():
    path = Path(__file__).resolve().parents[1] / "catalogue" / "compare_energyplus.py"
    spec = importlib.util.spec_from_file_location("catalogue_benchmark", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def buildings():
    """Yield (set, identifier, building factory) for every benchmark building."""
    from epsm_core import Building, Footprint, Weather
    from epsm_core.specs import GeometrySpec

    for city, width, depth, storeys in REFERENCE_HOUSES:
        weather = Weather.from_epw(files("epsm_rc") / f"data/epw/{city}.epw")

        def build(width=width, depth=depth, storeys=storeys):
            return Building(
                preset="illustrative-reference",
                geometry=GeometrySpec.from_footprint(
                    Footprint.rectangle(width, depth), storeys=storeys, storey_height_m=3
                ),
            )

        yield "reference house", f"{city}-{width}x{depth}-s{storeys}", build, weather

    catalogue = _catalogue()
    weather = Weather.from_epw(
        files("epsm_rc") / "data/epw/goteborg.epw", calendar_year=catalogue.YEAR
    )
    for case in list(catalogue.cases())[::STAND_IN_STRIDE]:
        yield (
            "catalogue stand-in",
            catalogue.case_id(case),
            lambda case=case: catalogue.make_building(case, weather),
            weather,
        )


def _energyplus(building, weather, energyplus, directory):
    """Write the model, run EnergyPlus and read the results back."""
    if hasattr(building, "simulate"):
        return building.simulate(
            engine="energyplus", weather=weather, energyplus=energyplus, directory=directory
        ).energy
    from epsm_core.runner import EnergyPlusRunner

    directory.mkdir(parents=True, exist_ok=True)
    return EnergyPlusRunner(energyplus).run(building.to_spec(weather), directory)


def _heating(result):
    import numpy as np

    return float(np.sum(result.hourly["space_heating_demand_kwh"]))


def _timed(call):
    start = time.perf_counter()
    value = call()
    return value, time.perf_counter() - start


def run(directory, energyplus):
    from epsm_rc import _iso52016_platform
    from epsm_rc.engine import RCEngine

    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    native_kernel = _iso52016_platform._native_kernel
    if native_kernel() is None:
        raise SystemExit("The Rust kernel is not installed; build it first")
    rows = []
    for group, identifier, build, weather in buildings():
        row = {"set": group, "case": identifier}
        try:
            building = build()
        except (TypeError, ValueError) as error:
            rows.append({**row, "status": "not assembled", "reason": str(error)[:300]})
            continue
        try:
            eplus, row["energyplus_s"] = _timed(
                lambda: _energyplus(
                    building, weather, energyplus, directory / "energyplus" / identifier
                )
            )
            row["energyplus_heating_kwh"] = _heating(eplus)
        except Exception as error:  # noqa: BLE001 - keep the case and its reason
            row["energyplus_error"] = str(error)[:300]
        # A fresh Building, so the first RC call pays for preparation.
        building = build()
        rust, row["rc_rust_first_s"] = _timed(lambda: RCEngine().run(building, weather=weather))
        _, row["rc_rust_repeat_s"] = _timed(lambda: RCEngine().run(building, weather=weather))
        _iso52016_platform._native_kernel = lambda: None
        try:
            python, row["rc_python_s"] = _timed(lambda: RCEngine().run(build(), weather=weather))
        finally:
            _iso52016_platform._native_kernel = native_kernel
        row["rc_heating_kwh"] = _heating(rust)
        difference = abs(_heating(python) - row["rc_heating_kwh"])
        row["rust_python_heating_difference_kwh"] = difference
        row["status"] = "complete"
        rows.append(row)
        print(json.dumps(row), flush=True)
    meta = {
        "python": platform.python_version(),
        "machine": platform.machine(),
        "processor": _processor(),
        "energyplus": str(energyplus),
    }
    (directory / "results.json").write_text(json.dumps({"meta": meta, "rows": rows}, indent=1))
    return directory


def _processor():
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "unknown"


def summarise(directory):
    directory = Path(directory)
    data = json.loads((directory / "results.json").read_text())
    rows = [row for row in data["rows"] if row.get("status") == "complete"]
    lines = [
        "# RC and EnergyPlus runtime per building",
        "",
        f"One building at a time on one core: {data['meta']['processor']}, "
        f"Python {data['meta']['python']}. Median (range) seconds per annual run.",
        "",
        "| Buildings | n | EnergyPlus 24.2 | RC, Rust, first call | RC, Rust, repeat | "
        "RC, Python | EnergyPlus / RC Rust first |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    def cell(values):
        return (
            f"{statistics.median(values):.2f} ({min(values):.2f}–{max(values):.2f})"
            if values
            else "—"
        )

    for group in ("reference house", "catalogue stand-in"):
        subset = [row for row in rows if row["set"] == group]
        timed = [row for row in subset if "energyplus_s" in row]
        ratios = [row["energyplus_s"] / row["rc_rust_first_s"] for row in timed]
        lines.append(
            f"| {group}s | {len(subset)} | {cell([r['energyplus_s'] for r in timed])} | "
            f"{cell([r['rc_rust_first_s'] for r in subset])} | "
            f"{cell([r['rc_rust_repeat_s'] for r in subset])} | "
            f"{cell([r['rc_python_s'] for r in subset])} | "
            f"{statistics.median(ratios):.0f}× ({min(ratios):.0f}–{max(ratios):.0f}×) |"
        )
    worst = max(row["rust_python_heating_difference_kwh"] for row in rows)
    lines += [
        "",
        f"Largest Rust/Python difference in annual heating: {worst:.2g} kWh.",
        "",
    ]
    (directory / "summary.md").write_text("\n".join(lines))
    print("\n".join(lines))


SERIES = (
    ("reference house", "Reference houses", "#257de0"),
    ("catalogue stand-in", "Catalogue stand-ins", "#f47230"),
)
ENGINES = (
    ("energyplus_s", "EnergyPlus 24.2"),
    ("rc_python_s", "RC, Python kernel"),
    ("rc_rust_first_s", "RC, Rust kernel"),
)


def figure(directory, path):
    """Dot plot of seconds per building on a log axis: median dot, min–max line."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.ticker

    rows = [
        row
        for row in json.loads((Path(directory) / "results.json").read_text())["rows"]
        if row.get("status") == "complete" and "energyplus_s" in row
    ]
    fig, ax = plt.subplots(figsize=(7.2, 3.0), dpi=200)
    for offset, (group, label, colour) in zip((-0.14, 0.14), SERIES):
        subset = [row for row in rows if row["set"] == group]
        for position, (key, _) in enumerate(ENGINES):
            values = [row[key] for row in subset]
            middle = statistics.median(values)
            y = position + offset
            ax.plot(
                [min(values), max(values)],
                [y, y],
                color=colour,
                linewidth=2,
                solid_capstyle="round",
            )
            ax.plot(
                [middle],
                [y],
                "o",
                color=colour,
                markersize=8,
                markeredgecolor="white",
                markeredgewidth=2,
                label=label if position == 0 else None,
            )
            ax.annotate(
                f"{middle:.1f} s",
                (max(values), y),
                xytext=(6, 0),
                textcoords="offset points",
                va="center",
                fontsize=8,
                color="#191919",
            )
    ax.set_xscale("log")
    ax.set_xlim(0.2, 30)
    ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
    ax.set_xticks([0.2, 0.5, 1, 2, 5, 10, 20])
    ax.set_xticklabels(["0.2", "0.5", "1", "2", "5", "10", "20"])
    ax.set_yticks(range(len(ENGINES)))
    ax.set_yticklabels([label for _, label in ENGINES])
    ax.invert_yaxis()
    ax.set_xlabel(
        "Seconds per building, one annual run on one core (log scale)", color="#666666", fontsize=8
    )
    ax.tick_params(colors="#666666", labelsize=8, length=0)
    for label in ax.get_yticklabels():
        label.set_color("#191919")
    ax.grid(axis="x", color="#e6e6e6", linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#cccccc")
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--directory")
    parser.add_argument("--energyplus")
    parser.add_argument("--summarise", metavar="DIRECTORY")
    parser.add_argument("--figure", metavar="PNG", help="also draw the runtime figure")
    arguments = parser.parse_args()
    if arguments.summarise:
        summarise(arguments.summarise)
        if arguments.figure:
            figure(arguments.summarise, arguments.figure)
        return
    if not arguments.directory or not arguments.energyplus:
        parser.error("--directory and --energyplus are required to run")
    summarise(run(arguments.directory, arguments.energyplus))
    if arguments.figure:
        figure(arguments.directory, arguments.figure)


if __name__ == "__main__":
    main()
