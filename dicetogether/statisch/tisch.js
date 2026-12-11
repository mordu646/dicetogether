// Dicetogether: Charakterbogen bearbeiten, würfeln, Szene setzen – alles live für alle Teilnehmer.
"use strict";

const zustand = { regeln: null, charaktere: new Map(), auswahl: null, tab: "uebersicht", listenKennung: "",
  ich: null, konten: new Map() };

const TABS = [
  ["uebersicht", "Übersicht"], ["fertigkeiten", "Fertigkeiten"], ["kampf", "Kampf"],
  ["cyberware", "Cyberware"], ["ausruestung", "Ausrüstung"], ["notizen", "Notizen"],
];

const $ = (sel, wurzel = document) => wurzel.querySelector(sel);
const aktuell = () => zustand.charaktere.get(zustand.auswahl);
const istSl = () => zustand.ich?.rolle === "sl";
// Handeln (würfeln, benutzen, nehmen, sprechen …): nur Spieler mit ihren eigenen Figuren – die Spielleitung leitet.
// Den Bogen ändern: Spieler die eigenen, die Spielleitung jeden (berichtigen). Der Server prüft beides noch einmal.
const darf = (c) => Boolean(c) && !istSl() && c.besitzer === zustand.ich?.id;
const darfBearbeiten = (c) => Boolean(c) && (istSl() || c.besitzer === zustand.ich?.id);
const eigeneFiguren = () => [...zustand.charaktere.values()].filter(darf).sort(nachName);
// Wert unter einem Pfad holen; Listenzeilen auch über ihre feste Kennung („waffen.a1b2c3d4.name“)
const holen = (obj, pfad) => pfad.split(".").reduce((o, k) => {
  if (o == null) return o;
  return Array.isArray(o) && !(k in o) ? o.find((z) => z?.rid === k) : o[k];
}, obj);

function melden(text, fehler = false) {
  const m = $("#meldung");
  m.textContent = text;
  m.classList.toggle("fehler", fehler);
  m.hidden = false;
  clearTimeout(melden.t);
  melden.t = setTimeout(() => { m.hidden = true; }, 3500);
}
const fehlerMelden = (e) => melden(e.message, true);

// ---------------------------------------------------------------- Speichern
// Jedes Feld wird einzeln gespeichert (Pfad + Wert), gebündelt nach 400 ms Tipp-Pause.
// Solange ein Feld den Fokus hat oder noch nicht gesendet ist, überschreiben Live-Daten es nicht.

const ausstehend = new Map(); // "cid:pfad" → { timer, senden, wert }

function aendern(cid, daten) {
  return api("PATCH", `/api/charaktere/${cid}`, daten).catch(fehlerMelden);
}

function speichern(pfad, wert, sofort = false) {
  const cid = zustand.auswahl;
  const schluessel = `${cid}:${pfad}`;
  clearTimeout(ausstehend.get(schluessel)?.timer);
  const senden = () => {
    ausstehend.delete(schluessel);
    return aendern(cid, { pfad, wert });
  };
  if (sofort) return senden();
  ausstehend.set(schluessel, { timer: setTimeout(senden, 400), senden, wert });
  return Promise.resolve();
}

// Noch wartende Eingaben einer Liste sofort senden (vor Zeile hinzufügen/entfernen, damit nichts verloren geht)
function ausstehendSenden(praefix) {
  const offen = [...ausstehend].filter(([k]) => k.startsWith(praefix));
  return Promise.all(offen.map(([, { timer, senden }]) => { clearTimeout(timer); return senden(); }));
}

function feldwert(eingabe) {
  if (eingabe.type === "checkbox") return eingabe.checked;
  if (eingabe.dataset.leerIstNull !== undefined && eingabe.value === "") return null;
  if (eingabe.type === "number") return eingabe.value === "" ? 0 : Number(eingabe.value);
  return eingabe.value;
}

function setzeFeld(eingabe, wert) {
  if (eingabe.type === "checkbox") eingabe.checked = Boolean(wert);
  else eingabe.value = wert === null || wert === undefined ? "" : String(wert);
}

// ---------------------------------------------------------------- Bausteine für den Bogen

// Eingabefeld, das an einen Pfad im Charakter gebunden ist („name“, „lp.aktuell“, „waffen.2.name“ …)
function eingabe(pfad, art = "text", mehr = {}) {
  let e;
  if (art === "textarea") e = el("textarea", { rows: mehr.zeilen || 4, maxlength: 4000 });
  else if (art === "select") e = el("select", {}, mehr.optionen.map(([w, t]) => el("option", { value: w, text: t })));
  else {
    e = el("input", { type: art, min: mehr.min, max: mehr.max, step: mehr.step, placeholder: mehr.platzhalter,
      maxlength: art === "text" ? 120 : undefined });
  }
  e.dataset.pfad = pfad;
  // für Spieler nur über Stufenaufstieg (⬆) und ＋ mit Fertigkeitspunkten änderbar – die Spielleitung berichtigt direkt
  if (!istSl() && (/^(attribute|fertigkeiten)\.|^(stufe|lp\.max)$/.test(pfad) || pfad === "ep")) {
    e.disabled = true;
    e.title = pfad === "ep" ? "EP vergibt die Spielleitung" : "Ändert sich nur beim Stufenaufstieg (⬆ / ＋)";
  }
  if (mehr.klasse) e.classList.add(mehr.klasse);
  if (mehr.leerIstNull) e.dataset.leerIstNull = "";
  // noch nicht gesendete Eingabe hat Vorrang vor dem Serverstand (z. B. wenn die Liste neu gezeichnet wird)
  const offen = ausstehend.get(`${zustand.auswahl}:${pfad}`);
  setzeFeld(e, offen ? offen.wert : holen(aktuell(), pfad));
  const sofort = art === "checkbox" || art === "select";
  e.addEventListener(sofort ? "change" : "input", () => speichern(pfad, feldwert(e), sofort));
  return e;
}

function feld(beschriftung, pfad, art = "text", mehr = {}) {
  return el("label", { class: `feld ${art === "checkbox" ? "haken" : ""} ${mehr.feldklasse || ""}` },
    el("span", { text: beschriftung }), eingabe(pfad, art, mehr));
}

// Berechneter Wert (aus c.werte), wird bei jeder Änderung neu gefüllt
function anzeige(beschriftung, wertPfad, format = (v) => v) {
  const w = el("b");
  w.dataset.wert = wertPfad;
  w.format = format;
  return el("div", { class: "anzeige" }, w, el("span", { text: beschriftung }));
}

const kasten = (titel, ...inhalt) => el("div", { class: "kasten" }, el("h3", { text: titel }), ...inhalt);

