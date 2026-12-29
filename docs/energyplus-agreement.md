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
| Annual heating, simple buildings | Total 0.97–1.01 × E+, 38 of 38 cases within ±20 % | Illustrative-reference geometry, seven archetypes, three fabric states, Gothenburg |
| Annual heating, varied climates and forms | Total 1.08 × E+, median case 1.06, 52 of 66 cases within ±20 % | Six climates, three archetypes, two forms |
| Annual sensible cooling | Total 1.00 × E+ (stress cases, 58 of 63 within ±20 %) | Sensible coil energy only; RC has no latent load |
| Free-floating temperature | Median hourly RMSE 0.84 K, r 0.997 | Stress cases |
| Annual heating, real Swedish stock | **0.85 × E+ for single-family houses, 0.94 × for multifamily**, lowest in the Advanced state (0.75 and 0.87) | Two catalogue cohorts, before the slab-edge ground (not yet rerun) with multi-part geometry, cold attics, ISO 13370 ground against Kiva |
| Annual heating, catalogue stand-in cohorts, current default | **Single-family 0.98 × E+, multifamily 0.98 ×**; Advanced 0.97 × and 0.91 × | 144 buildings assembled through the record policy for the same two cohorts and states |
| Annual delivered energy, EPSM sample buildings | Baselines within 1 % of E+; renovated states 0 to −6.6 % (most after envelope insulation on the 1950s block); packages rank the same | One 1970s house and two multifamily blocks, three packages: EPSM's quickstart (`scripts/run_examples.py --quickstart` in epsm), 15 December 2026 |
| Ranking buildings and settings | Spearman 0.95–1.00 per input response | The two real-stock catalogue cohorts |
| Response size | Setpoint and gains close in % terms; added ventilation with high-efficiency recovery about 1.2 × E+ in absolute terms (Advanced) | The two real-stock catalogue cohorts |

