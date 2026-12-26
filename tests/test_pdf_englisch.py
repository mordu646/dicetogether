"""PDF-Bogen auf Englisch: Vorlage, Namen aus dem Regelwerk, Zahlen; eigene Texte bleiben."""
import copy
import io
import re
import time

from starlette.testclient import TestClient

from conftest import anmelden
from dicetogether import pdf
from dicetogether.speicher import neuer_charakter


def _figur() -> dict:
    c = neuer_charakter("Kira")
    c |= {"geld": 12000, "belastung": 0.25, "vorzuege": ["Treffsicher", "Mein Vorzug", ""], "notizen": "Rüstung holen",
          "griffbereit": [{"rid": "a", "name": "Traumapflaster (3 Stück)", "last": 1}],
          "verstaut": [{"rid": "b", "name": "Omas Waffen", "last": 1}]}
    c["waffen"][0] |= {"name": "Schwere Pistole", "schaden": "1W8", "schock": "1/RK 15", "trauma_wuerfel": "1W6"}
    c["cyberware"] = [{"rid": "c", "name": "Eigenbau", "kosten": 1500, "typ": "Kopf", "tarnung": "", "belastung": 1,
                       "wirkung": "Kann Waffen riechen"}]
    return c


def _text(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<style.*?</style>|<[^>]+>", " ", html, flags=re.S))


def test_bogen_auf_englisch_und_deutsch():
    c = _figur()
    vorher = copy.deepcopy(c)
    en, de = _text(pdf.html_fuer(c, "en")), _text(pdf.html_fuer(c))
    assert c == vorher  # die Übersetzung ändert den gespeicherten Bogen nicht
    for t in ("On Target", "Mein Vorzug", "Heavy Pistol", "1d8", "1/AC 15", "Trauma Patch (3 pcs)", "Omas Waffen", "Head",
              "$12,000", "$1,500", "0.25 /", "Saving throws", "Kann Waffen riechen", "Rüstung holen"):
        assert t in en, t
    for t in ("Treffsicher", "Schwere Pistole", "1W8", "1/RK 15", "Traumapflaster (3 Stück)", "Kopf", "12.000 $", "0,25 /"):
        assert t in de, t
    assert pdf._geld(-1500, "en") == "-$1,500"
    assert pdf.dateiname({"name": "", "id": "x"}, "en") == "Character-x.pdf"


def test_vorlage_hat_keinen_unuebersetzten_text():
    quelle = (pdf.VORLAGEN / "bogen_pdf.html").read_text(encoding="utf-8")
    rest = _text(re.sub(r"\{[{%].*?[%}]\}", " ", quelle, flags=re.S))
    assert set(re.findall(r"[^\W\d_]{2,}", rest)) <= {"Cities", "Without", "Number", "Name", "Trauma", "Mods", "Cyberware"}
    paare = re.findall(r't\("([^"]+)", "([^"]+)"\)', quelle)
    assert len(paare) == quelle.count("t(\"") > 40
    # auch Fertigkeiten, Attribute und Freitexte: im leeren englischen Bogen steht nichts Deutsches mehr
    assert not re.search(r"[äöüßÄÖÜ]", _text(pdf.html_fuer(neuer_charakter("Kira"), "en")))


def test_sprache_des_links_und_der_abgelegten_datei(app_bauen):
    from pypdf import PdfReader

    def text(daten) -> str:
        return "".join(s.extract_text() for s in PdfReader(io.BytesIO(daten)).pages).lower()

    app = app_bauen()
    with TestClient(app) as c:
        anmelden(c)
        cid = c.post("/api/charaktere", json={"name": "Kira"}, headers={"X-Modus": "spieler"}).json()["id"]
        assert "fertigkeiten" in text(c.get(f"/api/charaktere/{cid}/pdf").content)
        assert "saving throws" in text(c.get(f"/api/charaktere/{cid}/pdf?sprache=en").content)
        c.put("/api/ich/sprache", json={"sprache": "en"})  # legt die eigenen Bögen neu ab
        for _ in range(100):
            datei = next(app.state.pdfs.ordner.glob(f"*-{cid}.pdf"), None)
            if datei and "saving throws" in text(datei.read_bytes()):
                break
            time.sleep(0.1)
        else:
            raise AssertionError("abgelegtes PDF ist nicht englisch")
