// Geführte Charaktererstellung nach dem Regelwerk (Cities Without Number). Der Server würfelt offen (Protokoll) und
// prüft am Ende alles nach; hier wird die Auswahl Schritt für Schritt zusammengestellt.
// Nutzt el, api, melden, zustand, waehlen aus tisch.js / gemeinsam.js.
"use strict";

const SCHRITTE = ["Start", "Attribute", "Hintergrund", "Vorzüge", "Schwerpunkt", "Fertigkeiten", "Ausrüstung", "Cyberware", "Fertig"];
const KOERPER = ["str", "ges", "kon"], GEIST = ["int", "wei", "cha"];
let E = null; // Zustand des Assistenten
let KAT = null; // Regelkatalog vom Server

const fertName = (k) => zustand.regeln.fertigkeiten.find(([x]) => x === k)?.[1] || k;
const attrName = (k) => zustand.regeln.attribute.find(([x]) => x === k)?.[2] || k;
const alleFert = () => zustand.regeln.fertigkeiten;
const kampfFert = () => zustand.regeln.kampf_fertigkeiten.map((k) => [k, fertName(k)]);
const mod = (w) => (w <= 3 ? -2 : w <= 7 ? -1 : w <= 13 ? 0 : w <= 17 ? 1 : 2);
const dollar = (n) => `${n.toLocaleString("de-DE")} $`;
const TOKEN = { stat1: "+1 auf ein Attribut", koerper2: "+2 körperlich", geist2: "+2 geistig",
  kampf: "Kampffertigkeit nach Wahl", fertigkeit: "Fertigkeit nach Wahl" };
const tokenText = (t) => TOKEN[t] || fertName(t);

function auswahl(optionen, wert, beiAenderung, leer = "– wählen –") {
  const s = el("select", { onchange: () => { beiAenderung(s.value); zeichnen(); } },
    leer !== null ? el("option", { value: "", text: leer }) : null,
    optionen.map(([v, t]) => el("option", { value: v, text: t })));
  s.value = wert ?? "";
  return s;
}

async function erschaffungStarten() {
  KAT = KAT || await api("GET", "/api/regelwerk?v=2");
  E = { schritt: 0, name: "", ziele: "", methode: "", wurf: null, vierzehn: "", verteilt: {}, hg: "", hgArt: "",
    lernWahl: ["", ""], wuerfe: [], vorzuege: [], vorzugWahl: {}, schwerpunkte: [], fokusWahl: {}, bonus: "",
    ersatz: {}, ausr: "paket", paket: "", einkauf: [], startteil: "", cyber: [] };
  let d = $("#dlg-erschaffung");
  if (!d) {
    d = el("dialog", { id: "dlg-erschaffung", class: "breit" });
    document.body.append(d);
  }
  zeichnen();
  d.showModal();
}

// ---------------------------------------------------------------- Berechnung aus dem Zustand

