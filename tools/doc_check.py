#!/usr/bin/env python3
"""Doku-Waechter (Audit I29, 29.10.2026): prueft, ob die Doku noch zum Code passt. Keine Datenbank, kein Netz.

Geprueft werden CLAUDE.md, CREWKIT_CORE.md, KI_REFERENZ.md, GESAMTPRUEFUNG.md (Ordner EquipmentSharing/ neben EquipMe/):
  1. Dateien/Pfade in `Backticks`, die es im Code oder in der Doku nicht gibt            -> Fehler
  2. Namen von Funktionen/Variablen (snake_case/camelCase) in `Backticks`, die nirgends im Code stehen -> Fehler
  3. Fall-Zahlen der Pruefreihen in KI_REFERENZ.md gegen tools/last_run.json (erzeugt tools/run_all.sh) -> Fehler
  4. Versionen in KI_REFERENZ.md (nginx, Node, Python, Valkey) gegen Dockerfiles/docker-compose.yml; nginx-Version in
     client/Dockerfile = .github/workflows/deploy.yml                                      -> Fehler
  5. CLAUDE.md zu gross (wird bei jeder Sitzung geladen), Zeilen ueber 1 800 Zeichen in KI_REFERENZ.md   -> Hinweis
  6. Fristen der Datenschutzerklaerung gegen die Wirklichkeit (Audit F147): Server-Backups (backup.sh), Zugriffs-Logs (logrotate),
     und -- auf dem Mac des Gruenders -- ob der Job laeuft, der die Mac-Kopien der Backups loescht   -> Fehler
  7. API_KARTE.md (erzeugt von tools/make_api_map.py aus den Routen) ist aktuell; AGENTS.md verweist auf CLAUDE.md   -> Hinweis

Aufruf (aus EquipMe/):  python3 tools/doc_check.py      Exit 1 bei Fehlern, 0 sonst (Hinweise zaehlen nicht).
Absichtliche Ausnahmen (historische oder erklaerende Erwaehnungen) stehen in ERLAUBT unten.
"""
import collections
import json
import os
import re
import sys
from datetime import datetime

CODE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))          # .../EquipMe
DOCS = os.path.dirname(CODE)                                                 # .../EquipmentSharing
DOCFILES = ['CLAUDE.md', 'CREWKIT_CORE.md', 'KI_REFERENZ.md', 'GESAMTPRUEFUNG.md']
SKIP_DIRS = {'node_modules', 'venv', '.git', 'build', '__pycache__', 'uploads', 'dist', '.vite', '.run_all_logs'}
ERLAUBT = {
    '_400/_800.webp',            # Muster fuer Bildgroessen, keine Datei
    'public/index.html',         # Warnung "nie dorthin legen" (KI_REFERENZ § 6)
    'authz_probe.py',            # "wurde nie gebaut" (GESAMTPRUEFUNG § 2)
    'seeds.py',                  # gelöschte Datei, historisch erwaehnt
    'preview_start', 'history.pushState',   # Werkzeug-Name / Browser-Funktion, kein Code des Projekts
}
CLAUDE_MD_MAX = 8000
LONG_LINE = 1800
PATH_RE = re.compile(r'^[A-Za-z0-9_.\-/@\[\]]+\.(py|jsx|js|mjs|md|sh|json|html|css|conf|yml|yaml|txt|svg|webp|png|jpg|toml)$')
ID_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')
ROOTS = ['', 'server/', 'server/core/', 'server/routes/', 'client/', 'client/src/', 'client/public/', 'tools/', 'client/src/components/']

errors, notes = [], []


def read(path):
    with open(path, encoding='utf-8', errors='ignore') as fh:
        return fh.read()


def index_code():
    paths, by_base, corpus = set(), collections.defaultdict(list), []
    for root, dirs, files in os.walk(CODE):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            full = os.path.join(root, name)
            rel = os.path.relpath(full, CODE)
            paths.add(rel)
            by_base[name].append(rel)
            if name.endswith(('.py', '.js', '.jsx', '.mjs', '.conf', '.yml', '.yaml', '.html', '.css', '.sh', '.json', '.toml', '.cfg')) \
                    and os.path.getsize(full) < 2_000_000:
                corpus.append(read(full))
    doc_names = set()
    for root, dirs, files in os.walk(DOCS):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and d not in ('EquipMe', 'EquipMe_stale_backup_2026-09-21', 'EQ-Sharing_2026')]
        for name in files:
            doc_names.add(os.path.relpath(os.path.join(root, name), DOCS))
            doc_names.add(name)
    return paths, by_base, '\n'.join(corpus), doc_names


