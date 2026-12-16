"""Bereitet die Rohwerte der Geräte für die Anzeige auf (deutsche Texte)."""

import re
import time

BETRIEB = {
    "Inactive": "Aus / inaktiv", "Ready": "Bereit", "DelayedStart": "Startzeit gewählt",
    "Run": "Läuft", "Pause": "Pausiert", "ActionRequired": "Eingriff nötig",
    "Finished": "Fertig", "Error": "Fehler", "Aborting": "Wird abgebrochen",
}
TUER = {"Open": "Offen", "Closed": "Geschlossen", "Locked": "Verriegelt", "Ajar": "Angelehnt"}
STROM = {"Off": "Aus", "On": "Ein", "Standby": "Standby", "MainsOff": "Netz aus"}
PHASE = {
    "None": "–", "PreRinse": "Vorspülen", "MainWash": "Reinigen",
    "FinalRinse": "Klarspülen", "Drying": "Trocknen",
}
PROGRAMME = {
    "Eco50": "Eco 50 °C", "Auto2": "Auto 45–65 °C", "Auto1": "Auto 35–45 °C", "Auto3": "Auto 65–75 °C",
    "Intensiv70": "Intensiv 70 °C", "Quick65": "Schnell 65 °C", "Quick45": "Schnell 45 °C",
    "Glas40": "Glas 40 °C", "PreRinse": "Vorspülen", "NightWash": "Leise",
    "MachineCare": "Maschinenpflege", "Kurz60": "Kurz 60 °C", "Normal65": "Normal 65 °C",
}
OPTIONEN = {
    "IntensivZone": "Intensivzone", "HalfLoad": "Halbe Beladung", "HygienePlus": "HygienePlus",
    "VarioSpeedPlus": "varioSpeed Plus", "ExtraDry": "Extra Trocknen", "SilenceOnDemand": "Leiser spülen",
    "BrillianceDry": "Glanztrocknen", "ZeoliteDry": "Zeolith-Trocknen",
}
MELDUNGEN = {
    "SaltLack": ("Salz fehlt", "warn"), "SaltNearlyEmpty": ("Salz fast leer", "info"),
    "RinseAidLack": ("Klarspüler fehlt", "warn"), "RinseAidNearlyEmpty": ("Klarspüler fast leer", "info"),
    "ProgramFinished": ("Programm beendet", "ok"), "ProgramAborted": ("Programm abgebrochen", "warn"),
    "AquaStopOccured": ("AquaStop ausgelöst", "err"), "LowWaterPressure": ("Wasserdruck zu niedrig", "warn"),
    "DrainingNotPossible": ("Abpumpen nicht möglich", "err"), "DrainPumpBlocked": ("Laugenpumpe blockiert", "err"),
    "CheckFilterSystem": ("Siebe prüfen", "warn"), "WaterheaterCalcified": ("Durchlauferhitzer verkalkt", "warn"),
    "MachineCareReminder": ("Maschinenpflege fällig", "info"), "AlarmClockElapsed": ("Wecker abgelaufen", "info"),
    "SmartFilterCleaningReminder": ("Filter reinigen", "info"),
}
_ZONE = re.compile(r"^Cooking\.Hob\.Status\.Zone\.(\d+)\.(.+)$")
_AUS = {None, "", "Off", "Inactive", "None", "NotActive", "0", 0, False}
# Zonen-Nummern der BSH-Kochfelder. 340 und 120 sind zusammengeschaltete Seiten.
POSITIONEN = {
    100: ("vorne_links", "vorne links"), 200: ("hinten_links", "hinten links"),
    500: ("mitte", "Mitte"), 300: ("hinten_rechts", "hinten rechts"),
    400: ("vorne_rechts", "vorne rechts"), 340: ("rechts", "rechts gesamt"),
    120: ("links", "links gesamt"),
}
VERBUNDEN = {340: (300, 400), 120: (100, 200)}
# Nur echte Messwerte. Schalter, Kochstufen und Prognosen zählen nicht als Verbrauch.
_VERBRAUCH = re.compile(r"\.Status\..*(Power|Energy|Consumption|Wattage)", re.I)
_KEIN_VERBRAUCH = re.compile(r"PowerState|PowerLevel|PowerManagement|Forecast|PowerSupply", re.I)


