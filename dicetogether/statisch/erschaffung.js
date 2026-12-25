// Geführte Charaktererstellung nach dem Regelwerk (Cities Without Number). Der Server würfelt offen (Protokoll) und
// prüft am Ende alles nach; hier wird die Auswahl Schritt für Schritt zusammengestellt.
// Nutzt el, api, melden, zustand, waehlen aus tisch.js / gemeinsam.js.
"use strict";

const SCHRITTE = [
  ["start", tr("Start", "Start")], ["attribute", tr("Attribute", "Attributes")], ["hintergrund", tr("Hintergrund", "Background")],
  ["vorzuege", tr("Vorzüge", "Edges")], ["schwerpunkt", tr("Schwerpunkt", "Focus")], ["fertigkeiten", tr("Fertigkeiten", "Skills")],
  ["ausruestung", tr("Ausrüstung", "Gear")], ["cyberware", "Cyberware"], ["fertig", tr("Fertig", "Done")],
];
const KOERPER = ["str", "ges", "kon"], GEIST = ["int", "wei", "cha"];
let E = null; // Zustand des Assistenten
let KAT = null; // Regelkatalog vom Server – deutsch, für die Charaktererstellung auf Englisch auch englisch
const katSprache = () => (KAT?.attribut_namen ? "en" : "de"); // nur der englische bringt eigene Namen mit
async function katalogLaden(sprache) { // ein Platz wie bisher: Bogen und Zusatzregeln (zusatz.js) lesen KAT deutsch
  if (!KAT || katSprache() !== sprache) KAT = await api("GET", `/api/regelwerk?v=2${sprache === "en" ? "&sprache=en" : ""}`);
}
// Englischer Katalog bringt eigene Attribut- und Fertigkeitsnamen mit (der übrige Tisch ist noch deutsch)
const attribute = () => zustand.regeln.attribute.map(([k, kurz, name]) => (KAT?.attribut_namen ? [k, ...KAT.attribut_namen[k]] : [k, kurz, name]));
// englischer Originalname in Klammern – nur, wenn der angezeigte Name ein anderer ist
const orig = (x) => (x.original && x.original !== x.name ? ` (${x.original})` : "");

const fertName = (k) => KAT?.fertigkeit_namen?.[k] || zustand.regeln.fertigkeiten.find(([x]) => x === k)?.[1] || k;
const attrName = (k) => attribute().find(([x]) => x === k)?.[2] || k;
const alleFert = () => zustand.regeln.fertigkeiten.map(([k, n]) => [k, KAT?.fertigkeit_namen?.[k] || n]);
const kampfFert = () => zustand.regeln.kampf_fertigkeiten.map((k) => [k, fertName(k)]);
const mod = (w) => (w <= 3 ? -2 : w <= 7 ? -1 : w <= 13 ? 0 : w <= 17 ? 1 : 2);
const ZAHL = { de: new Intl.NumberFormat("de-DE"), en: new Intl.NumberFormat("en-US") }; // einmal statt je Preis
const dollar = (n) => (SPRACHE === "en" ? `$${ZAHL.en.format(n)}` : `${ZAHL.de.format(n)} $`);
const TOKEN = { stat1: tr("+1 auf ein Attribut", "+1 to an attribute"), koerper2: tr("+2 körperlich", "+2 physical"),
  geist2: tr("+2 geistig", "+2 mental"), kampf: tr("Kampffertigkeit nach Wahl", "Any combat skill"),
  fertigkeit: tr("Fertigkeit nach Wahl", "Any skill") };
const tokenText = (t) => TOKEN[t] || fertName(t);

function auswahl(optionen, wert, beiAenderung, leer = tr("– wählen –", "– choose –")) {
  const s = el("select", { onchange: () => { beiAenderung(s.value); zeichnen(); } },
    leer !== null ? el("option", { value: "", text: leer }) : null,
    optionen.map(([v, t]) => el("option", { value: v, text: t })));
  s.value = wert ?? "";
  return s;
}

async function erschaffungStarten() {
  await katalogLaden(SPRACHE);
  E = { schritt: 0, name: "", ziele: "", methode: "", wurf: null, vierzehn: "", verteilt: {}, hg: "", hgArt: "",
    lernWahl: ["", ""], wuerfe: [], vorzuege: [], vorzugWahl: {}, schwerpunkte: [], fokusWahl: {}, bonus: "",
    ersatz: {}, ausr: "paket", paket: "", einkauf: [], startteil: "", cyber: [] };
  let d = $("#dlg-erschaffung");
  if (!d) {
    d = el("dialog", { id: "dlg-erschaffung", class: "breit" });
    // Bogen und Zusatzregeln lesen KAT auf Deutsch: den englischen nach der Erstellung wieder vergessen
    d.addEventListener("close", () => { if (katSprache() === "en") KAT = null; });
    document.body.append(d);
  }
  zeichnen();
  d.showModal();
}

// ---------------------------------------------------------------- Berechnung aus dem Zustand

// „Spezialist“ geht mehrfach: je Wahl eine Fertigkeit, zweimal dieselbe = Stufe 2 (wie auf dem Server)
const spezialistKey = (i) => `sp_spezialist_${i + 1}_0`;
const spezialistWahlen = () => E.schwerpunkte.filter((s) => s === "spezialist").map((_, i) => E.vorzugWahl[spezialistKey(i)] || "");

