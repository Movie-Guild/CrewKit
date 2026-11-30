"""Stadt-Seiten fuer Suchmaschinen (2026-10-14, CREWKIT_PROJEKTAUFBAU.md 19.5).

Ziel: Wer "Licht leihen Duesseldorf" sucht, findet CrewKit -- ohne dass Suchmaschinen oder KI-Firmen
Inhalte der Nutzer:innen bekommen. Darum enthalten diese Seiten NUR eigene Texte von CrewKit und eine
grobe ANZAHL der Angebote. Nie: Titel, Fotos, Namen, Adressen oder Beschreibungen aus Anzeigen.

Diebstahl-Schutz: kleine Zahlen verraten, wo teure Technik liegt ("1 Drohne in X"). Darum erst ab
MIN_SHOW Angeboten eine Angabe, und nur in groben Stufen. Seiten unter der Grenze sind `noindex`
und fehlen in der Sitemap.

Google/Bing: robots.txt erlaubt Googlebot/Bingbot/DuckDuckBot nur /leihen und /sitemap.xml.
`noarchive` = bei Bing nicht in Copilot-Antworten und nicht fuers KI-Training. KI-Funktionen von
Google schaltet die Search Console ab (Schalter seit 31.08.2026), Gemini-Training sperrt Google-Extended.
"""
from html import escape
from urllib.parse import quote
from core.design import DESIGN, farben

BASE_URL = 'https://example.org'
MIN_SHOW = 3   # ab so vielen Angeboten zeigt eine Seite eine Anzahl und darf in den Suchindex

CITIES = {
    'duesseldorf': {
        'name': 'Düsseldorf',
        'aliases': ('düsseldorf', 'duesseldorf', 'dusseldorf'),
        'plz': ((40210, 40629),),
        'intro': ('In Düsseldorf gibt es Medien-Studiengänge an der Robert Schumann Hochschule und der '
                  'Hochschule Düsseldorf, dazu Filmclubs, Medienzentren und eine freie Szene, die Kurzfilme '
                  'und Musikvideos dreht. CrewKit bringt diese Leute zusammen – mit Technik, Crew und Drehorten.'),
    },
    'koeln': {
        'name': 'Köln',
        'aliases': ('köln', 'koeln', 'koln', 'cologne'),
        'plz': ((50667, 50999), (51061, 51149)),
        'intro': ('Köln ist eine der großen Film- und Fernsehstädte Deutschlands, mit der Kunsthochschule für '
                  'Medien, der ifs internationale filmschule köln und vielen Produktionen. Auch abseits der '
                  'Hochschulen drehen viele ihre eigenen Projekte – und brauchen dafür Technik und Leute.'),
    },
}

