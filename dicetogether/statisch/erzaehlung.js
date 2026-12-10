// Erzählung mit KI-Spielleitung: Verlauf, Eingabe der Spieler, Proben-Knöpfe, Kampagnen-Gedächtnis.
// Nutzt $, zustand, melden und wuerfeln aus tisch.js. Der Server liefert alles fertig: Reihenfolge, Anzeigetext,
// abgehakte Proben – hier wird nur gezeichnet.
"use strict";

const erz = { eintraege: [], status: "bereit", modell: "", einst: {}, runde: null, entwurfGeaendert: false,
  bearbeiten: null }; // bearbeiten: {id, text} – Korrektur einer KI-Antwort, überlebt das Neuzeichnen
const beschaeftigt = () => erz.status !== "bereit";
const fertigeAntwort = (e) => e.rolle === "spielleitung" && !e.schreibt;
// Proben würfelt man nur zur jüngsten Antwort (der Server hakt auch nur dort ab)
const juengsteAntwort = () => erz.eintraege.findLast(fertigeAntwort)?.id;
// „neu erzählen“ nur, solange die letzte Antwort ganz unten steht
const neuMoeglich = () => { const e = erz.eintraege.at(-1); return Boolean(e && fertigeAntwort(e)); };

// ---------------------------------------------------------------- Aufbau (einmal)

// Haken für eine Tisch-Einstellung der Spielleitung; schlägt das Speichern fehl, springt er zurück
const einstellungSchalter = (feld) => (e) => api("PUT", "/api/einstellungen", { [feld]: e.target.checked })
  .catch((err) => { e.target.checked = !e.target.checked; fehlerMelden(err); });

// Schnellknöpfe der Regie: fügen eine (eigene) Anweisung ins Feld ein – danach frei änderbar
const REGIE_IDEEN = [
  ["⚡ Wendung", "Bau eine überraschende Wendung ein, die zu den bisherigen Fakten passt."],
  ["🔥 Tempo", "Zieh das Tempo an: Zeitdruck, Action, eine akute Gefahr."],
  ["🌧 Ruhe", "Gönn der Gruppe eine ruhige Szene: Atmosphäre, Gespräche, Zeit zum Planen."],
  ["🧑‍🎤 Neue Figur", "Lass eine neue, einprägsame Nebenfigur mit eigenem Ziel auftreten."],
  ["🔫 Kampf", "Lass Gegner auftauchen – ein Kampf beginnt."],
  ["💰 Belohnung", "Gib den Figuren eine Belohnung oder einen wichtigen Hinweis für ihren Einsatz."],
  ["🧵 Alter Faden", "Lass einen offenen Faden aus den Fakten wieder auftauchen."],
  ["🎬 Szenenwechsel", "Bring die Geschichte an einen neuen Ort und markiere den Szenenwechsel."],
  ["🙋 Stille Figur", "Gib der Figur, die zuletzt am wenigsten zu tun hatte, einen eigenen Moment."],
];

const mitDiktat = (feld, ziel) => el("div", { class: "mit-diktat" }, feld, diktatKnopf(ziel));

