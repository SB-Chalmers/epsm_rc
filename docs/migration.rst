Compatibility and migration
===========================

RC retains supported standalone and advanced public APIs. The physical
Building route is recommended for new building studies; it preserves input
ownership and the common full/reduced engine boundary.

The following interfaces remain during migration. Their removal will be no
earlier than 0.13.0, with a release note describing the replacement:

* ``create_swedish_villa`` and ``create_swedish_apartment`` (deprecated, removal
  in 0.15.0) retain historical, unsourced era assumptions. Use epsm_data's
  ``Catalogue.load().reduced_order_inputs(archetype_id)`` with explicit geometry.
* ``BuildingGeometry`` (deprecated, removal in 0.15.0) duplicates Core geometry.
  Use ``epsm_core.GeometrySpec.from_footprint``, ``WindowLayoutSpec``,
  ``FacadeSpec`` and ``epsm_core.Building``.
* ``FootprintImporter`` (deprecated, removal in 0.15.0) duplicates
  ``epsm_core.gis``: ``footprint_from_osm``, ``footprint_from_geojson``,
  ``footprints_from_geojson`` and ``footprints_from_file``.
* ``HeatPump`` retains installation-dependent selection and now warns with the
  selected concrete model. Choose ``HeatPumpCarnot`` or ``HeatPumpHPLib`` explicitly.
* ``use_config`` in the Swedish factories and ``thermal_mass_class`` in historical
  parametric authoring are compatibility inputs. Prefer explicit numerical inputs.
* ``generate_idf``, ``generate_polygon_idf`` and ``get_eplus_surfaces`` were
  removed in 0.14.0. Use Core's ``EnergyPlusCompiler`` or
  ``prepare_engine_comparison`` with fully authored physical inputs.
* ``default_weather`` is a retired migration error. Select a local EPW, captured
  Core Weather or ``load_epw(preset="goteborg")`` explicitly.

Named settings replace policy profiles (0.12.0). ``RCSettings()`` now defaults
to ISO 52016-1 with air-temperature control, angular window optics, midpoint
solar time, heat recovery only when beneficial and cold attics as unconditioned
zones, so default results change. ``RCSettings.from_policy``, the
``policy_version`` keyword of saved 0.11 settings, the keywords
``window_optics_method``, ``solar_time_reference``, ``heat_recovery_control`` and
``iso52016_control_temperature`` and the values ``simple_glazing_angular_v1``,
``interval_midpoint``, ``continuous``, ``load_dependent_bypass`` and
``iso52016_1_hourly`` warn and map to the new choices. Replace
``from_policy("epsm_rc_5r1c_v1", ...)`` with
``RCSettings(thermal_model="iso13790_5r1c", window_optics="constant_shgc",
solar_time="hour_start", heat_recovery="always", ...)``.

``ParametricBuilding`` and ``get_5r1c_params`` remain historical standalone
conveniences. They do not infer a physical Core Building. Existing import names
continue to resolve; advanced imports are loaded only when requested.

``HeatPump`` rejects unknown keyword arguments. Failed explicit hplib model or
design calculations now raise actionable errors instead of choosing a generic
model or estimating half the reference capacity. Treat that behavior as a
scientific failure correction, not numerical equivalence with the fallback.

The first ``Building5R1C.simulate_with_epw`` call now rebuilds ground conductance
when it selects the existing monthly defaults. Its demand matches repeated runs
and runs with those same defaults supplied explicitly. Earlier first runs could
combine monthly ground forcing with conductance prepared for the static boundary;
affected standalone results intentionally change.

Historical calculation reports and the BESTEST script are retained under
``docs/history`` with their source revision. Those records are not current release
validation or certification. Bundled weather files remain distributed resources;
no station is removed in this release.

Preparation and source identity
-------------------------------

Simulation creates one owned preparation per Building and independent state for
each conditioned domain. Source and dependency identity is captured lazily once
per Python process. Restart after editing installed source or dependencies.
``PreparationCache.batch()`` remains accepted as a compatibility context manager;
it does not monitor source files or change cache lifetime.

Weather cache ownership
-----------------------

``load_epw`` returns a detached wrapper on every call, sharing only immutable
hourly buffers. Code must compare recorded content fingerprints rather than
Python object identity. Reassigning an attribute on one wrapper cannot affect
another load. Calendar validation and parsing use the same captured weather bytes.