# Reihenfolge = Reihenfolge auf den Seiten. 'types' = Werte im Feld Equipment.type (inkl. alter Namen).
CATEGORIES = {
    'kamera': {
        'name': 'Kamera', 'h1': 'Kamera leihen', 'listing_type': 'equipment', 'types': ('Kamera',),
        'app': ('/equipment', {'kategorie': 'Kamera'}),
        'text': ('Cinema-Kamera, spiegellose Systemkamera, Action-Cam oder Drohne: Bei CrewKit verleihen Leute '
                 'aus der Film-Community ihre Kameras an andere – für Kurzfilm, Musikvideo, Doku oder Abschlussprojekt.',
                 'Du siehst, wer in deiner Nähe welche Kamera hat, fragst für deine Drehtage an und klärst die '
                 'Übergabe im Chat. Wer eine Kamera besitzt und sie selten nutzt, hilft damit anderen beim ersten Film.'),
    },
    'objektiv': {
        'name': 'Objektive', 'h1': 'Objektive leihen', 'listing_type': 'equipment', 'types': ('Objektiv',),
        'app': ('/equipment', {'kategorie': 'Objektiv'}),
        'text': ('Festbrennweite, Zoom, Makro oder Vintage-Glas: Ein anderes Objektiv verändert den Look oft '
                 'mehr als eine neue Kamera. Leih es dir für deinen Dreh, statt es für ein Projekt zu kaufen.',
                 'Achte beim Anfragen auf das Bajonett (z. B. E-Mount, RF, EF, PL) und frag nach Adaptern. '
                 'Die verleihende Person kennt ihr Objektiv am besten – frag ruhig nach Tipps.'),
    },
    'licht': {
        'name': 'Licht', 'h1': 'Licht leihen', 'listing_type': 'equipment', 'types': ('Licht',),
        'app': ('/equipment', {'kategorie': 'Licht'}),
        'text': ('LED-Panels, Tubes, Dauerlicht, Softboxen, Flaggen und Diffusion: Gutes Licht macht den '
                 'Unterschied zwischen einem Handyvideo und einem Film. Viele haben Lampen, die die meiste Zeit '
                 'im Schrank liegen.',
                 'Für einen Drehtag reichen oft zwei, drei Lampen und etwas zum Formen des Lichts. Frag nach '
                 'Stativen und Akkus – viele verleihen Licht als komplettes Set.'),
    },
    'ton': {
        'name': 'Ton', 'h1': 'Ton-Equipment leihen', 'listing_type': 'equipment', 'types': ('Audio', 'Ton'),
        'app': ('/equipment', {'kategorie': 'Audio'}),
        'text': ('Richtmikrofon, Angel, Funkstrecke, Recorder, Kopfhörer: Schlechter Ton ruiniert jeden Film – '
                 'guter Ton fällt niemandem auf. Leih dir Ton-Equipment aus der Community.',
                 'Bei CrewKit findest du nicht nur Technik, sondern auch Leute: Wer Ton machen kann, zeigt das im '
                 'Profil. So kommt das Mikrofon oft gleich mit der Person, die es bedienen kann.'),
    },
    'grip': {
        'name': 'Stative, Slider & Gimbals', 'h1': 'Stative, Slider und Gimbals leihen', 'listing_type': 'equipment',
        'types': ('Grip', 'Stativ', 'Gimbal'),
        'app': ('/equipment', {'kategorie': 'Grip'}),
        'text': ('Stativ, Slider, Dolly, Gimbal oder Kran: Ruhige und geplante Bewegung gibt deinem Film '
                 'Qualität. Diese Teile braucht man selten – genau richtig zum Leihen.',
                 'Prüf vorher, ob Stativkopf und Platte zu deiner Kamera passen und wie schwer die Kamera mit '
                 'Zubehör ist. Bei der Übergabe haltet ihr den Zustand mit Fotos fest.'),
    },
    'kamerazubehoer': {
        'name': 'Kamera-Zubehör', 'h1': 'Kamera-Zubehör leihen', 'listing_type': 'equipment', 'types': ('Support',),
        'app': ('/equipment', {'kategorie': 'Support'}),
        'text': ('Rig und Cage, Follow Focus, Matte Box, Monitor oder Video-Funkstrecke: Das Zubehör macht '
                 'aus einer Kamera ein Werkzeug fürs Set. Gerade spezielle Teile lohnen sich selten zu kaufen.',
                 'Frag nach den passenden Anschlüssen und Akkus, damit am Drehtag alles zusammenpasst.'),
    },
    'kostuem': {
        'name': 'Kostüme', 'h1': 'Kostüme leihen', 'listing_type': 'equipment', 'types': ('Kostüm',),
        'app': ('/equipment', {'kategorie': 'Kostüm'}),
        'text': ('Uniform, historisches Kostüm, Kleid, Anzug, Schuhe oder Perücke: Kostüme erzählen eine '
                 'Geschichte, bevor jemand spricht. Für ein Projekt neu kaufen ist teuer und unnötig.',
                 'Klär Größen und Reinigung vor der Ausleihe. Viele Theater-, Film- und Cosplay-Leute verleihen '
                 'gern an andere Projekte.'),
    },
    'requisiten': {
        'name': 'Requisiten & Setdesign', 'h1': 'Requisiten und Setdesign leihen', 'listing_type': 'equipment',
        'types': ('Setdesign',),
        'app': ('/equipment', {'kategorie': 'Setdesign'}),
        'text': ('Möbel, Deko, Requisiten, Kulissen und Hintergründe: Das Szenenbild macht einen Raum zum '
                 'Drehort. Vieles davon steht bei jemandem im Keller und wartet auf den nächsten Film.',
                 'Plan den Transport mit ein – große Teile brauchen oft ein Auto und zwei Leute.'),
    },
    'drehorte': {
        'name': 'Drehorte', 'h1': 'Drehorte finden', 'listing_type': 'location', 'types': None,
        'app': ('/locations', {}),
        'text': ('Hinterhof, Industriehalle, Altbauwohnung, Café oder Wald: Bei CrewKit teilen Leute Orte, an '
                 'denen man drehen kann – private Orte und frei zugängliche Community-Drehorte.',
                 'Die genaue Adresse privater Orte siehst du erst nach einer Zusage. Für öffentliche Orte gilt: '
                 'Erkundige dich vorher, ob du eine Drehgenehmigung brauchst.'),
    },
    'studios': {
        'name': 'Studios', 'h1': 'Studios finden', 'listing_type': 'studio', 'types': None,
        'app': ('/equipment', {'art': 'studio'}),
        'text': ('Filmstudio, Tonstudio, Fotostudio oder Raum fürs Streaming: Manchmal braucht ein Projekt einen '
                 'Raum, den man stundenweise oder für einen Tag nutzen kann.',
                 'Frag nach Strom, Licht, Lautstärke und Zugang zu Ladezonen, bevor du einen Drehtag planst.'),
    },
}

