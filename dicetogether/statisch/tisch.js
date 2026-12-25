// Dicetogether: Charakterbogen bearbeiten, würfeln, Szene setzen – alles live für alle Teilnehmer.
"use strict";

const zustand = { regeln: null, charaktere: new Map(), auswahl: null, tab: "uebersicht", listenKennung: "",
  ich: null, konten: new Map() };

const TABS = [
  ["uebersicht", tr("Übersicht", "Overview")], ["fertigkeiten", tr("Fertigkeiten", "Skills")], ["kampf", tr("Kampf", "Combat")],
  ["cyberware", "Cyberware"], ["ausruestung", tr("Ausrüstung", "Gear")], ["notizen", tr("Notizen", "Notes")],
];

const OHNE_NAMEN = tr("Ohne Namen", "Unnamed");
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

// Bogenfelder mit Begriffen aus dem Regelwerk: gespeichert wird deutsch – so erkennt der Server sie für die Regeln –,
// gezeigt und getippt in der Sprache der Seite. Eigene Namen bleiben, wie sie sind.
const klein = (s) => s.toLowerCase();
const teileTauschen = (s, map) => map.get(klein(s)) ?? s.split(/([\s,;/+]+)/).map((t) => map.get(klein(t)) ?? t).join("");
const FELDARTEN = [  // [Pfad, zeigen, speichern]
  [/^(vorzuege\.\d|hintergrund|ruestung\.name|(schwerpunkte|waffen|cyberware|griffbereit|verstaut)\.\w+\.name)$/, nameZeigen,
    (s) => nameTauschen(s, TEXTE.namenZurueck, TEXTE.einheitenZurueck, klein)],
  [/^cyberware\.\w+\.(typ|tarnung|wirkung)$/, (s) => TEXTE.cyberware.get(s) ?? s, (s) => TEXTE.cyberwareZurueck.get(klein(s)) ?? s],
  [/^schwerpunkte\.\w+\.wahl$/, (s) => teileTauschen(s, TEXTE.wahl), (s) => teileTauschen(s, TEXTE.wahlZurueck)],
  [/^waffen\.\w+\.(schaden|trauma_wuerfel)$/, wuerfelText, (s) => s.replace(/(\d*)d(\d+)/gi, "$1W$2")],
  [/^waffen\.\w+\.schock$/, schockText, (s) => s.replace(/AC/i, "RK")],
];
const feldart = (pfad) => (TEXTE ? FELDARTEN.find(([p]) => p.test(pfad)) : null);

function feldwert(eingabe) {
  if (eingabe.type === "checkbox") return eingabe.checked;
  if (eingabe.dataset.leerIstNull !== undefined && eingabe.value === "") return null;
  if (eingabe.type === "number") return eingabe.value === "" ? 0 : Number(eingabe.value);
  return feldart(eingabe.dataset.pfad)?.[2](eingabe.value) ?? eingabe.value;
}

