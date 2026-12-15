# Explicit radiation policies and preparation reuse

RC 0.5.0 requires Core >=0.5.0 and Data >=0.6.0 for its `platform` extra.
Ordinary `Building()` remains empty. Supply physical constructions, glazing,
operating inputs and validated Weather, or explicitly select a documented
illustrative fixture. The following example assumes a complete `building` and
an explicit `weather` already exist:

```python
from epsm_rc import PreparationCache, RCSettings, simulate_building

cache = PreparationCache(max_entries=64)
angular = RCSettings(  # window_optics="angular" and solar_time="midpoint" are defaults
    airflow_policy="sensible_only_unlimited_supply",
    ground_policy="conductance_multiplier",
)
legacy = RCSettings(
    window_optics="constant_shgc",
    solar_time="hour_start",
    airflow_policy="sensible_only_unlimited_supply",
    ground_policy="conductance_multiplier",
)
old_result = simulate_building(building, weather=weather, settings=legacy, preparation_cache=cache)
new_result = simulate_building(building, weather=weather, settings=angular, preparation_cache=cache)
cache.clear()
```

The selected airflow and ground policies are explicit approximations in this
example, not measurements. A supplied monthly ground boundary is preserved.
Self-shading by the building's own wings is calculated by default (see below).
Context buildings use the ISO 13790 hourly horizon approximation described below.
Overhangs above windows use the ISO 13790 hourly overhang method, also described
below. Reveal, fin and balcony shading remain unsupported.

## Reproducibility and migration

Two settings select the solar treatment. Their options are the enums
`epsm_rc.options.SolarTime` and `epsm_rc.options.WindowOptics`; plain strings are accepted.

- `solar_time="midpoint"` (default) evaluates the sun position at interval start
  plus 30 minutes, retaining the original hour-start result labels.
  `"hour_start"` evaluates it at the interval start.
- `window_optics="angular"` (default) uses separate beam and diffuse optical
  response, including the nominal inward-flowing fraction of absorbed solar
  heat. `"constant_shgc"` applies the supplied SHGC in every hour. A constant
  SHGC is not a solar transmittance.

Select `"hour_start"` and `"constant_shgc"` (with `thermal_model="iso13790_5r1c"`
and `heat_recovery="always"`) to reproduce calculations saved before these
choices existed. The former profile names `epsm_rc_5r1c_v1` and
`epsm_rc_5r1c_v2` still work through the deprecated `RCSettings.from_policy`.
Optimization does not change timestep, control interpolation, constructions,
load reference area or physical assumptions. Standalone solar entry points keep
their prior midpoint convention, cardinal interface and legacy sum ordering.
They delegate their common irradiance operations to the same radiation kernel.

Effective settings and source identities enter diagnostics and calculation
identity. Changing a setting never edits a retained snapshot. The physical Building's supplied
U-value and SHGC remain unchanged. This release does not add hidden physical
defaults, infer measured optical data or tune coefficients to match annual demand.

## Angular model and its limits

The equivalent-layer normal transmittance, reflectance and nominal inward fraction
follow EnergyPlus version 24.2's simple glazing implementation. Angular properties
use its 28-cell U/SHGC map and A-J polynomial curves, sampled at 0–90 degrees in
10-degree increments. Between samples RC uses linear interpolation. At normal
incidence, transmitted plus inward absorbed heat reproduces the supplied SHGC.

The implementation intentionally follows the **actual v24.2.0 summer-film
interpolation** in `Material.cc`, including its reversed difference between
3.4 and 4.5 W/(m² K). That source behavior is recorded rather than silently
replacing it with a different correlation. Source reference tests use independently
compiled original C++ routines, not the new Python implementation.

Diffuse transmittance and reflectance are exact hemispherical integrals of RC's
piecewise-linear angular model, weighted by `sin(2 theta)`. Absorptance is the
remaining fraction. This conserves optical energy; it differs from EnergyPlus's
coarse diffuse quadrature and subsequent curve fits. Both Perez sky diffuse and
ground-reflected diffuse use this isotropic optical average; detailed directional
sky radiance is not resolved.

Nominal summer inward absorption stays fixed as weather changes. RC does not
solve the temperature-dependent glazing heat balance, detailed frames or interior
solar distribution. The approximation applies to specular simple glazing, with
finite `0 < U <= 7` and `0 <= SHGC <= 1`, positive nominal resistances and physical
correlated optical fractions. Unphysical combinations fail before the thermal
simulation; no alternative coefficients or model are silently substituted.

