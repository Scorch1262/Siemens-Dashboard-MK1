# Änderungen

## 1.5.2
- Offline-Kit 2.1.0: Python-Suche in Schritt 2 repariert, Installation aus dem Kit möglich

## 1.5.1
- Offline-Build-Kit 2.0.0: Bau aus der Projekt-ZIP, versionierte exe, Release enthält das Kit als eigene ZIP

## 1.5.0
- MQTT ohne Retain: der Broker speichert keine Werte; Wiederholung alle 30 Sekunden
- Früher gespeicherte Einträge des Dashboards werden beim Verbinden gelöscht

## 1.4.0
- MQTT: jeder Wert lässt sich einzeln an- und abwählen; abgewählte Werte werden beim Broker gelöscht

## 1.3.0
- Behoben: nicht wählbare Zonen (z. B. 340, rechte Seite gesamt) werden nicht mehr als „an“ angezeigt
- Kochfeld in der Anordnung des ED877HWC1E, mit Restwärme und zusammengeschalteter Seite
- MQTT: Betriebszustände, Fortschritt, Restzeit und (falls gemeldet) Stromverbrauch
- „Verlauf“ und „Alle Werte“ liegen jetzt unter „Einstellungen“
- Neue Abhängigkeit: paho-mqtt

## 1.2.2
- Behoben: Rücksprung-Adresse https://app.home-connect.com/auth/prod wird angenommen (nicht nur hcauth://)
- Einfachere Anleitung: Adresse aus der Adresszeile der Fehlerseite kopieren, keine Entwicklerwerkzeuge
- Aussagekräftigere Fehlermeldung bei abgelehnter Anmeldung

## 1.2.1
- Anleitung zur Anmeldung an den Betrieb auf einem anderen Gerät angepasst (z. B. Brume 2): Adresse über den Reiter „Netzwerk“ holen

## 1.2.0
- Geräteschlüssel direkt im Dashboard holen: Anmeldung auf der offiziellen Home-Connect-Seite, kein Zusatzprogramm
- Windows: automatische Rückgabe nach der Anmeldung; sonst Adresse von Hand einfügen
- ZIP-Import bleibt als Ausweichweg

## 1.1.0
- Eigenes Programmlogo (Kochfeld und Geschirrspüler), auch als Symbol der exe
- Ablegen auf dem Home-Bildschirm (iPad/iPhone) als Web-App mit diesem Symbol und ohne Browserleiste

## 1.0.0
- Erste Version: Geschirrspüler und Induktionskochfeld lokal auslesen (nur lesend)
- Profil-Import (ZIP des Home Connect Profile Downloaders), Verlauf, Reiter „Alle Werte“
- Demo-Modus, Selbsttest, GitHub-Actions-Build, Offline-Build-Kit
