#!/usr/bin/env python3
"""API-Karte (Audit I31, 30.10.2026): schreibt `API_KARTE.md` (Doku-Ordner) aus dem Code -- jeder Weg des Servers mit Methoden, Zugriff,
Grenze und Datei/Klasse. Fuer KI-Agenten: den richtigen Endpoint finden, ohne den ganzen Code zu lesen.

Rein statisch (Python-`ast`, keine Datenbank, kein Start der App): liest `server/routes/*.py` und `server/app.py`:
  api.add_resource(Klasse, '/pfad', ...)   -> Methoden = get/post/put/patch/delete/head der Klasse
  @app.route('/pfad', methods=[...])       -> einfache Funktion
Zugriff je Methode aus den Dekoratoren: `jwt_required` = Login, `admin_required` = Admin, `require_active_permission` = Konto darf
handeln (nicht gesperrt); ohne = offen (Gast; die Antwort kann je Betrachter anders sein: Personen-Schutzschicht, `get_optional_viewer`).
Grenze aus `limiter.limit(...)` an Klasse (`decorators`, `method_decorators`) oder Methode.
Zeilennummern fehlen mit Absicht (sie veralten bei jeder Aenderung). nginx stellt allen Wegen `/api` voran.

Aufruf (aus EquipMe/):  python3 tools/make_api_map.py          schreibt ../API_KARTE.md
                        python3 tools/make_api_map.py --pruefen  Exit 1, wenn die Datei veraltet ist (nutzt tools/doc_check.py)
"""
import ast
import glob
import os
import re
import sys

CODE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # .../EquipMe
DOCS = os.path.dirname(CODE)                                            # .../EquipmentSharing
TARGET = os.path.join(DOCS, 'API_KARTE.md')
VERBS = ('get', 'post', 'put', 'patch', 'delete', 'head')


def _text(node):
    return ast.unparse(node) if hasattr(ast, 'unparse') else ''


def _limits(texts):
    return [m.group(2) for t in texts for m in re.finditer(r'limiter\.limit\((["\'])(.*?)\1', t)]


def _access(texts, body_text):
    joined = ' '.join(texts)
    parts = []
    if 'admin_required' in joined:
        parts.append('Admin')
    elif 'jwt_required' in joined:
        parts.append('Login')
    else:
        parts.append('offen')
    if 'require_active_permission' in joined:
        parts.append('nicht gesperrt')
    if parts[0] == 'offen' and re.search(r'\b401\b', body_text):
        parts[0] = 'Login (im Code geprüft)'    # z. B. Mitglieder-Listen, Login-Schritte mit eigenem Token
    elif parts[0] == 'offen' and 'get_optional_viewer' in body_text:
        parts.append('je Betrachter')
    return ', '.join(parts)


def _class_info(cls):
    """Klassen-Dekoratoren: ({Methode: [Texte]}, [Texte fuer alle]) aus `decorators = [...]` und `method_decorators = {...}`."""
    everyone, per_method = [], {}
    for node in cls.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in ('decorators', 'method_decorators') for t in node.targets):
            name = next(t.id for t in node.targets if isinstance(t, ast.Name))
            if name == 'decorators':
                everyone += [_text(e) for e in getattr(node.value, 'elts', [])]
            elif isinstance(node.value, ast.Dict):
                for key, value in zip(node.value.keys, node.value.values):
                    if isinstance(key, ast.Constant):
                        per_method.setdefault(str(key.value).lower(), []).extend(_text(e) for e in getattr(value, 'elts', []))
            elif isinstance(node.value, ast.List):
                everyone += [_text(e) for e in node.value.elts]
    return per_method, everyone


