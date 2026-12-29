# Unreleased (after the year-end release)

- Reveals, fins and balconies shade the Perez sky as overhangs now do: circumsolar light takes the pane's sunlit share, the horizon band its own share and only the isotropic sky the sky view share. In ASHRAE 140 Case 630 the monthly transmitted-solar ratio to Case 620 is within 0.006 of EnergyPlus's. (#204)

- Overhangs shade the Perez sky as EnergyPlus does: the circumsolar part takes the beam factor, the horizon band is kept and only the isotropic part takes the sky-diffuse factor. RC's heating response to an overhang moves from 1.6 × to about 1.25 × EnergyPlus's on the 54-case benchmark (cooling 0.9 ×). Plane irradiance from the Perez model now also carries `poa_circumsolar` and `poa_horizon`. (#101)
- Unconditioned basements may have walls above grade (Core's
  `basement_wall_above_grade_m`). Those walls are walls of the basement zone to
  outdoor air, with solar gains, and only the depth below grade enters the ground
  policy. On the reference house with 1.0 m above grade RC gives 1.03 × EnergyPlus
  heating, the same as fully buried. Needs epsm_core with epsm_core#221. (#150)

# Unreleased

## Courtyard buildings use the ISO 13370 ground model

**Changed result.** ISO 13370 refused a ground floor with a hole, so the default engine
used the ground conductance multiplier for buildings with an enclosed courtyard. Such a
floor now uses ISO 13370, with the edge along the courtyard counted as exposed, as in
EnergyPlus. The heating of an example school from 1930 falls from 228 to 177 kWh/m²
(EnergyPlus 177). Newer, insulated buildings change by a few per cent at most.
Buildings without a courtyard are unchanged. (#231)

## Shared walls keep the ISO 13370 ground model

**Changed result.** The default engine used the ground conductance multiplier for any
building with party walls, because ISO 13370 refused them. Marking a shared wall
could then raise the heating, by about 60 % in an example with uninsulated floors
against the ground. Party walls above grade now keep ISO 13370: the contact is adiabatic above
grade and the foundation keeps its whole exposed perimeter, as in EnergyPlus.
Buildings without party walls are unchanged. (#229)

## Basements partly above grade

Unconditioned basements may have walls above grade (Core's
`basement_wall_above_grade_m`). Those walls are walls of the basement zone to
outdoor air, with solar gains, and only the depth below grade enters the ground
policy. On the reference house with 1.0 m above grade RC gives 1.03 × EnergyPlus
heating, the same as fully buried. Needs epsm_core with epsm_core#221. (#150)

## Publishing to PyPI

`native-wheels.yml` is now `release.yml`. Besides the four abi3 wheels (Linux,
macOS arm64 and x86_64, Windows) it builds and checks the sdist, and a `v*` tag
publishes the wheels and the sdist to PyPI by trusted publishing (GitHub
environment `pypi`, no stored token) after checking that the tag names the package
version. `pip install epsm_rc` then needs no Rust toolchain on these platforms. (#131)

## Saved settings load with RCSettings.from_dict

`RCSettings.from_dict(values)` rebuilds settings from a dictionary, such as one
saved with a study. It also reads settings saved by earlier releases (a
`policy_version` profile name, the former keyword names and option values), so saved
work keeps loading while `RCSettings(...)` takes only the current names. The engine
uses it whenever `settings` is given as a dictionary. `RCSettings(...)` no longer
accepts the old names with a warning. `Building.readiness` is called without
`weather`, which Core ignored (epsm_core#229). (#218)

## estimate_window_orientation_split uses aspect_ratio

`epsm_rc.solar.estimate_window_orientation_split(total, aspect_ratio)` ignored
`aspect_ratio` and always split the window area equally. It now gives the north and
south facades `aspect_ratio / (1 + aspect_ratio)` of the area (the long facades when the
ratio is above 1) and splits the rest between east and west. A ratio of 1 gives the old
equal split; a ratio of zero or below raises `ValueError`. (#213)

## Renamed or removed

The top level of `epsm_rc` is now a short list: `RCEngine`, `RCSettings`,
`simulate_building`, `preflight`, `output_capabilities`, `PreparationCache`,
`Building5R1C`, `EngineComparison` and `prepare_engine_comparison`. `RCEngine` is new
at the top level; it is what `epsm_core.engine("rc")` returns. The other names are
imported from their modules. The objects are the same; only the import line changes.
There are no deprecated aliases. (#169)

| Old name | Replacement |
| --- | --- |
| `epsm_rc.ThermalModel`, `ControlTemperature`, `WindowOptics`, `SolarTime`, `HeatRecovery` | `epsm_rc.options.<name>` |
| `epsm_rc.VentilationSystem`, `ThermalBridgeClass`, `ConstructionLayer`, `Construction`, `calculate_thermal_mass_from_constructions`, `estimate_ground_temps_from_air` | `epsm_rc.iso13790.<name>` |
| `epsm_rc.SolarGainsCalculator`, `simplified_solar_gains`, `estimate_window_orientation_split` | `epsm_rc.solar.<name>` |
| `epsm_rc.EPWData`, `load_epw`, `get_temperature`, `get_irradiance` | `epsm_rc.weather.<name>` |
| `epsm_rc.BuildingTABULA`, `ClimateData`, `ThermalMassClass` | `epsm_rc.tabula.<name>` |
| `epsm_rc.ParametricBuilding`, `get_5r1c_params` | `epsm_rc.parametric.<name>` |
| `epsm_rc.BuildingClass`, `epsm_rc.iso13790.BuildingClass`, `THERMAL_CAPACITANCE`, `MASS_AREA_FACTOR` | Removed (#212). Give the ISO 13790 Table 12 values directly: `Building5R1C(thermal_capacitance_j_m2k=..., mass_area_factor_override=...)`, for example 165 000 J/m²K and 2.5 for medium |
| `Building5R1C(building_class=...)` | Removed (#212); passing it raises `TypeError`. Use `thermal_capacitance_j_m2k` and `mass_area_factor_override`. Without either, the medium class (165 000 J/m²K, 2.5 × floor area) is still the default |
| `ParametricBuilding(thermal_mass_class=...)` | Removed (#212). It had no effect beyond a deprecation warning; set `thermal_capacitance_j_m2k` instead. `epsm_rc.tabula.ThermalMassClass` is unchanged |
| `RCSettings.from_policy(name, ...)` | Removed (#218). Pass the choices: `epsm_rc_5r1c_v1` is `RCSettings(thermal_model="iso13790_5r1c", window_optics="constant_shgc", solar_time="hour_start", heat_recovery="always")`; `v2` uses `window_optics="angular"`, `solar_time="midpoint"` |
| `RCSettings(policy_version=...)`, `RCSettings(window_optics_method=, solar_time_reference=, heat_recovery_control=, iso52016_control_temperature=)` | Removed from the constructor (#218); use `window_optics`, `solar_time`, `heat_recovery`, `control_temperature`. A saved settings dictionary that still has them loads with `RCSettings.from_dict(saved)`, which is what the engine uses for a settings dict |
| Option values `iso52016_1_hourly`, `simple_glazing_angular_v1`, `interval_midpoint`, `load_dependent_bypass`, `continuous` | Refused by `RCSettings` and `<Option>.parse` (#218); use `iso52016_1`, `angular`, `midpoint`, `when_beneficial`, `always`. `RCSettings.from_dict` still reads them from saved settings |
| `epsm_rc.heating.HeatPump(...)` factory | Removed (#218). Choose `HeatPumpHPLib` or `HeatPumpCarnot` explicitly |

Printing an `RCEngine` or an `EngineComparison` now gives one short line that ends
with a suggested next step.

## Other changes

**Runs without a `PreparationCache` reuse parsed weather.** The weather-only
preparation (calendar check, parsed weather, solar geometry, plane irradiance)
is shared through a small read-only cache for the process. It is keyed by the
weather checksum, calendar, climate and settings, as an explicit cache is. A
loop over buildings on one weather file no longer parses the EPW on every run:
a reference house goes from 0.57 s to 0.16 s per run, and a catalogue stand-in
from 0.90 s to 0.45 s. `epsm_rc.platform.clear_default_weather_cache()` empties
the cache (#193).

**ISO 13370 ground loss now lags outdoor air by the phase difference of ISO
13370:2017 Table H.2, and the slab edge joins the ISO terms, so heating-season
ground loss falls.** The soil's storage delays the ground loss: EnergyPlus
Kiva's floor loss peaks in March. RC's monthly ground forcing had no phase
offset, and the slab edge followed hourly outdoor air. The external periodic
term is now delayed by beta from Annex H, Table H.2: 1 month for a slab on
ground with no edge insulation (or internal horizontal edge insulation), 2
months with vertical or external edge insulation, 1 month for heated and
unheated basements, 0 for suspended floors; the internal lead alpha is 0.
`epsm_rc.ground.external_phase_lag_months(floor_type, edge_insulation)` returns
it, and `external_lag_months` in `monthly_ground_heat_flows` and
`unheated_basement_temperatures` applies it. A declared foundation wall
(Core's `footing_wall`) that resists heat better than the soil it replaces
counts as vertical edge insulation; `diagnostics["ground_reduction"]
["edge_insulation"]` reports the choice. The edge is an ISO 13370 junction in
the steady and periodic terms, reaching the same monthly environment through a
perimeter strip (ISO 52016-1) or the floor conductance (5R1C). Annual ground
loss is unchanged. Catalogue stand-ins: single-family 1.07 → 1.00 × EnergyPlus
(insulated edge beam, 2 months), multifamily 1.00 → 0.99 × (1 month; Advanced
0.92 ×); illustrative reference houses within 1–4 % (mean 2.4 %). (#180)

**ISO 52016-1 now decides heat recovery within the hour, as EnergyPlus ideal loads
do, so heating falls in low-load buildings with high-efficiency recovery.** With
`heat_recovery="when_beneficial"` (default), recovery is used only in heating or
cooling mode. The mode used to come from the previous hour, so after an hour that
recovery alone held at the setpoint, recovery switched off and the zone was
heated. Now each hour is solved with the exchanger bypassed, and a zone that would
then need heating (or cooling) recovers in that hour, the EnergyPlus rule. In the
catalogue stand-ins, multifamily blocks in the Advanced state move from 1.16 to
0.97 × EnergyPlus and single-family houses from 1.15 to 1.09 ×; buildings without
recovery do not change. 5R1C keeps the one-hour lag. (#176)

**ISO 13370 ground now takes a declared foundation wall, so newer single-family
houses no longer fall back to the conductance multiplier.** EPSM's `ubem_v1`
record policy gives single-family houses with an insulated slab an insulated
edge beam: Core's `FoundationSpec.footing_wall` with a depth below the slab. RC
refused it and used the multiplier. The slab-edge section now takes the declared
wall's layers and depth, as EnergyPlus Kiva does, and the ISO 13370 floor terms
are unchanged. For a 150 mm concrete slab on insulation the edge transmittance
falls from 0.47 to about 0.21 W/(m·K) with that beam. In the catalogue
stand-ins, single-family heating moves from 0.87 to 1.10 × EnergyPlus. A
declared wall under a basement and footing blocks are still refused. (#172)

**`RCEngine` now uses ISO 13370 ground with the slab-edge loss by default, so
its heating results rise.** Without settings the engine used a fixed 0.5
ground multiplier, which left it up to 15 % below EnergyPlus on low buildings.
`DEFAULT_SETTINGS` now selects `iso13370_periodic_approximation` with a 0.3 m
wall at grade. Where ISO 13370 cannot resolve a foundation, the default engine
falls back to the multiplier (`FALLBACK_SETTINGS`) instead of refusing the
building, and `diagnostics["ground_reduction"]["effective_method"]` names the
method used. Engines created with explicit settings, `simulate_building` and
`preflight` are unchanged. (#167)

**ISO 13370 ground now includes the slab-edge loss, so heating results rise.**
RC's annual heating was up to 15 % below EnergyPlus on low buildings because
Kiva models the uninsulated slab edge of Core's default foundation and the ISO
13370 slab equation does not. With
`ground_policy="iso13370_periodic_approximation"`, a slab on ground now gets a
linear edge transmittance from a two-dimensional steady calculation of Core's
slab layers, Kiva's default foundation wall and the soil (new module
`epsm_rc.slab_edge`, ISO 10211 procedure), applied as a conductance to outdoor
air in both thermal models. On the reference slab it is 0.47 W/(m·K). Across
eleven slab-on-ground comparisons RC moves from 0.85–0.98 of EnergyPlus to
1.00–1.09 (mean absolute difference 8 % to 5.5 %). Results with this ground policy change; other ground policies and
basements do not. `diagnostics["ground_reduction"]["slab_edge"]` reports the
value. (#163, #100)

**Conditioned attics now run.** Core's heated attic room under a pitched roof
(`RoofSpec(topology="conditioned_attic")`) was refused. In both thermal models
it is now part of the main heated space, with Core's roof and gable walls as
its envelope and Core's conditioned floor area and volume. An attic with its
own `zone_uses` entry becomes an operating zone. On a two-storey reference
house with a 35° gable roof RC gives 0.90 of EnergyPlus annual heating,
against 0.89 for the same house with a flat roof. (#154)

**A cold attic without a declared outdoor air exchange now runs.** RC required
`unconditioned_exchange` for every cold attic, while EnergyPlus runs such an
attic with no outdoor air. RC now does the same and records in
`attic_reduction` that no exchange was declared. (#156)

**RC's tests check readiness parity with EnergyPlus.** A new test runs Core's
`epsm_core.parity.readiness_gaps` against `RCEngine`, so a building EnergyPlus
accepts and RC refuses fails RC CI unless Core documents the case. (#157)

**RC is a Core engine.** `epsm_core.engine("rc")` returns `epsm_rc.engine.RCEngine`,
registered under the `epsm_core.engines` entry point. It has `check()`, `run()` and
`assumptions`, like Core's EnergyPlus engine, and works without options using
`DEFAULT_SETTINGS` (sensible-only airflow with unlimited supply, ground conductance
multiplier). `simulate_building` and `preflight` are unchanged. (#153)

**Buildings with measured windows now run.** Core's measured window polygons
(`FacadeSpec.measured_windows`) were refused. RC takes glazed areas from
Core's element inventory and shading panes from Core's resolved openings, both
of which carry measured windows, so the refusal is lifted. On a two-storey
reference house the ratio to EnergyPlus is the same with measured windows
(0.883) as with generated ones (0.885). (#142)

**Buildings with separately operated zones or a detached unconditioned part
now run.** RC refused `zone_uses` (other than a conditioned basement's),
common-space operation and unconditioned above-grade parts. With ISO 52016-1,
Core zones with the same use and airflow now form one operating zone of the
network, each with its own schedules, gains, airflow and thermostat, and each
unconditioned part is a free-floating zone. Floors and walls between zones
have a face in each. Results add `<zone>_indoor_temperature_c` and
`<zone>_space_heating_demand_kwh` per conditioned zone (`main_1`, `main_2`, …)
and `<zone>_air_temperature_c` per unconditioned part. Against EnergyPlus on
the illustrative reference building the zones move annual heating by about one
percentage point; see `docs/operating-zones.md`. ISO 13790 5R1C refuses these
buildings. Buildings with one operation give unchanged results. (#119, #120,
#121)

**Buildings with an unconditioned basement now run.** RC refused them before.
With the default ISO 52016-1 model the basement is a free-floating zone of the
network, as it is a zone without HVAC in EnergyPlus: its slab and buried walls
keep their node chains and the selected ground boundary, the floor above has a
face in each zone, and the basement air takes the outdoor exchange declared
with `UnconditionedExchangeSpec(zone_kind="basement", ...)` (none when nothing
is declared). Results add `basement_air_temperature_c` and the
`basement_reduction` diagnostic. With ISO 13370 ground the monthly boundary
uses the basement's own monthly temperature from its heat balance
(`epsm_rc.ground.unheated_basement_temperatures`). On the illustrative
reference house in Gothenburg annual heating is 1.04 × EnergyPlus. ISO 13790
5R1C still refuses these buildings. Results of other buildings are unchanged.
(#118, #122)

**Buildings with PV or an exhaust-air heat pump (FVP) now run.** RC refused them
before. RC calls Core's shared delivery step, `epsm_core.apply_delivery`, once
for the whole building, so the FVP, heating-delivery and PV result fields have
the same names and units as the EnergyPlus runner, and PV uses Core's SAM
PVWatts. RC holds no delivery or PV code of its own. Heating carrier, loss and
fan results are unchanged. Needs the Core release that adds `apply_delivery`
(SB-Chalmers/epsm_core#125); the `platform` extra's Core floor is raised at the
release. (#117)

**Radiative HVAC power reaches every surface again** (#112). With
`f_hc_c < 1`, `Network52016` lost the radiative share under `area_weighted`
solar distribution and put it on one node under `beam_to_floor`. Platform runs
use `f_hc_c = 1` and are unchanged.

**Beam solar in a conditioned basement lands on its floor** (#113), not half
on its ceiling. `ZoneElement` has new `surface` and `adjacent_surface` roles
(`floor`, `ceiling`, `wall`), derived from the heat-flow direction when not
given; `beam_to_floor` targets `surface == "floor"`.

**5R1C window opening is reproducible** (#115). Each `Building5R1C` draws from
its own generator, seeded by the new `window_opening_seed` (default 0) and
reseeded by `reset()` and `simulate()`; the global `random` module is no
longer used. `None` restores fresh draws on every run.

**Run ids change for ISO 52016-1 runs** (#116). The effective configuration
now names the zones solved, for example
`thermal_domain = "iso52016_1_zones:main+basement+1_attic"`, instead of
`one_conditioned_domain`. Docstrings, the README and the guide now describe
ISO 52016-1 as the default model (#99, #116), and a Core 0.11.0 readiness test
follows the new reveal and balcony contract (#114).

**EPW files are read by smhi2epw** (#139). `load_epw`, Building runs and
`SolarGainsCalculator.from_epw` parse weather with the shared
`smhi2epw.read_epw` instead of `pvlib.iotools.read_epw`, which adds structural
and physical-range checks and binds the parse to the captured file checksum.
The simulated fields are identical on the bundled Göteborg EPW.
`smhi2epw>=1.4.0` joins the `platform` extra.

## Renamed or removed

This release is a clean break: the names below are gone, with no deprecated
aliases. RC takes a Core Building and returns results; geometry, GIS import,
presets and weather parsing belong to Core, Data and smhi2epw.

| Removed | Replacement |
| --- | --- |
| `epsm_rc.create_swedish_villa` (#134) | `epsm_data.Catalogue.load().reduced_order_inputs(archetype_id)` plus your own geometry |
| `epsm_rc.create_swedish_apartment` (#134) | as above |
| `epsm_rc.FootprintImporter`, module `epsm_rc.gis_footprint` (#146) | `epsm_core.gis`: `footprint_from_osm`, `footprint_from_geojson`, `footprints_from_geojson`, `footprints_from_file` |
| `epsm_rc.BuildingGeometry`, module `epsm_rc.building_geometry` (#144) | `epsm_core.specs.GeometrySpec.from_footprint`, `WindowLayoutSpec`, `FacadeSpec`, `epsm_core.Building` |
| `epsm_rc.parse_ground_temperatures` (#139) | `smhi2epw.read_epw_header(path).ground_temperatures` |
| `epsm_rc.generate_idf`, `epsm_rc.parametric.generate_polygon_idf`, `BuildingGeometry.get_eplus_surfaces` (#145) | `epsm_core.compiler.EnergyPlusCompiler` or `epsm_rc.prepare_engine_comparison` |

The `gis` extra now only adds `pyproj` for `epsm_core.gis`; `requests` and
`fiona` are no longer needed. `examples/10_osm_neighbourhood_simulation.py`
reads footprints with `epsm_core.gis` and runs Core Buildings.
`ParametricBuilding` keeps its non-rectangular footprints through an internal
copy of the geometry helper.

# Release 0.13.0 — more ASHRAE 140 cases and shading by fins, reveals and balconies (1 December 2026)

**Buildings with window reveals or balconies now run.** RC 0.12 refused them.
The new setting `facade_shading_method` (enum `FacadeShading`) defaults to
`"sampled_shadow"`: each window on a facade with reveals or balconies (slabs and
side or front screens, which also represent side fins) is shaded by the union of
that facade's Core shading polygons, overhangs included. Beam radiation is
scaled by the sunlit share of a pane sample grid and sky-diffuse radiation by
the share of the isotropic sky view the pane keeps; ground-reflected radiation
and opaque walls are unchanged, as for overhangs. `"reject"` keeps the 0.12
refusal. Buildings without reveals or balconies give unchanged results.
Diagnostics are under `result.diagnostics["facade_shading"]`.

The ASHRAE 140 benchmark now runs 26 thermal fabric cases with 40 acceptance
criteria (was 14 and 20): 630 and 930 (overhang and side fins), 660 (low-e
argon glazing), 670 (single pane), 680, 680FF, 980 and 980FF (more insulation),
and 685, 695, 985 and 995 (one 20 °C setpoint). Both thermal models meet all
40 criteria with their defaults; EnergyPlus 24.2 on the same Core Buildings
meets 39. In Cases 630 and 930 the transmitted solar is within 1.6 % of
EnergyPlus. Case 960 (sunspace) is still not run. These are tests against the
Standard's reference programs, not an ASHRAE certification.

# Release 0.12.3 — ASHRAE 140 tests, beam-to-floor solar and multi-part ground (25 November 2026)

**Default ISO 52016-1 results change slightly.** `interior_solar_distribution`
(enum `InteriorSolarDistribution`) now defaults to `"beam_to_floor"`: the
radiative part of transmitted beam solar goes to the zone's floor faces, as
EnergyPlus `FullExterior` does, and diffuse and inward-absorbed solar are spread
by area. `"area_weighted"` keeps ISO 52016-1 as written, which puts part of the
sun on the windows (where it leaks straight out) and on lightweight roofs. Across
144 EnergyPlus stress cases in six climates the default is slightly closer
(heating 1.055 vs 1.057 × EnergyPlus, sensible cooling 0.996 vs 1.000 ×,
free-float RMSE 0.984 vs 0.987 K); the EPSM illustrative reference in
Gothenburg needs 0.6 % less heating. ISO 13790 5R1C ignores the setting and its
results and run identity are unchanged.

Both thermal models meet all 20 ASHRAE Standard 140-2020 Addendum b acceptance
criteria in the Section 5.2 cases (600–650, 900–950 and the free-float cases;
`benchmarks/bestest/`). Pull requests run the cases in Development checks, and
the README badge shows their status on `dev`. These are tests against the
Standard's reference programs, not an ASHRAE certification.

New opt-in `overhang_shading_method="geometric_profile_angle"` shades beam
radiation by the exact shadow of an infinitely wide overhang (profile angle,
head gap and pane height) and keeps the isotropic sky view factor for
sky-diffuse radiation. In the ASHRAE 140 overhang cases it matches EnergyPlus
transmitted solar within 1 %, where ISO 13790 G.4–G.6 give 8 % less. The default
is unchanged.

ISO 13370 ground reduction accepts buildings with several coplanar parts. Parts
whose floors run side by side within 2 cm for at least 0.1 m join one slab, with
the outer perimeter of the union; other parts become separate slabs whose
coefficients are summed. Heated basements under several parts and floors with
holes are still refused. Single-part buildings are unchanged.

# Release 0.12.2 — self-shading of concave, courtyard and multi-part buildings (13 November 2026)

**Default results change for concave, courtyard and multi-part buildings only.**
`self_shadowing_policy` (enum `SelfShadowingPolicy`) now defaults to
`"hourly_sunlit_fraction"`: the building's own wings shade its facades, windows
and roofs. Each receiver is sampled with a point grid; per-point horizon profiles
from the building's own faces scale direct radiation by the hourly sunlit share
and isotropic sky diffuse radiation by the sky view each point keeps. It sits in
the shared solar preparation, so the ISO 52016-1 and ISO 13790 5R1C models both
use it, together with context-building and overhang shading. Such buildings were
previously refused unless `"ignore"` was selected; `"ignore"` and `"reject"`
still exist, and `"iso13790_hourly_horizon"` applies the ISO 13790 Annex G.5.4.2
obstacle rule to the building's own faces (one average angle, direct radiation
only). Convex single-part buildings skip the calculation and give bit-identical
results. Across 128 EnergyPlus cases (L, U and courtyard footprints, four
climates) the default reproduces window solar within about 1 % and sensible
cooling within about 3 %, against 4 to 23 % and 9 to 90 % overprediction when
ignored (`benchmarks/iso52016/results/self_shading_summary.md`). The profile and
hourly lookup loops run in the native extension, with NumPy as the fallback. See
[radiation](docs/radiation.md#self-shading).

Angular window optics are evaluated once per facade orientation and glazing
instead of once per window element (byte-identical results, faster preparation).

`overhang_shading_method="reject"` now refuses overhangs in RC itself. With Core
0.10.1 or later, which no longer reports overhangs as unsupported for RC, the
refusal was previously skipped and the overhang silently not modelled.

# Release 0.12.1 — overhang shading and sky-diffuse context obstruction (13 November 2026)

Overhangs above windows are supported. `overhang_shading_method` (enum
`OverhangShading`, default `"iso13790_hourly_overhang"`) applies the hourly
method of ISO 13790:2008 Annex G.5.4.3, equations G.4 to G.6, to each window
pane below a Core overhang. Direct radiation is reduced from the solar height
and the overhang angle, and sky-diffuse radiation by the overhang angle;
ground-reflected radiation is unchanged. It works with both thermal models, and
diagnostics report the angles under `overhang_shading`. Buildings without
overhangs give bit-identical results. Previously RC rejected any overhang;
`"reject"` keeps that. Reveals, fins and balconies remain unsupported. See
[radiation](docs/radiation.md#overhang-shading). `epsm_rc.simulate_building` and
`preflight` accept overhangs now; a platform call that asks Core's readiness first
(`epsm.Building.simulate(engine="epsm_rc")`) stops there unless Core 0.10.1 or later lifts its
facade-shading restriction for RC. In three Swedish climates the overhang changes
heating and cooling in the same direction as EnergyPlus in every case
(`benchmarks/iso52016/results/overhang_summary.md`).

`context_sky_diffuse` (enum `ContextSkyDiffuse`) adds an opt-in
`"isotropic_horizon"`: context buildings then also hide sky-diffuse radiation
behind each receiver's average horizon angle (`1 − sin α` for walls and windows,
`cos² α` for roofs), assuming an isotropic sky. ISO 13790 G.3 reduces direct
radiation only, so the default `"unobstructed"` keeps that rule and gives
bit-identical results. See [radiation](docs/radiation.md#context-building-shading).

# Release 0.12.0 — ISO 52016-1 model and named defaults matching EnergyPlus

**Default results change.** `RCSettings()` now selects the options that agreed
best with EnergyPlus (`docs/iso52016.md`, `benchmarks/iso52016/`): the ISO
52016-1 hourly model with air-temperature control, angular window optics,
midpoint solar time and heat recovery only when it reduces the load. Each is a
named setting with a string enum in `epsm_rc.options` (`ThermalModel`,
`ControlTemperature`, `WindowOptics`, `SolarTime`, `HeatRecovery`, plus enums for
the airflow, ground, self-shadowing, cold-attic and context-shading policies).

Conditioned basements and cold attics are supported by both models. Under ISO
52016-1 the main space, a conditioned basement and each cold attic are zones of
one network, joined by single node chains for the separating floor and the
attic ceiling; the attic is an unconditioned zone with its own air, roof and
gable storage and per-face solar (`cold_attic_policy="unconditioned_zone"`, the
new default; 5R1C keeps `"quasi_steady_buffer"`). Results add
`attic_air_temperature_c`. The Rust kernel runs the multi-zone network and
matches the Python recurrence. The heat-recovery rule runs in Python and in both Rust kernels, including coupled
basement domains. Diagnostics report `window_optics` and `solar_time`.

Deprecated, with a `DeprecationWarning`: `RCSettings.from_policy` and the profile
names `epsm_rc_5r1c_v1`/`v2` (expanded to explicit choices), the keywords
`window_optics_method`, `solar_time_reference`, `heat_recovery_control` and
`iso52016_control_temperature`, and the values `simple_glazing_angular_v1`,
`interval_midpoint`, `continuous`, `load_dependent_bypass` and
`iso52016_1_hourly`. Settings saved by RC 0.11 (`dataclasses.asdict` output with
`policy_version`) still load, with a warning, and keep their 5R1C profile. To
reproduce earlier results, pass
`thermal_model="iso13790_5r1c", window_optics="constant_shgc",
solar_time="hour_start", heat_recovery="always"`; the former profiles give
bit-identical results. Deprecated interfaces remain available; their removal is
no earlier than 0.13.0.

# Release 0.11.0 — thermal-bridge surcharge and clearer errors

RC reads Core 0.9.0's per-role thermal-bridge uplifts
(`epsm_core.bridges.thermal_bridge_uplifts`) for wall, roof and floor
conductance, the attic ceiling and the ISO 13370 slab and basement-wall
resistances, so TABULA's absolute surcharge (`thermal_bridge_delta_u_w_m2k`)
adds ΔU × envelope area to the opaque transmission conductance, in agreement
with EnergyPlus. Behaviour with an uplift fraction is unchanged. The `platform`
extra requires Core 0.9.0 and Data 0.7.0.

Deprecated interfaces listed in the [migration guide](docs/migration.rst) remain
available; their removal is now no earlier than 0.12.0.

Clearer settings and call errors. An unknown policy names the value received and
lists every valid option; numeric settings reject strings and booleans by field
name instead of raising a NumPy type error. Requirement errors from
`simulate_building` suggest `preflight()`, which lists all unmet requirements at
once, and keep the selected policy version in their example. Bad arguments to
wrapped public calls name the function. `RCSettings` shows its airflow and ground
choices. The retired `generate_idf` and `generate_polygon_idf` report their
migration whatever arguments they receive. `preflight` and `output_capabilities`
are in the API reference and quickstart.

Internal structure, with bit-identical results: the native kernels read model
parameters and hourly forcing by name through one checked contract instead of
private attribute names and positional arrays; domain preparation is split into
named steps; and the platform and coupled-domain modules no longer import each
other.

# Release 0.10.0 — ISO 13370 ground and solver corrections

Deprecated interfaces listed in the [migration guide](docs/migration.rst) remain
available; their removal is now no earlier than 0.11.0 instead of 0.9.0.

The opt-in `ground_policy="iso13370_periodic_approximation"` derives slab and
fully heated basement ground conductance and monthly equivalent forcing from
Core geometry, material resistance and soil properties (ISO 13370:2017 7.1/7.3,
Annex H). It requires an explicit wall thickness and its source; defaults are
unchanged. Native and Python solver paths agree for slab and coupled basement
runs. See [ground methods](docs/ground.rst).

Context shading now rejects a taller neighbour whose outline passes through a
receiver's representative point. Previously such contact silently produced a
90-degree horizon and removed all beam radiation from the whole receiver. Other
context results are unchanged.

Tests that need the `gis` extra or `epsm_core[geometry]` now skip when those
extras are absent instead of failing.

Solver corrections. Results for ordinary inputs are bit-identical; only the
affected cases change:

- Zero ventilation conductance (no infiltration and no unrecovered supply, or
  sensible recovery of exactly 1) dropped the air-node heat path to the surface
  and mass nodes in both the Python and native solvers. Heating demand was
  inflated by up to two orders of magnitude. The H_ve -> 0 limit of ISO 13790
  Eq. (C.5) and (C.10) is now used, so zero airflow matches vanishing airflow.
- Standalone window opening (`ventilation_behaviour > 0`) is decided once per
  hour from the start-of-hour air temperature and held for every thermostat
  trial, so Eq. (C.13) reaches its setpoint. A stochastic occupant now draws
  once per thermostat hour instead of once per trial.
- `simulate_with_epw` applies the horizon, overhang and fin factors, as the
  other solar-gain methods already did.
- `calc_heat_flows(strict_iso=True)` uses Eq. (C.2)/(C.3) as
  `(0.5 Φ_int + Φ_sol)`; solar gains were previously halved.
- `estimate_ground_temps_from_air` uses its `phase_shift_months` argument. Its
  default is now the documented calibrated 0.98 months, which it already used.

# Release 0.9.0 — public capability preflight

Expose settings-aware preflight through the same authoring preparation used by simulation. Callers can inspect reduction requirements without starting the thermal solver. Numerical models and policy defaults retain their existing meaning.

Public output discovery describes exact hourly/annual signals, units and
conditional optics/basement availability. Shared delivery descriptors come from
Core 0.8.2; the platform extra now requires Core `>=0.8.2,<0.9`. The shared-building
engine preserves leap calendars, while standalone weather loading retains its
explicit ordinary-year restriction.

# Release 0.8.3 — ISO 13790 hourly context shading

Context buildings use ISO 13790:2008 Annex G.5.4.2 equation G.3 by default:
prepare an average obstruction angle per physical outdoor receiver, then reduce
beam irradiance below it. Diffuse and ground-reflected irradiance stay unchanged.
One representative point and 10-degree azimuth quadrature are recorded numerical
approximations; roof horizon extensions and the method's limits are explicit.
This implements the horizon shading method, not whole-standard certification.

PreparationCache reuses geometry-only angles across weather, glazing, construction
and operation variants. The hourly path performs array comparisons without
geometry intersections. Both glazing policies and cold-attic shells consume the
shaded channels. Empty context retains the existing solar arithmetic.

Core 0.8.1 accepts context in RC readiness. Earlier supported Core versions remain
usable: RC adapts only their obsolete blanket context restriction and retains all
other physical readiness checks. Dependency bounds and central CI pins remain
unchanged. Facade shading details and target self-shadowing remain separate.
See [radiation methods](docs/radiation.md#context-building-shading).

# Release 0.8.2 — Core scene compatibility

The optional `platform` extra accepts Core `>=0.7.1,<0.9` with unchanged Data
`>=0.6.0,<0.7`. Core 0.8.0 moves display into the independent Viewer package and
retains the physical Building interfaces used by RC. RC does not depend on Viewer.

This patch changes the dependency range and release documentation. Solver source,
physical equations, reduction policies and numerical reference cases are unchanged.
The performance observations below retain their original package versions.

# Release 0.8.1 — 20 October 2026

Prepared annual calculations call shared numerical methods directly, removing
public refresh-wrapper dispatch from every thermostat and thermal trial. Public
standalone methods retain editable-input refresh, validation, method overrides
and stochastic window behaviour. The equations, arithmetic order, control trial
sequence and state restoration are unchanged.

Coupled main/basement calculations use scalar `math.isclose` for committed-state
temperatures, retaining zero relative tolerance and the existing 1e-7 °C absolute
tolerance. Inter-domain exchange and control-balance checks remain in place.

The installed-package benchmark now includes a heated basement with distinct
main/basement controls and an explicitly authored ground boundary. Exact annual
comparisons cover both policies, with and without preparation reuse. See the
[compute-efficiency guide](docs/performance.rst) for execution boundaries,
measurement commands and optimisation limits.

A three-block installed-wheel comparison against 0.8.0 measured warm ordinary
fixtures 9.6–12.1% faster and the heated-basement fixture 22.8–26.2% faster across
the two policies. All 84 fixture/policy/preparation/block comparisons matched
exactly. These in-memory timings are fixture- and machine-specific; release
assets retain the samples and environment details.

Core 0.7.1 and Data 0.6.0 remain the tested dependency baseline. Python support,
three-job CI configuration and scientific method identifiers are unchanged.

# Release 0.8.0 — 20 October 2026

RC prepares one captured physical Building per annual simulation, reusing its
validated Core specification, geometry, weather and schedule values across
conditioned domains. Each domain retains independent thermal state. Preparation,
numerical execution, result accounting and optional output writing have separate
responsibilities. Core 0.7.1 and Data 0.6.0 are the coordinated dependency baseline.

Correctness fixes honor the sky-radiation switch, supplied DNI/DHI, elapsed-hour
occupancy setbacks without monthly ground configuration, parametric cooling
setpoints and rotated rectangular footprints. Standalone and TABULA calculations
refresh derived coefficients after edits. The first standalone EPW run now
prepares conductance for its selected monthly ground boundary, matching repeated
runs and explicit identical ground inputs. Invalid physical inputs and incomplete
or nonfinite series fail before advancing thermal state. Cooling capacity retains
its supported signed or magnitude forms; infinite capacities remain supported.
Explicit Hplib failures no longer substitute a generic model or half-capacity
estimate, and unknown factory keywords are rejected.

Captured weather bytes are verified, validated and parsed together. Cached
weather wrappers and result arrays are isolated between callers. Source and
numerical dependency identity is captured lazily once per process; restart Python
after edits or dependency changes. `PreparationCache.batch()` remains a compatible
context manager, without monitoring sources or changing cache lifetime.

Documentation now follows NumPy conventions with executable examples, generated
API reference and migration guidance. Retired public helpers remain through at
least 0.9.0. Historical validation reports are explicitly archived; synthetic
BESTEST-inspired checks establish plausibility rather than certification. This
release does not establish measured-building accuracy or general RC/EnergyPlus
agreement. Scientific equations, method versions and third-party notices remain.

Python 3.10 remains supported for standalone numerics; platform integration needs
Python 3.11+. Required EnergyPlus 24.2, hplib, installed-wheel, documentation,
notebook and source-style checks accompany the release. See `docs/migration.rst`
for intentional behavior changes and deprecations.

# Release 0.7.1 — 19 October 2026

Deterministic runs skip reference heating/cooling trials when the relevant system
is unavailable, keeping the exact free-running state. Ordinary standalone and
stochastic-window paths retain their trial behaviour.

`PreparationCache.batch()` reuses unchanged installed-source hashes across
sequential runs. Every run checks source-file/directory metadata and dependency
versions; changed trees are rescanned and rehashed. Weather contents are still
verified each run. Use a filesystem that reports edits normally and install
packages outside active runs. No global source identity or thermal state is cached.

Weather, solar-position and orientation preparation now share immutable numeric
buffers instead of deep-copying pandas objects and arrays on every cache hit.
The existing public writable cache operation retains detached copies. Hourly and
annual legacy outputs are unchanged; implementation hashes identify the new code.
See [benchmarks](benchmarks/README.md) for exact comparison and batch commands.

# Release 0.7.0 — roofs and separately controlled basements

Core 0.7.0 physical Buildings can retain a main conditioned domain and a heated
basement with separate declared operating schedules. RC advances a 5R1C state for
each domain, couples them through the separating floor resistance and conserves
their equal and opposite inter-domain exchange. The internal floor remains one
installed element; the existing active-storage equivalent is shared between the
two domains. Basement ground walls and the bottom slab contribute to ground
exchange, with the selected ground reduction applied once.

Cold attics require explicit `cold_attic_policy="quasi_steady_buffer"` and a
declared outdoor exchange rate in Core. The finite attic balance combines ceiling,
weather-shell and ventilation conductances, passing shell solar/sky forcing to
conditioned space. Attic air and shell storage are omitted explicitly. This is a
reduced-order approximation, not a measured attic-temperature model. Ordinary
one-domain Buildings retain their existing calculation path.

Unsupported unheated basements, arbitrary conditioned-domain controls and attic
interfaces outside the supported finite-buffer topology still fail explicitly.
No geometry, basement setpoint, ventilation rate or neighbour temperature is
invented to gain readiness. Simulation support does not establish EPC accuracy.

The platform extra requires Core `>=0.7.0,<0.8` and unchanged Data
`>=0.6.0,<0.7`. Research runs additionally pin exact tested releases and sources.
See [geometry reduction](docs/roofs-and-basements.md) and the
[public example](examples/14_roofs_and_basements.ipynb).

# Release 0.6.0 — 18 October 2026

Shared Building calculations respect Core's physical element boundaries. Shared
contact patches contribute no outdoor transmission, opaque solar absorption or
sky loss; their installed opaque constructions retain thermal capacity. Internal
walls within the aggregated conditioned domain likewise retain mass without
outdoor exchange. Core owns partial contact geometry, window placement and one
physical material owner per internal wall. Neighbour temperature and heating
evidence are not required for the explicit adiabatic approximation.

Boundary-area diagnostics make the reduction inspectable. Unsupported geometry
and basement readiness checks still apply. Detached calculations preserve their
hourly thermal results; input and implementation identities include the changed
boundary contract. See [boundary reduction](docs/boundaries.md).

The platform extra requires Core >=0.6.0,<0.7 and Data >=0.6.0,<0.7 because these
versions supply the tested public boundary and construction contracts. Numerical
standalone imports remain independent of Core. Research runners must additionally
pin the exact tested package releases or commits; these compatibility ranges are
not a substitute for study input identities.

# Release 0.5.0 — 18 October 2026

Deterministic Core reductions reuse fixed thermal properties, hourly network
coefficients and zero-load states. Calendar preparation, NumPy radiation and
orientation reuse reduce repeated work. Optional caller-owned `PreparationCache`
reuses weather and radiation preparation while rechecking source/weather contents
and creating fresh thermal state on every run. The installed-wheel benchmark
compares every hourly channel and annual total with released v1 behavior.

The explicitly selected `epsm_rc_5r1c_v2` policy adds midpoint solar sampling and
documented angular simple-glazing optics with nominal inward absorbed solar.
`epsm_rc_5r1c_v1` preserves its numerical behavior. New radiation components,
method assumptions and limitations are inspectable. Dynamic longwave and geometric
shading are excluded. See [radiation and migration](docs/radiation.md).

The platform extra now requires Core >=0.5.0 and Data >=0.6.0. CI records approved
dependency commits and also tests development dependencies. Third-party optical
correlation notices ship with the distribution. No measured-building accuracy or
identical EnergyPlus/RC demand is claimed.

# Release 0.4.0 — 15 October 2026

Physical-model reduction, annual calculations and GIS operations. Completion records retain the calculated run identity.

Libraries emit through Python's standard logging without configuring output.
Instrumented operations accept optional keyword-only `log_context`; identifiers
stay separate from scientific inputs, saved models and cache keys. INFO shows
major stages; DEBUG adds decisions and timing. Standalone commands support
`--log-level`, including `OFF`, where the package provides a command.

The EPSM application configures the combined stderr and optional DEBUG JSONL
output with `configure_logging`; `enabled=False` disables both destinations.
Existing callers and supported older collaborator signatures remain supported.
No new mandatory dependency is introduced by the logging implementation.

The coordinated release was requested for manual review and local validation
because GitHub refused to start several hosted jobs due to account billing.
Hosted checks that did not run are not counted as passes. See the
[coordinated verification record](https://github.com/SB-Chalmers/epsm_development/blob/main/docs/logging-verification.md)
for exact tested revisions, executed checks and remaining limitations.