function setzeFeld(eingabe, wert) {
  if (eingabe.type === "checkbox") eingabe.checked = Boolean(wert);
  else if (wert === null || wert === undefined) eingabe.value = "";
  else eingabe.value = feldart(eingabe.dataset.pfad)?.[1](String(wert)) ?? String(wert);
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
    e.title = pfad === "ep" ? tr("EP vergibt die Spielleitung", "The game master awards XP") : tr("Ändert sich nur beim Stufenaufstieg (⬆ / ＋)", "Only changes when you level up (⬆ / ＋)");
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
          el("button", { class: "mini leise", title: tr("Zeile entfernen", "Remove row"), text: "✕",
            onclick: () => strukturAendern({ pfad: `${name}.${z.rid}`, op: "entfernen" }) })))),
      el("button", { class: "mini", text: tr("+ Zeile", "+ Row"), onclick: () => strukturAendern({ pfad: name, op: "anhaengen" }) }),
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
      kasten(tr("Attribute", "Attributes"), el("div", { class: "attribute" }, r.attribute.map(([k, kurz, name]) =>
        el("div", { class: "attribut" },
          el("span", { class: "kuerzel", text: kurz, title: name }),
          eingabe(`attribute.${k}`, "number", { min: 3, max: 18 }),
          anzeige(tr("Mod.", "Mod."), `mods.${k}`, zeichen), steigernKnopf("attribut", k))))),
      kasten(tr("Rettungswürfe", "Saving throws"), el("div", { class: "anzeigen" },
        r.rettungswuerfe.map(([k, name]) => anzeige(name, `rettung.${k}`, (v) => `${v}+`)))),
    ),
    el("div", {},
      kasten(tr("Zustand", "Status"),
        el("div", { class: "paar" }, feld(tr("LP aktuell", "Current HP"), "lp.aktuell", "number"), feld(tr("LP max.", "Max. HP"), "lp.max", "number")),
        el("div", { class: "paar" }, feld(tr("Systembelastung", "System Strain"), "belastung", "number", { step: 0.25, min: 0 }),
          anzeige(tr("max. (KON + Lebensstil)", "max. (CON + lifestyle)"), "belastung_max")),
        anzeige(tr("dauerhaft durch Cyberware", "permanent from cyberware"), "belastung_dauerhaft"),
        feld(tr("Schwere Verletzungen", "Major Injuries"), "schwere_verletzungen", "textarea", { zeilen: 2 })),
      kasten(tr("⏳ Laufende Wirkungen", "⏳ Active effects"), el("div", { class: "wirkungen", "data-wirkungen": "" })),
      kasten(tr("⭐ Stufe & Erfahrung", "⭐ Level & experience"),
        el("div", { class: "ep-kasten", "data-ep-kasten": "" }),
        el("div", { class: "paar" }, feld(tr("Stufe", "Level"), "stufe", "number", { min: 1, max: 20 }), feld(tr("EP", "XP"), "ep", "number", { min: 0 })),
        el("div", { class: "paar" }, anzeige(tr("EP für nächste Stufe", "XP for next level"), "ep_naechste_stufe", (v) => v ?? "–"),
          anzeige(tr("Angriffsbonus", "Attack bonus"), "angriffsbonus", zeichen)),
        feld(tr("Vorzug „Treffsicher“ (Angriffsbonus = Stufe)", "Edge “On Target” (attack bonus = level)"), "auf_ziel", "checkbox"),
        el("details", { class: "klein ep-hilfe" }, el("summary", { text: tr("Wie bekomme ich EP und was bringen sie?", "How do I get XP and what is it good for?") }),
          el("p", { text: tr("EP vergibt die Spielleitung am Ende jeder Sitzung („🏁 Sitzung beenden“) – meist 2–4, mehr für erreichte Ziele und starke Szenen. Von Hand kann nur die Spielleitung das Feld „EP“ ändern.",
            "The game master awards XP at the end of every session (“🏁 End session”) – usually 2–4, more for goals you reached and great scenes. Only the game master can change the “XP” field by hand.") }),
          el("p", { text: tr("Reichen die EP für die nächste Stufe, erscheint „⬆ Stufe aufsteigen“: mehr LP (1W6 + KON-Modifikator, mit „Zäh“ +2), Fertigkeitspunkte zum Verteilen, bessere Rettungswürfe (−1), alle zwei Stufen Angriffsbonus +1, auf Stufe 2, 5, 7 und 10 ein neuer Schwerpunkt.",
            "Once you have enough XP for the next level, “⬆ Level up” appears: more HP (1d6 + CON modifier, +2 with “Hard To Kill”), skill points to spend, better saving throws (−1), attack bonus +1 every two levels, and a new Focus at levels 2, 5, 7 and 10.") }),
          el("p", { text: tr("Fertigkeitspunkte: Fertigkeit auf Stufe n kostet n+1 Punkte (ungeübt → 0 kostet 1). Höchststufe: bis Stufe 2 der Figur 1, bis 5 → 2, bis 8 → 3, danach 4. Ein Attribut +1 kostet 1, dann 2, 3 … Punkte (höchstens 5-mal). LP direkt mit EP kaufen geht nicht – sie steigen mit jeder Stufe. Attribute, Fertigkeiten, Stufe und LP max. sind sonst gesperrt.",
            "Skill points: raising a skill to level n costs n+1 points (untrained → 0 costs 1). Highest skill level: 1 up to character level 2, 2 up to level 5, 3 up to level 8, then 4. Raising an attribute by 1 costs 1 point, then 2, 3 … (5 times at most). You can't buy HP with XP – they grow with every level. Otherwise attributes, skills, level and max. HP are locked.") }))),
    ),
    el("div", {},
      kasten(tr("Vorzüge", "Edges"), [0, 1, 2].map((i) => el("div", {}, eingabe(`vorzuege.${i}`, "text", { platzhalter: tr(`${i + 1}. Vorzug`, `Edge ${i + 1}`) }),
        el("div", { class: "beschreibung", "data-beschreibung": `vorzug.${i}` }))),
        el("div", { "data-wunderkind": "" }, feld(tr("Wunderkind: das 18er-Attribut (+3)", "Prodigy: the attribute with 18 (+3)"), "wunderkind", "select",
          { optionen: [["", "–"], ...r.attribute.filter(([k]) => k !== "kon").map(([k, , name]) => [k, name])] }))),
      kasten(tr("Schwerpunkte", "Foci"), liste("schwerpunkte", [
        { feld: "name", titel: "Name" }, { feld: "stufe", titel: tr("St.", "Lvl"), art: "number", min: 1, max: 2, klasse: "schmal" },
        { feld: "wahl", titel: tr("Wahl", "Choice"), klasse: "mittel", platzhalter: tr("Fertigkeit/Attribut", "Skill/attribute") }]),
        el("div", { class: "beschreibung", "data-beschreibung": "schwerpunkte" })),
    ),
  );
}

