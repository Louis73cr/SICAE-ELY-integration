"""SICAE-ELY: Linky data from espaceclient.sicae-ely.fr, one device per contract (PRM).

Live values go to sensors; the whole history is imported as external long-term
statistics (Energy dashboard): sicae_ely:<prm>_consommation and _puissance_max.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    get_last_statistics,
)
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import AuthError, SicaeEly, merge_days

DOMAIN = "sicae_ely"
_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, entry):
    client = SicaeEly(entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD])
    try:
        sites = await hass.async_add_executor_job(_list_sites, client)
    except AuthError as err:
        raise ConfigEntryAuthFailed(err) from err
    except Exception as err:
        raise ConfigEntryNotReady(err) from err

    sites = [s for s in sites if s["prm"] == entry.data.get("prm")]
    if not sites:
        raise ConfigEntryNotReady(f"Contrat {entry.data.get('prm')} introuvable sur le compte")
    coord = SicaeCoordinator(hass, entry, client, sites)
    entry.runtime_data = coord
    await hass.config_entries.async_forward_entry_setups(entry, [Platform.SENSOR])
    # First run backfills the whole history (~3 min per contract): don't block setup.
    entry.async_create_background_task(hass, coord.async_refresh(), "sicae_ely first refresh")
    return True


async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, [Platform.SENSOR])


def _list_sites(client: SicaeEly) -> list[dict]:
    with client.session():
        return client.sites()


def _local(d: date | datetime) -> datetime:
    if not isinstance(d, datetime):
        d = datetime(d.year, d.month, d.day)
    return d.replace(tzinfo=dt_util.get_default_time_zone())


class SicaeCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry, client: SicaeEly, sites: list[dict]):
        # 30 min: catches the J-1 data soon after it lands; logout frees the account for the browser in between.
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=timedelta(minutes=30))
        self.client, self.sites = client, sites

    async def _last(self, sid: str):
        """(start, sum) of the last imported statistic, or (None, 0)."""
        rows = await get_instance(self.hass).async_add_executor_job(
            get_last_statistics, self.hass, 1, sid, True, {"sum"})
        if not rows.get(sid):
            return None, 0.0
        r = rows[sid][0]
        return dt_util.utc_from_timestamp(r["start"]), r.get("sum") or 0.0

    async def _async_update_data(self):
        data = {}
        for site in self.sites:
            prm = site["prm"]
            cons_id, pmax_id = f"{DOMAIN}:{prm}_consommation", f"{DOMAIN}:{prm}_puissance_max"
            last_c, sum_c = await self._last(cons_id)
            last_p, _ = await self._last(pmax_id)
            try:
                d = await self.hass.async_add_executor_job(self._fetch, site["ref"], last_c, last_p)
            except AuthError as err:
                raise ConfigEntryAuthFailed(err) from err
            except Exception as err:
                raise UpdateFailed(f"{prm}: {err}") from err
            data[prm] = d

            # --- consumption: whole days, daily total spread over the load curve
            points = {}
            last_day = dt_util.as_local(last_c).date() if last_c else None
            for day, hours in merge_days(d["daily"], d["hourly"], d["curve_start"]).items():
                if last_day and day <= last_day:
                    continue
                for t, kwh in hours:
                    # spring DST: nonexistent 02:00 lands on 03:00 → add up
                    # ponytail: autumn 02:00 appears once in the portal, the hour is merged (total still right)
                    k = dt_util.as_utc(_local(t))
                    points[k] = points.get(k, 0) + kwh
            stats = []
            for start in sorted(points):
                sum_c += points[start]
                stats.append({"start": start, "state": points[start], "sum": sum_c})
            if stats:
                async_add_external_statistics(self.hass, {
                    "statistic_id": cons_id, "source": DOMAIN, "name": f"SICAE {prm} consommation",
                    "unit_of_measurement": "kWh", "unit_class": "energy",
                    "has_sum": True, "mean_type": StatisticMeanType.NONE,
                }, stats)
                _LOGGER.info("%s: %d consumption statistics imported", prm, len(stats))

            # --- daily max apparent power
            stats = [{"start": _local(day), "mean": v, "min": v, "max": v}
                     for day, (v, _t) in sorted(d["max_power"].items())
                     if not last_p or _local(day) > last_p]
            if stats:
                async_add_external_statistics(self.hass, {
                    "statistic_id": pmax_id, "source": DOMAIN, "name": f"SICAE {prm} puissance max",
                    "unit_of_measurement": "kVA", "unit_class": "apparent_power",
                    "has_sum": False, "mean_type": StatisticMeanType.ARITHMETIC,
                }, stats)
        return data

    def _fetch(self, ref: str, last_c: datetime | None, last_p: datetime | None) -> dict:
        """Blocking: everything for one contract, history only past what is imported."""
        with self.client.session() as c:
            return self._fetch_logged_in(c, ref, last_c, last_p)

    def _fetch_logged_in(self, c: SicaeEly, ref, last_c, last_p) -> dict:
        c.select_site(ref)
        today = dt_util.now().date()
        since_c = dt_util.as_local(last_c).date() if last_c else None
        since_p = dt_util.as_local(last_p).date() if last_p else None
        # Sensors need this month and the previous one even when statistics are up to date.
        recent = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
        linky = c.linky()
        out = {
            "home": c.home(),
            "linky": linky,
            "monthly": c.monthly(),
            "daily": c.daily(min(since_c, recent) if since_c else None),
            "max_power": c.max_power(min(since_p, recent) if since_p else None),
            "hourly": {},
            "curve_start": None,
        }
        if linky.get("courbe_active") and linky.get("courbe_depuis"):
            out["curve_start"] = datetime.strptime(linky["courbe_depuis"], "%d/%m/%Y").date()
            out["hourly"] = c.hourly(since_c or out["curve_start"], today + timedelta(days=1))
        return out
