/*
 * X32 Mixer Card – Echtzeit-Fader für Behringer X32 über x32_osc.set
 * Zeilen-Optionen: entity (number), name, icon, mute (switch, on = Kanal aktiv),
 *                  address (OSC, sonst aus entity abgeleitet), label_entity (z. B. Kanalname)
 */
const X32_VERSION = "0.2.0";

function faderToDb(f) {
  if (f <= 0) return -Infinity;
  if (f >= 0.5) return f * 40 - 30;
  if (f >= 0.25) return f * 80 - 50;
  if (f >= 0.0625) return f * 160 - 70;
  return f * 480 - 90;
}

function fmtDb(f) {
  const db = faderToDb(f);
  if (!isFinite(db) || db <= -89.9) return "−∞";
  const s = (Math.round(db * 10) / 10).toFixed(1);
  return (db > 0 ? "+" : "") + s.replace("-", "−") + " dB";
}

function deriveAddress(hass, entityId) {
  const st = hass.states[entityId];
  if (st && st.attributes.osc_address) return st.attributes.osc_address;
  const id = entityId.split(".")[1] || "";
  let m;
  if ((m = id.match(/x32_ch(\d\d)_fader$/))) return `/ch/${m[1]}/mix/fader`;
  if ((m = id.match(/x32_bus(\d\d)_fader$/))) return `/bus/${m[1]}/mix/fader`;
  if ((m = id.match(/x32_dca(\d)_fader$/))) return `/dca/${m[1]}/fader`;
  if ((m = id.match(/x32_mtx(\d)_fader$/))) return `/mtx/0${m[1]}/mix/fader`;
  if ((m = id.match(/x32_auxin(\d)_fader$/))) return `/auxin/0${m[1]}/mix/fader`;
  if (/x32_main_fader$/.test(id)) return `/main/st/mix/fader`;
  if (/x32_mono_fader$/.test(id)) return `/main/m/mix/fader`;
  return null;
}

