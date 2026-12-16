Ground heat transfer
====================

RC keeps ground reduction explicit. The default ``ground_policy="reject"``
does not silently replace a physical Kiva foundation with a fixed multiplier.
The existing ``conductance_multiplier`` and ``prescribed_monthly_temperature``
policies retain their original behavior.

ISO 13370 coefficient and monthly approximation
-----------------------------------------------

Select ``ground_policy="iso13370_periodic_approximation"`` with a positive
``iso13370_wall_thickness_m`` and an evidence or assumption string in
``iso13370_wall_thickness_source``. The full wall width at grade is a separate
input from a footing-block width. A value such as 0.30 m must be justified for
the study; RC does not choose it automatically.

The policy derives the characteristic floor dimension from physical floor area
and exposed perimeter. ISO 13370 slab and fully heated basement equations use
material resistance, wall width, burial depth and the declared soil conductivity.
Annual-periodic coefficients also use the declared soil density and specific
heat. RC retains these supplied properties rather than using stock TABULA
U-values or fitting a ground multiplier to another engine's heating demand.

Core's thermal-bridge convention is applied once to construction resistance
before calculating soil heat transfer. Layer depths and heat capacity remain
unchanged. The generic material uplift does not represent a resolved wall/floor
junction; the slab edge below does.

Slab-edge loss
~~~~~~~~~~~~~~

The ISO 13370 slab equation assumes that the floor insulation is unbroken. In
the foundation Core hands to EnergyPlus Kiva it is not: the concrete slab ends
at a foundation wall block (Kiva's default, 0.3 m of concrete, as deep as the
slab) that bridges the insulation to the soil at the surface. For a slab on
ground RC adds this loss as a linear thermal transmittance, calculated the way
ISO 10211 prescribes for ground junctions:

.. math::

   \Psi = L_{2D} - \tfrac{1}{2} B' U,

where :math:`L_{2D}` is the steady heat flow through a vertical section of the
edge (the slab layers over half the characteristic dimension :math:`B'`, the
wall block with the building wall closing its top, and Core's soil out to the
far-field and deep boundaries) and :math:`U` is the ISO 13370 floor
transmittance. ``epsm_rc.slab_edge`` solves the section by finite volumes. On
homogeneous ground without a bridge it reproduces the ISO 13370 equation
within 4 %.

:math:`\Psi` times the exposed perimeter is the ISO 13370 ground junction
term. It joins the steady and both periodic coefficients, so the edge reaches
the same monthly equivalent environment as the floor and its loss lags outdoor
air with the floor's (below). In ISO 52016-1 it is a light perimeter strip,
0.5 m wide, from the room to that environment; folding it into the floor
element would need a negative virtual layer on a well-insulated slab. In 5R1C
it adds to the floor conductance. For the illustrative reference
slab (150 mm concrete on 150 mm insulation) :math:`\Psi` is 0.47 W/(m·K),
about as much heat as the floor itself loses on a 10 m by 8 m house. The value
and its inputs are in ``diagnostics["ground_reduction"]["slab_edge"]``.

When Core declares the foundation wall (``FoundationSpec.footing_wall``, with
``wall_depth_below_slab_m``), the section uses that wall instead of the default
block: its layers from the slab outwards, as wide as their total thickness and
reaching that far below the slab, as in Kiva. EPSM's ``ubem_v1`` record policy
gives single-family houses an insulated edge beam of this kind (100 mm of the
slab insulation outside the slab concrete, 0.3 m below the slab); it lowers
:math:`\Psi` for the reference slab from 0.47 to about 0.21 W/(m·K). The ISO
13370 floor terms do not change. A declared wall under a basement and a
footing block (``footing_material``) are refused.

Phase lag
~~~~~~~~~

The soil stores heat, so the ground loss lags outdoor air. EnergyPlus Kiva's
monthly floor loss on catalogue slabs peaks in March, one to two months after
the coldest month, and stays high into early summer. ISO 13370:2017 (Annex C,
formula C.3) delays the external periodic term by a phase difference
:math:`\beta` and advances the internal one by :math:`\alpha`. Annex H,
Table H.2 gives both in whole months:

