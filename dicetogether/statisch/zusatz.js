// Zusatzregeln (Grundregel „Hitze“): Schalter der Spielleitung je Kampagne, Hitze-Anzeige – dazu der Regelcheck der
// Bögen. Gerechnet und gewürfelt wird auf dem Server – hier wird nur angezeigt und abgefragt. Nutzt el, api, $, zustand,
// melden, fehlerMelden aus den anderen Skripten.
"use strict";

const zus = { module: {}, hitze: 0, hitze_text: "" };
const modulAn = (k) => Boolean(zus.module[k]);

// ---------------------------------------------------------------- Kasten in der rechten Spalte (Hitze + Schalter)

function zusatzBoxBauen() {
  const box = $("#zusatz-box");
  if (!box || box.dataset.gebaut) return;
  box.dataset.gebaut = "1";
  box.replaceChildren(
    el("div", { class: "hitze", id: "hitze-anzeige" }),
    el("div", { class: "hitze-sl nur-sl", id: "hitze-sl" },
      el("input", { id: "hitze-grund", placeholder: "Anlass (optional)", maxlength: 120, list: "hitze-anlaesse",
        "aria-label": "Anlass für die Hitze" }),
      el("datalist", { id: "hitze-anlaesse" }, (zustand.regeln.hitze_anlaesse || []).map(([a, n]) => el("option", { value: a, label: `+${n}` }))),
      el("div", { class: "hitze-knoepfe" }, [-2, -1, 1, 2, 3, 5].map((n) => el("button", { class: "mini", type: "button",
        text: n > 0 ? `+${n}` : `${n}`, title: `Hitze ${n > 0 ? "+" : ""}${n}`, onclick: () => hitzeAendern(n) })),
      el("button", { class: "mini", type: "button", text: "laut Tabelle", title: "Hitze nach dem gewählten Anlass aus der Liste",
        onclick: () => {
          const a = (zustand.regeln.hitze_anlaesse || []).find(([t]) => t === $("#hitze-grund").value.trim());
          if (a) hitzeAendern(a[1]); else melden("Bitte einen Anlass aus der Liste wählen.", true);
        } }),
      el("button", { class: "mini leise", type: "button", text: "💸 Strafe zahlen", title: "Nur bis Hitze 3: 1W6 × 1.000 $ × Hitze, danach Hitze −1",
        onclick: hitzeStrafe }))),
    el("details", { class: "nur-sl module-schalter" }, el("summary", { text: "🧩 Zusatzregeln dieser Kampagne" }),
      ...(zustand.regeln.module || []).map((m) => el("label", { class: "feld haken", title: m.kurz },
        el("input", { type: "checkbox", "data-modul": m.key, onchange: (e) => modulSchalten(m.key, e.target) }),
        el("span", {}, el("b", { text: m.name }), el("span", { class: "klein", text: ` – ${m.kurz}` })))),
      el("p", { class: "klein", text: "Gilt für die laufende Kampagne; ein neues Abenteuer übernimmt die Schalter. Was schon im Bogen steht, bleibt beim Ausschalten erhalten." })));
}

function zusatzKopfZeigen() {
  const h = $("#hitze-anzeige");
  if (!h) return;
  h.hidden = $("#hitze-sl").hidden = !modulAn("hitze");
  h.className = `hitze stufe-${zus.hitze >= 6 ? "hoch" : zus.hitze >= 4 ? "mittel" : zus.hitze >= 1 ? "niedrig" : "null"}`;
  h.replaceChildren(el("b", { text: `🔥 Hitze ${zus.hitze}` }), el("span", { class: "klein", text: zus.hitze_text }));
  document.querySelectorAll("[data-modul]").forEach((x) => { x.checked = modulAn(x.dataset.modul); });
}

async function modulSchalten(key, haken) {
  try {
    await api("PUT", "/api/kampagne/module", { [key]: haken.checked });
  } catch (e) {
    haken.checked = !haken.checked;
    fehlerMelden(e);
  }
}

function hitzeAendern(um) {
  api("POST", "/api/hitze", { um, grund: $("#hitze-grund").value.trim() })
    .then((r) => { melden(r.text); $("#hitze-grund").value = ""; }).catch(fehlerMelden);
}

async function hitzeStrafe() {
  const figuren = [...zustand.charaktere.values()].sort(nachName);
  if (!figuren.length) return melden("Es gibt noch keine Figur, die zahlen könnte.", true);
  const wer = await zielWaehlen(`Strafe: 1W6 × 1.000 $ × Hitze ${zus.hitze} – wer zahlt?`, figuren, false);
  if (wer) api("POST", "/api/hitze/strafe", { charakter_id: wer }).then((r) => melden(r.text)).catch(fehlerMelden);
}

function zusatzSetzen(z) {
  Object.assign(zus, z);
  zusatzBoxBauen();
  zusatzKopfZeigen();
}

function zusatzNachricht(n) {
  if (n.typ === "zustand" || n.typ === "zusatz") zusatzSetzen(n.zusatz);
  if (n.typ === "zustand") regelcheckBeimStart().catch(() => {});
}

