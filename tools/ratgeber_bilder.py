"""Zeichnungen fuer die Ratgeber (server/content/ratgeber/bilder/*.svg) neu erzeugen (2026-10-28).

Aufruf (aus EquipMe/): python3 tools/ratgeber_bilder.py
Regeln: 600 px breit (passt auf Handy und Laptop), Schrift mind. 15 px (am Handy ~9 px, Titel ~13 px), eigener dunkler
Hintergrund (sieht auch auf hellen Seiten gleich aus), Farben wie die Seite. Nach dem Aendern im Browser pruefen:
/ratgeber/<thema> bei 375 px und 1280 px.
"""
import math
import os

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'server', 'content', 'ratgeber', 'bilder')
BG, TXT, MUTED, CYAN, AMBER, MAG, PANEL, LINE = '#0D1230', '#E8E8E8', '#A3A9C0', '#00D9FF', '#F4A460', '#FF4D94', '#161C44', '#2A3158'
BODY, DARK, STEEL = '#3A4270', '#0B0B10', '#8C93A3'
FONT = "system-ui,-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
W = 600


def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def svg(h, body, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {h}" width="{W}" height="{h}" role="img" '
            f'font-family="{FONT}"><title>{esc(title)}</title><rect width="{W}" height="{h}" rx="16" fill="{BG}"/>{body}</svg>\n')


def t(x, y, s, size=16, fill=TXT, weight='normal', anchor='start', extra=''):
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" font-weight="{weight}" '
            f'text-anchor="{anchor}"{extra}>{esc(s)}</text>')


def lines(x, y, rows, size=16, fill=TXT, gap=None, weight='normal', anchor='start'):
    gap = gap or round(size * 1.35)
    return ''.join(t(x, y + i * gap, r, size, fill, weight, anchor) for i, r in enumerate(rows))


def head(title, sub=None):
    return t(24, 44, title, 24, TXT, 'bold') + (t(24, 72, sub, 16, MUTED) if sub else '')


def save(name, content):
    with open(os.path.join(OUT, name), 'w', encoding='utf-8') as fh:
        fh.write(content)


METAL = ('<defs><linearGradient id="m" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#EEF1F6"/>'
         '<stop offset=".5" stop-color="#9DA4B4"/><stop offset="1" stop-color="#D3D8E1"/></linearGradient></defs>')


def camera_icon(x, y, color, s=1.0):
    return (f'<g transform="translate({x} {y}) scale({s})"><rect x="0" y="0" width="56" height="38" rx="6" fill="none" '
            f'stroke="{color}" stroke-width="2.5"/><rect x="8" y="-8" width="16" height="8" rx="2" fill="{color}"/>'
            f'<circle cx="28" cy="19" r="11" fill="none" stroke="{color}" stroke-width="2.5"/></g>')


def phone_icon(x, y, color, w=30, h=54):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="none" stroke="{color}" stroke-width="2.5"/>'
            f'<line x1="{x + w / 2 - 5}" y1="{y + h - 7}" x2="{x + w / 2 + 5}" y2="{y + h - 7}" stroke="{color}" '
            f'stroke-width="2.5" stroke-linecap="round"/>')


def lav_icon(x, y):
    return f'<rect x="{x}" y="{y}" width="12" height="18" rx="3" fill="{DARK}" stroke="{CYAN}" stroke-width="2"/>'


def mic(cx, cy, angle, length=52, width=15):
    """Stab-Mikrofon, Mitte (cx, cy), Winkel in Grad (0 = nach rechts)."""
    return (f'<g transform="rotate({angle:.1f} {cx} {cy})"><rect x="{cx - length / 2}" y="{cy - width / 2}" '
            f'width="{length}" height="{width}" rx="{width / 2}" fill="#C9CED8"/></g>')


# ------------------------------------------------------------------------------------------- TRS / TRRS
def plug(y, segs, color):
    h = 28
    out = [f'<path d="M22 {y} L50 {y}" stroke="#1B1F33" stroke-width="12"/>',
           f'<path d="M50 {y - 13} L66 {y - 19} L66 {y + 19} L50 {y + 13} Z" fill="#232A4D"/>',
           f'<rect x="66" y="{y - 25}" width="94" height="50" rx="10" fill="{LINE}" stroke="{BODY}"/>']
    n = 0
    for x0, x1, kind in segs:
        if kind == 'ins':
            n += 1
            cx = (x0 + x1) / 2
            out.append(f'<rect x="{x0}" y="{y - h / 2}" width="{x1 - x0}" height="{h}" fill="{DARK}"/>')
            out.append(f'<line x1="{cx}" y1="{y - 24}" x2="{cx}" y2="{y - 16}" stroke="{color}" stroke-width="2"/>')
            out.append(f'<circle cx="{cx}" cy="{y - 37}" r="13" fill="{color}"/>' + t(cx, y - 32, str(n), 15, BG, 'bold', 'middle'))
        else:
            out.append(f'<rect x="{x0}" y="{y - h / 2}" width="{x1 - x0}" height="{h}" fill="url(#m)"/>')
    end = segs[-1][1]
    out.append(f'<rect x="{end}" y="{y - 9}" width="6" height="18" fill="{STEEL}"/>')
    out.append(f'<path d="M{end + 6} {y - 12} L{end + 16} {y - 12} Q{end + 29} {y} {end + 16} {y + 12} L{end + 6} {y + 12} Z" fill="url(#m)"/>')
    return ''.join(out)


def trs():
    b = METAL + head('Zähl die schwarzen Ringe', '3,5-mm-Klinke von der Seite, Spitze nach rechts')
    y1, y2 = 180, 330
    b += t(24, y1 - 56, 'TRS', 22, AMBER, 'bold') + t(76, y1 - 56, '2 Ringe', 17, TXT)
    b += plug(y1, [(160, 290, 'metal'), (290, 303, 'ins'), (303, 365, 'metal'), (365, 378, 'ins'), (378, 420, 'metal')], AMBER)
    b += t(225, y1 + 40, 'Schaft', 15, MUTED, anchor='middle') + t(334, y1 + 40, 'Ring', 15, MUTED, anchor='middle')
    b += t(404, y1 + 40, 'Spitze', 15, MUTED, anchor='middle')
    b += camera_icon(482, y1 - 20, AMBER) + t(510, y1 + 44, 'Kamera,', 15, TXT, anchor='middle') + t(510, y1 + 63, 'Recorder', 15, TXT, anchor='middle')
    b += t(24, y2 - 56, 'TRRS', 22, CYAN, 'bold') + t(90, y2 - 56, '3 Ringe', 17, TXT)
    b += plug(y2, [(160, 262, 'metal'), (262, 275, 'ins'), (275, 322, 'metal'), (322, 335, 'ins'), (335, 375, 'metal'),
                   (375, 388, 'ins'), (388, 420, 'metal')], CYAN)
    b += t(211, y2 + 40, 'Schaft', 15, MUTED, anchor='middle') + t(298, y2 + 40, 'Ring', 15, MUTED, anchor='middle')
    b += t(355, y2 + 40, 'Ring', 15, MUTED, anchor='middle') + t(410, y2 + 40, 'Spitze', 15, MUTED, anchor='middle')
    b += phone_icon(495, y2 - 30, CYAN, 32, 58) + t(511, y2 + 50, 'Handy', 15, TXT, anchor='middle')
    save('trs-trrs.svg', svg(410, b, 'TRS-Stecker mit zwei schwarzen Ringen für Kamera und Recorder, TRRS-Stecker mit drei '
                                     'schwarzen Ringen für das Handy'))