function tabFertigkeiten() {
  return kasten(tr("Fertigkeiten (– = ungeübt)", "Skills (– = untrained)"), el("div", { class: "punkte-hinweis", "data-punkte": "" }),
    el("div", { class: "fertigkeiten" },
      zustand.regeln.fertigkeiten.map(([k, name]) => el("div", { class: "fertigkeit" },
        feld(name, `fertigkeiten.${k}`, "select", { optionen: STUFEN, leerIstNull: true }),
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
    b.title = tr(`Für ${preis} Fertigkeitspunkt${preis === 1 ? "" : "e"} steigern`, `Raise for ${preis} skill point${preis === 1 ? "" : "s"}`);
  });
  document.querySelectorAll("#bogen [data-punkte]").forEach((e) => {
    e.textContent = c.fertigkeitspunkte
      ? tr(`📈 ${c.fertigkeitspunkte} Fertigkeitspunkte zu verteilen – „＋“ neben Fertigkeit oder Attribut (Übersicht). Höchststufe jetzt: ${c.werte.max_fertigkeit}.`,
        `📈 ${c.fertigkeitspunkte} skill points to spend – “＋” next to a skill or attribute (Overview). Highest skill level for now: ${c.werte.max_fertigkeit}.`)
      : tr("Fertigkeitspunkte gibt es beim Stufenaufstieg.", "You get skill points when you level up.");
  });
  const finden = (tabelle, name) => Object.entries(tabelle || {}).find(([n]) => n.toLowerCase() === (name || "").trim().toLowerCase());
  document.querySelectorAll("#bogen [data-beschreibung]").forEach((e) => {
    const was = e.dataset.beschreibung;
    if (was === "schwerpunkte") {
      e.replaceChildren(...c.schwerpunkte.filter((s) => s.name).map((s) => {
        const t = finden(r.schwerpunkte, s.name);
        return el("p", {}, el("b", { text: `${nameZeigen(s.name)}: ` }),
          t ? t[1].slice(0, s.stufe).map((x, i) => `${tr("Stufe", "Level")} ${i + 1}: ${x}`).join(" ") : tr("eigener Schwerpunkt", "custom Focus"));
      }), ...c.werte.bogen_hinweise.map((h) => el("p", { class: "warnung", text: `⚠ ${uebersetzt(h)}` })));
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
    el("div", { class: "ep-zahl" }, el("b", { text: tr(`${c.ep} EP`, `${c.ep} XP`) }), el("span", { text: ziel != null ? tr(` / ${ziel} für Stufe ${c.stufe + 1}`, ` / ${ziel} for level ${c.stufe + 1}`) : tr(" – Höchststufe", " – highest level") })),
    balken,
    letzte ? el("div", { class: "klein ep-zuletzt", text: tr(`Zuletzt: +${letzte.ep} EP in Sitzung ${sitzungStand.letzte.nr}`, `Last: +${letzte.ep} XP in session ${sitzungStand.letzte.nr}`) + (letzte.grund ? ` – ${letzte.grund}` : "") }) : null,
    c.fertigkeitspunkte ? el("div", { class: "klein", text: tr(`📈 ${c.fertigkeitspunkte} Fertigkeitspunkte offen – im Reiter „Fertigkeiten“ oder mit ＋ an den Attributen verteilen.`,
      `📈 ${c.fertigkeitspunkte} skill points left – spend them in the “Skills” tab or with ＋ next to the attributes.`) }) : null,
    bereit && darf(c) ? el("button", { class: "knopf aufstieg", type: "button", text: tr(`⬆ Stufe ${c.stufe + 1} aufsteigen`, `⬆ Reach level ${c.stufe + 1}`),
      onclick: (ev) => { ev.currentTarget.disabled = true; api("POST", `/api/charaktere/${c.id}/aufstieg`).then((x) => melden(x.text)).catch(fehlerMelden); } })
      : el("div", { class: "klein", text: ziel != null ? tr(`Noch ${Math.max(0, ziel - c.ep)} EP bis zum Aufstieg.`, `${Math.max(0, ziel - c.ep)} XP to go until you level up.`) : "" })].filter(Boolean));
}

function tabKampf() {
  const kampf = () => zustand.regeln.fertigkeiten.filter(([k]) => zustand.regeln.kampf_fertigkeiten.includes(k));
  return el("div", {},
    kasten(tr("Rüstung", "Armor"),
      el("div", { class: "raster r5" },
        feld(tr("Rüstung", "Armor"), "ruestung.name"), feld(tr("RK Nah (Grund)", "AC melee (base)"), "ruestung.rk_nah", "number"),
        feld(tr("RK Fern (Grund)", "AC ranged (base)"), "ruestung.rk_fern", "number"), feld(tr("Abfangen", "Soak"), "ruestung.abfangen", "number"),
        feld(tr("Trauma-Schwelle", "Trauma Target"), "ruestung.trauma_schwelle", "number")),
      el("div", { class: "anzeigen" }, anzeige(tr("RK Nah inkl. GES", "AC melee incl. DEX"), "rk_nah"), anzeige(tr("RK Fern inkl. GES", "AC ranged incl. DEX"), "rk_fern"),
        anzeige(tr("Angriffsbonus", "Attack bonus"), "angriffsbonus", zeichen))),
    kasten(tr("Waffen", "Weapons"), el("div", { class: "aus-katalog" },
      el("button", { class: "mini", text: tr("+ Waffe aus dem Regelwerk", "+ Weapon from the rules"), onclick: () => katalogWaehlen(["waffen"], tr("Waffen", "Weapons")).catch(fehlerMelden) }),
      el("button", { class: "mini", text: tr("+ Rüstung aus dem Regelwerk", "+ Armor from the rules"), onclick: () => katalogWaehlen(["ruestungen"], tr("Rüstung", "Armor")).catch(fehlerMelden) })),
    liste("waffen", [
      { feld: "name", titel: "Name" },
      { feld: "schaden", titel: tr("Schaden", "Damage"), platzhalter: wuerfelText("1W6"), klasse: "mittel" },
      { feld: "schock", titel: tr("Schock", "Shock"), platzhalter: schockText("1/RK 15"), klasse: "mittel" },
      { feld: "trauma_wuerfel", titel: tr("Trauma-W.", "Trauma D."), platzhalter: wuerfelText("1W8"), klasse: "mittel" },
      { feld: "trauma_faktor", titel: "×", platzhalter: "2", klasse: "schmal" },
      { feld: "reichweite", titel: tr("Reichweite", "Range"), klasse: "mittel" },
      { feld: "munition", titel: tr("Mun.", "Ammo"), klasse: "schmal" },
      { feld: "fertigkeit", titel: tr("Fertigkeit", "Skill"), optionen: kampf },
      { feld: "attribut", titel: tr("Attr.", "Attr."), optionen: attributOptionen },
    ], (i) => (darf(aktuell()) ? el("button", { class: "mini", text: "🎯", title: tr("Angriff würfeln", "Roll attack"), onclick: () => angriffWuerfeln(i) }) : null)),
    el("p", { class: "klein", text: tr("🎯 würfelt Angriff, Schaden und Trauma-Würfel auf einmal. Das Ziel (Gegner oder RK) wählst du rechts beim Würfeln.",
      "🎯 rolls attack, damage and Trauma Die in one go. Pick the target (enemy or AC) on the right where you roll.") })),
  );
}

function tabCyberware() {
  return kasten("Cyberware", el("div", { class: "aus-katalog" },
    el("button", { class: "mini", text: tr("+ Cyberware aus dem Regelwerk", "+ Cyberware from the rules"), onclick: () => katalogWaehlen(["cyberware"], "Cyberware").catch(fehlerMelden) })),
  liste("cyberware", [
    { feld: "name", titel: "Name" }, { feld: "typ", titel: tr("Typ", "Type"), klasse: "mittel" },
    { feld: "tarnung", titel: tr("Tarnung", "Concealment"), klasse: "mittel" },
    { feld: "belastung", titel: tr("Belast.", "Strain"), art: "number", step: 0.25, min: 0, klasse: "schmal" },
    { feld: "kosten", titel: tr("Kosten $", "Cost $"), art: "number", min: 0, klasse: "mittel" },
    { feld: "wirkung", titel: tr("Wirkung", "Effect") },
  ]), el("div", { class: "anzeigen" }, anzeige(tr("Systembelastung dauerhaft", "Permanent System Strain"), "belastung_dauerhaft"),
    anzeige(tr("Wartung $/Monat (5 %)", "Maintenance $/month (5%)"), "cyber_wartung")));
}

const freitexte = (reiter) => zustand.regeln.freitexte.filter(([, , r]) => r === reiter)
  .map(([k, titel]) => kasten(titel, feld("", k, "textarea", { zeilen: 4 })));

function tabAusruestung() {
  const gegenstand = [{ feld: "name", titel: tr("Gegenstand", "Item") }, { feld: "last", titel: tr("Last", "Enc."), art: "number", min: 0, klasse: "schmal" }];
  // 💊 an Medikamenten und Pflastern: verbrauchen, die Wirkung trägt der Server ein (sichtbar je nach werte.benutzbar)
  const benutzenKnopf = (ort) => (i) => {
    const b = el("button", { class: "mini", // Symbol und Hinweis setzt werteZeigen je nach Gegenstand
      onclick: () => benutzen(aktuell(), aktuell()[ort][i].name, b.dataset.art === "med").catch(fehlerMelden) });
    b.dataset.benutzbar = `${ort}.${i}`;
    return b;
  };
  return el("div", { class: "raster r2" },
    el("div", { class: "aus-katalog" }, el("button", { class: "mini", text: tr("+ Ausrüstung aus dem Regelwerk", "+ Gear from the rules"),
      onclick: () => katalogWaehlen(["ausruestung", "medikamente", "waffen", "ruestungen"], tr("Ausrüstung", "Gear")).catch(fehlerMelden) }),
      el("a", { class: "mini knopf leise", href: "/api/regelwerk.pdf", target: "_blank", rel: "noopener", text: tr("Regelwerk (PDF) ↗", "Rulebook (PDF) ↗") }),
      darfBearbeiten(aktuell()) ? el("button", { class: "mini", type: "button", text: tr("📋 Regelcheck", "📋 Rules check"),
        onclick: () => regelcheckZeigen(zustand.auswahl, true).catch(fehlerMelden) }) : null),
    kasten(tr("Griffbereit", "Readied"), el("div", { class: "anzeigen" }, anzeige(tr("max. (STÄ ÷ 2)", "max. (STR ÷ 2)"), "max_griffbereit")), liste("griffbereit", gegenstand, benutzenKnopf("griffbereit"))),
    kasten(tr("Verstaut (Rucksack)", "Stowed (backpack)"), el("div", { class: "anzeigen" }, anzeige(tr("Last", "Enc."), "last_verstaut"), anzeige(tr("max. (STÄ)", "max. (STR)"), "max_last")), liste("verstaut", gegenstand, benutzenKnopf("verstaut"))),
    kasten(tr("Geld & Lebensstil", "Money & lifestyle"), el("div", { class: "paar" }, feld(tr("Geld $", "Money $"), "geld", "number"),
      feld(tr("Lebensstil-Mod.", "Lifestyle mod."), "lebensstil_mod", "number", { min: -5, max: 5 }))),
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
    bogen.replaceChildren(el("p", { class: "hinweis", text: tr("Links einen Charakter wählen oder neu anlegen.", "Pick a character on the left or create a new one.") }));
    return;
  }
  const bearbeitbar = darfBearbeiten(c);
  bogen.replaceChildren(
    el("div", { class: "bogenkopf" },
      feld("Name", "name", "text", { feldklasse: "name" }), feld(tr("Spieler", "Player"), "spieler"), feld(tr("Hintergrund", "Background"), "hintergrund"),
      el("div", { class: "aktionen" },
        istSl() ? besitzerAuswahl(c) : null,
        bearbeitbar ? el("a", { class: "knopf leise", href: `/api/charaktere/${c.id}/pdf?sprache=${SPRACHE}`, target: "_blank", rel: "noopener", text: tr("PDF ↗", "PDF ↗") }) : null,
        bearbeitbar ? el("button", { class: "knopf gefahr", text: tr("Löschen", "Delete"), onclick: loeschen }) : null)),
    ...(bearbeitbar ? [] : [el("div", { class: "nur-lesen-hinweis",
      text: tr(`Gehört ${zustand.konten.get(c.besitzer) || "jemand anderem"} – du kannst den Bogen nur ansehen.`,
        `Belongs to ${zustand.konten.get(c.besitzer) || "someone else"} – you can only view this sheet.`) })]),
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
  const s = el("select", { "aria-label": tr("Gehört", "Belongs to"), title: tr("Wem gehört die Figur? (darf sie bearbeiten und würfeln)", "Who owns this character? (may edit it and roll for it)"),
    onchange: () => api("PUT", `/api/charaktere/${c.id}/besitzer`, { konto_id: s.value }).catch(fehlerMelden) },
  [...zustand.konten].map(([id, name]) => el("option", { value: id, text: tr(`Gehört: ${name}`, `Belongs to: ${name}`) })));
  if (!zustand.konten.has(c.besitzer)) s.prepend(el("option", { value: "", text: tr("Gehört: niemandem", "Belongs to: nobody") }));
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
    el("div", { class: "wirkung-kopf" }, el("b", { text: `💊 ${nameZeigen(x.name)}` }), el("span", { class: "wirkung-dauer", text: `⏳ ${uebersetzt(a.dauer)}` }),
      darfEnden ? el("button", { class: "mini leise", type: "button", text: tr("⏹ Jetzt beenden", "⏹ End now"), title: tr("Wirkung endet jetzt – Folgen werden sofort eingetragen", "The effect ends now – its aftermath is entered right away"),
        onclick: () => api("POST", `/api/charaktere/${c.id}/wirkung_ende`, { rid: x.rid }).then((r) => melden(r.text)).catch(fehlerMelden) }) : null),
    x.solange ? el("div", { class: "klein", text: uebersetzt(x.solange) }) : null,
    x.je_runde ? el("div", { class: "wirkung-folge", text: tr(`☠ ${wuerfelText(x.je_runde)} Schaden zu Beginn jeder Kampfrunde`, `☠ ${wuerfelText(x.je_runde)} damage at the start of every combat round`) }) : null,
    a.folgen ? el("div", { class: "wirkung-folge", text: `${tr("Danach", "Afterwards")}: ${uebersetzt(a.folgen)}` }) : null); })
    : [el("div", { class: "klein", text: tr("Keine – Medikamente und Drogen erscheinen hier, sobald sie benutzt werden.", "None – medicine and drugs show up here once they are used.") })]));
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
    b.title = art === "med" ? tr("Benutzen – wird abgezogen, Wirkung eingetragen", "Use – takes one off and enters the effect") : tr("Verbrauchen – eins weniger", "Use up – one less");
  });
};

