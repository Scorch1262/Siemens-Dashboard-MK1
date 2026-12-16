"""Sendet Betriebszustände an einen MQTT-Broker (nur senden, keine Befehle)."""

import asyncio
import contextlib
import json
import os
import re
import time

import paho.mqtt.client as paho

from .ansicht import geraet_ansicht
from .profile import ProfilFehler, host_pruefen

STANDARD = {"aktiv": False, "host": "127.0.0.1", "port": 1883, "benutzer": "", "passwort": "", "praefix": "siemens", "aus": []}
TAKT = 2
WIEDERHOLUNG = 30  # ohne Retain: so oft kommt der ganze Stand erneut
# Nur Themen dieses Programms dürfen beim Aufräumen gelöscht werden.
_EIGENE = re.compile(r"status|(spueler|kochfeld|sonstiges)(_\d+)?/(verbindung|betrieb|strom|programm|phase|tuer|"
                     r"fortschritt|restzeit|restzeit_minuten|aktive_zonen|stromverbrauch/[^/]+|"
                     r"zone/[^/]+/(aktiv|stufe|restwaerme|timer_minuten))")


def _uhr(sekunden):
    return f"{sekunden // 3600}:{sekunden % 3600 // 60:02d}"


def _minuten(sekunden):
    return -(-sekunden // 60)  # aufrunden: 30 s Rest sind noch nicht "0"


def themen(ansichten):
    """Anzeige-Daten -> {Thema ohne Präfix: Text}."""
    aus, anzahl = {}, {}
    for g in ansichten:
        art = g["art"]
        anzahl[art] = anzahl.get(art, 0) + 1
        basis = art if anzahl[art] == 1 else f"{art}_{anzahl[art]}"

        def setze(name, wert):
            if wert is None:
                wert = ""
            elif isinstance(wert, bool):
                wert = "true" if wert else "false"
            aus[f"{basis}/{name}"] = str(wert)

        setze("verbindung", g["zustand"])
        if g["zustand"] != "verbunden":
            continue  # keine veralteten Zustände als aktuell ausgeben
        setze("betrieb", g["betrieb"])
        setze("strom", g["strom"])
        for name, wert in g["verbrauch"].items():
            setze(f"stromverbrauch/{name}", wert)
        if art == "spueler":
            s = g["spueler"]
            fertig = g["betrieb_roh"] == "Finished"
            rest = s["restzeit"] or 0
            setze("programm", s["programm"])
            setze("phase", s["phase"] if s["programm_aktiv"] else "")
            setze("tuer", g["tuer"])
            setze("fortschritt", 100 if fertig else s["fortschritt"] or 0)
            setze("restzeit_minuten", _minuten(rest))
            setze("restzeit", _uhr(_minuten(rest) * 60))
        elif art == "kochfeld":
            k = g["kochfeld"]
            setze("aktive_zonen", k["aktive_zonen"])
            for z in k["zonen"]:
                zone = f"zone/{z['position']}"
                setze(f"{zone}/aktiv", z["aktiv"])
                setze(f"{zone}/stufe", z["stufe"] if z["aktiv"] and z["stufe"] else "0")
                setze(f"{zone}/restwaerme", z["restwaerme"])
                setze(f"{zone}/timer_minuten", _minuten(z["rest"] or 0) if z["aktiv"] else 0)
    return aus


class Mqtt:
    def __init__(self, ordner, verwaltung):
        self.datei = ordner / "mqtt.json"
        self.verwaltung = verwaltung
        self.konfig = dict(STANDARD)
        with contextlib.suppress(OSError, ValueError):
            gelesen = json.loads(self.datei.read_text(encoding="utf-8"))
            self.konfig.update({k: v for k, v in gelesen.items() if k in STANDARD})
        self.client = self.task = None
        self.zustand = "aus"
        self.gesendet = {}
        self.voll = 0.0  # wann zuletzt alles gesendet wurde
        self._praefix = ""

    # ---------- Einstellungen ----------
    def oeffentlich(self):
        k = dict(self.konfig)
        del k["aus"]
        k["passwort_gesetzt"] = bool(k.pop("passwort"))
        return k

    async def konfigurieren(self, d):
        try:
            neu = {
                "aktiv": bool(d["aktiv"]),
                "host": host_pruefen(d["host"]),
                "port": int(d["port"]),
                "benutzer": str(d.get("benutzer", "")).strip()[:100],
                "passwort": str(d.get("passwort", ""))[:200],
                "praefix": str(d.get("praefix", "")).strip().strip("/") or "siemens",
            }
        except (KeyError, TypeError, ValueError) as exc:
            if isinstance(exc, ProfilFehler):
                raise
            raise ProfilFehler("Bitte Adresse und Port prüfen.") from None
        if not 0 < neu["port"] < 65536:
            raise ProfilFehler("Der Port muss zwischen 1 und 65535 liegen.")
        if len(neu["praefix"]) > 100 or any(c in neu["praefix"] for c in "+#\0"):
            raise ProfilFehler("Das Thema darf weder + noch # enthalten.")
        # Leeres Passwortfeld behält das gespeicherte, aber nie für einen anderen Broker.
        gleich = all(neu[k] == self.konfig[k] for k in ("host", "port", "benutzer"))
        if not neu["passwort"] and neu["benutzer"] and gleich:
            neu["passwort"] = self.konfig["passwort"]
        neu["aus"] = self.konfig["aus"]
        await self.stopp()
        self.konfig = neu
        self._speichern()
        self.start()

    def _speichern(self):
        temp = self.datei.with_suffix(".tmp")
        temp.write_text(json.dumps(self.konfig, indent=2), encoding="utf-8")
        os.replace(temp, self.datei)

    async def auswaehlen(self, namen, senden):
        """Einzelne Werte ein- oder ausschalten. Neue Werte sind zunächst eingeschaltet."""
        if (not isinstance(namen, list) or not isinstance(senden, bool) or len(namen) > 500
                or not all(isinstance(n, str) and 0 < len(n) <= 200 and not set(n) & set("+#\0") for n in namen)):
            raise ProfilFehler("Ungültige Auswahl.")
        alt = set(self.konfig["aus"])
        aus = alt - set(namen) if senden else alt | set(namen)
        if len(aus) > 500:
            raise ProfilFehler("Ungültige Auswahl.")
        self.konfig["aus"] = sorted(aus)
        self._speichern()
        if "status" in namen and ("status" in alt) != ("status" in aus):
            # Die Abmeldung "offline" wird beim Verbinden vereinbart, daher neu verbinden.
            await self.stopp()
            self.start()
        else:
            self.senden()

    def auswahl(self):
        """Alle bekannten Werte mit Häkchen, auch abgewählte, die gerade nicht vorkommen."""
        werte = {"status": "online" if self.zustand == "verbunden" else "offline", **self.aktuell()}
        aus = set(self.konfig["aus"])
        for name in sorted(aus - werte.keys()):
            werte[name] = ""
        return [{"name": n, "wert": w, "an": n not in aus} for n, w in werte.items()]

    # ---------- Verbindung ----------
    def start(self):
        k = self.konfig
        if not k["aktiv"]:
            self.zustand = "aus"
            return
        self.zustand = "verbinden"
        self._praefix = k["praefix"]
        self.gesendet = {}
        c = paho.Client(paho.CallbackAPIVersion.VERSION2)
        if k["benutzer"]:
            c.username_pw_set(k["benutzer"], k["passwort"] or None)
        if "status" not in k["aus"]:
            c.will_set(f"{self._praefix}/status", "offline")
        c.on_connect = self._verbunden
        c.on_disconnect = self._getrennt
        c.on_connect_fail = self._fehlgeschlagen
        c.on_message = self._alten_eintrag_loeschen
        c.reconnect_delay_set(2, 60)
        self.client = c
        c.connect_async(k["host"], k["port"], keepalive=30)
        c.loop_start()
        self.task = asyncio.create_task(self._lauf())

    def _verbunden(self, client, _daten, _flags, grund, _eigenschaften):
        if grund.is_failure:
            self.zustand = f"abgelehnt: {grund}"
            return
        self.zustand = "verbunden"
        self.gesendet, self.voll = {}, 0.0  # nach jeder Verbindung alles neu senden
        client.subscribe(f"{self._praefix}/#")  # nur, um früher gespeicherte Einträge zu finden

    def _alten_eintrag_loeschen(self, client, _daten, nachricht):
        """Versionen bis 1.4.0 haben mit Retain gesendet; diese Reste verschwinden hier."""
        thema = nachricht.topic.removeprefix(self._praefix + "/")
        if nachricht.retain and nachricht.payload and _EIGENE.fullmatch(thema):
            client.publish(nachricht.topic, "", retain=True)  # leer + Retain = Eintrag löschen
            self.voll = 0.0  # die leere Meldung gleich wieder mit dem aktuellen Wert überschreiben

    def _getrennt(self, *_):
        if self.zustand == "verbunden":
            self.zustand = "getrennt"

    def _fehlgeschlagen(self, *_):
        self.zustand = "Broker nicht erreichbar"

    def aktuell(self):
        return themen([geraet_ansicht(v) for v in list(self.verwaltung.verbindungen.values())])

    def senden(self):
        if not self.client or not self.client.is_connected():
            return
        aus = set(self.konfig["aus"])
        alles = time.monotonic() - self.voll >= WIEDERHOLUNG
        if alles:
            self.voll = time.monotonic()
            if "status" not in aus:
                self.client.publish(f"{self._praefix}/status", "online")
        neu = {t: w for t, w in self.aktuell().items() if t not in aus}
        for thema, wert in neu.items():
            if alles or self.gesendet.get(thema) != wert:
                self.client.publish(f"{self._praefix}/{thema}", wert)
        self.gesendet = neu

    async def _lauf(self):
        while True:
            try:
                self.senden()
            except Exception as exc:  # ein unerwarteter Gerätewert darf das Senden nicht beenden
                self.zustand = f"Fehler beim Senden: {type(exc).__name__}"
            await asyncio.sleep(TAKT)

    async def stopp(self):
        if self.task:
            self.task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self.task
        c, self.client, self.task = self.client, None, None
        if c:
            if c.is_connected() and "status" not in self.konfig["aus"]:
                c.publish(f"{self._praefix}/status", "offline")
            c.disconnect()
            await asyncio.to_thread(c.loop_stop)
        self.zustand = "aus"