function berechnen() {
  const grund = {}, steig = {};
  for (const [k] of zustand.regeln.attribute) {
    grund[k] = E.methode === "wuerfeln" && E.wurf ? E.wurf[k] : Number(E.verteilt[k] || 0);
    steig[k] = 0;
  }
  if (E.methode === "wuerfeln" && E.vierzehn) grund[E.vierzehn] = 14;
  const hg = KAT.hintergruende.find((h) => h.key === E.hg);
  const picks = [{ f: hg?.frei, quelle: "Hintergrund", wahl: "frei" }];
  if (hg && E.hgArt === "schnell") hg.schnell.forEach((f, i) => picks.push({ f, quelle: "Schnellauswahl", wahl: `schnell${i}` }));
  if (hg && E.hgArt === "waehlen") E.lernWahl.forEach((f, i) => picks.push({ f, quelle: "Lernen", wahl: `lern${i}` }));
  if (hg && E.hgArt === "wuerfeln") {
    E.wuerfe.forEach((w, i) => {
      if (!w.token) return;
      if (w.token === "stat1" || w.token === "koerper2" || w.token === "geist2") {
        (w.attr || []).forEach((a) => { if (a) steig[a] += 1; });
      } else picks.push({ f: w.token, quelle: `Wurf ${i + 1}`, wahl: `wurf${i}` });
    });
  }
  // Außenseiter-Regel vor „Wunderkind“ (wie auf dem Server)
  const vor = {};
  for (const k in grund) vor[k] = Math.min(18, grund[k] + steig[k]);
  const attr = { ...vor };
  for (const v of E.vorzuege) {
    const vz = KAT.vorzuege.find((x) => x.key === v);
    if (vz?.fertigkeit) picks.push({ f: vz.fertigkeit, quelle: vz.name, wahl: `vz_${v}` });
    if (v === "wunderkind" && E.vorzugWahl.wunderkind_attr) attr[E.vorzugWahl.wunderkind_attr] = 18;
  }
  // Wahl-Schlüssel je Schwerpunkt und Stufe (nicht nach Position – sonst rutschen Wahlen beim Entfernen weiter)
  const stufen = {};
  E.schwerpunkte.forEach((s) => {
    const sp = KAT.schwerpunkte.find((x) => x.key === s);
    if (!sp) return;
    stufen[s] = (stufen[s] || 0) + 1;
    (sp.fertigkeiten[Math.min(stufen[s], sp.fertigkeiten.length) - 1] || []).forEach((f, j) =>
      picks.push({ f, quelle: sp.name, wahl: `sp_${s}_${stufen[s]}_${j}`, nurNichtKampf: s === "spezialist" }));
  });
  if (E.bonus) picks.push({ f: E.bonus, quelle: "Bonusfertigkeit", wahl: "bonus" });
  // Wahlen auflösen (kampf/fertigkeit/„a|b“), dann Stufen zählen – mehr als Stufe 1 geht zum Start nicht
  const fert = {}, offen = [], ueberlauf = [];
  picks.forEach((p) => {
    let f = p.f;
    if (!f) return;
    if (f === "kampf" || f === "fertigkeit" || f.includes("|")) f = E.vorzugWahl[p.wahl] || "";
    if (!f) { offen.push(p); return; }
    if (fert[f] === 1) {
      const ersatz = E.ersatz[p.wahl];
      if (!ersatz || fert[ersatz] === 1) { ueberlauf.push({ wahl: p.wahl, f, quelle: p.quelle }); return; }
      f = ersatz;
    }
    fert[f] = fert[f] === undefined ? 0 : 1;
  });
  const aussenseiter = Object.values(vor).reduce((s, w) => s + mod(w), 0) <= -1;
  const vorzugSoll = aussenseiter ? 3 : 2;
  const bonusSp = new Set(E.schwerpunkte.filter((k) => KAT.schwerpunkte.find((s) => s.key === k)?.bonus_schwerpunkt)).size;
  const fokusSoll = 1 + E.vorzuege.filter((v) => v === "fokussiert").length + bonusSp;
  return { grund, steig, attr, fert, offen, ueberlauf, aussenseiter, vorzugSoll, fokusSoll };
}

// ---------------------------------------------------------------- Schritte

function schrittStart() {
  return el("div", {},
    el("p", { text: "Der Assistent führt durch die Erstellung nach dem Regelwerk. Würfe macht der Server – sie stehen offen im Protokoll." }),
    el("label", { class: "feld" }, el("span", { text: "Name" }),
      el("input", { value: E.name, maxlength: 80, oninput: (e) => { E.name = e.target.value; knopfPruefen(); } })),
    el("label", { class: "feld" }, el("span", { text: "Ziel – was treibt die Figur an? (Geld, Rache, eine bessere Welt …)" }),
      el("textarea", { rows: 2, text: E.ziele, oninput: (e) => { E.ziele = e.target.value; } })));
}

async function attributeWuerfeln() {
  E.wurf = (await api("POST", "/api/erschaffung/wurf", { art: "attribute" })).attribute;
  E.methode = "wuerfeln";
  E.vierzehn = "";
  zeichnen();
}

function schrittAttribute(b) {
  const attrs = zustand.regeln.attribute;
  const methode = el("div", { class: "paar" },
    el("button", { class: E.methode === "wuerfeln" ? "knopf aktiv" : "knopf", disabled: Boolean(E.wurf),
      text: E.wurf ? "🎲 gewürfelt (steht im Protokoll)" : "🎲 3W6 der Reihe nach würfeln",
      onclick: () => attributeWuerfeln().catch(fehlerMelden) }),
    el("button", { class: E.methode === "verteilen" ? "knopf aktiv" : "knopf", text: "14 / 12 / 11 / 10 / 9 / 7 verteilen",
      disabled: Boolean(E.wurf), onclick: () => { E.methode = "verteilen"; E.verteilt = {}; zeichnen(); } }));
  let inhalt = null;
  if (E.methode === "wuerfeln" && E.wurf) {
    inhalt = el("div", {},
      el("div", { class: "attribute" }, attrs.map(([k, kurz]) => el("div", { class: "attribut" },
        el("span", { class: "kuerzel", text: kurz }), el("b", { text: String(b.grund[k]) }), el("span", { class: "klein", text: zeichen(mod(b.grund[k])) })))),
      el("label", { class: "feld" }, el("span", { text: "Ein Attribut darf auf 14 gesetzt werden" }),
        auswahl(attrs.map(([k, , n]) => [k, `${n} (${E.wurf[k]} → 14)`]), E.vierzehn, (v) => { E.vierzehn = v; }, "– keins –")));
  } else if (E.methode === "verteilen") {
    const frei = (k) => KAT.standardwerte.filter((w) => !Object.entries(E.verteilt).some(([a, x]) => a !== k && Number(x) === w)
      || Number(E.verteilt[k]) === w);
    inhalt = el("div", { class: "raster r3" }, attrs.map(([k, , n]) => el("label", { class: "feld" }, el("span", { text: n }),
      auswahl([...new Set(frei(k))].map((w) => [String(w), String(w)]), E.verteilt[k], (v) => { E.verteilt[k] = v; }))));
  }
  return el("div", {}, methode, inhalt,
    el("p", { class: "klein", text: "Modifikator: 3 → −2, 4–7 → −1, 8–13 → 0, 14–17 → +1, 18 → +2." }));
}

