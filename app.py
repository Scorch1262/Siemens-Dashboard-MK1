"""Siemens-Dashboard-MK1 – Programmstart."""

import argparse
import asyncio
import contextlib
import logging
import os
import socket
import sys
import tempfile
import threading
import webbrowser
from pathlib import Path

from aiohttp import web

from siemens import APP_NAME, APP_VERSION
from siemens import geraete as G
from siemens import rueckruf
from siemens.profile import Speicher
from siemens.protokoll import Protokoll
from siemens.web import app_bauen

PORT = 8105


def ressource(name):
    """Mitgelieferte Dateien (auch in der onefile-exe)."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / name


def programmordner():
    basis = sys.executable if getattr(sys, "frozen", False) else __file__
    return Path(basis).resolve().parent


def lan_ip():
    with contextlib.suppress(OSError), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("10.255.255.255", 1))  # sendet nichts, ermittelt nur die eigene Adresse
        return s.getsockname()[0]
    return "127.0.0.1"


async def starten(args, ordner):
    """Baut alles auf und gibt (runner, verwaltung, aufraeumen) zurück."""
    speicher = Speicher(ordner)
    simulatoren, demo_task = [], None
    if args.demo:
        from siemens import simulator as sim
        for profil in (sim.spueler_profil(), sim.kochfeld_profil()):
            geraet = sim.Geraet(profil)
            await geraet.start()
            simulatoren.append(geraet)
            gid = speicher.importieren(profil.zip())[0]
            speicher.aendern(gid, gid.lower(), "")
            G.UMLEITUNG[gid.lower()] = geraet.port
        demo_task = asyncio.create_task(sim.demo_ablauf(*simulatoren))

    protokoll = Protokoll(speicher.ordner / "verlauf.json")
    verwaltung = G.Verwaltung(speicher, protokoll.wechsel)
    await verwaltung.start()
    runner = web.AppRunner(
        app_bauen(ressource("web"), speicher, verwaltung, protokoll, args.demo),
        access_log=None, shutdown_timeout=2)
    await runner.setup()

    async def aufraeumen():
        if demo_task:
            demo_task.cancel()
        await verwaltung.stopp()
        for geraet in simulatoren:
            await geraet.stopp()
        await runner.cleanup()

    return runner, verwaltung, aufraeumen


async def hauptschleife(args, ordner):
    runner, _, aufraeumen = await starten(args, ordner)
    try:
        try:
            await web.TCPSite(runner, args.host, args.port).start()
        except OSError:
            print(f"\n[FEHLER] Port {args.port} ist belegt. Läuft das Dashboard schon?\n"
                  f"         Anderen Port wählen mit:  --port 8106\n")
            return 1
        adresse = f"http://127.0.0.1:{args.port}"
        print(f"\n  {APP_NAME} v{APP_VERSION}{'  (DEMO)' if args.demo else ''}\n"
              f"  Auf diesem PC:  {adresse}")
        if args.host == "0.0.0.0":
            print(f"  Im Netzwerk:    http://{lan_ip()}:{args.port}")
        print(f"  Daten:          {ordner}\n  Beenden mit Strg+C\n")
        if not args.kein_browser:
            threading.Timer(0.8, webbrowser.open, (adresse,)).start()
        await asyncio.Event().wait()
    finally:
        await aufraeumen()


async def selbsttest(args):
    """Prüft die fertige exe: Verschlüsselung, Verbindung, Weboberfläche."""
    import aiohttp
    args.demo = True
    with tempfile.TemporaryDirectory() as ordner:
        runner, verwaltung, aufraeumen = await starten(args, Path(ordner))
        try:
            site = web.TCPSite(runner, "127.0.0.1", 0)
            await site.start()
            port = site._server.sockets[0].getsockname()[1]
            for _ in range(100):
                if all("BSH.Common.Status.OperationState" in v.werte
                       for v in verwaltung.verbindungen.values()):
                    break
                await asyncio.sleep(0.1)
            async with aiohttp.ClientSession() as s:
                for pfad in ("/", "/app.js", "/style.css", "/icon.png", "/apple-touch-icon.png", "/manifest.json", "/icon-192.png", "/icon-512.png", "/api/mqtt"):
                    async with s.get(f"http://127.0.0.1:{port}{pfad}") as r:
                        assert r.status == 200, pfad
                async with s.get(f"http://127.0.0.1:{port}/api/data") as r:
                    daten = await r.json()
            zustaende = {g["art"]: g["zustand"] for g in daten["geraete"]}
            assert zustaende == {"spueler": "verbunden", "kochfeld": "verbunden"}, zustaende
        finally:
            await aufraeumen()
    print(f"Selbsttest bestanden: {APP_NAME} v{APP_VERSION} (TLS-PSK und AES)")
    return 0


def main():
    # Vom Browser nach der Anmeldung gestartet. Nur diese festen Stellen auswerten:
    # alles, was die Adresse sonst noch anhängen könnte, wird ignoriert.
    a = sys.argv[1:]
    if len(a) >= 4 and a[0] == "--anmeldung-port" and a[2] == "--anmeldung":
        return rueckruf.weiterreichen(a[1], a[3]) if a[3].startswith("hcauth://") else 1
    rueckruf.entfernen()  # Rest eines abgebrochenen Laufs
    p = argparse.ArgumentParser(description=f"{APP_NAME} v{APP_VERSION}")
    p.add_argument("--port", type=int, default=PORT, help=f"Webport (Standard {PORT})")
    p.add_argument("--host", default="0.0.0.0", help="127.0.0.1 = nur auf diesem PC")
    p.add_argument("--daten", help="Ordner für Konfiguration (Standard: daten neben dem Programm)")
    p.add_argument("--demo", action="store_true", help="mit nachgebildeten Geräten starten")
    p.add_argument("--kein-browser", action="store_true")
    p.add_argument("--selbsttest", action="store_true")
    p.add_argument("--debug", action="store_true", help="ausführliche Meldungen")
    args = p.parse_args()
    for strom in (sys.stdout, sys.stderr):
        if hasattr(strom, "reconfigure"):
            strom.reconfigure(errors="replace")
    logging.basicConfig(level=logging.INFO if args.debug else logging.CRITICAL,
                        format="%(asctime)s %(name)s: %(message)s")
    with contextlib.suppress(KeyboardInterrupt):
        if args.selbsttest:
            return asyncio.run(selbsttest(args))
        if args.demo:
            with tempfile.TemporaryDirectory() as ordner:
                return asyncio.run(hauptschleife(args, Path(ordner)))
        ordner = Path(args.daten) if args.daten else programmordner() / "daten"
        os.makedirs(ordner, exist_ok=True)
        return asyncio.run(hauptschleife(args, ordner))
    return 0


if __name__ == "__main__":
    sys.exit(main())
