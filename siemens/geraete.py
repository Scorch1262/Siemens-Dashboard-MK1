"""Verbindungen zu den Geräten. Es wird ausschließlich gelesen, nie geschaltet."""

import asyncio
import contextlib
import logging
import time

import aiohttp
from home_disconnect import AuthenticationError, ConnectionState, HomeAppliance, hc_socket

LOG = logging.getLogger("siemens")

# Nur für Demo und Tests: Host -> lokaler Port der nachgebildeten Geräte.
UMLEITUNG = {}
_url_original = hc_socket._make_url


def _url(host, *, ssl):
    if host in UMLEITUNG:
        return _url_original("127.0.0.1", ssl=ssl).with_port(UMLEITUNG[host])
    return _url_original(host, ssl=ssl)


hc_socket._make_url = _url

APP_ID = "5d1a9c0e"
APP_NAME = "Siemens-Dashboard"
PAUSEN = (5, 10, 20, 30, 60)


class Verbindung:
    """Hält die Verbindung zu einem Gerät und dessen letzte Werte."""

    def __init__(self, gid, konfig, beschreibung, sitzung, bei_wechsel=None):
        self.gid = gid
        self.konfig = dict(konfig)
        self.beschreibung = beschreibung
        self.sitzung = sitzung
        self.bei_wechsel = bei_wechsel
        self.zustand = "verbinden"
        self.fehler = ""
        self.werte = {}          # Name -> {"wert", "zeit", "verfuegbar"}
        self.programme = {}      # uid -> Name
        self.gesehen = None
        self.info = {}
        self.geraet = None
        self.task = None

    def start(self):
        self.task = asyncio.create_task(self._lauf())

    async def stopp(self):
        if self.task:
            self.task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self.task

    async def _lauf(self):
        versuch = 0
        while True:
            geraet = None
            try:
                k = self.konfig
                geraet = HomeAppliance(
                    self.beschreibung, k["host"], APP_NAME, APP_ID, k["key"], k["iv"],
                    session=self.sitzung, reconect=False, logger=LOG.getChild("lib"),
                )
                self._anmelden(geraet)
                await asyncio.wait_for(geraet.connect(), 25)
                self.geraet = geraet
                self.zustand, self.fehler, versuch = "verbunden", "", 0
                while geraet.session.connection_state == ConnectionState.CONNECTED:
                    self.gesehen = time.time()
                    self.info = dict(geraet.info)
                    await asyncio.sleep(1)
                self.fehler = "Verbindung wurde vom Gerät beendet."
            except asyncio.CancelledError:
                raise
            except AuthenticationError:
                self.fehler = "Schlüssel abgelehnt. Bitte das Profil neu herunterladen und importieren."
            except TimeoutError:
                self.fehler = "Zeitüberschreitung: Gerät antwortet nicht."
            except Exception as exc:  # Netzwerk, Handshake, unerwartete Daten
                LOG.debug("Verbindung %s: %r", self.gid, exc)
                self.fehler = "Gerät nicht erreichbar. Adresse prüfen; ist das Gerät im WLAN?"
            finally:
                self.geraet = None
                if geraet is not None:
                    with contextlib.suppress(Exception):
                        await asyncio.wait_for(geraet.close(), 10)
            self.zustand = "getrennt"
            await asyncio.sleep(PAUSEN[min(versuch, len(PAUSEN) - 1)])
            versuch += 1

    def _anmelden(self, geraet):
        self.programme = {p.uid: n for n, p in geraet.programs.items()}
        for entity in geraet.entities.values():
            entity.register_callback(self._neu)

    async def _neu(self, entity):
        name = entity.name
        wert = entity.value
        verfuegbar = getattr(entity, "available", None)
        alt = self.werte.get(name)
        jetzt = time.time()
        geaendert = alt is None or alt["wert"] != wert
        self.werte[name] = {
            "wert": wert,
            "zeit": jetzt if geaendert else alt["zeit"],
            "verfuegbar": verfuegbar,
        }
        self.gesehen = jetzt
        if geaendert and alt is not None and self.bei_wechsel:
            self.bei_wechsel(self, name, wert)


class Verwaltung:
    """Alle Verbindungen, passend zur Konfiguration."""

    def __init__(self, speicher, bei_wechsel=None):
        self.speicher = speicher
        self.bei_wechsel = bei_wechsel
        self.verbindungen = {}
        self.sitzung = None
        self._sperre = asyncio.Lock()

    async def start(self):
        self.sitzung = aiohttp.ClientSession()
        for gid in list(self.speicher.geraete):
            await self.neu_verbinden(gid)

    async def neu_verbinden(self, gid):
        async with self._sperre:
            alt = self.verbindungen.pop(gid, None)
            if alt:
                await alt.stopp()
            konfig = self.speicher.geraete.get(gid)
            if not konfig:
                return
            try:
                beschreibung = self.speicher.beschreibung(gid)
            except Exception:
                LOG.warning("Profil von %s ist nicht lesbar, bitte neu importieren.", gid)
                return
            v = Verbindung(gid, konfig, beschreibung, self.sitzung, self.bei_wechsel)
            self.verbindungen[gid] = v
            v.start()

    async def stopp(self):
        for v in list(self.verbindungen.values()):
            await v.stopp()
        self.verbindungen.clear()
        if self.sitzung:
            await self.sitzung.close()
