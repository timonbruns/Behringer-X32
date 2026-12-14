"""Monitor-Sends Kanal -> Bus als feinauflösende Number-Entitäten."""
from __future__ import annotations

import math
from typing import Any

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, mixer_targets
from .entity import X32Entity
from .osc import fader_to_db


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    hub = hass.data[DOMAIN][entry.entry_id]
    ents: list[NumberEntity] = [X32FaderNumber(hub, *t) for t in mixer_targets()]
    ents += [X32SendNumber(hub, ch, bus) for bus in hub.monitor_buses for ch in hub.send_channels]
    async_add_entities(ents)


class X32FaderNumber(X32Entity, NumberEntity):
    """Fader (Kanal/Bus/DCA/Matrix/AuxIn/Main), Wert 0..1 wie am X32, feine Auflösung."""

    _attr_native_min_value = 0.0
    _attr_native_max_value = 1.0
    _attr_native_step = 0.001
    _attr_mode = NumberMode.SLIDER
    _attr_icon = "mdi:volume-source"

    def __init__(self, hub, key: str, label: str, fader: str, on: str, name_addr: str | None) -> None:  # noqa: ANN001
        super().__init__(hub, f"{key}_fader")
        self.entity_id = f"number.x32_{key}_fader"
        self.address = fader
        self.name_addr = name_addr
        self._attr_name = f"{label} Fader"
        self._attr_native_value = None
        self._ch_name: str | None = None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        v = self._attr_native_value
        db = None if v is None else fader_to_db(v)
        return {
            "osc_address": self.address,
            "db": None if db is None else (round(db, 1) if math.isfinite(db) else -90.0),
            "channel_name": self._ch_name,
        }

    async def async_added_to_hass(self) -> None:
        @callback
        def _upd(args: list[Any]) -> None:
            if args:
                self._attr_native_value = float(args[0])
                self.async_write_ha_state()

        self.async_on_remove(self.hub.client.subscribe(self.address, _upd))
        if self.name_addr:
            @callback
            def _name(args: list[Any]) -> None:
                if args:
                    self._ch_name = str(args[0])
                    self.async_write_ha_state()

            self.async_on_remove(self.hub.client.subscribe(self.name_addr, _name))
        await super().async_added_to_hass()

    async def async_refresh_from_mixer(self) -> None:
        await self.hub.client.get(self.address)
        if self.name_addr:
            await self.hub.client.get(self.name_addr)

    async def async_set_native_value(self, value: float) -> None:
        self.hub.client.send(self.address, float(value))
        self._attr_native_value = float(value)
        self.async_write_ha_state()


class X32SendNumber(X32Entity, NumberEntity):
    _attr_native_min_value = 0.0
    _attr_native_max_value = 1.0
    _attr_native_step = 0.001
    _attr_mode = NumberMode.SLIDER
    _attr_icon = "mdi:speaker-wireless"

    def __init__(self, hub, ch: int, bus: int) -> None:  # noqa: ANN001
        super().__init__(hub, f"ch{ch:02d}_bus{bus:02d}_send")
        self.ch, self.bus = ch, bus
        self.address = f"/ch/{ch:02d}/mix/{bus:02d}/level"
        self._attr_name = f"CH{ch:02d} → Bus {bus:02d} Send"
        self._attr_native_value = None
        self._ch_name: str | None = None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        v = self._attr_native_value
        db = None if v is None else fader_to_db(v)
        return {
            "osc_address": self.address,
            "db": None if db is None else (round(db, 1) if math.isfinite(db) else -90.0),
            "channel": self.ch,
            "bus": self.bus,
            "channel_name": self._ch_name,
        }

    async def async_added_to_hass(self) -> None:
        @callback
        def _upd(args: list[Any]) -> None:
            if args:
                self._attr_native_value = float(args[0])
                self.async_write_ha_state()

        @callback
        def _name(args: list[Any]) -> None:
            if args:
                self._ch_name = str(args[0])
                self.async_write_ha_state()

        self.async_on_remove(self.hub.client.subscribe(self.address, _upd))
        self.async_on_remove(self.hub.client.subscribe(f"/ch/{self.ch:02d}/config/name", _name))
        await super().async_added_to_hass()

    async def async_refresh_from_mixer(self) -> None:
        # Antworten laufen über die Listener in async_added_to_hass
        await self.hub.client.get(self.address)
        await self.hub.client.get(f"/ch/{self.ch:02d}/config/name")

    async def async_set_native_value(self, value: float) -> None:
        self.hub.client.send(self.address, float(value))
        self._attr_native_value = float(value)
        self.async_write_ha_state()