# ------------------------------------------------------------------------------------------- Abstand
def abstand():
    b = head('Je näher am Mund, desto mehr Stimme')
    b += f'<line x1="24" y1="300" x2="576" y2="300" stroke="{LINE}" stroke-width="2"/>'
    px = 110
    b += f'<circle cx="{px}" cy="160" r="28" fill="{BODY}"/><path d="M{px + 26} 156 L{px + 36} 165 L{px + 25} 170 Z" fill="{BODY}"/>'
    b += f'<path d="M{px - 44} 300 L{px - 40} 218 Q{px - 38} 194 {px} 192 Q{px + 38} 194 {px + 40} 218 L{px + 44} 300 Z" fill="{BODY}"/>'
    for i, r in enumerate((34, 60, 86)):
        b += (f'<path d="M{px + 34 + r * 0.2:.0f} {168 - r * 0.55:.0f} A{r} {r} 0 0 1 {px + 34 + r * 0.2:.0f} {168 + r * 0.55:.0f}" '
              f'fill="none" stroke="{CYAN}" stroke-width="2.5" opacity="{0.85 - i * 0.25:.2f}"/>')
    b += lav_icon(px + 6, 214) + f'<line x1="{px + 20}" y1="224" x2="{px + 70}" y2="250" stroke="{MUTED}" stroke-dasharray="3 3"/>'
    b += t(px + 74, 258, 'Lav, ca. 20 cm', 16, TXT)
    b += f'<line x1="390" y1="84" x2="{px + 54}" y2="104" stroke="{STEEL}" stroke-width="5" stroke-linecap="round"/>'
    b += mic(px + 42, 112, 118, 46, 14) + t(px + 80, 136, 'Angel, ca. 50 cm', 16, TXT)
    cx = 490
    b += (f'<line x1="{cx}" y1="226" x2="{cx - 26}" y2="300" stroke="{STEEL}" stroke-width="3"/><line x1="{cx}" y1="226" '
          f'x2="{cx + 26}" y2="300" stroke="{STEEL}" stroke-width="3"/><line x1="{cx}" y1="226" x2="{cx}" y2="300" stroke="{STEEL}" stroke-width="3"/>')
    b += (f'<rect x="{cx - 34}" y="186" width="70" height="42" rx="6" fill="{LINE}" stroke="{BODY}"/><circle cx="{cx - 42}" cy="207" '
          f'r="13" fill="{DARK}" stroke="{STEEL}" stroke-width="3"/><rect x="{cx - 22}" y="172" width="36" height="12" rx="6" fill="#C9CED8"/>')
    b += lines(cx + 5, 136, ['Kamera-Mikro,', 'ca. 3 m'], 16, TXT, anchor='middle')
    for x, y in ((290, 186), (390, 150), (560, 96)):
        b += f'<path d="M{x} {y} q6 -8 12 0 t12 0 t12 0" fill="none" stroke="{MUTED}" stroke-width="2"/>'
    b += lines(300, 214, ['Raum: Hall,', 'Kühlschrank, Straße'], 15, MUTED)
    rows = (('Lav', .85), ('Angel', .75), ('Kamera-Mikro', .30))
    for i, (label, v) in enumerate(rows):
        y = 336 + i * 44
        b += t(24, y + 20, label, 17, TXT)
        b += (f'<rect x="170" y="{y}" width="{400 * v:.0f}" height="28" rx="4" fill="{CYAN}"/>'
              f'<rect x="{170 + 400 * v:.0f}" y="{y}" width="{400 * (1 - v):.0f}" height="28" rx="4" fill="#4A5280"/>')
    b += f'<rect x="170" y="478" width="16" height="16" rx="3" fill="{CYAN}"/>' + t(192, 492, 'Stimme', 15, TXT)
    b += f'<rect x="270" y="478" width="16" height="16" rx="3" fill="#4A5280"/>' + t(292, 492, 'Raum', 15, TXT)
    b += t(576, 492, 'Beispiel, keine Messung', 14, MUTED, anchor='end')
    save('ton-abstand.svg', svg(516, b, 'Lav, Angel und Kamera-Mikrofon im Vergleich: Je weiter weg, desto mehr Raum und weniger Stimme'))


# ------------------------------------------------------------------------------------------- Richtcharakteristik
def richt():
    def polar(cx, cy, R, f):
        pts = []
        for d in range(0, 361, 2):
            a = math.radians(d)
            r = f(a) * R
            pts.append(f'{cx + r * math.cos(a):.1f},{cy - r * math.sin(a):.1f}')
        return 'M' + ' L'.join(pts) + ' Z'
    pats = (('Niere', ['breit,', 'hinten leise'], lambda a: 0.5 + 0.5 * math.cos(a)),
            ('Superniere', ['enger, hinten', 'etwas offen'], lambda a: abs(0.37 + 0.63 * math.cos(a))),
            ('Keule', ['sehr eng', 'nach vorne'], lambda a: max(((1 + math.cos(a)) / 2) ** 6, 0.16 * ((1 - math.cos(a)) / 2) ** 3,
                                                               0.12 * abs(math.sin(2 * a)) ** 3)))
    b = head('Wie breit ein Mikrofon hört', 'Von oben gesehen. Das Mikrofon zeigt nach rechts →')
    for i, (name, sub, f) in enumerate(pats):
        cx, cy, R = 100 + i * 200, 180, 72
        b += (f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="none" stroke="{LINE}" stroke-dasharray="4 4"/>'
              f'<circle cx="{cx}" cy="{cy}" r="{R / 2}" fill="none" stroke="{LINE}" stroke-dasharray="4 4"/>'
              f'<line x1="{cx - R - 6}" y1="{cy}" x2="{cx + R + 6}" y2="{cy}" stroke="{LINE}"/>'
              f'<line x1="{cx}" y1="{cy - R - 6}" x2="{cx}" y2="{cy + R + 6}" stroke="{LINE}"/>')
        b += f'<path d="{polar(cx, cy, R, f)}" fill="{CYAN}" fill-opacity=".22" stroke="{CYAN}" stroke-width="2.5"/>'
        b += f'<rect x="{cx - 20}" y="{cy - 5}" width="30" height="10" rx="5" fill="#C9CED8"/>'
        b += t(cx, cy + R + 34, name, 19, TXT, 'bold', 'middle') + lines(cx, cy + R + 58, sub, 15, MUTED, anchor='middle')
    save('richtcharakteristik.svg', svg(340, b, 'Richtcharakteristik von Niere, Superniere und Keule'))


# ------------------------------------------------------------------------------------------- Pegel
def pegel():
    X0, X1 = 30, 570

    def xd(db):
        return X0 + (db + 60) / 60 * (X1 - X0)
    b = head('Pegel für Sprache', 'So soll die Anzeige aussehen, wenn jemand normal spricht.')
    y = 128
    b += f'<rect x="{X0}" y="{y}" width="{xd(-20) - X0:.1f}" height="38" fill="{BODY}"/>'
    b += f'<rect x="{xd(-20):.1f}" y="{y}" width="{xd(-6) - xd(-20):.1f}" height="38" fill="{CYAN}" fill-opacity=".85"/>'
    b += f'<rect x="{xd(-6):.1f}" y="{y}" width="{X1 - xd(-6):.1f}" height="38" fill="{AMBER}"/>'
    b += f'<rect x="{X1 - 4}" y="{y - 8}" width="8" height="54" rx="2" fill="{MAG}"/>'
    for db in (-60, -48, -36, -20, -12, -6, 0):
        b += (f'<line x1="{xd(db):.1f}" y1="{y + 38}" x2="{xd(db):.1f}" y2="{y + 46}" stroke="{MUTED}"/>'
              + t(round(xd(db), 1), y + 64, str(db).replace('-', '−'), 15, MUTED, anchor='middle'))
    for db in (-12, -6):
        x = xd(db)
        b += f'<path d="M{x - 9:.1f} {y - 16} L{x + 9:.1f} {y - 16} L{x:.1f} {y - 3} Z" fill="{TXT}"/>'
    b += t(round(xd(-12) + 10, 1), y - 24, 'Spitzen um −12', 16, TXT, 'bold', 'end')
    b += t(round(xd(-6) - 8, 1), y - 24, 'max. −6', 16, TXT, 'bold')
    legend = ((BODY, 'bis −20: zu leise, Rauschen kommt hoch'), (CYAN, '−20 bis −6: gut für Sprache'),
              (AMBER, '−6 bis 0: Reserve für Lautes'), (MAG, '0: Decke – alles darüber verzerrt'))
    for i, (col, text) in enumerate(legend):
        yy = 236 + i * 30
        b += f'<rect x="30" y="{yy - 14}" width="18" height="18" rx="3" fill="{col}"/>' + t(58, yy, text, 16, TXT)
    save('pegel.svg', svg(346, b, 'Pegelanzeige für Sprache: Spitzen um minus 12 dB, laut höchstens minus 6 dB'))


