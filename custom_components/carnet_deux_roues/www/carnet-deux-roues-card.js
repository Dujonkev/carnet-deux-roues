/* Carnet deux-roues : carte Lovelace (licence MIT). */
(() => {
/* Socle commun des cartes Django (Dujonkev) : rendu, entités, thème et langue. */
const esc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const icon = (name) => `<ha-icon icon="mdi:${name}"></ha-icon>`;
const BAD = new Set(["unknown", "unavailable", "", undefined, null]);

class DjCard extends HTMLElement {
  /* À définir : static platform, anchor (translation_key repère), hero, texts ; body(). */
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._ids = {};
    this._sig = "";
    this.shadowRoot.addEventListener("click", (ev) => this._click(ev));
  }

  static getStubConfig() { return {}; }

  static getConfigForm() {
    return {
      schema: [
        { name: "title", selector: { text: {} } },
        { name: "device", selector: { device: { integration: this.platform } } },
      ],
    };
  }

  setConfig(config) {
    this._config = { ...(config || {}) };
    this._sig = "";
    if (this._hass) this._refresh();
  }

  getCardSize() { return 6; }
  getGridOptions() { return { columns: 12, min_columns: 6, rows: "auto" }; }

  set hass(hass) {
    const first = !this._hass || this._hass.entities !== hass.entities;
    this._hass = hass;
    if (first) this._map();
    this._refresh();
  }

  connectedCallback() {
    this._timer = setInterval(() => this._refresh(true), 30000);
  }
  disconnectedCallback() { clearInterval(this._timer); }

  get fr() { return (this._hass?.language || "fr").toLowerCase().startsWith("fr"); }
  t(key) { const x = this.constructor.texts[key]; return x ? x[this.fr ? 0 : 1] : key; }

  /* Entités retrouvées par leur rôle (translation_key) : renommer une entité ne casse rien. */
  _map() {
    const { platform, anchor, wide } = this.constructor;
    const all = Object.values(this._hass.entities || {}).filter((e) => e.platform === platform);
    const device = this._config.device || all.find((e) => e.translation_key === anchor)?.device_id;
    this._device = device;
    this._ids = {};
    this._all = wide ? all : all.filter((e) => e.device_id === device);
    for (const e of this._all) {
      const key = `${e.entity_id.split(".")[0]}.${e.translation_key}`;
      if (!(key in this._ids)) this._ids[key] = e.entity_id;
    }
  }

  id(key) { return this._ids[key]; }
  st(key) { return this._hass.states[this._ids[key]]; }
  ok(key) { const s = this.st(key); return s && !BAD.has(s.state) ? s : null; }
  val(key) { return this.ok(key)?.state ?? null; }
  num(key) { const v = parseFloat(this.val(key)); return Number.isFinite(v) ? v : null; }
  on(key) { return this.val(key) === "on"; }
  attr(key, name) { return this.st(key)?.attributes?.[name]; }
  /* État affiché comme dans Home Assistant : traduit, avec unité. */
  show(key) {
    const s = this.ok(key);
    if (!s) return "—";
    return this._hass.formatEntityState ? this._hass.formatEntityState(s) : `${s.state} ${s.attributes.unit_of_measurement || ""}`.trim();
  }
  fmt(n, digits = 0) {
    return n == null ? "—" : Number(n).toLocaleString(this.fr ? "fr-FR" : "en-GB", { maximumFractionDigits: digits });
  }
  minutes(m) {
    if (m == null) return "—";
    m = Math.round(m);
    return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")}`;
  }
  ago(iso) {
    const ms = Date.now() - Date.parse(iso);
    if (!Number.isFinite(ms)) return "—";
    const m = Math.max(0, Math.round(ms / 60000));
    const txt = m < 1 ? null : m < 60 ? `${m} min` : m < 1440 ? `${Math.floor(m / 60)} h` : `${Math.floor(m / 1440)} ${this.fr ? "j" : "d"}`;
    if (!txt) return this.fr ? "à l'instant" : "just now";
    return this.fr ? `il y a ${txt}` : `${txt} ago`;
  }
  time(iso) { return new Date(iso).toLocaleTimeString(this.fr ? "fr-FR" : "en-GB", { hour: "2-digit", minute: "2-digit" }); }
  day(iso) {
    const d = new Date(iso), days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(iso).setHours(0, 0, 0, 0)) / 864e5);
    if (days === 0) return this.fr ? "Aujourd'hui" : "Today";
    if (days === 1) return this.fr ? "Hier" : "Yesterday";
    return d.toLocaleDateString(this.fr ? "fr-FR" : "en-GB", { weekday: "short", day: "numeric", month: "short" });
  }

  call(domain, service, data, target) {
    return this._hass.callService(domain, service, data || {}, target).catch((err) => this.toast(err?.message || String(err)));
  }
  toast(message) {
    this.dispatchEvent(new CustomEvent("hass-notification", { bubbles: true, composed: true, detail: { message } }));
  }
  more(entityId) {
    if (entityId) this.dispatchEvent(new CustomEvent("hass-more-info", { bubbles: true, composed: true, detail: { entityId } }));
  }

  _click(ev) {
    const el = ev.composedPath().find((n) => n.dataset && (n.dataset.act || n.dataset.more));
    if (!el || el.disabled) return;
    if (el.dataset.more) return this.more(el.dataset.more);
    this.act(el.dataset.act, el.dataset.arg, el);
  }
  act() {}

  /* Confirmation en deux appuis pour les gestes sensibles. */
  confirm(key) {
    if (this._confirm === key) { this._confirm = null; clearTimeout(this._confirmTimer); return true; }
    this._confirm = key;
    clearTimeout(this._confirmTimer);
    this._confirmTimer = setTimeout(() => { this._confirm = null; this._refresh(true); }, 4000);
    this._refresh(true);
    return false;
  }

  _refresh(force) {
    if (!this._hass) return;
    const sig = this._all?.map((e) => { const s = this._hass.states[e.entity_id]; return s ? s.state + s.last_updated : ""; }).join("|") + this._hass.language + (this.extra?.() || "");
    if (!force && sig === this._sig) return;
    this._sig = sig;
    // Une saisie en cours survit au nouveau rendu.
    const active = this.shadowRoot.activeElement;
    const inputs = [...this.shadowRoot.querySelectorAll("input[id]")].map((i) => [i.id, i.value, i === active, i.selectionStart]);
    const missing = !this._all?.length;
    const [a, b] = this.constructor.hero;
    this.shadowRoot.innerHTML = `<style>${BASE_CSS}${this.constructor.css || ""}</style>
      <ha-card style="--a:${a};--b:${b}">${missing ? `<div class="empty">${esc(this.t("missing"))}</div>` : this.body()}</ha-card>`;
    for (const [id, value, focus, pos] of inputs) {
      const el = this.shadowRoot.getElementById(id);
      if (!el) continue;
      el.value = value;
      if (focus) { el.focus(); try { el.setSelectionRange(pos, pos); } catch { /* champ sans sélection */ } }
    }
    this.after?.();
  }

  /* Morceaux réutilisés. */
  tile(ic, value, label, key, tone = "") {
    const id = key && this.id(key);
    return `<${id ? `button data-more="${esc(id)}"` : "div"} class="tile ${tone}">${icon(ic)}<b>${esc(value)}</b><small>${esc(label)}</small></${id ? "button" : "div"}>`;
  }
  btn(act, ic, label, cls = "", arg = "") {
    return `<button class="btn ${cls}" data-act="${act}" data-arg="${esc(arg)}">${ic ? icon(ic) : ""}<span>${esc(label)}</span></button>`;
  }
  bar(pct, tone = "") {
    return `<div class="bar ${tone}"><i style="width:${Math.max(0, Math.min(100, pct || 0))}%"></i></div>`;
  }
}