FAQ = (
    ('Was kostet das?',
     'CrewKit ist in der Beta kostenlos. Ob und was eine Ausleihe kostet, legt die verleihende Person fest. '
     'Kostenloses Verleihen unter Leuten aus der Community ist ausdrücklich erwünscht.'),
    ('Wie läuft eine Ausleihe ab?',
     'Du fragst ein Angebot für deine Drehtage an. Nach der Zusage klärt ihr Ort und Uhrzeit im Chat. '
     'Bei Übergabe und Rückgabe haltet ihr den Zustand mit Fotos fest.'),
    ('Ist das sicher?',
     'Jede Übergabe wird mit Fotos dokumentiert, es gibt Bewertungen, und genaue Adressen siehst du erst nach '
     'einer Zusage. Eine Versicherung für Ausleihen gibt es noch nicht – sprecht den Wert vorher ab.'),
    ('Kann ich selbst etwas verleihen?',
     'Ja. Leg ein kostenloses Konto an und stell dein Equipment, Kostüme oder einen Drehort ein. '
     'Du entscheidest selbst, wem du etwas leihst.'),
    ('Was passiert mit meinen Daten?',
     'CrewKit läuft auf einem Server in Deutschland, ohne Werbe-Tracking. Inhalte der Nutzer:innen geben wir '
     'nicht an Suchmaschinen oder KI-Firmen weiter.'),
)


# ---------------------------------------------------------------------------------------------
# Zaehlen
# ---------------------------------------------------------------------------------------------

def city_of(city, postal_code):
    """Stadt-Kuerzel ('duesseldorf'/'koeln') aus Postleitzahl oder Ortsname, sonst None."""
    plz = (postal_code or '').strip()[:5]
    if plz.isascii() and plz.isdigit():   # F198: Hochzahlen ("²") sind isdigit, aber nicht int-faehig
        n = int(plz)
        for slug, c in CITIES.items():
            if any(lo <= n <= hi for lo, hi in c['plz']):
                return slug
    name = (city or '').strip().lower()
    for slug, c in CITIES.items():
        if name in c['aliases']:
            return slug
    return None


def category_of(listing_type, eq_type):
    lt = listing_type or 'equipment'
    for slug, cat in CATEGORIES.items():
        if cat['listing_type'] != lt:
            continue
        if cat['types'] is None or (eq_type or '') in cat['types']:
            return slug
    return None


