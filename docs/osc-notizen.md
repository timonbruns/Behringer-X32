# Technische Notizen: X32 OSC

Ergänzend zur inoffiziellen OSC-Dokumentation von Patrick-Gilles Maillot. Alles hier wurde beim Bau der Integration verwendet.

## Verbindung

| | X32 / M32 |
|---|---|
| Port | UDP 10023 |
| Live-Updates | `/xremote` alle < 10 s senden (Integration: 8 s) |
| Erkennung | `/info` → Name, Modell, Firmware |

## Fader-Kennlinie (normiert 0…1 → dB)

```
f >= 0.5     dB = f·40  − 30
f >= 0.25    dB = f·80  − 50
f >= 0.0625  dB = f·160 − 70
sonst        dB = f·480 − 90     (0 = −∞)
```

Gilt für Kanal-, Bus-, DCA-, Main- und Send-Pegel.

## EQ-Kodierung

| Parameter | Kodierung |
|---|---|
| Frequenz | f = 20 · 1000^v Hz (20 Hz … 20 kHz) |
| Gain | g = 30·v − 15 dB |
| Q | logarithmisch 10 … 0,3: q = 10 · 0,03^v |
| Typ (int) | 0 LCut · 1 LShv · 2 PEQ · 3 VEQ · 4 HShv · 5 HCut |
| Low Cut `/ch/NN/preamp/hpf` | f = 20 · 20^v Hz (20 … 400 Hz) |

Adressen: `/ch/NN/eq/B/{type,f,g,q}` (B = 1–4), `/ch/NN/eq/on`, `/ch/NN/preamp/hpon`, `/ch/NN/preamp/hpf`. Eine eigene EQ-Karte gibt es für das X32 noch nicht; die Werte lassen sich über den Dienst `x32_osc.set` setzen.

## X32: Welcher Headamp gehört zu welchem Kanal?

Der Gain liegt nicht am Kanal, sondern am Headamp der Eingangsbuchse:

1. `/ch/NN/config/source` → Eingangsnummer (1–32 = „In 1–32“)
2. `/config/routing/IN/1-8`, `9-16`, `17-24`, `25-32` → Quelle des jeweiligen 8er-Blocks
   - 0–3: lokale Eingänge 1–32
   - 4–9: AES50 A, 10–15: AES50 B (je 8er-Block)
3. Headamp-Index: 000–031 lokal, 032–079 AES50 A, 080–127 AES50 B → `/headamp/NNN/gain` (Wert v: dB = −12 + 72·v)

Andere Routing-Werte (Karte, Aux, …) haben keinen Headamp.

## Meter

- `/meters` mit Argument `/meters/0` abonnieren (alle ~10 s erneuern).
- Antwort: OSC-Blob, darin `int32` Anzahl (**little endian**), danach `float32` little endian, linear 0…1 (→ dBFS = 20·log10).
- Die Integration abonniert nur, solange eine Karte per Websocket zuhört, und drosselt auf ≈ 14 Updates/s.

## Sonstiges

- Szenen laden: `/-action/goscene ,i <n>`; Mute Groups: `/config/mute/1…6`.
- Kanalname max. 12 Zeichen (`/ch/NN/config/name`), Farbe `/ch/NN/config/color` (0–15, ab 8 invertiert).
- Es gibt **keinen** Standby. „Safe Shutdown“ (Setup → Global) existiert nur am Pult; ein OSC-Befehl dafür ist nicht bekannt. Das X32 speichert seinen Zustand in Intervallen – vor hartem Abschalten etwas warten.
