"""Preset-Auswahl je Vocal-Slot und Auswahl-Helfer der Preset-Verwaltung."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from typing import Any

from .const import COLORS, DOMAIN, NO_PRESET, SIGNAL_PRESETS_CHANGED
from .entity import X32Entity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    hub = hass.data[DOMAIN][entry.entry_id]
    ents: list[SelectEntity] = []
    for i, ch in enumerate(hub.vocal_channels):
        ents.append(X32PresetSelect(hub, ch, f"voc{i + 1}_preset", f"Voc {i + 1} Preset", "voc"))
        ents.append(X32ColorSelect(hub, ch, f"voc{i + 1}_color", f"Voc {i + 1} Farbe"))
    for ch in hub.instrument_channels:
        ents.append(X32PresetSelect(hub, ch, f"ch{ch:02d}_preset", f"CH{ch:02d} Preset", "inst"))
        ents.append(X32ColorSelect(hub, ch, f"ch{ch:02d}_color", f"CH{ch:02d} Farbe"))
    ents.append(X32SourceSelect(hub))
    ents.append(X32ManageSelect(hub))
    async_add_entities(ents)


class _PresetListMixin(X32Entity, SelectEntity):
    category: str | None = None

    def _refresh_options(self) -> None:
        self._attr_options = [NO_PRESET, *self.hub.preset_names_for(self.category)]
        if self._attr_current_option not in self._attr_options:
            self._attr_current_option = NO_PRESET

    async def async_added_to_hass(self) -> None:
        @callback
        def _changed() -> None:
            self._refresh_options()
            self.async_write_ha_state()

        self.async_on_remove(
            async_dispatcher_connect(self.hass, f"{SIGNAL_PRESETS_CHANGED}_{self.hub.entry.entry_id}", _changed)
        )
        await super().async_added_to_hass()


class X32PresetSelect(_PresetListMixin, RestoreEntity):
    """Auswahl = Preset sofort auf den Kanal laden."""

    _attr_icon = "mdi:account-music"

    def __init__(self, hub, ch: int, key: str, name: str, category: str) -> None:  # noqa: ANN001
        super().__init__(hub, key)
        self.ch = ch
        self.category = category
        self._attr_name = name
        self._attr_current_option = NO_PRESET
        self._refresh_options()

    @property
    def extra_state_attributes(self):
        return {"channel": self.ch, "category": self.category}

    @property
    def available(self) -> bool:
        return True  # Auswahl soll auch offline sichtbar bleiben

    async def async_added_to_hass(self) -> None:
        if (last := await self.async_get_last_state()) and last.state in self.hub.presets:
            self._attr_current_option = last.state
        await super().async_added_to_hass()

    async def async_select_option(self, option: str) -> None:
        if option != NO_PRESET:
            await self.hub.async_apply_preset(self.ch, option)
        self._attr_current_option = option
        self.async_write_ha_state()

    async def async_reapply(self) -> None:
        if self._attr_current_option and self._attr_current_option != NO_PRESET:
            await self.hub.async_apply_preset(self.ch, self._attr_current_option)


class X32SourceSelect(X32Entity, SelectEntity, RestoreEntity):
    """Aus welchem Kanal (1-32) soll ein Preset gespeichert werden – mit Live-Kanalnamen."""

    _attr_icon = "mdi:microphone-settings"
    _attr_name = "Preset speichern aus"

    def __init__(self, hub) -> None:  # noqa: ANN001
        super().__init__(hub, "preset_source")
        self._names: dict[int, str] = {}
        self._channel: int = hub.vocal_channels[0] if hub.vocal_channels else 1
        self._rebuild()

    def _label(self, ch: int) -> str:
        n = self._names.get(ch, "").strip()
        return f"CH{ch:02d} – {n}" if n else f"CH{ch:02d}"

    def _rebuild(self) -> None:
        self._attr_options = [self._label(c) for c in range(1, 33)]
        self._attr_current_option = self._label(self._channel)

    @property
    def available(self) -> bool:
        return True

    @property
    def channel(self) -> int | None:
        return self._channel

    @staticmethod
    def _parse(option: str) -> int | None:
        if option and option.startswith("CH") and option[2:4].isdigit():
            return int(option[2:4])
        return None

    async def async_added_to_hass(self) -> None:
        if (last := await self.async_get_last_state()) and (ch := self._parse(last.state)):
            self._channel = ch
            self._rebuild()
        for c in range(1, 33):
            def _make(ch: int):
                @callback
                def _upd(args) -> None:  # noqa: ANN001
                    if args:
                        self._names[ch] = str(args[0])
                        self._rebuild()
                        if self.hass:
                            self.async_write_ha_state()
                return _upd
            self.async_on_remove(self.hub.client.subscribe(f"/ch/{c:02d}/config/name", _make(c)))
        await super().async_added_to_hass()

    async def async_refresh_from_mixer(self) -> None:
        await self.hub.client.get_many([f"/ch/{c:02d}/config/name" for c in range(1, 33)])

    async def async_select_option(self, option: str) -> None:
        ch = self._parse(option)
        if ch:
            self._channel = ch
            self._rebuild()
            self.async_write_ha_state()


class X32ColorSelect(X32Entity, SelectEntity):
    """Scribble-Strip-Farbe des Kanals."""

    _attr_icon = "mdi:palette"
    _attr_options = COLORS

    def __init__(self, hub, ch: int, key: str, name: str) -> None:  # noqa: ANN001
        super().__init__(hub, key)
        self.ch = ch
        self.address = f"/ch/{ch:02d}/config/color"
        self._attr_name = name
        self._attr_current_option = None

    async def async_added_to_hass(self) -> None:
        @callback
        def _upd(args: list[Any]) -> None:
            if args:
                i = int(args[0])
                if 0 <= i < len(COLORS):
                    self._attr_current_option = COLORS[i]
                    self.async_write_ha_state()

        self.async_on_remove(self.hub.client.subscribe(self.address, _upd))
        await super().async_added_to_hass()

    async def async_refresh_from_mixer(self) -> None:
        await self.hub.client.get(self.address)

    async def async_select_option(self, option: str) -> None:
        i = COLORS.index(option)
        self.hub.client.send(self.address, i)
        self._attr_current_option = option
        self.async_write_ha_state()


class X32ManageSelect(_PresetListMixin):
    """Preset zum Löschen/Umbenennen auswählen."""

    _attr_icon = "mdi:playlist-edit"
    _attr_name = "Preset verwalten"

    def __init__(self, hub) -> None:  # noqa: ANN001
        super().__init__(hub, "preset_manage")
        self._attr_current_option = NO_PRESET
        self._refresh_options()

    @property
    def available(self) -> bool:
        return True

    async def async_select_option(self, option: str) -> None:
        self._attr_current_option = option
        self.async_write_ha_state()
