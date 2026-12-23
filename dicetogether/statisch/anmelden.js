// Anmeldung und Ersteinrichtung (erstes Konto = Spielleitung, nur mit Einrichtungscode) – auf Deutsch oder Englisch.
// Nach der Anmeldung fragt die Seite einmal nach der Sprache, wenn das Konto noch keine hat.
"use strict";

// Fehlermeldungen des Servers für die Anmeldung auf Englisch (der Server antwortet bisher nur deutsch)
const FEHLER_EN = {
  "Name oder Passwort stimmt nicht.": "Name or password is wrong.",
  "Zu viele Fehlversuche – bitte in 10 Minuten noch einmal.": "Too many failed attempts – please try again in 10 minutes.",
  "Der Einrichtungscode stimmt nicht.": "The setup code is wrong.",
  "Dicetogether ist schon eingerichtet.": "Dicetogether is already set up.",
  "Bitte einen Namen angeben.": "Please enter a name.",
  "Diesen Namen gibt es schon.": "This name is already taken.",
  "Das Passwort braucht mindestens 8 Zeichen.": "The password needs at least 8 characters.",
  "Das Passwort ist zu lang.": "The password is too long.",
};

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
      fehler(SPRACHE === "en" ? FEHLER_EN[err.message] || err.message : err.message);
    }
  });
});
