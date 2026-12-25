// Erzählung mit KI-Spielleitung: Verlauf, Eingabe der Spieler, Kampagnen-Gedächtnis.
// Nutzt $, zustand und melden aus tisch.js, probenKasten aus proben.js. Der Server liefert alles fertig: Reihenfolge,
// Anzeigetext, Proben – hier wird nur gezeichnet.
"use strict";

const erz = { eintraege: [], status: "bereit", modell: "", einst: {}, runde: null, entwurfGeaendert: false,
  bearbeiten: null }; // bearbeiten: {id, text} – Korrektur einer KI-Antwort, überlebt das Neuzeichnen
const beschaeftigt = () => erz.status !== "bereit";
const fertigeAntwort = (e) => e.rolle === "spielleitung" && !e.schreibt;
// „neu erzählen“ nur, solange die letzte Antwort ganz unten steht (was die Leitung selbst verlangt hat, zählt nicht)
const neuMoeglich = () => { const e = erz.eintraege.at(-1); return Boolean(e && fertigeAntwort(e) && e.ruf !== "sl"); };

// ---------------------------------------------------------------- Aufbau (einmal)

// Haken für eine Tisch-Einstellung der Spielleitung; schlägt das Speichern fehl, springt er zurück
const einstellungSchalter = (feld) => (e) => api("PUT", "/api/einstellungen", { [feld]: e.target.checked })
  .catch((err) => { e.target.checked = !e.target.checked; fehlerMelden(err); });

// Schnellknöpfe der Regie: fügen eine (eigene) Anweisung ins Feld ein – danach frei änderbar
const REGIE_IDEEN = [
  [tr("⚡ Wendung", "⚡ Twist"), tr("Bau eine überraschende Wendung ein, die zu den bisherigen Fakten passt.", "Add a surprising twist that fits the facts so far.")],
  [tr("🔥 Tempo", "🔥 Pace"), tr("Zieh das Tempo an: Zeitdruck, Action, eine akute Gefahr.", "Pick up the pace: time pressure, action, an immediate threat.")],
  [tr("🌧 Ruhe", "🌧 Calm"), tr("Gönn der Gruppe eine ruhige Szene: Atmosphäre, Gespräche, Zeit zum Planen.", "Give the group a quiet scene: atmosphere, conversations, time to plan.")],
  [tr("🧑‍🎤 Neue Figur", "🧑‍🎤 New character"), tr("Lass eine neue, einprägsame Nebenfigur mit eigenem Ziel auftreten.", "Introduce a new, memorable NPC with a goal of their own.")],
  [tr("🔫 Kampf", "🔫 Combat"), tr("Lass Gegner auftauchen – ein Kampf beginnt.", "Let enemies show up – combat begins.")],
  [tr("💰 Belohnung", "💰 Reward"), tr("Gib den Figuren eine Belohnung oder einen wichtigen Hinweis für ihren Einsatz.", "Give the characters a reward or an important clue for their efforts.")],
  [tr("🧵 Alter Faden", "🧵 Old thread"), tr("Lass einen offenen Faden aus den Fakten wieder auftauchen.", "Bring back an open plot thread from the facts.")],
  [tr("🎬 Szenenwechsel", "🎬 Scene change"), tr("Bring die Geschichte an einen neuen Ort und markiere den Szenenwechsel.", "Take the story to a new place and mark the scene change.")],
  [tr("🙋 Stille Figur", "🙋 Quiet character"), tr("Gib der Figur, die zuletzt am wenigsten zu tun hatte, einen eigenen Moment.", "Give the character who had the least to do lately a moment of their own.")],
];

const mitDiktat = (feld, ziel) => el("div", { class: "mit-diktat" }, feld, diktatKnopf(ziel));

