#!/usr/bin/env python3
"""App-Symbole und Link-Vorschaubild im Design "Pixelkiste" (28.11.2026).

Aus denselben Rastern wie die App: Symbole aus client/src/design/pixelIcons.js, Schrift aus tools/pixel_font.py.
Nur Standard-Python (zlib, struct) -- kein Bild-Paket, kein Download.

Schreibt nach client/public/ (gleiche Dateinamen wie vorher, damit index.html, Manifest, Service Worker und Server gleich bleiben):
  favicon.ico (16/32/48 px), CrewKitLogo.svg, logo192.png, logo512.png, logo512-maskable.png,
  og-bild.png (1200x630, Link-Vorschau), kurzbefehl-entdecken/-nachrichten/-projekte.png (96 px, Manifest-Kurzbefehle).
Altes Design: die alten Dateien liegen in client/design-klassik/public/; beim Bau mit Design "klassik" legt
vite.config.mjs sie wieder ueber die neuen.

Aufruf (im Ordner EquipMe/):  python3 tools/pixel_bilder.py
"""
import importlib.util
import os
import re
import struct
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUBLIC = os.path.join(ROOT, 'client', 'public')
ICONS_JS = os.path.join(ROOT, 'client', 'src', 'design', 'pixelIcons.js')

# Farben wie client/src/design/pixel.css
NACHT = (0x15, 0x12, 0x1F)
TINTE = (0xF1, 0xEC, 0xDF)
MITTEL = (0x6E, 0x66, 0x8C)
RAHMEN = (0x3B, 0x35, 0x56)
AKZENTE = {'gelb': (0xF6, 0xD3, 0x5B), 'blau': (0x7C, 0xC4, 0xFF), 'gruen': (0x7D, 0xD3, 0x89),
           'rot': (0xFF, 0x8A, 0x80), 'lila': (0xB6, 0x8C, 0xFF)}


def lade_symbole():
    """ICONS und AKZENT aus pixelIcons.js lesen (eine Quelle fuer App und Bilder)."""
    src = open(ICONS_JS, encoding='utf-8').read()
    start = src.index('export const ICONS')
    block = src[start:src.index('export const', start + 10)]
    icons = {}
    for name, body in re.findall(r'(\w+): \[(.*?)\]', block, re.S):
        rows = re.findall(r"'([^']*)'", body)
        assert len(rows) == 16 and all(len(r) == 16 for r in rows), name
        icons[name] = rows
    akz = dict(re.findall(r"(\w+): 'var\(--px-(\w+)\)'", src[src.index('export const AKZENT'):]))
    return icons, akz


def lade_schrift():
    spec = importlib.util.spec_from_file_location('pixel_font', os.path.join(ROOT, 'tools', 'pixel_font.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.G


ICONS, AKZENT = lade_symbole()
GLYPHEN = lade_schrift()


class Leinwand:
    def __init__(self, w, h, grund=NACHT):
        self.w, self.h = w, h
        self.px = [[grund] * w for _ in range(h)]

    def rechteck(self, x, y, w, h, farbe):
        for yy in range(max(0, y), min(self.h, y + h)):
            row = self.px[yy]
            for xx in range(max(0, x), min(self.w, x + w)):
                row[xx] = farbe

    def symbol(self, name, x, y, s):
        farben = {'#': TINTE, 'a': AKZENTE[AKZENT.get(name, 'gelb')], 'g': MITTEL, 'w': NACHT}
        for ry, row in enumerate(ICONS[name]):
            for rx, c in enumerate(row):
                if c in farben:
                    self.rechteck(x + rx * s, y + ry * s, s, s, farben[c])

    def text(self, txt, x, y, s, farbe):
        """Pixel-Schrift: 5x7 je Zeichen, Abstand 1 Spalte (wie die Web-Schrift); Kleinbuchstaben = Grossbuchstaben."""
        for ch in txt:
            g = GLYPHEN.get(ch.upper()) or GLYPHEN.get(ch)
            if ch != ' ' and g is None:
                raise ValueError(f'Zeichen fehlt in der Pixel-Schrift: {ch!r}')
            for ry, row in enumerate(g or []):
                for rx, c in enumerate(row):
                    if c == '#':
                        self.rechteck(x + rx * s, y + ry * s, s, s, farbe)
            x += 6 * s
        return x

    @staticmethod
    def breite(txt, s):
        return len(txt) * 6 * s - s

    def png(self):
        palette = sorted({c for row in self.px for c in row})
        index = {c: i for i, c in enumerate(palette)}
        raw = b''.join(b'\x00' + bytes(index[c] for c in row) for row in self.px)
        return _png(self.w, self.h, 3, b''.join(bytes(c) for c in palette), zlib.compress(raw, 9))

    def png_rgba(self):
        raw = b''.join(b'\x00' + b''.join(bytes(c) + b'\xff' for c in row) for row in self.px)
        return _png(self.w, self.h, 6, None, zlib.compress(raw, 9))


def _chunk(typ, data):
    return struct.pack('>I', len(data)) + typ + data + struct.pack('>I', zlib.crc32(typ + data) & 0xFFFFFFFF)


def _png(w, h, farbtyp, plte, idat):
    out = b'\x89PNG\r\n\x1a\n' + _chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, farbtyp, 0, 0, 0))
    if plte:
        out += _chunk(b'PLTE', plte)
    return out + _chunk(b'IDAT', idat) + _chunk(b'IEND', b'')