// Medikament/Pflaster benutzen – bei sich selbst oder (mehrere Figuren am Tisch) bei jemand anderem
async function benutzen(c, name, mitZiel) {
  const andere = [...zustand.charaktere.values()].filter((x) => x.id !== c.id).sort(nachName);
  let ziel = c.id;
  if (mitZiel && andere.length) {
    ziel = await zielWaehlen(tr(`${nameZeigen(name)} benutzen – bei wem?`, `Use ${nameZeigen(name)} – on whom?`), [c, ...andere]);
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
        text: `${i || !selbst ? "" : tr("Selbst: ", "Yourself: ")}${f.name || OHNE_NAMEN} (${f.lp.aktuell}/${f.lp.max} ${tr("LP", "HP")})`,
        onclick: () => { d.close(); fertig(f.id); } }))),
      el("button", { class: "knopf leise", type: "button", text: tr("Abbrechen", "Cancel"), onclick: () => d.close() }));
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
      el("b", { text: c.name || OHNE_NAMEN }),
      el("span", { text: `${tr("LP", "HP")} ${c.lp.aktuell}/${c.lp.max} · ${tr("St.", "Lvl")} ${c.stufe} · ${zustand.konten.get(c.besitzer) || c.spieler || "—"}` }),
      ...c.wirkungen.map((x, i) => { const a = c.werte.wirkungen[i]; return el("span", { class: `wirkung-chip ${a.gefahr ? "gefahr" : ""}`,
        text: [`💊 ${nameZeigen(x.name)}`, uebersetzt(a.dauer), a.folgen && `${tr("danach", "then")} ${uebersetzt(a.folgen)}`,
          x.je_runde && `${wuerfelText(x.je_runde)}/${tr("Runde", "round")}`].filter(Boolean).join(" · ") }); })));
  const eigene = sortiert.filter(darfBearbeiten);  // Spielleitung: alle (zum Berichtigen)
  const fremde = sortiert.filter((c) => !darfBearbeiten(c));
  $("#charaktere").replaceChildren(
    ...(istSl() ? [] : [el("h3", { text: tr("Meine Figuren", "My characters") })]), ...eigene.map(eintrag),
    ...(fremde.length ? [el("h3", { text: tr("Die Gruppe", "The group") }), ...fremde.map(eintrag)] : []));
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
  if (!c || !confirm(tr(`„${c.name}“ wirklich löschen? Das lässt sich nicht rückgängig machen.`, `Really delete “${c.name}”? This can't be undone.`))) return;
  await api("DELETE", `/api/charaktere/${c.id}`).catch(fehlerMelden);
}

