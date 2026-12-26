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
      el("input", { id: "hitze-grund", placeholder: tr("Anlass (optional)", "Reason (optional)"), maxlength: 120, list: "hitze-anlaesse",
        "aria-label": tr("Anlass für die Hitze", "Reason for the Heat") }),
      el("datalist", { id: "hitze-anlaesse" }, (zustand.regeln.hitze_anlaesse || []).map(([a, n]) => el("option", { value: uebersetzt(a), label: `+${n}` }))),
      el("div", { class: "hitze-knoepfe" }, [-2, -1, 1, 2, 3, 5].map((n) => el("button", { class: "mini", type: "button",
        text: n > 0 ? `+${n}` : `${n}`, title: `${tr("Hitze", "Heat")} ${n > 0 ? "+" : ""}${n}`, onclick: () => hitzeAendern(n) })),
      el("button", { class: "mini", type: "button", text: tr("laut Tabelle", "per table"), title: tr("Hitze nach dem gewählten Anlass aus der Liste", "Heat for the reason picked from the list"),
        onclick: () => {
          const a = (zustand.regeln.hitze_anlaesse || []).find(([t]) => t === hitzeGrund());
          if (a) hitzeAendern(a[1]); else melden(tr("Bitte einen Anlass aus der Liste wählen.", "Please pick a reason from the list."), true);
        } }),
      el("button", { class: "mini leise", type: "button", text: tr("💸 Strafe zahlen", "💸 Pay a fine"), title: tr("Nur bis Hitze 3: 1W6 × 1.000 $ × Hitze, danach Hitze −1", "Only up to Heat 3: 1d6 × $1,000 × Heat, then Heat −1"),
        onclick: hitzeStrafe }))),
    el("details", { class: "nur-sl module-schalter" }, el("summary", { text: tr("🧩 Zusatzregeln dieser Kampagne", "🧩 Optional rules of this campaign") }),
      ...(zustand.regeln.module || []).map((m) => el("label", { class: "feld haken", title: uebersetzt(m.kurz) },
        el("input", { type: "checkbox", "data-modul": m.key, onchange: (e) => modulSchalten(m.key, e.target) }),
        el("span", {}, el("b", { text: uebersetzt(m.name) }), el("span", { class: "klein", text: ` – ${uebersetzt(m.kurz)}` })))),
      el("p", { class: "klein", text: tr("Gilt für die laufende Kampagne; ein neues Abenteuer übernimmt die Schalter. Was schon im Bogen steht, bleibt beim Ausschalten erhalten.",
        "Applies to the current campaign; a new adventure keeps the switches. Whatever is already on a sheet stays when you turn a rule off.") })));
}

