"""Geräteprofile (ZIP aus dem Home Connect Profile Downloader) und Konfiguration."""

import io
import json
import os
import re
import zipfile
from pathlib import Path

from home_disconnect import parse_device_description

MAX_DATEI = 8 * 1024 * 1024
_ID = re.compile(r"[^A-Za-z0-9_-]")
_HOST = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9_.-]{0,251}[A-Za-z0-9])?$")


class ProfilFehler(ValueError):
    """Verständliche Fehlermeldung für die Weboberfläche."""


def host_pruefen(host):
    host = str(host or "").strip()
    if not _HOST.match(host):
        raise ProfilFehler("Adresse ungültig: bitte nur IP-Adresse oder Gerätename eintragen.")
    return host


def _lesen(zf, name):
    try:
        info = zf.getinfo(name)
    except KeyError:
        raise ProfilFehler(f"In der ZIP fehlt die Datei {name}.") from None
    if info.file_size > MAX_DATEI:
        raise ProfilFehler(f"Datei {name} ist zu groß.")
    return zf.read(info)


class Speicher:
    """Konfiguration unter <daten>/geraete.json, XML-Profile unter <daten>/profile/."""

    def __init__(self, ordner):
        self.ordner = Path(ordner)
        self.datei = self.ordner / "geraete.json"
        self.ordner.mkdir(parents=True, exist_ok=True)
        self.geraete = {}
        if self.datei.exists():
            try:
                self.geraete = json.loads(self.datei.read_text(encoding="utf-8"))["geraete"]
            except (ValueError, KeyError, TypeError):
                # Defekte Datei nicht überschreiben, sondern beiseitelegen.
                os.replace(self.datei, self.datei.with_suffix(".defekt"))

    def speichern(self):
        tmp = self.datei.with_suffix(".tmp")
        tmp.write_text(json.dumps({"geraete": self.geraete}, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.datei)

    def importieren(self, daten):
        """Liest eine Profil-ZIP ein. Gibt die IDs der gefundenen Geräte zurück."""
        try:
            zf = zipfile.ZipFile(io.BytesIO(daten))
        except zipfile.BadZipFile:
            raise ProfilFehler("Das ist keine gültige ZIP-Datei.") from None
        gefunden = []
        with zf:
            infos = [n for n in zf.namelist() if n.lower().endswith(".json")]
            if not infos:
                raise ProfilFehler("Keine Geräteprofile in der ZIP (keine .json-Datei). "
                                   "Bitte die ZIP aus dem Profile Downloader unverändert verwenden.")
            for name in infos:
                gefunden.append(self._ein_geraet(zf, name))
        self.speichern()
        return gefunden

    def _ein_geraet(self, zf, name):
        try:
            info = json.loads(_lesen(zf, name))
            art, schluessel = info["connectionType"], info["key"]
            gid = _ID.sub("", str(info["haId"]))[:80]
            beschreibung = _lesen(zf, info["deviceDescriptionFileName"])
            merkmale = _lesen(zf, info["featureMappingFileName"])
        except (KeyError, TypeError, ValueError) as exc:
            if isinstance(exc, ProfilFehler):
                raise
            raise ProfilFehler(f"Profil {name} ist unvollständig.") from None
        if not gid or art not in ("TLS", "AES") or (art == "AES" and not info.get("iv")):
            raise ProfilFehler(f"Profil {name} hat keine verwendbaren Schlüssel.")
        try:
            parse_device_description(beschreibung, merkmale)
        except Exception:
            raise ProfilFehler(f"Gerätebeschreibung in {name} ist nicht lesbar.") from None

        ziel = self.ordner / "profile" / gid
        ziel.mkdir(parents=True, exist_ok=True)
        (ziel / "DeviceDescription.xml").write_bytes(beschreibung)
        (ziel / "FeatureMapping.xml").write_bytes(merkmale)

        alt = self.geraete.get(gid, {})
        marke = str(info.get("brand", "")).upper()
        typ = str(info.get("type", "Gerät"))
        # Voreinstellung wie im Home-Connect-Netz: TLS-Geräte melden sich als Marke-Typ-ID.
        vorgabe = f"{marke}-{typ}-{info['haId']}" if art == "TLS" else str(info["haId"])
        self.geraete[gid] = {
            "typ": typ,
            "marke": marke,
            "modell": str(info.get("vib", "")),
            "name": alt.get("name") or "",
            "host": alt.get("host") or vorgabe,
            "art": art,
            "key": schluessel,
            "iv": info.get("iv") if art == "AES" else None,
        }
        return gid

    def beschreibung(self, gid):
        ziel = self.ordner / "profile" / gid
        return parse_device_description(
            (ziel / "DeviceDescription.xml").read_bytes(),
            (ziel / "FeatureMapping.xml").read_bytes(),
        )

    def aendern(self, gid, host, name):
        g = self.geraete[gid]
        g["host"] = host_pruefen(host)
        g["name"] = str(name or "").strip()[:40]
        self.speichern()

    def entfernen(self, gid):
        self.geraete.pop(gid)
        ziel = self.ordner / "profile" / gid
        for datei in ("DeviceDescription.xml", "FeatureMapping.xml"):
            (ziel / datei).unlink(missing_ok=True)
        if ziel.is_dir() and not any(ziel.iterdir()):
            ziel.rmdir()
        self.speichern()
