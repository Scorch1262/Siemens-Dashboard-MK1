# Offline-Build-Kit v1.0.0 – Mac lädt, Windows baut

Damit entsteht die exe auf einem Windows-10/11-PC **ohne Internet**.

**Achtung:** Dieses Projekt braucht **Python 3.13** (nicht 3.11 wie manche deiner anderen Kits),
weil erst diese Version die Verschlüsselung der Geräte (TLS-PSK) von Haus aus kann.

1. **Mac mit Internet:** im Ordner `offline_build_kit` ausführen:
   `./1_mac_pakete_herunterladen.sh`
   Es entsteht `offline_pakete/` mit allen Paketen und dem Python-Installer.
2. Den **kompletten Projektordner** auf den Windows-PC kopieren.
3. **Windows:** falls Python 3.13 fehlt, den Installer aus `offline_pakete` ausführen.
   Dann `2_win10_pakete_installieren.bat` doppelklicken.
4. `3_win10_exe_bauen.bat` doppelklicken → `offline_build_kit\fertige_exe\Siemens-Dashboard-MK1.exe`

## Fehlerbehebung

| Meldung | Lösung |
|---|---|
| Python 3.13 nicht gefunden | Installer ausführen; „py launcher“ angehakt lassen |
| Prüfsummen stimmen nicht | Ordner erneut kopieren |
| Selbsttest schlägt fehl | Virenscanner prüfen (blockiert manchmal frisch gebaute exe) |