function erzaehlungBauen() {
  const feldText = (beschriftung, id, zeilen, platzhalter) => el("label", { class: "feld" },
    el("span", { text: beschriftung }), el("textarea", { id, rows: zeilen, placeholder: platzhalter, maxlength: 6000 }));
  $("#erzaehlung").replaceChildren(
    el("div", { class: "erz-kopf" },
      el("span", { class: "sl-status", id: "sl-status" }),
      el("button", { class: "knopf nur-sl", id: "sl-weiter", text: tr("▶ Spielleitung erzählen lassen", "▶ Let the AI continue"),
        onclick: () => spielleitung({}) }),
      el("button", { class: "mini leise nur-sl", id: "sl-neu", text: tr("↻ neu erzählen", "↻ retell"),
        title: tr("Letzte Antwort der Spielleitung verwerfen und neu schreiben lassen", "Discard the AI's last reply and have it written again"), onclick: () => spielleitung({ neu: true }) }),
      el("button", { class: "mini leise nur-sl", id: "sl-stopp", text: tr("■ abbrechen", "■ stop"), hidden: true,
        onclick: () => api("DELETE", "/api/spielleitung").catch(fehlerMelden) }),
      el("button", { class: "mini nur-sl", id: "sitzung-ende", text: tr("🏁 Sitzung beenden (EP)", "🏁 End session (XP)"), type: "button",
        title: tr("Rückblick + EP-Vorschlag der KI – Sie prüfen und buchen", "The AI suggests a recap and XP – you check and book them"), onclick: () => sitzungBeenden() }),
      el("span", { class: "erz-ton" },
        el("label", { class: "feld haken nur-sl", title: tr("In dieser Sprache erzählt die KI – für alle am Tisch. Knöpfe und Tisch-Meldungen sieht jeder in seiner eigenen Sprache.", "The AI tells the story in this language – for everyone at the table. Buttons and table messages appear in each person's own language.") },
          el("span", { text: tr("🌐 Erzählt auf", "🌐 Story in") }),
          el("select", { id: "erz-sprache", onchange: (e) => api("PUT", "/api/einstellungen", { sprache: e.target.value })
            .catch((err) => { einstellungenZeigen(erz.einst); fehlerMelden(err); }) },
            el("option", { value: "de", text: "Deutsch" }), // nicht übersetzen
            el("option", { value: "en", text: "English" }))), // nicht übersetzen
        el("label", { class: "feld haken nur-sl", title: tr("Die Spielleitung spricht – bei allen, die „hier vorlesen“ anhaben", "The AI speaks – for everyone who has “read aloud here” switched on") },
          el("input", { type: "checkbox", id: "stimme-an", onchange: einstellungSchalter("stimme") }),
          el("span", { text: tr("🗣 Stimme", "🗣 Voice") })),
        el("label", { class: "feld haken", title: tr("Die Stimme der Spielleitung auch in diesem Browser abspielen", "Play the AI's voice in this browser too") },
          el("input", { type: "checkbox", id: "hier-vorlesen", onchange: (e) => {
            vorlesen.an = e.target.checked;
            localStorage.setItem("dicetogether-vorlesen", e.target.checked ? "1" : "0");
            if (!e.target.checked) vorlesen.stopp();
          } }),
          el("span", { text: tr("🔊 hier vorlesen", "🔊 read aloud here") })),
        el("label", { class: "feld haken nur-sl", id: "bilder-schalter", title: tr("Bei jedem Szenenwechsel ein Stimmungsbild erzeugen (ComfyUI/Flux, ~1 Minute)", "Create a mood picture at every scene change (ComfyUI/Flux, ~1 minute)") },
          el("input", { type: "checkbox", id: "bilder-an", onchange: einstellungSchalter("bilder") }),
          el("span", { text: tr("🖼 Bilder", "🖼 Pictures") })),
        el("button", { class: "mini leise nur-sl", id: "bild-neu", text: tr("neues Bild", "new picture"), title: tr("Bild zur aktuellen Szene erzeugen", "Create a picture of the current scene"),
          onclick: () => api("POST", "/api/szenenbild").catch(fehlerMelden) }))),
    el("figure", { class: "szenenbild", id: "szenenbild", hidden: true, title: tr("Klicken zum Vergrößern", "Click to enlarge"),
      onclick: (e) => e.currentTarget.classList.toggle("gross") },
      el("img", { id: "szenenbild-img", alt: "" }), el("figcaption", { id: "szenenbild-titel" })),
    el("details", { class: "kasten kampagne nur-sl", id: "kampagne" },
      el("summary", { text: tr("Kampagnen-Gedächtnis", "Campaign memory") }),
      el("p", { class: "klein", text: tr("Das bekommt die KI bei jeder Antwort mit. Die Zusammenfassung schreibt sie selbst fort, sobald der Verlauf lang wird – du kannst alles korrigieren.", "The AI gets this with every reply. It keeps the summary up to date by itself once the story gets long – you can correct everything.") }),
      el("label", { class: "feld" }, el("span", { text: tr("Name der Kampagne (für die Galerie)", "Campaign name (for the gallery)") }),
        el("input", { id: "k-name", maxlength: 80, placeholder: tr("z. B. „Night City“", "e.g. “Night City”") })),
      feldText(tr("Welt & Kampagne", "World & campaign"), "k-hintergrund", 4, tr("z. B. „Neo-Hamburg 2091, Konzerne regieren, die Gruppe sind Runner im Hafenviertel. Ton: düster, aber mit Humor. Auftraggeberin: Fixerin Mama Vargas.“", "e.g. “Neo-Hamburg 2091, corps rule, the group are runners in the harbor district. Tone: dark, but with humor. Employer: the fixer Mama Vargas.”")),
      feldText(tr("Was bisher geschah", "The story so far"), "k-zusammenfassung", 5, tr("wird automatisch gefüllt", "filled in automatically")),
      feldText(tr("Wichtige Fakten (eine pro Zeile)", "Important facts (one per line)"), "k-fakten", 5, tr("Nebenfiguren, Orte, Abmachungen …", "NPCs, places, agreements …")),
      el("div", { class: "feld" },
        el("span", { text: tr("🧠 Langzeitgedächtnis – notiert die KI selbst; bei jeder Antwort bekommt sie nur, was zur Lage passt", "🧠 Long-term memory – the AI takes these notes itself; with each reply it only gets what fits the situation") }),
        el("p", { class: "klein" }, el("span", { id: "k-gedaechtnis", text: tr("noch leer", "still empty") }), " ",
          el("button", { class: "mini", type: "button", text: tr("📖 im Wiki ansehen und bearbeiten", "📖 view and edit in the wiki"), onclick: () => ansichtWechseln("wiki") }))),
      el("div", { class: "aktionen" },
        el("button", { class: "knopf", text: tr("Gedächtnis speichern", "Save memory"), onclick: kampagneSpeichern }),
        el("button", { class: "knopf leise gefahr", text: tr("Verlauf leeren", "Clear story"), onclick: verlaufLeeren }),
        el("button", { class: "knopf leise gefahr", text: tr("🏁 Abenteuer beenden …", "🏁 End adventure …"), onclick: abenteuerBeenden,
          title: tr("Ins Archiv legen oder komplett löschen – danach beginnt ein neues Abenteuer", "Move it to the archive or delete it completely – then a new adventure begins") }))),
    el("details", { class: "kasten regie nur-sl", id: "regie" },
      el("summary", { text: tr("🎬 Regie – die Geschichte lenken", "🎬 Directing – steer the story") }),
      el("div", { class: "regie-schalter" },
        el("label", { class: "feld haken", title: tr("Die KI erzählt erst weiter, wenn alle verbundenen Spieler „Zug beenden“ gedrückt haben – oder wenn du „Weiter“ sagst", "The AI only continues once all connected players have pressed “End turn” – or when you say “Continue”") },
          el("input", { type: "checkbox", id: "runde-an", onchange: einstellungSchalter("runde") }),
          el("span", { text: tr("👥 Gruppenrunde: KI wartet, bis alle ihren Zug bestätigt haben", "👥 Group round: the AI waits until everyone has ended their turn") })),
        el("label", { class: "feld haken", title: tr("Jede Antwort der KI kommt erst zu dir: senden, ändern, neu schreiben lassen oder verwerfen", "Every reply of the AI comes to you first: send, change, have it rewritten or discard it") },
          el("input", { type: "checkbox", id: "freigabe-an", onchange: einstellungSchalter("freigabe") }),
          el("span", { text: tr("✋ Antworten der KI erst mir zeigen", "✋ Show me the AI's replies first") }))),
      el("label", { class: "feld" }, el("span", { text: tr("Anweisung für die nächste Antwort – geheim, die Spieler sehen sie nicht", "Instruction for the next reply – secret, the players don't see it") }),
        mitDiktat(el("textarea", { id: "regie-text", rows: 3, maxlength: 1000,
          placeholder: tr("z. B. „Mama Vargas hat die Gruppe verraten – ihre Leute warten im Lagerhaus.“", "e.g. “Mama Vargas has betrayed the group – her people are waiting in the warehouse.”") }), "#regie-text")),
      el("div", { class: "regie-ideen" }, REGIE_IDEEN.map(([titel, text]) =>
        el("button", { class: "mini", text: titel, title: text, onclick: () => einfuegen($("#regie-text"), text) }))),
      el("p", { class: "klein regie-wartet", id: "regie-wartet", hidden: true, text: tr("⏳ Gespeichert – fließt in die nächste Antwort ein, danach ist das Feld wieder leer.", "⏳ Saved – goes into the next reply, then the field is empty again.") }),
      el("div", { class: "aktionen" },
        el("button", { class: "knopf", text: tr("Anweisung speichern", "Save instruction"), onclick: () => regieSpeichern(false) }),
        el("button", { class: "knopf", text: tr("▶ Jetzt so erzählen lassen", "▶ Continue like this now"), onclick: () => regieSpeichern(true) })),
      el("label", { class: "feld" }, el("span", { text: tr("Geheimer Plan – gilt dauerhaft: wohin die Geschichte soll, wer wirklich dahintersteckt, kommende Wendungen", "Secret plan – always applies: where the story should go, who is really behind it, upcoming twists") }),
        mitDiktat(el("textarea", { id: "k-plan", rows: 4, maxlength: 4000,
          placeholder: tr("z. B. „Hinter den Morden steckt Arasaka-Managerin Yuki Tanaka. Die Gruppe soll es erst im dritten Abend herausfinden.“", "e.g. “Arasaka manager Yuki Tanaka is behind the murders. The group should only find out in the third session.”") }), "#k-plan")),
      el("div", { class: "aktionen" }, el("button", { class: "knopf", text: tr("Plan speichern", "Save plan"), onclick: planSpeichern })),
      el("p", { class: "klein", text: tr("Tipp: Mit ✎ an einer Antwort der KI korrigierst du sie nachträglich – für alle.", "Tip: Use ✎ on one of the AI's replies to correct it afterwards – for everyone.") })),
    el("ol", { class: "erz-verlauf", id: "erz-verlauf" }),
    el("section", { class: "entwurf nur-sl", id: "entwurf", hidden: true },
      el("div", { class: "wer", text: tr("✋ Entwurf der KI – nur du siehst ihn", "✋ Draft by the AI – only you can see it") }),
      el("textarea", { id: "entwurf-text", rows: 9, maxlength: 8000, oninput: () => { erz.entwurfGeaendert = true; } }),
      el("p", { class: "klein", text: tr("Zeilen in [eckigen Klammern] sind Steuerzeilen (Proben, Gegenstände, Kampf, Szene …) – du kannst sie ändern oder löschen.", "Lines in [square brackets] are control lines (checks, items, combat, scene …) with German keywords – you can change or delete them.") }),
      el("div", { class: "aktionen" },
        el("button", { class: "knopf", id: "entwurf-senden", text: tr("✓ So senden", "✓ Send as is"), onclick: () => entwurfEntscheiden("senden") }),
        el("button", { class: "knopf leise", id: "entwurf-neu", text: tr("↻ Neu schreiben", "↻ Rewrite"), title: tr("Tipp: vorher unter Regie eine Anweisung eintragen", "Tip: enter an instruction under Directing first"),
          onclick: () => entwurfEntscheiden("neu") }),
        el("button", { class: "knopf leise gefahr", id: "entwurf-weg", text: tr("✕ Verwerfen", "✕ Discard"), onclick: () => entwurfEntscheiden("verwerfen") }))),
    el("div", { class: "sitzung-pause", id: "sitzung", hidden: true }),
    el("div", { class: "runde", id: "runde", hidden: true },
      el("span", { class: "runde-titel", text: tr("👥 Runde", "👥 Round") }),
      el("span", { class: "runde-wer", id: "runde-wer" }),
      el("button", { class: "knopf nur-sl", id: "runde-weiter", text: tr("▶ Weiter – nicht warten", "▶ Continue – don't wait"), onclick: () => spielleitung({ zug_ende: true }) })),
    el("form", { class: "erz-eingabe", id: "erz-eingabe", onsubmit: senden },
      el("select", { id: "erz-als", "aria-label": tr("Wer spricht?", "Who is speaking?"), onchange: (e) => { e.target.dataset.manuell = "1"; } }),
      el("textarea", { id: "erz-text", rows: 3, maxlength: 2000, placeholder: tr("Was tust du? (Strg+Enter sendet)", "What do you do? (Ctrl+Enter sends)"),
        onkeydown: (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) senden(e); } }),
      el("div", { class: "erz-aktionen" },
        diktatKnopf("#erz-text"),
        el("label", { class: "feld haken", id: "erz-sofort-schalter" }, el("input", { type: "checkbox", id: "erz-sofort",
          onchange: (e) => localStorage.setItem("dicetogether-sofort", e.target.checked ? "1" : "0") }),
        el("span", { text: tr("Spielleitung antwortet sofort", "The AI replies right away") })),
        el("button", { type: "submit", class: "knopf voll", text: tr("Senden", "Send") }))),
  );
  $("#erz-sofort").checked = localStorage.getItem("dicetogether-sofort") !== "0";
  vorlesen.an = $("#hier-vorlesen").checked = localStorage.getItem("dicetogether-vorlesen") === "1";
}

