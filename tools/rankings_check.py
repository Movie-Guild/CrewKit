#!/usr/bin/env python3
"""Ranglisten je Person + Schalter "nicht an Auszeichnungen/Ranglisten teilnehmen" (2026-10-28).

NUR LOKAL. Anna = Nutzerin 2 (Anbieter-Konto 4), Lena = Nutzerin 6. Sichert die Datenbank vorher und stellt sie
danach wieder her (auch nach einem Absturz).
Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/rankings_check.py
"""
import atexit
import os
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone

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
from config import db  # noqa: E402
from flask_jwt_extended import create_access_token, get_csrf_token  # noqa: E402
from models import AppScore, EquipmentOwner, RegionalRanking, TravelingBadge, User  # noqa: E402

results = []


def check(label, cond, detail=''):
    cond = bool(cond)
    results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {detail}'))


def client(kind, pid):
    c = app.test_client()
    h = {}
    if kind:
        with app.app_context():
            tok = create_access_token(identity={'id': pid, 'role': kind, 'is_super_admin': False},
                                      additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
            h = {'X-CSRF-TOKEN': get_csrf_token(tok)}
        c.set_cookie('access_token_cookie', tok)
    return c, h


with app.app_context():
    anna, lena = User.query.get(2), User.query.get(6)
    anna.city = lena.city = 'Köln'
    anna.state = lena.state = 'Nordrhein-Westfalen'
    anna.awards_opt_out = lena.awards_opt_out = False
    shadow = EquipmentOwner.query.get(4)
    shadow.city, shadow.state, shadow.awards_opt_out = 'Köln', 'Nordrhein-Westfalen', False
    AppScore.query.filter(db.or_(AppScore.user_id.in_([2, 6]), AppScore.owner_id == 4)).delete(synchronize_session=False)
    db.session.add_all([AppScore(user_id=2, total_score=30), AppScore(owner_id=4, total_score=25), AppScore(user_id=6, total_score=40)])
    db.session.commit()
    from core.maintenance import recalculate_regional_rankings
    recalculate_regional_rankings()
    koeln = RegionalRanking.query.filter_by(region_type='city', region_name='Köln').all()
    anna_rows = [(r.user_id, r.owner_id, r.app_score) for r in koeln if r.user_id == 2 or r.owner_id == 4]
    state_rows = RegionalRanking.query.filter_by(region_type='state', region_name='Nordrhein-Westfalen').count()
    anna_first, lena_first = anna.firstName, lena.firstName

print('\n== Berechnung je Person ==')
check('Anna erscheint EINMAL (Nutzer- + Anbieter-Konto zusammen)', len(anna_rows) == 1, anna_rows)
check('… mit der Summe 55 Punkte', anna_rows and anna_rows[0][2] == 55, anna_rows)
check('Bundesland-Liste angelegt', state_rows >= 2, state_rows)
with app.app_context():
    admins = [u.id for u in User.query.filter_by(is_admin=True).all()]
    check('Keine Admins in Ranglisten', RegionalRanking.query.filter(RegionalRanking.user_id.in_(admins)).count() == 0)

print('\n== Abruf ==')
guest, _ = client(None, None)
check('Gast -> 401', guest.get('/rankings').status_code == 401)
ca, ha = client('user', 2)
d = ca.get('/rankings').json or {}
names = [(r['person']['firstName'], r['score']) for r in d.get('rows', [])]
check('Angemeldet: eigene Stadt vorausgewählt (Köln)', d.get('region_name') == 'Köln', d.get('region_name'))
pos = {n: i for i, (n, _) in enumerate(names, start=1)}
check('Anna (55) vor Lena (40), sortiert nach Punkten', (anna_first, 55) in names and (lena_first, 40) in names
      and pos[anna_first] < pos[lena_first] and [p for _, p in names] == sorted([p for _, p in names], reverse=True), names)
check('Eigener Platz gemeldet', (d.get('me') or {}).get('rank') == pos.get(anna_first), (d.get('me'), pos.get(anna_first)))
check('Regionen-Auswahl enthält Köln', any(x['name'] == 'Köln' for x in (d.get('regions') or {}).get('city', [])))
check('Unbekannte Art -> 400', ca.get('/rankings?region_type=planet').status_code == 400)

print('\n== Schalter ==')
cl, hl = client('user', 6)
r = cl.patch('/user/6', json={'awards_opt_out': 'ja'}, headers=hl)
with app.app_context():
    check('Text statt Ja/Nein wird nicht gespeichert', User.query.get(6).awards_opt_out is False, User.query.get(6).awards_opt_out)
r = cl.patch('/user/6', json={'awards_opt_out': True}, headers=hl)
with app.app_context():
    check('Lena schaltet ab -> gespeichert', r.status_code in (200, 202) and User.query.get(6).awards_opt_out is True, r.status_code)
d = ca.get('/rankings').json or {}
check('… fehlt sofort in der Rangliste (vor der Neuberechnung)', all(x['person']['id'] != 6 or x['person']['type'] != 'user' for x in d.get('rows', [])),
      [x['person']['firstName'] for x in d.get('rows', [])])
check('… eigener Abruf meldet opted_out', (cl.get('/rankings').json or {}).get('opted_out') is True)
r = ca.patch('/user/2', json={'awards_opt_out': True}, headers=ha)
with app.app_context():
    check('Annas Schalter gilt auch für ihr Anbieter-Konto', EquipmentOwner.query.get(4).awards_opt_out is True)
    recalculate_regional_rankings()
    check('Nach Neuberechnung: keine Zeilen für Anna und Lena', RegionalRanking.query.filter(
        db.or_(RegionalRanking.user_id.in_([2, 6]), RegionalRanking.owner_id == 4)).count() == 0)
    TravelingBadge.query.filter_by(kind='person', ended_at=None).update({'ended_at': datetime.utcnow()})
    db.session.add(TravelingBadge(kind='person', holder_type='user', holder_id=6, score=9, since=datetime.utcnow(), updated_at=datetime.utcnow()))
    db.session.commit()
aw = [a for a in (guest.get('/community/awards').json or []) if a['kind'] == 'person']
check('Wanderpokal: abgemeldete Person wird nicht gezeigt', aw and aw[0].get('holder') is None, aw)

print(f"\n{sum(results)}/{len(results)} OK")
sys.exit(0 if all(results) else 1)