function berechnen() {
  const grund = {}, steig = {};
  for (const [k] of attribute()) {
    grund[k] = E.methode === "wuerfeln" && E.wurf ? E.wurf[k] : Number(E.verteilt[k] || 0);
    steig[k] = 0;
  }
  if (E.methode === "wuerfeln" && E.vierzehn) grund[E.vierzehn] = 14;
  const hg = KAT.hintergruende.find((h) => h.key === E.hg);
  const picks = [{ f: hg?.frei, quelle: tr("Hintergrund", "Background"), wahl: "frei" }];
  if (hg && E.hgArt === "schnell") hg.schnell.forEach((f, i) => picks.push({ f, quelle: tr("Schnellauswahl", "Quick pick"), wahl: `schnell${i}` }));
  if (hg && E.hgArt === "waehlen") E.lernWahl.forEach((f, i) => picks.push({ f, quelle: tr("Lernen", "Learning"), wahl: `lern${i}` }));
  if (hg && E.hgArt === "wuerfeln") {
    E.wuerfe.forEach((w, i) => {
      if (!w.token) return;
      if (w.token === "stat1" || w.token === "koerper2" || w.token === "geist2") {
        (w.attr || []).forEach((a) => { if (a) steig[a] += 1; });
      } else picks.push({ f: w.token, quelle: tr(`Wurf ${i + 1}`, `Roll ${i + 1}`), wahl: `wurf${i}` });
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
    if (s === "spezialist") { // dieselbe Fertigkeit noch einmal = Stufe 2, ohne Bonusfertigkeit
      const i = stufen[s] - 1, wahlen = spezialistWahlen();
      if (!wahlen[i] || wahlen.indexOf(wahlen[i]) === i) picks.push({ f: "fertigkeit", quelle: sp.name, wahl: spezialistKey(i) });
      return;
    }
    (sp.fertigkeiten[Math.min(stufen[s], sp.fertigkeiten.length) - 1] || []).forEach((f, j) =>
      picks.push({ f, quelle: sp.name, wahl: `sp_${s}_${stufen[s]}_${j}` }));
  });
  if (E.bonus) picks.push({ f: E.bonus, quelle: tr("Bonusfertigkeit", "Bonus skill"), wahl: "bonus" });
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
    el("p", { text: tr("Der Assistent führt durch die Erstellung nach dem Regelwerk. Würfe macht der Server – sie stehen offen im Protokoll.",
      "The wizard guides you through character creation by the rules. The server rolls the dice – every roll is shown openly in the log.") }),
    SPRACHE === "en" ? el("p", { class: "klein", text: EN_HINWEIS }) : null,
    el("label", { class: "feld" }, el("span", { text: tr("Name", "Name") }),
      el("input", { value: E.name, maxlength: 80, oninput: (e) => { E.name = e.target.value; knopfPruefen(); } })),
    el("label", { class: "feld" }, el("span", { text: tr("Ziel – was treibt die Figur an? (Geld, Rache, eine bessere Welt …)",
      "Goal – what drives your character? (money, revenge, a better world …)") }),
      el("textarea", { rows: 2, text: E.ziele, oninput: (e) => { E.ziele = e.target.value; } })));
}

async function attributeWuerfeln() {
  E.wurf = (await api("POST", "/api/erschaffung/wurf", { art: "attribute" })).attribute;
  E.methode = "wuerfeln";
  E.vierzehn = "";
  zeichnen();
}

function schrittAttribute(b) {
  const attrs = attribute();
  const methode = el("div", { class: "paar" },
    el("button", { class: E.methode === "wuerfeln" ? "knopf aktiv" : "knopf", disabled: Boolean(E.wurf),
      text: E.wurf ? tr("🎲 gewürfelt (steht im Protokoll)", "🎲 rolled (see the log)") : tr("🎲 3W6 der Reihe nach würfeln", "🎲 Roll 3d6 in order"),
      onclick: () => attributeWuerfeln().catch(fehlerMelden) }),
    el("button", { class: E.methode === "verteilen" ? "knopf aktiv" : "knopf", text: tr("14 / 12 / 11 / 10 / 9 / 7 verteilen", "Assign 14 / 12 / 11 / 10 / 9 / 7"),
      disabled: Boolean(E.wurf), onclick: () => { E.methode = "verteilen"; E.verteilt = {}; zeichnen(); } }));
  let inhalt = null;
  if (E.methode === "wuerfeln" && E.wurf) {
    inhalt = el("div", {},
      el("div", { class: "attribute" }, attrs.map(([k, kurz]) => el("div", { class: "attribut" },
        el("span", { class: "kuerzel", text: kurz }), el("b", { text: String(b.grund[k]) }), el("span", { class: "klein", text: zeichen(mod(b.grund[k])) })))),
      el("label", { class: "feld" }, el("span", { text: tr("Ein Attribut darf auf 14 gesetzt werden", "You may set one attribute to 14") }),
        auswahl(attrs.map(([k, , n]) => [k, `${n} (${E.wurf[k]} → 14)`]), E.vierzehn, (v) => { E.vierzehn = v; }, tr("– keins –", "– none –"))));
  } else if (E.methode === "verteilen") {
    const frei = (k) => KAT.standardwerte.filter((w) => !Object.entries(E.verteilt).some(([a, x]) => a !== k && Number(x) === w)
      || Number(E.verteilt[k]) === w);
    inhalt = el("div", { class: "raster r3" }, attrs.map(([k, , n]) => el("label", { class: "feld" }, el("span", { text: n }),
      auswahl([...new Set(frei(k))].map((w) => [String(w), String(w)]), E.verteilt[k], (v) => { E.verteilt[k] = v; }))));
  }
  return el("div", {}, methode, inhalt,
    el("p", { class: "klein", text: tr("Modifikator", "Modifier") + ": 3 → −2, 4–7 → −1, 8–13 → 0, 14–17 → +1, 18 → +2." }));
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
    auswahl(opt, w.attr[j], (v) => { w.attr[j] = v; }, tr("+1 auf …", "+1 to …"))));
}