def collect_counts():
    """{(stadt, kategorie): anzahl} -- nur aktive, oeffentliche ANGEBOTE (keine Gesuche, keine internen
    Institutions-Anzeigen). Liest nur die Felder, die zum Zaehlen noetig sind."""
    from models import Equipment
    rows = (Equipment.query
            .with_entities(Equipment.listing_type, Equipment.type, Equipment.city, Equipment.postal_code,
                           Equipment.org_visibility)
            .filter(Equipment.is_active.is_(True), Equipment.intent == 'offer')
            .all())
    counts = {}
    for listing_type, eq_type, city, postal_code, org_visibility in rows:
        if org_visibility == 'internal':
            continue
        c, k = city_of(city, postal_code), category_of(listing_type, eq_type)
        if c and k:
            counts[(c, k)] = counts.get((c, k), 0) + 1
    return counts


def amount_text(n):
    """Grobe Stufe statt genauer Zahl (Diebstahl-Schutz). None = unter MIN_SHOW."""
    if n < MIN_SHOW:
        return None
    for limit in (100, 50, 25, 10):
        if n > limit:
            return f'über {limit}'
    return 'mehrere'


def indexable_pages(counts):
    """Pfade fuer die Sitemap: Uebersicht, Staedte, Kategorien ab MIN_SHOW Angeboten."""
    paths = ['/leihen'] + [f'/leihen/{c}' for c in CITIES]
    paths += [f'/leihen/{c}/{k}' for c in CITIES for k in CATEGORIES if counts.get((c, k), 0) >= MIN_SHOW]
    return paths


# ---------------------------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------------------------