def path_exists(token, paths, by_base, doc_names):
    t = token.lstrip('./')
    if t.startswith('EquipMe/'):
        t = t[len('EquipMe/'):]
    if any((r + t) in paths for r in ROOTS) or token in doc_names or t in doc_names:
        return True
    return 'basename' if os.path.basename(t) in by_base or os.path.basename(t) in doc_names else False


def check_names():
    paths, by_base, corpus, doc_names = index_code()
    for doc in DOCFILES:
        for number, line in enumerate(read(os.path.join(DOCS, doc)).split('\n'), 1):
            for token in re.findall(r'`([^`\n]+)`', line):
                token = token.strip()
                if not token or token in ERLAUBT or token.startswith(('http', '/api', '--')) or ' ' in token or '<' in token:
                    continue
                if PATH_RE.match(token) and not token.startswith('/'):
                    found = path_exists(token, paths, by_base, doc_names)
                    if found is False:
                        errors.append(f'{doc}:{number}  Datei gibt es nicht: {token}')
                    elif found == 'basename' and '/' in token:
                        t = token.lstrip('./')
                        t = t[len('EquipMe/'):] if t.startswith('EquipMe/') else t
                        if not any((r + t) in paths for r in ROOTS) and token not in doc_names:
                            errors.append(f'{doc}:{number}  Pfad falsch (Name gibt es woanders): {token}')
                    continue
                name = token.replace('()', '').split('.')[-1]
                if ID_RE.match(name) and len(name) >= 7 and ('_' in name or re.search(r'[a-z][A-Z]', name)) and name not in corpus:
                    errors.append(f'{doc}:{number}  Name kommt im Code nicht vor: {token}')


def check_counts():
    last = os.path.join(CODE, 'tools', 'last_run.json')
    if not os.path.exists(last):
        notes.append('Fall-Zahlen nicht geprueft: erst tools/run_all.sh laufen lassen (schreibt tools/last_run.json).')
        return
    runs = json.load(open(last, encoding='utf-8')).get('reihen', {})
    text = read(os.path.join(DOCS, 'KI_REFERENZ.md'))
    for name, number in re.findall(r'`(\w+_check)\.py`\s*\|?\s*(\d+)\b', text):
        actual = (runs.get(name) or {}).get('faelle')
        if actual is not None and int(number) != actual:
            errors.append(f'KI_REFERENZ.md: {name} steht mit {number} Faellen, tatsaechlich {actual} (tools/last_run.json)')


def check_versions():
    def first(pattern, path):
        match = re.search(pattern, read(os.path.join(CODE, path)))
        return match.group(1) if match else None
    nginx_docker = first(r'FROM nginx:(\d+\.\d+)', 'client/Dockerfile')
    nginx_ci = first(r'nginx:(\d+\.\d+)-alpine nginx -t', '.github/workflows/deploy.yml')
    if nginx_docker != nginx_ci:
        errors.append(f'nginx-Version: client/Dockerfile {nginx_docker} <> deploy.yml {nginx_ci} (muessen gleich sein)')
    node = first(r'FROM node:(\d+)', 'client/Dockerfile')
    python = first(r'FROM python:(\d+\.\d+)', 'server/Dockerfile')
    valkey = first(r'valkey/valkey:(\d+\.\d+\.\d+)', 'docker-compose.yml')
    ref = read(os.path.join(DOCS, 'KI_REFERENZ.md'))
    for label, version, needle in (('nginx', nginx_docker, f'nginx {nginx_docker}'), ('Node', node, f'Node {node}'),
                                   ('Python', python, f'Python {python}'), ('Valkey', valkey, f'{valkey}')):
        if version and needle not in ref:
            errors.append(f'KI_REFERENZ.md nennt nicht die echte {label}-Version ({needle}) -- Dockerfiles/Compose geaendert?')


def check_size():
    size = os.path.getsize(os.path.join(DOCS, 'CLAUDE.md'))
    if size > CLAUDE_MD_MAX:
        notes.append(f'CLAUDE.md hat {size} Bytes (Richtwert {CLAUDE_MD_MAX}): wird bei jeder Sitzung geladen -- kuerzen oder nach KI_REFERENZ.md schieben.')
    for number, line in enumerate(read(os.path.join(DOCS, 'KI_REFERENZ.md')).split('\n'), 1):
        if len(line) > LONG_LINE:
            notes.append(f'KI_REFERENZ.md:{number} hat {len(line)} Zeichen in einer Zeile (schwer zu lesen/bearbeiten, Lesewerkzeuge kuerzen ab 2 000).')


