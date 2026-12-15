# SPDX-License-Identifier: MIT
"""Compare RC's default engine with EnergyPlus on catalogue cohort buildings.

The buildings stand in for the two cohorts in ``docs/energyplus-agreement.md``:
single-family houses of the 2006–2021 era and multifamily blocks of the
1986–1995 era, each in the Existing, Standard and Advanced states. Each is
assembled from a footprint through EPSM's ``ubem_v1`` record policy, the route
real register records take, so it gets the released catalogue constructions,
systems and operation, multi-part geometry where the footprint has an annex,
and a cold attic under a pitched roof. Footprints, storeys, orientation and
roof form vary over a fixed grid; nothing is random.

Both engines see the same Core building and Gothenburg weather. EnergyPlus 24.2
uses Kiva ground; RC runs with ``RCEngine``'s default (ISO 13370 with the
slab-edge loss, falling back to the conductance multiplier where ISO 13370
cannot resolve a foundation) and, for comparison, with the conductance
multiplier everywhere (the earlier ground). These are model-to-model
comparisons, not validation against measured buildings.

Usage::

    python benchmarks/catalogue/compare_energyplus.py --directory outputs/catalogue \\
        --energyplus /path/to/energyplus --workers 4
    python benchmarks/catalogue/compare_energyplus.py --summarise outputs/catalogue

After an RC-only change, ``--reuse-energyplus`` takes each case's EnergyPlus
heating from an earlier ``results.json`` and reruns RC alone::

    python benchmarks/catalogue/compare_energyplus.py --directory outputs/rerun \
        --reuse-energyplus benchmarks/catalogue/results/results.json --workers 4

Needs epsm (with ``record_assembly``), epsm_db and EnergyPlus 24.2.
"""

from __future__ import annotations

import argparse
import itertools
import json
import statistics
from concurrent.futures import ProcessPoolExecutor
from importlib.resources import files
from pathlib import Path
from types import SimpleNamespace

YEAR = 2023
STATES = ("existing", "standard", "advanced")

# (cohort, building type, construction years, storeys, footprints in m, roof forms)
COHORTS = {
    "single_family_2006_2021": dict(
        type="single_family",
        years=(2008, 2016),
        storeys=(1, 2),
        footprints=((11.0, 8.0, None), (13.0, 9.0, (5.0, 4.0))),
        roofs=("pitched_ridge",),
        heating="heat_pump",
    ),
    "multi_family_1986_1995": dict(
        type="multi_family",
        years=(1988, 1993),
        storeys=(3, 4),
        footprints=((30.0, 12.0, None), (24.0, 12.0, (12.0, 10.0))),
        roofs=("pitched_ridge", "flat"),
        heating="district_heat",
    ),
}
ORIENTATIONS = (0, 60)
STOREY_HEIGHT_M = 2.8
ROOF_RISE_M = 2.5


def _footprint(width, depth, annex, angle):
    """Main rectangle plus an optional annex on its long side, rotated by angle."""
    from shapely import affinity
    from shapely.geometry import box

    shape = box(0, 0, width, depth)
    if annex is not None:
        shape = shape.union(box(width - annex[0], depth, width, depth + annex[1]))
    return affinity.rotate(shape, angle, origin=(0, 0))


def cases():
    """Every (cohort, year, storeys, footprint index, roof, orientation, state)."""
    for name, cohort in COHORTS.items():
        for year, storeys, index, roof, angle, state in itertools.product(
            cohort["years"],
            cohort["storeys"],
            range(len(cohort["footprints"])),
            cohort["roofs"],
            ORIENTATIONS,
            STATES,
        ):
            yield name, year, storeys, index, roof, angle, state


def case_id(case):
    name, year, storeys, index, roof, angle, state = case
    return f"{name}-{year}-s{storeys}-f{index}-{roof}-{angle:03d}-{state}"


def make_building(case, weather):
    """Assemble one cohort building through the ubem_v1 record policy."""
    from epsm.record_assembly import EPSMBuilding
    from epsm_db import BuildingRecord, BuildingType

    name, year, storeys, index, roof, angle, state = case
    cohort = COHORTS[name]
    polygon = _footprint(*cohort["footprints"][index], angle)
    eave = storeys * STOREY_HEIGHT_M
    identifier = case_id(case)
    height = {
        "component_id": "main",
        "input_geometry_hash": identifier,
        "height_status": "determined",
        "roof_form": roof,
        "representative_height_m": eave + (ROOF_RISE_M / 2 if roof != "flat" else 0),
        "eave_height_m": eave,
        "details": {"evidence_resolution": "resolved"},
    }
    if roof != "flat":
        height["ridge_height_m"] = eave + ROOF_RISE_M
    record = BuildingRecord(
        "benchmark",
        identifier,
        BuildingType(cohort["type"]),
        polygon,
        facts={
            "geometry_status": "resolved",
            "construction_year": year,
            "status_verified": True,
            "is_existing": True,
            "source": "epsm_rc catalogue benchmark",
        },
        components=(
            {
                "component_id": "main",
                "geometry_hash": identifier,
                "geometry": polygon,
                "outline_labels": ["Fasad"],
            },
        ),
        heights=(height,),
    )
    building, receipt = EPSMBuilding.from_record(
        record,
        weather=SimpleNamespace(
            epw_path=str(weather.path),
            calendar_year=weather.climate.calendar_year,
            sha256=weather.climate.weather_sha256,
        ),
        policy="ubem_v1",
        overrides={
            "storeys": storeys,
            "heating": cohort["heating"],
            "renovation_state": state,
        },
        preflight=False,
    )
    return building.to_building()


