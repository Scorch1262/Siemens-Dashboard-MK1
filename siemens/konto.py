"""Anmeldung am Home-Connect-Konto und Abruf der Geräteschlüssel.

Ablauf (OAuth 2.0 mit PKCE): Der Benutzer meldet sich im Browser auf der offiziellen
Home-Connect-Seite an. Das Passwort sieht dieses Programm nie. Zurück kommt eine
Adresse mit einem Code, der einmalig gegen ein Zugriffstoken getauscht wird. Die Adresse
beginnt mit "hcauth://auth/prod" oder "https://app.home-connect.com/auth/prod" (diesen
Server gibt es nicht, der Browser zeigt eine Fehlerseite). Das Token wird nur für den Abruf benutzt und nicht gespeichert.

Die Endpunkte sind nicht offiziell dokumentiert; Vorbild sind (beide MIT-Lizenz)
bruestel/homeconnect-profile-downloader und vemboy200/home-disconnect. Nur die
Kennung der Home-Connect-App darf diese Daten abrufen.
"""

import base64
import hashlib
import io
import json
import os
import time
import zipfile
from urllib.parse import parse_qs, urlencode, urlparse

import aiohttp

from .profile import MAX_DATEI, ProfilFehler

CLIENT_ID = "9B75AC9EC512F36C84256AC47D813E2C1DD0D6520DF774B020E1E6E2EB29B1F3"
RUECKGABE = "hcauth://auth/prod"
# Beobachtet statt hcauth: die Weiterleitung auf eine https-Adresse ohne Server.
RUECKGABE_WEB = ("https://app.home-connect.com/auth/prod", "https://app.home-connect.cn/auth/prod")
RECHTE = ("Control DeleteAppliance IdentifyAppliance Images Monitor "
          "ReadAccount ReadOrigApi Settings WriteAppliance WriteOrigApi")
REGIONEN = {
    "EU": ("https://api.home-connect.com", "https://eu.services.home-connect.com"),
    "NA": ("https://api-rna.home-connect.com", "https://na.services.home-connect.com"),
    "CN": ("https://api.home-connect.cn", "https://cn.services.home-connect.cn"),
}
GUELTIG = 15 * 60


def _zufall(laenge):
    return base64.urlsafe_b64encode(os.urandom(laenge)).rstrip(b"=").decode()


def challenge(verifier):
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


class Anmeldung:
    """Ein einzelner Anmeldeversuch."""

    def __init__(self, region):
        if region not in REGIONEN:
            raise ProfilFehler("Unbekannte Region.")
        self.region = region
        self.verifier = _zufall(32)
        self.state = _zufall(16)
        self.beginn = time.monotonic()
        self.ziel = RUECKGABE

    @property
    def url(self):
        return REGIONEN[self.region][0] + "/security/oauth/authorize?" + urlencode({
            "redirect_url": RUECKGABE, "client_id": CLIENT_ID, "response_type": "code",
            "prompt": "login", "code_challenge_method": "S256",
            "code_challenge": challenge(self.verifier), "state": self.state,
            "nonce": _zufall(16), "scope": RECHTE,
        })

    def code_aus(self, text):
        """Liest den Code aus der zurückgegebenen Adresse (auch aus einer Konsolenzeile)."""
        text = str(text or "")
        for ziel in (RUECKGABE, *RUECKGABE_WEB):
            anfang = text.find(ziel + "?")
            if anfang >= 0:
                break
        else:
            raise ProfilFehler("Das ist nicht die Rücksprung-Adresse. Sie beginnt mit "
                               "https://app.home-connect.com/auth/prod? oder hcauth://auth/prod?")
        adresse = text[anfang:].split()[0].strip("'\".,\u201c\u201d\u201e")
        werte = parse_qs(urlparse(adresse).query)
        if "code" not in werte:
            raise ProfilFehler("In der Adresse fehlt der Anmeldecode.")
        if werte.get("state", [""])[0] != self.state:
            raise ProfilFehler("Die Adresse gehört zu einer anderen Anmeldung. Bitte neu beginnen.")
        if time.monotonic() - self.beginn > GUELTIG:
            raise ProfilFehler("Die Anmeldung ist abgelaufen. Bitte neu beginnen.")
        self.ziel = ziel
        return werte["code"][0]

    async def abrufen(self, code):
        """Gibt je Gerät eine Profil-ZIP zurück, außerdem die Namen übersprungener Geräte."""
        api, dienst = REGIONEN[self.region]
        try:
            async with aiohttp.ClientSession(
                    trust_env=True, timeout=aiohttp.ClientTimeout(total=60)) as s:
                token = await _token(s, api, code, self.verifier, self.ziel)
                return await _geraete(s, dienst, token)
        except (aiohttp.ClientError, TimeoutError):
            raise ProfilFehler("Home Connect ist nicht erreichbar. Besteht eine Internetverbindung?") from None


