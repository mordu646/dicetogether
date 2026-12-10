// Galerie: Szenenbilder je Kampagne. Nutzt $, el, api, melden, fehlerMelden aus tisch.js/gemeinsam.js.
"use strict";

const gal = { bereit: false, daten: null, gewaehlt: null, anfrage: 0 };
const datum = (s) => new Date(s * 1000).toLocaleString("de-DE", { dateStyle: "short", timeStyle: "short" });

// ---------------------------------------------------------------- Aufbau

function galerieBauen() {
  $("#galerie").replaceChildren(
    el("div", { class: "gal-kopf" }, el("h2", { text: "Galerie" }),
      el("select", { id: "gal-kampagne", "aria-label": "Kampagne", onchange: (e) => {
        // die laufende Kampagne nicht festhalten – sonst bliebe die Galerie nach „Neue Kampagne“ auf der alten
        gal.gewaehlt = gal.daten?.kampagnen.find((k) => k.id === e.target.value)?.laufend ? null : e.target.value;
        galerieAuffrischen();
      } })),
    el("details", { class: "kasten nur-sl", id: "bildstil" },
      el("summary", { text: "Bildstil der Szenenbilder" }),
      el("p", { class: "klein", text: "Wird an jeden Bild-Prompt angehängt (englisch). „Standard“ = Cyberpunk mit Neon, Chrom und Regen." }),
      el("textarea", { id: "bildstil-text", rows: 3, maxlength: 600 }),
      el("div", { class: "aktionen" },
        el("button", { class: "knopf", text: "Stil speichern", onclick: () => stilSpeichern($("#bildstil-text").value) }),
        el("button", { class: "knopf leise", text: "Standard", onclick: () => stilSpeichern("") }))),
    el("div", { class: "gal-raster", id: "gal-raster" }),
  );
}

// Leer = Standardstil (steht dann als Platzhalter da)
function stilZeigen(e) {
  $("#bildstil-text").value = e.bildstil;
  $("#bildstil-text").placeholder = `Standard: ${e.bildstil_standard}`;
}

async function stilSpeichern(text) {
  try {
    stilZeigen(await api("PUT", "/api/einstellungen", { bildstil: text }));
    melden("Bildstil gespeichert");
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
    text: `${k.name}${k.laufend ? " (laufend)" : ""} – ${k.anzahl} Bild${k.anzahl === 1 ? "" : "er"}` })));
  $("#gal-kampagne").value = g.kampagne;
  $("#gal-raster").replaceChildren(...(g.bilder.length ? [...g.bilder].reverse().map(bildKachel)
    : [el("p", { class: "hinweis", text: "Noch keine Szenenbilder in dieser Kampagne. Schalte in der Erzählung „🖼 Bilder“ ein." })]));
}

function bildKachel(b) {
  return el("figure", { class: "gal-bild", "data-datei": b.datei },
    el("img", { src: b.klein, alt: b.titel || "Szenenbild", loading: "lazy", onclick: () => bildGross(b) }),
    el("figcaption", {}, el("span", { text: b.titel || "Ohne Titel" }), el("small", { text: datum(b.zeit) }),
      el("span", { class: "nur-sl gal-knoepfe" },
        el("button", { class: "mini", text: "zeigen", title: "Wieder groß zeigen – am Tisch",
          onclick: () => api("POST", `/api/galerie/${b.datei}`).then(() => melden("Bild wird gezeigt")).catch(fehlerMelden) }),
        el("button", { class: "mini leise gefahr", text: "✕", title: "Aus der Galerie löschen",
          onclick: () => confirm("Dieses Bild endgültig löschen?") && api("DELETE", `/api/galerie/${b.datei}`).catch(fehlerMelden) }))));
}

function bildGross(b) {
  let d = $("#dlg-bild");
  if (!d) { d = el("dialog", { id: "dlg-bild", class: "breit", onclick: (e) => { if (e.target === d) d.close(); } }); document.body.append(d); }
  d.replaceChildren(el("h2", {}, `${b.titel || "Szenenbild"} `, el("button", { class: "mini leise", text: "✕", onclick: () => d.close() })),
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
