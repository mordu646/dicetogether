// Archiv beendeter Abenteuer: alle können sie nachlesen; Gedächtnis und geheimer Plan sieht nur die Spielleitung,
// löschen darf nur sie. Beenden selbst passiert im Kampagnen-Gedächtnis (abenteuerBeenden). Nutzt $, el, api, melden,
// fehlerMelden, istSl, absaetze, gal/galerieAuffrischen/ansichtWechseln aus den anderen Skripten.
"use strict";

const arch = { bereit: false, liste: null, offen: null, anfrage: 0 };
const tag = (s) => new Date(s * 1000).toLocaleDateString(tr("de-DE", "en-US"), { dateStyle: "medium" });

function archivBauen() {
  $("#archiv").replaceChildren(el("h2", { text: tr("Archiv – beendete Abenteuer", "Archive – finished adventures") }), el("div", { id: "archiv-inhalt" }));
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
        el("b", { text: a.name || OHNE_NAMEN }), el("span", { class: "klein", text: tr(`beendet am ${tag(a.beendet)} · ${a.eintraege} Einträge`, `ended on ${tag(a.beendet)} · ${a.eintraege} entries`) })))))
    : el("p", { class: "hinweis", text: tr("Noch kein Abenteuer beendet. Die Spielleitung beendet eines im Reiter „Erzählung“ unter „Kampagnen-Gedächtnis“ – dann landet es hier zum Nachlesen.", "No finished adventures yet. The game master ends one in the “Story” tab under “Campaign memory” – then you can read it here.") }));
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
        el("button", { class: "knopf leise", text: tr("← alle Abenteuer", "← all adventures"), onclick: archivListeZeichnen }),
        el("h3", { text: a.name || OHNE_NAMEN }),
        el("span", { class: "klein", text: a.beendet ? tr(`beendet am ${tag(a.beendet)}`, `ended on ${tag(a.beendet)}`) : "" }),
        el("span", { class: "luecke" }),
        el("button", { class: "knopf leise", text: tr("🖼 Szenenbilder", "🖼 Scene pictures"), onclick: () => { gal.gewaehlt = kid; ansichtWechseln("galerie"); galerieAuffrischen(); } }),
        istSl() ? el("button", { class: "knopf leise gefahr", text: tr("🗑 Endgültig löschen", "🗑 Delete for good"), onclick: () => archivLoeschen(a) }) : null),
      sl(tr("Gedächtnis: Was bisher geschah", "Memory: The story so far"), a.zusammenfassung),
      sl(tr("Welt & Kampagne", "World & campaign"), a.hintergrund),
      sl(tr("Wichtige Fakten", "Important facts"), a.fakten?.join("\n")),
      sl(tr("Geheimer Plan", "Secret plan"), a.plan),
      el("ol", { class: "erz-verlauf archiv-verlauf" }, ...(a.verlauf.length ? a.verlauf.map(archivEintrag)
        : [el("li", { class: "hinweis", text: tr("In diesem Abenteuer wurde nichts erzählt.", "Nothing was told in this adventure.") })]))].filter(Boolean));
  } catch (err) { fehlerMelden(err); archivAuffrischen(); }
}

function archivEintrag(e) {
  if (e.rolle === "wurf") return e.wurf ? verlaufWurf(e) : el("li", { class: "erz wurfzeile", text: `🎲 ${vonWem(e)} – ${e.text}` });
  const art = e.rolle === "spielleitung" ? "sl" : `spieler ${e.name === "Tisch" ? "tisch" : ""}`; // nicht übersetzen: Schlüssel
  return el("li", { class: `erz ${art}` }, el("div", { class: "wer", text: vonWem(e) }), absaetze(textVon(e)));
}

function archivLoeschen(a) {
  const name = a.name || OHNE_NAMEN;
  if (!confirm(tr(`„${name}“ endgültig löschen?\n\nVerlauf, Protokoll, Gedächtnis, Szenenbilder dieses Abenteuers sind danach weg – auch für die Spieler.`,
    `Delete “${name}” for good?\n\nThe story, log, memory and scene pictures of this adventure will be gone – for the players too.`))) return;
  api("DELETE", `/api/archiv/${a.id}`).then(() => { melden(tr(`„${name}“ gelöscht`, `“${name}” deleted`)); arch.offen = null; archivAuffrischen(); })
    .catch(fehlerMelden);
}

// ---------------------------------------------------------------- Abenteuer beenden (Spielleitung)

function abenteuerBeenden() {
  let d = $("#dlg-beenden");
  if (!d) { d = el("dialog", { id: "dlg-beenden" }); document.body.append(d); }
  const name = $("#k-name").value.trim() || tr("dieses Abenteuer", "this adventure");
  const neu = el("input", { maxlength: 80, placeholder: tr("z. B. „Neonregen – Teil 2“", "e.g. “Neon Rain – Part 2”"), required: true });
  const los = (alte) => {
    if (!neu.value.trim()) { neu.focus(); return melden(tr("Bitte dem neuen Abenteuer einen Namen geben.", "Please give the new adventure a name."), true); }
    if (alte === "loeschen" && !confirm(tr(`„${name}“ wirklich endgültig löschen?\n\nVerlauf, Protokoll, Gedächtnis und Szenenbilder sind danach weg.`,
      `Really delete “${name}” for good?\n\nThe story, log, memory and scene pictures will be gone.`))) return;
    const knoepfe = [...d.querySelectorAll("button")];
    knoepfe.forEach((b) => { b.disabled = true; }); // ein Doppelklick würde sonst auch das neue Abenteuer gleich beenden
    api("POST", "/api/kampagne/neu", { name: neu.value, alte })
      .then(() => { d.close(); melden(alte === "loeschen"
        ? tr(`„${name}“ gelöscht – „${neu.value.trim()}“ beginnt`, `“${name}” deleted – “${neu.value.trim()}” begins`)
        : tr(`„${name}“ liegt im Archiv – „${neu.value.trim()}“ beginnt`, `“${name}” is in the archive – “${neu.value.trim()}” begins`)); })
      .catch(fehlerMelden)
      .finally(() => knoepfe.forEach((b) => { b.disabled = false; }));
  };
  d.replaceChildren(
    el("h3", { text: tr(`„${name}“ beenden`, `End “${name}”`) }),
    el("label", { class: "feld" }, el("span", { text: tr("Name des neuen Abenteuers", "Name of the new adventure") }), neu),
    el("p", { class: "klein", text: tr("Was soll mit dem bisherigen passieren? Die Figuren bleiben in beiden Fällen erhalten.", "What should happen to the current one? The characters are kept either way.") }),
    el("div", { class: "beenden-wahl" },
      el("button", { class: "knopf", onclick: () => los("archiv") },
        el("b", { text: tr("📚 Ins Archiv", "📚 To the archive") }), el("span", { class: "klein", text: tr("Alle können es im Reiter „Archiv“ nachlesen. Szenenbilder bleiben.", "Everyone can read it in the “Archive” tab. Scene pictures are kept.") })),
      el("button", { class: "knopf gefahr", onclick: () => los("loeschen") },
        el("b", { text: tr("🗑 Komplett löschen", "🗑 Delete completely") }), el("span", { class: "klein", text: tr("Verlauf, Protokoll, Gedächtnis und Szenenbilder – endgültig.", "Story, log, memory and scene pictures – for good.") }))),
    el("div", { class: "aktionen" }, el("button", { class: "knopf leise", text: tr("Abbrechen", "Cancel"), onclick: () => d.close() })));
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
