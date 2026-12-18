import hashlib
import math
from homeassistant.components import conversation
from . import DOMAIN

def snapshot(hass, options):
    result = {}
    labels = options.get("labels", {})
    for entity in options.get("sensors", []):
        if not entity.startswith("sensor."):
            continue
        state = hass.states.get(entity)
        if state is None:
            continue
        try:
            value = float(state.state)
        except (ValueError,TypeError):
            continue
        if math.isfinite(value):
            name = labels.get(entity) or f"{state.name} {state.attributes.get('unit_of_measurement', '')}".strip()
            result[name] = [value, state.last_reported.isoformat(timespec="seconds")]
    return result


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Agent(entry)])


class Agent(conversation.ConversationEntity):
    _attr_name = "Codex Voice"
    _attr_should_poll = False

    def __init__(self, entry):
        self.entry = entry
        self._attr_unique_id = entry.entry_id

    @property
    def supported_languages(self):
        return ["de"]

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        conversation.async_set_agent(self.hass, self.entry, self)

    async def async_will_remove_from_hass(self):
        conversation.async_unset_agent(self.hass, self.entry)
        await super().async_will_remove_from_hass()

    async def _async_handle_message(self, user_input, chat_log):
        key = (chat_log.conversation_id, user_input.context.user_id,
               user_input.device_id, user_input.satellite_id)
        session = hashlib.sha256(repr(key).encode()).hexdigest()
        try:
            if len(user_input.text) > 800:
                answer = "Bitte stelle eine kürzere Frage."
            else:
                answer = await self.hass.data[DOMAIN].ask(
                    dict(session=session, text=user_input.text, values=snapshot(self.hass, self.entry.options)))
        except (TimeoutError, ConnectionError):
            answer = "Codex ist gerade nicht erreichbar."
        chat_log.async_add_assistant_content_without_tools(
            conversation.AssistantContent(agent_id=self.entity_id, content=answer))
        return conversation.async_get_result_from_chat_log(user_input, chat_log)
