"""Schlanker asynchroner OSC-Client für Behringer X32 (UDP 10023), ohne externe Abhängigkeiten."""
from __future__ import annotations

import asyncio
import logging
import math
import struct
import time
from collections.abc import Callable
from typing import Any

_LOGGER = logging.getLogger(__name__)

KEEPALIVE_INTERVAL = 8.0  # /xremote muss < 10 s erneuert werden
TIMEOUT_OFFLINE = 25.0


# ---------------------------------------------------------------- OSC-Kodierung
def _pad(b: bytes) -> bytes:
    return b + b"\0" * (4 - len(b) % 4)


def encode(address: str, *args: Any) -> bytes:
    tags = ","
    payload = b""
    for a in args:
        if isinstance(a, bool):
            a = int(a)
        if isinstance(a, int):
            tags += "i"
            payload += struct.pack(">i", a)
        elif isinstance(a, float):
            tags += "f"
            payload += struct.pack(">f", a)
        elif isinstance(a, str):
            tags += "s"
            payload += _pad(a.encode("utf-8"))
        elif isinstance(a, (bytes, bytearray)):
            tags += "b"
            payload += struct.pack(">i", len(a)) + bytes(a) + b"\0" * ((4 - len(a) % 4) % 4)
        else:
            raise TypeError(f"Nicht unterstützter OSC-Typ: {type(a)}")
    return _pad(address.encode()) + _pad(tags.encode()) + payload


def _read_str(data: bytes, pos: int) -> tuple[str, int]:
    end = data.index(b"\0", pos)
    s = data[pos:end].decode("utf-8", errors="replace")
    pos = end + 1
    pos += (4 - pos % 4) % 4
    return s, pos


def decode(data: bytes) -> tuple[str, list[Any]] | None:
    try:
        address, pos = _read_str(data, 0)
        if pos >= len(data):
            return address, []
        tags, pos = _read_str(data, pos)
        args: list[Any] = []
        for t in tags[1:]:
            if t == "i":
                args.append(struct.unpack(">i", data[pos : pos + 4])[0])
                pos += 4
            elif t == "f":
                args.append(struct.unpack(">f", data[pos : pos + 4])[0])
                pos += 4
            elif t == "s":
                s, pos = _read_str(data, pos)
                args.append(s)
            elif t == "b":
                n = struct.unpack(">i", data[pos : pos + 4])[0]
                pos += 4
                args.append(data[pos : pos + n])
                pos += n + (4 - n % 4) % 4
            else:
                return address, args
        return address, args
    except (ValueError, struct.error, IndexError):
        return None


# ---------------------------------------------------------------- Fader-Kurve
def fader_to_db(f: float) -> float:
    """X32-Faderwert 0..1 -> dB (−inf..+10)."""
    if f <= 0:
        return -math.inf
    if f >= 0.5:
        return f * 40.0 - 30.0
    if f >= 0.25:
        return f * 80.0 - 50.0
    if f >= 0.0625:
        return f * 160.0 - 70.0
    return f * 480.0 - 90.0


def db_to_fader(db: float) -> float:
    if db <= -90:
        return 0.0
    if db >= -10:
        f = (db + 30.0) / 40.0
    elif db >= -30:
        f = (db + 50.0) / 80.0
    elif db >= -60:
        f = (db + 70.0) / 160.0
    else:
        f = (db + 90.0) / 480.0
    return max(0.0, min(1.0, f))


# ---------------------------------------------------------------- Client
class _Protocol(asyncio.DatagramProtocol):
    def __init__(self, client: "X32Client") -> None:
        self._client = client

    def datagram_received(self, data: bytes, addr) -> None:  # noqa: ANN001
        self._client._on_datagram(data)

    def error_received(self, exc: Exception) -> None:
        _LOGGER.debug("X32 UDP-Fehler: %s", exc)


