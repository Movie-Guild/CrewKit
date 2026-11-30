#!/usr/bin/env python3
"""Eigene Pixel-Schrift "CrewKit Pixel" (27.11.2026, Design "Pixelkiste"): 5x7-Raster, von Hand gezeichnet, als WOFF-Datei.

Warum selbst gebaut: keine fremde Schrift, kein Download, keine Lizenzfrage, winzig (wenige KB). Nur fuer kurze Texte
(Knoepfe, Titel, Etiketten) -- Fliesstext bleibt in der normalen Schrift. Kleinbuchstaben zeigen die Grossbuchstaben
(die Bildschirmleser lesen trotzdem den echten Text). 1 em = 8 Pixel: bei 16 px Schriftgroesse ist ein Pixel 2 px gross, bei 24 px 3 px.

Aufruf (Ordner EquipMe/):  python3 tools/pixel_font.py   -> client/public/fonts/crewkit-pixel.woff (+ .ttf zum Pruefen mit --ttf)
Nur Standard-Python (struct, zlib) -- kein fontTools noetig.
"""
import os
import struct
import sys
import time
import zlib

PX = 125            # Einheiten pro Pixel (unitsPerEm 1000 = 8 Pixel)
CAP = 7             # Zeilen bis zur Grundlinie

# '#' = Pixel. 7 Zeilen (ueber der Grundlinie), optional eine 8. Zeile darunter (Komma, Semikolon, tiefe Anfuehrungszeichen).
G = {
    'A': ['.###.', '#...#', '#...#', '#####', '#...#', '#...#', '#...#'], 'B': ['####.', '#...#', '#...#', '####.', '#...#', '#...#', '####.'],
    'C': ['.###.', '#...#', '#....', '#....', '#....', '#...#', '.###.'], 'D': ['####.', '#...#', '#...#', '#...#', '#...#', '#...#', '####.'],
    'E': ['#####', '#....', '#....', '####.', '#....', '#....', '#####'], 'F': ['#####', '#....', '#....', '####.', '#....', '#....', '#....'],
    'G': ['.###.', '#...#', '#....', '#.###', '#...#', '#...#', '.###.'], 'H': ['#...#', '#...#', '#...#', '#####', '#...#', '#...#', '#...#'],
    'I': ['.###.', '..#..', '..#..', '..#..', '..#..', '..#..', '.###.'], 'J': ['..###', '...#.', '...#.', '...#.', '...#.', '#..#.', '.##..'],
    'K': ['#...#', '#..#.', '#.#..', '##...', '#.#..', '#..#.', '#...#'], 'L': ['#....', '#....', '#....', '#....', '#....', '#....', '#####'],
    'M': ['#...#', '##.##', '#.#.#', '#.#.#', '#...#', '#...#', '#...#'], 'N': ['#...#', '#...#', '##..#', '#.#.#', '#..##', '#...#', '#...#'],
    'O': ['.###.', '#...#', '#...#', '#...#', '#...#', '#...#', '.###.'], 'P': ['####.', '#...#', '#...#', '####.', '#....', '#....', '#....'],
    'Q': ['.###.', '#...#', '#...#', '#...#', '#.#.#', '#..#.', '.##.#'], 'R': ['####.', '#...#', '#...#', '####.', '#.#..', '#..#.', '#...#'],
    'S': ['.####', '#....', '#....', '.###.', '....#', '....#', '####.'], 'T': ['#####', '..#..', '..#..', '..#..', '..#..', '..#..', '..#..'],
    'U': ['#...#', '#...#', '#...#', '#...#', '#...#', '#...#', '.###.'], 'V': ['#...#', '#...#', '#...#', '#...#', '#...#', '.#.#.', '..#..'],
    'W': ['#...#', '#...#', '#...#', '#.#.#', '#.#.#', '#.#.#', '.#.#.'], 'X': ['#...#', '#...#', '.#.#.', '..#..', '.#.#.', '#...#', '#...#'],
    'Y': ['#...#', '#...#', '.#.#.', '..#..', '..#..', '..#..', '..#..'], 'Z': ['#####', '....#', '...#.', '..#..', '.#...', '#....', '#####'],
    'Ä': ['#...#', '.###.', '#...#', '#...#', '#####', '#...#', '#...#'], 'Ö': ['#...#', '.###.', '#...#', '#...#', '#...#', '#...#', '.###.'],
    'Ü': ['#...#', '.....', '#...#', '#...#', '#...#', '#...#', '.###.'], 'ß': ['.##..', '#..#.', '#..#.', '#.##.', '#...#', '#...#', '#.##.'],
    'É': ['..#..', '#####', '#....', '####.', '#....', '#....', '#####'],
    '0': ['.###.', '#...#', '#..##', '#.#.#', '##..#', '#...#', '.###.'], '1': ['..#..', '.##..', '..#..', '..#..', '..#..', '..#..', '.###.'],
    '2': ['.###.', '#...#', '....#', '...#.', '..#..', '.#...', '#####'], '3': ['#####', '...#.', '..#..', '...#.', '....#', '#...#', '.###.'],
    '4': ['...#.', '..##.', '.#.#.', '#..#.', '#####', '...#.', '...#.'], '5': ['#####', '#....', '####.', '....#', '....#', '#...#', '.###.'],
    '6': ['..##.', '.#...', '#....', '####.', '#...#', '#...#', '.###.'], '7': ['#####', '....#', '...#.', '..#..', '.#...', '.#...', '.#...'],
    '8': ['.###.', '#...#', '#...#', '.###.', '#...#', '#...#', '.###.'], '9': ['.###.', '#...#', '#...#', '.####', '....#', '...#.', '.##..'],
    '.': ['.....', '.....', '.....', '.....', '.....', '.##..', '.##..'],
    ',': ['.....', '.....', '.....', '.....', '.....', '.##..', '.##..', '.#...'],
    ':': ['.....', '.##..', '.##..', '.....', '.##..', '.##..', '.....'],
    ';': ['.....', '.##..', '.##..', '.....', '.##..', '.##..', '.#...'],
    '!': ['..#..', '..#..', '..#..', '..#..', '..#..', '.....', '..#..'], '?': ['.###.', '#...#', '....#', '...#.', '..#..', '.....', '..#..'],
    '-': ['.....', '.....', '.....', '.###.', '.....', '.....', '.....'], '–': ['.....', '.....', '.....', '#####', '.....', '.....', '.....'],
    '+': ['.....', '..#..', '..#..', '#####', '..#..', '..#..', '.....'], '=': ['.....', '.....', '#####', '.....', '#####', '.....', '.....'],
    '/': ['....#', '....#', '...#.', '..#..', '.#...', '#....', '#....'], '·': ['.....', '.....', '.....', '..#..', '.....', '.....', '.....'],
    '(': ['...#.', '..#..', '.#...', '.#...', '.#...', '..#..', '...#.'], ')': ['.#...', '..#..', '...#.', '...#.', '...#.', '..#..', '.#...'],
    '&': ['.##..', '#..#.', '#.#..', '.#...', '#.#.#', '#..#.', '.##.#'], '%': ['##...', '##..#', '...#.', '..#..', '.#...', '#..##', '...##'],
    '€': ['..###', '.#...', '####.', '.#...', '####.', '.#...', '..###'], '@': ['.###.', '#...#', '#.###', '#.#.#', '#.###', '#....', '.####'],
    '#': ['.#.#.', '.#.#.', '#####', '.#.#.', '#####', '.#.#.', '.#.#.'], '*': ['.....', '#.#.#', '.###.', '#####', '.###.', '#.#.#', '.....'],
    '_': ['.....', '.....', '.....', '.....', '.....', '.....', '#####'], '…': ['.....', '.....', '.....', '.....', '.....', '.....', '#.#.#'],
    '°': ['.##..', '#..#.', '.##..', '.....', '.....', '.....', '.....'], '<': ['...#.', '..#..', '.#...', '#....', '.#...', '..#..', '...#.'],
    '>': ['.#...', '..#..', '...#.', '....#', '...#.', '..#..', '.#...'], "'": ['..#..', '..#..', '.....', '.....', '.....', '.....', '.....'],
    '"': ['.#.#.', '.#.#.', '.....', '.....', '.....', '.....', '.....'], '“': ['.#.#.', '#.#..', '.....', '.....', '.....', '.....', '.....'],
    '„': ['.....', '.....', '.....', '.....', '.....', '.#.#.', '.#.#.', '#.#..'], '‚': ['.....', '.....', '.....', '.....', '.....', '..#..', '..#..', '.#...'],
    '✓': ['.....', '....#', '...#.', '#.#..', '.#...', '.....', '.....'], '×': ['.....', '#...#', '.#.#.', '..#..', '.#.#.', '#...#', '.....'],
    '|': ['..#..', '..#..', '..#..', '..#..', '..#..', '..#..', '..#..'], '[': ['.###.', '.#...', '.#...', '.#...', '.#...', '.#...', '.###.'],
    ']': ['.###.', '...#.', '...#.', '...#.', '...#.', '...#.', '.###.'], '§': ['.###.', '#....', '.##..', '#..#.', '.##..', '...#.', '###..'],
    '›': ['.....', '.#...', '..#..', '...#.', '..#..', '.#...', '.....'], '‹': ['.....', '...#.', '..#..', '.#...', '..#..', '...#.', '.....'],
    '→': ['.....', '...#.', '....#', '#####', '....#', '...#.', '.....'], '←': ['.....', '.#...', '#....', '#####', '#....', '.#...', '.....'],
}
# Gleiche Form, andere Zeichen
ALIAS = {'—': '–', '”': '"', '‘': "'", '’': "'", '´': "'", '`': "'", 'ẞ': 'ß', '−': '-', '‐': '-'}
for lower, upper in zip('abcdefghijklmnopqrstuvwxyzäöüé', 'ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÜÉ'):
    ALIAS[lower] = upper
