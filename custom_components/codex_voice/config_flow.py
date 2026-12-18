from homeassistant import config_entries
import voluptuous as vol
from homeassistant.core import callback
from homeassistant.helpers import selector
from . import DOMAIN


class Flow(config_entries.ConfigFlow, domain=DOMAIN):
    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is None:
            return self.async_show_form(step_id="user", data_schema=vol.Schema({}))
        return self.async_create_entry(title="Codex Voice", data={})

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return SensorOptions()


class SensorOptions(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        opts = self.config_entry.options if user_input is None else user_input
        errors = {}
        if user_input is not None:
            chosen = opts.get("sensors", [])
            labels = opts.get("labels", {})
            if len(chosen) > 10 or any(not x.startswith("sensor.") for x in chosen):
                errors["sensors"] = "limit"
            elif not isinstance(labels, dict) or any(
                not isinstance(v, str) or not v.strip() or len(v) > 48 for v in labels.values()
            ):
                errors["labels"] = "invalid_label"
            else:
                return self.async_create_entry(title="", data={
                    "sensors": chosen, "labels": {k:v for k,v in labels.items() if k in chosen}})
        return self.async_show_form(step_id="init", errors=errors, data_schema=vol.Schema({
            vol.Optional("sensors", default=list(opts.get("sensors", []))):
                selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor", multiple=True)),
            vol.Optional("labels", default=dict(opts.get("labels", {}))):
                selector.ObjectSelector(),
        }))
