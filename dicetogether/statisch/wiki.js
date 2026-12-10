// Kampagnen-Wiki (nur Spielleitung): das Langzeitgedächtnis der KI lesen, berichtigen, ergänzen, Doppeltes
// zusammenführen, als Markdown sichern – und das schon Gespielte aus dem Protokoll nachtragen lassen. Die Einträge
// kommen live vom Server (Nachricht „gedaechtnis“, über gedaechtnisZeigen in erzaehlung.js). Nutzt $, el, api,
// melden, fehlerMelden und gedaechtnisZeile (sitzung.js) aus den anderen Skripten.
"use strict";

const WIKI_SYMBOL = { nsc: "👤", ort: "📍", fraktion: "🏴", faden: "🧵", entscheidung: "⚖" };
const WIKI_TYPEN = Object.fromEntries(Object.entries({ nsc: "Person", ort: "Ort", fraktion: "Fraktion", faden: "Faden",
  entscheidung: "Entscheidung" }).map(([k, name]) => [k, `${WIKI_SYMBOL[k]} ${name}`]));
// nur diese Arten können erledigt sein (wie gedaechtnis.MIT_STATUS): Knopf zum Erledigen, Text dazu
const WIKI_ERLEDIGEN = { faden: "✓ erledigt", entscheidung: "✓ abgegolten" };
const WIKI_GRUPPEN = [["nsc", "aktiv", `${WIKI_SYMBOL.nsc} Personen`], ["ort", "aktiv", `${WIKI_SYMBOL.ort} Orte`],
  ["fraktion", "aktiv", `${WIKI_SYMBOL.fraktion} Fraktionen`], ["faden", "aktiv", `${WIKI_SYMBOL.faden} Offene Fäden`],
  ["entscheidung", "aktiv", `${WIKI_SYMBOL.entscheidung} Entscheidungen mit offenen Folgen`],
  ["faden", "erledigt", "✓ Erledigte Fäden"], ["entscheidung", "erledigt", "✓ Abgegoltene Entscheidungen"]];
const wiki = { eintraege: [], suche: "", nachtrag: "" };
const wikiOffen = () => !$("#wiki").hidden;

function wikiBauen() {
  $("#wiki").replaceChildren(
    el("div", { class: "archiv-kopf" },
      el("h2", { text: "📖 Kampagnen-Wiki" }),
      el("span", { class: "luecke" }),
      el("input", { type: "search", placeholder: "Suchen …", "aria-label": "Im Wiki suchen",
        oninput: (e) => { wiki.suche = e.target.value.toLowerCase(); wikiZeichnen(); } }),
      el("button", { class: "knopf", type: "button", text: "+ Neuer Eintrag", onclick: () => wikiBearbeiten(null) }),
      el("button", { class: "knopf leise", type: "button", id: "nachtrag-start", text: "📥 Gespieltes nachtragen",
        title: "Die KI liest das ganze bisherige Protokoll und schlägt vor, was ins Gedächtnis gehört", onclick: nachtragStarten }),
      el("a", { class: "knopf leise", href: "/api/gedaechtnis/export", download: "", text: "⬇ Markdown",
        title: "Das ganze Wiki als Textdatei sichern" })),
    el("p", { class: "klein", text: "Was die KI sich über diese Kampagne merkt. Bei jeder Antwort bekommt sie nur, was gerade zur Lage passt. Nur die Spielleitung sieht das Wiki." }),
    el("div", { id: "wiki-nachtrag" }),
    el("div", { id: "wiki-inhalt" }));
}

// Gezeichnet wird nur, was zu sehen ist – sonst beim Öffnen des Reiters (ansichtWechseln)
function wikiZeigen(eintraege) {
  wiki.eintraege = eintraege;
  if (wikiOffen()) wikiZeichnen();
}

const wikiTreffer = (e) => !wiki.suche
  || [e.name, ...e.aliase, e.beschreibung].some((t) => t.toLowerCase().includes(wiki.suche));

function wikiZeichnen() {
  const inhalt = $("#wiki-inhalt");
  if (!inhalt) return;
  const gruppen = WIKI_GRUPPEN.map(([typ, status, titel]) => [titel, wiki.eintraege
    .filter((e) => e.typ === typ && (!(typ in WIKI_ERLEDIGEN) || e.status === status) && wikiTreffer(e))
    .sort((a, b) => a.name.localeCompare(b.name, "de"))]).filter(([, liste]) => liste.length);
  inhalt.replaceChildren(...(gruppen.length ? gruppen.map(([titel, liste]) => el("section", { class: "wiki-gruppe" },
    el("h3", { text: `${titel} (${liste.length})` }), ...liste.map(wikiKarte)))
    : [el("p", { class: "hinweis", text: wiki.eintraege.length ? "Nichts gefunden."
      : "Noch leer – die KI notiert Personen, Orte, Fraktionen, offene Fäden und Entscheidungen, sobald sie auftauchen." })]));
}