// ---------------------------------------------------------------- Würfeln

const eigeneAuswahl = () => (darf(aktuell()) ? zustand.auswahl : null);  // die Spielleitung würfelt nie für Figuren
const wuerfeln = (daten) => api("POST", "/api/wuerfe", daten).catch(fehlerMelden);
const zahlOderNull = (id) => $(id).value || null;

function angriffWuerfeln(waffe) {
  wuerfeln({ art: "angriff", charakter_id: zustand.auswahl, waffe,
    ziel: zahlOderNull("#w-rk"), ziel_gegner: $("#w-ziel-gegner").value || null });
}

// Die Würfelbox wird je Rolle einmal gebaut; bei Änderungen am Charakter werden nur Name und Waffen neu gefüllt –
// Ziel und RK bleiben stehen. Proben würfeln Spieler nicht von sich aus: Die verlangten stehen darüber (proben.js).
function wurfboxBauen() {
  $("#wurfbox").dataset.rolle = istSl() ? "sl" : "spieler";
  $("#wurfbox").replaceChildren(...(istSl() ? wurfboxLeitung() : [
    el("p", { class: "klein", text: tr("Schreib, was deine Figur tut. Braucht es eine Probe, erscheint hier der Knopf dafür.", "Write what your character does. If it takes a check, the button for it shows up here.") }),
    el("div", { id: "w-mit-charakter" },
      el("h3", {}, tr("Angriff (W20) ", "Attack (d20) "), el("span", { class: "klein", id: "w-fuer" })),
      el("label", { class: "feld" }, el("span", { text: tr("Ziel", "Target") }), el("select", { id: "w-ziel-gegner", onchange: zielAuswahlAktualisieren })),
      el("label", { class: "feld" }, el("span", { text: tr("RK des Ziels (optional)", "Target's AC (optional)") }), el("input", { id: "w-rk", type: "number", min: 0, max: 40 })),
      el("div", { class: "waffen-knoepfe", id: "w-waffen" }))]));
}

