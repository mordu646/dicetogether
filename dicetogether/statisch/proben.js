// Verlangte Proben: Knöpfe im Würfelbereich und unter dem Text der Spielleitung. Welche Proben gelten, sagt der Server
// („proben“); er kennt auch Werte, Schwierigkeit und Umstände – hier wird nur gezeichnet und geklickt.
// Dazu der Würfelbereich der Spielleitung: selbst eine Probe verlangen, freier Wurf.
// Nutzt zustand, darf, istSl, aktuell aus tisch.js, erz und eintragNeuZeichnen aus erzaehlung.js.
"use strict";

const prob = { geltend: new Map(), status: [] };

const probeOffen = (p) => !p.erledigt || Boolean(p.wiederholen);  // wie probe_offen auf dem Server
const probeTitel = (p) => p.titel || p.fertigkeit_text  // ältere Abenteuer im Archiv kennen noch keinen Titel
  || zustand.regeln.rettungswuerfe.find(([k]) => k === p.rettung)?.[1] || "Probe";
const probeWofuer = { probe: (p) => `${probeTitel(p)} gegen ${p.ziel}`,
  rettung: (p) => `Rettungswurf ${probeTitel(p)}${p.ziel ? `, W20 ab ${p.ziel}` : ""}`,
  frei: (p) => p.formel };
const probeText = (p) => `${p.charakter_name}: ${probeWofuer[p.art](p)}`;

const probeSenden = (p, daten = {}) => api("POST", `/api/proben/${p.id}`, daten).catch(fehlerMelden);

// Plus und Minus mit Grund, z. B. „+1 Geschick · +2 Schleichen · −1 Umstände“
function probeRechnung(p) {
  const plus = (p.zuschlaege || []).map((z) => `${zeichen(z.wert)} ${z.name}`).join(" · ");
  return p.art === "probe" ? `${p.hinweis || "2W6"} ${plus}` : plus;
}

// Was bei einer Probe zu tun ist: Knopf für den Spieler der Figur, Auskunft für alle anderen
function probeZeile(p) {
  const figur = zustand.charaktere.get(p.charakter_id);
  const meine = darf(figur);
  const offen = probeOffen(p);
  const erfolg = wurfErgebnisText(p) && ` – ${wurfErgebnisText(p)}`;
  const teile = [];
  if (p.erledigt === "erlassen") teile.push(el("span", { class: "klein", text: "✓ keine Probe nötig" }));
  else if (p.wiederholen) {
    teile.push(el("span", { class: "klein", text: `${p.summe}${erfolg}` }));
    if (meine) {
      teile.push(el("button", { class: "mini probe", type: "button", text: `↻ Wiederholen (${p.wiederholen.name})`,
        title: "Einmal pro Szene – es zählt der neue Wurf", onclick: () => probeSenden(p, { wiederholen: true }) }),
      el("button", { class: "mini leise", type: "button", text: "so lassen", onclick: () => probeSenden(p, { wiederholen: false }) }));
    }
  } else if (p.erledigt) teile.push(el("span", { class: "klein", text: `✓ ${p.summe ?? ""}${erfolg}` }));
  else if (meine) teile.push(el("button", { class: "knopf voll probe", type: "button", text: "🎲 Jetzt würfeln", onclick: () => probeSenden(p) }));
  else teile.push(el("span", { class: "klein", text: `⏳ wartet auf ${zustand.konten.get(figur?.besitzer) || "den Spieler"}` }));
  if (offen && istSl()) {
    teile.push(el("button", { class: "mini leise", type: "button", text: "✕", title: p.wiederholen ? "Nicht auf die Wiederholung warten" : "Probe erlassen – gelingt ohne Wurf",
      onclick: () => api("DELETE", `/api/proben/${p.id}`).catch(fehlerMelden) }));
  }
  return el("div", { class: `verlangt ${offen ? "offen" : ""} ${meine ? "meine" : ""}` },
    el("b", { text: probeText(p) }),
    p.grund ? el("span", { class: "klein", text: p.grund }) : null,
    offen && !p.wiederholen && probeRechnung(p) ? el("span", { class: "klein rechnung", text: probeRechnung(p) }) : null,
    el("div", { class: "verlangt-tun" }, teile));
}

