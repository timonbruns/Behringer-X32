/*
 * X32 Vocal Card – Sänger-Zuweisung für alle Gesangsmikros + Preset-Verwaltung auf einer Seite,
 * kompakt für iPads im Hochformat (ohne Scrollen).
 * Optionen:
 *   slots: [{ name, channel, prefix }]  (Standard: Voc 1–6 auf CH11–16, prefix x32_osc_voc_N)
 *   threshold (dB, Standard −40), columns (Standard 2), title, compact (2-zeilige Kacheln, z. B. für 10 Kanäle)
 */
(() => {
const COLOR_CSS = {
  OFF: "#555", RD: "#e53935", GN: "#43a047", YE: "#fdd835", BL: "#1e88e5", MG: "#d81b60", CY: "#00acc1", WH: "#eeeeee",
};
function colorCss(opt) {
  if (!opt) return "#555";
  const o = String(opt).toUpperCase();
  for (const [k, v] of Object.entries(COLOR_CSS)) if (o.startsWith(k)) return v;
  const map = { ROT: "#e53935", GRÜN: "#43a047", GRUEN: "#43a047", GELB: "#fdd835", BLAU: "#1e88e5", MAGENTA: "#d81b60",
    CYAN: "#00acc1", WEISS: "#eeeeee", WEIß: "#eeeeee", AUS: "#555", SCHWARZ: "#555" };
  for (const [k, v] of Object.entries(map)) if (o.includes(k)) return v;
  return "#888";
}
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

class X32VocalCard extends HTMLElement {
  setConfig(config) {
    const slots = config.slots || [1, 2, 3, 4, 5, 6].map((n) => ({ name: `Voc ${n}`, channel: 10 + n, prefix: `x32_osc_voc_${n}` }));
    this._config = {
      threshold: -40, hold: 3, columns: 2,
      save_source: "select.x32_osc_preset_speichern_aus",
      new_name: "text.x32_osc_neuer_presetname",
      save_button: "button.x32_osc_preset_speichern",
      manage: "select.x32_osc_preset_verwalten",
      rename_button: "button.x32_osc_preset_umbenennen",
      delete_button: "button.x32_osc_preset_loschen",
      ...config, slots,
    };
    this._active = {};
    this._levels = {};
    this._built = false;
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (!this._built) this._build();
    if (first || !this._unsub) this._subscribe();
    this._update();
  }

  getCardSize() { return 12; }
  getGridOptions() { return { columns: 12, min_columns: 12, rows: "auto" }; }
  connectedCallback() {
    if (this._hass && !this._unsub) this._subscribe();
    if (!this._raf) this._loop();
  }
  disconnectedCallback() {
    if (this._unsub) { try { this._unsub(); } catch (e) { /* */ } this._unsub = null; }
    if (this._raf) { cancelAnimationFrame(this._raf); this._raf = null; }
  }

  async _subscribe() {
    if (!this._hass || !this.isConnected || this._subscribing) return;
    this._subscribing = true;
    try {
      this._unsub = await this._hass.connection.subscribeMessage((ev) => {
        const now = performance.now();
        for (const [ch, v] of Object.entries(ev.db || {})) {
          this._levels[ch] = v;
          if (v >= this._config.threshold) this._active[ch] = now;
        }
      }, { type: "x32_osc/subscribe_meters", channels: this._config.slots.map((s) => s.channel) });
    } catch (e) { this._unsub = null; }
    this._subscribing = false;
  }

  _loop() {
    const tick = () => {
      this._raf = requestAnimationFrame(tick);
      if (!this._built) return;
      const now = performance.now();
      for (const s of this._els) {
        const db = this._levels[s.cfg.channel];
        const pct = db === undefined ? 0 : Math.max(0, Math.min(100, ((db + 60) / 60) * 100));
        s.bar.style.width = pct + "%";
        const act = now - (this._active[s.cfg.channel] || -1e9) < this._config.hold * 1000;
        s.box.classList.toggle("active", act);
      }
    };
    tick();
  }

  _st(id) { return this._hass && this._hass.states[id]; }
  _call(domain, service, data) {
    return this._hass.callService(domain, service, data).catch((e) => this._toast(e.message || String(e)));
  }
  _toast(msg) {
    this._msg.textContent = msg;
    this._msg.classList.add("show");
    clearTimeout(this._msgT);
    this._msgT = setTimeout(() => this._msg.classList.remove("show"), 3500);
  }

  _build() {
    const c = this._config;
    const root = this.shadowRoot || this.attachShadow({ mode: "open" });
    root.innerHTML = `
      <style>
        :host { --gap: 12px; }
        ha-card { padding: 12px; }
        .title { font-size: 1.2em; font-weight: 600; margin: 2px 4px 10px; }
        .slots { display: grid; grid-template-columns: repeat(${c.columns}, minmax(0, 1fr)); gap: var(--gap); }
        .slot { border: 2px solid var(--divider-color); border-radius: 14px; padding: 12px; display: flex; flex-direction: column;
                gap: 10px; transition: border-color .15s, box-shadow .15s; position: relative; overflow: hidden; }
        .slot.active { border-color: #43a047; box-shadow: 0 0 0 3px rgba(67,160,71,.35); }
        .head { display: flex; align-items: center; gap: 8px; }
        .sw { width: 14px; height: 14px; border-radius: 50%; flex: none; border: 1px solid rgba(255,255,255,.3); }
        .slotname { font-weight: 700; font-size: 1.15em; white-space: nowrap; }
        .ch { color: var(--secondary-text-color); font-size: .85em; }
        .meter { flex: 1; height: 14px; background: var(--secondary-background-color); border-radius: 5px; overflow: hidden; }
        .bar { height: 100%; width: 0; background: linear-gradient(90deg, #43a047 0%, #43a047 70%, #fdd835 85%, #e53935 100%);
               background-size: 400px 100%; transition: width .06s linear; }
        .live { font-size: .75em; font-weight: 700; color: #43a047; opacity: 0; transition: opacity .15s; }
        .slot.active .live { opacity: 1; }
        select, input, button { font: inherit; color: var(--primary-text-color); background: var(--secondary-background-color);
               border: 1px solid var(--divider-color); border-radius: 10px; height: var(--ctl-h, 54px); padding: 0 12px; min-width: 0; box-sizing: border-box; }
        select.preset { width: 100%; font-size: 1.15em; font-weight: 600; }
        .row { display: flex; gap: 8px; align-items: center; }
        .row input { flex: 1; }
        select.color { width: 110px; flex: none; }
        button { cursor: pointer; flex: none; display: inline-flex; align-items: center; justify-content: center; gap: 6px; }
        button.icon { width: var(--ctl-h, 54px); padding: 0; }
        button.primary { background: var(--primary-color); color: #fff; border-color: var(--primary-color); }
        button.danger { color: var(--error-color); }
        button.danger.armed { background: var(--error-color); color: #fff; border-color: var(--error-color); }
        button:active { filter: brightness(1.3); }
        ha-icon { --mdc-icon-size: 24px; }
        .mgmt { margin-top: 14px; border-top: 1px solid var(--divider-color); padding-top: 10px; display: grid; gap: 10px; }
        .mgmt h4 { margin: 0 0 6px 2px; font-size: .95em; color: var(--secondary-text-color); font-weight: 600; }
        .mgmt .row select { flex: 1.2; }
        ha-card.compact { --ctl-h: 48px; }
        ha-card.compact .slot { padding: 8px 10px; gap: 8px; }
        ha-card.compact .head select.color { width: 100px; }
        ha-card.compact .row select.preset { flex: 1.3; width: auto; font-size: 1.05em; }
        ha-card.compact .row input.name { flex: 1; }
        ha-card.compact .slotname { max-width: 120px; overflow: hidden; text-overflow: ellipsis; }
        .msg { position: absolute; left: 50%; transform: translateX(-50%); bottom: 14px; background: var(--primary-text-color);
               color: var(--card-background-color); padding: 8px 14px; border-radius: 10px; opacity: 0; pointer-events: none; transition: opacity .2s; }
        .msg.show { opacity: .95; }
        ha-card { position: relative; }
      </style>
      <ha-card class="${c.compact ? "compact" : ""}">
        ${c.title ? `<div class="title">${esc(c.title)}</div>` : ""}
        <div class="slots"></div>
        <div class="mgmt">
          <div>
            <h4>Neues Preset speichern</h4>
            <div class="row">
              <select class="src"></select>
              <input class="newname" placeholder="Name (leer = Kanalname)">
              <button class="primary save"><ha-icon icon="mdi:content-save"></ha-icon>Speichern</button>
            </div>
          </div>
          <div>
            <h4>Bestehende Presets</h4>
            <div class="row">
              <select class="manage"></select>
              <button class="rename"><ha-icon icon="mdi:rename"></ha-icon>Umbenennen</button>
              <button class="danger del"><ha-icon icon="mdi:delete"></ha-icon><span>Löschen</span></button>
            </div>
          </div>
        </div>
        <div class="msg"></div>
      </ha-card>`;
    this._msg = root.querySelector(".msg");
    const wrap = root.querySelector(".slots");
    this._els = c.slots.map((cfg) => {
      const box = document.createElement("div");
      box.className = "slot";
      const chTxt = `CH${String(cfg.channel).padStart(2, "0")}`;
      box.innerHTML = c.compact ? `
        <div class="head"><span class="sw"></span><span class="slotname">${esc(cfg.name)}</span>
          <span class="ch">${chTxt}</span><div class="meter"><div class="bar"></div></div>
          <select class="color"></select>
          <button class="icon reload" title="Preset neu laden"><ha-icon icon="mdi:reload"></ha-icon></button></div>
        <div class="row"><select class="preset"></select><input class="name" maxlength="12" placeholder="Kanalname"></div>` : `
        <div class="head"><span class="sw"></span><span class="slotname">${esc(cfg.name)}</span>
          <span class="ch">${chTxt}</span><div class="meter"><div class="bar"></div></div><span class="live">LIVE</span></div>
        <select class="preset"></select>
        <div class="row"><input class="name" maxlength="12" placeholder="Kanalname">
          <select class="color"></select>
          <button class="icon reload" title="Preset neu laden"><ha-icon icon="mdi:reload"></ha-icon></button></div>`;
      wrap.appendChild(box);
      const e = {
        cfg, box, sw: box.querySelector(".sw"), bar: box.querySelector(".bar"),
        preset: box.querySelector(".preset"), name: box.querySelector(".name"), color: box.querySelector(".color"),
        ids: {
          preset: `select.${cfg.prefix}_preset`, name: `text.${cfg.prefix}_kanalname`,
          color: `select.${cfg.prefix}_farbe`, reload: `button.${cfg.prefix}_preset_neu_laden`,
        },
      };
      e.preset.addEventListener("change", () => this._call("select", "select_option", { entity_id: e.ids.preset, option: e.preset.value }));
      e.color.addEventListener("change", () => this._call("select", "select_option", { entity_id: e.ids.color, option: e.color.value }));
      const commitName = () => {
        const st = this._st(e.ids.name);
        if (st && e.name.value !== st.state) this._call("text", "set_value", { entity_id: e.ids.name, value: e.name.value });
      };
      e.name.addEventListener("change", commitName);
      e.name.addEventListener("keydown", (ev) => { if (ev.key === "Enter") e.name.blur(); });
      box.querySelector(".reload").addEventListener("click", () => {
        this._call("button", "press", { entity_id: e.ids.reload }).then(() => this._toast(`${cfg.name}: Preset neu geladen`));
      });
      return e;
    });
    this._src = root.querySelector(".src");
    this._newname = root.querySelector(".newname");
    this._manage = root.querySelector(".manage");
    this._src.addEventListener("change", () => this._call("select", "select_option", { entity_id: c.save_source, option: this._src.value }));
    this._manage.addEventListener("change", () => this._call("select", "select_option", { entity_id: c.manage, option: this._manage.value }));
    const setNewName = () => this._call("text", "set_value", { entity_id: c.new_name, value: this._newname.value });
    this._newname.addEventListener("change", setNewName);
    this._newname.addEventListener("keydown", (ev) => { if (ev.key === "Enter") this._newname.blur(); });
    root.querySelector(".save").addEventListener("click", async () => {
      await setNewName();
      await this._call("button", "press", { entity_id: c.save_button });
      this._toast("Preset gespeichert");
      this._newname.value = "";
      this._call("text", "set_value", { entity_id: c.new_name, value: "" });
    });
    root.querySelector(".rename").addEventListener("click", async () => {
      if (!this._newname.value.trim()) { this._toast("Neuen Namen oben bei „Neues Preset“ eintragen"); this._newname.focus(); return; }
      await setNewName();
      await this._call("button", "press", { entity_id: c.rename_button });
      this._toast("Preset umbenannt");
      this._newname.value = "";
      this._call("text", "set_value", { entity_id: c.new_name, value: "" });
    });
    const del = root.querySelector(".del");
    del.addEventListener("click", () => {
      if (!del.classList.contains("armed")) {
        del.classList.add("armed"); del.querySelector("span").textContent = "Wirklich?";
        clearTimeout(this._delT);
        this._delT = setTimeout(() => { del.classList.remove("armed"); del.querySelector("span").textContent = "Löschen"; }, 3000);
        return;
      }
      clearTimeout(this._delT);
      del.classList.remove("armed"); del.querySelector("span").textContent = "Löschen";
      this._call("button", "press", { entity_id: c.delete_button }).then(() => this._toast("Preset gelöscht"));
    });
    this._built = true;
    if (!this._raf && this.isConnected) this._loop();
  }

  _fillSelect(sel, st, render) {
    const opts = (st && st.attributes.options) || [];
    const key = opts.join("\u0001");
    if (sel._key !== key) {
      sel.innerHTML = opts.map((o) => `<option value="${esc(o)}">${esc(render ? render(o) : o)}</option>`).join("");
      sel._key = key;
    }
    if (st && this.shadowRoot.activeElement !== sel && sel.value !== st.state) sel.value = st.state;
    sel.disabled = !st || st.state === "unavailable";
  }

  _update() {
    if (!this._built) return;
    for (const e of this._els) {
      this._fillSelect(e.preset, this._st(e.ids.preset));
      const cs = this._st(e.ids.color);
      this._fillSelect(e.color, cs);
      e.sw.style.background = colorCss(cs && cs.state);
      e.box.style.borderLeft = `6px solid ${colorCss(cs && cs.state)}`;
      const ns = this._st(e.ids.name);
      if (ns && this.shadowRoot.activeElement !== e.name) e.name.value = ["unknown", "unavailable"].includes(ns.state) ? "" : ns.state;
      e.name.disabled = !ns || ns.state === "unavailable";
    }
    const c = this._config;
    this._fillSelect(this._src, this._st(c.save_source));
    this._fillSelect(this._manage, this._st(c.manage));
    const nn = this._st(c.new_name);
    if (nn && this.shadowRoot.activeElement !== this._newname && !this._newname.value && !["unknown", "unavailable"].includes(nn.state)) {
      this._newname.value = nn.state;
    }
  }
}

if (!customElements.get("x32-vocal-card")) {
  customElements.define("x32-vocal-card", X32VocalCard);
  window.customCards = window.customCards || [];
  window.customCards.push({ type: "x32-vocal-card", name: "X32 Vocal Card", description: "Gesangsmikros 1–6: Sänger-Preset, Name, Farbe, Meter, Preset-Verwaltung" });
}
})();