With angular optics, hourly diagnostics expose incident window beam/sky/ground radiation,
transmitted solar, inward absorbed solar, total window gains, opaque solar gains
and the unchanged fixed sky loss, all in W. Annual component integrals are retained
in diagnostics in kWh. These channels identify different physical quantities:
EnergyPlus transmitted solar alone must not be compared to RC total SHGC heat gain.
Dynamic sky longwave radiation and detailed shadow projection remain future work.

## Context-building shading

Core `building.context.buildings` is accepted by the RC adapter. The default
`context_shading_method="iso13790_hourly_horizon"` implements ISO 13790:2008
11.4.4 and the informative Annex G.5.4.2 hourly horizon method, equation G.3:
below the average obstruction angle, remove incident beam radiation; otherwise
retain it. Sky-diffuse and ground-reflected radiation remain unchanged. This is
the ISO horizon simplification, not a calculation of obstructed sky radiation or
reflections between neighbours. The rule is applied before either constant-SHGC
or angular window optics, and before opaque solar absorption, including cold
attic weather shells. Fixed longwave sky exchange is unchanged.

The average obstruction angle is calculated at one area-weighted representative
point per physical outdoor element, using Core's resolved faces and panes.
Facade and window identities retain storey elevation. Neighbour footprints,
including holes and disconnected components, are translated and rotated into
the same frame as the target; roof heights include the supplied base elevation.
Overlapping angular obstructions use the maximum elevation in each direction,
so duplicate obstacles do not double-count shading. Neighbours do not become
thermal zones and their temperatures are not required. A taller neighbour whose
outline passes through a receiver's representative point is rejected: that point
would see a 90-degree horizon in every direction and remove all beam radiation
from the whole receiver, however small the contact. Model such contact as a shared
boundary or separate the footprints. Contact that does not touch the point, such
as an aligned terrace neighbour, is retained.

The numerical integration uses equally spaced azimuth midpoints across the
180-degree horizon facing a facade. The default maximum spacing is 10 degrees;
`horizon_azimuth_step_deg=5` refines it. The actual spacing divides the integration
span evenly and does not exceed the requested spacing (1 to 30 degrees).
The sampling grid rotates with the scene. Representative-point
sampling and quadrature spacing are implementation approximations, not values
prescribed by ISO. Horizontal roof receivers use a full 360-degree average;
inclined attic faces use their front azimuth half-plane. These roof extensions
are reported separately from the standard's facade horizon rule. Partial-window
shadows, narrow obstacles between sampled directions, self-shadowing and facade
shading details are not resolved by this method. National provisions may require
different inputs or methods; implementing this clause does not establish
whole-standard or regulatory certification.

`context_sky_diffuse="isotropic_horizon"` is an opt-in extension beyond G.3. It
also removes the sky-diffuse radiation hidden behind each receiver's average horizon
angle α, assuming an isotropic sky and a uniform horizon. Walls and windows keep
`1 − sin(α)` of their sky diffuse, because a vertical surface's view factor to the
sky above elevation α is `(1 − sin α)/2` instead of 1/2. Horizontal roofs keep
`cos²(α)`, and inclined attic faces interpolate linearly in tilt between the two.
Direct radiation follows G.3 and ground reflection is unchanged. The default,
`"unobstructed"`, keeps the standard's rule. In a comparison of eight teaching
buildings in Göteborg with neighbours to the south, east and west, the standard rule
gave 6 to 25 % of EnergyPlus's cooling reduction and the extension 50 to 100 %, with
heating in the same direction in every case.

Use the existing explicit settings alongside the context method:

```python
settings = RCSettings(
    airflow_policy="sensible_only_unlimited_supply",
    ground_policy="conductance_multiplier",
    context_shading_method="iso13790_hourly_horizon",
    horizon_azimuth_step_deg=10,
)
result = simulate_building(building, weather=weather, settings=settings, preparation_cache=cache)
print(result.diagnostics["context_shading"])
```

Diagnostics retain the standard reference, obstacle count, sampling assumptions
and each receiver's horizon angle. Context, receiving geometry, numerical settings
and installed implementation identify the cached angles; weather, constructions
and operation do not. Geometry preparation is reused across those variants.
Only vectorized hourly comparisons are needed after preparation. Changes to
context heights/position or receiving geometry invalidate the angles. Settings
and physical context also enter run identity. Empty context bypasses shading
without changing the existing solar arithmetic. Select
`context_shading_method="reject"` to explicitly refuse context inputs.

Core 0.8.1 removes its former blanket RC-context readiness rejection. With older
supported Core releases, the RC adapter removes only that exact obsolete
restriction before invoking the generic physical handoff. All other missing and
unsupported readiness checks remain required. This keeps the central pinned
Core combination usable without silently selecting a different dependency.
`self_shadowing_policy` remains a separate decision for the target's concave,
courtyard or multipart geometry.