function erzaehlungBauen() {
  const feldText = (beschriftung, id, zeilen, platzhalter) => el("label", { class: "feld" },
    el("span", { text: beschriftung }), el("textarea", { id, rows: zeilen, placeholder: platzhalter, maxlength: 6000 }));
  $("#erzaehlung").replaceChildren(
    el("div", { class: "erz-kopf" },
      el("span", { class: "sl-status", id: "sl-status" }),
      el("button", { class: "knopf nur-sl", id: "sl-weiter", text: "▶ Spielleitung erzählen lassen",
        onclick: () => spielleitung({}) }),
      el("button", { class: "mini leise nur-sl", id: "sl-neu", text: "↻ neu erzählen",
        title: "Letzte Antwort der Spielleitung verwerfen und neu schreiben lassen", onclick: () => spielleitung({ neu: true }) }),
      el("button", { class: "mini leise nur-sl", id: "sl-stopp", text: "■ abbrechen", hidden: true,
        onclick: () => api("DELETE", "/api/spielleitung").catch(fehlerMelden) }),
      el("button", { class: "mini nur-sl", id: "sitzung-ende", text: "🏁 Sitzung beenden (EP)", type: "button",
        title: "Rückblick + EP-Vorschlag der KI – Sie prüfen und buchen", onclick: () => sitzungBeenden() }),
      el("span", { class: "erz-ton" },
        el("label", { class: "feld haken nur-sl", title: "Die Spielleitung spricht – bei allen, die „hier vorlesen“ anhaben" },
          el("input", { type: "checkbox", id: "stimme-an", onchange: einstellungSchalter("stimme") }),
          el("span", { text: "🗣 Stimme" })),
        el("label", { class: "feld haken", title: "Die Stimme der Spielleitung auch in diesem Browser abspielen" },
          el("input", { type: "checkbox", id: "hier-vorlesen", onchange: (e) => {
            vorlesen.an = e.target.checked;
            localStorage.setItem("dicetogether-vorlesen", e.target.checked ? "1" : "0");
            if (!e.target.checked) vorlesen.stopp();
          } }),
          el("span", { text: "🔊 hier vorlesen" })),
        el("label", { class: "feld haken nur-sl", id: "bilder-schalter", title: "Bei jedem Szenenwechsel ein Stimmungsbild erzeugen (ComfyUI/Flux, ~1 Minute)" },
          el("input", { type: "checkbox", id: "bilder-an", onchange: einstellungSchalter("bilder") }),
          el("span", { text: "🖼 Bilder" })),
        el("button", { class: "mini leise nur-sl", id: "bild-neu", text: "neues Bild", title: "Bild zur aktuellen Szene erzeugen",
          onclick: () => api("POST", "/api/szenenbild").catch(fehlerMelden) }))),
    el("figure", { class: "szenenbild", id: "szenenbild", hidden: true, title: "Klicken zum Vergrößern",
      onclick: (e) => e.currentTarget.classList.toggle("gross") },
      el("img", { id: "szenenbild-img", alt: "" }), el("figcaption", { id: "szenenbild-titel" })),
    el("details", { class: "kasten kampagne nur-sl", id: "kampagne" },
      el("summary", { text: "Kampagnen-Gedächtnis" }),
      el("p", { class: "klein", text: "Das bekommt die KI bei jeder Antwort mit. Die Zusammenfassung schreibt sie selbst fort, sobald der Verlauf lang wird – du kannst alles korrigieren." }),
      el("label", { class: "feld" }, el("span", { text: "Name der Kampagne (für die Galerie)" }),
        el("input", { id: "k-name", maxlength: 80, placeholder: "z. B. „Night City“" })),
      feldText("Welt & Kampagne", "k-hintergrund", 4, "z. B. „Neo-Hamburg 2091, Konzerne regieren, die Gruppe sind Runner im Hafenviertel. Ton: düster, aber mit Humor. Auftraggeberin: Fixerin Mama Vargas.“"),
      feldText("Was bisher geschah", "k-zusammenfassung", 5, "wird automatisch gefüllt"),
      feldText("Wichtige Fakten (eine pro Zeile)", "k-fakten", 5, "Nebenfiguren, Orte, Abmachungen …"),
      el("div", { class: "feld" },
        el("span", { text: "🧠 Langzeitgedächtnis – notiert die KI selbst; bei jeder Antwort bekommt sie nur, was zur Lage passt" }),
        el("p", { class: "klein" }, el("span", { id: "k-gedaechtnis", text: "noch leer" }), " ",
          el("button", { class: "mini", type: "button", text: "📖 im Wiki ansehen und bearbeiten", onclick: () => ansichtWechseln("wiki") }))),
      el("div", { class: "aktionen" },
        el("button", { class: "knopf", text: "Gedächtnis speichern", onclick: kampagneSpeichern }),
        el("button", { class: "knopf leise gefahr", text: "Verlauf leeren", onclick: verlaufLeeren }),
        el("button", { class: "knopf leise gefahr", text: "🏁 Abenteuer beenden …", onclick: abenteuerBeenden,
          title: "Ins Archiv legen oder komplett löschen – danach beginnt ein neues Abenteuer" }))),
    el("details", { class: "kasten regie nur-sl", id: "regie" },
      el("summary", { text: "🎬 Regie – die Geschichte lenken" }),
      el("div", { class: "regie-schalter" },
        el("label", { class: "feld haken", title: "Die KI erzählt erst weiter, wenn alle verbundenen Spieler „Zug beenden“ gedrückt haben – oder wenn du „Weiter“ sagst" },
          el("input", { type: "checkbox", id: "runde-an", onchange: einstellungSchalter("runde") }),
          el("span", { text: "👥 Gruppenrunde: KI wartet, bis alle ihren Zug bestätigt haben" })),
        el("label", { class: "feld haken", title: "Jede Antwort der KI kommt erst zu dir: senden, ändern, neu schreiben lassen oder verwerfen" },
          el("input", { type: "checkbox", id: "freigabe-an", onchange: einstellungSchalter("freigabe") }),
          el("span", { text: "✋ Antworten der KI erst mir zeigen" }))),
      el("label", { class: "feld" }, el("span", { text: "Anweisung für die nächste Antwort – geheim, die Spieler sehen sie nicht" }),
        mitDiktat(el("textarea", { id: "regie-text", rows: 3, maxlength: 1000,
          placeholder: "z. B. „Mama Vargas hat die Gruppe verraten – ihre Leute warten im Lagerhaus.“" }), "#regie-text")),
      el("div", { class: "regie-ideen" }, REGIE_IDEEN.map(([titel, text]) =>
        el("button", { class: "mini", text: titel, title: text, onclick: () => einfuegen($("#regie-text"), text) }))),
      el("p", { class: "klein regie-wartet", id: "regie-wartet", hidden: true, text: "⏳ Gespeichert – fließt in die nächste Antwort ein, danach ist das Feld wieder leer." }),
      el("div", { class: "aktionen" },
        el("button", { class: "knopf", text: "Anweisung speichern", onclick: () => regieSpeichern(false) }),
        el("button", { class: "knopf", text: "▶ Jetzt so erzählen lassen", onclick: () => regieSpeichern(true) })),
      el("label", { class: "feld" }, el("span", { text: "Geheimer Plan – gilt dauerhaft: wohin die Geschichte soll, wer wirklich dahintersteckt, kommende Wendungen" }),
        mitDiktat(el("textarea", { id: "k-plan", rows: 4, maxlength: 4000,
          placeholder: "z. B. „Hinter den Morden steckt Arasaka-Managerin Yuki Tanaka. Die Gruppe soll es erst im dritten Abend herausfinden.“" }), "#k-plan")),
      el("div", { class: "aktionen" }, el("button", { class: "knopf", text: "Plan speichern", onclick: planSpeichern })),
      el("p", { class: "klein", text: "Tipp: Mit ✎ an einer Antwort der KI korrigierst du sie nachträglich – für alle." })),
    el("ol", { class: "erz-verlauf", id: "erz-verlauf" }),
    el("section", { class: "entwurf nur-sl", id: "entwurf", hidden: true },
      el("div", { class: "wer", text: "✋ Entwurf der KI – nur du siehst ihn" }),
      el("textarea", { id: "entwurf-text", rows: 9, maxlength: 8000, oninput: () => { erz.entwurfGeaendert = true; } }),
      el("p", { class: "klein", text: "Zeilen in [eckigen Klammern] sind Steuerzeilen (Proben, Gegenstände, Kampf, Szene …) – du kannst sie ändern oder löschen." }),
      el("div", { class: "aktionen" },
        el("button", { class: "knopf", id: "entwurf-senden", text: "✓ So senden", onclick: () => entwurfEntscheiden("senden") }),
        el("button", { class: "knopf leise", id: "entwurf-neu", text: "↻ Neu schreiben", title: "Tipp: vorher unter Regie eine Anweisung eintragen",
          onclick: () => entwurfEntscheiden("neu") }),
        el("button", { class: "knopf leise gefahr", id: "entwurf-weg", text: "✕ Verwerfen", onclick: () => entwurfEntscheiden("verwerfen") }))),
    el("div", { class: "sitzung-pause", id: "sitzung", hidden: true }),
    el("div", { class: "runde", id: "runde", hidden: true },
      el("span", { class: "runde-titel", text: "👥 Runde" }),
      el("span", { class: "runde-wer", id: "runde-wer" }),
      el("button", { class: "knopf nur-sl", id: "runde-weiter", text: "▶ Weiter – nicht warten", onclick: () => spielleitung({ zug_ende: true }) })),
    el("form", { class: "erz-eingabe", id: "erz-eingabe", onsubmit: senden },
      el("select", { id: "erz-als", "aria-label": "Wer spricht?", onchange: (e) => { e.target.dataset.manuell = "1"; } }),
      el("textarea", { id: "erz-text", rows: 3, maxlength: 2000, placeholder: "Was tust du? (Strg+Enter sendet)",
        onkeydown: (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) senden(e); } }),
      el("div", { class: "erz-aktionen" },
        diktatKnopf("#erz-text"),
        el("label", { class: "feld haken", id: "erz-sofort-schalter" }, el("input", { type: "checkbox", id: "erz-sofort",
          onchange: (e) => localStorage.setItem("dicetogether-sofort", e.target.checked ? "1" : "0") }),
        el("span", { text: "Spielleitung antwortet sofort" })),
        el("button", { type: "submit", class: "knopf voll", text: "Senden" }))),
  );
  $("#erz-sofort").checked = localStorage.getItem("dicetogether-sofort") !== "0";
  vorlesen.an = $("#hier-vorlesen").checked = localStorage.getItem("dicetogether-vorlesen") === "1";
}

