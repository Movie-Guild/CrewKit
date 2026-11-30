#!/usr/bin/env python3
"""Sicherheitsnetz fuer den Umbau von server/app.py (CREWKIT_PROJEKTAUFBAU.md, Abschnitt 7).

Der Umbau soll NUR verschieben, nie das Verhalten aendern. Dieses Werkzeug macht das
pruefbar:

  snapshot <datei.json>   Abdruck der App: alle Routen (Adresse, Methoden, interner Name)
                          und fuer jede lesende Route die Antwort (Statuscode + Struktur der
                          JSON-Antwort) -- anonym, als Nutzer, als Anbieter, als Admin.
  compare <alt> <neu>     zwei Abdruecke vergleichen; jede Abweichung wird gemeldet.
  names <datei.py> ...    findet Namen, die eine Datei benutzt, aber weder definiert noch
                          importiert (vergessene Importe stuerzen sonst erst im Ernstfall ab).

Aufruf (im Ordner EquipMe/, mit dem Python aus dem Backend-venv):
  server/venv/bin/python tools/refactor_check.py snapshot /tmp/vorher.json
  server/venv/bin/python tools/refactor_check.py compare /tmp/vorher.json /tmp/nachher.json
  server/venv/bin/python tools/refactor_check.py names server/core/*.py server/routes/*.py

Nur lokal verwenden: 'snapshot' ruft jede lesende Route auf, dabei zaehlen z. B.
Aufruf-Zaehler in der LOKALEN Datenbank hoch (die Struktur-Vergleiche sind davon unberuehrt).
"""
import ast
import builtins
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone

SERVER_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'server')

# Test-Identitaeten der lokalen Datenbank (siehe CREWKIT_CORE.md, TEST-ACCOUNTS):
# Nutzer 7 hat einen verknuepften Shadow-Owner, Anbieter 1 = Max.
IDENTITIES = {
    'anonym': None,
    'nutzer7': {'id': 7, 'role': 'user', 'is_super_admin': False},
    'anbieter1': {'id': 1, 'role': 'owner', 'is_super_admin': False},
    'admin': 'ADMIN',
}
ID_VALUES = ['1', '2', '3', '5', '7', '12']
SKIP_RULES = {'/uploads/<path:filename>', '/static/<path:filename>'}


def shape(node, depth=0):
    """Struktur einer JSON-Antwort ohne die Werte (Werte wie Zaehler/Zeitstempel aendern sich)."""
    if depth > 6:
        return '…'
    if isinstance(node, dict):
        return {k: shape(v, depth + 1) for k, v in sorted(node.items())}
    if isinstance(node, list):
        return ['leer'] if not node else [shape(node[0], depth + 1)]
    return type(node).__name__


def load_app():
    os.chdir(SERVER_DIR)
    sys.path.insert(0, SERVER_DIR)
    import app as app_module  # noqa: E402
    return app_module.app


def route_list(app):
    rules = []
    for rule in app.url_map.iter_rules():
        methods = sorted(m for m in rule.methods if m not in ('HEAD', 'OPTIONS'))
        rules.append([rule.rule, methods, rule.endpoint])
    return sorted(rules)


def concrete_urls(rule):
    if '<' not in rule:
        return [rule]
    urls = []
    for idv in ID_VALUES:
        url = re.sub(r"<int:\w+>", idv, rule)
        url = re.sub(r"<string:postal_code>", '20095', url)
        url = re.sub(r"<string:month>", '9', url)
        url = re.sub(r"<string:year>", '2026', url)
        url = re.sub(r"<(?:string:)?\w+>", 'x', url)
        urls.append(url)
        if '<int:' not in rule:
            break
    return urls


