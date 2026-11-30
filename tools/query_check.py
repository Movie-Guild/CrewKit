#!/usr/bin/env python3
"""N+1-Waechter (Audit F141, 30.10.2026): Die Zahl der Datenbank-Abfragen darf bei den schwersten Antworten NICHT mit der Datenmenge
wachsen. NUR LOKAL. Sichert die Datenbank vorher und stellt sie danach wieder her.

Vorher: /check_session einer Person mit 10 Anfragen = 142 Abfragen, einer Institution mit 10 Geraeten = 168, /user/<id>/cart = 146,
/projects = 198 -- je Zeile eine Abfrage (sqlalchemy-serializer laedt jede Beziehung einzeln nach). Jetzt laden core/loading.py und die
Aufrufer die Beziehungen je Ebene in einer Abfrage vor. Die Reihe legt mehr Daten an (Anfragen mit Kommentaren/Aenderungen/Berichten,
Geraete, Projekte) und prueft, dass die Abfrage-Zahl dabei fast gleich bleibt (Zuwachs <= 1 je neuer Zeile statt 6-10).

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/query_check.py
Empfindlichkeit pruefen (muss FEHLSCHLAGEN):  CREWKIT_OHNE_VORLADEN=1 ./venv/bin/python ../tools/query_check.py
"""
import atexit
import os
import sqlite3
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone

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
from models import (AgreementComment, Cart, CartItem, ConditionReport, Equipment, RentalAgreement, RentalChange)  # noqa: E402
from sqlalchemy import event  # noqa: E402
from sqlalchemy.engine import Engine  # noqa: E402

import core.loading as loading  # noqa: E402

if os.environ.get('CREWKIT_OHNE_VORLADEN') == '1':     # Gegenprobe: ohne Vorladen muss diese Reihe rot werden
    for name in ('user_session_options', 'owner_session_options', 'cart_options', 'incoming_agreement_options'):
        setattr(loading, name, lambda: [])
    loading.preload_projects = lambda session, projects: {}
    loading.preload_people = lambda session, ids: None
    import routes.auth as _auth
    import routes.projects as _projects
    _projects.preload_projects = loading.preload_projects

limiter.enabled = False
results = []
counter = {'n': 0}


@event.listens_for(Engine, 'before_cursor_execute')
def _count(conn, cursor, statement, parameters, context, executemany):
    counter['n'] += 1


def check(label, cond, detail=''):
    cond = bool(cond)
    results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {str(detail)[:300]}'))


