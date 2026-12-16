"""Webserver und JSON-Schnittstelle."""

import asyncio
import time
from pathlib import Path

from aiohttp import web

from . import APP_NAME, APP_VERSION, rueckruf
from .ansicht import alle_werte, geraet_ansicht
from .konto import GUELTIG, Anmeldung
from .mqtt import Mqtt
from .profile import ProfilFehler

TYPEN = {".html": "text/html", ".css": "text/css", ".js": "application/javascript", ".png": "image/png",
         ".json": "application/manifest+json"}
# Eigener Kopf: fremde Webseiten im Browser können damit keine Einstellungen ändern.
KOPF = "X-Siemens-Dashboard"


@web.middleware
async def schutz(request, handler):
    if request.method == "POST" and request.headers.get(KOPF) != "1":
        return web.json_response({"fehler": "Anfrage abgelehnt."}, status=403)
    try:
        antwort = await handler(request)
    except ProfilFehler as exc:
        return web.json_response({"fehler": str(exc)}, status=400)
    antwort.headers["X-Content-Type-Options"] = "nosniff"
    antwort.headers["X-Frame-Options"] = "DENY"
    antwort.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:"
    antwort.headers["Cache-Control"] = "no-store"
    return antwort


def app_bauen(web_ordner, speicher, verwaltung, protokoll, demo=False, mqtt=None):
    web_ordner = Path(web_ordner)

    def statisch(name):
        async def handler(_):
            datei = web_ordner / name
            return web.Response(body=datei.read_bytes(), content_type=TYPEN[datei.suffix])
        return handler

    async def daten(_):
        return web.json_response({
            "app": APP_NAME, "version": APP_VERSION, "demo": demo, "jetzt": time.time(),
            "geraete": [geraet_ansicht(v) for v in verwaltung.verbindungen.values()],
        })

    async def werte(_):
        return web.json_response({"geraete": [
            {"titel": geraet_ansicht(v)["titel"], "werte": alle_werte(v)}
            for v in verwaltung.verbindungen.values()
        ]})

    async def verlauf(_):
        return web.json_response({"eintraege": protokoll.eintraege[::-1]})

    async def liste(_):
        # Schlüssel werden bewusst nie ausgeliefert.
        return web.json_response({"geraete": [
            {"id": gid, **{k: g[k] for k in ("typ", "marke", "modell", "name", "host", "art")}}
            for gid, g in speicher.geraete.items()
        ]})

    def gesperrt():
        if demo:
            raise ProfilFehler("Im Demo-Modus sind die Einstellungen gesperrt.")

    async def importieren(request):
        gesperrt()
        ids = speicher.importieren(await request.read())
        for gid in ids:
            await verwaltung.neu_verbinden(gid)
        return web.json_response({"ok": True, "anzahl": len(ids)})

    async def eingaben(request):
        gesperrt()
        try:
            d = await request.json()
            gid = d["id"]
            if gid not in speicher.geraete:
                raise ProfilFehler("Gerät unbekannt.")
        except (ValueError, KeyError, TypeError) as exc:
            if isinstance(exc, ProfilFehler):
                raise
            raise ProfilFehler("Ungültige Anfrage.") from None
        return d, gid

    async def aendern(request):
        d, gid = await eingaben(request)
        speicher.aendern(gid, d.get("host"), d.get("name"))
        await verwaltung.neu_verbinden(gid)
        return web.json_response({"ok": True})

    async def entfernen(request):
        _, gid = await eingaben(request)
        speicher.entfernen(gid)
        await verwaltung.neu_verbinden(gid)
        return web.json_response({"ok": True})

    mqtt = mqtt or Mqtt(speicher.ordner, verwaltung)

    async def mqtt_lesen(_):
        return web.json_response({"konfig": mqtt.oeffentlich(), "zustand": mqtt.zustand,
                                  "themen": mqtt.auswahl()})

    async def mqtt_speichern(request):
        gesperrt()
        try:
            d = await request.json()
            assert isinstance(d, dict)
        except (ValueError, AssertionError):
            raise ProfilFehler("Ungültige Anfrage.") from None
        await mqtt.konfigurieren(d)
        return web.json_response({"ok": True})

    async def mqtt_auswahl(request):
        gesperrt()
        try:
            d = await request.json()
            namen, senden = d["themen"], d["senden"]
        except (ValueError, KeyError, TypeError):
            raise ProfilFehler("Ungültige Anfrage.") from None
        await mqtt.auswaehlen(namen, senden)
        return web.json_response({"ok": True})

    async def mqtt_start(_):
        mqtt.start()

    async def mqtt_stopp(_):
        await mqtt.stopp()

    konto = {"anmeldung": None, "zustand": "bereit", "meldung": "", "frist": None}
    sperre = asyncio.Lock()

    def aufraeumen():
        rueckruf.entfernen()
        if konto["frist"]:
            konto["frist"].cancel()
        konto["anmeldung"] = konto["frist"] = None

    def lokal(request):
        return request.remote in ("127.0.0.1", "::1")

    async def konto_start(request):
        gesperrt()
        try:
            region = str((await request.json())["region"])
        except (ValueError, KeyError, TypeError):
            raise ProfilFehler("Ungültige Anfrage.") from None
        anmeldung = Anmeldung(region)
        aufraeumen()
        konto.update(anmeldung=anmeldung, zustand="wartet", meldung="")
        # Automatische Rückgabe nur, wenn der Browser auf diesem PC läuft.
        automatisch = lokal(request) and rueckruf.registrieren(request.transport.get_extra_info("sockname")[1])
        konto["frist"] = asyncio.get_running_loop().call_later(GUELTIG, aufraeumen)
        return web.json_response({"url": anmeldung.url, "automatisch": automatisch})

    async def konto_fertig(request):
        gesperrt()
        try:
            adresse = (await request.json())["url"]
        except (ValueError, KeyError, TypeError):
            raise ProfilFehler("Ungültige Anfrage.") from None
        async with sperre:
            anmeldung = konto["anmeldung"]
            if anmeldung is None:
                raise ProfilFehler("Es läuft keine Anmeldung. Bitte neu beginnen.")
            code = anmeldung.code_aus(adresse)  # Tippfehler: Anmeldung bleibt offen
            aufraeumen()
            konto.update(zustand="laedt", meldung="")
            try:
                profile, fehlend = await anmeldung.abrufen(code)
                ids = [gid for p in profile for gid in speicher.importieren(p)]
            except ProfilFehler as exc:
                konto.update(zustand="fehler", meldung=str(exc))
                raise
            except Exception:
                konto.update(zustand="fehler", meldung="Unerwarteter Fehler beim Abruf.")
                raise
            for gid in ids:
                await verwaltung.neu_verbinden(gid)
            text = f"{len(ids)} Gerät(e) übernommen. Jetzt unten die IP-Adresse prüfen."
            if fehlend:
                text += " Ohne lokale Schlüssel: " + ", ".join(fehlend)
            konto.update(zustand="fertig", meldung=text)
        return web.json_response({"ok": True})

    async def konto_rueckgabe(request):
        if not lokal(request):
            return web.json_response({"fehler": "Nur von diesem PC aus."}, status=403)
        return await konto_fertig(request)

    async def konto_status(_):
        return web.json_response({"zustand": konto["zustand"], "meldung": konto["meldung"]})

    async def beenden(_):
        aufraeumen()

    app = web.Application(middlewares=[schutz], client_max_size=20 * 1024 * 1024)
    app.on_startup.append(mqtt_start)
    app.on_cleanup.append(beenden)
    app.on_cleanup.append(mqtt_stopp)
    app.add_routes([
        web.get("/", statisch("index.html")),
        web.get("/style.css", statisch("style.css")),
        web.get("/app.js", statisch("app.js")),
        *(web.get(f"/{n}", statisch(n)) for n in (
            "manifest.json", "icon.png", "icon-192.png", "icon-512.png", "apple-touch-icon.png")),
        # Ältere iPadOS-Versionen fragen auch diesen Namen ab.
        web.get("/apple-touch-icon-precomposed.png", statisch("apple-touch-icon.png")),
        web.get("/api/data", daten),
        web.get("/api/werte", werte),
        web.get("/api/verlauf", verlauf),
        web.get("/api/mqtt", mqtt_lesen),
        web.post("/api/mqtt", mqtt_speichern),
        web.post("/api/mqtt/auswahl", mqtt_auswahl),
        web.get("/api/geraete", liste),
        web.post("/api/import", importieren),
        web.post("/api/konto/start", konto_start),
        web.post("/api/konto/abschluss", konto_fertig),
        web.post("/api/konto/rueckgabe", konto_rueckgabe),
        web.get("/api/konto/status", konto_status),
        web.post("/api/geraet", aendern),
        web.post("/api/entfernen", entfernen),
    ])
    return app
