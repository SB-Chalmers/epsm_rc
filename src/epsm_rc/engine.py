"""epsm_rc behind Core's shared engine interface.

``epsm_core.engine("rc")`` returns an :class:`RCEngine`. It is registered under
the ``epsm_core.engines`` entry-point group, so Core finds it without importing
epsm_rc. Requires the ``platform`` extra.
"""

from __future__ import annotations

__all__ = ["DEFAULT_SETTINGS", "RCEngine"]

DEFAULT_SETTINGS = {
    "airflow_policy": "sensible_only_unlimited_supply",
    "ground_policy": "conductance_multiplier",
}
"""Reduction policies used when ``RCEngine`` is created without settings."""


def _as_building(building):
    from epsm_core import BuildingSnapshot

    return building.to_building() if isinstance(building, BuildingSnapshot) else building


class RCEngine:
    """The reduced RC model as a Core simulation engine.

    Parameters
    ----------
    settings : RCSettings or dict, optional
        Reduction settings. By default ``DEFAULT_SETTINGS``: sensible-only
        airflow with unlimited supply and the ground conductance multiplier,
        with every other choice at its closest-to-EnergyPlus default.
    preparation_cache : PreparationCache, optional
        Reuse of geometry preparation across runs of this engine.

    Attributes
    ----------
    name : str
        ``"epsm_rc"``.
    settings : RCSettings
        The effective settings.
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

        self.settings = _settings(RCSettings(**DEFAULT_SETTINGS) if settings is None
                                  else settings)
        self.preparation_cache = preparation_cache

    def __repr__(self):
        return f"RCEngine(settings={self.settings!r})"

    @property
    def assumptions(self):
        """Plain-language reduction choices of this engine, one per line."""
        settings = self.settings
        return (
            f"epsm_rc reduced thermal model: {settings.thermal_model.value}",
            f"airflow policy: {settings.airflow_policy.value}",
            f"ground policy: {settings.ground_policy.value}",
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

        report = preflight(_as_building(building), weather=weather, settings=self.settings)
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

        return simulate_building(_as_building(building), weather=weather, directory=directory,
                                 settings=self.settings,
                                 preparation_cache=self.preparation_cache)
