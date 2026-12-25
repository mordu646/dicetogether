// Anmeldung und Ersteinrichtung (erstes Konto = Spielleitung, nur mit Einrichtungscode) – auf Deutsch oder Englisch.
// Nach der Anmeldung fragt die Seite einmal nach der Sprache, wenn das Konto noch keine hat.
"use strict";

document.addEventListener("DOMContentLoaded", async () => {
  const f = document.getElementById("formular");
  const $id = (id) => document.getElementById(id);
  const zeige = (id, an) => { $id(id).hidden = !an; };
  const fehler = (text) => { const p = $id("fehler"); p.textContent = text; p.hidden = !text; };
  const stand = await api("GET", "/api/anmeldung");
  if (stand.ich) { location.replace("/"); return; }
  const einrichten = !stand.eingerichtet;
  if (einrichten) {
    zeige("erklaerung", true);
    zeige("code-feld", true);
    zeige("wdh-feld", true);
    f.passwort.autocomplete = "new-password";
    f.code.value = new URLSearchParams(location.search).get("code") || "";
    history.replaceState(null, "", "/einrichten"); // Code nicht in der Adresszeile stehen lassen
  }

  function texte() {
    document.title = `Dicetogether – ${einrichten ? tr("Einrichten", "Setup") : tr("Anmelden", "Log in")}`;
    $id("titel").textContent = einrichten ? tr("Dicetogether einrichten", "Set up Dicetogether") : tr("Anmelden", "Log in");
    $id("erklaerung").textContent = tr(
      "Lege das Konto der Spielleitung an. Den Einrichtungscode findest du in daten/einrichtung.txt (start.sh zeigt den fertigen Link). Spieler legst du danach in Dicetogether an.",
      "Create the game master's account. You'll find the setup code in daten/einrichtung.txt (start.sh shows the ready link). You add players inside Dicetogether afterwards.");
    $id("code-text").textContent = tr("Einrichtungscode", "Setup code");
    $id("name-text").textContent = tr("Name", "Name");
    $id("passwort-text").textContent = tr("Passwort", "Password");
    $id("wdh-text").textContent = tr("Passwort wiederholen", "Repeat password");
    $id("los").textContent = einrichten ? tr("Spielleitung anlegen", "Create game master") : tr("Anmelden", "Log in");
    document.querySelectorAll("#sprache-umschalten button").forEach((b) => b.classList.toggle("aktiv", b.dataset.sprache === SPRACHE));
    $id("en-hinweis").hidden = SPRACHE !== "en";
  }
  $id("en-hinweis").textContent = EN_HINWEIS;
  spracheSetzen(SPRACHE); // lang-Attribut der Seite
  document.querySelectorAll("#sprache-umschalten button").forEach((b) => b.addEventListener("click", () => {
    spracheSetzen(b.dataset.sprache);
    texte();
  }));
  texte();

  // Hat das Konto noch keine Sprache, einmal fragen (gilt dann auf jedem Gerät)
  const weiter = (konto) => {
    if (konto.sprache) {
      spracheSetzen(konto.sprache);
      location.replace("/");
      return;
    }
    f.replaceChildren(el("h3", { text: `${tr("Willkommen", "Welcome")}, ${konto.name}!` }),
      spracheWahl((s) => spracheSpeichern(s).then(() => location.replace("/")).catch((e) => fehler(e.message))),
      $id("fehler"));
  };

  f.addEventListener("submit", async (e) => {
    e.preventDefault();
    fehler("");
    if (einrichten && f.passwort.value !== f.wiederholung.value) {
      return fehler(tr("Die Passwörter stimmen nicht überein.", "The passwords don't match."));
    }
    try {
      weiter(await api("POST", einrichten ? "/api/anmeldung/einrichten" : "/api/anmeldung",
        { name: f.name.value, passwort: f.passwort.value, code: einrichten ? f.code.value : undefined }));
    } catch (err) {
      fehler(err.message);
    }
  });
});
