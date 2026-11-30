#!/usr/bin/env python3
"""Text-Methoden auf Werten vom Client (6.11.2026, Funde F229-F232): rein STATISCH (liest nur Quelltext, startet die App nicht, kein Netz, keine Datenbank).

Der Fehler: `(data.get('feld') or '').strip()` stuerzt mit AttributeError ab (500), wenn statt Text eine Zahl, Liste oder ein Objekt kommt -- die Oberflaeche sendet das
nie, jedes Skript schon. `x in DICT` (unhashbar) und `len(5)` / `5 > 'a'` / `range([1])` sind dieselbe Art Fehler. Dynamische Sonden (field_probe, fuzz_probe) finden
das nur auf Wegen, die sie kennen; dieser Scan liest ALLE Routen und Kern-Module (server/routes/*.py, server/core/*.py).

Wie gesucht wird (einfacher Datenfluss je Funktion):
  Quelle   request.get_json(...), request.json und Parameter namens data/payload/body/changes/application/app_data; davon .get(..)/[..], Schleifenvariablen und
           Comprehensions darueber (`for item in reports`, `.items()`/`.values()`; Schluessel sind Text), verschachtelte Werte (`rep = item.get('x')` -> `rep.get('y')`) und
           Namen, denen so ein Wert zugewiesen wurde (request.args/form sind immer Text und zaehlen nicht).
  Senke    Text-Methode (strip, lower, split, replace, startswith ...) oder len() auf so einem Wert; Ordnungs-Vergleich (<, >), Rechnen, range/abs/round/min/max/sum,
           set()/frozenset()/sorted(); Nachschlagen in einer dict/set-Konstante des Moduls (`x in KINDS`, `KINDS[x]`, `KINDS.get(x)`): eine Liste oder ein Objekt ist
           nicht hashbar (TypeError). Gleiche Namen mit anderem Typ in anderen Dateien (LEVELS, KINDS) zaehlen nicht.
  Schutz   ein `isinstance(<derselbe Wert>, ...)` irgendwo in der Funktion; `data['x']` und `data.get('x')` gelten als derselbe Wert. str(...), int(...), clean_text(...)
           u. a. liefern keinen Client-Wert mehr (Aufruf = bereinigt). `x = (x or '').strip()` schuetzt NICHT -- nur `x = str(x)`, `clean_text(x)` oder `... if isinstance(x, str) else ...`.
  Ein Schritt weiter: ruft eine Funktion eine Text-Methode auf ihrem Parameter auf (ohne isinstance, ohne ihn vorher neu zu belegen) und bekommt irgendwo einen Client-Wert
           uebergeben, ist auch das ein Fund (so fanden wir clean_body, normalize und _csp_source).
Ein Fund heisst: davor `isinstance(wert, str)` pruefen oder `str(wert)` / `clean_text(wert)` verwenden -- oder die Hilfsfunktion selbst gegen Nicht-Text absichern.
Kein Ausnahme-Verzeichnis: ein Wert, den eine ANDERE Funktion vorher prueft, bekommt `str(..)` (der Scan ist nicht flussgenau und folgt Aufrufen nur eine Stufe, nur nach dem Namen).
Aufruf (im Ordner EquipMe/server/):  ./venv311/bin/python ../tools/text_scan_check.py
"""
import ast
import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parent.parent / 'server'
STR_METHODS = {'strip', 'lstrip', 'rstrip', 'lower', 'upper', 'casefold', 'title', 'capitalize', 'split', 'rsplit', 'splitlines', 'replace', 'startswith',
               'endswith', 'encode', 'isdigit', 'isalpha', 'format', 'join', 'partition', 'find', 'count', 'zfill', 'ljust'}
CLIENT_DICTS = {'data', 'payload', 'body', 'changes', 'application', 'app_data'}
ORDER_OPS = (ast.Lt, ast.LtE, ast.Gt, ast.GtE)
MATH_OPS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.FloorDiv, ast.Pow)
MATH_CALLS = {'range', 'abs', 'round', 'min', 'max', 'sum', 'timedelta', 'set', 'frozenset', 'sorted'}
CONSTS = {}    # Pfad -> {Name: True, wenn die Modul-Konstante ein dict/set ist} (gefuellt in scan_sources)
IMPORTS = {}   # Pfad -> {Name in dieser Datei: (Pfad der Quelldatei, Originalname)} fuer `from core.orgs import KINDS as X`
results = []