// Bearbeitbare Liste: jede Zelle ist ein eigenes Feld, angesprochen über die feste Zeilenkennung
// („waffen.a1b2c3d4.name“) – so landet eine Eingabe auch dann in der richtigen Zeile, wenn jemand anderes
// gleichzeitig eine Zeile löscht. Neu gezeichnet wird nur, wenn sich die Zeilen selbst ändern.
const zeilenKennung = (c, name) => c[name].map((z) => z.rid).join(",");

function liste(name, spalten, extra = null) {
  const huelle = el("div", { class: "liste-bearb" });
  huelle.dataset.liste = name;
  const strukturAendern = async (daten) => {
    await ausstehendSenden(`${zustand.auswahl}:${name}.`);
    await aendern(zustand.auswahl, daten);
  };
  huelle.zeichnen = () => {
    // Fokus und Cursor merken, damit jemand, der gerade tippt, nicht herausgeworfen wird
    const fokus = huelle.contains(document.activeElement) ? document.activeElement : null;
    const auswahl = fokus?.selectionStart != null ? [fokus.selectionStart, fokus.selectionEnd] : null; // Zahlenfelder: null
    huelle.replaceChildren(
      el("div", { class: "zeile kopfzeile" }, spalten.map((s) => el("span", { text: s.titel, class: s.klasse || "" })), el("span")),
      ...aktuell()[name].map((z, i) => el("div", { class: "zeile" },
        spalten.map((s) => eingabe(`${name}.${z.rid}.${s.feld}`, s.optionen ? "select" : s.art || "text",
          { ...s, optionen: s.optionen?.() })),
        el("span", { class: "zeilenknoepfe" },
          extra ? extra(i) : null,
          el("button", { class: "mini leise", title: "Zeile entfernen", text: "✕",
            onclick: () => strukturAendern({ pfad: `${name}.${z.rid}`, op: "entfernen" }) })))),
      el("button", { class: "mini", text: "+ Zeile", onclick: () => strukturAendern({ pfad: name, op: "anhaengen" }) }),
    );
    huelle.kennung = zeilenKennung(aktuell(), name);
    if (fokus?.dataset.pfad) {
      const neu = huelle.querySelector(`[data-pfad="${CSS.escape(fokus.dataset.pfad)}"]`);
      if (neu) {
        neu.focus();
        if (auswahl) neu.setSelectionRange(...auswahl);
      }
    }
  };
  huelle.zeichnen();
  return huelle;
}

// ---------------------------------------------------------------- Reiter des Bogens

const attributOptionen = () => zustand.regeln.attribute;
const STUFEN = [["", "–"], ["0", "0"], ["1", "1"], ["2", "2"], ["3", "3"], ["4", "4"]];

function tabUebersicht() {
  const r = zustand.regeln;
  return el("div", { class: "raster r3" },
    el("div", {},
      kasten("Attribute", el("div", { class: "attribute" }, r.attribute.map(([k, kurz, name]) =>
        el("div", { class: "attribut" },
          el("span", { class: "kuerzel", text: kurz, title: name }),
          eingabe(`attribute.${k}`, "number", { min: 3, max: 18 }),
          anzeige("Mod.", `mods.${k}`, zeichen), steigernKnopf("attribut", k))))),
      kasten("Rettungswürfe", el("div", { class: "anzeigen" },
        r.rettungswuerfe.map(([k, name]) => anzeige(name, `rettung.${k}`, (v) => `${v}+`)))),
    ),
    el("div", {},
      kasten("Zustand",
        el("div", { class: "paar" }, feld("LP aktuell", "lp.aktuell", "number"), feld("LP max.", "lp.max", "number")),
        el("div", { class: "paar" }, feld("Systembelastung", "belastung", "number", { step: 0.25, min: 0 }),
          anzeige("max. (KON + Lebensstil)", "belastung_max")),
        anzeige("dauerhaft durch Cyberware", "belastung_dauerhaft"),
        feld("Schwere Verletzungen", "schwere_verletzungen", "textarea", { zeilen: 2 })),
      kasten("⏳ Laufende Wirkungen", el("div", { class: "wirkungen", "data-wirkungen": "" })),
      kasten("⭐ Stufe & Erfahrung",
        el("div", { class: "ep-kasten", "data-ep-kasten": "" }),
        el("div", { class: "paar" }, feld("Stufe", "stufe", "number", { min: 1, max: 20 }), feld("EP", "ep", "number", { min: 0 })),
        el("div", { class: "paar" }, anzeige("EP für nächste Stufe", "ep_naechste_stufe", (v) => v ?? "–"),
          anzeige("Angriffsbonus", "angriffsbonus", zeichen)),
        feld("Vorzug „Treffsicher“ (Angriffsbonus = Stufe)", "auf_ziel", "checkbox"),
        el("details", { class: "klein ep-hilfe" }, el("summary", { text: "Wie bekomme ich EP und was bringen sie?" }),
          el("p", { text: "EP vergibt die Spielleitung am Ende jeder Sitzung („🏁 Sitzung beenden“) – meist 2–4, mehr für erreichte Ziele und starke Szenen. Von Hand kann nur die Spielleitung das Feld „EP“ ändern." }),
          el("p", { text: "Reichen die EP für die nächste Stufe, erscheint „⬆ Stufe aufsteigen“: mehr LP (1W6 + KON-Modifikator, mit „Zäh“ +2), Fertigkeitspunkte zum Verteilen, bessere Rettungswürfe (−1), alle zwei Stufen Angriffsbonus +1, auf Stufe 2, 5, 7 und 10 ein neuer Schwerpunkt." }),
          el("p", { text: "Fertigkeitspunkte: Fertigkeit auf Stufe n kostet n+1 Punkte (ungeübt → 0 kostet 1). Höchststufe: bis Stufe 2 der Figur 1, bis 5 → 2, bis 8 → 3, danach 4. Ein Attribut +1 kostet 1, dann 2, 3 … Punkte (höchstens 5-mal). LP direkt mit EP kaufen geht nicht – sie steigen mit jeder Stufe. Attribute, Fertigkeiten, Stufe und LP max. sind sonst gesperrt." }))),
    ),
    el("div", {},
      kasten("Vorzüge", [0, 1, 2].map((i) => el("div", {}, eingabe(`vorzuege.${i}`, "text", { platzhalter: `${i + 1}. Vorzug` }),
        el("div", { class: "beschreibung", "data-beschreibung": `vorzug.${i}` }))),
        el("div", { "data-wunderkind": "" }, feld("Wunderkind: das 18er-Attribut (+3)", "wunderkind", "select",
          { optionen: [["", "–"], ...r.attribute.filter(([k]) => k !== "kon").map(([k, , name]) => [k, name])] }))),
      kasten("Schwerpunkte", liste("schwerpunkte", [
        { feld: "name", titel: "Name" }, { feld: "stufe", titel: "St.", art: "number", min: 1, max: 2, klasse: "schmal" },
        { feld: "wahl", titel: "Wahl", klasse: "mittel", platzhalter: "Fertigkeit/Attribut" }]),
        el("div", { class: "beschreibung", "data-beschreibung": "schwerpunkte" })),
    ),
  );
}

