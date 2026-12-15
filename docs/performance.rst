Compute efficiency
==================

RC and EnergyPlus on the same buildings
---------------------------------------

.. figure:: assets/rc-energyplus-runtime.png
   :alt: Seconds per building for one annual run. EnergyPlus 24.2 takes a median
      of 3.7 s for reference houses and 7.3 s for catalogue stand-ins. RC with
      the Python kernel takes 2.2 and 2.7 s. RC with the Rust kernel takes 0.4
      and 0.7 s.

   Seconds for one annual run per building, one building at a time on one
   core. A dot is the median and a line runs from the fastest to the slowest
   building.

RC with its Rust kernel runs an annual simulation about ten times faster than
EnergyPlus on the same Core building: a median of 9× on 11 reference houses and
10× on 21 catalogue stand-ins (3–16× across buildings). Without the Rust
extension, the pure-Python kernel takes 2–3 s per building, still faster than
EnergyPlus but about 4× slower than Rust. Both kernels give the same annual
heating to within 1e-10 kWh.

.. list-table:: Seconds per annual run, median (range)
   :header-rows: 1

   * - Buildings
     - n
     - EnergyPlus 24.2
     - RC, Rust, first call
     - RC, Rust, repeat
     - RC, Python
   * - Reference houses
     - 11
     - 3.66 (2.84–7.07)
     - 0.44 (0.40–0.84)
     - 0.43 (0.40–0.46)
     - 2.23 (2.08–2.53)
   * - Catalogue stand-ins
     - 21
     - 7.32 (4.80–10.37)
     - 0.71 (0.60–0.93)
     - 0.73 (0.59–1.07)
     - 2.72 (2.28–3.24)

