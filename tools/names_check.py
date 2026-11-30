#!/usr/bin/env python3
"""Vergessene Importe und Tippfehler in Namen (4.11.2026): jeder Name im Server-Code muss an seiner Stelle definiert oder importiert sein.
OHNE Netz, nur Dateien lesen (pyflakes ist nicht installiert; die Pruefung ist `undefined_names` aus refactor_check.py, jetzt MIT Gueltigkeitsbereichen).
Anlass: `BadInput` (routes/cart.py) und `timedelta` (routes/rentals.py) fehlten -- die alte Pruefung hielt einen Namen fuer bekannt, sobald er IRGENDWO in
der Datei vorkam (z. B. lokal in einer anderen Funktion importiert); beides fiel erst im Test auf, also im schlimmsten Fall erst im Betrieb.
Selbsttest zuerst (die Pruefung muss die bekannten Fehlerarten wirklich finden), dann alle Dateien in server/core, server/routes und server/*.py.
Aufruf (aus jedem Ordner):  python3 tools/names_check.py
"""
import glob
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from refactor_check import undefined_names  # noqa: E402

results = []


def check(label, cond, detail=''):
    cond = bool(cond)
    results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {str(detail)[:300]}'))


def names_in(source):
    with tempfile.NamedTemporaryFile('w', suffix='.py', delete=False, dir=tempfile.mkdtemp(), encoding='utf-8') as handle:
        handle.write(source)
    return sorted(name for name, _ in undefined_names(handle.name))


print('\n== Selbsttest: die Pruefung findet die bekannten Fehlerarten ==')
check('Name, der nirgends definiert ist', names_in('def f():\n    return nirgends\n') == ['nirgends'])
check('Import nur in einer ANDEREN Funktion (der Fall timedelta)', names_in('def a():\n    from datetime import timedelta\n    return timedelta(1)\ndef b():\n    return timedelta(2)\n') == ['timedelta'])
check('Name in "except X:" nirgends importiert (der Fall BadInput)', names_in('def f():\n    try:\n        pass\n    except BadInput:\n        pass\n') == ['BadInput'])
check('Klassen-Variable ist in Methoden NICHT sichtbar', names_in('class K:\n    x = 1\n    def m(self):\n        return x\n') == ['x'])
check('Kein Fehlalarm: Parameter, Schleifen, Vergleichs-Ausdruecke, lambda, with, except-Name, global, Dekorator, Standardwerte',
      names_in('import os\nGLOB = 1\ndef f(a, *b, c=GLOB, **d):\n    global NEU\n    NEU = 2\n    for i in range(3):\n        pass\n    with open(os.devnull) as fh:\n        pass\n'
               '    try:\n        pass\n    except ValueError as exc:\n        print(exc)\n    return [x for x in b if x], (lambda q: q + a)(1), NEU, fh, i, c, d\n'
               '@f\ndef g(p=GLOB):\n    return p\n') == [])
check('Kein Fehlalarm: Name erst spaeter im Modul definiert, aber in einer Funktion benutzt', names_in('def f():\n    return SPAETER\nSPAETER = 1\n') == [])

print('\n== Server-Code ==')
root = os.path.join(os.path.dirname(HERE), 'server')
files = sorted(glob.glob(os.path.join(root, 'core', '*.py')) + glob.glob(os.path.join(root, 'routes', '*.py')) + glob.glob(os.path.join(root, '*.py'))
               + glob.glob(os.path.join(root, 'payments', '*.py')))
problems = []
for path in files:
    for name, line in undefined_names(path):
        problems.append(f'{os.path.relpath(path, root)}:{line} {name}')
check(f'{len(files)} Dateien ohne unbekannte Namen', not problems, problems[:5])
tools = sorted(glob.glob(os.path.join(HERE, '*.py')))
tool_problems = []
for path in tools:
    for name, line in undefined_names(path):
        tool_problems.append(f'tools/{os.path.basename(path)}:{line} {name}')
check(f'{len(tools)} Prüfskripte in tools/ ohne unbekannte Namen', not tool_problems, tool_problems[:5])

print(f"\n{sum(results)}/{len(results)} OK")
sys.exit(0 if all(results) else 1)
