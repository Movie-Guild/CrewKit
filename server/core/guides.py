"""Ratgeber-Seiten /ratgeber und /ratgeber/<thema> (2026-10-28, CREWKIT_PROJEKTAUFBAU.md 28.25).

Texte liegen als Markdown in server/content/ratgeber/NN_<thema>.md, Zeichnungen als SVG in .../bilder/.
Plan und Stil-Regeln: Doku-Repo ratgeber/00_Plan_und_Stil.md. Gerendert wird hier mit einem kleinen
eigenen Umsetzer (keine neue Abhaengigkeit), alles wird maskiert.

Kopf jeder Datei:
    ---
    titel: ...
    beschreibung: ...       (Google-Beschreibung, max. ~155 Zeichen)
    stufe: 1|2|3            (Lernweg; auch Start-Niveau des Schalters)
    stand: 2026-10-28
    freigegeben: nein|ja    (nur "ja": in Liste, Sitemap und Suchindex; sonst noindex + Hinweis "Entwurf")
    geprueft_von: ...       (optional, echte Person mit Einverstaendnis)
    ---

Niveau-Schalter (Wunsch Gruender 28.10.): Bloecke zwischen ":::stufe 1-2" und ":::" sieht nur, wer
Einsteiger oder Fortgeschritten gewaehlt hat; erlaubt sind 1, 2, 3, 1-2, 2-3. Der Schalter ist reines
CSS (Radio-Knoepfe), die Seiten haben kein JavaScript (CSP default-src 'none'). Alle Stufen stehen im HTML
-- Menschen und Suchmaschinen bekommen dasselbe.
"""
import os
import re
from functools import lru_cache
from html import escape

from core.design import bild_version

CONTENT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'content', 'ratgeber')
IMAGE_DIR = os.path.join(CONTENT_DIR, 'bilder')
IMAGE_RE = re.compile(r'^[a-z0-9_-]{1,60}\.svg$')
LEVELS = {1: 'Einsteiger', 2: 'Fortgeschritten', 3: 'Profi'}
LEVEL_HINTS = {1: 'Mit Erklärungen zu den Begriffen. Mehr Tiefe kannst du an jeder Stelle mit ＋ dazuholen.',
               2: 'Weniger Grundlagen, mehr Zusammenhänge und Feineinstellungen.',
               3: 'Fachbegriffe und die Arbeitsweise größerer Teams. Grundlagen mit ＋ einblenden.'}
_LEVEL_TAG = {'1': 'Für Einsteiger', '1-2': 'Zum Verstehen', '2-3': 'Mehr Tiefe', '2': 'Fortgeschritten',
              '3': 'Profi-Wissen'}
_FILE_RE = re.compile(r'^(\d{2})_([a-z0-9-]+)\.md$')


# ---------------------------------------------------------------------------------------------
# Laden
# ---------------------------------------------------------------------------------------------

def _mtime_key():
    try:
        return tuple(sorted((f, os.path.getmtime(os.path.join(CONTENT_DIR, f))) for f in os.listdir(CONTENT_DIR)))
    except OSError:
        return ()


@lru_cache(maxsize=4)
def _load(_key):
    guides = []
    for name in sorted(os.listdir(CONTENT_DIR)) if os.path.isdir(CONTENT_DIR) else []:
        m = _FILE_RE.match(name)
        if not m:
            continue
        with open(os.path.join(CONTENT_DIR, name), encoding='utf-8') as fh:
            meta, text = _front_matter(fh.read())
        guides.append({'nr': int(m.group(1)), 'slug': m.group(2), 'title': meta.get('titel', m.group(2)),
                       'description': meta.get('beschreibung', ''), 'level': int(meta.get('stufe', '1') or 1),
                       'stand': meta.get('stand', ''), 'released': meta.get('freigegeben', 'nein') == 'ja',
                       'reviewed_by': meta.get('geprueft_von', ''), 'text': text,
                       # Kategorien der Stadt-Seiten (core/seo_pages.CATEGORIES) -> Links in beide Richtungen
                       'leihen': [c.strip() for c in meta.get('leihen', '').split(',') if c.strip()],
                       # Karte in Listen (2026-10-29, Gruender: "Vorschaubild, kleiner Text, alles klickbar")
                       'short_title': meta.get('kurztitel') or meta.get('titel', m.group(2)),
                       'teaser': meta.get('teaser', ''), 'image': meta.get('bild', ''),
                       # "Kurz gesagt"-Kasten oben: wer nur die Antwort will, liest nur den (Punkte mit | getrennt)
                       'summary': [x.strip() for x in meta.get('kurz', '').split('|') if x.strip()]})
    return guides


def all_guides():
    return _load(_mtime_key())


def released():
    return [g for g in all_guides() if g['released']]