def check(label, cond, detail=''):
    cond = bool(cond)
    results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {str(detail)[:400]}'))


def src(node):
    try:
        return ast.unparse(node)
    except Exception:  # noqa: BLE001
        return '?'


def canon(node):
    """Ausdruck als Text; data['x'] und data.get('x') zaehlen als derselbe Wert (ein isinstance auf das eine schuetzt auch das andere)."""
    if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant):
        return f'{src(node.value)}[{node.slice.value!r}]'
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'get' and node.args and isinstance(node.args[0], ast.Constant):
        return f'{src(node.func.value)}[{node.args[0].value!r}]'
    return src(node)


def is_json_source(node):
    if isinstance(node, ast.BoolOp):
        return any(is_json_source(v) for v in node.values)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'get_json':
        return True
    return isinstance(node, ast.Attribute) and node.attr == 'json' and isinstance(node.value, ast.Name) and node.value.id == 'request'


def functions(tree):
    return [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]


def guarded_in(fn):
    out = set()
    for node in ast.walk(fn):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'isinstance' and node.args:
            out.add(canon(node.args[0]))
    return out


SAFE_CALLS = {'str', 'int', 'float', 'bool', 'clean_text', 'record_id'}


def sanitizes(value, name):
    """Macht diese Zuweisung an `name` aus einem beliebigen Wert Text/Zahl? (`x = str(x or '')`, `x = re.sub(.., str(x))`, `x = x.strip() if isinstance(x, str) else ''`)
    -- `x = (x or '').strip()` NICHT: das ist gerade der Fehler."""
    for n in ast.walk(value):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in SAFE_CALLS and any(
                isinstance(m, ast.Name) and m.id == name for arg in n.args for m in ast.walk(arg)):
            return True
    return isinstance(value, ast.IfExp) and any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'isinstance' for n in ast.walk(value.test))


def unsafe_params(sources):
    """Funktionsname -> {Parametername: Position}: Parameter, auf dem eine Text-Methode/len() aufgerufen wird, ohne isinstance und ohne Neu-Belegung."""
    unsafe = {}
    for tree in sources.values():
        for fn in functions(tree):
            params = [a.arg for a in fn.args.args if a.arg not in ('self', 'cls')]
            guarded = guarded_in(fn)
            assigned = {t.id for node in ast.walk(fn) if isinstance(node, ast.Assign) for t in node.targets if isinstance(t, ast.Name) and sanitizes(node.value, t.id)}
            bad = {}
            for node in ast.walk(fn):
                recv = None
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in STR_METHODS:
                    recv = node.func.value
                elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'len' and node.args:
                    recv = node.args[0]
                if recv is None:
                    continue
                for v in (recv.values if isinstance(recv, ast.BoolOp) else [recv]):
                    if isinstance(v, ast.Name) and v.id in params and v.id not in guarded and v.id not in assigned:
                        bad[v.id] = params.index(v.id)
            if bad:
                unsafe.setdefault(fn.name, {}).update(bad)
    return unsafe