function tabFertigkeiten() {
  return kasten("Fertigkeiten (– = ungeübt)", el("div", { class: "punkte-hinweis", "data-punkte": "" }),
    el("div", { class: "fertigkeiten" },
      zustand.regeln.fertigkeiten.map(([k, name]) => el("div", { class: "fertigkeit" },
        feld(name, `fertigkeiten.${k}`, "select", { optionen: STUFEN, leerIstNull: true }),
        darf(aktuell()) ? el("button", { class: "mini", title: `${name}-Probe würfeln`, text: "🎲", onclick: () => probeWuerfeln(k) }) : null,
        steigernKnopf("fertigkeit", k),
        el("div", { class: "beschreibung", text: zustand.regeln.fertigkeit_text?.[k] || "" })))));
}

// ＋ an Fertigkeiten und Attributen: Fertigkeitspunkte ausgeben (sichtbar nur, wenn genug Punkte da sind)
function steigernKnopf(art, key) {
  const b = el("button", { class: "mini steigern", type: "button",
    onclick: () => api("POST", `/api/charaktere/${zustand.auswahl}/punkte`, { art, key }).then((r) => melden(r.text)).catch(fehlerMelden) });
  b.dataset.steigern = `${art}.${key}`;
  return b;
}

function stufeZeigen(c) {
  const r = zustand.regeln;
  document.querySelectorAll("#bogen [data-steigern]").forEach((b) => {
    const [art, key] = b.dataset.steigern.split(".");
    const preis = art === "fertigkeit" ? c.werte.kosten_fertigkeit[key] : c.werte.kosten_attribut;
    const amEnde = art === "fertigkeit" ? (c.fertigkeiten[key] ?? -1) >= c.werte.max_fertigkeit
      : c.aussenseiter || c.attribute[key] >= 18 || c.attribut_steigerungen >= 5;
    b.hidden = !darf(c) || amEnde || c.fertigkeitspunkte < preis;
    b.textContent = `＋${preis}`;
    b.title = `Für ${preis} Fertigkeitspunkt${preis === 1 ? "" : "e"} steigern`;
  });
  document.querySelectorAll("#bogen [data-punkte]").forEach((e) => {
    e.textContent = c.fertigkeitspunkte
      ? `📈 ${c.fertigkeitspunkte} Fertigkeitspunkte zu verteilen – „＋“ neben Fertigkeit oder Attribut (Übersicht). Höchststufe jetzt: ${c.werte.max_fertigkeit}.`
      : "Fertigkeitspunkte gibt es beim Stufenaufstieg.";
  });
  const finden = (tabelle, name) => Object.entries(tabelle || {}).find(([n]) => n.toLowerCase() === (name || "").trim().toLowerCase());
  document.querySelectorAll("#bogen [data-beschreibung]").forEach((e) => {
    const was = e.dataset.beschreibung;
    if (was === "schwerpunkte") {
      e.replaceChildren(...c.schwerpunkte.filter((s) => s.name).map((s) => {
        const t = finden(r.schwerpunkte, s.name);
        return el("p", {}, el("b", { text: `${s.name}: ` }), t ? t[1].slice(0, s.stufe).map((x, i) => `Stufe ${i + 1}: ${x}`).join(" ") : "eigener Schwerpunkt");
      }), ...c.werte.bogen_hinweise.map((h) => el("p", { class: "warnung", text: `⚠ ${h}` })));
    } else {
      const t = finden(r.vorzuege, c.vorzuege[Number(was.split(".")[1])]);
      e.textContent = t ? t[1] : "";
    }
  });
  const wk = $("#bogen [data-wunderkind]");
  if (wk) wk.hidden = !c.werte.wunderkind_vorzug && !c.wunderkind;
  const ep = $("#bogen [data-ep-kasten]");
  if (!ep) return;
  const ziel = c.werte.ep_naechste_stufe, bereit = ziel != null && c.ep >= ziel;
  const letzte = sitzungStand.letzte?.ep?.find((x) => x.charakter_id === c.id);
  const balken = el("div", { class: "ep-balken" }, el("i"));
  balken.firstChild.style.width = `${ziel ? Math.min(100, (c.ep / ziel) * 100) : 100}%`;
  ep.replaceChildren(...[  // ohne filter schriebe replaceChildren „null“ als Text hinein
    el("div", { class: "ep-zahl" }, el("b", { text: `${c.ep} EP` }), el("span", { text: ziel != null ? ` / ${ziel} für Stufe ${c.stufe + 1}` : " – Höchststufe" })),
    balken,
    letzte ? el("div", { class: "klein ep-zuletzt", text: `Zuletzt: +${letzte.ep} EP in Sitzung ${sitzungStand.letzte.nr}${letzte.grund ? ` – ${letzte.grund}` : ""}` }) : null,
    c.fertigkeitspunkte ? el("div", { class: "klein", text: `📈 ${c.fertigkeitspunkte} Fertigkeitspunkte offen – im Reiter „Fertigkeiten“ oder mit ＋ an den Attributen verteilen.` }) : null,
    bereit && darf(c) ? el("button", { class: "knopf aufstieg", type: "button", text: `⬆ Stufe ${c.stufe + 1} aufsteigen`,
      onclick: (ev) => { ev.currentTarget.disabled = true; api("POST", `/api/charaktere/${c.id}/aufstieg`).then((x) => melden(x.text)).catch(fehlerMelden); } })
      : el("div", { class: "klein", text: ziel != null ? `Noch ${Math.max(0, ziel - c.ep)} EP bis zum Aufstieg.` : "" })].filter(Boolean));
}

