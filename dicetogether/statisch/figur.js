// Im Reiter „Erzählung“: Kasten „Meine Figur“ (nur Spieler) – Cyberware, Vorzüge, Gegenstände und
// „Zug beenden“, ohne zum Bogen zu wechseln. Dazu in allen Ansichten die Gruppe (LP, verbunden, Zug fertig) und das
// zuklappbare Würfelprotokoll. Die Regeln prüft der Server; hier wird nur ausgegraut und begründet.
// Nutzt zustand, darf, eigeneFiguren, benutzen, waehlen aus tisch.js; kampfStand (kampf.js); erz, rundeUmschalten,
// ansichtWechseln, einfuegen, beschaeftigt (erzaehlung.js).
"use strict";

const fig = {
  wahl: localStorage.getItem("dicetogether-figur") || "",
  zu: new Set(JSON.parse(localStorage.getItem("dicetogether-figur-zu") || '["vorzuege", "benutzen", "protokoll"]')),  // zugeklappt
  kennung: "", gruppenKennung: "",
};

const figurKastenAn = () => !istSl() && !$("#erzaehlung").hidden;
const meineFigur = () => {
  const e = eigeneFiguren();
  return e.find((c) => c.id === fig.wahl) || e.find((c) => c.id === zustand.auswahl) || e[0] || null;
};

// Warum die Figur gerade nicht handeln kann – dieselben Regeln wie kampf.hauptaktion_pruefen auf dem Server.
// `haupt`: zählt als Hauptaktion der Runde (z. B. ein Angriff).
const lpSperre = (c) => (c.lp.aktuell <= 0 ? tr(`${c.name} ist kampfunfähig (0 LP).`, `${c.name} is down (0 HP).`) : "");
const hauptGenutzt = (c) => kampfStand.aktiv && kampfStand.haupt?.[c.id] === kampfStand.runde;
function handelnSperre(c, haupt = true) {
  if (lpSperre(c)) return lpSperre(c);
  if (!kampfStand.aktiv) return "";
  if (kampfStand.am_zug === "gegner") return tr("Die Gegner sind gerade am Zug.", "It's the enemies' turn.");
  return haupt && hauptGenutzt(c) ? tr("Die Hauptaktion dieser Runde ist schon genutzt.", "This round's Main Action has already been used.") : "";
}

const lpKlasse = (lp) => (lp.aktuell <= 0 ? "rot" : lp.aktuell * 2 <= lp.max ? "mittel" : "gruen");
function lpBalken(lp) {
  const i = el("i", { class: lpKlasse(lp) });
  i.style.width = `${Math.max(0, Math.min(100, (100 * lp.aktuell) / Math.max(lp.max, 1)))}%`;  // CSP: kein style-Attribut
  return el("div", { class: "balken" }, i);
}

// ob ein <details> zu ist, merkt sich der Browser
function klappMerken(details, key) {
  details.open = !fig.zu.has(key);
  details.addEventListener("toggle", () => {
    if (details.open) fig.zu.delete(key); else fig.zu.add(key);
    localStorage.setItem("dicetogether-figur-zu", JSON.stringify([...fig.zu]));
  });
  return details;
}
const teil = (key, titel, rechts, ...inhalt) => klappMerken(el("details", { class: "fteil" },
  el("summary", {}, el("span", { text: titel }), rechts ? el("span", { class: "klein" }, rechts) : null), ...inhalt), key);

const zeile = (titel, knopf, text) => el("div", { class: "fzeile" }, el("span", {}, titel), knopf || el("span"),
  text ? el("span", { class: "klein", text }) : null);
// Knopf mit Begründung, wenn er gerade nicht geht (Hinweis beim Darüberfahren)
const aktion = (text, sperre, onclick, klasse = "mini", hinweis = "") => el("button", { class: klasse, type: "button", text,
  disabled: Boolean(sperre), title: sperre || hinweis, onclick });

// ---------------------------------------------------------------- Meine Figur

