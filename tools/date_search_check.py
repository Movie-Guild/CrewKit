#!/usr/bin/env python3
"""Datums-Suche in Entdecken (GET /equipment/busy, core/rental_flow.busy_equipment_ids) und 7-Tage-Kalender
(GET /equipment/<id>/availability). NUR LOKAL; sichert die Datenbank und stellt sie am Ende wieder her.

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/date_search_check.py
"""
import os
import sqlite3
import sys
import tempfile
sys.path.insert(0, '.')
if os.environ.get('FLASK_ENV') == 'production' or not os.path.exists('instance/app.db'):
    sys.exit('Nur lokal im Ordner EquipMe/server/ ausfuehren.')
_backup_path = os.path.join(tempfile.mkdtemp(), 'app_backup.db')
with sqlite3.connect('instance/app.db') as _src, sqlite3.connect(_backup_path) as _bak:
    _src.backup(_bak)
from datetime import timedelta
from app import app, db
from core.rental_flow import today_local
from models import (CartItem, Equipment, EquipmentBlockedDate, EquipmentOwner, EquipmentStatus, RentalAgreement)

results = []
def check(label, cond, detail=''):
    cond = bool(cond); results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {detail}'))

c = app.test_client()
T = today_local()
D = lambda n: (T + timedelta(days=n)).isoformat()
def utc_midnight(n):
    from datetime import datetime, timezone
    from core.rental_flow import BERLIN
    day = T + timedelta(days=n)
    return datetime(day.year, day.month, day.day, tzinfo=BERLIN).astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z')
def busy(a, b=None):
    r = c.get(f'/equipment/busy?from={a}' + (f'&to={b}' if b else ''))
    return r.status_code, set((r.json or {}).get('busy', [])), r.json