function zusatzKopfZeigen() {
  const h = $("#hitze-anzeige");
  if (!h) return;
  h.hidden = $("#hitze-sl").hidden = !modulAn("hitze");
  h.className = `hitze stufe-${zus.hitze >= 6 ? "hoch" : zus.hitze >= 4 ? "mittel" : zus.hitze >= 1 ? "niedrig" : "null"}`;
  h.replaceChildren(el("b", { text: tr(`🔥 Hitze ${zus.hitze}`, `🔥 Heat ${zus.hitze}`) }), el("span", { class: "klein", text: uebersetzt(zus.hitze_text) }));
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

// Der Anlass aus der Liste geht deutsch an den Server (Verlauf, KI), Selbstgetipptes wie geschrieben
function hitzeGrund() {
  const text = $("#hitze-grund").value.trim();
  return (zustand.regeln.hitze_anlaesse || []).find(([a]) => uebersetzt(a) === text)?.[0] ?? text;
}

function hitzeAendern(um) {
  api("POST", "/api/hitze", { um, grund: hitzeGrund() })
    .then((r) => { melden(r.text); $("#hitze-grund").value = ""; }).catch(fehlerMelden);
}

async function hitzeStrafe() {
  const figuren = [...zustand.charaktere.values()].sort(nachName);
  if (!figuren.length) return melden(tr("Es gibt noch keine Figur, die zahlen könnte.", "There is no character yet who could pay."), true);
  const wer = await zielWaehlen(tr(`Strafe: 1W6 × 1.000 $ × Hitze ${zus.hitze} – wer zahlt?`, `Fine: 1d6 × $1,000 × Heat ${zus.hitze} – who pays?`), figuren, false);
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
    if (immer) melden(tr(`✓ ${c.name}: Der Bogen passt zum Regelwerk.`, `✓ ${c.name}: The sheet matches the rules.`));
    return false;
  }
  const pdf = (s) => el("a", { href: `/api/regelwerk.pdf#page=${s}`, target: "_blank", rel: "noopener", text: tr(`Regelwerk Seite ${s} ↗`, `Rulebook page ${s} ↗`) });
  const anpassen = async (keys, d) => {
    try {
      const r = await api("POST", `/api/charaktere/${cid}/pruefung`, { keys });
      melden(r.text);
      d.close();
      if (keys.length) setTimeout(() => regelcheckZeigen(cid, true).catch(fehlerMelden), 400);
    } catch (e) { fehlerMelden(e); }
  };
  let d;
  d = dialogZeigen("dlg-regelcheck", tr(`📋 Regelcheck: ${c.name}`, `📋 Rules check: ${c.name}`),
    el("p", { text: tr("Hallo! Kurz vorweg, warum du dieses Fenster siehst:", "Hi! First, a quick note on why you're seeing this window:") }),
    el("p", { text: tr("Dicetogether gleicht jeden Charakterbogen automatisch mit dem Regelwerk ab. So spielen alle nach "
      + "denselben Regeln, und es bleibt für die ganze Gruppe fair. Niemand soll Vor- oder Nachteile haben, nur weil sich beim Eintragen versehentlich "
      + "ein Fehler eingeschlichen hat.",
      "Dicetogether automatically compares every character sheet with the rules. That way everyone plays by the same rules and it stays fair "
      + "for the whole group. Nobody should have an advantage or disadvantage just because a mistake slipped in while filling out a sheet.") }),
    el("p", { text: tr("Das ist also kein Vorwurf. Solche Unstimmigkeiten passieren schnell, gerade wenn Werte von Hand "
      + "eingetragen werden.", "So nobody is blaming you. Mismatches like these happen easily, especially when values are entered by hand.") }),
    el("p", { text: tr("Bei deinem Bogen ist uns Folgendes aufgefallen. Zu jedem Punkt steht dabei, was nicht passt, warum, "
      + "und wo du es im Regelwerk nachlesen kannst:",
      "Here is what we noticed on your sheet. Each point says what doesn't fit, why, and where to look it up in the rulebook:") }),
    el("ol", { class: "regelcheck" }, befunde.map((b) => el("li", {},
      el("b", { text: b.titel }),
      el("p", { class: "klein", text: b.warum }),
      el("p", { class: "klein" }, tr("Jetzt: ", "Now: "), el("b", { text: b.ist }), tr(" → nach Anpassung: ", " → after the change: "), el("b", { text: b.soll }), " · ", pdf(b.seite)),
      el("button", { class: "mini leise", type: "button", text: tr("Nur diesen Punkt anpassen", "Change only this point"), onclick: () => anpassen([b.key], d) })))),
    el("p", { class: "klein" }, tr("Das ganze Regelwerk zum Nachschlagen: ", "The whole rulebook to look things up: "),
      el("a", { href: "/api/regelwerk.pdf", target: "_blank", rel: "noopener", text: tr("📖 Regelwerk (PDF) öffnen", "📖 Open the rulebook (PDF)") }),
      tr(" – es liegt auch im Bogen unter „Ausrüstung“.", " – you'll also find it on the sheet under “Gear”.")),
    el("p", { text: tr("Wie möchtest du weitermachen?", "How would you like to continue?") }),
    el("div", { class: "aktionen" },
      el("button", { class: "knopf voll", type: "button", text: tr("✓ Alles anpassen lassen", "✓ Change everything for me"), onclick: () => {
        if (confirm(tr("Folgendes wird geändert – der alte Wert fällt weg:", "This will be changed – the old value is dropped:") + "\n\n" + befunde.map((b) => `• ${b.titel}: ${b.ist} → ${b.soll}`).join("\n")))
          anpassen([], d);
      } }),
      el("button", { class: "knopf", type: "button", text: tr("✏ Selbst umbauen", "✏ Change it myself"), onclick: () => {
        d.close();
        melden(tr("Waffen, Rüstung und Cyberware kannst du direkt im Bogen ändern; Fertigkeiten und LP über „Nur diesen Punkt anpassen“ oder die Spielleitung. Den Regelcheck findest du im Bogen unter „Ausrüstung“.",
          "You can change weapons, armor and cyberware right on the sheet; skills and HP via “Change only this point” or the game master. You'll find the rules check on the sheet under “Gear”."));
      } }),
      el("button", { class: "knopf leise", type: "button", text: tr("Später", "Later"), onclick: () => d.close() })),
    el("p", { class: "klein", text: tr("Fragen dazu? Sprich gern die Spielleitung an.", "Questions? Just ask your game master.") }));
  return true;
}
