#!/usr/bin/env python3
"""Schreib-Sonde (2026-10-21, GESAMTPRUEFUNG § 7): ruft JEDE aendernde Route (POST/PATCH/PUT/DELETE) mit Nummern von
Dingen auf, die Anna (Nutzerin 2) NICHT gehoeren -- Lenas Ausleihe mit Max, Max' Anzeige, fremde Projekte, Chats,
Personen -- und meldet jede Antwort 2xx. Treffer sind Kandidaten fuer fehlende Rechte-Pruefungen und werden von Hand
bewertet (manche Routen sind fuer alle gedacht, z. B. Melden, Kontakt).

NUR LOKAL. Sichert die Datenbank vorher und stellt sie danach wieder her (auch nach einem Absturz).
Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/write_probe.py
"""
import atexit
import os
import re
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone

sys.path.insert(0, '.')
if os.environ.get('FLASK_ENV') == 'production' or not os.path.exists('instance/app.db'):
    sys.exit('Nur lokal im Ordner EquipMe/server/ ausfuehren.')
_backup_path = os.path.join(tempfile.mkdtemp(), 'app_backup.db')
with sqlite3.connect('instance/app.db') as _src, sqlite3.connect(_backup_path) as _bak:
    _src.backup(_bak)


def _restore():
    with sqlite3.connect(_backup_path) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)
    print('Lokale Datenbank wieder auf den Stand vor dem Test zurueckgesetzt.')


atexit.register(_restore)

from app import app, db  # noqa: E402
from config import limiter  # noqa: E402
from flask_jwt_extended import create_access_token, get_csrf_token  # noqa: E402
from models import Cart, CartItem, Equipment, Project, RentalAgreement, Thread  # noqa: E402

limiter.enabled = False
ANNA, LENA, OWNER = 2, 6, 1
SKIP = {'/login', '/logout', '/login/2fa', '/login/2fa/setup', '/login/2fa/activate', '/users', '/forgot-password',
        '/resend-verification-email-public', '/analytics/event', '/contact/form', '/csp-report',
        '/logout/others'}   # /logout/others beendet Annas Sitzung -> alle spaeteren Aufrufe waeren 401

with app.app_context():
    eq = Equipment.query.filter_by(owner_id=OWNER, is_active=True).first()
    cart = Cart(user_id=LENA, cart_name='Sonde', cart_status='open')
    db.session.add(cart)
    db.session.flush()
    item = CartItem(cart_id=cart.id, equipment_id=eq.id, quantity=1)
    db.session.add(item)
    db.session.flush()
    ag = RentalAgreement(cart_item_id=item.id, user_id=LENA, owner_id=OWNER, agreement_status='active', owner_decision='accept',
                         user_decision='accept', rental_start_date='2026-11-01', rental_end_date='2026-11-03')
    db.session.add(ag)
    db.session.commit()
    foreign_projects = [p.id for p in Project.query.filter(Project.user_id != ANNA).limit(3).all()]
    foreign_threads = [t.id for t in Thread.query.limit(5).all()]
    targets = sorted({ag.id, eq.id, item.id, cart.id, LENA, OWNER, *foreign_projects, *foreign_threads})
    tok = create_access_token(identity={'id': ANNA, 'role': 'user', 'is_super_admin': False},
                              additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
    headers = {'X-CSRF-TOKEN': get_csrf_token(tok)}

anna = app.test_client()
anna.set_cookie('access_token_cookie', tok)
hits, errors, calls = [], [], 0
for rule in sorted(app.url_map.iter_rules(), key=lambda r: r.rule):
    if rule.rule in SKIP or rule.rule.startswith('/admin') or '<int:' not in rule.rule:
        continue
    for method in sorted(m for m in rule.methods if m in ('POST', 'PATCH', 'PUT', 'DELETE')):
        for target in targets:
            url = re.sub(r'<int:\w+>', str(target), rule.rule)
            url = re.sub(r'<(?:string:)?\w+>', 'x', url)
            calls += 1
            try:
                r = anna.open(url, method=method, json={}, headers=headers)
            except Exception as exc:  # noqa: BLE001
                errors.append(f'{method} {url} -> {type(exc).__name__}: {str(exc)[:80]}')
                with app.app_context():
                    db.session.rollback()
                continue
            if r.status_code >= 500:
                errors.append(f'{method} {url} -> {r.status_code}')
            elif 200 <= r.status_code < 300:
                hits.append(f'{method:6} {url:55} {r.status_code} {r.get_data(as_text=True)[:90]!r}')

# Zweiter Durchgang: Routen ohne Nummer in der Adresse, fremde Nummern im Inhalt (wie der Favoriten-Fehler F39)
body = {'agreement_id': ag.id, 'equipment_id': eq.id, 'user_id': LENA, 'owner_id': OWNER, 'cart_id': cart.id,
        'cart_item_id': item.id, 'project_id': (foreign_projects or [0])[0], 'thread_id': (foreign_threads or [0])[0],
        'id': ag.id}
for rule in sorted(app.url_map.iter_rules(), key=lambda r: r.rule):
    if rule.rule in SKIP or rule.rule.startswith('/admin') or '<' in rule.rule:
        continue
    for method in sorted(m for m in rule.methods if m in ('POST', 'PATCH', 'PUT', 'DELETE')):
        calls += 1
        try:
            r = anna.open(rule.rule, method=method, json=body, headers=headers)
        except Exception as exc:  # noqa: BLE001
            errors.append(f'{method} {rule.rule} (Inhalt) -> {type(exc).__name__}: {str(exc)[:80]}')
            with app.app_context():
                db.session.rollback()
            continue
        if r.status_code >= 500:
            errors.append(f'{method} {rule.rule} (Inhalt) -> {r.status_code}')
        elif 200 <= r.status_code < 300:
            hits.append(f'{method:6} {rule.rule + " (Inhalt)":55} {r.status_code} {r.get_data(as_text=True)[:90]!r}')

# Dritter Durchgang (F52, 2026-10-21): Inhalt ist kein JSON-Objekt (Liste, Zahl, Text) -> darf nie 500 sein
for rule in sorted(app.url_map.iter_rules(), key=lambda r: r.rule):
    if rule.rule in SKIP or rule.rule.startswith('/admin'):
        continue
    url = re.sub(r'<(?:string:)?\w+>', 'x', re.sub(r'<int:\w+>', str(ag.id), rule.rule))
    for method in sorted(m for m in rule.methods if m in ('POST', 'PATCH', 'PUT', 'DELETE')):
        for odd in ([1, 2], 7, 'text', None):
            calls += 1
            try:
                r = anna.open(url, method=method, json=odd, headers=headers)
            except Exception as exc:  # noqa: BLE001
                errors.append(f'{method} {url} (Inhalt {odd!r}) -> {type(exc).__name__}: {str(exc)[:80]}')
                with app.app_context():
                    db.session.rollback()
                continue
            if r.status_code >= 500:
                errors.append(f'{method} {url} (Inhalt {odd!r}) -> {r.status_code}')

print(f'{calls} Aufrufe als Anna mit fremden Nummern.')
if errors:
    print(f'\n{len(errors)} Serverfehler:')
    for e in sorted(set(errors)):
        print('  ' + e)
print(f'\n{len(hits)} Antworten 2xx (von Hand pruefen):')
for h in hits:
    print('  ' + h)
