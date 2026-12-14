# Operating zones and unconditioned parts

EnergyPlus runs every zone Core resolves with its own operation. RC's ISO
52016-1 model keeps one zone of its network per distinct operation instead.
This page says how those zones are formed and what they report.
`thermal_model="iso13790_5r1c"` refuses these buildings.

## When a building has several zones

| Building | Zones in the RC network |
| --- | --- |
| One use and airflow everywhere | `main` (plus `basement` if it is conditioned): the ordinary paths, unchanged |
| `zone_uses` give some Core zones another use or airflow | One zone per distinct use and airflow: `main_1`, `main_2`, … |
| A common-space use or airflow resolved by Core | The same rule: common zones differ in operation, so they form their own zone |
| A detached building part with `conditioned=False` | `unconditioned_<part>`: a free-floating zone |
| Cold attic, unconditioned basement | Their own free-floating zones, see [roofs and basements](roofs-and-basements.md) |

Core zones with the same use and airflow are merged, also across storeys.
Zones are numbered in the order of their first Core zone name;
`result.diagnostics["domain_reduction"]["domains"]` lists the Core zones of each.

```python
building = Building(
    preset="illustrative-reference",
    geometry=GeometrySpec.from_footprint(
        Footprint.rectangle(10, 8), storeys=3, storey_height_m=3,
    ),
)
building.zone_uses = (ZoneUseSpec(
    zone_name="main_main_0",
    use=building.operation.updated(heating_setpoint=ScheduleSpec.constant(16)),
    source="declared illustrative ground-floor shop",
),)
result = simulate_building(building, weather=weather, settings=settings)
result.hourly["main_1_indoor_temperature_c"]      # the ground floor
result.scalars["main_2_space_heating_demand_kwh"]  # the two storeys above
```

## How the zones are built

- Core's resolved surfaces say which zone each face of a physical element is
  in. An element whose faces lie in several operating zones is divided by area.
- A floor or wall between two operating zones is one five-node element with a
  face in each zone. For a floor, the zone above holds the inner face.
- Core's partitions between perimeter and core zones have no material; in
  EnergyPlus they are air boundaries. RC models them as a massless partition
  with the ISO surface films of the two zones.
- Each conditioned zone has its own schedules, gains, airflow, heat recovery
  and thermostat. All thermostats are solved together each hour.
- An unconditioned part has no occupants, equipment, air exchange or HVAC. Its
  walls, roof, windows and floor keep their solar gains and ground boundary.
- The attic belongs to the zone under most of its floor; other zones under the
  same attic are joined to it through their share of the ceiling.
- With ISO 13370 ground, a slab divided between operating zones is calculated
  whole and each zone takes its floor-area share of the coefficients. An
  unconditioned part uses the monthly outdoor temperature as its indoor
  reference.

## Results

Building totals are the sums over the conditioned zones, and
`indoor_temperature_c` is their volume-weighted mean. Each conditioned zone
adds `<zone>_indoor_temperature_c` and `<zone>_space_heating_demand_kwh`; each
unconditioned part adds `<zone>_air_temperature_c`. FVP, heating delivery and
PV run once for the building through Core's delivery step.
`interzone_heat_to_<zone>_w` is reported only for the main and
conditioned-basement pair.

## Agreement with EnergyPlus

On the illustrative reference building in Gothenburg (three storeys,
EnergyPlus 24.2, `ground_policy="conductance_multiplier"`), RC annual heating
relative to EnergyPlus is:

| Case | RC / EnergyPlus |
| --- | ---: |
| One operation (reference) | 0.926 |
| Ground floor at 16 °C | 0.938 |
| Ground floor at 16 °C and a detached unconditioned garage | 0.939 |
| Top floor at 16 °C under a cold attic | 0.892 |
| Ground floor at 16 °C over an unconditioned basement | 1.042 |
| Perimeter and core zoning, ground-floor core at 16 °C | 0.951 (0.942 with one operation) |

Separate zones move the ratio by about one percentage point against the same
building with one operation. Over the year the 16 °C ground floor is 0.7 K
warmer than in EnergyPlus and the garage 2.1 K warmer. These are single buildings, not a
benchmark set.

## Limits

- Core does not yet pass apartment zoning or attached unconditioned parts to
  either engine, so RC cannot be given them.
- Per-zone output names are not listed by `output_capabilities`.
