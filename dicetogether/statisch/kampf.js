// Kampf-Tracker in Dicetogether: Gegner mit LP, Initiative, Runden. Steuern darf nur die Spielleitung,
// alle sehen den Stand; Spieler wählen beim Angriff einen Gegner als Ziel (RK und Treffer rechnet der Server).
// Nutzt $, zustand, melden, istSl, darf aus tisch.js.
"use strict";

let kampfStand = { aktiv: false, runde: 0, am_zug: null, ini: {}, gegner: [] };
const SEITE = { gruppe: "Gruppe", gegner: "Gegner" };
const lebendeGegner = () => kampfStand.gegner.filter((g) => g.lp > 0);

function kampfBauen() {
  const zahl = (name, beschriftung, wert, min, max) => el("label", { class: "feld" }, el("span", { text: beschriftung }),
    el("input", { name, type: "number", value: wert, min, max, required: true }));
  $("#kampf").replaceChildren(
    el("h2", {}, el("span", { id: "kampf-kopf", text: "Kampf" }),
      el("span", { class: "nur-sl kampf-knoepfe" },
        el("button", { class: "mini", id: "kampf-beginnen", text: "Beginnen", onclick: () => kampfAktion("beginnen") }),
        el("button", { class: "mini", id: "kampf-weiter", text: "Zug weiter ▶", onclick: () => kampfAktion("weiter") }),
        el("button", { class: "mini leise gefahr", id: "kampf-beenden", text: "Beenden", onclick: () => {
          if (confirm("Kampf beenden? Alle Gegner werden entfernt.")) kampfAktion("beenden");
        } }))),
    el("ul", { class: "gegner-liste", id: "gegner-liste" }),
    el("details", { class: "nur-sl gegner-neu" },
      el("summary", { text: "+ Gegner" }),
      el("form", { id: "gegner-form", onsubmit: gegnerAnlegen },
        el("label", { class: "feld" }, el("span", { text: "Name" }), el("input", { name: "name", maxlength: 60, required: true, placeholder: "z. B. Ganger" })),
        el("div", { class: "raster r4" }, zahl("lp", "LP", 6, 1, 999), zahl("rk", "RK", 12, 0, 30),
          zahl("angriff", "Angriff", 1, -5, 20),
          el("label", { class: "feld" }, el("span", { text: "Schaden" }), el("input", { name: "schaden", value: "1W6", maxlength: 20 }))),
        el("div", { class: "paar" },
          el("select", { name: "art", "aria-label": "Angriffsart" }, el("option", { value: "fern", text: "greift auf Distanz an" }),
            el("option", { value: "nah", text: "greift im Nahkampf an" })),
          el("input", { name: "anzahl", type: "number", value: 1, min: 1, max: 10, "aria-label": "Anzahl", title: "Anzahl" })),
        el("button", { type: "submit", class: "knopf voll", text: "Hinzufügen" }))),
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
  const balken = el("div", { class: "lp-balken" }, el("i"), el("span", { text: `LP ${g.lp}/${g.lp_max}` }));
  balken.firstChild.style.width = `${anteil * 100}%`;
  return el("li", { class: g.lp <= 0 ? "aus" : "" },
    el("div", { class: "gegner-kopf" }, el("b", { text: g.name }),
      el("span", { class: "klein", text: `RK ${g.rk} · ${zeichen(g.angriff)} · ${g.schaden}${g.lp <= 0 ? " · ausgeschaltet" : ""}` })),
    balken,
    istSl() ? el("div", { class: "gegner-knoepfe" },
      el("button", { class: "mini", text: "−1", title: "1 LP abziehen", onclick: () => lpAendern(-1) }),
      el("button", { class: "mini", text: "+1", title: "1 LP dazu", onclick: () => lpAendern(1) }),
      g.lp > 0 ? angriffAuswahl(g) : null,
      el("button", { class: "mini leise", text: "✕", title: "Gegner entfernen",
        onclick: () => api("DELETE", `/api/kampf/gegner/${g.id}`).catch(fehlerMelden) })) : null);
}

// Gegner greift eine Spielerfigur an – der Server würfelt und zieht Schaden ab
function angriffAuswahl(g) {
  const s = el("select", { class: "mini", "aria-label": `${g.name} greift an`, onchange: () => {
    if (s.value) api("POST", `/api/kampf/gegner/${g.id}/angriff`, { charakter_id: s.value }).catch(fehlerMelden);
    s.value = "";
  } }, el("option", { value: "", text: "🗡 greift an …" }),
  [...zustand.charaktere.values()].sort(nachName).map((c) => el("option", { value: c.id, text: c.name || "Ohne Namen" })));
  return s;
}

function kampfZeigen(stand) {
  kampfStand = stand;
  const kasten = $("#kampf");
  // Spieler sehen den Kasten nur, wenn es etwas zu sehen gibt; die Spielleitung bereitet hier Kämpfe vor
  kasten.hidden = !istSl() && !stand.aktiv && !stand.gegner.length;
  $("#kampf-kopf").textContent = stand.aktiv
    ? `Kampf · Runde ${stand.runde} · am Zug: ${SEITE[stand.am_zug]}`
    : stand.gegner.length ? "Kampf · noch nicht begonnen" : "Kampf";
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
  s.replaceChildren(el("option", { value: "", text: "– RK selbst eintragen –" }),
    ...lebendeGegner().map((g) => el("option", { value: g.id, text: `${g.name} (RK ${g.rk}, LP ${g.lp})` })));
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
