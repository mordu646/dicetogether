"""Gruppenrunde: Die KI-Spielleitung erzählt erst weiter, wenn alle, die gerade mitspielen, ihren Zug als fertig
bestätigt haben – oder wenn die (echte) Spielleitung entscheidet, dass es weitergeht.

„Dabei“ ist jedes Spieler-Konto, das gerade verbunden ist und mindestens eine Figur besitzt. Wer die Seite schließt,
hält die Runde nicht auf. Die Spielleitung zählt nie mit – sie entscheidet ohnehin selbst, wann es weitergeht. Wer
leitet und selbst mitspielt, nimmt dafür ein eigenes Spieler-Konto (zweiter Browser).
"""
from __future__ import annotations


class Runde:
    def __init__(self):
        self.fertig: set[str] = set()  # Konto-Kennungen, die ihren Zug bestätigt haben

    @staticmethod
    def dabei(verbindungen, charaktere: list[dict]) -> dict[str, str]:
        """Konto-Kennung → Name aller verbundenen Spieler mit eigener Figur (Reihenfolge: wie verbunden)."""
        besitzer = {c["besitzer"] for c in charaktere}
        return {k["id"]: k["name"] for k in verbindungen if k["rolle"] == "spieler" and k["id"] in besitzer}

    def setzen(self, kid: str, fertig: bool) -> None:
        (self.fertig.add if fertig else self.fertig.discard)(kid)

    def zuruecksetzen(self) -> None:
        self.fertig.clear()

    def alle_fertig(self, dabei: dict[str, str]) -> bool:
        return bool(dabei) and dabei.keys() <= self.fertig

    def stand(self, dabei: dict[str, str], an: bool) -> dict:
        return {"an": an, "dabei": [{"id": kid, "name": name, "fertig": kid in self.fertig}
                                    for kid, name in dabei.items()]}
