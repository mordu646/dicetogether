// Archiv beendeter Abenteuer: alle können sie nachlesen; Gedächtnis und geheimer Plan sieht nur die Spielleitung,
// löschen darf nur sie. Beenden selbst passiert im Kampagnen-Gedächtnis (abenteuerBeenden). Nutzt $, el, api, melden,
// fehlerMelden, istSl, absaetze, gal/galerieAuffrischen/ansichtWechseln aus den anderen Skripten.
"use strict";

const arch = { bereit: false, liste: null, offen: null, anfrage: 0 };
const tag = (s) => new Date(s * 1000).toLocaleDateString("de-DE", { dateStyle: "medium" });

function archivBauen() {
  $("#archiv").replaceChildren(el("h2", { text: "Archiv – beendete Abenteuer" }), el("div", { id: "archiv-inhalt" }));
}

// Geladen wird nur, wenn der Reiter offen ist – sonst beim nächsten Öffnen
async function archivAuffrischen() {
  arch.liste = null;
  if (!arch.bereit || $("#archiv").hidden) return;
  const nr = ++arch.anfrage; // nur die neueste Antwort zählt
  try {
    const liste = await api("GET", "/api/archiv");
    if (nr !== arch.anfrage) return;
    arch.liste = liste;
    // ein offenes Abenteuer nicht neu zeichnen (Leseposition bleibt) – außer es wurde inzwischen gelöscht
    if (!arch.offen || !liste.some((a) => a.id === arch.offen)) archivListeZeichnen();
  } catch (err) { fehlerMelden(err); }
}

function archivListeZeichnen() {
  arch.offen = null;
  if (!arch.liste) return archivAuffrischen(); // wird gerade (neu) geladen
  $("#archiv-inhalt").replaceChildren(arch.liste.length
    ? el("ul", { class: "archiv-liste" }, ...arch.liste.map((a) => el("li", {},
      el("button", { class: "archiv-karte", onclick: () => archivOeffnen(a.id) },
        el("b", { text: a.name }), el("span", { class: "klein", text: `beendet am ${tag(a.beendet)} · ${a.eintraege} Einträge` })))))
    : el("p", { class: "hinweis", text: "Noch kein Abenteuer beendet. Die Spielleitung beendet eines im Reiter „Erzählung“ unter „Kampagnen-Gedächtnis“ – dann landet es hier zum Nachlesen." }));
}

async function archivOeffnen(kid) {
  const nr = ++arch.anfrage;
  try {
    const a = await api("GET", `/api/archiv/${kid}`);
    if (nr !== arch.anfrage) return;
    arch.offen = kid;
    const sl = (titel, text) => (istSl() && text ? el("details", { class: "kasten" }, el("summary", { text: titel }), absaetze(text)) : null);
    $("#archiv-inhalt").replaceChildren(...[ // (replaceChildren schriebe null als „null“ hin – daher gefiltert)
      el("div", { class: "archiv-kopf" },
        el("button", { class: "knopf leise", text: "← alle Abenteuer", onclick: archivListeZeichnen }),
        el("h3", { text: a.name || "Ohne Namen" }),
        el("span", { class: "klein", text: a.beendet ? `beendet am ${tag(a.beendet)}` : "" }),
        el("span", { class: "luecke" }),
        el("button", { class: "knopf leise", text: "🖼 Szenenbilder", onclick: () => { gal.gewaehlt = kid; ansichtWechseln("galerie"); galerieAuffrischen(); } }),
        istSl() ? el("button", { class: "knopf leise gefahr", text: "🗑 Endgültig löschen", onclick: () => archivLoeschen(a) }) : null),
      sl("Gedächtnis: Was bisher geschah", a.zusammenfassung),
      sl("Welt & Kampagne", a.hintergrund),
      sl("Wichtige Fakten", a.fakten?.join("\n")),
      sl("Geheimer Plan", a.plan),
      el("ol", { class: "erz-verlauf archiv-verlauf" }, ...(a.verlauf.length ? a.verlauf.map(archivEintrag)
        : [el("li", { class: "hinweis", text: "In diesem Abenteuer wurde nichts erzählt." })]))].filter(Boolean));
  } catch (err) { fehlerMelden(err); archivAuffrischen(); }
}