function figurKastenZeichnen() {
  const an = figurKastenAn();
  document.body.classList.toggle("mit-figur", an);
  $(".liste").hidden = an;
  const kasten = $("#meine-figur");
  kasten.hidden = !an;
  if (!an) return;
  const c = meineFigur();
  if (c && c.id !== zustand.auswahl) waehlen(c.id);  // die Liste ist ausgeblendet: Würfeln gilt dieser Figur
  const ich = erz.runde?.dabei.find((d) => d.id === zustand.ich?.id);
  const kennung = JSON.stringify([c, eigeneFiguren().map((x) => [x.id, x.name]), kampfStand.aktiv, kampfStand.am_zug,
    kampfStand.runde, kampfStand.haupt, erz.runde?.an, ich, zus.module]);  // beschaeftigt(): zugKnopfAktualisieren
  if (kennung === fig.kennung) return;  // nichts geändert – offene Auswahlfelder nicht wegzeichnen
  fig.kennung = kennung;
  if (!c) {
    kasten.replaceChildren(el("h2", { text: tr("Meine Figur", "My character") }),
      el("p", { class: "klein", text: tr("Du hast noch keine Figur.", "You don't have a character yet.") }),
      el("button", { class: "knopf voll", type: "button", text: tr("+ Neuer Charakter (geführt)", "+ New character (guided)"),
        onclick: () => erschaffungStarten().catch(fehlerMelden) }));
    return;
  }
  kasten.replaceChildren(...[kopfTeil(c), zugTeil(c, ich), cyberTeil(c),
    vorzuegeTeil(c), benutzenTeil(c)].filter(Boolean));  // replaceChildren schriebe null als Text
  zugKnopfAktualisieren();
}

function kopfTeil(c) {
  const eigene = eigeneFiguren();
  const w = c.werte;
  return el("div", { class: "fkopf-block" },
    el("div", { class: "fkopf" },
      eigene.length > 1
        ? el("select", { "aria-label": tr("Figur", "Character"), onchange: (e) => figurWaehlen(e.target.value) },
          eigene.map((x) => el("option", { value: x.id, text: x.name || OHNE_NAMEN, selected: x.id === c.id })))
        : el("b", { class: "fname", text: c.name || OHNE_NAMEN }),
      el("button", { class: "mini leise", type: "button", text: tr("Bogen ↗", "Sheet ↗"), title: tr("Ganzen Bogen öffnen", "Open the full sheet"),
        onclick: () => { waehlen(c.id); ansichtWechseln("bogen"); } })),
    el("div", { class: "klein", text: [tr("Level", "Level") + ` ${c.stufe}`, ...c.vorzuege.filter(Boolean).map(nameZeigen)].join(" · ") }),
    el("div", { class: "lp-zeile" }, el("span", { class: "klein", text: tr("Lebenspunkte", "Hit points") }),
      el("b", { class: c.lp.aktuell <= 0 ? "rot" : "", text: `${c.lp.aktuell} / ${c.lp.max}` })),
    lpBalken(c.lp),
    el("div", { class: "werte" },
      el("div", {}, el("b", { text: `${w.rk_nah}/${w.rk_fern}` }), el("span", { text: tr("RK nah/fern", "AC melee/ranged") })),
      el("div", {}, el("b", { text: `${c.belastung}/${w.belastung_max}` }), el("span", { text: tr("Systembel.", "Sys. Strain") })),
      el("div", {}, el("b", { text: zeichen(w.angriffsbonus) }), el("span", { text: tr("Angriff", "Attack") }))),
    c.wirkungen.length ? el("div", { class: "klein" }, tr("Laufend: ", "Active: "), c.wirkungen.map((x, i) =>
      el("span", { class: `wirkung-chip ${w.wirkungen[i].gefahr ? "gefahr" : ""}`, text: `💊 ${nameZeigen(x.name)} · ${uebersetzt(w.wirkungen[i].dauer)}` }))) : null);
}

function figurWaehlen(cid) {
  fig.wahl = cid;
  localStorage.setItem("dicetogether-figur", cid);
  waehlen(cid);  // Würfeln und Bogen folgen
  alsSetzen(cid);
  figurKastenZeichnen();
}
function alsSetzen(cid) {  // in der Erzählung spricht diese Figur
  const als = $("#erz-als");
  if (als && [...als.options].some((o) => o.value === cid)) als.value = cid;
}