def run_case(task):
    case, directory, energyplus, reused = task
    import numpy as np
    from epsm_core import Weather

    from epsm_rc.engine import FALLBACK_SETTINGS, RCEngine

    identifier = case_id(case)
    weather = Weather.from_epw(files("epsm_rc") / "data/epw/goteborg.epw", calendar_year=YEAR)
    row = {"case": identifier, "cohort": case[0], "state": case[-1]}
    try:
        building = make_building(case, weather)
    except (TypeError, ValueError) as error:
        return {**row, "status": "not assembled", "reason": str(error)[:300]}
    row["area_m2"] = float(building.to_spec(weather).load_reference_area_m2 or 0) or None
    if reused is not None:
        earlier = reused.get(identifier, {})
        if "energyplus_heating_kwh" not in earlier:
            return {**row, "status": "energyplus failed", "reason": "no earlier EnergyPlus result"}
        reference = float(earlier["energyplus_heating_kwh"])
    else:
        try:
            eplus = building.simulate(
                engine="energyplus",
                weather=weather,
                energyplus=energyplus,
                directory=Path(directory) / "energyplus" / identifier,
            ).energy
        except Exception as error:  # noqa: BLE001 - keep the case and its reason
            return {**row, "status": "energyplus failed", "reason": str(error)[:300]}
        reference = float(np.sum(eplus.hourly["space_heating_demand_kwh"]))
    row["energyplus_heating_kwh"] = reference
    for label, engine in (
        ("rc_default", RCEngine()),
        ("rc_multiplier", RCEngine(dict(FALLBACK_SETTINGS))),
    ):
        try:
            result = engine.run(building, weather=weather)
        except ValueError as error:
            row[label] = {"status": "refused", "reason": str(error)[:300]}
            continue
        heating = float(np.sum(result.hourly["space_heating_demand_kwh"]))
        ground = (result.diagnostics or {}).get("ground_reduction", {})
        row[label] = {
            "heating_kwh": heating,
            "ratio": heating / reference if reference > 0 else None,
            "ground": ground.get("effective_method"),
        }
    row["status"] = "complete"
    return row


def _ratio(rows, label):
    """Total RC heating over total EnergyPlus heating, and the case median."""
    usable = [r for r in rows if isinstance(r.get(label), dict) and r[label].get("ratio")]
    if not usable:
        return None, None, 0
    total = sum(r[label]["heating_kwh"] for r in usable) / sum(
        r["energyplus_heating_kwh"] for r in usable
    )
    return total, statistics.median(r[label]["ratio"] for r in usable), len(usable)


def summarise(directory):
    """Write summary.md and summary.json from results.json."""
    directory = Path(directory)
    rows = json.loads((directory / "results.json").read_text())
    table, summary = [], {}
    for cohort in COHORTS:
        for state in ("all", *STATES):
            group = [
                r
                for r in rows
                if r["cohort"] == cohort
                and r.get("status") == "complete"
                and (state == "all" or r["state"] == state)
            ]
            entry = {}
            for label in ("rc_default", "rc_multiplier"):
                total, median, n = _ratio(group, label)
                entry[label] = {"total": total, "median": median, "cases": n}
            within = [
                r
                for r in group
                if isinstance(r.get("rc_default"), dict)
                and r["rc_default"].get("ratio")
                and abs(r["rc_default"]["ratio"] - 1) <= 0.2
            ]
            entry["rc_default"]["within_20_percent"] = len(within)
            summary[f"{cohort}/{state}"] = entry
            table.append(
                f"| {cohort} | {state} | {entry['rc_default']['cases']} | "
                f"{entry['rc_default']['total']:.2f} | {entry['rc_default']['median']:.2f} | "
                f"{len(within)} | {entry['rc_multiplier']['total']:.2f} |"
            )
    incomplete = [r for r in rows if r.get("status") != "complete"]
    fallback = [
        r["case"]
        for r in rows
        if isinstance(r.get("rc_default"), dict)
        and r["rc_default"].get("ground")
        and "iso13370" not in str(r["rc_default"]["ground"])
    ]
    lines = [
        "# Catalogue cohort benchmark",
        "",
        "RC heating over EnergyPlus 24.2 (Kiva) heating, Gothenburg 2023 weather.",
        "`total` is summed RC over summed EnergyPlus; `median` is the median case ratio.",
        "",
        "| Cohort | State | Cases | RC default total | Median | Within ±20 % | Multiplier total |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
        *table,
        "",
        f"Cases not complete: {len(incomplete)}. Cases where the default fell back to the "
        f"multiplier: {len(fallback)}.",
    ]
    for r in incomplete:
        lines.append(f"- {r['case']}: {r['status']}: {r.get('reason', '')}")
    (directory / "summary.md").write_text("\n".join(lines) + "\n")
    (directory / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print("\n".join(lines))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--directory")
    parser.add_argument("--energyplus")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--summarise", metavar="DIRECTORY")
    parser.add_argument(
        "--reuse-energyplus",
        metavar="RESULTS",
        help="take EnergyPlus heating from an earlier results.json and rerun RC only",
    )
    args = parser.parse_args()
    if args.summarise:
        summarise(args.summarise)
        return
    if not args.directory or not (args.energyplus or args.reuse_energyplus):
        parser.error("--directory and --energyplus (or --reuse-energyplus) are required")
    reused = None
    if args.reuse_energyplus:
        rows = json.loads(Path(args.reuse_energyplus).read_text())
        reused = {row["case"]: row for row in rows}
    directory = Path(args.directory)
    directory.mkdir(parents=True, exist_ok=False)
    tasks = [(case, str(directory), args.energyplus, reused) for case in cases()]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(run_case, tasks))
    (directory / "results.json").write_text(json.dumps(rows, indent=2) + "\n")
    summarise(directory)


if __name__ == "__main__":
    main()
