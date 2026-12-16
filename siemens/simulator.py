"""Nachgebildete Geräte für Demo-Modus und Tests.

Sprechen dasselbe verschlüsselte WebSocket-Protokoll wie die echten Geräte
(Geschirrspüler: TLS-PSK, Kochfeld: AES). Alle Schlüssel und IDs sind erfunden.
"""

import asyncio
import contextlib
import hmac
import io
import json
import os
import ssl
import zipfile
from base64 import urlsafe_b64decode, urlsafe_b64encode

from aiohttp import WSMsgType, web
from Crypto.Cipher import AES

_DTYPEN = {"bool": "01", "int": "10", "enum": "03"}


def _neu_b64(n):
    return urlsafe_b64encode(os.urandom(n)).decode().rstrip("=")


class Profil:
    """Baut aus einer Merkmalsliste die XML-Dateien eines Geräteprofils."""

    def __init__(self, haid, typ, vib, art, merkmale, programme=()):
        self.haid, self.typ, self.vib, self.art = haid, typ, vib, art
        self.key = _neu_b64(32)
        self.iv = _neu_b64(16) if art == "AES" else None
        self.uid, self.werte, self.enum = {}, {}, {}
        self.merkmale = merkmale
        self.programme = programme
        for i, (name, _art, wert, werteliste) in enumerate(merkmale, start=0x200):
            self.uid[name] = i
            if werteliste:
                self.enum[name] = werteliste
                wert = werteliste.index(wert)
            self.werte[name] = wert
        for i, name in enumerate(programme, start=0x2000):
            self.uid[name] = i

    def xml(self):
        gruppen = {"status": [], "setting": [], "event": [], "option": []}
        enums, namen = [], []
        root = {}
        for name, art, _wert, werteliste in self.merkmale:
            uid = f"{self.uid[name]:04X}"
            namen.append(f'<feature refUID="{uid}">{name}</feature>')
            if art == "root":
                root[name.split(".")[-1]] = uid
                continue
            zusatz = ""
            if werteliste:
                enid = f"{self.uid[name] + 0x1000:04X}"
                zusatz = f' enumerationType="{enid}"'
                teile = "".join(f'<enumMember refValue="{i}">{w}</enumMember>'
                                for i, w in enumerate(werteliste))
                enums.append(f'<enumDescription refENID="{enid}" enumKey="x">{teile}</enumDescription>')
            gruppe = {"Status": "status", "Setting": "setting", "Event": "event", "Option": "option"}
            ziel = next(g for teil, g in gruppe.items() if f".{teil}." in name)
            gruppen[ziel].append(
                f'<{ziel} access="read" available="true" uid="{uid}" refCID="{_DTYPEN[art]}"'
                f' refDID="00"{zusatz}/>')
        for name in self.programme:
            namen.append(f'<feature refUID="{self.uid[name]:04X}">{name}</feature>')
        teile = [f'<{g}List uid="0001">{"".join(e)}</{g}List>' for g, e in gruppen.items() if e]
        teile.append('<programGroup uid="0002">' + "".join(
            f'<program uid="{self.uid[p]:04X}" available="true" execution="selectandstart"/>'
            for p in self.programme) + "</programGroup>")
        for kurz, uid in root.items():
            tag = kurz[0].lower() + kurz[1:]
            teile.append(f'<{tag} access="read" uid="{uid}" refCID="10" refDID="00"/>')
        geraet = (f"<device><description><brand>SIEMENS</brand><type>{self.typ}</type>"
                  f"<model>{self.vib}</model><version>1</version><revision>0</revision></description>"
                  + "".join(teile) + "</device>")
        zuordnung = (f"<featureMappingFile><featureDescription>{''.join(namen)}</featureDescription>"
                     '<errorDescription><error refEID="0001">x</error></errorDescription>'
                     f"<enumDescriptionList>{''.join(enums)}</enumDescriptionList></featureMappingFile>")
        return geraet, zuordnung

    def zip(self):
        """Dasselbe Format wie die ZIP des Profile Downloaders."""
        geraet, zuordnung = self.xml()
        info = {"haId": self.haid, "type": self.typ, "brand": "SIEMENS", "vib": self.vib,
                "connectionType": self.art, "key": self.key,
                "deviceDescriptionFileName": f"{self.haid}_DeviceDescription.xml",
                "featureMappingFileName": f"{self.haid}_FeatureMapping.xml"}
        if self.iv:
            info["iv"] = self.iv
        puffer = io.BytesIO()
        with zipfile.ZipFile(puffer, "w") as zf:
            zf.writestr(f"{self.haid}.json", json.dumps(info))
            zf.writestr(info["deviceDescriptionFileName"], geraet)
            zf.writestr(info["featureMappingFileName"], zuordnung)
        return puffer.getvalue()


