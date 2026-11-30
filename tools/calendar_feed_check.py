#!/usr/bin/env python3
"""Kalender-Abo "Meine Drehtage" (core/calendar_feed.py, routes/calendar_feed.py; 4.11.2026, Fahrplan I22). NUR LOKAL, sichert/stellt die DB wieder her.

Geprueft (Kanarienvoegel wie leak_probe.py):
  - Schluessel: nur der Hash liegt in der Datenbank, der Klartext kommt nur einmal in der Antwort; neu erzeugen macht den alten Link sofort ungueltig;
    abschalten, falscher/zu kurzer Schluessel, gesperrtes/geloeschtes Konto -> immer dasselbe "Nicht gefunden"
  - Wer drin ist: Ersteller:in, zugesagte Mitglieder (auch ueber das verknuepfte zweite Konto); NICHT: Eingeladene, Abgelehnte, Entfernte, Aussenstehende,
    Plattform-Admins, geloeschte/abgesagte Projekte, Tage aelter als 30 Tage
  - Inhalt: Projekt, Tag, Zeit, Treffpunkt/Ort + Stadt, Dispo-Link -- NIE Notfallkontakt, Tages-Notizen, Team-Namen, Strasse, PLZ, Telefon, E-Mail
  - Format: CRLF, Zeilen <= 75 Byte, Zeichen maskiert (Umbruch im Titel kann keinen Termin einschleusen), Ganztag ohne Zeit, 1 Stunde ohne Ende
Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/calendar_feed_check.py
"""
import atexit
import os
import re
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

from app import app, db  # noqa: E402
from config import limiter  # noqa: E402
from flask_jwt_extended import create_access_token, get_csrf_token  # noqa: E402
from models import (CalendarFeedToken, EquipmentOwner, Project, ProjectDate, ProjectLocation, ProjectMember, User)  # noqa: E402
import core.calendar_feed as cf  # noqa: E402

limiter.enabled = False
results = []


def check(label, cond, detail=''):
    cond = bool(cond)
    results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {str(detail)[:300]}'))