function hintergrundSetzen(key) { // anderer Hintergrund: Würfe gelten nicht mehr (der Server sieht das genauso)
  if (key === E.hg) return;
  Object.assign(E, { hg: key, hgArt: "", wuerfe: [] });
}

async function hintergrundWuerfeln() {
  hintergrundSetzen((await api("POST", "/api/erschaffung/wurf", { art: "hintergrund" })).hintergrund);
  zeichnen();
}

async function tabelleWuerfeln(i, tabelle) {
  const hg = KAT.hintergruende.find((h) => h.key === E.hg);
  const { token } = await api("POST", "/api/erschaffung/wurf", { art: "tabelle", hintergrund: hg.key, tabelle });
  E.wuerfe[i] = { tabelle, token, attr: [] };
  zeichnen();
}

function attributWahl(w) {
  const erlaubt = w.token === "koerper2" ? KOERPER : w.token === "geist2" ? GEIST : KOERPER.concat(GEIST);
  const opt = erlaubt.map((k) => [k, attrName(k)]);
  const anzahl = w.token === "stat1" ? 1 : 2;
  return el("span", { class: "paar" }, [...Array(anzahl)].map((_, j) =>
    auswahl(opt, w.attr[j], (v) => { w.attr[j] = v; }, "+1 auf …")));
}

function schrittHintergrund() {
  const hg = KAT.hintergruende.find((h) => h.key === E.hg);
  const teile = [el("div", { class: "paar" },
    auswahl(KAT.hintergruende.map((h, i) => [h.key, `${i + 1}. ${h.name}`]), E.hg, hintergrundSetzen),
    el("button", { class: "knopf", text: "🎲 W20 würfeln", onclick: () => hintergrundWuerfeln().catch(fehlerMelden) }))];
  if (hg) {
    teile.push(el("p", {}, el("b", { text: `${hg.name} (${hg.original}): ` }), hg.kurz),
      el("p", { class: "klein", text: `Frei: ${tokenText(hg.frei)}-0 · Wachstum (W6): ${hg.wachstum.map(tokenText).join(", ")} · Lernen (W8): ${hg.lernen.map(tokenText).join(", ")}` }),
      bonusWahl("frei", hg.frei),
      el("div", { class: "raster r3" }, [["schnell", `Schnell: ${hg.schnell.map(fertName).join(" + ")}`],
        ["waehlen", "Zwei aus „Lernen“ wählen"], ["wuerfeln", "Dreimal würfeln (Wachstum/Lernen)"]].map(([k, t]) =>
        el("button", { class: E.hgArt === k ? "knopf aktiv" : "knopf", text: t, disabled: E.wuerfe.length > 0 && E.hgArt !== k,
          title: E.wuerfe.length ? "Schon gewürfelt – die Würfe gelten" : "", onclick: () => { E.hgArt = k; zeichnen(); } }))));
    if (E.hgArt === "schnell") teile.push(el("div", { class: "paar" }, hg.schnell.map((f, i) => bonusWahl(`schnell${i}`, f))));
    if (E.hgArt === "waehlen") {
      const opt = [...new Set(hg.lernen)].map((t) => [t, tokenText(t)]);
      teile.push(el("div", { class: "paar" }, [0, 1].map((i) => el("span", {},
        auswahl(opt, E.lernWahl[i], (v) => { E.lernWahl[i] = v; }),
        ["kampf", "fertigkeit"].includes(E.lernWahl[i]) ? auswahl(E.lernWahl[i] === "kampf" ? kampfFert() : alleFert(),
          E.vorzugWahl[`lern${i}`], (v) => { E.vorzugWahl[`lern${i}`] = v; }) : null))),
      el("p", { class: "klein", text: "Dieselbe Fertigkeit zweimal wählen = Stufe 1." }));
    }
    if (E.hgArt === "wuerfeln") {
      teile.push(el("div", {}, [0, 1, 2].map((i) => {
        const w = E.wuerfe[i];
        if (!w) {
          return el("div", { class: "paar" },
            el("button", { class: "mini", text: `Wurf ${i + 1}: Wachstum (W6)`, onclick: () => tabelleWuerfeln(i, "wachstum").catch(fehlerMelden) }),
            el("button", { class: "mini", text: `Wurf ${i + 1}: Lernen (W8)`, onclick: () => tabelleWuerfeln(i, "lernen").catch(fehlerMelden) }));
        }
        const wahl = ["stat1", "koerper2", "geist2"].includes(w.token) ? attributWahl(w)
          : ["kampf", "fertigkeit"].includes(w.token) ? auswahl(w.token === "kampf" ? kampfFert() : alleFert(),
            E.vorzugWahl[`wurf${i}`], (v) => { E.vorzugWahl[`wurf${i}`] = v; }) : null;
        return el("div", { class: "paar" }, el("span", { text: `Wurf ${i + 1}: ${tokenText(w.token)}` }), wahl);
      })));
    }
  }
  return el("div", {}, teile);
}