def for_category(cat_slug):
    """Freigegebene Ratgeber zu einer Kategorie der Stadt-Seiten (nur freigegebene: indexierte Seiten verlinken keine Entwuerfe)."""
    return [g for g in released() if cat_slug in g['leihen']]


def _leihen_html(guide):
    """Interne Links auf die Stadt-Seiten der passenden Kategorien (Google findet Seiten ueber Links, Lesende das Passende)."""
    from core.seo_pages import CATEGORIES, CITIES
    rows = []
    for cat in guide['leihen']:
        if cat not in CATEGORIES:
            continue
        links = ' · '.join(f'<a href="/leihen/{c}/{cat}">{escape(v["name"])}</a>' for c, v in CITIES.items())
        rows.append(f'<li>{escape(CATEGORIES[cat]["h1"])}<small>{links}</small></li>')
    return f'<h2>Passend dazu leihen</h2><ul class="grid">{"".join(rows)}</ul>' if rows else ''


def find(slug):
    return next((g for g in all_guides() if g['slug'] == slug), None)


def _front_matter(raw):
    meta = {}
    if raw.startswith('---\n'):
        head, _, raw = raw[4:].partition('\n---\n')
        for line in head.splitlines():
            key, sep, value = line.partition(':')
            if sep:
                meta[key.strip()] = value.strip()
    return meta, raw


# ---------------------------------------------------------------------------------------------
# Markdown (Teilmenge): # ## ###, Absaetze, - Listen, 1. Listen, - [ ] Checklisten, | Tabellen |,
# ![Alt](bilder/x.svg "Unterschrift"), **fett**, *kursiv*, `code`, [Link](url), ---, :::stufe ... :::
# ---------------------------------------------------------------------------------------------

def _inline(text):
    out, pos = [], 0
    pattern = re.compile(r'\*\*(.+?)\*\*|\*(.+?)\*|`([^`]+)`|\[([^\]]+)\]\(([^)\s]+)\)')
    for m in pattern.finditer(text):
        out.append(escape(text[pos:m.start()]))
        if m.group(1) is not None:
            out.append(f'<strong>{_inline(m.group(1))}</strong>')
        elif m.group(2) is not None:
            out.append(f'<em>{_inline(m.group(2))}</em>')
        elif m.group(3) is not None:
            out.append(f'<code>{escape(m.group(3))}</code>')
        else:
            url = m.group(5)
            if url.startswith(('https://', 'http://')):
                out.append(f'<a href="{escape(url)}" rel="nofollow noopener">{_inline(m.group(4))}</a>')
            elif url.startswith('/'):
                out.append(f'<a href="{escape(url)}">{_inline(m.group(4))}</a>')
            else:
                out.append(escape(m.group(0)))
        pos = m.end()
    out.append(escape(text[pos:]))
    return ''.join(out)


_IMG_LINE = re.compile(r'^!\[([^\]]*)\]\(bilder/([a-z0-9_-]+\.svg)(?:\s+"([^"]*)")?\)$')


def _table(rows):
    cells = [[c.strip() for c in r.strip().strip('|').split('|')] for r in rows]
    head, body = cells[0], [r for r in cells[2:]]
    th = ''.join(f'<th>{_inline(c)}</th>' for c in head)
    trs = ''.join('<tr>' + ''.join(f'<td>{_inline(c)}</td>' for c in r) + '</tr>' for r in body)
    return f'<div class="tbl"><table><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table></div>'


_UMLAUTE = str.maketrans({'ä': 'ae', 'ö': 'oe', 'ü': 'ue', 'ß': 'ss', 'Ä': 'ae', 'Ö': 'oe', 'Ü': 'ue'})


def _anchor(text, used):
    base = re.sub(r'[^a-z0-9]+', '-', re.sub(r'[*`]', '', text).translate(_UMLAUTE).lower()).strip('-')[:50] or 'abschnitt'
    slug, n = base, 2
    while slug in used:
        slug, n = f'{base}-{n}', n + 1
    used.add(slug)
    return slug