def collect():
    """Liste von Wegen: {'path', 'methods': {Verb: (Zugriff, [Grenzen])}, 'file', 'name'} -- sortiert nach Pfad."""
    rows = []
    files = sorted(glob.glob(os.path.join(CODE, 'server', 'routes', '*.py'))) + [os.path.join(CODE, 'server', 'app.py')]
    for path in files:
        source = open(path, encoding='utf-8').read()
        tree = ast.parse(source)
        relative = os.path.relpath(path, os.path.join(CODE, 'server'))
        classes = {n.name: n for n in tree.body if isinstance(n, ast.ClassDef)}
        for node in ast.walk(tree):
            # api.add_resource(Klasse, '/pfad', '/pfad2')
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'add_resource' and node.args:
                target = node.args[0]
                urls = [a.value for a in node.args[1:] if isinstance(a, ast.Constant) and isinstance(a.value, str)]
                if not isinstance(target, ast.Name) or target.id not in classes or not urls:
                    continue
                cls = classes[target.id]
                per_method, everyone = _class_info(cls)
                methods = {}
                for item in cls.body:
                    if isinstance(item, ast.FunctionDef) and item.name in VERBS:
                        texts = [_text(d) for d in item.decorator_list] + everyone + per_method.get(item.name, [])
                        methods[item.name.upper()] = (_access(texts, _text(item)), _limits(texts))
                for url in urls:
                    shown = {v: ('offen (Anmeldeschritt, prüft selbst)', lim) for v, (_, lim) in methods.items()} if url.startswith('/login') else methods
                    rows.append({'path': url, 'methods': shown, 'file': relative, 'name': cls.name})
            # @app.route('/pfad', methods=[...]) auf einer Funktion
            elif isinstance(node, ast.FunctionDef):
                for deco in node.decorator_list:
                    if (isinstance(deco, ast.Call) and isinstance(deco.func, ast.Attribute) and deco.func.attr == 'route'
                            and deco.args and isinstance(deco.args[0], ast.Constant)):
                        verbs = ['GET']
                        for keyword in deco.keywords:
                            if keyword.arg == 'methods' and isinstance(keyword.value, (ast.List, ast.Tuple)):
                                verbs = [e.value.upper() for e in keyword.value.elts if isinstance(e, ast.Constant)]
                        texts = [_text(d) for d in node.decorator_list]
                        rows.append({'path': deco.args[0].value, 'methods': {v: (_access(texts, _text(node)), _limits(texts)) for v in verbs},
                                     'file': relative, 'name': node.name + '()'})
    rows.sort(key=lambda r: (r['path'], r['file']))
    return rows


def render(rows):
    lines = [
        '# CrewKit – API-Karte (automatisch erzeugt, nicht von Hand ändern)',
        '',
        'Erzeugt von `EquipMe/tools/make_api_map.py` aus `server/routes/*.py` und `server/app.py` – neu erzeugen nach jeder Änderung an Wegen:',
        '`python3 EquipMe/tools/make_api_map.py` (aus dem Ordner `EquipmentSharing/`). `tools/doc_check.py` meldet einen Hinweis, wenn die Datei veraltet ist.',
        '',
        f'{len(rows)} Wege. nginx stellt allen Pfaden `/api` voran. **Zugriff:** *offen* = kein Login nötig (die Antwort kann je Betrachter anders sein,',
        'weil die Personen-Schutzschicht Fremde schwärzt; *je Betrachter* = der Weg liest den Betrachter selbst), *Login* = `jwt_required`,',
        '*Admin* = `admin_required`, *nicht gesperrt* = `require_active_permission` (gesperrte Konten dürfen nicht schreiben), *im Code geprüft* = der Weg prüft selbst und antwortet 401.',
        'Zahlungs-Wege (`/v1/...`, `/payment/...`) antworten 404, solange Zahlungen aus sind (KI_REFERENZ § 4.4).',
        '**Grenze** = `limiter.limit` an Klasse oder Methode (zusätzlich gelten die nginx-Grenzen und 300/min je IP für Flask insgesamt, KI_REFERENZ § 4.12).',
        'Datei = unter `EquipMe/server/`. Mehr zu jedem Bereich: `KI_REFERENZ.md` § 4.',
        '',
        '| Pfad | Methode: Zugriff | Grenze | Datei · Klasse |',
        '|---|---|---|---|',
    ]
    for row in rows:
        verbs = '<br>'.join(f'{verb}: {access}' for verb, (access, _) in row['methods'].items()) or '–'
        limits = sorted({limit for _, (_, limit_list) in row['methods'].items() for limit in limit_list})
        lines.append(f"| `{row['path']}` | {verbs} | {', '.join(limits) or '–'} | `{row['file']}` · {row['name']} |")
    return '\n'.join(lines) + '\n'


def main():
    text = render(collect())
    if '--pruefen' in sys.argv:
        current = open(TARGET, encoding='utf-8').read() if os.path.exists(TARGET) else ''
        print('API_KARTE.md ist aktuell' if current == text else 'API_KARTE.md ist veraltet: python3 EquipMe/tools/make_api_map.py')
        return 0 if current == text else 1
    open(TARGET, 'w', encoding='utf-8').write(text)
    print(f'{TARGET} geschrieben ({text.count(chr(10))} Zeilen)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