# ------------------------------------------------------------------------------------------- Angel
def angel():
    b = head('Angel: von vorne oben', 'knapp über der Oberkante des Bilds')
    b += f'<line x1="24" y1="440" x2="576" y2="440" stroke="{LINE}" stroke-width="2"/>'
    lx, ly = 466, 262                                   # Objektiv
    top, bot = (80, 150), (80, 380)
    b += f'<path d="M{lx} {ly} L{top[0]} {top[1]} L{bot[0]} {bot[1]} Z" fill="{CYAN}" fill-opacity=".06"/>'
    b += (f'<line x1="{lx}" y1="{ly}" x2="{top[0]}" y2="{top[1]}" stroke="{CYAN}" stroke-width="2" stroke-dasharray="7 5"/>'
          f'<line x1="{lx}" y1="{ly}" x2="{bot[0]}" y2="{bot[1]}" stroke="{CYAN}" stroke-width="2" stroke-dasharray="7 5"/>')
    slope = (top[1] - ly) / (top[0] - lx)
    ang = math.degrees(math.atan(slope))
    tx = 360
    b += t(tx, round(ly + (tx - lx) * slope - 8, 1), 'Oberkante Bild', 16, CYAN, 'bold', 'middle', f' transform="rotate({ang:.1f} {tx} {ly + (tx - lx) * slope:.1f})"')
    hx, hy = 170, 262
    b += f'<circle cx="{hx}" cy="{hy}" r="34" fill="{BODY}"/><path d="M{hx + 32} {hy - 8} L{hx + 44} {hy + 2} L{hx + 31} {hy + 8} Z" fill="{BODY}"/>'
    b += f'<path d="M{hx - 60} 440 L{hx - 54} 332 Q{hx - 50} 302 {hx} 300 Q{hx + 50} 302 {hx + 54} 332 L{hx + 60} 440 Z" fill="{BODY}"/>'
    b += (f'<rect x="{lx + 8}" y="{ly - 25}" width="84" height="50" rx="7" fill="{LINE}" stroke="{BODY}"/>'
          f'<circle cx="{lx}" cy="{ly}" r="15" fill="{DARK}" stroke="{STEEL}" stroke-width="3"/>'
          f'<line x1="{lx + 50}" y1="{ly + 25}" x2="{lx + 22}" y2="440" stroke="{STEEL}" stroke-width="3"/>'
          f'<line x1="{lx + 50}" y1="{ly + 25}" x2="{lx + 78}" y2="440" stroke="{STEEL}" stroke-width="3"/>')
    b += t(lx + 50, ly - 36, 'Kamera', 16, MUTED, anchor='middle')
    mouth = (hx + 30, hy + 14)
    mtop, mtip = (230, 120), (220, 168)                  # Mikrofon: oberes Ende, Spitze
    b += f'<line x1="590" y1="58" x2="{mtop[0] + 2}" y2="{mtop[1] - 2}" stroke="{STEEL}" stroke-width="6" stroke-linecap="round"/>'
    a = math.degrees(math.atan2(mtip[1] - mtop[1], mtip[0] - mtop[0]))
    b += mic((mtop[0] + mtip[0]) / 2, (mtop[1] + mtip[1]) / 2, a, 52, 16)
    b += f'<line x1="{mtip[0]}" y1="{mtip[1] + 4}" x2="{mouth[0]}" y2="{mouth[1]}" stroke="{AMBER}" stroke-width="2.5" stroke-dasharray="4 4"/>'
    b += t(224, 236, '30–60 cm', 18, AMBER, 'bold')
    b += lines(258, 150, ['zeigt auf den Mund,', 'bleibt knapp über', 'der Bildkante'], 16, TXT)
    save('angel.svg', svg(460, b, 'Tonangel von vorne oben, Mikrofon knapp über der Oberkante des Bilds, 30 bis 60 Zentimeter vom Mund'))


# ------------------------------------------------------------------------------------------- Lav
def lav():
    b = head('Lav: eine Handbreit unter dem Kinn')
    cx = 190
    b += f'<circle cx="{cx}" cy="116" r="40" fill="{BODY}"/><rect x="{cx - 14}" y="150" width="28" height="22" fill="{BODY}"/>'
    b += (f'<path d="M{cx - 140} 410 L{cx - 130} 232 Q{cx - 120} 184 {cx - 38} 170 L{cx} 204 L{cx + 38} 170 Q{cx + 120} 184 '
          f'{cx + 130} 232 L{cx + 140} 410 Z" fill="{LINE}" stroke="{BODY}" stroke-width="2"/>')
    b += f'<path d="M{cx - 38} 170 L{cx} 204 L{cx + 38} 170" fill="none" stroke="#4A5280" stroke-width="3"/>'
    b += lav_icon(cx - 6, 222) + f'<circle cx="{cx}" cy="231" r="19" fill="none" stroke="{CYAN}" stroke-width="2.5"/>'
    b += f'<path d="M{cx - 62} 156 L{cx - 72} 156 L{cx - 72} 230 L{cx - 62} 230" fill="none" stroke="{AMBER}" stroke-width="3"/>'
    b += lines(cx - 80, 188, ['eine', 'Hand-', 'breit'], 17, AMBER, 20, 'bold', 'end')
    b += f'<path d="M{cx} 242 C{cx + 6} 300 {cx + 54} 330 {cx + 84} 384" fill="none" stroke="{TXT}" stroke-width="2.5" stroke-dasharray="5 4"/>'
    b += f'<rect x="{cx + 74}" y="378" width="46" height="30" rx="5" fill="none" stroke="{TXT}" stroke-width="2" stroke-dasharray="4 3"/>'
    b += f'<line x1="{cx + 50}" y1="318" x2="{cx + 150}" y2="300" stroke="{MUTED}"/>' + lines(cx + 156, 296, ['Kabel innen,', 'mit Tape fixiert'], 16, TXT)
    b += f'<line x1="{cx + 122}" y1="392" x2="{cx + 150}" y2="384" stroke="{MUTED}"/>' + lines(cx + 156, 380, ['Sender hinten', 'am Gürtel'], 16, TXT)
    tips = ((CYAN, '✓', 'Baumwolle: leise'), (CYAN, '✓', 'Tape-Dreieck gegen Reibung'), (MAG, '✗', 'Kunstfaser, Daune: raschelt'),
            (MAG, '✗', 'Ketten, Ohrringe: klappern'), (MAG, '✗', 'Haare oder Bart am Mikro'))
    for i, (col, mark, text) in enumerate(tips):
        y = 448 + i * 42
        b += (f'<rect x="24" y="{y - 26}" width="552" height="36" rx="8" fill="{PANEL}"/>' + t(40, y - 2, mark, 19, col, 'bold')
              + t(68, y - 2, text, 17, TXT))
    save('lav.svg', svg(640, b, 'Ansteckmikrofon auf dem Brustbein, eine Handbreit unter dem Kinn, Kabel innen, Sender hinten am Gürtel'))