.. list-table::
   :header-rows: 1

   * - Floor type
     - :math:`\alpha`
     - :math:`\beta`
   * - Slab on ground, no edge insulation
     - 0
     - 1
   * - Slab on ground, internal horizontal edge insulation
     - 0
     - 1
   * - Slab on ground, vertical or external edge insulation
     - 0
     - 2
   * - Suspended floor
     - 0
     - 0
   * - Heated or unheated basement
     - 0
     - 1

RC applies :math:`\beta` to the external term
(``epsm_rc.ground.external_phase_lag_months(floor_type, edge_insulation)``;
applied through ``external_lag_months`` in ``monthly_ground_heat_flows`` and in
the unheated-basement balance ``unheated_basement_temperatures``). With
:math:`\alpha = 0` the internal term has no offset. Core declares no
horizontal edge insulation, so a slab on ground takes 2 months when Core
declares a foundation wall (``FoundationSpec.footing_wall``) whose thermal
resistance exceeds that of the soil it replaces (the standard's additional
edge-insulation resistance :math:`R' > 0`), and 1 month otherwise. Insulation
under the whole slab is all-over insulation, not edge insulation. The
``ubem_v1`` single-family edge beam takes 2 months; a plain concrete wall, or
none, takes 1. The choice and its resistance are in
``diagnostics["ground_reduction"]["edge_insulation"]`` and the lag in
``external_lag_months``. H.3 notes that the precise value does not
significantly affect energy results. The lag is not fitted to EnergyPlus. The
annual loss does not change; heating-season loss falls.