class X32Client:
    """Hält die UDP-Verbindung, erneuert /xremote und verteilt Updates."""

    def __init__(self, host: str, port: int = 10023) -> None:
        self.host = host
        self.port = port
        self._transport: asyncio.DatagramTransport | None = None
        self._pending: dict[str, list[asyncio.Future]] = {}
        self._listeners: dict[str, list[Callable[[list[Any]], None]]] = {}
        self._conn_listeners: list[Callable[[bool], None]] = []
        self._keepalive_task: asyncio.Task | None = None
        self._last_rx = 0.0
        self._get_sem = asyncio.Semaphore(8)  # max. 8 offene Abfragen, schützt den UDP-Puffer des X32
        self._online = False
        self.info: list[Any] = []

    # -------- Lebenszyklus
    async def start(self) -> None:
        loop = asyncio.get_running_loop()
        self._transport, _ = await loop.create_datagram_endpoint(
            lambda: _Protocol(self), remote_addr=(self.host, self.port)
        )
        self._keepalive_task = loop.create_task(self._keepalive())

    async def stop(self) -> None:
        if self._keepalive_task:
            self._keepalive_task.cancel()
            try:
                await self._keepalive_task
            except asyncio.CancelledError:
                pass
        if self._transport:
            self._transport.close()
            self._transport = None

    @property
    def online(self) -> bool:
        return self._online

    def add_connection_listener(self, cb: Callable[[bool], None]) -> Callable[[], None]:
        self._conn_listeners.append(cb)
        return lambda: self._conn_listeners.remove(cb)

    async def _keepalive(self) -> None:
        while True:
            self.send("/xremote")
            self.send("/info")
            await asyncio.sleep(KEEPALIVE_INTERVAL)
            online = (time.monotonic() - self._last_rx) < TIMEOUT_OFFLINE
            if online != self._online:
                self._set_online(online)

    def _set_online(self, online: bool) -> None:
        self._online = online
        _LOGGER.info("X32 %s ist %s", self.host, "online" if online else "offline")
        for cb in list(self._conn_listeners):
            try:
                cb(online)
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Fehler im Verbindungs-Listener")

    # -------- Senden / Empfangen
    def send(self, address: str, *args: Any) -> None:
        if self._transport is None:
            return
        self._transport.sendto(encode(address, *args))

    def _on_datagram(self, data: bytes) -> None:
        self._last_rx = time.monotonic()
        if not self._online:
            self._set_online(True)
        msg = decode(data)
        if msg is None:
            return
        address, args = msg
        if address == "/info":
            self.info = args
        futs = self._pending.pop(address, None)
        if futs:
            for fut in futs:
                if not fut.done():
                    fut.set_result(args)
        for cb in list(self._listeners.get(address, ())):
            try:
                cb(args)
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Fehler im Listener für %s", address)

    def _on_datagram_local(self, address: str, args: list[Any]) -> None:
        """Eigene gesendete Werte lokal an Listener verteilen (X32 schickt sie nicht zurück)."""
        for cb in list(self._listeners.get(address, ())):
            try:
                cb(list(args))
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Fehler im Listener für %s", address)

    def subscribe(self, address: str, cb: Callable[[list[Any]], None]) -> Callable[[], None]:
        self._listeners.setdefault(address, []).append(cb)

        def _unsub() -> None:
            lst = self._listeners.get(address)
            if lst and cb in lst:
                lst.remove(cb)

        return _unsub

    async def get(self, address: str, timeout: float = 1.0) -> list[Any] | None:
        async with self._get_sem:
            return await self._get(address, timeout)

    async def _get(self, address: str, timeout: float) -> list[Any] | None:
        fut = asyncio.get_running_loop().create_future()
        self._pending.setdefault(address, []).append(fut)
        self.send(address)
        try:
            return await asyncio.wait_for(fut, timeout)
        except asyncio.TimeoutError:
            lst = self._pending.get(address)
            if lst and fut in lst:
                lst.remove(fut)
                if not lst:
                    self._pending.pop(address, None)
            return None

    async def get_many(
        self, addresses: list[str], timeout: float = 1.5, pace: float = 0.002, retries: int = 1
    ) -> dict[str, list[Any]]:
        """Fragt viele Adressen ab. Fehlende werden einmal nachgefragt."""
        result: dict[str, list[Any]] = {}
        todo = list(addresses)
        for _ in range(retries + 1):
            if not todo:
                break
            loop = asyncio.get_running_loop()
            futs: dict[str, asyncio.Future] = {}
            for addr in todo:
                fut = loop.create_future()
                self._pending.setdefault(addr, []).append(fut)
                futs[addr] = fut
                self.send(addr)
                await asyncio.sleep(pace)
            done, _ = await asyncio.wait(futs.values(), timeout=timeout)
            for addr, fut in futs.items():
                if fut.done() and not fut.cancelled():
                    result[addr] = fut.result()
                else:
                    lst = self._pending.get(addr)
                    if lst and fut in lst:
                        lst.remove(fut)
                        if not lst:
                            self._pending.pop(addr, None)
            todo = [a for a in todo if a not in result]
        return result

    async def set_many(self, values: dict[str, list[Any]], pace: float = 0.003) -> None:
        for addr, args in values.items():
            self.send(addr, *args)
            await asyncio.sleep(pace)