# ------------------------------------------------------------------------------------------- Setups
def setups():
    def panel(y, title, tag, text):
        return (f'<rect x="20" y="{y}" width="560" height="160" rx="12" fill="{PANEL}" stroke="{LINE}"/>'
                + t(38, y + 34, title, 19, TXT, 'bold') + t(38, y + 140, tag, 15, AMBER, 'bold') + lines(38, y + 66, text, 16, TXT))

    def waves(x, y):
        return ''.join(f'<path d="M{x + i * 10} {y - 8 - i * 4} q{7 + i * 2} {8 + i * 4} 0 {16 + i * 8}" fill="none" '
                       f'stroke="{CYAN}" stroke-width="2.5"/>' for i in range(3))
    b = head('Drei Setups, die funktionieren')
    y = 66
    b += panel(y, '1 · Nur Handy', 'günstig', ['Kabel-Lav mit TRRS-Stecker', 'App mit Pegel von Hand'])
    b += lav_icon(380, y + 40) + phone_icon(470, y + 30, TXT, 52, 100)
    b += f'<path d="M386 {y + 58} C390 {y + 140} 470 {y + 150} 496 {y + 122}" fill="none" stroke="{MUTED}" stroke-width="2.5"/>'
    y = 240
    b += panel(y, '2 · Kamera + Funk', 'Standard', ['Empfänger mit TRS an die Kamera', 'Interne Aufnahme im Sender an', 'Kamera-Automatik aus'])
    b += lav_icon(350, y + 34) + f'<line x1="356" y1="{y + 52}" x2="356" y2="{y + 72}" stroke="{MUTED}" stroke-width="2"/>'
    b += f'<rect x="341" y="{y + 72}" width="30" height="44" rx="5" fill="none" stroke="{TXT}" stroke-width="2.5"/>'
    b += waves(388, y + 92)
    b += f'<rect x="478" y="{y + 50}" width="28" height="22" rx="4" fill="none" stroke="{TXT}" stroke-width="2.5"/>' + camera_icon(464, y + 82, TXT)
    y = 414
    b += panel(y, '3 · Angel + Recorder', 'fast wie Profis', ['Richtmikro, XLR-Kabel, Recorder', 'Kopfhörer – jemand hört zu'])
    b += f'<line x1="560" y1="{y + 30}" x2="372" y2="{y + 52}" stroke="{STEEL}" stroke-width="5" stroke-linecap="round"/>'
    b += mic(362, y + 66, 70, 40, 13)
    b += (f'<rect x="452" y="{y + 84}" width="80" height="54" rx="6" fill="none" stroke="{TXT}" stroke-width="2.5"/>'
          f'<rect x="462" y="{y + 92}" width="36" height="22" rx="2" fill="{CYAN}" fill-opacity=".5"/>'
          f'<circle cx="514" cy="{y + 102}" r="6" fill="none" stroke="{TXT}" stroke-width="2"/>'
          f'<circle cx="514" cy="{y + 124}" r="6" fill="none" stroke="{TXT}" stroke-width="2"/>')
    b += f'<path d="M356 {y + 86} C352 {y + 140} 420 {y + 146} 452 {y + 118}" fill="none" stroke="{MUTED}" stroke-width="2.5"/>'
    b += (f'<path d="M468 {y + 72} a24 24 0 0 1 48 0" fill="none" stroke="{TXT}" stroke-width="3"/>'
          f'<rect x="462" y="{y + 66}" width="10" height="16" rx="3" fill="{TXT}"/><rect x="512" y="{y + 66}" width="10" height="16" rx="3" fill="{TXT}"/>')
    save('ton-setups.svg', svg(594, b, 'Drei Ton-Setups: Handy mit Kabel-Lav, Kamera mit Funkstrecke, Richtmikrofon an der Angel mit Recorder'))


# ------------------------------------------------------------------------------------------- App-Landkarte
def apps():
    boxes = (('Kamera', 'Bluetooth + WLAN', AMBER, (('Jede Marke:', 'eigene App (Tabelle unten)'),)),
             ('Gimbal (DJI RS)', 'Bluetooth', CYAN, (('DJI:', 'Ronin-App'),)),
             ('Funkstrecke', 'Bluetooth', CYAN, (('RØDE:', 'RØDE Central'), ('DJI Mic 2:', 'am Empfänger'))),
             ('Licht', 'Bluetooth', CYAN, (('Aputure, amaran:', 'Sidus Link'), ('Nanlite:', 'NANLINK'))))
    b = head('Welche App zu welchem Gerät')
    b += phone_icon(24, 70, TXT, 34, 60) + t(70, 106, 'dein Handy', 17, MUTED)
    y = 150
    mids = []
    for title, link, col, rows in boxes:
        h = 52 + len(rows) * 24
        b += f'<rect x="70" y="{y}" width="506" height="{h}" rx="12" fill="{PANEL}" stroke="{col}" stroke-width="1.5"/>'
        b += f'<text x="88" y="{y + 32}" font-size="19" font-weight="bold" fill="{col}">{esc(title)}<tspan font-size="15" font-weight="normal" fill="{MUTED}">  · {esc(link)}</tspan></text>'
        for i, (k, v) in enumerate(rows):
            b += (f'<text x="88" y="{y + 60 + i * 24}" font-size="16" fill="{TXT}"><tspan font-weight="bold">{esc(k)}</tspan>'
                  f'<tspan fill="{MUTED}"> {esc(v)}</tspan></text>')
        mids.append((y + 30, col))
        y += h + 14
    b += f'<line x1="41" y1="134" x2="41" y2="{mids[-1][0]}" stroke="{MUTED}" stroke-width="2"/>'
    for my, col in mids:
        b += f'<line x1="41" y1="{my}" x2="70" y2="{my}" stroke="{col}" stroke-width="2"/><circle cx="41" cy="{my}" r="4" fill="{col}"/>'
    save('app-landkarte.svg', svg(y + 6, b, 'Handy verbunden mit Kamera, Gimbal, Funkstrecke und Licht, jeweils mit der passenden App'))


# ------------------------------------------------------------------------------------------- WLAN-Dialog
def wlan():
    b = head('Kamera-WLAN: verbunden bleiben', 'Kamera-WLAN hat nie Internet. Das ist normal.')
    x0, y0, w, h = 120, 96, 250, 380
    b += f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" rx="30" fill="#0B0E22" stroke="{BODY}" stroke-width="3"/>'
    b += f'<rect x="{x0 + w / 2 - 50}" y="{y0 + 12}" width="100" height="10" rx="5" fill="#1B2048"/>'
    dx, dy, dw = x0 + 16, y0 + 90, w - 32
    b += f'<rect x="{dx}" y="{dy}" width="{dw}" height="214" rx="14" fill="{PANEL}" stroke="{LINE}"/>'
    b += t(dx + dw / 2, dy + 32, 'Kein Internetzugang', 17, TXT, 'bold', 'middle')
    b += lines(dx + dw / 2, dy + 60, ['Das WLAN „DIRECT-…“', 'der Kamera hat keine', 'Verbindung zum Internet.', 'Verbunden bleiben?'],
               15, MUTED, 20, anchor='middle')
    by = dy + 150
    b += f'<rect x="{dx + 12}" y="{by}" width="74" height="44" rx="9" fill="none" stroke="{LINE}"/>' + t(dx + 49, by + 28, 'Nein', 15, MUTED, anchor='middle')
    b += (f'<rect x="{dx + 96}" y="{by}" width="{dw - 108}" height="44" rx="9" fill="{CYAN}"/>'
          + t(dx + 96 + (dw - 108) / 2, by + 19, 'Verbunden', 14, BG, 'bold', 'middle') + t(dx + 96 + (dw - 108) / 2, by + 36, 'bleiben', 14, BG, 'bold', 'middle'))
    b += f'<rect x="{dx + 91}" y="{by - 5}" width="{dw - 98}" height="54" rx="12" fill="none" stroke="{AMBER}" stroke-width="3"/>'
    ax = x0 + w + 10
    b += f'<path d="M{ax + 30} {by + 22} L{ax - 2} {by + 22}" stroke="{AMBER}" stroke-width="3"/><path d="M{ax + 6} {by + 15} L{ax - 4} {by + 22} L{ax + 6} {by + 29}" fill="none" stroke="{AMBER}" stroke-width="3"/>'
    b += t(ax + 38, by + 8, 'Hier tippen.', 18, AMBER, 'bold') + lines(ax + 38, by + 32, ['Sonst springt das', 'Handy ins Mobilnetz,', 'und die Verbindung', 'reißt ab.'], 16, TXT)
    b += t(24, y0 + h + 30, 'Der genaue Wortlaut hängt vom Handy ab.', 15, MUTED)
    save('wlan-dialog.svg', svg(y0 + h + 48, b, 'Handy fragt, ob es mit dem WLAN der Kamera ohne Internet verbunden bleiben soll; Verbunden bleiben tippen'))


