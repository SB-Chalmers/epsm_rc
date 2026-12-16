# Cold attics and basements

Core owns physical geometry, construction assignments and zone operation. RC
reduces those explicit inputs; it does not infer a basement depth, heating
setpoint, attic ventilation rate, roof construction or ground temperature.

A conditioned basement is a second, separately controlled domain. This
preserves declared basement operation, including an 18 °C basement below a
20 °C main programme. An unconditioned basement is a zone without heating or
cooling. Both thermal models support conditioned basements and cold attics;
only ISO 52016-1 supports unconditioned basements:

| | ISO 52016-1 (default) | ISO 13790 5R1C |
|---|---|---|
| Conditioned basement | Second zone of one node network; the separating floor is one five-node element with a face in each zone | Second 5R1C domain coupled through a floor conductance |
| Unconditioned basement | Free-floating zone with its own air node, slab and buried-wall node chains and ground boundary | Not supported |
| Cold attic | Unconditioned zone with air node, roof and gable node chains and per-face solar (`cold_attic_policy="unconditioned_zone"`, default) | Quasi-steady buffer without attic storage (`cold_attic_policy="quasi_steady_buffer"`) |

EnergyPlus models all three spaces as zones, which the ISO 52016-1 treatment follows.
Against EnergyPlus the two models agree within a few percent on heating; see
`benchmarks/iso52016/results/zones_summary.md` for zone temperatures and cooling.

```python
from epsm_core import Building, Footprint
from epsm_core.specs import GeometrySpec, RoofSpec, ScheduleSpec, UnconditionedExchangeSpec, ZoneUseSpec
from epsm_rc import RCSettings

building = Building(
    preset="illustrative-reference",
    geometry=GeometrySpec.from_footprint(
        Footprint.rectangle(10, 8),
        storeys=3,
        storey_height_m=3,
        roof=RoofSpec(shape="gable", pitch_deg=30),
        basement_depth_m=2.5,
        basement_conditioned=True,
    ),
    unconditioned_exchange=(
        UnconditionedExchangeSpec(
            zone_kind="attic",
            outdoor_air_ach=0.5,
            source="declared illustrative attic exchange",
        ),
    ),
)
building.operation = building.operation.updated(
    heating_setpoint=ScheduleSpec.constant(20),
)
building.zone_uses = (
    ZoneUseSpec(
        zone_kind="basement",
        use=building.operation.updated(heating_setpoint=ScheduleSpec.constant(18)),
        source="declared illustrative basement control",
    ),
)
settings = RCSettings(  # ISO 52016-1 with an unconditioned attic zone (defaults)
    airflow_policy="sensible_only_unlimited_supply",
    ground_policy="conductance_multiplier",
)
legacy = RCSettings(  # the 5R1C reduction of the same building
    thermal_model="iso13790_5r1c",
    airflow_policy="sensible_only_unlimited_supply",
    ground_policy="conductance_multiplier",
    cold_attic_policy="quasi_steady_buffer",
)
```

The named preset and numerical values are illustrative assumptions. The Core
snapshot retains the same explicit controls and attic exchange when compiled for
EnergyPlus. `examples/14_roofs_and_basements.ipynb` runs this public interface with
packaged weather and inspects the domain diagnostics.

## ISO 52016-1 zones

With the default `thermal_model="iso52016_1"` the main space, a conditioned
basement and each cold attic are zones of one ISO 52016-1 network
(`docs/iso52016.md`). Domain selection, gains, airflow, ground and solar
preparation are the same as for 5R1C below; only the thermal coupling differs.

- The separating floor keeps its layer resistance and full capacity as one
  five-node element. Its upper face is in the main zone and its lower face in
  the basement, both with the Table 25 downward-flow coefficients; no
  `interzone_floor_surface_resistance_m2_k_w` or capacity split is needed.
- Both thermostats are solved together each hour, so a held basement setpoint
  and a floating main space (or the reverse) are exact.
- The attic air node holds only air. The declared exchange (hourly fraction
  schedules are allowed) sets its ventilation conductance. An attic without a
  declared exchange has no outdoor air exchange, as in EnergyPlus. Roof and gable faces
  keep their resolved tilt, azimuth, area and construction; they receive Perez
  plane-of-array solar on their absorptance and the sky term with the attic's
  sky view factors. The ceiling's lower face is in the main zone and its upper
  face in the attic (upward-flow coefficients). The Core top uplift is a bridge
  conductance between the two air nodes.