function einstellungenZeigen(e) {
  erz.einst = e;
  $("#erz-sprache").value = e.sprache;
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
  $("#bild-neu").textContent = laeuft ? tr("Bild entsteht …", "Creating picture …") : tr("neues Bild", "new picture");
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

const sofort = () => $("#erz-sofort").checked;  // in der Gruppenrunde wartet der Server trotzdem auf „fertig“ von allen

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
  }).then(() => melden(tr("Gedächtnis gespeichert", "Memory saved"))).catch(fehlerMelden);
}

function regieSpeichern(jetzt) {
  serverFassungAnnehmen("regie-text");
  api("PUT", "/api/kampagne", { regie: $("#regie-text").value })
    .then(() => (jetzt ? api("POST", "/api/spielleitung", {}) : melden(tr("Anweisung gespeichert – gilt für die nächste Antwort", "Instruction saved – applies to the next reply"))))
    .catch(fehlerMelden);
}

function planSpeichern() {
  serverFassungAnnehmen("k-plan");
  api("PUT", "/api/kampagne", { plan: $("#k-plan").value }).then(() => melden(tr("Geheimer Plan gespeichert", "Secret plan saved"))).catch(fehlerMelden);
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
  const proben = e.art === "proben";
  $("#entwurf .wer").textContent = proben ? tr("✋ Diese Proben will die KI verlangen – nur du siehst sie", "✋ The AI wants to ask for these checks – only you can see them") : tr("✋ Entwurf der KI – nur du siehst ihn", "✋ Draft by the AI – only you can see it");
  $("#entwurf-weg").textContent = proben ? tr("✕ Ohne Proben weiter", "✕ Continue without checks") : tr("✕ Verwerfen", "✕ Discard");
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
    : [el("span", { class: "klein", text: tr("noch keine Spieler mit Figur verbunden", "no players with a character connected yet") })]));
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
    el("div", { class: "wer", text: tr("Spielleitung – korrigieren (für alle sichtbar)", "Game master – correct (visible to everyone)") }), feld,
    el("div", { class: "aktionen" },
      el("button", { class: "knopf", text: tr("Speichern", "Save"), onclick: () => api("PUT", `/api/erzaehlung/${e.id}`, { text: feld.value })
        .then(() => { bearbeitenBeenden(e.id); melden(tr("Antwort korrigiert", "Reply corrected")); }).catch(fehlerMelden) }),
      el("button", { class: "knopf leise", text: tr("Abbrechen", "Cancel"), onclick: () => bearbeitenBeenden(e.id) })));
}