// „Zug beenden“ (Gruppenrunde) und wer im Kampf dran ist
function zugTeil(c, ich) {
  const kampf = kampfStand.aktiv
    ? el("div", { class: `kampf-zeile ${kampfStand.am_zug === "gegner" ? "gegner" : ""}` },
      `⚔ ${tr("Runde", "Round")} ${kampfStand.runde}: ${kampfStand.am_zug === "gegner" ? tr("die Gegner sind am Zug", "it's the enemies' turn") : tr("ihr seid am Zug", "it's your turn")}`,
      kampfStand.am_zug === "gruppe" && hauptGenutzt(c) ? tr(" · Hauptaktion genutzt", " · Main Action used") : "")
    : null;
  if (!erz.runde?.an) return el("div", { class: "zug" }, kampf, el("p", { class: "klein", text: tr("Die Spielleitung antwortet direkt auf jede Eingabe.", "The game master answers every message right away.") }));
  if (!ich) return el("div", { class: "zug" }, kampf);
  const knopf = el("button", { class: `knopf voll ${ich.fertig ? "fertig" : ""}`, type: "button", id: "zug-knopf",
    text: ich.fertig ? tr("↺ Doch noch nicht fertig", "↺ Not done after all") : tr("✓ Zug beenden", "✓ End turn"), onclick: rundeUmschalten });
  return el("div", { class: "zug" }, kampf, knopf);
}
// eigens, weil „erzählt gerade“ oft wechselt – dafür nicht den ganzen Kasten neu zeichnen
function zugKnopfAktualisieren() {
  const knopf = $("#zug-knopf");
  const ich = erz.runde?.dabei.find((d) => d.id === zustand.ich?.id);
  if (!knopf || !ich) return;
  const sperre = beschaeftigt() ? tr("Die Spielleitung erzählt gerade.", "The game master is narrating.") : "";  // wie api_runde
  knopf.disabled = Boolean(sperre);
  knopf.title = sperre || (kampfStand.am_zug === "gegner" ? tr("Sind alle fertig, erzählt die Spielleitung den Zug der Gegner.", "Once everyone is done, the game master narrates the enemies' turn.")
    : tr("Sind alle fertig, erzählt die Spielleitung weiter", "Once everyone is done, the game master continues the story")
      + (kampfStand.aktiv ? tr(" – im Kampf sind danach die Gegner dran.", " – in combat the enemies go next.") : "."));
}

function cyberTeil(c) {
  const teile = c.cyberware.filter((x) => x.name);
  if (!teile.length) return null;
  const sperre = lpSperre(c);
  return teil("cyber", "🦾 Cyberware", tr(`${teile.length} Implantat${teile.length === 1 ? "" : "e"}`, `${teile.length} implant${teile.length === 1 ? "" : "s"}`),
    teile.map((x) => zeile(el("b", { text: nameZeigen(x.name) }),
      aktion(tr("✍ einsetzen", "✍ use"), sperre, () => einsetzen(c, x.name), "mini einsetzen"), TEXTE?.cyberware.get(x.wirkung) ?? (x.wirkung || ""))));
}

// Cyberware im Spiel: der Spieler beschreibt, was er tut – die Spielleitung entscheidet (und verlangt ggf. eine Probe)
function einsetzen(c, name) {
  alsSetzen(c.id);
  einfuegen($("#erz-text"), tr(`Ich setze ${nameZeigen(name)} ein: `, `I use my ${nameZeigen(name)}: `));
}

function vorzuegeTeil(c) {
  const vz = c.vorzuege.filter(Boolean);
  const sp = c.schwerpunkte.filter((s) => s.name);
  if (!vz.length && !sp.length) return null;
  return teil("vorzuege", tr("⭐ Vorzüge & Schwerpunkte", "⭐ Edges & Foci"), null,
    vz.map((n) => zeile(el("b", { text: nameZeigen(n) }), null, zustand.regeln.vorzuege?.[n] || "")),
    sp.map((s) => zeile(el("b", { text: `${nameZeigen(s.name)} (${tr("Stufe", "level")} ${s.stufe})` }), null, "")));
}

function benutzenTeil(c) {
  const sachen = ["griffbereit", "verstaut"].flatMap((ort) => c[ort].map((x, i) => ({ x, art: c.werte.benutzbar?.[ort]?.[i] })))
    .filter(({ x, art }) => art && x.name);
  if (!sachen.length) return null;
  const sperre = handelnSperre(c, false);
  return teil("benutzen", tr("🎒 Schnell benutzen", "🎒 Quick use"), sachen.map(({ x }) => nameZeigen(x.name)).slice(0, 2).join(", "),
    sachen.map(({ x, art }) => zeile(el("b", { text: nameZeigen(x.name) }),
      aktion(art === "med" ? tr("💊 benutzen", "💊 use") : tr("➖ verbrauchen", "➖ use up"), sperre, () => benutzen(c, x.name, art === "med").catch(fehlerMelden)),
      "")));
}

// ---------------------------------------------------------------- Gruppe (alle Ansichten)