class Geraet:
    """WebSocket-Server, der sich wie ein Gerät verhält."""

    def __init__(self, profil):
        self.profil = profil
        self.kanaele = set()
        self.runner = None
        self.port = None

    async def start(self):
        app = web.Application()
        app.router.add_get("/homeconnect", self._ws)
        self.runner = web.AppRunner(app, access_log=None, shutdown_timeout=1)
        await self.runner.setup()
        kontext = None
        if self.profil.art == "TLS":
            psk = urlsafe_b64decode(self.profil.key + "===")
            kontext = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            kontext.maximum_version = ssl.TLSVersion.TLSv1_2
            kontext.set_ciphers("PSK")
            kontext.set_psk_server_callback(lambda _: psk)
        site = web.TCPSite(self.runner, "127.0.0.1", 0, ssl_context=kontext)
        await site.start()
        self.port = site._server.sockets[0].getsockname()[1]

    async def stopp(self):
        for kanal in list(self.kanaele):
            await kanal.ws.close()
        await self.runner.cleanup()

    async def setzen(self, name, wert):
        if name in self.profil.enum:
            wert = self.profil.enum[name].index(wert)
        elif name.startswith("BSH.Common.Root."):
            wert = self.profil.uid.get(wert, 0)
        self.profil.werte[name] = wert
        daten = [{"uid": self.profil.uid[name], "value": wert}]
        for kanal in list(self.kanaele):
            with contextlib.suppress(ConnectionError):
                await kanal.senden("/ro/values", "NOTIFY", daten)

    def _alle(self):
        p = self.profil
        liste = []
        for name, art, _w, _e in p.merkmale:
            wert = p.werte[name]
            if art == "root" and isinstance(wert, str):
                wert = p.uid.get(wert, 0)
            liste.append({"uid": p.uid[name], "value": wert})
        return liste

    async def _ws(self, request):
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        kanal = _Kanal(ws, self.profil)
        await kanal.senden("/ei/initialValues", "POST", [{"edMsgID": 3000}], msg_id=1)
        try:
            async for nachricht in ws:
                if nachricht.type not in (WSMsgType.TEXT, WSMsgType.BINARY):
                    break
                m = kanal.lesen(nachricht.data)
                if m["action"] == "RESPONSE":
                    self.kanaele.add(kanal)
                    continue
                if m["action"] != "GET":
                    continue
                antworten = {
                    "/ci/services": [{"service": "ci", "version": 3}, {"service": "ro", "version": 1}],
                    "/ro/allDescriptionChanges": [],
                    "/ro/allMandatoryValues": self._alle(),
                }
                await kanal.senden(m["resource"], "RESPONSE", antworten.get(m["resource"], []),
                                   msg_id=m["msgID"])
        finally:
            self.kanaele.discard(kanal)
        return ws


class _Kanal:
    """Verschlüsselung der Geräteseite (bei TLS übernimmt das die Verbindung selbst)."""

    def __init__(self, ws, profil):
        self.ws = ws
        self.aes = profil.art == "AES"
        self.nr = 100
        self.sperre = asyncio.Lock()
        if self.aes:
            psk = urlsafe_b64decode(profil.key + "===")
            self.iv = urlsafe_b64decode(profil.iv + "===")
            schluessel = hmac.digest(psk, b"ENC", "sha256")
            self.mac = hmac.digest(psk, b"MAC", "sha256")
            self.ver = AES.new(schluessel, AES.MODE_CBC, self.iv)
            self.ent = AES.new(schluessel, AES.MODE_CBC, self.iv)
            self.rx = self.tx = bytes(16)

    async def senden(self, resource, action, data, msg_id=None):
        async with self.sperre:
            self.nr += 1
            text = json.dumps({"sID": 7, "msgID": msg_id if msg_id is not None else self.nr,
                               "resource": resource, "version": 1, "action": action, "data": data})
            if not self.aes:
                await self.ws.send_str(text)
                return
            roh = text.encode()
            fuell = 16 - len(roh) % 16
            if fuell == 1:
                fuell += 16
            block = self.ver.encrypt(roh + b"\x00" + os.urandom(fuell - 2) + bytes([fuell]))
            self.tx = hmac.digest(self.mac, self.iv + b"C" + self.tx + block, "sha256")[:16]
            await self.ws.send_bytes(block + self.tx)

    def lesen(self, daten):
        if not self.aes:
            return json.loads(daten)
        block, pruef = daten[:-16], daten[-16:]
        soll = hmac.digest(self.mac, self.iv + b"E" + self.rx + block, "sha256")[:16]
        if not hmac.compare_digest(pruef, soll):
            raise ValueError("HMAC")
        self.rx = pruef
        klar = self.ent.decrypt(block)
        return json.loads(klar[:-klar[-1]])


