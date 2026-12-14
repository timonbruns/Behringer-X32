"""X32 OSC Tools – Echtzeit-Fader, Monitor-Sends und Sänger-Presets für Behringer X32."""
from __future__ import annotations

import logging; import re
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CARD_URL,
    VOCAL_CARD_URL,
    CONF_HEADAMP_OFFSET,
    CONF_INCLUDE_FADER,
    CONF_INCLUDE_GAIN,
    CONF_INCLUDE_SENDS,
    CONF_MONITOR_BUSES,
    CONF_SEND_CHANNELS,
    CONF_VOCAL_CHANNELS,
    CONF_INSTRUMENT_CHANNELS,
    DEFAULT_INSTRUMENT_CHANNELS,
    DEFAULT_HEADAMP_OFFSET,
    DEFAULT_INCLUDE_FADER,
    DEFAULT_INCLUDE_GAIN,
    DEFAULT_INCLUDE_SENDS,
    DEFAULT_MONITOR_BUSES,
    DEFAULT_PORT,
    DEFAULT_SEND_CHANNELS,
    DEFAULT_VOCAL_CHANNELS,
    DOMAIN,
    PRESET_PARAMS_BASE,
    PRESET_PARAMS_FADER,
    PRESET_PARAMS_SENDS,
    SIGNAL_CONNECTION,
    SIGNAL_PRESETS_CHANGED,
    STORAGE_KEY,
    STORAGE_VERSION,
    VERSION,
)
from .osc import X32Client
from .meters import MeterStreamer, async_register_ws

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.NUMBER, Platform.SWITCH, Platform.SELECT, Platform.TEXT, Platform.BUTTON]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


def parse_range(text: str) -> list[int]:
    """'1-16' / '1,2,3' / '11-14,16' -> Liste von ints."""
    out: list[int] = []
    for part in str(text).replace(" ", "").split(","):
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return sorted(set(out))


