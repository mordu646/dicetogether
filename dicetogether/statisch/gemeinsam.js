// Gemeinsame Helfer für Dicetogether: Live-Verbindung, DOM-Bau ohne innerHTML, API-Aufrufe.
"use strict";

// Element bauen: el("div", {class: "x", text: "Hallo"}, kind1, kind2) – Text immer als textContent (kein HTML)
function el(tag, attrs = {}, ...kinder) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "text") e.textContent = v;
    else if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k in e && typeof v !== "string") e[k] = v;
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const kind of kinder.flat()) {
    if (kind !== null && kind !== undefined && kind !== false) e.append(kind);
  }
  return e;
}

// Würfel („1W6+2“) in der Schreibweise der Sprache; eintippen darf man beide
const wuerfelText = (s) => String(s).replace(/(\d*)[dDwW](\d+)/g, tr("$1W$2", "$1d$2"));
const zeichen = (n) => (n >= 0 ? `+${n}` : `${n}`);

// Rolle dieses Browser-Tabs bei Spielleitungs-Konten: „sl“ (leiten) oder „spieler“ (mitspielen). Je Tab
// (sessionStorage), damit „Beides“ zwei Tabs sein können; ?modus= in der Adresse (so öffnet „Beides“ den Spieler-Tab)
// gilt vorrangig. Der Server prüft, ob das Konto leiten darf.
const MODUS = "dicetogether-modus";
const ADRESS_MODUS = new URLSearchParams(location.search).get("modus");
if (ADRESS_MODUS === "sl" || ADRESS_MODUS === "spieler") sessionStorage.setItem(MODUS, ADRESS_MODUS);
const tabModus = () => sessionStorage.getItem(MODUS) || "";
// bis 10.12.2026 hießen die gemerkten Einstellungen „spieltisch-…“: einmal unter dem neuen Namen übernehmen
for (const alt of Object.keys(localStorage).filter((k) => k.startsWith("spieltisch-"))) {
  const neu = "dicetogether-" + alt.slice("spieltisch-".length);
  if (localStorage.getItem(neu) === null) localStorage.setItem(neu, localStorage.getItem(alt));
  localStorage.removeItem(alt);
}
// Sprache der Oberfläche („de“/„en“): gehört zum Konto (Server), hier zusätzlich gemerkt für die Anmeldeseite.
// So wird übersetzt (Regeln und Wortliste: UEBERSETZEN.md):
//   im Skript   tr("deutsch", "english")
//   in HTML     <button data-en="english">deutsch</button>, data-en-title/-placeholder/-aria-label für Attribute
//   Servermeldungen übersetzt der Server selbst (meldungen_en.py)
const SPRACHE_MERKEN = "dicetogether-sprache";
let SPRACHE = "de";
try {
  SPRACHE = localStorage.getItem(SPRACHE_MERKEN) || (/^de\b/i.test(navigator.language || "de") ? "de" : "en");
} catch { /* ohne Speicher: Deutsch */ }
const tr = (de, en) => (SPRACHE === "en" ? en : de);
function spracheSetzen(s) {
  SPRACHE = s === "en" ? "en" : "de";
  document.documentElement.lang = SPRACHE;
  try { localStorage.setItem(SPRACHE_MERKEN, SPRACHE); } catch { return false; }
  return true;
}
// Sprache am Tisch wechseln: neu laden, weil viele Texte schon gebaut sind. true = die Seite lädt gleich neu.
// Kann der Browser sich die Sprache nicht merken, wird nicht geladen – sonst liefe das im Kreis.
function spracheWechseln(s) {
  if (s === SPRACHE || !spracheSetzen(s)) return false;
  location.reload();
  return true;
}
const EN_HINWEIS = "English is a work in progress: the story, character creation, sheet, dice and combat are already in English, " // nicht übersetzen
  + "wiki, gallery, archive and the PDF sheet are still German and will follow."; // nicht übersetzen
// Auswahl Deutsch / English (Anmeldung und Tisch); `gewaehlt(s)` bekommt „de“ oder „en“
function spracheWahl(gewaehlt) {
  return el("div", { class: "sprachwahl" },
    el("p", { text: "Sprache wählen · Choose your language" }), // nicht übersetzen
    el("div", { class: "paar" },
      el("button", { type: "button", class: "knopf", text: "🇩🇪 Deutsch", onclick: () => gewaehlt("de") }), // nicht übersetzen
      el("button", { type: "button", class: "knopf", text: "🇬🇧 English", onclick: () => gewaehlt("en") })), // nicht übersetzen
    el("p", { class: "klein", text: `English: ${EN_HINWEIS}` })); // nicht übersetzen
}
// Feste Texte einer Seite auf Englisch umstellen. Zurück auf Deutsch geht nur durch Neuladen.
function seiteUebersetzen() {
  if (SPRACHE !== "en") return;
  document.querySelectorAll("[data-en]").forEach((e) => { e.textContent = e.dataset.en; });
  for (const a of ["title", "placeholder", "aria-label"]) {
    document.querySelectorAll(`[data-en-${a}]`).forEach((e) => e.setAttribute(a, e.getAttribute(`data-en-${a}`)));
  }
}
// Sprache des Kontos speichern (angemeldet)
const spracheSpeichern = (s) => api("PUT", "/api/ich/sprache", { sprache: s }).then(() => spracheSetzen(s));