// Unter dem Text der Spielleitung; was nicht mehr gilt, steht nur noch als Merkzettel da
function probenKasten(e) {
  const geltend = e.proben.map((p) => prob.geltend.get(p.id));
  if (!geltend.some(Boolean)) {
    return el("div", { class: "proben" }, e.proben.map((p) => el("span", { class: "klein",
      text: `🎲 ${probeText(p)}${p.summe != null ? ` → ${p.summe}` : ""}` })));
  }
  const offen = geltend.some((p) => p && probeOffen(p));
  return el("div", { class: `proben ${offen ? "offen" : ""}` }, geltend.filter(Boolean).map(probeZeile));
}

// Ganz oben im Würfelbereich: eigene zuerst, dann die der anderen
function verlangtZeichnen() {
  const alle = [...prob.geltend.values()];
  const rang = (p) => (probeOffen(p) ? 0 : 2) + (darf(zustand.charaktere.get(p.charakter_id)) ? 0 : 1);
  $("#verlangt").hidden = !alle.some(probeOffen);
  $("#verlangt").replaceChildren(el("h2", { text: "🎲 Jetzt würfeln" }), ...alle.sort((a, b) => rang(a) - rang(b)).map(probeZeile));
}

function probenSetzen(proben) {
  const vorher = [...prob.geltend.values()].map((p) => p.nid);
  prob.geltend = new Map(proben.map((p) => [p.id, p]));
  verlangtZeichnen();
  for (const nid of new Set([...vorher, ...proben.map((p) => p.nid)])) {
    const e = erz.eintraege.find((x) => x.id === nid);
    const neu = proben.filter((p) => p.nid === nid);
    if (e && neu.length) e.proben = neu;  // gilt der Eintrag später nicht mehr, zeigt er noch die Ergebnisse
    eintragNeuZeichnen(nid);
  }
}

// ---------------------------------------------------------------- Würfelbereich der Spielleitung

const WAHL_UMSTAENDE = [["2", "+2 sehr günstig"], ["1", "+1 günstig"], ["0", "0 normal"], ["-1", "−1 ungünstig"], ["-2", "−2 sehr ungünstig"]];

