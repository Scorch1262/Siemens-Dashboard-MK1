"""MQTT-Versand gegen einen nachgebildeten Broker und die Logik der Kochzonen."""

import asyncio
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from siemens.ansicht import geraet_ansicht
from siemens.mqtt import Mqtt, themen
from siemens.profile import ProfilFehler


def geraet(typ, werte):
    jetzt = time.time()
    return SimpleNamespace(
        gid=typ, konfig={"typ": typ, "name": "", "marke": "SIEMENS", "modell": "X", "host": "h"},
        zustand="verbunden", fehler="", gesehen=jetzt, programme={},
        werte={n: {"wert": w, "zeit": jetzt, "verfuegbar": True} for n, w in werte.items()})


def zone(nr, zustand, stufe="Off"):
    basis = f"Cooking.Hob.Status.Zone.{nr}."
    return {basis + "State": zustand, basis + "PowerLevel": stufe, basis + "OperationState": "Ready"}


class Broker:
    """Nur so viel MQTT 3.1.1, wie der Versand braucht."""

    def __init__(self):
        self.werte, self.anmeldung = {}, b""
        self.gespeichert = {}  # Retain-Einträge wie bei einem echten Broker

    async def start(self):
        self.server = await asyncio.start_server(self._kunde, "127.0.0.1", 0)
        return self.server.sockets[0].getsockname()[1]

    async def _kunde(self, leser, schreiber):
        try:
            while True:
                kopf = (await leser.readexactly(1))[0]
                laenge, faktor = 0, 1
                while True:
                    b = (await leser.readexactly(1))[0]
                    laenge += (b & 127) * faktor
                    faktor *= 128
                    if b < 128:
                        break
                daten = await leser.readexactly(laenge)
                art = kopf >> 4
                if art == 1:
                    self.anmeldung = daten
                    schreiber.write(b"\x20\x02\x00\x00")
                elif art == 3:
                    n = int.from_bytes(daten[:2], "big")
                    thema, wert = daten[2:2 + n].decode(), daten[2 + n:].decode()
                    self.werte[thema] = wert
                    if kopf & 1:
                        self.gespeichert.pop(thema, None)
                        if wert:
                            self.gespeichert[thema] = wert
                elif art == 8:
                    schreiber.write(b"\x90\x03" + daten[:2] + b"\x00")
                    for thema, wert in list(self.gespeichert.items()):
                        t = thema.encode()
                        inhalt = len(t).to_bytes(2, "big") + t + wert.encode()
                        schreiber.write(bytes([0x31, len(inhalt)]) + inhalt)
                elif art == 12:
                    schreiber.write(b"\xd0\x00")
                elif art == 14:
                    break
        except asyncio.IncompleteReadError:
            pass
        finally:
            schreiber.close()


class ZonenTest(unittest.TestCase):
    def test_nicht_waehlbare_zone_ist_aus(self):
        werte = {**zone(100, "Active", "9"), **zone(340, "NotSelectable"), **zone(400, "ResiduelHeat")}
        k = geraet_ansicht(geraet("Hob", werte))["kochfeld"]
        z = {x["nr"]: x for x in k["zonen"]}
        self.assertEqual([z[n]["aktiv"] for n in (100, 340, 400)], [True, False, False])
        self.assertTrue(z[400]["restwaerme"])
        self.assertEqual(k["aktive_zonen"], 1)

    def test_zusammengeschaltet_zaehlt_einmal(self):
        werte = {**zone(340, "Active", "5"), **zone(300, "Active", "5"), **zone(400, "Active", "5")}
        self.assertEqual(geraet_ansicht(geraet("Hob", werte))["kochfeld"]["aktive_zonen"], 1)


class ThemenTest(unittest.TestCase):
    def test_spueler_und_verbrauch(self):
        g = geraet("Dishwasher", {
            "BSH.Common.Status.OperationState": "Run", "BSH.Common.Root.ActiveProgram": "x.Eco50",
            "BSH.Common.Option.ProgramProgress": 40, "BSH.Common.Option.RemainingProgramTime": 3661,
            "BSH.Common.Status.CurrentPower": 1850, "BSH.Common.Setting.PowerState": "On",
            "BSH.Common.Option.EnergyForecast": 70})
        t = themen([geraet_ansicht(g)])
        self.assertEqual(t["spueler/fortschritt"], "40")
        self.assertIn(t["spueler/restzeit_minuten"], ("61", "62"))
        self.assertEqual([k for k in t if "stromverbrauch" in k], ["spueler/stromverbrauch/CurrentPower"])

    def test_getrennt_meldet_nur_verbindung(self):
        g = geraet("Dishwasher", {"BSH.Common.Status.OperationState": "Run"})
        g.zustand = "getrennt"
        self.assertEqual(themen([geraet_ansicht(g)]), {"spueler/verbindung": "getrennt"})


