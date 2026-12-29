"""RC reads Core's resolved uses by content ID (schema 2) and in place (schema 1)."""

from types import MappingProxyType

from epsm_core import Building
from epsm_core.specs import UseSpec

from epsm_rc.domains import _use
from epsm_rc.topology import _signature

USE = Building(preset="illustrative-reference").operation.model_dump(mode="json")
AIRFLOW = {"ventilation": "exhaust"}


def _zone(use, identity=None):
    zone = {"operation": MappingProxyType(use), "airflow": MappingProxyType(AIRFLOW)}
    if identity is not None:
        zone["operation_id"] = identity
    return MappingProxyType(zone)


def test_signature_uses_the_content_id_when_core_gives_one():
    other = dict(USE, equipment_gain_w_m2=USE["equipment_gain_w_m2"] + 1)
    assert _signature(_zone(USE, "use-a")) == _signature(_zone(USE, "use-a"))
    assert _signature(_zone(USE, "use-a")) != _signature(_zone(other, "use-b"))
    # Schema 1: the use is compared by its content, as before.
    assert _signature(_zone(USE)) == _signature(_zone(dict(USE)))
    assert _signature(_zone(USE)) != _signature(_zone(other))


def test_each_use_id_is_validated_once():
    validated = {}
    first = _use(_zone(USE, "use-a"), validated)
    assert _use(_zone(USE, "use-a"), validated) is first
    assert isinstance(first, UseSpec) and set(validated) == {"use-a"}
    assert _use(_zone(USE), validated) == first and set(validated) == {"use-a"}
