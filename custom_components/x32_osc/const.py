"""Konstanten für X32 OSC Tools."""

DOMAIN = "x32_osc"
VERSION = "0.2.5"

DEFAULT_PORT = 10023

CONF_SEND_CHANNELS = "send_channels"
CONF_MONITOR_BUSES = "monitor_buses"
CONF_VOCAL_CHANNELS = "vocal_channels"
CONF_INSTRUMENT_CHANNELS = "instrument_channels"
CONF_INCLUDE_FADER = "include_fader"
CONF_INCLUDE_SENDS = "include_sends"
CONF_INCLUDE_GAIN = "include_gain"
CONF_HEADAMP_OFFSET = "headamp_offset"

DEFAULT_SEND_CHANNELS = "1-16"
DEFAULT_MONITOR_BUSES = "1-3"
DEFAULT_VOCAL_CHANNELS = "11-16"
DEFAULT_INSTRUMENT_CHANNELS = "1-10"
DEFAULT_INCLUDE_FADER = True
DEFAULT_INCLUDE_SENDS = True
DEFAULT_INCLUDE_GAIN = True
DEFAULT_HEADAMP_OFFSET = 0

NO_PRESET = "– kein Preset –"

SIGNAL_PRESETS_CHANGED = f"{DOMAIN}_presets_changed"
SIGNAL_CONNECTION = f"{DOMAIN}_connection"

STORAGE_VERSION = 1
STORAGE_KEY = f"{DOMAIN}_presets"

CARD_URL = "/x32_osc/x32-mixer-card.js"
VOCAL_CARD_URL = "/x32_osc/x32-vocal-card.js"

# Kanal-Parameter relativ zu /ch/NN/, die ein Preset umfasst.
# Typen werden beim Speichern vom Pult übernommen und beim Laden 1:1 zurückgeschrieben.
PRESET_PARAMS_BASE = [
    "config/icon",
    "config/color",
    "delay/on",
    "delay/time",
    "preamp/trim",
    "preamp/invert",
    "preamp/hpon",
    "preamp/hpslope",
    "preamp/hpf",
    "gate/on",
    "gate/mode",
    "gate/thr",
    "gate/range",
    "gate/attack",
    "gate/hold",
    "gate/release",
    "gate/keysrc",
    "gate/filter/on",
    "gate/filter/type",
    "gate/filter/f",
    "dyn/on",
    "dyn/mode",
    "dyn/det",
    "dyn/env",
    "dyn/thr",
    "dyn/ratio",
    "dyn/knee",
    "dyn/mgain",
    "dyn/attack",
    "dyn/hold",
    "dyn/release",
    "dyn/pos",
    "dyn/keysrc",
    "dyn/mix",
    "dyn/auto",
    "dyn/filter/on",
    "dyn/filter/type",
    "dyn/filter/f",
    "eq/on",
] + [f"eq/{band}/{p}" for band in range(1, 5) for p in ("type", "f", "g", "q")] + [
    "mix/pan",
]

PRESET_PARAMS_FADER = ["mix/fader"]
PRESET_PARAMS_SENDS = [f"mix/{bus:02d}/{p}" for bus in range(1, 17) for p in ("on", "level")]

# X32-Scribble-Strip-Farben (/ch/NN/config/color)
COLORS = [
    "Aus", "Rot", "Grün", "Gelb", "Blau", "Magenta", "Cyan", "Weiß",
    "Aus (invers)", "Rot (invers)", "Grün (invers)", "Gelb (invers)",
    "Blau (invers)", "Magenta (invers)", "Cyan (invers)", "Weiß (invers)",
]

# Fader-/Mute-Ziele: (entity-Schlüssel, Anzeigename, Fader-Adresse, On-Adresse, Namens-Adresse)
def mixer_targets() -> list[tuple[str, str, str, str, str | None]]:
    t: list[tuple[str, str, str, str, str | None]] = []
    for c in range(1, 33):
        t.append((f"ch{c:02d}", f"CH{c:02d}", f"/ch/{c:02d}/mix/fader", f"/ch/{c:02d}/mix/on", f"/ch/{c:02d}/config/name"))
    for b in range(1, 17):
        t.append((f"bus{b:02d}", f"Bus {b:02d}", f"/bus/{b:02d}/mix/fader", f"/bus/{b:02d}/mix/on", f"/bus/{b:02d}/config/name"))
    for d in range(1, 9):
        t.append((f"dca{d}", f"DCA {d}", f"/dca/{d}/fader", f"/dca/{d}/on", f"/dca/{d}/config/name"))
    for m in range(1, 7):
        t.append((f"mtx{m}", f"Matrix {m}", f"/mtx/{m:02d}/mix/fader", f"/mtx/{m:02d}/mix/on", f"/mtx/{m:02d}/config/name"))
    for a in range(1, 9):
        t.append((f"auxin{a}", f"AuxIn {a}", f"/auxin/{a:02d}/mix/fader", f"/auxin/{a:02d}/mix/on", f"/auxin/{a:02d}/config/name"))
    t.append(("main", "Main LR", "/main/st/mix/fader", "/main/st/mix/on", None))
    t.append(("mono", "Mono", "/main/m/mix/fader", "/main/m/mix/on", None))
    return t