function schrittHintergrund() {
  const hg = KAT.hintergruende.find((h) => h.key === E.hg);
  const teile = [el("div", { class: "paar" },
    auswahl(KAT.hintergruende.map((h, i) => [h.key, `${i + 1}. ${h.name}`]), E.hg, hintergrundSetzen),
    el("button", { class: "knopf", text: tr("🎲 W20 würfeln", "🎲 Roll d20"), onclick: () => hintergrundWuerfeln().catch(fehlerMelden) }))];
  if (hg) {
    teile.push(el("p", {}, el("b", { text: `${hg.name}${orig(hg)}: ` }), hg.kurz),
      el("p", { class: "klein", text: tr(`Frei: ${tokenText(hg.frei)}-0 · Wachstum (W6): ${hg.wachstum.map(tokenText).join(", ")} · Lernen (W8): ${hg.lernen.map(tokenText).join(", ")}`,
        `Free: ${tokenText(hg.frei)}-0 · Growth (d6): ${hg.wachstum.map(tokenText).join(", ")} · Learning (d8): ${hg.lernen.map(tokenText).join(", ")}`) }),
      bonusWahl("frei", hg.frei),
      el("div", { class: "raster r3" }, [["schnell", `${tr("Schnell", "Quick")}: ${hg.schnell.map(fertName).join(" + ")}`],
        ["waehlen", tr("Zwei aus „Lernen“ wählen", "Pick two from “Learning”")], ["wuerfeln", tr("Dreimal würfeln (Wachstum/Lernen)", "Roll three times (Growth/Learning)")]].map(([k, t]) =>
        el("button", { class: E.hgArt === k ? "knopf aktiv" : "knopf", text: t, disabled: E.wuerfe.length > 0 && E.hgArt !== k,
          title: E.wuerfe.length ? tr("Schon gewürfelt – die Würfe gelten", "Already rolled – the rolls stand") : "", onclick: () => { E.hgArt = k; zeichnen(); } }))));
    if (E.hgArt === "schnell") teile.push(el("div", { class: "paar" }, hg.schnell.map((f, i) => bonusWahl(`schnell${i}`, f))));
    if (E.hgArt === "waehlen") {
      const opt = [...new Set(hg.lernen)].map((t) => [t, tokenText(t)]);
      teile.push(el("div", { class: "paar" }, [0, 1].map((i) => el("span", {},
        auswahl(opt, E.lernWahl[i], (v) => { E.lernWahl[i] = v; }),
        ["kampf", "fertigkeit"].includes(E.lernWahl[i]) ? auswahl(E.lernWahl[i] === "kampf" ? kampfFert() : alleFert(),
          E.vorzugWahl[`lern${i}`], (v) => { E.vorzugWahl[`lern${i}`] = v; }) : null))),
      el("p", { class: "klein", text: tr("Dieselbe Fertigkeit zweimal wählen = Stufe 1.", "Picking the same skill twice = level 1.") }));
    }
    if (E.hgArt === "wuerfeln") {
      teile.push(el("div", {}, [0, 1, 2].map((i) => {
        const w = E.wuerfe[i];
        if (!w) {
          return el("div", { class: "paar" },
            el("button", { class: "mini", text: tr(`Wurf ${i + 1}: Wachstum (W6)`, `Roll ${i + 1}: Growth (d6)`), onclick: () => tabelleWuerfeln(i, "wachstum").catch(fehlerMelden) }),
            el("button", { class: "mini", text: tr(`Wurf ${i + 1}: Lernen (W8)`, `Roll ${i + 1}: Learning (d8)`), onclick: () => tabelleWuerfeln(i, "lernen").catch(fehlerMelden) }));
        }
        const wahl = ["stat1", "koerper2", "geist2"].includes(w.token) ? attributWahl(w)
          : ["kampf", "fertigkeit"].includes(w.token) ? auswahl(w.token === "kampf" ? kampfFert() : alleFert(),
            E.vorzugWahl[`wurf${i}`], (v) => { E.vorzugWahl[`wurf${i}`] = v; }) : null;
        return el("div", { class: "paar" }, el("span", { text: `${tr("Wurf", "Roll")} ${i + 1}: ${tokenText(w.token)}` }), wahl);
      })));
    }
  }
  return el("div", {}, teile);
}