function wurfboxAktualisieren() {
  if (!zustand.ich) return;
  if ($("#wurfbox").dataset.rolle !== (istSl() ? "sl" : "spieler")) {
    wurfboxBauen();
    if (istSl()) verlangenFigurenAktualisieren();
    else zielAuswahlAktualisieren();
  }
  if (istSl()) return;
  const c = darf(aktuell()) ? aktuell() : null;
  $("#w-mit-charakter").hidden = !c;
  if (!c) return;
  $("#w-fuer").textContent = tr(`für ${c.name || OHNE_NAMEN}`, `for ${c.name || OHNE_NAMEN}`);
  const sperre = handelnSperre(c);  // Hauptaktion, Gegnerzug, 0 LP (figur.js) – der Server prüft dasselbe
  $("#w-waffen").replaceChildren(...c.waffen.flatMap((w, i) => (w.name
    ? [el("button", { class: "mini", text: `🎯 ${nameZeigen(w.name)} ${zeichen(c.werte.waffen_angriff[i])}`, disabled: Boolean(sperre),
      title: sperre, onclick: () => angriffWuerfeln(i) })]
    : [])));
}

function wurfEintrag(w) {
  const erfolg = wurfErgebnisText(w);
  return el("li", { class: `wurf ${wurfKlasse(w)}` },
    el("div", { class: "oben" },
      el("span", { class: "wer", text: w.charakter_name || tr("Tisch", "Table") }),
      el("span", { class: "zeit", text: new Date(w.zeit * 1000).toLocaleTimeString(tr("de-DE", "en-US"), { hour: "2-digit", minute: "2-digit" }) })),
    el("div", { class: "was", text: wurfTitel(w) }),
    el("div", { class: "ergebnis" },
      el("b", { text: w.summe }),
      w.ziel != null ? el("span", { class: "ziel", text: tr(`Ziel ${w.ziel}`, `Target ${w.ziel}`) }) : null,
      erfolg ? el("span", { class: "marke", text: erfolg }) : null),
    el("div", { class: "detail", text: wurfZeile(w) }),
    w.hinweis ? el("div", { class: "detail", text: uebersetzt(w.hinweis) }) : null,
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
  probenNachricht(n); // verlangte Proben und Zustände – vor der Erzählung, die sie mitzeichnet (proben.js)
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
    $("#ich-rolle").textContent = istSl() ? tr("· 🎬 Spielleitung", "· 🎬 Game master") : tr("· 🎲 Spieler", "· 🎲 Player");
    $("#rolle-waehlen").hidden = !n.ich.sl_konto;
    if (n.ich.sprache) spracheWechseln(n.ich.sprache);  // auf einem anderen Gerät umgestellt
    else if (!$("#dlg-sprache")?.open) spracheFragen(); // Konto ohne Sprache (vor der Sprachwahl angemeldet)
    spracheAnzeigen();
    if (n.ich.neues === $("#dlg-neues").dataset.stand) neuesZeigen();
    else if (n.ich.neues) melden(tr("Dicetogether wurde aktualisiert – bitte die Seite neu laden.", "Dicetogether has been updated – please reload the page."));  // Tab von vor dem Update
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
      el("button", { class: "mini leise", text: sl ? tr("→ Spieler", "→ Player") : tr("→ Spielleitung", "→ Game master"), onclick: async () => {
        if (!confirm(sl ? tr(`${k.name} wieder zum Spieler machen?`, `Make ${k.name} a player again?`)
          : tr(`${k.name} zur Spielleitung machen? Dann sieht ${k.name} alles, auch Gedächtnis, Plan und Entwürfe.`,
            `Make ${k.name} a game master? ${k.name} will then see everything, including memory, plan and drafts.`))) return;
        await api("PATCH", `/api/konten/${k.id}`, { rolle: sl ? "spieler" : "sl" }).catch(fehlerMelden);
      } }),
      el("button", { class: "mini leise", text: tr("Passwort", "Password"), onclick: async () => {
        const pw = prompt(tr(`Neues Passwort für ${k.name} (mind. 8 Zeichen):`, `New password for ${k.name} (at least 8 characters):`));
        if (pw) await api("PATCH", `/api/konten/${k.id}`, { passwort: pw }).then(() => melden(tr("Passwort geändert", "Password changed"))).catch(fehlerMelden);
      } }),
      el("button", { class: "mini leise gefahr", text: tr("Löschen", "Delete"), onclick: async () => {
        if (confirm(tr(`Konto „${k.name}“ löschen? Seine Figuren gehen an dich.`, `Delete the account “${k.name}”? Its characters go to you.`))) {
          await api("DELETE", `/api/konten/${k.id}`).catch(fehlerMelden);
        }
      } })];
    return el("li", {}, el("b", { text: k.name }), el("span", { class: "klein", text: sl ? tr("Spielleitung", "Game master") : tr("Spieler", "Player") }), ...knoepfe);
  }));
}