def snapshot(target):
    app = load_app()
    from flask_jwt_extended import create_access_token
    from models import User
    app.config['PROPAGATE_EXCEPTIONS'] = False  # Fehler als 500 zaehlen statt abzubrechen
    clients = {}
    for name, ident in IDENTITIES.items():
        c = app.test_client()
        if ident is not None:
            with app.app_context():
                if ident == 'ADMIN':
                    adm = User.query.filter_by(is_admin=True).first()
                    ident = {'id': adm.id, 'role': 'admin', 'is_super_admin': bool(adm.is_super_admin)}
                token = create_access_token(identity=ident, additional_claims={
                    'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
            c.set_cookie('access_token_cookie', token)
        clients[name] = c
    routes = route_list(app)
    responses = {}
    for rule, methods, endpoint in routes:
        if 'GET' not in methods or rule in SKIP_RULES:
            continue
        for url in concrete_urls(rule):
            for name, c in clients.items():
                r = c.get(url)
                try:
                    body = json.loads(r.get_data(as_text=True))
                    sig = hashlib.sha1(json.dumps(shape(body), sort_keys=True).encode()).hexdigest()[:12]
                except ValueError:
                    sig = 'kein-json'
                responses[f'{name} {url}'] = [r.status_code, sig]
    with open(target, 'w') as f:
        json.dump({'routes': routes, 'responses': responses}, f, indent=1, sort_keys=True)
    print(f"Abdruck gespeichert: {len(routes)} Routen, {len(responses)} Antworten -> {target}")


def compare(old_path, new_path):
    old, new = json.load(open(old_path)), json.load(open(new_path))
    problems = 0
    old_routes = {tuple(map(str, r)) for r in old['routes']}
    new_routes = {tuple(map(str, r)) for r in new['routes']}
    for r in sorted(old_routes - new_routes):
        print('  FEHLT     Route', r); problems += 1
    for r in sorted(new_routes - old_routes):
        print('  NEU       Route', r); problems += 1
    for key in sorted(set(old['responses']) | set(new['responses'])):
        a, b = old['responses'].get(key), new['responses'].get(key)
        if a != b:
            print(f'  ANDERS    {key}: vorher {a} -> nachher {b}'); problems += 1
    print(f"Vergleich: {len(new['routes'])} Routen, {len(new['responses'])} Antworten, "
          f"{problems} Abweichung(en)")
    return problems


class _Scope:
    def __init__(self, kind, parent):
        self.kind, self.parent, self.bound, self.loads = kind, parent, set(), []


def undefined_names(path):
    """Namen, die an ihrer Stelle weder definiert noch importiert sind -- MIT Gueltigkeitsbereichen (seit 2026-11-04). Vorher zaehlte ein Name als bekannt,
    sobald er IRGENDWO in der Datei vorkam: ein vergessener Import in einer Funktion fiel nicht auf, wenn eine andere Funktion ihn lokal importierte
    (so kamen `BadInput` in routes/cart.py und `timedelta` in routes/rentals.py erst im Test zutage)."""
    tree = ast.parse(open(path, encoding='utf-8').read(), filename=path)
    module = _Scope('module', None)
    scopes = [module]

    def bind_target(target, scope):
        for n in ast.walk(target):
            if isinstance(n, ast.Name):
                scope.bound.add(n.id)

    def visit(node, scope):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            scope.bound.add(node.name)
            for d in node.decorator_list:
                visit(d, scope)
            args = node.args
            for default in args.defaults + [d for d in args.kw_defaults if d is not None]:
                visit(default, scope)
            for a in args.posonlyargs + args.args + args.kwonlyargs:
                if a.annotation:
                    visit(a.annotation, scope)
            if node.returns:
                visit(node.returns, scope)
            inner = _Scope('function', scope)
            scopes.append(inner)
            for a in args.posonlyargs + args.args + args.kwonlyargs + [x for x in (args.vararg, args.kwarg) if x]:
                inner.bound.add(a.arg)
            for child in node.body:
                visit(child, inner)
            return
        if isinstance(node, ast.Lambda):
            inner = _Scope('function', scope)
            scopes.append(inner)
            for a in node.args.posonlyargs + node.args.args + node.args.kwonlyargs + [x for x in (node.args.vararg, node.args.kwarg) if x]:
                inner.bound.add(a.arg)
            for default in node.args.defaults + [d for d in node.args.kw_defaults if d is not None]:
                visit(default, scope)
            visit(node.body, inner)
            return
        if isinstance(node, ast.ClassDef):
            scope.bound.add(node.name)
            for x in node.bases + [k.value for k in node.keywords] + node.decorator_list:
                visit(x, scope)
            inner = _Scope('class', scope)
            scopes.append(inner)
            for child in node.body:
                visit(child, inner)
            return
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            inner = _Scope('function', scope)
            scopes.append(inner)
            for gen in node.generators:
                bind_target(gen.target, inner)
            for gen in node.generators:
                visit(gen.iter, inner)
                for cond in gen.ifs:
                    visit(cond, inner)
            for part in ([node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt]):
                visit(part, inner)
            return
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for a in node.names:
                if a.name == '*':
                    print(f"  {path}: 'import *' -- kann nicht geprueft werden")
                    continue
                scope.bound.add((a.asname or a.name).split('.')[0])
            return
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            module.bound.update(node.names)
            scope.bound.update(node.names)
            return
        if isinstance(node, ast.ExceptHandler):
            if node.name:
                scope.bound.add(node.name)
        if isinstance(node, ast.NamedExpr):
            scope.bound.add(node.target.id)
        if isinstance(node, ast.Name):
            if isinstance(node.ctx, (ast.Store, ast.Del)):
                scope.bound.add(node.id)
            else:
                scope.loads.append((node.id, node.lineno))
            return
        if hasattr(ast, 'MatchAs'):   # match/case erst ab Python 3.10
            if isinstance(node, (ast.MatchAs, ast.MatchStar)) and getattr(node, 'name', None):
                scope.bound.add(node.name)
            if isinstance(node, ast.MatchMapping) and node.rest:
                scope.bound.add(node.rest)
        for child in ast.iter_child_nodes(node):
            visit(child, scope)

    for stmt in tree.body:
        visit(stmt, module)

    builtin = set(dir(builtins)) | {'__file__', '__name__', '__doc__', '__spec__', '__package__', '__path__'}
    missing = set()
    for scope in scopes:
        for name, line in scope.loads:
            cur, found, first = scope, False, True
            while cur is not None:
                if (first or cur.kind != 'class') and name in cur.bound:
                    found = True
                    break
                first, cur = False, cur.parent
            if not found and name not in builtin:
                missing.add((name, line))
    return sorted(missing, key=lambda x: x[1])


def names(paths):
    total = 0
    for p in paths:
        missing = undefined_names(p)
        for name, line in missing:
            print(f'  {p}:{line}  unbekannter Name: {name}')
        total += len(missing)
    print(f"Namens-Pruefung: {len(paths)} Datei(en), {total} Problem(e)")
    return total


if __name__ == '__main__':
    if len(sys.argv) < 3 or sys.argv[1] not in ('snapshot', 'compare', 'names'):
        print(__doc__); sys.exit(2)
    cmd = sys.argv[1]
    if cmd == 'snapshot':
        snapshot(os.path.abspath(sys.argv[2]))
    elif cmd == 'compare':
        sys.exit(1 if compare(sys.argv[2], sys.argv[3]) else 0)
    else:
        sys.exit(1 if names([os.path.abspath(p) for p in sys.argv[2:]]) else 0)
