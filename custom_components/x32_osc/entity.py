"""Gemeinsame Basisklasse."""
from __future__ import annotations

from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import SIGNAL_CONNECTION


class X32Entity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, hub, key: str) -> None:  # noqa: ANN001
        self.hub = hub
        self._attr_unique_id = f"{hub.entry.entry_id}_{key}"
        self._attr_device_info = hub.device_info
        hub.entities[key] = self

    @property
    def available(self) -> bool:
        return self.hub.client.online

    async def async_added_to_hass(self) -> None:
        @callback
        def _conn(online: bool) -> None:
            self.async_write_ha_state()
            if online:
                self.hass.async_create_task(self.async_refresh_from_mixer())

        self.async_on_remove(
            async_dispatcher_connect(self.hass, f"{SIGNAL_CONNECTION}_{self.hub.entry.entry_id}", _conn)
        )
        if self.hub.client.online:
            self.hass.async_create_task(self.async_refresh_from_mixer())

    async def async_refresh_from_mixer(self) -> None:
        """Wird bei (Wieder-)Verbindung aufgerufen; Unterklassen fragen ihren Wert ab."""