def scan_function(fn, unsafe, path=''):
    """Funde einer Funktion: Liste (Zeile, Funktion, Text)."""
    roots = {a.arg for a in fn.args.args if a.arg in CLIENT_DICTS}   # ganzer JSON-Koerper (dict, Liste oder sonst was)
    nested = set()                                                    # daraus abgeleitete Werte (beliebiger Typ)
    guarded = guarded_in(fn)

    def is_root(e):
        if isinstance(e, ast.Name):
            return e.id in roots
        if is_json_source(e):
            return True
        return isinstance(e, ast.BoolOp) and any(is_root(v) for v in e.values)

    def tainted(e):
        return is_root(e) or is_value(e)

    def is_value(e):
        """Wert, der aus dem Koerper abgeleitet ist (.get/[]/Schleifenvariable/Namen dafuer)."""
        if isinstance(e, ast.Name):
            return e.id in nested
        if isinstance(e, ast.Call) and isinstance(e.func, ast.Attribute) and e.func.attr in ('get', 'pop') and tainted(e.func.value):
            return True
        if isinstance(e, ast.Subscript) and tainted(e.value):
            return True
        if isinstance(e, ast.BoolOp):
            return any(is_value(v) for v in e.values)
        return isinstance(e, ast.IfExp) and any(is_value(b) or is_root(b) for b in (e.body, e.orelse))

    def unguarded_value(e):
        """Der Client-Wert hinter e (bei `x or ''` der Wert x) -- oder None, wenn kein Client-Wert oder durch isinstance geschuetzt."""
        inner = e
        if isinstance(e, ast.BoolOp):
            candidates = [v for v in e.values if is_value(v)]
            inner = candidates[0] if candidates else e
        if not is_value(inner):
            return None
        if canon(inner) in guarded or (isinstance(inner, ast.Name) and inner.id in guarded):
            return None
        return inner

    def bind(target, source):
        """Schleifenvariable/Comprehension: Elemente eines Client-Werts sind selbst Client-Werte (.items(): nur der Wert, .keys()/Schluessel sind Text)."""
        if isinstance(source, ast.Call) and isinstance(source.func, ast.Attribute) and source.func.attr in ('items', 'values', 'keys') and tainted(source.func.value):
            if source.func.attr == 'keys':
                return
            if source.func.attr == 'items' and isinstance(target, ast.Tuple) and len(target.elts) == 2 and isinstance(target.elts[1], ast.Name):
                nested.add(target.elts[1].id)
            elif source.func.attr == 'values' and isinstance(target, ast.Name):
                nested.add(target.id)
            return
        if is_root(source) and not isinstance(source, ast.Subscript):
            return   # `for key in data:` liefert die Schluessel -- immer Text
        if isinstance(target, ast.Name) and (is_value(source) or (isinstance(source, ast.Subscript) and tainted(source.value))):
            nested.add(target.id)

    for _ in range(2):   # zweimal: Zuweisungen und Schleifen koennen voneinander abhaengen
        for node in ast.walk(fn):
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                if is_root(node.value):
                    roots.add(node.targets[0].id)
                elif is_value(node.value):
                    nested.add(node.targets[0].id)
            elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Tuple) and isinstance(node.value, ast.Tuple):
                for target, value in zip(node.targets[0].elts, node.value.elts):
                    if isinstance(target, ast.Name) and is_value(value):
                        nested.add(target.id)
            elif isinstance(node, (ast.For, ast.comprehension)):
                bind(node.target, node.iter)

    hits = []
    for node in ast.walk(fn):
        recv = None
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in STR_METHODS:
            recv = node.func.value
            if unguarded_value(recv) is not None:
                shown = f'({src(recv)})' if isinstance(recv, ast.BoolOp) else src(recv)
                hits.append((node.lineno, fn.name, f'{shown}.{node.func.attr}()'))
            continue
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'len' and node.args:
            if unguarded_value(node.args[0]) is not None:
                hits.append((node.lineno, fn.name, f'len({src(node.args[0])})'))
            continue
        if isinstance(node, ast.Compare) and any(isinstance(o, (ast.In, ast.NotIn)) for o in node.ops):
            for comparator in node.comparators:
                name = comparator.id if isinstance(comparator, ast.Name) else comparator.attr if isinstance(comparator, ast.Attribute) else None
                if is_hash_const(path, name) and unguarded_value(node.left) is not None:
                    hits.append((node.lineno, fn.name, f'in {name}: {src(node)[:80]} (Liste/Objekt = unhashbar)'))
        if isinstance(node, ast.Subscript) and unguarded_value(node.slice) is not None:
            base = node.value.id if isinstance(node.value, ast.Name) else node.value.attr if isinstance(node.value, ast.Attribute) else None
            if is_hash_const(path, base):
                hits.append((node.lineno, fn.name, f'{base}[...]: {src(node)[:80]}'))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ('get', 'pop') and node.args:
            base = node.func.value.id if isinstance(node.func.value, ast.Name) else node.func.value.attr if isinstance(node.func.value, ast.Attribute) else None
            if is_hash_const(path, base) and unguarded_value(node.args[0]) is not None:
                hits.append((node.lineno, fn.name, f'{base}.{node.func.attr}(...): {src(node)[:80]}'))
        operands, what = [], None
        if isinstance(node, ast.Compare) and any(isinstance(o, ORDER_OPS) for o in node.ops):
            operands, what = [node.left] + list(node.comparators), 'Vergleich'
        elif isinstance(node, ast.BinOp) and isinstance(node.op, MATH_OPS):
            operands, what = [node.left, node.right], 'Rechnung'
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in MATH_CALLS and node.args:
            operands, what = list(node.args), node.func.id
        if operands and any(unguarded_value(o) is not None for o in operands):
            hits.append((node.lineno, fn.name, f'{what}: {src(node)[:90]}'))
            continue
        if isinstance(node, ast.Call):   # ein Schritt weiter: Hilfsfunktion, die ihren Parameter ungeprueft als Text benutzt
            callee = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else None
            if callee in unsafe:
                for position, arg in enumerate(node.args):
                    if position in unsafe[callee].values() and unguarded_value(arg) is not None:
                        hits.append((node.lineno, fn.name, f'{callee}({src(arg)}): der Parameter wird ohne Pruefung als Text benutzt'))
                for keyword in node.keywords:
                    if keyword.arg in unsafe[callee] and unguarded_value(keyword.value) is not None:
                        hits.append((node.lineno, fn.name, f'{callee}({keyword.arg}={src(keyword.value)}): der Parameter wird ohne Pruefung als Text benutzt'))
    return hits