// Gespeichertes und an alle Gesendetes ist deutsch (Namen in den Bögen, Würfe, Wirkungen) und wird erst beim Anzeigen
// übersetzt. Namen und Satzmuster kommen auf Englisch mit /api/regeln (`englisch`, gebaut in meldungen_en.py).
let TEXTE = null;
function texteSetzen(t) {
  if (!t) return;
  const wort = (o) => new Map(Object.entries(o));
  const zurueck = (o) => new Map(Object.entries(o).map(([de, en]) => [en.toLowerCase(), de]));
  const wortlaut = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  TEXTE = { begriffe: wort(t.begriffe), saetze: new Map(t.muster),
    muster: t.muster.filter(([de]) => de.includes("{}"))
      .map(([de, en]) => [new RegExp(`^${de.split("{}").map(wortlaut).join("(.*?)")}$`, "s"), en]),
    namen: wort(t.namen), einheiten: wort(t.einheiten), cyberware: wort(t.cyberware), wahl: wort(t.wahl),
    namenZurueck: zurueck(t.namen), einheitenZurueck: zurueck(t.einheiten), cyberwareZurueck: zurueck(t.cyberware),
    wahlZurueck: zurueck(t.wahl) };
}
// Satz des Tisches („Kira verliert 5 LP (1/6)“) – wie meldungen_en.py: {0}, {0:t} = Wert übersetzen, {0:l} = Aufzählung, {0:g} = Geld
function satzUebersetzt(text) {
  if (!TEXTE || !text) return text;
  if (TEXTE.saetze.has(text)) return TEXTE.saetze.get(text);
  for (const [muster, en] of TEXTE.muster) {
    const werte = muster.exec(text)?.slice(1);
    if (werte) {
      return en.replace(/\{(\d+)(?::(\w))?\}/g, (_, i, art) => (art === "t" ? uebersetzt(werte[i])
        : art === "l" ? werte[i].split(/, (?![^()]*\))/).map(satzUebersetzt).join(", ")
          : art === "g" ? `$${werte[i].replace(/ \$$/, "").replaceAll(".", ",")}` : werte[i]));
    }
  }
  return /^\d{0,2}[dw]\d{1,3}([+-]\d+)?$/i.test(text) ? wuerfelText(text) : text;
}
const uebersetzt = (text) => TEXTE?.begriffe.get(text) ?? satzUebersetzt(text); // Begriff der Regeln oder Satz
// Name aus dem Regelwerk, auch mit Anzahl: „Traumapflaster (3 Stück)“ ↔ “Trauma Patch (3 pcs)”
const nameTauschen = (name, namen, einheiten, form = (s) => s) => {
  const m = /^(.*) \((\d+) ([^\s)]+)\)$/s.exec(name);
  return namen.get(form(name)) ?? (m ? `${namen.get(form(m[1])) ?? m[1]} (${m[2]} ${einheiten.get(form(m[3])) ?? m[3]})` : name);
};
const nameZeigen = (name) => (TEXTE && name ? nameTauschen(name, TEXTE.namen, TEXTE.einheiten) : name);

// Parameter an eine Adresse hängen (ohne Wert: Adresse unverändert)
const mitParam = (pfad, name, wert) => (wert ? `${pfad}${pfad.includes("?") ? "&" : "?"}${name}=${encodeURIComponent(wert)}` : pfad);
const mitModus = (pfad) => mitParam(pfad, "modus", tabModus());

// `daten`: Objekt (als JSON) oder Blob (z. B. eine Tonaufnahme – mit seinem eigenen Typ)
async function api(methode, pfad, daten) {
  const roh = daten instanceof Blob;
  const kopf = { "X-Sprache": SPRACHE };
  if (tabModus()) kopf["X-Modus"] = tabModus();
  if (daten) kopf["Content-Type"] = roh ? daten.type : "application/json";
  const antwort = await fetch(pfad, {
    method: methode,
    headers: kopf,
    body: daten ? (roh ? daten : JSON.stringify(daten)) : undefined,
  });
  if (antwort.status === 204) return null;
  if (antwort.status === 401 && !location.pathname.startsWith("/anmelden") && !location.pathname.startsWith("/einrichten")) {
    location.href = "/anmelden"; // Sitzung abgelaufen oder Konto geändert
  }
  const json = await antwort.json().catch(() => ({}));
  if (!antwort.ok) throw new Error(json.fehler || tr(`Fehler ${antwort.status}`, `Error ${antwort.status}`));
  return json;
}


