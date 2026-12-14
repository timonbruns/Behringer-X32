"""Buttons: Preset speichern, löschen, umbenennen und je Slot neu laden."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, NO_PRESET
from .entity import X32Entity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    hub = hass.data[DOMAIN][entry.entry_id]
    ents: list[ButtonEntity] = [
        X32ReapplyButton(hub, f"voc{i + 1}", f"Voc {i + 1}") for i, ch in enumerate(hub.vocal_channels)
    ]
    ents += [X32ReapplyButton(hub, f"ch{ch:02d}", f"CH{ch:02d}") for ch in hub.instrument_channels]
    ents += [X32SaveButton(hub), X32DeleteButton(hub), X32RenameButton(hub)]
    async_add_entities(ents)


def _entity(hub, key: str):
    obj = hub.entities.get(key)
    if obj is None or obj.hass is None:
        raise HomeAssistantError(f"Entität {key} nicht geladen")
    return obj


class X32ReapplyButton(X32Entity, ButtonEntity):
    _attr_icon = "mdi:reload"

    def __init__(self, hub, prefix: str, label: str) -> None:  # noqa: ANN001
        super().__init__(hub, f"{prefix}_reapply")
        self.prefix = prefix
        self._attr_name = f"{label} Preset neu laden"

    async def async_press(self) -> None:
        sel = _entity(self.hub, f"{self.prefix}_preset")
        await sel.async_reapply()


class X32SaveButton(X32Entity, ButtonEntity):
    _attr_icon = "mdi:content-save"
    _attr_name = "Preset speichern"

    def __init__(self, hub) -> None:  # noqa: ANN001
        super().__init__(hub, "preset_save")

    async def async_press(self) -> None:
        src = _entity(self.hub, "preset_source")
        name_ent = _entity(self.hub, "preset_new_name")
        name = (name_ent.native_value or "").strip()  # leer = Kanalname vom Pult
        if src.channel is None:
            raise HomeAssistantError("Kein Quellkanal gewählt")
        await self.hub.async_save_preset(src.channel, name)
        await name_ent.async_set_value("")


class X32DeleteButton(X32Entity, ButtonEntity):
    _attr_icon = "mdi:delete"
    _attr_name = "Preset löschen"

    def __init__(self, hub) -> None:  # noqa: ANN001
        super().__init__(hub, "preset_delete")

    @property
    def available(self) -> bool:
        return True

    async def async_press(self) -> None:
        sel = _entity(self.hub, "preset_manage")
        name = sel.current_option
        if not name or name == NO_PRESET:
            raise HomeAssistantError("Bitte unter 'Preset verwalten' ein Preset auswählen")
        await self.hub.async_delete_preset(name)


class X32RenameButton(X32Entity, ButtonEntity):
    _attr_icon = "mdi:rename-box"
    _attr_name = "Preset umbenennen"

    def __init__(self, hub) -> None:  # noqa: ANN001
        super().__init__(hub, "preset_rename")

    @property
    def available(self) -> bool:
        return True

    async def async_press(self) -> None:
        sel = _entity(self.hub, "preset_manage")
        name_ent = _entity(self.hub, "preset_new_name")
        old, new = sel.current_option, (name_ent.native_value or "").strip()
        if not old or old == NO_PRESET:
            raise HomeAssistantError("Bitte unter 'Preset verwalten' ein Preset auswählen")
        if not new:
            raise HomeAssistantError("Neuen Namen ins Feld 'Neuer Presetname' eintragen")
        await self.hub.async_rename_preset(old, new)
        await name_ent.async_set_value("")