**In short:** on clean, simple geometry RC agrees with EnergyPlus within a few
per cent on annual heating and cooling. On catalogue buildings assembled the
way register records are, RC's default (ISO 13370 ground with the slab edge,
#163, lagged behind outdoor air by the ISO 13370 Table H.2 phase difference, #180,
sun on the ground surface, #199, and heat recovery decided within the hour, #176)
sits at EnergyPlus's level: newer single-family houses 0.98 × (Advanced 0.97 ×)
and multifamily 0.98 ×, though multifamily Advanced is 0.91 ×. It ranks
buildings and settings much as EnergyPlus does. The older real-stock figures
(0.85 × and 0.94 ×, lowest in efficient, high-recovery buildings) predate the
slab edge and have not been rerun. Use RC for screening, ranking and
sensitivity; confirm absolute levels and close decisions with EnergyPlus. What
is still open is listed under
[Open for the next release](#open-for-the-next-release).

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
  5.5 %). The real-stock cohort figures below predate that change. The
  stand-in cohorts show its effect on catalogue buildings.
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
Gothenburg weather. `results/summary.md` (rerun 15 December 2026 with the
same-hour recovery rule, #176) reports ISO 52016-1 variants with recovery
`when_beneficial`: heating totals 0.97–1.01 × E+, 38 of 38 cases within ±20 %,
hourly r 0.98–0.99.

### Stress cases

`benchmarks/iso52016/stress_energyplus.py`: 144 cases in six climates
(Gothenburg, Kiruna, Malmö, Chicago, Golden, Tampa), three archetypes and two
forms, conditioned and free-floating. `results/stress_summary.md` (rerun
15 December 2026): heating total 1.08 × E+ (median case 1.06, 52 of 66 within
±20 %), sensible cooling 1.00 × (58 of 63 within ±20 %), free-floating median
RMSE 0.87 K. Both reruns also carry the changes since the last run (Core dev
and the slab-edge ground), so the change from the earlier figures is not the
recovery rule alone. Overhang,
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

These figures predate the slab-edge ground (#163, #167). Rerunning the real
stock needs the national building database, so it is listed in #171. Per-building tables are kept with the study team. The standing benchmark that
#104 asks for will make these figures reproducible from the repository.

### Catalogue stand-in cohorts (current default)

`benchmarks/catalogue/compare_energyplus.py` stands in for the two cohorts
above and can be rerun from the repository (#171). It assembles 144 buildings
from footprints through EPSM's `ubem_v1` record policy, the route register
records take: single-family houses built in 2008 and 2016 (one and two storeys,
cold attic) and multifamily blocks built in 1988 and 1993 (three and four
storeys, flat roof or cold attic). Each footprint is a plain or L-shaped
rectangle in two orientations, and each building is run in the Existing,
Standard and Advanced states with Gothenburg 2023 weather. RC runs with
`RCEngine`'s default and, for comparison, with the conductance multiplier
everywhere. `results/summary.md` holds the run (RC 0.13.0 dev, EnergyPlus 24.2,
15 December 2026; RC rerun with the declared foundation wall, #172, the
same-hour recovery rule, #176, and the lagged ground loss, #180, rerun in full
at the release freeze on 16 December 2026 against the dev heads of RC, Core,
Data, epsm and epsm_db, with every case's EnergyPlus and RC heating
unchanged; RC rerun on 16 December 2026 with the ISO 13370:2017 Table H.2
phase lag, #180, and sun on the ground surface, #199):

| Cohort | All | Existing | Standard | Advanced | Multiplier, all |
| --- | ---: | ---: | ---: | ---: | ---: |
| Single-family (48 cases) | 0.98 | 0.98 | 0.99 | 0.97 | 0.84 |
| Multifamily (96 cases) | 0.98 | 1.00 | 0.97 | 0.91 | 0.96 |

- With the multiplier, the stand-ins reproduce the real-stock pattern
  (single-family 0.87 against 0.85, multifamily 0.97 against 0.94, lowest in
  the Advanced single-family state). That suggests they are a fair proxy.
- Single-family: the ubem_v1 policy gives these houses an insulated slab-edge
  beam, a declared foundation wall. Since #172 the ISO 13370 ground takes it
  (no case falls back to the multiplier), and the cohort moves from 0.87 to
  1.00 × EnergyPlus; every case is within ±20 %.
- Multifamily: the edge-aware ground lifts the cohort to EnergyPlus's level,
  and every case is within ±20 %.
- Both cohorts overshot by about 15 % in the Advanced state. Most of it was heat
  recovery: RC took the recovery mode from the previous hour, so after an hour
  that recovery alone held at the setpoint it bypassed the exchanger and then
  heated. With the EnergyPlus same-hour rule (#176) multifamily Advanced moves
  from 1.16 to 0.97 × and single-family Advanced from 1.15 to 1.09 ×. Without
  recovery the multifamily block was already at 0.97 ×. For one
  single-family Advanced house, RC's annual floor and edge loss is within 6 %
  of Kiva's (2150 against 2030 kWh), but RC's follows outdoor air with no lag,
  while Kiva's peaks in March and stays high into summer. Over October–April
  RC lost about 190 kWh more through the ground. The edge now joins the ISO
  13370 terms and the external term lags by the phase difference of ISO
  13370:2017 Table H.2 (two months for these houses, whose insulated edge beam
  is vertical edge insulation; not fitted; #180), which brings the cohort
  from 1.07 to 1.00 ×.
- Sun on the ground surface (#199) warms the soil as Kiva's ground surface
  does. With the Table H.2 lag it lowers single-family from 1.00 to 0.98 × and
  multifamily from 0.99 to 0.98 ×. Measured with the earlier lag, it brought an
  unconditioned basement's June–August temperature to within 1 K of EnergyPlus
  (about 3 K before).
- Multifamily Advanced is 0.91 × with the lag and ground sun. These blocks
  declare no foundation wall, so Table H.2 gives one month; the expression RC
  used before the ISO text was checked gave about two months. For one multifamily block Kiva's
  annual floor loss is about 10 % above RC's (11 200 against 10 100 kWh). That
  shortfall is in the reference, not in RC (#186; see "Kiva's first year"
  below), so ground does not explain the Advanced gap.

### Per-storey excess

On the illustrative reference house (10 m × 8 m, Gothenburg), each storey
added between three and six storeys costs 3346 kWh a year in EnergyPlus and
3465 kWh in RC, 3.6 % more (#166). Removing one term at a time in both engines
splits it, per storey and year:

| Variant | EnergyPlus | RC | RC − EnergyPlus |
| --- | ---: | ---: | ---: |
| Reference | 3346 | 3465 | +119 (+3.6 %) |
| No windows | 3836 | 3819 | −17 |
| No infiltration or ventilation | 1385 | 1566 | +181 |
| No internal gains | 4200 | 4301 | +101 |
| No windows, no air exchange | 1123 | 1222 | +98 |
| No windows, no air exchange, no gains | 2415 | 2531 | +116 (+4.8 %) |

- Opaque walls: about +100 kWh. With only wall conduction left, RC loses
  4.8 % more.
- Air exchange: about −115 kWh. Infiltration and heat-recovery ventilation
  cost 2713 kWh in EnergyPlus and 2597 kWh in RC.
- Windows: about +135 kWh. Windows lower the EnergyPlus demand by 490 kWh and
  RC's by 354 kWh.

There is no single error: three terms of a few per cent each, two up and one
down. Splitting them further (exterior wall solar and long-wave, infiltration
density and recovery control, window film coefficients and solar use) is
left for the next release.

### Kiva's first year

Every EnergyPlus figure on this page comes from a one-year run, and in a
one-year run Kiva's floor loss has not settled (epsm_core#194). Core gives
Kiva a zero-flux deep ground at 40 m and a 40 m far field. With Core's soil,
that domain takes about 20 years to settle, and EnergyPlus initialises it only
once, before the run period. For a one-storey building held at 21 °C, the
annual floor loss falls year by year:

| Slab | Year 1 | Year 3 | Year 8 | RC (ISO 13370 + edge) | RC / Kiva, year 1 | RC / Kiva, year 8 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 10 × 8 m | 2761 kWh | 2539 | 2438 | 3352 | 1.21 | 1.37 |
| 30 × 12 m | 9228 | 8183 | — | 10011 | 1.09 | 1.22 (year 3) |
| 60 × 24 m | 26904 | 23369 | 21366 | 26150 | 0.97 | 1.22 |

The year-1 overstatement grows with slab size, which is why RC seemed to fall
short on large slabs. Kiva settles lower than ISO 13370 because it heats the
ground surface with sunlight (solar absorptivity 0.9). ISO 13370 and RC's edge
section put outdoor air at the surface instead. With the grade solar
absorptivity set to 0, year-1 Kiva loses 57 % more for every slab size.

On eight reference houses, one-year annual heating is −0.1 to +6.7 % (mean
+2.9 %) above a 30-year settled Kiva; two or three years halve or third that
(epsm_core#194). EPSM keeps one-year Kiva runs for this release and
documents the bias (decided 15 December 2026). RC's ground model, including
the edge term from #163, is matched to that one-year Kiva. Settling Kiva
would lower EnergyPlus heating and widen the ground gap until RC gained a
ground-surface solar term.

## Using RC meanwhile

When a study projects EnergyPlus results from RC, #104 recommends, until the
conductance and heat-recovery gaps close:

- for setpoint changes, scale the EnergyPlus baseline by RC's ratio;
- for additive inputs (air change, internal gains), add RC's absolute change in
  kWh to the EnergyPlus baseline.

## Open for the next release

These were triaged at the December 2026 release freeze. Each issue records
the gap and what would close it.

- **Per-storey excess** (#166): the three terms above, each a few per cent.
- **Real-stock rerun** (#171): the 2,202 + 1,566 building-state-years need the
  national building database on the lab machine.
- **Multifamily Advanced 0.91 ×** (#186): not the ground; the cause is not
  yet found.
- **RC as a search surrogate** (#102): the response to added ventilation with
  high-efficiency recovery is about 1.2 × EnergyPlus's in the Advanced state;
  the setpoint response slope is below 1 in absolute terms.
- **Standing agreement benchmark** (#104): the stand-in cohorts can be rerun
  from the repository; running them, or a lighter version, as a regular check
  is not set up yet.

## Related

#100 ground models, #186 Kiva start-up, #101 overhang response, #102 RC as a search surrogate,
#104 absolute agreement, coverage and throughput.
