from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Callable

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfApparentPower, UnitOfEnergy
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import DOMAIN


def _prev_month(d: date) -> date:
    return (d.replace(day=1) - timedelta(days=1)).replace(day=1)


def _last(dct: dict):
    return dct[max(dct)] if dct else None


@dataclass(frozen=True, kw_only=True)
class Desc(SensorEntityDescription):
    value: Callable[[dict], object]
    attrs: Callable[[dict], dict] = lambda d: {}


KWH = dict(native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR, device_class=SensorDeviceClass.ENERGY)
KVA = dict(native_unit_of_measurement=UnitOfApparentPower.KILO_VOLT_AMPERE, device_class=SensorDeviceClass.APPARENT_POWER)

SENSORS = [
    Desc(key="index", name="Index", state_class=SensorStateClass.TOTAL_INCREASING, **KWH,
         value=lambda d: d["home"].get("index"),
         attrs=lambda d: {"date": d["home"].get("index_date")}),
    Desc(key="conso_veille", name="Consommation dernier jour", **KWH,
         value=lambda d: _last(d["daily"]),
         attrs=lambda d: {"date": max(d["daily"]) if d["daily"] else None}),
    Desc(key="conso_mois", name="Consommation mois en cours", **KWH,
         value=lambda d: d["monthly"].get(dt_util.now().date().replace(day=1))),
    Desc(key="conso_mois_precedent", name="Consommation mois précédent", **KWH,
         value=lambda d: d["monthly"].get(_prev_month(dt_util.now().date())),
         attrs=lambda d: {"historique": {k.strftime("%Y-%m"): v for k, v in sorted(d["monthly"].items())}}),
    Desc(key="puissance_max", name="Puissance max dernier jour", state_class=SensorStateClass.MEASUREMENT, **KVA,
         value=lambda d: (_last(d["max_power"]) or (None,))[0],
         attrs=lambda d: {"heure": _last(d["max_power"])[1] if d["max_power"] else None}),
    Desc(key="puissance_souscrite", name="Puissance souscrite", entity_category=EntityCategory.DIAGNOSTIC, **KVA,
         value=lambda d: d["linky"].get("puissance_souscrite")),
    Desc(key="linky", name="Compteur Linky", entity_category=EntityCategory.DIAGNOSTIC,
         value=lambda d: d["linky"].get("compteur"),
         attrs=lambda d: {k: v for k, v in d["linky"].items() if k not in ("prm", "compteur")}),
]


async def async_setup_entry(hass, entry, async_add_entities):
    coord = entry.runtime_data
    async_add_entities(SicaeSensor(coord, site, desc) for site in coord.sites for desc in SENSORS)


class SicaeSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coord, site: dict, desc: Desc):
        super().__init__(coord)
        self.entity_description, self.prm = desc, site["prm"]
        self._attr_unique_id = f"{self.prm}_{desc.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, self.prm)}, name=f"Linky {self.prm}",
            manufacturer="SICAE-ELY", model="Linky", serial_number=self.prm)

    @property
    def _d(self):
        return (self.coordinator.data or {}).get(self.prm)

    @property
    def available(self):
        return super().available and self._d is not None

    @property
    def native_value(self):
        return self.entity_description.value(self._d)

    @property
    def extra_state_attributes(self):
        return self.entity_description.attrs(self._d)