What the times include. EnergyPlus time covers writing the model, running
EnergyPlus 24.2 (hourly Kiva ground, six zone timesteps an hour) and reading the
results back. RC's first call includes preparing the building. The Python call
runs after the Rust calls and may reuse their preparation, so the Python column
measures the kernel rather than the whole route. Measured on 15 December 2026
on a 2.3 GHz Intel Xeon cloud machine with Python 3.13 (RC dev after #180).
The buildings are the reference houses from :doc:`ground` and every seventh
stand-in from ``benchmarks/catalogue``.

The gap is narrower than "seconds against minutes" because these buildings are
small and simple. Speed is not the only difference: RC runs in-process, needs no
EnergyPlus installation and writes no files, so it fits inside search and
screening loops over many variants of a building.

Repeat runs on the same weather
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The weather-only steps are the calendar check, the parsed EPW, solar geometry
and plane irradiance. They depend only on the weather file, its calendar year,
the location and the settings. Since #193, runs that pass no
``PreparationCache`` share them through a small read-only cache for the process,
with the same keys an explicit cache uses. Each run still checks the weather
bytes against the captured checksum. Median seconds per run in a loop over the
same buildings, Rust kernel:

.. list-table:: Repeat runs without a caller cache
   :header-rows: 1

   * - Buildings
     - Before
     - After
   * - Reference houses (11)
     - 0.57
     - 0.16
   * - Catalogue stand-ins (21)
     - 0.90
     - 0.45

The first run on a weather file still parses it. smhi2epw's faster ``read_epw``
(smhi2epw#58) cuts that parse from about 0.18 s to 0.07 s per read. After both
changes, the hourly solve is about half of a stand-in run. Most of the rest is
Core resolving the building (about 0.24 s for a stand-in), which RC does not own.

Rerun with::

    python benchmarks/speed/compare_runtime.py --directory outputs/speed \
        --energyplus /path/to/energyplus --figure docs/assets/rc-energyplus-runtime.png

The results behind this section are in ``benchmarks/speed/results``.

RC 0.8.1 optimisation
---------------------

RC 0.8.1 reduces Python dispatch and scalar-comparison overhead in prepared
annual calculations. The physical equations, timestep, control trials and
floating-point operation order are unchanged. The measurements below use Core
0.7.1 and Data 0.6.x. RC 0.8.2 additionally accepts Core 0.8.x; it introduces no
solver changes or new performance measurements.

Calculation boundaries
----------------------

The Core Building route captures and validates physical inputs once per building,
then prepares each conditioned domain. During execution, airflow, gains and
setpoints can change each hour; fixed physical coefficients remain prepared.
The ordinary loop calls ``Building5R1C._calculate_demand`` with ``_step`` as its
advance operation. Coupled controls also use ``_step`` on their owned prepared
models. These private methods contain the shared thermostat and 5R1C equations.
They require inputs supplied by a validated public operation or prepared adapter.

Public ``step`` and ``calc_heating_demand`` retain their signatures and refresh
editable standalone inputs at the outer calculation boundary. The public
thermostat passes ``self.step`` to the shared calculation so public method
overrides, nested calls and stochastic window behaviour keep their existing
meaning. Do not call the private methods as a replacement for public validation.

The final coupled temperature check uses scalar ``math.isclose`` with zero
relative tolerance and an absolute tolerance of 1e-7 degrees Celsius. This is the
same tolerance as the previous scalar NumPy comparison. The check remains in
place; neither comparison is a separate finiteness validator.

Why a heated basement takes longer
----------------------------------

A conditioned basement introduces a second thermal state and independent
controls. The separating floor exchanges equal and opposite heat between the
domains. Each coupled hour uses free, reference-power and final calculations for
both models, followed by control-state checks. Ordinary calculations can skip
reference and final trials when conditioning is unnecessary. Coupled control
also evaluates small two-by-two systems for candidate heating and cooling states.

With one or two fixed domains, calculation time is O(T) for T hours. Preparation
also depends on physical element count, geometry complexity and unique schedules.
The hourly recurrence follows the previous thermal state, so hours cannot simply
be computed independently. The 0.8.1 changes reduce per-hour overhead.

Measured release comparison
---------------------------

Measured on 20 October 2026 on an Apple M4 Pro with Python 3.12.3. Both installed
packages used Core 0.7.1, Data 0.6.0, NumPy 2.5.4, pandas 3.0.6 and pvlib 0.16.1.
Each value is a median of 27 calls across three sequential process blocks, with
release/candidate order alternated. In-memory timings include preparation and
exclude imports, Building reconstruction and result writing.

.. list-table:: RC 0.8.0 compared with RC 0.8.1
   :header-rows: 1

   * - Case
     - Preparation
     - 0.8.0 ms
     - 0.8.1 ms
     - Faster
   * - Rectangle v1
     - Warm
     - 59.4
     - 53.5
     - 10.0%
   * - Rectangle v1
     - Uncached
     - 147.4
     - 137.9
     - 6.5%
   * - Heated basement v1
     - Warm
     - 557.6
     - 411.5
     - 26.2%
   * - Heated basement v1
     - Uncached
     - 614.0
     - 500.0
     - 18.6%
   * - Rectangle v2
     - Warm
     - 61.8
     - 55.9
     - 9.6%
   * - Heated basement v2
     - Warm
     - 539.2
     - 416.4
     - 22.8%

All 84 fixture/policy/preparation/block comparisons matched exactly. Warm
ordinary fixtures improved by 9.6–12.1%; the two basement policies improved by
22.8–26.2%. Every pooled preparation/fixture median improved, while individual
blocks showed normal timing variation. These figures describe the seven
authored software fixtures, not arbitrary building stocks or parallel throughput.
The basement fixture uses its explicit 18 °C ground boundary and distinct 20/18 °C
controls; it differs from the earlier exploratory profiling fixture.

Raw samples, environment metadata and validation results accompany the
`0.8.1 release <https://github.com/SB-Chalmers/epsm_rc/releases/tag/v0.8.1>`_.

Verification and measurement
----------------------------

``benchmarks/run.py`` compares installed reference and candidate packages using
seven explicit physical snapshots, including a heated basement with distinct
main/basement controls. Every hourly channel, time axis, annual scalar, reduced
property and input identity must match exactly. Both reduction policies run with
and without preparation reuse. Implementation identities may differ.

Use the same Python and numerical dependencies in both environments. From the
candidate checkout, run the candidate interpreter with a released reference::

    python benchmarks/run.py --directory outputs/performance-v1 \
      --reference-python /path/to/release/bin/python --repeats 10 --no-output
    python benchmarks/run.py --directory outputs/performance-v1-warm \
      --reference-directory outputs/performance-v1/reference \
      --repeats 10 --no-output --warm

Repeat with ``--policy 2``. Each output directory must be new. The first annual
call is reported separately; ten calls leave nine measured repetitions. For
performance claims, use three sequential process blocks and alternate which
interpreter runs first. Compare medians and individual block results. Do not run
timing workers concurrently. In-memory measurements include preparation and
exclude imports and Building reconstruction. Uncached preparation is not a fresh
process or a cold filesystem cache. Measure compressed result writing separately
by omitting ``--no-output``.

CI keeps its existing three jobs. Exact comparisons run once on Python 3.13 with
two repetitions; these are correctness checks, not statistically useful timing
samples. No wall-clock threshold is imposed on shared hosted runners. Standalone
edit/validation, method-override, window-opening and coupled-conservation tests
remain required alongside the annual comparisons.

Further optimisation
--------------------

Profile again before changing the two-by-two control solver, hourly forcing
handoff or radiation accumulation. Those changes have no established speedup in
this release; solver arithmetic and radiation grouping can change floating-point
results. Keep one implementation of each equation and forcing rule. Weather-byte
verification and physical-input ownership protect correctness and remain part of
the preparation boundary.