function bonusWahl(schluessel, token, nurNichtKampf = false) {
  if (!token || !(token === "kampf" || token === "fertigkeit" || token.includes("|"))) return null;
  const opt = token === "kampf" ? kampfFert() : token.includes("|") ? token.split("|").map((k) => [k, fertName(k)])
    : alleFert().filter(([k]) => !nurNichtKampf || !zustand.regeln.kampf_fertigkeiten.includes(k));
  return auswahl(opt, E.vorzugWahl[schluessel], (v) => { E.vorzugWahl[schluessel] = v; }, "Bonusfertigkeit …");
}

function schrittVorzuege(b) {
  const zahl = (k) => E.vorzuege.filter((v) => v === k).length;
  return el("div", {},
    el("p", { text: `Wähle ${b.vorzugSoll} Vorzüge${b.aussenseiter ? " (Außenseiter-Regel: deine Attribute sind zusammen negativ – dafür einer mehr)" : ""}. Gewählt: ${E.vorzuege.length}.` }),
    el("div", { class: "auswahlliste" }, KAT.vorzuege.map((v) => {
      const an = zahl(v.key) > 0;
      const gesperrt = !an && v.key === "wunderkind" && b.aussenseiter;  // Regelwerk: nicht mit der Außenseiter-Regel
      return el("div", { class: an ? "wahl an" : "wahl" },
        el("label", { class: "feld haken" }, el("input", { type: "checkbox", checked: an, disabled: gesperrt, onchange: (e) => {
          if (e.target.checked) E.vorzuege.push(v.key); else E.vorzuege = E.vorzuege.filter((x) => x !== v.key);
          E.ersatz = {};
          zeichnen();
        } }), el("span", {}, el("b", { text: `${v.name} ` }), el("span", { class: "klein", text: `(${v.original})` }))),
        el("div", { class: "klein", text: v.kurz }),
        an && v.key === "fokussiert" ? el("button", { class: "mini", text: `+ noch einmal (${zahl("fokussiert")}×)`, onclick: () => { E.vorzuege.push("fokussiert"); zeichnen(); } }) : null,
        an ? bonusWahl(`vz_${v.key}`, v.fertigkeit) : null,
        an && v.key === "wunderkind" ? auswahl(zustand.regeln.attribute.filter(([k]) => k !== "kon").map(([k, , n]) => [k, `${n} → 18`]),
          E.vorzugWahl.wunderkind_attr, (x) => { E.vorzugWahl.wunderkind_attr = x; }, "Attribut …") : null);
    })));
}

function schrittSchwerpunkt(b) {
  const zahl = (k) => E.schwerpunkte.filter((s) => s === k).length;
  return el("div", {},
    el("p", { text: `Wähle ${b.fokusSoll} Schwerpunkt-Stufe${b.fokusSoll > 1 ? "n" : ""} (zweimal derselbe = Stufe 2). Gewählt: ${E.schwerpunkte.length}.` }),
    el("div", { class: "auswahlliste" }, KAT.schwerpunkte.map((s) => {
      const n = zahl(s.key);
      return el("div", { class: n ? "wahl an" : "wahl" },
        el("div", { class: "paar" }, el("span", {}, el("b", { text: `${s.name} ` }), el("span", { class: "klein", text: `(${s.original})` })),
          el("span", {},
            el("button", { class: "mini", text: "+", title: "Stufe dazu",
              onclick: () => { E.schwerpunkte.push(s.key); E.ersatz = {}; zeichnen(); } }),
            n ? el("button", { class: "mini leise", text: `− (${n})`, onclick: () => {
              E.schwerpunkte.splice(E.schwerpunkte.lastIndexOf(s.key), 1); E.ersatz = {}; zeichnen(); } }) : null)),
        s.stufen.map((t, i) => el("div", { class: "klein", text: `Stufe ${i + 1}: ${t}` })),
        [...Array(n)].flatMap((_, stufe) => (s.fertigkeiten[Math.min(stufe + 1, s.fertigkeiten.length) - 1] || [])
          .map((f, j) => bonusWahl(`sp_${s.key}_${stufe + 1}_${j}`, f, s.key === "spezialist"))));
    })));
}