function einstellungenZeigen(e) {
  erz.einst = e;
  $("#runde-an").checked = e.runde;
  $("#freigabe-an").checked = e.freigabe;
  // in der Gruppenrunde antwortet die KI auf „fertig“ – der Haken „sofort“ gilt dann nur für die Spielleitung
  $("#erz-sofort-schalter").hidden = e.runde && !istSl();
  document.querySelectorAll(".diktat").forEach((k) => { k.hidden = !e.diktat_verfuegbar; });
  $("#stimme-an").checked = e.stimme;
  $("#stimme-an").closest("label").hidden = $("#hier-vorlesen").closest("label").hidden = !e.stimme_verfuegbar;
  $("#hier-vorlesen").disabled = !e.stimme;
  $("#bilder-an").checked = e.bilder;
  $("#bilder-schalter").hidden = $("#bild-neu").hidden = !e.bilder_verfuegbar;
}

function szenenbildZeigen(b) {
  if (!b) { $("#szenenbild").hidden = true; return; }
  $("#szenenbild-img").src = b.url;
  $("#szenenbild-img").title = b.prompt || "";
  $("#szenenbild-titel").textContent = b.titel || "";
  $("#szenenbild").hidden = false;
}

function bildStatus(laeuft) {
  $("#bild-neu").disabled = laeuft;
  $("#bild-neu").textContent = laeuft ? "Bild entsteht …" : "neues Bild";
}

