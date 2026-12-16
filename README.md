# Siemens-Dashboard-MK1 (v1.1.0)

Zeigt Siemens-Geschirrspüler und Siemens-Induktionskochfeld auf einer Webseite im eigenen Netz.
Die Werte werden **direkt von den Geräten** gelesen (verschlüsselter WebSocket), ohne Cloud.
Das Dashboard **liest nur**; es schaltet, startet oder verstellt nichts.

![Übersicht](docs/uebersicht.png)

*Bild aus dem Demo-Modus mit nachgebildeten Geräten.*

## Einrichtung

1. Beide Geräte in der **Home-Connect-App** einrichten (WLAN).
2. Im Router jedem Gerät eine **feste IP-Adresse** geben.
3. Einmalig (mit Internet) den [Home Connect Profile Downloader](https://github.com/bruestel/homeconnect-profile-downloader)
   starten: Region **Europe**, Target **Home Assistant - Home Connect Local**, anmelden.
   Er lädt je Gerät eine ZIP mit den Geräteschlüsseln.
4. `Siemens-Dashboard-MK1.exe` starten. Der Browser öffnet `http://127.0.0.1:8105`,
   im Netzwerk (Handy, Tablet) `http://<IP-des-PCs>:8105`. Beim ersten Start die Windows-Firewall
   für **private Netzwerke** zulassen.
5. **Einstellungen** → ZIP-Dateien importieren → IP-Adressen eintragen → *Speichern und verbinden*.

Ausprobieren ohne Geräte: `Siemens-Dashboard-MK1.exe --demo`

| Option | Bedeutung |
|---|---|
| `--port 8106` | anderer Webport (Standard 8105) |
| `--host 127.0.0.1` | nur auf diesem PC erreichbar |
| `--daten ORDNER` | anderer Ablageort für Einstellungen |
| `--debug` | ausführliche Meldungen zur Fehlersuche |

## Auf dem iPad als Web-App

1. In **Safari** `http://<IP-des-PCs>:8105` öffnen.
2. **Teilen** → **Zum Home-Bildschirm** → *Hinzufügen*.

Die Web-App erscheint mit dem Programmlogo und startet ohne Browserleiste. Der PC mit dem Dashboard
muss dafür laufen. Ein früher abgelegtes Symbol vorher löschen, sonst bleibt das alte Bild stehen.

<img src="docs/logo.png" width="96" alt="Programmlogo">

## Anzeige

- **Geschirrspüler:** Betrieb, Programm, Phase, Fortschritt, Restzeit, Tür, Optionen, Meldungen (Salz, Klarspüler …)
- **Kochfeld:** je Kochzone Stufe, Laufzeit, Timer, Aufheizen; Betrieb, Kindersicherung
- **Verlauf** (Ereignisse) und **Alle Werte** (alles, was die Geräte melden)

Welche Werte erscheinen, hängt vom Modell ab.

## exe bauen

- **GitHub:** Inhalt dieses Ordners ins Repo pushen (auch den versteckten Ordner `.github`).
  Jeder Push auf `main` erzeugt unter *Actions* das Paket als Artefakt; ein Tag `v1.1.0` legt ein Release an.
- **Ohne Internet:** siehe [`offline_build_kit/ANLEITUNG.md`](offline_build_kit/ANLEITUNG.md).

## Sicherheit

- `daten/` enthält die **Geräteschlüssel im Klartext**. Nicht weitergeben, nicht ins Repo legen (steht in `.gitignore`).
- Die Weboberfläche hat **kein Passwort**: jeder im Heimnetz kann sie sehen und Geräte in den Einstellungen
  ändern oder entfernen. Die Schlüssel werden nie ausgeliefert. Keine Portfreigabe ins Internet einrichten.

## Lizenzen

Nutzt [home-disconnect](https://github.com/vemboy200/home-disconnect) (MIT), aiohttp (Apache-2.0),
PyCryptodome, xmltodict. Kein Produkt von Siemens/BSH.