function bonusWahl(schluessel, token) {
  if (!token || !(token === "kampf" || token === "fertigkeit" || token.includes("|"))) return null;
  const opt = token === "kampf" ? kampfFert() : token.includes("|") ? token.split("|").map((k) => [k, fertName(k)])
    : alleFert();
  return auswahl(opt, E.vorzugWahl[schluessel], (v) => { E.vorzugWahl[schluessel] = v; }, tr("Bonusfertigkeit …", "Bonus skill …"));
}

function schrittVorzuege(b) {
  const zahl = (k) => E.vorzuege.filter((v) => v === k).length;
  return el("div", {},
    el("p", { text: tr(`Wähle ${b.vorzugSoll} Vorzüge${b.aussenseiter ? " (Außenseiter-Regel: deine Attribute sind zusammen negativ – dafür einer mehr)" : ""}. Gewählt: ${E.vorzuege.length}.`,
      `Choose ${b.vorzugSoll} edges${b.aussenseiter ? " (outsider rule: your attribute modifiers add up to a negative – so you get one more)" : ""}. Chosen: ${E.vorzuege.length}.`) }),
    el("div", { class: "auswahlliste" }, KAT.vorzuege.map((v) => {
      const an = zahl(v.key) > 0;
      const gesperrt = !an && v.key === "wunderkind" && b.aussenseiter;  // Regelwerk: nicht mit der Außenseiter-Regel
      return el("div", { class: an ? "wahl an" : "wahl" },
        el("label", { class: "feld haken" }, el("input", { type: "checkbox", checked: an, disabled: gesperrt, onchange: (e) => {
          if (e.target.checked) E.vorzuege.push(v.key); else E.vorzuege = E.vorzuege.filter((x) => x !== v.key);
          E.ersatz = {};
          zeichnen();
        } }), el("span", {}, el("b", { text: `${v.name} ` }), el("span", { class: "klein", text: orig(v) }))),
        el("div", { class: "klein", text: v.kurz }),
        an && v.key === "fokussiert" ? el("button", { class: "mini", text: `${tr("+ noch einmal", "+ once more")} (${zahl("fokussiert")}×)`, onclick: () => { E.vorzuege.push("fokussiert"); zeichnen(); } }) : null,
        an ? bonusWahl(`vz_${v.key}`, v.fertigkeit) : null,
        an && v.key === "wunderkind" ? auswahl(attribute().filter(([k]) => k !== "kon").map(([k, , n]) => [k, `${n} → 18`]),
          E.vorzugWahl.wunderkind_attr, (x) => { E.vorzugWahl.wunderkind_attr = x; }, tr("Attribut …", "Attribute …")) : null);
    })));
}

function spezialistWahl(i) {
  const andere = spezialistWahlen().filter((_, j) => j !== i);
  const mal = (k) => andere.filter((x) => x === k).length;
  const opt = alleFert().filter(([k]) => !zustand.regeln.kampf_fertigkeiten.includes(k) && mal(k) < 2)
    .map(([k, n]) => [k, mal(k) ? `${n} (${tr("zusammen Stufe 2", "level 2 together")})` : n]);
  return auswahl(opt, E.vorzugWahl[spezialistKey(i)], (v) => { E.vorzugWahl[spezialistKey(i)] = v; E.ersatz = {}; }, tr("Fertigkeit …", "Skill …"));
}

function naturWahl() { // der Modifikator zählt schon beim LP-Wurf; höchstens +3 (das hat „Wunderkind“ schon)
  const voll = E.vorzuege.includes("wunderkind") ? E.vorzugWahl.wunderkind_attr : "";
  return auswahl(attribute().map(([k, , n]) => [k, `${n} +1${k === voll ? tr(" (schon +3 – ohne Wirkung)", " (already +3 – no effect)") : ""}`]),
    E.vorzugWahl.natur_attr, (v) => { E.vorzugWahl.natur_attr = v; }, tr("Modifikator …", "Modifier …"));
}

function schrittSchwerpunkt(b) {
  const zahl = (k) => E.schwerpunkte.filter((s) => s === k).length;
  return el("div", {},
    el("p", { text: tr(`Wähle ${b.fokusSoll} Schwerpunkt-Stufe${b.fokusSoll > 1 ? "n" : ""} (zweimal derselbe = Stufe 2). Gewählt: ${E.schwerpunkte.length}.`,
      `Choose ${b.fokusSoll} focus level${b.fokusSoll > 1 ? "s" : ""} (the same one twice = level 2). Chosen: ${E.schwerpunkte.length}.`) }),
    el("div", { class: "auswahlliste" }, KAT.schwerpunkte.map((s) => {
      const n = zahl(s.key);
      return el("div", { class: n ? "wahl an" : "wahl" },
        el("div", { class: "paar" }, el("span", {}, el("b", { text: `${s.name} ` }), el("span", { class: "klein", text: orig(s) })),
          el("span", {},
            el("button", { class: "mini", text: "+", title: tr("Stufe dazu", "Add a level"),
              onclick: () => { E.schwerpunkte.push(s.key); E.ersatz = {}; zeichnen(); } }),
            n ? el("button", { class: "mini leise", text: `− (${n})`, onclick: () => {
              E.schwerpunkte.splice(E.schwerpunkte.lastIndexOf(s.key), 1); E.ersatz = {};
              if (s.key === "spezialist") delete E.vorzugWahl[spezialistKey(n - 1)];
              zeichnen(); } }) : null)),
        s.stufen.map((t, i) => el("div", { class: "klein", text: `${tr("Stufe", "Level")} ${i + 1}: ${t}` })),
        n && s.key === "naturbelassen" ? naturWahl() : null,
        [...Array(n)].flatMap((_, stufe) => (s.key === "spezialist" ? [spezialistWahl(stufe)]
          : (s.fertigkeiten[Math.min(stufe + 1, s.fertigkeiten.length) - 1] || []).map((f, j) => bonusWahl(`sp_${s.key}_${stufe + 1}_${j}`, f)))));
    })));
}