function wikiKarte(e) {
  const sitzungen = `Sitzung ${e.zuerst}${e.zuletzt !== e.zuerst ? `–${e.zuletzt}` : ""}`;
  return el("article", { class: `wiki-eintrag ${e.status === "aktiv" ? "" : "erledigt"}` },
    el("div", { class: "wiki-titel" },
      el("b", { text: e.name }),
      e.aliase.length ? el("span", { class: "klein", text: `auch: ${e.aliase.join(", ")}` }) : null,
      el("span", { class: "klein leise", text: sitzungen })),
    el("ul", {}, e.beschreibung.split(" · ").filter(Boolean).map((t) => el("li", { text: t }))),
    el("div", { class: "aktionen" },
      el("button", { class: "mini", type: "button", text: "✎ bearbeiten", onclick: () => wikiBearbeiten(e) }),
      e.typ in WIKI_ERLEDIGEN ? el("button", { class: "mini", type: "button", text: e.status === "aktiv" ? WIKI_ERLEDIGEN[e.typ] : "↺ wieder offen",
        onclick: () => api("PATCH", `/api/gedaechtnis/${e.id}`, { status: e.status === "aktiv" ? "erledigt" : "aktiv" }).catch(fehlerMelden) }) : null,
      el("button", { class: "mini", type: "button", text: "⇄ zusammenführen …", title: "Doppelt notiert? Einen anderen Eintrag hier hinein",
        onclick: () => wikiZusammen(e) }),
      el("button", { class: "mini leise gefahr", type: "button", text: "🗑", title: "Aus dem Gedächtnis löschen",
        onclick: () => confirm(`„${e.name}“ aus dem Gedächtnis löschen?`)
          && api("DELETE", `/api/gedaechtnis/${e.id}`).catch(fehlerMelden) })));
}

function wikiDialog() {
  let d = $("#dlg-wiki");
  if (!d) { d = el("dialog", { id: "dlg-wiki", class: "breit" }); document.body.append(d); }
  return d;
}

// e = null: neuer Eintrag
function wikiBearbeiten(e) {
  const d = wikiDialog();
  const typ = el("select", { "aria-label": "Art" }, Object.entries(WIKI_TYPEN).map(([k, t]) => el("option", { value: k, text: t })));
  typ.value = e?.typ || "nsc";
  const name = el("input", { maxlength: 80, value: e?.name || "", required: true });
  const aliase = el("input", { maxlength: 400, value: e?.aliase.join(", ") || "", placeholder: "z. B. „Vargas, die Alte“" });
  const text = el("textarea", { rows: 6, maxlength: 600, placeholder: "Wer oder was das ist – eine Zeile je Nachtrag" });
  text.value = e ? e.beschreibung.split(" · ").join("\n") : "";
  const speichern = el("button", { class: "knopf", type: "submit", text: e ? "Speichern" : "Anlegen" });
  d.replaceChildren(el("form", { method: "dialog", onsubmit: async (ev) => {
    ev.preventDefault();
    speichern.disabled = true;
    try {
      const daten = { typ: typ.value, name: name.value, beschreibung: text.value };
      if (e) await api("PATCH", `/api/gedaechtnis/${e.id}`, { ...daten, aliase: aliase.value.split(",").map((a) => a.trim()).filter(Boolean) });
      else await api("POST", "/api/gedaechtnis", daten);
      d.close();
    } catch (err) {
      speichern.disabled = false;
      fehlerMelden(err);
    }
  } },
  el("h2", { text: e ? `✎ ${e.name}` : "+ Neuer Eintrag" }),
  el("label", { class: "feld" }, el("span", { text: "Art" }), typ),
  el("label", { class: "feld" }, el("span", { text: "Name" }), name),
  e ? el("label", { class: "feld" }, el("span", { text: "Andere Namen (mit Komma getrennt) – so erkennt die KI sie wieder" }), aliase) : null,
  el("label", { class: "feld" }, el("span", { text: "Beschreibung" }), text),
  el("div", { class: "knopfreihe" }, speichern,
    el("button", { class: "knopf leise", type: "button", text: "Abbrechen", onclick: () => d.close() }))));
  d.showModal();
  name.focus();
}