# ---------------------------------------------------------------- Demo-Geräte

_EV = ["Off", "Present", "Confirmed"]
_BETRIEB = ["Inactive", "Ready", "DelayedStart", "Run", "Pause", "ActionRequired", "Finished"]
_ECO = "Dishcare.Dishwasher.Program.Eco50"


def spueler_profil():
    merkmale = [
        ("BSH.Common.Status.OperationState", "enum", "Run", _BETRIEB),
        ("BSH.Common.Status.DoorState", "enum", "Closed", ["Open", "Closed"]),
        ("BSH.Common.Setting.PowerState", "enum", "On", ["Off", "On", "Standby"]),
        ("BSH.Common.Root.SelectedProgram", "root", _ECO, None),
        ("BSH.Common.Root.ActiveProgram", "root", _ECO, None),
        ("BSH.Common.Option.ProgramProgress", "int", 38, None),
        ("BSH.Common.Option.RemainingProgramTime", "int", 6420, None),
        ("BSH.Common.Option.StartInRelative", "int", 0, None),
        ("BSH.Common.Status.Program.All.Count.Completed", "int", 214, None),
        ("Dishcare.Dishwasher.Status.ProgramPhase", "enum", "MainWash",
         ["None", "PreRinse", "MainWash", "FinalRinse", "Drying"]),
        ("Dishcare.Dishwasher.Option.IntensivZone", "bool", True, None),
        ("Dishcare.Dishwasher.Option.ExtraDry", "bool", False, None),
        ("Dishcare.Dishwasher.Event.SaltNearlyEmpty", "enum", "Present", _EV),
        ("Dishcare.Dishwasher.Event.RinseAidLack", "enum", "Off", _EV),
        ("BSH.Common.Event.ProgramFinished", "enum", "Off", _EV),
    ]
    return Profil("DEMOSPUELER0001", "Dishwasher", "SN-DEMO", "TLS", merkmale, [_ECO])


def kochfeld_profil():
    stufen = ["Off", "1", "2", "3", "4", "5", "6", "7", "8", "9", "Boost"]
    merkmale = [
        ("BSH.Common.Status.OperationState", "enum", "Run", _BETRIEB),
        ("BSH.Common.Setting.PowerState", "enum", "On", ["Off", "On", "Standby"]),
        ("BSH.Common.Setting.ChildLock", "bool", False, None),
    ]
    start = {100: ("9", 210, 0, 65), 200: ("4", 1260, 540, 0), 300: ("Off", 0, 0, 0),
             340: ("Off", 0, 0, 0), 400: ("Off", 0, 0, 0), 500: ("Off", 0, 0, 0)}
    zustaende = ["NotSelectable", "Off", "Active", "ResiduelHeat"]
    for nr, (stufe, dauer, rest, heizen) in start.items():
        basis = f"Cooking.Hob.Status.Zone.{nr:03d}."
        zustand = "NotSelectable" if nr == 340 else "ResiduelHeat" if nr == 400 else \
            "Off" if stufe == "Off" else "Active"
        merkmale += [
            (basis + "State", "enum", zustand, zustaende),
            (basis + "PowerLevel", "enum", stufe, stufen),
            (basis + "ElapsedProgramTime", "int", dauer, None),
            (basis + "RemainingProgramTime", "int", rest, None),
            (basis + "HeatupProgress", "int", heizen, None),
        ]
    return Profil("DEMOKOCHFELD001", "Hob", "EX-DEMO", "AES", merkmale)


async def demo_ablauf(spueler, kochfeld):
    """Lässt die Demo-Werte leben."""
    fortschritt, rest, dauer = 38, 6420, 210
    while True:
        await asyncio.sleep(5)
        dauer += 5
        rest = rest - 60 if rest > 60 else 6420
        fortschritt = fortschritt + 1 if fortschritt < 99 else 1
        await spueler.setzen("BSH.Common.Option.ProgramProgress", fortschritt)
        await spueler.setzen("BSH.Common.Option.RemainingProgramTime", rest)
        await kochfeld.setzen("Cooking.Hob.Status.Zone.100.ElapsedProgramTime", dauer)