// Einfacher Dialog mit Titel und Schließen-Knopf (wird beim ersten Mal angelegt)
function dialogZeigen(id, titel, ...inhalt) {
  let d = $(`#${id}`);
  if (!d) { d = el("dialog", { id, class: "breit" }); document.body.append(d); }
  d.replaceChildren(el("h2", {}, titel, " ", el("button", { class: "mini leise", text: "✕", onclick: () => d.close() })), ...inhalt.filter(Boolean));
  d.showModal();
  return d;
}

// ---------------------------------------------------------------- Regelcheck (pruefung.py)
// Beim ersten Laden der Seite: eigene Figuren prüfen und bei Unstimmigkeiten höflich Bescheid geben.
let regelcheckGelaufen = false;

async function regelcheckBeimStart() {
  if (regelcheckGelaufen || istSl()) return;
  regelcheckGelaufen = true;
  for (const c of zustand.charaktere.values()) {
    if (c.besitzer !== zustand.ich?.id) continue;
    if (await regelcheckZeigen(c.id, false)) return;  // eine Figur nach der anderen, nicht alle Fenster auf einmal
  }
}

// Zeigt den Regelcheck einer Figur; `immer`: auch „alles in Ordnung“ melden. Ergebnis: gab es Befunde?
async function regelcheckZeigen(cid, immer) {
  const c = zustand.charaktere.get(cid);
  const { befunde } = await api("GET", `/api/charaktere/${cid}/pruefung`);
  if (!befunde.length) {
    if (immer) melden(`✓ ${c.name}: Der Bogen passt zum Regelwerk.`);
    return false;
  }
  const pdf = (s) => el("a", { href: `/api/regelwerk.pdf#page=${s}`, target: "_blank", rel: "noopener", text: `Regelwerk Seite ${s} ↗` });
  const anpassen = async (keys, d) => {
    try {
      const r = await api("POST", `/api/charaktere/${cid}/pruefung`, { keys });
      melden(r.text);
      d.close();
      if (keys.length) setTimeout(() => regelcheckZeigen(cid, true).catch(fehlerMelden), 400);
    } catch (e) { fehlerMelden(e); }
  };
  let d;
  d = dialogZeigen("dlg-regelcheck", `📋 Regelcheck: ${c.name}`,
    el("p", { text: "Hallo! Kurz vorweg, warum du dieses Fenster siehst:" }),
    el("p", { text: "Dicetogether gleicht jeden Charakterbogen automatisch mit dem Regelwerk ab. So spielen alle nach "
      + "denselben Regeln, und es bleibt für die ganze Gruppe fair. Niemand soll Vor- oder Nachteile haben, nur weil sich beim Eintragen versehentlich "
      + "ein Fehler eingeschlichen hat." }),
    el("p", { text: "Das ist also kein Vorwurf. Solche Unstimmigkeiten passieren schnell, gerade wenn Werte von Hand "
      + "eingetragen werden." }),
    el("p", { text: "Bei deinem Bogen ist uns Folgendes aufgefallen. Zu jedem Punkt steht dabei, was nicht passt, warum, "
      + "und wo du es im Regelwerk nachlesen kannst:" }),
    el("ol", { class: "regelcheck" }, befunde.map((b) => el("li", {},
      el("b", { text: b.titel }),
      el("p", { class: "klein", text: b.warum }),
      el("p", { class: "klein" }, "Jetzt: ", el("b", { text: b.ist }), " → nach Anpassung: ", el("b", { text: b.soll }), " · ", pdf(b.seite)),
      el("button", { class: "mini leise", type: "button", text: "Nur diesen Punkt anpassen", onclick: () => anpassen([b.key], d) })))),
    el("p", { class: "klein" }, "Das ganze Regelwerk zum Nachschlagen: ",
      el("a", { href: "/api/regelwerk.pdf", target: "_blank", rel: "noopener", text: "📖 Regelwerk (PDF) öffnen" }),
      " – es liegt auch im Bogen unter „Ausrüstung“."),
    el("p", { text: "Wie möchtest du weitermachen?" }),
    el("div", { class: "aktionen" },
      el("button", { class: "knopf voll", type: "button", text: "✓ Alles anpassen lassen", onclick: () => {
        if (confirm("Folgendes wird geändert – der alte Wert fällt weg:\n\n" + befunde.map((b) => `• ${b.titel}: ${b.ist} → ${b.soll}`).join("\n")))
          anpassen([], d);
      } }),
      el("button", { class: "knopf", type: "button", text: "✏ Selbst umbauen", onclick: () => {
        d.close();
        melden("Waffen, Rüstung und Cyberware kannst du direkt im Bogen ändern; Fertigkeiten und LP über „Nur diesen Punkt anpassen“ oder die Spielleitung. Den Regelcheck findest du im Bogen unter „Ausrüstung“.");
      } }),
      el("button", { class: "knopf leise", type: "button", text: "Später", onclick: () => d.close() })),
    el("p", { class: "klein", text: "Fragen dazu? Sprich gern die Spielleitung an." }));
  return true;
}