function ansichtWechseln(ansicht) {
  $("#bogen").hidden = ansicht !== "bogen";
  $("#erzaehlung").hidden = ansicht !== "erzaehlung";
  $("#galerie").hidden = ansicht !== "galerie";
  $("#archiv").hidden = ansicht !== "archiv";
  $("#wiki").hidden = ansicht !== "wiki";
  document.querySelectorAll("#ansicht button").forEach((b) => b.classList.toggle("aktiv", b.dataset.ansicht === ansicht));
  localStorage.setItem("dicetogether-ansicht", ansicht);
  if (ansicht === "erzaehlung") nachUnten(true);
  if (ansicht === "galerie" && !gal.daten) galerieAuffrischen();
  if (ansicht === "archiv" && !arch.liste) archivAuffrischen();
  if (ansicht === "wiki") wikiZeichnen();
  figurAnsichtenZeichnen();  // im Erzählung-Reiter: „Meine Figur“ statt Charakterliste (figur.js)
}

// ---------------------------------------------------------------- Aktionen

// Spieler in der Gruppenrunde: Text löst nichts aus (der Server wartet auf „fertig“), verlangte Proben aber schon
const sofort = () => $("#erz-sofort").checked || (erz.einst.runde && !istSl());

async function senden(e) {
  e.preventDefault();
  const text = $("#erz-text").value.trim();
  if (!text) return;
  try {
    await api("POST", "/api/erzaehlung", { charakter_id: $("#erz-als").value || null, text, antworten: sofort() });
    $("#erz-text").value = "";
  } catch (err) {
    melden(err.message, true);
  }
}

// {} = weitererzählen, {neu: true} = letzte Antwort neu schreiben
const spielleitung = (optionen) => api("POST", "/api/spielleitung", optionen).catch(fehlerMelden);

// gespeicherte Felder nehmen die nächste Fassung des Servers an (bereinigt: Fakten ohne Leerzeilen, gekürzt …) –
// sonst gälten sie für immer als „von Hand geändert“ und nähmen keine späteren Änderungen der KI mehr an
function serverFassungAnnehmen(...ids) {
  for (const id of ids) delete kampagneStand[id];
}

function kampagneSpeichern() {
  serverFassungAnnehmen("k-name", "k-hintergrund", "k-zusammenfassung", "k-fakten");
  api("PUT", "/api/kampagne", {
    name: $("#k-name").value,
    hintergrund: $("#k-hintergrund").value,
    zusammenfassung: $("#k-zusammenfassung").value,
    fakten: $("#k-fakten").value.split("\n"),
  }).then(() => melden("Gedächtnis gespeichert")).catch(fehlerMelden);
}

function regieSpeichern(jetzt) {
  serverFassungAnnehmen("regie-text");
  api("PUT", "/api/kampagne", { regie: $("#regie-text").value })
    .then(() => (jetzt ? api("POST", "/api/spielleitung", {}) : melden("Anweisung gespeichert – gilt für die nächste Antwort")))
    .catch(fehlerMelden);
}

function planSpeichern() {
  serverFassungAnnehmen("k-plan");
  api("PUT", "/api/kampagne", { plan: $("#k-plan").value }).then(() => melden("Geheimer Plan gespeichert")).catch(fehlerMelden);
}

// ---------------------------------------------------------------- Freigabe-Modus: Entwurf der KI (nur Spielleitung)

