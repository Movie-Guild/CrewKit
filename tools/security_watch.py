#!/usr/bin/env python3
"""Sicherheits-Wache (2026-10-28): gibt es neue Sicherheitsluecken in den Bausteinen von CrewKit?

Prueft (nur oeffentliche Quellen, gesendet werden nur Paket-Namen + Versionen, nie Nutzerdaten):
  1. Python-Pakete aus server/requirements.txt (so, wie der Server mit Python 3.11 sie installiert) -> OSV.dev
  2. npm-Pakete aus client/package-lock.json -> OSV.dev. Getrennt: was im Browser landet ("Seite") und was nur
     beim Bauen laeuft (devDependencies: Vite, ESLint & Co. -- betrifft nicht die Besucher)
  3. Server-Bausteine aus den Dockerfiles/docker-compose.yml (nginx, Python, Node, Valkey) -> endoflife.date:
     neueste Patch-Version und Ende der Unterstuetzung
  4. nginx-Sicherheitsmeldungen (nginx.org) -> ab welcher 1.30.x-Version alle bekannten Luecken zu sind
  5. CISA-Liste "Known Exploited Vulnerabilities" (aktiv ausgenutzte Luecken, auch Zero-Days) -> Treffer fuer
     unsere Bausteine; alle anderen neuen Eintraege nur als Zahl

Was schon einmal gemeldet wurde, merkt sich ~/.crewkit_security_watch.json; neue Funde stehen mit "NEU" da.
Exit-Code 0 = nichts zu tun, 1 = bitte handeln (Ablauf: KI_REFERENZ.md § 4.14 "Sicherheits-Updates").

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/security_watch.py [--bericht DATEI.md] [--tage 30]
Naechtlicher GitHub-Lauf (.github/workflows/security-watch.yml):  python tools/security_watch.py --ci --tage 3
  --ci = ohne Merk-Datei (der Runner hat keine). Damit jede Nacht nur Neues Alarm gibt: CISA-Eintraege nur der letzten --tage Tage,
  nginx-Meldungen nur zur Information (welche Version auf dem Server laeuft, sieht GitHub nicht -- Pruefung von Hand, siehe § 4.14).
  Python-/npm-Luecken, auslaufende Versionen und feste Versionen unter dem Neuesten bleiben Alarm, bis behoben oder bewertet.
"""
import argparse
import html
import json
import os
import re
import sys
import urllib.request
from datetime import date, datetime, timedelta

from packaging.requirements import Requirement
from packaging.version import InvalidVersion, Version

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
STATE = os.path.expanduser('~/.crewkit_security_watch.json')
# Wie der Server die Pakete aufloest (server/Dockerfile: python:3.11-slim, x86_64)
SERVER_ENV = {'python_version': '3.11', 'python_full_version': '3.11.0', 'platform_machine': 'x86_64',
              'sys_platform': 'linux', 'platform_system': 'Linux', 'os_name': 'posix', 'implementation_name': 'cpython'}
# Seit dem Umstieg auf Vite (28.10.2026) stehen Bau-Werkzeuge nur in devDependencies (zaehlen automatisch als "nur Bauen").
# Hier nur eintragen, falls je wieder ein Bau-Werkzeug unter dependencies landet.
BUILD_ONLY_ROOTS = set()
# Namen in der CISA-Liste, die unsere Bausteine betreffen (Server-Betriebssystem, Container, Pakete)
STACK_WORDS = ('nginx', 'python', 'pillow', 'node.js', 'nodejs', 'openssl', 'linux kernel', 'ubuntu', 'canonical', 'debian',
               'alpine', 'busybox', 'docker', 'containerd', 'runc', 'valkey', 'redis', 'flask', 'werkzeug', 'jinja',
               'gunicorn', 'sqlite', 'openssh', 'react', 'glibc', 'libwebp', 'libheif', 'libde265', 'sudo', 'systemd',
               'crowdsec', 'certbot', 'cryptography', 'curl', 'git', 'xz', 'zlib', 'libexpat', 'expat',
               # in Pillow/pillow-heif und den Container-Systemen mitgeliefert
               'brotli', 'freetype', 'libpng', 'libjpeg', 'libtiff', 'libxml2', 'openjpeg', 'harfbuzz')
