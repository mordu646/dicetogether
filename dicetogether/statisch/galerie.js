// Galerie: Szenenbilder je Kampagne. Nutzt $, el, api, melden, fehlerMelden aus tisch.js/gemeinsam.js.
"use strict";

const gal = { bereit: false, daten: null, gewaehlt: null, anfrage: 0 };
const datum = (s) => new Date(s * 1000).toLocaleString(tr("de-DE", "en-US"), { dateStyle: "short", timeStyle: "short" });

// ---------------------------------------------------------------- Aufbau

function galerieBauen() {
  $("#galerie").replaceChildren(
    el("div", { class: "gal-kopf" }, el("h2", { text: tr("Galerie", "Gallery") }),
      el("select", { id: "gal-kampagne", "aria-label": tr("Kampagne", "Campaign"), onchange: (e) => {
        // die laufende Kampagne nicht festhalten – sonst bliebe die Galerie nach „Neue Kampagne“ auf der alten
        gal.gewaehlt = gal.daten?.kampagnen.find((k) => k.id === e.target.value)?.laufend ? null : e.target.value;
        galerieAuffrischen();
      } })),
    el("details", { class: "kasten nur-sl", id: "bildstil" },
      el("summary", { text: tr("Bildstil der Szenenbilder", "Style of the scene pictures") }),
      el("p", { class: "klein", text: tr("Wird an jeden Bild-Prompt angehängt (englisch). „Standard“ = Cyberpunk mit Neon, Chrom und Regen.", "Added to every picture prompt (in English). “Default” = cyberpunk with neon, chrome and rain.") }),
      el("textarea", { id: "bildstil-text", rows: 3, maxlength: 600 }),
      el("div", { class: "aktionen" },
        el("button", { class: "knopf", text: tr("Stil speichern", "Save style"), onclick: () => stilSpeichern($("#bildstil-text").value) }),
        el("button", { class: "knopf leise", text: tr("Standard", "Default"), onclick: () => stilSpeichern("") }))),
    el("div", { class: "gal-raster", id: "gal-raster" }),
  );
}

// Leer = Standardstil (steht dann als Platzhalter da)
function stilZeigen(e) {
  $("#bildstil-text").value = e.bildstil;
  $("#bildstil-text").placeholder = tr(`Standard: ${e.bildstil_standard}`, `Default: ${e.bildstil_standard}`);
}

async function stilSpeichern(text) {
  try {
    stilZeigen(await api("PUT", "/api/einstellungen", { bildstil: text }));
    melden(tr("Bildstil gespeichert", "Picture style saved"));
  } catch (err) { fehlerMelden(err); }
}

// ---------------------------------------------------------------- Galerie

// Geladen wird nur, wenn die Galerie offen ist – sonst beim nächsten Öffnen (ansichtWechseln ruft das auf)
function galerieAuffrischen() {
  gal.daten = null;
  if (!gal.bereit || $("#galerie").hidden) return; // bereit: erst nach der Anmeldung (erste Live-Nachricht)
  const k = gal.gewaehlt; // gewählte ältere Kampagne, sonst (null) die laufende
  const nr = ++gal.anfrage; // nur die neueste Antwort zählt – Anfragen können sich überholen
  api("GET", `/api/galerie${k ? `?kampagne=${encodeURIComponent(k)}` : ""}`)
    .then((d) => { if (nr === gal.anfrage) { gal.daten = d; galerieZeichnen(); } }).catch(fehlerMelden);
}

function galerieZeichnen() {
  const g = gal.daten;
  if (!g) return;
  $("#gal-kampagne").replaceChildren(...g.kampagnen.map((k) => el("option", { value: k.id,
    text: `${k.name || OHNE_NAMEN}${k.laufend ? tr(" (laufend)", " (current)") : ""} – ${k.anzahl} ${k.anzahl === 1 ? tr("Bild", "picture") : tr("Bilder", "pictures")}` })));
  $("#gal-kampagne").value = g.kampagne;
  $("#gal-raster").replaceChildren(...(g.bilder.length ? [...g.bilder].reverse().map(bildKachel)
    : [el("p", { class: "hinweis", text: tr("Noch keine Szenenbilder in dieser Kampagne. Schalte in der Erzählung „🖼 Bilder“ ein.", "No scene pictures in this campaign yet. Switch on “🖼 Pictures” in the Story tab.") })]));
}

function bildKachel(b) {
  return el("figure", { class: "gal-bild", "data-datei": b.datei },
    el("img", { src: b.klein, alt: b.titel || tr("Szenenbild", "Scene picture"), loading: "lazy", onclick: () => bildGross(b) }),
    el("figcaption", {}, el("span", { text: b.titel || tr("Ohne Titel", "Untitled") }), el("small", { text: datum(b.zeit) }),
      el("span", { class: "nur-sl gal-knoepfe" },
        el("button", { class: "mini", text: tr("zeigen", "show"), title: tr("Wieder groß zeigen – am Tisch", "Show it large again – at the table"),
          onclick: () => api("POST", `/api/galerie/${b.datei}`).then(() => melden(tr("Bild wird gezeigt", "Picture is being shown"))).catch(fehlerMelden) }),
        el("button", { class: "mini leise gefahr", text: "✕", title: tr("Aus der Galerie löschen", "Delete from the gallery"),
          onclick: () => confirm(tr("Dieses Bild endgültig löschen?", "Delete this picture for good?")) && api("DELETE", `/api/galerie/${b.datei}`).catch(fehlerMelden) }))));
}

function bildGross(b) {
  let d = $("#dlg-bild");
  if (!d) { d = el("dialog", { id: "dlg-bild", class: "breit", onclick: (e) => { if (e.target === d) d.close(); } }); document.body.append(d); }
  d.replaceChildren(el("h2", {}, `${b.titel || tr("Szenenbild", "Scene picture")} `, el("button", { class: "mini leise", text: "✕", onclick: () => d.close() })),
    el("img", { class: "gal-gross", src: b.url, alt: "" }),
    el("p", { class: "klein", text: b.prompt || "" }));
  d.showModal();
}

// ---------------------------------------------------------------- Live-Nachrichten (aus tisch.js weitergereicht)

function galerieNachricht(n) {
  if (n.typ === "zustand") {
    gal.bereit = true;
    stilZeigen(n.einstellungen);
    galerieAuffrischen();
  } else if (n.typ === "galerie_geaendert") { // ein Abenteuer samt Bildern gelöscht
    if (gal.gewaehlt === n.kampagne) gal.gewaehlt = null;
    galerieAuffrischen();
  } else if (n.typ === "galerie_neu" || n.typ === "galerie_geloescht" || n.typ === "kampagne_name"
             || (n.typ === "kampagne" && !gal.daten?.kampagnen.some((k) => k.laufend && k.id === n.kampagne.id))) {
    galerieAuffrischen(); // selten (alle paar Minuten): einfach neu laden statt Zähler und Raster nachzuführen
  } else if (n.typ === "einstellungen") {
    if (document.activeElement !== $("#bildstil-text")) stilZeigen(n.einstellungen);
  }
}

document.addEventListener("DOMContentLoaded", galerieBauen);