function spracheAnzeigen() {
  $("#sprache-knopf").textContent = SPRACHE === "en" ? "🌐 EN" : "🌐 DE";
}

function spracheFragen() {
  let d = $("#dlg-sprache");
  if (!d) {
    d = el("dialog", { id: "dlg-sprache" });
    // ✕ ohne Wahl: die angezeigte Sprache gilt – sonst fragte der Tisch bei jedem Neuverbinden wieder
    d.addEventListener("close", () => { if (!zustand.ich.sprache) spracheSpeichern(SPRACHE).then(() => { zustand.ich.sprache = SPRACHE; }).catch(fehlerMelden); });
    document.body.append(d);
  }
  d.replaceChildren(el("h2", {}, "Sprache · Language ", el("button", { class: "mini leise", text: "✕", onclick: () => d.close() })), // nicht übersetzen
    spracheWahl((s) => {
      const vorher = zustand.ich.sprache;
      zustand.ich.sprache = s;  // sofort: sonst speichert „close“ (Escape) die alte Sprache hinterher
      api("PUT", "/api/ich/sprache", { sprache: s }).then(() => { d.close(); spracheWechseln(s); })
        .catch((e) => { zustand.ich.sprache = vorher; fehlerMelden(e); });
    }));
  d.showModal();
}