function schrittFertigkeiten(b) {
  const zeilen = Object.entries(b.fert).sort().map(([k, s]) => `${fertName(k)}-${s}`).join(", ");
  return el("div", {},
    el("label", { class: "feld" }, el("span", { text: "Freie Bonusfertigkeit (Stufe 0, oder 1 wenn schon auf 0)" }),
      auswahl(alleFert(), E.bonus, (v) => { E.bonus = v; })),
    el("p", {}, el("b", { text: "Fertigkeiten: " }), zeilen || "–"),
    b.offen.map((p) => el("div", { class: "paar" }, el("span", { class: "fehlertext", text: `Noch offen – ${p.quelle}: ${tokenText(p.f)}` }),
      bonusWahl(p.wahl, p.f, p.nurNichtKampf))),
    b.ueberlauf.map((u) => el("div", { class: "paar" },
      el("span", { class: "fehlertext", text: `${u.quelle}: ${fertName(u.f)} ist schon auf 1 – stattdessen:` }),
      auswahl(alleFert().filter(([k]) => b.fert[k] !== 1), E.ersatz[u.wahl], (v) => { E.ersatz[u.wahl] = v; }))));
}

function schrittAusruestung() {
  const einkaufbar = [...KAT.waffen, ...KAT.ruestungen, ...KAT.ausruestung, ...KAT.medikamente]
    .filter((x) => !x.kontakt && x.preis > 0);
  const kosten = E.einkauf.reduce((s, k) => s + einkaufbar.find((x) => x.key === k).preis, 0);
  const eintrag = (x) => [x.key, `${x.name} – ${dollar(x.preis)}${x.schaden ? ` (${x.schaden})` : ""}${x.rk_fern ? ` (RK ${x.rk_fern}/${x.rk_nah})` : ""}`];
  const art = el("div", { class: "paar" },
    el("button", { class: E.ausr === "paket" ? "knopf aktiv" : "knopf", text: "Startpaket", onclick: () => { E.ausr = "paket"; zeichnen(); } }),
    el("button", { class: E.ausr === "einkauf" ? "knopf aktiv" : "knopf", text: `Selbst einkaufen (${dollar(KAT.startgeld)} + 1 Teil bis ${dollar(KAT.startteil_max)})`, onclick: () => { E.ausr = "einkauf"; zeichnen(); } }));
  if (E.ausr === "paket") {
    return el("div", {}, art, el("div", { class: "auswahlliste" }, KAT.startpakete.map((p) => el("div", { class: E.paket === p.key ? "wahl an" : "wahl" },
      el("label", { class: "feld haken" }, el("input", { type: "radio", name: "paket", checked: E.paket === p.key, onchange: () => { E.paket = p.key; zeichnen(); } }),
        el("b", { text: `${p.name} (${p.original})` })),
      el("div", { class: "klein", text: [...p.inhalt.map(([k, n]) => `${n > 1 ? `${n}× ` : ""}${einkaufbar.concat(KAT.waffen, KAT.ruestungen).find((x) => x.key === k)?.name || k}`),
        ...p.extra.map(([t]) => t), p.geld ? `${dollar(p.geld)} übrig` : null].filter(Boolean).join(" · ") })))));
  }
  return el("div", {}, art,
    el("label", { class: "feld" }, el("span", { text: `Ein Gegenstand bis ${dollar(KAT.startteil_max)} (gratis, z. B. Gewehr oder Schrott-Deck)` }),
      auswahl(einkaufbar.filter((x) => x.preis <= KAT.startteil_max).map(eintrag), E.startteil, (v) => { E.startteil = v; }, "– keiner –")),
    el("label", { class: "feld" }, el("span", { text: `Einkaufen – noch ${dollar(KAT.startgeld - kosten)}` }),
      auswahl(einkaufbar.filter((x) => x.preis <= KAT.startgeld - kosten).map(eintrag), "", (v) => { if (v) E.einkauf.push(v); }, "+ Gegenstand kaufen …")),
    el("ul", { class: "einkauf" }, E.einkauf.map((k, i) => {
      const x = einkaufbar.find((y) => y.key === k);
      return el("li", {}, `${x.name} – ${dollar(x.preis)} `, el("button", { class: "mini leise", text: "✕", onclick: () => { E.einkauf.splice(i, 1); zeichnen(); } }));
    })));
}

// Cyberware zum Start: nur mit „Verdrahtet“ (Budget), nie mit „Naturbelassen“; Grenze = KON (Grundgerüst: 12)
function cyberStand(b) {
  const teile = E.cyber.map((k) => KAT.cyberware.find((x) => x.key === k));
  // was Vorzüge schon mitbringen (z. B. „Hacker“ die Schädelbuchse) – steht im Katalog am Vorzug
  const mit = E.vorzuege.flatMap((v) => (KAT.vorzuege.find((x) => x.key === v)?.cyberware || []).map((k) => KAT.cyberware.find((x) => x.key === k)));
  const kosten = teile.reduce((s, x) => s + x.preis, 0);
  const belastung = teile.concat(mit).reduce((s, x) => s + x.belastung, 0);
  const grenze = Math.max(b.attr.kon, ...teile.map((x) => x.kon_cyber || 0));
  return { teile, mit, kosten, belastung, grenze };
}

