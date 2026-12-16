#!/usr/bin/env bash
# Siemens-Dashboard-MK1 Offline-Build-Kit v1.0.0
# Schritt 1 von 3 - auf dem Mac (mit Internet). Auf dem Mac wird nichts installiert.
set -euo pipefail
cd "$(dirname "$0")"

PY_FULL="3.13.17"   # Windows-Installer, der mitgeladen wird

echo "=== Schritt 1: Pakete fuer Windows 64-Bit / Python 3.13 laden ==="
PYTHON=""
for c in python3 python; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -m pip --version >/dev/null 2>&1; then PYTHON="$c"; break; fi
done
[ -n "$PYTHON" ] || { echo "[FEHLER] Kein python3 mit pip gefunden."; exit 1; }

cat ../requirements.txt ../requirements-build.txt > paketliste.txt
rm -rf offline_pakete
mkdir -p offline_pakete

# pip wertet bedingte Abhaengigkeiten anhand des Macs aus - die Windows-Pakete
# von PyInstaller muessen deshalb ausdruecklich genannt werden.
{ cat paketliste.txt; echo "pefile>=2022.5.30"; echo "pywin32-ctypes>=0.2.1"; } > _download.txt
"$PYTHON" -m pip download -r _download.txt -d offline_pakete \
    --platform win_amd64 --python-version 313 --implementation cp --abi cp313 --abi abi3 --abi none \
    --only-binary=:all: --disable-pip-version-check
rm -f _download.txt

( cd offline_pakete && { shasum -a 256 *.whl > SHA256SUMS.txt 2>/dev/null || sha256sum *.whl > SHA256SUMS.txt; } )

echo "Lade den Python-Installer ${PY_FULL} fuer Windows ..."
curl -fL --proto '=https' -o "offline_pakete/python-${PY_FULL}-amd64.exe" \
    "https://www.python.org/ftp/python/${PY_FULL}/python-${PY_FULL}-amd64.exe" \
    || { rm -f "offline_pakete/python-${PY_FULL}-amd64.exe"
         echo "[HINWEIS] Installer nicht geladen. Bitte Python 3.13 (64-Bit) selbst von python.org holen."; }

echo
echo "FERTIG. Jetzt den kompletten Projektordner auf den Windows-PC kopieren."