function schrittFertigkeiten(b) {
  const zeilen = Object.entries(b.fert).sort().map(([k, s]) => `${fertName(k)}-${s}`).join(", ");
  return el("div", {},
    el("label", { class: "feld" }, el("span", { text: tr("Freie Bonusfertigkeit (Stufe 0, oder 1 wenn schon auf 0)", "Free bonus skill (level 0, or 1 if already at 0)") }),
      auswahl(alleFert(), E.bonus, (v) => { E.bonus = v; })),
    el("p", {}, el("b", { text: tr("Fertigkeiten: ", "Skills: ") }), zeilen || "–"),
    b.offen.map((p) => el("div", { class: "paar" }, el("span", { class: "fehlertext", text: `${tr("Noch offen", "Still open")} – ${p.quelle}: ${tokenText(p.f)}` }),
      bonusWahl(p.wahl, p.f))),
    b.ueberlauf.map((u) => el("div", { class: "paar" },
      el("span", { class: "fehlertext", text: tr(`${u.quelle}: ${fertName(u.f)} ist schon auf 1 – stattdessen:`, `${u.quelle}: ${fertName(u.f)} is already at 1 – instead:`) }),
      auswahl(alleFert().filter(([k]) => b.fert[k] !== 1), E.ersatz[u.wahl], (v) => { E.ersatz[u.wahl] = v; }))));
}