const BASE_CSS = `
:host{display:block}*{box-sizing:border-box}
ha-card{--ic:color-mix(in srgb,var(--a) 72%,var(--primary-text-color));overflow:hidden;padding:0;color:var(--primary-text-color)}
button{font:inherit;color:inherit;border:0;background:none;padding:0;margin:0;cursor:pointer;text-align:inherit}
button:focus-visible,input:focus-visible{outline:2px solid var(--primary-color);outline-offset:2px}
button:disabled{opacity:.45;cursor:default}
ha-icon{--mdc-icon-size:20px;display:inline-flex;flex:none}
.hero{padding:18px;color:#fff;background:linear-gradient(135deg,var(--a),var(--b));display:flex;flex-direction:column;gap:14px}
.top{display:flex;align-items:center;gap:12px}.grow{flex:1;min-width:0}
.name{font-size:20px;font-weight:700;line-height:1.2;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sub{font-size:13.5px;opacity:.9;margin-top:2px}
.big{font-size:44px;font-weight:750;line-height:1;font-variant-numeric:tabular-nums;letter-spacing:-.02em}
.pill{display:inline-flex;align-items:center;gap:6px;padding:6px 11px;border-radius:99px;background:rgba(255,255,255,.2);font-size:13px;font-weight:600;white-space:nowrap}
.pill ha-icon{--mdc-icon-size:16px}
.row{display:flex;gap:10px;align-items:center}
.in{padding:16px;display:flex;flex-direction:column;gap:12px}
.h{display:flex;justify-content:space-between;align-items:center;font-size:15px;font-weight:700;margin-top:4px}
.h small{font-weight:500;font-size:13px;color:var(--secondary-text-color)}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(96px,1fr));gap:8px}
.tile{display:flex;flex-direction:column;gap:3px;padding:12px;border-radius:16px;background:var(--secondary-background-color,rgba(127,127,127,.1));min-width:0}
.tile ha-icon{color:var(--ic);margin-bottom:4px}.tile b{font-size:17px;font-weight:700;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
.tile small{font-size:12.5px;color:var(--secondary-text-color);line-height:1.25}
.tile.warn ha-icon{color:var(--warning-color,#c77700)}.tile.bad ha-icon{color:var(--error-color,#d33)}.tile.good ha-icon{color:var(--success-color,#2e9d57)}
.btns{display:flex;gap:8px;flex-wrap:wrap}
.btn{flex:1 1 0;min-width:88px;min-height:46px;display:flex;align-items:center;justify-content:center;gap:8px;padding:8px 12px;border-radius:14px;font-size:14.5px;font-weight:650;background:var(--secondary-background-color,rgba(127,127,127,.12));transition:transform .1s}
.btn:active{transform:scale(.97)}
.btn.main{background:var(--a);color:#fff}.btn.hot{background:var(--error-color,#d33);color:#fff}
.hero .btn{background:rgba(255,255,255,.2);color:#fff}.hero .btn.main{background:#fff;color:var(--b)}.hero .btn.on{background:#fff;color:var(--b)}
.bar{height:9px;border-radius:9px;background:var(--divider-color,rgba(127,127,127,.25));overflow:hidden}
.bar i{display:block;height:100%;border-radius:9px;background:var(--a);transition:width .4s}.bar.good i{background:var(--success-color,#2e9d57)}.bar.warn i{background:var(--warning-color,#c77700)}
.hero .bar{background:rgba(255,255,255,.28)}.hero .bar i{background:#fff}
.list{display:flex;flex-direction:column}
.item{display:flex;align-items:center;gap:12px;padding:10px 0;width:100%}.item+.item{border-top:1px solid var(--divider-color,rgba(127,127,127,.2))}
.item .ic{width:36px;height:36px;border-radius:12px;display:grid;place-items:center;background:var(--secondary-background-color,rgba(127,127,127,.12));color:var(--ic)}
.item b{display:block;font-size:14.5px;font-weight:650;overflow:hidden;text-overflow:ellipsis}.item small{display:block;font-size:13px;color:var(--secondary-text-color)}
.item .end{margin-left:auto;font-size:13.5px;font-weight:600;white-space:nowrap;font-variant-numeric:tabular-nums}
.note{display:flex;gap:10px;align-items:center;padding:11px 13px;border-radius:14px;font-size:14px;background:color-mix(in srgb,var(--warning-color,#c77700) 18%,transparent)}
.note.bad{background:color-mix(in srgb,var(--error-color,#d33) 16%,transparent)}
.empty{padding:28px 18px;text-align:center;color:var(--secondary-text-color);font-size:14.5px}
input[type=text]{flex:1;min-width:0;height:46px;padding:0 14px;border-radius:14px;border:1px solid var(--divider-color,rgba(127,127,127,.35));background:var(--card-background-color,#fff);color:var(--primary-text-color);font:inherit;font-size:16px}
@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
`;