function wikiZusammen(e) {
  const d = wikiDialog();
  const andere = wiki.eintraege.filter((x) => x.id !== e.id)
    .sort((a, b) => (a.typ !== e.typ) - (b.typ !== e.typ) || a.name.localeCompare(b.name, "de"));
  d.replaceChildren(el("h2", { text: `⇄ Welcher Eintrag geht in „${e.name}“ auf?` }),
    el("p", { class: "klein", text: "Die Beschreibungen werden zusammengelegt, der andere Name bleibt als „auch“ erhalten – so legt die KI ihn nicht neu an." }),
    el("div", { class: "ziel-wahl" }, andere.length ? andere.map((x) => el("button", { class: "knopf leise", type: "button",
      text: `${WIKI_TYPEN[x.typ]}: ${x.name}`, onclick: async () => {
        try {
          await api("POST", `/api/gedaechtnis/${e.id}/zusammen`, { weg: x.id });
          d.close();
          melden(`„${x.name}“ ist jetzt Teil von „${e.name}“.`);
        } catch (err) { fehlerMelden(err); }
      } })) : el("p", { class: "hinweis", text: "Es gibt keine anderen Einträge." })),
    el("button", { class: "knopf leise", type: "button", text: "Abbrechen", onclick: () => d.close() }));
  d.showModal();
}

// ---------------------------------------------------------------- Nachtrag aus dem Protokoll

function nachtragStarten() {
  if (!confirm("Die KI liest das ganze bisher Gespielte (Protokoll, Zusammenfassung, Fakten) und schlägt vor, was ins Gedächtnis gehört. "
    + "Das dauert einige Minuten und bremst so lange die Erzählung – am besten außerhalb des Spiels. Jetzt starten?")) return;
  api("POST", "/api/gedaechtnis/nachtrag").catch(fehlerMelden);
}

function nachtragZeigen(s) {
  const ort = $("#wiki-nachtrag");
  if (!ort || !s) return;
  // unverändert (neu verbunden, anderer Tab): nicht neu zeichnen – sonst wären Haken und geänderte Texte weg
  if (JSON.stringify(s) === wiki.nachtrag) return;
  wiki.nachtrag = JSON.stringify(s);
  $("#nachtrag-start").disabled = s.laeuft || s.anzahl > 0;
  const verwerfen = (frage) => el("button", { class: "knopf leise", type: "button", text: s.laeuft ? "Abbrechen" : "Verwerfen",
    onclick: () => (!frage || confirm(frage)) && api("DELETE", "/api/gedaechtnis/nachtrag").catch(fehlerMelden) });
  const hinweis = s.fehler ? el("p", { class: "fehlertext", text: s.fehler }) : null;
  const zeigen = (titel, ...inhalt) => {
    const k = kasten(titel, ...inhalt);
    k.classList.add("nachtrag");
    ort.replaceChildren(k);
  };
  if (s.laeuft) {
    zeigen("⏳ Die KI liest das bisher Gespielte …",
      el("span", { text: s.gesamt ? `Abschnitt ${s.fertig} von ${s.gesamt} · ${s.anzahl} Vorschläge bisher` : "Der Nachtrag beginnt …" }),
      el("progress", { max: s.gesamt || 1, value: s.fertig }), el("div", { class: "knopfreihe" }, verwerfen(null)));
    return;
  }
  if (!s.vorschlaege.length) {
    const fertig = s.gesamt ? el("p", { class: "klein", text: "📥 Nachtrag fertig – nichts Neues gefunden, das Gedächtnis ist auf dem Stand." }) : null;
    ort.replaceChildren(...[hinweis || fertig].filter(Boolean));
    return;
  }
  const zeilen = s.vorschlaege.map(gedaechtnisZeile);
  const alle = (an) => zeilen.forEach((z) => { z.haken.checked = an; });
  const uebernehmen = el("button", { class: "knopf", type: "button", text: "📥 Abgehaktes übernehmen", onclick: async () => {
    uebernehmen.disabled = true;
    try {
      const r = await api("POST", "/api/gedaechtnis/nachtrag/uebernehmen",
        { posten: zeilen.filter((z) => z.haken.checked).map((z) => z.posten()) });
      melden(`Ins Gedächtnis übernommen – ${r.geaendert} Einträge neu oder ergänzt.`);
    } catch (err) {
      uebernehmen.disabled = false;
      fehlerMelden(err);
    }
  } });
  zeigen(`📥 Nachtrag aus dem bisher Gespielten – ${s.vorschlaege.length} Vorschläge`, hinweis,
    el("p", { class: "klein", text: "Abhaken, was stimmt – die Texte lassen sich ändern. Übernommen wird der Reihe nach (so gibt es einen Faden, bevor er erledigt wird)." }),
    el("div", { class: "knopfreihe" },
      el("button", { class: "mini", type: "button", text: "alle an", onclick: () => alle(true) }),
      el("button", { class: "mini", type: "button", text: "alle aus", onclick: () => alle(false) })),
    el("div", { class: "nachtrag-liste" }, zeilen.map((z) => z.el)),
    el("div", { class: "knopfreihe" }, uebernehmen, verwerfen("Alle Vorschläge verwerfen?")));
}

function wikiNachricht(n) {
  if (n.typ === "zustand" || n.typ === "nachtrag") nachtragZeigen(n.nachtrag);
}

document.addEventListener("DOMContentLoaded", wikiBauen);