_CSS = """
:root{color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;background:#0A0E27;color:#E8E8E8;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;line-height:1.6}
a{color:#00D9FF}
header,main,footer{max-width:860px;margin:0 auto;padding:16px}
header{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;border-bottom:1px solid #1d2450}
.logo{font-weight:700;font-size:1.2rem;color:#E8E8E8;text-decoration:none}
.logo span{color:#00D9FF}
nav.cities a{margin-left:12px}
nav.cities a.app{background:#F5A623;color:#0A0E27;padding:3px 10px;border-radius:6px;text-decoration:none;font-weight:600}
.crumbs{font-size:.85rem;color:#9aa0b8}
.crumbs a{color:#9aa0b8}
h1{font-size:1.9rem;line-height:1.25;margin:.4em 0}
h2{font-size:1.25rem;margin-top:2em}
.lead{font-size:1.08rem}
.count{background:#141834;border:1px solid #1d2450;border-radius:10px;padding:12px 14px}
.btn{display:inline-block;background:#00D9FF;color:#0A0E27;font-weight:700;text-decoration:none;padding:10px 18px;border-radius:999px;margin:6px 8px 6px 0}
.btn.alt{background:transparent;color:#00D9FF;border:1px solid #00D9FF}
/* Karten (Ratgeber, 2026-10-29): ganze Karte ist der Link, kein Link-Blau */
ul.cards{list-style:none;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:12px}
a.card{display:flex;flex-direction:column;height:100%;background:#141834;border:1px solid #1d2450;border-radius:12px;overflow:hidden;color:#E8E8E8;text-decoration:none}
a.card:hover,a.card:focus-visible{border-color:#00D9FF}
a.card img{display:block;width:100%;aspect-ratio:16/9;object-fit:cover;object-position:top;background:#0D1230}
a.card .ct{display:block;font-weight:700;font-size:1.02rem;padding:10px 12px 0}
a.card .cd{display:block;font-size:.9rem;color:#9aa0b8;padding:4px 12px 12px}
a.card .cl{display:block;margin-top:auto;padding:0 12px 12px;font-size:.75rem;font-weight:700;color:#F4A460}
/* Ratgeber-Seite: Kurz-Kasten, Inhaltsverzeichnis, klarere Abschnitte */
.box-title{margin:0 0 6px;font-size:.78rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#9aa0b8}
.kurz{background:#10153a;border:1px solid #1d2450;border-left:4px solid #F4A460;border-radius:10px;padding:12px 16px;margin:14px 0}
.kurz ul{margin:0;padding-left:1.1em}
.kurz li{margin:4px 0}
.toc{margin:14px 0;background:#141834;border:1px solid #1d2450;border-radius:10px;padding:10px 14px}
.toc summary{cursor:pointer;font-weight:700;color:#E8E8E8}
.toc ol{margin:10px 0 2px;padding-left:1.3em;columns:2 220px;column-gap:24px}
.toc li{margin:3px 0;break-inside:avoid}
.toc a{color:#E8E8E8;text-decoration:none;border-bottom:1px solid #2A3158}
.toc a:hover{color:#00D9FF;border-bottom-color:#00D9FF}
.text h2{margin-top:2.2em;padding-top:1em;border-top:1px solid #1d2450;scroll-margin-top:12px}
.text h3{font-size:1.06rem;margin:1.6em 0 .4em}
.text p,.text li{max-width:68ch}
.text li{margin:4px 0}
ul.grid{list-style:none;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:10px}
ul.grid li{background:#141834;border:1px solid #1d2450;border-radius:10px;padding:10px 12px}
ul.grid small{display:block;color:#9aa0b8}
dt{font-weight:700;margin-top:1em}
dd{margin:0}
footer{font-size:.85rem;color:#9aa0b8;border-top:1px solid #1d2450;margin-top:32px}
footer a{color:#9aa0b8;margin-right:12px}
img.cover{display:block;max-width:100%;height:auto;border-radius:10px;margin:12px 0}
/* Institution (2026-10-29): Logo neben dem Namen */
.org-head{display:flex;align-items:center;gap:14px}
.org-head h1{margin:.4em 0}
img.logo{flex-shrink:0;width:72px;height:72px;border-radius:14px;object-fit:cover;background:#141834;border:1px solid #1d2450}
.pickup{background:#141834;border:1px solid #1d2450;border-radius:10px;padding:10px 14px}
/* Ratgeber (core/guides.py): Bilder, Tabellen, Kaesten, Niveau-Schalter ohne JavaScript */
figure{margin:20px 0;max-width:600px}
figure img{display:block;width:100%;height:auto;border-radius:10px}
figcaption{font-size:.9rem;color:#9aa0b8;margin-top:6px}
.tbl{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:.95rem}
th,td{border:1px solid #1d2450;padding:6px 8px;text-align:left;vertical-align:top}
th{background:#141834}
code{background:#141834;border-radius:4px;padding:1px 4px}
ul.check{list-style:none;padding-left:0}
ul.check li::before{content:"☐ ";color:#00D9FF}
.meta{font-size:.85rem;color:#9aa0b8}
.lv{border-left:3px solid #00D9FF;background:#10153a;padding:2px 14px;margin:14px 0;border-radius:0 8px 8px 0}
.lv.l3:not(.l1):not(.l2){border-left-color:#F4A460}
.lv>.tag{display:inline-block;font-size:.75rem;font-weight:700;letter-spacing:.03em;color:#9aa0b8;margin-top:8px}
/* fixed: Antippen eines Platzhalters weiter unten springt sonst zum (unsichtbaren) Knopf nach oben */
.nv{position:fixed;top:0;left:0;opacity:0;width:1px;height:1px;margin:0}
.nvd{flex-basis:100%;margin:2px 0 0;font-size:.85rem;color:#9aa0b8}
.nvd span{display:none}
#n1:checked~.schalter .d1,#n2:checked~.schalter .d2,#n3:checked~.schalter .d3{display:inline}
.lvh{display:none;cursor:pointer;color:#00D9FF;font-size:.92rem;border-left:3px dashed #2A3158;padding:4px 12px;margin:10px 0}
.lvh small{color:#9aa0b8}
.lvh:hover{border-left-color:#00D9FF}
#n1:checked~.text .lvh.c1,#n2:checked~.text .lvh.c2,#n3:checked~.text .lvh.c3{display:block}
.schalter{display:flex;flex-wrap:wrap;gap:6px;align-items:center;background:#141834;border:1px solid #1d2450;border-radius:12px;padding:8px 10px;margin:8px 0 16px}
.schalter span{font-size:.9rem;color:#9aa0b8;margin-right:4px}
.schalter label{cursor:pointer;padding:6px 12px;border-radius:999px;border:1px solid #1d2450;font-size:.95rem}
#n1:checked~.schalter label[for=n1],#n2:checked~.schalter label[for=n2],#n3:checked~.schalter label[for=n3]{background:#00D9FF;color:#0A0E27;font-weight:700}
#n1:focus-visible~.schalter label[for=n1],#n2:focus-visible~.schalter label[for=n2],#n3:focus-visible~.schalter label[for=n3]{outline:2px solid #F4A460;outline-offset:2px}
#n1:checked~.text .lv:not(.l1),#n2:checked~.text .lv:not(.l2),#n3:checked~.text .lv:not(.l3){display:none}
"""

