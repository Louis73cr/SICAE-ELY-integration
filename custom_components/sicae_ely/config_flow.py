import voluptuous as vol
from homeassistant.config_entries import ConfigFlow
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME

from .api import AuthError, SicaeEly
from . import DOMAIN

CONF_PRM = "prm"


class SicaeElyFlow(ConfigFlow, domain=DOMAIN):
    """One entry per contract (PRM): add the integration again for another one."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input:
            client = SicaeEly(user_input[CONF_USERNAME], user_input[CONF_PASSWORD])
            try:
                await self.hass.async_add_executor_job(client.login)
                sites = await self.hass.async_add_executor_job(client.sites)
            except AuthError:
                errors["base"] = "invalid_auth"
            except Exception:  # noqa: BLE001
                errors["base"] = "cannot_connect"
            else:
                done = {e.unique_id for e in self._async_current_entries()}
                self._creds = user_input
                self._sites = {s["prm"]: s["name"] for s in sites if s["prm"] not in done}
                if not self._sites:
                    return self.async_abort(reason="already_configured")
                return await self.async_step_site()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_USERNAME): str, vol.Required(CONF_PASSWORD): str}),
            errors=errors,
        )

    async def async_step_site(self, user_input=None):
        if user_input:
            prm = user_input[CONF_PRM]
            await self.async_set_unique_id(prm)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=self._sites[prm], data={**self._creds, CONF_PRM: prm})
        return self.async_show_form(step_id="site", data_schema=vol.Schema({
            vol.Required(CONF_PRM): vol.In({p: f"{p} — {n}" for p, n in self._sites.items()})}))