ADVANCE = 6 * PX     # 5 Pixel Zeichen + 1 Pixel Abstand
SPACE = 4 * PX


def contours(rows):
    """Waagerechte Laeufe je Zeile -> Rechtecke (im Uhrzeigersinn, TrueType-Aussenkontur)."""
    out = []
    for r, row in enumerate(rows):
        top, bottom = (CAP - r) * PX, (CAP - 1 - r) * PX
        x = 0
        while x < len(row):
            if row[x] != '#':
                x += 1
                continue
            end = x
            while end < len(row) and row[end] == '#':
                end += 1
            x0, x1 = x * PX, end * PX
            out.append([(x0, bottom), (x0, top), (x1, top), (x1, bottom)])
            x = end
    return out


def glyph_bytes(cs):
    if not cs:
        return b'', (0, 0, 0, 0)
    xs = [p[0] for c in cs for p in c]
    ys = [p[1] for c in cs for p in c]
    box = (min(xs), min(ys), max(xs), max(ys))
    data = struct.pack('>hhhhh', len(cs), *box)
    end, ends = -1, []
    for c in cs:
        end += len(c)
        ends.append(end)
    data += struct.pack('>%dH' % len(ends), *ends) + struct.pack('>H', 0)
    pts = [p for c in cs for p in c]
    data += bytes([0x01] * len(pts))   # alle Punkte auf der Kurve, Koordinaten als int16-Differenzen
    px = py = 0
    xd, yd = [], []
    for x, y in pts:
        xd.append(x - px)
        yd.append(y - py)
        px, py = x, y
    data += struct.pack('>%dh' % len(xd), *xd) + struct.pack('>%dh' % len(yd), *yd)
    return data, box


