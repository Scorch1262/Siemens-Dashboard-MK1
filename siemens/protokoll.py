"""Ereignisprotokoll (Programmstart, Tür, Meldungen, Kochzonen)."""

import json
import re
import time
from pathlib import Path

from .ansicht import BETRIEB, MELDUNGEN, POSITIONEN, TUER, art_von, klartext, kurz

MAX = 500


class Protokoll:
    def __init__(self, datei):
        self.datei = Path(datei)
        self.eintraege = []
        try:
            self.eintraege = json.loads(self.datei.read_text(encoding="utf-8"))[-MAX:]
        except (OSError, ValueError, TypeError):
            pass

    def wechsel(self, v, name, wert):
        wert = kurz(wert)
        text = None
        if name == "BSH.Common.Status.OperationState":
            text = f"Betrieb: {BETRIEB.get(wert, wert)}"
        elif name == "BSH.Common.Status.DoorState":
            text = f"Tür: {TUER.get(wert, wert)}"
        elif ".Event." in name and wert == "Present":
            letzter = name.split(".")[-1]
            text = f"Meldung: {MELDUNGEN.get(letzter, (klartext(letzter), ''))[0]}"
        elif m := re.match(r"^Cooking\.Hob\.Status\.Zone\.(\d+)\.PowerLevel$", name):
            nr = int(m.group(1))
            lage = POSITIONEN.get(nr, ("", str(nr)))[1]
            text = f"Kochzone {lage}: Stufe {klartext(wert)}"
        if not text:
            return
        titel = v.konfig["name"] or {"spueler": "Geschirrspüler", "kochfeld": "Kochfeld"}.get(
            art_von(v.konfig["typ"]), v.konfig["typ"])
        self.eintraege.append({"zeit": time.time(), "geraet": titel, "text": text})
        del self.eintraege[:-MAX]
        try:
            self.datei.write_text(json.dumps(self.eintraege, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
