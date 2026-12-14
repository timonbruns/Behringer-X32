"""Kanal-/Bus-/DCA-/Main-Schalter (an = aktiv, aus = stumm) wie am X32."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, mixer_targets
from .entity import X32Entity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    hub = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(X32OnSwitch(hub, *t) for t in mixer_targets())


class X32OnSwitch(X32Entity, SwitchEntity):
    _attr_icon = "mdi:volume-high"

    def __init__(self, hub, key: str, label: str, fader: str, on: str, name_addr: str | None) -> None:  # noqa: ANN001
        super().__init__(hub, f"{key}_on")
        self.entity_id = f"switch.x32_{key}_on"
        self.address = on
        self._attr_name = f"{label} An"
        self._attr_is_on = None

    async def async_added_to_hass(self) -> None:
        @callback
        def _upd(args: list[Any]) -> None:
            if args:
                self._attr_is_on = bool(int(args[0]))
                self.async_write_ha_state()

        self.async_on_remove(self.hub.client.subscribe(self.address, _upd))
        await super().async_added_to_hass()

    async def async_refresh_from_mixer(self) -> None:
        await self.hub.client.get(self.address)

    async def _set(self, on: bool) -> None:
        self.hub.client.send(self.address, 1 if on else 0)
        self._attr_is_on = on
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)
