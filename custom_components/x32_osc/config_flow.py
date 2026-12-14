"""Config- und Options-Flow für X32 OSC Tools."""
from __future__ import annotations

import asyncio
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT
from homeassistant.core import callback

from .const import (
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
)
from .osc import X32Client


def _valid_range(text: str, lo: int, hi: int) -> bool:
    from . import parse_range

    try:
        vals = parse_range(text)
    except ValueError:
        return False
    return bool(vals) and all(lo <= v <= hi for v in vals)


async def _probe(host: str, port: int) -> list[Any] | None:
    client = X32Client(host, port)
    await client.start()
    try:
        return await client.get("/info", timeout=2.0)
    finally:
        await client.stop()


def _options_schema(d: dict[str, Any]) -> dict:
    return {
        vol.Required(CONF_VOCAL_CHANNELS, default=d.get(CONF_VOCAL_CHANNELS, DEFAULT_VOCAL_CHANNELS)): str,
        vol.Required(CONF_INSTRUMENT_CHANNELS, default=d.get(CONF_INSTRUMENT_CHANNELS, DEFAULT_INSTRUMENT_CHANNELS)): str,
        vol.Required(CONF_SEND_CHANNELS, default=d.get(CONF_SEND_CHANNELS, DEFAULT_SEND_CHANNELS)): str,
        vol.Required(CONF_MONITOR_BUSES, default=d.get(CONF_MONITOR_BUSES, DEFAULT_MONITOR_BUSES)): str,
        vol.Required(CONF_INCLUDE_FADER, default=d.get(CONF_INCLUDE_FADER, DEFAULT_INCLUDE_FADER)): bool,
        vol.Required(CONF_INCLUDE_SENDS, default=d.get(CONF_INCLUDE_SENDS, DEFAULT_INCLUDE_SENDS)): bool,
        vol.Required(CONF_INCLUDE_GAIN, default=d.get(CONF_INCLUDE_GAIN, DEFAULT_INCLUDE_GAIN)): bool,
        vol.Required(CONF_HEADAMP_OFFSET, default=d.get(CONF_HEADAMP_OFFSET, DEFAULT_HEADAMP_OFFSET)): vol.All(
            vol.Coerce(int), vol.Range(min=0, max=127)
        ),
    }


def _check_opts(user_input: dict[str, Any]) -> dict[str, str]:
    errors: dict[str, str] = {}
    if not _valid_range(user_input[CONF_VOCAL_CHANNELS], 1, 32):
        errors[CONF_VOCAL_CHANNELS] = "invalid_range"
    if not _valid_range(user_input[CONF_INSTRUMENT_CHANNELS], 1, 32):
        errors[CONF_INSTRUMENT_CHANNELS] = "invalid_range"
    if not _valid_range(user_input[CONF_SEND_CHANNELS], 1, 32):
        errors[CONF_SEND_CHANNELS] = "invalid_range"
    if not _valid_range(user_input[CONF_MONITOR_BUSES], 1, 16):
        errors[CONF_MONITOR_BUSES] = "invalid_range"
    return errors


class X32ConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _check_opts(user_input)
            if not errors:
                await self.async_set_unique_id(f"{user_input[CONF_HOST]}:{user_input[CONF_PORT]}")
                self._abort_if_unique_id_configured()
                try:
                    info = await _probe(user_input[CONF_HOST], user_input[CONF_PORT])
                except (OSError, asyncio.TimeoutError):
                    info = None
                if info is None:
                    errors["base"] = "cannot_connect"
                else:
                    return self.async_create_entry(title=user_input[CONF_NAME], data=user_input)
        d = user_input or {}
        schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default=d.get(CONF_NAME, "X32 OSC")): str,
                vol.Required(CONF_HOST, default=d.get(CONF_HOST, "")): str,
                vol.Required(CONF_PORT, default=d.get(CONF_PORT, DEFAULT_PORT)): int,
                **_options_schema(d),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return X32OptionsFlow()


class X32OptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _check_opts(user_input)
            if not errors:
                return self.async_create_entry(data=user_input)
        current = {**self.config_entry.data, **self.config_entry.options, **(user_input or {})}
        return self.async_show_form(step_id="init", data_schema=vol.Schema(_options_schema(current)), errors=errors)
