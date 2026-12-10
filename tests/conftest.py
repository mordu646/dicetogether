"""Gemeinsamer Testaufbau: kein Autostart der App beim Import, Fabrik für Test-Apps, Anmelde-Helfer."""
import os

os.environ["DICETOGETHER_KEIN_AUTOSTART"] = "1"

import pytest  # noqa: E402

from dicetogether.app import erstellen  # noqa: E402


@pytest.fixture
def app_bauen(tmp_path):
    """app_bauen(pdf_pause=…, llm=…) → Starlette-App mit Daten in tmp_path."""
    return lambda **mehr: erstellen(daten=tmp_path, **mehr)


# Für Figuren handeln (anlegen, würfeln, sprechen …) nur Spieler – ein Spielleitungs-Konto spielt in einem eigenen
# Tab mit; für Spielerkonten ändert die Kopfzeile nichts
SPIELER = {"X-Modus": "spieler"}


def anmelden(client, name="Alex", rolle="sl", passwort="geheim123"):
    """Konto anlegen (falls nötig) und den Client damit anmelden – Cookie bleibt im Client."""
    konten = client.app.state.konten
    if not any(k["name"] == name for k in konten.liste()):
        konten.anlegen(name, passwort, rolle)
    r = client.post("/api/anmeldung", json={"name": name, "passwort": passwort})
    assert r.status_code == 200, r.text
    return r.json()
