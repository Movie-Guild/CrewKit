#!/usr/bin/env python3
"""Suchmaschinen-Seiten (2026-10-28, CREWKIT_PROJEKTAUFBAU.md 28.25): freiwillige Seiten fuer Institutionen und Filme
(core/seo_public.py), Ratgeber mit Niveau-Schalter (core/guides.py), robots.txt nach Google-Regeln, Sitemap.

NUR LOKAL. Anna = Nutzerin 2, Lena = Nutzerin 6. Sichert die Datenbank vorher und stellt sie danach wieder her.
Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/seo_check.py
"""
import atexit
import os
import re
import sqlite3
import sys
import tempfile
from datetime import date, datetime, timezone

sys.path.insert(0, '.')
if os.environ.get('FLASK_ENV') == 'production' or not os.path.exists('instance/app.db'):
    sys.exit('Nur lokal im Ordner EquipMe/server/ ausfuehren.')
_backup = os.path.join(tempfile.mkdtemp(), 'app_backup.db')
with sqlite3.connect('instance/app.db') as _src, sqlite3.connect(_backup) as _bak:
    _src.backup(_bak)


def _restore():
    with sqlite3.connect(_backup) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)
    print('Lokale Datenbank wieder auf den Stand vor dem Test zurueckgesetzt.')


atexit.register(_restore)

from app import app  # noqa: E402
from config import db, limiter  # noqa: E402
from flask_jwt_extended import create_access_token, get_csrf_token  # noqa: E402
from models import Equipment, Organization, OrgMember, Project, ProjectMember, User  # noqa: E402

limiter.enabled = False
results = []


def check(label, cond, detail=''):
    cond = bool(cond)
    results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {str(detail)[:300]}'))