function entwurfZeigen(e) {
  const box = $("#entwurf");
  if (!e) { box.hidden = true; erz.entwurfGeaendert = false; return; }
  const feld = $("#entwurf-text");
  const neu = box.hidden;
  box.hidden = false;
  feld.readOnly = !e.fertig; // solange die KI schreibt, nur mitlesen
  if (!erz.entwurfGeaendert) feld.value = e.roh;
  ["#entwurf-senden", "#entwurf-neu", "#entwurf-weg"].forEach((s) => { $(s).disabled = !e.fertig; });
  if (neu) box.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function entwurfEntscheiden(aktion) {
  api("POST", "/api/spielleitung/entwurf", { aktion, roh: aktion === "senden" ? $("#entwurf-text").value : undefined })
    .catch(fehlerMelden);
}

// ---------------------------------------------------------------- Gruppenrunde

function rundeZeigen(r) {
  erz.runde = r;
  $("#runde").hidden = !r?.an;
  if (!r?.an) return;
  $("#runde-wer").replaceChildren(...(r.dabei.length
    ? r.dabei.map((d) => el("span", { class: `runde-person ${d.fertig ? "fertig" : ""}`, text: `${d.fertig ? "✓" : "…"} ${d.name}` }))
    : [el("span", { class: "klein", text: "noch keine Spieler mit Figur verbunden" })]));
  $("#runde-weiter").disabled = beschaeftigt();  // Spieler beenden ihren Zug im Kasten „Meine Figur“ (figur.js)
}

function rundeUmschalten() {
  const ich = erz.runde?.dabei.find((d) => d.id === zustand.ich?.id);
  api("POST", "/api/runde", { fertig: !ich?.fertig }).catch(fehlerMelden);
}

// ---------------------------------------------------------------- Antworten der KI korrigieren (nur Spielleitung)

function antwortBearbeiten(e) {
  erz.bearbeiten = { id: e.id, text: e.text };
  eintragNeuZeichnen(e.id);
  eintragDom(e.id)?.querySelector("textarea")?.focus();
}

function bearbeitenBeenden(id) {
  erz.bearbeiten = null;
  eintragNeuZeichnen(id);
}

function eintragNeuZeichnen(id) {
  const e = erz.eintraege.find((x) => x.id === id);
  if (e) eintragDom(id)?.replaceWith(eintragElement(e));
}

// Eingabefeld für die Korrektur – der Text steht in erz.bearbeiten, falls der Eintrag zwischendurch neu gezeichnet wird
function korrekturElement(e) {
  const feld = el("textarea", { rows: Math.min(16, 3 + Math.ceil(erz.bearbeiten.text.length / 80)), maxlength: 8000,
    oninput: (ev) => { erz.bearbeiten.text = ev.target.value; } });
  feld.value = erz.bearbeiten.text;
  return el("li", { class: "erz sl", "data-id": e.id },
    el("div", { class: "wer", text: "Spielleitung – korrigieren (für alle sichtbar)" }), feld,
    el("div", { class: "aktionen" },
      el("button", { class: "knopf", text: "Speichern", onclick: () => api("PUT", `/api/erzaehlung/${e.id}`, { text: feld.value })
        .then(() => { bearbeitenBeenden(e.id); melden("Antwort korrigiert"); }).catch(fehlerMelden) }),
      el("button", { class: "knopf leise", text: "Abbrechen", onclick: () => bearbeitenBeenden(e.id) })));
}

// ---------------------------------------------------------------- Diktat: Mikrofon → Text (umgeschrieben auf dem Server)

const diktat = { aufnahme: null, knopf: null, zeit: null };

function diktatKnopf(ziel) {
  const knopf = el("button", { type: "button", class: "mini diktat", text: "🎤", hidden: true,
    title: "Diktieren: klicken, sprechen, noch einmal klicken – der Text landet im Feld",
    onclick: () => diktatUmschalten(knopf, $(ziel)) });
  return knopf;
}

// Text ans Feld anhängen (mit Leerzeichen dazwischen)
function einfuegen(feld, text) {
  feld.value = feld.value && !/\s$/.test(feld.value) ? `${feld.value} ${text}` : feld.value + text;
  feld.dispatchEvent(new Event("input"));
  feld.focus();
}

async function diktatUmschalten(knopf, ziel) {
  if (diktat.aufnahme) {
    if (diktat.knopf === knopf) diktat.aufnahme.stop();
    else melden("Es läuft schon eine Aufnahme – erst dort mit ⏹ beenden.", true);
    return;
  }
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
    return melden(window.isSecureContext ? "Dieser Browser kann nicht aufnehmen." : "Diktat braucht eine sichere Verbindung (https://) – über die normale Adresse sperrt der Browser das Mikrofon.", true);
  }
  let strom;
  try { strom = await navigator.mediaDevices.getUserMedia({ audio: true }); } catch { return melden("Kein Zugriff aufs Mikrofon – bitte im Browser erlauben.", true); }
  const typ = ["audio/webm;codecs=opus", "audio/ogg;codecs=opus", "audio/mp4"].find((t) => MediaRecorder.isTypeSupported(t));
  let aufnahme;
  try {
    aufnahme = new MediaRecorder(strom, typ ? { mimeType: typ } : {});
  } catch {
    strom.getTracks().forEach((t) => t.stop());
    return melden("Aufnahme ließ sich nicht starten – ist das Mikrofon in einer anderen App belegt?", true);
  }
  const teile = [];
  aufnahme.ondataavailable = (e) => { if (e.data.size) teile.push(e.data); };
  aufnahme.onstop = async () => {
    strom.getTracks().forEach((t) => t.stop());
    clearTimeout(diktat.zeit);
    diktat.aufnahme = diktat.knopf = null;
    knopf.classList.remove("nimmt");
    knopf.textContent = "⏳";
    knopf.disabled = true;
    try {
      const blob = new Blob(teile, { type: aufnahme.mimeType || "audio/webm" });
      const d = await api("POST", "/api/diktat", blob);
      if (d.text) einfuegen(ziel, d.text);
      else melden("Nichts verstanden – bitte noch einmal.", true);
    } catch (err) {
      fehlerMelden(err);
    } finally {
      knopf.textContent = "🎤";
      knopf.disabled = false;
    }
  };
  try {
    aufnahme.start();
  } catch {
    strom.getTracks().forEach((t) => t.stop());
    return melden("Aufnahme ließ sich nicht starten – ist das Mikrofon in einer anderen App belegt?", true);
  }
  diktat.aufnahme = aufnahme;
  diktat.knopf = knopf;
  knopf.classList.add("nimmt");
  knopf.textContent = "⏹";
  diktat.zeit = setTimeout(() => aufnahme.state === "recording" && aufnahme.stop(), 120000); // höchstens 2 Minuten
}

