// Kampf-Tracker in Dicetogether: Gegner mit LP, Initiative, Runden. Steuern darf nur die Spielleitung,
// alle sehen den Stand; Spieler wählen beim Angriff einen Gegner als Ziel (RK und Treffer rechnet der Server).
// Nutzt $, zustand, melden, istSl, darf aus tisch.js.
"use strict";

let kampfStand = { aktiv: false, runde: 0, am_zug: null, ini: {}, gegner: [] };
const SEITE = { gruppe: tr("Gruppe", "Group"), gegner: tr("Gegner", "Enemies") };
const lebendeGegner = () => kampfStand.gegner.filter((g) => g.lp > 0);

function kampfBauen() {
  const zahl = (name, beschriftung, wert, min, max) => el("label", { class: "feld" }, el("span", { text: beschriftung }),
    el("input", { name, type: "number", value: wert, min, max, required: true }));
  $("#kampf").replaceChildren(
    el("h2", {}, el("span", { id: "kampf-kopf", text: tr("Kampf", "Combat") }),
      el("span", { class: "nur-sl kampf-knoepfe" },
        el("button", { class: "mini", id: "kampf-beginnen", text: tr("Beginnen", "Start"), onclick: () => kampfAktion("beginnen") }),
        el("button", { class: "mini", id: "kampf-weiter", text: tr("Zug weiter ▶", "Next turn ▶"), onclick: () => kampfAktion("weiter") }),
        el("button", { class: "mini leise gefahr", id: "kampf-beenden", text: tr("Beenden", "End"), onclick: () => {
          if (confirm(tr("Kampf beenden? Alle Gegner werden entfernt.", "End the combat? All enemies will be removed."))) kampfAktion("beenden");
        } }))),
    el("ul", { class: "gegner-liste", id: "gegner-liste" }),
    el("details", { class: "nur-sl gegner-neu" },
      el("summary", { text: tr("+ Gegner", "+ Enemy") }),
      el("form", { id: "gegner-form", onsubmit: gegnerAnlegen },
        el("label", { class: "feld" }, el("span", { text: "Name" }), el("input", { name: "name", maxlength: 60, required: true, placeholder: tr("z. B. Ganger", "e.g. Ganger") })),
        el("div", { class: "raster r4" }, zahl("lp", tr("LP", "HP"), 6, 1, 999), zahl("rk", tr("RK", "AC"), 12, 0, 30),
          zahl("angriff", tr("Angriff", "Attack"), 1, -5, 20),
          el("label", { class: "feld" }, el("span", { text: tr("Schaden", "Damage") }), el("input", { name: "schaden", value: wuerfelText("1W6"), maxlength: 20 }))),
        el("div", { class: "paar" },
          el("select", { name: "art", "aria-label": tr("Angriffsart", "Type of attack") }, el("option", { value: "fern", text: tr("greift auf Distanz an", "attacks at range") }),
            el("option", { value: "nah", text: tr("greift im Nahkampf an", "attacks in melee") })),
          el("input", { name: "anzahl", type: "number", value: 1, min: 1, max: 10, "aria-label": tr("Anzahl", "Number"), title: tr("Anzahl", "Number") })),
        el("button", { type: "submit", class: "knopf voll", text: tr("Hinzufügen", "Add") }))),
  );
}

const kampfAktion = (aktion) => api("POST", "/api/kampf", { aktion }).catch(fehlerMelden);

async function gegnerAnlegen(e) {
  e.preventDefault();
  const f = e.target;
  const daten = { name: f.name.value, lp: Number(f.lp.value), rk: Number(f.rk.value), angriff: Number(f.angriff.value),
    schaden: f.schaden.value, art: f.art.value };
  try {
    await api("POST", "/api/kampf/gegner", { ...daten, anzahl: Math.min(10, Math.max(1, Math.round(Number(f.anzahl.value) || 1))) });
    f.name.value = "";
  } catch (err) {
    melden(err.message, true);
  }
}

