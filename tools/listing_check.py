#!/usr/bin/env python3
"""Anzeigen (B6, 2026-10-21): Anlegen/Bearbeiten mit Pruefung, Preise, Unveroeffentlichen/Reaktivieren/Verlaengern,
Sichtbarkeit interner Institutions-Anzeigen an allen Neben-Wegen, Sperrgrund, Umkreis-Mittelpunkt, Reihenfolge.
NUR LOKAL. Sichert die Datenbank vorher und stellt sie danach wieder her (auch nach einem Absturz).

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/listing_check.py
"""
import atexit
import json
import os
import sqlite3
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone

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
from models import (Equipment, EquipmentBlockedDate, EquipmentPrice, Organization, PostalGeo,  # noqa: E402
                    SavedSearch, SystemNotification)

limiter.enabled = False
results = []


def check(label, cond, detail=''):
    results.append(bool(cond))
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {detail}'))


def client(role=None, pid=None):
    c = app.test_client()
    h = {}
    if role:
        with app.app_context():
            tok = create_access_token(identity={'id': pid, 'role': role, 'is_super_admin': False},
                                      additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
            h = {'X-CSRF-TOKEN': get_csrf_token(tok)}
        c.set_cookie('access_token_cookie', tok)
    return c, h


def call(c, method, url, **kw):
    """Wie live: unbehandelter Fehler = 500 (statt Absturz des Tests)."""
    try:
        return getattr(c, method)(url, **kw)
    except Exception as exc:  # noqa: BLE001
        with app.app_context():
            db.session.rollback()

        class R:
            status_code, json = 500, {'error': type(exc).__name__}

            def get_data(self, as_text=True):
                return ''
        return R()


max_, mh = client('owner', 1)      # Max, Anbieter-Konto 1
anna, ah = client('user', 2)
guest, _ = client()
with app.app_context():
    org = Organization.query.filter_by(status='active').first()
    from models import OrgMember
    manager = OrgMember.query.filter_by(org_id=org.id, status='active').filter(OrgMember.role.in_(('owner', 'manager'))).first()
    mgr, mgrh = client(manager.person_type, manager.person_id)
    EQ = Equipment.query.filter_by(owner_id=1, is_active=True, listing_type='equipment').first().id

BASE = {'name': 'Prüf-Kamera', 'type': 'Kamera', 'state': 'Nordrhein-Westfalen', 'city': 'Köln', 'postal_code': '50667',
        'owner_id': 1, 'totalQuantity': 2, 'availableQuantity': 2, 'availability_type': 'with_owner'}

print('\n== Anlegen: Pruefung vor dem Speichern (F56) ==')
for missing in ('name', 'type', 'city', 'postal_code'):
    r = call(max_, 'post', '/equipment', json={k: v for k, v in BASE.items() if k != missing}, headers=mh)
    check(f'ohne {missing} -> 400 (vorher 500)', r.status_code == 400, (r.status_code, r.json))
with app.app_context():
    before = Equipment.query.count()
r = call(max_, 'post', '/equipment', json={**BASE, 'totalQuantity': 'abc'}, headers=mh)
with app.app_context():
    after = Equipment.query.count()
check('Anzahl "abc" -> 400 und KEINE halbe Anzeige', r.status_code == 400 and after == before, (r.status_code, after - before))
for bad, label in (({'listing_type': 'quatsch'}, 'Art quatsch'), ({'postal_code': 'ABC'}, 'PLZ ABC'),
                   ({'name': 'x' * 121}, 'Name 121 Zeichen'), ({'condition_grade': 'Z'}, 'Zustand Z'),
                   ({'purchase_price': -5}, 'Kaufpreis -5'), ({'totalQuantity': 0}, 'Anzahl 0')):
    r = call(max_, 'post', '/equipment', json={**BASE, **bad}, headers=mh)
    check(f'{label} -> 400', r.status_code == 400, (r.status_code, r.json))
r = call(max_, 'post', '/equipment', json={**BASE, 'name': 'Prüf-Kamera alt', 'condition_grade': 'good'}, headers=mh)
with app.app_context():
    legacy = Equipment.query.get((r.json or {}).get('equipment', {}).get('id') or 0)
    check('alter Zustand "good" wird zu "B" (alte Anzeigen bleiben speicherbar)', r.status_code == 201 and legacy and legacy.condition_grade == 'B',
          (r.status_code, r.json))
r = call(max_, 'post', '/equipment', json=BASE, headers=mh)
NEW = (r.json or {}).get('equipment', {}).get('id')
check('gueltig -> 201', r.status_code == 201 and NEW, (r.status_code, r.json))
r2 = call(max_, 'post', '/equipment', json=BASE, headers=mh)
check('gleich nochmal (Doppelklick) -> 409 mit der Nummer der eben angelegten Anzeige', r2.status_code == 409 and r2.json.get('equipment_id') == NEW, (r2.status_code, r2.json))
with app.app_context():
    new = Equipment.query.get(NEW)
    check('Verleih-Typ "Nur mit mir" wird gespeichert (ging vorher verloren)', new.availability_type == 'with_owner', new.availability_type)

print('\n== Preise ==')
r = call(max_, 'post', '/equipment/price', json={'equipment_id': NEW, 'daily_rate': '12.5'}, headers=mh)
check('Preis-POST mit nur Tagespreis -> 201, Rest 0 (vorher 500)', r.status_code == 201 and r.json['daily_rate'] == 1250
      and r.json['hourly_rate'] == 0, (r.status_code, r.json))
call(max_, 'post', '/equipment/price', json={'equipment_id': NEW, 'weekly_rate': 50}, headers=mh)
with app.app_context():
    rows = EquipmentPrice.query.filter_by(equipment_id=NEW).all()
check('zweiter POST: EINE Preis-Zeile, Tagespreis bleibt', len(rows) == 1 and rows[0].daily_rate == 1250 and rows[0].weekly_rate == 5000,
      [(p.daily_rate, p.weekly_rate) for p in rows])
for bad in ({'daily_rate': 'nan'}, {'daily_rate': -1}, {'daily_rate': 'inf'}, {'daily_rate': 999999}):
    r = call(max_, 'patch', f'/equipment/{NEW}/price', json=bad, headers=mh)
    check(f'Preis {bad} -> 400', r.status_code == 400, (r.status_code, r.json))
check('fremde Anzeige: Preis aendern -> 403', call(anna, 'patch', f'/equipment/{NEW}/price', json={'daily_rate': 1}, headers=ah).status_code == 403)

print('\n== Bearbeiten (F56) ==')
for bad, label in (({'listing_type': 'location'}, 'Art wechseln'), ({'listing_type': 'quatsch'}, 'Art quatsch'),
                   ({'name': ''}, 'leerer Name'), ({'name': 'x' * 20000}, 'Name 20 000'), ({'postal_code': 'ABC'}, 'PLZ ABC'),
                   ({'condition_grade': 'Z'}, 'Zustand Z'), ({'availableQuantity': -3}, 'verfuegbar -3')):
    r = call(max_, 'patch', f'/equipment/{NEW}', json=bad, headers=mh)
    check(f'{label} -> 400', r.status_code == 400, (r.status_code, r.json))
r = call(max_, 'patch', f'/equipment/{NEW}', json={'name': '  Neue   Kamera  ', 'description': 'Absatz 1\n\nAbsatz 2'}, headers=mh)
with app.app_context():
    new = Equipment.query.get(NEW)
check('gueltig -> 202, Leerzeichen bereinigt, Absaetze bleiben', r.status_code == 202 and new.name == 'Neue Kamera'
      and new.description == 'Absatz 1\n\nAbsatz 2', (r.status_code, new.name, new.description))
r = call(max_, 'patch', f'/equipment/{NEW}', json={'is_active': False, 'view_count': 999}, headers=mh)
with app.app_context():
    new = Equipment.query.get(NEW)
check('is_active/view_count per PATCH weiterhin wirkungslos', new.is_active and not new.view_count, (new.is_active, new.view_count))

print('\n== Unveroeffentlichen / Reaktivieren / Verlaengern ==')
r = call(max_, 'post', f'/equipment/{NEW}/deactivate', headers=mh)
with app.app_context():
    new = Equipment.query.get(NEW)
check('Unveroeffentlichen -> wirklich weg (vorher blieb sie oeffentlich)', r.status_code == 200 and not new.is_active and new.deactivated_at,
      (r.status_code, new.is_active))
check('… Gast sieht sie nicht', call(guest, 'get', f'/equipment/{NEW}').status_code == 404)
check('… nicht in der Liste', NEW not in {e['id'] for e in call(guest, 'get', '/equipment?per_page=300').json})
check('… Besitzer sieht sie weiter', call(max_, 'get', f'/equipment/{NEW}').status_code == 200)
check('Fremde koennen nicht unveroeffentlichen -> 404', call(anna, 'post', f'/equipment/{EQ}/deactivate', headers=ah).status_code == 404)
r = call(max_, 'post', f'/equipment/{NEW}/reactivate', headers=mh)
with app.app_context():
    check('Reaktivieren -> wieder sichtbar', r.status_code == 200 and Equipment.query.get(NEW).is_active, r.status_code)
order = [e['id'] for e in call(guest, 'get', '/equipment?per_page=300').json]
check('Liste: neueste/verlaengerte zuerst (F58)', order and order[0] == NEW, order[:5])

print('\n== Altes /feature (EquipMe) ist weg ==')
check('POST /feature/equipment/<id> -> 404 (ersetzt durch /pin, siehe unten)',
      call(max_, 'post', f'/feature/equipment/{NEW}', json={}, headers=mh).status_code == 404)

print('\n== Sperrtage: Grund nur fuer Verwaltende ==')
with app.app_context():
    db.session.add(EquipmentBlockedDate(equipment_id=NEW, date=date.today() + timedelta(days=4), reason='Urlaub in Spanien'))
    db.session.commit()
check('Gast sieht Tag, aber keinen Grund', 'Spanien' not in call(guest, 'get', f'/equipment/{NEW}/blocked-dates').get_data(as_text=True)
      and len(call(guest, 'get', f'/equipment/{NEW}/blocked-dates').json) == 1)
check('Besitzer sieht den Grund', 'Spanien' in call(max_, 'get', f'/equipment/{NEW}/blocked-dates').get_data(as_text=True))

print('\n== Interne Institutions-Anzeigen (F57) ==')
with app.app_context():
    internal = Equipment(name='GEHEIM-Laborkamera', type='Kamera', listing_type='equipment', intent='offer', state='NRW', city='Bochum',
                         postal_code='44787', owner_id=org.owner_account_id, org_id=org.id, org_visibility='internal', is_active=True,
                         listed_at=datetime.utcnow())
    gesuch = Equipment(name='Suche Kamera', type='Kamera', listing_type='equipment', intent='request', state='NRW', city='Köln',
                       postal_code='50667', owner_id=1, is_active=True, listed_at=datetime.utcnow())
    db.session.add_all([internal, gesuch])
    db.session.add(SavedSearch(person_type='user', person_id=2, kind='all', name='Labor', filters=json.dumps({'search': 'Laborkamera'}), notify=True))
    db.session.commit()
    IN, GE = internal.id, gesuch.id
    from core.saved_searches import on_new_listing
    on_new_listing(Equipment.query.get(IN), set())
    bell = SystemNotification.query.filter(SystemNotification.recipient_id == 2, SystemNotification.body.like('%Laborkamera%')).count()
check('Gesuch-Treffer zeigen sie Fremden nicht', 'GEHEIM' not in call(guest, 'get', f'/equipment/{GE}/matches').get_data(as_text=True))
check('Gespeicherte Suche meldet sie Fremden nicht', bell == 0, bell)
check('Fremde koennen sie nicht merken -> 404', call(anna, 'post', f'/user/2/favorite/equipment/{IN}', headers=ah).status_code == 404)
for path in ('availability', 'blocked-dates', 'service'):
    check(f'{path} fuer Gast -> 404', call(guest, 'get', f'/equipment/{IN}/{path}').status_code == 404)
check('Rabatte fuer Gast -> leer', call(guest, 'get', f'/equipment/{IN}/discounts').json == [])
check('Mitglied (Manager:in) sieht Verfuegbarkeit', call(mgr, 'get', f'/equipment/{IN}/availability').status_code == 200)
r = call(mgr, 'post', f'/equipment/{IN}/renew', headers=mgrh)
check('Manager:in verlaengert Institutions-Anzeige (vorher 404)', r.status_code == 200, (r.status_code, r.json))
r = call(mgr, 'get', f'/equipment/{IN}')
check('Detail: can_manage fuer Manager:in (Knoepfe)', r.status_code == 200 and r.json.get('can_manage') is True, r.json.get('can_manage'))
check('Detail: can_manage fehlt fuer Fremde', call(anna, 'get', f'/equipment/{EQ}').json.get('can_manage') is False)

print('\n== Umkreis: PLZ-Mittelpunkt (F58) ==')
with app.app_context():
    if not PostalGeo.query.filter_by(postal_code='50667').first():
        db.session.add(PostalGeo(postal_code='50667', latitude=50.939, longitude=6.955, failed=False, looked_up_at=datetime.utcnow()))
        db.session.commit()
r = call(guest, 'get', '/geo/plz/50667')
check('bekannte PLZ -> Mittelpunkt', r.status_code == 200 and abs(r.json['lat'] - 50.94) < 0.1, r.json)
check('keine PLZ -> 404', call(guest, 'get', '/geo/plz/abcde').status_code == 404)

print('\n== Loeschen: Historie bleibt, sonst alles weg (F59/F60) ==')
from models import CartItem, DiscountRule, EquipmentServiceEntry, TravelingBadge  # noqa: E402
r = call(max_, 'post', '/equipment', json={**BASE, 'name': 'Loesch-Test'}, headers=mh)
DEL = r.json['equipment']['id']
with app.app_context():
    check('neue Anzeige hat Einstell-Datum (listed_at fehlte, F60)', Equipment.query.get(DEL).listed_at is not None)
    db.session.add_all([EquipmentBlockedDate(equipment_id=DEL, date=date.today() + timedelta(days=9), reason='x'),
                        EquipmentServiceEntry(equipment_id=DEL, done_on=date.today(), title='Sensor gereinigt'),
                        DiscountRule(owner_id=1, equipment_id=DEL, kind='min_days', percent=10, min_days=3, active=True),
                        TravelingBadge(kind='equipment', holder_type='equipment', holder_id=DEL, score=9, since=datetime.utcnow(),
                                       updated_at=datetime.utcnow())])
    db.session.commit()
r = call(max_, 'delete', f'/equipment/{DEL}', headers=mh)
with app.app_context():
    left = (EquipmentBlockedDate.query.filter_by(equipment_id=DEL).count(), EquipmentServiceEntry.query.filter_by(equipment_id=DEL).count(),
            DiscountRule.query.filter_by(equipment_id=DEL).count(),
            TravelingBadge.query.filter_by(holder_type='equipment', holder_id=DEL, ended_at=None).count())
check('unbenutzte Anzeige: geloescht, nichts bleibt an der Nummer haengen', r.status_code == 204 and left == (0, 0, 0, 0), (r.status_code, left))
r = call(max_, 'post', '/equipment', json={**BASE, 'name': 'Nachfolger'}, headers=mh)
NXT = r.json['equipment']['id']
check('neue Anzeige (evtl. gleiche Nummer) erbt keine Sperrtage/Pokale',
      call(max_, 'get', f'/equipment/{NXT}/blocked-dates').json == [] and not call(guest, 'get', f'/equipment/{NXT}').json.get('traveling'),
      (NXT == DEL, call(max_, 'get', f'/equipment/{NXT}/blocked-dates').json))
with app.app_context():
    from models import Cart
    cart = Cart(user_id=2, cart_name='Historie', cart_status='open')
    db.session.add(cart)
    db.session.flush()
    db.session.add(CartItem(cart_id=cart.id, equipment_id=NXT, quantity=1))
    db.session.commit()
r = call(max_, 'delete', f'/equipment/{NXT}', headers=mh)
with app.app_context():
    kept = Equipment.query.get(NXT)
    check('mit Anfrage: nur archiviert, Anfrage bleibt', r.status_code == 200 and r.json.get('archived') and kept and not kept.is_active
          and CartItem.query.filter_by(equipment_id=NXT).count() == 1, (r.status_code, r.json))
    # Nachtjob: 241 Tage deaktiviert -> mit Historie bleibt sie, ohne wird sie geloescht (vorher: beide weg, samt Ausleihen)
    kept.deactivated_at = datetime.utcnow() - timedelta(days=241)
    lone = Equipment(name='Alt und leer', type='Kamera', listing_type='equipment', state='NRW', city='Köln', postal_code='50667',
                     owner_id=1, is_active=False, deactivated_at=datetime.utcnow() - timedelta(days=241), listed_at=datetime.utcnow())
    db.session.add(lone)
    db.session.commit()
    LONE = lone.id
    from core.maintenance import maintenance_equipment_lifecycle
    maintenance_equipment_lifecycle()
    check('Nachtjob: Anzeige mit Historie bleibt (archiviert), Anfrage bleibt',
          Equipment.query.get(NXT) is not None and CartItem.query.filter_by(equipment_id=NXT).count() == 1)
    check('Nachtjob: alte leere Anzeige wird geloescht', Equipment.query.get(LONE) is None)

print('\n== Hervorheben: Anheften, Hochschieben, Tipp der Woche (2026-10-22) ==')
from models import FeaturedEquipment as _FE  # noqa: E402
admin, adh = client('admin', 1)
r1 = call(max_, 'post', '/equipment', json={**BASE, 'name': 'Pin A'}, headers=mh).json['equipment']['id']
r2 = call(max_, 'post', '/equipment', json={**BASE, 'name': 'Pin B'}, headers=mh).json['equipment']['id']
check('Anheften -> 200', call(max_, 'post', f'/equipment/{r1}/pin', headers=mh).status_code == 200)
call(max_, 'post', f'/equipment/{r2}/pin', headers=mh)
with app.app_context():
    pins = [e.id for e in Equipment.query.filter(Equipment.owner_id == 1, Equipment.pinned_at.isnot(None)).all()]
check('nur EINE Anheftung je Anbieter-Konto (B loest A)', pins == [r2], pins)
check('Fremde koennen nicht anheften -> 404', call(anna, 'post', f'/equipment/{r1}/pin', headers=ah).status_code == 404)
prof = call(guest, 'get', '/equipment_owner/1').json or {}
ids = [e['id'] for e in prof.get('equipment') or []]
check('Profil: angeheftete Anzeige zuerst', ids and ids[0] == r2, ids[:4])
call(max_, 'post', f'/equipment/{r1}/deactivate', headers=mh)
prof = call(guest, 'get', '/equipment_owner/1').json or {}
check('Profil: unveroeffentlichte Anzeige fuer Gaeste weg (stand vorher ausgegraut drin)',
      r1 not in [e['id'] for e in prof.get('equipment') or []])
call(max_, 'post', f'/equipment/{r1}/reactivate', headers=mh)
r = call(max_, 'post', f'/equipment/{r2}/bump', headers=mh)
check('Hochschieben direkt nach dem Einstellen -> 429 (einmal pro Woche)', r.status_code == 429 and r.json.get('next_bump_at'), r.json)
with app.app_context():
    old = Equipment.query.get(r1)
    old.listed_at = datetime.utcnow() - timedelta(days=30)
    db.session.commit()
order = [e['id'] for e in call(guest, 'get', '/equipment?per_page=300').json]
before = order.index(r1)
r = call(max_, 'post', f'/equipment/{r1}/bump', headers=mh)
order = [e['id'] for e in call(guest, 'get', '/equipment?per_page=300').json]
check('Hochschieben (alte Anzeige) -> ganz oben in Entdecken', r.status_code == 200 and order[0] == r1 and before > 0, (r.status_code, before, order[:3]))
check('… zweites Mal gleich danach -> 429', call(max_, 'post', f'/equipment/{r1}/bump', headers=mh).status_code == 429)
call(max_, 'post', f'/equipment/{r2}/renew', headers=mh)
order = [e['id'] for e in call(guest, 'get', '/equipment?per_page=300').json]
check('Verlaengern schiebt NICHT nach oben (sonst Reihenfolge per Klick kaperbar)', order[0] == r1, order[:3])
check('Gast: kein Tipp setzen -> 401', call(guest, 'post', f'/admin/equipment/{r2}/tip', json={}).status_code == 401)
check('Nutzerin: kein Tipp setzen -> 403', call(anna, 'post', f'/admin/equipment/{r2}/tip', json={}, headers=ah).status_code == 403)
r = call(admin, 'post', f'/admin/equipment/{r2}/tip', json={'note': 'Super gepflegt'}, headers=adh)
tips = call(guest, 'get', '/equipment/tips').json
check('Admin setzt Tipp -> oeffentlich in /equipment/tips', r.status_code == 201 and any(t['id'] == r2 and t['note'] == 'Super gepflegt' for t in tips), (r.status_code, tips))
check('… doppelt -> 409', call(admin, 'post', f'/admin/equipment/{r2}/tip', json={}, headers=adh).status_code == 409)
check('Detail zeigt Tipp', (call(guest, 'get', f'/equipment/{r2}').json or {}).get('tip', {}).get('note') == 'Super gepflegt')
check('Interne Anzeige kann kein Tipp sein -> 400', call(admin, 'post', f'/admin/equipment/{IN}/tip', json={}, headers=adh).status_code == 400)
call(max_, 'post', f'/equipment/{r2}/deactivate', headers=mh)
check('unveroeffentlicht -> faellt aus den Tipps', not any(t['id'] == r2 for t in call(guest, 'get', '/equipment/tips').json))
call(max_, 'post', f'/equipment/{r2}/reactivate', headers=mh)
check('Tipp beenden -> 200, weg', call(admin, 'delete', f'/admin/equipment/{r2}/tip', headers=adh).status_code == 200
      and not any(t['id'] == r2 for t in call(guest, 'get', '/equipment/tips').json))
with app.app_context():
    from core.listing_promo import migrate_old_features
    from models import MaintenanceRun
    MaintenanceRun.query.filter_by(name='featured_to_pins_2026_10_22').delete()
    Equipment.query.filter(Equipment.owner_id == 1).update({'pinned_at': None}, synchronize_session=False)
    db.session.add(_FE(equipment_id=r1))   # alte Selbst-"Featured"-Zeile (EquipMe)
    db.session.commit()
    migrate_old_features(log=lambda *_: None)
    check('Umzug: alte Featured-Zeile -> Anheftung, Zeile weg', Equipment.query.get(r1).pinned_at is not None
          and not _FE.query.filter(_FE.admin_id.is_(None)).count())

print('\n== Liste in Seiten: Gesamtzahl in X-Total-Count (F133) ==')
with app.app_context():
    request_total = Equipment.query.filter_by(is_active=True, intent='request').filter(
        db.or_(Equipment.org_visibility.is_(None), Equipment.org_visibility != 'internal')).count()
anon_c = app.test_client()
everything = [e['id'] for e in (call(anon_c, 'get', '/equipment?per_page=300').json or [])]
page1 = call(anon_c, 'get', '/equipment?per_page=5&page=1')
page2 = call(anon_c, 'get', '/equipment?per_page=5&page=2')
check('GET /equipment nennt die Gesamtzahl der fuer Gaeste sichtbaren Anzeigen in X-Total-Count (ohne interne Anzeigen)',
      page1.headers.get('X-Total-Count') == str(len(everything)), (page1.headers.get('X-Total-Count'), len(everything)))
ids1, ids2 = [e['id'] for e in page1.json], [e['id'] for e in page2.json]
check('Seite 1 hat genau 5 (interne Anzeigen werden vor dem Zuschneiden ausgeblendet), Seite 2 setzt fort, keine doppelten Nummern',
      len(ids1) == 5 and len(ids2) == 5 and not set(ids1) & set(ids2), (ids1, ids2))
looped, page_no = [], 1
while page_no <= 10:    # wie die Schleife in ProductCollection.jsx: weiter, bis alles da ist oder eine Seite leer bleibt
    chunk = call(anon_c, 'get', f'/equipment?per_page=5&page={page_no}')
    rows = chunk.json or []
    looped += [e['id'] for e in rows]
    if not rows or len(looped) >= int(chunk.headers.get('X-Total-Count') or 0):
        break
    page_no += 1
check('Die Seiten-Schleife der Oberflaeche findet alle Anzeigen, die ein einziger Abruf liefert, ohne Doppelte', looped == everything, (len(looped), len(everything)))
check('intent=request: Gesamtzahl nur der Gesuche', call(anon_c, 'get', '/equipment?intent=request').headers.get('X-Total-Count') == str(request_total),
      (call(anon_c, 'get', '/equipment?intent=request').headers.get('X-Total-Count'), request_total))

print(f'\n{sum(results)}/{len(results)} OK')
sys.exit(0 if all(results) else 1)