An earlier version of this release used
:math:`\beta = 1.5 - 0.42 \ln(\delta / (d_t + 1))` months, taken from
secondary descriptions of the monthly method (about 1.7 months for the
reference slab). The 2017 text has no such expression, so RC follows Table H.2
(#180). The expression fitted Kiva slightly better on the reference houses
below (mean absolute difference 2.0 % against 2.4 %); on the catalogue
stand-ins multifamily Advanced moves from 0.89 to 0.92 × and single-family is
unchanged.

Sun on the ground surface
~~~~~~~~~~~~~~~~~~~~~~~~~

Kiva's ground surface absorbs sunlight (Core writes a solar absorptance of 0.9)
and loses long-wave heat to the sky. In summer this warms the soil around
the building well above outdoor air, so shallow basement walls even gain heat
from the soil. With the sun on the ground switched off, EnergyPlus's July
basement on the 10 m by 8 m reference house falls from 22 to 14 °C (#199). RC
therefore uses the monthly sol-air temperature of the ground surface as ISO
13370's external environment:

.. math::

   \theta_{sol,m} = \theta_{e,m} + R_{se}\left(a\,\bar I_{h,m} - \varepsilon\, h_r\, \Delta\theta_{er}\right),

with the monthly mean global horizontal irradiance :math:`\bar I_{h,m}`,
``outside_roof_resistance_m2_k_w`` (:math:`R_{se}` = 0.04),
``sky_radiation_coefficient_w_m2_k`` (:math:`h_r` = 5) and
``sky_air_temperature_difference_k`` (:math:`\Delta\theta_{er}` = 11 K).
``iso13370_ground_solar_absorptance`` and ``iso13370_ground_thermal_emittance``
(default 0.9 and 0.9, Core's Kiva values) set :math:`a` and
:math:`\varepsilon`; both 0 give outdoor air. In Gothenburg the surface is
about 6 K above the air in June and 1 K below in December. Air exchange of an
unconditioned basement still uses outdoor air. The ground report gives
``ground_surface_basis`` and ``monthly_ground_surface_c``.

The section is steady and two-dimensional. It has no corner effect. Basements get no edge term; their walls are in the ISO
13370 coefficients. The ``conductance_multiplier`` policy is unchanged.

Annual heating against EnergyPlus 24.2 (Kiva), illustrative reference
buildings, RC ISO 52016-1 with this ground policy:

.. list-table::
   :header-rows: 1

   * - Case
     - Without edge
     - With edge
     - Edge and lag
   * - Gothenburg, 10 m × 8 m, 1 storey
     - 0.85
     - 1.08
     - 1.01
   * - 2 storeys
     - 0.91
     - 1.05
     - 1.01
   * - 3 storeys
     - 0.94
     - 1.05
     - 1.01
   * - 6 storeys
     - 0.98
     - 1.04
     - 1.01
   * - Gothenburg, 20 m × 16 m, 1 storey
     - 0.87
     - 1.02
     - 0.98
   * - Gothenburg, 6 m × 6 m, 2 storeys
     - 0.91
     - 1.08
     - 1.03
   * - Gothenburg, 40 m × 12 m, 3 storeys
     - 0.93
     - 1.00
     - 0.97
   * - Kiruna, 10 m × 8 m, 1 storey
     - 0.89
     - 1.09
     - 1.04
   * - Kiruna, 10 m × 8 m, 3 storeys
     - 0.98
     - 1.07
     - 1.04
   * - Malmö, 10 m × 8 m, 2 storeys
     - 0.93
     - 1.08
     - 1.04
   * - Stockholm, 20 m × 16 m, 1 storey
     - 0.90
     - 1.06
     - 1.01

The mean absolute difference falls from 8 % without the edge to 5.5 % with
it, and to 2.4 % with the edge in the ISO terms, the Table H.2 phase lag
(1 month; these houses declare no foundation wall) and the same-hour
heat-recovery rule (#176, #180; EnergyPlus 24.2.0a and RC rerun 16 December 2026). The paragraph
below describes the "with edge" column. RC is now a few per
cent above EnergyPlus where it was below, and the two tallest cases are
further from EnergyPlus than before. Two things contribute. Each storey above
the ground costs about 3.5 % more in RC than in EnergyPlus, which the missing
ground loss used to hide. And the steady edge term followed outdoor air, while
Kiva's soil stores heat and its ground surface gains sun: on the one-storey
Gothenburg house RC's floor and edge lose roughly a tenth more over the
heating season than Kiva's slab.

The monthly reference heat loss is calculated as

.. math::

   \Phi_m = H_g(\bar\theta_i-\bar\theta_e)
            + H_{pi}(\theta_{i,m}-\bar\theta_i)
            - H_{pe}(\theta_{e,m}-\bar\theta_e).

Monthly outdoor means come from the captured EPW. Indoor reference means come
from the domain's heating-setpoint schedule. Actual calendar-month hours weight
both annual means, including February in leap years. The external outdoor
deviation is taken :math:`\beta` months earlier (Phase lag, above).
An equivalent monthly environment is then obtained from
``theta_equivalent = theta_indoor_reference - Phi / H_g``.

This environment is not an observed soil or outside-slab temperature. At the
declared indoor reference it reproduces the monthly heat-flow equation. The
hourly 5R1C network still uses its equivalent central node and instantaneous
coupling to that boundary. Indoor changes, free-floating summer temperatures,
intermittent controls, surface exchange and ground thermal history are therefore
approximated. This policy does not implement ISO 13370's detailed dynamic
simulation provisions, and matching annual totals does not validate hourly loads.

Existing explicit Core monthly ground temperatures take precedence. They keep
raw assembly conductance and bypass this coefficient reduction, so ground
resistance is not counted twice. Results report the effective method and inputs
under ``diagnostics["ground_reduction"]``. Coupled main/basement results include
separate domain ground reports; only the domain in contact with soil receives
the foundation conductance and forcing.

The adapter restricts this policy to the foundation topologies it can resolve
explicitly. Unsupported edge, footing, mixed-foundation or unconditioned-space
conditions raise a diagnostic rather than silently selecting another method.
The standalone coefficient functions in ``epsm_rc.ground`` accept explicit
dimensions and resistances independently of Core.

Verification
------------

Tests compare slab and basement coefficients with published government reference
tables, check limiting cases and the weighted annual energy identity, verify
Core resistance/geometry handoff and unchanged thermal storage, and compare
native with Python execution. Legacy prescribed-temperature and fixed-multiplier
tests remain separate. Inter-engine studies retain their EnergyPlus baseline
and declare the new method's assumptions.

References
----------

* `ISO 13370:2017 <https://www.iso.org/standard/65716.html>`_, slab and heated
  basement coefficients, annual-periodic and monthly methods.
* `UK Home Energy Model technical documentation
  <https://www.gov.uk/government/publications/home-energy-model-technical-documentation>`_.
* `ISO 13790:2008 <https://www.iso.org/standard/41974.html>`_, the reduced zone
  network; the ground coefficient alone does not establish its prediction accuracy.