async def _json(antwort, was):
    if antwort.status == 401:
        raise ProfilFehler(f"{was}: nicht berechtigt. Stimmt die Region?")
    if antwort.status != 200:
        raise ProfilFehler(f"{was} fehlgeschlagen (Antwort {antwort.status}).")
    try:
        return await antwort.json(content_type=None)
    except ValueError:
        raise ProfilFehler(f"{was}: unverständliche Antwort.") from None


async def _token(s, api, code, verifier, ziel):
    # redirect_uri muss zur Anmeldung passen. Weicht die Rückgabe-Adresse ab, ist offen,
    # welche der Server erwartet: erst die erhaltene, dann die angefragte.
    for uri in dict.fromkeys((ziel, RUECKGABE)):
        daten = {"grant_type": "authorization_code", "client_id": CLIENT_ID,
                 "code_verifier": verifier, "code": code, "redirect_uri": uri}
        async with s.post(api + "/security/oauth/token", data=daten) as r:
            status = r.status
            try:
                antwort = await r.json(content_type=None)
            except ValueError:
                antwort = None
        if status == 200:
            break
    if status != 200:
        grund = antwort.get("error_description") or antwort.get("error") if isinstance(antwort, dict) else None
        zusatz = f": {str(grund)[:120]}" if grund else ""
        raise ProfilFehler(f"Anmeldung fehlgeschlagen (Antwort {status}{zusatz}). Bitte neu beginnen.")
    token = antwort.get("access_token") if isinstance(antwort, dict) else None
    if not token:
        raise ProfilFehler("Anmeldung ohne Zugriffstoken. Bitte neu beginnen.")
    return token


def _konto_id(token):
    try:
        teil = token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(teil + "=" * (-len(teil) % 4)))["sub"]
    except (IndexError, ValueError, KeyError, TypeError):
        raise ProfilFehler("Konto-Kennung nicht lesbar.") from None


async def _geraete(s, dienst, token):
    kopf = {"Authorization": f"Bearer {token}"}
    url = f"{dienst}/api/account/v2/accounts/{_konto_id(token)}/paired-appliances"
    async with s.get(url, headers=kopf) as r:
        liste = (await _json(r, "Geräteliste")).get("appliances", [])
    echte = [g for g in liste if not g.get("isDemo")]
    if not echte:
        raise ProfilFehler("In diesem Konto ist kein Gerät angemeldet.")
    profile, fehlend = [], []
    for g in echte:
        try:
            profile.append(await _ein_geraet(s, dienst, kopf, g))
        except (ProfilFehler, KeyError, zipfile.BadZipFile):
            fehlend.append(str(g.get("vib") or g.get("haId")))
    if not profile:
        raise ProfilFehler("Geräte gefunden, aber keines liefert Schlüssel und Beschreibung.")
    return profile, fehlend


async def _ein_geraet(s, dienst, kopf, g):
    haid = str(g["haId"])
    if not haid.replace("-", "").replace("_", "").isalnum():
        raise ProfilFehler("Ungültige Gerätekennung.")
    async with s.get(f"{dienst}/api/appliance/v2/appliances/{haid}/encryption-information", headers=kopf) as r:
        schluessel = await _json(r, "Schlüssel")
    info = {"haId": haid, "brand": str(g.get("brand") or "").upper(),
            "type": g.get("haType") or g.get("type") or "Gerät", "vib": g.get("vib", ""),
            "deviceDescriptionFileName": f"{haid}_DeviceDescription.xml",
            "featureMappingFileName": f"{haid}_FeatureMapping.xml"}
    if (schluessel.get("tls") or {}).get("key"):
        info.update(connectionType="TLS", key=schluessel["tls"]["key"])
    elif (schluessel.get("aes") or {}).get("key"):
        info.update(connectionType="AES", key=schluessel["aes"]["key"], iv=schluessel["aes"]["iv"])
    else:
        raise ProfilFehler("Kein Schlüssel.")
    async with s.get(f"{dienst}/api/iddf/v1/iddf/{haid}", headers=kopf) as r:
        if r.status != 200:
            raise ProfilFehler("Gerätebeschreibung nicht abrufbar.")
        archiv = await r.content.read(MAX_DATEI + 1)
        while len(archiv) <= MAX_DATEI and (teil := await r.content.read(65536)):
            archiv += teil
    if len(archiv) > MAX_DATEI:
        raise ProfilFehler("Gerätebeschreibung ist zu groß.")
    # In dasselbe Format bringen wie eine importierte ZIP: gleiche Prüfung, gleiche Ablage.
    puffer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(archiv)) as quelle, zipfile.ZipFile(puffer, "w") as ziel:
        for endung in ("_DeviceDescription.xml", "_FeatureMapping.xml"):
            name = next((n for n in quelle.namelist() if n.endswith(endung)), None)
            if name is None:
                raise ProfilFehler("Gerätebeschreibung ist unvollständig.")
            if quelle.getinfo(name).file_size > MAX_DATEI:
                raise ProfilFehler("Gerätebeschreibung ist zu groß.")
            ziel.writestr(haid + endung, quelle.read(name))
        ziel.writestr(f"{haid}.json", json.dumps(info))
    return puffer.getvalue()