function gegnerEintrag(g) {
  const anteil = g.lp_max > 0 ? Math.max(0, g.lp / g.lp_max) : 0;
  const lpAendern = (d) => api("PATCH", `/api/kampf/gegner/${g.id}`, { lp: g.lp + d }).catch(fehlerMelden);
  const balken = el("div", { class: "lp-balken" }, el("i"), el("span", { text: tr(`LP ${g.lp}/${g.lp_max}`, `HP ${g.lp}/${g.lp_max}`) }));
  balken.firstChild.style.width = `${anteil * 100}%`;
  return el("li", { class: g.lp <= 0 ? "aus" : "" },
    el("div", { class: "gegner-kopf" }, el("b", { text: g.name }),
      el("span", { class: "klein", text: `${tr("RK", "AC")} ${g.rk} · ${zeichen(g.angriff)} · ${wuerfelText(g.schaden)}${g.lp <= 0 ? tr(" · ausgeschaltet", " · out of action") : ""}` })),
    balken,
    istSl() ? el("div", { class: "gegner-knoepfe" },
      el("button", { class: "mini", text: "−1", title: tr("1 LP abziehen", "Remove 1 HP"), onclick: () => lpAendern(-1) }),
      el("button", { class: "mini", text: "+1", title: tr("1 LP dazu", "Add 1 HP"), onclick: () => lpAendern(1) }),
      g.lp > 0 ? angriffAuswahl(g) : null,
      el("button", { class: "mini leise", text: "✕", title: tr("Gegner entfernen", "Remove enemy"),
        onclick: () => api("DELETE", `/api/kampf/gegner/${g.id}`).catch(fehlerMelden) })) : null);
}

// Gegner greift eine Spielerfigur an – der Server würfelt und zieht Schaden ab
function angriffAuswahl(g) {
  const s = el("select", { class: "mini", "aria-label": tr(`${g.name} greift an`, `${g.name} attacks`), onchange: () => {
    if (s.value) api("POST", `/api/kampf/gegner/${g.id}/angriff`, { charakter_id: s.value }).catch(fehlerMelden);
    s.value = "";
  } }, el("option", { value: "", text: tr("🗡 greift an …", "🗡 attacks …") }),
  [...zustand.charaktere.values()].sort(nachName).map((c) => el("option", { value: c.id, text: c.name || tr("Ohne Namen", "Unnamed") })));
  return s;
}

function kampfZeigen(stand) {
  kampfStand = stand;
  const kasten = $("#kampf");
  // Spieler sehen den Kasten nur, wenn es etwas zu sehen gibt; die Spielleitung bereitet hier Kämpfe vor
  kasten.hidden = !istSl() && !stand.aktiv && !stand.gegner.length;
  $("#kampf-kopf").textContent = stand.aktiv
    ? tr(`Kampf · Runde ${stand.runde} · am Zug: ${SEITE[stand.am_zug]}`, `Combat · round ${stand.runde} · turn: ${SEITE[stand.am_zug]}`)
    : stand.gegner.length ? tr("Kampf · noch nicht begonnen", "Combat · not started yet") : tr("Kampf", "Combat");
  kasten.classList.toggle("laeuft", stand.aktiv);
  kasten.classList.toggle("gegner-dran", stand.aktiv && stand.am_zug === "gegner");
  $("#kampf-beginnen").hidden = stand.aktiv || !stand.gegner.length;
  $("#kampf-weiter").hidden = !stand.aktiv;
  $("#kampf-beenden").hidden = !stand.aktiv && !stand.gegner.length;
  $("#gegner-liste").replaceChildren(...stand.gegner.map(gegnerEintrag));
  zielAuswahlAktualisieren();
}

// Würfelbox: Ziel-Auswahl für Angriffe (leer = RK von Hand)
function zielAuswahlAktualisieren() {
  const s = $("#w-ziel-gegner");
  if (!s) return;
  const vorher = s.value;
  s.replaceChildren(el("option", { value: "", text: tr("– RK selbst eintragen –", "– enter AC yourself –") }),
    ...lebendeGegner().map((g) => el("option", { value: g.id, text: tr(`${g.name} (RK ${g.rk}, LP ${g.lp})`, `${g.name} (AC ${g.rk}, HP ${g.lp})`) })));
  s.value = lebendeGegner().some((g) => g.id === vorher) ? vorher : "";
  s.closest("label").hidden = !lebendeGegner().length;
  $("#w-rk").closest("label").hidden = Boolean(s.value);
}

function kampfNachricht(n) {
  if (n.typ === "zustand" || n.typ === "kampf") kampfZeigen(n.kampf);
  else if (n.typ === "charakter" || n.typ === "geloescht") {
    if (istSl() && kampfStand.gegner.length) $("#gegner-liste").replaceChildren(...kampfStand.gegner.map(gegnerEintrag));
  }
}