## Overhang shading

`overhang_shading_method="iso13790_hourly_overhang"` (default) implements the
hourly method of ISO 13790:2008 Annex G.5.4.3 for overhangs above windows. For
each window pane, direct radiation is multiplied by

    F_ov,dir = max(0, 1 - 0.5 tan(α) / tan(90° - S_h))        (G.4)

and sky-diffuse radiation by

    F_ov,dif = 1 - α / 90°                                    (G.5)

Ground-reflected radiation is unchanged, so the total factor is equation G.6.
With the Perez sky (the default), RC splits sky-diffuse radiation as
EnergyPlus does: the circumsolar part comes from around the sun and takes the
direct factor, the horizon band lies below the overhang and is kept, and only
the isotropic part takes `F_ov,dif`. Before this split (#101) a low winter sun
lost circumsolar light that EnergyPlus keeps, and RC's heating response to an
overhang was 1.5–1.7 × EnergyPlus's; it is now about 1.25 × (cooling 0.9 ×).
`geometric_profile_angle` uses the same split (heating about 1.35 ×, cooling
1.0 ×). Facade shading details (reveals, fins, balconies) split the sky the
same way (below).
`S_h` is the solar height at the same instant as the solar geometry (interval
midpoint by default). The factors are applied before either window optics method,
so 5R1C and ISO 52016-1 receive the same shaded irradiance.

The overhang angle α follows Figure G.2: it is seen from the pane mid-height, so
`tan(α) = depth / (overhang height − pane mid-height)`. The overhang is the
nearest Core overhang surface above the pane, on the same facade, that spans the
pane centre; Core resolves per-window and continuous overhangs, including their
offset above the window head. A physical window element with several panes uses
the area-weighted mean of their factors. That mean is exact because the panes of
one element share a plane and its irradiance. As in the standard, the overhang
is treated as infinitely wide: side extensions and finite-width end effects are
not resolved. Only windows are shaded; opaque wall solar is unchanged.

Diagnostics report each element's overhang angles under
`result.diagnostics["overhang_shading"]`. A building without overhangs keeps
bit-identical results. `overhang_shading_method="reject"` refuses overhangs,
as before.

Core reports facade shading geometry as unsupported for RC. When RC models
every shading detail of the facade (overhangs with this method, reveals and
balconies with `facade_shading_method`), the RC adapter removes only that
restriction, in the same way as for context buildings. Like the horizon method,
this implements one shading clause, not whole-standard or national
certification.

## Fins, reveals and balconies

`facade_shading_method="sampled_shadow"` (default; enum
`epsm_rc.options.FacadeShading`) shades windows on a facade that has reveals or
balconies. Core resolves reveals, balcony slabs and balcony side and front
screens as flat convex polygons; side fins are balcony side screens. Every
polygon on the facade, overhangs included, takes part, so a window under an
overhang between two fins is shaded by the union of their shadows rather than
the product of separate factors, which would count the shared corner twice.

- Direct radiation: each pane is sampled with a cell-centre grid (0.1 m spacing,
  8 to 32 cells per axis). In each hour with the sun in front of the facade,
  every polygon is projected along the sun's rays onto the window plane and a
  point is shaded when it lies inside any projection. The pane keeps its sunlit
  share of points.
- Sky-diffuse radiation: the same test runs once for 18 × 36 sky directions in
  front of the pane, weighted by their cosine to the pane and their solid angle.
  The pane keeps that share of its isotropic sky view factor. With the Perez sky
  only the isotropic part takes this share: the circumsolar part takes the
  pane's sunlit share in that hour, and the horizon band the share of 36
  directions 1° above the horizon (#204). In ASHRAE 140 Case 630 this moves
  RC's monthly 630/620 transmitted-solar ratio from up to 0.017 below
  EnergyPlus's to within 0.006 of it (TMY3 Golden, Colorado).
- Ground-reflected radiation and opaque walls are unchanged, as for overhangs.

A polygon that could only shade the pane at incidence angles beyond 85° (its
vertical gap above the head or lateral gap beyond the side exceeds its depth
divided by cos 85°) is left out. Panes with the same device arrangement share
one result, and pane geometry is cached with the prepared building. On these
windows the method replaces `overhang_shading_method`. In the ASHRAE 140 fin
cases 630 and 930 (a window-wide 1 m overhang and two 1 m fins from the ground
to the roof) the transmitted solar is within 1.6 % of EnergyPlus over the year
and within 0.01 of its 630/620 ratio in every month. Diagnostics are reported
under `result.diagnostics["facade_shading"]`. `facade_shading_method="reject"`
refuses reveals and balconies, as RC 0.12 did.

## Self-shading

Concave footprints (L, U, T), courtyards and multi-part buildings shade their
own facades and roofs. ISO 13790:2008 11.4.4 counts "other elements of the same
building" as external obstacles; ISO 52016-1 refers solar shading to ISO 52010-1.
`self_shadowing_policy` selects the treatment; the options are the enum
`epsm_rc.SelfShadowingPolicy`:

| Value | Direct | Sky diffuse | Notes |
|---|---|---|---|
| `hourly_sunlit_fraction` (default) | hourly sunlit share of sample points | kept share of the isotropic sky view factor | geometry from the building's own faces |
| `iso13790_hourly_horizon` | removed below one average horizon angle (G.3) | unchanged | the standard's obstacle rule applied to own faces |
| `ignore` | unchanged | unchanged | omission recorded in diagnostics |
| `reject` | — | — | refuses affected geometry before the solver |

`hourly_sunlit_fraction` samples every receiving face and window pane with a
cell-centre grid (about 1 m spacing, 2 to 12 cells per axis), offset 1 cm
outwards. For each point a horizon profile gives, at every azimuth degree, the
highest elevation of the building's own outdoor and adiabatic face edges. Along
a vertical half-plane the elevation of a straight edge is monotonic, so edge
crossings give the exact profile for parts standing on common ground; pitched
roofs and parts of different heights are included. In each hour a point is lit
when the sun is above its profile at the sun's azimuth, and the receiver's
direct radiation is scaled by the area-weighted lit share. Sky diffuse is scaled
by the cosine-weighted share of the front sky hemisphere above the profile,
integrated in closed form in elevation. Ground reflection is unchanged, as in
EnergyPlus without reflection calculations. The method shares the solar
preparation step, so the ISO 52016-1 and ISO 13790 5R1C models both use it, and
it combines with context-building shading and overhangs.

Profiles depend only on geometry and are cached by `PreparationCache`. The
profile and hourly lookup loops run in the native extension when it is built
(`rust/src/self_shading.rs`), with the NumPy implementation as the tested
reference and fallback; a six-storey courtyard building adds about 0.3 s. A
building that cannot shade itself (one convex part, no courtyard) skips the
calculation, so its results are bit-identical under every policy. Against
EnergyPlus `FullExterior` polygon clipping on L, U and courtyard buildings the
default reproduces window incident and transmitted solar within about 1 %; see
`benchmarks/iso52016/results/self_shading_summary.md`.

## Cache ownership

`PreparationCache` is optional and owned by one sequential caller. Geometry,
validated weather, solar position and orientation irradiance have bounded LRU
storage. Each run has a new thermal model. Returns are detached from retained
preparation; exceptions and failed calculations are not cached.

Every call rechecks weather bytes and installed implementation contents. Keys
include weather, calendar, climate, solar timing, albedo and surface orientation.
Core's geometry cache independently verifies its source and geometry controls.
Material and schedule assignments remain current. Cache use does not change
scientific identity or results. Source fingerprinting therefore remains a cost
even in warm runs. `clear()` releases entries and resets counters.

Use `preparation_cache` on RC's direct `simulate_building` API. The existing
umbrella `epsm.Building.simulate` serializes all calculation options and cannot
accept this transient cache object; its `cache` argument is for retained evaluation
results. Ordinary umbrella calls with explicit RC settings remain supported.
Exposing preparation reuse there requires a separate EPSM wrapper change; it is
outside this Core/RC release. Worker scheduling and durable result caching remain
outside RC. See [benchmarks](../benchmarks/README.md) for
installed-wheel regressions and separate cold/repeated/warm measurements.

## Sources and terms

- [EnergyPlus 24.2 Simple Window Model](https://bigladdersoftware.com/epx/docs/24-2/engineering-reference/window-calculation-module.html#simple-window-model)
- [EnergyPlus v24.2.0 Material.cc](https://github.com/NatLabRockies/EnergyPlus/blob/v24.2.0/src/EnergyPlus/Material.cc)
- [EnergyPlus v24.2.0 WindowManager.cc](https://github.com/NatLabRockies/EnergyPlus/blob/v24.2.0/src/EnergyPlus/WindowManager.cc)
- [pvlib interval-average modeling](https://pvlib-python.readthedocs.io/en/stable/gallery/irradiance-transposition/plot_interval_transposition_error.html)
- [ISO 13790:2008](https://www.iso.org/standard/41974.html), 11.4.4 and Annex G.5.4.2

Correlation source copyright and the complete EnergyPlus terms are included in
`epsm_rc/notices/EnergyPlus.txt` in both wheel and source distributions. EPSM-owned
code remains MIT. Using these correlations does not establish measured-building
validation or imply endorsement by the EnergyPlus contributors.
