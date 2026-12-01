# BESTEST Case 600

`case600.py` builds ASHRAE Standard 140 Case 600 as one EPSM Core `Building`
and runs it through both RC thermal models (`iso13790_5r1c` and `iso52016_1`)
with every other setting shared. With `--energyplus`, the same Building also
runs in EnergyPlus 24.2 through Core, so all three engines see identical inputs
and weather.

```sh
python benchmarks/bestest/case600.py \
    --epw USA_CO_Denver.Intl.AP.725650_TMY3.epw \
    --energyplus /path/to/energyplus --output outputs/bestest
```

The EPW is the Denver International Airport TMY3 file (WMO 725650), the
Standard 140-2020 site. It is not bundled; the EnergyPlus weather site provides
it. `results/` holds the latest run.

## Inputs and assumptions

Geometry, layer materials, south glazing (12 m²), 0.5 ACH infiltration,
200 W of continuous gains (60 % radiative) and the 20/27 °C thermostat follow
Standard 140 Section 5.2.1. These are choices of this script:

- Window: Core simple glazing with U 2.82 W/(m² K) and SHGC 0.75, the simple
  glazing that best reproduces EnergyPlus 24.2 running the layered Standard 140
  double clear pane (two 3.048 mm panes, 12 mm air gap) in Cases 600 and 900.
  The pane's NFRC rating (U 2.74, SHGC 0.760) gives 4 % more Case 900 cooling
  than the layered pane.
- Floor: the underside sees outdoor air, as in Standard 140-2020 and the
  Modelica Buildings Library. Core takes a monthly boundary, so all engines use
  the monthly mean dry-bulb of the Denver TMY3 file.
- RC infiltration uses the air heat capacity at 1650 m (992 J/(m³ K)).
  EnergyPlus applies the site elevation itself.
- Overhangs (610, 910) use `overhang_shading_method="geometric_profile_angle"`,
  the exact shadow of an infinitely wide overhang. ISO 13790 G.4-G.6 shade too
  much in winter (8 % less transmitted solar than EnergyPlus over the year).
- ISO 52016-1 puts transmitted beam solar on the floor (the default
  `interior_solar_distribution="beam_to_floor"`), as EnergyPlus does. ISO
  52016-1's own area weighting puts 7 % of the sun on the window, where it
  leaks straight out, and 28 % on the lightweight roof, so the heavyweight
  cases store too little winter sun (Case 910 heating 2.40 MWh against a
  2.30 limit).
- Films, convection and sky exchange come from each engine.

## Reference results and acceptance criteria

`ashrae140.py` compares every case with the ASHRAE 140-2020 example-result
ranges on the same Denver TMY3 weather and applies the Standard 140-2020
Addendum b test acceptance criteria to annual heating and cooling. Both tables
are taken from the Modelica Buildings Library BESTEST validation package
(`Buildings.ThermalZones.Detailed.Validation.BESTEST`). The ranges are
informative; the acceptance criteria are the pass/fail test. `--check` exits
non-zero when an RC model misses a criterion.

Cooling is compared on the ideal-loads supply-air sensible energy, the RC
boundary.

Core's warning review rejects some EnergyPlus runs for psychrometric warnings
(a wet-bulb iteration in very dry air at 82.6 kPa) that it cannot waive.
EnergyPlus completes with no severe errors, so the script reads the
ideal-loads energies from `eplusout.sql` and records the rejection.

## Thermal fabric case family

`ashrae140.py` runs 26 variations of Case 600, the Standard 140-2020
Section 5.2 cases (Section 7.2 in 140-2023):

- Lightweight: 600, 610 (south overhang), 620 (east/west glazing), 630
  (east/west glazing with an overhang and side fins), 640 (heating setback),
  650 (night ventilation, cooling by day), 660 (low-e argon glazing), 670
  (single pane), 680 (more wall and roof insulation), 685 (one 20 °C setpoint
  for heating and cooling) and 695 (680 with the 685 thermostat).
- Heavyweight: 900, 910, 920, 930, 940, 950, 980, 985 and 995.
- Free-float: 600FF, 650FF, 680FF, 900FF, 950FF and 980FF.

Choices for the added cases:

- Glazing (660, 670): Core simple glazing with the NFRC rating EnergyPlus 24.2
  computes for the specified layers (660: U 1.38, SHGC 0.438; 670: U 5.904,
  SHGC 0.859). In EnergyPlus these give annual heating within 1.4 % and
  cooling within 2.6 % of the layered panes.
- Side fins (630, 930): Core has no fin input, so each window gets a 3 m
  wide balcony at floor level whose two side screens rise 2.7 m to the roof,
  flush with the window edges, plus a window-wide 1 m overhang 0.5 m above
  the head. The slab lies below the sill. Both RC models shade these windows
  with `facade_shading_method="sampled_shadow"` (the default): over the year
  their transmitted solar is within 1.6 % of EnergyPlus, and the 630/620
  ratio within 0.01 in every month.
- Single setpoint (685, 695, 985, 995): Core needs the heating setpoint below
  the cooling setpoint, so they are 19.99 and 20.01 °C.
- The Modelica Case660 record gives a heating lower limit of 4.68 MWh, above
  every example result; its results table and the Standard give 2.68.

The Modelica package, and so this script, applies the acceptance criteria to
absolute annual loads. Annex A3 of Standard 140-2023 states the criteria of
the variation cases as differences from their parent case, so this is a
check against the published limits, not the Annex A3 group count.

Case 960 (sunspace) is not run. It needs a heavyweight, unconditioned sunspace
beside the lightweight conditioned zone: Core has one construction set per
building, and RC models no unconditioned above-grade zone other than a cold
attic. Results are in `results/ashrae140.md`.

```sh
python benchmarks/bestest/ashrae140.py --epw USA_CO_Denver.Intl.AP.725650_TMY3.epw \
    --energyplus /path/to/energyplus --output outputs/ashrae140 --check
```