# Gepruefte Funde, die uns (noch) nicht betreffen: werden angezeigt, loesen aber kein "bitte handeln" mehr aus.
# Jede Zeile = bewusste Entscheidung mit Grund und Datum (Ablauf: KI_REFERENZ.md § 4.14). Bei neuer Lage wieder loeschen.
ASSESSED = {
    'CVE-2026-53666': 'react-router: nur Server-Rendering (SSR) -- nutzen wir nicht. Fix mit react-router 7 (Frage 9). 28.10.2026',
    'CVE-2026-53669': 'react-router: Weiterleitung per "\\" -- Ziele kommen nur aus eigenem Code bzw. safeReturnPath (blockt //, /\\). '
                      'Fix mit react-router 7 (Frage 9). 28.10.2026',
    'CVE-2026-46300': 'Linux-Kernel (ptrace, lokale Rechteausweitung): Ubuntu 24.04 behoben ab 6.8.0-124; Server laeuft 6.8.0-147, '
                      'kein reboot-required (Gruender geprueft). 28.10.2026',
    'CVE-2026-111497': 'Brotli: CrewKit entpackt keine Brotli-Daten von aussen (nginx ohne Brotli-Modul, Python ohne brotli-Paket); '
                       'Browser der Nutzer: Update kommt vom Hersteller. 28.10.2026',
    'CVE-2026-123158': 'OpenSSH-Passwort-Umgehung: betrifft nur sshd mit musl-libc ohne PAM (z. B. Alpine); der Server ist Ubuntu 24.04 '
                       '(glibc), Ubuntu fuehrt noble als "not-affected"; in unseren Containern laeuft kein sshd. 21.11.2026',
}
UA = {'User-Agent': 'CrewKit-Sicherheits-Wache/1.0 (+https://example.org)'}


