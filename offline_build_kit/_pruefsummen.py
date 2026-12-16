"""Prüft, ob die Pakete beim Kopieren unbeschädigt geblieben sind."""

import hashlib
import sys
from pathlib import Path

ordner = Path(__file__).resolve().parent / "offline_pakete"
fehler = 0
for zeile in (ordner / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
    soll, name = zeile.split(maxsplit=1)
    datei = ordner / name.lstrip("*")
    if not datei.is_file() or hashlib.sha256(datei.read_bytes()).hexdigest() != soll:
        print("DEFEKT oder FEHLT:", datei.name)
        fehler += 1
sys.exit(1 if fehler else 0)