const cyberText = (x) => `${x.name} – ${dollar(x.preis)}, SB ${x.belastung}`;

function schrittCyberware(b) {
  if (E.schwerpunkte.includes("naturbelassen")) return el("p", { text: "„Naturbelassen“ verträgt keine Cyberware – weiter." });
  if (!E.vorzuege.includes("verdrahtet")) {
    return el("p", { text: "Cyberware zum Start gibt es nur mit dem Vorzug „Verdrahtet“. Später kann die Figur sie im Spiel kaufen (Bogen → Cyberware → aus dem Regelwerk)." });
  }
  const s = cyberStand(b);
  const frei = KAT.cyber_budget - s.kosten;
  const doppelt = (x) => !KAT.cyber_mehrfach.includes(x.key) && (E.cyber.includes(x.key) || s.mit.includes(x));
  const waehlbar = KAT.cyberware.filter((x) => x.preis <= frei && !doppelt(x));
  const arten = [...new Set(KAT.cyberware.map((x) => x.art))];
  return el("div", {},
    el("p", { text: `„Verdrahtet“: Cyberware bis ${dollar(KAT.cyber_budget)}, Einbau gratis, zwei Monate Wartung bezahlt. Die dauerhafte Systembelastung (SB) darf deine KON nicht übersteigen – das Cyber-Grundgerüst hebt die Grenze auf 12.` }),
    el("div", { class: "paar" }, el("span", { class: "klein", text: "Beispielpaket übernehmen:" }),
      KAT.cyberpakete.map((p) => el("button", { class: "mini", text: p.name, title: p.kurz,
        onclick: () => { E.cyber = p.inhalt.filter((k) => !s.mit.some((x) => x.key === k)); zeichnen(); } }))),
    el("label", { class: "feld" }, el("span", { text: `Implantat hinzufügen – noch ${dollar(frei)}` }),
      el("select", { onchange: (e) => { if (e.target.value) E.cyber.push(e.target.value); zeichnen(); } },
        el("option", { value: "", text: "+ Cyberware wählen …" }),
        arten.map((a) => el("optgroup", { label: a }, waehlbar.filter((x) => x.art === a)
          .map((x) => el("option", { value: x.key, text: cyberText(x), title: x.kurz })))))),
    el("ul", { class: "einkauf" },
      s.mit.map((x) => el("li", { class: "klein", text: `${x.name} – bringt ein Vorzug mit, SB ${x.belastung}` })),
      s.teile.map((x, i) => el("li", {}, el("b", { text: x.name }), ` – ${dollar(x.preis)}, SB ${x.belastung} · `,
        el("span", { class: "klein", text: x.kurz }), " ",
        el("button", { class: "mini leise", text: "✕", onclick: () => { E.cyber.splice(i, 1); zeichnen(); } })))),
    el("p", { class: s.belastung > s.grenze ? "fehlertext" : "klein",
      text: `Summe ${dollar(s.kosten)} · Systembelastung ${s.belastung} von ${s.grenze} · Wartung danach ${dollar(Math.round(s.kosten * 0.05))}/Monat` }));
}

function schrittFertig(b) {
  const hg = KAT.hintergruende.find((h) => h.key === E.hg);
  const namen = (liste, kat) => liste.map((k) => kat.find((x) => x.key === k)?.name).join(", ");
  return el("div", {},
    el("p", {}, el("b", { text: E.name || "Ohne Namen" }), ` – ${hg?.name || "?"}`),
    el("p", { class: "klein", text: zustand.regeln.attribute.map(([k, kurz]) => `${kurz} ${b.attr[k]} (${zeichen(mod(b.attr[k]))})`).join(" · ") }),
    el("p", { class: "klein", text: `Vorzüge: ${namen(E.vorzuege, KAT.vorzuege)} · Schwerpunkte: ${namen(E.schwerpunkte, KAT.schwerpunkte)}` }),
    el("p", { class: "klein", text: `Fertigkeiten: ${Object.entries(b.fert).map(([k, s]) => `${fertName(k)}-${s}`).join(", ")}` }),
    cyberErlaubt() && E.cyber.length ? el("p", { class: "klein", text: `Cyberware: ${namen(E.cyber, KAT.cyberware)}` }) : null,
    el("p", { text: "Beim Erstellen würfelt der Server die Lebenspunkte (1W6 + KON, mit „Zäh“ +2)." }));
}

// ---------------------------------------------------------------- Prüfen, blättern, abschicken