function tabKampf() {
  const kampf = () => zustand.regeln.fertigkeiten.filter(([k]) => zustand.regeln.kampf_fertigkeiten.includes(k));
  return el("div", {},
    kasten("Rüstung",
      el("div", { class: "raster r5" },
        feld("Rüstung", "ruestung.name"), feld("RK Nah (Grund)", "ruestung.rk_nah", "number"),
        feld("RK Fern (Grund)", "ruestung.rk_fern", "number"), feld("Abfangen", "ruestung.abfangen", "number"),
        feld("Trauma-Schwelle", "ruestung.trauma_schwelle", "number")),
      el("div", { class: "anzeigen" }, anzeige("RK Nah inkl. GES", "rk_nah"), anzeige("RK Fern inkl. GES", "rk_fern"),
        anzeige("Angriffsbonus", "angriffsbonus", zeichen))),
    kasten("Waffen", el("div", { class: "aus-katalog" },
      el("button", { class: "mini", text: "+ Waffe aus dem Regelwerk", onclick: () => katalogWaehlen(["waffen"], "Waffen").catch(fehlerMelden) }),
      el("button", { class: "mini", text: "+ Rüstung aus dem Regelwerk", onclick: () => katalogWaehlen(["ruestungen"], "Rüstung").catch(fehlerMelden) })),
    liste("waffen", [
      { feld: "name", titel: "Name" },
      { feld: "schaden", titel: "Schaden", platzhalter: "1W6", klasse: "mittel" },
      { feld: "schock", titel: "Schock", platzhalter: "1/RK15", klasse: "mittel" },
      { feld: "trauma_wuerfel", titel: "Trauma-W.", platzhalter: "1W8", klasse: "mittel" },
      { feld: "trauma_faktor", titel: "×", platzhalter: "2", klasse: "schmal" },
      { feld: "reichweite", titel: "Reichweite", klasse: "mittel" },
      { feld: "munition", titel: "Mun.", klasse: "schmal" },
      { feld: "fertigkeit", titel: "Fertigkeit", optionen: kampf },
      { feld: "attribut", titel: "Attr.", optionen: attributOptionen },
    ], (i) => (darf(aktuell()) ? el("button", { class: "mini", text: "🎯", title: "Angriff würfeln", onclick: () => angriffWuerfeln(i) }) : null)),
    el("p", { class: "klein", text: "🎯 würfelt Angriff, Schaden und Trauma-Würfel auf einmal. Das Ziel (Gegner oder RK) wählst du rechts beim Würfeln." })),
  );
}

function tabCyberware() {
  return kasten("Cyberware", el("div", { class: "aus-katalog" },
    el("button", { class: "mini", text: "+ Cyberware aus dem Regelwerk", onclick: () => katalogWaehlen(["cyberware"], "Cyberware").catch(fehlerMelden) })),
  liste("cyberware", [
    { feld: "name", titel: "Name" }, { feld: "typ", titel: "Typ", klasse: "mittel" },
    { feld: "tarnung", titel: "Tarnung", klasse: "mittel" },
    { feld: "belastung", titel: "Belast.", art: "number", step: 0.25, min: 0, klasse: "schmal" },
    { feld: "kosten", titel: "Kosten $", art: "number", min: 0, klasse: "mittel" },
    { feld: "wirkung", titel: "Wirkung" },
  ]), el("div", { class: "anzeigen" }, anzeige("Systembelastung dauerhaft", "belastung_dauerhaft"),
    anzeige("Wartung $/Monat (5 %)", "cyber_wartung")));
}

const freitexte = (reiter) => zustand.regeln.freitexte.filter(([, , r]) => r === reiter)
  .map(([k, titel]) => kasten(titel, feld("", k, "textarea", { zeilen: 4 })));

function tabAusruestung() {
  const gegenstand = [{ feld: "name", titel: "Gegenstand" }, { feld: "last", titel: "Last", art: "number", min: 0, klasse: "schmal" }];
  // 💊 an Medikamenten und Pflastern: verbrauchen, die Wirkung trägt der Server ein (sichtbar je nach werte.benutzbar)
  const benutzenKnopf = (ort) => (i) => {
    const b = el("button", { class: "mini", // Symbol und Hinweis setzt werteZeigen je nach Gegenstand
      onclick: () => benutzen(aktuell(), aktuell()[ort][i].name, b.dataset.art === "med").catch(fehlerMelden) });
    b.dataset.benutzbar = `${ort}.${i}`;
    return b;
  };
  return el("div", { class: "raster r2" },
    el("div", { class: "aus-katalog" }, el("button", { class: "mini", text: "+ Ausrüstung aus dem Regelwerk",
      onclick: () => katalogWaehlen(["ausruestung", "medikamente", "waffen", "ruestungen"], "Ausrüstung").catch(fehlerMelden) }),
      el("a", { class: "mini knopf leise", href: "/api/regelwerk.pdf", target: "_blank", rel: "noopener", text: "Regelwerk (PDF) ↗" }),
      darfBearbeiten(aktuell()) ? el("button", { class: "mini", type: "button", text: "📋 Regelcheck",
        onclick: () => regelcheckZeigen(zustand.auswahl, true).catch(fehlerMelden) }) : null),
    kasten("Griffbereit", el("div", { class: "anzeigen" }, anzeige("max. (STÄ ÷ 2)", "max_griffbereit")), liste("griffbereit", gegenstand, benutzenKnopf("griffbereit"))),
    kasten("Verstaut (Rucksack)", el("div", { class: "anzeigen" }, anzeige("Last", "last_verstaut"), anzeige("max. (STÄ)", "max_last")), liste("verstaut", gegenstand, benutzenKnopf("verstaut"))),
    kasten("Geld & Lebensstil", el("div", { class: "paar" }, feld("Geld $", "geld", "number"),
      feld("Lebensstil-Mod.", "lebensstil_mod", "number", { min: -5, max: 5 }))),
    ...freitexte("ausruestung"),
  );
}

const tabNotizen = () => el("div", { class: "raster r2" }, freitexte("notizen"));

const TAB_INHALT = { uebersicht: tabUebersicht, fertigkeiten: tabFertigkeiten, kampf: tabKampf,
  cyberware: tabCyberware, ausruestung: tabAusruestung, notizen: tabNotizen };

function bogenZeichnen() {
  const bogen = $("#bogen");
  const c = aktuell();
  if (!c) {
    bogen.replaceChildren(el("p", { class: "hinweis", text: "Links einen Charakter wählen oder neu anlegen." }));
    return;
  }
  const bearbeitbar = darfBearbeiten(c);
  bogen.replaceChildren(
    el("div", { class: "bogenkopf" },
      feld("Name", "name", "text", { feldklasse: "name" }), feld("Spieler", "spieler"), feld("Hintergrund", "hintergrund"),
      el("div", { class: "aktionen" },
        istSl() ? besitzerAuswahl(c) : null,
        bearbeitbar ? el("a", { class: "knopf leise", href: `/api/charaktere/${c.id}/pdf`, target: "_blank", rel: "noopener", text: "PDF ↗" }) : null,
        bearbeitbar ? el("button", { class: "knopf gefahr", text: "Löschen", onclick: loeschen }) : null)),
    ...(bearbeitbar ? [] : [el("div", { class: "nur-lesen-hinweis",
      text: `Gehört ${zustand.konten.get(c.besitzer) || "jemand anderem"} – du kannst den Bogen nur ansehen.` })]),
    el("nav", { class: "tabs" }, TABS.map(([k, t]) => el("button", {
      class: k === zustand.tab ? "aktiv" : "", text: t,
      onclick: () => { zustand.tab = k; bogenZeichnen(); },
    }))),
    el("div", { class: "tabinhalt" }, TAB_INHALT[zustand.tab]()),
  );
  if (!bearbeitbar) { // fremder Bogen: alles sperren außer den Reitern
    bogen.querySelectorAll(".tabinhalt input, .tabinhalt select, .tabinhalt textarea, .tabinhalt button, .bogenkopf input")
      .forEach((e) => { e.disabled = true; });
  }
  werteZeigen(c);
}

