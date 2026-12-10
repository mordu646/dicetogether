// Sitzungen: „Sitzung beenden“ (KI schlägt Rückblick, EP und Gedächtnis-Ergänzungen vor, die Spielleitung prüft und
// bucht) und Pause-Hinweis bis zur nächsten Sitzung, die mit dem Rückblick beginnt.
"use strict";

let sitzungStand = { offen: true, nr: 1, letzte: null };

function sitzungZeigen(s) {
  if (!s) return;
  sitzungStand = s;
  const leiste = $("#sitzung");
  if (!leiste) return;
  $("#sitzung-ende").hidden = !istSl() || !s.offen;
  leiste.hidden = s.offen;
  if (s.offen) return;
  leiste.replaceChildren(
    el("span", { text: `⏸ Sitzung ${s.nr - 1} ist beendet – Pause.` }),
    s.letzte?.ep?.length ? el("span", { class: "klein", text: ` EP: ${s.letzte.ep.map((x) => `${x.name} +${x.ep}`).join(", ")}` }) : null,
    istSl()
      ? el("button", { class: "knopf", type: "button", text: `▶ Sitzung ${s.nr} beginnen (mit Rückblick)`,
        onclick: () => api("POST", "/api/sitzung/beginnen").catch(fehlerMelden) })
      : el("span", { class: "klein", text: " Die nächste Sitzung beginnt mit einem Rückblick." }));
}

async function sitzungBeenden() {
  let d = $("#dlg-sitzung");
  if (!d) { d = el("dialog", { id: "dlg-sitzung", class: "breit" }); document.body.append(d); }
  d.replaceChildren(el("h2", { text: `🏁 Sitzung ${sitzungStand.nr} beenden` }),
    el("p", { class: "klein", text: "Die KI liest die Sitzung und schreibt Rückblick, EP-Vorschlag und was ins Gedächtnis gehört … (dauert etwa eine Minute)" }),
    el("button", { class: "knopf leise", type: "button", text: "Abbrechen", onclick: () => d.close() }));
  d.showModal();
  let v;
  try {
    v = await api("POST", "/api/sitzung/vorschlag");
  } catch (err) {
    d.close();
    fehlerMelden(err);
    return;
  }
  if (!d.open) return; // abgebrochen, während die KI schrieb
  const rueckblick = el("textarea", { rows: 8, maxlength: 3000 });
  rueckblick.value = v.rueckblick;
  const zeilen = v.ep.map((x) => {
    const zahl = el("input", { type: "number", min: 0, max: 10, value: x.ep, class: "schmal", "aria-label": `EP für ${x.name}` });
    const grund = el("input", { type: "text", maxlength: 200, value: x.grund, placeholder: "Grund", "aria-label": `Grund für ${x.name}` });
    return { x, zahl, grund, el: el("div", { class: "ep-zeile" }, el("b", { text: x.name }), zahl, el("span", { text: "EP" }), grund) };
  });
  const merken = (v.gedaechtnis || []).map(gedaechtnisZeile);
  const buchen = el("button", { class: "knopf", type: "button", text: "⭐ EP buchen & Sitzung beenden", onclick: async () => {
    buchen.disabled = true;
    try {
      const s = await api("POST", "/api/sitzung/ende", { rueckblick: rueckblick.value,
        ep: zeilen.map((z) => ({ charakter_id: z.x.charakter_id, ep: Number(z.zahl.value) || 0, grund: z.grund.value })),
        gedaechtnis: merken.filter((m) => m.haken.checked).map((m) => m.posten()) });
      d.close();
      if (s.gedaechtnis_fehler) melden("Sitzung beendet, EP gebucht – das Gedächtnis war nicht erreichbar, bitte im Wiki nachtragen.", true);
      else melden("Sitzung beendet – EP gebucht.");
    } catch (err) {
      buchen.disabled = false;
      fehlerMelden(err);
    }
  } });
  d.replaceChildren(el("h2", { text: `🏁 Sitzung ${sitzungStand.nr} beenden` }),
    el("label", { class: "feld" }, el("span", { text: "📜 Rückblick – wird zu Beginn der nächsten Sitzung gezeigt" }), rueckblick),
    el("div", { class: "feld" }, el("span", { text: "⭐ Erfahrungspunkte (Vorschlag der KI – frei änderbar)" }), ...zeilen.map((z) => z.el)),
    el("div", { class: "feld" }, el("span", { text: "🧠 Ins Gedächtnis übernehmen (abhaken, was stimmt – Text änderbar)" }),
      ...(merken.length ? merken.map((m) => m.el) : [el("p", { class: "klein", text: "Nichts Neues – das Gedächtnis ist auf dem Stand." })])),
    el("div", { class: "knopfreihe" }, buchen, el("button", { class: "knopf leise", type: "button", text: "Abbrechen", onclick: () => d.close() })));
}

// Ein Gedächtnis-Vorschlag als Zeile mit Haken (Sitzungsende, Nachtrag im Wiki): neuer/ergänzter Eintrag (Text
// änderbar), erledigter Faden oder abgegoltene Entscheidung (beim Nachtrag vielleicht erst per Name – es gibt ihn
// dann erst durch eine Zeile davor),
// Doppeltes. `sitzung`: aus welcher Sitzung (Nachtrag)
function gedaechtnisZeile(v) {
  const haken = el("input", { type: "checkbox", checked: v.an, "aria-label": "übernehmen" });
  const wann = v.sitzung ? ` · Sitzung ${v.sitzung}` : "";
  if (v.art === "eintrag") {
    const text = el("input", { type: "text", maxlength: 400, value: v.text, "aria-label": `Text zu ${v.name}` });
    return { haken, posten: () => ({ art: v.art, typ: v.typ, name: v.name, text: text.value, sitzung: v.sitzung }),
      el: el("label", { class: "gedaechtnis-zeile" }, haken,
        el("span", { text: `${WIKI_SYMBOL[v.typ]} ${v.bekannt ? "Ergänzt" : "Neu"}: ${v.name}${wann}` }), text) };
  }
  const text = v.art === "erledigt" ? `✓ ${v.typ === "entscheidung" ? "Entscheidung abgegolten" : "Faden erledigt"}: ${v.name}${wann}`
    : `⇄ Doppelt? „${v.weg_name}“ in „${v.name}“ zusammenführen`;
  return { haken, posten: () => (v.art === "erledigt" ? { art: v.art, id: v.id, typ: v.typ, name: v.name, sitzung: v.sitzung }
    : { art: v.art, behalten: v.behalten, weg: v.weg }),
  el: el("label", { class: "gedaechtnis-zeile ohne-text" }, haken, el("span", { text })) };
}

function sitzungNachricht(n) {
  if (n.typ === "zustand") sitzungZeigen(n.sitzung);
  else if (n.typ === "sitzung") {
    sitzungZeigen(n.sitzung);
    if (aktuell()) werteZeigen(aktuell()); // „Zuletzt: +N EP“ im Bogen
    if (n.ep?.length) melden(`⭐ EP vergeben: ${n.ep.map((x) => `${x.name} +${x.ep}`).join(", ")}`);
  }
}