// ---------------------------------------------------------------- Diktat: Mikrofon → Text (umgeschrieben auf dem Server)

const diktat = { aufnahme: null, knopf: null, zeit: null };

function diktatKnopf(ziel) {
  const knopf = el("button", { type: "button", class: "mini diktat", text: "🎤", hidden: true,
    title: tr("Diktieren: klicken, sprechen, noch einmal klicken – der Text landet im Feld", "Dictate: click, speak, click again – the text goes into the field"),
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
    else melden(tr("Es läuft schon eine Aufnahme – erst dort mit ⏹ beenden.", "A recording is already running – stop it there with ⏹ first."), true);
    return;
  }
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
    return melden(window.isSecureContext ? tr("Dieser Browser kann nicht aufnehmen.", "This browser can't record.") : tr("Diktat braucht eine sichere Verbindung (https://) – über die normale Adresse sperrt der Browser das Mikrofon.", "Dictation needs a secure connection (https://) – the browser blocks the microphone on the normal address."), true);
  }
  let strom;
  try { strom = await navigator.mediaDevices.getUserMedia({ audio: true }); } catch { return melden(tr("Kein Zugriff aufs Mikrofon – bitte im Browser erlauben.", "No access to the microphone – please allow it in the browser."), true); }
  const typ = ["audio/webm;codecs=opus", "audio/ogg;codecs=opus", "audio/mp4"].find((t) => MediaRecorder.isTypeSupported(t));
  let aufnahme;
  try {
    aufnahme = new MediaRecorder(strom, typ ? { mimeType: typ } : {});
  } catch {
    strom.getTracks().forEach((t) => t.stop());
    return melden(tr("Aufnahme ließ sich nicht starten – ist das Mikrofon in einer anderen App belegt?", "The recording could not be started – is another app using the microphone?"), true);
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
      else melden(tr("Nichts verstanden – bitte noch einmal.", "Didn't catch anything – please try again."), true);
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
    return melden(tr("Aufnahme ließ sich nicht starten – ist das Mikrofon in einer anderen App belegt?", "The recording could not be started – is another app using the microphone?"), true);
  }
  diktat.aufnahme = aufnahme;
  diktat.knopf = knopf;
  knopf.classList.add("nimmt");
  knopf.textContent = "⏹";
  diktat.zeit = setTimeout(() => aufnahme.state === "recording" && aufnahme.stop(), 120000); // höchstens 2 Minuten
}