class VersandTest(unittest.IsolatedAsyncioTestCase):
    async def warten(self, bedingung):
        for _ in range(100):
            if bedingung():
                return
            await asyncio.sleep(0.05)
        self.fail("Zeitüberschreitung")

    async def test_senden_speichern_passwort(self):
        broker = Broker()
        port = await broker.start()
        broker.gespeichert = {"haus/status": "online", "haus/kochfeld/betrieb": "alt",
                              "haus/eigenes/thema": "bleibt"}
        self.addCleanup(broker.server.close)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        hob = geraet("Hob", zone(100, "Active", "7"))
        mqtt = Mqtt(Path(tmp.name), SimpleNamespace(verbindungen={"h": hob}))
        self.addAsyncCleanup(mqtt.stopp)
        daten = {"aktiv": True, "host": "127.0.0.1", "port": port, "benutzer": "u",
                 "passwort": "geheim", "praefix": "haus/"}
        await mqtt.konfigurieren(daten)
        for _ in range(100):
            if "haus/kochfeld/zone/vorne_links/stufe" in broker.werte:
                break
            await asyncio.sleep(0.1)
        self.assertEqual(broker.werte["haus/kochfeld/zone/vorne_links/stufe"], "7")
        await self.warten(lambda: broker.werte.get("haus/status") == "online")
        self.assertIn(b"geheim", broker.anmeldung)
        # Alte Retain-Einträge verschwinden, fremde bleiben, neue entstehen nicht.
        await self.warten(lambda: broker.gespeichert == {"haus/eigenes/thema": "bleibt"})
        self.assertNotIn("geheim", str(mqtt.oeffentlich()))
        await mqtt.konfigurieren({**daten, "passwort": ""})
        self.assertEqual(mqtt.konfig["passwort"], "geheim")
        # An einen anderen Broker geht das gespeicherte Passwort nicht.
        await mqtt.konfigurieren({**daten, "passwort": "", "host": "localhost"})
        self.assertEqual(mqtt.konfig["passwort"], "")
        # Einzelne Werte abwählen: wird nicht mehr gesendet, bleibt nach Speichern abgewählt.
        await mqtt.konfigurieren(daten)
        stufe = "kochfeld/zone/vorne_links/stufe"
        await self.warten(lambda: broker.werte.get("haus/" + stufe) == "7")
        await mqtt.auswaehlen([stufe], False)
        del broker.werte["haus/" + stufe]
        mqtt.voll = 0.0  # Wiederholung sofort auslösen
        mqtt.senden()
        await asyncio.sleep(0.3)
        self.assertNotIn("haus/" + stufe, broker.werte)
        self.assertEqual({x["name"]: x["an"] for x in mqtt.auswahl()}[stufe], False)
        self.assertIn(stufe, Mqtt(Path(tmp.name), mqtt.verwaltung).konfig["aus"])
        await mqtt.auswaehlen([stufe], True)
        await self.warten(lambda: broker.werte.get("haus/" + stufe) == "7")
        # Unveränderte Werte kommen mit der Wiederholung erneut.
        del broker.werte["haus/" + stufe]
        mqtt.voll = 0.0
        await self.warten(lambda: broker.werte.get("haus/" + stufe) == "7")
        self.assertEqual(broker.gespeichert, {"haus/eigenes/thema": "bleibt"})
        await mqtt.auswaehlen(["status"], False)
        self.assertFalse(mqtt.auswahl()[0]["an"])
        with self.assertRaises(ProfilFehler):
            await mqtt.auswaehlen(["a/#"], False)
        for falsch in ({"praefix": "a/#"}, {"port": 0}, {"host": "a b"}):
            with self.assertRaises(ProfilFehler):
                await mqtt.konfigurieren({**daten, **falsch})


if __name__ == "__main__":
    unittest.main()