# Design "Pixelkiste" (28.11.2026, core/design.py): Neon-Farben oben werden beim Start umgesetzt, dazu eckige Formen,
# Knoepfe mit Pixel-Kante, gelber Fokus und die Wortmarke wie in der App (Pixel-Kamera + eigene Pixel-Schrift).
# Im Design "klassik" bleibt _CSS unveraendert (= Sicherung).
_PIXEL_CSS = """
@font-face{font-family:'CrewKit Pixel';src:url('/fonts/crewkit-pixel.woff') format('woff');font-display:swap}
.logo{font-family:'CrewKit Pixel',ui-monospace,monospace;font-weight:400;font-size:24px;line-height:1.5;letter-spacing:0;color:#F6D35B;
-webkit-font-smoothing:none;display:inline-flex;align-items:center;gap:8px}
.logo span{color:inherit}
.logo::before{content:"";width:32px;height:32px;background:url('/CrewKitLogo.svg') center/32px 32px no-repeat;image-rendering:pixelated}
.count,a.card,.kurz,.toc,ul.grid li,.pickup,.schalter,.schalter label,img.logo,nav.cities a.app,code,.lv,.btn{border-radius:0}
.btn,nav.cities a.app{box-shadow:inset -3px -3px 0 rgb(0 0 0/.3),inset 3px 3px 0 rgb(255 255 255/.3)}
a:focus-visible,label:focus-visible,summary:focus-visible{outline:3px dashed #F6D35B;outline-offset:3px}
"""
SEITEN_CSS = farben(_CSS) + (_PIXEL_CSS if DESIGN == 'pixel' else '')


def _app_link(category, city_name=None):
    path, params = category['app']
    params = dict(params)
    if city_name:
        params['ort'] = city_name
    if not params:
        return path
    return path + '?' + '&'.join(f'{k}={quote(v)}' for k, v in params.items())


def page(title, description, canonical_path, index, body, crumbs):
    """Rahmen fuer alle Seiten ohne App (Stadt-Seiten, Ratgeber, freiwillige Seiten aus core/seo_public.py)."""
    from core.guides import released
    robots = 'index, follow, noarchive' if index else 'noindex, follow, noarchive'
    crumb_html = ' › '.join(f'<a href="{escape(href)}">{escape(label)}</a>' if href else escape(label)
                            for label, href in crumbs)
    city_links = ''.join(f'<a href="/leihen/{slug}">{escape(c["name"])}</a>' for slug, c in CITIES.items())
    if released():
        city_links += '<a href="/ratgeber">Ratgeber</a>'
    city_links += '<a class="app" href="/">Zur App</a>'   # 30.10.: vom Ratgeber/Stadt-Seiten klar zurueck auf die Startseite
    return f"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<meta name="description" content="{escape(description)}">