def client(kind=None, pid=None):
    c = app.test_client()
    h = {}
    if kind:
        with app.app_context():
            tok = create_access_token(identity={'id': pid, 'role': kind, 'is_super_admin': False},
                                      additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
            h = {'X-CSRF-TOKEN': get_csrf_token(tok)}
        c.set_cookie('access_token_cookie', tok)
    return c, h


anon, _ = client()
anna, ah = client('user', 2)
lena, lh = client('user', 6)

# ------------------------------------------------------------------------------------------------ robots.txt
print('\n== robots.txt nach Google-Regeln (laengste passende Regel gewinnt, $ = Ende) ==')


def google_allows(rules, path):
    best = None
    for kind, pat in rules:
        rx = '^' + re.escape(pat).replace(r'\*', '.*').replace(r'\$', '$')
        if re.match(rx, path) and (best is None or len(pat) > len(best[1]) or (len(pat) == len(best[1]) and kind == 'allow')):
            best = (kind, pat)
    return best is None or best[0] == 'allow'


def group_rules(text, agent):
    rules, active, collecting = [], False, False
    for line in text.splitlines():
        line = line.split('#')[0].strip()
        if not line:
            continue
        key, _, val = line.partition(':')
        key, val = key.strip().lower(), val.strip()
        if key == 'user-agent':
            if not collecting:
                active = False
            collecting = True
            active = active or val.lower() == agent.lower()
        else:
            collecting = False
            if active and key in ('allow', 'disallow'):
                rules.append((key, val))
    return rules


with open(os.path.join('..', 'client', 'public', 'robots.txt'), encoding='utf-8') as fh:
    robots = fh.read()
g = group_rules(robots, 'Googlebot')
ok_paths = ['/', '/static/js/main.abc.js', '/leihen/koeln', '/ratgeber/ton-zuerst', '/ratgeber/bilder/pegel.svg',
            '/institution/medienlabor', '/film/12-mein-film', '/sitemap.xml', '/og-bild.png']
no_paths = ['/?utm=x', '/equipment', '/equipment/5', '/user/profile/3', '/people', '/projects', '/project/12', '/org/medienlabor',
            '/institutionen', '/gedreht', '/api/equipment', '/uploads/equipment/x.webp', '/api/uploads/x.webp', '/dashboard']
check('Googlebot darf Startseite, App-Dateien, Stadt-Seiten, Ratgeber, freiwillige Seiten, Sitemap',
      all(google_allows(g, p) for p in ok_paths), [p for p in ok_paths if not google_allows(g, p)])
check('Googlebot darf KEINE Nutzer-Inhalte (Anzeigen, Profile, Projekte, App-Seiten, API, Bilder)',
      not any(google_allows(g, p) for p in no_paths), [p for p in no_paths if google_allows(g, p)])
check('Bingbot und DuckDuckBot haben dieselben Regeln', group_rules(robots, 'Bingbot') == g == group_rules(robots, 'DuckDuckBot'))
for bot in ('GPTBot', 'ClaudeBot', 'Google-Extended', 'CCBot', 'anthropic-ai', 'Applebot-Extended', 'Bytespider', 'meta-externalagent', 'MistralAI-Training'):
    rules = group_rules(robots, bot)
    if not (rules and not google_allows(rules, '/') and not google_allows(rules, '/ratgeber/ton-zuerst')):
        check(f'{bot} darf nichts', False, rules)
        break
else:
    check('KI-TRAINING-Crawler (GPTBot, ClaudeBot, anthropic-ai, Google-Extended, CCBot, Applebot-Extended, Bytespider, Meta, Mistral-Training) dürfen nichts', True)
RETRIEVAL = ('OAI-SearchBot', 'ChatGPT-User', 'Claude-SearchBot', 'Claude-User', 'PerplexityBot', 'Perplexity-User', 'DuckAssistBot', 'MistralAI-User')
check('KI-Suche/-Abruf (ChatGPT-Suche, Claude, Perplexity, DuckAssist, Mistral) haben in robots.txt genau die Regeln von Googlebot -- nie mehr',
      all(group_rules(robots, bot) == g for bot in RETRIEVAL), [b for b in RETRIEVAL if group_rules(robots, b) != g])
check('… und damit nie Anzeigen, Profile, Projekte, API, Bilder', not any(google_allows(group_rules(robots, b), p_) for b in RETRIEVAL for p_ in no_paths))
html = open(os.path.join('..', 'client', 'index.html'), encoding='utf-8').read()   # seit Vite (28.10.) nicht mehr in public/
check('index.html liegt NICHT in public/ (Vite kopiert public/ zuletzt und würde die gebaute Seite überschreiben)',
      not os.path.exists(os.path.join('..', 'client', 'public', 'index.html')))
check('index.html: kein noindex mehr im HTML (steht im nginx-Header für alle App-Seiten außer "/")',
      'name="robots"' not in html and 'name="googlebot"' not in html)
nginx = open(os.path.join('..', 'client', 'nginx.conf'), encoding='utf-8').read()
check('nginx: X-Robots-Tag noindex für App-Seiten, Startseite nur noarchive',
      'add_header X-Robots-Tag $ck_robots_tag;' in nginx and '"noindex, nofollow, noarchive"' in nginx)
m = re.search(r'map "\$uri\|\$request_uri" \$ck_robots_tag \{(.*?)\}', nginx, re.S)
rules = re.findall(r'"~(.*?)"\s+"(.*?)";', m.group(1)) if m else []


def robots_header(uri, request_uri):
    for rx, val in rules:
        if re.search(rx.replace('\\\\', '\\'), f'{uri}|{request_uri}'):
            return val
    return ''


check('nginx-Regel: "/" und "/?utm" -> noarchive; "/equipment" -> noindex; /leihen (Flask) -> kein Header',
      [robots_header('/index.html', '/'), robots_header('/index.html', '/?utm=x'), robots_header('/index.html', '/equipment/5'),
       robots_header('/leihen/koeln', '/leihen/koeln')] == ['noarchive', 'noarchive', 'noindex, nofollow, noarchive', ''],
      rules)

# nginx-Karten fuer KI-Bots nachrechnen (map: Text-Treffer zuerst, dann Regex in Reihenfolge, "default" zuletzt)
def nginx_map(name, key):
    block = re.search(r'map [^{]*\$' + name + r' \{(.*?)\n\}', nginx, re.S).group(1)
    default, entries = '', []
    for line in block.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        m_default = re.match(r'default\s+(\S+);', line)
        if m_default:
            default = m_default.group(1)
            continue
        m_entry = re.match(r'(?:"(.*)"|(\S+))\s+(.*?);\s*$', line)
        if m_entry:
            entries.append((m_entry.group(1) if m_entry.group(1) is not None else m_entry.group(2), m_entry.group(3).strip('"')))
    for pattern, value in entries:
        if not pattern.startswith('~') and pattern == key:
            return value
    for pattern, value in entries:
        if pattern.startswith('~'):
            flags = re.I if pattern.startswith('~*') else 0
            if re.search(pattern.lstrip('~*').lstrip('~') if pattern.startswith('~*') else pattern[1:], key, flags):
                return value
    return default


def ki_blocked(user_agent, uri):
    ua = nginx_map('ck_ai_ua', user_agent)
    exempt = nginx_map('ck_ai_exempt', uri)
    retrieval = nginx_map('ck_ai_retrieval', user_agent)
    public = nginx_map('ck_ai_public', f'{retrieval}:{uri}')
    return nginx_map('ck_block_ai', f'{ua}:{exempt}:{public}') == '1'


print('\n== nginx: KI-Bots (Training gesperrt, Suche/Abruf nur oeffentliche Seiten) ==')
public_ok = ['/', '/leihen/koeln', '/ratgeber/ton-zuerst', '/ratgeber/bilder/pegel.svg', '/institution/medienlabor', '/film/12-mein-film', '/sitemap.xml',
             '/static/js/main.abc.js', '/og-bild.png']
private_no = ['/equipment', '/equipment/5', '/api/equipment', '/api/users', '/people', '/projects', '/uploads/equipment/x.webp', '/api/uploads/x.webp',
              '/user/profile/3', '/index.html', '/api/../ratgeber/x', '/dashboard']
check('Training-Bots (GPTBot, ClaudeBot, anthropic-ai, CCBot, MistralAI-Training, meta-externalagent) bekommen 403, auch auf oeffentlichen Seiten',
      all(ki_blocked(ua, '/ratgeber/ton-zuerst') and ki_blocked(ua, '/') for ua in ('GPTBot/1.2', 'ClaudeBot/1.0', 'anthropic-ai', 'CCBot/2.0',
                                                                                    'MistralAI-Training', 'meta-externalagent/1.1')))
check('… nur robots.txt und /.well-known/ bleiben lesbar', not ki_blocked('GPTBot', '/robots.txt') and not ki_blocked('GPTBot', '/.well-known/tdmrep.json'))
ua_samples = {'OAI-SearchBot': 'Mozilla/5.0 (compatible; OAI-SearchBot/1.0; +https://openai.com/searchbot)',
              'ChatGPT-User': 'Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; ChatGPT-User/1.0',
              'Claude-SearchBot': 'Claude-SearchBot', 'Claude-User': 'Mozilla/5.0 (compatible; Claude-User/1.0)',
              'PerplexityBot': 'Mozilla/5.0 (compatible; PerplexityBot/1.0)', 'Perplexity-User': 'Perplexity-User/1.0',
              'DuckAssistBot': 'DuckAssistBot/1.2', 'MistralAI-User': 'MistralAI-User/1.0'}
check('Suche/Abruf-Bots duerfen alle oeffentlichen Seiten (wie Googlebot)', not [(b, p_) for b, ua in ua_samples.items() for p_ in public_ok if ki_blocked(ua, p_)],
      [(b, p_) for b, ua in ua_samples.items() for p_ in public_ok if ki_blocked(ua, p_)][:4])
check('… aber nichts anderes (Anzeigen, API, Bilder, Profile, Projekte, Pfad-Tricks) -> 403', all(ki_blocked(ua, p_) for ua in ua_samples.values() for p_ in private_no),
      [(b, p_) for b, ua in ua_samples.items() for p_ in private_no if not ki_blocked(ua, p_)][:4])
check('nginx und robots.txt sind gleich: was robots.txt einem Such-Bot verbietet, sperrt nginx auch',
      all(ki_blocked(ua_samples['OAI-SearchBot'], p_) == (not google_allows(group_rules(robots, 'OAI-SearchBot'), p_)) for p_ in public_ok + private_no if p_ != '/api/../ratgeber/x'))
check('Normale Browser und Suchmaschinen werden nie gesperrt (Chrome, Safari, Googlebot, Bingbot, WhatsApp)',
      not any(ki_blocked(ua, p_) for ua in ('Mozilla/5.0 (Windows NT 10.0) Chrome/130 Safari/537.36', 'Mozilla/5.0 (iPhone) Safari/604.1',
                                              'Mozilla/5.0 (compatible; Googlebot/2.1)', 'Mozilla/5.0 (compatible; bingbot/2.0)', 'WhatsApp/2.23')
              for p_ in public_ok + private_no))

# ------------------------------------------------------------------------------------------------ Institution
print('\n== Institution: freiwillig in Suchmaschinen ==')
with app.app_context():
    org = Organization(name='SEO Medienlabor Testhochschule', slug='seo-medienlabor', kind='hochschule', city='Köln',
                       description='Wir verleihen Kameras und Ton an Studierende.\nAnsprechperson: Anna Beispiel',
                       website='https://example.org', created_by_type='user', created_by_id=2, status='active')
    db.session.add(org)
    db.session.flush()
    db.session.add(OrgMember(org_id=org.id, person_type='user', person_id=2, role='owner', status='active'))
    db.session.add(OrgMember(org_id=org.id, person_type='user', person_id=6, role='member', status='active'))
    for i in range(4):
        db.session.add(Equipment(name=f'ORG-GERAET-GEHEIM {i}', type='Kamera', listing_type='equipment', city='Köln',
                                 postal_code='50667', intent='offer', is_active=True, owner_id=1, org_id=org.id))
    db.session.commit()
    org_id = org.id
r = anon.get('/institution/seo-medienlabor')
check('Standard aus: Seite gibt es nicht (404, noindex)', r.status_code == 404 and r.headers.get('X-Robots-Tag') == 'noindex', r.status_code)
r = lena.patch('/orgs/seo-medienlabor', json={'search_visible': True}, headers=lh)
check('Mitglied ohne Leitung darf nicht einschalten (403)', r.status_code == 403, r.status_code)
r = anna.patch('/orgs/seo-medienlabor', json={'search_visible': True}, headers=ah)
check('Leitung schaltet ein (200, Antwort zeigt search_visible)', r.status_code == 200 and (r.json or {}).get('privacy', {}).get('search_visible') is True,
      (r.status_code, (r.json or {}).get('privacy')))
r = anon.get('/institution/seo-medienlabor')
page = r.get_data(as_text=True)
check('Seite da: Name, Art, Stadt, grobe Anzahl, index', r.status_code == 200 and 'SEO Medienlabor Testhochschule' in page
      and 'Hochschule in Köln' in page and 'mehrere' in page and 'index, follow, noarchive' in page, r.status_code)
check('Keine Mitglieder-Namen, keine Anzeigen-Titel (nur die Beschreibung der Institution selbst)',
      'Lena' not in page and 'Testcrew' not in page and 'ORG-GERAET-GEHEIM' not in page)
check('Webseite mit rel="nofollow noopener"', 'href="https://example.org" rel="nofollow noopener"' in page)
sm = anon.get('/sitemap.xml').get_data(as_text=True)
check('In Sitemap und auf /leihen verlinkt', '/institution/seo-medienlabor</loc>' in sm and '/institution/seo-medienlabor' in anon.get('/leihen').get_data(as_text=True))
with app.app_context():
    Organization.query.get(org_id).status = 'suspended'
    db.session.commit()
check('Gesperrte Institution: sofort 404, nicht mehr in Sitemap', anon.get('/institution/seo-medienlabor').status_code == 404
      and '/institution/seo-medienlabor' not in anon.get('/sitemap.xml').get_data(as_text=True))
with app.app_context():
    Organization.query.get(org_id).status = 'active'
    db.session.commit()
anna.patch('/orgs/seo-medienlabor', json={'search_visible': False}, headers=ah)
check('Ausschalten: 404', anon.get('/institution/seo-medienlabor').status_code == 404)

# ------------------------------------------------------------------------------------------------ Film
print('\n== Film: freiwillig in Suchmaschinen ==')
with app.app_context():
    p = Project(title='Der Lärm der Stadt', description='Kurzfilm', privacy='public', status='completed', genre='Kurzfilm',
                tagline='Ein Abend, zwei Fremde, ein kaputter Aufzug', result_description='12 Minuten, gedreht in Köln.',
                result_video_url='https://vimeo.com/123456', is_published=True, user_id=2)
    db.session.add(p)
    db.session.flush()
    db.session.add(ProjectMember(project_id=p.id, user_id=2, permission_level='admin', role_display='Regie', status='active'))
    db.session.add(ProjectMember(project_id=p.id, user_id=6, permission_level='collaborator', role_display='Ton', status='active'))
    db.session.commit()
    pid = p.id
r = lena.post(f'/projects/{pid}/search', json={'visible': True, 'consent': True}, headers=lh)
check('Nicht-Admin des Projekts: 404', r.status_code == 404, r.status_code)
r = anna.post(f'/projects/{pid}/search', json={'visible': True}, headers=ah)
check('Ohne Bestätigung „alle volljährig und einverstanden“: 400', r.status_code == 400 and 'einverstanden' in (r.json or {}).get('error', ''), r.json)
check('Standard aus: /film/<id> = 404', anon.get(f'/film/{pid}').status_code == 404)
r = anna.post(f'/projects/{pid}/search', json={'visible': True, 'consent': True}, headers=ah)
path = (r.json or {}).get('path', '')
check('Einschalten mit Bestätigung (200, Pfad mit Titel)', r.status_code == 200 and path == f'/film/{pid}-der-laerm-der-stadt', r.json)
r = anon.get(f'/film/{pid}')
check('Kurze Adresse leitet dauerhaft auf die mit Titel um (301)', r.status_code == 301 and r.headers['Location'].endswith(path), r.status_code)
r = anon.get(path)
page = r.get_data(as_text=True)
check('Seite da: Titel, Kurzzeile, Genre, Teamgröße, Link mit nofollow', r.status_code == 200 and 'Der Lärm der Stadt' in page
      and 'Team aus 2 Leuten' in page and 'href="https://vimeo.com/123456" rel="nofollow noopener"' in page, r.status_code)
check('Keine Personen-Namen (Anna, Beispiel, Lena, Testcrew)', not any(n in page for n in ('Anna', 'Beispiel', 'Lena', 'Testcrew')))
check('In Sitemap', f'{path}</loc>' in anon.get('/sitemap.xml').get_data(as_text=True))
with app.app_context():
    con = Project.query.get(pid).search_consent_by
check('Zustimmung mit Person festgehalten, aber nicht in der Projekt-Antwort', con == 'user:2'
      and 'search_consent_by' not in (anon.get(f'/project/{pid}').json or {}))
with app.app_context():
    lena_u = User.query.get(6)
    old_dob = lena_u.date_of_birth
    lena_u.date_of_birth = date(date.today().year - 16, 1, 1)
    db.session.commit()
check('Minderjährige Person im Team: Seite sofort weg (404)', anon.get(path).status_code == 404)
r = anna.get(f'/projects/{pid}/search')
check('Projekt-Leitung sieht den Grund', 'unter 18' in ((r.json or {}).get('problem') or ''), r.json)
with app.app_context():
    User.query.get(6).date_of_birth = old_dob
    db.session.commit()
anna.patch(f'/project/{pid}', json={'privacy': 'members'}, headers=ah)
check('Nur für Mitglieder sichtbar: 404', anon.get(path).status_code == 404)
anna.patch(f'/project/{pid}', json={'privacy': 'public'}, headers=ah)
with app.app_context():
    Project.query.get(pid).moderation_hidden_at = datetime.utcnow()
    db.session.commit()
check('Von der Moderation verborgen: 404', anon.get(path).status_code == 404)
with app.app_context():
    Project.query.get(pid).moderation_hidden_at = None
    db.session.commit()
check('Wieder sichtbar, wenn alles passt', anon.get(path).status_code == 200)
r = anna.post(f'/projects/{pid}/search', json={'visible': False}, headers=ah)
check('Ausschalten geht ohne Bestätigung, danach 404', r.status_code == 200 and anon.get(path).status_code == 404)

# ------------------------------------------------------------------------------------------------ Ratgeber
print('\n== Ratgeber ==')
from core import guides  # noqa: E402
gs = guides.all_guides()
check('Ratgeber geladen (mind. 2), Entwürfe nicht freigegeben', len(gs) >= 2, [g['slug'] for g in gs])
r = anon.get('/ratgeber/ton-zuerst')
page = r.get_data(as_text=True)
draft = not guides.find('ton-zuerst')['released']
check('Entwurf: lesbar, aber noindex (Header + Meta) und Hinweis', r.status_code == 200 and (not draft or (
      'noindex' in r.headers.get('X-Robots-Tag', '') and 'noindex' in page and 'Entwurf' in page)), r.headers.get('X-Robots-Tag'))
check('Entwurf nicht in der Sitemap', not draft or '/ratgeber/ton-zuerst' not in anon.get('/sitemap.xml').get_data(as_text=True))
check('Niveau-Schalter: 3 Knöpfe, Start = Stufe des Textes, ?niveau=profi wählt Profi',
      page.count('class="nv"') == 3 and 'id="n1" checked' in page
      and 'id="n3" checked' in anon.get('/ratgeber/ton-zuerst?niveau=profi').get_data(as_text=True))
check('Stufen-Blöcke im HTML (alle Stufen für alle, Schalter nur CSS)', 'class="lv l1 l2"' in page and 'class="lv l3"' in page)
check('Kein Skript auf der Seite, CSP default-src none', '<script' not in page and "default-src 'none'" in r.headers.get('Content-Security-Policy', ''))
imgs = re.findall(r'src="(/ratgeber/bilder/[^"?]+)', page)
check('Alle Zeichnungen da (SVG, eigene CSP)', imgs and all(anon.get(i).status_code == 200 and anon.get(i).headers['Content-Type'].startswith('image/svg+xml')
                                                            for i in imgs), imgs)
check('Bild-Pfad: kein Weg aus dem Ordner (../, fremde Endung) -> 404',
      anon.get('/ratgeber/bilder/..%2F01_ton-zuerst.md').status_code == 404 and anon.get('/ratgeber/bilder/x.py').status_code == 404)
check('Unbekannter Ratgeber -> 404', anon.get('/ratgeber/gibt-es-nicht').status_code == 404)
check('Platzhalter „＋ … anzeigen“ an ausgeblendeten Stellen, zeigen auf gültige Knöpfe, Hinweis je Stufe unter dem Schalter',
      page.count('class="lvh c1"') >= 4 and not re.search(r'class="lvh c\d" for="n[^123]', page) and page.count('class="nvd"') == 1
      and all(f'class="d{n}"' in page for n in (1, 2, 3)))
check('Interne Links: Ratgeber -> Stadt-Seiten der Kategorie, Ratgeber untereinander',
      'href="/leihen/koeln/ton"' in page and 'href="/ratgeber/apps-kamera-gimbal-ton-licht"' in page)
check('Stadt-Seiten verlinken nur freigegebene Ratgeber (Entwürfe nicht)',
      all(g['released'] for g in guides.for_category('ton'))
      and ('/ratgeber/ton-zuerst' in anon.get('/leihen/koeln/ton').get_data(as_text=True)) == guides.find('ton-zuerst')['released'])
check('Alle Ratgeber haben Titel, Beschreibung ≤ 160 Zeichen, gültige leihen-Kategorien',
      all(g['title'] and 0 < len(g['description']) <= 160 and all(c in __import__('core.seo_pages', fromlist=['x']).CATEGORIES for c in g['leihen'])
          for g in gs), [(g['slug'], len(g['description'])) for g in gs])
for g in gs:
    rp = anon.get(f"/ratgeber/{g['slug']}").get_data(as_text=True)
    bad = [i for i in re.findall(r'src="(/ratgeber/bilder/[^"?]+)', rp) if anon.get(i).status_code != 200]
    links = [h for h in re.findall(r'href="(/ratgeber/[a-z0-9-]+)"', rp) if anon.get(h).status_code != 200]
    if bad or links:
        check(f"Ratgeber {g['slug']}: Bilder und Links erreichbar", False, (bad, links))
        break
else:
    check('Alle Ratgeber: jedes Bild und jeder Ratgeber-Link erreichbar', True)
landing = open(os.path.join('..', 'client', 'src', 'HomePageComponents', 'GuestLanding.jsx'), encoding='utf-8').read()
linked = set(re.findall(r"'/ratgeber/([a-z0-9-]+)'", landing))
check('Gäste-Startseite verlinkt nur freigegebene Ratgeber, alle freigegebenen sind verlinkt',
      linked == {g['slug'] for g in guides.released()}, (linked, [g['slug'] for g in guides.released()]))
if guides.released():
    idx = anon.get('/ratgeber').get_data(as_text=True)
    smx = anon.get('/sitemap.xml').get_data(as_text=True)
    check('Freigegeben: Übersicht listet alle, Sitemap enthält sie, Seite indexierbar, Kopf-Link „Ratgeber“',
          all(f'/ratgeber/{g["slug"]}' in idx and f'/ratgeber/{g["slug"]}</loc>' in smx for g in guides.released())
          and 'index, follow' in idx and '<a href="/ratgeber">Ratgeber</a>' in anon.get('/leihen').get_data(as_text=True))
check('Aufbau: „Kurz gesagt“, aufklappbares Inhaltsverzeichnis mit Sprungmarken, Lesezeit',
      '<aside class="kurz">' in page and '<details class="toc">' in page and 'Min. Lesezeit' in page
      and all(f'id="{a}"' in page for a in re.findall(r'href="#([a-z0-9-]+)"', page)))
idx = anon.get('/ratgeber').get_data(as_text=True)
check('Übersicht: Karten mit Vorschaubild, ganze Karte ist der Link, kein Unterstrich-Link',
      idx.count('<a class="card"') == len(guides.released()) and '<img src="/ratgeber/bilder/' in idx)
check('Jeder Ratgeber: Kurztitel, Teaser, Vorschaubild vorhanden, „Kurz gesagt“ mit 3–5 Punkten',
      all(g['short_title'] and g['teaser'] and guides.image_path(g['image']) and 3 <= len(g['summary']) <= 5 for g in gs),
      [(g['slug'], bool(g['teaser']), g['image'], len(g['summary'])) for g in gs])
dup = []
for g in gs:
    for alt, img, cap in re.findall(r'!\[([^\]]*)\]\(bilder/([a-z0-9_-]+\.svg)(?:\s+"([^"]*)")?\)', g['text']):
        svg_text = re.sub(r'<[^>]+>', ' ', open(guides.image_path(img), encoding='utf-8').read())
        if cap and cap.split('.')[0].strip() in svg_text:   # erster Satz der Unterschrift steht schon im Bild
            dup.append(img)
check('Keine Bildunterschrift wiederholt den Text im Bild', not dup, dup)
md = guides.render_markdown('Text <script>alert(1)</script> [x](javascript:alert(1)) **fett**')
check('Markdown maskiert HTML und lässt nur http(s)- und eigene Links zu', '<script>' not in md and 'href="javascript' not in md and '<strong>fett</strong>' in md, md)

print('\n== Zurueck zur Startseite: Logo, Brotkrumen und "Zur App" fuehren auf "/" (nicht auf /leihen) ==')
for path in ('/leihen', '/leihen/koeln', '/leihen/koeln/ton', '/ratgeber', '/ratgeber/ton-zuerst', '/institution/seo-medienlabor'):
    html = anon.get(path).get_data(as_text=True)
    if anon.get(path).status_code != 200:
        continue
    check(f'{path}: Logo -> "/", Knopf "Zur App" -> "/", erste Brotkrume "CrewKit" -> "/"',
          '<a class="logo" href="/">' in html and '<a class="app" href="/">Zur App</a>' in html and '<a href="/">CrewKit</a>' in html, html[html.find('<header>'):html.find('<header>') + 160])

print('\n== Design-Schalter (28.11.2026): Server-Seiten und Ratgeber-Zeichnungen im selben Design wie die App ==')
import json  # noqa: E402
from core import design as srv_design  # noqa: E402
app_design = json.load(open(os.path.join('..', 'client', 'src', 'design', 'standard.json'), encoding='utf-8'))['design']
check('Server (core/design.py) und App (client/src/design/standard.json) haben dasselbe Design',
      srv_design.DESIGN == app_design or os.environ.get('CREWKIT_DESIGN'), (srv_design.DESIGN, app_design))
seite = anon.get('/ratgeber/ton-zuerst')
html = seite.get_data(as_text=True)
neon = [h for h in srv_design.PIXEL_FARBEN if h.lower() in html.lower()]
check('Pixel: Seite ohne Neon-Farben, mit Pixel-Wortmarke (eigene Schrift, CSP font-src self)',
      srv_design.DESIGN != 'pixel' or (not neon and "font-family:'CrewKit Pixel'" in html and "font-src 'self'" in seite.headers.get('Content-Security-Policy', '')), neon)
bild = re.findall(r'src="(/ratgeber/bilder/[^"]+)"', html)
svg = anon.get(bild[0]) if bild else None
check('Pixel: Zeichnung ohne Neon-Farben, Version mit Design-Kennung, weiter eigene CSP',
      svg is not None and svg.status_code == 200 and svg.headers['Content-Type'].startswith('image/svg+xml')
      and "default-src 'none'" in svg.headers.get('Content-Security-Policy', '')
      and (srv_design.DESIGN != 'pixel' or (bild[0].endswith('p') and '#00d9ff' not in svg.get_data(as_text=True).lower())), bild[:1])
_vorher = srv_design.DESIGN
srv_design.DESIGN = 'klassik'
check('Klassik: Farben bleiben unveraendert (Sicherung)', srv_design.farben('a{color:#00D9FF;background:#0a0e27}') == 'a{color:#00D9FF;background:#0a0e27}')
srv_design.DESIGN = 'pixel'
check('Pixel: Farbtabelle setzt Neon um, auch in Kleinschrift', srv_design.farben('a{color:#00D9FF;background:#0a0e27}') == 'a{color:#7CC4FF;background:#15121F}')
srv_design.DESIGN = _vorher

print(f"\n{sum(results)}/{len(results)} bestanden")
sys.exit(0 if all(results) else 1)