function verlaufLeeren() {
  if (confirm(tr("Erzähl-Verlauf für alle leeren? Zusammenfassung, Fakten und das Protokoll bleiben erhalten.", "Clear the story for everyone? The summary, the facts and the log are kept."))) {
    api("DELETE", "/api/erzaehlung").catch(fehlerMelden);
  }
}

// ---------------------------------------------------------------- Fundstücke (verlangte Proben: proben.js)

// Fundstücke unter der Antwort: wer etwas mitnimmt, bekommt es passend einsortiert in den Bogen
function fundKasten(e) {
  const figuren = eigeneFiguren();
  return el("div", { class: "funde" },
    el("div", { class: "funde-kopf", text: tr("🎒 Gefunden – wer nimmt was mit?", "🎒 Found – who takes what?") }),
    e.funde.map((f) => el("div", { class: `fund ${f.genommen ? "genommen" : ""}` },
      el("span", { class: "fund-name", text: nameZeigen(f.name) }),
      f.genommen
        ? el("span", { class: "klein", text: `✓ ${f.genommen}` })
        : figuren.map((c) => el("button", { class: "mini", type: "button", text: figuren.length > 1 ? `→ ${c.name || OHNE_NAMEN}` : tr("Mitnehmen", "Take"),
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

// Meldungen des Tisches bringen ihren englischen Text mit (`en`); was KI und Spieler schreiben, bleibt, wie es ist
const textVon = (e) => (SPRACHE === "en" && e.en ? e.en : e.text);
const vonWem = (e) => (e.rolle === "spielleitung" ? tr("Spielleitung", "Game master") : e.rueckblick ? tr("Rückblick", "Recap")
  : e.name === "Tisch" ? tr("Tisch", "Table") : e.name); // nicht übersetzen: Schlüssel

function verlaufWurf(e) {
  const w = e.wurf;
  const marke = wurfErgebnisText(w);
  return el("li", { class: `erz wurfzeile ${wurfKlasse(w)}`, "data-id": e.id },
    `🎲 ${vonWem(e)} – ${wurfTitel(w)}: `, el("b", { text: w.summe }),
    w.ziel != null ? tr(` gegen ${w.ziel}`, ` against ${w.ziel}`) : "", marke ? ` → ${marke}` : "");
}

function eintragElement(e) {
  if (e.rolle === "wurf") return verlaufWurf(e);
  if (e.rolle === "spielleitung") {
    if (erz.bearbeiten?.id === e.id && !e.schreibt) return korrekturElement(e);
    return el("li", { class: `erz sl ${e.schreibt ? "schreibt" : ""} ${e.ruf ? "ruf" : ""}`, "data-id": e.id },
      el("div", { class: "wer" }, vonWem(e),
        !e.schreibt && !e.ruf && istSl() ? el("button", { class: "mini leise bearbeiten", text: "✎", title: tr("Antwort korrigieren (für alle)", "Correct reply (for everyone)"),
          onclick: () => antwortBearbeiten(e) }) : null),
      absaetze(textVon(e) || "…"),
      e.proben?.length ? probenKasten(e) : null,
      e.zustaende?.length ? el("div", { class: "zustaende klein", text: `📌 ${e.zustaende.map((x) => `${x.name}: ${x.zustand}`).join(" · ")}` }) : null,
      e.funde?.length ? fundKasten(e) : null);
  }
  return el("li", { class: `erz spieler ${e.name === "Tisch" ? "tisch" : ""} ${e.rueckblick ? "rueckblick" : ""}`, "data-id": e.id }, // nicht übersetzen: Schlüssel
    el("div", { class: "wer", text: vonWem(e) }), absaetze(textVon(e)));
}

function nachUnten(immer = false) {
  const v = $("#erz-verlauf");
  if (immer || v.scrollHeight - v.scrollTop - v.clientHeight < 160) v.scrollTop = v.scrollHeight;
}

function verlaufZeichnen() {
  $("#erz-verlauf").replaceChildren(...(erz.eintraege.length
    ? erz.eintraege.map(eintragElement)
    : [el("li", { class: "hinweis", text: tr("Noch nichts erzählt. Füll oben das Kampagnen-Gedächtnis aus und lass die Spielleitung beginnen – oder schreibt, was eure Figuren tun.", "Nothing told yet. Fill in the campaign memory above and let the AI begin – or write what your characters do.") })]));
  nachUnten(true);
}

const eintragDom = (id) => $("#erz-verlauf").querySelector(`[data-id="${CSS.escape(id)}"]`);

// Eintrag ersetzen (gleiche id) oder hinten anfügen
function eintragSetzen(e) {
  const i = erz.eintraege.findIndex((x) => x.id === e.id);
  const alt = i >= 0 ? eintragDom(e.id) : null;
  if (i >= 0) erz.eintraege[i] = e;
  else erz.eintraege.push(e);
  if (alt) alt.replaceWith(eintragElement(e));
  else {
    $("#erz-verlauf .hinweis")?.remove();
    $("#erz-verlauf").append(eintragElement(e));
  }
  statusZeigen();
  nachUnten();
}

function eintragEntfernen(id) {
  erz.eintraege = erz.eintraege.filter((e) => e.id !== id);
  eintragDom(id)?.remove();
  statusZeigen();
}

function statusZeigen() {
  const s = $("#sl-status");
  const texte = {
    bereit: tr("Spielleitung bereit", "Game master ready"), schreibt: tr("Spielleitung schreibt …", "Game master is writing …"),
    "prüft Proben": tr("Spielleitung prüft, wer würfeln muss …", "Game master is checking who has to roll …"), // nicht übersetzen: Schlüssel
    "fasst zusammen": tr("Spielleitung fasst zusammen …", "Game master is summarizing …"),
    "wartet auf Freigabe": istSl() ? tr("Entwurf wartet auf deine Freigabe ↓", "A draft is waiting for your approval ↓") : tr("Spielleitung überlegt …", "Game master is thinking …"), // nicht übersetzen: Schlüssel
  };
  s.textContent = `● ${texte[erz.status] || erz.status}`;
  s.className = `sl-status ${beschaeftigt() ? "aktiv" : ""}`;
  s.title = erz.modell ? tr(`Modell: ${erz.modell}`, `Model: ${erz.modell}`) : "";
  $("#sl-weiter").disabled = beschaeftigt();
  $("#sl-neu").disabled = beschaeftigt() || !neuMoeglich();
  $("#sl-stopp").hidden = !["schreibt", "prüft Proben", "wartet auf Freigabe"].includes(erz.status); // nicht übersetzen: Schlüssel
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
  $("#k-gedaechtnis").textContent = eintraege.length ? tr(`${eintraege.length} Einträge, davon ${offen} offene Fäden`, `${eintraege.length} entries, ${offen} of them open threads`) : tr("noch leer", "still empty");
  wikiZeigen(eintraege);
}

// „Wer spricht?“ folgt der links gewählten Figur, bis jemand es selbst umstellt
function erzFigurenAktualisieren(sortiert) {
  const als = $("#erz-als");
  const gewaehlt = als.dataset.manuell ? als.value : eigeneAuswahl() || "";
  als.replaceChildren(...sortiert.map((c) => el("option", { value: c.id, text: c.name || OHNE_NAMEN })),
    istSl() ? el("option", { value: "", text: tr("📢 Tisch – offene Anweisung an die KI (alle sehen es)", "📢 Table – open instruction to the AI (everyone sees it)") }) : null);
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
  } else if (["sl_funde", "sl_zustaende"].includes(n.typ)) { // Teil-Update einer Antwort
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
