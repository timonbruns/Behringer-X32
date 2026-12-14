"""Kanalnamen (Scribble Strip) der Vocal-Slots und Eingabefeld für neue Presetnamen."""
from __future__ import annotations

from typing import Any

from homeassistant.components.text import TextEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DOMAIN
from .entity import X32Entity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    hub = hass.data[DOMAIN][entry.entry_id]
    ents: list[TextEntity] = [
        X32ChannelName(hub, ch, f"voc{i + 1}_name", f"Voc {i + 1} Kanalname") for i, ch in enumerate(hub.vocal_channels)
    ]
    ents += [X32ChannelName(hub, ch, f"ch{ch:02d}_name", f"CH{ch:02d} Kanalname") for ch in hub.instrument_channels]
    ents.append(X32NewPresetName(hub))
    async_add_entities(ents)


class X32ChannelName(X32Entity, TextEntity):
    _attr_native_max = 12
    _attr_icon = "mdi:form-textbox"

    def __init__(self, hub, ch: int, key: str, name: str) -> None:  # noqa: ANN001
        super().__init__(hub, key)
        self.ch = ch
        self.address = f"/ch/{ch:02d}/config/name"
        self._attr_name = name
        self._attr_native_value = None

    async def async_added_to_hass(self) -> None:
        @callback
        def _upd(args: list[Any]) -> None:
            if args:
                self._attr_native_value = str(args[0])
                self.async_write_ha_state()

        self.async_on_remove(self.hub.client.subscribe(self.address, _upd))
        await super().async_added_to_hass()

    async def async_refresh_from_mixer(self) -> None:
        await self.hub.client.get(self.address)

    async def async_set_value(self, value: str) -> None:
        value = value[:12]
        self.hub.client.send(self.address, value)
        self._attr_native_value = value
        self.async_write_ha_state()


class X32NewPresetName(X32Entity, TextEntity, RestoreEntity):
    _attr_native_max = 32
    _attr_icon = "mdi:rename"
    _attr_name = "Neuer Presetname"

    def __init__(self, hub) -> None:  # noqa: ANN001
        super().__init__(hub, "preset_new_name")
        self._attr_native_value = ""

    @property
    def available(self) -> bool:
        return True

    async def async_added_to_hass(self) -> None:
        if (last := await self.async_get_last_state()) and last.state not in ("unknown", "unavailable"):
            self._attr_native_value = last.state
        await super().async_added_to_hass()

    async def async_set_value(self, value: str) -> None:
        self._attr_native_value = value
        self.async_write_ha_state()
