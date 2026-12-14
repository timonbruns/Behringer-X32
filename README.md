# X32 OSC Tools für Home Assistant

Eigenständige Home-Assistant-Integration für **Behringer X32 / Midas M32** über OSC (UDP 10023) – gebaut, damit Laien ein X32 per Tablet bedienen können: Echtzeit-Fader, Monitor-Mixe für Musiker, Sänger-Presets pro Mikrofon und Live-Meter.

*English summary: Standalone Home Assistant integration for Behringer X32 / Midas M32 via OSC. Real-time faders and mutes, per-channel monitor sends, singer presets stored in Home Assistant, live meters, and four custom Lovelace cards aimed at non-technical operators on a tablet. UI texts are German.*

<p>
<img src="images/x32-gesang.png" width="32%" alt="Gesang-Seite">
<img src="images/x32-band.png" width="32%" alt="Band-Seite">
<img src="images/x32-monitor.png" width="32%" alt="Monitor-Seite">
</p>

## Funktionen

- **Bidirektional & in Echtzeit:** Fader senden schon beim Ziehen (≈40 ms gedrosselt); Änderungen am Pult oder in anderen Apps erscheinen sofort in HA (`/xremote`-Abo, Keepalive alle 8 s).
- **Fader & Mutes** für Kanäle 1–32, Busse 1–16, DCAs 1–8, Matrix 1–6, Aux-In 1–8, Main LR und Mono.
- **Monitor-Sends** pro Kanal und Bus (z. B. CH1–16 auf Bus 1–3).
- **Sänger-/Instrumenten-Presets in Home Assistant** (nicht auf dem Pult): Name, Farbe, Gain, EQ, Dynamik usw. pro Person speichern und auf jeden Mikrofon-Slot laden. Gesangskanäle bekommen automatisch das Präfix `M<Slot>` (z. B. „M2 Anna“).
- **Gain-Zuordnung mit Routing-Erkennung:** Der Headamp wird über `/ch/NN/config/source` und `/config/routing/IN` aufgelöst – funktioniert auch mit Stageboxen an AES50 A/B.
- **Live-Meter** (`/meters/0`) per Websocket – nur aktiv, solange eine Karte sichtbar ist (keine Recorder-Last).
- **Vier Lovelace-Karten** (werden automatisch geladen, keine Ressource nötig):

| Karte | Zweck |
|---|---|
| `custom:x32-mixer-card` | Echtzeit-Fader mit Mute, dB-Anzeige, optional kompakt |
| `custom:x32-meter-card` | Pegelanzeige, z. B. „welches Mikro ist das?“ |
| `custom:x32-vocal-card` | Alle Gesangs-/Instrumenten-Slots auf einer Seite: Preset, Name, Farbe, Meter, Preset-Verwaltung – hochkant auf 11″-iPad ohne Scrollen |
| `custom:x32-monitor-card` | Monitor-Mix für Musiker: große Fader, Farbgruppen, gemutete Kanäle werden komplett rot mit „Einschalten“-Knopf |

## Installation

**HACS (empfohlen):** HACS → ⋮ → Benutzerdefinierte Repositories → `https://github.com/timonbruns/Behringer-X32` (Kategorie *Integration*) → installieren → Home Assistant neu starten.

**Manuell:** Ordner `custom_components/x32_osc` nach `<config>/custom_components/` kopieren und neu starten.

Danach: Einstellungen → Geräte & Dienste → Integration hinzufügen → **X32 OSC Tools** → IP-Adresse des Pults eintragen (Port 10023).

Voraussetzung: Home Assistant 2024.7 oder neuer. Keine externen Python-Abhängigkeiten.

## Optionen

| Option | Standard | Bedeutung |
|---|---|---|
| Gesangskanäle | `11-16` | Mikrofon-Slots für Sänger (Voc 1–6), Presets daraus aus allen Kanälen wählbar |
| Instrumentenkanäle | `1-10` | Band-Kanäle mit eigenen Presets |
| Send-Kanäle | `1-16` | Kanäle, für die Monitor-Sends angelegt werden |
| Monitor-Busse | `1-3` | Busse für Monitor-Sends |
| Fader / Sends / Gain einbeziehen | an | Was in Presets gespeichert und als Entität angelegt wird |
| Headamp-Offset | `0` | Nur falls die automatische Routing-Erkennung nicht passt |

Bereiche können als `1-10`, `1,3,5` oder gemischt angegeben werden.

## Entitäten (Auszug)

| Entität | Beispiel |
|---|---|
| Fader | `number.x32_ch01_fader`, `number.x32_bus01_fader`, `number.x32_dca1_fader`, `number.x32_main_fader` |
| Mute (an = Kanal aktiv) | `switch.x32_ch01_on`, `switch.x32_main_on` |
| Monitor-Send | `number.x32_osc_ch01_bus_01_send` |
| Preset pro Slot | `select.x32_osc_voc_1_preset`, `select.x32_osc_ch01_preset` |
| Kanalname / Farbe | `text.x32_osc_voc_1_kanalname`, `select.x32_osc_voc_1_farbe` |
| Preset-Verwaltung | `select.x32_osc_preset_speichern_aus`, `text.x32_osc_neuer_presetname`, `button.x32_osc_preset_speichern`, `…_umbenennen`, `…_loschen` |