# ------------------------------------------------------------------------------------------- Handy: feste Werte
def handy_werte():
    b = head('Vier Werte festhalten', 'dann pumpt, springt und sucht nichts mehr')
    x0, y0, w, h = 60, 96, 480, 250                      # Handy quer
    b += f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" rx="34" fill="#0B0E22" stroke="{BODY}" stroke-width="3"/>'
    sx, sy, sw, sh = x0 + 26, y0 + 16, w - 52, h - 32
    b += f'<rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" rx="10" fill="#1B2048"/>'
    b += f'<rect x="{sx}" y="{sy}" width="120" height="{sh}" rx="10" fill="#F4A460" fill-opacity=".14"/>'   # Fensterlicht links
    b += f'<circle cx="{sx + 214}" cy="{sy + 92}" r="34" fill="{BODY}"/><path d="M{sx + 160} {sy + sh} Q{sx + 166} {sy + 134} {sx + 214} {sy + 130} Q{sx + 262} {sy + 134} {sx + 268} {sy + sh} Z" fill="{BODY}"/>'
    b += f'<rect x="{sx + 172}" y="{sy + 50}" width="84" height="84" fill="none" stroke="{AMBER}" stroke-width="2.5"/>'
    b += t(sx + 214, sy + 46, 'AE/AF fest', 14, AMBER, 'bold', 'middle')
    badges = ((sx + 10, sy + 12, '25 fps'), (sx + sw - 98, sy + 12, '1/50 s'), (sx + 10, sy + sh - 40, 'WB 5600 K'),
              (sx + sw - 98, sy + sh - 40, 'Fokus fest'))
    for bx, by, label in badges:
        b += f'<rect x="{bx}" y="{by}" width="88" height="28" rx="6" fill="{BG}" stroke="{CYAN}" stroke-width="1.5"/>' + t(bx + 44, by + 19, label, 14, CYAN, 'bold', 'middle')
    save('handy-feste-werte.svg', svg(370, b, 'Handy quer mit festen Werten: 25 fps, Verschlusszeit 1/50, Belichtung und Fokus fest, Weißabgleich fest'))


# ------------------------------------------------------------------------------------------- Verschlusszeit
def verschlusszeit():
    b = head('Verschlusszeit = Bewegungsunschärfe', 'derselbe geworfene Ball, drei Verschlusszeiten')
    rows = (('1/25 s', 'verschmiert', 150, 0.18, MAG), ('1/50 s', 'natürlich – so sieht Film aus', 70, 0.28, CYAN),
            ('1/500 s', 'scharf, aber ruckelt', 0, 0, AMBER))
    for i, (label, sub, blur, op, col) in enumerate(rows):
        y = 100 + i * 128
        b += f'<rect x="24" y="{y}" width="552" height="110" rx="12" fill="{PANEL}" stroke="{col if label == "1/50 s" else LINE}" stroke-width="{2 if label == "1/50 s" else 1}"/>'
        b += t(44, y + 34, label, 20, col, 'bold') + t(44, y + 62, sub, 16, TXT)
        cx = 470
        if blur:
            for k in range(14):
                f = k / 13
                b += f'<circle cx="{cx - blur * (1 - f):.1f}" cy="{y + 55}" r="22" fill="{TXT}" fill-opacity="{op * (0.25 + f):.2f}"/>'
        if label == '1/500 s':
            for k, dx in enumerate((-150, -75, 0)):
                b += f'<circle cx="{cx + dx}" cy="{y + 55}" r="22" fill="{TXT}" fill-opacity="{0.25 + k * 0.35:.2f}"/>'
            b += t(cx - 75, y + 100, 'Bild 1 · 2 · 3: springt', 13, MUTED, anchor='middle')
        else:
            b += f'<circle cx="{cx}" cy="{y + 55}" r="22" fill="{TXT}"/>'
    b += t(24, 498, 'Faustregel: Bildrate × 2 = Nenner. 25 fps → 1/50 s.', 17, TXT, 'bold')
    save('verschlusszeit.svg', svg(520, b, 'Geworfener Ball bei 1/25, 1/50 und 1/500 Sekunde: verschmiert, natürlich, ruckelig'))


# ------------------------------------------------------------------------------------------- Fensterlicht
def fensterlicht():
    def room(x, y, ok):
        out = f'<rect x="{x}" y="{y}" width="264" height="250" rx="10" fill="{PANEL}" stroke="{CYAN if ok else MAG}" stroke-width="2"/>'
        return out

    def person(cx, cy, facing):          # von oben: Kopf + Schultern, Nase zeigt in Blickrichtung
        a = math.radians(facing)
        nx, ny = cx + 22 * math.cos(a), cy + 22 * math.sin(a)
        sx, sy = 26 * math.cos(a + math.pi / 2), 26 * math.sin(a + math.pi / 2)
        return (f'<line x1="{cx - sx:.0f}" y1="{cy - sy:.0f}" x2="{cx + sx:.0f}" y2="{cy + sy:.0f}" stroke="{BODY}" stroke-width="18" stroke-linecap="round"/>'
                f'<circle cx="{cx}" cy="{cy}" r="15" fill="#5A6290"/><circle cx="{nx:.0f}" cy="{ny:.0f}" r="5" fill="#5A6290"/>')

    def cam(cx, cy, facing):
        return f'<g transform="rotate({facing} {cx} {cy})"><rect x="{cx - 16}" y="{cy - 11}" width="26" height="22" rx="3" fill="{TXT}"/><path d="M{cx + 10} {cy - 6} L{cx + 22} {cy - 12} L{cx + 22} {cy + 12} L{cx + 10} {cy + 6} Z" fill="{TXT}"/></g>'
    b = head('Das Fenster ist deine beste Lampe', 'Grundriss von oben')
    # gut
    x, y = 24, 96
    b += room(x, y, True) + f'<rect x="{x - 4}" y="{y + 40}" width="10" height="120" fill="{AMBER}"/>'
    for k in range(4):
        b += f'<line x1="{x + 10}" y1="{y + 56 + k * 28}" x2="{x + 70}" y2="{y + 70 + k * 28}" stroke="{AMBER}" stroke-width="2" opacity=".7"/>'
    b += person(x + 120, y + 96, 90) + cam(x + 130, y + 196, 270)     # Person schaut zur Kamera, Fenster links von ihr
    b += t(x + 16, y + 30, 'Fenster', 14, AMBER, 'bold') + t(x + 186, y + 202, 'Kamera', 14, TXT)
    b += t(x + 132, y + 286, '✓ Fenster seitlich', 18, CYAN, 'bold', 'middle') + t(x + 132, y + 308, 'Gesicht hell, mit Schatten', 15, TXT, anchor='middle')
    # schlecht
    x = 312
    b += room(x, y, False) + f'<rect x="{x - 4}" y="{y + 70}" width="10" height="120" fill="{AMBER}"/>'
    b += person(x + 64, y + 128, 0) + cam(x + 210, y + 128, 180)
    for k in range(4):
        b += f'<line x1="{x + 10}" y1="{y + 86 + k * 28}" x2="{x + 44}" y2="{y + 92 + k * 28}" stroke="{AMBER}" stroke-width="2" opacity=".7"/>'
    b += t(x + 16, y + 30, 'Fenster', 14, AMBER, 'bold') + t(x + 210, y + 176, 'Kamera', 14, TXT, anchor='middle')
    b += t(x + 132, y + 286, '✗ Fenster im Rücken', 18, MAG, 'bold', 'middle') + t(x + 132, y + 308, 'Gesicht wird dunkel', 15, TXT, anchor='middle')
    save('fensterlicht.svg', svg(440, b, 'Grundriss: Person seitlich zum Fenster ist gut, Fenster im Rücken macht das Gesicht dunkel'))


