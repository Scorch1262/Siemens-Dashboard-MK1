# Offline-Build-Kit v2.1.0 – Siemens-Dashboard-MK1

Der Mac lädt einmal alles herunter, danach baut der Windows-10-PC die exe **ohne Internet**.

> Dieses Projekt braucht **Python 3.13** (nicht 3.11 wie andere Kits): Erst diese Version
> beherrscht die Verschlüsselung der Geräte (TLS-PSK).
>
> Das Kit baut die **Windows-exe**. Auf dem Brume 2 (Netzwerk-Core) wird keine exe gebraucht.

## Inhalt

| Datei | Zweck |
|---|---|
| `1_mac_pakete_herunterladen.sh` | Schritt 1, Mac mit Internet |
| `2_win10_pakete_installieren.bat` | Schritt 2, Windows ohne Internet |
| `3_win10_exe_aus_zip_bauen.bat` | Schritt 3, Windows ohne Internet |
| `_pruefen.py`, `_bauen.py` | werden von den .bat-Dateien aufgerufen |

## Zwei Arten der Benutzung

- **Art A – ganzer Projektordner:** Das Kit liegt wie im Repo im Projektordner. Keine ZIP nötig.
- **Art B – Kit und Projekt-ZIP:** Nur den Kit-Ordner verwenden und **eine** Projekt-`.zip`
  hineinlegen (z. B. GitHub *Code → Download ZIP*). Nicht selbst entpacken.

Liegt eine `.zip` im Kit-Ordner, wird immer diese gebaut.

## Schritt 1 – Mac (mit Internet)

```bash
cd offline_build_kit
./1_mac_pakete_herunterladen.sh
```

Falls „permission denied“ erscheint: `bash 1_mac_pakete_herunterladen.sh`.
Es entstehen `offline_pakete/` (Pakete, Python-Installer, Prüfsummen), `paketliste.txt`
und `protokoll.txt`. Am Ende muss **FERTIG** stehen.

Danach auf den Windows-PC kopieren: Art A den Projektordner, Art B den Kit-Ordner mit ZIP.
Einen kurzen Pfad wählen, z. B. `C:\kit`.

## Schritt 2 – Windows (ohne Internet)

Doppelklick auf `2_win10_pakete_installieren.bat`. Fehlt Python 3.13 (64-Bit), bietet das
Skript an, es aus `offline_pakete` zu installieren (**J** eingeben). Liegt Python an einem
ungewöhnlichen Ort, die `python.exe` auf die `.bat` ziehen.

## Schritt 3 – Windows (ohne Internet)

Doppelklick auf `3_win10_exe_aus_zip_bauen.bat`. Ablauf wie auf GitHub: Tests, Bau,
Selbsttest der exe. Ergebnis:

```
fertige_exe/
├── Siemens-Dashboard-MK1-v<Version>-windows.exe
└── Siemens-Dashboard-MK1-v<Version>-windows.zip   (wie das Release)
```

**Neue Projektversion:** ZIP (oder Projektstand) austauschen und nur Schritt 3 starten.
Ändern sich die Pakete, meldet Schritt 3 das; dann Schritt 1 und 2 wiederholen.

## Fehlerbehebung

| Meldung | Lösung |
|---|---|
| Python 3.13 wurde nicht gefunden | Installation mit **J** bestätigen; 3.11, 3.12 oder 3.14 reichen nicht |
| `FEHLT:` / `DEFEKT:` | `offline_pakete` erneut kopieren |
| Keine / mehrere .zip-Dateien | genau eine Projekt-ZIP in den Kit-Ordner legen (Art A: keine) |
| Neue Pakete nötig | Schritt 1 und 2 wiederholen |
| „Dateiname zu lang“ bei der Installation | Kit in einen kurzen Pfad verschieben, `venv` löschen |
| Selbsttest der exe schlägt fehl | Virenscanner prüfen (blockiert manchmal frisch gebaute exe) |

## Änderungen

- **2.1.0** – Schritt 2 findet Python auch ohne PATH/py-Launcher und kann es selbst installieren.
- **2.0.0** – Aufbau wie bei den anderen Kits: Bau aus der Projekt-ZIP, versionierte exe und
  Release-ZIP, Protokoll auf dem Mac, Prüfung geänderter Pakete.
- **1.0.0** – erste Fassung.