def get(url, data=None):
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers={**UA, **({'Content-Type': 'application/json'} if body else {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
    return json.loads(raw) if url.endswith('.json') or 'osv.dev' in url or 'pypi.org' in url or 'endoflife' in url else raw.decode('utf-8', 'replace')


# ---------- 1. Python ----------
def python_packages():
    out = []
    for line in open(os.path.join(ROOT, 'server', 'requirements.txt'), encoding='utf-8'):
        line = line.split('#', 1)[0].strip()
        if not line or line.startswith('-'):
            continue
        req = Requirement(line)
        if req.marker and not req.marker.evaluate(SERVER_ENV):
            continue
        pins = [s.version for s in req.specifier if s.operator == '==']
        if pins:
            out.append((req.name, pins[0], ''))
            continue
        # Bereich (z. B. "<4"): der naechste Docker-Bau nimmt die neueste passende Version
        releases = get(f'https://pypi.org/pypi/{req.name}/json')['releases']
        ok = []
        for v in releases:
            try:
                pv = Version(v)
            except InvalidVersion:
                continue
            if not pv.is_prerelease and pv in req.specifier and releases[v]:
                ok.append(pv)
        if ok:
            out.append((req.name, str(max(ok)), f'Bereich {req.specifier}'))
    return out


# ---------- 2. npm ----------
def npm_packages():
    lock = json.load(open(os.path.join(ROOT, 'client', 'package-lock.json'), encoding='utf-8'))
    pkgs = lock['packages']

    def resolve(from_path, name):
        base = from_path
        while True:
            cand = f'{base}/node_modules/{name}' if base else f'node_modules/{name}'
            if cand in pkgs:
                return cand
            if not base:
                return None
            cut = base.rfind('/node_modules/')
            base = base[:cut] if cut > 0 else ''

    runtime, todo = set(), [resolve('', n) for n in pkgs[''].get('dependencies', {}) if n not in BUILD_ONLY_ROOTS]
    while todo:
        p = todo.pop()
        if not p or p in runtime:
            continue
        runtime.add(p)
        for dep in {**pkgs[p].get('dependencies', {}), **pkgs[p].get('optionalDependencies', {})}:
            todo.append(resolve(p, dep))
    out = []
    for path, meta in pkgs.items():
        if not path or 'version' not in meta:
            continue
        name = meta.get('name') or path.rsplit('node_modules/', 1)[-1]
        out.append((name, meta['version'], 'Seite' if path in runtime else 'nur Bauen'))
    return out


def osv(ecosystem, packages):
    """-> {(name, version, note): [vuln-ids]}"""
    hits = {}
    for i in range(0, len(packages), 900):
        chunk = packages[i:i + 900]
        res = get('https://api.osv.dev/v1/querybatch', {'queries': [
            {'package': {'name': n, 'ecosystem': ecosystem}, 'version': v} for n, v, _ in chunk]})
        for pkg, r in zip(chunk, res.get('results', [])):
            ids = [v['id'] for v in r.get('vulns', [])]
            if ids:
                hits[pkg] = ids
    return hits


def osv_detail(vid):
    d = get(f'https://api.osv.dev/v1/vulns/{vid}')
    sev = (d.get('database_specific') or {}).get('severity') or ''
    cve = next((a for a in d.get('aliases', []) if a.startswith('CVE-')), '')
    fixed = sorted({e['fixed'] for a in d.get('affected', []) for r in a.get('ranges', []) for e in r.get('events', []) if 'fixed' in e})
    return {'id': vid, 'cve': cve, 'sev': sev.upper(), 'summary': (d.get('summary') or d.get('details') or '')[:120].replace('\n', ' '),
            'fixed': ', '.join(fixed[:3])}


# ---------- 3. Server-Bausteine ----------
def images():
    """-> [(produkt, tag, quelle)] aus Dockerfiles + docker-compose.yml"""
    found = []
    for rel in ('client/Dockerfile', 'server/Dockerfile', 'docker-compose.yml'):
        text = open(os.path.join(ROOT, rel), encoding='utf-8').read()
        for img, tag in re.findall(r'(?:FROM|image:)\s+(?:[\w.-]+/)?(nginx|python|node|valkey):([\w.-]+)', text):
            found.append(({'node': 'nodejs'}.get(img, img), tag.split('-')[0], rel))
    return found


def eol_check(product, tag):
    cycles = get(f'https://endoflife.date/api/{product}.json')
    parts = tag.split('.')
    for c in cycles:
        if tag == c['cycle'] or tag.startswith(c['cycle'] + '.'):
            pinned = tag if len(parts) >= 3 or (product == 'nodejs' and len(parts) >= 2) else None
            eol = c.get('eol')
            return {'cycle': c['cycle'], 'latest': c['latest'], 'latest_date': c.get('latestReleaseDate', ''),
                    'eol': eol, 'pinned': pinned}
    return None


# ---------- 4. nginx ----------
def nginx_advisories(cycle):
    page = get('https://nginx.org/en/security_advisories.html')
    out = []
    for title, sev, cve, fixed in re.findall(
            r'<li><p>(.*?)<br>Severity: (\w+)<br>.*?(CVE-\d{4}-\d+)</a><br>Not vulnerable: ([^<]*)<br>', page):
        mine = [f.strip().rstrip('+') for f in fixed.split(',') if f.strip().startswith(cycle + '.')]
        if mine:
            out.append({'cve': cve, 'title': html.unescape(title), 'sev': sev, 'fixed': mine[0]})
    return out


# ---------- 5. CISA KEV ----------
def kev(days):
    data = get('https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json')
    since = (date.today() - timedelta(days=days)).isoformat()
    recent = [v for v in data['vulnerabilities'] if v['dateAdded'] >= since]
    words = [re.compile(r'\b' + re.escape(w) + r'\b', re.I) for w in STACK_WORDS]
    ours = [v for v in recent if any(w.search(f"{v['vendorProject']} {v['product']}") for w in words)]
    return recent, ours


def assessed(d, say):
    note = ASSESSED.get(d.get('cve')) or ASSESSED.get(d.get('id'))
    if note:
        say(f'  bewertet: {note}')
    return bool(note)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bericht', help='Bericht zusaetzlich als Markdown-Datei speichern')
    ap.add_argument('--tage', type=int, default=30, help='CISA-Liste: Eintraege der letzten N Tage (Standard 30)')
    ap.add_argument('--ci', action='store_true', help='naechtlicher GitHub-Lauf: ohne Merk-Datei, nginx-Meldungen nur zur Information')
    args = ap.parse_args()
    state = json.load(open(STATE)) if os.path.exists(STATE) and not args.ci else {'seen': []}
    seen, new_seen = set(state.get('seen', [])), set()
    lines, act = [], []

    def say(s=''):
        lines.append(s)
        print(s)

    def tag(key):
        new_seen.add(key)
        return '' if args.ci or key in seen else 'NEU '

    say(f"# Sicherheits-Wache {datetime.now():%d.%m.%Y %H:%M}" + (f" (letzter Lauf {state['last_run']})" if state.get('last_run') else ''))

    say('\n## 1. Python-Pakete (Server)')
    py = python_packages()
    hits = osv('PyPI', py)
    if not hits:
        say(f'Keine bekannten Luecken in {len(py)} Paketen.')
    for (n, v, note), ids in hits.items():
        for d in map(osv_detail, ids):
            say(f"- {tag(d['id'])}{n} {v}{' (' + note + ')' if note else ''}: {d['sev'] or '?'} {d['cve'] or d['id']} – {d['summary']}"
                f"{' – behoben in ' + d['fixed'] if d['fixed'] else ''}")
            if not assessed(d, say):
                act.append(f"Python: {n} {v} ({d['cve'] or d['id']})")

    say('\n## 2. npm-Pakete (Oberflaeche)')
    npm = npm_packages()
    hits = osv('npm', npm)
    site = {k: v for k, v in hits.items() if k[2] == 'Seite'}
    build = {k: v for k, v in hits.items() if k[2] != 'Seite'}
    if not site:
        say(f"Seite: keine bekannten Luecken in {sum(1 for p in npm if p[2] == 'Seite')} Paketen, die im Browser landen.")
    for (n, v, _), ids in site.items():
        for d in map(osv_detail, ids):
            say(f"- {tag(d['id'])}{n} {v}: {d['sev'] or '?'} {d['cve'] or d['id']} – {d['summary']}"
                f"{' – behoben in ' + d['fixed'] if d['fixed'] else ''}")
            if not assessed(d, say):
                act.append(f"npm (Seite): {n} {v} ({d['cve'] or d['id']})")
    build_ids = {i for ids in build.values() for i in ids}
    fresh = [i for i in build_ids if i not in seen]
    new_seen |= build_ids
    say(f"Nur Bauen (Vite, ESLint & Co., betrifft keine Besucher): {len(build_ids)} Meldungen in {len(build)} Paketen"
        f"{f', davon {len(fresh)} NEU' if fresh else ''}{'. Loesung: npm audit fix bzw. Werkzeug aktualisieren' if build_ids else ''}.")

    say('\n## 3. Server-Bausteine (Docker)')
    for product, tg, src in images():
        info = eol_check(product, tg)
        if not info:
            say(f'- {product}:{tg} ({src}): Reihe bei endoflife.date nicht gefunden – von Hand pruefen')
            continue
        eol = info['eol']
        eol_txt = 'ohne festes Ende' if eol is False else f'Unterstuetzung bis {eol}'
        if isinstance(eol, str) and eol <= (date.today() + timedelta(days=180)).isoformat():
            act.append(f'{product} {info["cycle"]}: Unterstuetzung endet {eol}')
            eol_txt += ' – BALD ZU ENDE, Umstieg planen'
        if info['pinned'] and Version(info['pinned']) < Version(info['latest']):
            act.append(f"{product}: fest {info['pinned']}, neu {info['latest']}")
            say(f"- {product}:{tg} ({src}): fest eingetragen, NEU {info['latest']} ({info['latest_date']}) – Version erhoehen. {eol_txt}")
        else:
            how = 'aktuell' if info['pinned'] else 'kommt beim naechsten Deploy (docker compose build --pull)'
            say(f"- {product}:{tg} ({src}): neueste {info['latest']} vom {info['latest_date']} – {how}. {eol_txt}")
        if product == 'nginx':
            adv = nginx_advisories(info['cycle'])
            need = max((a['fixed'] for a in adv), key=Version, default=None)
            new_adv = [a for a in adv if a['cve'] not in seen]
            new_seen |= {a['cve'] for a in adv}
            if need:
                say(f"  nginx-Meldungen: alle bekannten Luecken der Reihe {info['cycle']} sind ab {need} zu.")
            for a in new_adv:
                say(f"  - {'' if args.ci else 'NEU '}{a['cve']} ({a['sev']}): {a['title']} – behoben in {a['fixed']}")
            if new_adv and args.ci:
                say(f'  (nur Information: auf dem Server mindestens nginx {need}? Von Hand pruefen, KI_REFERENZ.md § 4.14)')
            elif new_adv:
                act.append(f'nginx: Server muss mindestens {need} haben (Version auf dem Server pruefen)')

    say(f'\n## 4. Aktiv ausgenutzte Luecken (CISA-Liste, letzte {args.tage} Tage)')
    recent, ours = kev(args.tage)
    if not ours:
        say(f'Kein Treffer fuer unsere Bausteine ({len(recent)} neue Eintraege insgesamt, z. B. '
            + ', '.join(sorted({v["product"] for v in recent})[:6]) + ').')
    for v in ours:
        say(f"- {tag(v['cveID'])}{v['dateAdded']} {v['vendorProject']} {v['product']}: {v['vulnerabilityName']} ({v['cveID']})")
        if not assessed({'cve': v['cveID'], 'id': v['cveID']}, say) and v['cveID'] not in seen:
            act.append(f"CISA: {v['product']} {v['cveID']} – pruefen, ob wir betroffen sind")

    say('\n## Ergebnis')
    if act:
        say('BITTE HANDELN:')
        for a in act:
            say(f'- {a}')
    else:
        say('Nichts zu tun.')
    if not args.ci:
        state = {'last_run': f'{datetime.now():%Y-%m-%d %H:%M}', 'seen': sorted(seen | new_seen)}
        json.dump(state, open(STATE, 'w'))
    if args.bericht:
        with open(args.bericht, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines) + '\n')
    sys.exit(1 if act else 0)


if __name__ == '__main__':
    main()