function gruppeZeichnen() {
  const box = $("#gruppe");
  const figuren = [...zustand.charaktere.values()].sort((a, b) => Number(darf(b)) - Number(darf(a)) || nachName(a, b));
  const kennung = JSON.stringify([figuren.map((c) => [c.id, c.name, c.lp, c.besitzer, c.wirkungen]),
    erz.runde, kampfStand.aktiv, kampfStand.am_zug, kampfStand.runde, [...zustand.konten], prob.status, [...prob.geltend.values()]]);
  if (kennung === fig.gruppenKennung) return;
  fig.gruppenKennung = kennung;
  box.hidden = !figuren.length;
  const dabei = new Map((erz.runde?.dabei || []).map((d) => [d.id, d]));
  const fertig = erz.runde?.dabei.filter((d) => d.fertig).length || 0;
  const kopf = erz.runde?.an && dabei.size ? tr(`Runde: ${fertig} von ${dabei.size} fertig`, `Round: ${fertig} of ${dabei.size} done`) : "";
  const schluessel = (name) => (name || "").toLowerCase();
  const zustandVon = (name) => prob.status.find((x) => schluessel(x.name) === schluessel(name));
  const namen = new Set(figuren.map((c) => schluessel(c.name)));
  const zustandText = (x) => el("div", { class: "info zustand" }, `📌 ${x.zustand}${x.text ? ` – ${x.text}` : ""}`,
    istSl() ? el("button", { class: "mini leise", type: "button", text: "✕", title: tr("Zustand beenden", "End condition"),
      onclick: () => api("PUT", "/api/status", { name: x.name, zustand: "" }).catch(fehlerMelden) }) : null);
  const offeneProbe = (c) => [...prob.geltend.values()].find((p) => p.charakter_id === c.id && probeOffen(p));
  box.replaceChildren(el("h2", {}, el("span", { text: tr("👥 Gruppe", "👥 Group") }), el("span", { class: "klein kopf-info", text: kopf })),
    el("div", { class: "gruppe" }, figuren.map((c) => {
      const d = dabei.get(c.besitzer);
      const info = [
        c.lp.aktuell <= 0 ? tr("💀 kampfunfähig – braucht Erste Hilfe", "💀 down – needs first aid") : "",
        d && erz.runde?.an && kampfStand.am_zug !== "gegner" ? (d.fertig ? tr("✓ Zug fertig", "✓ turn done") : tr("⏳ am Zug", "⏳ their turn")) : "",
        !d && zustand.konten.has(c.besitzer) ? tr("nicht verbunden", "not connected") : "",
        ...c.wirkungen.map((x) => `💊 ${nameZeigen(x.name)}`),
      ].filter(Boolean);
      const p = offeneProbe(c), z = zustandVon(c.name);
      return el("div", { class: `g ${darf(c) ? "ich" : ""} ${c.lp.aktuell <= 0 ? "unten" : ""}` },
        el("span", { class: `punkt ${d ? "" : "weg"}`, title: d ? tr("verbunden", "connected") : tr("nicht verbunden", "not connected") }),
        el("span", { class: "n" }, c.name || OHNE_NAMEN,
          el("span", { class: "klein", text: ` · ${darf(c) ? tr("du", "you") : zustand.konten.get(c.besitzer) || c.spieler || "—"}` })),
        el("span", { class: "lp", text: `${c.lp.aktuell}/${c.lp.max}` }),
        lpBalken(c.lp),
        info.length ? el("div", { class: "info", text: info.join(" · ") }) : null,
        z ? zustandText(z) : null,
        p ? el("div", { class: "info probe-offen", text: `🎲 ${tr("muss würfeln", "has to roll")}: ${probeWofuer[p.art](p)}` }) : null);
    }), prob.status.filter((x) => !namen.has(schluessel(x.name))).map((x) => el("div", { class: "g" },  // Nebenfiguren
      el("span", { class: "punkt weg" }), el("span", { class: "n", text: x.name }), el("span"), zustandText(x)))));
}

// ---------------------------------------------------------------- Würfelprotokoll (zuklappbar)

const protokollKlappeEinrichten = () => klappMerken($("#protokoll-klapp"), "protokoll");

function protokollZuletzt() {
  const neu = $("#protokoll").firstElementChild;
  $("#protokoll-zuletzt").textContent = neu
    ? `(${$("#protokoll").children.length}) ${tr("zuletzt", "last")}: ${neu.querySelector(".was")?.textContent || ""} ${neu.querySelector(".ergebnis b")?.textContent || ""}`
    : tr("(leer)", "(empty)");
}

// ---------------------------------------------------------------- Live

function figurAnsichtenZeichnen() {
  if (!zustand.regeln || !zustand.ich) return;
  figurKastenZeichnen();
  gruppeZeichnen();
  protokollZuletzt();
}

function figurNachricht(n) {
  if (!zustand.regeln || !zustand.ich) return;
  if (["zustand", "charakter", "geloescht", "kampf", "runde", "zusatz", "einstellungen"].includes(n.typ)) figurAnsichtenZeichnen();
  else if (n.typ === "konten") gruppeZeichnen();
  else if (n.typ === "sl_status") zugKnopfAktualisieren();
  else if (n.typ === "wurf" || n.typ === "protokoll_geleert") protokollZuletzt();
  if (n.typ === "kampf") wurfboxAktualisieren();  // Angriffsknöpfe sperren bzw. freigeben
}
