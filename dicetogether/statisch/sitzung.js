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
    el("span", { text: tr(`⏸ Sitzung ${s.nr - 1} ist beendet – Pause.`, `⏸ Session ${s.nr - 1} has ended – break.`) }),
    s.letzte?.ep?.length ? el("span", { class: "klein", text: ` ${tr("EP", "XP")}: ${s.letzte.ep.map((x) => `${x.name} +${x.ep}`).join(", ")}` }) : null,
    istSl()
      ? el("button", { class: "knopf", type: "button", text: tr(`▶ Sitzung ${s.nr} beginnen (mit Rückblick)`, `▶ Start session ${s.nr} (with recap)`),
        onclick: () => api("POST", "/api/sitzung/beginnen").catch(fehlerMelden) })
      : el("span", { class: "klein", text: tr(" Die nächste Sitzung beginnt mit einem Rückblick.", " The next session starts with a recap.") }));
}

async function sitzungBeenden() {
  let d = $("#dlg-sitzung");
  if (!d) { d = el("dialog", { id: "dlg-sitzung", class: "breit" }); document.body.append(d); }
  d.replaceChildren(el("h2", { text: tr(`🏁 Sitzung ${sitzungStand.nr} beenden`, `🏁 End session ${sitzungStand.nr}`) }),
    el("p", { class: "klein", text: tr("Die KI liest die Sitzung und schreibt Rückblick, EP-Vorschlag und was ins Gedächtnis gehört … (dauert etwa eine Minute)", "The AI is reading the session and writing a recap, suggested XP and what belongs in the memory … (takes about a minute)") }),
    el("button", { class: "knopf leise", type: "button", text: tr("Abbrechen", "Cancel"), onclick: () => d.close() }));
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
    const zahl = el("input", { type: "number", min: 0, max: 10, value: x.ep, class: "schmal", "aria-label": tr(`EP für ${x.name}`, `XP for ${x.name}`) });
    const grund = el("input", { type: "text", maxlength: 200, value: x.grund, placeholder: tr("Grund", "Reason"), "aria-label": tr(`Grund für ${x.name}`, `Reason for ${x.name}`) });
    return { x, zahl, grund, el: el("div", { class: "ep-zeile" }, el("b", { text: x.name }), zahl, el("span", { text: tr("EP", "XP") }), grund) };
  });
  const merken = (v.gedaechtnis || []).map(gedaechtnisZeile);
  const buchen = el("button", { class: "knopf", type: "button", text: tr("⭐ EP buchen & Sitzung beenden", "⭐ Book XP & end session"), onclick: async () => {
    buchen.disabled = true;
    try {
      const s = await api("POST", "/api/sitzung/ende", { rueckblick: rueckblick.value,
        ep: zeilen.map((z) => ({ charakter_id: z.x.charakter_id, ep: Number(z.zahl.value) || 0, grund: z.grund.value })),
        gedaechtnis: merken.filter((m) => m.haken.checked).map((m) => m.posten()) });
      d.close();
      if (s.gedaechtnis_fehler) melden(tr("Sitzung beendet, EP gebucht – das Gedächtnis war nicht erreichbar, bitte im Wiki nachtragen.", "Session ended, XP booked – the memory could not be reached, please add the entries in the wiki."), true);
      else melden(tr("Sitzung beendet – EP gebucht.", "Session ended – XP booked."));
    } catch (err) {
      buchen.disabled = false;
      fehlerMelden(err);
    }
  } });
  d.replaceChildren(el("h2", { text: tr(`🏁 Sitzung ${sitzungStand.nr} beenden`, `🏁 End session ${sitzungStand.nr}`) }),
    el("label", { class: "feld" }, el("span", { text: tr("📜 Rückblick – wird zu Beginn der nächsten Sitzung gezeigt", "📜 Recap – shown at the start of the next session") }), rueckblick),
    el("div", { class: "feld" }, el("span", { text: tr("⭐ Erfahrungspunkte (Vorschlag der KI – frei änderbar)", "⭐ Experience points (suggested by the AI – change them freely)") }), ...zeilen.map((z) => z.el)),
    el("div", { class: "feld" }, el("span", { text: tr("🧠 Ins Gedächtnis übernehmen (abhaken, was stimmt – Text änderbar)", "🧠 Add to memory (tick what is right – you can edit the text)") }),
      ...(merken.length ? merken.map((m) => m.el) : [el("p", { class: "klein", text: tr("Nichts Neues – das Gedächtnis ist auf dem Stand.", "Nothing new – the memory is up to date.") })])),
    el("div", { class: "knopfreihe" }, buchen, el("button", { class: "knopf leise", type: "button", text: tr("Abbrechen", "Cancel"), onclick: () => d.close() })));
}

// Ein Gedächtnis-Vorschlag als Zeile mit Haken (Sitzungsende, Nachtrag im Wiki): neuer/ergänzter Eintrag (Text
// änderbar), erledigter Faden oder abgegoltene Entscheidung (beim Nachtrag vielleicht erst per Name – es gibt ihn
// dann erst durch eine Zeile davor),
// Doppeltes. `sitzung`: aus welcher Sitzung (Nachtrag)
function gedaechtnisZeile(v) {
  const haken = el("input", { type: "checkbox", checked: v.an, "aria-label": tr("übernehmen", "accept") });
  const wann = v.sitzung ? tr(` · Sitzung ${v.sitzung}`, ` · session ${v.sitzung}`) : "";
  if (v.art === "eintrag") {
    const text = el("input", { type: "text", maxlength: 400, value: v.text, "aria-label": tr(`Text zu ${v.name}`, `Text for ${v.name}`) });
    return { haken, posten: () => ({ art: v.art, typ: v.typ, name: v.name, text: text.value, sitzung: v.sitzung }),
      el: el("label", { class: "gedaechtnis-zeile" }, haken,
        el("span", { text: `${WIKI_SYMBOL[v.typ]} ${v.bekannt ? tr("Ergänzt", "Added to") : tr("Neu", "New")}: ${v.name}${wann}` }), text) };
  }
  const text = v.art === "erledigt" ? `✓ ${v.typ === "entscheidung" ? tr("Entscheidung abgegolten", "Decision settled") : tr("Faden erledigt", "Thread done")}: ${v.name}${wann}`
    : tr(`⇄ Doppelt? „${v.weg_name}“ in „${v.name}“ zusammenführen`, `⇄ Duplicate? Merge “${v.weg_name}” into “${v.name}”`);
  return { haken, posten: () => (v.art === "erledigt" ? { art: v.art, id: v.id, typ: v.typ, name: v.name, sitzung: v.sitzung }
    : { art: v.art, behalten: v.behalten, weg: v.weg }),
  el: el("label", { class: "gedaechtnis-zeile ohne-text" }, haken, el("span", { text })) };
}

function sitzungNachricht(n) {
  if (n.typ === "zustand") sitzungZeigen(n.sitzung);
  else if (n.typ === "sitzung") {
    sitzungZeigen(n.sitzung);
    if (aktuell()) werteZeigen(aktuell()); // „Zuletzt: +N EP“ im Bogen
    if (n.ep?.length) melden(`${tr("⭐ EP vergeben", "⭐ XP awarded")}: ${n.ep.map((x) => `${x.name} +${x.ep}`).join(", ")}`);
  }
}