Die `x32_osc_…`-IDs entstehen aus dem Gerätenamen „X32 OSC“ – bei anderem Namen entsprechend anpassen. Fader-Entitäten tragen die Attribute `osc_address`, `db` und `channel_name`.

## Dienste

| Dienst | Zweck |
|---|---|
| `x32_osc.set` | Beliebige OSC-Adresse setzen (`address`, `value`, `type` f/i/s) |
| `x32_osc.get` | OSC-Adresse abfragen (mit Antwort) |
| `x32_osc.save_preset` / `apply_preset` / `delete_preset` / `rename_preset` / `list_presets` | Preset-Verwaltung |
| `x32_osc.diagnose_gain` | Zeigt, welcher Headamp zu einem Kanal gehört |

## Karten-Konfiguration

```yaml
# Fader
type: custom:x32-mixer-card
title: Gesang
compact: false          # optional, schmale Zeilen
row_height: 68          # optional (px)
rows:
  - entity: number.x32_ch11_fader
    name: Voc 1
    icon: mdi:microphone
    mute: switch.x32_ch11_on
    label_entity: text.x32_osc_voc_1_kanalname   # zeigt den Pult-Namen
  - entity: number.x32_bus01_fader
    name: Mon 1
    master: true
```

```yaml
# Gesangs-Slots (Standard: Voc 1–6 auf CH11–16) bzw. Band kompakt
type: custom:x32-vocal-card
# compact: true
# slots:
#   - { name: Piano L, channel: 1, prefix: x32_osc_ch01 }
# threshold: -40   # dB, ab wann die Kachel als „LIVE“ leuchtet
```

```yaml
# Monitor für Musiker
type: custom:x32-monitor-card
title: Monitor 1
row_height: 56
allow_mute: true        # Stummschalten nur mit zweitem Tipp
master: { entity: number.x32_bus01_fader, mute: switch.x32_bus01_on, name: Gesamtlautstärke }
rows:
  - { entity: number.x32_osc_ch01_bus_01_send, mute: switch.x32_ch01_on, name: Piano L, icon: mdi:piano, group: inst }
  - { entity: number.x32_osc_ch11_bus_01_send, mute: switch.x32_ch11_on, name: Voc 1, icon: mdi:microphone, group: voc, channel_name_first: true }
# group: inst | drums | voc | "r,g,b"   – dezente Farbgruppen
```

## Beispiele

Fertige Beispiele zum Anpassen liegen in [`examples/`](examples):

| Datei | Inhalt |
|---|---|
| [`dashboards/x32-buehne.yaml`](examples/dashboards/x32-buehne.yaml) | Technik: Main, DCAs, Gesang, Monitor-Gesamtpegel; Band-Seite |
| [`dashboards/x32-monitore.yaml`](examples/dashboards/x32-monitore.yaml) | Bühnen-Tablet: eine Seite pro Monitor (Mon 1–3), CH1–16 in Farbgruppen |
| [`dashboards/x32-presets.yaml`](examples/dashboards/x32-presets.yaml) | Gesang Voc 1–6 und Band CH1–10 mit Presets, Namen, Farben, Metern |
| [`anlage-einschalten.md`](examples/anlage-einschalten.md) | Anlage per Knopf in der richtigen Reihenfolge einschalten (Shelly + Installationsschütz, Beispielskript) |

Einfügen: Einstellungen → Dashboards → neues Dashboard → ⋮ → *Rohkonfigurationseditor* → Inhalt der Datei einfügen.

Die Beispiele nutzen diese Belegung: CH1–6 Instrumente (Piano L/R, E-Bass, E-Gitarre, Gitarre 1/2), CH7–10 Schlagzeug (Bass Drum, Snare, Overhead, Cajon), CH11–16 Gesang (Voc 1–6), Bus 1–3 Monitore, DCA 1/2/4 Instrumente/Gesang/Drums.

Technische Details zum Protokoll (Fader-Kennlinie, EQ-Kodierung, Headamp-Routing über AES50, Meter-Format): [docs/osc-notizen.md](docs/osc-notizen.md).

## Wichtige Hinweise

- **Kanal-Mute ist global.** Die Monitor-Karte zeigt den Mute des Kanals – wer am Tablet „Einschalten“ tippt, schaltet den Kanal auch auf der Hauptanlage ein.
- **Gain wirkt auf alles**, auch auf alle Monitor-Mixe.
- **„Safe Main Levels“** im Setup des X32 einschalten: Main LR startet stumm, bis jemand ihn freigibt.
- **Noch nicht als Entitäten/Karten umgesetzt:** EQ, Gate, Kompressor und der Send-Mute pro Bus (`/ch/NN/mix/MM/on`). Diese Werte werden in Presets mitgespeichert und lassen sich über `x32_osc.set` setzen.
- Presets liegen in `.storage/x32_osc_presets_<entry_id>` und sind damit Teil des HA-Backups.
- Entwickelt und im Betrieb getestet mit einem X32 und Stagebox an AES50. Die Karten `x32-vocal-card` und `x32-monitor-card` (ab v0.2.1) sind bisher nur mit Testdaten geprüft. M32 sollte identisch funktionieren, ist aber ungetestet.

## Lizenz

MIT – siehe [LICENSE](LICENSE). Kein offizielles Produkt von Behringer/Music Tribe.
