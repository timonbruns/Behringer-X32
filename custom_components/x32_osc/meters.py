"""Pegelanzeige: X32 /meters/0 abonnieren und per Websocket an die Karte streamen (ohne Recorder)."""
from __future__ import annotations

import asyncio
import logging
import math
import struct
import time
from collections.abc import Callable
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

METER_ADDR = "/meters/0"  # 70 Werte: 32 Kanäle, 8 Aux, 8 FX-Returns, 16 Busse, 6 Matrix
RENEW_INTERVAL = 8.0      # X32 liefert nach einer Anfrage ~10 s lang
SEND_INTERVAL = 0.07      # max. ~14 Updates/s an den Browser


def parse_meter_blob(blob: bytes) -> list[float]:
    """Blob: int32 Anzahl (little endian) + n float32 (little endian), linear 0..1."""
    if len(blob) < 4:
        return []
    n = struct.unpack("<i", blob[:4])[0]
    n = max(0, min(n, (len(blob) - 4) // 4))
    return list(struct.unpack(f"<{n}f", blob[4 : 4 + 4 * n]))


def lin_to_db(v: float) -> float:
    return -90.0 if v <= 0.0000316 else max(-90.0, 20.0 * math.log10(v))


class MeterStreamer:
    """Startet das Meter-Abo nur, solange mindestens eine Karte zuschaut."""

    def __init__(self, hub) -> None:  # noqa: ANN001
        self.hub = hub
        self._subs: dict[int, Callable[[dict[int, float]], None]] = {}
        self._next_id = 0
        self._task: asyncio.Task | None = None
        self._unsub_osc: Callable[[], None] | None = None
        self.last: list[float] = []

    def add(self, cb: Callable[[dict[int, float]], None]) -> Callable[[], None]:
        sid = self._next_id
        self._next_id += 1
        self._subs[sid] = cb
        if self._task is None:
            self._start()

        def _remove() -> None:
            self._subs.pop(sid, None)
            if not self._subs:
                self._stop()

        return _remove

    def _start(self) -> None:
        self._unsub_osc = self.hub.client.subscribe(METER_ADDR, self._on_meter)
        self._task = self.hub.hass.async_create_background_task(self._renew(), f"{DOMAIN}_meters")

    def _stop(self) -> None:
        if self._task:
            self._task.cancel()
            self._task = None
        if self._unsub_osc:
            self._unsub_osc()
            self._unsub_osc = None

    async def _renew(self) -> None:
        while True:
            self.hub.client.send("/meters", METER_ADDR)
            await asyncio.sleep(RENEW_INTERVAL)

    @callback
    def _on_meter(self, args: list[Any]) -> None:
        if not args or not isinstance(args[0], (bytes, bytearray)):
            return
        vals = parse_meter_blob(bytes(args[0]))
        if len(vals) < 32:
            return
        self.last = vals
        data = {ch: round(lin_to_db(vals[ch - 1]), 1) for ch in range(1, 33)}
        for cb in list(self._subs.values()):
            cb(data)


def _hub_for(hass: HomeAssistant, entry_id: str | None):
    hubs = hass.data.get(DOMAIN, {})
    if entry_id:
        return hubs.get(entry_id)
    return next(iter(hubs.values()), None)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "x32_osc/subscribe_meters",
        vol.Required("channels"): [vol.All(vol.Coerce(int), vol.Range(min=1, max=32))],
        vol.Optional("entry_id"): str,
    }
)
@callback
def ws_subscribe_meters(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    hub = _hub_for(hass, msg.get("entry_id"))
    if hub is None:
        connection.send_error(msg["id"], "not_found", "Kein X32 eingerichtet")
        return
    channels = msg["channels"]
    state = {"t": 0.0}

    @callback
    def _forward(data: dict[int, float]) -> None:
        now = time.monotonic()
        if now - state["t"] < SEND_INTERVAL:
            return
        state["t"] = now
        connection.send_message(
            websocket_api.event_message(msg["id"], {"db": {str(c): data[c] for c in channels}})
        )

    connection.subscriptions[msg["id"]] = hub.meters.add(_forward)
    connection.send_result(msg["id"])


@callback
def async_register_ws(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_subscribe_meters)