class X32Hub:
    """Bündelt Client, Optionen und Preset-Speicher eines Pults."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.client = X32Client(entry.data[CONF_HOST], entry.data.get(CONF_PORT, DEFAULT_PORT))
        opts = {**entry.data, **entry.options}
        self.send_channels = parse_range(opts.get(CONF_SEND_CHANNELS, DEFAULT_SEND_CHANNELS))
        self.monitor_buses = parse_range(opts.get(CONF_MONITOR_BUSES, DEFAULT_MONITOR_BUSES))
        self.vocal_channels = parse_range(opts.get(CONF_VOCAL_CHANNELS, DEFAULT_VOCAL_CHANNELS))
        self.instrument_channels = [
            c for c in parse_range(opts.get(CONF_INSTRUMENT_CHANNELS, DEFAULT_INSTRUMENT_CHANNELS))
            if c not in self.vocal_channels
        ]
        self.include_fader = opts.get(CONF_INCLUDE_FADER, DEFAULT_INCLUDE_FADER)
        self.include_sends = opts.get(CONF_INCLUDE_SENDS, DEFAULT_INCLUDE_SENDS)
        self.include_gain = opts.get(CONF_INCLUDE_GAIN, DEFAULT_INCLUDE_GAIN)
        self.headamp_offset = int(opts.get(CONF_HEADAMP_OFFSET, DEFAULT_HEADAMP_OFFSET))
        self._store: Store = Store(hass, STORAGE_VERSION, f"{STORAGE_KEY}_{entry.entry_id}")
        self.presets: dict[str, dict[str, Any]] = {}
        self.entities: dict[str, Any] = {}
        self.meters = MeterStreamer(self)

    @property
    def device_info(self) -> dict[str, Any]:
        return {
            "identifiers": {(DOMAIN, self.entry.entry_id)},
            "name": self.entry.title,
            "manufacturer": "Behringer",
            "model": "X32 (OSC Tools)",
            "sw_version": VERSION,
        }

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.presets = data.get("presets", {})

    async def _async_save(self) -> None:
        await self._store.async_save({"presets": self.presets})
        async_dispatcher_send(self.hass, f"{SIGNAL_PRESETS_CHANGED}_{self.entry.entry_id}")

    @property
    def preset_names(self) -> list[str]:
        return sorted(self.presets, key=str.casefold)

    def category_of_channel(self, ch: int) -> str:
        return "inst" if ch in self.instrument_channels else "voc"

    def preset_category(self, name: str) -> str:
        p = self.presets.get(name, {})
        return self.category_of_channel(int(p["source_channel"])) if p.get("source_channel") else (p.get("category") or "voc")

    def preset_names_for(self, category: str | None) -> list[str]:
        if category is None:
            return self.preset_names
        return [n for n in self.preset_names if self.preset_category(n) == category]

    # ---------------------------------------------------------------- Presets
    def _param_list(self) -> list[str]:
        params = list(PRESET_PARAMS_BASE)
        if self.include_fader:
            params += PRESET_PARAMS_FADER
        if self.include_sends:
            params += PRESET_PARAMS_SENDS
        return params

    async def _headamp_index(self, ch: int) -> int | None:
        """Headamp des Kanals über Kanalquelle + Input-Routing ermitteln.

        /ch/NN/config/source: 1..32 = Input-Block-Kanal In01..In32.
        /config/routing/IN/{1-8,9-16,17-24,25-32}: 0-3 = lokal AN, 4-9 = AES50 A, 10-15 = AES50 B, 16-19 = Card.
        Headamps: 000-031 lokal, 032-079 AES50 A, 080-127 AES50 B.
        """
        res = await self.client.get(f"/ch/{ch:02d}/config/source")
        if not res:
            return None
        src = int(res[0])
        if not 1 <= src <= 32:
            return None
        block, pos = divmod(src - 1, 8)
        blocks = ("1-8", "9-16", "17-24", "25-32")
        rout = await self.client.get(f"/config/routing/IN/{blocks[block]}")
        if rout is None:
            # Kein Routing lesbar: Fallback lokale Eingänge + Offset aus den Optionen
            return src - 1 + self.headamp_offset
        r = int(rout[0])
        if 0 <= r <= 3:
            return r * 8 + pos
        if 4 <= r <= 9:
            return 32 + (r - 4) * 8 + pos
        if 10 <= r <= 15:
            return 80 + (r - 10) * 8 + pos
        return None  # Card/sonstige Quelle: kein Headamp

    async def async_diagnose(self, ch: int) -> dict[str, Any]:
        out: dict[str, Any] = {"channel": ch}
        src = await self.client.get(f"/ch/{ch:02d}/config/source")
        out["source"] = src
        if src and 1 <= int(src[0]) <= 32:
            block = ("1-8", "9-16", "17-24", "25-32")[(int(src[0]) - 1) // 8]
            out["routing_block"] = block
            out["routing"] = await self.client.get(f"/config/routing/IN/{block}")
        idx = await self._headamp_index(ch)
        out["headamp_index"] = idx
        if idx is not None:
            out["gain"] = await self.client.get(f"/headamp/{idx:03d}/gain")
            out["phantom"] = await self.client.get(f"/headamp/{idx:03d}/phantom")
        out["trim"] = await self.client.get(f"/ch/{ch:02d}/preamp/trim")
        return out

    async def async_save_preset(self, channel: int, name: str) -> dict[str, Any]:
        name = (name or "").strip()
        if not name:
            res = await self.client.get(f"/ch/{channel:02d}/config/name")
            name = re.sub(r"^M\d+\s*-?\s*", "", str(res[0])).strip() if res else ""
        if not name:
            raise HomeAssistantError("Presetname fehlt")
        if not self.client.online:
            raise HomeAssistantError("X32 ist nicht erreichbar")
        base = f"/ch/{channel:02d}/"
        addrs = [base + p for p in self._param_list()]
        values = await self.client.get_many(addrs)
        if len(values) < len(PRESET_PARAMS_BASE) // 2:
            raise HomeAssistantError(
                f"Nur {len(values)} von {len(addrs)} Werten vom X32 erhalten – Preset nicht gespeichert"
            )
        params = {addr[len(base):]: args for addr, args in values.items()}
        gain = None
        if self.include_gain:
            idx = await self._headamp_index(channel)
            if idx is not None:
                res = await self.client.get(f"/headamp/{idx:03d}/gain")
                if res:
                    gain = res
        self.presets[name] = {
            "params": params,
            "gain": gain,
            "source_channel": channel,
            "category": self.category_of_channel(channel),
            "saved": dt_util.now().isoformat(),
        }
        await self._async_save()
        _LOGGER.info("Preset '%s' aus CH%02d gespeichert (%d Werte)", name, channel, len(params))
        return {"preset": name, "values": len(params), "missing": len(addrs) - len(values), "gain": gain}

    async def async_apply_preset(self, channel: int, name: str) -> None:
        preset = self.presets.get(name)
        if preset is None:
            raise HomeAssistantError(f"Preset '{name}' existiert nicht")
        base = f"/ch/{channel:02d}/"
        params: dict[str, list[Any]] = preset["params"]
        allowed = set(self._param_list())
        values = {base + p: v for p, v in params.items() if p in allowed}
        values[base + "config/name"] = [((f"M{self.vocal_channels.index(channel) + 1} " if channel in self.vocal_channels else "") + name)[:12]]
        await self.client.set_many(values)
        if self.include_gain and preset.get("gain"):
            idx = await self._headamp_index(channel)
            if idx is not None:
                self.client.send(f"/headamp/{idx:03d}/gain", *preset["gain"])
        # Für Entitäten, die diese Adressen beobachten (eigene Sends, Kanalname)
        for addr, args in values.items():
            self.client._on_datagram_local(addr, args)  # noqa: SLF001
        _LOGGER.info("Preset '%s' auf CH%02d geladen", name, channel)

    async def async_delete_preset(self, name: str) -> None:
        if self.presets.pop(name, None) is None:
            raise HomeAssistantError(f"Preset '{name}' existiert nicht")
        await self._async_save()

    async def async_rename_preset(self, old: str, new: str) -> None:
        new = new.strip()
        if old not in self.presets:
            raise HomeAssistantError(f"Preset '{old}' existiert nicht")
        if not new or new in self.presets:
            raise HomeAssistantError("Neuer Name leer oder bereits vergeben")
        self.presets[new] = self.presets.pop(old)
        await self._async_save()


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Karte ausliefern und Services registrieren (einmal pro HA-Start)."""
    from homeassistant.components.http import StaticPathConfig

    card = Path(__file__).parent / "www" / "x32-mixer-card.js"
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(CARD_URL, str(card), cache_headers=False),
            StaticPathConfig(VOCAL_CARD_URL, str(card.parent / "x32-vocal-card.js"), cache_headers=False),
        ]
    )
    try:
        from homeassistant.components.frontend import add_extra_js_url

        add_extra_js_url(hass, f"{CARD_URL}?v={VERSION}")
        add_extra_js_url(hass, f"{VOCAL_CARD_URL}?v={VERSION}")
    except Exception:  # noqa: BLE001
        _LOGGER.warning("Karte konnte nicht automatisch registriert werden – bitte als Ressource %s eintragen", CARD_URL)

    hass.data.setdefault(DOMAIN, {})
    async_register_ws(hass)

    def _hub(call: ServiceCall) -> X32Hub:
        hubs: dict[str, X32Hub] = hass.data[DOMAIN]
        if not hubs:
            raise HomeAssistantError("Kein X32 eingerichtet")
        entry_id = call.data.get("entry_id")
        if entry_id:
            if entry_id not in hubs:
                raise HomeAssistantError(f"Unbekannte entry_id {entry_id}")
            return hubs[entry_id]
        return next(iter(hubs.values()))

    async def _set(call: ServiceCall) -> None:
        hub = _hub(call)
        raw = call.data["value"]
        vals = raw if isinstance(raw, list) else [raw]
        typ = call.data.get("type", "f")
        conv = {"f": float, "i": lambda v: int(float(v)), "s": str}[typ]
        args = [conv(v) for v in vals]
        hub.client.send(call.data["address"], *args)
        hub.client._on_datagram_local(call.data["address"], args)  # noqa: SLF001

    async def _save(call: ServiceCall):
        return await _hub(call).async_save_preset(call.data["channel"], call.data["name"])

    async def _apply(call: ServiceCall) -> None:
        await _hub(call).async_apply_preset(call.data["channel"], call.data["name"])

    async def _delete(call: ServiceCall) -> None:
        await _hub(call).async_delete_preset(call.data["name"])

    async def _rename(call: ServiceCall) -> None:
        await _hub(call).async_rename_preset(call.data["name"], call.data["new_name"])

    async def _list(call: ServiceCall):
        hub = _hub(call)
        return {
            "presets": {
                n: {"category": hub.preset_category(n), "source_channel": p.get("source_channel"), "saved": p.get("saved"), "values": len(p["params"]), "gain": p.get("gain")}
                for n, p in hub.presets.items()
            }
        }

    async def _get(call: ServiceCall):
        hub = _hub(call)
        vals = await hub.client.get_many(list(call.data["address"]))
        return {"values": vals}

    async def _diag(call: ServiceCall):
        return await _hub(call).async_diagnose(call.data["channel"])

    ch = vol.All(vol.Coerce(int), vol.Range(min=1, max=32))
    base = {vol.Optional("entry_id"): cv.string}
    value_schema = vol.Any(vol.Coerce(float), cv.string, [vol.Any(vol.Coerce(float), cv.string)])
    hass.services.async_register(
        DOMAIN, "set",
        _set,
        vol.Schema({**base, vol.Required("address"): vol.All(cv.string, vol.Match(r"^/")), vol.Required("value"): value_schema,
                    vol.Optional("type", default="f"): vol.In(["f", "i", "s"])}),
    )
    hass.services.async_register(
        DOMAIN, "save_preset", _save,
        vol.Schema({**base, vol.Required("channel"): ch, vol.Required("name"): cv.string}),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, "apply_preset", _apply,
        vol.Schema({**base, vol.Required("channel"): ch, vol.Required("name"): cv.string}),
    )
    hass.services.async_register(
        DOMAIN, "delete_preset", _delete, vol.Schema({**base, vol.Required("name"): cv.string})
    )
    hass.services.async_register(
        DOMAIN, "rename_preset", _rename,
        vol.Schema({**base, vol.Required("name"): cv.string, vol.Required("new_name"): cv.string}),
    )
    hass.services.async_register(
        DOMAIN, "get", _get,
        vol.Schema({**base, vol.Required("address"): vol.All(cv.ensure_list, [vol.All(cv.string, vol.Match(r"^/"))])}),
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN, "diagnose_gain", _diag, vol.Schema({**base, vol.Required("channel"): ch}),
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN, "list_presets", _list, vol.Schema(base), supports_response=SupportsResponse.ONLY
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hub = X32Hub(hass, entry)
    await hub.async_load()
    await hub.client.start()

    @callback
    def _conn(online: bool) -> None:
        async_dispatcher_send(hass, f"{SIGNAL_CONNECTION}_{entry.entry_id}", online)

    entry.async_on_unload(hub.client.add_connection_listener(_conn))
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = hub
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        hub: X32Hub = hass.data[DOMAIN].pop(entry.entry_id)
        hub.meters._stop()  # noqa: SLF001
        await hub.client.stop()
    return ok