function wurfboxLeitung() {
  const r = zustand.regeln;
  const wahl = (id, titel, liste, start) => {
    const s = el("select", { id, "aria-label": titel }, liste.map(([w, t]) => el("option", { value: w, text: t })));
    if (start) s.value = start;
    return el("label", { class: "feld" }, el("span", { text: titel }), s);
  };
  const artWechseln = () => {
    const [art, fertigkeit] = $("#v-was").value.split(":");
    $("#v-zielschuss").closest("label").hidden = fertigkeit !== "schiessen";
    $("#v-ziel").closest("label").hidden = $("#v-attribut").closest("label").hidden = art !== "probe";
    $("#v-umstaende").closest("label").hidden = art === "frei";
    $("#v-formel").closest("label").hidden = art !== "frei";
  };
  const verlangen = (e) => {
    e.preventDefault();
    const [art, was] = $("#v-was").value.split(":");
    api("POST", "/api/proben", { charakter_id: $("#v-figur").value, art, was, attribut: $("#v-attribut").value, ziel: Number($("#v-ziel").value),
      umstaende: Number($("#v-umstaende").value), grund: $("#v-grund").value, formel: $("#v-formel").value,
      zielschuss: was === "schiessen" && $("#v-zielschuss").checked })
      .then(() => { $("#v-grund").value = ""; }).catch(fehlerMelden);
  };
  const was = el("select", { id: "v-was", "aria-label": "Worauf?", onchange: artWechseln },
    el("optgroup", { label: "Fertigkeitsprobe (2W6)" }, r.fertigkeiten.map(([k, n]) => el("option", { value: `probe:${k}`, text: n }))),
    el("optgroup", { label: "Rettungswurf (W20)" }, r.rettungswuerfe.map(([k, n]) => el("option", { value: `rettung:${k}`, text: n }))),
    el("optgroup", { label: "Anderes" }, el("option", { value: "frei:", text: "bestimmte Würfel" })));
  return [
    el("h3", { text: "Probe verlangen" }),
    el("form", { class: "verlangen", onsubmit: verlangen },
      wahl("v-figur", "Figur", []),
      el("label", { class: "feld" }, el("span", { text: "Worauf?" }), was),
      wahl("v-ziel", "Schwierigkeit", r.schwierigkeiten.map(([z, wort]) => [String(z), `${z} ${wort}`]), "8"),
      wahl("v-attribut", "Attribut", [["", "passend"], ...r.attribute.map(([k, , n]) => [k, n])]),
      wahl("v-umstaende", "Umstände", WAHL_UMSTAENDE, "0"),
      el("label", { class: "feld", hidden: true }, el("span", { text: "Würfel" }), el("input", { id: "v-formel", value: "1W6", maxlength: 12 })),
      el("label", { class: "feld haken", hidden: true, title: "Hinrichtungsschuss oder Zielschießen – mit „Scharfes Auge“ ein Würfel mehr" },
        el("input", { id: "v-zielschuss", type: "checkbox" }), el("span", { text: "Zielschuss" })),
      el("input", { id: "v-grund", maxlength: 160, placeholder: "wofür? (sehen alle)", "aria-label": "Wofür" }),
      el("button", { class: "knopf voll", type: "submit", text: "Probe verlangen" })),
    el("h3", { text: "Freier Wurf" }),
    el("p", { class: "klein", text: "Nur fürs Würfelprotokoll – zählt nie als Probe, die KI erfährt nichts davon." }),
    el("form", { class: "frei", onsubmit: (e) => {
      e.preventDefault();
      wuerfeln({ art: "frei", formel: $("#w-formel").value, titel: $("#w-titel").value });
    } },
    el("input", { id: "w-formel", value: "2W6", maxlength: 12, "aria-label": "Würfelformel", placeholder: "z. B. 3W6+2" }),
    el("input", { id: "w-titel", maxlength: 60, placeholder: "wofür? (optional)", "aria-label": "Wofür" }),
    el("button", { type: "submit", text: "Würfeln" }),
    el("div", { class: "schnell" }, ["W4", "W6", "2W6", "W8", "W10", "W12", "W20"].map((f) => el("button", {
      type: "button", class: "mini", text: f, onclick: () => wuerfeln({ art: "frei", formel: f }) })))),
  ];
}

function verlangenFigurenAktualisieren() {
  const s = $("#v-figur");
  if (!s) return;
  const vorher = s.value;
  s.replaceChildren(...[...zustand.charaktere.values()].sort(nachName).map((c) => el("option", { value: c.id, text: c.name || "Ohne Namen" })));
  if (zustand.charaktere.has(vorher)) s.value = vorher;
}

// ---------------------------------------------------------------- Live

function probenNachricht(n) {
  if (n.typ === "zustand") {
    prob.status = n.status;
    probenSetzen(n.proben);
  } else if (n.typ === "proben") {
    probenSetzen(n.proben);
    gruppeZeichnen();
  } else if (n.typ === "status") {
    prob.status = n.status;
    gruppeZeichnen();
  }
  if (["zustand", "charakter", "geloescht"].includes(n.typ)) {
    verlangenFigurenAktualisieren();
    if (n.typ !== "zustand" && prob.geltend.size) verlangtZeichnen();
  }
}