// „Was ist neu“ (#dlg-neues): einmal von selbst nach einer Neuerung, sonst über 📣. Schließen = gelesen.
function neuesZeigen() {
  const anderes = document.querySelector("dialog[open]:not(#dlg-neues)");
  if (anderes) anderes.addEventListener("close", neuesZeigen, { once: true });  // eins nach dem anderen
  else if (!$("#dlg-neues").open) $("#dlg-neues").showModal();
}

function kontenEinrichten() {
  $("#neues-knopf").addEventListener("click", neuesZeigen);
  $("#dlg-neues").addEventListener("close", () => {
    if (zustand.ich.neues === $("#dlg-neues").dataset.stand) api("PUT", "/api/ich/neues").then(() => { zustand.ich.neues = null; }).catch(fehlerMelden);
  });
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
      melden(tr(`${f.name.value} angelegt – Name und Passwort weitergeben`, `${f.name.value} created – pass on the name and password`));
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
      melden(tr("Passwort geändert – andere Geräte sind abgemeldet", "Password changed – other devices have been logged out"));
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
        alert(tr("Der zweite Tab wurde blockiert – bitte Pop-ups für Dicetogether erlauben oder selbst öffnen: ",
          "The second tab was blocked – please allow pop-ups for Dicetogether or open it yourself: ") + `${location.origin}/?modus=spieler`);
      }
      d.close();
      d.remove();
      fertig();
    };
    const knopf = (titel, text, modus, zweiterTab = false) => el("button", { class: "knopf", type: "button",
      onclick: () => waehlen(modus, zweiterTab) }, el("b", { text: titel }), el("span", { class: "klein", text }));
    d.append(el("h2", { text: tr("Wie bist du heute dabei?", "How are you joining today?") }),
      knopf(tr("🎬 Spielleitung", "🎬 Game master"), tr("Du leitest: Regie, Plan, Freigabe, Gegner, Gedächtnis – und berichtigst Bögen. Für Figuren würfeln oder handeln geht hier nicht.",
        "You run the game: directing, plan, approval, enemies, memory – and you correct sheets. You can't roll or act for characters here."), "sl"),
      knopf(tr("🎲 Spieler", "🎲 Player"), tr("Du spielst deine eigene Figur – ohne Einblick in Plan, Regie und Gedächtnis.",
        "You play your own character – without seeing the plan, directing and memory."), "spieler"),
      knopf(tr("🎬 + 🎲 Beides", "🎬 + 🎲 Both"), tr("Dieser Tab leitet, ein zweiter Tab öffnet sich für deine Figur.", "This tab runs the game, a second tab opens for your character."), "sl", true));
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
  if (ich?.sprache && spracheWechseln(ich.sprache)) return;
  document.documentElement.lang = SPRACHE;
  seiteUebersetzen();
  spracheAnzeigen(); // auch schon hinter der Frage „leiten oder mitspielen?“
  if (ich?.sl_konto && !tabModus()) await modusWaehlen();
  $("#rolle-waehlen").addEventListener("click", () => { sessionStorage.removeItem(MODUS); location.reload(); });
  zustand.regeln = regeln;
  texteSetzen(regeln.englisch);
  zustand.auswahl = localStorage.getItem("dicetogether-auswahl") || null;
  new ResizeObserver(([e]) => document.documentElement.style.setProperty("--kopf", `${e.target.offsetHeight}px`)).observe($(".kopf"));
  kampfBauen();
  protokollKlappeEinrichten();  // figur.js
  kontenEinrichten();
  $("#neu").addEventListener("click", () => erschaffungStarten().catch(fehlerMelden));
  $("#szene").addEventListener("submit", (e) => {
    e.preventDefault();
    const f = e.target;
    api("PUT", "/api/szene", { titel: f.titel.value, untertitel: f.untertitel.value })
      .then(() => melden(tr("Szene gesetzt", "Scene set")))
      .catch(fehlerMelden);
  });
  $("#leeren").addEventListener("click", () => {
    if (confirm(tr("Würfelprotokoll für alle leeren? (Würfe in der Erzählung bleiben stehen – die leert man dort.)",
      "Clear the dice log for everyone? (Rolls in the story stay – you clear them there.)"))) api("DELETE", "/api/wuerfe").catch(fehlerMelden);
  });
  verbinden(nachricht, (ok) => {
    $("#status").classList.toggle("an", ok);
    $("#status").title = ok ? tr("Live verbunden", "Connected live") : tr("Verbindung getrennt – verbinde neu …", "Connection lost – reconnecting …");
  });
}

document.addEventListener("DOMContentLoaded", start);
