#!/usr/bin/env python3
"""Dispo / Call Sheet je Drehtag (core/callsheet.py, GET /project/<id>/date/<id>/callsheet, PATCH /project/<id>/date/<id>).
NUR LOKAL; sichert die Datenbank und stellt sie am Ende wieder her. Nutzt Projekt 9 "Stadtrand" aus den Testdaten.

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/callsheet_check.py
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
from flask_jwt_extended import create_access_token, get_csrf_token
from models import Project, ProjectDate, ProjectLocation, ProjectMember, User

results = []
def check(label, cond, detail=''):
    cond = bool(cond); results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {detail}'))

def client(kind, pid):
    c = app.test_client(); h = {}
    if kind:
        with app.app_context():
            tok = create_access_token(identity={'id': pid, 'role': kind, 'is_super_admin': False},
                                      additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
            h = {'X-CSRF-TOKEN': get_csrf_token(tok)}
        c.set_cookie('access_token_cookie', tok)
    return c, h

PID = 9
try:
    with app.app_context():
        project = Project.query.get(PID)
        assert project and len(project.dates) >= 2, 'Testprojekt 9 mit 2 Drehtagen fehlt (seed_project_testdata?)'
        days = sorted(project.dates, key=lambda d: d.date)
        d1, d2 = days[0].id, days[1].id
        lead = next(m for m in project.members if m.permission_level == 'admin' and (m.status or 'active') == 'active')
        reader = next(m for m in project.members if m.permission_level == 'collaborator' and (m.status or 'active') == 'active')
        invited = next((m for m in project.members if m.status == 'invited'), None)
        member_users = {m.user_id for m in project.members if m.user_id} | {project.user_id}
        outsider = User.query.filter(~User.id.in_(member_users), User.is_admin.is_(False)).first()
        own_loc = project.locations[0].id
        foreign_loc = ProjectLocation.query.filter(ProjectLocation.project_id != PID).first().id
        foreign_day = ProjectDate.query.filter(ProjectDate.project_id != PID).first().id
        exp1 = sum(1 for pe in project.equipment_needs if not pe.for_dates or pe.for_dates == 'all' or str(d1) in pe.for_dates.split(','))
        exp2 = sum(1 for pe in project.equipment_needs if not pe.for_dates or pe.for_dates == 'all' or str(d2) in pe.for_dates.split(','))
        lead_id, reader_id = lead.user_id, reader.user_id
        invited_id = invited.user_id if invited else None
        outsider_id = outsider.id

    L, lh = client('user', lead_id)
    R, rh = client('user', reader_id)
    O, _ = client('user', outsider_id)
    G, _ = client(None, None)
    url = lambda d: f'/project/{PID}/date/{d}/callsheet'

    print('\n== Wer darf die Dispo sehen? ==')
    r = L.get(url(d1))
    check('Projektleitung: 200 + darf ergaenzen', r.status_code == 200 and r.json.get('can_edit') is True, r.json)
    r2 = R.get(url(d1))
    check('Nur-lesen-Mitglied: 200, darf nicht ergaenzen', r2.status_code == 200 and r2.json.get('can_edit') is False)
    check('Aussenstehende: 404', O.get(url(d1)).status_code == 404)
    if invited_id:
        I, _ = client('user', invited_id)
        check('Nur eingeladen (noch nicht zugesagt): 404', I.get(url(d1)).status_code == 404)
    check('Gast: 401', G.get(url(d1)).status_code == 401)
    check('Drehtag eines anderen Projekts: 404', L.get(url(foreign_day)).status_code == 404)

    print('\n== Inhalt ==')
    s1, s2 = r.json, L.get(url(d2)).json
    check('Tag 1 von 2, Datum und Nummer', s1['day']['number'] == 1 and s1['day']['of'] == len(days) and s2['day']['number'] == 2)
    check(f'Equipment nur fuer den Tag (Tag 1: {exp1}, Tag 2: {exp2})', len(s1['equipment']) == exp1 and len(s2['equipment']) == exp2,
          (len(s1['equipment']), len(s2['equipment'])))
    check('Team: Ansprechperson zuerst', s1['team'] and s1['team'][0]['contact_person'] is True, s1['team'][:1])
    check('Keine IDs/Telefonnummern im Team', all(set(t) <= {'name', 'role', 'department', 'contact_person', 'cast'} for t in s1['team']), s1['team'])
    check('Offene Rollen genannt', any(o['role'] for o in s1['open_roles']) or not s1['open_roles'])
    check('Kartenlink nur OpenStreetMap', all((l['map_url'] or '').startswith('https://www.openstreetmap.org/') for l in s1['locations'] if l['map_url']))

    print('\n== Ergaenzen ==')
    pu = f'/project/{PID}/date/{d1}'
    check('Nur-lesen-Mitglied darf nicht speichern (403)', R.patch(pu, json={'call_time': '07:00'}, headers=rh).status_code == 403)
    check('Treffzeit falsch -> 400', L.patch(pu, json={'call_time': '25:99'}, headers=lh).status_code == 400)
    check('Drehort eines anderen Projekts -> 400', L.patch(pu, json={'location_id': foreign_loc}, headers=lh).status_code == 400)
    check('Notfallkontakt zu lang -> 400', L.patch(pu, json={'emergency_contact': 'x' * 201}, headers=lh).status_code == 400)
    r = L.patch(pu, json={'call_time': '07:30', 'meeting_point': 'Parkplatz Nord', 'location_id': own_loc,
                          'emergency_contact': 'Testperson 0000', 'day_notes': '08:00 Aufbau'}, headers=lh)
    check('Gueltig -> 200', r.status_code == 200, r.json)
    s = L.get(url(d1)).json
    check('Dispo zeigt Treffzeit, Treffpunkt, Notfall, Ablauf', s['day']['call_time'] == '07:30' and s['day']['meeting_point'] == 'Parkplatz Nord'
          and s['day']['emergency_contact'] == 'Testperson 0000' and s['day']['day_notes'] == '08:00 Aufbau', s['day'])
    check('Gewaehlter Drehort: nur dieser', [l['id'] for l in s['locations']] == [own_loc])
    raw = sqlite3.connect('instance/app.db').execute('SELECT emergency_contact FROM project_dates WHERE id=?', (d1,)).fetchone()[0]
    check('Notfallkontakt verschluesselt in der Datenbank', raw and 'Testperson' not in raw and raw.startswith('gAAAA'), raw[:12] if raw else raw)
    pub = O.get(f'/project/{PID}').json or {}
    check('Projektseite fuer Aussenstehende: keine Drehtage (also kein Notfallkontakt)', pub.get('dates') == [], pub.get('dates'))
    ok = L.patch(pu, json={'location_id': ''}, headers=lh).status_code == 200
    check('Drehort wieder leeren -> alle Drehorte', ok and len(L.get(url(d1)).json['locations']) == len(s1['all_locations']))
finally:
    with sqlite3.connect(_backup_path) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)

print(f'\n{sum(results)}/{len(results)} OK')
sys.exit(0 if all(results) else 1)