function fehlt(b) {
  switch (SCHRITTE[E.schritt]) {
    case "Start": return E.name.trim() ? "" : "Bitte einen Namen eingeben.";
    case "Attribute": return zustand.regeln.attribute.every(([k]) => b.attr[k] >= 3) ? "" : "Bitte Attribute würfeln oder verteilen.";
    case "Hintergrund":
      if (!E.hg || !E.hgArt) return "Bitte Hintergrund und Art der Fertigkeiten wählen.";
      if (E.hgArt === "waehlen" && E.lernWahl.some((x) => !x)) return "Bitte zwei Fertigkeiten wählen.";
      if (E.hgArt === "wuerfeln" && (E.wuerfe.filter(Boolean).length < 3 || E.wuerfe.some((w) => ["stat1", "koerper2", "geist2"].includes(w.token)
        && w.attr.filter(Boolean).length < (w.token === "stat1" ? 1 : 2)))) return "Bitte alle drei Würfe machen und Attribute wählen.";
      return b.offen.some((p) => /^(frei|schnell|lern|wurf)/.test(p.wahl)) ? "Bitte die Fertigkeiten nach Wahl festlegen." : "";
    case "Vorzüge":
      if (E.vorzuege.length !== b.vorzugSoll) return `Bitte genau ${b.vorzugSoll} Vorzüge wählen.`;
      if (b.aussenseiter && E.vorzuege.includes("wunderkind")) return "„Wunderkind“ geht nicht zusammen mit der Außenseiter-Regel.";
      if (b.offen.some((p) => p.wahl.startsWith("vz_"))) return "Bitte die Bonusfertigkeit der Vorzüge wählen.";
      return E.vorzuege.includes("wunderkind") && !E.vorzugWahl.wunderkind_attr ? "Bitte das Attribut für „Wunderkind“ wählen." : "";
    case "Schwerpunkt":
      if (E.schwerpunkte.length !== b.fokusSoll) return `Bitte genau ${b.fokusSoll} Schwerpunkt-Stufe(n) wählen.`;
      return b.offen.some((p) => p.wahl.startsWith("sp_")) ? "Bitte die Fertigkeit des Schwerpunkts wählen." : "";
    case "Fertigkeiten": return b.offen.length || b.ueberlauf.length ? "Bitte die offenen Fertigkeiten auswählen." : "";
    case "Ausrüstung": return E.ausr === "paket" && !E.paket ? "Bitte ein Startpaket wählen." : "";
    case "Cyberware": {
      if (!cyberErlaubt()) return "";
      const s = cyberStand(b);
      const einmal = E.cyber.concat(s.mit.map((x) => x.key)).filter((k) => !KAT.cyber_mehrfach.includes(k));
      if (new Set(einmal).size !== einmal.length) return "Jedes Implantat nur einmal (auch keins, das ein Vorzug schon mitbringt).";
      if (s.kosten > KAT.cyber_budget) return `Höchstens ${dollar(KAT.cyber_budget)} für Cyberware.`;
      return s.belastung > s.grenze ? `Systembelastung ${s.belastung} ist mehr als ${s.grenze}.` : "";
    }
    default: return "";
  }
}

async function erstellen(b) {
  const daten = { name: E.name.trim(), ziele: E.ziele, hintergrund: E.hg, hintergrund_art: E.hgArt, methode: E.methode,
    grundwerte: b.grund, steigerungen: b.steig, wunderkind: E.vorzugWahl.wunderkind_attr || null, fertigkeiten: b.fert,
    vorzuege: E.vorzuege, schwerpunkte: E.schwerpunkte.map((key) => ({ key })),
    ausruestung: E.ausr === "paket" ? { paket: E.paket } : { einkauf: E.einkauf, startteil: E.startteil || null },
    cyberware: cyberErlaubt() ? E.cyber : [] };
  const c = await api("POST", "/api/charaktere/erschaffen", daten);
  zustand.charaktere.set(c.id, c);
  zustand.tab = "uebersicht";
  $("#dlg-erschaffung").close();
  waehlen(c.id);
  melden(`${c.name} ist bereit – ${c.lp.max} Lebenspunkte`);
}

const INHALT = [schrittStart, schrittAttribute, schrittHintergrund, schrittVorzuege, schrittSchwerpunkt,
  schrittFertigkeiten, schrittAusruestung, schrittCyberware, schrittFertig];
// Auswahl bleibt stehen, wenn jemand den Vorzug wieder abwählt – geschickt wird sie dann nicht
const cyberErlaubt = () => E.vorzuege.includes("verdrahtet") && !E.schwerpunkte.includes("naturbelassen");