// Live-Verbindung mit automatischem Neuaufbau; meldet jede Nachricht an `beiNachricht`.
// Schließt der Server mit 4401 (nicht/nicht mehr angemeldet), ruft sie `beiAbmeldung` statt neu zu verbinden.
function verbinden(beiNachricht, beiStatus = () => {}, beiAbmeldung = () => { location.href = "/anmelden"; }) {
  let ws;
  let warte = 500;
  let ping;
  const oeffnen = () => {
    ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}${mitModus("/live")}`);
    ws.addEventListener("open", () => {
      warte = 500;
      beiStatus(true);
      ping = setInterval(() => ws.readyState === 1 && ws.send("ping"), 25000);
    });
    ws.addEventListener("message", (e) => beiNachricht(JSON.parse(e.data)));
    ws.addEventListener("close", (e) => {
      clearInterval(ping);
      beiStatus(false);
      if (e.code === 4401) return beiAbmeldung();
      setTimeout(oeffnen, warte);
      warte = Math.min(warte * 2, 8000);
    });
  };
  oeffnen();
}

// Wurf als lesbarer Text: „2W6 [3, 5] +1 Schießen = 9“
function wurfZeile(w) {
  const teile = w.zuschlaege.map((z) => `${zeichen(z.wert)} ${uebersetzt(z.name)}`);
  const weg = w.weg?.length ? tr(` (weg: ${w.weg.join(", ")})`, ` (dropped: ${w.weg.join(", ")})`) : "";  // Spezialist/Heiler: schlechtere Würfel fallen weg
  return `[${w.wuerfel.join(", ")}]${weg} ${teile.join(" ")}`.trim();
}

// Freie Würfe benennen die Spieler selbst: dort nur ganze Sätze des Tisches übersetzen, keine einzelnen Begriffe
const wurfTitel = (w) => (w.art === "frei" ? satzUebersetzt(w.titel) : uebersetzt(w.titel));
const schockText = (s) => s.replace("RK", tr("RK", "AC"));

function wurfErgebnisText(w) {
  if (w.erfolg === true) return tr("Erfolg", "Success");
  if (w.erfolg === false) return tr("Fehlschlag", "Failure");
  return "";
}

const wurfKlasse = (w) => (w.erfolg === true ? "ok" : w.erfolg === false ? "nein" : "");

// Schaden/Schock/Trauma eines Angriffs als Textzeilen: daneben zählt nur ein möglicher Schock,
// Schaden und Trauma nur bei Treffer (oder wenn die RK des Ziels nicht angegeben war)
function wurfExtras(w) {
  if (w.erfolg === false) return w.schock ? [`${tr("Schock", "Shock")} ${schockText(w.schock)}`] : [];
  const zeilen = [];
  if (w.schaden) zeilen.push(tr(`Schaden ${w.schaden.summe}`, `Damage ${w.schaden.summe}`) + (w.schock ? ` · ${tr("Schock", "Shock")} ${schockText(w.schock)}` : ""));
  if (w.trauma) zeilen.push(tr(`Trauma-Würfel ${w.trauma.summe}`, `Trauma Die ${w.trauma.summe}`) + (w.trauma.faktor ? ` (×${String(w.trauma.faktor).replace(/^[x×]\s*/i, "")})` : ""));
  if (w.folge) zeilen.push(satzUebersetzt(w.folge)); // z. B. „Ganger verliert 5 LP (1/6)“
  return zeilen;
}

const nachName = (a, b) => a.name.localeCompare(b.name, "de");

// Text in Absätze (Leerzeile = neuer Absatz); der Server liefert ihn schon ohne Steuerzeilen
const absaetze = (text) => text.split(/\n{2,}/).map((t) => el("p", { text: t.trim() }));

// Sprachausgabe der Spielleitung: spielt die vertonten Absätze der Reihe nach ab (der Server schickt sie in
// Reihenfolge). stopp(id) bricht eine verworfene Antwort ab, stopp() alles.
const vorlesen = {
  an: false, schlange: [], audio: null, aktuell: null,
  hinzu(n) {
    if (!this.an) return;
    this.schlange.push(n);
    if (!this.aktuell) this.weiter();
  },
  weiter() {
    this.aktuell = this.schlange.shift() || null;
    if (!this.aktuell) return;
    const audio = new Audio(this.aktuell.url);
    const naechster = () => { if (this.audio === audio) { this.audio = null; this.weiter(); } };
    audio.addEventListener("ended", naechster);
    audio.addEventListener("error", naechster);
    this.audio = audio;
    audio.play().catch(naechster); // z. B. Browser blockiert Ton ohne vorherigen Klick
  },
  stopp(id) {
    this.schlange = id ? this.schlange.filter((x) => x.id !== id) : [];
    if (this.aktuell && (!id || this.aktuell.id === id)) {
      this.audio?.pause();
      this.audio = null;
      this.weiter();
    }
  },
};
