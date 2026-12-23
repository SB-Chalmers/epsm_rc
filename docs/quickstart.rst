Calculate a physical Building
=============================

Install ``epsm_rc[platform]`` with Core ``>=0.8.2,<0.9`` and Data 0.6.x. Supply a complete
local hourly EPW explicitly. The named Building preset below is an illustrative
set of assumptions; it is not evidence about a real building.

.. code-block:: python

   from epsm_core import Building, Weather
   from epsm_rc import simulate_building
   from epsm_rc.engine import RCEngine

   building = Building(preset="illustrative-reference")
   weather = Weather.from_epw("weather.epw")
   settings = RCEngine().settings  # RC's defaults, with ISO 13370 ground
   result = simulate_building(building, weather=weather, settings=settings)
   print(result.scalars["space_heating_demand_kwh"])

Each call captures its physical inputs and creates independent thermal state.
The result retains hourly values, units, diagnostics and input identities. Supply
``directory=...`` only when an hourly artifact should be written; the documented
``hourly.npz`` in that directory is replaced.

``simulate_building`` stops at the first unmet requirement. To see all of them at
once, without starting the solver, and to list the outputs and units a run will
produce, call:

.. code-block:: python

   from epsm_rc import output_capabilities, preflight

   report = preflight(building, weather=weather, settings=settings)
   print(report["ready"], report["diagnostics"])
   print(output_capabilities(building, settings=settings))

The default settings take the wall thickness for ISO 13370 as an assumption. To state
it yourself, for a slab or fully heated basement with explicit foundation geometry and
soil properties:

.. code-block:: python

   settings = RCSettings(
       airflow_policy="sensible_only_unlimited_supply",
       ground_policy="iso13370_periodic_approximation",
       iso13370_wall_thickness_m=0.30,
       iso13370_wall_thickness_source="Explicit illustrative wall-width assumption",
   )

The wall width above is an illustrative assumption, not a universal default.
This policy uses ISO 13370 ground coefficients and monthly annual-periodic
forcing; it remains an approximation when coupled to the hourly 5R1C network.
See :doc:`ground` for supported foundations, boundary definitions and limits.

Repeated independent runs
-------------------------

``PreparationCache`` belongs to the sequential caller. It reuses verified
preparation while each run gets new thermal state. Use one cache per worker.

.. code-block:: python

   from epsm_rc import PreparationCache

   cache = PreparationCache()
   with cache.batch():
       results = [
           simulate_building(
               building, weather=weather, settings=settings, preparation_cache=cache
           )
           for _ in range(2)
       ]

Keep the chosen settings and assumptions with study results. Each physics
choice is a named setting with an enum of options in ``epsm_rc.options``:
``thermal_model`` (``ThermalModel``), ``control_temperature``
(``ControlTemperature``), ``window_optics`` (``WindowOptics``), ``solar_time``
(``SolarTime``) and ``heat_recovery`` (``HeatRecovery``). Defaults are the
options that agreed best with EnergyPlus: ISO 52016-1 with air control, angular
optics, midpoint solar time and heat recovery only when beneficial. Use
``thermal_model="iso13790_5r1c"`` for conditioned basements and cold attics.
Both models support context buildings through the ISO 13790 hourly
average-horizon approximation. Diffuse radiation is unchanged;
facade shading details remain unsupported. See the repository's
``docs/radiation.md`` for scope.
