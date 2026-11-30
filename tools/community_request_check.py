#!/usr/bin/env python3
"""Community-Vorschlag end-to-end (routes/equipment.py EquipmentPublishToCommunity, routes/community.py
AdminCommunityRequests). NUR LOKAL; sichert die Datenbank und stellt sie am Ende wieder her.

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/community_request_check.py
"""
import atexit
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


def _restore():   # auch nach einem Absturz mittendrin (GESAMTPRUEFUNG F21)
    with sqlite3.connect(_backup_path) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)
    print('Lokale Datenbank wieder auf den Stand vor dem Test zurueckgesetzt.')


atexit.register(_restore)
from datetime import datetime, timezone
from app import app, db
from models import Equipment, EquipmentOwner
from flask_jwt_extended import create_access_token, get_csrf_token

results = []
def check(label, cond, detail=''):
    cond = bool(cond); results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {detail}'))

def client(kind, pid, admin=False):
    c = app.test_client(); h = {}
    if kind:
        with app.app_context():
            tok = create_access_token(identity={'id': pid, 'role': kind, 'is_super_admin': admin},
                                      additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
            h = {'X-CSRF-TOKEN': get_csrf_token(tok)}
        c.set_cookie('access_token_cookie', tok)
    return c, h

with app.app_context():
    eq = Equipment.query.filter(Equipment.listing_type == 'location', Equipment.is_community_owned.is_(False),
                                ~EquipmentOwner.query.filter(EquipmentOwner.id == Equipment.owner_id,
                                                             EquipmentOwner._password_hash.like('!no-login-%')).exists()).first()
    eid, oid = eq.id, eq.owner_id
    other = Equipment.query.filter(Equipment.owner_id != oid, Equipment.listing_type == 'location',
                                   Equipment.is_community_owned.is_(False)).first()
    other_owner = other.owner_id if other else None
owner, oh = client('owner', oid)
admin, ah = client('admin', 1, admin=True)
guest, _ = client(None, None)
GOOD = {'permit_rules': 'Laut Stadt: private, nicht-kommerzielle Aufnahmen ohne Aufbauten erlaubt; Drohnen verboten.',
        'sources': 'https://www.stadt-beispiel.de/parks/filmen', 'public_access': True, 'address_public_ok': True}

print(f'\n== Vorschlag (Drehort {eid}, Anbieter {oid}) ==')
check('Ohne Bestaetigungen -> 400', owner.post(f'/equipment/{eid}/publish-to-community', json={**GOOD, 'public_access': False}, headers=oh).status_code == 400)
check('Ohne https-Quelle -> 400', owner.post(f'/equipment/{eid}/publish-to-community', json={**GOOD, 'sources': 'Hab gehört'}, headers=oh).status_code == 400)
check('Regeln zu kurz -> 400', owner.post(f'/equipment/{eid}/publish-to-community', json={**GOOD, 'permit_rules': 'geht'}, headers=oh).status_code == 400)
if other_owner:
    c2, h2 = client('owner', other_owner)
    check('Fremde Anzeige -> 404', c2.post(f'/equipment/{eid}/publish-to-community', json=GOOD, headers=h2).status_code == 404)
r = owner.post(f'/equipment/{eid}/publish-to-community', json=GOOD, headers=oh)
check('Gueltiger Vorschlag -> 202 pending', r.status_code == 202, r.json)
with app.app_context():
    e = Equipment.query.get(eid)
    check('Noch NICHT Community (Adresse bleibt privat)', e.is_community_owned is False and e.community_status == 'pending')
check('Doppelt -> 409', owner.post(f'/equipment/{eid}/publish-to-community', json=GOOD, headers=oh).status_code == 409)
d = owner.get(f'/equipment/{eid}').json or {}
check('Besitzer:in sieht Status + Angaben', d.get('community_status') == 'pending' and (d.get('community_request') or {}).get('sources'), d.get('community_request'))
g = guest.get(f'/equipment/{eid}').json or {}
check('Gast sieht weder Status noch Angaben', 'community_status' not in g and 'community_request' not in g, [k for k in g if k.startswith('community')])

print('\n== Admin ==')
check('Nicht-Admin: Liste -> 403', owner.get('/admin/community-requests').status_code == 403)
lst = admin.get('/admin/community-requests').json or []
check('Admin sieht Vorschlag mit Quelle', any(i['id'] == eid and 'stadt-beispiel' in i.get('sources', '') for i in lst), lst[:1])
check('Statistik zaehlt', (admin.get('/admin/stats').json or {}).get('open_community_requests', 0) >= 1)
check('Ablehnen ohne Begruendung -> 400', admin.patch(f'/admin/community-requests/{eid}', json={'action': 'reject'}, headers=ah).status_code == 400)
r = admin.patch(f'/admin/community-requests/{eid}', json={'action': 'reject', 'note': 'Quelle nennt nur Fotos, keine Filme.'}, headers=ah)
check('Ablehnen -> 200 rejected', r.status_code == 200 and r.json.get('community_status') == 'rejected', r.json)
d = owner.get(f'/equipment/{eid}').json or {}
check('Besitzer:in sieht Begruendung', 'keine Filme' in ((d.get('community_request') or {}).get('decision_note') or ''), d.get('community_request'))
r = owner.post(f'/equipment/{eid}/publish-to-community', json=GOOD, headers=oh)
check('Neuer Vorschlag nach Ablehnung -> 202', r.status_code == 202, r.json)
r = admin.patch(f'/admin/community-requests/{eid}', json={'action': 'approve'}, headers=ah)
check('Annehmen -> Community-Drehort', r.status_code == 200 and r.json.get('is_community_owned') is True, r.json)
g = guest.get(f'/equipment/{eid}').json or {}
pd = g.get('place_details') or {}
check('Oeffentlich: Pin + Regeln + Quelle', g.get('map_mode') == 'pin' and 'Drohnen' in (pd.get('permit_rules') or '') and pd.get('sources'), (g.get('map_mode'), pd))
check('Hinweis-Text angehaengt', 'Community-Drehort' in (g.get('description') or ''))
check('Zweite Entscheidung -> 404', admin.patch(f'/admin/community-requests/{eid}', json={'action': 'approve'}, headers=ah).status_code == 404)
check('Besitzer:in kann nicht mehr direkt bearbeiten', owner.patch(f'/equipment/{eid}', json={'name': 'Neu'}, headers=oh).status_code in (403, 404))

print(f"\n{sum(results)}/{len(results)} bestanden")
sys.exit(0 if all(results) else 1)