def check_retention():
    """Was die Datenschutzerklaerung als "automatisch geloescht" verspricht, muss auch automatisch laufen."""
    text = read(os.path.join(CODE, 'client', 'src', 'ExtraPageComponents', 'Datenschutz.jsx'))
    days = re.search(r'RETENTION_DAYS=(\d+)', read(os.path.join(CODE, 'backup.sh')))
    if days and f'Auf dem Server {days.group(1)} Tage' not in text:
        errors.append(f'Datenschutz.jsx: Frist der Server-Backups stimmt nicht (backup.sh RETENTION_DAYS={days.group(1)})')
    rotate = re.search(r'rotate (\d+)', read(os.path.join(CODE, 'logrotate-crewkit.conf')))
    if rotate and f'{int(rotate.group(1)) + 1} Tage, danach automatisch gelöscht' not in text:   # rotate N + laufende Datei = N + 1 Tage
        errors.append(f'Datenschutz.jsx: Frist der Zugriffs-Logs stimmt nicht (logrotate rotate {rotate.group(1)} = hoechstens {int(rotate.group(1)) + 1} Tage)')
    if 'Rechner des Betreibers' not in text:
        return
    home = os.path.expanduser('~')
    if not os.path.exists(os.path.join(home, 'pull-crewkit-backup.sh')):
        notes.append('Mac-Aufraeum-Job nicht geprueft: dies ist nicht der Mac mit ~/pull-crewkit-backup.sh.')
        return
    fix = 'Einmal ausfuehren: bash EquipMe/tools/install-mac-backup-cleanup.sh'
    script = os.path.join(home, '.crewkit', 'cleanup-backups.sh')
    plist = os.path.join(home, 'Library', 'LaunchAgents', 'de.crewkit.backup-cleanup.plist')
    log = os.path.join(home, 'Library', 'Logs', 'crewkit-backup-cleanup.log')
    if not (os.path.exists(script) and os.path.exists(plist)):
        errors.append('Datenschutz verspricht automatisches Loeschen der Mac-Kopien (30 Tage), aber der taegliche Job ist nicht eingerichtet. ' + fix)
        return
    if '-mtime +28' not in read(script):
        errors.append('Mac-Aufraeum-Skript loescht nicht nach 29 Tagen (-mtime +28) -- Datenschutz sagt hoechstens 30 Tage. ' + fix)
    runs = re.findall(r'== (\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})', read(log)) if os.path.exists(log) else []
    if not runs:
        errors.append('Mac-Aufraeum-Job hat noch nie gelaufen (kein Protokoll). ' + fix)
    elif (datetime.now() - datetime.strptime(runs[-1], '%Y-%m-%d %H:%M:%S')).total_seconds() > 36 * 3600:
        errors.append(f'Mac-Aufraeum-Job lief zuletzt am {runs[-1]} (aelter als 36 Stunden) -- Mac war aus oder der Job ist weg. ' + fix)
    else:
        last_run = read(log).rsplit('== ' + runs[-1], 1)[-1]
        if 'KEIN ZUGRIFF' in last_run:
            errors.append('Mac-Aufraeum-Job darf einen Ordner nicht lesen (macOS-Datenschutz). ' + fix + ' (verlegt die Backups nach ~/CrewKit-Backups)')


def check_api_map():
    sys.path.insert(0, os.path.join(CODE, 'tools'))
    import make_api_map
    target = os.path.join(DOCS, 'API_KARTE.md')
    if not os.path.exists(target):
        notes.append('API_KARTE.md fehlt: python3 EquipMe/tools/make_api_map.py (aus dem Ordner EquipmentSharing/)')
    elif read(target) != make_api_map.render(make_api_map.collect()):
        notes.append('API_KARTE.md ist veraltet (Wege oder Zugriffs-Dekoratoren geaendert): python3 EquipMe/tools/make_api_map.py')
    agents = os.path.join(DOCS, 'AGENTS.md')
    if not os.path.exists(agents) or 'CLAUDE.md' not in read(agents):
        notes.append('AGENTS.md fehlt oder verweist nicht auf CLAUDE.md (Einstieg fuer andere KI-Werkzeuge)')


def main():
    if not os.path.exists(os.path.join(DOCS, 'CLAUDE.md')):
        print(f'Doku-Ordner nicht gefunden ({DOCS}) -- Doku-Waechter uebersprungen.')
        return 0
    check_names()
    check_counts()
    check_versions()
    check_retention()
    check_size()
    check_api_map()
    for line in errors:
        print('FEHLER ' + line)
    for line in notes:
        print('Hinweis ' + line)
    print(f'\nDoku-Waechter: {len(errors)} Fehler, {len(notes)} Hinweise' + (' -- Doku passt zum Code' if not errors else ''))
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
