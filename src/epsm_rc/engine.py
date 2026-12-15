"""epsm_rc behind Core's shared engine interface.

``epsm_core.engine("rc")`` returns an :class:`RCEngine`. It is registered under
the ``epsm_core.engines`` entry-point group, so Core finds it without importing
epsm_rc. Requires the ``platform`` extra.
"""

from __future__ import annotations

__all__ = ["DEFAULT_SETTINGS", "FALLBACK_SETTINGS", "RCEngine"]

DEFAULT_SETTINGS = {
    "airflow_policy": "sensible_only_unlimited_supply",
    "ground_policy": "iso13370_periodic_approximation",
    "iso13370_wall_thickness_m": 0.3,
    "iso13370_wall_thickness_source": (
        "RCEngine default: 0.3 m wall at grade, the width of the EnergyPlus Kiva default "
        "foundation wall"
    ),
}
"""Reduction policies used when ``RCEngine`` is created without settings."""

FALLBACK_SETTINGS = {
    "airflow_policy": "sensible_only_unlimited_supply",
    "ground_policy": "conductance_multiplier",
}
"""Policies a default ``RCEngine`` uses for a foundation ISO 13370 cannot resolve."""


def _iso13370_refusal(message):
    """Whether a message is ISO 13370 declining the building's foundation."""
    return "ISO13370" in message or "ISO 13370" in message


def _as_building(building):
    from epsm_core import BuildingSnapshot

    return building.to_building() if isinstance(building, BuildingSnapshot) else building


class RCEngine:
    """The reduced RC model as a Core simulation engine.

    Parameters
    ----------
    settings : RCSettings or dict, optional
        Reduction settings. By default ``DEFAULT_SETTINGS``: sensible-only
        airflow with unlimited supply and ISO 13370 ground with the slab-edge
        loss, with every other choice at its closest-to-EnergyPlus default.
        Only with these defaults, a building whose foundation ISO 13370
        cannot resolve is run with ``FALLBACK_SETTINGS`` (the ground
        conductance multiplier) instead of being refused. Explicit settings
        are never replaced.
    preparation_cache : PreparationCache, optional
        Reuse of geometry preparation across runs of this engine.

    Attributes
    ----------
    name : str
        ``"epsm_rc"``.
    settings : RCSettings
        The effective settings.
    fallback_settings : RCSettings or None
        Settings for foundations the default ground policy cannot resolve;
        None when settings were given.
    assumptions : tuple of str
        The settings in plain language, for reporting with results.

    Examples
    --------
    >>> from epsm_core import engine
    >>> rc = engine("rc")
    >>> rc.name
    'epsm_rc'
    """

    name = "epsm_rc"

    def __init__(self, settings=None, *, preparation_cache=None):
        from .platform import RCSettings, _settings

        self.settings = _settings(RCSettings(**DEFAULT_SETTINGS) if settings is None else settings)
        self.fallback_settings = RCSettings(**FALLBACK_SETTINGS) if settings is None else None
        self.preparation_cache = preparation_cache

    def __repr__(self):
        settings = self.settings
        return (
            f"RCEngine(model={settings.thermal_model.value!r}, "
            f"ground={settings.ground_policy.value!r}, "
            f"airflow={settings.airflow_policy.value!r}; "
            "try engine.check(building), then engine.run(building, weather))"
        )

    @property
    def assumptions(self):
        """Plain-language reduction choices of this engine, one per line."""
        settings = self.settings
        return (
            f"epsm_rc reduced thermal model: {settings.thermal_model.value}",
            f"airflow policy: {settings.airflow_policy.value}",
            f"ground policy: {settings.ground_policy.value}"
            + (
                f" ({self.fallback_settings.ground_policy.value} where it cannot "
                "resolve the foundation)"
                if self.fallback_settings is not None
                else ""
            ),
            f"window optics: {settings.window_optics.value}",
            f"heat recovery: {settings.heat_recovery.value}",
            "sensible heat only",
        )

    def check(self, building, *, weather=None):
        """Report whether RC can simulate this building.

        Parameters
        ----------
        building : Building or BuildingSnapshot
            The building state to check.
        weather : Weather or path-like, optional
            Weather to check alongside the building. When omitted, weather is
            not reported as missing.

        Returns
        -------
        epsm_core.Readiness
            Missing inputs and unsupported features, from ``epsm_rc.preflight``.
        """
        from epsm_core import Readiness

        from .platform import preflight

        building = _as_building(building)
        report = preflight(building, weather=weather, settings=self.settings)
        if self.fallback_settings is not None and any(
            _iso13370_refusal(item["message"]) for item in report["diagnostics"]
        ):
            report = preflight(building, weather=weather, settings=self.fallback_settings)
        missing, unsupported = [], []
        for item in report["diagnostics"]:
            if item["code"] == "missing_input":
                if item["field"] != "weather" or weather is not None:
                    missing.append(item["field"])
            else:
                unsupported.append(item["message"])
        return Readiness(tuple(missing), tuple(unsupported))

    def run(self, building, *, weather, directory=None):
        """Simulate one year with the reduced RC model.

        Parameters
        ----------
        building : Building or BuildingSnapshot
            The building state to simulate.
        weather : Weather or path-like
            Complete annual EPW.
        directory : path-like, optional
            If given, ``hourly.npz`` is written there.

        Returns
        -------
        epsm_core.results.SimulationResult
            Hourly and annual results in the shared Core format.

        Raises
        ------
        ValueError
            The building or weather is not ready for RC.
        """
        from .platform import simulate_building

        building = _as_building(building)

        def simulate(settings):
            return simulate_building(
                building,
                weather=weather,
                directory=directory,
                settings=settings,
                preparation_cache=self.preparation_cache,
            )

        try:
            return simulate(self.settings)
        except ValueError as error:
            if self.fallback_settings is None or not _iso13370_refusal(str(error)):
                raise
        # ``diagnostics["ground_reduction"]["effective_method"]`` names the method used.
        return simulate(self.fallback_settings)