class X32MixerCard extends HTMLElement {
  setConfig(config) {
    if (!config || !Array.isArray(config.rows) || !config.rows.length) {
      throw new Error("x32-mixer-card: 'rows' mit mindestens einer Zeile angeben");
    }
    this._config = { throttle: 40, ...config };
    this._rows = [];
    this._built = false;
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._built) this._build();
    this._update();
  }

  getCardSize() {
    return 1 + this._config.rows.length;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  _build() {
    const root = this.attachShadow ? this.shadowRoot || this.attachShadow({ mode: "open" }) : this;
    root.innerHTML = `
      <style>
        ha-card { padding: 12px 16px 6px; }
        .title { font-size: 1.1em; font-weight: 500; margin: 2px 0 8px; }
        .row { display: grid; grid-template-columns: 28px 1fr auto; grid-template-rows: auto auto;
               column-gap: 10px; align-items: center; padding: 6px 0; }
        .row + .row { border-top: 1px solid var(--divider-color); }
        ha-icon { grid-column: 1; grid-row: 1 / span 2; color: var(--state-icon-color); }
        .head { grid-column: 2; grid-row: 1; display: flex; justify-content: space-between; gap: 8px; min-width: 0; }
        .name { font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .label { color: var(--secondary-text-color); font-weight: 400; }
        .db { font-variant-numeric: tabular-nums; color: var(--secondary-text-color); white-space: nowrap; }
        .mute { grid-column: 3; grid-row: 1 / span 2; min-width: 64px; height: 40px; border-radius: 10px; border: none;
                font-weight: 600; font-size: 0.85em; cursor: pointer;
                background: var(--secondary-background-color); color: var(--primary-text-color); }
        .mute.off { background: var(--error-color, #db4437); color: #fff; }
        .mute.hidden { display: none; }
        input[type=range] { grid-column: 2; grid-row: 2; -webkit-appearance: none; appearance: none; width: 100%; height: 36px;
                background: transparent; margin: 0; touch-action: none; }
        input[type=range]::-webkit-slider-runnable-track { height: 10px; border-radius: 5px;
                background: linear-gradient(to right, var(--primary-color) var(--p,0%), var(--secondary-background-color) var(--p,0%)); }
        input[type=range]::-moz-range-track { height: 10px; border-radius: 5px; background: var(--secondary-background-color); }
        input[type=range]::-moz-range-progress { height: 10px; border-radius: 5px; background: var(--primary-color); }
        input[type=range]::-webkit-slider-thumb { -webkit-appearance: none; width: 26px; height: 26px; margin-top: -8px;
                border-radius: 50%; background: #fff; border: 2px solid var(--primary-color); box-shadow: 0 1px 3px rgba(0,0,0,.4); }
        input[type=range]::-moz-range-thumb { width: 24px; height: 24px; border-radius: 50%; background: #fff;
                border: 2px solid var(--primary-color); }
        .unavail { opacity: .45; }
        /* Kompakt-Modus: eine Zeile pro Kanal, feste Zeilenhöhe (Tablet ohne Scrollen) */
        ha-card.compact { padding: 6px 14px; }
        .compact .title { margin: 4px 0 4px; }
        .compact .row { grid-template-columns: 30px minmax(130px, 200px) 1fr auto; grid-template-rows: 1fr;
               height: var(--x32-row-h, 64px); padding: 0; column-gap: 14px; }
        .compact ha-icon { grid-row: 1; }
        .compact .head { grid-column: 2; grid-row: 1; flex-direction: column; justify-content: center; gap: 2px; }
        .compact .name { font-size: 1.05em; }
        .compact .db { font-size: .9em; }
        .compact input[type=range] { grid-column: 3; grid-row: 1; height: 100%; }
        .compact .mute { grid-column: 4; grid-row: 1; }
        .compact input[type=range]::-webkit-slider-runnable-track { height: 14px; border-radius: 7px; }
        .compact input[type=range]::-moz-range-track, .compact input[type=range]::-moz-range-progress { height: 14px; border-radius: 7px; }
        .compact input[type=range]::-webkit-slider-thumb { width: 34px; height: 34px; margin-top: -10px; }
        .compact input[type=range]::-moz-range-thumb { width: 32px; height: 32px; }
        .row.master { background: rgba(var(--rgb-primary-color, 3,169,244), .12); border-radius: 12px;
               margin: 2px -8px 4px; padding-left: 8px; padding-right: 8px; }
        .row.master .name { font-size: 1.15em; }
        .row.master + .row { border-top: none; }
        .zero { position: relative; }
      </style>
      <ha-card class="${this._config.compact ? "compact" : ""}" style="${this._config.row_height ? `--x32-row-h:${this._config.row_height}px` : ""}">
        ${this._config.title ? `<div class="title">${this._config.title}</div>` : ""}
        <div class="rows"></div>
      </ha-card>`;
    const wrap = root.querySelector(".rows");
    this._rows = this._config.rows.map((rc) => {
      const row = document.createElement("div");
      row.className = "row";
      if (rc.master) row.classList.add("master");
      row.innerHTML = `
        <ha-icon></ha-icon>
        <div class="head"><span class="name"></span><span class="db"></span></div>
        <button class="mute"></button>
        <input type="range" min="0" max="1" step="0.001">`;
      wrap.appendChild(row);
      const r = {
        cfg: rc, el: row,
        icon: row.querySelector("ha-icon"), name: row.querySelector(".name"),
        db: row.querySelector(".db"), mute: row.querySelector(".mute"),
        slider: row.querySelector("input"),
        dragging: false, lockUntil: 0, lastSent: 0, timer: null, pending: null,
      };
      r.icon.setAttribute("icon", rc.icon || "mdi:tune-vertical");
      if (!rc.mute) r.mute.classList.add("hidden");
      r.slider.addEventListener("pointerdown", () => { r.dragging = true; });
      r.slider.addEventListener("input", () => this._onInput(r));
      r.slider.addEventListener("change", () => this._onChange(r));
      const end = () => { r.dragging = false; r.lockUntil = Date.now() + 800; };
      r.slider.addEventListener("pointerup", end);
      r.slider.addEventListener("pointercancel", end);
      r.mute.addEventListener("click", () => {
        if (rc.mute) this._hass.callService("switch", "toggle", { entity_id: rc.mute });
      });
      return r;
    });
    this._built = true;
  }

  _paint(r, v) {
    r.slider.style.setProperty("--p", `${(v * 100).toFixed(2)}%`);
    r.db.textContent = fmtDb(v);
  }

  _send(r, v) {
    const address = r.cfg.address || deriveAddress(this._hass, r.cfg.entity);
    if (!address) return;
    r.lastSent = Date.now();
    this._hass.callService("x32_osc", "set", { address, value: Number(v.toFixed(4)) }).catch((e) =>
      console.warn("x32-mixer-card", e)
    );
  }

  _onInput(r) {
    r.dragging = true;
    const v = parseFloat(r.slider.value);
    this._paint(r, v);
    const wait = this._config.throttle - (Date.now() - r.lastSent);
    if (wait <= 0) {
      this._send(r, v);
    } else {
      r.pending = v;
      if (!r.timer) {
        r.timer = setTimeout(() => {
          r.timer = null;
          if (r.pending !== null) { this._send(r, r.pending); r.pending = null; }
        }, wait);
      }
    }
  }

  _onChange(r) {
    const v = parseFloat(r.slider.value);
    if (r.timer) { clearTimeout(r.timer); r.timer = null; r.pending = null; }
    this._send(r, v);
    r.dragging = false;
    r.lockUntil = Date.now() + 800;
  }

  _update() {
    const hass = this._hass;
    for (const r of this._rows) {
      const st = hass.states[r.cfg.entity];
      const avail = st && st.state !== "unavailable" && st.state !== "unknown";
      r.el.classList.toggle("unavail", !avail);
      let name = r.cfg.name || (st && st.attributes.friendly_name) || r.cfg.entity;
      let label = "";
      if (r.cfg.label_entity) {
        const ls = hass.states[r.cfg.label_entity];
        if (ls && ls.state && !["unknown", "unavailable", ""].includes(ls.state)) label = ls.state;
      } else if (st && st.attributes.channel_name) {
        label = st.attributes.channel_name;
      }
      r.name.innerHTML = label && label !== name ? `${name} <span class="label">· ${label}</span>` : name;
      if (avail && !r.dragging && Date.now() > r.lockUntil) {
        const v = parseFloat(st.state);
        if (!isNaN(v) && Math.abs(v - parseFloat(r.slider.value)) > 0.0005) r.slider.value = v;
        this._paint(r, parseFloat(r.slider.value));
      } else if (!avail) {
        r.db.textContent = "–";
      }
      if (r.cfg.mute) {
        const ms = hass.states[r.cfg.mute];
        const on = ms && ms.state === "on";
        r.mute.classList.toggle("off", !on);
        r.mute.textContent = on ? "AN" : "STUMM";
      }
    }
  }
}

