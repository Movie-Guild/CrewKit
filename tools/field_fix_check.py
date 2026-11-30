#!/usr/bin/env python3
"""Regressionsfaelle zur Feld-Sonde (6.11.2026): jeder Fund von tools/field_probe.py, den die Sonde in den Nachrichten-, Bewertungs- und Projekt-Wegen
fand, als feste Pruefung -- die Sonde selbst laeuft nur mit `run_all.sh --robust`. NUR LOKAL, kein Netz, keine echte Mail, sichert/stellt die DB wieder her.

  1. Nachricht senden: an geloeschte und nie bestaetigte Konten gibt es nichts zu senden (404, kein Name in der Antwort); an bestaetigte schon
  2. Projekt einladen / Crew-Rolle zuweisen: Liste/Objekt als Nummer gab TypeError (500); geloeschte und unbestaetigte Konten sind nicht einladbar
  3. Projekt-Kanal: Name "#" blieb leer (NOT NULL -> 500); Kanal-Mitglied: Liste als Nummer (500), beide Nummern gleichzeitig
  4. Drehort-Erfahrung: Besuchsdatum ab 1990 (wie alle Datumsfelder)
  5. Projekt anlegen/aendern: leere Ersteller-Nummer ('' / 0 / false) wurde so gespeichert; Film-Link null gab AttributeError (500)
  6. Projekt neu anfragen: null/Text/Objekt statt Liste von Nummern gab ArgumentError (500)
  7. Kollaboration anfragen: geloeschte und nie bestaetigte Konten gibt es fuer andere nicht (404)
  8. Verantwortung vorschlagen: Person mit Nummer "abc"/Liste gab ValueError/TypeError (500)
  9. Aufgaben: Faelligkeit "1900-01-01" / "9999-12-31" wurde gespeichert
  10. Bewerbung und Anzeige anlegen: Nummern als Liste/Objekt (vorher nur das Auffang-Netz, jetzt sauber)
  11. Institution bewerben / Links: Liste oder Objekt statt Auswahlwert (TypeError, 500)
  12. Melden: Kategorie als Liste/Objekt (TypeError, 500), leere Nummern, Selbstmeldung
  13. Profil-PATCH: nur Profilfelder -- sessions_valid_after gesperrt (F228), feste Liste der schreibbaren Spalten, Sperrliste ohne Tippfehler
  14. Institution aendern: Bild-Adresse als Zahl/Liste/Objekt (AttributeError .strip(), 500; F229)
  15. Text-Methode auf Nicht-Text: CSP-Meldung (F230), Fall-Notiz (F231), Domain (F232), Registrierung und Adresse uebertragen (F233)
  16. Registrierung wie im Formular: Nachname Pflicht, PLZ genau 5 ASCII-Ziffern, Geburtsdatum hoechstens 120 Jahre zurueck (F234)
  17. "true" zaehlt nicht als Zahl (22.11., Geschwister der Admin-Funde): Institution bewerben, Inhalt melden, Projekt-Ausgabe, Verantwortung, Skill
Aufruf (im Ordner EquipMe/server/):  ./venv311/bin/python ../tools/field_fix_check.py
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

from flask_jwt_extended import create_access_token, get_csrf_token  # noqa: E402

from app import app  # noqa: E402
from config import db, limiter  # noqa: E402
import core.mail as mail_mod  # noqa: E402
from models import (Equipment, LocationReview, Project, ProjectChannel, ProjectChannelMember, ProjectCrew, ProjectEquipment,  # noqa: E402
                    ProjectMember, User)

limiter.enabled = False
mail_mod.send_email = lambda to, subject, body: True   # keine echte Mail (in .env.local steht ein echtes Passwort)
results = []
ANNA, MAX_OWNER = 2, 1
PW = 'Kamera leihen 2027 Ruhr'
NOW = datetime.utcnow()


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


anna, ah = client('user', ANNA)
max_, mh = client('owner', MAX_OWNER)


def call(fn, *args, **kwargs):
    """(Status, Inhalt) -- eine nicht abgefangene Ausnahme (in Produktion: 500) kommt als ('AUSNAHME', Text) zurueck statt das Skript abzubrechen."""
    try:
        r = fn(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001
        with app.app_context():
            db.session.rollback()
        return 'AUSNAHME', f'{type(exc).__name__}: {str(exc)[:120]}'
    return r.status_code, (r.json if r.is_json else r.get_data(as_text=True)[:200])


def err(data):
    return data.get('error') if isinstance(data, dict) else None


def make_user(label, verified=True, anonymized=False):
    u = User(firstName='Feld', lastName=f'Fix{label}', email=f'feldfix-{label}@example.org', date_of_birth=date(1990, 5, 5), postal_code='40213',
             _password_hash=PW, accepted_terms_at=NOW, accepted_disclaimer_at=NOW, is_over_18_confirmed=True,
             email_verified_at=NOW if verified else None, anonymized_at=NOW if anonymized else None)
    db.session.add(u)
    db.session.flush()
    u.password_hash = u._password_hash
    return u


with app.app_context():
    ok_user, unconfirmed, gone, team_user = make_user('ok'), make_user('unb', verified=False), make_user('weg', anonymized=True), make_user('team')
    db.session.commit()
    OK, UNB, GONE, TEAM = ok_user.id, unconfirmed.id, gone.id, team_user.id

print('== 1. Nachricht senden ==')
body = {'recipient_type': 'user', 'content': 'Hallo, hast du Lust auf ein Projekt?', 'source': 'profile'}
status, data = call(anna.post, '/thread/start', json={**body, 'recipient_id': GONE}, headers=ah)
check('an ein geloeschtes Konto: 404 "Empfänger nicht gefunden"', status == 404 and err(data) == 'Empfänger nicht gefunden', (status, data))
status, data = call(anna.post, '/thread/start', json={**body, 'recipient_id': UNB}, headers=ah)
check('an ein nie bestaetigtes Konto: 404', status == 404 and err(data) == 'Empfänger nicht gefunden', (status, data))
check('… und in der Antwort steht kein Name', 'FixUnb' not in str(data) and 'Feld' not in str(data), data)
status, data = call(anna.post, '/thread/start', json={**body, 'recipient_id': str(GONE)}, headers=ah)
check('Nummer als Text ("3" aus der Adresszeile) wird genauso abgewiesen', status == 404, (status, data))
status, data = call(anna.post, '/thread/start', json={**body, 'recipient_id': OK}, headers=ah)
check('an ein bestaetigtes Konto: 201 mit Name', status == 201 and str((data.get('partner') or {}).get('name', '')).startswith('Feld') if isinstance(data, dict) else False, (status, data))
status, data = call(anna.post, '/thread/start', json={'recipient_type': 'owner', 'recipient_id': MAX_OWNER, 'content': 'Ist die Kamera frei?', 'source': 'profile'}, headers=ah)
check('an ein bestaetigtes Anbieter-Konto: 201', status == 201, (status, data))
with app.app_context():
    from models import EquipmentOwner
    system = EquipmentOwner.query.filter(EquipmentOwner.email_hash.is_(None)).first()
    system_id = system.id if system else None
if system_id:
    status, data = call(anna.post, '/thread/start', json={'recipient_type': 'owner', 'recipient_id': system_id, 'content': 'Hallo', 'source': 'profile'}, headers=ah)
    check('System-Konto (ohne Mail-Adresse): wird NICHT als "unbestaetigt" abgewiesen (Community-Regel bleibt eigene Meldung)',
          err(data) != 'Empfänger nicht gefunden' if isinstance(data, dict) else True, (status, data))

print('\n== 2. Projekt einladen / Crew-Rolle zuweisen ==')
status, data = call(anna.post, '/projects', json={'title': 'Feldfix-Film', 'user_id': ANNA}, headers=ah)
PID = data.get('id') if isinstance(data, dict) else None
check('Projekt angelegt', status == 201 and PID, (status, data))
invite = lambda body: call(anna.post, f'/project/{PID}/members', json=body, headers=ah)   # noqa: E731
for label, payload in (('Nutzer-Nummer als Liste', {'user_id': [OK]}), ('Nutzer-Nummer als Objekt', {'user_id': {'a': 1}}),
                       ('Anbieter-Nummer als Liste', {'owner_id': [MAX_OWNER]}), ('Anbieter-Nummer als Objekt', {'owner_id': {'a': 1}}),
                       ('Nummer als Bruch', {'user_id': 1.5}), ('Nummer als Wahrheitswert', {'user_id': True})):
    status, data = invite(payload)
    check(f'Einladung mit {label}: 400 "Person nicht gefunden", kein Absturz', status == 400 and err(data) == 'Person nicht gefunden', (status, data))
status, data = invite({'user_id': 2 ** 63})
check('Einladung mit zu grosser Nummer (2**63): 400, kein Absturz (die allgemeine Eingabe-Pruefung faengt sie ab)', status == 400, (status, data))
status, data = invite({'user_id': GONE})
check('Einladung an ein geloeschtes Konto: 400', status == 400 and err(data) == 'Person nicht gefunden', (status, data))
status, data = invite({'user_id': UNB})
check('Einladung an ein nie bestaetigtes Konto: 400 (und der Name steht nicht im Team)', status == 400 and err(data) == 'Person nicht gefunden', (status, data))
with app.app_context():
    names = [str(m.user.lastName) for m in ProjectMember.query.filter_by(project_id=PID) if m.user]
check('… das Team enthaelt das unbestaetigte Konto nicht', 'FixUnb' not in names, names)
status, data = invite({'user_id': str(OK), 'role_display': 'Kamera', 'permission_level': 'collaborator'})
check('Einladung an ein bestaetigtes Konto (Nummer als Text): 201', status == 201 and isinstance(data, dict) and data.get('status') == 'invited', (status, data))
status, data = invite({'user_id': OK})
check('… zweite Einladung: 409 "schon eingeladen"', status == 409, (status, data))

with app.app_context():
    crew = ProjectCrew(project_id=PID, role_name='Ton', kind='crew', department='ton', status='needed')
    db.session.add(crew)
    db.session.add(ProjectMember(project_id=PID, user_id=TEAM, permission_level='collaborator', status='active', role_display='Licht', department='licht'))
    db.session.commit()
    CREW = crew.id
crew_patch = lambda body: call(anna.patch, f'/project/{PID}/crew/{CREW}', json=body, headers=ah)   # noqa: E731
for label, payload in (('Liste', {'owner_id': [MAX_OWNER]}), ('Objekt', {'user_id': {'a': 1}})):
    status, data = crew_patch(payload)
    check(f'Crew-Rolle zuweisen mit Nummer als {label}: 400, kein Absturz', status == 400, (status, data))
status, data = crew_patch({'user_id': UNB})
check('Crew-Rolle einem unbestaetigten Konto zuweisen: 400', status == 400, (status, data))
with app.app_context():
    row = db.session.get(ProjectCrew, CREW)
    check('… die Rolle bleibt "gesucht" und ohne Person', (row.status, row.user_id, row.owner_id) == ('needed', None, None), (row.status, row.user_id, row.owner_id))

print('\n== 3. Projekt-Kanal ==')
call(anna.get, f'/project/{PID}/channels')
chan = lambda body: call(anna.post, f'/project/{PID}/channels', json=body, headers=ah)   # noqa: E731
for label, name in (('"#"', '#'), ('"  #  "', '  #  '), ('"###"', '###')):
    status, data = chan({'name': name})
    check(f'Kanalname {label}: 400 "Bitte gib dem Kanal einen Namen" (vorher NOT NULL -> 500)', status == 400 and err(data) == 'Bitte gib dem Kanal einen Namen', (status, data))
status, data = chan({'name': ' ## Licht '})
check('Kanalname " ## Licht " -> "Licht"', status == 201 and isinstance(data, dict) and data.get('name') == 'Licht', (status, data))
SUB = data.get('id') if isinstance(data, dict) else None
status, data = call(anna.patch, f'/project/{PID}/channel/{SUB}', json={'name': '  #  '}, headers=ah)
check('Kanal umbenennen in "  #  ": 400', status == 400, (status, data))
with app.app_context():
    check('… der Name bleibt "Licht"', db.session.get(ProjectChannel, SUB).name == 'Licht')
member = lambda body: call(anna.post, f'/project/{PID}/channel/{SUB}/members', json=body, headers=ah)   # noqa: E731
for label, payload in (('Nutzer-Nummer als Liste', {'user_id': [TEAM]}), ('Nutzer-Nummer als Objekt', {'user_id': {'a': 1}}),
                       ('Anbieter-Nummer als Liste', {'owner_id': [MAX_OWNER]}), ('keine Nummer', {}),
                       ('beide Nummern', {'user_id': TEAM, 'owner_id': MAX_OWNER})):
    status, data = member(payload)
    check(f'Kanal-Mitglied mit {label}: 400, kein Absturz', status == 400, (status, data))
status, data = member({'user_id': str(TEAM)})
check('Kanal-Mitglied (Team-Mitglied, Nummer als Text): 201', status == 201, (status, data))
with app.app_context():
    rows = [(m.user_id, m.owner_id) for m in ProjectChannelMember.query.filter_by(channel_id=SUB)]
check('… die Person steht genau einmal im Kanal (neben der Ersteller:in des Kanals), nie mit Anbieter-Nummer', rows.count((TEAM, None)) == 1 and all(owner is None for _, owner in rows), rows)

print('\n== 4. Drehort-Erfahrung ==')
place = {'name': 'Feldfix-Ort', 'type': 'Location', 'listing_type': 'location', 'state': 'Nordrhein-Westfalen', 'city': 'Köln', 'postal_code': '50667', 'owner_id': MAX_OWNER}
status, data = call(max_.post, '/equipment', json=place, headers=mh)
LOC = (data.get('equipment') or data).get('id') if isinstance(data, dict) else None
check('Drehort angelegt', status in (200, 201) and LOC, (status, data))
for day, expect, label in (('1900-01-01', 400, '1900-01-01'), ('1989-12-31', 400, '1989-12-31'), ('1990-01-01', 201, '1990-01-01 (Grenze, gilt)')):
    with app.app_context():
        for r in LocationReview.query.filter_by(equipment_id=LOC, reviewer_id=ANNA):
            db.session.delete(r)
        db.session.commit()
    status, data = call(anna.post, f'/location/{LOC}/reviews', json={'still_exists': True, 'visited_at': day}, headers=ah)
    check(f'Besuchsdatum {label}: {expect}', status == expect, (status, data))
    if expect == 400:
        check(f'… die Meldung nennt den Grund (ab 1990), Datum {label}', '1990' in str(err(data)), (status, data))

print('\n== 5. Projekt anlegen / aendern ==')
for label, value in (('""', ''), ('0', 0), ('false', False), ('[]', []), ('{}', {}), ('null', None)):
    status, data = call(anna.post, '/projects', json={'title': f'Feldfix owner {label}', 'user_id': ANNA, 'owner_id': value}, headers=ah)
    with app.app_context():
        row = db.session.get(Project, data.get('id')) if isinstance(data, dict) and data.get('id') else None
        stored = (row.user_id, row.owner_id) if row else None
        members = [(m.user_id, m.owner_id) for m in row.members] if row else None
    check(f'owner_id {label} beim Anlegen: gespeichert als "nicht gesetzt" (NULL), Team = nur die Ersteller:in', status == 201 and stored == (ANNA, None) and members == [(ANNA, None)],
          (status, stored, members))
status, data = call(anna.post, '/projects', json={'title': 'Feldfix Film-Link null', 'user_id': ANNA, 'result_video_url': None}, headers=ah)
check('result_video_url null beim Anlegen: 201 (vorher AttributeError)', status == 201, (status, data))
status, data = call(anna.patch, f'/project/{PID}', json={'result_video_url': 'https://vimeo.com/123'}, headers=ah)
check('Film-Link setzen: 200', status == 200, (status, data))
status, data = call(anna.patch, f'/project/{PID}', json={'result_video_url': None}, headers=ah)
check('Film-Link mit null entfernen: 200', status == 200, (status, data))
with app.app_context():
    check('… gespeichert als leer', not db.session.get(Project, PID).result_video_url)
status, data = call(anna.patch, f'/project/{PID}', json={'result_video_url': ['x']}, headers=ah)
check('Film-Link als Liste: 400', status == 400, (status, data))
status, data = call(anna.patch, f'/project/{PID}', json={'result_video_url': 'javascript:alert(1)'}, headers=ah)
check('Film-Link "javascript:": 400', status == 400, (status, data))

print('\n== 6. Projekt neu anfragen ==')
with app.app_context():
    eq = Equipment.query.filter_by(owner_id=MAX_OWNER, is_active=True, listing_type='equipment').first()
    need = ProjectEquipment(project_id=PID, equipment_id=eq.id, status='needed', for_dates='all')
    db.session.add(need)
    db.session.commit()
    PE = need.id
rereq = lambda body: call(anna.post, f'/project/{PID}/re-request', json={'user_id': ANNA, **body}, headers=ah)   # noqa: E731
for label, payload in (('mode unbekannt', {'mode': 'quatsch'}), ('mode als Liste', {'mode': ['all']}),
                       ('equipment_pe_ids als Text', {'mode': 'cherry-pick', 'equipment_pe_ids': 'abc'}),
                       ('equipment_pe_ids als Zahl', {'mode': 'cherry-pick', 'equipment_pe_ids': 5}),
                       ('equipment_pe_ids als Objekt', {'mode': 'cherry-pick', 'equipment_pe_ids': {'a': 1}}),
                       ('equipment_pe_ids mit Liste darin', {'mode': 'cherry-pick', 'equipment_pe_ids': [[PE]]}),
                       ('equipment_pe_ids mit null darin', {'mode': 'cherry-pick', 'equipment_pe_ids': [None]}),
                       ('equipment_pe_ids zu gross', {'mode': 'cherry-pick', 'equipment_pe_ids': [2 ** 63]}),
                       ('equipment_pe_ids zu lang', {'mode': 'cherry-pick', 'equipment_pe_ids': list(range(1, 502))}),
                       ('crew_pc_ids als Text', {'mode': 'cherry-pick', 'crew_pc_ids': 'abc'}),
                       ('crew_pc_ids als Objekt', {'mode': 'cherry-pick', 'crew_pc_ids': {'a': 1}})):
    status, data = rereq(payload)
    check(f'neu anfragen mit {label}: 400, kein Absturz', status == 400, (status, data))
for label, payload in (('ohne Listen (null)', {'mode': 'cherry-pick', 'equipment_pe_ids': None, 'crew_pc_ids': None}),
                       ('mit leeren Listen', {'mode': 'cherry-pick', 'equipment_pe_ids': [], 'crew_pc_ids': []}),
                       ('mit Nummern als Text', {'mode': 'cherry-pick', 'equipment_pe_ids': [str(PE)], 'crew_pc_ids': ['1']}),
                       ('mode all', {'mode': 'all'})):
    status, data = rereq(payload)
    check(f'neu anfragen {label}: 200', status == 200, (status, data))

print('\n== 7. Kollaboration: nur mit Personen, die es fuer andere gibt ==')
status, data = call(anna.post, '/collaborations', json={'target_type': 'user', 'target_id': UNB}, headers=ah)
check('Anfrage an ein nie bestaetigtes Konto: 404 "Person nicht gefunden"', status == 404 and err(data) == 'Person nicht gefunden', (status, data))
status, data = call(anna.post, '/collaborations', json={'target_type': 'user', 'target_id': GONE}, headers=ah)
check('Anfrage an ein geloeschtes Konto: 404', status == 404, (status, data))
status, data = call(anna.get, f'/collaboration/with/user/{UNB}')
check('Beziehungs-Status eines nie bestaetigten Kontos: 404 (verraet nicht, dass es das Konto gibt)', status == 404, (status, data))
status, data = call(anna.get, f'/collaboration/with/user/{OK}')
check('Beziehungs-Status eines bestaetigten Kontos: 200 "none"', status == 200 and isinstance(data, dict) and data.get('status') == 'none', (status, data))
status, data = call(anna.post, '/collaborations', json={'target_type': 'user', 'target_id': str(OK)}, headers=ah)
check('Anfrage an ein bestaetigtes Konto (Nummer als Text): geht', status in (200, 201), (status, data))

print('\n== 8. Verantwortung vorschlagen: Nummern ==')
share = lambda body: call(anna.post, f'/project/{PID}/responsibility', json=body, headers=ah)   # noqa: E731
for label, person in (('Nummer als Text "abc"', {'type': 'user', 'id': 'abc'}), ('Nummer als Liste', {'type': 'user', 'id': [TEAM]}),
                      ('Nummer als Objekt', {'type': 'user', 'id': {'a': 1}}), ('Nummer als Bruch', {'type': 'user', 'id': 1.5}),
                      ('Art als Liste', {'type': ['user'], 'id': TEAM})):
    status, data = share({'person': person, 'percent': 20})
    check(f'Person mit {label}: 400, kein Absturz', status == 400, (status, data))
status, data = share({'person': {'type': 'user', 'id': TEAM}, 'percent': 20, 'pe_id': [PE]})
check('Bedarf als Liste: 404 "Bedarf nicht gefunden", kein Absturz', status == 404 and err(data) == 'Bedarf nicht gefunden', (status, data))
status, data = share({'person': {'type': 'user', 'id': str(TEAM)}, 'percent': 20})
check('Teammitglied (Nummer als Text), 20 %: 201', status == 201, (status, data))

print('\n== 9. Aufgaben: Faelligkeit zwischen 1990 und heute + 10 Jahren ==')
task = lambda body: call(anna.post, f'/project/{PID}/tasks', json={'title': 'Akkus laden', **body}, headers=ah)   # noqa: E731
for day, expect in (('1900-01-01', 400), ('1989-12-31', 400), ('9999-12-31', 400), ('2026-02-30', 400), ('1990-01-01', 201)):
    status, data = task({'due_date': day})
    check(f'Aufgabe mit Faelligkeit {day}: {expect}', status == expect, (status, data))
status, data = task({'due_date': '2027-01-15'})
TASK = data.get('id') if isinstance(data, dict) else None
check('Aufgabe mit Faelligkeit 2027-01-15: 201', status == 201 and TASK, (status, data))
for day, expect in (('1900-01-01', 400), ('9999-12-31', 400), ('2027-02-01', 200)):
    status, data = call(anna.patch, f'/project/{PID}/task/{TASK}', json={'due_date': day}, headers=ah)
    check(f'Faelligkeit der Aufgabe auf {day} aendern: {expect}', status == expect, (status, data))
status, data = call(anna.patch, f'/project/{PID}/task/{TASK}', json={'due_date': None}, headers=ah)
check('Faelligkeit mit null entfernen: 200', status == 200, (status, data))
status, data = task({'assigned_user_id': TEAM, 'assigned_owner_id': -1})
check('Aufgabe an ein Teammitglied UND Anbieter-Nummer -1: 400 (jede genannte Person einzeln geprueft, vorher ging die Vereinigung durch)', status == 400, (status, data))
status, data = task({'assigned_user_id': TEAM, 'assigned_owner_id': MAX_OWNER})
check('… ebenso mit der Nummer einer Fremden (Anbieter:in 1, nicht im Team): 400', status == 400, (status, data))
status, data = call(anna.patch, f'/project/{PID}/task/{TASK}', json={'assigned_user_id': TEAM, 'assigned_owner_id': -1}, headers=ah)
check('… und beim Aendern: 400', status == 400, (status, data))
status, data = task({'assigned_user_id': TEAM})
check('Aufgabe an ein Teammitglied: 201', status == 201, (status, data))

print('\n== 10. Bewerbung und Anzeige anlegen: Nummern als Liste/Objekt (vorher nur das Auffang-Netz, jetzt sauber) ==')
apply_ = lambda body: call(anna.post, f'/project/{PID}/applications', json=body, headers=ah)   # noqa: E731
for label, payload, text in (('Rolle als Liste', {'project_crew_id': [CREW]}, 'Rolle nicht gefunden'), ('Rolle als Objekt', {'project_crew_id': {'a': 1}}, 'Rolle nicht gefunden'),
                             ('Rolle als Text "abc"', {'project_crew_id': 'abc'}, 'Rolle nicht gefunden'), ('Bedarf als Liste', {'project_equipment_id': [PE]}, 'Bedarf nicht gefunden')):
    status, data = apply_(payload)
    check(f'Bewerbung mit {label}: 404 "{text}" (nicht 400 "Ungültige Eingabe" vom Auffang-Netz)', status == 404 and err(data) == text, (status, data))
listing = {'name': 'Feldfix-Kamera', 'type': 'Kamera', 'state': 'Nordrhein-Westfalen', 'city': 'Köln', 'postal_code': '50667', 'owner_id': MAX_OWNER, 'totalQuantity': 1, 'availableQuantity': 1}
for label, extra in (('owner_id als Liste', {'owner_id': [MAX_OWNER]}), ('owner_id als Objekt', {'owner_id': {'a': 1}}), ('org_id als Liste', {'org_id': [1]}), ('org_id als Objekt', {'org_id': {'a': 1}})):
    status, data = call(anna.post, '/equipment', json={**listing, **extra}, headers=ah)
    check(f'Anzeige anlegen mit {label}: 403 (nicht 400 "Ungültige Eingabe" vom Auffang-Netz)', status == 403, (status, data))

print('\n== 11. Institution bewerben / Links: Liste oder Objekt statt Auswahlwert (vorher TypeError, 500) ==')
ORG = {'name': 'Feldfix Schule', 'city': 'Köln', 'street': 'Hauptstr. 1', 'contact_role': 'Lehrerin', 'kind': 'schule', 'state': 'Nordrhein-Westfalen', 'postal_code': '50667',
       'description': 'Eine Schule mit Film-AG, die Technik fuer Schulprojekte ausleihen und teilen moechte.', 'contact_email': 'film-ag@schule-koeln.de',
       'expected_members': 10, 'expected_items': 5, 'lending': 'internal', 'confirm': True}
for label, extra, text in (('kind als Liste', {'kind': ['schule']}, 'Bitte die Art der Institution wählen'), ('kind als Objekt', {'kind': {'a': 1}}, 'Bitte die Art der Institution wählen'),
                           ('lending als Liste', {'lending': ['internal']}, 'Bitte wählen, an wen ihr verleihen wollt'), ('lending als Objekt', {'lending': {'a': 1}}, 'Bitte wählen, an wen ihr verleihen wollt')):
    status, data = call(anna.post, '/orgs', json={**ORG, **extra}, headers=ah)
    check(f'Bewerbung mit {label}: 400 "{text}", kein Absturz', status == 400 and err(data) == text, (status, data))
status, data = call(anna.post, '/orgs', json=ORG, headers=ah)
check('Gueltige Bewerbung: 201', status == 201, (status, data))
from core.orgs import clean_links, org_links  # noqa: E402
try:
    with app.app_context():
        links, error = clean_links([{'url': 'https://example.org/film', 'type': ['youtube']}, {'url': 'https://example.org/b', 'type': {'a': 1}}, {'url': 'https://vimeo.com/1', 'type': 'vimeo'}])
except Exception as exc:  # noqa: BLE001 -- ein Absturz soll als FAIL-Zeile erscheinen, nicht das Skript beenden
    links, error = None, f'{type(exc).__name__}: {exc}'
check('Links mit Art als Liste/Objekt: kein Absturz, Art wird "other", gueltige Art bleibt', error is None and [l['type'] for l in links] == ['other', 'other', 'vimeo'], (links, error))


class _Org:   # gespeicherte Links einer Institution (Altbestand/anderer Weg): Art als Liste darf das Lesen nicht abstuerzen lassen
    links_json = '[{"type": ["a"], "url": "https://example.org/x"}, {"type": "vimeo", "url": "https://vimeo.com/1"}]'


try:
    kept = org_links(_Org)
except Exception as exc:  # noqa: BLE001
    kept = f'{type(exc).__name__}: {exc}'
check('Gespeicherte Links mit Art als Liste: kein Absturz, nur die gueltige bleibt', isinstance(kept, list) and [l['type'] for l in kept] == ['vimeo'], kept)

print('\n== 12. Melden: Kategorie als Liste/Objekt (vorher TypeError, 500) ==')
rep = {'reporter_id': ANNA, 'reporter_type': 'user', 'report_type': 'person', 'category': 'harassment', 'description': 'Test', 'reported_user_id': OK}
for label, extra in (('Kategorie als Liste', {'category': ['harassment']}), ('Kategorie als Objekt', {'category': {'a': 1}}), ('Kategorie als Zahl', {'category': 5})):
    status, data = call(anna.post, '/report', json={**rep, **extra}, headers=ah)
    check(f'Person melden mit {label}: 400 "Ungültige Kategorie", kein Absturz', status == 400 and err(data) == 'Ungültige Kategorie', (status, data))
status, data = call(anna.post, '/report', json=rep, headers=ah)
check('Person melden (gueltig): 201', status == 201, (status, data))
from models import Report  # noqa: E402
with app.app_context():
    for r in Report.query.filter_by(reporter_id=ANNA).all():
        db.session.delete(r)
    db.session.commit()
status, data = call(anna.post, '/report', json={**rep, 'reported_owner_id': '', 'reported_equipment_id': 0, 'reported_agreement_id': False}, headers=ah)
with app.app_context():
    row = db.session.get(Report, data.get('id')) if isinstance(data, dict) and data.get('id') else None
    stored = (row.reported_user_id, row.reported_owner_id, row.reported_equipment_id, row.reported_agreement_id) if row else None
check('Person melden mit leeren Nummern (\"\", 0, false): 201, leere Nummern als NULL gespeichert (vorher stand \"\" in der Spalte)', status == 201 and stored == (OK, None, None, None), (status, stored))
with app.app_context():
    for r in Report.query.filter_by(reporter_id=ANNA).all():
        db.session.delete(r)
    db.session.commit()
status, data = call(anna.post, '/report', json={**rep, 'reported_user_id': str(OK)}, headers=ah)
with app.app_context():
    row = db.session.get(Report, data.get('id')) if isinstance(data, dict) and data.get('id') else None
check('Person melden mit Nummer als Text ("4" aus der Adresszeile): 201, als Zahl gespeichert', status == 201 and row is not None and row.reported_user_id == OK, (status, data))
status, data = call(anna.post, '/report', json={**rep, 'reported_user_id': ANNA}, headers=ah)
check('Sich selbst melden: 400 "Du kannst dich nicht selbst melden"', status == 400 and err(data) == 'Du kannst dich nicht selbst melden', (status, data))
status, data = call(anna.post, '/report', json={**rep, 'reported_user_id': [OK]}, headers=ah)
check('Person melden mit Nummer als Liste: 404 "nicht gefunden", kein Absturz', status in (400, 404), (status, data))
status, data = call(anna.post, '/report/content', json={'kind': 'direct', 'item_id': 1, 'category': ['harassment']}, headers=ah)
check('Inhalt melden mit Kategorie als Liste: 400 "Bitte wähle aus, worum es geht", kein Absturz', status == 400 and err(data) == 'Bitte wähle aus, worum es geht', (status, data))
status, data = call(anna.post, '/report/content', json={'kind': 'direct', 'item_id': 1, 'category': {'a': 1}}, headers=ah)
check('Inhalt melden mit Kategorie als Objekt: 400', status == 400 and err(data) == 'Bitte wähle aus, worum es geht', (status, data))

print('\n== 13. Profil-PATCH: nur Profilfelder (Mass-Assignment-Pruefung, F228) ==')
from core.profile_fields import PROFILE_PATCH_BLOCKED  # noqa: E402
from core.sessions import PERSON_FIELDS  # noqa: E402
from models import EquipmentOwner  # noqa: E402
STAMP = datetime(2026, 11, 1, 8, 0, 0)
for label, value in (('Text', '2099-01-01T00:00:00'), ('null', None), ('Zahl', 5)):
    with app.app_context():   # jede Spielart startet mit dem gleichen Zeitpunkt
        for _model, _pid in ((User, ANNA), (EquipmentOwner, MAX_OWNER)):
            db.session.get(_model, _pid).sessions_valid_after = STAMP
        db.session.commit()
    for kind, model, pid, session, headers, path in (('Nutzer', User, ANNA, anna, ah, f'/user/{ANNA}'),
                                                      ('Anbieter', EquipmentOwner, MAX_OWNER, max_, mh, f'/equipment_owner/{MAX_OWNER}')):
        status, data = call(session.patch, path, json={'sessions_valid_after': value, 'bio': 'Feldfix 13'}, headers=headers)
        with app.app_context():
            row = db.session.get(model, pid)
            kept, bio = row.sessions_valid_after, row.bio
        check(f'{kind}-Profil mit sessions_valid_after = {label}: kein Absturz, Zeitpunkt bleibt, normale Felder gehen durch',
              status in (200, 202) and kept == STAMP and bio == 'Feldfix 13', (status, data, kept, bio))


def writable(model):
    return {c.key for c in model.__table__.columns} - PROFILE_PATCH_BLOCKED


user_expected, owner_expected = set(PERSON_FIELDS) | {'usage_purposes'}, set(PERSON_FIELDS) | {'website', 'instagram'}
check('Schreibbare Spalten am Nutzer = Profilfelder (PERSON_FIELDS + usage_purposes); eine neue Spalte muss bewusst eingeordnet werden '
      '(Sperrliste PROFILE_PATCH_BLOCKED oder Profilfeld)', writable(User) == user_expected, sorted(writable(User) ^ user_expected))
check('Schreibbare Spalten am Anbieter = Profilfelder + website + instagram', writable(EquipmentOwner) == owner_expected,
      sorted(writable(EquipmentOwner) ^ owner_expected))
known = {c.key for m in (User, EquipmentOwner) for c in m.__table__.columns}
check('Jeder Name der Sperrliste ist eine echte Spalte (ein Tippfehler schuetzt nichts)', PROFILE_PATCH_BLOCKED <= known, sorted(PROFILE_PATCH_BLOCKED - known))

print('\n== 14. Institution aendern: Bild-Adresse als Zahl/Liste/Objekt (vorher AttributeError ".strip()", 500; F229) ==')
from models import Organization, OrgMember  # noqa: E402
with app.app_context():
    org = Organization(name='Feldfix Medienlabor', slug='feldfix-medienlabor', kind='verein', city='Köln', created_by_type='user', created_by_id=ANNA, status='active')
    db.session.add(org)
    db.session.flush()
    db.session.add(OrgMember(org_id=org.id, person_type='user', person_id=ANNA, role='owner', status='active'))
    db.session.commit()
for key in ('logo_url', 'cover_image'):
    for label, value in (('Zahl', 5), ('Liste', ['x']), ('Objekt', {'a': 1}), ('true', True), ('Kommazahl', 1.5)):
        status, data = call(anna.patch, '/orgs/feldfix-medienlabor', json={key: value}, headers=ah)
        check(f'Institution aendern mit {key} als {label}: 400 (nur eigene Uploads), kein Absturz', status == 400 and bool(err(data)), (status, data))
    for label, value in (('0', 0), ('false', False), ('[]', []), ('{}', {})):
        status, data = call(anna.patch, '/orgs/feldfix-medienlabor', json={key: value}, headers=ah)
        check(f'Institution aendern mit {key} = {label} (leer): kein Absturz', status in (200, 400), (status, data))
status, data = call(anna.patch, '/orgs/feldfix-medienlabor', json={'logo_url': '', 'cover_image': None, 'tagline': 'Feldfix 14'}, headers=ah)
with app.app_context():
    stored = Organization.query.filter_by(slug='feldfix-medienlabor').first()
    kept = (stored.logo_url, stored.cover_image, stored.tagline)
check('Leere Bild-Adresse und normale Felder gehen weiter: 200, Tagline gespeichert, Bilder leer', status == 200 and kept == (None, None, 'Feldfix 14'), (status, kept))

print('\n== 15. Text-Methode auf Nicht-Text (F230-F233): CSP-Meldung, Fall-Notiz, Domain, Registrierung, Adresse uebertragen ==')
guest = app.test_client()
VALUES = (('Zahl', 5), ('Liste', [1]), ('Objekt', {'a': 1}), ('true', True), ('Kommazahl', 1.5))
for key in ('blocked-uri', 'source-file'):
    for label, value in VALUES:
        status, data = call(guest.post, '/csp-report', json={'csp-report': {key: value}})
        check(f'CSP-Meldung mit {key} als {label}: 204, kein Absturz', status == 204, (status, data))
with app.app_context():
    admin_id = User.query.filter_by(is_admin=True, anonymized_at=None).first().id
    org_id = Organization.query.filter_by(slug='feldfix-medienlabor').first().id
adm, adh = client('admin', admin_id)
for label, value in VALUES:
    status, data = call(adm.post, f'/admin/cases/org/{org_id}/notes', json={'body': value}, headers=adh)
    check(f'Fall-Notiz mit Text als {label}: 400 "Bitte einen Text eingeben", kein Absturz', status == 400 and err(data) == 'Bitte einen Text eingeben', (status, data))
status, data = call(adm.post, f'/admin/cases/org/{org_id}/notes', json={'body': 'Telefonat mit der Schule'}, headers=adh)
check('Fall-Notiz mit Text: gespeichert', status in (200, 201), (status, data))
for label, value in VALUES:
    status, data = call(anna.post, '/orgs/feldfix-medienlabor/domains', json={'domain': value}, headers=ah)
    check(f'Domain anlegen mit Domain als {label}: 400, kein Absturz', status == 400 and bool(err(data)), (status, data))
status, data = call(anna.post, '/orgs/feldfix-medienlabor/domains', json={'domain': 'Feldfix-Medien.DE'}, headers=ah)
check('Domain anlegen (gueltig, Gross-/Kleinschreibung egal): 201', status == 201 and (data or {}).get('domain') == 'feldfix-medien.de', (status, data))
SIGNUP = {'firstName': 'Feld', 'lastName': 'Anmeldung', 'email': 'feldfix-reg@example.org', 'password': 'Kamera leihen 2027 Ruhr', 'date_of_birth': '1995-05-05',
          'postal_code': '40213', 'accepted_terms': True, 'accepted_disclaimer': True, 'is_over_18_confirmed': True}
for field in ('firstName', 'lastName', 'city', 'profession', 'bio'):
    for label, value in (('Liste', [1]), ('Objekt', {'a': 1}), ('true', True)):
        status, data = call(guest.post, '/users', json={**SIGNUP, field: value})
        check(f'Registrierung mit {field} als {label}: 400 "Bitte nur Text eingeben." (vorher als Text "[1]" gespeichert)', status == 400 and err(data) == 'Bitte nur Text eingeben.', (status, data))
status, data = call(guest.post, '/users', json=SIGNUP)
check('Registrierung (gueltig): 201', status == 201, (status, data))
for label, value in (('Liste', [1]), ('Objekt', {'a': 1}), ('true', True)):
    status, data = call(max_.post, f'/equipment_owner/{MAX_OWNER}/sync-address', json={'city': value}, headers=mh)
    check(f'Adresse auf alle Anzeigen uebertragen mit Stadt als {label}: 400, nichts geschrieben', status == 400 and err(data) == 'Bitte nur Text eingeben.', (status, data))
status, data = call(max_.post, f'/equipment_owner/{MAX_OWNER}/sync-address', json={'city': 'Essen'}, headers=mh)
check('Adresse auf alle Anzeigen uebertragen (gueltig): 200', status == 200, (status, data))

print('\n== 16. Registrierung: Nachname, PLZ und Geburtsdatum wie im Formular (F234, Feld-Sonde 7.11.) ==')
from encryption import hmac_email  # noqa: E402


def years_ago(n, days=0):
    today = date.today()
    try:
        day = today.replace(year=today.year - n)
    except ValueError:
        day = today.replace(year=today.year - n, day=28)
    return (day + timedelta(days=days)).isoformat()


reg_count = [0]


def signup(**over):
    reg_count[0] += 1
    body = {**SIGNUP, 'email': f'feldfix-reg16-{reg_count[0]}@example.org', **over}
    status, data = call(guest.post, '/users', json=body)
    with app.app_context():
        row = User.query.filter_by(email_hash=hmac_email(body['email'])).first()
        stored = (row.lastName, row.postal_code, row.date_of_birth) if row else None
    return status, data, stored


for label, over in (('Nachname leer', {'lastName': ''}), ('Nachname nur Leerzeichen', {'lastName': '   '}), ('Nachname null', {'lastName': None}), ('Nachname fehlt', {'lastName': ...})):
    if over['lastName'] is ...:
        reg_count[0] += 1
        body = {k: v for k, v in SIGNUP.items() if k != 'lastName'}
        status, data = call(guest.post, '/users', json={**body, 'email': f'feldfix-reg16-{reg_count[0]}@example.org'})
        stored = None
    else:
        status, data, stored = signup(**over)
    check(f'Registrierung mit {label}: 400 "Bitte gib deinen Nachnamen ein.", kein Konto', status == 400 and err(data) == 'Bitte gib deinen Nachnamen ein.' and stored is None, (status, data, stored))
for plz in ('abc', '', '   ', '4021', '402133', '٤٠٢١٣', '40213x', None, 'x' * 20):
    status, data, stored = signup(postal_code=plz)
    check(f'Registrierung mit PLZ {plz!r:.12}: 400 "Postleitzahl mit 5 Ziffern", kein Konto', status == 400 and 'Postleitzahl' in (err(data) or '') and stored is None, (status, data, stored))
for label, dob in (('1900-01-01', '1900-01-01'), ('121 Jahre', years_ago(121)), ('0001-01-01', '0001-01-01')):
    status, data, stored = signup(date_of_birth=dob)
    check(f'Registrierung mit Geburtsdatum {label}: 400 "Bitte prüfe dein Geburtsdatum.", kein Konto', status == 400 and err(data) == 'Bitte prüfe dein Geburtsdatum.' and stored is None, (status, data, stored))
status, data, stored = signup(date_of_birth=years_ago(120))
check('Registrierung mit genau 120 Jahren: 201, Konto da', status == 201 and stored is not None, (status, data, stored))
status, data, stored = signup()
check('Registrierung (gueltig): 201, Nachname und PLZ gespeichert', status == 201 and stored is not None and stored[0] == 'Anmeldung' and stored[1] == '40213', (status, data, stored))

print('\n== 17. "true" zaehlt nicht als Zahl, Nummern ueber 2**31: eigene Fehlermeldung (ab 2**53 lehnt schon das Eingabe-Netz ab) (Geschwister der Admin-Funde, Feld-Sonde 22.11.) ==')
from models import Organization  # noqa: E402
with app.app_context():   # die Bewerbung aus Abschnitt 11 liegt noch offen -> sonst 409 vor der Pruefung
    Organization.query.filter_by(created_by_type='user', created_by_id=ANNA, status='pending').delete()
    db.session.commit()
status, data = call(anna.post, '/orgs', json={**ORG, 'name': 'Feldfix Schule zwei', 'expected_members': True}, headers=ah)
check('Institution bewerben: Mitglieder = true -> 400 "Bitte ungefähre Zahl angeben"', status == 400 and 'ungefähre Zahl' in (err(data) or ''), (status, data))
status, data = call(anna.post, '/report/content', json={'kind': 'direct', 'item_id': True, 'category': 'harassment'}, headers=ah)
check('Inhalt melden: item_id = true -> 400 "Inhalt fehlt" (nicht Inhalt Nr. 1)', status == 400 and err(data) == 'Inhalt fehlt', (status, data))
expense = {'kind': 'expense', 'amount_cents': True, 'title': 'Akkus', 'paid_by': f'user:{ANNA}', 'split_among': [f'user:{ANNA}']}
status, data = call(anna.post, f'/project/{PID}/expenses', json=expense, headers=ah)
check('Projekt-Ausgabe: Betrag = true -> 400 "Betrag fehlt" (nicht 1 Cent)', status == 400 and err(data) == 'Betrag fehlt', (status, data))
status, data = share({'person': {'type': 'user', 'id': TEAM}, 'percent': True})
check('Verantwortung: Prozent = true -> 400 (nicht 1 %)', status == 400, (status, data))
from models import UserSkill  # noqa: E402
with app.app_context():
    skills_before = UserSkill.query.filter_by(user_id=ANNA).count()
status, data = call(anna.post, f'/users/{ANNA}/skills', json={'skill_id': True, 'experience_level': 'Beginner'}, headers=ah)
with app.app_context():
    skills_after = UserSkill.query.filter_by(user_id=ANNA).count()
check('Skill hinzufuegen: skill_id = true -> 404, nichts gespeichert (nicht Skill Nr. 1)', status == 404 and skills_after == skills_before, (status, data, skills_before, skills_after))

status, data = call(anna.post, f'/project/{PID}/tasks', json={'title': 'Akkus laden', 'assigned_user_id': 2 ** 40}, headers=ah)
check('Aufgabe anlegen: Person ab 2**31 -> 400 "Ungültige Person" (nicht erst das Auffang-Netz)', status == 400 and err(data) == 'Ungültige Person', (status, data))
status, data = call(anna.post, '/report/content', json={'kind': 'direct', 'item_id': 2 ** 40, 'category': 'harassment'}, headers=ah)
check('Inhalt melden: item_id ab 2**31 -> 400 "Inhalt fehlt"', status == 400 and err(data) == 'Inhalt fehlt', (status, data))
for label, target in (('true', True), ('2**40', 2 ** 40)):
    status, data = call(anna.post, '/collaborations', json={'target_type': 'user', 'target_id': target}, headers=ah)
    check(f'Kollaboration anfragen: target_id {label} -> 400 "Ungültige Person"', status == 400 and err(data) == 'Ungültige Person', (status, data))
from models import AnalyticsEvent  # noqa: E402
with app.app_context():
    events_before = AnalyticsEvent.query.count()
for label, empty in (('leere Liste', []), ('leeres Objekt', {})):
    status, data = call(app.test_client().post, '/analytics/event', json={'event_type': 'page_view', 'event_data': empty})
    check(f'Statistik-Ereignis mit {label}: 201 (nicht erst das Auffang-Netz)', status == 201, (status, data))
with app.app_context():
    check('... gespeichert ohne Daten (NULL)', AnalyticsEvent.query.count() == events_before + 2 and AnalyticsEvent.query.order_by(AnalyticsEvent.id.desc()).first().event_data is None)

print(f"\n{sum(results)}/{len(results)} OK")
sys.exit(0 if all(results) else 1)