# ------------------------------------------------------------------------------------------- Ausleihe-Ablauf
def ausleihe():
    steps = (('Anfragen und klären', 'Was ist dabei? Kaution? Wann zurück?', TXT),
             ('Übergabe', 'zählen · Fotos (Zustandsbericht) · kurz testen', CYAN),
             ('Dreh', 'nicht weiterverleihen · Deckel drauf', TXT),
             ('Rückgabe', 'zählen · Fotos · beide bestätigen', CYAN),
             ('Bewerten', 'fair, für alle, die nach dir leihen', TXT))
    b = head('So läuft eine Ausleihe')
    x = 54
    b += f'<line x1="{x}" y1="110" x2="{x}" y2="{110 + 4 * 84}" stroke="{LINE}" stroke-width="4"/>'
    for i, (title, sub, col) in enumerate(steps):
        y = 110 + i * 84
        key = col == CYAN
        b += f'<circle cx="{x}" cy="{y}" r="20" fill="{CYAN if key else PANEL}" stroke="{CYAN}" stroke-width="2"/>' + t(x, y + 6, str(i + 1), 17, BG if key else CYAN, 'bold', 'middle')
        b += t(x + 38, y - 2, title, 19, CYAN if key else TXT, 'bold') + t(x + 38, y + 22, sub, 16, MUTED)
        if key:
            b += f'<rect x="{x + 340}" y="{y - 20}" width="164" height="32" rx="8" fill="{AMBER}" fill-opacity=".15" stroke="{AMBER}"/>' + t(x + 422, y + 1, 'mit Fotos', 15, AMBER, 'bold', 'middle')
    save('ausleihe-ablauf.svg', svg(110 + 4 * 84 + 50, b, 'Ablauf einer Ausleihe: anfragen, Übergabe mit Fotos, Dreh, Rückgabe mit Fotos, bewerten'))


# ------------------------------------------------------------------------------------------- Koffer-Check
def koffer():
    def icon(kind, cx, cy):
        s = f'stroke="{CYAN}" stroke-width="2.5" fill="none"'
        if kind == 'kamera':
            return camera_icon(cx - 28, cy - 16, CYAN)
        if kind == 'akku':
            return f'<rect x="{cx - 14}" y="{cy - 22}" width="28" height="44" rx="4" {s}/><rect x="{cx - 6}" y="{cy - 27}" width="12" height="5" fill="{CYAN}"/><path d="M{cx + 2} {cy - 10} L{cx - 6} {cy + 3} L{cx + 2} {cy + 3} L{cx - 3} {cy + 14}" {s}/>'
        if kind == 'lader':
            return f'<rect x="{cx - 22}" y="{cy - 14}" width="44" height="28" rx="5" {s}/><path d="M{cx + 22} {cy} C{cx + 36} {cy} {cx + 30} {cy + 22} {cx + 40} {cy + 22}" {s}/>'
        if kind == 'karte':
            return f'<path d="M{cx - 14} {cy - 20} L{cx + 8} {cy - 20} L{cx + 16} {cy - 12} L{cx + 16} {cy + 20} L{cx - 14} {cy + 20} Z" {s}/>' + ''.join(f'<line x1="{cx - 6 + k * 6}" y1="{cy - 16}" x2="{cx - 6 + k * 6}" y2="{cy - 8}" stroke="{CYAN}" stroke-width="2"/>' for k in range(3))
        if kind == 'kabel':
            return f'<path d="M{cx - 24} {cy + 10} C{cx - 24} {cy - 22} {cx} {cy - 22} {cx} {cy} C{cx} {cy + 22} {cx + 24} {cy + 22} {cx + 24} {cy - 10}" {s}/><rect x="{cx - 28}" y="{cy + 10}" width="8" height="10" fill="{CYAN}"/><rect x="{cx + 20}" y="{cy - 20}" width="8" height="10" fill="{CYAN}"/>'
        if kind == 'deckel':
            return f'<circle cx="{cx - 12}" cy="{cy}" r="16" {s}/><circle cx="{cx + 16}" cy="{cy}" r="12" {s}/><circle cx="{cx - 12}" cy="{cy}" r="7" {s}/>'
        if kind == 'gurt':
            return f'<path d="M{cx - 26} {cy - 14} Q{cx} {cy + 26} {cx + 26} {cy - 14}" stroke="{CYAN}" stroke-width="6" fill="none"/>'
        if kind == 'koffer':
            return f'<rect x="{cx - 26}" y="{cy - 14}" width="52" height="34" rx="5" {s}/><path d="M{cx - 9} {cy - 14} L{cx - 9} {cy - 22} L{cx + 9} {cy - 22} L{cx + 9} {cy - 14}" {s}/>'
        return ''
    items = (('kamera', 'Gerät', 'Seriennummer?'), ('akku', 'Akkus', 'wie viele, geladen?'), ('lader', 'Ladegerät', 'mit Kabel'),
             ('karte', 'Speicherkarte', 'leer?'), ('kabel', 'Kabel', 'TRS, USB, Strom'), ('deckel', 'Deckel', 'vorne + hinten'),
             ('gurt', 'Gurt, Platte', 'Stativplatte!'), ('koffer', 'Koffer', 'Polster komplett?'))
    b = head('Was in den Koffer gehört', 'Häkchen bei Übergabe und Rückgabe')
    for i, (kind, title, sub) in enumerate(items):
        col, row = i % 2, i // 2
        x, y = 24 + col * 282, 96 + row * 96
        b += f'<rect x="{x}" y="{y}" width="270" height="84" rx="10" fill="{PANEL}" stroke="{LINE}"/>'
        b += icon(kind, x + 46, y + 42) + t(x + 96, y + 38, title, 17, TXT, 'bold') + t(x + 96, y + 62, sub, 15, MUTED)
        b += f'<rect x="{x + 238}" y="{y + 28}" width="20" height="20" rx="4" fill="none" stroke="{MUTED}" stroke-width="2"/>'
    save('koffer-check.svg', svg(96 + 4 * 96 + 14, b, 'Checkliste Koffer: Gerät, Akkus, Ladegerät, Speicherkarte, Kabel, Deckel, Gurt und Platte, Koffer'))