function zeichnen() {
  const d = $("#dlg-erschaffung");
  const b = berechnen();
  const fehler = fehlt(b);
  const letzter = E.schritt === SCHRITTE.length - 1;
  d.replaceChildren(
    el("h2", {}, `Charakter erstellen · ${E.schritt + 1}/${SCHRITTE.length} ${SCHRITTE[E.schritt]} `,
      el("button", { class: "mini leise", text: "✕", onclick: () => d.close() })),
    el("nav", { class: "schritte" }, SCHRITTE.map((s, i) => el("span", { class: i === E.schritt ? "aktiv" : i < E.schritt ? "erledigt" : "", text: s }))),
    el("div", { class: "schritt-inhalt" }, INHALT[E.schritt](b)),
    el("div", { class: "paar schritt-knoepfe" },
      el("button", { class: "knopf leise", text: "◀ Zurück", disabled: E.schritt === 0, onclick: () => { E.schritt -= 1; zeichnen(); } }),
      el("button", { class: "knopf voll", text: letzter ? "✓ Charakter erstellen" : "Weiter ▶", disabled: Boolean(fehler), title: fehler,
        onclick: () => { if (letzter) erstellen(b).catch(fehlerMelden); else { E.schritt += 1; zeichnen(); } } })),
    el("p", { class: "klein", id: "erschaffung-fehlt", text: fehler }));
}

function knopfPruefen() { // nach Eingaben, die nicht neu zeichnen (sonst springt der Cursor)
  const fehler = fehlt(berechnen());
  const k = $("#dlg-erschaffung .schritt-knoepfe .voll");
  k.disabled = Boolean(fehler);
  k.title = fehler;
  $("#erschaffung-fehlt").textContent = fehler;
}

// ---------------------------------------------------------------- Auswahl aus dem Regelwerk im Bogen

async function katalogWaehlen(typen, titel) {
  KAT = KAT || await api("GET", "/api/regelwerk?v=2");
  const c = aktuell();
  const liste = typen.flatMap((t) => KAT[t]).filter((x) => x.preis > 0 || x.typ === "waffe");
  let d = $("#dlg-katalog");
  if (!d) { d = el("dialog", { id: "dlg-katalog", class: "breit" }); document.body.append(d); }
  const suche = el("input", { type: "search", placeholder: "Suchen …", "aria-label": "Suchen", oninput: () => fuellen() });
  const ul = el("ul", { class: "katalog-liste" });
  let geld = c.geld; // nach Käufen hier mitgeführt (der Live-Stand kommt etwas später)
  const kopf = el("h2", {});
  const kopfZeigen = () => kopf.replaceChildren(`${titel} · ${c.name} (${dollar(geld)}) `,
    el("button", { class: "mini leise", text: "✕", onclick: () => d.close() }));
  const holen = async (x, kaufen) => {
    try {
      await api("POST", `/api/charaktere/${c.id}/gegenstand`, { key: x.key, kaufen });
      melden(`${x.name} eingetragen${kaufen ? ` (−${dollar(x.preis)})` : ""}`);
      if (kaufen) { geld -= x.preis; kopfZeigen(); fuellen(); }
    } catch (e) { melden(e.message, true); }
  };
  const werte = (x) => [x.schaden && `Schaden ${x.schaden}`, x.schock && `Schock ${x.schock}`, x.trauma_wuerfel && `Trauma ${x.trauma_wuerfel} ${x.trauma_faktor}`,
    x.reichweite && `Reichweite ${x.reichweite}`, x.rk_fern && `RK ${x.rk_fern}/${x.rk_nah}`, x.abfangen && `Abfangen ${x.abfangen}`,
    x.typ === "cyberware" && `${x.art} · ${KAT.tarnung[x.tarnung]} · Systembelastung ${x.belastung}`,
    x.typ !== "cyberware" && x.last != null && `Last ${x.last}`, x.kontakt && "nur über Kontakt", x.hinweis, x.kurz].filter(Boolean).join(" · ");
  function fuellen() {
    const s = suche.value.trim().toLowerCase();
    ul.replaceChildren(...liste.filter((x) => !s || `${x.name} ${x.original}`.toLowerCase().includes(s)).map((x) => el("li", {},
      el("div", {}, el("b", { text: `${x.name} ` }), el("span", { class: "klein", text: `(${x.original}) · ${dollar(x.preis)}` })),
      el("div", { class: "klein", text: werte(x) }),
      el("span", {}, el("button", { class: "mini", text: "Eintragen", onclick: () => holen(x, false) }), kaufKnopf(x)))));
  }
  function kaufKnopf(x) {
    if (!darf(c)) return null; // kaufen ist Sache des Spielers – die Spielleitung trägt nur ein (berichtigen, schenken)
    return el("button", { class: "mini", text: `Kaufen −${dollar(x.preis)}`, disabled: x.preis > geld, onclick: () => holen(x, true) });
  }
  kopfZeigen();
  d.replaceChildren(kopf, suche, ul, el("p", { class: "klein", text: typen.includes("cyberware")
    ? "Preise ohne Eingriff beim Cyberdoc. Wirkung auf Attribute, Rüstung und Waffen trägt der Tisch selbst ein; Wartung 5 % im Monat."
    : "Werte aus dem Regelwerk. Waffen landen mit allen Werten in der Waffenliste, Rüstung wird angezogen." }));
  fuellen();
  d.showModal();
}
