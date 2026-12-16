# Siemens-Dashboard-MK1 (v1.5.2)

Zeigt Siemens-Geschirrspüler und Siemens-Induktionskochfeld auf einer Webseite im eigenen Netz.
Die Werte werden **direkt von den Geräten** gelesen (verschlüsselter WebSocket), ohne Cloud.
Das Dashboard **liest nur**; es schaltet, startet oder verstellt nichts.

![Übersicht](docs/uebersicht.png)

*Bild aus dem Demo-Modus mit nachgebildeten Geräten.*

## Einrichtung

1. Beide Geräte in der **Home-Connect-App** einrichten (WLAN).
2. Im Router jedem Gerät eine **feste IP-Adresse** geben.
3. `Siemens-Dashboard-MK1.exe` **auf dem PC** starten. Der Browser öffnet `http://127.0.0.1:8105`,
   im Netzwerk (Handy, Tablet) `http://<IP-des-PCs>:8105`. Beim ersten Start die Windows-Firewall
   für **private Netzwerke** zulassen.
4. **Einstellungen** → *Bei Home Connect anmelden* (einmalig, mit Internet). Nach der Anmeldung fragt der
   Browser, ob Siemens-Dashboard geöffnet werden darf → **Öffnen**. Die Geräteschlüssel werden übernommen.
5. Die IP-Adressen eintragen → *Speichern und verbinden*.

### Wie die Anmeldung funktioniert

- Die Anmeldung läuft im Browser auf der offiziellen Home-Connect-Seite; das Passwort erreicht das Dashboard nicht.
- Das Zugriffstoken wird einmal zum Abruf benutzt und nicht gespeichert.
- Für die Rückgabe trägt sich das Programm während der Anmeldung beim Windows-Benutzer für `hcauth:` ein
  (`HKEY_CURRENT_USER`, ohne Adminrechte) und danach wieder aus.
- Am Ende der Anmeldung meldet der Browser meist, dass er `app.home-connect.com` nicht findet. Das ist richtig:
  die ganze Adresse aus der Adresszeile kopieren und im Dashboard unter
  *Adresse nach der Anmeldung einfügen* eintragen.
- Dieser Weg ist **nicht offiziell**: Er benutzt die Kennung der Home-Connect-App. Siemens/BSH kann ihn
  jederzeit ändern. Bereits geholte Schlüssel funktionieren lokal weiter, solange das Gerät sie nicht wechselt.

## MQTT

Unter *Einstellungen → MQTT* Adresse, Port und bei Bedarf Benutzer eintragen. Auf dem Netzwerk-Core ist die
Adresse des eigenen Brokers `127.0.0.1`. Die Werte werden bei Änderung und zusätzlich alle 30 Sekunden gesendet, **ohne Retain**, Grundthema `siemens`:

| Thema | Inhalt |
|---|---|
| `siemens/status` | `online` / `offline` (Dashboard) |
| `siemens/spueler/betrieb`, `programm`, `phase`, `tuer` | Klartext |
| `siemens/spueler/fortschritt` | Prozent |
| `siemens/spueler/restzeit_minuten`, `restzeit` | Minuten bzw. `h:mm` |
| `siemens/kochfeld/betrieb`, `aktive_zonen` | Zustand, Anzahl |
| `siemens/kochfeld/zone/<lage>/aktiv`, `stufe`, `restwaerme`, `timer_minuten` | je Zone |
| `siemens/<gerät>/verbindung` | `verbunden` / `getrennt` |
| `siemens/<gerät>/stromverbrauch/<name>` | nur wenn das Gerät einen Messwert meldet |

Jeder Wert lässt sich unter *Werte auswählen* einzeln an- und abwählen. Neue Werte sind zunächst angehakt.

Das Passwort liegt unverschlüsselt in `daten/mqtt.json`; die Verbindung zum Broker ist ohne TLS.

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
  Jeder Push auf `main` erzeugt unter *Actions* das Paket als Artefakt; ein Tag `v1.5.2` legt ein Release an.
- **Ohne Internet:** siehe [`offline_build_kit/ANLEITUNG.md`](offline_build_kit/ANLEITUNG.md).

## Sicherheit

- `daten/` enthält die **Geräteschlüssel im Klartext**. Nicht weitergeben, nicht ins Repo legen (steht in `.gitignore`).
- Die Weboberfläche hat **kein Passwort**: jeder im Heimnetz kann sie sehen und Geräte in den Einstellungen
  ändern oder entfernen. Die Schlüssel werden nie ausgeliefert. Keine Portfreigabe ins Internet einrichten.

## Lizenzen

Der Anmeldeablauf folgt [homeconnect-profile-downloader](https://github.com/bruestel/homeconnect-profile-downloader)
und home-disconnect (beide MIT).

Nutzt [home-disconnect](https://github.com/vemboy200/home-disconnect) (MIT), aiohttp (Apache-2.0),
PyCryptodome, xmltodict. Kein Produkt von Siemens/BSH.
