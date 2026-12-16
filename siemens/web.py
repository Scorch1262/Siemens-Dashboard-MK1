"""Webserver und JSON-Schnittstelle."""

import time
from pathlib import Path

from aiohttp import web

from . import APP_NAME, APP_VERSION
from .ansicht import alle_werte, geraet_ansicht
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


def app_bauen(web_ordner, speicher, verwaltung, protokoll, demo=False):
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

    app = web.Application(middlewares=[schutz], client_max_size=20 * 1024 * 1024)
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
        web.get("/api/geraete", liste),
        web.post("/api/import", importieren),
        web.post("/api/geraet", aendern),
        web.post("/api/entfernen", entfernen),
    ])
    return app
