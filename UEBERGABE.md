# Übergabe (Stand v1.5.1)

- `app.py` Start, Demo, Selbsttest · `siemens/profile.py` ZIP-Import und `daten/geraete.json`
- `siemens/geraete.py` eine Verbindung je Gerät (eigene Wiederholschleife, nur lesend)
- `siemens/ansicht.py` deutsche Texte und Aufbereitung · `siemens/web.py` API · `web/` Oberfläche
- `siemens/simulator.py` Geräteseite des Protokolls (TLS-PSK und AES)
- `siemens/konto.py` Anmeldung (OAuth/PKCE) und Schlüsselabruf · `siemens/rueckruf.py` `hcauth:`-Eintrag unter Windows.
- Logo: `tools/icon.py` erzeugt `web/*.png` und `icon.ico`.
- Version steht in `siemens/__init__.py`. Pakete in `requirements*.txt` gelten für Workflow und Offline-Kit.
- `geraete.py` ersetzt `home_disconnect.hc_socket._make_url` (nur für Demo/Tests): bei Updates der Bibliothek prüfen.

## Offen / ungetestet
- Anmeldung nie mit echtem Konto getestet, nur gegen einen nachgebildeten Server.
- Noch nie mit echten Geräten getestet, nur gegen die eigene Nachbildung.
- Kochfeld-Merkmalnamen (`Cooking.Hob.Status.Zone.N.*`) stammen aus der Home-Assistant-Integration
  `homeconnect_local_hass`; Werteformate am echten Gerät prüfen (Reiter „Alle Werte“).
- Offline-Kit und Windows-Build wurden nicht auf Windows ausgeführt.

## Ergänzung 1.3.0
- `siemens/mqtt.py`: Versand mit paho-mqtt, Konfiguration in `daten/mqtt.json`.
- `siemens/ansicht.py`: `POSITIONEN` (Zonen-Nummern) und `web/app.js` `FELD` (Lage beim ED877HWC1E).
  Die Zuordnung 500 = Mitte ist angenommen und am echten Gerät zu prüfen.