if (!customElements.get("x32-mixer-card")) {
  customElements.define("x32-mixer-card", X32MixerCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "x32-mixer-card",
    name: "X32 Mixer Card",
    description: "Echtzeit-Fader für Behringer X32 (x32_osc)",
  });
  console.info(`%c X32-MIXER-CARD %c ${X32_VERSION} `, "background:#1976d2;color:#fff", "");
}

/*
 * X32 Meter Card – Live-Pegel ausgewählter Kanäle (z. B. Gesangsmikros) zur Mikrofon-Erkennung.
 * Optionen: title, rows: [{channel, name, label_entity}], threshold (dBFS, Standard -40), hold (s, Standard 3)
 */
class X32MeterCard extends HTMLElement {
  setConfig(config) {
    if (!config || !Array.isArray(config.rows) || !config.rows.length) {
      throw new Error("x32-meter-card: 'rows' mit channel angeben");
    }
    this._config = { threshold: -40, hold: 3, ...config };
    this._built = false;
    this._levels = {};
    this._peaks = {};
    this._active = {};
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (!this._built) this._build();
    if (first || !this._unsub) this._subscribe();
    this._updateLabels();
  }

  getCardSize() { return 1 + this._config.rows.length; }
  getGridOptions() { return { columns: 12, min_columns: 6, rows: "auto" }; }

  connectedCallback() {
    if (this._hass && !this._unsub) this._subscribe();
    this._raf = requestAnimationFrame(() => this._tick());
  }

  disconnectedCallback() {
    this._unsubscribe();
    cancelAnimationFrame(this._raf);
  }

  async _subscribe() {
    if (this._subscribing || !this._hass || !this.isConnected) return;
    this._subscribing = true;
    try {
      this._unsub = await this._hass.connection.subscribeMessage(
        (ev) => this._onData(ev.db),
        { type: "x32_osc/subscribe_meters", channels: this._config.rows.map((r) => r.channel) }
      );
      this._status.textContent = "";
    } catch (e) {
      this._status.textContent = "Keine Pegel – Integration X32 OSC Tools prüfen";
    } finally {
      this._subscribing = false;
    }
  }

  _unsubscribe() {
    if (this._unsub) { try { this._unsub(); } catch (e) { /* ignore */ } this._unsub = null; }
  }

  _onData(db) {
    const now = performance.now();
    for (const [ch, v] of Object.entries(db)) {
      this._levels[ch] = v;
      const p = this._peaks[ch];
      if (!p || v >= p.v || now - p.t > 1500) this._peaks[ch] = { v, t: now };
      if (v >= this._config.threshold) this._active[ch] = now;
    }
  }