function besitzerAuswahl(c) {
  const s = el("select", { "aria-label": "Gehört", title: "Wem gehört die Figur? (darf sie bearbeiten und würfeln)",
    onchange: () => api("PUT", `/api/charaktere/${c.id}/besitzer`, { konto_id: s.value }).catch(fehlerMelden) },
  [...zustand.konten].map(([id, name]) => el("option", { value: id, text: `Gehört: ${name}` })));
  if (!zustand.konten.has(c.besitzer)) s.prepend(el("option", { value: "", text: "Gehört: niemandem" }));
  s.value = c.besitzer;
  return s;
}

// Laufende Wirkungen (Drogen, Medikamente): was gilt, wie lange noch, was danach passiert (Texte: c.werte.wirkungen)

function wirkungenZeigen(c, ziel) {
  const darfEnden = darfBearbeiten(c);  // auch die Spielleitung (berichtigen)
  const kennung = JSON.stringify([c.id, c.wirkungen, darfEnden]);
  if (ziel.kennung === kennung) return; // bei jedem Tastendruck im Bogen kommt die Figur neu – nur bei Änderung zeichnen
  ziel.kennung = kennung;
  ziel.replaceChildren(...(c.wirkungen.length ? c.wirkungen.map((x, i) => { const a = c.werte.wirkungen[i]; return el("div", { class: `wirkung ${a.gefahr ? "gefahr" : ""}` },
    el("div", { class: "wirkung-kopf" }, el("b", { text: `💊 ${x.name}` }), el("span", { class: "wirkung-dauer", text: `⏳ ${a.dauer}` }),
      darfEnden ? el("button", { class: "mini leise", type: "button", text: "⏹ Jetzt beenden", title: "Wirkung endet jetzt – Folgen werden sofort eingetragen",
        onclick: () => api("POST", `/api/charaktere/${c.id}/wirkung_ende`, { rid: x.rid }).then((r) => melden(r.text)).catch(fehlerMelden) }) : null),
    x.solange ? el("div", { class: "klein", text: x.solange }) : null,
    x.je_runde ? el("div", { class: "wirkung-folge", text: `☠ ${x.je_runde} Schaden zu Beginn jeder Kampfrunde` }) : null,
    a.folgen ? el("div", { class: "wirkung-folge", text: `Danach: ${a.folgen}` }) : null); })
    : [el("div", { class: "klein", text: "Keine – Medikamente und Drogen erscheinen hier, sobald sie benutzt werden." })]));
}

const werteZeigen = (c) => {
  stufeZeigen(c);
  document.querySelectorAll("#bogen [data-wirkungen]").forEach((e) => wirkungenZeigen(c, e));
  document.querySelectorAll("#bogen [data-wert]").forEach((e) => {
    e.textContent = e.format(holen(c.werte, e.dataset.wert));
  });
  document.querySelectorAll("#bogen [data-benutzbar]").forEach((b) => {
    const [ort, i] = b.dataset.benutzbar.split(".");
    const art = c.werte.benutzbar?.[ort]?.[i] || "";
    b.hidden = !art || !darf(c);  // benutzen ist Sache des Spielers
    b.dataset.art = art;
    b.textContent = art === "med" ? "💊" : "➖";
    b.title = art === "med" ? "Benutzen – wird abgezogen, Wirkung eingetragen" : "Verbrauchen – eins weniger";
  });
};

// Medikament/Pflaster benutzen – bei sich selbst oder (mehrere Figuren am Tisch) bei jemand anderem
async function benutzen(c, name, mitZiel) {
  const andere = [...zustand.charaktere.values()].filter((x) => x.id !== c.id).sort(nachName);
  let ziel = c.id;
  if (mitZiel && andere.length) {
    ziel = await zielWaehlen(`${name} benutzen – bei wem?`, [c, ...andere]);
    if (!ziel) return;
  }
  const r = await api("POST", `/api/charaktere/${c.id}/benutzen`, { name, ziel_id: ziel });
  melden(r.text);
}

function zielWaehlen(titel, figuren, selbst = true) { // selbst: der erste Eintrag ist die eigene Figur
  return new Promise((fertig) => {
    let d = $("#dlg-ziel");
    if (!d) { d = el("dialog", { id: "dlg-ziel" }); document.body.append(d); }
    d.replaceChildren(el("h2", { text: titel }),
      el("div", { class: "ziel-wahl" }, figuren.map((f, i) => el("button", { class: "knopf", type: "button",
        text: `${i || !selbst ? "" : "Selbst: "}${f.name || "Ohne Namen"} (${f.lp.aktuell}/${f.lp.max} LP)`,
        onclick: () => { d.close(); fertig(f.id); } }))),
      el("button", { class: "knopf leise", type: "button", text: "Abbrechen", onclick: () => d.close() }));
    d.onclose = () => fertig(null); // ein Promise nimmt nur den ersten Wert – nach einer Wahl ist das hier wirkungslos
    d.showModal();
  });
}

// Neue Daten vom Server einpflegen – eine Regel für alle Felder: nicht anfassen, was gerade bearbeitet wird
function bogenAktualisieren(c) {
  document.querySelectorAll("#bogen [data-liste]").forEach((huelle) => {
    if (huelle.kennung !== zeilenKennung(c, huelle.dataset.liste)) huelle.zeichnen();
  });
  const fokus = document.activeElement;
  document.querySelectorAll("#bogen [data-pfad]").forEach((e) => {
    if (e !== fokus && !ausstehend.has(`${c.id}:${e.dataset.pfad}`)) setzeFeld(e, holen(c, e.dataset.pfad));
  });
  werteZeigen(c);
}

// ---------------------------------------------------------------- Charakterliste

function listeZeichnen() {
  const sortiert = [...zustand.charaktere.values()].sort(nachName);
  const kennung = JSON.stringify([zustand.auswahl, [...zustand.konten],
    sortiert.map((c) => [c.id, c.name, c.lp, c.stufe, c.spieler, c.besitzer, c.wirkungen])]);
  if (kennung === zustand.listenKennung) return; // nichts Sichtbares geändert
  zustand.listenKennung = kennung;
  const eintrag = (c) => el("li", { class: darfBearbeiten(c) ? "" : "fremd" },
    el("button", { class: c.id === zustand.auswahl ? "aktiv" : "", onclick: () => waehlen(c.id) },
      el("b", { text: c.name || "Ohne Namen" }),
      el("span", { text: `LP ${c.lp.aktuell}/${c.lp.max} · St. ${c.stufe} · ${zustand.konten.get(c.besitzer) || c.spieler || "—"}` }),
      ...c.wirkungen.map((x, i) => { const a = c.werte.wirkungen[i]; return el("span", { class: `wirkung-chip ${a.gefahr ? "gefahr" : ""}`,
        text: `💊 ${x.name} · ${a.dauer}${a.folgen ? ` · danach ${a.folgen}` : ""}${x.je_runde ? ` · ${x.je_runde}/Runde` : ""}` }); })));
  const eigene = sortiert.filter(darfBearbeiten);  // Spielleitung: alle (zum Berichtigen)
  const fremde = sortiert.filter((c) => !darfBearbeiten(c));
  $("#charaktere").replaceChildren(
    ...(istSl() ? [] : [el("h3", { text: "Meine Figuren" })]), ...eigene.map(eintrag),
    ...(fremde.length ? [el("h3", { text: "Die Gruppe" }), ...fremde.map(eintrag)] : []));
  erzFigurenAktualisieren(sortiert.filter(darf));  // sprechen nur mit eigenen Figuren
}

