"""Nimmt unter Windows die Adresse hcauth://... nach der Anmeldung entgegen.

Für die Dauer der Anmeldung wird das Programm beim angemeldeten Benutzer
(HKEY_CURRENT_USER, keine Administratorrechte) für "hcauth:" eingetragen und
danach wieder ausgetragen. Ein fremder Eintrag wird nicht angetastet.
"""

import contextlib
import json
import sys
import urllib.request

SCHEMA = "hcauth"
MARKE = "SiemensDashboard"


def _befehl(port):
    programm = f'"{sys.executable}"'
    if not getattr(sys, "frozen", False):
        programm += f' "{sys.argv[0]}"'
    return f'{programm} --anmeldung-port {int(port)} --anmeldung "%1"'


def registrieren(port, schema=SCHEMA):
    """True, wenn die Rückgabe automatisch läuft."""
    if sys.platform != "win32":
        return False
    import winreg
    pfad = rf"Software\Classes\{schema}"
    try:
        try:
            vorhanden = winreg.OpenKey(winreg.HKEY_CURRENT_USER, pfad)
        except FileNotFoundError:
            pass
        else:
            with vorhanden:
                winreg.QueryValueEx(vorhanden, MARKE)  # fehlt die Marke: Eintrag gehört jemand anderem
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, pfad) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "URL:Siemens-Dashboard Anmeldung")
            winreg.SetValueEx(k, "URL Protocol", 0, winreg.REG_SZ, "")
            winreg.SetValueEx(k, MARKE, 0, winreg.REG_SZ, "1")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, pfad + r"\shell\open\command") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, _befehl(port))
    except OSError:
        return False
    return True


def entfernen(schema=SCHEMA):
    if sys.platform != "win32":
        return
    import winreg
    pfad = rf"Software\Classes\{schema}"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, pfad) as k:
            winreg.QueryValueEx(k, MARKE)
    except OSError:
        return  # nicht vorhanden oder fremd
    for teil in (r"\shell\open\command", r"\shell\open", r"\shell", ""):
        with contextlib.suppress(OSError):
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, pfad + teil)


def weiterreichen(port, adresse):
    """Vom Browser gestartete zweite Instanz: Adresse an das laufende Dashboard geben."""
    anfrage = urllib.request.Request(
        f"http://127.0.0.1:{int(port)}/api/konto/rueckgabe",
        data=json.dumps({"url": adresse}).encode(),
        headers={"Content-Type": "application/json", "X-Siemens-Dashboard": "1"})
    ohne_proxy = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        ohne_proxy.open(anfrage, timeout=120).close()
    except OSError:
        return 1  # Die Meldung dazu zeigt das Dashboard selbst.
    return 0