  _build() {
    const root = this.shadowRoot || this.attachShadow({ mode: "open" });
    root.innerHTML = `
      <style>
        ha-card { padding: 12px 16px 10px; }
        .title { font-size: 1.1em; font-weight: 500; margin: 2px 0 4px; }
        .hint { color: var(--secondary-text-color); font-size: .85em; margin-bottom: 8px; }
        .row { display: grid; grid-template-columns: 110px 1fr 74px; align-items: center; column-gap: 12px;
               padding: 6px 8px; border-radius: 10px; transition: background .25s; }
        .row.active { background: rgba(76, 175, 80, .22); }
        .row.active .name::after { content: "  ◀ Signal"; color: #4caf50; font-weight: 700; font-size: .85em; }
        .name { font-weight: 600; white-space: nowrap; }
        .label { display: block; color: var(--secondary-text-color); font-weight: 400; font-size: .85em;
                 white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .bar { position: relative; height: 18px; border-radius: 9px; background: var(--secondary-background-color); overflow: hidden; }
        .fill { position: absolute; inset: 0 auto 0 0; width: 0%;
                background: linear-gradient(to right, #43a047 0%, #43a047 70%, #fdd835 85%, #e53935 100%);
                background-size: var(--w, 100%) 100%; }
        .peak { position: absolute; top: 0; bottom: 0; width: 3px; background: var(--primary-text-color); left: 0%; opacity: .8; }
        .thr { position: absolute; top: 0; bottom: 0; width: 1px; background: var(--secondary-text-color); opacity: .5; }
        .db { text-align: right; font-variant-numeric: tabular-nums; color: var(--secondary-text-color); }
        .status { color: var(--error-color); font-size: .85em; }
      </style>
      <ha-card>
        ${this._config.title ? `<div class="title">${this._config.title}</div>` : ""}
        <div class="hint">Sänger einmal ins Mikro singen oder klopfen lassen – das aktive Mikro leuchtet grün.</div>
        <div class="rows"></div>
        <div class="status"></div>
      </ha-card>`;
    this._status = root.querySelector(".status");
    const wrap = root.querySelector(".rows");
    const pos = (db) => Math.max(0, Math.min(100, ((db + 60) / 60) * 100)); // -60..0 dBFS
    this._pos = pos;
    this._rowsEl = this._config.rows.map((rc) => {
      const el = document.createElement("div");
      el.className = "row";
      el.innerHTML = `<div><span class="name"></span><span class="label"></span></div>
        <div class="bar"><div class="fill"></div><div class="thr"></div><div class="peak"></div></div>
        <div class="db">–</div>`;
      el.querySelector(".name").textContent = rc.name || `CH${String(rc.channel).padStart(2, "0")}`;
      el.querySelector(".thr").style.left = `${pos(this._config.threshold)}%`;
      wrap.appendChild(el);
      return { rc, el, fill: el.querySelector(".fill"), peak: el.querySelector(".peak"),
               db: el.querySelector(".db"), label: el.querySelector(".label") };
    });
    this._built = true;
  }

  _updateLabels() {
    for (const r of this._rowsEl || []) {
      const ent = r.rc.label_entity && this._hass.states[r.rc.label_entity];
      r.label.textContent = ent && !["unknown", "unavailable"].includes(ent.state) ? ent.state : "";
    }
  }

  _tick() {
    const now = performance.now();
    for (const r of this._rowsEl || []) {
      const ch = String(r.rc.channel);
      const v = this._levels[ch];
      if (v === undefined) continue;
      const p = this._pos(v);
      r.fill.style.width = `${p}%`;
      r.fill.style.setProperty("--w", p > 0 ? `${(100 / p) * 100}%` : "100%");
      const pk = this._peaks[ch];
      if (pk) r.peak.style.left = `calc(${this._pos(pk.v)}% - 2px)`;
      r.db.textContent = v <= -89.9 ? "−∞" : `${v.toFixed(0).replace("-", "−")} dB`;
      const act = this._active[ch] && now - this._active[ch] < this._config.hold * 1000;
      r.el.classList.toggle("active", !!act);
    }
    this._raf = requestAnimationFrame(() => this._tick());
  }
}

if (!customElements.get("x32-meter-card")) {
  customElements.define("x32-meter-card", X32MeterCard);
  window.customCards = window.customCards || [];
  window.customCards.push({ type: "x32-meter-card", name: "X32 Meter Card", description: "Live-Pegel zur Mikrofon-Erkennung" });
}
