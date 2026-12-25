// Kampagnen-Wiki (nur Spielleitung): das Langzeitgedächtnis der KI lesen, berichtigen, ergänzen, Doppeltes
// zusammenführen, als Markdown sichern – und das schon Gespielte aus dem Protokoll nachtragen lassen. Die Einträge
// kommen live vom Server (Nachricht „gedaechtnis“, über gedaechtnisZeigen in erzaehlung.js). Nutzt $, el, api,
// melden, fehlerMelden und gedaechtnisZeile (sitzung.js) aus den anderen Skripten.
"use strict";

const WIKI_SYMBOL = { nsc: "👤", ort: "📍", fraktion: "🏴", faden: "🧵", entscheidung: "⚖" };
const WIKI_TYPEN = Object.fromEntries(Object.entries({ nsc: tr("Person", "Person"), ort: tr("Ort", "Place"),
  fraktion: tr("Fraktion", "Faction"), faden: tr("Faden", "Thread"), entscheidung: tr("Entscheidung", "Decision") }).map(([k, name]) => [k, `${WIKI_SYMBOL[k]} ${name}`]));
// nur diese Arten können erledigt sein (wie gedaechtnis.MIT_STATUS): Knopf zum Erledigen, Text dazu
const WIKI_ERLEDIGEN = { faden: tr("✓ erledigt", "✓ done"), entscheidung: tr("✓ abgegolten", "✓ settled") };
const WIKI_GRUPPEN = [["nsc", "aktiv", `${WIKI_SYMBOL.nsc} ${tr("Personen", "People")}`], ["ort", "aktiv", `${WIKI_SYMBOL.ort} ${tr("Orte", "Places")}`],
  ["fraktion", "aktiv", `${WIKI_SYMBOL.fraktion} ${tr("Fraktionen", "Factions")}`], ["faden", "aktiv", `${WIKI_SYMBOL.faden} ${tr("Offene Fäden", "Open threads")}`],
  ["entscheidung", "aktiv", `${WIKI_SYMBOL.entscheidung} ${tr("Entscheidungen mit offenen Folgen", "Decisions with open consequences")}`],
  ["faden", "erledigt", tr("✓ Erledigte Fäden", "✓ Completed threads")], ["entscheidung", "erledigt", tr("✓ Abgegoltene Entscheidungen", "✓ Settled decisions")]];
const wiki = { eintraege: [], suche: "", nachtrag: "" };
const wikiOffen = () => !$("#wiki").hidden;

function wikiBauen() {
  $("#wiki").replaceChildren(
    el("div", { class: "archiv-kopf" },
      el("h2", { text: tr("📖 Kampagnen-Wiki", "📖 Campaign wiki") }),
      el("span", { class: "luecke" }),
      el("input", { type: "search", placeholder: tr("Suchen …", "Search …"), "aria-label": tr("Im Wiki suchen", "Search the wiki"),
        oninput: (e) => { wiki.suche = e.target.value.toLowerCase(); wikiZeichnen(); } }),
      el("button", { class: "knopf", type: "button", text: tr("+ Neuer Eintrag", "+ New entry"), onclick: () => wikiBearbeiten(null) }),
      el("button", { class: "knopf leise", type: "button", id: "nachtrag-start", text: tr("📥 Gespieltes nachtragen", "📥 Catch up on past play"),
        title: tr("Die KI liest das ganze bisherige Protokoll und schlägt vor, was ins Gedächtnis gehört", "The AI reads the whole log so far and suggests what belongs in the memory"), onclick: nachtragStarten }),
      el("a", { class: "knopf leise", href: `/api/gedaechtnis/export?sprache=${SPRACHE}`, download: "", text: tr("⬇ Markdown", "⬇ Markdown"),
        title: tr("Das ganze Wiki als Textdatei sichern", "Save the whole wiki as a text file") })),
    el("p", { class: "klein", text: tr("Was die KI sich über diese Kampagne merkt. Bei jeder Antwort bekommt sie nur, was gerade zur Lage passt. Nur die Spielleitung sieht das Wiki.", "What the AI remembers about this campaign. With each reply it only gets what fits the current situation. Only the game master sees the wiki.") }),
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
    : [el("p", { class: "hinweis", text: wiki.eintraege.length ? tr("Nichts gefunden.", "Nothing found.")
      : tr("Noch leer – die KI notiert Personen, Orte, Fraktionen, offene Fäden und Entscheidungen, sobald sie auftauchen.", "Still empty – the AI notes people, places, factions, open threads and decisions as soon as they come up.") })]));
}