function waehlen(cid) {
  zustand.auswahl = cid;
  localStorage.setItem("dicetogether-auswahl", cid || "");
  listeZeichnen();
  bogenZeichnen();
  wurfboxAktualisieren();
}

async function loeschen() {
  const c = aktuell();
  if (!c || !confirm(`„${c.name}“ wirklich löschen? Das lässt sich nicht rückgängig machen.`)) return;
  await api("DELETE", `/api/charaktere/${c.id}`).catch(fehlerMelden);
}

// ---------------------------------------------------------------- Würfeln

const eigeneAuswahl = () => (darf(aktuell()) ? zustand.auswahl : null);  // die Spielleitung würfelt nie für Figuren
const wuerfeln = (daten) => api("POST", "/api/wuerfe", daten).catch(fehlerMelden);
const zahlOderNull = (id) => $(id).value || null;

function probeWuerfeln(fertigkeit) {
  // Attribut leer = der Server nimmt das naheliegende der Fertigkeit
  wuerfeln({ art: "probe", charakter_id: zustand.auswahl, fertigkeit, attribut: $("#w-attribut").value,
    bonus: Number($("#w-bonus").value || 0), ziel: zahlOderNull("#w-ziel"),
    zielschuss: fertigkeit === "schiessen" && Boolean($("#w-zielschuss")?.checked) });
}

function angriffWuerfeln(waffe) {
  wuerfeln({ art: "angriff", charakter_id: zustand.auswahl, waffe, bonus: Number($("#w-bonus").value || 0),
    ziel: zahlOderNull("#w-rk"), ziel_gegner: $("#w-ziel-gegner").value || null });
}

// Die Würfelbox wird einmal gebaut; bei Änderungen am Charakter wird nur der Teil mit Name,
// Rettungswürfen und Waffen neu gefüllt – Bonus, Schwierigkeit, RK usw. bleiben stehen
function wurfboxBauen() {
  const r = zustand.regeln;
  const optionen = (liste) => liste.map(([w, t]) => el("option", { value: w, text: t }));
  $("#wurfbox").replaceChildren(
    el("div", { id: "w-mit-charakter" },
      el("p", { class: "fuer", id: "w-fuer" }),
      el("div", { class: "paar" },
        el("label", { class: "feld" }, el("span", { text: "Bonus/Malus" }), el("input", { id: "w-bonus", type: "number", value: 0, min: -20, max: 20 })),
        el("label", { class: "feld" }, el("span", { text: "Schwierigkeit" }), el("select", { id: "w-ziel" },
          optionen([["", "–"], ["6", "6 leicht"], ["8", "8 normal"], ["10", "10 schwer"], ["12", "12 sehr schwer"], ["14", "14 fast unmöglich"]])))),
      el("h3", { text: "Fertigkeitsprobe (2W6)" }),
      el("div", { class: "paar" },
        el("select", { id: "w-fertigkeit", "aria-label": "Fertigkeit", onchange: probeHinweiseZeigen }, optionen(r.fertigkeiten)),
        el("select", { id: "w-attribut", "aria-label": "Attribut" }, optionen([["", "Attr.: auto"], ...r.attribute]))),
      el("label", { class: "feld haken", id: "w-zielschuss-feld", hidden: true },
        el("input", { id: "w-zielschuss", type: "checkbox" }),
        el("span", { text: "Hinrichtungsschuss oder Zielschießen (Scharfes Auge: 3W6)" })),
      el("div", { class: "detail", id: "w-probe-hinweis" }),
      el("button", { class: "knopf voll", text: "Probe würfeln", onclick: () => probeWuerfeln($("#w-fertigkeit").value) }),
      el("h3", { text: "Rettungswurf (W20)" }),
      el("div", { class: "rettung", id: "w-rettung" }),
      el("h3", { text: "Angriff (W20)" }),
      el("label", { class: "feld" }, el("span", { text: "Ziel" }), el("select", { id: "w-ziel-gegner", onchange: zielAuswahlAktualisieren })),
      el("label", { class: "feld" }, el("span", { text: "RK des Ziels (optional)" }), el("input", { id: "w-rk", type: "number", min: 0, max: 40 })),
      el("div", { class: "rettung", id: "w-waffen" })),
    el("h3", { text: "Freier Wurf" }),
    el("form", { class: "frei", onsubmit: (e) => {
      e.preventDefault();
      wuerfeln({ art: "frei", formel: $("#w-formel").value, titel: $("#w-titel").value, charakter_id: eigeneAuswahl() });
    } },
    el("input", { id: "w-formel", value: "2W6", maxlength: 12, "aria-label": "Würfelformel", placeholder: "z. B. 3W6+2" }),
    el("input", { id: "w-titel", maxlength: 60, placeholder: "wofür? (optional)", "aria-label": "Wofür" }),
    el("button", { type: "submit", text: "Würfeln" }),
    el("div", { class: "schnell" }, ["W4", "W6", "2W6", "W8", "W10", "W12", "W20"].map((f) => el("button", {
      type: "button", class: "mini", text: f, onclick: () => wuerfeln({ art: "frei", formel: f, charakter_id: eigeneAuswahl() }),
    })))),
  );
}

// Cyberware-Boni, die nur in bestimmten Lagen gelten (Hören, Werkzeughand, Behandlung einer Figur mit Med-Anzeige):
// nur als Hinweis – passt die Lage, trägt man den Bonus selbst unter „Bonus/Malus“ ein
function probeHinweiseZeigen() {
  const c = aktuell(), f = $("#w-fertigkeit")?.value, ziel = $("#w-probe-hinweis");
  if (!c || !ziel) return;
  $("#w-zielschuss-feld").hidden = !(c.werte.scharfes_auge && f === "schiessen");
  const passt = (h) => h.fertigkeit === f;
  const andere = [...zustand.charaktere.values()].filter((x) => x.id !== c.id);
  const texte = [...c.werte.probe_hinweise.eigen.filter(passt),
    ...andere.flatMap((x) => x.werte.probe_hinweise.patient.filter(passt))].map((h) => `💡 ${h.text}`);
  ziel.textContent = texte.length ? `${texte.join(" · ")} – passt es, unter „Bonus/Malus“ eintragen.` : "";
}