const register = (type, cls, name, description, repo) => {
  if (!customElements.get(type)) customElements.define(type, cls);
  window.customCards = window.customCards || [];
  if (!window.customCards.some((c) => c.type === type)) {
    window.customCards.push({ type, name, description, preview: true, documentationURL: `https://github.com/Dujonkev/${repo}` });
  }
};

const GLYPHS = [[/r[ée]vision|service|entretien/i, "wrench"], [/pneu|tyre|tire/i, "tire"], [/frein|brake/i, "car-brake-alert"], [/vidange|huile|oil/i, "oil"], [/assur|insur/i, "shield-check"], [/contr[ôo]le|\bCT\b|inspection/i, "clipboard-check"], [/cha[îi]ne|courroie|chain|belt/i, "link-variant"], [/batterie|battery/i, "battery-charging"]];
const KINDS = { service: "wrench", repair: "hammer-wrench", energy: "flash", gear: "racing-helmet", other: "note-text" };

class CarnetCard extends DjCard {
  static platform = "carnet_deux_roues";
  static anchor = "odometer";
  static hero = ["#0f6b4f", "#1d3f72"];
  static texts = {
    missing: ["Aucun deux-roues trouvé. Ajoute l'intégration Carnet deux-roues.", "No vehicle found. Add the Two-wheeler logbook integration."],
    month: ["ce mois-ci", "this month"], avg: ["par jour", "per day"], cost: ["cette année", "this year"], bat: ["batterie", "battery"],
    dues: ["Échéances", "Reminders"], left: ["reste", "left:"], late: ["dépassé de", "overdue by"], around: ["vers le", "around"], done: ["Fait", "Done"], sure: ["Sûr ?", "Sure?"],
    log: ["Journal", "Log"], add: ["Ajouter", "Add"], what: ["Pneu arrière, recharge…", "Rear tyre, charging…"], price: ["Prix", "Cost"], days: ["j", "d"], none: ["Rien pour l'instant.", "Nothing yet."], fine: ["Tout est à jour", "All up to date"], todo: ["à prévoir", "due"],
    pos: ["Position", "Location"], go: ["Y aller", "Directions"], away: ["Absent", "Away"], home: ["Maison", "Home"], lost: ["Position inconnue", "Location unknown"],
  };
  static css = `.due{display:grid;grid-template-columns:40px 1fr auto;gap:10px 12px;align-items:center;padding:12px;border-radius:16px;background:var(--secondary-background-color,rgba(127,127,127,.1))}
.due .ic{width:40px;height:40px;border-radius:13px;display:grid;place-items:center;color:var(--ic);background:color-mix(in srgb,var(--a) 14%,transparent)}.due b{display:block;font-size:15.5px;font-weight:650}.due small{font-size:13px;color:var(--secondary-text-color)}
.due .btn{flex:none;min-width:70px;min-height:44px;background:var(--card-background-color,#fff)}.due .bar{grid-column:1/-1;height:6px}.due.soon .ic{color:var(--warning-color,#c77700)}.due.overdue .ic{color:var(--error-color,#d33)}.due.overdue .bar i{background:var(--error-color,#d33)}
.form{display:flex;gap:8px;flex-wrap:wrap}#quoi{flex:1 1 100%}#cout{flex:1 1 84px}.form .btn{flex:0 0 auto}.tiles{grid-template-columns:repeat(auto-fit,minmax(82px,1fr))}.tile b{font-size:15.5px;overflow-wrap:normal}.big small{font-size:20px;font-weight:600;opacity:.85}.photo{display:block;width:calc(100% + 36px);margin:-18px -18px 0;height:200px;object-fit:cover}.lieu{display:flex;gap:10px;align-items:center}.lieu>button{flex:1;min-width:0;display:flex;gap:10px;align-items:center;min-height:46px}.lieu button ha-icon{color:var(--ic)}.lieu b{display:block;font-size:15.5px}.lieu small{font-size:13px;color:var(--secondary-text-color)}.lieu .btn{flex:none;text-decoration:none}
::slotted([slot=carte]){display:block;border-radius:16px;overflow:hidden;--ha-card-border-width:0;--ha-card-border-radius:16px;--ha-card-box-shadow:none;isolation:isolate}
.soft{color:var(--secondary-text-color);font-size:14px}`;