def client(kind, pid):
    c = app.test_client()
    with app.app_context():
        tok = create_access_token(identity={'id': pid, 'role': kind, 'is_super_admin': False},
                                  additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
        headers = {'X-CSRF-TOKEN': get_csrf_token(tok)}
    c.set_cookie('access_token_cookie', tok)
    return c, headers


def queries(c, path):
    counter['n'] = 0
    r = c.get(path)
    return counter['n'], r


anna, anna_h = client('user', 2)
max_, _ = client('owner', 1)
guest = app.test_client()

# ---------- A. Nutzerkonto: /check_session und /user/<id>/cart ----------
print('\n== Nutzerkonto (Anna): Anfragen mit Kommentaren, Aenderungen, Zustandsberichten ==')
base_session, r = queries(anna, '/check_session')
base_cart, r2 = queries(anna, '/user/2/cart')
size_session, size_cart = len(r.get_data()), len(r2.get_data())
with app.app_context():
    equipment = Equipment.query.filter(Equipment.owner_id == 1, Equipment.is_active.is_(True)).first()
    cart = Cart(user_id=2, cart_name='N+1-Pruefung', cart_status='open')
    db.session.add(cart)
    db.session.flush()
    NEW = 8
    for i in range(NEW):
        item = CartItem(cart_id=cart.id, equipment_id=equipment.id, quantity=1)
        db.session.add(item)
        db.session.flush()
        agreement = RentalAgreement(cart_item_id=item.id, user_id=2, owner_id=equipment.owner_id, agreement_status='in-progress',
                                    owner_decision='pending', user_decision='created',
                                    rental_start_date=(date.today() + timedelta(days=40 + 3 * i)).isoformat(),
                                    rental_end_date=(date.today() + timedelta(days=41 + 3 * i)).isoformat())
        db.session.add(agreement)
        db.session.flush()
        db.session.add_all([AgreementComment(agreement_id=agreement.id, user_id=2, comment=f'Frage {i}'),
                            ConditionReport(agreement_id=agreement.id, phase='pickup', created_by='user', notes=f'Zustand {i}'),
                            RentalChange(agreement_id=agreement.id, proposed_by='user', note=f'Aenderung {i}')])
    db.session.commit()
more_session, r = queries(anna, '/check_session')
more_cart, r2 = queries(anna, '/user/2/cart')
check(f'/check_session: {NEW} Anfragen mehr -> Antwort groesser ({size_session} -> {len(r.get_data())} Bytes)', len(r.get_data()) > size_session)
check(f'/check_session: Abfragen {base_session} -> {more_session} (Zuwachs <= {NEW}, vorher {NEW * 6} und mehr)', more_session - base_session <= NEW,
      (base_session, more_session))
check(f'/user/2/cart: Antwort groesser ({size_cart} -> {len(r2.get_data())} Bytes)', len(r2.get_data()) > size_cart)
check(f'/user/2/cart: Abfragen {base_cart} -> {more_cart} (Zuwachs <= {NEW})', more_cart - base_cart <= NEW, (base_cart, more_cart))
check('/check_session: weniger als 100 Abfragen bei 18 Anfragen (vorher ueber 250)', more_session < 100, more_session)

# ---------- B. Anbieter-Konto / Institution: viele Geraete ----------
print('\n== Anbieter-Konto (Max): viele Geraete ==')
base_owner, r = queries(max_, '/check_session')
size_owner = len(r.get_data())
with app.app_context():
    template = Equipment.query.filter(Equipment.owner_id == 1, Equipment.is_active.is_(True)).first()
    columns = [c.name for c in Equipment.__table__.columns if c.name != 'id']
    for i in range(NEW):
        copy = Equipment(**{name: getattr(template, name) for name in columns})
        copy.name = f'{template.name} N+1 {i}'
        db.session.add(copy)
    db.session.commit()
more_owner, r = queries(max_, '/check_session')
check(f'Anbieter /check_session: {NEW} Geraete mehr -> Antwort groesser ({size_owner} -> {len(r.get_data())} Bytes)', len(r.get_data()) > size_owner)
check(f'Anbieter /check_session: Abfragen {base_owner} -> {more_owner} (Zuwachs <= {NEW}, vorher {NEW * 9} und mehr)', more_owner - base_owner <= NEW,
      (base_owner, more_owner))

# ---------- C. Projekte ----------
print('\n== Projekt-Liste: viele Projekte mit Team ==')
base_projects, r = queries(anna, '/projects?per_page=60')
base_mine, r2 = queries(anna, '/my/projects')
size_projects = len(r.get_data())
NEW_PROJECTS = 6
for i in range(NEW_PROJECTS):
    created = anna.post('/projects', json={'title': f'N+1 Projekt {i}', 'user_id': 2, 'tagline': 'Test', 'status': 'planning'}, headers=anna_h)
    pid = (created.json or {}).get('id')
    if pid:
        anna.post(f'/projects/{pid}/dates', json={'date': (date.today() + timedelta(days=20 + i)).isoformat(), 'label': 'Drehtag'}, headers=anna_h)
more_projects, r = queries(anna, '/projects?per_page=60')
more_mine, r2 = queries(anna, '/my/projects')
check(f'/projects: {NEW_PROJECTS} Projekte mehr -> Antwort groesser ({size_projects} -> {len(r.get_data())} Bytes)', len(r.get_data()) > size_projects)
check(f'/projects: Abfragen {base_projects} -> {more_projects} (Zuwachs <= 1 je neues Projekt, vorher mindestens {NEW_PROJECTS * 8})',
      more_projects - base_projects <= NEW_PROJECTS, (base_projects, more_projects))
check(f'/my/projects: Abfragen {base_mine} -> {more_mine} (Zuwachs <= 1 je neues Projekt)', more_mine - base_mine <= NEW_PROJECTS, (base_mine, more_mine))
guest_projects, r = queries(guest, '/projects?per_page=60')
check('/projects als Gast: Abfragen bleiben unter 80 (viele Projekte, Team-Mitglieder vorgeladen)', guest_projects < 80, guest_projects)

print(f"\n{sum(results)}/{len(results)} OK")
sys.exit(0 if all(results) else 1)