function wurfboxAktualisieren() {
  const c = darf(aktuell()) ? aktuell() : null;
  $("#w-mit-charakter").hidden = !c;
  if (!c) return;
  $("#w-fuer").textContent = `für ${c.name || "Ohne Namen"}`;
  probeHinweiseZeigen();
  $("#w-rettung").replaceChildren(...zustand.regeln.rettungswuerfe.map(([k, n]) => el("button", {
    class: "mini", text: `${n} ${c.werte.rettung[k]}+`,
    onclick: () => wuerfeln({ art: "rettung", charakter_id: c.id, rettung: k, bonus: Number($("#w-bonus").value || 0) }),
  })));
  const sperre = handelnSperre(c);  // Hauptaktion, Gegnerzug, 0 LP (figur.js) – der Server prüft dasselbe
  $("#w-waffen").replaceChildren(...c.waffen.flatMap((w, i) => (w.name
    ? [el("button", { class: "mini", text: `🎯 ${w.name} ${zeichen(c.werte.waffen_angriff[i])}`, disabled: Boolean(sperre),
      title: sperre, onclick: () => angriffWuerfeln(i) })]
    : [])));
}

function wurfEintrag(w) {
  const erfolg = wurfErgebnisText(w);
  return el("li", { class: `wurf ${wurfKlasse(w)}` },
    el("div", { class: "oben" },
      el("span", { class: "wer", text: w.charakter_name || "Tisch" }),
      el("span", { class: "zeit", text: new Date(w.zeit * 1000).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" }) })),
    el("div", { class: "was", text: w.titel }),
    el("div", { class: "ergebnis" },
      el("b", { text: w.summe }),
      w.ziel != null ? el("span", { class: "ziel", text: `Ziel ${w.ziel}` }) : null,
      erfolg ? el("span", { class: "marke", text: erfolg }) : null),
    el("div", { class: "detail", text: wurfZeile(w) }),
    w.hinweis ? el("div", { class: "detail", text: w.hinweis }) : null,
    wurfExtras(w).map((t) => el("div", { class: "detail", text: t })));
}

function protokollEintragen(w) {
  const liste = $("#protokoll");
  liste.prepend(wurfEintrag(w));
  while (liste.children.length > 50) liste.lastChild.remove();
}

// ---------------------------------------------------------------- Live-Nachrichten

function nachricht(n) {
  tischNachricht(n);
  erzaehlungNachricht(n); // Erzählung mit KI-Spielleitung (erzaehlung.js)
  kampfNachricht(n); // Kampf-Tracker (kampf.js)
  galerieNachricht(n); // Galerie (galerie.js)
  archivNachricht(n); // beendete Abenteuer (archiv.js)
  sitzungNachricht(n); // Sitzung beenden/beginnen (sitzung.js)
  wikiNachricht(n); // Nachtrag ins Gedächtnis (wiki.js)
  zusatzNachricht(n); // Zusatzregeln und Hitze (zusatz.js)
  figurNachricht(n); // Meine Figur, Gruppe, Protokoll-Kopf (figur.js) – zuletzt: braucht Kampf und Runde
}

function tischNachricht(n) {
  if (n.typ === "zustand") {
    zustand.ich = n.ich;
    zustand.konten = new Map(n.konten.map((k) => [k.id, k.name]));
    document.body.classList.toggle("rolle-sl", istSl());
    $("#ich-name").textContent = n.ich.name;
    $("#ich-rolle").textContent = istSl() ? "· 🎬 Spielleitung" : "· 🎲 Spieler";
    $("#rolle-waehlen").hidden = !n.ich.sl_konto;
    if (n.ich.sprache) spracheSetzen(n.ich.sprache);
    else if (!$("#dlg-sprache")?.open) spracheFragen(); // Konto ohne Sprache (vor der Sprachwahl angemeldet)
    spracheAnzeigen();
    if (!istSl() && !$("#wiki").hidden) ansichtWechseln("bogen"); // das Wiki ist nur für die Spielleitung
    zustand.charaktere = new Map(n.charaktere.map((c) => [c.id, c]));
    $("#szene").titel.value = n.szene.titel;
    $("#szene").untertitel.value = n.szene.untertitel;
    $("#protokoll").replaceChildren();
    n.wuerfe.forEach(protokollEintragen);
    zustand.listenKennung = "";
    waehlen(zustand.charaktere.has(zustand.auswahl) ? zustand.auswahl : null);
  } else if (n.typ === "charakter") {
    const vorher = zustand.charaktere.get(n.charakter.id);
    zustand.charaktere.set(n.charakter.id, n.charakter);
    listeZeichnen();
    if (n.charakter.id === zustand.auswahl) {
      if (vorher?.besitzer !== n.charakter.besitzer) bogenZeichnen();  // Rechte haben sich geändert
      else bogenAktualisieren(n.charakter);
      wurfboxAktualisieren();
    }
  } else if (n.typ === "konten") {
    zustand.konten = new Map(n.konten.map((k) => [k.id, k.name]));
    listeZeichnen();
    if ($("#dlg-spieler").open) kontenLaden();
  } else if (n.typ === "geloescht") {
    zustand.charaktere.delete(n.id);
    if (zustand.auswahl === n.id) waehlen(null);
    else listeZeichnen();
  } else if (n.typ === "wurf") {
    protokollEintragen(n.wurf);
  } else if (n.typ === "protokoll_geleert") {
    $("#protokoll").replaceChildren();
  } else if (n.typ === "szene") {
    const f = $("#szene");
    if (!f.contains(document.activeElement)) {
      f.titel.value = n.szene.titel;
      f.untertitel.value = n.szene.untertitel;
    }
  }
}

// ---------------------------------------------------------------- Konten

async function kontenLaden() {
  const { konten } = await api("GET", "/api/konten");
  $("#konten-liste").replaceChildren(...konten.map((k) => {
    const sl = k.rolle === "sl";
    const knoepfe = k.id === zustand.ich.id ? [] : [
      el("button", { class: "mini leise", text: sl ? "→ Spieler" : "→ Spielleitung", onclick: async () => {
        if (!confirm(sl ? `${k.name} wieder zum Spieler machen?`
          : `${k.name} zur Spielleitung machen? Dann sieht ${k.name} alles, auch Gedächtnis, Plan und Entwürfe.`)) return;
        await api("PATCH", `/api/konten/${k.id}`, { rolle: sl ? "spieler" : "sl" }).catch(fehlerMelden);
      } }),
      el("button", { class: "mini leise", text: "Passwort", onclick: async () => {
        const pw = prompt(`Neues Passwort für ${k.name} (mind. 8 Zeichen):`);
        if (pw) await api("PATCH", `/api/konten/${k.id}`, { passwort: pw }).then(() => melden("Passwort geändert")).catch(fehlerMelden);
      } }),
      el("button", { class: "mini leise gefahr", text: "Löschen", onclick: async () => {
        if (confirm(`Konto „${k.name}“ löschen? Seine Figuren gehen an dich.`)) {
          await api("DELETE", `/api/konten/${k.id}`).catch(fehlerMelden);
        }
      } })];
    return el("li", {}, el("b", { text: k.name }), el("span", { class: "klein", text: sl ? "Spielleitung" : "Spieler" }), ...knoepfe);
  }));
}

// Sprache: bisher sind nur Anmeldung und Charaktererstellung übersetzt – hier die Teile des Tisches, die dazu gehören
function spracheAnzeigen() {
  $("#sprache-knopf").textContent = SPRACHE === "en" ? "🌐 EN" : "🌐 DE";
  $("#neu").textContent = tr("+ Neuer Charakter (geführt)", "+ New character (guided)");
}

function spracheFragen() {
  let d = $("#dlg-sprache");
  if (!d) {
    d = el("dialog", { id: "dlg-sprache" });
    // ✕ ohne Wahl: die angezeigte Sprache gilt – sonst fragte der Tisch bei jedem Neuverbinden wieder
    d.addEventListener("close", () => { if (!zustand.ich.sprache) spracheSpeichern(SPRACHE).then(() => { zustand.ich.sprache = SPRACHE; }).catch(fehlerMelden); });
    document.body.append(d);
  }
  d.replaceChildren(el("h2", {}, "Sprache · Language ", el("button", { class: "mini leise", text: "✕", onclick: () => d.close() })),
    spracheWahl((s) => {
      const vorher = zustand.ich.sprache;
      zustand.ich.sprache = s;  // sofort: sonst speichert „close“ (Escape) die alte Sprache hinterher
      spracheSpeichern(s).then(() => { spracheAnzeigen(); d.close(); })
        .catch((e) => { zustand.ich.sprache = vorher; fehlerMelden(e); });
    }));
  d.showModal();
}

function kontenEinrichten() {
  $("#sprache-knopf").addEventListener("click", spracheFragen);
  document.querySelectorAll("dialog [data-schliessen]").forEach((b) => b.addEventListener("click", () => b.closest("dialog").close()));
  $("#spieler-knopf").addEventListener("click", () => { kontenLaden().catch(fehlerMelden); $("#dlg-spieler").showModal(); });
  $("#passwort-knopf").addEventListener("click", () => $("#dlg-passwort").showModal());
  $("#abmelden").addEventListener("click", () => api("DELETE", "/api/anmeldung").then(() => { location.href = "/anmelden"; }));
  $("#konto-neu").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.target;
    try {
      await api("POST", "/api/konten", { name: f.name.value, passwort: f.passwort.value, rolle: f.rolle.value });
      melden(`${f.name.value} angelegt – Name und Passwort weitergeben`);
      f.reset();
    } catch (err) {
      melden(err.message, true);
    }
  });
  $("#passwort-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.target;
    try {
      await api("POST", "/api/ich/passwort", { alt: f.alt.value, neu: f.neu.value });
      f.reset();
      $("#dlg-passwort").close();
      melden("Passwort geändert – andere Geräte sind abgemeldet");
    } catch (err) {
      melden(err.message, true);
    }
  });
}