def collect_consts(trees):
    out = {}
    for path, tree in trees.items():
        found = {}
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                v = node.value
                found[node.targets[0].id] = isinstance(v, (ast.Dict, ast.Set, ast.DictComp, ast.SetComp)) or (
                    isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and v.func.id in ('dict', 'set', 'frozenset'))
        out[path] = found
    return out


def collect_imports(trees):
    out = {}
    for path, tree in trees.items():
        found = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                target = node.module.replace('.', '/') + '.py'
                for alias in node.names:
                    found[alias.asname or alias.name] = (target, alias.name)
        out[path] = found
    return out


def is_hash_const(path, name):
    """Ist `name` hier ein dict/set? Erst die eigene Datei, dann die Quelle des Imports (`from core.orgs import KINDS`), zuletzt alle Dateien mit diesem Namen
    (bei `modul.NAME`): gleiche Namen mit anderem Typ (LEVELS, KINDS) in anderen Dateien zaehlen so nicht."""
    if name is None:
        return False
    local = CONSTS.get(path, {})
    if name in local:
        return local[name]
    source = IMPORTS.get(path, {}).get(name)
    if source and source[1] in CONSTS.get(source[0], {}):
        return CONSTS[source[0]][source[1]]
    kinds = [d[name] for d in CONSTS.values() if name in d]
    return bool(kinds) and all(kinds)


def scan_sources(sources):
    """sources: {Pfad: Quelltext} -> sortierte Liste (Pfad, Zeile, Funktion, Text)."""
    trees = {path: ast.parse(code) for path, code in sources.items()}
    unsafe = unsafe_params(trees)
    CONSTS.clear()
    CONSTS.update(collect_consts(trees))
    IMPORTS.clear()
    IMPORTS.update(collect_imports(trees))
    found = set()
    for path, tree in trees.items():
        for fn in functions(tree):
            for line, name, text in scan_function(fn, unsafe, path):
                found.add((path, line, name, text))
    return sorted(found)


