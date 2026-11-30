#!/usr/bin/env python3
"""Admin-Faelle end-to-end (core/cases.py, routes/cases.py, Lizenzen, Schadensfaelle, Admin-Rechte). NUR LOKAL; sichert die
Datenbank und stellt sie am Ende wieder her. Anna = Nutzer 2, Admin = Nutzer 1 (Super-Admin).

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/admin_cases_check.py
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
from datetime import datetime, timezone
from app import app, db
import core.rental_flow as _flow
from flask_jwt_extended import create_access_token, get_csrf_token
from models import (DamageClaim, EquipmentDamage, EquipmentOwner, Organization, RentalAgreement, Report, SystemNotification, User)

_flow.send_email = lambda *a, **k: True   # keine echten Mails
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

def bells(pid, kind, url_part):
    with app.app_context():
        return SystemNotification.query.filter(SystemNotification.recipient_id == pid, SystemNotification.recipient_type == kind,
                                               SystemNotification.action_url.like(f'%{url_part}%')).count()

VALID = {'name': 'Filmklub Fallprüfung', 'kind': 'hochschule', 'website': 'fallpruefung-hs.de', 'email_domain': 'fallpruefung-hs.de',
         'description': 'Kamera- und Tonausruestung des Medienlabors fuer Studierende der Filmseminare.',
         'street': 'Campusweg 1', 'postal_code': '50667', 'city': 'Köln', 'state': 'Nordrhein-Westfalen',
         'contact_role': 'Leitung Medienlabor', 'contact_email': 'medienlabor@fallpruefung-hs.de',
         'expected_members': 120, 'expected_items': 40, 'lending': 'internal', 'confirm': True}

try:
    with app.app_context():
        Organization.query.filter_by(created_by_type='user', created_by_id=2, status='pending').delete()
        db.session.commit()
    anna, ah = client('user', 2)
    admin, adh = client('admin', 1, admin=True)
    mod, mh = client('admin', 1, admin=False)     # gleiche Person, aber ohne Super-Admin-Recht im Token
    guest, _ = client(None, None)

    print('\n== Bewerbung: Glocke mit Direktlink, Rueckfrage, Antwort ==')
    r = anna.post('/orgs', json=VALID, headers=ah)
    oid = (r.json or {}).get('id')
    check('Bewerbung -> 201', r.status_code == 201, r.json)
    check('Admin-Glocke fuehrt direkt zur Bewerbung', bells(1, 'user', f'/admin/institutions/{oid}') >= 1)
    r = admin.post(f'/admin/cases/org_application/{oid}/notes', json={'body': 'Interne Notiz: Website geprüft.'}, headers=adh)
    check('Interne Notiz -> 201', r.status_code == 201, r.json)
    r = anna.get(f'/cases/org_application/{oid}/notes')
    check('Bewerber:in sieht interne Notiz NICHT', r.status_code == 200 and r.json['notes'] == [], r.json)
    r = admin.post(f'/admin/cases/org_application/{oid}/notes', json={'body': 'Bitte bestätigt kurz, wer das Medienlabor leitet.', 'visibility': 'parties', 'ask': True}, headers=adh)
    check('Rueckfrage -> 201, Fall wartet', r.status_code == 201 and r.json.get('waiting_on') == 'parties', r.json)
    check('Bewerber:in bekommt Glocke zur Seite /institutionen', bells(2, 'user', '/institutionen') >= 1)
    r = anna.get(f'/cases/org_application/{oid}/notes')
    check('Bewerber:in sieht Rueckfrage + "wartet auf dich"', len(r.json['notes']) == 1 and r.json['waiting_on_you'] is True, r.json)
    before = bells(1, 'user', f'/admin/institutions/{oid}')
    r = anna.post(f'/cases/org_application/{oid}/notes', json={'body': 'Ich leite das Labor seit 2024.'}, headers=ah)
    check('Antwort -> 201, wartet nicht mehr', r.status_code == 201 and r.json['waiting_on_you'] is False, r.json)
    check('Admin bekommt Glocke zur Antwort', bells(1, 'user', f'/admin/institutions/{oid}') > before)
    lena, lh = client('user', 6)
    check('Fremde Person: Verlauf 404', lena.get(f'/cases/org_application/{oid}/notes').status_code == 404)
    check('Gast: 401', guest.get(f'/cases/org_application/{oid}/notes').status_code == 401)
    check('Nicht-Admin: Admin-Verlauf 403', anna.get(f'/admin/cases/org_application/{oid}').status_code == 403)
    full = admin.get(f'/admin/cases/org_application/{oid}').json
    check('Admin sieht alles (intern + Rueckfrage + Antwort)', len(full['notes']) == 3, full)

    print('\n== Uebernehmen ==')
    r = admin.post(f'/admin/cases/org_application/{oid}/assign', json={'action': 'take'}, headers=adh)
    check('Uebernehmen -> zustaendig', r.status_code == 200 and r.json['assigned_admin_id'] == 1, r.json)
    q = admin.get('/admin/queue').json
    item = next((i for i in q if i['case_type'] == 'org_application' and i['case_id'] == oid), None)
    check('Offene Aufgaben zeigen Fall mit Zustaendigkeit', item and item['assigned_admin_id'] == 1 and item['url'] == f'/admin/institutions/{oid}', item)
    check('Antwort sagt "du bist zustaendig"', r.json.get('assigned_to_me') is True and r.json.get('can_release') is True, r.json)
    def take_notes():
        return sum('übernommen' in n['body'] for n in admin.get(f'/admin/cases/org_application/{oid}').json['notes'])
    n_before = take_notes()
    r = admin.post(f'/admin/cases/org_application/{oid}/assign', json={'action': 'take'}, headers=adh)
    check('Zweimal uebernehmen -> 409, kein zweiter Eintrag (F47)', r.status_code == 409 and take_notes() == n_before, r.json)
    # Zweiter Admin (Jonas = Nutzer 9, nur fuer diesen Test Admin ohne Super-Admin-Recht)
    with app.app_context():
        User.query.get(9).is_admin = True
        db.session.commit()
    other, oth = client('admin', 9)
    meta = other.get(f'/admin/cases/org_application/{oid}').json
    check('Anderer Admin: nicht zustaendig, darf nicht abgeben', meta['assigned_to_me'] is False and meta['can_release'] is False, meta)
    r = other.post(f'/admin/cases/org_application/{oid}/assign', json={'action': 'release'}, headers=oth)
    check('Anderer Admin gibt fremden Fall ab -> 403', r.status_code == 403 and admin.get(f'/admin/cases/org_application/{oid}').json['assigned_admin_id'] == 1, r.json)
    r = other.post(f'/admin/cases/org_application/{oid}/assign', json={'action': 'take'}, headers=oth)
    check('Anderer Admin uebernimmt (Vertretung)', r.status_code == 200 and r.json['assigned_admin_id'] == 9 and r.json['assigned_to_me'] is True, r.json)
    full = admin.get(f'/admin/cases/org_application/{oid}').json
    check('Vertretung steht im Verlauf', any('(Vertretung)' in n['body'] for n in full['notes']) and full['can_release'] is True, full['notes'][-1])
    r = admin.post(f'/admin/cases/org_application/{oid}/assign', json={'action': 'release'}, headers=adh)
    check('Super-Admin gibt fremden Fall ab -> frei + Eintrag', r.status_code == 200 and r.json['assigned_admin_id'] is None
          and any('(Super-Admin)' in n['body'] for n in admin.get(f'/admin/cases/org_application/{oid}').json['notes']), r.json)
    r = admin.post(f'/admin/cases/org_application/{oid}/assign', json={'action': 'release'}, headers=adh)
    check('Freien Fall abgeben -> 409', r.status_code == 409, r.json)
    admin.post(f'/admin/cases/org_application/{oid}/assign', json={'action': 'take'}, headers=adh)
    check('Abgeben -> frei', admin.post(f'/admin/cases/org_application/{oid}/assign', json={'action': 'release'}, headers=adh).json['assigned_admin_id'] is None)
    r = admin.patch(f'/admin/org-applications/{oid}', json={'action': 'approve', 'note': 'Willkommen!'}, headers=adh)
    check('Freischalten -> 200', r.status_code == 200, r.json)
    notes = anna.get(f'/cases/org_application/{oid}/notes').json['notes']
    check('Entscheidung steht im Verlauf der Person', any('Freigeschaltet' in n['body'] for n in notes), notes)

    print('\n== Lizenz-Anfrage ==')
    with app.app_context():
        slug = Organization.query.get(oid).slug
    r = anna.post(f'/orgs/{slug}/license', json={}, headers=ah)
    check('Ohne Begruendung -> 400', r.status_code == 400, r.json)
    r = anna.post(f'/orgs/{slug}/license', json={'note': 'Wir haben 140 Studierende und 120 Geräte im Labor.'}, headers=ah)
    check('Anfrage -> 200', r.status_code == 200 and r.json.get('plan_request_note'), r.json)
    check('Admin-Glocke fuehrt zu Lizenzen (nicht in die Institution)', bells(1, 'user', f'/admin/licenses/{oid}') >= 1)
    check('Doppelte Anfrage -> 409', anna.post(f'/orgs/{slug}/license', json={'note': 'Nochmal bitte, ganz dringend.'}, headers=ah).status_code == 409)
    lst = admin.get('/admin/org-licenses').json
    row = next((o for o in lst if o['id'] == oid), None)
    check('Admin-Liste zeigt Anfrage mit Wunsch, Auslastung, Ansprechpersonen', row and row['plan_request_note'] and 'members' in row and row['managers'], row)
    check('Nicht-Admin: Lizenz-Liste 403', anna.get('/admin/org-licenses').status_code == 403)
    r = admin.post(f'/admin/cases/org_license/{oid}/notes', json={'body': 'Wofür braucht ihr mehr als 100 Geräte?', 'visibility': 'parties', 'ask': True}, headers=adh)
    check('Rueckfrage zur Lizenz -> Glocke an Institutions-Admins', r.status_code == 201 and bells(2, 'user', f'/org/{slug}') >= 1)
    check('Institutions-Admin sieht Rueckfrage', anna.get(f'/cases/org_license/{oid}/notes').json['waiting_on_you'] is True)
    check('Ablehnen ohne Begruendung -> 400', admin.patch(f'/admin/org-licenses/{oid}', json={'action': 'reject'}, headers=adh).status_code == 400)
    r = admin.patch(f'/admin/org-licenses/{oid}', json={'action': 'reject', 'note': 'Bitte erst die Domain bestätigen.'}, headers=adh)
    check('Ablehnen -> rejected', r.status_code == 200 and r.json['plan_review_status'] == 'rejected', r.json)
    r = admin.patch(f'/admin/org-licenses/{oid}', json={'action': 'reject', 'note': 'Bitte erst die Domain bestätigen.'}, headers=adh)
    check('Zweimal ablehnen -> 409 (F47)', r.status_code == 409, r.json)
    check('Nicht mehr in offenen Lizenzen', all(o['id'] != oid for o in admin.get('/admin/org-licenses').json))
    r = anna.post(f'/orgs/{slug}/license', json={'note': 'Domain ist bestätigt, bitte nochmal prüfen.'}, headers=ah)
    check('Neue Anfrage nach Ablehnung moeglich', r.status_code == 200 and r.json.get('plan_review_status') is None, r.json)
    r = admin.patch(f'/admin/org-licenses/{oid}', json={'action': 'approve'}, headers=adh)
    check('Freischalten -> pro', r.status_code == 200 and r.json['plan'] == 'pro', r.json)
    r = admin.patch(f'/admin/org-licenses/{oid}', json={'action': 'downgrade', 'note': 'Testweise zurück auf kostenlos.'}, headers=adh)
    check('Zurueckstufen mit Begruendung -> free', r.status_code == 200 and r.json['plan'] == 'free', r.json)

    print('\n== Schadensfall ==')
    with app.app_context():
        ag = RentalAgreement.query.filter(RentalAgreement.cart_item_id.isnot(None), RentalAgreement.owner_id.isnot(None),
                                          RentalAgreement.user_id.isnot(None)).first()
        ag.agreement_status, ag.user_return_confirmed, ag.owner_return_confirmed = 'active', False, False
        ag.deposit_status, ag.deposit_provider_reference = 'none', None
        DamageClaim.query.filter_by(agreement_id=ag.id).delete()
        db.session.commit()
        aid, renter_id, owner_id = ag.id, ag.user_id, ag.owner_id
        from core.collaborators import person_keys
        involved = {i for t, i in person_keys('user', renter_id) | person_keys('owner', owner_id) if t == 'user'} | {1}
        outsider = User.query.filter(User.id.notin_(involved), User.is_admin.is_(False), User.anonymized_at.is_(None)).first().id
    renter, rh = client('user', renter_id)
    owner, oh = client('owner', owner_id)
    out, _ = client('user', outsider)
    r = renter.post('/damage-claims', json={'agreement_id': aid, 'description': 'Kratzer am Objektiv nach dem Dreh entdeckt.'}, headers=rh)
    check('Vor der Uebergabe -> 409 (F48)', r.status_code == 409 and 'Übergabe' in r.json.get('error', ''), (r.status_code, r.json))
    with app.app_context():
        RentalAgreement.query.get(aid).handed_over_at = datetime.utcnow()
        db.session.commit()
    check('Beschreibung zu kurz -> 400', renter.post('/damage-claims', json={'agreement_id': aid, 'description': 'kaputt'}, headers=rh).status_code == 400)
    r = renter.post('/damage-claims', json={'agreement_id': aid, 'description': 'Kratzer am Objektiv nach dem Dreh entdeckt.'}, headers=rh)
    cid = (r.json or {}).get('id')
    check('Meldung -> 201 mit Status', r.status_code == 201 and r.json['status'] == 'reported' and r.json['my_side'] == 'user', r.json)
    check('Admin-Glocke fuehrt direkt zum Fall', bells(1, 'user', f'/admin/damage_claims/{cid}') >= 1)
    r = renter.post('/damage-claims', json={'agreement_id': aid, 'description': 'Noch ein Kratzer am Objektiv entdeckt.'}, headers=rh)
    check('Zweiter offener Fall derselben Seite -> 409 (F48)', r.status_code == 409, (r.status_code, r.json))
    lst = owner.get(f'/rental/agreements/{aid}/damage-claims').json
    check('Andere Seite sieht den Fall (Status, Seite)', lst and lst[0]['id'] == cid and lst[0]['my_side'] == 'owner', lst)
    check('Fremde Person: Fall-Verlauf 404', out.get(f'/cases/damage_claim/{cid}/notes').status_code == 404)
    r = owner.post(f'/cases/damage_claim/{cid}/notes', json={'body': 'Der Kratzer war schon vorher da, siehe Übergabe.'}, headers=oh)
    check('Beteiligte schreiben im Fall (nicht in allgemeinen Kommentaren)', r.status_code == 201)
    notes = renter.get(f'/cases/damage_claim/{cid}/notes').json['notes']
    check('Beide sehen den Verlauf (Meldung + Antwort)', len(notes) == 2 and 'Kratzer' in notes[1]['body'], notes)
    adm = admin.get('/admin/damage_claims').json
    row = next((c for c in adm if c['id'] == cid), None)
    check('Admin-Liste mit Namen, Anzeige, Zustandsberichten', row and row['renter']['name'] and row['owner']['name'] and 'condition_reports' in row, row)
    check('Kaution-Abschluss ohne Kaution -> 400', admin.patch(f'/admin/damage_claims/{cid}', json={'status': 'resolved_deposit', 'resolution_notes': 'Kaution einbehalten'}, headers=adh).status_code == 400)
    r = admin.patch(f'/admin/damage_claims/{cid}', json={'status': 'under_review'}, headers=adh)
    check('Pruefung starten -> under_review', r.status_code == 200 and r.json['status'] == 'under_review', r.json)
    before = bells(2, 'user', '/damage') + bells(1, 'owner', '/damage')
    r = admin.patch(f'/admin/damage_claims/{cid}', json={'status': 'under_review'}, headers=adh)
    check('Pruefung zweimal starten -> 409, keine neue Glocke (F47)', r.status_code == 409
          and bells(2, 'user', '/damage') + bells(1, 'owner', '/damage') == before, r.json)
    r = renter.post(f'/damage-claims/{cid}/settle', json={'agree': True}, headers=rh)
    check('Eine Seite einig -> wartet', r.status_code == 200 and r.json['result'] == 'waiting', r.json)
    r = owner.post(f'/damage-claims/{cid}/settle', json={'agree': True}, headers=oh)
    check('Beide einig -> geeinigt', r.status_code == 200 and r.json['result'] == 'settled' and r.json['claim']['status'] == 'settled', r.json)
    check('Abgeschlossenen Fall nicht nochmal entscheiden -> 409', admin.patch(f'/admin/damage_claims/{cid}', json={'status': 'dismissed', 'resolution_notes': 'egal egal egal'}, headers=adh).status_code == 409)
    r = owner.post('/damage-claims', json={'agreement_id': aid, 'description': 'Akku lädt nach der Rückgabe nicht mehr.'}, headers=oh)
    cid2 = r.json['id']
    check('Bestaetigen ohne Begruendung -> 400', admin.patch(f'/admin/damage_claims/{cid2}', json={'status': 'confirmed'}, headers=adh).status_code == 400)
    r = admin.patch(f'/admin/damage_claims/{cid2}', json={'status': 'confirmed', 'resolution_notes': 'Fotos zeigen den Defekt eindeutig.'}, headers=adh)
    check('Schaden bestaetigt -> 200', r.status_code == 200 and r.json['status'] == 'confirmed', r.json)
    with app.app_context():
        check('Bestaetigter Schaden steht bei der Anzeige', EquipmentDamage.query.filter_by(claim_id=cid2).count() == 1)
    notes = owner.get(f'/cases/damage_claim/{cid2}/notes').json['notes']
    check('Begruendung im Verlauf beider Seiten', any('Fotos zeigen' in n['body'] for n in notes), notes)

    print('\n== Rechte der Admins ==')
    check('Admin entscheidet nicht fuer Mieter:in (PATCH 403)', admin.patch(f'/rental/agreements/{aid}', json={'user_decision': 'accept'}, headers=adh).status_code == 403)
    check('Admin schreibt nicht als Anbieter:in (Nachricht 403)', admin.post(f'/rental/agreements/{aid}/messages', json={'content': 'x'}, headers=adh).status_code == 403)
    check('Admin meldet nicht im Namen anderer (403)', admin.post('/report', json={'reporter_id': 2, 'reporter_type': 'user', 'report_type': 'person', 'category': 'other', 'reported_user_id': 6}, headers=adh).status_code == 403)
    with app.app_context():
        ag = RentalAgreement.query.get(aid); ag.agreement_status = 'in-progress'; db.session.commit()
    check('Moderator (kein Super-Admin) loescht keine fremde Ausleihe (403)', mod.delete(f'/rental/agreements/{aid}/user', headers=mh).status_code == 403)
    users = admin.get('/admin/users').json
    check('Admin-Liste ohne Telefon/Adresse/Geburtsdatum', users and not any(k in users[0] for k in ('phone', 'address', 'date_of_birth', 'bio')), sorted(users[0]))
    eqs = admin.get('/admin/equipment').json
    check('Anzeigen-Liste ohne Anbieter-Adresse', eqs and set(eqs[0]['owner'] or {}) <= {'id', 'firstName', 'lastName'}, eqs[0].get('owner'))
    with app.app_context():
        community = EquipmentOwner.query.filter(EquipmentOwner._password_hash.like('!no-login-%')).first()
    if community:
        check('System-Konto nicht loeschbar (400)', admin.delete(f'/admin/owner/{community.id}', headers=adh).status_code == 400)
        check('System-Konto nicht sperrbar (400)', admin.patch(f'/admin/owner/{community.id}/restriction', json={'type': 'lock', 'action': 'apply'}, headers=adh).status_code == 400)
    check('Moderator loescht keine Konten (403)', mod.delete('/admin/user/6', headers=mh).status_code == 403)
    with app.app_context():
        u6 = User.query.get(6); name_before = u6.firstName
    r = admin.delete('/admin/user/6', headers=adh)
    with app.app_context():
        u6 = User.query.get(6)
        gone = u6 is not None and (u6.anonymized_at is not None or r.status_code == 409)
    check('Super-Admin "loescht" = anonymisieren (Zeile bleibt) oder 409 mit offenen Faellen', gone, (r.status_code, r.json))

    print('\n== Projekte: Admins nicht automatisch im Team ==')
    with app.app_context():
        from models import Project, ProjectDate
        proj = Project.query.filter(Project.user_id != 1).first()
        proj.is_published = False
        db.session.commit()
        hid_id = proj.id
        day = ProjectDate.query.filter_by(project_id=hid_id).first()
        day_id = day.id if day else None
    check('Verstecktes Projekt: Admin ohne Mitgliedschaft sieht es nicht (404)', admin.get(f'/project/{hid_id}').status_code == 404)
    if day_id:
        check('Dispo fremder Projekte: 404 fuer Admin', admin.get(f'/project/{hid_id}/date/{day_id}/callsheet').status_code == 404)
    check('Admin aendert fremde Projekte nicht (403)', admin.patch(f'/project/{hid_id}', json={'title': 'Gekapert'}, headers=adh).status_code in (403, 404))
    check('Admin legt kein Projekt im Namen anderer an (403)', admin.post('/projects', json={'title': 'Fremd', 'user_id': 2}, headers=adh).status_code == 403)

    print('\n== Meldungen ==')
    r = anna.post('/report', json={'reporter_id': 2, 'reporter_type': 'user', 'report_type': 'person', 'category': 'other',
                                   'reported_user_id': 3, 'description': 'Testmeldung'}, headers=ah)
    rid = r.json.get('id')
    check('Neue Meldung -> Admin-Glocke mit Direktlink', bells(1, 'user', f'/admin/reports/{rid}') >= 1)
    before = bells(2, 'user', '/meine-meldungen')
    admin.patch(f'/admin/report/{rid}', json={'status': 'resolved', 'reason': 'Wir haben die Person verwarnt.'}, headers=adh)
    check('Erledigt -> meldende Person bekommt Bescheid', bells(2, 'user', '/meine-meldungen') > before)
    before = bells(2, 'user', '/meine-meldungen')
    r = admin.patch(f'/admin/report/{rid}', json={'status': 'dismissed', 'reason': 'Doch kein Verstoß.'}, headers=adh)
    check('Entscheidung umdrehen -> 409, keine zweite Nachricht (F47)', r.status_code == 409 and bells(2, 'user', '/meine-meldungen') == before, r.json)
    check('Wieder oeffnen geht', admin.patch(f'/admin/report/{rid}', json={'status': 'investigating'}, headers=adh).status_code == 200)
    admin.patch(f'/admin/report/{rid}', json={'status': 'resolved', 'reason': 'Wir haben die Person verwarnt.'}, headers=adh)
    full = admin.get(f'/admin/cases/report/{rid}').json
    check('Entscheidung im (internen) Verlauf', any('Erledigt' in n['body'] for n in full['notes']), full)
    check('Meldung: keine Rueckfrage an Beteiligte (400)', admin.post(f'/admin/cases/report/{rid}/notes', json={'body': 'Hallo', 'visibility': 'parties'}, headers=adh).status_code == 400)

    with app.app_context():
        from models import CartItem, Equipment, MaintenanceRun
        used = Equipment.query.join(CartItem, CartItem.equipment_id == Equipment.id).filter(Equipment.is_community_owned.is_(False)).first()
        used_id, used_owner = used.id, used.owner_id
        unused = Equipment.query.filter(~Equipment.id.in_(db.session.query(CartItem.equipment_id).filter(CartItem.equipment_id.isnot(None))),
                                        Equipment.is_community_owned.is_(False)).first()
        unused_id = unused.id if unused else None

    print('\n== Admin: Wert einer Anzeige setzen (nan/inf/negativ/zu gross abgelehnt, F239) ==')
    with app.app_context():
        before_value = Equipment.query.get(used_id).estimated_value
    for label, bad in (('nan', 'nan'), ('inf', 'inf'), ('-Infinity', '-Infinity'), ('negativ', -5), ('true', True), ('Liste', [1]), ('zu gross', 1e12), ('Text', 'viel'), ('leer', None)):
        r = admin.patch(f'/admin/equipment/{used_id}', json={'estimated_value': bad}, headers=adh)
        with app.app_context():
            same = Equipment.query.get(used_id).estimated_value == before_value
        check(f'Wert {label} -> 400, nichts gespeichert', r.status_code == 400 and same, (r.status_code, r.json))
    r = admin.patch(f'/admin/equipment/{used_id}', json={'estimated_value': '1234.5'}, headers=adh)
    with app.app_context():
        check('Gueltiger Wert (Text mit Punkt) wird gespeichert', r.status_code == 200 and Equipment.query.get(used_id).estimated_value == 1234.5, (r.status_code, r.json))
    r = admin.patch(f'/admin/equipment/{used_id}', json={'estimated_value': 0}, headers=adh)
    with app.app_context():
        check('Wert 0 ist erlaubt', r.status_code == 200 and Equipment.query.get(used_id).estimated_value == 0, (r.status_code, r.json))

    print('\n== Admin-Schreibwege: Randwerte der Feld-Sonde (22.11.) ==')
    from models import AccountTotp, AdminAuditLog, FeedbackSubmission, IdentityVerification, ThreadParticipant
    tgt = 4   # normale, bestaetigte Person als Ziel (Nr. 3 ist im lokalen Bestand ein geloeschtes Konto)
    with app.app_context():
        fb = FeedbackSubmission(user_id=2, category='other', message='Probe: Fehler auf der Startseite', status='open')
        db.session.add(fb)
        db.session.commit()
        fid = fb.id
    for label, bad in (('5001 Zeichen', 'x' * 5001), ('Liste', ['a']), ('Zahl', 5)):
        r = admin.patch(f'/admin/feedback/{fid}', json={'admin_notes': bad, 'status': 'resolved'}, headers=adh)
        with app.app_context():
            f = FeedbackSubmission.query.get(fid)
            untouched = f.admin_notes is None and f.status == 'open'
        check(f'Feedback-Notiz {label} -> 400, auch der Status bleibt', r.status_code == 400 and untouched, (r.status_code, r.json))
    r = admin.patch(f'/admin/feedback/{fid}', json={'admin_notes': 'x' * 5000}, headers=adh)
    check('Feedback-Notiz mit 5000 Zeichen -> 200', r.status_code == 200 and len(r.json['admin_notes']) == 5000, r.status_code)
    check('Feedback-Notiz null loescht sie', admin.patch(f'/admin/feedback/{fid}', json={'admin_notes': None}, headers=adh).json['admin_notes'] is None)
    for label, bad in (('5001 Zeichen', 'x' * 5001), ('Liste', ['a'])):
        r = admin.patch(f'/admin/report/{rid}', json={'admin_notes': bad}, headers=adh)
        check(f'Meldungs-Notiz {label} -> 400', r.status_code == 400, (r.status_code, r.json))
    admin.patch(f'/admin/report/{rid}', json={'status': 'pending'}, headers=adh)
    with app.app_context():
        rep = Report.query.get(rid)
        check('Meldung wieder offen: "entschieden von/am" ist leer', rep.status == 'pending' and rep.resolved_by is None and rep.resolved_at is None, (rep.status, rep.resolved_by, rep.resolved_at))
    admin.patch(f'/admin/report/{rid}', json={'status': 'resolved', 'reason': 'Wir haben die Person verwarnt.'}, headers=adh)

    with app.app_context():
        p1 = Project.query.get(1)
        proj_before = (p1.is_published, p1.moderation_hidden_at, p1.moderation_reason) if p1 else None
    r = admin.post('/admin/moderate', json={'kind': 'project', 'action': 'hide', 'id': True, 'reason': 'Verstoss gegen die Regeln'}, headers=adh)
    with app.app_context():
        p1 = Project.query.get(1)
        same = (p1.is_published, p1.moderation_hidden_at, p1.moderation_reason) == proj_before if p1 else True
    check('Moderation: Nummer true -> 400, Projekt 1 bleibt unberuehrt', r.status_code == 400 and same, (r.status_code, r.json))
    r = admin.post('/admin/moderate', json={'kind': 'project', 'action': 'hide', 'id': hid_id, 'reason': 'Verstoss gegen die Regeln', 'report_id': 'abc'}, headers=adh)
    with app.app_context():
        hidden = Project.query.get(hid_id).moderation_hidden_at is not None
    check('Moderation: ungueltige Meldungs-Nummer -> 400, nichts verborgen', r.status_code == 400 and not hidden, (r.status_code, r.json))
    r = anna.post('/report', json={'reporter_id': 2, 'reporter_type': 'user', 'report_type': 'person', 'category': 'other', 'reported_user_id': 3, 'description': 'Noch eine'}, headers=ah)
    rid2 = r.json.get('id')
    r = admin.post('/admin/moderate', json={'kind': 'project', 'action': 'hide', 'id': hid_id, 'reason': 'Verstoss gegen die Regeln', 'report_id': rid2}, headers=adh)
    with app.app_context():
        check('Moderation mit gueltiger Meldung: Projekt verborgen, Meldung erledigt', r.status_code == 200 and Project.query.get(hid_id).moderation_hidden_at is not None
              and Report.query.get(rid2).status == 'resolved', (r.status_code, r.json))
    admin.post('/admin/moderate', json={'kind': 'project', 'action': 'unhide', 'id': hid_id}, headers=adh)

    for label, body in (('Nummer true', {'recipient_id': True}), ('Nummer Liste', {'recipient_id': [tgt]}), ('nur Leerzeichen', {'content': '   '}),
                        ('5001 Zeichen', {'content': 'x' * 5001}), ('Betreff als Liste', {'subject': ['a']})):
        r = admin.post('/admin/message', json={'recipient_id': tgt, 'recipient_type': 'user', 'content': 'Bitte ergaenze die Adresse.', **body}, headers=adh)
        check(f'Admin-Nachricht: {label} -> 400', r.status_code == 400, (r.status_code, r.json))
    with app.app_context():
        u6 = User.query.get(6)
        u6.anonymized_at = u6.anonymized_at or datetime.utcnow()
        db.session.commit()
    r = admin.post('/admin/message', json={'recipient_id': 6, 'recipient_type': 'user', 'content': 'Hallo'}, headers=adh)
    check('Admin-Nachricht an geloeschtes Konto -> 404 (kein Name in der Antwort)', r.status_code == 404 and 'firstName' not in str(r.json), (r.status_code, r.json))
    r = admin.post('/admin/message', json={'recipient_id': str(tgt), 'recipient_type': 'user', 'subject': 'B' * 300, 'content': 'Bitte ergaenze die Adresse.'}, headers=adh)
    with app.app_context():
        parts = ThreadParticipant.query.filter_by(thread_id=(r.json or {}).get('thread_id')).all()
        from models import Thread
        subject = Thread.query.get((r.json or {}).get('thread_id')).subject if r.status_code == 201 else ''
        check('Admin-Nachricht mit Ziffern-Text als Nummer -> 201, Betreff auf 200 gekuerzt, an die richtige Person',
              r.status_code == 201 and len(subject) == 200 and {(x.participant_type, x.participant_id) for x in parts} == {('admin', 1), ('user', tgt)}, (r.status_code, len(subject)))

    for label, body in (('Dauer true', {'duration_days': True}), ('Grund als Liste', {'reason': ['a']}), ('Dauer unendlich', {'duration_days': 'inf'})):
        r = admin.patch(f'/admin/user/{tgt}/restriction', json={'type': 'activity', 'action': 'apply', 'duration_days': 3, 'reason': 'Regelverstoss', **body}, headers=adh)
        with app.app_context():
            clean = not User.query.get(tgt).is_activity_restricted
        check(f'Einschraenkung: {label} -> 400, nichts gesperrt', r.status_code == 400 and clean, (r.status_code, r.json))
    r = admin.patch(f'/admin/user/{tgt}/restriction', json={'type': 'activity', 'action': 'apply', 'duration_days': 3, 'reason': 'x ' * 1500}, headers=adh)
    with app.app_context():
        why = User.query.get(tgt).activity_restricted_reason
    check('Einschraenkung: langer Grund wird auf 1000 Zeichen gekuerzt (Glocke und Fehlertext)', r.status_code == 200 and why and len(why) <= 1000, (r.status_code, len(why or '')))
    admin.patch(f'/admin/user/{tgt}/restriction', json={'type': 'activity', 'action': 'lift'}, headers=adh)

    with app.app_context():
        RentalAgreement.query.get(aid).deposit_amount_cents = 5000   # mit Kaution: "true" (= 1 Cent) waere sonst unter der Grenze und nur die Typpruefung faengt es
        claim = DamageClaim(agreement_id=aid, reported_by='owner', description='Kratzer am Gehaeuse', status='reported')
        db.session.add(claim)
        db.session.commit()
        cid3 = claim.id
    for label, amount in (('mehr als die Kaution', 5001), ('Zahl 2**40', 2 ** 40), ('true', True)):
        r = admin.patch(f'/admin/damage_claims/{cid3}', json={'status': 'confirmed', 'resolution_notes': 'Schaden bestaetigt, Fotos eindeutig', 'deposit_amount_applied_cents': amount}, headers=adh)
        with app.app_context():
            still_open = DamageClaim.query.get(cid3).status == 'reported'
        check(f'Schadensfall: angerechneter Betrag {label} -> 400, Fall bleibt offen', r.status_code == 400 and still_open, (r.status_code, r.json))
    r = admin.patch(f'/admin/damage_claims/{cid3}', json={'status': 'confirmed', 'resolution_notes': 'Schaden bestaetigt, Fotos eindeutig', 'deposit_amount_applied_cents': 0}, headers=adh)
    check('Schadensfall: Betrag 0 -> 200', r.status_code == 200 and r.json['status'] == 'confirmed', (r.status_code, r.json))
    with app.app_context():
        claim = DamageClaim(agreement_id=aid, reported_by='owner', description='Noch ein Kratzer', status='reported')
        db.session.add(claim)
        db.session.commit()
        cid4 = claim.id
    r = admin.patch(f'/admin/damage_claims/{cid4}', json={'status': 'confirmed', 'resolution_notes': 'Schaden bestaetigt, Fotos eindeutig', 'deposit_amount_applied_cents': 5000}, headers=adh)
    check('Schadensfall: Betrag genau in Hoehe der Kaution -> 200', r.status_code == 200 and r.json['deposit_amount_applied_cents'] == 5000, (r.status_code, r.json))

    check('Anzeige-Wert: Stufe true -> 400', admin.patch(f'/admin/equipment/{used_id}', json={'value_tier': True}, headers=adh).status_code == 400)
    r = admin.post(f'/admin/equipment/{used_id}/tip', json={'days': True, 'note': 'Schoenes Set'}, headers=adh)
    ends = datetime.fromisoformat(r.json['ends_at'].rstrip('Z')) if r.status_code == 201 else None
    check('Tipp: Tage true zaehlt nicht als 1 Tag (Standard 7)', ends is not None and (ends - datetime.utcnow()).days >= 6, (r.status_code, r.json))
    admin.delete(f'/admin/equipment/{used_id}/tip', headers=adh)
    check('Ankuendigung: Dauer true -> 400', admin.post('/admin/announcements', json={'text': 'Wartung am Samstag', 'days': True}, headers=adh).status_code == 400)

    ver = {'person': {'type': 'user', 'id': tgt}, 'method': 'in_person', 'document_valid_until': '2031-01-01'}
    for label, body, code in (('Nummer true', {'person': {'type': 'user', 'id': True}}, 404), ('Nummer als Liste', {'person': {'type': 'user', 'id': [1]}}, 404),
                              ('Notiz als Zahl', {'note': 5}, 400), ('Notiz true', {'note': True}, 400), ('name_matches als Text', {'name_matches': 'false'}, 400),
                              ('Geburtsdatum 9999', {'birth_date': '9999-12-31'}, 400), ('Geburtsdatum 1899', {'birth_date': '1899-12-31'}, 400)):
        r = admin.post('/admin/verification', json={**ver, **body}, headers=adh)
        check(f'Ausweis bestaetigen: {label} -> {code}', r.status_code == code, (r.status_code, r.json))
    with app.app_context():
        check('... und keine Pruefung gespeichert', IdentityVerification.query.filter_by(person_id=tgt).count() == 0)
    r = admin.post('/admin/verification', json={**ver, 'note': 'Ausweis vor Ort gesehen', 'birth_date': '1990-05-17', 'name_matches': True}, headers=adh)
    check('Ausweis bestaetigen: gueltig -> 201', r.status_code == 201, (r.status_code, r.json))
    with app.app_context():
        vid = IdentityVerification.query.filter_by(person_id=tgt).order_by(IdentityVerification.id.desc()).first().id
    r = admin.post(f'/admin/verification/{vid}/revoke', json={'reason': 'x ' * 3000}, headers=adh)
    with app.app_context():
        last = SystemNotification.query.filter_by(recipient_id=tgt, recipient_type='user', title='Ausweis-Prüfung zurückgenommen').order_by(SystemNotification.id.desc()).first()
        check('Ausweis widerrufen: langer Grund geht gekuerzt in die Glocke', r.status_code == 200 and last is not None and len(last.body) < 700, (r.status_code, len(last.body) if last else None))

    with app.app_context():
        totp_before = AccountTotp.query.count()
    r = admin.post('/admin/2fa-reset', json={'person_type': 'user', 'id': True, 'reason': 'Handy verloren, Ausweis vor Ort gesehen'}, headers=adh)
    with app.app_context():
        check('Zwei-Faktor zuruecksetzen: Nummer true -> 404, kein Konto beruehrt', r.status_code == 404 and AccountTotp.query.count() == totp_before, (r.status_code, r.json))
    for label, member in (('true', True), ('2**63', 2 ** 63), ('Liste', [1])):
        r = admin.patch(f'/admin/orgs/{oid}', json={'action': 'transfer_owner', 'member_id': member}, headers=adh)
        check(f'Institution uebertragen: member_id {label} -> 400', r.status_code == 400, (r.status_code, r.json))
    admin.patch(f'/admin/user/{tgt}', json={'is_admin': False, 'zzz': 'x' * 5000}, headers=adh)
    with app.app_context():
        logged = AdminAuditLog.query.filter_by(action='update_user', target_id=tgt).order_by(AdminAuditLog.id.desc()).first()
        check('Protokoll "update_user" nennt nur das Gemeinte (keine Zusatzfelder)', logged is not None and 'zzz' not in (logged.details or '') and len(logged.details or '') < 100, (logged.details or '')[:80] if logged else None)

    print('\n== Anzeige entfernen (Moderation) ==')
    check('Ohne Begruendung -> 400', admin.delete(f'/admin/equipment/{used_id}', headers=adh).status_code == 400)
    r = admin.delete(f'/admin/equipment/{used_id}', json={'reason': 'Gefälschte Anzeige laut Meldung.'}, headers=adh)
    with app.app_context():
        e = Equipment.query.get(used_id)
        check('Mit Historie: nur archiviert (Ausleihen/Bewertungen bleiben)', r.status_code == 200 and r.json.get('archived') and e is not None and e.is_active is False, r.json)
    check('Anbieter bekommt Begruendung', bells(used_owner, 'owner', '/contact/us') >= 1)
    if unused_id:
        r = admin.delete(f'/admin/equipment/{unused_id}', json={'reason': 'Testanzeige ohne Inhalt entfernt.'}, headers=adh)
        with app.app_context():
            check('Ohne Historie: wirklich geloescht', r.status_code == 200 and Equipment.query.get(unused_id) is None, r.json)

    print('\n== Alte Admin-Glocken umbiegen ==')
    with app.app_context():
        from core.cases import LINKS_RUN, fix_old_admin_links
        o = Organization.query.get(oid)
        old = SystemNotification(recipient_id=1, recipient_type='user', title='🏫 Lizenz-Anfrage', body=f'{o.name} (Hochschule) möchte die Lizenz ohne Grenzen.',
                                 type='action', action_url=f'/org/{o.slug}', action_label='Ansehen')
        old2 = SystemNotification(recipient_id=1, recipient_type='user', title='🚨 Notfall-Meldung #{}'.format(rid), body='x', type='action', action_url='/admin')
        db.session.add_all([old, old2])
        MaintenanceRun.query.filter_by(name=LINKS_RUN).delete()
        db.session.commit()
        fix_old_admin_links(log=lambda *_: None)
        check('Alte Lizenz-Glocke -> /admin/licenses/<id>', SystemNotification.query.get(old.id).action_url == f'/admin/licenses/{oid}', SystemNotification.query.get(old.id).action_url)
        check('Alte Notfall-Glocke -> /admin/reports/<id>', SystemNotification.query.get(old2.id).action_url == f'/admin/reports/{rid}')
        check('Laeuft nur einmal', fix_old_admin_links(log=lambda *_: None) == 0)
finally:
    with sqlite3.connect(_backup_path) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)

print(f'\n{sum(results)}/{len(results)} OK')
sys.exit(0 if all(results) else 1)