- Results add `attic_air_temperature_c` (numbered when several attics exist)
  next to `main_indoor_temperature_c` and `basement_indoor_temperature_c`.
  `interzone_heat_to_main_w` and `interzone_heat_to_basement_w` report the heat
  conducted through the middle of the separating floor.

## Conditioned attics

A heated attic room (`RoofSpec(topology="conditioned_attic")`) is part of the
main heated space in both thermal models. Core's roof and gable walls are its
envelope, and its floor area and volume are in Core's conditioned totals.
There is no attic air node and no attic reduction. With its own `zone_uses`
entry the attic becomes an [operating zone](operating-zones.md) (ISO 52016-1
only). On a two-storey reference house with a 35° gable roof in Gothenburg, RC
gives 0.90 of EnergyPlus annual heating; the same house with a flat roof gives
0.89.

## Unconditioned basements

A basement with `basement_conditioned=False` (Core's default) is a
free-floating zone of the ISO 52016-1 network, one per building part.
`thermal_model="iso13790_5r1c"` refuses the building.

```python
building = Building(
    preset="illustrative-reference",
    geometry=GeometrySpec.from_footprint(
        Footprint.rectangle(10, 8),
        storeys=2,
        storey_height_m=3,
        basement_depth_m=2.5,
    ),
    unconditioned_exchange=(
        UnconditionedExchangeSpec(
            zone_kind="basement",
            outdoor_air_ach=0.3,
            source="declared illustrative basement exchange",
        ),
    ),
)
result = simulate_building(building, weather=weather, settings=settings)
result.hourly["basement_air_temperature_c"]
```

- The slab, buried walls and basement partitions belong to the basement zone.
  They contribute nothing to the conditioned floor area, volume or gains.
- The floor above the basement is one five-node element with its upper face in
  the main zone and its lower face in the basement. Core's `basement_ceiling`
  thermal-bridge uplift is a conductance between the two air nodes.
- The basement air node takes the declared outdoor exchange
  (`UnconditionedExchangeSpec(zone_kind="basement", ...)`, hourly fraction
  schedules allowed). Without a declaration there is no exchange, as in the
  EnergyPlus model Core writes.
- The slab and walls take the selected `ground_policy`. With
  `iso13370_periodic_approximation` the coefficients are those of a heated
  basement of the same geometry (ISO 13370:2017 7.3). The equivalent monthly
  ground temperature needs an indoor reference; for this zone it is the
  basement's own monthly temperature from a heat balance of floor above,
  ground and air exchange (the balance of ISO 13370:2017 7.4 with the monthly
  periodic terms), reported in `basement_reduction`.
- Results add `basement_air_temperature_c` (numbered when detached parts each
  have a basement) and the `basement_reduction` diagnostic.
- Walls above grade (Core's `basement_wall_above_grade_m`, epsm_rc#150) are
  ordinary walls of the basement zone to outdoor air, with solar gains on their
  facade. Only the depth below grade enters the ground policy, and the monthly
  ISO 13370 balance adds their conductance beside the air exchange.
  `basement_reduction` reports `exposed_wall_area_m2` and
  `exposed_wall_conductance_w_k`. The same input works for conditioned basements.
- Limits: windows and doors in the basement, and faces to outdoor air other than
  walls, are rejected. With ISO 13370 a basement under several building parts is
  rejected, as for conditioned basements.

On the illustrative reference building in Gothenburg (two storeys, 2.5 m
basement, ISO 13370 ground against EnergyPlus Kiva), annual heating is
1.02 × EnergyPlus with a sealed basement and 1.03 × with 0.5 air changes per
hour. With sun on the ground surface (#199) the basement's June–August air
temperature is within 1 K of EnergyPlus; with outdoor air as the ground's
external environment it was about 3 K too cool.
1.04 × EnergyPlus with a sealed basement and with 0.5 air changes per hour.
hour (rerun 16 December 2026 with the ISO 13370 Table H.2 basement lag of one
month, #180; 1.03 × without it).

The same house with 0.3 air changes per hour and 1.0 m of basement wall above
grade gives 1.03 × EnergyPlus, as it does fully buried; raising the walls adds
71 kWh a year in EnergyPlus and 69 kWh in RC. The basement's annual mean air
temperature is 0.7 K below EnergyPlus (0.9 K fully buried), most of it in summer.
With a conditioned basement (RC defaults) RC gives 0.95 × EnergyPlus with 1.0 m
above grade and 0.94 × fully buried (both about 0.01 lower with the one-month
basement lag).
The basement air is 0.7–0.8 K colder than in EnergyPlus on average, with an
hourly RMSE of 1.8–2.4 K. This is one building, not a benchmark set.

The sections below describe the 5R1C reductions.

## Conditioned basement reduction (5R1C)

Core's resolved zone inputs select the use, airflow, conditioned volume and load
reference area for each thermal zone. RC aggregates equal main-space programmes
into one domain and equal basement programmes into another. Different controls
within either group, apartment/common-space programmes and a whole-building zone
that merges both physical regions are rejected explicitly. Per-storey or reviewed
perimeter/core zoning can retain both regions. Exact-zone or kind assignments
remain supported when their selected programmes agree within each group.

Each domain has independent thermal storage, schedules, sensible internal gains,
airflow, ground exchange and ideal unlimited heating/cooling control. The initial
mass/surface/air temperatures equal that domain's first-hour heating setpoint;
there is no additional warm-up year. Full hourly calendars, including leap days,
are retained. Ideal-load availability is applied separately to each domain.
A finite shared HVAC capacity is not supplied by the supported Core interface;
detailed HVAC remains unsupported. FVP, heating delivery and PV are added once
for the whole building through Core's shared delivery step, so a heat pump's
capacity and each PV system count once across both domains.

The separating floor provides conductance
`H12 = area / (sum(layer R) + surface R)`. The declared combined room-side
surface resistance is `interzone_floor_surface_resistance_m2_k_w`, initially
0.27 m² K/W (0.17 + 0.10). This is an explicit reduction assumption. Internal
floor transmission receives no exterior thermal-bridge uplift. Heat entering
one air node is exactly the heat leaving the other.

For each hour, independent zero-load and reference-load trials determine each
5R1C model's linear response. The coupled air-node equations and heating/cooling
active sets are solved together. Trials share the previous state; only the final
coupled solution advances the two storage states. The existing single-domain
calculation remains in place for buildings without basements.

The separating floor remains one physical installed element. Its existing
one-room-side, depth-limited active capacity is divided equally between the two
models, conserving the prior active-capacity total. This is a lumped storage
approximation, not a detailed transient two-face floor model. Basement slab and
walls belong to the basement domain. Both slab and buried walls receive the
selected ground approximation once; the internal ceiling does not become another
ground-exposed slab.

Delivered heat and fan electricity use each domain's selected reference area and
airflow. Their hourly energies are summed. The top-level indoor temperature is a
volume-weighted reporting value; separate `main_indoor_temperature_c` and
`basement_indoor_temperature_c` channels retain the controls. Interzone exchange
is reported in watts and is not added to purchased energy or heating demand.

## Finite cold-attic reduction (5R1C)

5R1C cold attics require `cold_attic_policy="quasi_steady_buffer"` and a
sourced `UnconditionedExchangeSpec(zone_kind="attic", ...)`. An explicit zero rate
means a sealed scenario. A missing declaration stays missing. The current buffer
supports constant exchange fractions; varying exchange schedules are rejected.

Core's public resolved surfaces supply the true roof/gable areas, orientations,
construction owners and attic volume. The attic's steady air balance is

```
Hc (Tc - Ta) + (Hs + Hv) (To - Ta) + Qshell = 0
Heq = Hc (Hs + Hv) / (Hc + Hs + Hv)
f = Hc / (Hc + Hs + Hv)
```

`Hc` is ceiling conductance, `Hs` is outdoor shell conductance, and `Hv` is the
explicit attic air-exchange conductance. Ceiling loss becomes
`Heq (Tc - To) - f Qshell`. A sealed attic retains finite shell resistance;
very large ventilation tends towards the ceiling's outdoor-temperature limit.
No infinite ventilation is assumed.

Actual sloped shell orientations receive the selected Perez solar and sky
exchange. Their sol-air forcing reaches the conditioned domain through `f`;
the internal ceiling does not also receive fictitious flat-roof solar/sky forcing.
Adiabatic shell portions receive no outdoor forcing. Ceiling storage is retained
on the conditioned side. Attic air, roof and gable storage are explicitly omitted
by this quasi-steady buffer. This approximation can differ from EnergyPlus's
transient attic, especially in summer or for heavy roof construction.

The result records `attic_reduction`, `domain_reduction`, per-domain diagnostics,
physical input hashes and the selected policy. Software balance tests and real
EnergyPlus acceptance cases check conservation and shared input handling. They do
not establish accuracy against a measured building's EPC.