function verlaufLeeren() {
  if (confirm("Erzähl-Verlauf für alle leeren? Zusammenfassung, Fakten und das Protokoll bleiben erhalten.")) {
    api("DELETE", "/api/erzaehlung").catch(fehlerMelden);
  }
}

// ---------------------------------------------------------------- Proben-Knöpfe (abgehakt wird auf dem Server)

const fertigkeitName = (k) => zustand.regeln.fertigkeiten.find(([f]) => f === k)?.[1];
const rettungName = (k) => zustand.regeln.rettungswuerfe.find(([r]) => r === k)?.[1];

function probeKnopf(p, aktuell) {
  const name = p.charakter_name || "?";
  const bekannt = p.art === "probe" ? Boolean(p.fertigkeit) : Boolean(p.rettung);
  const text = p.art === "probe"
    ? `🎲 ${name}: ${bekannt ? fertigkeitName(p.fertigkeit) : p.fertigkeit_text} gegen ${p.ziel}`
    : `🛡 ${name}: Rettungswurf ${bekannt ? rettungName(p.rettung) : "?"}`;
  // gewürfelt wird für die genannte Figur – oder, wenn die Probe keine nennt, für die links gewählte eigene
  const figur = p.charakter_id ? zustand.charaktere.get(p.charakter_id) : null;
  const meine = figur ? darf(figur) : !istSl();  // ohne genannte Figur: die links gewählte eigene (beim Klick geprüft)
  return el("button", {
    class: `mini probe ${p.erledigt ? "erledigt" : ""}`, text: p.erledigt ? `${text} ✓` : text,
    disabled: !bekannt || Boolean(p.erledigt) || !aktuell || !meine,
    title: !aktuell ? "Gehört zu einer älteren Antwort" : !meine ? `Würfelt ${figur ? zustand.konten.get(figur.besitzer) || "ihr Spieler" : "ein Spieler"}`
      : bekannt ? "Jetzt würfeln" : "Unbekannte Fertigkeit – bitte rechts von Hand würfeln",
    onclick: () => {
      const cid = p.charakter_id || eigeneAuswahl();
      if (!cid) return melden("Erst links eine deiner Figuren wählen.", true);
      // weiter: sind damit alle Proben dieser Antwort gewürfelt, erzählt die Spielleitung von selbst weiter
      wuerfeln(p.art === "probe"
        ? { art: "probe", charakter_id: cid, fertigkeit: p.fertigkeit, attribut: "", ziel: p.ziel, bonus: 0, weiter: sofort() }
        : { art: "rettung", charakter_id: cid, rettung: p.rettung, bonus: 0, weiter: sofort() });
    },
  });
}

// Verlangte Proben gut sichtbar unter der Antwort – offen: leuchtender Kasten mit großem Knopf
function probenKasten(e) {
  const aktuell = e.id === juengsteAntwort();
  const offen = aktuell && e.proben.some((p) => !p.erledigt);
  return el("div", { class: `proben ${offen ? "offen" : ""}` },
    offen ? el("div", { class: "proben-kopf", text: "🎲 Die Spielleitung verlangt eine Probe – jetzt würfeln:" }) : null,
    e.proben.map((p) => probeKnopf(p, aktuell)));
}

// Fundstücke unter der Antwort: wer etwas mitnimmt, bekommt es passend einsortiert in den Bogen
function fundKasten(e) {
  const figuren = eigeneFiguren();
  return el("div", { class: "funde" },
    el("div", { class: "funde-kopf", text: "🎒 Gefunden – wer nimmt was mit?" }),
    e.funde.map((f) => el("div", { class: `fund ${f.genommen ? "genommen" : ""}` },
      el("span", { class: "fund-name", text: f.name }),
      f.genommen
        ? el("span", { class: "klein", text: `✓ ${f.genommen}` })
        : figuren.map((c) => el("button", { class: "mini", type: "button", text: figuren.length > 1 ? `→ ${c.name || "Ohne Namen"}` : "Mitnehmen",
          onclick: (ev) => fundNehmen(ev.currentTarget, f.id, c.id) })))));
}

async function fundNehmen(knopf, fid, cid) {
  knopf.closest(".fund").querySelectorAll("button").forEach((b) => { b.disabled = true; });
  try {
    melden((await api("POST", `/api/fund/${fid}`, { charakter_id: cid })).text);
  } catch (err) {
    knopf.closest(".fund").querySelectorAll("button").forEach((b) => { b.disabled = false; });
    melden(err.message, true);
  }
}

