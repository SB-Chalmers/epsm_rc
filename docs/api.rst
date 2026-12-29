Physical Building API
=====================

These operations receive the same physical Core Building used by the full engine.
Read the assumptions and failure conditions before selecting a reduction policy.

.. autoclass:: epsm_rc.platform.RCSettings
   :members: effective_configuration, from_dict

Check inputs before simulating
------------------------------

``preflight`` reports every unmet requirement at once, as structured rows,
without starting the thermal solver. ``simulate_building`` stops at the first one.

.. autofunction:: epsm_rc.platform.preflight

.. autofunction:: epsm_rc.platform.simulate_building

Run through Core's engine interface
-----------------------------------

With the ``platform`` extra installed, ``epsm_core.engine("rc")`` returns an
``RCEngine``. It has the same ``name``, ``assumptions``, ``check()`` and ``run()``
as Core's EnergyPlus engine, so code that runs buildings can switch engines by
name. Without settings it uses ``DEFAULT_SETTINGS`` (sensible-only airflow with
unlimited supply, ISO 13370 ground with the slab-edge loss and a 0.3 m wall at
grade) and lists them in ``assumptions``. Where ISO 13370 cannot resolve a
foundation (for example a plinth, or a basement under several building parts), the default engine uses
``FALLBACK_SETTINGS`` (the ground conductance multiplier) instead of refusing
the building; ``diagnostics["ground_reduction"]["effective_method"]`` names the
method used. An engine created with explicit settings never replaces them. ``check()`` returns a Core ``Readiness`` built from
``preflight``; it reports weather as missing only when weather is given and invalid.

.. code-block:: python

   from epsm_core import engine

   rc = engine("rc")
   if rc.check(building):
       result = rc.run(building, weather="weather.epw")

.. autoclass:: epsm_rc.engine.RCEngine
   :members: check, run

Outputs
-------

``output_capabilities`` lists the hourly and annual signals, with units, that a
Building and settings will produce; conditional optics and basement outputs
appear only when they apply.

.. autofunction:: epsm_rc.outputs.output_capabilities

.. autoclass:: epsm_rc.preparation.PreparationCache
   :members: batch, clear, get_or_compute

Engine comparison
-----------------

This advanced operation needs an explicit local output directory, complete weather
and EnergyPlus 24.2. It compiles shared physical inputs and runs RC; it does not
run an EnergyPlus year.

.. autoclass:: epsm_rc.comparison.EngineComparison

.. autofunction:: epsm_rc.comparison.prepare_engine_comparison
