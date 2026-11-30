#!/usr/bin/env python3
"""Admin-Audit 20.10. (recherche/2026-10-20_Admin_Audit.md): Meldungen/Snapshot, Ausleihen-Ansicht, Institutionen, Projekte,
Bewertungen, Ortsberichte, Profile, Ausweis-Pruefung, CSP, Konten, Protokoll. NUR LOKAL; sichert die Datenbank und stellt sie
wieder her. Admin = Nutzer 1 (Super-Admin), Anna = Nutzer 2.

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/admin_audit_check.py
"""
import json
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
from models import AdminAuditLog, EquipmentPrice, RentalAgreement, Report, User

_flow.send_email = lambda *a, **k: True
import routes.misc as _misc
_misc.send_email = lambda *a, **k: True
from config import limiter
limiter.enabled = False
results = []
def check(label, cond, detail=''):
    cond = bool(cond); results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {detail}'))

def client(kind, pid, admin=False):
    c = app.test_client()
    with app.app_context():
        tok = create_access_token(identity={'id': pid, 'role': kind, 'is_super_admin': admin},
                                  additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
        h = {'X-CSRF-TOKEN': get_csrf_token(tok)}
    c.set_cookie('access_token_cookie', tok)
    return c, h

def logged(action, target_id=None):
    with app.app_context():
        q = AdminAuditLog.query.filter_by(action=action)
        if target_id is not None:
            q = q.filter_by(target_id=target_id)
        return q.count()

admin, adh = client('admin', 1, admin=True)
mod, mh = client('admin', 1, admin=False)
anna, ah = client('user', 2)
with app.app_context():
    _sn_start = db.session.execute(db.text('SELECT COALESCE(MAX(id), 0) FROM system_notifications')).scalar()
try:
    print('\n== Meldungen: Snapshot ==')
    with app.app_context():
        price = EquipmentPrice.query.first(); eid = price.equipment_id
        ag = RentalAgreement.query.filter(RentalAgreement.rental_end_date.like('%T%'), RentalAgreement.user_id.isnot(None)).first()
        ag.rental_end_date = datetime.utcnow().strftime('%Y-%m-%dT22:00:00.000Z')
        db.session.commit()
        aid, renter = ag.id, ag.user_id
        # alte offene Meldungen von Anna aus den lokalen Daten weg (sonst greift die Doppel-Sperre, B11)
        Report.query.filter_by(reporter_type='user', reporter_id=2).delete()
        db.session.commit()
    r = anna.post('/report', json={'reporter_id': 2, 'reporter_type': 'user', 'report_type': 'equipment', 'category': 'fake_listing',
                                   'reported_equipment_id': eid, 'reported_owner_id': 999}, headers=ah)
    check('Anzeige mit Preis melden -> 201 (vorher Absturz)', r.status_code == 201, (r.status_code, r.get_data(as_text=True)[:120]))
    rid_eq = (r.json or {}).get('id')
    with app.app_context():
        from models import Equipment as _EqR
        check('Gemeldete Person kommt aus der Anzeige, nicht aus dem Browser (999)',
              Report.query.get(rid_eq).reported_owner_id == _EqR.query.get(eid).owner_id, Report.query.get(rid_eq).reported_owner_id)
    r = anna.post('/report', json={'reporter_id': 2, 'reporter_type': 'user', 'report_type': 'equipment', 'category': 'fake_listing', 'reported_equipment_id': eid}, headers=ah)
    check('Dieselbe Anzeige nochmal melden (offen) -> 409', r.status_code == 409, r.status_code)
    r = anna.post('/report', json={'reporter_id': 2, 'reporter_type': 'user', 'report_type': 'person', 'category': 'harassment',
                                   'reported_user_id': 6, 'description': 'x' * 2500}, headers=ah)
    check('Beschreibung 2500 Zeichen -> 400', r.status_code == 400, r.status_code)
    with app.app_context():
        rep = Report.query.get(rid_eq)
        raw = db.session.execute(db.text('SELECT snapshot FROM reports WHERE id=:i'), {'i': rid_eq}).scalar()
        snap = json.loads(rep.snapshot)
    check('Snapshot verschluesselt gespeichert', raw and raw.startswith('gAAAA'), (raw or '')[:12])
    check('Snapshot: Anzeige mit Beschreibung, Bild, Preis, Anbieter', snap.get('equipment', {}).get('name') and 'description' in snap['equipment']
          and 'daily_rate' in snap['equipment'] and snap['equipment'].get('owner'), snap)
    check('Gemeldete:r Anbieter:in wird mit eingetragen', rep.reported_owner_id is not None)
    r = anna.post('/report', json={'reporter_id': 2, 'reporter_type': 'user', 'report_type': 'person', 'category': 'harassment', 'reported_user_id': 6}, headers=ah)
    with app.app_context():
        psnap = json.loads(Report.query.get(r.json['id']).snapshot)
    check('Snapshot Person: Name, Bild, Text – ohne E-Mail', psnap.get('person', {}).get('firstName') and 'bio' in psnap['person'] and 'email' not in psnap['person'], psnap)
    check('Person, die es nicht gibt -> 404', anna.post('/report', json={'reporter_id': 2, 'reporter_type': 'user', 'report_type': 'person', 'category': 'other', 'reported_user_id': 99999}, headers=ah).status_code == 404)
    check('Ausleihe melden als Unbeteiligte:r -> 403', anna.post('/report', json={'reporter_id': 2, 'reporter_type': 'user', 'report_type': 'rental', 'category': 'no_show', 'reported_agreement_id': aid}, headers=ah).status_code in (403, 201) if renter == 2 else
          anna.post('/report', json={'reporter_id': 2, 'reporter_type': 'user', 'report_type': 'rental', 'category': 'no_show', 'reported_agreement_id': aid}, headers=ah).status_code == 403)
    rc, rh = client('user', renter)
    with app.app_context():   # vorherige Meldungen dieser Person zur Ausleihe weg (Doppel-Sperre, B11)
        Report.query.filter_by(reporter_type='user', reporter_id=renter, reported_agreement_id=aid).delete()
        db.session.commit()
    r = rc.post('/report', json={'reporter_id': renter, 'reporter_type': 'user', 'report_type': 'rental', 'category': 'no_show', 'reported_agreement_id': aid,
                                 'reported_user_id': 6}, headers=rh)
    check('Ausleihe mit Weltzeit-Datum melden -> 201 (vorher Absturz)', r.status_code == 201, (r.status_code, r.get_data(as_text=True)[:120]))
    with app.app_context():
        _rr = Report.query.get((r.json or {}).get('id'))
        _ag = RentalAgreement.query.get(aid)
        check('Ausleih-Meldung: gemeldet wird die andere Seite (nicht die 6 aus dem Browser)',
              _rr and _rr.reported_owner_id == _ag.owner_id and _rr.reported_user_id is None, _rr and (_rr.reported_user_id, _rr.reported_owner_id))
    lst = admin.get('/admin/reports').json
    row = next((x for x in lst if x['id'] == rid_eq), {})
    check('Admin-Liste: Namen statt Nummern, ohne Ausschnitt', row.get('reporter_name') and 'evidence' not in row, row.get('reporter_name'))

    print('\n== Ausleihen-Ansicht ==')
    check('Nicht-Admin: 403', anna.get('/admin/agreements').status_code == 403)
    lst = admin.get(f'/admin/agreements?q={aid}').json
    check('Suche nach Nummer findet die Ausleihe', any(x['id'] == aid for x in lst), lst[:1])
    before = logged('view_agreement', aid)
    d = admin.get(f'/admin/agreements/{aid}').json
    check('Detail: Zeitstrahl, Beteiligte, Zustandsberichte, Faelle', d.get('timeline') and d.get('renter') and 'condition_reports' in d and 'claims' in d, list(d))
    check('Detail ohne Liefer-Adresse', 'delivery_address' not in json.dumps(d))
    check('Detail-Abruf steht im Protokoll', logged('view_agreement', aid) > before)
    check('Alt-Abzug GET /rental/agreements entfernt (405)', admin.get('/rental/agreements').status_code == 405)
    check('Alt-Abzug GET /carts entfernt (405)', admin.get('/carts').status_code == 405)

    print('\n== Institutionen (bestehend) ==')
    from models import Equipment, Organization, OrgMember, SystemNotification
    with app.app_context():
        org = Organization.query.filter_by(status='active').first()
        oid, slug = org.id, org.slug
        owner_m = OrgMember.query.filter_by(org_id=oid, role='owner', status='active').first()
        owner_mid = owner_m.id if owner_m else None
        excl = [owner_m.person_id] if owner_m and owner_m.person_type == 'user' else []
        excl += [m.person_id for m in OrgMember.query.filter_by(org_id=oid, person_type='user').all()]
        eq = Equipment.query.filter_by(is_active=True, org_id=None, intent='offer').first()
        eq.org_id = oid; db.session.commit(); org_eq = eq.id
        other = User.query.filter(User.id.notin_(excl), User.is_admin.is_(False)).first()
        new_m = OrgMember(org_id=oid, person_type='user', person_id=other.id, role='member', status='active')
        db.session.add(new_m); db.session.commit(); new_mid = new_m.id
    check('Nicht-Admin: Liste 403', anna.get('/admin/orgs').status_code == 403)
    lst = admin.get('/admin/orgs').json
    check('Liste aktiver Institutionen mit Mitgliedern/Verantwortlichen', any(o['id'] == oid and 'managers' in o and 'members' in o for o in lst))
    d = admin.get(f'/admin/orgs/{oid}').json
    check('Detail mit Mitgliederliste', any(m['id'] == new_mid for m in d.get('member_list', [])))
    check('Sperren ohne Begruendung -> 400', admin.patch(f'/admin/orgs/{oid}', json={'action': 'suspend'}, headers=adh).status_code == 400)
    r = admin.patch(f'/admin/orgs/{oid}', json={'action': 'suspend', 'note': 'Missbrauch des Verleihs gemeldet, wird geprüft.'}, headers=adh)
    with app.app_context():
        check('Gesperrt: Status + Anzeigen aus', r.status_code == 200 and Organization.query.get(oid).status == 'suspended' and Equipment.query.get(org_eq).is_active is False, r.json)
    check('Gesperrt: Bereich fuer alle 404', anna.get(f'/orgs/{slug}').status_code == 404)
    check('Gesperrt: im Protokoll', logged('org_suspend', oid) >= 1)
    r = admin.patch(f'/admin/orgs/{oid}', json={'action': 'reactivate'}, headers=adh)
    with app.app_context():
        check('Freigeben: Status aktiv, Anzeigen wieder an', r.status_code == 200 and Organization.query.get(oid).status == 'active' and Equipment.query.get(org_eq).is_active is True)
    check('Uebertragen an Nicht-Mitglied -> 400', admin.patch(f'/admin/orgs/{oid}', json={'action': 'transfer_owner', 'member_id': 999999}, headers=adh).status_code == 400)
    r = admin.patch(f'/admin/orgs/{oid}', json={'action': 'transfer_owner', 'member_id': new_mid}, headers=adh)
    with app.app_context():
        check('Uebertragen: neue:r Gruender:in, bisherige:r wird Admin', r.status_code == 200 and OrgMember.query.get(new_mid).role == 'owner'
              and (not owner_mid or OrgMember.query.get(owner_mid).role == 'admin'))
    check('Interne Notiz zur Institution', admin.post(f'/admin/cases/org/{oid}/notes', json={'body': 'Telefonat mit der Medienwerkstatt.'}, headers=adh).status_code == 201)
    check('Notiz: keine Nachricht an Beteiligte moeglich (400)', admin.post(f'/admin/cases/org/{oid}/notes', json={'body': 'Hallo', 'visibility': 'parties'}, headers=adh).status_code == 400)

    print('\n== Projekte, Bewertungen, Ortsberichte, Profile ==')
    from models import LocationReview, Project, Review
    with app.app_context():
        p = Project.query.filter(Project.is_published.isnot(False), Project.privacy == 'public').first()
        p.moderation_hidden_at = None; db.session.commit(); pid = p.id
        creator = ('owner', p.owner_id) if p.owner_id else ('user', p.user_id)
        rv = Review.query.first(); rvid = rv.id if rv else None
        eqp = Equipment.query.filter_by(listing_type='location').first()
        lr = LocationReview(equipment_id=eqp.id, reviewer_id=6, reviewer_type='user', notes='Testbericht', still_exists=True)
        db.session.add(lr); db.session.commit(); lrid = lr.id
    out, oh = client('user', 7)
    r = out.post('/report', json={'reporter_id': 7, 'reporter_type': 'user', 'report_type': 'project', 'category': 'inappropriate_behavior', 'target_id': pid}, headers=oh)
    check('Projekt melden -> 201', r.status_code == 201, (r.status_code, r.get_data(as_text=True)[:100]))
    prid = (r.json or {}).get('id')
    with app.app_context():
        rep = Report.query.get(prid)
        check('Snapshot Projekt + gemeldete Person = Ersteller:in', json.loads(rep.snapshot).get('project', {}).get('title') and
              (rep.reported_user_id or rep.reported_owner_id) == creator[1])
    check('Massnahme ohne Begruendung -> 400', admin.post('/admin/moderate', json={'kind': 'project', 'id': pid, 'action': 'hide'}, headers=adh).status_code == 400)
    check('Nicht-Admin -> 403', anna.post('/admin/moderate', json={'kind': 'project', 'id': pid, 'action': 'hide', 'reason': 'xxxxxxxxxxxx'}, headers=ah).status_code == 403)
    r = admin.post('/admin/moderate', json={'kind': 'project', 'id': pid, 'action': 'hide', 'reason': 'Titelbild verletzt Rechte Dritter.', 'report_id': prid}, headers=adh)
    with app.app_context():
        pp = Project.query.get(pid)
        check('Projekt verborgen + Meldung erledigt', r.status_code == 200 and pp.is_published is False and pp.moderation_hidden_at and Report.query.get(prid).status == 'resolved')
    cc, ch = client(creator[0], creator[1])
    check('Team kann es nicht selbst wieder veroeffentlichen (409)', cc.patch(f'/project/{pid}', json={'is_published': True}, headers=ch).status_code == 409)
    admin.post('/admin/moderate', json={'kind': 'project', 'id': pid, 'action': 'unhide'}, headers=adh)
    check('Nach Freigabe wieder moeglich', cc.patch(f'/project/{pid}', json={'is_published': True}, headers=ch).status_code in (200, 202))
    if rvid:
        r = out.post('/report', json={'reporter_id': 7, 'reporter_type': 'user', 'report_type': 'review', 'category': 'harassment', 'target_id': rvid}, headers=oh)
        check('Bewertung melden -> 201', r.status_code == 201, r.get_data(as_text=True)[:100])
        r = admin.post('/admin/moderate', json={'kind': 'review', 'id': rvid, 'action': 'remove', 'reason': 'Beleidigung, verstößt gegen Regeln.'}, headers=adh)
        with app.app_context():
            check('Bewertung entfernt', r.status_code == 200 and Review.query.get(rvid) is None)
    r = out.post('/report', json={'reporter_id': 7, 'reporter_type': 'user', 'report_type': 'place_review', 'category': 'other', 'target_id': lrid}, headers=oh)
    check('Ortsbericht melden -> 201', r.status_code == 201, r.get_data(as_text=True)[:100])
    r = admin.post('/admin/moderate', json={'kind': 'place_review', 'id': lrid, 'action': 'remove', 'reason': 'Falsche Angaben zum Ort.'}, headers=adh)
    with app.app_context():
        check('Ortsbericht entfernt + Person benachrichtigt', r.status_code == 200 and LocationReview.query.get(lrid) is None
              and SystemNotification.query.filter_by(recipient_id=6, recipient_type='user', title='Entscheidung der Moderation').count() >= 1)
        User.query.get(6).bio = 'Testtext'; User.query.get(6).profileImage = '/uploads/x.jpg'; db.session.commit()
    r1 = admin.post('/admin/moderate', json={'kind': 'person', 'id': 6, 'person_type': 'user', 'action': 'clear_bio', 'reason': 'Beleidigender Profiltext.'}, headers=adh)
    r2 = admin.post('/admin/moderate', json={'kind': 'person', 'id': 6, 'person_type': 'user', 'action': 'clear_image', 'reason': 'Unzulässiges Profilbild.'}, headers=adh)
    with app.app_context():
        u6 = User.query.get(6)
        check('Profiltext und -bild entfernt (Konto bleibt)', r1.status_code == r2.status_code == 200 and u6.bio is None and u6.profileImage is None)
    check('Massnahmen im Protokoll', logged('moderate_person_clear_bio') >= 1 and logged('moderate_project_hide', pid) >= 1)

    print('\n== Ausweis, Wert, Community, CSP, Konten, Protokoll ==')
    r = admin.post('/admin/verification', json={'person': {'type': 'user', 'id': 6}, 'method': 'in_person'}, headers=adh)
    vid = None
    lst = admin.get('/admin/verifications').json or []
    vid = next((v['id'] for v in lst if v['person']['id'] == 6 and v['status'] == 'verified'), None)
    check('Ausweis pruefen -> Liste + Protokoll', r.status_code == 201 and vid and logged('verify_identity') >= 1, (r.status_code, lst[:1]))
    r = admin.post(f'/admin/verification/{vid}/revoke', json={'reason': 'Ausweis war abgelaufen.'}, headers=adh)
    check('Widerrufen -> Protokoll', r.status_code == 200 and logged('revoke_verification') >= 1)
    check('Nicht-Admin: Pruefungs-Liste 403', anna.get('/admin/verifications').status_code == 403)
    from models import CommunityEdit, CspViolation
    with app.app_context():
        e = Equipment.query.filter_by(is_active=True).first(); e.value_status = 'needs_review'; db.session.commit()
    stats = admin.get('/admin/stats').json
    q = admin.get('/admin/queue').json
    check('Wert-Pruefung zaehlt + steht in Offenen Aufgaben', stats.get('open_value_reviews', 0) >= 1 and any(i['case_type'] == 'value_review' for i in q))
    check('Community-Vorschlaege zaehlen in der Statistik', 'open_community_edits' in stats)
    pub = app.test_client()
    for _ in range(3):
        pub.post('/csp-report', json={'csp-report': {'effective-directive': 'script-src', 'blocked-uri': 'https://evil.example/x.js', 'document-uri': 'https://example.org/equipment/5?token=abc'}})
    rows = admin.get('/admin/csp').json
    row = next((x for x in rows if 'evil.example' in x['blocked']), None)
    check('CSP-Meldungen gezaehlt (3x, ohne Abfrage-Teil)', row and row['count'] == 3 and '?' not in row['page'], row)
    check('Nicht-Admin: CSP 403', anna.get('/admin/csp').status_code == 403)
    check('Moderator darf CSP nicht leeren (403)', mod.delete('/admin/csp', headers=mh).status_code == 403)
    check('Super-Admin leert CSP', admin.delete('/admin/csp', headers=adh).status_code == 200 and admin.get('/admin/csp').json == [])
    users = admin.get('/admin/users').json
    check('Konten-Liste: Felder fuer Filter (Loeschung, minderjaehrig)', users and 'deletion_requested_at' in users[0] and 'minor_pending' in users[0]
          and 'date_of_birth' not in users[0], sorted(users[0]))
    before = logged('view_person', 6)
    admin.get('/admin/user/6/detail')
    check('Personen-Detail steht im Protokoll', logged('view_person', 6) > before)
    log = admin.get('/admin/audit-log?action=moderate_').json
    check('Protokoll-Filter nach Aktion', log and all(x['action'].startswith('moderate_') for x in log), [x['action'] for x in log][:5])

    print('\n== Entfernte Anzeige bleibt entfernt ==')
    from models import CartItem
    with app.app_context():
        used = Equipment.query.join(CartItem, CartItem.equipment_id == Equipment.id).filter(Equipment.is_community_owned.is_(False),
                                                                                          Equipment.org_id.is_(None)).first()
        used.is_active = True; used.moderation_hidden_at = None; db.session.commit()
        ueid, uowner = used.id, used.owner_id
    admin.delete(f'/admin/equipment/{ueid}', json={'reason': 'Gefälschte Anzeige, Bilder kopiert.'}, headers=adh)
    oc, oh2 = client('owner', uowner)
    check('Anbieter:in kann entfernte Anzeige nicht selbst reaktivieren (409)', oc.post(f'/equipment/{ueid}/reactivate', headers=oh2).status_code == 409)
    r = admin.post('/admin/moderate', json={'kind': 'equipment', 'id': ueid, 'action': 'unhide'}, headers=adh)
    check('Nach "wieder erlauben" reaktivierbar', r.status_code == 200 and oc.post(f'/equipment/{ueid}/reactivate', headers=oh2).status_code == 200)
    with app.app_context():
        org2 = Organization.query.filter_by(status='active').first()
        e2 = Equipment.query.filter(Equipment.id != ueid, Equipment.owner_id == uowner).first() or Equipment.query.get(ueid)
        e2.org_id, e2.is_active = org2.id, False; org2.status = 'suspended'; db.session.commit()
        e2id = e2.id
    _r = oc.post(f'/equipment/{e2id}/reactivate', headers=oh2)
    check('Gesperrte Institution: Anzeige nicht reaktivierbar (409)', _r.status_code == 409, (_r.status_code, _r.json))

    print('\n== Vorschaden bestritten -> Moderation ==')
    from models import EquipmentDamage
    with app.app_context():
        ag2 = next(a for a in RentalAgreement.query.filter(RentalAgreement.cart_item_id.isnot(None)).all()
                   if a.cart_item and a.cart_item.equipment and a.cart_item.equipment.org_id is None and a.cart_item.equipment.id != e2id)
        eqd = ag2.cart_item.equipment
        dmg = EquipmentDamage(equipment_id=eqd.id, agreement_id=ag2.id, title='Kratzer Display', kind='sonstiges', severity='leicht',
                              source='rental', reported_by_type='user', reported_by_id=ag2.user_id, status='pending', created_at=datetime.utcnow())
        db.session.add(dmg); db.session.commit()
        did, deq, downer = dmg.id, eqd.id, eqd.owner_id
    dc, dh = client('owner', downer)
    r = dc.patch(f'/equipment/{deq}/damages/{did}', json={'action': 'dispute', 'text': 'Der Kratzer war vorher nicht da.'}, headers=dh)
    with app.app_context():
        rep = Report.query.filter_by(category='vorschaden_bestritten').order_by(Report.id.desc()).first()
    check('Bestreiten -> Meldung', r.status_code == 200 and rep is not None, (r.status_code, r.get_data(as_text=True)[:150]))
    if rep:
        with app.app_context():
            from models import SystemNotification as SN
            check('Admin-Glocke fuer bestrittenen Vorschaden', SN.query.filter(SN.recipient_id == 1, SN.action_url == f'/admin/reports/{rep.id}').count() >= 1)
    r = admin.delete(f'/equipment/{deq}/damages/{did}', headers=adh)
    check('Admin loescht Eintrag -> Protokoll', r.status_code == 204 and logged('delete_damage_entry') >= 1)

    print('\n== Kontaktformular + Widerspruch (vorher nur Mail, nichts im Admin-Bereich) ==')
    from models import FeedbackSubmission, SystemNotification as SN2
    anon = app.test_client()
    check('Ohne Login ohne E-Mail -> 400', anon.post('/contact/form', json={'subject': 'Hallo', 'message': 'Frage'}).status_code == 400)
    check('Ohne Nachricht -> 400', anon.post('/contact/form', json={'email': 'a@b.de', 'subject': 'x', 'message': ' '}).status_code == 400)
    r = anon.post('/contact/form', json={'name': 'Gesperrte Person', 'email': 'gesperrt@example.org', 'subject': 'Widerspruch\nBcc: x@y.z',
                                         'message': 'Die Sperre ist falsch.', 'reference': 'user:7'})
    fid = (r.json or {}).get('id')
    with app.app_context():
        f = FeedbackSubmission.query.get(fid) if fid else None
        bell = SN2.query.filter(SN2.recipient_id == 1, SN2.action_url == f'/admin/feedback/{fid}').count() if fid else 0
    check('Widerspruch ohne Login -> gespeichert als appeal mit Bezug', r.status_code == 201 and f and f.category == 'appeal' and f.reference == 'user:7'
          and f.contact_name == 'Gesperrte Person', (r.status_code, r.get_data(as_text=True)[:120]))
    check('Betreff ohne Zeilenumbruch (keine Mail-Kopfzeilen einschleusbar)', f and '\n' not in (f.subject or ''), f and f.subject)
    check('Glocke an Admins mit Direktlink zum Fall', bell >= 1)
    r = anon.post('/contact/form', json={'email': 'a@b.de', 'subject': 'Frage', 'message': 'Wie geht das?', 'reference': 'javascript:alert(1)'})
    with app.app_context():
        f2 = FeedbackSubmission.query.get(r.json['id'])
    check('Ungueltiger Bezug wird verworfen -> normaler Kontakt', f2.category == 'contact' and f2.reference is None)
    r = anna.post('/contact/form', json={'subject': 'Frage', 'message': 'Eingeloggt ohne E-Mail'}, headers=ah)
    with app.app_context():
        f3 = FeedbackSubmission.query.get(r.json['id'])
    check('Eingeloggt: ohne E-Mail ok, Konto verknuepft', r.status_code == 201 and f3.user_id == 2)
    rows = admin.get('/admin/feedback?status=all', headers=adh).json
    row = next((x for x in rows if x['id'] == fid), {})
    check('Admin-Liste zeigt Betreff, Name, Bezug', row.get('reference') == 'user:7' and row.get('subject') and row.get('contact_name'))
    q = admin.get('/admin/queue', headers=adh).json
    items = q.get('items', q) if isinstance(q, dict) else q
    check('Offene Aufgaben: "Widerspruch: ..."', any(i.get('case_type') == 'feedback' and str(i.get('title', '')).startswith('Widerspruch') for i in items))
    with app.app_context():
        n = SN2.query.filter(SN2.id > _sn_start, SN2.action_url.like('/contact/us?bezug=%')).count()
        bad = SN2.query.filter(SN2.id > _sn_start, SN2.action_url == '/contact/us').count()
    check('Widersprechen-Links der Moderation tragen den Bezug', n >= 1 and bad == 0, (n, bad))
    with app.app_context():
        pm = AdminAuditLog.query.filter(AdminAuditLog.action.like('moderate_person_%')).order_by(AdminAuditLog.id.desc()).first()
    check('Personen-Massnahme im Protokoll als user/owner (Filter je Konto)', pm and pm.target_type in ('user', 'owner'), pm and pm.target_type)
    print('\n== Snapshot-Frist (vorher nie geloescht) ==')
    from core.moderation import purge_expired_evidence
    from datetime import timedelta
    with app.app_context():   # offene Meldung von vorhin zu Lena schliessen (Doppel-Sperre, B11)
        Report.query.filter_by(reporter_type='user', reporter_id=2, reported_user_id=6).update({'status': 'resolved'})
        db.session.commit()
    r_old = anna.post('/report', json={'reporter_id': 2, 'reporter_type': 'user', 'report_type': 'person', 'category': 'harassment', 'reported_user_id': 6}, headers=ah).json['id']
    r_open = anna.post('/report', json={'reporter_id': 2, 'reporter_type': 'user', 'report_type': 'person', 'category': 'suspicious', 'reported_user_id': 6}, headers=ah).json['id']
    with app.app_context():
        ro = Report.query.get(r_old); ro.status, ro.resolved_at = 'resolved', datetime.utcnow() - timedelta(days=100)
        rp = Report.query.get(r_open); rp.resolved_at = datetime.utcnow() - timedelta(days=100)   # offen (z. B. wieder geoeffnet)
        db.session.commit()
        purge_expired_evidence()
        ro, rp = Report.query.get(r_old), Report.query.get(r_open)
        check('Erledigt + 90 Tage -> Snapshot geloescht, Meldung bleibt', ro.snapshot is None and ro.evidence_deleted_at and ro.category == 'harassment')
        check('Offene Meldung behaelt den Snapshot', rp.snapshot is not None)
    print('\n== Ankuendigungen ==')
    pub = app.test_client()
    check('Ohne Admin: anlegen verboten', anna.post('/admin/announcements', json={'text': 'Hallo Welt'}, headers=ah).status_code == 403)
    check('Zu kurz -> 400', admin.post('/admin/announcements', json={'text': 'Hi'}, headers=adh).status_code == 400)
    check('Fremder Link-Typ -> 400', admin.post('/admin/announcements', json={'text': 'Wartung heute', 'link': 'javascript:alert(1)'}, headers=adh).status_code == 400)
    r = admin.post('/admin/announcements', json={'text': 'Wartung am Sonntag 22 Uhr', 'level': 'warning', 'link': '/haftungsausschluss', 'days': 2}, headers=adh)
    aid = (r.json or {}).get('id')
    live = pub.get('/announcements').json
    check('Angelegt -> oeffentlich sichtbar (ohne Login)', r.status_code == 201 and any(x['id'] == aid and x['level'] == 'warning' for x in live), (r.status_code, live))
    check('Im Protokoll', logged('announcement_create', aid) == 1)
    r = admin.patch(f'/admin/announcements/{aid}', json={'action': 'end'}, headers=adh)
    check('Beendet -> nicht mehr sichtbar', r.status_code == 200 and r.json['state'] == 'beendet' and not any(x['id'] == aid for x in pub.get('/announcements').json))
    with app.app_context():
        from models import Announcement
        old = Announcement(text='Abgelaufen', level='info', starts_at=datetime.utcnow() - timedelta(days=5), ends_at=datetime.utcnow() - timedelta(days=1))
        db.session.add(old); db.session.commit(); old_id = old.id
    check('Abgelaufen -> nicht sichtbar', not any(x['id'] == old_id for x in pub.get('/announcements').json))
    for i in range(3):
        admin.post('/admin/announcements', json={'text': f'Test {i} laeuft', 'days': 1}, headers=adh)
    check('Hoechstens 3 gleichzeitig (409)', admin.post('/admin/announcements', json={'text': 'Vierte zu viel', 'days': 1}, headers=adh).status_code == 409)
    from core.restrictions import _restriction_message
    check('Sperr-Meldung beim Login nennt den Widerspruchsweg', '/contact/us' in _restriction_message('Dein Konto wurde gesperrt.', 'x', None))

    print('\n== F42: Admins handeln nie im Namen anderer (2026-10-27) ==')
    check('Admin legt Warenkorb für Anna an -> 403', admin.post('/carts', json={'user_id': 2, 'cart_name': 'X'}, headers=adh).status_code == 403)
    check('Admin liest Annas Warenkorb -> 403', admin.get('/user/2/cart').status_code == 403)
    check('Admin stellt Direktanfrage für Anna -> 403', admin.post('/direct/booking', json={'user_id': 2, 'equipment_id': 1,
          'rental_start_date': '2027-01-10', 'rental_end_date': '2027-01-11'}, headers=adh).status_code == 403)
    check('Admin setzt Favorit für Anna -> 403', admin.post('/user/2/favorite/equipment/1', headers=adh).status_code == 403)
    check('Admin legt Anzeige für fremdes Anbieter-Konto an -> 403', admin.post('/equipment', json={'name': 'Fremd', 'owner_id': 1,
          'listing_type': 'equipment', 'type': 'Kamera', 'city': 'Köln', 'postal_code': '50667', 'state': 'NRW'}, headers=adh).status_code == 403)
    with app.app_context():
        from models import Review
        rv = Review(review_stars=2, review_comment='Kam zu spät zurück, sonst ok.', reviewer_type='user', user_id=2, owner_id=1)
        db.session.add(rv); db.session.commit(); rv_id = rv.id
    check('Admin ändert Annas Bewertung -> 403', admin.patch(f'/user/2/review/{rv_id}/', json={'review_stars': 5}, headers=adh).status_code == 403)
    check('Admin löscht Annas Bewertung -> 403', admin.delete(f'/review/{rv_id}/user', headers=adh).status_code == 403)
    check('Anna selbst darf ihre Bewertung ändern -> 202', anna.patch(f'/user/2/review/{rv_id}/', json={'review_stars': 3, 'review_comment': 'Kam etwas zu spät zurück.'}, headers=ah).status_code == 202)
    with app.app_context():
        from models import RentalAgreement
        ag_id = RentalAgreement.query.order_by(RentalAgreement.id).first().id
    before = logged('view_agreement', ag_id)
    r = admin.get(f'/rental/agreements/{ag_id}')
    check('Admin liest fremde Ausleihe (Fall) -> 200 + Protokoll', r.status_code == 200 and logged('view_agreement', ag_id) == before + 1, r.status_code)
finally:
    with sqlite3.connect(_backup_path) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)

print(f'\n{sum(results)}/{len(results)} OK')
sys.exit(0 if all(results) else 1)