def _verbrauch(werte):
    return {name.split(".")[-1]: e["wert"] for name, e in werte.items()
            if _VERBRAUCH.search(name) and not _KEIN_VERBRAUCH.search(name)
            and isinstance(e["wert"], (int, float)) and not isinstance(e["wert"], bool)}


def kurz(wert):
    """'BSH.Common.EnumType.X.Run' -> 'Run'."""
    if isinstance(wert, str) and "." in wert:
        teile = wert.split(".")
        if not all(t.isdigit() for t in teile):
            return teile[-1]
    return wert


def klartext(name):
    """CamelCase aus Gerätenamen lesbar machen."""
    return re.sub(r"(?<=[a-zäöü])(?=[A-Z0-9])", " ", str(name))


def art_von(typ):
    t = typ.lower()
    if "dishwasher" in t:
        return "spueler"
    if "hob" in t or "cooktop" in t:
        return "kochfeld"
    return "sonstiges"


class _Werte:
    def __init__(self, werte):
        self.w = werte

    def __call__(self, name):
        eintrag = self.w.get(name)
        return None if eintrag is None else kurz(eintrag["wert"])

    def sekunden(self, name, richtung, laeuft):
        """Zeitwert, bei laufendem Programm seit dem letzten Update fortgeschrieben."""
        eintrag = self.w.get(name)
        if eintrag is None or not isinstance(eintrag["wert"], (int, float)):
            return None
        wert = eintrag["wert"]
        if laeuft:
            wert += richtung * (time.time() - eintrag["zeit"])
        return max(0, int(wert))


def _programm(v, w, name):
    roh = w.w.get(name, {}).get("wert")
    voll = v.programme.get(roh) if isinstance(roh, int) else roh
    if not voll:
        return None
    teil = str(voll).split(".")[-1]
    return PROGRAMME.get(teil) or klartext(teil)


def _meldungen(werte):
    liste = []
    for name, eintrag in werte.items():
        if ".Event." not in name or kurz(eintrag["wert"]) not in ("Present", "Confirmed"):
            continue
        teil = name.split(".Event.")[1]
        letzter = teil.split(".")[-1]
        text, stufe = MELDUNGEN.get(letzter, (klartext(teil.replace(".", " ")), "info"))
        liste.append({"text": text, "stufe": stufe, "seit": eintrag["zeit"]})
    return sorted(liste, key=lambda m: m["seit"], reverse=True)


def _spueler(v, w):
    betrieb = w("BSH.Common.Status.OperationState")
    laeuft = betrieb == "Run"
    aktiv = _programm(v, w, "BSH.Common.Root.ActiveProgram")
    fortschritt = w("BSH.Common.Option.ProgramProgress")
    optionen = [text for teil, text in OPTIONEN.items()
                if w(f"Dishcare.Dishwasher.Option.{teil}") is True
                or w(f"BSH.Common.Option.{teil}") is True]
    return {
        "programm": aktiv or _programm(v, w, "BSH.Common.Root.SelectedProgram"),
        "programm_aktiv": aktiv is not None,
        "phase": PHASE.get(w("Dishcare.Dishwasher.Status.ProgramPhase"),
                           w("Dishcare.Dishwasher.Status.ProgramPhase")),
        "fortschritt": fortschritt if aktiv and isinstance(fortschritt, int) else None,
        "restzeit": w.sekunden("BSH.Common.Option.RemainingProgramTime", -1, laeuft) if aktiv else None,
        "startet_in": w.sekunden("BSH.Common.Option.StartInRelative", -1, True)
        if betrieb == "DelayedStart" else None,
        "optionen": optionen,
        "zaehler": w("BSH.Common.Status.Program.All.Count.Completed")
        or w("BSH.Common.Status.Program.All.Count.Started"),
    }


