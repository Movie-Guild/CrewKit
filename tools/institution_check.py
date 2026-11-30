#!/usr/bin/env python3
"""Bewerbung als Institution end-to-end pruefen (routes/orgs.py: Organizations.post, MyOrgApplications,
AdminOrgApplications, AdminOrgApplicationById).

NUR LOKAL. Anna = Nutzer 2, Lena = Nutzer 6, Admin = Nutzer 1. Aendert Daten -- sichert die Datenbank
vorher und stellt sie am Ende wieder her.

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/institution_check.py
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
from models import Equipment, EquipmentOwner, Organization, OrgMember, SystemNotification, User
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

VALID = {'name': 'Filmklub Testhochschule', 'kind': 'hochschule', 'website': 'testhochschule.de', 'email_domain': 'testhochschule.de',
         'description': 'Kamera- und Tonausruestung des Medienlabors fuer Studierende der Filmseminare.',
         'street': 'Campusweg 1', 'postal_code': '50667', 'city': 'Köln', 'state': 'Nordrhein-Westfalen',
         'contact_role': 'Leitung Medienlabor', 'contact_email': 'medienlabor@testhochschule.de',
         'expected_members': 120, 'expected_items': 40, 'lending': 'internal', 'confirm': True}

with app.app_context():
    active_before = Organization.query.filter_by(status='active').count()
    all_before = Organization.query.count()
check('Bestehende Institutionen sind nach dem Spalten-Zusatz alle aktiv', active_before == all_before, (active_before, all_before))

anna, ah = client('user', 2)
lena, lh = client('user', 6)
admin, adh = client('admin', 1, admin=True)
guest, _ = client(None, None)

print('\n== Bewerbung ==')
r = anna.post('/orgs', json={**VALID, 'confirm': False}, headers=ah)
check('Ohne Bestaetigung -> 400', r.status_code == 400, r.json)
r = anna.post('/orgs', json={**VALID, 'postal_code': '123'}, headers=ah)
check('PLZ falsch -> 400', r.status_code == 400, r.json)
r = anna.post('/orgs', json={**VALID, 'email_domain': 'gmail.com'}, headers=ah)
check('Freemail-Domain -> 400', r.status_code == 400, r.json)
r = anna.post('/orgs', json={**VALID, 'description': 'kurz'}, headers=ah)
check('Beschreibung zu kurz -> 400', r.status_code == 400, r.json)
r = guest.post('/orgs', json=VALID)
check('Gast -> 401', r.status_code == 401, r.status_code)
r = anna.post('/orgs', json=VALID, headers=ah)
check('Gueltige Bewerbung -> 201 pending', r.status_code == 201 and r.json.get('status') == 'pending', r.json)
app_id = (r.json or {}).get('id')
check('Antwort ohne Slug (noch kein Bereich)', (r.json or {}).get('slug') is None, r.json)
r = anna.post('/orgs', json={**VALID, 'name': 'Zweite Bewerbung'}, headers=ah)
check('Zweite offene Bewerbung -> 409', r.status_code == 409, r.status_code)

with app.app_context():
    org = Organization.query.get(app_id)
    slug = org.slug
    raw = db.session.execute(db.text('SELECT application FROM organizations WHERE id=:i'), {'i': app_id}).scalar()
    check('Bewerbung verschluesselt gespeichert (E-Mail nicht im Klartext)', raw and 'medienlabor@' not in raw, (raw or '')[:40])
    check('Noch kein Anbieter-Konto, keine Mitglieder', org.owner_account_id is None and OrgMember.query.filter_by(org_id=app_id).count() == 0)
    check('Admins bekommen eine Glocke', SystemNotification.query.filter(SystemNotification.title.like('%Neue Bewerbung%')).count() >= 1)

check('Offene Bewerbung nicht in /orgs', all(o['id'] != app_id for o in (guest.get('/orgs').json or [])))
check('/orgs/<slug> -> 404 fuer Gast', guest.get(f'/orgs/{slug}').status_code == 404)
check('/orgs/<slug> -> 404 auch fuer Anna', anna.get(f'/orgs/{slug}').status_code == 404)
check('PATCH auf Bewerbung -> 404 (keine Einstellungen vor Freigabe)', anna.patch(f'/orgs/{slug}', json={'name': 'X Y Z'}, headers=ah).status_code == 404)
check('Domain anlegen vor Freigabe -> 404', anna.post(f'/orgs/{slug}/domains', json={'domain': 'testhochschule.de'}, headers=ah).status_code == 404)
mine = anna.get('/my/org-applications').json or []
check('Anna sieht eigene Bewerbung (pending)', any(a['id'] == app_id and a['status'] == 'pending' for a in mine), mine)
check('Eigene Liste zeigt keine Kontakt-Daten-Details fuer Dritte', 'application' not in (mine[0] if mine else {}))
check('Lena sieht Annas Bewerbung nicht', all(a['id'] != app_id for a in (lena.get('/my/org-applications').json or [])))

print('\n== Admin ==')
check('Nicht-Admin: Liste -> 403', anna.get('/admin/org-applications').status_code == 403)
check('Nicht-Admin: entscheiden -> 403', anna.patch(f'/admin/org-applications/{app_id}', json={'action': 'approve'}, headers=ah).status_code == 403)
lst = admin.get('/admin/org-applications?status=pending').json or []
entry = next((a for a in lst if a['id'] == app_id), {})
check('Admin sieht Bewerbung mit Kontakt-E-Mail', (entry.get('application') or {}).get('contact_email') == 'medienlabor@testhochschule.de', entry)
check('Website normalisiert (https://)', (entry.get('application') or {}).get('website') == 'https://testhochschule.de', entry.get('application'))
r = admin.patch(f'/admin/org-applications/{app_id}', json={'action': 'reject', 'note': 'kurz'}, headers=adh)
check('Ablehnen ohne Begruendung -> 400', r.status_code == 400, r.json)
r = admin.patch(f'/admin/org-applications/{app_id}', json={'action': 'approve'}, headers=adh)
check('Freischalten -> 200 active', r.status_code == 200 and r.json.get('status') == 'active', r.json)
r = admin.patch(f'/admin/org-applications/{app_id}', json={'action': 'reject', 'note': 'doch nicht, zweiter Versuch'}, headers=adh)
check('Zweite Entscheidung -> 409', r.status_code == 409, r.status_code)
with app.app_context():
    org = Organization.query.get(app_id)
    owner = EquipmentOwner.query.get(org.owner_account_id) if org.owner_account_id else None
    m = OrgMember.query.filter_by(org_id=app_id, person_type='user', person_id=2).first()
    check('Anbieter-Konto angelegt mit Adresse', owner and owner.city == 'Köln' and owner.postal_code == '50667', owner and owner.city)
    check('Anna ist Gruenderin (owner, active)', m and m.role == 'owner' and m.status == 'active')
    check('Einladungs-Link erzeugt', bool(org.invite_token))
    check('Anna bekommt Glocke "freigeschaltet"', SystemNotification.query.filter_by(recipient_id=2, recipient_type='user').filter(
        SystemNotification.title.like('%freigeschaltet%')).count() >= 1)
d = anna.get(f'/orgs/{slug}').json or {}
check('Bereich jetzt sichtbar, Anna = owner', d.get('my_role') == 'owner', d.get('my_role'))
check('In /orgs gelistet', any(o['id'] == app_id for o in (guest.get('/orgs').json or [])))
check('In /my/orgs gelistet', any(o['id'] == app_id for o in (anna.get('/my/orgs').json or [])))

print('\n== Privatsphaere der Institution (2026-10-21) ==')
with app.app_context():
    org = Organization.query.get(app_id)
    owner = EquipmentOwner.query.get(org.owner_account_id)
    check('Neu freigeschaltet: Standort = Bereich (kein genauer Pin)', org.location_visibility == 'area' and not owner.location_public,
          (org.location_visibility, owner.location_public))
    # Anzeige 12 voruebergehend der Institution geben (DB wird am Ende zurueckgesetzt)
    e = Equipment.query.get(12)
    e.owner_id, e.org_id, e.org_visibility, e.address, e.is_active = owner.id, app_id, 'public', 'Campusweg 1', True
    db.session.commit()
def place(c):
    d = c.get('/equipment/12').json or {}
    return d.get('map_mode'), bool(d.get('address'))
check('Lena (kein Mitglied): Bereich, keine Strasse', place(lena) == ('area', False), place(lena))
check('Anna (Gruenderin) sieht als Verwalterin die Adresse', anna.get('/equipment/12').json.get('address') == 'Campusweg 1')
check('Mitglied ohne Admin-Rolle darf nicht einstellen', lena.patch(f'/orgs/{slug}', json={'location_visibility': 'public'}, headers=lh).status_code == 403)
check('Unbekannter Modus -> 400', anna.patch(f'/orgs/{slug}', json={'location_visibility': 'genau'}, headers=ah).status_code == 400)
r = anna.patch(f'/orgs/{slug}', json={'location_visibility': 'members'}, headers=ah)
check('Modus "nur Mitglieder" gespeichert', r.status_code == 200 and r.json['privacy']['location'] == 'members', r.json.get('privacy'))
check('… Lena (kein Mitglied) weiter Bereich', place(lena) == ('area', False), place(lena))
with app.app_context():
    db.session.add(OrgMember(org_id=app_id, person_type='user', person_id=6, role='member', status='active'))
    db.session.commit()
check('… Lena als Mitglied: Pin + Strasse', place(lena) == ('pin', True), place(lena))
check('… Gast: Bereich', place(guest)[0] == 'area', place(guest))
r = anna.patch(f'/orgs/{slug}', json={'location_visibility': 'public'}, headers=ah)
check('Modus "alle": Gast sieht Pin', r.status_code == 200 and place(guest)[0] == 'pin', place(guest))
with app.app_context():
    check('… Anbieter-Konto mitgezogen', EquipmentOwner.query.get(Organization.query.get(app_id).owner_account_id).location_public)
anna.patch(f'/orgs/{slug}', json={'location_public': False}, headers=ah)
check('Alter Schalter location_public=false -> Bereich', place(guest)[0] == 'area' and place(lena) == ('area', False), place(lena))

anna.patch(f'/orgs/{slug}', json={'listed': False, 'show_member_count': False}, headers=ah)
check('Nicht gelistet: fehlt in /orgs', all(o['id'] != app_id for o in (guest.get('/orgs').json or [])))
check('… aber per Link erreichbar', guest.get(f'/orgs/{slug}').status_code == 200)
check('Mitgliederzahl fuer Gast ausgeblendet', guest.get(f'/orgs/{slug}').json.get('members') is None)
check('… Mitglied sieht die Zahl', isinstance(lena.get(f'/orgs/{slug}').json.get('members'), int))
check('Mitgliederliste: Lena sieht alle (Standard)', len(lena.get(f'/orgs/{slug}/members').json or []) == 2)
anna.patch(f'/orgs/{slug}', json={'member_list': 'staff'}, headers=ah)
with app.app_context():
    db.session.add(OrgMember(org_id=app_id, person_type='user', person_id=4, role='member', status='active'))
    db.session.commit()
lst = lena.get(f'/orgs/{slug}/members').json or []
check('"Nur Admins + Manager:innen": Lena sieht Gruenderin + sich, nicht Mitglied 4',
      {(m['person']['id'], m['role']) for m in lst} == {(2, 'owner'), (6, 'member')}, lst)
check('… Anna (Gruenderin) sieht alle 3', len(anna.get(f'/orgs/{slug}/members').json or []) == 3)
pr = anna.get(f'/orgs/{slug}').json.get('privacy') or {}
check('Einstellungen fuer Admins lesbar', pr == {'location': 'area', 'visibility': 'public', 'listed': False, 'show_member_count': False,
                                              'member_list': 'staff', 'search_visible': False}, pr)
check('Nicht-Admins bekommen keine Einstellungen', 'privacy' not in (lena.get(f'/orgs/{slug}').json or {}))

ids = lambda c: {e['id'] for e in (c.get(f'/orgs/{slug}/equipment').json or [])}
check('Gast sieht öffentliche Anzeige der Institution (B9 2026-10-27)', 12 in ids(guest), ids(guest))
with app.app_context():
    Equipment.query.get(12).org_visibility = 'internal'
    db.session.commit()
check('… interne nicht', 12 not in ids(guest), ids(guest))
check('… Mitglied Lena sieht die interne', 12 in ids(lena), ids(lena))
with app.app_context():
    Equipment.query.get(12).org_visibility = 'public'
    db.session.commit()

print('\n== Erscheinungsbild (2026-10-29) ==')
look = {'tagline': '  Der   Verleih\nder Medienfakultät ', 'pickup_info': 'Ausgabe Di + Do 14–16 Uhr', 'accent_color': 'amber',
        'website': 'medienlabor.testhochschule.de', 'cover_image': '/api/uploads/org/abc_def.jpg',
        'links': [{'type': 'instagram', 'url': 'https://instagram.com/medienlabor'}, {'type': 'quatsch', 'url': 'https://vimeo.com/x'},
                  {'type': 'youtube', 'url': '  '}]}
r = anna.patch(f'/orgs/{slug}', json=look, headers=ah)
d = r.json or {}
check('Speichern -> 200', r.status_code == 200, d)
check('Kurzzeile einzeilig, Leerzeichen bereinigt', d.get('tagline') == 'Der Verleih der Medienfakultät', d.get('tagline'))
check('Webseite bekommt https://', d.get('website') == 'https://medienlabor.testhochschule.de', d.get('website'))
check('Links: leere weg, unbekannte Art -> "other"', d.get('links') == [{'type': 'instagram', 'url': 'https://instagram.com/medienlabor'},
                                                                        {'type': 'other', 'url': 'https://vimeo.com/x'}], d.get('links'))
check('Farbe, Titelbild, Ausgabe gespeichert', (d.get('accent_color'), d.get('cover_image'), d.get('pickup_info')) ==
      ('amber', '/api/uploads/org/abc_def.jpg', 'Ausgabe Di + Do 14–16 Uhr'))
for label, body in (('Fremdes Logo', {'logo_url': 'https://fremde-seite.de/pixel.gif'}),
                    ('Fremdes Titelbild', {'cover_image': 'https://fremde-seite.de/x.jpg'}),
                    ('Link ohne https', {'links': [{'type': 'other', 'url': 'javascript:alert(1)'}]}),
                    ('Fuenf Links', {'links': [{'type': 'other', 'url': f'https://a.de/{i}'} for i in range(5)]}),
                    ('Unbekannte Farbe', {'accent_color': 'gold'}), ('Webseite kaputt', {'website': 'keine adresse'})):
    check(f'{label} -> 400', anna.patch(f'/orgs/{slug}', json=body, headers=ah).status_code == 400)
check('Mitglied ohne Admin-Rolle kann nicht gestalten', lena.patch(f'/orgs/{slug}', json={'tagline': 'x'}, headers=lh).status_code == 403)
g = guest.get(f'/orgs/{slug}').json or {}
check('Gast sieht Kurzzeile, Links, Ausgabe', g.get('tagline') and g.get('links') and g.get('pickup_info'), g)

print('\n== Sichtbarkeit: oeffentlich / nur angemeldete / versteckt (2026-10-29) ==')
Kira, kh = client('user', 7)
anna.patch(f'/orgs/{slug}', json={'listed': True}, headers=ah)
in_list = lambda c: any(o['id'] == app_id for o in (c.get('/orgs').json or []))
check('Unbekannte Stufe -> 400', anna.patch(f'/orgs/{slug}', json={'visibility': 'geheim'}, headers=ah).status_code == 400)
r = anna.patch(f'/orgs/{slug}', json={'visibility': 'members', 'search_visible': True}, headers=ah)
check('"Nur angemeldete" gespeichert, Google bleibt aus', r.status_code == 200 and r.json['privacy']['visibility'] == 'members'
      and r.json['privacy']['search_visible'] is False, r.json.get('privacy'))
check('… Gast: Seite 404, Anzeigen-Liste 404, nicht in der Liste',
      guest.get(f'/orgs/{slug}').status_code == 404 and guest.get(f'/orgs/{slug}/equipment').status_code == 404 and not in_list(guest))
check('… Kira (angemeldet, kein Mitglied): Seite + Liste', Kira.get(f'/orgs/{slug}').status_code == 200 and in_list(Kira))
check('… keine oeffentliche Seite fuer Suchmaschinen, nicht in der Sitemap', guest.get(f'/institution/{slug}').status_code == 404
      and f'/institution/{slug}' not in guest.get('/sitemap.xml').get_data(as_text=True))
r = anna.patch(f'/orgs/{slug}', json={'visibility': 'hidden'}, headers=ah)
check('"Versteckt" gespeichert', r.status_code == 200 and r.json['privacy']['visibility'] == 'hidden', r.json.get('privacy'))
check('… Kira: Seite 404, nicht in der Liste', Kira.get(f'/orgs/{slug}').status_code == 404 and not in_list(Kira))
check('… Kira: Beitritt ohne Link 404 (verraet nichts)', Kira.post(f'/orgs/{slug}/join', json={}, headers=kh).status_code == 404)
check('… Kira: Domain-Beitritt mit fremder Adresse 404', Kira.post(f'/orgs/{slug}/domain-join', json={'email': 'Kira@anderswo.de'},
                                                                  headers=kh).status_code == 404)
check('… Lena (Mitglied), Anna, CrewKit-Admin: Seite sichtbar', all(c.get(f'/orgs/{slug}').status_code == 200 for c in (lena, anna, admin)))
check('… Mitglied Lena: Institution in /my/orgs', any(o['id'] == app_id for o in (lena.get('/my/orgs').json or [])))
with app.app_context():
    token = Organization.query.get(app_id).invite_token
check('… Kira mit Einladungs-Link: Seite sichtbar', Kira.get(f'/orgs/{slug}?join={token}').status_code == 200)
check('… falscher Link: 404', Kira.get(f'/orgs/{slug}?join=falsch').status_code == 404)
check('… Gast mit Einladungs-Link: Seite sichtbar (sieht, wem er beitritt)', guest.get(f'/orgs/{slug}?join={token}').status_code == 200)
eq = lambda c: (c.get('/equipment/12').json or {}).get('org') or {}
check('… oeffentliche Anzeige: Gast sieht Namen, aber keinen Link', eq(guest).get('name') and eq(guest).get('linked') is False, eq(guest))
check('… Mitglied Lena: Link', eq(lena).get('linked') is True, eq(lena))
r = Kira.post(f'/orgs/{slug}/join', json={'token': token}, headers=kh)
check('… Kira tritt mit Link bei', r.status_code in (200, 201) and r.json.get('status') == 'active' and Kira.get(f'/orgs/{slug}').status_code == 200, r.json)
r = anna.patch(f'/orgs/{slug}', json={'visibility': 'public', 'search_visible': True}, headers=ah)
check('Zurueck auf oeffentlich: Google wieder moeglich, in der Sitemap', r.json['privacy']['search_visible'] is True
      and f'/institution/{slug}' in guest.get('/sitemap.xml').get_data(as_text=True), r.json.get('privacy'))
html = guest.get(f'/institution/{slug}').get_data(as_text=True)
check('Oeffentliche Seite zeigt Kurzzeile, Ausgabe, Instagram, Titelbild', all(t in html for t in (
    'Der Verleih der Medienfakultät', 'Ausgabe Di + Do', 'instagram.com/medienlabor', '/api/uploads/org/abc_def.jpg')), html[:300])
with app.app_context():
    OrgMember.query.filter_by(org_id=app_id, person_type='user', person_id=7).delete()
    db.session.commit()
anna.patch(f'/orgs/{slug}', json={'search_visible': False, 'listed': False}, headers=ah)

print('\n== Standort von Nutzer-Anzeigen folgt dem Nutzerprofil (Fund 2026-10-21) ==')
with app.app_context():
    # Anzeige 13 gehoert Shadow-Owner 5 = Anbieter-Konto von Nutzer 7
    e = Equipment.query.get(13); e.address, e.is_active = 'Teststrasse 5', True
    u7 = User.query.filter_by(email_hash=EquipmentOwner.query.get(e.owner_id).email_hash).first()
    EquipmentOwner.query.get(e.owner_id).location_public = True   # alter Zustand: am Shadow-Owner fest an
    u7.location_public = False
    db.session.commit()
d = lena.get('/equipment/13').json or {}
check('Profil "Exakte Position" aus -> Bereich, keine Strasse (trotz alter Einstellung am Anbieter-Konto)',
      d.get('map_mode') == 'area' and not d.get('address'), (d.get('map_mode'), d.get('address')))
lst = {i['id']: i for i in (lena.get('/equipment?per_page=300').json or [])}
check('… auch in der Liste', lst.get(13, {}).get('map_mode') == 'area', lst.get(13, {}).get('map_mode'))
with app.app_context():
    User.query.filter_by(email_hash=EquipmentOwner.query.get(Equipment.query.get(13).owner_id).email_hash).first().location_public = True
    db.session.commit()
check('Profil-Einstellung an -> Pin', (lena.get('/equipment/13').json or {}).get('map_mode') == 'pin')

print('\n== Ablehnung ==')
r = lena.post('/orgs', json={**VALID, 'name': 'Fake Akademie', 'contact_email': 'fake@gmail.com'}, headers=lh)
lena_id = (r.json or {}).get('id')
check('Lena bewirbt sich -> 201', r.status_code == 201, r.json)
r = admin.patch(f'/admin/org-applications/{lena_id}', json={'action': 'reject', 'note': 'Keine dienstliche Adresse, Website passt nicht.'}, headers=adh)
check('Ablehnen mit Begruendung -> 200 rejected', r.status_code == 200 and r.json.get('status') == 'rejected', r.json)
mine = lena.get('/my/org-applications').json or []
check('Lena sieht Ablehnung + Begruendung', any(a['id'] == lena_id and a['status'] == 'rejected' and 'dienstliche' in (a.get('review_note') or '') for a in mine), mine)
with app.app_context():
    o = Organization.query.get(lena_id)
    check('Abgelehnt: kein Anbieter-Konto, keine Mitglieder', o.owner_account_id is None and OrgMember.query.filter_by(org_id=lena_id).count() == 0)
check('Abgelehnte nicht oeffentlich', guest.get(f'/orgs/{o.slug}').status_code == 404)
r = lena.post('/orgs', json={**VALID, 'name': 'Echte Akademie'}, headers=lh)
check('Nach Ablehnung neue Bewerbung moeglich', r.status_code == 201, r.status_code)
check('Admin-Statistik zaehlt offene Bewerbungen', (admin.get('/admin/stats').json or {}).get('open_org_applications', 0) >= 1)

print('\n== Rollen, Austreten, Aufloesen (2026-10-27) ==')
lena_id_ = lambda: next(m['id'] for m in anna.get(f'/orgs/{slug}/members').json if m['person']['id'] == 6)
four_id = lambda: next(m['id'] for m in anna.get(f'/orgs/{slug}/members').json if m['person']['id'] == 4)
four, fh = client('user', 4)
r = anna.patch(f'/orgs/{slug}/members/{lena_id_()}', json={'action': 'role', 'role': 'admin'}, headers=ah)
check('Gruenderin macht Lena zur Admin -> 200', r.status_code == 200, r.json)
r = lena.patch(f'/orgs/{slug}/members/{four_id()}', json={'action': 'role', 'role': 'manager'}, headers=lh)
check('Admin macht Mitglied zur Manager:in -> 200', r.status_code == 200, r.json)
r = lena.patch(f'/orgs/{slug}/members/{four_id()}', json={'action': 'role', 'role': 'admin'}, headers=lh)
check('Admin ernennt Admin -> 403 (nur Gruender:in)', r.status_code == 403, r.json)
anna.patch(f'/orgs/{slug}/members/{four_id()}', json={'action': 'role', 'role': 'admin'}, headers=ah)
r = lena.patch(f'/orgs/{slug}/members/{four_id()}', json={'action': 'role', 'role': 'member'}, headers=lh)
check('Admin stuft anderen Admin herab -> 403', r.status_code == 403, r.json)
r = lena.patch(f'/orgs/{slug}/members/{four_id()}', json={'action': 'block'}, headers=lh)
check('Admin sperrt anderen Admin -> 403', r.status_code == 403, r.json)
r = anna.patch(f'/orgs/{slug}/members/{four_id()}', json={'action': 'role', 'role': 'member'}, headers=ah)
check('Gruenderin stuft Admin herab -> 200', r.status_code == 200, r.json)
d4 = four.get(f'/orgs/{slug}').json or {}
check('Aktives Mitglied bekommt my_member_id (Austreten)', d4.get('my_member_id') == four_id(), d4.get('my_member_id'))
r = four.patch(f'/orgs/{slug}/members/{d4.get("my_member_id")}', json={'action': 'leave'}, headers=fh)
check('Mitglied tritt aus -> 200', r.status_code == 200 and (four.get(f'/orgs/{slug}').json or {}).get('my_role') is None, r.json)
r = anna.delete('/user/2', json={'password': 'nur-lokal-123'}, headers=ah)
check('Konto loeschen als Gruenderin -> 409 mit Hinweis', r.status_code == 409 and 'Gründer' in (r.json or {}).get('error', ''), (r.status_code, r.json))
r = lena.post(f'/orgs/{slug}/dissolve', json={'confirm': 'Filmklub Testhochschule'}, headers=lh)
check('Aufloesen durch Admin (nicht Gruender:in) -> 403', r.status_code == 403, r.json)
r = admin.post(f'/orgs/{slug}/dissolve', json={'confirm': 'Filmklub Testhochschule'}, headers=adh)
check('Aufloesen durch CrewKit-Admin -> 403 (nicht im Namen anderer)', r.status_code == 403, r.json)
r = anna.post(f'/orgs/{slug}/dissolve', json={'confirm': 'Filmklub'}, headers=ah)
check('Falscher Name -> 400', r.status_code == 400, r.json)
with app.app_context():
    from models import RentalAgreement
    org = Organization.query.get(app_id)
    ag = RentalAgreement.query.order_by(RentalAgreement.id).first()
    ag_before = (ag.owner_id, ag.agreement_status)
    ag.owner_id, ag.agreement_status = org.owner_account_id, 'in-progress'
    db.session.commit()
r = anna.post(f'/orgs/{slug}/dissolve', json={'confirm': 'filmklub  testhochschule'}, headers=ah)
check('Offene Ausleihe -> 409', r.status_code == 409 and 'offene' in (r.json or {}).get('error', ''), r.json)
with app.app_context():
    ag = RentalAgreement.query.order_by(RentalAgreement.id).first()
    ag.owner_id, ag.agreement_status = ag_before
    db.session.commit()
r = anna.post(f'/orgs/{slug}/dissolve', json={'confirm': 'filmklub  testhochschule'}, headers=ah)
check('Aufloesen (Name ohne Gross/Klein, Leerzeichen egal) -> 200', r.status_code == 200 and r.json.get('dissolved'), r.json)
with app.app_context():
    from core.orgs import founder_block
    org = Organization.query.get(app_id)
    e12 = Equipment.query.get(12)
    check('Status dissolved, Link + Bewerbung weg', org.status == 'dissolved' and org.dissolved_at and not org.invite_token and org.application is None)
    check('Mitglieder entfernt', OrgMember.query.filter_by(org_id=app_id).count() == 0)
    check('Anzeige der Institution nicht mehr aktiv', e12 is None or not e12.is_active, e12 and e12.is_active)
    check('Lena bekommt Glocke "aufgeloest"', SystemNotification.query.filter_by(recipient_id=6, recipient_type='user').filter(
        SystemNotification.title.like('%aufgelöst%')).count() >= 1)
    check('Konto loeschen danach nicht mehr blockiert', founder_block('user', 2) is None, founder_block('user', 2))
check('Bereich -> 404', guest.get(f'/orgs/{slug}').status_code == 404 and anna.get(f'/orgs/{slug}').status_code == 404)
check('Nicht mehr in /orgs und /my/orgs', all(o['id'] != app_id for o in (guest.get('/orgs').json or []) + (anna.get('/my/orgs').json or [])))
r = anna.post(f'/orgs/{slug}/dissolve', json={'confirm': 'Filmklub Testhochschule'}, headers=ah)
check('Zweites Aufloesen -> 404', r.status_code == 404, r.status_code)

print(f"\n{sum(results)}/{len(results)} bestanden")

sys.exit(0 if all(results) else 1)