def render_markdown(text, toc=None):
    """HTML ohne die erste H1 (die setzt die Seite selbst). toc: Liste, in die (Sprungmarke, Titel) jeder h2 ausserhalb
    der Stufen-Bloecke kommt (Inhaltsverzeichnis „Auf dieser Seite“)."""
    lines = text.split('\n')
    html, para, i = [], [], 0
    used, depth = set(), 0

    def flush():
        if para:
            html.append(f'<p>{_inline(" ".join(para))}</p>')
            para.clear()

    while i < len(lines):
        line = lines[i].rstrip()
        stripped = line.strip()
        if not stripped:
            flush(); i += 1; continue
        m = re.match(r'^:::\s*stufe\s+([123](?:-[123])?)$', stripped)
        if m:
            flush()
            spec = m.group(1)
            lo, _, hi = spec.partition('-')
            levels = range(int(lo), int(hi or lo) + 1)
            classes = ' '.join(f'l{n}' for n in levels)
            tag = _LEVEL_TAG.get(spec, '')
            # Platzhalter fuer die anderen Stufen (Gruender 28.10.: "ich finde nur die Basic-Version"): zeigt an der Stelle,
            # dass hier mehr steht; Antippen schaltet auf die naechste passende Stufe um.
            for cur in LEVELS:
                if cur not in levels:
                    target = min(levels, key=lambda n: (abs(n - cur), n))
                    html.append(f'<label class="lvh c{cur}" for="n{target}">＋ {escape(tag)} anzeigen '
                                f'<small>(auf „{escape(LEVELS[target])}“ umschalten)</small></label>')
            html.append(f'<div class="lv {classes}"><span class="tag">{escape(tag)}</span>')
            depth += 1
            i += 1; continue
        if stripped == ':::':
            flush(); html.append('</div>'); depth = max(0, depth - 1); i += 1; continue
        if stripped.startswith('# '):
            flush(); i += 1; continue
        if stripped.startswith('### '):
            flush(); html.append(f'<h3>{_inline(stripped[4:])}</h3>'); i += 1; continue
        if stripped.startswith('## '):
            flush()
            title = stripped[3:]
            anchor = _anchor(title, used)
            html.append(f'<h2 id="{anchor}">{_inline(title)}</h2>')
            if toc is not None and depth == 0:
                toc.append((anchor, re.sub(r'[*`]', '', title)))
            i += 1; continue
        if stripped == '---':
            flush(); html.append('<hr>'); i += 1; continue
        m = _IMG_LINE.match(stripped)
        if m:
            flush()
            cap = f'<figcaption>{_inline(m.group(3))}</figcaption>' if m.group(3) else ''
            # Antippen oeffnet die Zeichnung allein (am Handy dann mit zwei Fingern vergroessern)
            path = image_path(m.group(2))
            # ?v= Aenderungszeit: geaenderte Zeichnung kommt sofort an (Bilder werden 1 Tag zwischengespeichert)
            src = f'/ratgeber/bilder/{m.group(2)}' + (f'?v={bild_version(path)}' if path else '')
            html.append(f'<figure><a href="{src}"><img src="{src}" alt="{escape(m.group(1))}" width="600" '
                        f'loading="lazy"></a>{cap}</figure>')
            i += 1; continue
        if stripped.startswith('|'):
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith('|'):
                rows.append(lines[i]); i += 1
            html.append(_table(rows)); continue
        m = re.match(r'^(- \[ \] |- |\d+\. )', stripped)
        if m:
            flush()
            kind = 'check' if m.group(1) == '- [ ] ' else ('ol' if m.group(1)[0].isdigit() else 'ul')
            items = []
            while i < len(lines):
                cur = lines[i].rstrip()
                mm = re.match(r'^\s*(- \[ \] |- |\d+\. )(.*)$', cur)
                if mm and not cur.startswith('  '):
                    items.append(mm.group(2))
                elif cur.startswith('  ') and cur.strip() and items:
                    items[-1] += ' ' + cur.strip()   # Fortsetzungszeile
                else:
                    break
                i += 1
            lis = ''.join(f'<li>{_inline(t)}</li>' for t in items)
            html.append(f'<ol>{lis}</ol>' if kind == 'ol' else f'<ul class="check">{lis}</ul>' if kind == 'check'
                        else f'<ul>{lis}</ul>')
            continue
        para.append(stripped)
        i += 1
    flush()
    return '\n'.join(html)


# ---------------------------------------------------------------------------------------------
# Seiten
# ---------------------------------------------------------------------------------------------

def _switch(start):
    radios = ''.join(f'<input class="nv" type="radio" name="niveau" id="n{n}"{" checked" if n == start else ""}>'
                     for n in LEVELS)
    labels = ''.join(f'<label for="n{n}">{escape(name)}</label>' for n, name in LEVELS.items())
    hints = ''.join(f'<span class="d{n}">{escape(text)}</span>' for n, text in LEVEL_HINTS.items())
    return (radios + f'<div class="schalter" role="group" aria-label="Wie viel weißt du schon?">'
            f'<span aria-hidden="true">Wie viel weißt du schon?</span>{labels}<p class="nvd">{hints}</p></div>')


def _image_url(name):
    path = image_path(name)
    return f'/ratgeber/bilder/{name}?v={bild_version(path)}' if path else ''