function archivEintrag(e) {
  if (e.rolle === "wurf") return el("li", { class: "erz wurfzeile", text: `🎲 ${e.name} – ${e.text}` });
  const art = e.rolle === "spielleitung" ? "sl" : `spieler ${e.name === "Tisch" ? "tisch" : ""}`;
  return el("li", { class: `erz ${art}` }, el("div", { class: "wer", text: e.rolle === "spielleitung" ? "Spielleitung" : e.name }), absaetze(e.text));
}

function archivLoeschen(a) {
  if (!confirm(`„${a.name}“ endgültig löschen?\n\nVerlauf, Protokoll, Gedächtnis, Szenenbilder dieses Abenteuers sind danach weg – auch für die Spieler.`)) return;
  api("DELETE", `/api/archiv/${a.id}`).then(() => { melden(`„${a.name}“ gelöscht`); arch.offen = null; archivAuffrischen(); })
    .catch(fehlerMelden);
}

// ---------------------------------------------------------------- Abenteuer beenden (Spielleitung)

function abenteuerBeenden() {
  let d = $("#dlg-beenden");
  if (!d) { d = el("dialog", { id: "dlg-beenden" }); document.body.append(d); }
  const name = $("#k-name").value.trim() || "dieses Abenteuer";
  const neu = el("input", { maxlength: 80, placeholder: "z. B. „Neonregen – Teil 2“", required: true });
  const los = (alte) => {
    if (!neu.value.trim()) { neu.focus(); return melden("Bitte dem neuen Abenteuer einen Namen geben.", true); }
    if (alte === "loeschen" && !confirm(`„${name}“ wirklich endgültig löschen?\n\nVerlauf, Protokoll, Gedächtnis und Szenenbilder sind danach weg.`)) return;
    const knoepfe = [...d.querySelectorAll("button")];
    knoepfe.forEach((b) => { b.disabled = true; }); // ein Doppelklick würde sonst auch das neue Abenteuer gleich beenden
    api("POST", "/api/kampagne/neu", { name: neu.value, alte })
      .then(() => { d.close(); melden(alte === "loeschen" ? `„${name}“ gelöscht – „${neu.value.trim()}“ beginnt` : `„${name}“ liegt im Archiv – „${neu.value.trim()}“ beginnt`); })
      .catch(fehlerMelden)
      .finally(() => knoepfe.forEach((b) => { b.disabled = false; }));
  };
  d.replaceChildren(
    el("h3", { text: `„${name}“ beenden` }),
    el("label", { class: "feld" }, el("span", { text: "Name des neuen Abenteuers" }), neu),
    el("p", { class: "klein", text: "Was soll mit dem bisherigen passieren? Die Figuren bleiben in beiden Fällen erhalten." }),
    el("div", { class: "beenden-wahl" },
      el("button", { class: "knopf", onclick: () => los("archiv") },
        el("b", { text: "📚 Ins Archiv" }), el("span", { class: "klein", text: "Alle können es im Reiter „Archiv“ nachlesen. Szenenbilder bleiben." })),
      el("button", { class: "knopf gefahr", onclick: () => los("loeschen") },
        el("b", { text: "🗑 Komplett löschen" }), el("span", { class: "klein", text: "Verlauf, Protokoll, Gedächtnis und Szenenbilder – endgültig." }))),
    el("div", { class: "aktionen" }, el("button", { class: "knopf leise", text: "Abbrechen", onclick: () => d.close() })));
  d.showModal();
  neu.focus();
}

function archivNachricht(n) {
  if (n.typ === "zustand") {
    arch.bereit = true;
    archivAuffrischen();
  } else if (n.typ === "archiv") {
    archivAuffrischen();
  }
}

document.addEventListener("DOMContentLoaded", archivBauen);