def _kochfeld(v, w):
    zonen = {}
    for name in w.w:
        m = _ZONE.match(name)
        if m:
            zonen.setdefault(int(m.group(1)), {})[m.group(2)] = name
    liste = []
    for nummer, felder in sorted(zonen.items()):
        def z(feld):
            return w(felder[feld]) if feld in felder else None

        def zeit(feld, richtung):
            return w.sekunden(felder[feld], richtung, aktiv) if feld in felder else None

        stufe, zustand, betrieb = z("PowerLevel"), z("State"), z("OperationState")
        # "NotSelectable" heißt: diese Zone gibt es gerade nicht (z. B. rechts gesamt).
        if zustand == "NotSelectable":
            aktiv = False
        elif stufe not in _AUS:
            aktiv = True
        elif zustand is not None:
            aktiv = zustand in ("Active", "On")
        else:
            aktiv = betrieb in ("Run", "Pause", "ActionRequired")
        temp, aufheizen = z("CurrentTemperature"), z("HeatupProgress")
        liste.append({
            "nr": nummer,
            "position": POSITIONEN.get(nummer, (f"zone_{nummer}", ""))[0],
            "lage": POSITIONEN.get(nummer, ("", ""))[1],
            "restwaerme": zustand == "ResiduelHeat",
            "aktiv": aktiv,
            "stufe": None if stufe in _AUS else klartext(stufe),
            "status": None if zustand is None else BETRIEB.get(zustand, klartext(zustand)),
            "betrieb": None if betrieb is None else BETRIEB.get(betrieb, klartext(betrieb)),
            "bratsensor": None if z("FryingSensorLevel") in _AUS else klartext(z("FryingSensorLevel")),
            "temperatur": temp if isinstance(temp, (int, float)) and temp > 0 else None,
            "aufheizen": aufheizen if aktiv and isinstance(aufheizen, int) and 0 < aufheizen < 100 else None,
            "dauer": zeit("ElapsedProgramTime", 0),
            "rest": zeit("RemainingProgramTime", -1),
        })
    # Ist eine Seite zusammengeschaltet, zählen ihre Einzelzonen nicht doppelt.
    verdeckt = {t for z in liste if z["aktiv"] for t in VERBUNDEN.get(z["nr"], ())}
    lueftung = w("Cooking.Hob.Setting.Ventilation")
    return {
        "zonen": liste,
        "aktive_zonen": sum(1 for z in liste if z["aktiv"] and z["nr"] not in verdeckt),
        "lueftung": None if lueftung is None else klartext(lueftung),
    }


def geraet_ansicht(v):
    w = _Werte(v.werte)
    betrieb = w("BSH.Common.Status.OperationState")
    tuer = w("BSH.Common.Status.DoorState")
    strom = w("BSH.Common.Setting.PowerState")
    kindersicherung = w("BSH.Common.Setting.ChildLock")
    art = art_von(v.konfig["typ"])
    daten = {
        "id": v.gid,
        "art": art,
        "titel": v.konfig["name"] or {"spueler": "Geschirrspüler", "kochfeld": "Induktionskochfeld"}.get(
            art, v.konfig["typ"]),
        "marke": v.konfig["marke"],
        "modell": v.konfig["modell"],
        "host": v.konfig["host"],
        "zustand": v.zustand,
        "fehler": v.fehler,
        "gesehen": v.gesehen,
        "betrieb": BETRIEB.get(betrieb, betrieb),
        "betrieb_roh": betrieb,
        "tuer": TUER.get(tuer, tuer),
        "strom": STROM.get(strom, strom),
        "kindersicherung": kindersicherung,
        "wlan": w("BSH.Common.Status.WiFiSignalStrength"),
        "meldungen": _meldungen(v.werte),
        "verbrauch": _verbrauch(v.werte),
    }
    if art == "spueler":
        daten["spueler"] = _spueler(v, w)
    elif art == "kochfeld":
        daten["kochfeld"] = _kochfeld(v, w)
    return daten


def alle_werte(v):
    """Komplette Rohwerte für den Reiter „Alle Werte“."""
    zeilen = []
    for name in sorted(v.werte):
        eintrag = v.werte[name]
        wert = eintrag["wert"]
        if name.startswith("BSH.Common.Root.") and isinstance(wert, int):
            wert = v.programme.get(wert, wert)
        zeilen.append({"name": name, "wert": wert, "zeit": eintrag["zeit"],
                       "verfuegbar": eintrag["verfuegbar"]})
    return zeilen