/*
 * X32 Monitor Card – Monitormix für Musiker/Sänger auf der Bühne (Tablet).
 * Pro Kanal: großer Echtzeit-Fader für den Send, Kanal-Mute vom Pult deutlich sichtbar (ganze Zeile rot)
 * und mit einem Tipp wieder einschaltbar. Stummschalten nur mit Bestätigung (gilt auch für die Hauptanlage).
 * Optionen: title, hint, row_height (px, Standard 62), throttle (ms, Standard 40), allow_mute (Standard true)
 *   master: { entity, mute, name }
 *   rows: [{ entity (number send), mute (switch Kanal an), name, icon, show_channel_name (Standard true),
 *            channel_name_first (Kanalname vom Pult groß, z. B. „M1 Anna“, name klein), group (inst | drums | voc) }]
 *   groups: { name: "r,g,b" } – Farbpalette der Gruppen
 */
(() => {
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
function f2db(f) {
  if (f <= 0) return -Infinity;
  if (f >= 0.5) return f * 40 - 30;
  if (f >= 0.25) return f * 80 - 50;
  if (f >= 0.0625) return f * 160 - 70;
  return f * 480 - 90;
}
function fmt(f) {
  const d = f2db(f);
  if (!isFinite(d) || d <= -89.9) return "aus";
  return (d > 0 ? "+" : "") + d.toFixed(1).replace("-", "−") + " dB";
}

class X32MonitorCard extends HTMLElement {
  setConfig(config) {
    if (!config || !Array.isArray(config.rows)) throw new Error("x32-monitor-card: 'rows' angeben");
    this._config = { row_height: 56, throttle: 40, allow_mute: true,
      groups: { inst: "224,162,76", drums: "154,127,209", voc: "79,163,199" },
      hint: "Regler schieben = lauter/leiser · Rote Zeile = stumm → „Einschalten“ tippen", ...config };
    this._built = false;
  }
  set hass(hass) { this._hass = hass; if (!this._built) this._build(); this._update(); }
  getCardSize() { return 2 + this._config.rows.length; }
  getGridOptions() { return { columns: 12, min_columns: 12, rows: "auto" }; }

  _build() {
    const c = this._config;
    const root = this.shadowRoot || this.attachShadow({ mode: "open" });
    root.innerHTML = `
      <style>
        :host { --red: #e53935; --green: #43a047; --rh: ${c.row_height}px; }
        ha-card { padding: 10px 14px 8px; }
        .top { display: flex; align-items: baseline; gap: 14px; margin: 2px 2px 6px; }
        .title { font-size: 1.6em; font-weight: 700; }
        .hint { color: var(--secondary-text-color); font-size: .9em; }
        .banner { display: none; align-items: center; gap: 12px; background: var(--red); color: #fff; border-radius: 12px;
                  padding: 10px 14px; margin-bottom: 8px; font-weight: 700; font-size: 1.1em; }
        .banner.show { display: flex; }
        .banner button { margin-left: auto; background: #fff; color: var(--red); }
        .row { display: grid; grid-template-columns: 34px minmax(150px, 220px) 1fr 132px; align-items: center; column-gap: 14px;
               height: var(--rh); padding: 0 10px; border-radius: 12px; border-left: 6px solid transparent; transition: background .2s; }
        .row + .row { margin-top: 3px; }
        .row.master { background: rgba(255,255,255,.07); height: calc(var(--rh) + 14px); margin-bottom: 14px; border-left-color: #cfd8dc;
               box-shadow: 0 3px 0 0 #cfd8dc; --tc: #eceff1; }
        .row.master ha-icon { color: #eceff1; --mdc-icon-size: 30px; }
        .row.master .name { text-transform: uppercase; letter-spacing: .04em; }
        .row.g { background: rgba(var(--gc), .10); border-left-color: rgba(var(--gc), .85); --tc: rgb(var(--gc)); }
        .row.g ha-icon { color: rgb(var(--gc)); }
        .row.gstart { margin-top: 9px !important; }
        .row.muted, .row.g.muted { background: rgba(229,57,53,.24); border-left-color: var(--red); }
        ha-icon { color: var(--state-icon-color); --mdc-icon-size: 26px; }
        .row.muted ha-icon, .row.g.muted ha-icon { color: var(--red); }
        .names { display: flex; flex-direction: column; min-width: 0; line-height: 1.2; }
        .name { font-weight: 700; font-size: 1.1em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .master .name { font-size: 1.2em; }
        .sub { font-size: .85em; color: var(--secondary-text-color); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .row.muted .sub { color: var(--red); font-weight: 700; }
        input[type=range] { -webkit-appearance: none; appearance: none; width: 100%; height: 100%; background: transparent; margin: 0; touch-action: none; }
        input[type=range]::-webkit-slider-runnable-track { height: 16px; border-radius: 8px;
          background: linear-gradient(to right, var(--tc) var(--p,0%), var(--secondary-background-color) var(--p,0%)); }
        input[type=range]::-moz-range-track { height: 16px; border-radius: 8px; background: var(--secondary-background-color); }
        input[type=range]::-moz-range-progress { height: 16px; border-radius: 8px; background: var(--tc); }
        input[type=range]::-webkit-slider-thumb { -webkit-appearance: none; width: 40px; height: 40px; margin-top: -12px; border-radius: 50%;
          background: #fff; border: 3px solid var(--tc); box-shadow: 0 1px 4px rgba(0,0,0,.5); }
        input[type=range]::-moz-range-thumb { width: 36px; height: 36px; border-radius: 50%; background: #fff; border: 3px solid var(--tc); }
        .row { --tc: var(--primary-color); }
        .row.muted, .row.g.muted { --tc: var(--red); }
        button { font: inherit; font-weight: 700; border: none; border-radius: 12px; height: calc(var(--rh) - 14px); cursor: pointer; }
        .st { width: 100%; background: transparent; color: var(--green); border: 2px solid rgba(67,160,71,.45); }
        .st.hidden { visibility: hidden; }
        .st.confirm { background: #fb8c00; color: #fff; border-color: #fb8c00; font-size: .85em; }
        .row.muted .st { background: var(--red); color: #fff; border-color: var(--red); animation: pulse 1.4s ease-in-out infinite; }
        @keyframes pulse { 0%,100% { box-shadow: 0 0 0 0 rgba(229,57,53,.7); } 50% { box-shadow: 0 0 0 8px rgba(229,57,53,0); } }
        .db { font-size: .8em; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
        .unavail { opacity: .4; pointer-events: none; }
        .msg { position: fixed; left: 50%; bottom: 24px; transform: translateX(-50%); background: var(--primary-text-color);
               color: var(--card-background-color); padding: 10px 16px; border-radius: 12px; opacity: 0; transition: opacity .2s; pointer-events: none; }
        .msg.show { opacity: .95; }
      </style>
      <ha-card>
        <div class="top"><div class="title">${esc(c.title || "")}</div><div class="hint">${esc(c.hint || "")}</div></div>
        <div class="banner"><span>Dein Monitor ist komplett stumm geschaltet</span><button class="bon">Einschalten</button></div>
        <div class="rows"></div>
        <div class="msg"></div>
      </ha-card>`;
    this._banner = root.querySelector(".banner");
    this._msg = root.querySelector(".msg");
    const wrap = root.querySelector(".rows");
    const all = (c.master ? [{ ...c.master, _master: true, icon: c.master.icon || "mdi:speaker-wireless" }] : []).concat(c.rows);
    this._rows = all.map((rc) => {
      const el = document.createElement("div");
      el.className = "row" + (rc._master ? " master" : "");
      const gc = rc.group && (c.groups[rc.group] || (/^\d+,\d+,\d+$/.test(rc.group) ? rc.group : null));
      if (gc && !rc._master) {
        el.classList.add("g"); el.style.setProperty("--gc", gc);
        if (this._lastGroup !== undefined && this._lastGroup !== rc.group) el.classList.add("gstart");
        this._lastGroup = rc.group;
      }
      el.innerHTML = `<ha-icon icon="${esc(rc.icon || "mdi:tune-vertical")}"></ha-icon>
        <div class="names"><span class="name"></span><span class="sub"></span></div>
        <input type="range" min="0" max="1" step="0.001">
        <button class="st"></button>`;
      wrap.appendChild(el);
      const r = { cfg: rc, el, name: el.querySelector(".name"), sub: el.querySelector(".sub"), slider: el.querySelector("input"),
        st: el.querySelector(".st"), dragging: false, lockUntil: 0, lastSent: 0, timer: null, pending: null, muted: false };
      if (!rc.mute) r.st.classList.add("hidden");
      r.slider.addEventListener("pointerdown", () => { r.dragging = true; });
      r.slider.addEventListener("input", () => this._onInput(r));
      r.slider.addEventListener("change", () => this._onChange(r));
      const end = () => { r.dragging = false; r.lockUntil = Date.now() + 800; };
      r.slider.addEventListener("pointerup", end);
      r.slider.addEventListener("pointercancel", end);
      r.st.addEventListener("click", () => this._onMute(r));
      return r;
    });
    root.querySelector(".bon").addEventListener("click", () => {
      const m = this._rows.find((r) => r.cfg._master);
      if (m && m.cfg.mute) this._hass.callService("switch", "turn_on", { entity_id: m.cfg.mute });
    });
    this._built = true;
  }

  _toast(t) {
    this._msg.textContent = t; this._msg.classList.add("show");
    clearTimeout(this._mt); this._mt = setTimeout(() => this._msg.classList.remove("show"), 3000);
  }

  _onMute(r) {
    if (!r.cfg.mute) return;
    if (r.muted) {
      this._hass.callService("switch", "turn_on", { entity_id: r.cfg.mute });
      this._toast(`${r.name.textContent || "Kanal"} ist wieder an`);
      return;
    }
    if (!this._config.allow_mute) return;
    if (!r.st.classList.contains("confirm")) {
      r.st.classList.add("confirm"); r.st.textContent = "Wirklich stumm?";
      clearTimeout(r.ct); r.ct = setTimeout(() => { r.st.classList.remove("confirm"); this._update(); }, 3000);
      if (!r.cfg._master) this._toast("Achtung: Stumm gilt auch für die Hauptanlage");
      return;
    }
    clearTimeout(r.ct); r.st.classList.remove("confirm");
    this._hass.callService("switch", "turn_off", { entity_id: r.cfg.mute });
  }

  _addr(r) {
    const st = this._hass.states[r.cfg.entity];
    return r.cfg.address || (st && st.attributes.osc_address);
  }
  _send(r, v) {
    const address = this._addr(r); if (!address) return;
    r.lastSent = Date.now();
    this._hass.callService("x32_osc", "set", { address, value: Number(v.toFixed(4)) }).catch((e) => console.warn("x32-monitor-card", e));
  }
  _paint(r, v) { r.slider.style.setProperty("--p", `${(v * 100).toFixed(2)}%`); r.db = fmt(v); }
  _onInput(r) {
    r.dragging = true;
    const v = parseFloat(r.slider.value); this._paint(r, v); this._sub(r);
    const wait = this._config.throttle - (Date.now() - r.lastSent);
    if (wait <= 0) this._send(r, v);
    else { r.pending = v; if (!r.timer) r.timer = setTimeout(() => { r.timer = null; if (r.pending !== null) { this._send(r, r.pending); r.pending = null; } }, wait); }
  }
  _onChange(r) {
    if (r.timer) { clearTimeout(r.timer); r.timer = null; r.pending = null; }
    this._send(r, parseFloat(r.slider.value)); r.dragging = false; r.lockUntil = Date.now() + 800;
  }
  _sub(r) {
    if (r.muted) r.sub.textContent = r.cfg._master ? "STUMM – Monitor aus" : "STUMM am Pult";
    else r.sub.textContent = (r.label ? r.label + " · " : "") + (r.db || "");
  }

  _update() {
    if (!this._built) return;
    const hass = this._hass;
    let masterMuted = false;
    for (const r of this._rows) {
      const st = hass.states[r.cfg.entity];
      const avail = st && !["unavailable", "unknown"].includes(st.state);
      r.el.classList.toggle("unavail", !avail);
      const base = r.cfg.name || (st && st.attributes.friendly_name) || r.cfg.entity;
      const cn = st && st.attributes.channel_name;
      if (r.cfg.channel_name_first && cn) { r.name.textContent = cn; r.label = base; }
      else { r.name.textContent = base; r.label = r.cfg.show_channel_name !== false && cn && cn !== base ? cn : ""; }
      if (avail && !r.dragging && Date.now() > r.lockUntil) {
        const v = parseFloat(st.state);
        if (!isNaN(v) && Math.abs(v - parseFloat(r.slider.value)) > 0.0005) r.slider.value = v;
        this._paint(r, parseFloat(r.slider.value));
      }
      if (r.cfg.mute) {
        const ms = hass.states[r.cfg.mute];
        r.muted = !!ms && ms.state === "off";
        if (r.cfg._master) masterMuted = r.muted;
        r.el.classList.toggle("muted", r.muted);
        if (!r.st.classList.contains("confirm")) r.st.textContent = r.muted ? "Einschalten" : "AN";
        if (!r.muted && !this._config.allow_mute) r.st.classList.add("hidden");
      }
      this._sub(r);
      if (!avail) r.sub.textContent = "nicht verbunden";
    }
    this._banner.classList.toggle("show", masterMuted);
  }
}

if (!customElements.get("x32-monitor-card")) {
  customElements.define("x32-monitor-card", X32MonitorCard);
  window.customCards = window.customCards || [];
  window.customCards.push({ type: "x32-monitor-card", name: "X32 Monitor Card", description: "Bühnen-Monitormix mit gut sichtbaren Mutes" });
}
})();
