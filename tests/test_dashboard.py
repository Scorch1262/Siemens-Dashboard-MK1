import asyncio
import io
import json
import logging
import tempfile
import unittest
import zipfile
from pathlib import Path

import aiohttp
from aiohttp import web

from siemens import geraete as G
from siemens import simulator as sim
from siemens.ansicht import geraet_ansicht
from siemens.profile import ProfilFehler, Speicher, host_pruefen
from siemens.protokoll import Protokoll
from siemens.web import app_bauen

WEB = Path(__file__).resolve().parent.parent / "web"
# Der Test mit falschem Schlüssel erzeugt auf der Geräteseite erwartete TLS-Fehler.
logging.getLogger("asyncio").setLevel(logging.CRITICAL)


async def warte(bedingung, sekunden=15):
    for _ in range(int(sekunden * 20)):
        if bedingung():
            return
        await asyncio.sleep(0.05)
    raise AssertionError("Zeitüberschreitung")


class ProfilTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.speicher = Speicher(self.tmp.name)

    def test_import_tls_und_aes(self):
        for profil in (sim.spueler_profil(), sim.kochfeld_profil()):
            gid = self.speicher.importieren(profil.zip())[0]
            g = self.speicher.geraete[gid]
            self.assertEqual(g["art"], profil.art)
            self.assertEqual(g["iv"], profil.iv)
        neu = Speicher(self.tmp.name)
        self.assertEqual(len(neu.geraete), 2)

    def test_neuimport_behaelt_adresse(self):
        profil = sim.spueler_profil()
        gid = self.speicher.importieren(profil.zip())[0]
        self.speicher.aendern(gid, "192.0.2.10", "Küche")
        self.speicher.importieren(profil.zip())
        self.assertEqual(self.speicher.geraete[gid]["host"], "192.0.2.10")

    def test_kaputte_eingaben(self):
        with self.assertRaises(ProfilFehler):
            self.speicher.importieren(b"kein zip")
        puffer = io.BytesIO()
        with zipfile.ZipFile(puffer, "w") as zf:
            zf.writestr("a.json", json.dumps({"haId": "x"}))
        with self.assertRaises(ProfilFehler):
            self.speicher.importieren(puffer.getvalue())
        for host in ("", "a/b", "x y", "-a", "http://1.2.3.4"):
            with self.assertRaises(ProfilFehler):
                host_pruefen(host)


class VerbindungTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.speicher = Speicher(self.tmp.name)
        self.sims = []
        for profil in (sim.spueler_profil(), sim.kochfeld_profil()):
            geraet = sim.Geraet(profil)
            await geraet.start()
            self.sims.append(geraet)
            gid = self.speicher.importieren(profil.zip())[0]
            self.speicher.aendern(gid, gid.lower(), "")
            G.UMLEITUNG[gid.lower()] = geraet.port
        self.protokoll = Protokoll(Path(self.tmp.name) / "verlauf.json")
        self.verwaltung = G.Verwaltung(self.speicher, self.protokoll.wechsel)
        await self.verwaltung.start()
        await warte(lambda: all("BSH.Common.Status.OperationState" in v.werte
                                for v in self.verwaltung.verbindungen.values()))

    async def asyncTearDown(self):
        await self.verwaltung.stopp()
        for geraet in self.sims:
            await geraet.stopp()

    def ansicht(self, art):
        return next(a for a in map(geraet_ansicht, self.verwaltung.verbindungen.values()) if a["art"] == art)

    async def test_werte_beider_geraete(self):
        s = self.ansicht("spueler")
        self.assertEqual(s["zustand"], "verbunden")
        self.assertEqual(s["betrieb"], "Läuft")
        self.assertEqual(s["tuer"], "Geschlossen")
        self.assertEqual(s["spueler"]["programm"], "Eco 50 °C")
        self.assertEqual(s["spueler"]["phase"], "Reinigen")
        self.assertEqual(s["spueler"]["optionen"], ["Intensivzone"])
        self.assertLessEqual(s["spueler"]["restzeit"], 6420)
        self.assertEqual([m["text"] for m in s["meldungen"]], ["Salz fast leer"])
        k = self.ansicht("kochfeld")["kochfeld"]
        self.assertEqual(k["aktive_zonen"], 2)
        self.assertEqual([z["stufe"] for z in k["zonen"]], ["9", "4", None, None, None, None])

    async def test_aenderungen_und_protokoll(self):
        await self.sims[0].setzen("BSH.Common.Status.DoorState", "Open")
        await self.sims[1].setzen("Cooking.Hob.Status.Zone.300.PowerLevel", "7")
        await warte(lambda: self.ansicht("spueler")["tuer"] == "Offen"
                    and self.ansicht("kochfeld")["kochfeld"]["aktive_zonen"] == 3)
        texte = [e["text"] for e in self.protokoll.eintraege]
        self.assertIn("Tür: Offen", texte)
        self.assertIn("Kochzone hinten rechts: Stufe 7", texte)

    async def test_wiederverbinden(self):
        alt = G.PAUSEN
        G.PAUSEN = (0.2,)
        self.addCleanup(setattr, G, "PAUSEN", alt)
        for kanal in list(self.sims[0].kanaele):
            await kanal.ws.close()
        await warte(lambda: self.ansicht("spueler")["zustand"] == "getrennt")
        await warte(lambda: self.ansicht("spueler")["zustand"] == "verbunden", 20)

    async def test_falscher_schluessel(self):
        gid = "DEMOSPUELER0001"
        self.speicher.geraete[gid]["key"] = sim.spueler_profil().key
        await self.verwaltung.neu_verbinden(gid)
        v = self.verwaltung.verbindungen[gid]
        await warte(lambda: v.zustand == "getrennt")
        self.assertTrue(v.fehler)

    async def test_weboberflaeche(self):
        runner = web.AppRunner(app_bauen(WEB, self.speicher, self.verwaltung, self.protokoll))
        await runner.setup()
        self.addAsyncCleanup(runner.cleanup)
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        url = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
        async with aiohttp.ClientSession() as s:
            for pfad in ("/", "/app.js", "/style.css", "/icon.png", "/apple-touch-icon.png", "/manifest.json", "/icon-192.png", "/icon-512.png", "/api/data", "/api/werte", "/api/verlauf"):
                async with s.get(url + pfad) as r:
                    self.assertEqual(r.status, 200, pfad)
            async with s.get(url + "/api/geraete") as r:
                text = await r.text()
            for geraet in self.sims:
                self.assertNotIn(geraet.profil.key, text, "Schlüssel dürfen nie ausgeliefert werden")
            daten = {"id": "DEMOSPUELER0001", "host": "192.0.2.5", "name": "x"}
            async with s.post(url + "/api/geraet", json=daten) as r:
                self.assertEqual(r.status, 403)
            kopf = {"X-Siemens-Dashboard": "1"}
            async with s.post(url + "/api/geraet", json={**daten, "host": "a b"}, headers=kopf) as r:
                self.assertEqual(r.status, 400)
            async with s.post(url + "/api/entfernen", json=daten, headers=kopf) as r:
                self.assertEqual(r.status, 200)
        self.assertNotIn("DEMOSPUELER0001", self.speicher.geraete)


if __name__ == "__main__":
    unittest.main()