// ---------------------------------------------------------------- Anzeige

function eintragElement(e) {
  if (e.rolle === "wurf") {
    const w = e.wurf;
    const marke = wurfErgebnisText(w);
    return el("li", { class: `erz wurfzeile ${wurfKlasse(w)}`, "data-id": e.id },
      `🎲 ${e.name} – ${w.titel}: `, el("b", { text: w.summe }),
      w.ziel != null ? ` gegen ${w.ziel}` : "", marke ? ` → ${marke}` : "");
  }
  if (e.rolle === "spielleitung") {
    if (erz.bearbeiten?.id === e.id && !e.schreibt) return korrekturElement(e);
    return el("li", { class: `erz sl ${e.schreibt ? "schreibt" : ""}`, "data-id": e.id },
      el("div", { class: "wer" }, "Spielleitung",
        !e.schreibt && istSl() ? el("button", { class: "mini leise bearbeiten", text: "✎", title: "Antwort korrigieren (für alle)",
          onclick: () => antwortBearbeiten(e) }) : null),
      absaetze(e.text || "…"),
      e.proben?.length ? probenKasten(e) : null,
      e.funde?.length ? fundKasten(e) : null);
  }
  return el("li", { class: `erz spieler ${e.name === "Tisch" ? "tisch" : ""} ${e.rueckblick ? "rueckblick" : ""}`, "data-id": e.id },
    el("div", { class: "wer", text: e.name }), absaetze(e.text));
}

function nachUnten(immer = false) {
  const v = $("#erz-verlauf");
  if (immer || v.scrollHeight - v.scrollTop - v.clientHeight < 160) v.scrollTop = v.scrollHeight;
}

function verlaufZeichnen() {
  $("#erz-verlauf").replaceChildren(...(erz.eintraege.length
    ? erz.eintraege.map(eintragElement)
    : [el("li", { class: "hinweis", text: "Noch nichts erzählt. Füll oben das Kampagnen-Gedächtnis aus und lass die Spielleitung beginnen – oder schreibt, was eure Figuren tun." })]));
  nachUnten(true);
}

const eintragDom = (id) => $("#erz-verlauf").querySelector(`[data-id="${CSS.escape(id)}"]`);

// Eintrag ersetzen (gleiche id) oder hinten anfügen
function eintragSetzen(e) {
  const vorherJuengste = juengsteAntwort();
  const i = erz.eintraege.findIndex((x) => x.id === e.id);
  const alt = i >= 0 ? eintragDom(e.id) : null;
  if (i >= 0) erz.eintraege[i] = e;
  else erz.eintraege.push(e);
  if (alt) alt.replaceWith(eintragElement(e));
  else {
    $("#erz-verlauf .hinweis")?.remove();
    $("#erz-verlauf").append(eintragElement(e));
  }
  antwortWechsel(vorherJuengste);
  nachUnten();
}

// Ist eine neue Antwort die jüngste geworden (oder die jüngste weg), Knöpfe der betroffenen neu zeichnen
function antwortWechsel(vorher) {
  const jetzt = juengsteAntwort();
  if (vorher !== jetzt) {
    for (const id of [vorher, jetzt]) if (id) eintragNeuZeichnen(id);
  }
  statusZeigen();
}

function eintragEntfernen(id) {
  const vorherJuengste = juengsteAntwort();
  erz.eintraege = erz.eintraege.filter((e) => e.id !== id);
  eintragDom(id)?.remove();
  antwortWechsel(vorherJuengste);
}

function statusZeigen() {
  const s = $("#sl-status");
  const texte = { bereit: "Spielleitung bereit", schreibt: "Spielleitung schreibt …", "fasst zusammen": "Spielleitung fasst zusammen …",
    "wartet auf Freigabe": istSl() ? "Entwurf wartet auf deine Freigabe ↓" : "Spielleitung überlegt …" };
  s.textContent = `● ${texte[erz.status] || erz.status}`;
  s.className = `sl-status ${beschaeftigt() ? "aktiv" : ""}`;
  s.title = erz.modell ? `Modell: ${erz.modell}` : "";
  $("#sl-weiter").disabled = beschaeftigt();
  $("#sl-neu").disabled = beschaeftigt() || !neuMoeglich();
  $("#sl-stopp").hidden = !["schreibt", "wartet auf Freigabe"].includes(erz.status);
  $("#sl-punkt").classList.toggle("aktiv", beschaeftigt());
  if (erz.runde) rundeZeigen(erz.runde);
}

// Felder nur überschreiben, wenn niemand sie seit dem letzten Serverstand geändert hat – sonst gingen
// ungespeicherte Eingaben verloren, sobald die KI einen neuen Fakt notiert
const kampagneStand = {};
function kampagneZeigen(k) {
  $("#regie-wartet").hidden = !k.regie.trim();
  for (const [id, wert] of [["k-name", k.name], ["k-hintergrund", k.hintergrund], ["k-zusammenfassung", k.zusammenfassung],
    ["k-fakten", k.fakten.join("\n")], ["k-plan", k.plan || ""], ["regie-text", k.regie || ""]]) {
    const feld = $(`#${id}`);
    if (!(id in kampagneStand) || feld.value === kampagneStand[id]) feld.value = wert;
    kampagneStand[id] = wert;
  }
}

