// Anmeldung und Ersteinrichtung (erstes Konto = Spielleitung, nur mit Einrichtungscode)
"use strict";

document.addEventListener("DOMContentLoaded", async () => {
  const f = document.getElementById("formular");
  const zeige = (id, an) => { document.getElementById(id).hidden = !an; };
  const fehler = (text) => { const p = document.getElementById("fehler"); p.textContent = text; p.hidden = !text; };
  const stand = await api("GET", "/api/anmeldung");
  if (stand.ich) { location.replace("/"); return; }
  const einrichten = !stand.eingerichtet;
  if (einrichten) {
    document.getElementById("titel").textContent = "Dicetogether einrichten";
    const p = document.getElementById("erklaerung");
    p.textContent = "Lege das Konto der Spielleitung an. Den Einrichtungscode findest du in daten/einrichtung.txt (start.sh zeigt den fertigen Link). Spieler legst du danach in Dicetogether an.";
    zeige("erklaerung", true);
    zeige("code-feld", true);
    zeige("wdh-feld", true);
    f.passwort.autocomplete = "new-password";
    f.code.value = new URLSearchParams(location.search).get("code") || "";
    document.getElementById("los").textContent = "Spielleitung anlegen";
    history.replaceState(null, "", "/einrichten"); // Code nicht in der Adresszeile stehen lassen
  }
  f.addEventListener("submit", async (e) => {
    e.preventDefault();
    fehler("");
    if (einrichten && f.passwort.value !== f.wiederholung.value) return fehler("Die Passwörter stimmen nicht überein.");
    try {
      await api("POST", einrichten ? "/api/anmeldung/einrichten" : "/api/anmeldung",
        { name: f.name.value, passwort: f.passwort.value, code: einrichten ? f.code.value : undefined });
      location.replace("/");
    } catch (err) {
      fehler(err.message);
    }
  });
});