  static getConfigForm() {
    const fr = (document.querySelector("home-assistant")?.hass?.language || "fr").startsWith("fr");
    const labels = { title: ["Titre", "Title"], device: ["Deux-roues", "Vehicle"], map: ["Afficher la carte", "Show the map"], navigation: ["Itinéraire avec", "Directions with"] };
    return {
      schema: [
        { name: "title", selector: { text: {} } },
        { name: "device", selector: { device: { integration: this.platform } } },
        { name: "map", default: true, selector: { boolean: {} } },
        { name: "navigation", default: "google", selector: { select: { mode: "dropdown", options: [{ value: "google", label: "Google Maps" }, { value: "waze", label: "Waze" }] } } },
      ],
      computeLabel: (field) => labels[field.name]?.[fr ? 0 : 1] ?? field.name,
    };
  }

  /* Le traceur appartient à une autre intégration : son identifiant est dans le capteur Position. */
  get tracker() { return this._hass.states[this.attr("sensor.location", "tracker")]; }
  extra() { const s = this.tracker; return s ? s.state + s.last_updated : ""; }
  get photo() {
    const url = this.st("image.photo")?.attributes.entity_picture || this.tracker?.attributes.entity_picture;
    return url && (this._hass.hassUrl ? this._hass.hassUrl(url) : url);
  }

