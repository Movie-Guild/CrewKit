"""Design-Schalter fuer Seiten und Bilder, die der Server selbst ausliefert (28.11.2026).

Die App (React) waehlt ihr Design in client/src/design/standard.json; hier steht dieselbe Wahl fuer die Google-Seiten
(core/seo_pages.py: Staedte, Institutionen, Filme, Ratgeber) und die Ratgeber-Zeichnungen (content/ratgeber/bilder/*.svg).
Beide Werte muessen gleich sein -- seo_check prueft das.

'pixel'   = Design "Pixelkiste" (seit 27.11.2026): Neon-Farben werden beim Ausliefern auf die Pixel-Farben umgesetzt.
'klassik' = Neon-Design bis 11/2026 (Sicherung): alles wird unveraendert ausgeliefert.
Die Quelldateien (CSS in seo_pages.py, SVG-Zeichnungen) bleiben im alten Neon -- sie SIND die Sicherung.
Zum Ausprobieren ohne Code-Aenderung: Umgebungsvariable CREWKIT_DESIGN=klassik.
Plan: design/2026-11-27_Designsprache/META_PLAN.md (Doku-Ordner).
"""
import os
import re

DESIGNS = ('pixel', 'klassik')
DESIGN = os.environ.get('CREWKIT_DESIGN', 'pixel')
if DESIGN not in DESIGNS:
    DESIGN = 'pixel'

# Neon (klassik) -> Pixel. Grund und Flaechen, Linien, Text, Akzente; Farben gleicher Rolle bekommen denselben Pixel-Wert.
# Kontrast nachgerechnet (28.11.): Nebentext #B3ADA6 auf allen Flaechen >= 6,6:1, Blau >= 7,8:1, Gelb >= 10:1.
PIXEL_FARBEN = {
    # Grund und Flaechen (dunkel -> hell)
    '#0A0E27': '#15121F', '#0B0E22': '#0E0C16', '#0D1230': '#1B1729', '#10153A': '#1B1729',
    '#141834': '#221D33', '#161C44': '#221D33', '#1B2048': '#2A2440', '#1B1F33': '#2A2440', '#232A4D': '#2A2440',
    # Linien und Rahmen
    '#1D2450': '#3B3556', '#2A3158': '#3B3556', '#3A4270': '#4A4366', '#4A5280': '#5A5280', '#5A6290': '#6E668C',
    # Text
    '#E8E8E8': '#F1ECDF', '#EEF1F6': '#F1ECDF', '#C9CED8': '#D9D2C3', '#D3D8E1': '#D9D2C3',
    '#A3A9C0': '#B3ADA6', '#9AA0B8': '#B3ADA6', '#9DA4B4': '#ABA59E', '#8C93A3': '#9C968F',
    # Akzente
    '#00D9FF': '#7CC4FF', '#F4A460': '#F6D35B', '#F5A623': '#F6D35B', '#FF4D94': '#FF8A80', '#FF006E': '#FF8A80',
}
_MUSTER = re.compile('|'.join(re.escape(h) for h in PIXEL_FARBEN), re.IGNORECASE)


def farben(text):
    """Neon-Farben im Text (CSS, SVG) auf das aktuelle Design umsetzen; im Design 'klassik' unveraendert."""
    if DESIGN != 'pixel':
        return text
    return _MUSTER.sub(lambda m: PIXEL_FARBEN[m.group(0).upper()], text)


def bild_version(path):
    """?v= fuer Ratgeber-Bilder: Aenderungszeit + Design (nach dem Wechsel holt der Browser die Zeichnung neu)."""
    return f'{int(os.path.getmtime(path))}{"p" if DESIGN == "pixel" else ""}'