# ------------------------------------------------------------------------------------------- Objektiv pruefen
def objektiv():
    b = head('Objektiv prüfen mit der Handy-Lampe', 'von hinten leuchten, von vorne hineinschauen')
    cy = 190
    b += f'<rect x="200" y="{cy - 62}" width="190" height="124" rx="14" fill="{LINE}" stroke="{BODY}" stroke-width="2"/>'
    for k in range(6):
        b += f'<line x1="{214 + k * 30}" y1="{cy - 62}" x2="{214 + k * 30}" y2="{cy + 62}" stroke="{BODY}" stroke-width="2"/>'
    b += f'<ellipse cx="200" cy="{cy}" rx="18" ry="60" fill="#9DB9D6" fill-opacity=".55" stroke="{TXT}" stroke-width="2"/>'
    b += f'<ellipse cx="390" cy="{cy}" rx="12" ry="44" fill="#9DB9D6" fill-opacity=".45" stroke="{TXT}" stroke-width="2"/>'
    b += phone_icon(470, cy - 40, TXT, 44, 80) + f'<circle cx="480" cy="{cy - 26}" r="5" fill="{AMBER}"/>'
    b += f'<path d="M466 {cy - 26} L396 {cy - 30} L396 {cy + 30} L466 {cy - 18} Z" fill="{AMBER}" fill-opacity=".25"/>'
    b += f'<path d="M184 {cy} L84 {cy}" stroke="{AMBER}" stroke-width="3" stroke-dasharray="6 5"/>'
    b += f'<path d="M40 {cy} Q64 {cy - 22} 88 {cy} Q64 {cy + 22} 40 {cy} Z" fill="none" stroke="{TXT}" stroke-width="2.5"/><circle cx="64" cy="{cy}" r="8" fill="{TXT}"/>'
    b += t(64, cy + 46, 'du', 15, MUTED, anchor='middle') + t(295, cy + 88, 'Objektiv', 15, MUTED, anchor='middle') + t(492, cy + 66, 'Lampe', 15, MUTED, anchor='middle')
    looks = (('Staub', 'normal', CYAN, 'dust'), ('Kratzer', 'notieren', AMBER, 'scratch'), ('Schleier', 'notieren', AMBER, 'haze'), ('Pilz', 'ansprechen', MAG, 'fungus'))
    for i, (name, verdict, col, kind) in enumerate(looks):
        x, y = 24 + i * 140, 312
        b += f'<rect x="{x}" y="{y}" width="128" height="166" rx="10" fill="{PANEL}" stroke="{LINE}"/>'
        cx, ccy = x + 64, y + 58
        b += f'<circle cx="{cx}" cy="{ccy}" r="40" fill="#9DB9D6" fill-opacity=".18" stroke="{TXT}" stroke-width="2"/>'
        if kind == 'dust':
            for dx, dy in ((-14, -10), (10, 6), (-4, 20), (18, -18)):
                b += f'<circle cx="{cx + dx}" cy="{ccy + dy}" r="2" fill="{TXT}"/>'
        elif kind == 'scratch':
            b += f'<path d="M{cx - 24} {ccy + 12} L{cx + 20} {ccy - 16}" stroke="{TXT}" stroke-width="2"/><path d="M{cx - 18} {ccy + 22} L{cx + 8} {ccy + 4}" stroke="{TXT}" stroke-width="1.5"/>'
        elif kind == 'haze':
            b += f'<circle cx="{cx}" cy="{ccy}" r="38" fill="{TXT}" fill-opacity=".35"/>'
        else:
            b += ''.join(f'<path d="M{cx} {ccy} q{8 * math.cos(a):.0f} {8 * math.sin(a):.0f} {26 * math.cos(a + .4):.0f} {26 * math.sin(a + .4):.0f}" stroke="{TXT}" stroke-width="1.5" fill="none"/>' for a in (0, 1.3, 2.6, 3.9, 5.2))
        b += t(cx, y + 128, name, 17, TXT, 'bold', 'middle') + t(cx, y + 150, verdict, 15, col, 'bold', 'middle')
    save('objektiv-pruefen.svg', svg(500, b, 'Objektiv mit der Handy-Lampe prüfen: Staub ist normal, Kratzer und Schleier notieren, Pilz ansprechen'))


# ------------------------------------------------------------------------------------------- Licht: Drei-Punkt
def lamp(cx, cy, angle, col, label_lines, lx, ly, anchor='middle', soft=False):
    """Lampe von oben: Gehaeuse + Lichtkegel in Richtung angle (Grad, 0 = rechts)."""
    a = math.radians(angle)
    out = ''
    spread = math.radians(24 if not soft else 34)
    length = 120
    p1 = (cx + length * math.cos(a - spread), cy + length * math.sin(a - spread))
    p2 = (cx + length * math.cos(a + spread), cy + length * math.sin(a + spread))
    out += (f'<path d="M{cx:.0f} {cy:.0f} L{p1[0]:.0f} {p1[1]:.0f} L{p2[0]:.0f} {p2[1]:.0f} Z" fill="{col}" '
            f'fill-opacity="{0.10 if soft else 0.18}"/>')
    out += (f'<g transform="rotate({angle:.0f} {cx} {cy})"><rect x="{cx - 18}" y="{cy - 14}" width="30" height="28" rx="4" '
            f'fill="{col}"/><rect x="{cx + 12}" y="{cy - 18}" width="8" height="36" rx="2" fill="{col}"/></g>')
    out += lines(lx, ly, label_lines[:1], 16, col, weight='bold', anchor=anchor) + lines(lx, ly + 20, label_lines[1:], 14, TXT, 18, anchor=anchor)
    return out


def licht_dreipunkt():
    b = head('Drei-Punkt-Licht', 'Grundriss von oben')
    px, py = 300, 250
    b += f'<line x1="{px - 26}" y1="{py}" x2="{px + 26}" y2="{py}" stroke="{BODY}" stroke-width="20" stroke-linecap="round"/>'
    b += f'<circle cx="{px}" cy="{py}" r="17" fill="#5A6290"/><circle cx="{px}" cy="{py + 21}" r="5" fill="#5A6290"/>'
    cam_x, cam_y = 300, 450
    b += (f'<g transform="rotate(-90 {cam_x} {cam_y})"><rect x="{cam_x - 18}" y="{cam_y - 13}" width="30" height="26" rx="3" fill="{TXT}"/>'
          f'<path d="M{cam_x + 12} {cam_y - 7} L{cam_x + 26} {cam_y - 14} L{cam_x + 26} {cam_y + 14} L{cam_x + 12} {cam_y + 7} Z" fill="{TXT}"/></g>')
    b += t(cam_x, cam_y + 46, 'Kamera', 15, MUTED, anchor='middle')
    b += lamp(150, 400, -45, AMBER, ['Führungslicht', 'hell, schräg vorne'], 120, 470)
    b += lamp(460, 410, -135, CYAN, ['Aufhellung', 'schwächer, oder', 'ein Reflektor'], 490, 470, soft=True)
    b += lamp(470, 120, 135, TXT, ['Spitzlicht', 'von hinten, trennt', 'vom Hintergrund'], 470, 66 + 0, anchor='middle')
    b += t(24, 106, 'hinten', 14, MUTED) + t(24, 430, 'vorne', 14, MUTED)
    save('licht-dreipunkt.svg', svg(560, b, 'Drei-Punkt-Licht von oben: Führungslicht schräg vorne, Aufhellung auf der Gegenseite, Spitzlicht von hinten'))