try:
    with app.app_context():
        offers = (Equipment.query.join(EquipmentOwner, Equipment.owner_id == EquipmentOwner.id)
                  .filter(Equipment.is_active.is_(True), Equipment.intent == 'offer', Equipment.is_community_owned.is_(False),
                          EquipmentOwner.on_vacation.is_(False)).order_by(Equipment.id).all())
        # Ausgangslage: keine Sperrtage/festen Ausleihen in den naechsten 40 Tagen -> Testfaelle eindeutig
        EquipmentBlockedDate.query.filter(EquipmentBlockedDate.date >= T).delete()
        RentalAgreement.query.filter(RentalAgreement.agreement_status.in_(('both-accepted', 'active'))).update(
            {RentalAgreement.agreement_status: 'completed'}, synchronize_session=False)
        db.session.commit()
        owners_with_one = {}
        for e in offers:
            owners_with_one.setdefault(e.owner_id, e)
        blocked_eq, booked_eq, vacation_eq = list(owners_with_one.values())[:3]
        blocked_id, booked_id, vacation_id = blocked_eq.id, booked_eq.id, vacation_eq.id
        db.session.add(EquipmentBlockedDate(equipment_id=blocked_id, date=T + timedelta(days=10)))
        st = EquipmentStatus.query.filter_by(equipment_id=booked_id).order_by(EquipmentStatus.id.desc()).first()
        st.total_quantity = 1
        ag = (RentalAgreement.query.join(CartItem, RentalAgreement.cart_item_id == CartItem.id)
              .filter(CartItem.equipment_id == booked_id).first())
        if not ag:
            ag = RentalAgreement.query.filter(RentalAgreement.cart_item_id.isnot(None)).first()
            ag.cart_item.equipment_id = booked_id
        ag.cart_item.quantity = 1
        # Weltzeit-Format der Oberflaeche (toISOString): Mitternacht Berlin = Vorabend 22/23 Uhr UTC (Sommer/Winter)
        ag.rental_start_date, ag.rental_end_date = utc_midnight(19), utc_midnight(21)
        ag.agreement_status = 'active'
        vacation_eq.owner.on_vacation = True
        community = Equipment.query.filter_by(is_community_owned=True).first()
        request_eq = Equipment.query.filter_by(intent='request', is_active=True).first()
        if community:
            db.session.add(EquipmentBlockedDate(equipment_id=community.id, date=T + timedelta(days=10)))
        if request_eq:
            db.session.add(EquipmentBlockedDate(equipment_id=request_eq.id, date=T + timedelta(days=10)))
        db.session.commit()
        community_id = community.id if community else None
        request_id = request_eq.id if request_eq else None

    print('\n== Eingaben ==')
    check('Ohne Datum -> 400', c.get('/equipment/busy').status_code == 400)
    check('Kaputtes Datum -> 400', c.get('/equipment/busy?from=morgen').status_code == 400)
    check('Ende vor Beginn -> 400', busy(D(5), D(3))[0] == 400)
    check('Vergangenheit -> 400', busy(D(-1), D(2))[0] == 400)
    check('Mehr als 90 Tage -> 400', busy(D(1), D(95))[0] == 400)
    code, _, body = busy(D(1))
    check('Nur Beginn = ein Tag -> 200', code == 200, body)

    print('\n== Sperrtag ==')
    check('Tag 10 gesperrt -> belegt', blocked_id in busy(D(10))[1])
    check('Zeitraum 8-12 umfasst Tag 10 -> belegt', blocked_id in busy(D(8), D(12))[1])
    check('Tag 11 -> frei', blocked_id not in busy(D(11))[1])

    print('\n== Feste Ausleihe (Weltzeit-Format, Bestand 1) ==')
    check('Tag 19 (Beginn) -> belegt', booked_id in busy(D(19))[1])
    check('Tag 21 (Ende) -> belegt', booked_id in busy(D(21))[1])
    check('Tag 18 (Vorabend in UTC, in Berlin frei) -> frei', booked_id not in busy(D(18))[1])
    check('Tag 22 -> frei', booked_id not in busy(D(22))[1])
    with app.app_context():
        st = EquipmentStatus.query.filter_by(equipment_id=booked_id).order_by(EquipmentStatus.id.desc()).first()
        st.total_quantity = 2
        db.session.commit()
    check('Bestand 2, eins verliehen -> noch frei', booked_id not in busy(D(20))[1])

    print('\n== Urlaub, Community, Gesuch ==')
    check('Anbieter:in im Urlaub -> belegt', vacation_id in busy(D(3))[1])
    if community_id:
        check('Community-Ort nie belegt (auch mit Sperrtag)', community_id not in busy(D(10))[1])
    if request_id:
        check('Gesuch nie belegt', request_id not in busy(D(10))[1])

    print('\n== 7-Tage-Kalender ==')
    r = c.get(f'/equipment/{blocked_id}/availability')
    days = (r.json or {}).get('availability') or []
    check('Antwort als {"availability": [...]} mit 7 Tagen', r.status_code == 200 and len(days) == 7, r.json)
    check('Wochentage deutsch (Mo/Di/...)', days and days[0]['label'][:2] in ('Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So'), days[:1])
    check('Erster Tag = heute (Berlin)', days and days[0]['date'] == T.isoformat(), days[:1])

    print('\n== Ampel in der Liste (B12 2026-10-27: statt eines Abrufs je Karte) ==')
    listing = {e['id']: e for e in (c.get('/equipment?per_page=300').json or [])}
    def summary(eid):
        st = [d['status'] for d in (c.get(f'/equipment/{eid}/availability').json or {}).get('availability') or []]
        return 'green' if all(x == 'green' for x in st) else 'red' if all(x == 'red' for x in st) else 'yellow'
    sample = [eid for eid, e in listing.items() if e.get('intent') != 'request'][:6] + ([blocked_id] if blocked_id in listing else [])
    check('Liste liefert availability_7d wie die Einzel-Abfrage', sample and all(listing[i].get('availability_7d') == summary(i) for i in sample),
          [(i, listing[i].get('availability_7d'), summary(i)) for i in sample])
finally:
    with sqlite3.connect(_backup_path) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)

print(f'\n{sum(results)}/{len(results)} OK')
sys.exit(0 if all(results) else 1)