<meta name="robots" content="{robots}">
<link rel="canonical" href="{BASE_URL}{escape(canonical_path)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="CrewKit">
<meta property="og:locale" content="de_DE">
<meta property="og:title" content="{escape(title)}">
<meta property="og:description" content="{escape(description)}">
<meta property="og:url" content="{BASE_URL}{escape(canonical_path)}">
<meta property="og:image" content="{BASE_URL}/og-bild.png">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/favicon.ico">
<style>{SEITEN_CSS}</style>
</head>
<body>
<header>
<a class="logo" href="/">Crew<span>Kit</span></a>
<nav class="cities">{city_links}</nav>
</header>
<main>
<div class="crumbs">{crumb_html}</div>
{body}
</main>
<footer>
<p>CrewKit ist eine Plattform für Filmnachwuchs: Technik leihen, Crew finden, Projekte planen. Beta, ohne Werbe-Tracking.
Kein KI-Training mit Inhalten dieser Website (Nutzungsvorbehalt nach § 44b UrhG).</p>
<p><a href="/" rel="nofollow">Zur App</a><a href="/impressum" rel="nofollow">Impressum</a><a href="/datenschutz" rel="nofollow">Datenschutz</a></p>
</footer>
</body>
</html>"""


def _faq_html():
    items = ''.join(f'<dt>{escape(q)}</dt><dd>{escape(a)}</dd>' for q, a in FAQ)
    return f'<h2>Häufige Fragen</h2><dl>{items}</dl>'


def _guides_html(cat_slug=None):
    """Interne Links auf freigegebene Ratgeber (alle oder nur die zur Kategorie). Leer, solange keiner freigegeben ist."""
    from core.guides import for_category, released
    guides = for_category(cat_slug) if cat_slug else released()
    if not guides:
        return ''
    from core.guides import guide_cards
    return f'<h2>Ratgeber</h2>{guide_cards(guides[:6])}'


def _how_html():
    return ('<h2>So funktioniert es</h2><ol>'
            '<li>Kostenlos registrieren und Angebote in deiner Nähe ansehen.</li>'
            '<li>Für deine Drehtage anfragen – nach der Zusage im Chat Ort und Uhrzeit klären.</li>'
            '<li>Bei Übergabe und Rückgabe den Zustand mit Fotos festhalten. Danach bewertet ihr euch.</li>'
            '</ol>')


def _category_list(city_slug, counts):
    lis = []
    for slug, cat in CATEGORIES.items():
        n = counts.get((city_slug, slug), 0)
        amount = amount_text(n)
        label = f'{amount} Angebote' if amount else 'noch wenige Angebote'
        lis.append(f'<li><a href="/leihen/{city_slug}/{slug}">{escape(cat["name"])}</a><small>{escape(label)}</small></li>')
    return '<ul class="grid">' + ''.join(lis) + '</ul>'


def render_hub(counts, extra=''):
    cities = []
    for slug, c in CITIES.items():
        cities.append(f'<h2><a href="/leihen/{slug}">{escape(c["name"])}</a></h2>{_category_list(slug, counts)}')
    body = (f'<h1>Film-Equipment leihen in Düsseldorf und Köln</h1>'
            f'<p class="lead">Kamera, Licht, Ton, Kostüme oder Drehorte: Bei CrewKit leihen sich Leute aus der '
            f'Film-Community gegenseitig, was sie für ihre Projekte brauchen – und finden gleich die Crew dazu. '
            f'Für Schüler:innen, Studierende und alle, die Filme machen wollen, auch ohne großes Budget.</p>'
            f'<p><a class="btn" href="/equipment" rel="nofollow">Angebote ansehen</a>'
            f'<a class="btn alt" href="/signup" rel="nofollow">Kostenlos mitmachen</a></p>'
            + ''.join(cities) + extra + _guides_html() + _how_html() + _faq_html())
    return page('Film-Equipment leihen in Düsseldorf und Köln – CrewKit',
                 'Kamera, Licht, Ton, Kostüme und Drehorte von Leuten aus der Film-Community leihen – in '
                 'Düsseldorf und Köln. Für Filmnachwuchs, Studierende und Amateure.',
                 '/leihen', True, body, [('CrewKit', '/'), ('Technik leihen', None)])


def render_city(city_slug, counts):
    c = CITIES[city_slug]
    total = sum(n for (cs, _), n in counts.items() if cs == city_slug)
    amount = amount_text(total)
    count_line = (f'Zurzeit {amount} Angebote in {c["name"]}.' if amount
                  else f'CrewKit startet gerade in {c["name"]}. Stell dein Equipment ein und hilf beim Aufbau.')
    body = (f'<h1>Film-Equipment leihen in {escape(c["name"])}</h1>'
            f'<p class="lead">{escape(c["intro"])}</p>'
            f'<p class="count">{escape(count_line)}</p>'
            f'<p><a class="btn" href="/equipment?ort={quote(c["name"])}" rel="nofollow">Angebote in {escape(c["name"])} ansehen</a>'
            f'<a class="btn alt" href="/list_equipment" rel="nofollow">Selbst etwas verleihen</a></p>'
            f'<h2>Kategorien in {escape(c["name"])}</h2>{_category_list(city_slug, counts)}'
            + _guides_html() + _how_html() + _faq_html())
    return page(f'Film-Equipment leihen in {c["name"]} – Kamera, Licht, Ton | CrewKit',
                 f'Kamera, Licht, Ton, Kostüme und Drehorte in {c["name"]} von Leuten aus der Film-Community '
                 f'leihen. Kostenlos mitmachen, Crew finden, Projekte planen.',
                 f'/leihen/{city_slug}', True, body, [('CrewKit', '/'), (c['name'], None)])


def render_category(city_slug, cat_slug, counts):
    c, cat = CITIES[city_slug], CATEGORIES[cat_slug]
    n = counts.get((city_slug, cat_slug), 0)
    amount = amount_text(n)
    if amount:
        count_line = f'Zurzeit {amount} Angebote für {cat["name"]} in {c["name"]}.'
    else:
        count_line = (f'In {c["name"]} gibt es dafür noch wenige Angebote. Hast du etwas, das du verleihen '
                      f'kannst? Dann hilf mit, CrewKit in {c["name"]} aufzubauen.')
    text = ''.join(f'<p>{escape(p)}</p>' for p in cat['text'])
    others = ''.join(f'<li><a href="/leihen/{city_slug}/{k}">{escape(v["name"])}</a></li>'
                     for k, v in CATEGORIES.items() if k != cat_slug)
    other_cities = ''.join(f'<a href="/leihen/{k}/{cat_slug}">{escape(v["name"])}</a> '
                           for k, v in CITIES.items() if k != city_slug)
    h1 = f'{cat["h1"]} in {c["name"]}'
    body = (f'<h1>{escape(h1)}</h1>'
            f'<p class="lead">{escape(c["intro"])}</p>'
            f'<p class="count">{escape(count_line)}</p>'
            f'<p><a class="btn" href="{escape(_app_link(cat, c["name"]))}" rel="nofollow">Angebote ansehen</a>'
            f'<a class="btn alt" href="/list_equipment" rel="nofollow">Selbst etwas verleihen</a></p>'
            f'<h2>{escape(cat["name"])} aus der Community</h2>{text}'
            + _guides_html(cat_slug)
            + _how_html()
            + f'<h2>Mehr in {escape(c["name"])}</h2><ul class="grid">{others}</ul>'
            + f'<p>{escape(cat["name"])} in anderen Städten: {other_cities}</p>'
            + _faq_html())
    return page(f'{h1} – CrewKit',
                 f'{cat["h1"]} in {c["name"]}: von Leuten aus der Film-Community, für Kurzfilm, Musikvideo und '
                 f'Abschlussprojekt. Kostenlos mitmachen bei CrewKit.',
                 f'/leihen/{city_slug}/{cat_slug}', n >= MIN_SHOW, body,
                 [('CrewKit', '/'), (c['name'], f'/leihen/{city_slug}'), (cat['name'], None)])


def render_not_found():
    body = ('<h1>Seite nicht gefunden</h1><p>Diese Seite gibt es nicht. '
            '<a href="/leihen">Zur Übersicht</a></p>')
    return page('Seite nicht gefunden – CrewKit', 'Seite nicht gefunden.', '/leihen', False, body,
                 [('CrewKit', '/')])


def render_sitemap(counts, extra_paths=()):
    """extra_paths: Startseite, freigegebene Ratgeber, freiwillige Seiten (routes/seo.py)."""
    urls = ''.join(f'<url><loc>{BASE_URL}{p}</loc></url>' for p in [*indexable_pages(counts), *extra_paths])
    return ('<?xml version="1.0" encoding="UTF-8"?>'
            f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>')
