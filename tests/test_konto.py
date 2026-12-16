"""Anmeldung und Schlüsselabruf gegen einen nachgebildeten Home-Connect-Server."""

import base64
import io
import json
import logging
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import aiohttp
from aiohttp import web

from siemens import geraete as G
from siemens import konto, rueckruf
from siemens import simulator as sim
from siemens.profile import ProfilFehler, Speicher
from siemens.protokoll import Protokoll
from siemens.web import app_bauen

logging.getLogger("asyncio").setLevel(logging.CRITICAL)
WEB = Path(__file__).resolve().parent.parent / "web"
KOPF = {"X-Siemens-Dashboard": "1"}


async def server(test, app):
    runner = web.AppRunner(app)
    await runner.setup()
    test.addAsyncCleanup(runner.cleanup)
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    return f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"


class Cloud:
    def __init__(self):
        self.profile = {p.haid: p for p in (sim.spueler_profil(), sim.kochfeld_profil())}
        self.challenge = None
        self.ziel = konto.RUECKGABE
        teil = base64.urlsafe_b64encode(json.dumps({"sub": "konto1"}).encode()).decode().rstrip("=")
        self.token = f"x.{teil}.y"

    def app(self):
        app = web.Application()
        app.add_routes([
            web.post("/security/oauth/token", self.oauth),
            web.get("/api/account/v2/accounts/konto1/paired-appliances", self.liste),
            web.get("/api/appliance/v2/appliances/{haid}/encryption-information", self.schluessel),
            web.get("/api/iddf/v1/iddf/{haid}", self.beschreibung),
        ])
        return app

    def pruefen(self, request):
        if request.headers.get("Authorization") != f"Bearer {self.token}":
            raise web.HTTPUnauthorized

    async def oauth(self, request):
        d = await request.post()
        if d["code"] != "CODE123" or d["redirect_uri"] != self.ziel or konto.challenge(d["code_verifier"]) != self.challenge:
            raise web.HTTPBadRequest
        return web.json_response({"access_token": self.token})

    async def liste(self, request):
        self.pruefen(request)
        return web.json_response({"appliances": [
            {"haId": p.haid, "haType": p.typ, "brand": "Siemens", "vib": p.vib}
            for p in self.profile.values()] + [{"haId": "demo", "isDemo": True}]})

    async def schluessel(self, request):
        self.pruefen(request)
        p = self.profile[request.match_info["haid"]]
        return web.json_response({"tls": {"key": p.key}} if p.art == "TLS" else {"aes": {"key": p.key, "iv": p.iv}})

    async def beschreibung(self, request):
        self.pruefen(request)
        p = self.profile[request.match_info["haid"]]
        geraet, zuordnung = p.xml()
        puffer = io.BytesIO()
        with zipfile.ZipFile(puffer, "w") as zf:
            zf.writestr(f"{p.haid}_DeviceDescription.xml", geraet)
            zf.writestr(f"{p.haid}_FeatureMapping.xml", zuordnung)
        return web.Response(body=puffer.getvalue())


class KontoTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.cloud = Cloud()
        url = await server(self, self.cloud.app())
        alt = dict(konto.REGIONEN)
        konto.REGIONEN["EU"] = (url, url)
        self.addCleanup(konto.REGIONEN.update, alt)
        # Tests dürfen die Registrierung des Rechners nicht verändern.
        for name in ("registrieren", "entfernen"):
            original = getattr(rueckruf, name)
            setattr(rueckruf, name, lambda *a, **k: False)
            self.addCleanup(setattr, rueckruf, name, original)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.speicher = Speicher(tmp.name)
        self.verwaltung = G.Verwaltung(self.speicher)
        await self.verwaltung.start()
        self.addAsyncCleanup(self.verwaltung.stopp)
        protokoll = Protokoll(Path(tmp.name) / "v.json")
        self.url = await server(self, app_bauen(WEB, self.speicher, self.verwaltung, protokoll))
        self.s = aiohttp.ClientSession()
        self.addAsyncCleanup(self.s.close)

    async def senden(self, pfad, daten):
        async with self.s.post(self.url + pfad, json=daten, headers=KOPF) as r:
            return r.status, await r.json()

    async def start(self):
        status, d = await self.senden("/api/konto/start", {"region": "EU"})
        self.assertEqual(status, 200)
        frage = parse_qs(urlparse(d["url"]).query)
        self.cloud.challenge = frage["code_challenge"][0]
        return frage["state"][0]

    async def test_schluessel_holen(self):
        state = await self.start()
        adresse = f"Konsole: 'hcauth://auth/prod?code=CODE123&state={state}' ohne Programm"
        status, d = await self.senden("/api/konto/rueckgabe", {"url": adresse})
        self.assertEqual(status, 200, d)
        for haid, p in self.cloud.profile.items():
            g = self.speicher.geraete[haid]
            self.assertEqual((g["art"], g["key"], g["iv"]), (p.art, p.key, p.iv))
        async with self.s.get(self.url + "/api/konto/status") as r:
            text = await r.text()
        self.assertIn("fertig", text)
        self.assertNotIn(self.cloud.token, text)

    async def test_falsche_adressen(self):
        state = await self.start()
        for adresse in ("https://example.org", "hcauth://auth/prod?state=" + state,
                        "hcauth://auth/prod?code=CODE123&state=fremd"):
            status, _ = await self.senden("/api/konto/abschluss", {"url": adresse})
            self.assertEqual(status, 400, adresse)
        # Nach einem Tippfehler bleibt die Anmeldung offen.
        status, d = await self.senden("/api/konto/abschluss",
                                      {"url": f"hcauth://auth/prod?code=CODE123&state={state}"})
        self.assertEqual(status, 200, d)

    async def test_abgelehnter_code(self):
        state = await self.start()
        status, _ = await self.senden("/api/konto/abschluss",
                                      {"url": f"hcauth://auth/prod?code=falsch&state={state}"})
        self.assertEqual(status, 400)
        self.assertFalse(self.speicher.geraete)

    async def test_https_adresse(self):
        # Beide Möglichkeiten: Server erwartet die erhaltene oder die angefragte Adresse.
        for erwartet in (konto.RUECKGABE_WEB[0], konto.RUECKGABE):
            self.cloud.ziel = erwartet
            state = await self.start()
            adresse = f"{konto.RUECKGABE_WEB[0]}?code=CODE123&state={state}&grant_type=authorization_code\u201c"
            status, d = await self.senden("/api/konto/abschluss", {"url": adresse})
            self.assertEqual(status, 200, d)

    def test_region(self):
        with self.assertRaises(ProfilFehler):
            konto.Anmeldung("XX")


@unittest.skipUnless(sys.platform == "win32", "nur Windows")
class RegistrierungTest(unittest.TestCase):
    def test_eintragen_und_austragen(self):
        import winreg
        schema = "hcauth-selbsttest"
        self.addCleanup(rueckruf.entfernen, schema)
        self.assertTrue(rueckruf.registrieren(8105, schema))
        pfad = rf"Software\Classes\{schema}\shell\open\command"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, pfad) as k:
            self.assertIn("--anmeldung-port 8105", winreg.QueryValueEx(k, "")[0])
        rueckruf.entfernen(schema)
        with self.assertRaises(OSError):
            winreg.OpenKey(winreg.HKEY_CURRENT_USER, pfad)

    def test_fremder_eintrag_bleibt(self):
        import winreg
        pfad = r"Software\Classes\hcauth-fremdtest"
        winreg.CreateKey(winreg.HKEY_CURRENT_USER, pfad).Close()
        self.addCleanup(winreg.DeleteKey, winreg.HKEY_CURRENT_USER, pfad)
        self.assertFalse(rueckruf.registrieren(8105, "hcauth-fremdtest"))
        rueckruf.entfernen("hcauth-fremdtest")
        winreg.OpenKey(winreg.HKEY_CURRENT_USER, pfad).Close()


if __name__ == "__main__":
    unittest.main()