function wikiKarte(e) {
  const sitzungen = `${tr("Sitzung", "Session")} ${e.zuerst}${e.zuletzt !== e.zuerst ? `–${e.zuletzt}` : ""}`;
  return el("article", { class: `wiki-eintrag ${e.status === "aktiv" ? "" : "erledigt"}` },
    el("div", { class: "wiki-titel" },
      el("b", { text: e.name }),
      e.aliase.length ? el("span", { class: "klein", text: tr(`auch: ${e.aliase.join(", ")}`, `also: ${e.aliase.join(", ")}`) }) : null,
      el("span", { class: "klein leise", text: sitzungen })),
    el("ul", {}, e.beschreibung.split(" · ").filter(Boolean).map((t) => el("li", { text: t }))),
    el("div", { class: "aktionen" },
      el("button", { class: "mini", type: "button", text: tr("✎ bearbeiten", "✎ edit"), onclick: () => wikiBearbeiten(e) }),
      e.typ in WIKI_ERLEDIGEN ? el("button", { class: "mini", type: "button", text: e.status === "aktiv" ? WIKI_ERLEDIGEN[e.typ] : tr("↺ wieder offen", "↺ reopen"),
        onclick: () => api("PATCH", `/api/gedaechtnis/${e.id}`, { status: e.status === "aktiv" ? "erledigt" : "aktiv" }).catch(fehlerMelden) }) : null,
      el("button", { class: "mini", type: "button", text: tr("⇄ zusammenführen …", "⇄ merge …"), title: tr("Doppelt notiert? Einen anderen Eintrag hier hinein", "Noted twice? Merge another entry into this one"),
        onclick: () => wikiZusammen(e) }),
      el("button", { class: "mini leise gefahr", type: "button", text: "🗑", title: tr("Aus dem Gedächtnis löschen", "Delete from memory"),
        onclick: () => confirm(tr(`„${e.name}“ aus dem Gedächtnis löschen?`, `Delete “${e.name}” from the memory?`))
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
  const typ = el("select", { "aria-label": tr("Art", "Type") }, Object.entries(WIKI_TYPEN).map(([k, t]) => el("option", { value: k, text: t })));
  typ.value = e?.typ || "nsc";
  const name = el("input", { maxlength: 80, value: e?.name || "", required: true });
  const aliase = el("input", { maxlength: 400, value: e?.aliase.join(", ") || "", placeholder: tr("z. B. „Vargas, die Alte“", "e.g. “Vargas, the old lady”") });
  const text = el("textarea", { rows: 6, maxlength: 600, placeholder: tr("Wer oder was das ist – eine Zeile je Nachtrag", "Who or what this is – one line per addition") });
  text.value = e ? e.beschreibung.split(" · ").join("\n") : "";
  const speichern = el("button", { class: "knopf", type: "submit", text: e ? tr("Speichern", "Save") : tr("Anlegen", "Create") });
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
  el("h2", { text: e ? `✎ ${e.name}` : tr("+ Neuer Eintrag", "+ New entry") }),
  el("label", { class: "feld" }, el("span", { text: tr("Art", "Type") }), typ),
  el("label", { class: "feld" }, el("span", { text: "Name" }), name),
  e ? el("label", { class: "feld" }, el("span", { text: tr("Andere Namen (mit Komma getrennt) – so erkennt die KI sie wieder", "Other names (separated by commas) – this is how the AI recognizes them") }), aliase) : null,
  el("label", { class: "feld" }, el("span", { text: tr("Beschreibung", "Description") }), text),
  el("div", { class: "knopfreihe" }, speichern,
    el("button", { class: "knopf leise", type: "button", text: tr("Abbrechen", "Cancel"), onclick: () => d.close() }))));
  d.showModal();
  name.focus();
}

function wikiZusammen(e) {
  const d = wikiDialog();
  const andere = wiki.eintraege.filter((x) => x.id !== e.id)
    .sort((a, b) => (a.typ !== e.typ) - (b.typ !== e.typ) || a.name.localeCompare(b.name, "de"));
  d.replaceChildren(el("h2", { text: tr(`⇄ Welcher Eintrag geht in „${e.name}“ auf?`, `⇄ Which entry should be merged into “${e.name}”?`) }),
    el("p", { class: "klein", text: tr("Die Beschreibungen werden zusammengelegt, der andere Name bleibt als „auch“ erhalten – so legt die KI ihn nicht neu an.", "The descriptions are combined and the other name is kept under “also” – so the AI doesn't create it again.") }),
    el("div", { class: "ziel-wahl" }, andere.length ? andere.map((x) => el("button", { class: "knopf leise", type: "button",
      text: `${WIKI_TYPEN[x.typ]}: ${x.name}`, onclick: async () => {
        try {
          await api("POST", `/api/gedaechtnis/${e.id}/zusammen`, { weg: x.id });
          d.close();
          melden(tr(`„${x.name}“ ist jetzt Teil von „${e.name}“.`, `“${x.name}” is now part of “${e.name}”.`));
        } catch (err) { fehlerMelden(err); }
      } })) : el("p", { class: "hinweis", text: tr("Es gibt keine anderen Einträge.", "There are no other entries.") })),
    el("button", { class: "knopf leise", type: "button", text: tr("Abbrechen", "Cancel"), onclick: () => d.close() }));
  d.showModal();
}

// ---------------------------------------------------------------- Nachtrag aus dem Protokoll

function nachtragStarten() {
  if (!confirm(tr("Die KI liest das ganze bisher Gespielte (Protokoll, Zusammenfassung, Fakten) und schlägt vor, was ins Gedächtnis gehört. "
    + "Das dauert einige Minuten und bremst so lange die Erzählung – am besten außerhalb des Spiels. Jetzt starten?",
  "The AI reads everything played so far (log, summary, facts) and suggests what belongs in the memory. "
    + "This takes a few minutes and slows down the story meanwhile – best done outside of play. Start now?"))) return;
  api("POST", "/api/gedaechtnis/nachtrag").catch(fehlerMelden);
}

function nachtragZeigen(s) {
  const ort = $("#wiki-nachtrag");
  if (!ort || !s) return;
  // unverändert (neu verbunden, anderer Tab): nicht neu zeichnen – sonst wären Haken und geänderte Texte weg
  if (JSON.stringify(s) === wiki.nachtrag) return;
  wiki.nachtrag = JSON.stringify(s);
  $("#nachtrag-start").disabled = s.laeuft || s.anzahl > 0;
  const verwerfen = (frage) => el("button", { class: "knopf leise", type: "button", text: s.laeuft ? tr("Abbrechen", "Cancel") : tr("Verwerfen", "Discard"),
    onclick: () => (!frage || confirm(frage)) && api("DELETE", "/api/gedaechtnis/nachtrag").catch(fehlerMelden) });
  const hinweis = s.fehler ? el("p", { class: "fehlertext", text: satzUebersetzt(s.fehler) }) : null;
  const zeigen = (titel, ...inhalt) => {
    const k = kasten(titel, ...inhalt);
    k.classList.add("nachtrag");
    ort.replaceChildren(k);
  };
  if (s.laeuft) {
    zeigen(tr("⏳ Die KI liest das bisher Gespielte …", "⏳ The AI is reading what has been played so far …"),
      el("span", { text: s.gesamt ? tr(`Abschnitt ${s.fertig} von ${s.gesamt} · ${s.anzahl} Vorschläge bisher`, `Section ${s.fertig} of ${s.gesamt} · ${s.anzahl} suggestions so far`) : tr("Der Nachtrag beginnt …", "The catch-up is starting …") }),
      el("progress", { max: s.gesamt || 1, value: s.fertig }), el("div", { class: "knopfreihe" }, verwerfen(null)));
    return;
  }
  if (!s.vorschlaege.length) {
    const fertig = s.gesamt ? el("p", { class: "klein", text: tr("📥 Nachtrag fertig – nichts Neues gefunden, das Gedächtnis ist auf dem Stand.", "📥 Catch-up finished – nothing new found, the memory is up to date.") }) : null;
    ort.replaceChildren(...[hinweis || fertig].filter(Boolean));
    return;
  }
  const zeilen = s.vorschlaege.map(gedaechtnisZeile);
  const alle = (an) => zeilen.forEach((z) => { z.haken.checked = an; });
  const uebernehmen = el("button", { class: "knopf", type: "button", text: tr("📥 Abgehaktes übernehmen", "📥 Add ticked entries"), onclick: async () => {
    uebernehmen.disabled = true;
    try {
      const r = await api("POST", "/api/gedaechtnis/nachtrag/uebernehmen",
        { posten: zeilen.filter((z) => z.haken.checked).map((z) => z.posten()) });
      melden(tr(`Ins Gedächtnis übernommen – ${r.geaendert} Einträge neu oder ergänzt.`, `Added to the memory – entries new or extended: ${r.geaendert}.`));
    } catch (err) {
      uebernehmen.disabled = false;
      fehlerMelden(err);
    }
  } });
  zeigen(tr(`📥 Nachtrag aus dem bisher Gespielten – ${s.vorschlaege.length} Vorschläge`, `📥 Catch-up on past play – suggestions: ${s.vorschlaege.length}`), hinweis,
    el("p", { class: "klein", text: tr("Abhaken, was stimmt – die Texte lassen sich ändern. Übernommen wird der Reihe nach (so gibt es einen Faden, bevor er erledigt wird).", "Tick what is right – you can edit the texts. They are added in order (so a thread exists before it is completed).") }),
    el("div", { class: "knopfreihe" },
      el("button", { class: "mini", type: "button", text: tr("alle an", "all on"), onclick: () => alle(true) }),
      el("button", { class: "mini", type: "button", text: tr("alle aus", "all off"), onclick: () => alle(false) })),
    el("div", { class: "nachtrag-liste" }, zeilen.map((z) => z.el)),
    el("div", { class: "knopfreihe" }, uebernehmen, verwerfen(tr("Alle Vorschläge verwerfen?", "Discard all suggestions?"))));
}

function wikiNachricht(n) {
  if (n.typ === "zustand" || n.typ === "nachtrag") nachtragZeigen(n.nachtrag);
}

document.addEventListener("DOMContentLoaded", wikiBauen);
