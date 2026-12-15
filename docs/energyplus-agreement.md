# Agreement with EnergyPlus

This page states how closely RC's default model (ISO 52016-1, air control,
heat recovery `when_beneficial`, beam to floor) agrees with EnergyPlus 24.2
ideal loads, where that agreement holds, and the evidence behind it. All figures
are model-to-model comparisons on identical Core buildings and weather. They are
not validation against measurements, and EnergyPlus is a reference here, not the
truth.

## Summary

| Use | Agreement | Holds for |
| --- | --- | --- |
| Standard fabric tests | 40 of 40 ASHRAE 140-2020 Addendum b acceptance criteria met (EnergyPlus itself meets 39) | Single-zone fabric cases 600–950 |
| Annual heating, simple buildings | Total 0.94–0.97 × E+, 38 of 38 cases within ±20 % | Illustrative-reference geometry, seven archetypes, three fabric states, Gothenburg |
| Annual heating, varied climates and forms | Total 1.05 × E+, median case 1.03, 54 of 68 cases within ±20 % | Six climates, three archetypes, two forms |
| Annual sensible cooling | Total 1.00 × E+ (stress cases); 1.2–1.6 × on the Gothenburg set, where cooling is below 1 kWh/m² | Sensible coil energy only; RC has no latent load |
| Free-floating temperature | Median hourly RMSE 0.84 K, r 0.997 | Stress cases |
| Annual heating, real Swedish stock | **0.85 × E+ for single-family houses, 0.94 × for multifamily**, lowest in the Advanced state (0.75 and 0.87) | Two catalogue cohorts with multi-part geometry, cold attics, ISO 13370 ground against Kiva |
| Ranking buildings and settings | Spearman 0.95–1.00 per input response | Same two cohorts |
| Response size | Setpoint and gains close in % terms; added ventilation with high-efficiency recovery about 1.2 × E+ in absolute terms (Advanced) | Same two cohorts |

**In short:** on clean, simple geometry RC agrees with EnergyPlus within a few
per cent on annual heating and cooling. On real catalogue buildings it ranks
buildings and settings much as EnergyPlus does, but its annual heating is
biased low, by up to a quarter in efficient, high-recovery buildings, and the
bias varies with building type and state. A single correction factor cannot
remove it. Use RC for screening, ranking and sensitivity; confirm absolute
levels and close decisions with EnergyPlus until the work in #104 lands.

## Scope

What the comparison covers:

- Annual space heating and sensible cooling, hourly free-floating temperature
  and peak loads, from the same Core `Building`, weather file and operation in
  both engines.
- EnergyPlus ideal loads. RC is compared on the sensible supply energy, its own
  boundary. Latent cooling is excluded (7 % of the EnergyPlus total in
  Gothenburg, 43 % in Tampa).
- RC's defaults, chosen because they agreed best in these benchmarks; see
  [ISO 52016-1](iso52016.md) for each setting and its alternative.

What it does not cover:

- Heating systems, domestic hot water and delivered energy. Both engines take
  the same Core delivery step for those.
- Measured buildings. Agreement with EnergyPlus says nothing about agreement
  with metered energy.
- Ground: RC uses ISO 13370, EnergyPlus uses Kiva. Most of the low bias in
  the catalogue cohorts below came from the slab edge, which Kiva models and
  ISO 13370 alone does not (#100). RC now adds that edge loss (#163; see
  [ground heat transfer](ground.rst)): on simple slab-on-ground buildings the
  ratio moves from 0.85–0.98 to 1.00–1.09 (mean absolute difference 8 % to
  5.5 %). The cohort figures on this page
  predate that change and have not been rerun.
- Overhangs: RC's heating response to an overhang is about 1.5–1.7 × that of
  EnergyPlus (#101).

## Evidence

### ASHRAE 140 fabric cases

`benchmarks/bestest/` builds every Standard 140 thermal-fabric case as a Core
`Building` and runs it through both RC models and EnergyPlus.
`benchmarks/bestest/results/ashrae140.md` holds the latest run: ISO 52016-1
meets 40 of 40 acceptance criteria and 69 of 98 values fall inside the
example-result ranges; EnergyPlus meets 39 of 40 and 73 of 98. CI runs the
check, so a change that breaks a criterion fails before release.

### Studio-style buildings

`benchmarks/iso52016/compare_energyplus.py`: 38 buildings from the parameters
EPSM Studio exposes (seven archetypes, three fabric states, two orientations),
Gothenburg weather. `results/summary.md` predates the current defaults and
reports ISO 52016-1 variants with recovery `when_beneficial`: heating totals
0.94–0.97 × E+, 38 of 38 cases within ±20 %, hourly r 0.98. Cooling is small in
this climate (under 1 kWh/m² per building type), so its ratios of 1.2–1.6 rest
on little energy.

### Stress cases

`benchmarks/iso52016/stress_energyplus.py`: 144 cases in six climates
(Gothenburg, Kiruna, Malmö, Chicago, Golden, Tampa), three archetypes and two
forms, conditioned and free-floating. `results/stress_summary.md`: heating
total 1.05 × E+ (median case 1.03, 54 of 68 within ±20 %), sensible cooling
1.00 × (30 of 48 within ±20 %), free-floating median RMSE 0.84 K. Overhang,
self-shading and multi-zone results are in the same folder.

### Catalogue cohorts

Two cohorts of real Swedish buildings were run in both engines through the
record runner with released catalogue values: single-family houses of the
2006–2021 era and multifamily blocks of the 1986–1995 era, each in the
Existing, Standard and Advanced states over measured weather years (RC 0.12.2,
EnergyPlus 24.2 with Kiva). Inputs were checked field by field on a sample
house. The findings are recorded in #102 and #104:

| Cohort | All | Existing | Standard | Advanced |
| --- | ---: | ---: | ---: | ---: |
| Single-family (2,202 building-state-years) | 0.85 | 0.88 | 0.87 | 0.75 |
| Multifamily (1,566 building-state-years) | 0.94 | 0.99 | 0.92 | 0.87 |

- RC's heat loss per kelvin appears 10–20 % lower than EnergyPlus's: its
  absolute response to a setpoint change has a slope of about 0.87. This most
  likely explains the low level.
- Additive loads (ventilation, internal gains) agree well in absolute terms.
- Added ventilation with η 0.80 heat recovery in the Advanced state adds about
  1.2 × the heat in RC.
- After #103, a few multi-part buildings still do not run in RC (heated
  basements under several parts, shared walls); EnergyPlus runs them.

Per-building tables are kept with the study team. The standing benchmark that
#104 asks for will make these figures reproducible from the repository.

## Using RC meanwhile

When a study projects EnergyPlus results from RC, #104 recommends, until the
conductance and heat-recovery gaps close:

- for setpoint changes, scale the EnergyPlus baseline by RC's ratio;
- for additive inputs (air change, internal gains), add RC's absolute change in
  kWh to the EnergyPlus baseline.

## Related

#100 ground models, #101 overhang response, #102 RC as a search surrogate,
#104 absolute agreement, coverage and throughput.