// Langzeitgedächtnis: im Kampagnen-Kasten nur, wie viel es ist – lesen und bearbeiten im Wiki (wiki.js)
function gedaechtnisZeigen(eintraege) {
  const offen = eintraege.filter((e) => e.typ === "faden" && e.status === "aktiv").length;
  $("#k-gedaechtnis").textContent = eintraege.length ? `${eintraege.length} Einträge, davon ${offen} offene Fäden` : "noch leer";
  wikiZeigen(eintraege);
}

// „Wer spricht?“ folgt der links gewählten Figur, bis jemand es selbst umstellt
function erzFigurenAktualisieren(sortiert) {
  const als = $("#erz-als");
  const gewaehlt = als.dataset.manuell ? als.value : eigeneAuswahl() || "";
  als.replaceChildren(...sortiert.map((c) => el("option", { value: c.id, text: c.name || "Ohne Namen" })),
    istSl() ? el("option", { value: "", text: "📢 Tisch – offene Anweisung an die KI (alle sehen es)" }) : null);
  if (sortiert.some((c) => c.id === gewaehlt) || (istSl() && gewaehlt === "")) als.value = gewaehlt;
}

// ---------------------------------------------------------------- Live-Nachrichten (aus tisch.js weitergereicht)

function erzaehlungNachricht(n) {
  if (n.typ === "zustand") {
    erz.status = n.spielleitung.status;
    erz.modell = n.spielleitung.modell;
    erz.eintraege = n.kampagne.verlauf;
    einstellungenZeigen(n.einstellungen);
    szenenbildZeigen(n.szenenbild);
    bildStatus(n.szenenbild_laeuft);
    if (n.kampagne.fakten) kampagneZeigen(n.kampagne); // das Gedächtnis bekommt nur die Spielleitung
    if (n.gedaechtnis) gedaechtnisZeigen(n.gedaechtnis);
    erz.runde = n.runde;
    erz.entwurfGeaendert = false;
    entwurfZeigen(n.entwurf);
    verlaufZeichnen();
    statusZeigen();
  } else if (n.typ === "sl_status") {
    erz.status = n.status;
    erz.modell = n.modell;
    statusZeigen();
  } else if (n.typ === "sl_text") {
    eintragSetzen({ id: n.id, rolle: "spielleitung", text: n.text, schreibt: true });
  } else if (n.typ === "sl_nachricht" || n.typ === "erzaehlung") {
    eintragSetzen(n.nachricht);
  } else if (n.typ === "einstellungen") {
    einstellungenZeigen(n.einstellungen);
  } else if (n.typ === "szenenbild") {
    szenenbildZeigen(n.bild);
  } else if (n.typ === "szenenbild_status") {
    bildStatus(n.laeuft);
  } else if (n.typ === "szenenbild_fehler") {
    melden(n.text, true);
  } else if (n.typ === "sl_audio") {
    vorlesen.hinzu(n);
  } else if (n.typ === "sl_audio_stopp") {
    vorlesen.stopp(n.id);
  } else if (n.typ === "sl_proben" || n.typ === "sl_funde") { // Teil-Update einer Antwort (Proben bzw. Funde)
    const { typ, id, ...neu } = n;
    const e = erz.eintraege.find((x) => x.id === id);
    if (e) eintragSetzen({ ...e, ...neu });
  } else if (n.typ === "sl_entfernt") {
    eintragEntfernen(n.id);
  } else if (n.typ === "sl_fehler") {
    melden(n.text, true);
  } else if (n.typ === "erzaehlung_geleert") {
    erz.eintraege = [];
    verlaufZeichnen();
    statusZeigen();
  } else if (n.typ === "kampagne") {
    kampagneZeigen(n.kampagne);
  } else if (n.typ === "gedaechtnis") {
    gedaechtnisZeigen(n.eintraege);
  } else if (n.typ === "runde") {
    rundeZeigen(n.runde);
  } else if (n.typ === "sl_entwurf") {
    entwurfZeigen(n);
  } else if (n.typ === "sl_entwurf_weg") {
    entwurfZeigen(null);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  // läuft vor der ersten Live-Nachricht: tisch.js lädt erst die Regeln, dann verbindet es sich
  erzaehlungBauen();
  document.querySelectorAll("#ansicht button").forEach((b) => b.addEventListener("click", () => ansichtWechseln(b.dataset.ansicht)));
  const gemerkt = localStorage.getItem("dicetogether-ansicht");
  ansichtWechseln(["erzaehlung", "galerie", "archiv", "wiki"].includes(gemerkt) ? gemerkt : "bogen"); // Wiki: tisch.js prüft die Rolle
});
