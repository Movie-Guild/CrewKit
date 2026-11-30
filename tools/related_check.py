#!/usr/bin/env python3
""""Passt dazu" (GET /equipment/<id>/related, core/related.py). NUR LOKAL; sichert die Datenbank und stellt sie wieder her.

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/related_check.py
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
from app import app, db
from models import Cart, CartItem, Equipment, EquipmentOwner

results = []
def check(label, cond, detail=''):
    cond = bool(cond); results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {detail}'))

c = app.test_client()
rel = lambda i: {x['id']: x for x in (c.get(f'/equipment/{i}/related').json or [])}
try:
    with app.app_context():
        cams = Equipment.query.filter_by(type='Kamera', is_active=True, intent='offer', listing_type='equipment').order_by(Equipment.id).all()
        cam = cams[0]
        others = Equipment.query.filter(Equipment.owner_id != cam.owner_id, Equipment.is_active.is_(True), Equipment.intent == 'offer',
                                        Equipment.listing_type == 'equipment', Equipment.type != 'Kamera').all()
        partner = others[0]
        partner.org_visibility = None
        EquipmentOwner.query.get(partner.owner_id).on_vacation = False
        cart = Cart.query.first()
        db.session.add_all([CartItem(cart_id=cart.id, equipment_id=cam.id, quantity=1), CartItem(cart_id=cart.id, equipment_id=partner.id, quantity=1)])
        request = Equipment.query.filter_by(intent='request').first()
        db.session.commit()
        cam_id, partner_id, request_id = cam.id, partner.id, request.id if request else None
    r = rel(cam_id)
    check('Zusammen angefragt -> erscheint, mit Grund', partner_id in r and r[partner_id]['reason'] == 'Oft zusammen angefragt', r)
    reasons = [x['reason'] for x in r.values()]
    first_other = next((i for i, x in enumerate(reasons) if x != 'Oft zusammen angefragt'), len(reasons))
    check('Zusammen Angefragtes steht vor allem anderen', all(x == 'Oft zusammen angefragt' for x in reasons[:first_other])
          and 'Oft zusammen angefragt' not in reasons[first_other:], reasons)
    check('Nie das Geraet selbst', cam_id not in r)
    check('Hoechstens 6', len(r) <= 6)
    with app.app_context():
        Equipment.query.get(partner_id).org_visibility = 'internal'
        db.session.commit()
    check('Interne Institutions-Anzeige nie', partner_id not in rel(cam_id))
    with app.app_context():
        e = Equipment.query.get(partner_id); e.org_visibility = None
        EquipmentOwner.query.get(e.owner_id).on_vacation = True
        db.session.commit()
    check('Anbieter:in im Urlaub nie', partner_id not in rel(cam_id))
    if request_id:
        check('Gesuch: keine Vorschlaege', rel(request_id) == {})
    check('Unbekannte Anzeige: leere Liste', c.get('/equipment/999999/related').json == [])
finally:
    with sqlite3.connect(_backup_path) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)

print(f'\n{sum(results)}/{len(results)} OK')
sys.exit(0 if all(results) else 1)