def guide_cards(guides, show_level=True):
    """Karten mit Vorschaubild, kurzem Titel und kleinem Text; die ganze Karte ist der Link (2026-10-29)."""
    items = []
    for g in guides:
        img = _image_url(g['image']) if g['image'] else ''
        items.append(f'<li><a class="card" href="/ratgeber/{g["slug"]}">'
                     + (f'<img src="{img}" alt="" loading="lazy">' if img else '')
                     + f'<span class="ct">{escape(g["short_title"])}</span>'
                     + (f'<span class="cd">{escape(g["teaser"])}</span>' if g['teaser'] else '')
                     + (f'<span class="cl">{escape(LEVELS.get(g["level"], ""))}</span>' if show_level else '')
                     + '</a></li>')
    return f'<ul class="cards">{"".join(items)}</ul>'


def _reading_minutes(text):
    words = len(re.findall(r'\w+', re.sub(r'!\[[^\]]*\]\([^)]*\)', ' ', text)))
    return max(1, round(words / 200))


def render_guide(guide, level_param=None):
    from core.seo_pages import page
    start = {'einsteiger': 1, 'fortgeschritten': 2, 'profi': 3}.get(level_param or '', guide['level'])
    start = start if start in LEVELS else 1
    draft = ('' if guide['released'] else
             '<p class="count"><strong>Entwurf</strong> – noch nicht fachlich geprüft und nicht in Suchmaschinen.</p>')
    reviewed = f' · Fachlich geprüft von {escape(guide["reviewed_by"])}' if guide['reviewed_by'] else ''
    others = [g for g in (released() if guide['released'] else all_guides()) if g['slug'] != guide['slug']]
    toc = []
    text_html = render_markdown(guide['text'], toc)
    summary = ''
    if guide['summary']:
        summary = ('<aside class="kurz"><p class="box-title">Kurz gesagt</p><ul>'
                   + ''.join(f'<li>{_inline(x)}</li>' for x in guide['summary']) + '</ul></aside>')
    toc_html = ''
    if len(toc) >= 3:
        # Aufklappbar (ohne JavaScript): am Handy sonst ein ganzer Bildschirm Liste vor dem ersten Satz
        toc_html = (f'<details class="toc"><summary>Auf dieser Seite · {len(toc)} Abschnitte</summary>'
                    '<nav aria-label="Auf dieser Seite"><ol>'
                    + ''.join(f'<li><a href="#{a}">{escape(t)}</a></li>' for a, t in toc) + '</ol></nav></details>')
    body = (f'<h1>{escape(guide["title"])}</h1>{draft}'
            f'<p class="meta">{escape(LEVELS.get(guide["level"], ""))} · {_reading_minutes(guide["text"])} Min. Lesezeit'
            f' · Stand {escape(guide["stand"])}{reviewed}</p>'
            + summary + toc_html
            + _switch(start)
            + f'<div class="text">{text_html}</div>'
            + _leihen_html(guide)
            + (f'<h2>Weitere Ratgeber</h2>{guide_cards(others[:6])}' if others else '')
            + '<p><a class="btn" href="/equipment" rel="nofollow">Technik in deiner Nähe leihen</a>'
              '<a class="btn alt" href="/signup" rel="nofollow">Kostenlos mitmachen</a></p>')
    return page(f'{guide["title"]} – Ratgeber | CrewKit', guide['description'], f'/ratgeber/{guide["slug"]}',
                guide['released'], body, [('CrewKit', '/'), ('Ratgeber', '/ratgeber'), (guide['short_title'], None)])


def render_index():
    from core.seo_pages import page
    guides = released()
    if guides:
        groups = ''
        for n, name in LEVELS.items():
            group = [g for g in guides if g['level'] == n]
            if group:
                groups += f'<h2>{escape(name)}</h2>{guide_cards(group, show_level=False)}'
    else:
        groups = '<p class="count">Die ersten Ratgeber sind in Arbeit und erscheinen, sobald Leute mit Set-Erfahrung sie geprüft haben.</p>'
    body = ('<h1>Ratgeber: Filme machen mit wenig Budget</h1>'
            '<p class="lead">Ton, Licht, Kamera, Apps, Leihen, Team: Was du am Set wirklich brauchst – vom ersten '
            'Handy-Dreh bis zur Arbeitsweise größerer Teams. Jeder Text hat einen Schalter für dein Niveau.</p>'
            + groups)
    return page('Ratgeber für Filmnachwuchs: Ton, Licht, Kamera, Apps | CrewKit',
                'Praktische Ratgeber für Kurzfilm, Musikvideo und Abschlussprojekt: Ton, Licht, Kamera-Apps, '
                'Leihen ohne Ärger – vom Einstieg bis zur Profi-Arbeitsweise.',
                '/ratgeber', bool(guides), body, [('CrewKit', '/'), ('Ratgeber', None)])


def image_path(name):
    """Pfad zur SVG-Datei oder None (nur Namen aus [a-z0-9_-], kein Weg aus dem Ordner heraus)."""
    if not IMAGE_RE.match(name or ''):
        return None
    path = os.path.join(IMAGE_DIR, name)
    return path if os.path.isfile(path) else None