def app_symbol(groesse, stufe, name='kamera'):
    """Symbol mittig auf Nacht-Grund (eckig, wie das Design)."""
    lw = Leinwand(groesse, groesse)
    rand = (groesse - 16 * stufe) // 2
    lw.symbol(name, rand, rand, stufe)
    return lw


def ico(bilder):
    """favicon.ico mit PNG-Eintraegen (RGBA; alle aktuellen Browser)."""
    kopf = struct.pack('<HHH', 0, 1, len(bilder))
    eintraege, daten = b'', b''
    versatz = 6 + 16 * len(bilder)
    for lw in bilder:
        png = lw.png_rgba()
        eintraege += struct.pack('<BBBBHHII', lw.w % 256, lw.h % 256, 0, 0, 1, 32, len(png), versatz + len(daten))
        daten += png
    return kopf + eintraege + daten


def svg_logo():
    farben = {'#': TINTE, 'a': AKZENTE[AKZENT.get('kamera', 'gelb')], 'g': MITTEL, 'w': NACHT}
    teile = [f'<rect width="16" height="16" fill="#{bytes(NACHT).hex().upper()}"/>']
    for y, row in enumerate(ICONS['kamera']):
        x = 0
        while x < 16:
            c = row[x]
            if c not in farben:
                x += 1
                continue
            ende = x
            while ende < 16 and row[ende] == c:
                ende += 1
            teile.append(f'<rect x="{x}" y="{y}" width="{ende - x}" height="1" fill="#{bytes(farben[c]).hex().upper()}"/>')
            x = ende
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" width="64" height="64" shape-rendering="crispEdges">'
            '<title>CrewKit</title>' + ''.join(teile) + '</svg>\n')


def og_bild():
    """Link-Vorschau 1200x630 (WhatsApp, Signal, Mastodon ...): Pixel-Kamera, Wortmarke, Satz, Boden."""
    lw = Leinwand(1200, 630)
    sx, sy, s = 112, 150, 16                         # Kamera 256 x 256
    lw.symbol('kamera', sx, sy, s)
    lw.rechteck(sx - 32, sy + 32, 16, 16, AKZENTE['gelb'])      # Funken wie bei den Fuellbildern
    lw.rechteck(sx + 16 * s + 16, sy + 96, 16, 16, AKZENTE['blau'])
    for x in range(sx - 16, sx + 16 * s + 16, 32):               # Boden unter der Kamera
        lw.rechteck(x, sy + 16 * s + 16, 16, 8, RAHMEN)
    tx = 448
    lw.text('CrewKit', tx, 128, 14, AKZENTE['gelb'])
    for i, zeile in enumerate(['Film-Equipment leihen', 'Crew finden', 'Projekte planen']):
        lw.text(zeile, tx, 272 + i * 56, 5, TINTE)
    lw.text('Für Schule, Uni und Hobby', tx, 456, 4, AKZENTE['blau'])
    for i, x in enumerate(range(112, 1088, 48)):                 # Fuss: Pixel-Streifen in Gelb und Blau
        lw.rechteck(x, 550, 32, 8, AKZENTE['gelb'] if i % 2 == 0 else AKZENTE['blau'])
    assert tx + Leinwand.breite('Film-Equipment leihen', 5) <= 1104
    return lw


def schreibe(name, daten):
    pfad = os.path.join(PUBLIC, name)
    with open(pfad, 'wb') as f:
        f.write(daten)
    print(f'{name:28} {len(daten):>7} Byte')


def main():
    schreibe('favicon.ico', ico([app_symbol(16, 1), app_symbol(32, 2), app_symbol(48, 3)]))
    schreibe('CrewKitLogo.svg', svg_logo().encode())
    schreibe('logo192.png', app_symbol(192, 9).png())
    schreibe('logo512.png', app_symbol(512, 24).png())
    schreibe('logo512-maskable.png', app_symbol(512, 16).png())   # Inhalt im sicheren Kreis (80 %)
    for datei, name in [('entdecken', 'suche'), ('nachrichten', 'nachricht'), ('projekte', 'klappe')]:
        schreibe(f'kurzbefehl-{datei}.png', app_symbol(96, 5, name).png())
    schreibe('og-bild.png', og_bild().png())


if __name__ == '__main__':
    main()