function schrittAusruestung() {
  const einkaufbar = [...KAT.waffen, ...KAT.ruestungen, ...KAT.ausruestung, ...KAT.medikamente]
    .filter((x) => !x.kontakt && x.preis > 0);
  const kosten = E.einkauf.reduce((s, k) => s + einkaufbar.find((x) => x.key === k).preis, 0);
  const eintrag = (x) => [x.key, `${x.name} – ${dollar(x.preis)}${x.schaden ? ` (${wuerfelText(x.schaden)})` : ""}${x.rk_fern ? ` (${tr("RK", "AC")} ${x.rk_fern}/${x.rk_nah})` : ""}`];
  const art = el("div", { class: "paar" },
    el("button", { class: E.ausr === "paket" ? "knopf aktiv" : "knopf", text: tr("Startpaket", "Starting package"), onclick: () => { E.ausr = "paket"; zeichnen(); } }),
    el("button", { class: E.ausr === "einkauf" ? "knopf aktiv" : "knopf", text: tr(`Selbst einkaufen (${dollar(KAT.startgeld)} + 1 Teil bis ${dollar(KAT.startteil_max)})`, `Buy your own (${dollar(KAT.startgeld)} + 1 item up to ${dollar(KAT.startteil_max)})`), onclick: () => { E.ausr = "einkauf"; zeichnen(); } }));
  if (E.ausr === "paket") {
    return el("div", {}, art, el("div", { class: "auswahlliste" }, KAT.startpakete.map((p) => el("div", { class: E.paket === p.key ? "wahl an" : "wahl" },
      el("label", { class: "feld haken" }, el("input", { type: "radio", name: "paket", checked: E.paket === p.key, onchange: () => { E.paket = p.key; zeichnen(); } }),
        el("b", { text: `${p.name}${orig(p)}` })),
      el("div", { class: "klein", text: [...p.inhalt.map(([k, n]) => `${n > 1 ? `${n}× ` : ""}${einkaufbar.concat(KAT.waffen, KAT.ruestungen).find((x) => x.key === k)?.name || k}`),
        ...p.extra.map(([t]) => t), p.geld ? `${dollar(p.geld)} ${tr("übrig", "left")}` : null].filter(Boolean).join(" · ") })))));
  }
  return el("div", {}, art,
    el("label", { class: "feld" }, el("span", { text: tr(`Ein Gegenstand bis ${dollar(KAT.startteil_max)} (gratis, z. B. Gewehr oder Schrott-Deck)`, `One item up to ${dollar(KAT.startteil_max)} (free, e.g. a rifle or a scrap deck)`) }),
      auswahl(einkaufbar.filter((x) => x.preis <= KAT.startteil_max).map(eintrag), E.startteil, (v) => { E.startteil = v; }, tr("– keiner –", "– none –"))),
    el("label", { class: "feld" }, el("span", { text: `${tr("Einkaufen – noch", "Shopping – left:")} ${dollar(KAT.startgeld - kosten)}` }),
      auswahl(einkaufbar.filter((x) => x.preis <= KAT.startgeld - kosten).map(eintrag), "", (v) => { if (v) E.einkauf.push(v); }, tr("+ Gegenstand kaufen …", "+ Buy an item …"))),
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

const SB = () => tr("SB", "SS"); // Systembelastung / System Strain
const cyberText = (x) => `${x.name} – ${dollar(x.preis)}, ${SB()} ${x.belastung}`;

function schrittCyberware(b) {
  if (E.schwerpunkte.includes("naturbelassen")) return el("p", { text: tr("„Naturbelassen“ verträgt keine Cyberware – weiter.", "“All Natural” allows no cyberware – carry on.") });
  if (!E.vorzuege.includes("verdrahtet")) {
    return el("p", { text: tr("Cyberware zum Start gibt es nur mit dem Vorzug „Verdrahtet“. Später kann die Figur sie im Spiel kaufen (Bogen → Cyberware → aus dem Regelwerk).",
      "Starting cyberware is only available with the “Wired” edge. Later your character can buy it during play (sheet → Cyberware → from the rulebook).") });
  }
  const s = cyberStand(b);
  const frei = KAT.cyber_budget - s.kosten;
  const doppelt = (x) => !KAT.cyber_mehrfach.includes(x.key) && (E.cyber.includes(x.key) || s.mit.includes(x));
  const waehlbar = KAT.cyberware.filter((x) => x.preis <= frei && !doppelt(x));
  const arten = [...new Set(KAT.cyberware.map((x) => x.art))];
  return el("div", {},
    el("p", { text: tr(`„Verdrahtet“: Cyberware bis ${dollar(KAT.cyber_budget)}, Einbau gratis, zwei Monate Wartung bezahlt. Die dauerhafte Systembelastung (SB) darf deine KON nicht übersteigen – das Cyber-Grundgerüst hebt die Grenze auf 12.`,
      `“Wired”: cyberware up to ${dollar(KAT.cyber_budget)}, installation free, two months of maintenance paid. Your permanent System Strain (SS) may not exceed your CON – the Cybernetic Infrastructure Baseline raises the limit to 12.`) }),
    el("div", { class: "paar" }, el("span", { class: "klein", text: tr("Beispielpaket übernehmen:", "Use an example package:") }),
      KAT.cyberpakete.map((p) => el("button", { class: "mini", text: p.name, title: p.kurz,
        onclick: () => { E.cyber = p.inhalt.filter((k) => !s.mit.some((x) => x.key === k)); zeichnen(); } }))),
    el("label", { class: "feld" }, el("span", { text: `${tr("Implantat hinzufügen – noch", "Add an implant – left:")} ${dollar(frei)}` }),
      el("select", { onchange: (e) => { if (e.target.value) E.cyber.push(e.target.value); zeichnen(); } },
        el("option", { value: "", text: tr("+ Cyberware wählen …", "+ Choose cyberware …") }),
        arten.map((a) => el("optgroup", { label: a }, waehlbar.filter((x) => x.art === a)
          .map((x) => el("option", { value: x.key, text: cyberText(x), title: x.kurz })))))),
    el("ul", { class: "einkauf" },
      s.mit.map((x) => el("li", { class: "klein", text: `${x.name} – ${tr("bringt ein Vorzug mit", "comes with an edge")}, ${SB()} ${x.belastung}` })),
      s.teile.map((x, i) => el("li", {}, el("b", { text: x.name }), ` – ${dollar(x.preis)}, ${SB()} ${x.belastung} · `,
        el("span", { class: "klein", text: x.kurz }), " ",
        el("button", { class: "mini leise", text: "✕", onclick: () => { E.cyber.splice(i, 1); zeichnen(); } })))),
    el("p", { class: s.belastung > s.grenze ? "fehlertext" : "klein",
      text: tr(`Summe ${dollar(s.kosten)} · Systembelastung ${s.belastung} von ${s.grenze} · Wartung danach ${dollar(Math.round(s.kosten * 0.05))}/Monat`,
        `Total ${dollar(s.kosten)} · System Strain ${s.belastung} of ${s.grenze} · maintenance afterwards ${dollar(Math.round(s.kosten * 0.05))}/month`) }));
}

function schrittFertig(b) {
  const hg = KAT.hintergruende.find((h) => h.key === E.hg);
  const namen = (liste, kat) => liste.map((k) => kat.find((x) => x.key === k)?.name).join(", ");
  return el("div", {},
    el("p", {}, el("b", { text: E.name || tr("Ohne Namen", "Unnamed") }), ` – ${hg?.name || "?"}`),
    el("p", { class: "klein", text: attribute().map(([k, kurz]) => `${kurz} ${b.attr[k]} (${zeichen(mod(b.attr[k]))})`).join(" · ") }),
    el("p", { class: "klein", text: `${tr("Vorzüge", "Edges")}: ${namen(E.vorzuege, KAT.vorzuege)} · ${tr("Schwerpunkte", "Foci")}: ${namen(E.schwerpunkte, KAT.schwerpunkte)}` }),
    el("p", { class: "klein", text: `${tr("Fertigkeiten", "Skills")}: ${Object.entries(b.fert).map(([k, s]) => `${fertName(k)}-${s}`).join(", ")}` }),
    cyberErlaubt() && E.cyber.length ? el("p", { class: "klein", text: `Cyberware: ${namen(E.cyber, KAT.cyberware)}` }) : null,
    el("p", { text: tr("Beim Erstellen würfelt der Server die Lebenspunkte (1W6 + KON, mit „Zäh“ +2).", "On creation the server rolls your hit points (1d6 + CON, +2 with “Hard To Kill”).") }));
}

// ---------------------------------------------------------------- Prüfen, blättern, abschicken

function fehlt(b) {
  switch (SCHRITTE[E.schritt][0]) {
    case "start": return E.name.trim() ? "" : tr("Bitte einen Namen eingeben.", "Please enter a name.");
    case "attribute": return attribute().every(([k]) => b.attr[k] >= 3) ? "" : tr("Bitte Attribute würfeln oder verteilen.", "Please roll or assign your attributes.");
    case "hintergrund":
      if (!E.hg || !E.hgArt) return tr("Bitte Hintergrund und Art der Fertigkeiten wählen.", "Please choose a background and how to get your skills.");
      if (E.hgArt === "waehlen" && E.lernWahl.some((x) => !x)) return tr("Bitte zwei Fertigkeiten wählen.", "Please pick two skills.");
      if (E.hgArt === "wuerfeln" && (E.wuerfe.filter(Boolean).length < 3 || E.wuerfe.some((w) => ["stat1", "koerper2", "geist2"].includes(w.token)
        && w.attr.filter(Boolean).length < (w.token === "stat1" ? 1 : 2)))) return tr("Bitte alle drei Würfe machen und Attribute wählen.", "Please make all three rolls and choose the attributes.");
      return b.offen.some((p) => /^(frei|schnell|lern|wurf)/.test(p.wahl)) ? tr("Bitte die Fertigkeiten nach Wahl festlegen.", "Please pick the skills of your choice.") : "";
    case "vorzuege":
      if (E.vorzuege.length !== b.vorzugSoll) return tr(`Bitte genau ${b.vorzugSoll} Vorzüge wählen.`, `Please choose exactly ${b.vorzugSoll} edges.`);
      if (b.aussenseiter && E.vorzuege.includes("wunderkind")) return tr("„Wunderkind“ geht nicht zusammen mit der Außenseiter-Regel.", "“Prodigy” can't be combined with the outsider rule.");
      if (b.offen.some((p) => p.wahl.startsWith("vz_"))) return tr("Bitte die Bonusfertigkeit der Vorzüge wählen.", "Please choose the bonus skill of your edges.");
      return E.vorzuege.includes("wunderkind") && !E.vorzugWahl.wunderkind_attr ? tr("Bitte das Attribut für „Wunderkind“ wählen.", "Please choose the attribute for “Prodigy”.") : "";
    case "schwerpunkt":
      if (E.schwerpunkte.length !== b.fokusSoll) return tr(`Bitte genau ${b.fokusSoll} Schwerpunkt-Stufe(n) wählen.`, `Please choose exactly ${b.fokusSoll} focus level(s).`);
      if (E.schwerpunkte.includes("naturbelassen") && !E.vorzugWahl.natur_attr) return tr("Bitte das Attribut für „Naturbelassen“ wählen.", "Please choose the attribute for “All Natural”.");
      return b.offen.some((p) => p.wahl.startsWith("sp_")) ? tr("Bitte die Fertigkeit des Schwerpunkts wählen.", "Please choose the skill of your focus.") : "";
    case "fertigkeiten": return b.offen.length || b.ueberlauf.length ? tr("Bitte die offenen Fertigkeiten auswählen.", "Please choose the open skills.") : "";
    case "ausruestung": return E.ausr === "paket" && !E.paket ? tr("Bitte ein Startpaket wählen.", "Please choose a starting package.") : "";
    case "cyberware": {
      if (!cyberErlaubt()) return "";
      const s = cyberStand(b);
      const einmal = E.cyber.concat(s.mit.map((x) => x.key)).filter((k) => !KAT.cyber_mehrfach.includes(k));
      if (new Set(einmal).size !== einmal.length) return tr("Jedes Implantat nur einmal (auch keins, das ein Vorzug schon mitbringt).", "Each implant only once (including those an edge already brings).");
      if (s.kosten > KAT.cyber_budget) return tr(`Höchstens ${dollar(KAT.cyber_budget)} für Cyberware.`, `At most ${dollar(KAT.cyber_budget)} for cyberware.`);
      return s.belastung > s.grenze ? tr(`Systembelastung ${s.belastung} ist mehr als ${s.grenze}.`, `System Strain ${s.belastung} is more than ${s.grenze}.`) : "";
    }
    default: return "";
  }
}

async function erstellen(b) {
  const daten = { name: E.name.trim(), ziele: E.ziele, hintergrund: E.hg, hintergrund_art: E.hgArt, methode: E.methode,
    grundwerte: b.grund, steigerungen: b.steig, wunderkind: E.vorzugWahl.wunderkind_attr || null, fertigkeiten: b.fert,
    vorzuege: E.vorzuege, schwerpunkte: E.schwerpunkte.map((key) => ({ key })),
    spezialist: spezialistWahlen(), naturbelassen: E.vorzugWahl.natur_attr || null,
    ausruestung: E.ausr === "paket" ? { paket: E.paket } : { einkauf: E.einkauf, startteil: E.startteil || null },
    cyberware: cyberErlaubt() ? E.cyber : [] };
  const c = await api("POST", "/api/charaktere/erschaffen", daten);
  zustand.charaktere.set(c.id, c);
  zustand.tab = "uebersicht";
  $("#dlg-erschaffung").close();
  waehlen(c.id);
  melden(tr(`${c.name} ist bereit – ${c.lp.max} Lebenspunkte`, `${c.name} is ready – ${c.lp.max} hit points`));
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
    el("h2", {}, `${tr("Charakter erstellen", "Create character")} · ${E.schritt + 1}/${SCHRITTE.length} ${SCHRITTE[E.schritt][1]} `,
      el("button", { class: "mini leise", text: "✕", onclick: () => d.close() })),
    el("nav", { class: "schritte" }, SCHRITTE.map(([, name], i) => el("span", { class: i === E.schritt ? "aktiv" : i < E.schritt ? "erledigt" : "", text: name }))),
    el("div", { class: "schritt-inhalt" }, INHALT[E.schritt](b)),
    el("div", { class: "paar schritt-knoepfe" },
      el("button", { class: "knopf leise", text: tr("◀ Zurück", "◀ Back"), disabled: E.schritt === 0, onclick: () => { E.schritt -= 1; zeichnen(); } }),
      el("button", { class: "knopf voll", text: letzter ? tr("✓ Charakter erstellen", "✓ Create character") : tr("Weiter ▶", "Next ▶"), disabled: Boolean(fehler), title: fehler,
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
  await katalogLaden("de"); // der Bogen ist (noch) deutsch
  const c = aktuell();
  const liste = typen.flatMap((t) => KAT[t]).filter((x) => x.preis > 0 || x.typ === "waffe");
  let d = $("#dlg-katalog");
  if (!d) { d = el("dialog", { id: "dlg-katalog", class: "breit" }); document.body.append(d); }
  const suche = el("input", { type: "search", placeholder: tr("Suchen …", "Search …"), "aria-label": tr("Suchen", "Search"), oninput: () => fuellen() });
  const ul = el("ul", { class: "katalog-liste" });
  let geld = c.geld; // nach Käufen hier mitgeführt (der Live-Stand kommt etwas später)
  const kopf = el("h2", {});
  const kopfZeigen = () => kopf.replaceChildren(`${titel} · ${c.name} (${dollar(geld)}) `,
    el("button", { class: "mini leise", text: "✕", onclick: () => d.close() }));
  const holen = async (x, kaufen) => {
    try {
      await api("POST", `/api/charaktere/${c.id}/gegenstand`, { key: x.key, kaufen });
      melden(tr(`${x.name} eingetragen`, `${x.name} added`) + (kaufen ? ` (−${dollar(x.preis)})` : ""));
      if (kaufen) { geld -= x.preis; kopfZeigen(); fuellen(); }
    } catch (e) { melden(e.message, true); }
  };
  const werte = (x) => [x.schaden && tr(`Schaden ${wuerfelText(x.schaden)}`, `Damage ${wuerfelText(x.schaden)}`), x.schock && tr(`Schock ${x.schock}`, `Shock ${x.schock}`), x.trauma_wuerfel && `Trauma ${wuerfelText(x.trauma_wuerfel)} ${x.trauma_faktor}`,
    x.reichweite && tr(`Reichweite ${x.reichweite}`, `Range ${x.reichweite}`), x.rk_fern && tr(`RK ${x.rk_fern}/${x.rk_nah}`, `AC ${x.rk_fern}/${x.rk_nah}`), x.abfangen && tr(`Abfangen ${x.abfangen}`, `Soak ${x.abfangen}`),
    x.typ === "cyberware" && `${x.art} · ${KAT.tarnung[x.tarnung]} · ${tr("Systembelastung", "System Strain")} ${x.belastung}`,
    x.typ !== "cyberware" && x.last != null && tr(`Last ${x.last}`, `Enc. ${x.last}`), x.kontakt && tr("nur über Kontakt", "only through a contact"), x.hinweis, x.kurz].filter(Boolean).join(" · ");
  function fuellen() {
    const s = suche.value.trim().toLowerCase();
    ul.replaceChildren(...liste.filter((x) => !s || `${x.name} ${x.original}`.toLowerCase().includes(s)).map((x) => el("li", {},
      el("div", {}, el("b", { text: `${x.name} ` }), el("span", { class: "klein", text: `(${x.original}) · ${dollar(x.preis)}` })),
      el("div", { class: "klein", text: werte(x) }),
      el("span", {}, el("button", { class: "mini", text: tr("Eintragen", "Add"), onclick: () => holen(x, false) }), kaufKnopf(x)))));
  }
  function kaufKnopf(x) {
    if (!darf(c)) return null; // kaufen ist Sache des Spielers – die Spielleitung trägt nur ein (berichtigen, schenken)
    return el("button", { class: "mini", text: tr(`Kaufen −${dollar(x.preis)}`, `Buy −${dollar(x.preis)}`), disabled: x.preis > geld, onclick: () => holen(x, true) });
  }
  kopfZeigen();
  d.replaceChildren(kopf, suche, ul, el("p", { class: "klein", text: typen.includes("cyberware")
    ? tr("Preise ohne Eingriff beim Cyberdoc. Wirkung auf Attribute, Rüstung und Waffen trägt der Tisch selbst ein; Wartung 5 % im Monat.",
      "Prices without the ripperdoc's fee. The table enters effects on attributes, armor and weapons itself; maintenance is 5% per month.")
    : tr("Werte aus dem Regelwerk. Waffen landen mit allen Werten in der Waffenliste, Rüstung wird angezogen.",
      "Values from the rules. Weapons go into the weapon list with all their values, armor is put on.") }));
  fuellen();
  d.showModal();
}