def pad4(b):
    return b + b'\0' * ((4 - len(b) % 4) % 4)


def checksum(b):
    b = pad4(b)
    return sum(struct.unpack('>%dI' % (len(b) // 4), b)) & 0xFFFFFFFF


def build():
    order = ['.notdef', ' '] + list(G)
    glyphs, metrics, boxes = [], [], []
    max_pts = max_cnt = 0
    for name in order:
        rows = G.get(name, [])
        cs = contours(rows)
        data, box = glyph_bytes(cs)
        glyphs.append(pad4(data))
        boxes.append(box if cs else None)
        adv = SPACE if name == ' ' else ADVANCE
        metrics.append((adv, box[0] if cs else 0))
        max_pts = max(max_pts, sum(len(c) for c in cs))
        max_cnt = max(max_cnt, len(cs))
    gid = {name: i for i, name in enumerate(order)}
    cmap_pairs = sorted({**{ord(n): gid[n] for n in G}, ord(' '): 1, 0xA0: 1, **{ord(a): gid[b] for a, b in ALIAS.items()}}.items())
    real = [b for b in boxes if b]
    xmin, ymin = min(b[0] for b in real), min(b[1] for b in real)
    xmax, ymax = max(b[2] for b in real), max(b[3] for b in real)
    num = len(order)

    loca, off = [], 0
    for g in glyphs:
        loca.append(off)
        off += len(g)
    loca.append(off)
    t = {}
    t['glyf'] = b''.join(glyphs)
    t['loca'] = struct.pack('>%dI' % len(loca), *loca)
    t['hmtx'] = b''.join(struct.pack('>Hh', a, l) for a, l in metrics)
    now = int(time.time()) + 2082844800
    t['head'] = struct.pack('>HHIIIHHqqhhhhHHhhh', 1, 0, 0x00010000, 0, 0x5F0F3CF5, 0x000B, 8 * PX, now, now, xmin, ymin, xmax, ymax, 0, 8, 2, 1, 0)
    rsb = min(a - b[2] for (a, _), b in zip(metrics, boxes) if b)
    t['hhea'] = struct.pack('>HHhhhHhhhhhhhhhhhH', 1, 0, 8 * PX, -2 * PX, 0, ADVANCE, 0, rsb, xmax, 1, 0, 0, 0, 0, 0, 0, 0, num)
    t['maxp'] = struct.pack('>IHHHHHHHHHHHHHH', 0x00010000, num, max_pts, max_cnt, 0, 0, 2, 0, 0, 0, 0, 0, 0, 0, 0)
    first, last = cmap_pairs[0][0], min(max(c for c, _ in cmap_pairs), 0xFFFF)
    t['OS/2'] = struct.pack('>HhHHH' + 'h' * 10 + 'h' + '10s' + 'IIII' + '4s' + 'HHH' + 'hhh' + 'HH' + 'II' + 'hhHHH',
                            4, ADVANCE, 400, 5, 0, 650, 700, 0, 140, 650, 700, 0, 480, PX, 3 * PX, 0, bytes(10),
                            0x80000003, 0x00000002, 0, 0, b'CKIT', 0xC0, first, last, 8 * PX, -2 * PX, 0, 8 * PX, 2 * PX, 1, 0,
                            CAP * PX, CAP * PX, 0, 32, 1)
    segs = [(c, c, (g - c) % 65536) for c, g in cmap_pairs] + [(0xFFFF, 0xFFFF, 1)]
    n = len(segs)
    sr = 2 * (2 ** (n.bit_length() - 1))
    sub = struct.pack('>HHHHHHH', 4, 0, 0, n * 2, sr, sr.bit_length() - 2, n * 2 - sr)
    sub += struct.pack('>%dH' % n, *[e for _, e, _ in segs]) + b'\0\0'
    sub += struct.pack('>%dH' % n, *[s for s, _, _ in segs]) + struct.pack('>%dH' % n, *[d for _, _, d in segs]) + b'\0\0' * n
    sub = sub[:2] + struct.pack('>H', len(sub)) + sub[4:]
    t['cmap'] = struct.pack('>HHHHIHHI', 0, 2, 0, 3, 20, 3, 1, 20) + sub
    names = {0: '© 2026 CrewKit (eigene Schrift, frei fuer CrewKit)', 1: 'CrewKit Pixel', 2: 'Regular', 3: 'CrewKit Pixel Regular 1.000',
             4: 'CrewKit Pixel Regular', 5: 'Version 1.000', 6: 'CrewKitPixel-Regular'}
    recs, store = b'', b''
    for nid, text in names.items():
        enc = text.encode('utf-16-be')
        recs += struct.pack('>HHHHHH', 3, 1, 0x409, nid, len(enc), len(store))
        store += enc
    t['name'] = struct.pack('>HHH', 0, len(names), 6 + len(recs)) + recs + store
    t['post'] = struct.pack('>IihhIIIII', 0x00030000, 0, -PX, PX, 1, 0, 0, 0, 0)

    tags = sorted(t)
    nt = len(tags)
    sr = 16 * (2 ** (nt.bit_length() - 1))
    header = struct.pack('>IHHHH', 0x00010000, nt, sr, nt.bit_length() - 1, nt * 16 - sr)
    offset = 12 + 16 * nt
    dir_, body = b'', b''
    for tag in tags:
        data = t[tag]
        dir_ += struct.pack('>4sIII', tag.encode('latin-1'), checksum(data), offset + len(body), len(data))
        body += pad4(data)
    font = bytearray(header + dir_ + body)
    head_off = 12 + 16 * nt + sum(len(pad4(t[x])) for x in tags[:tags.index('head')])
    adj = (0xB1B0AFBA - checksum(bytes(font))) & 0xFFFFFFFF
    font[head_off + 8:head_off + 12] = struct.pack('>I', adj)
    return bytes(font), t, tags, len(G), len(cmap_pairs)


def woff(font, t, tags):
    nt = len(tags)
    entries, data = [], b''
    offset = 44 + 20 * nt
    for tag in tags:
        raw = t[tag] if tag != 'head' else font_table(font, 'head')
        comp = zlib.compress(raw, 9)
        use = comp if len(comp) < len(raw) else raw
        # Pruefsumme wie im sfnt-Verzeichnis (bei 'head' mit checkSumAdjustment = 0), Daten mit dem fertigen Wert
        entries.append(struct.pack('>4sIIII', tag.encode('latin-1'), offset + len(data), len(use), len(raw), checksum(t[tag])))
        data += pad4(use)
    total = 44 + 20 * nt + len(data)
    head = struct.pack('>4sIIHHIHHIIIII', b'wOFF', 0x00010000, total, nt, 0, len(font), 1, 0, 0, 0, 0, 0, 0)
    return head + b''.join(entries) + data


def font_table(font, tag):
    nt = struct.unpack('>H', font[4:6])[0]
    for i in range(nt):
        tg, _, off, length = struct.unpack('>4sIII', font[12 + 16 * i:28 + 16 * i])
        if tg.decode('latin-1') == tag:
            return font[off:off + length]
    raise KeyError(tag)


if __name__ == '__main__':
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'client', 'public', 'fonts')
    os.makedirs(root, exist_ok=True)
    font, tables, tags, glyph_count, mapped = build()
    w = woff(font, tables, tags)
    with open(os.path.join(root, 'crewkit-pixel.woff'), 'wb') as f:
        f.write(w)
    if '--ttf' in sys.argv:
        with open(os.path.join(root, 'crewkit-pixel.ttf'), 'wb') as f:
            f.write(font)
    print(f'CrewKit Pixel: {glyph_count} Zeichenformen, {mapped} Zeichen belegt, TTF {len(font)} Byte, WOFF {len(w)} Byte')