  set hass(hass) { super.hass = hass; if (this._leaflet) this._leaflet.hass = hass; }
  get hass() { return this._hass; }

  /* La carte vit hors du rendu (dans un slot) : elle garde son zoom quand le reste se met à jour. */
  after() {
    const id = this._config.map === false ? null : this.tracker?.attributes.latitude != null ? this.tracker.entity_id : null;
    if (id === this._mapFor) return;
    this._mapFor = id;
    this._leaflet = null;
    this.querySelector("[slot=carte]")?.remove();
    if (!id || !window.loadCardHelpers) return;
    window.loadCardHelpers().then((helpers) => {
      if (this._mapFor !== id) return;
      const box = document.createElement("div");
      box.slot = "carte";
      this._leaflet = helpers.createCardElement({ type: "map", entities: [{ entity: id }], hours_to_show: 24, default_zoom: 16, aspect_ratio: "2:1" });
      this._leaflet.hass = this._hass;
      box.append(this._leaflet);
      this.append(box);
    });
  }

  _where() {
    const s = this.tracker;
    if (!this.id("sensor.location")) return "";
    const a = s?.attributes || {}, seen = s && !BAD.has(s.state);
    const name = !seen ? this.t("lost") : s.state === "home" ? this.t("home") : s.state === "not_home" ? this.t("away") : s.state;
    const at = `${a.latitude},${a.longitude}`;
    const url = this._config.navigation === "waze" ? `https://waze.com/ul?ll=${at}&navigate=yes` : `https://www.google.com/maps/dir/?api=1&destination=${at}`;
    return `<div class="h"><span>${esc(this.t("pos"))}</span></div>
      <div class="lieu"><button data-more="${esc(s?.entity_id)}">${icon("map-marker")}<span><b>${esc(name)}</b>${seen ? `<small>${esc(this.ago(s.last_updated))}</small>` : ""}</span></button>
      ${a.latitude != null ? `<a class="btn main" href="${esc(url)}" target="_blank" rel="noreferrer">${icon("navigation-variant")}<span>${esc(this.t("go"))}</span></a>` : ""}</div><slot name="carte"></slot>`;
  }