def client(kind=None, pid=None):
    c = app.test_client()
    headers = {}
    if kind:
        with app.app_context():
            tok = create_access_token(identity={'id': pid, 'role': kind, 'is_super_admin': False},
                                      additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
            headers = {'X-CSRF-TOKEN': get_csrf_token(tok)}
        c.set_cookie('access_token_cookie', tok)
    return c, headers


CREATOR, MEMBER, INVITED, DECLINED, OUTSIDER = 2, 6, 7, 11, 9   # 11 = Paul (bestaetigt); Nutzer 8 ist absichtlich unbestaetigt -> ohne Sitzung
TODAY = date.today()
guest, _ = client()
people = {uid: client('user', uid) for uid in (CREATOR, MEMBER, INVITED, DECLINED, OUTSIDER)}
TITLE = 'Kanarien; Film, "Ä–Ö"\r\nEND:VEVENT\r\nBEGIN:VEVENT\r\nSUMMARY:EINGESCHLEUST'


def make_project(title, creator_id, status='active', **kw):
    p = Project(title=title, user_id=creator_id, status=status, privacy='public', is_published=True, **kw)
    db.session.add(p)
    db.session.flush()
    return p


def add_day(project, offset, **kw):
    d = ProjectDate(project_id=project.id, date=TODAY + timedelta(days=offset), **kw)
    db.session.add(d)
    db.session.flush()
    return d


def member(project, status='active', user_id=None, owner_id=None):
    db.session.add(ProjectMember(project_id=project.id, user_id=user_id, owner_id=owner_id, status=status, permission_level='collaborator'))


def get_token(uid):
    c, h = people[uid]
    r = c.post('/my/calendar-feed', json={'action': 'create'}, headers=h)
    return r, (r.json or {}).get('path')


def feed(path, who=guest):
    return who.get('/' + path) if path else who.get('/calendar/drehtage/' + 'x' * 43 + '.ics')


def unfold(text):
    return re.sub(r'\r\n[ \t]', '', text)


def events(text):
    return [e for e in unfold(text).split('BEGIN:VEVENT\r\n')[1:]]


def day_ids(text):
    """Nummern der Drehtage im Kalender (aus der UID) -- die Testdaten haben daneben echte Projekte, darum nur nach Nummern pruefen."""
    return {int(n) for n in re.findall(r'^UID:crewkit-day-(\d+)@crewkit', unfold(text), re.M)}


def one(text, day_id):
    return next(e for e in events(text) if e.startswith(f'UID:crewkit-day-{day_id}@crewkit'))


def prop(event, name):
    m = re.search(rf'^{name}[^:\r\n]*:(.*)$', event, re.M)
    return m.group(0).rstrip('\r') if m else ''


with app.app_context():
    _users = {u: db.session.get(User, u) for u in (CREATOR, MEMBER, INVITED, DECLINED, OUTSIDER)}
    first_names = {u: row.firstName for u, row in _users.items()}
    last_names = {row.lastName for row in _users.values() if row.lastName}
    creator = db.session.get(User, CREATOR)
    creator.phone, creator.email_verified_at = '+49 1234 KALENDER-TEL', creator.email_verified_at or datetime.utcnow()
    creator_email = creator.email
    for uid in (CREATOR, MEMBER, INVITED, DECLINED, OUTSIDER):
        u = db.session.get(User, uid)
        u.is_account_locked, u.anonymized_at, u.deletion_requested_at, u.is_admin = False, None, None, False
    shadow = EquipmentOwner.query.filter_by(email_hash=db.session.get(User, OUTSIDER).email_hash).first()

    p1 = make_project(TITLE, CREATOR)
    loc = ProjectLocation(project_id=p1.id, name='Hinterhof Efeu', address='STRASSE-GEHEIM 7', postal_code='45127', city='Essen')
    db.session.add(loc)
    db.session.flush()
    d_old = add_day(p1, -100, label='ALT-TAG')
    d_recent = add_day(p1, -5)
    d_f1 = add_day(p1, 3, label='Aufbau', call_time='08:30', end_time='18:00', meeting_point='Treffpunkt Bahnhof',
                   emergency_contact='NOTFALL-GEHEIM 0170', day_notes='NOTIZ-GEHEIM')
    d_f2 = add_day(p1, 4, start_time='9:00', location_id=loc.id, day_notes='NOTIZ-GEHEIM-2')
    d_f3 = add_day(p1, 5, call_time='99:99')
    member(p1, 'active', user_id=MEMBER)
    member(p1, 'invited', user_id=INVITED)
    member(p1, 'declined', user_id=DECLINED)
    p_del = make_project('GELOESCHT-PROJEKT', CREATOR, status='deleted')
    d_del = add_day(p_del, 2)
    p_off = make_project('ABGESAGT-PROJEKT', CREATOR, status='cancelled')
    d_off = add_day(p_off, 2)
    p_other = make_project('FREMD-PROJEKT', OUTSIDER)
    d_other = add_day(p_other, 6)
    p_shadow = make_project('SCHATTEN-PROJEKT', CREATOR)
    d_shadow = add_day(p_shadow, 7)
    if shadow:
        member(p_shadow, 'active', owner_id=shadow.id)
    db.session.commit()
    ids = {'f1': d_f1.id, 'f2': d_f2.id, 'f3': d_f3.id, 'p1': p1.id, 'old': d_old.id, 'recent': d_recent.id, 'shadow': d_shadow.id,
           'del': d_del.id, 'off': d_off.id, 'other': d_other.id}
    p1_days = {ids[k] for k in ('recent', 'f1', 'f2', 'f3')}
    p_shadow_id, has_shadow, shadow_id = p_shadow.id, shadow is not None, (shadow.id if shadow else None)

print('\n== Link erzeugen ==')
check('Gast: Einstellung nicht abrufbar (401)', guest.get('/my/calendar-feed').status_code == 401)
c, h = client('owner', 6)
check('Reines Anbieter-Konto: 403', c.post('/my/calendar-feed', json={'action': 'create'}, headers=h).status_code == 403)
check('Unbekannte Aktion: 400', people[CREATOR][0].post('/my/calendar-feed', json={'action': 'x'}, headers=people[CREATOR][1]).status_code == 400)
check('Vorher: kein Link aktiv', people[CREATOR][0].get('/my/calendar-feed').json == {'active': False, 'created_at': None, 'last_used_at': None})
r, path = get_token(CREATOR)
check('Erzeugen: 200, Pfad mit 43 Zeichen Schluessel, aktiv, nie zwischengespeichert',
      r.status_code == 200 and re.fullmatch(r'calendar/drehtage/[A-Za-z0-9_-]{43}\.ics', path or '') and r.json['active'] and r.headers.get('Cache-Control') == 'no-store', (r.status_code, path))
token = path.split('/')[-1][:-4]
with sqlite3.connect('instance/app.db') as raw:
    rows = raw.execute('select * from calendar_feed_tokens').fetchall()
check('Datenbank: nur der Hash (der Klartext steht nirgends in der Tabelle)', len(rows) == 1 and token not in ' '.join(map(str, rows)) and cf._hash(token) in rows[0], rows)
status = people[CREATOR][0].get('/my/calendar-feed')
check('Einstellung zeigt aktiv/seit wann, aber keinen Schluessel', status.json['active'] and 'path' not in status.json and token not in status.get_data(as_text=True), status.json)
others = ''.join(people[CREATOR][0].get(u).get_data(as_text=True) for u in ('/check_session', f'/user/{CREATOR}'))
check('Schluessel und Hash tauchen in Sitzung/Profil nicht auf', token not in others and cf._hash(token) not in others)

print('\n== Abruf ohne Anmeldung ==')
r = guest.get('/' + path)
text = r.get_data(as_text=True)
check('200, text/calendar, nie zwischengespeichert, noindex', r.status_code == 200 and r.headers['Content-Type'] == 'text/calendar; charset=utf-8'
      and r.headers.get('Cache-Control') == 'no-store' and r.headers.get('X-Robots-Tag') == 'noindex', (r.status_code, dict(r.headers)))
check('Format: CRLF, VCALENDAR, Zeilen <= 75 Byte', text.startswith('BEGIN:VCALENDAR\r\n') and text.endswith('END:VCALENDAR\r\n') and '\n' not in text.replace('\r\n', '')
      and all(len(line.encode()) <= 75 for line in text.split('\r\n')), [line for line in text.split('\r\n') if len(line.encode()) > 75][:1])
mine = day_ids(text)
check('Ersteller:in: die 4 Tage von Projekt 1 + 1 vom eigenen Schatten-Projekt', {*p1_days, ids['shadow']} <= mine, sorted(mine))
check('Nichts von geloeschtem, abgesagtem und fremdem Projekt', not ({ids['del'], ids['off'], ids['other']} & mine), sorted(mine))
check('Der Tag vor 100 Tagen fehlt (nur 30 Tage zurueck), der von vor 5 Tagen ist da', ids['old'] not in mine and ids['recent'] in mine and 'ALT-TAG' not in text)
check('Geloeschtes, abgesagtes und fremdes Projekt fehlen', not any(w in text for w in ('GELOESCHT-PROJEKT', 'ABGESAGT-PROJEKT', 'FREMD-PROJEKT')))
check('Titel mit Umbruch schleust keinen Termin ein (keine eigene Zeile SUMMARY:EINGESCHLEUST, Zahl der VEVENT = Zahl der UID)',
      not re.search(r'^SUMMARY:EINGESCHLEUST', unfold(text), re.M) and len(re.findall(r'^BEGIN:VEVENT\r?$', unfold(text), re.M)) == len(re.findall(r'^END:VEVENT\r?$', unfold(text), re.M)) == len(mine), (len(mine), unfold(text).count('BEGIN:VEVENT')))
e1 = one(text, ids['f1'])
check('Titel maskiert (; , Umlaut, Gedankenstrich) + Name des Tages', 'Kanarien\\; Film\\, "Ä–Ö"\\nEND:VEVENT' in e1 and prop(e1, 'SUMMARY').endswith('– Aufbau'), prop(e1, 'SUMMARY'))
d1 = (TODAY + timedelta(days=3)).strftime('%Y%m%d')
check('Treffen + Ende: DTSTART/DTEND mit Uhrzeit (schwebend, ohne Z)', f'DTSTART:{d1}T083000' in e1 and f'DTEND:{d1}T180000' in e1, e1[:200])
check('Treffpunkt als Ort; Dispo-Link; Treffzeit in der Beschreibung', prop(e1, 'LOCATION').endswith(':Treffpunkt Bahnhof') and f'/project/{ids["p1"]}/dispo/{ids["f1"]}' in unfold(e1)
      and 'Treffen am Set: 08:30' in unfold(e1), e1)
e2 = one(text, ids['f2'])
d2 = (TODAY + timedelta(days=4)).strftime('%Y%m%d')
check('Nur Beginn (9:00), kein Ende: 1 Stunde; Ort = Name + Stadt des Drehorts, ohne Strasse/PLZ', f'DTSTART:{d2}T090000' in e2 and f'DTEND:{d2}T100000' in e2
      and prop(e2, 'LOCATION').endswith(':Hinterhof Efeu\\, Essen') and 'Drehtag 4' in unfold(e2), e2)
e3 = one(text, ids['f3'])
check('Ungueltige Zeit (99:99): ganztaegig, ohne Uhrzeit', f'DTSTART;VALUE=DATE:{(TODAY + timedelta(days=5)).strftime("%Y%m%d")}' in e3 and not re.search(r'T\d{6}', prop(e3, 'DTSTART') + prop(e3, 'DTEND')), e3)
for label, needle in {'Notfallkontakt': 'NOTFALL-GEHEIM', 'Tages-Notiz': 'NOTIZ-GEHEIM', 'Strasse': 'STRASSE-GEHEIM', 'PLZ': '45127',
                      'Telefon': 'KALENDER-TEL', 'E-Mail': creator_email, 'Vorname Ersteller:in': first_names[CREATOR],
                      'Vorname Mitglied': first_names[MEMBER]}.items():
    check(f'Nicht im Kalender: {label}', needle not in text, needle)
check('Keine Nachnamen aus dem Team', not any(n in text for n in last_names), [n for n in last_names if n in text])

print('\n== Wer drin ist ==')
_, member_path = get_token(MEMBER)
member_text = guest.get('/' + member_path).get_data(as_text=True)
check('Zugesagtes Mitglied: sieht die 4 Tage von Projekt 1', p1_days <= day_ids(member_text), sorted(day_ids(member_text)))
check('… aber nicht die Projekte, in denen es nicht ist (Schatten/fremd/geloescht/abgesagt)', not ({ids['shadow'], ids['other'], ids['del'], ids['off']} & day_ids(member_text)))
for label, uid in (('Nur eingeladen', INVITED), ('Abgelehnt', DECLINED)):
    _, p = get_token(uid)
    t = guest.get('/' + p).get_data(as_text=True)
    check(f'{label}: Projekt 1 nicht im Kalender', not (p1_days & day_ids(t)) and 'Kanarien' not in t, sorted(day_ids(t)))
_, out_path = get_token(OUTSIDER)
out_text = guest.get('/' + out_path).get_data(as_text=True)
check('Aussenstehende:r: das eigene Projekt, nichts von Projekt 1; das Schatten-Projekt nur ueber das verknuepfte zweite Konto',
      ids['other'] in day_ids(out_text) and not (p1_days & day_ids(out_text)) and ((ids['shadow'] in day_ids(out_text)) == has_shadow), sorted(day_ids(out_text)))
with app.app_context():
    db.session.get(User, OUTSIDER).is_admin = True
    db.session.commit()
check('Plattform-Admin ist nicht automatisch im Team (Projekt 1 fehlt)', not (p1_days & day_ids(guest.get('/' + out_path).get_data(as_text=True))))
with app.app_context():
    db.session.get(User, OUTSIDER).is_admin = False
    ProjectMember.query.filter_by(project_id=ids['p1'], user_id=MEMBER).delete()
    db.session.commit()
check('Aus dem Team entfernt: Termine sofort weg', not (p1_days & day_ids(guest.get('/' + member_path).get_data(as_text=True))))
with app.app_context():
    member(db.session.get(Project, ids['p1']), 'active', user_id=MEMBER)
    db.session.commit()
check('Wieder aufgenommen: Termine wieder da', p1_days <= day_ids(guest.get('/' + member_path).get_data(as_text=True)))

print('\n== Schluessel: neu, abschalten, falsch ==')
r_new, new_path = get_token(CREATOR)
check('Neu erzeugen: anderer Schluessel, alter sofort ungueltig (404), neuer geht', new_path != path and guest.get('/' + path).status_code == 404 and guest.get('/' + new_path).status_code == 200)
with app.app_context():
    check('Nur eine Zeile je Konto', CalendarFeedToken.query.filter_by(user_id=CREATOR).count() == 1)
wrong = guest.get('/calendar/drehtage/' + 'A' * 43 + '.ics')
short = guest.get('/calendar/drehtage/abc.ics')
odd = guest.get('/calendar/drehtage/' + 'ä%00;' * 10 + '.ics')
check('Falscher, zu kurzer und kaputter Schluessel: immer dasselbe 404 mit gleichem Text', all(x.status_code == 404 for x in (wrong, short, odd))
      and wrong.get_data() == short.get_data() == odd.get_data(), (wrong.status_code, short.status_code, odd.status_code))
check('Gast ohne Cookie und ohne CSRF-Kopf kann abrufen', guest.get('/' + new_path).status_code == 200)
with app.app_context():
    stamp = CalendarFeedToken.query.filter_by(user_id=CREATOR).first().last_used_at
check('"Zuletzt abgerufen" wird vermerkt', stamp is not None and (datetime.utcnow() - stamp) < timedelta(minutes=5), stamp)
c, h = people[CREATOR]
for label, field, value in (('gesperrtes Konto', 'is_account_locked', True), ('Loeschung beantragt', 'deletion_requested_at', datetime.utcnow()),
                            ('anonymisiertes Konto', 'anonymized_at', datetime.utcnow())):
    with app.app_context():
        setattr(db.session.get(User, CREATOR), field, value)
        db.session.commit()
    check(f'{label}: Abruf = 404 wie bei falschem Schluessel', guest.get('/' + new_path).status_code == 404 and guest.get('/' + new_path).get_data() == wrong.get_data())
    with app.app_context():
        setattr(db.session.get(User, CREATOR), field, False if field == 'is_account_locked' else None)
        db.session.commit()
check('Konto wieder in Ordnung: Abruf geht wieder', guest.get('/' + new_path).status_code == 200)
r = c.post('/my/calendar-feed', json={'action': 'revoke'}, headers=h)
check('Abschalten: nicht mehr aktiv, Link = 404; zweites Abschalten schadet nicht', r.status_code == 200 and r.json['active'] is False and guest.get('/' + new_path).status_code == 404
      and c.post('/my/calendar-feed', json={'action': 'revoke'}, headers=h).status_code == 200)
check('Schluessel einer anderen Person bleibt unberuehrt', guest.get('/' + member_path).status_code == 200)

print('\n== Konto loeschen, Download, Rechte ==')
_, p_gone = get_token(INVITED)
with app.app_context():
    from core.account_deletion import anonymize_account
    anonymize_account(db.session.get(User, INVITED), 'user', notify=False)
    db.session.commit()
    left = CalendarFeedToken.query.filter_by(user_id=INVITED).count()
check('Konto geloescht (anonymisiert): Schluessel-Zeile weg, Link 404', left == 0 and guest.get('/' + p_gone).status_code == 404, left)
export = people[MEMBER][0].post('/my/data-export', json={'password': 'nur-lokal-123'}, headers=people[MEMBER][1])
with app.app_context():
    ok_pw = db.session.get(User, MEMBER).authenticate('nur-lokal-123')
body = export.get_data(as_text=True)
check('Daten-Download nennt das Kalender-Abo (falls das Test-Passwort passt), nie den Schluessel', (not ok_pw) or ('kalender_abo' in body and 'eingerichtet_am' in body and member_path.split('/')[-1][:-4] not in body), export.status_code)
import routes.calendar_feed as rcf  # noqa: E402
check('Abruf-Weg und Einstellungs-Weg haben eine Mengen-Grenze (limiter)', bool(rcf.DrehtageFeed.decorators) and bool(rcf.MyCalendarFeed.decorators))
with app.app_context():
    db.session.get(User, OUTSIDER).is_admin = True
    db.session.commit()
admin_c, admin_h = client('admin', OUTSIDER)
r = admin_c.post('/my/calendar-feed', json={'action': 'create'}, headers=admin_h)
check('Admin-Konto (ist ein Nutzerkonto) kann einen Link erzeugen', r.status_code == 200, (r.status_code, r.get_data(as_text=True)[:100]))

print('\n== Sicherheitsvorfall: Sitzungen beenden beendet auch den Kalender-Link ==')
from core.sessions import revoke_sessions  # noqa: E402
_, link_a = get_token(CREATOR)
_, link_b = get_token(MEMBER)
c, h = people[CREATOR]
r = c.post('/logout/others', headers=h)
check('"Auf allen anderen Geraeten abmelden": Kalender-Link der Person ist danach tot', r.status_code == 200 and guest.get('/' + link_a).status_code == 404, r.status_code)
check('… der Link einer anderen Person bleibt', guest.get('/' + link_b).status_code == 200)
people[CREATOR] = client('user', CREATOR)   # /logout/others hat das Cookie der Test-Sitzung ersetzt (neuer CSRF-Wert)
_, link_a = get_token(CREATOR)
with app.app_context():
    revoke_sessions(db.session.get(User, CREATOR), calendar=False)
    db.session.commit()
check('Zwei-Faktor einrichten (calendar=False) ist kein Vorfall: Link bleibt', guest.get('/' + link_a).status_code == 200)
with app.app_context():
    revoke_sessions(db.session.get(User, CREATOR))
    db.session.commit()
check('Passwort aendern/zuruecksetzen, Zwei-Faktor zuruecksetzen (revoke_sessions): Link tot', guest.get('/' + link_a).status_code == 404)
_, link_o = get_token(OUTSIDER)
if shadow:
    with app.app_context():
        revoke_sessions(db.session.get(EquipmentOwner, shadow_id))   # Sitzung des Anbieter-Kontos beenden -> auch der Link des Nutzerkontos derselben Person
        db.session.commit()
    check('Beendet man die Sitzungen ueber das Anbieter-Konto, endet der Link des Nutzerkontos derselben Person mit', guest.get('/' + link_o).status_code == 404)

print(f"\n{sum(results)}/{len(results)} OK")
sys.exit(0 if all(results) else 1)