# ------------------------------------------------------------------------------------------------ 1. Der Scan erkennt, was er erkennen soll (Selbsttest)
print('== 1. Selbsttest des Scans (er muss die bekannten Muster finden -- sonst waere "keine Funde" wertlos) ==')
PRELUDE = 'from flask import request\n'
cases = {
    'Text-Methode auf Client-Wert': (PRELUDE + "def a():\n    data = request.get_json() or {}\n    return (data.get('t') or '').lower()\n", 1),
    'Text-Methode ueber Namen': (PRELUDE + "def a():\n    data = request.get_json() or {}\n    t = data['t']\n    return t.strip()\n", 1),
    'len() auf Client-Wert': (PRELUDE + "def a():\n    data = request.get_json() or {}\n    return len(data.get('l'))\n", 1),
    'Ordnungs-Vergleich': (PRELUDE + "def a():\n    data = request.get_json() or {}\n    n = data.get('n')\n    return n > 5\n", 1),
    'Rechnung': (PRELUDE + "def a():\n    data = request.get_json() or {}\n    return data['m'] + 1\n", 1),
    'range()': (PRELUDE + "def a():\n    data = request.get_json() or {}\n    return range(data.get('k'))\n", 1),
    'Parameter data': ("def clean(data):\n    return data['title'].strip()\n", 1),
    'Hilfsfunktion mit ungeprueftem Parameter': ("def helper(text):\n    return (text or '').strip()\n" + PRELUDE
                                                  + "def a():\n    data = request.get_json() or {}\n    return helper(data.get('x'))\n", 1),
    'isinstance schuetzt (get und [] sind derselbe Wert)': (PRELUDE + "def a():\n    data = request.get_json() or {}\n    if not isinstance(data.get('t'), str):\n        return 1\n    return data['t'].strip()\n", 0),
    'isinstance auf den Namen': (PRELUDE + "def a():\n    data = request.get_json() or {}\n    t = data.get('t')\n    if isinstance(t, str):\n        return t.strip()\n", 0),
    'str() davor': (PRELUDE + "def a():\n    data = request.get_json() or {}\n    return str(data.get('t') or '').strip()\n", 0),
    'Hilfsfunktion mit isinstance': ("def helper(text):\n    return text.strip() if isinstance(text, str) else ''\n" + PRELUDE
                                     + "def a():\n    data = request.get_json() or {}\n    return helper(data.get('x'))\n", 0),
    'Abfrage-Parameter (immer Text)': (PRELUDE + "def a():\n    return (request.args.get('q') or '').strip()\n", 0),
    'x in dict-Konstante': (PRELUDE + "KINDS = {'a': 1}\ndef a():\n    data = request.get_json() or {}\n    return data.get('k') in KINDS\n", 1),
    'dict-Konstante[x]': (PRELUDE + "KINDS = {'a': 1}\ndef a():\n    data = request.get_json() or {}\n    return KINDS[data.get('k')]\n", 1),
    'dict-Konstante.get(x)': (PRELUDE + "KINDS = {'a': 1}\ndef a():\n    data = request.get_json() or {}\n    return KINDS.get(data.get('k'), 0)\n", 1),
    'set(x) und sorted(x)': (PRELUDE + "def a():\n    data = request.get_json() or {}\n    return set(data.get('ids')), sorted(data.get('ids'))\n", 2),
    'x in dict-Konstante mit isinstance davor': (PRELUDE + "KINDS = {'a': 1}\ndef a():\n    data = request.get_json() or {}\n    k = data.get('k')\n    return isinstance(k, str) and k in KINDS\n", 0),
    'x in Tupel-Konstante (nicht hashen)': (PRELUDE + "KINDS = ('a', 'b')\ndef a():\n    data = request.get_json() or {}\n    return data.get('k') in KINDS\n", 0),
    'str(x) in dict-Konstante': (PRELUDE + "KINDS = {'a': 1}\ndef a():\n    data = request.get_json() or {}\n    return str(data.get('k')) in KINDS\n", 0),
}
# gleicher Name, anderer Typ in einer anderen Datei (LEVELS/KINDS): zaehlt nur die eigene Datei bzw. die Quelle des Imports
imported = {'core/orgs.py': "KINDS = {'a': 1}\n", 'core/other.py': "KINDS = ('a', 'b')\n",
            'routes/r.py': PRELUDE + "from core.orgs import KINDS as K\ndef a():\n    data = request.get_json() or {}\n    return data.get('k') in K\n"}
two_files = {'one.py': PRELUDE + "LEVELS = ('a', 'b')\ndef a():\n    data = request.get_json() or {}\n    return data.get('k') in LEVELS\n",
             'two.py': "LEVELS = {1: 'x'}\n"}
for label, (code, expected) in cases.items():
    hits = scan_sources({'t.py': code})
    check(f'{label}: {expected} Fund(e)', len(hits) == expected, hits)
hits = scan_sources(two_files)
check('Gleicher Name, anderer Typ in anderer Datei (Tupel hier, dict dort): 0 Fund(e)', not hits, hits)
hits = scan_sources(imported)
check('Import mit Alias (`from core.orgs import KINDS as K`, dort ein dict; in einer anderen Datei gleichen Namens ein Tupel): 1 Fund', len(hits) == 1, hits)

# ------------------------------------------------------------------------------------------------ 2. Der echte Quelltext
print('\n== 2. server/routes/*.py und server/core/*.py: keine Text-Methode auf ungeprueften Client-Werten ==')
files = sorted(list((SERVER / 'routes').glob('*.py')) + list((SERVER / 'core').glob('*.py')))
sources = {str(p.relative_to(SERVER)): p.read_text(encoding='utf-8') for p in files}
check(f'Quelltext gelesen ({len(sources)} Dateien, mehr als 60)', len(sources) > 60, len(sources))
hits = scan_sources(sources)
for path, line, name, text in hits:
    print(f'       {path}:{line}  {name}  {text}')
check('Keine Funde (sonst: isinstance(wert, str) davor, str()/clean_text() verwenden oder die Hilfsfunktion absichern)', not hits, f'{len(hits)} Funde, siehe oben')

print(f"\n{sum(results)}/{len(results)} OK")
sys.exit(0 if all(results) else 1)
