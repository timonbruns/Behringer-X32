# Konzept: Anlage per Knopfdruck einschalten

**Ausgangslage:** FOH-Platz und Stagebox haben je einen mobilen Verteiler (CEE 32 A, pro Phase ein LS mit 2 Schuko). Bisher werden vor jedem Gottesdienst die drei LS je Verteiler von Hand ein- und danach wieder ausgeschaltet.

**Ziel:** Ein Knopf „Anlage an/aus“ im Dashboard, der in der richtigen Reihenfolge schaltet – ohne Knacken, ohne Einschaltstromspitzen, mit Rückmeldung.

> Arbeiten an Verteilern nur durch eine Elektrofachkraft. Wer einen ortsveränderlichen Verteiler umbaut, ist für den Umbau verantwortlich; danach Prüfung (z. B. DGUV V3).

## Hardware-Varianten

**A – im mobilen Verteiler (je Verteiler):**
- 4-poliges Installationsschütz 25 A (z. B. Hager ESC425) zwischen CEE-Einspeisung und den LS. Da jede Phase hinter dem Schütz mit ≤ 16 A abgesichert ist, reicht 25 A (AC-1).
- Ein Shelly Pro 1 (Hutschiene, LAN) schaltet die Spule. Optional ein Shelly Pro 2 + zweites Schütz, um die Phase mit Endstufen/aktiven Boxen getrennt und zeitversetzt zu schalten.

**B – fest in der Gebäude-Unterverteilung:**
- Je CEE-Abgang ein Schütz ≥ Absicherung des Abgangs (bei 32 A also 40 A, z. B. Hager ESC440).
- Ein Shelly Pro 2 steuert beide Schütze (Kanal 1 FOH, Kanal 2 Bühne). Die mobilen Verteiler bleiben unverändert.

**In beiden Fällen:**
- LAN statt WLAN (Shelly Pro hat Ethernet).
- Shelly „Power-on default“ = *restore last*, damit die Anlage nach einem kurzen Netzaussetzer weiterläuft.
- Taster/Schlüsselschalter an den Shelly-Eingang (Modus *detached/toggle*) – Einschalten funktioniert auch ohne Home Assistant.
- Das Schütz ist während des Gottesdienstes dauerhaft angezogen: auf brummfreie Spule achten, wenn der Verteiler im Raum steht.

## Ablauf

**Anlage an**
1. FOH (Pult) einschalten – das X32 zuerst, die Endstufen zuletzt (Herstellerempfehlung).
2. Stagebox einschalten.
3. Warten, bis die X32-Integration „online“ meldet; Grundszene laden, Main stumm.
4. Endstufen / aktive Lautsprecher einschalten.
5. Nach ca. 5 s Main freigeben → Anzeige „Anlage bereit“.

**Anlage aus**
1. Main und Monitore stumm.
2. Endstufen / aktive Lautsprecher aus.
3. 30–60 s warten (das X32 speichert seinen Zustand in Intervallen; keine Szene speichern, keine USB-Aufnahme laufen lassen).
4. Stagebox aus, zuletzt FOH aus.

Zusätzlich: automatisches Ausschalten zu einer festen Uhrzeit, falls vergessen, mit Push-Nachricht.

## Beispiel-Skript (Variante A mit getrennter Endstufen-Phase)

Entitäten anpassen: `switch.foh_strom`, `switch.buehne_strom`, `switch.endstufen_strom` (Shelly-Kanäle), `switch.x32_main_on`; „X32 online“ wird über die Verfügbarkeit einer X32-Entität erkannt.

```yaml
script:
  anlage_an:
    alias: Anlage an
    mode: single
    sequence:
      - action: switch.turn_on
        target: { entity_id: switch.foh_strom }
      - delay: { seconds: 2 }
      - action: switch.turn_on
        target: { entity_id: switch.buehne_strom }
      - wait_template: "{{ states('number.x32_main_fader') not in ['unavailable', 'unknown'] }}"
        timeout: { minutes: 2 }
        continue_on_timeout: false
      - action: switch.turn_off          # Main stumm
        target: { entity_id: switch.x32_main_on }
      - action: x32_osc.set              # Grundszene 0 laden
        data: { address: "/-action/goscene", value: 0, type: i }
      - delay: { seconds: 3 }
      - action: switch.turn_on
        target: { entity_id: switch.endstufen_strom }
      - delay: { seconds: 5 }
      - action: switch.turn_on           # Main frei
        target: { entity_id: switch.x32_main_on }

  anlage_aus:
    alias: Anlage aus
    mode: single
    sequence:
      - action: switch.turn_off
        target: { entity_id: switch.x32_main_on }
      - action: switch.turn_off
        target: { entity_id: switch.endstufen_strom }
      - delay: { seconds: 45 }
      - action: switch.turn_off
        target: { entity_id: switch.buehne_strom }
      - delay: { seconds: 2 }
      - action: switch.turn_off
        target: { entity_id: switch.foh_strom }

automation:
  - alias: Anlage automatisch aus
    triggers:
      - trigger: time
        at: "14:00:00"
    conditions:
      - condition: state
        entity_id: switch.foh_strom
        state: "on"
    actions:
      - action: script.anlage_aus
      - action: notify.notify
        data: { message: "Die Anlage war noch an und wurde automatisch ausgeschaltet." }
```

Ungetestet – als Vorlage gedacht. Szenennummer und Wartezeiten an die eigene Anlage anpassen.