  body() {
    const photo = this.photo;
    const device = this._hass.devices?.[this._device], km = this.num("sensor.odometer"), cost = this.st("sensor.year_cost");
    const money = (n) => Number(n).toLocaleString(this.fr ? "fr-FR" : "en-GB", { style: "currency", currency: cost?.attributes.unit_of_measurement || "EUR", maximumFractionDigits: n % 1 ? 2 : 0 });
    const dues = this._all.filter((e) => e.translation_key === "reminder" && this._hass.states[e.entity_id]).map((e) => this._hass.states[e.entity_id]).sort((x, y) => (y.attributes.wear || 0) - (x.attributes.wear || 0));
    const late = dues.filter((s) => s.state !== "ok").length, log = cost?.attributes.log || [], battery = this.num("sensor.battery");
    return `<div class="hero">${photo ? `<img class="photo" src="${esc(photo)}" alt="">` : ""}<div class="top">${photo ? "" : `<ha-icon icon="mdi:moped" style="--mdc-icon-size:40px"></ha-icon>`}<div class="grow"><div class="name">${esc(this._config.title || device?.name_by_user || device?.name || "Scooter")}</div><div class="sub">${esc(late ? `${late} ${this.t("todo")}` : this.t("fine"))}</div></div>
        ${battery != null ? `<span class="pill">${icon(battery <= 20 ? "battery-alert" : "battery")}${this.fmt(battery)} %</span>` : ""}</div>
        <button class="big" data-more="${esc(this.id("number.set_odometer") || this.id("sensor.odometer"))}">${this.fmt(km)} <small>km</small></button></div>
      <div class="in"><div class="tiles">${this.tile("calendar-month", `${this.fmt(this.num("sensor.month_distance"))} km`, this.t("month"), "sensor.month_distance")}
          ${this.num("sensor.daily_average") != null ? this.tile("map-marker-distance", `${this.fmt(this.num("sensor.daily_average"), 1)} km`, this.t("avg"), "sensor.daily_average") : ""}
          ${this.tile("cash", money(this.num("sensor.year_cost") || 0), this.t("cost"), "sensor.year_cost")}</div>${this._where()}
        <div class="h"><span>${esc(this.t("dues"))}</span></div>${dues.map((s) => this._due(s)).join("") || `<div class="soft">${esc(this.t("none"))}</div>`}
        <div class="h"><span>${esc(this.t("log"))}</span></div>
        <div class="form"><input type="text" id="quoi" maxlength="200" placeholder="${esc(this.t("what"))}" aria-label="${esc(this.t("what"))}"><input type="text" inputmode="decimal" id="cout" placeholder="${esc(this.t("price"))}" aria-label="${esc(this.t("price"))}">${this.btn("add", "plus", this.t("add"), "main")}</div>
        <div class="list">${log.slice(0, 5).map((l) => `<div class="item"><span class="ic">${icon(KINDS[l.kind] || KINDS.other)}</span><span><b>${esc(l.text)}</b><small>${esc(this.day(l.date + "T12:00"))} · ${this.fmt(l.km)} km</small></span>${l.cost ? `<span class="end">${esc(money(l.cost))}</span>` : ""}</div>`).join("")}</div></div>`;
  }

  _due(s) {
    const a = s.attributes, name = a.name || a.friendly_name, glyph = GLYPHS.find(([re]) => re.test(name))?.[1] || "calendar-clock";
    const part = (n, unit) => (n == null ? null : n < 0 ? `${this.t("late")} ${this.fmt(-n)}\u00a0${unit}` : `${this.t("left")} ${this.fmt(n)}\u00a0${unit}`);
    const text = [part(a.remaining_km, "km"), part(a.remaining_days, this.t("days"))].filter(Boolean).map(esc).join("<br>");
    const date = a.expected_date && a.remaining_km > 0 ? new Date(a.expected_date + "T12:00").toLocaleDateString(this.fr ? "fr-FR" : "en-GB", { day: "numeric", month: "short", year: "2-digit" }) : null;
    const button = this._button(s.entity_id);
    return `<div class="due ${esc(s.state)}"><span class="ic">${icon(glyph)}</span><button data-more="${esc(s.entity_id)}"><b>${esc(name)}</b><small>${text}${date ? `<br>${esc(this.t("around"))} ${esc(date)}` : ""}</small></button>
      ${button ? this.btn("done", this._confirm === button ? "" : "check", this.t(this._confirm === button ? "sure" : "done"), "", button) : ""}${this.bar(a.wear, s.state === "soon" ? "warn" : "")}</div>`;
  }

  /* Le bouton « Fait » porte le même nom d'échéance que son capteur. */
  _button(id) {
    const { name } = this._hass.states[id].attributes;
    return this._all.find((e) => e.translation_key === "done" && this._hass.states[e.entity_id]?.attributes.name === name)?.entity_id;
  }

  act(what, arg) {
    if (what === "done" && this.confirm(arg)) this.call("button", "press", {}, { entity_id: arg });
    if (what !== "add") return;
    const text = this.shadowRoot.getElementById("quoi"), cost = this.shadowRoot.getElementById("cout");
    if (!text.value.trim()) return text.focus();
    const price = parseFloat(cost.value.replace(",", ".").replace(/[^\d.]/g, "")) || 0;
    const kind = /recharge|essence|plein|charg|fuel/i.test(text.value) ? "energy" : /casque|gant|blouson|helmet/i.test(text.value) ? "gear" : /pneu|frein|r[ée]par|pi[èe]ce|tyre/i.test(text.value) ? "repair" : "other";
    this.call("carnet_deux_roues", "add_note", { device_id: this._device, text: text.value.trim(), cost: price, kind });
    text.value = cost.value = "";
  }
}
register("carnet-deux-roues-card", CarnetCard, "Carnet deux-roues", "Kilomètres, échéances d'entretien et dépenses.", "carnet-deux-roues");
})();