# ------------------------------------------------------------------------------------------- Licht: hart / weich
def licht_hart_weich():
    b = head('Hartes und weiches Licht', 'gleicher Ball, verschieden große Lichtquelle')
    for i, (title, sub, soft) in enumerate((('Kleine Quelle', 'scharfer Schatten', False), ('Große Quelle', 'weicher Schatten', True))):
        x0 = 24 + i * 282
        b += f'<rect x="{x0}" y="94" width="270" height="300" rx="12" fill="{PANEL}" stroke="{LINE}"/>'
        b += t(x0 + 135, 124, title, 18, AMBER if not soft else CYAN, 'bold', 'middle') + t(x0 + 135, 146, sub, 15, TXT, anchor='middle')
        bx, by = x0 + 150, 280
        if soft:
            b += f'<rect x="{x0 + 18}" y="168" width="22" height="120" rx="4" fill="{CYAN}" fill-opacity=".85"/>'
            for k in range(8):
                b += f'<ellipse cx="{bx + 62 + k * 2}" cy="{by + 46}" rx="{56 - k * 4}" ry="{13 - k}" fill="#000" fill-opacity="0.09"/>'
        else:
            b += f'<circle cx="{x0 + 36}" cy="200" r="9" fill="{AMBER}"/>'
            b += f'<ellipse cx="{bx + 64}" cy="{by + 46}" rx="50" ry="11" fill="#000" fill-opacity="0.55"/>'
        b += f'<line x1="{x0 + 16}" y1="{by + 46}" x2="{x0 + 254}" y2="{by + 46}" stroke="{LINE}" stroke-width="2"/>'
        b += f'<circle cx="{bx}" cy="{by}" r="40" fill="#5A6290"/>'
        shade = 'M' + f'{bx} {by - 40} A40 40 0 0 1 {bx} {by + 40} A{14 if not soft else 26} 40 0 0 0 {bx} {by - 40} Z'
        b += f'<path d="{shade}" fill="#000" fill-opacity="{0.45 if not soft else 0.22}"/>'
    save('licht-hart-weich.svg', svg(414, b, 'Kleine Lichtquelle wirft scharfe Schatten, große Lichtquelle weiche Schatten'))


# ------------------------------------------------------------------------------------------- Licht: Farbtemperatur
def licht_farbe():
    X0, X1, y = 30, 570, 130

    def xk(k):
        return X0 + (k - 1500) / (9000 - 1500) * (X1 - X0)
    b = head('Farbtemperatur in Kelvin', 'warm (niedrige Zahl) bis kühl (hohe Zahl)')
    b += ('<defs><linearGradient id="k" x1="0" x2="1"><stop offset="0" stop-color="#FF8A2A"/><stop offset=".3" stop-color="#FFC27A"/>'
          '<stop offset=".55" stop-color="#FFF4E8"/><stop offset=".75" stop-color="#DCE8FF"/><stop offset="1" stop-color="#8FB4FF"/></linearGradient></defs>')
    b += f'<rect x="{X0}" y="{y}" width="{X1 - X0}" height="34" rx="6" fill="url(#k)"/>'
    marks = ((1900, 'Kerze', 'up'), (2700, 'Glühbirne', 'down'), (3200, 'Kunstlicht', 'up'), (5600, 'Tageslicht', 'down'),
             (7000, 'Schatten,', 'up'))
    for k, label, pos in marks:
        x = round(xk(k), 1)
        if pos == 'up':
            b += f'<line x1="{x}" y1="{y - 6}" x2="{x}" y2="{y}" stroke="{TXT}" stroke-width="2"/>' + t(x, y - 30, f'{k} K', 15, TXT, 'bold', 'middle') + t(x, y - 12, label, 14, MUTED, anchor='middle')
        else:
            b += f'<line x1="{x}" y1="{y + 34}" x2="{x}" y2="{y + 40}" stroke="{TXT}" stroke-width="2"/>' + t(x, y + 58, f'{k} K', 15, TXT, 'bold', 'middle') + t(x, y + 76, label, 14, MUTED, anchor='middle')
    b += t(round(xk(7000), 1), y - 46, 'bewölkt', 14, MUTED, anchor='middle')
    save('licht-farbtemperatur.svg', svg(240, b, 'Farbtemperatur: Kerze 1900 K, Glühbirne 2700 K, Kunstlicht 3200 K, Tageslicht 5600 K, Schatten 7000 K'))


# ------------------------------------------------------------------------------------------- Drehplan: Minuten je Einstellung
def einstellung_minuten():
    parts = (('Kamera und Licht einrichten', 20, AMBER), ('Probe', 7, CYAN), ('Kontrolle', 3, MUTED), ('Takes', 10, MAG))
    b = head('Eine Einstellung, rund 40 Minuten', 'wofür die Zeit draufgeht')
    x, y, w = 24, 100, 552
    total = sum(p[1] for p in parts)
    for i, (label, mins, col) in enumerate(parts):
        width = w * mins / total
        b += f'<rect x="{x:.1f}" y="{y}" width="{width - 3:.1f}" height="44" rx="6" fill="{col}" fill-opacity=".85"/>'
        b += t(round(x + width / 2, 1), y + 28, f'{mins} Min.', 15, BG, 'bold', 'middle')
        b += f'<rect x="24" y="{176 + i * 32}" width="16" height="16" rx="3" fill="{col}"/>' + t(50, 189 + i * 32, label, 16, TXT)
        x += width
    save('einstellung-minuten.svg', svg(316, b, 'Eine Einstellung dauert rund 40 Minuten: 20 einrichten, 7 Probe, 3 Kontrolle, 10 Takes'))


# ------------------------------------------------------------------------------------------- Drehplan: Tag
def drehtag():
    blocks = (('08:00', 'Ankommen, Aufbau, Maske', 60, AMBER), ('09:00', 'Szene 4 – innen, 3 Einstellungen', 120, CYAN),
              ('11:00', 'Szene 7 – gleicher Ort, 2 Einstellungen', 90, CYAN), ('12:30', 'Mittag', 45, LINE),
              ('13:15', 'Ortswechsel', 60, AMBER), ('14:15', 'Szene 2 – draußen, 3 Einstellungen', 120, CYAN),
              ('16:15', 'Puffer', 45, MAG), ('17:00', 'Abbau, Daten sichern', 60, AMBER))
    b = head('Ein Drehtag, 8 bis 18 Uhr', 'Beispiel für ein kleines Team')
    y = 92
    scale = 0.62
    for time, label, mins, col in blocks:
        h = max(26, mins * scale)
        filled = col != MAG
        b += (f'<rect x="96" y="{y:.0f}" width="480" height="{h - 4:.0f}" rx="6" fill="{col}" fill-opacity="{0.8 if filled else 0}" '
              f'stroke="{col}" stroke-width="{0 if filled else 2}" stroke-dasharray="{"" if filled else "6 4"}"/>')
        b += t(24, round(y + 18), time, 15, MUTED)
        b += t(110, round(y + 19), label, 15, BG if filled and col != LINE else TXT, 'bold')
        b += t(566, round(y + 19), f'{mins} Min.', 13, BG if filled and col != LINE else TXT, anchor='end')
        y += h
    b += t(24, round(y + 22), '18:00', 15, MUTED)
    legend = ((CYAN, 'drehen'), (AMBER, 'Aufbau, Umzug'), (LINE, 'Pause'), (MAG, 'Puffer'))
    for i, (col, label) in enumerate(legend):
        lx = 96 + i * 122
        b += f'<rect x="{lx}" y="{round(y + 40)}" width="14" height="14" rx="3" fill="{col}"/>' + t(lx + 20, round(y + 52), label, 14, TXT)
    save('drehtag-ablauf.svg', svg(round(y + 72), b, 'Beispiel-Drehtag: Aufbau, zwei Szenen am ersten Ort, Mittag, Ortswechsel, Szene draußen, Puffer, Abbau'))


if __name__ == '__main__':
    for fn in (trs, abstand, richt, pegel, angel, lav, setups, apps, wlan, handy_werte, verschlusszeit, fensterlicht,
               ausleihe, koffer, objektiv, licht_dreipunkt, licht_hart_weich, licht_farbe, einstellung_minuten, drehtag):
        fn()
    print('Zeichnungen erzeugt in', OUT)
