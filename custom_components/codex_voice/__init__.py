"""Relay conversation data to one authenticated, admin-only HA WebSocket."""
import asyncio
from uuid import uuid4
import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.const import Platform
from homeassistant.core import callback

DOMAIN = "codex_voice"
PLATFORMS = [Platform.CONVERSATION]


class Relay:
    def __init__(self):
        self.client = None
        self.pending = {}

    def detach(self):
        self.client = None
        for future in self.pending.values():
            if not future.done():
                future.set_exception(ConnectionError())

    async def ask(self, data):
        if not self.client or len(self.pending) >= 2:
            raise ConnectionError()
        conn, sid = self.client
        key = uuid4().hex
        future = self.pending[key] = asyncio.get_running_loop().create_future()
        try:
            conn.send_event(sid, dict(data, request=key))
            return await asyncio.wait_for(future, 35)
        finally:
            self.pending.pop(key, None)


@websocket_api.websocket_command({vol.Required("type"): "codex_voice/subscribe"})
@websocket_api.require_admin
@callback
def subscribe(hass, connection, msg):
    relay = hass.data[DOMAIN]
    if relay.client:
        connection.send_error(msg["id"], "busy", "Already connected")
        return
    relay.client = connection, msg["id"]
    connection.subscriptions[msg["id"]] = relay.detach
    connection.send_result(msg["id"])


@websocket_api.websocket_command({
    vol.Required("type"): "codex_voice/reply",
    vol.Required("request"): str,
    vol.Required("answer"): vol.All(str, vol.Length(min=1, max=400)),
})
@websocket_api.require_admin
@callback
def reply(hass, connection, msg):
    relay = hass.data[DOMAIN]
    f = relay.pending.get(msg["request"])
    if not relay.client or connection is not relay.client[0] or not f or f.done():
        connection.send_error(msg["id"], "invalid", "No matching request")
        return
    f.set_result(msg["answer"])
    connection.send_result(msg["id"])


async def async_setup(hass, config):
    hass.data[DOMAIN] = Relay()
    for handler in (subscribe, reply):
        websocket_api.async_register_command(hass, handler)
    return True


async def async_setup_entry(hass, entry):
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