// Spielleitungs-Konten: leiten oder mitspielen? „Beides“ = zwei Tabs – dieser leitet, ein neuer spielt.
function modusWaehlen() {
  return new Promise((fertig) => {
    const d = el("dialog", { class: "modus-wahl" });
    const waehlen = (modus, zweiterTab) => {
      sessionStorage.setItem(MODUS, modus);
      if (zweiterTab && !window.open("/?modus=spieler", "_blank")) {
        alert("Der zweite Tab wurde blockiert – bitte Pop-ups für Dicetogether erlauben oder selbst öffnen: "
          + `${location.origin}/?modus=spieler`);
      }
      d.close();
      d.remove();
      fertig();
    };
    const knopf = (titel, text, modus, zweiterTab = false) => el("button", { class: "knopf", type: "button",
      onclick: () => waehlen(modus, zweiterTab) }, el("b", { text: titel }), el("span", { class: "klein", text }));
    d.append(el("h2", { text: "Wie bist du heute dabei?" }),
      knopf("🎬 Spielleitung", "Du leitest: Regie, Plan, Freigabe, Gegner, Gedächtnis – und berichtigst Bögen. "
        + "Für Figuren würfeln oder handeln geht hier nicht.", "sl"),
      knopf("🎲 Spieler", "Du spielst deine eigene Figur – ohne Einblick in Plan, Regie und Gedächtnis.", "spieler"),
      knopf("🎬 + 🎲 Beides", "Dieser Tab leitet, ein zweiter Tab öffnet sich für deine Figur.", "sl", true));
    d.addEventListener("cancel", (e) => e.preventDefault()); // Escape schließt nicht – erst wählen
    document.body.append(d);
    d.showModal();
  });
}

async function start() {
  if (ADRESS_MODUS) { // gemerkt ist er im Tab – aus der Adresse nur ihn entfernen
    const rest = new URLSearchParams(location.search);
    rest.delete("modus");
    history.replaceState(null, "", location.pathname + (rest.size ? `?${rest}` : "") + location.hash);
  }
  const [{ ich }, regeln] = await Promise.all([api("GET", "/api/anmeldung"), api("GET", "/api/regeln")]);
  if (ich?.sl_konto && !tabModus()) await modusWaehlen();
  $("#rolle-waehlen").addEventListener("click", () => { sessionStorage.removeItem(MODUS); location.reload(); });
  zustand.regeln = regeln;
  zustand.auswahl = localStorage.getItem("dicetogether-auswahl") || null;
  wurfboxBauen();
  kampfBauen();
  protokollKlappeEinrichten();  // figur.js
  kontenEinrichten();
  $("#neu").addEventListener("click", () => erschaffungStarten().catch(fehlerMelden));
  $("#szene").addEventListener("submit", (e) => {
    e.preventDefault();
    const f = e.target;
    api("PUT", "/api/szene", { titel: f.titel.value, untertitel: f.untertitel.value })
      .then(() => melden("Szene gesetzt"))
      .catch(fehlerMelden);
  });
  $("#leeren").addEventListener("click", () => {
    if (confirm("Würfelprotokoll für alle leeren? (Würfe in der Erzählung bleiben stehen – die leert man dort.)")) api("DELETE", "/api/wuerfe").catch(fehlerMelden);
  });
  verbinden(nachricht, (ok) => {
    $("#status").classList.toggle("an", ok);
    $("#status").title = ok ? "Live verbunden" : "Verbindung getrennt – verbinde neu …";
  });
}

document.addEventListener("DOMContentLoaded", start);
