"""Erzeugt die Programmsymbole (nur beim Ändern des Logos nötig; braucht Pillow).

Motiv: oben das Kochfeld mit vier Zonen (eine aktiv), unten der Geschirrspüler
mit Wassertropfen.
"""

from pathlib import Path

from PIL import Image, ImageDraw

WURZEL = Path(__file__).resolve().parent.parent
BG, PANEL = (11, 14, 17), (27, 35, 43)
AMBER, TEAL, GRAU = (245, 165, 36), (45, 212, 191), (93, 107, 119)
N = 2048


def zeichnen():
    im = Image.new("RGB", (N, N), BG)
    d = ImageDraw.Draw(im)

    def p(*werte):
        return [w * N / 512 for w in werte]

    def b(w):
        return int(w * N / 512)

    # Kochfeld
    d.rounded_rectangle(p(72, 52, 440, 250), b(26), fill=PANEL, outline=TEAL, width=b(9))
    for x, y, an in ((174, 111, True), (338, 111, False), (174, 192, False), (338, 192, False)):
        r = 33
        d.ellipse(p(x - r, y - r, x + r, y + r), outline=AMBER if an else GRAU, width=b(11))
        if an:
            d.ellipse(p(x - 13, y - 13, x + 13, y + 13), fill=AMBER)
    # Geschirrspüler: Front mit Bedienleiste
    d.rounded_rectangle(p(112, 274, 400, 466), b(22), fill=PANEL, outline=TEAL, width=b(9))
    d.line(p(116, 320, 396, 320), fill=TEAL, width=b(7))
    for x in (146, 176):
        d.ellipse(p(x - 7, 290, x + 7, 304), fill=AMBER)
    d.line(p(290, 297, 368, 297), fill=GRAU, width=b(10))
    # Wassertropfen
    d.polygon(p(256, 338, 221.3, 377.8, 290.7, 377.8), fill=TEAL)
    d.ellipse(p(210, 362, 302, 454), fill=TEAL)
    return im


def main():
    bild = zeichnen()
    web = WURZEL / "web"
    for name, groesse in (("apple-touch-icon.png", 180), ("icon-192.png", 192),
                          ("icon-512.png", 512), ("icon.png", 256)):
        bild.resize((groesse, groesse), Image.LANCZOS).save(web / name, optimize=True)
    bild.resize((256, 256), Image.LANCZOS).save(
        WURZEL / "icon.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])


if __name__ == "__main__":
    main()
