#!/usr/bin/env python3
"""Aktivitaets-Reihe (6.11.2026, F197 + Hinweis "laenger nicht angemeldet"). NUR LOKAL, kein Netz, keine echte Mail, sichert/stellt die DB wieder her.

Hinweis "laenger nicht angemeldet" (server/core/activity.py, core/privacy.py, /people/search; Oberflaeche components/InactiveNotice.jsx):
  - nur Eingeloggte bekommen eine grobe Stufe in Monaten (4, 6, 12, 24); Gaeste gar nichts (auch kein last_login_at, kein is_inactive)
  - je PERSON: Nutzer- und Anbieter-Konto zusammen (die Anmeldung setzt last_login_at nur an der benutzten Zeile)
  - System-Konten (Community, Institutionen) und die Person selbst bekommen nie einen Hinweis
Nachtjob (core/maintenance.py): Profil ausblenden nach 1 Jahr, E-Mail 30 Tage vor der Loeschung (einmal), Anonymisieren nach 3 Jahren
  fruehestens 30 Tage nach der Mail (laeuft die Mail nie durch: 60 Tage nach Faelligkeit), alles je Person, System-Konten ausgenommen.
Nie angemeldet, aber bestaetigt (F206, Abschnitt 7): Beginn = Tag der Bestaetigung (frueheste ueber Nutzer- und Anbieter-Zeile); ohne Bestaetigung kein Datum.
Aufruf (im Ordner EquipMe/server/):  ./venv311/bin/python ../tools/activity_check.py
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
from sqlalchemy import event  # noqa: E402

from app import app  # noqa: E402
from config import db, limiter  # noqa: E402
import core.mail as mail_mod  # noqa: E402
import core.maintenance as maint  # noqa: E402
from core.activity import inactive_months, last_logins, months_from_text  # noqa: E402
from models import Equipment, EquipmentOwner, SystemNotification, User  # noqa: E402

limiter.enabled = False
results = []
SENT = []        # (an, betreff, text) -- nichts geht wirklich raus (in .env.local steht ein echtes Mail-Passwort)
MAIL_OK = [True]
mail_mod.send_email = lambda to, subject, body: SENT.append((to, subject, body)) or MAIL_OK[0]


def check(label, cond, detail=''):
    cond = bool(cond)
    results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {str(detail)[:300]}'))


class Person:
    def __init__(self, kind=None, pid=None):
        self.c = app.test_client()
        self.h = {}
        if kind:
            with app.app_context():
                tok = create_access_token(identity={'id': pid, 'role': kind, 'is_super_admin': False},
                                          additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
                self.h = {'X-CSRF-TOKEN': get_csrf_token(tok)}
            self.c.set_cookie('access_token_cookie', tok)

    def get(self, path):
        return self.c.get(path)

    def patch(self, path, body=None):
        return self.c.patch(path, json=body or {}, headers=self.h)


def walk(node, names, found=None):
    """Alle Schluessel `names` irgendwo in der Antwort (verschachtelt) sammeln."""
    found = [] if found is None else found
    if isinstance(node, dict):
        for k, v in node.items():
            if k in names:
                found.append(k)
            walk(v, names, found)
    elif isinstance(node, list):
        for v in node:
            walk(v, names, found)
    return found


NOW = datetime.utcnow()
ACTIVITY_KEYS = {'is_inactive', 'inactive_months', 'last_login_at'}   # created_at haben auch Bewertungen u. a. -- nur am Personen-Objekt pruefen


def ago(days):
    return NOW - timedelta(days=days)


def set_login(model, pid, days):
    with app.app_context():
        row = db.session.get(model, pid)
        row.last_login_at = None if days is None else ago(days)
        db.session.commit()


def set_verified(model, pid, days):
    with app.app_context():
        row = db.session.get(model, pid)
        row.email_verified_at = None if days is None else ago(days)
        db.session.commit()


guest, lena, anna = Person(), Person('user', 6), Person('user', 2)
KIRA, KIRA_OWNER, JONAS, JONAS_OWNER, SARA, SARA_OWNER, COMMUNITY = 7, 5, 9, 6, 12, 8, 10

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 1. Stufen: wann gilt "laenger nicht angemeldet"? ==')
base = datetime(2026, 11, 6)
for days, expected in ((0, None), (30, None), (120, None), (121, 4), (180, 4), (181, 6), (365, 6), (366, 12), (730, 12), (731, 24), (4000, 24)):
    check(f'{days} Tage -> {expected}', inactive_months(base - timedelta(days=days), base) == expected, inactive_months(base - timedelta(days=days), base))
for bad in (None, '', 'gestern', 5, 1.5, [], {}, date(2020, 1, 1), True):
    check(f'inactive_months({bad!r}) -> None, kein Fehler', inactive_months(bad, base) is None)
check('Zukunft (Uhr-Abweichung) -> None', inactive_months(base + timedelta(days=5), base) is None)
check('months_from_text: ISO-Text', months_from_text('2025-01-01T10:00:00', base) == 12 and months_from_text('2026-11-01', base) is None)
for bad in (None, '', 'x', 12, '2026-13-45', '²²²²-01-01'):
    check(f'months_from_text({bad!r}) -> None, kein Fehler', months_from_text(bad, base) is None)

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 2. Je PERSON, nicht je Konto-Zeile (Nutzer + Anbieter mit gleicher E-Mail) ==')
set_login(User, JONAS, 1); set_login(EquipmentOwner, JONAS_OWNER, 400)
with app.app_context():
    res = last_logins({('user', JONAS), ('owner', JONAS_OWNER)})
    check('Nutzerin frisch, Anbieter-Zeile alt: beide zeigen die frische Anmeldung', res[('user', JONAS)] == res[('owner', JONAS_OWNER)] and res[('owner', JONAS_OWNER)] >= ago(2), res)
    check('… also keine Stufe', inactive_months(res[('owner', JONAS_OWNER)]) is None)
set_login(User, JONAS, 500); set_login(EquipmentOwner, JONAS_OWNER, 300)
with app.app_context():
    res = last_logins({('user', JONAS), ('owner', JONAS_OWNER)})
    check('Beide alt: die juengere (300 Tage) gilt fuer beide -> Stufe 6', res[('user', JONAS)] == res[('owner', JONAS_OWNER)] and inactive_months(res[('user', JONAS)]) == 6, res)
    check('Nur die Anbieter-Zeile angefragt: gleiche Antwort (Nutzerin wird mitgesucht)', last_logins({('owner', JONAS_OWNER)})[('owner', JONAS_OWNER)] == res[('owner', JONAS_OWNER)])
    set_login(User, 4, None); set_login(EquipmentOwner, 2, None)   # Mobile: Nutzer- und Anbieter-Zeile nie angemeldet ...
    set_verified(User, 4, None); set_verified(EquipmentOwner, 2, None)   # ... und nie bestaetigt (mit Bestaetigung gaelte deren Tag, Abschnitt 7)
    never = last_logins({('user', 4), ('owner', 2)})
    check('Nie angemeldet und nie bestaetigt (beide Zeilen leer): None, keine Stufe', never[('user', 4)] is None and never[('owner', 2)] is None, never)
    res = last_logins({('owner', COMMUNITY), ('user', 99999), ('owner', 99999), ('user', True), ('user', 'x'), ('team', 1)})
    check('System-Konto (Community), unbekannte Nummern, bool/Text: None und kein Fehler', res[('owner', COMMUNITY)] is None and res[('user', 99999)] is None
          and res[('owner', 99999)] is None and ('team', 1) not in res, res)
    big = last_logins({('user', i) for i in range(1, 1201)} | {('owner', i) for i in range(1, 1201)})
    check('2400 Personen auf einmal: kein Fehler (Abfragen in Stuecken)', len(big) == 2400, len(big))
    counter = []
    event.listen(db.engine, 'before_cursor_execute', lambda *a: counter.append(1))
    last_logins({('user', 2), ('user', 6), ('user', 7), ('owner', 4), ('owner', 5)})
    check('Fuenf Personen: hoechstens 4 Abfragen', len(counter) <= 4, len(counter))

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 3. Antworten: Gaeste nichts, Eingeloggte die Stufe, Selbst und System-Konten nie ==')
set_login(User, KIRA, 200); set_login(EquipmentOwner, KIRA_OWNER, None)
set_login(User, 2, 1); set_login(EquipmentOwner, 4, 400)
set_login(User, JONAS, 500); set_login(EquipmentOwner, JONAS_OWNER, 300)
set_login(EquipmentOwner, COMMUNITY, 500)
with app.app_context():
    jonas_listing = Equipment.query.filter_by(owner_id=JONAS_OWNER, is_active=True).first().id
    anna_listing = Equipment.query.filter_by(owner_id=4, is_active=True).first().id
    community_listing = Equipment.query.filter_by(owner_id=COMMUNITY, is_active=True, is_community_owned=True).first().id
for path in ('/equipment?per_page=300', f'/equipment/{jonas_listing}', f'/equipment/{community_listing}', f'/user/{KIRA}', f'/equipment_owner/{KIRA_OWNER}',
             f'/equipment_owner/{JONAS_OWNER}'):
    r = guest.get(path)
    found = walk(r.get_json(silent=True), ACTIVITY_KEYS)
    top = r.get_json(silent=True)
    top_created = isinstance(top, dict) and 'firstName' in top and 'created_at' in top   # Personen-Seite: kein Anmeldedatum fuer Gaeste
    check(f'Gast {path.split("?")[0]}: keine Anmelde-Angabe (is_inactive, inactive_months, last_login_at, created_at der Person)', r.status_code in (200, 404) and not found and not top_created, (r.status_code, set(found), top_created))

rows = lena.get('/equipment?per_page=300').get_json()
rows = rows if isinstance(rows, list) else rows.get('items', [])
by_id = {e['id']: e for e in rows}
check('Angemeldet: Jonas-Anzeige mit Stufe 6 (je Person: Anbieter-Zeile 300, Nutzerin 500 -> juengste zaehlt)',
      by_id[jonas_listing]['owner'].get('inactive_months') == 6 and by_id[jonas_listing]['owner'].get('is_inactive') is True, by_id[jonas_listing].get('owner', {}).get('inactive_months'))
check('… und keine Zeitpunkte', not (set(walk(by_id[jonas_listing], {'last_login_at', 'created_at'}))))
check('Angemeldet: Community-Ort (System-Konto, Anmeldung 500 Tage alt): keine Stufe', by_id[community_listing]['owner'].get('inactive_months') is None
      and by_id[community_listing]['owner'].get('is_inactive') is False, by_id[community_listing]['owner'].get('inactive_months'))
detail = lena.get(f'/equipment/{jonas_listing}').get_json()
check('Anzeigen-Detail: dieselbe Stufe am Anbieter', detail['owner'].get('inactive_months') == 6, detail['owner'].get('inactive_months'))
mine = anna.get(f'/equipment?per_page=300').get_json()
mine = mine if isinstance(mine, list) else mine.get('items', [])
own_row = next(e for e in mine if e['id'] == anna_listing)
check('Eigene Anzeige (Anna, Anbieter-Zeile alt, Nutzerin frisch): keine Stufe am eigenen Anbieter', 'inactive_months' not in own_row['owner'] or own_row['owner']['inactive_months'] is None, own_row['owner'].get('inactive_months'))

people = (lena.get('/people?per_page=60').get_json() or {}).get('items', [])
Kira_row = next(p for p in people if p.get('_type') == 'user' and p['id'] == KIRA)
anna_row = next(p for p in people if p.get('_type') == 'user' and p['id'] == 2)
check('Personen-Liste: Kira (200 Tage) Stufe 6, is_inactive wahr', Kira_row.get('inactive_months') == 6 and Kira_row.get('is_inactive') is True, Kira_row.get('inactive_months'))
check('Personen-Liste: Anna (gestern, nur Anbieter-Zeile alt) keine Stufe', anna_row.get('inactive_months') is None and anna_row.get('is_inactive') is False, anna_row.get('inactive_months'))
check('Personen-Liste: keine Zeitpunkte anderer', not any(k in p for p in people if not (p.get('_type') == 'user' and p['id'] == 6) for k in ('last_login_at', 'created_at')))
owner_page = lena.get(f'/equipment_owner/{KIRA_OWNER}').get_json()
check('Anbieter-Seite Kira (Anbieter-Zeile nie angemeldet, Nutzer-Zeile 200 Tage): Stufe 6 ueber die Person', owner_page.get('inactive_months') == 6, owner_page.get('inactive_months'))
user_page = lena.get(f'/user/{KIRA}').get_json()
check('Profil-Seite Kira (angemeldet): Stufe 6', user_page.get('inactive_months') == 6, user_page.get('inactive_months'))
Kira = Person('user', KIRA)
self_page = Kira.get(f'/user/{KIRA}').get_json()
check('Kira auf dem eigenen Profil: keine Stufe (wie bisher volle Eigendaten)', 'inactive_months' not in self_page and 'is_inactive' not in self_page, {k: self_page.get(k) for k in ('inactive_months', 'is_inactive')})

hits = lena.get('/people/search?q=Kira').get_json()
hits_anna = lena.get('/people/search?q=anna').get_json()
check('Personen-Suche (Team einladen): Kira mit Stufe 6', any(h['id'] == KIRA and h.get('inactive_months') == 6 for h in hits), hits)
check('Personen-Suche: Anna ohne Stufe (Feld da, Wert leer)', any(h['id'] == 2 and 'inactive_months' in h and h['inactive_months'] is None for h in hits_anna), hits_anna)
check('Personen-Suche: Gast bleibt ausgesperrt (401)', guest.get('/people/search?q=Kira').status_code == 401)

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 4. Warn-Mail (F197): Text, einmal, nur nach der letzten Anmeldung ==')
from core.mail import send_inactivity_warning_email  # noqa: E402
SENT.clear()
ok = send_inactivity_warning_email('test@example.org', 'Anna', date(2026, 12, 6))
to, subject, body = SENT[-1]
check('Mail geht an die Adresse, Betreff nennt die Loeschung', ok and to == 'test@example.org' and 'gelöscht' in subject, (to, subject))
check('Text: Datum 06.12.2026, Anmelde-Link, Passwort-vergessen-Link, "nichts tun"', '06.12.2026' in body and '/login' in body and '/forgot-password' in body and 'musst du nichts tun' in body, body[:200])
check('Text: nennt Aufschub bei offenen Vorgaengen', 'Laufende Ausleihen' in body)
check('Auch ein Zeitstempel (datetime) als Datum geht', send_inactivity_warning_email('t@example.org', 'Ä', datetime(2027, 1, 2, 3, 4)) and '02.01.2027' in SENT[-1][2])
check('Ohne Adresse: False, nichts verschickt', not send_inactivity_warning_email('', 'Anna', date(2026, 12, 6)) and not send_inactivity_warning_email(None, 'Anna', date(2026, 12, 6)))
MAIL_OK[0] = False
check('Mailserver aus: False, kein Fehler', send_inactivity_warning_email('t@example.org', 'Anna', date(2026, 12, 6)) is False)
MAIL_OK[0] = True

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 5. Nachtjob: warnen, ausblenden, anonymisieren -- je Person, System-Konten nie ==')


def make_user(label, login_days, warned_days=None):
    u = User(firstName='Frist', lastName='Test', email=f'akt-{label}@example.org', date_of_birth=date(1990, 5, 5), postal_code='40213',
             _password_hash='x' * 20, accepted_terms_at=NOW, accepted_disclaimer_at=NOW, is_over_18_confirmed=True,
             last_login_at=None if login_days is None else ago(login_days), deletion_warned_at=None if warned_days is None else ago(warned_days))
    db.session.add(u)
    db.session.flush()
    u.password_hash = u._password_hash
    return u


def make_owner(label, login_days, warned_days=None):
    o = EquipmentOwner(firstName='Frist', lastName='Test', email=f'akt-{label}@example.org', postal_code='40213', _password_hash='x' * 20,
                       last_login_at=None if login_days is None else ago(login_days), accepted_terms_at=NOW,
                       deletion_warned_at=None if warned_days is None else ago(warned_days))
    db.session.add(o)
    db.session.flush()
    return o


def run_job():
    with app.app_context():
        maint.maintenance_user_inactivity()
        db.session.expire_all()


def row(model, pid):
    return db.session.get(model, pid)


def mails_to(label):
    return [m for m in SENT if m[0] == f'akt-{label}@example.org']


with app.app_context():
    a = make_user('a', 1070)                              # 25 Tage vor der Faelligkeit, nie gewarnt
    b = make_user('b', 1100)                              # schon faellig, nie gewarnt
    c = make_user('c', 1100)                              # faellig, Mail kommt nicht durch
    d = make_user('d', 1070, warned_days=1200)            # alte Warnung VOR der letzten Anmeldung -> zaehlt nicht
    e_user, e_owner = make_user('e', 1070), make_owner('e', 1070)
    f_user, f_owner = make_user('f', 10), make_owner('f', 1100, warned_days=31)   # Nutzerin aktiv, Anbieter-Zeile alt -> nichts
    g = make_user('g', 340)                               # Glocke "Profil wird bald ausgeblendet"
    h = make_user('h', 400)                               # Profil ausblenden
    o_only = make_owner('solo', 1070)                     # nur Anbieter-Konto
    k = make_user('k', 1100, warned_days=40)              # Warnung vor 40 Tagen -> jetzt faellig
    db.session.commit()
    ids = {name: obj.id for name, obj in dict(a=a, b=b, c=c, d=d, e_user=e_user, e_owner=e_owner, f_user=f_user, f_owner=f_owner, g=g, h=h, solo=o_only, k=k).items()}
set_login(EquipmentOwner, COMMUNITY, 1100)
with app.app_context():
    community_before = db.session.get(EquipmentOwner, COMMUNITY).is_profile_active
set_login(User, JONAS, 10); set_login(EquipmentOwner, JONAS_OWNER, 400)   # Person aktiv (Nutzerin), Anbieter-Zeile alt
set_login(User, SARA, 400); set_login(EquipmentOwner, SARA_OWNER, 400)    # Person wirklich weg
with app.app_context():
    jonas_active_before = Equipment.query.filter_by(owner_id=JONAS_OWNER, is_active=True, is_community_owned=False).count()
    sara_active_before = Equipment.query.filter_by(owner_id=SARA_OWNER, is_active=True, is_community_owned=False).count()

SENT.clear()
MAIL_OK[0] = True
# c: Mailserver aus nur fuer c -- send_email sieht die Adresse
real_send = mail_mod.send_email
mail_mod.send_email = lambda to, subject, body: SENT.append((to, subject, body)) or (False if to == 'akt-c@example.org' else True)
run_job()
with app.app_context():
    check('a (1070 Tage, nie gewarnt): genau eine Warn-Mail', len(mails_to('a')) == 1, mails_to('a'))
    check('… Datum in der Mail = in 30 Tagen', (NOW + timedelta(days=30)).strftime('%d.%m.%Y') in mails_to('a')[0][2], mails_to('a')[0][2][:300])
    check('… Zeitpunkt der Warnung gespeichert, Konto bleibt', row(User, ids['a']).deletion_warned_at is not None and row(User, ids['a']).anonymized_at is None)
    check('b (1100 Tage, nie gewarnt): Warn-Mail JETZT, noch nicht geloescht (30 Tage Frist)', len(mails_to('b')) == 1 and row(User, ids['b']).anonymized_at is None
          and row(User, ids['b']).deletion_warned_at is not None)
    check('c (Mailserver lehnt ab): nichts gespeichert, nicht geloescht -- Versuch wird wiederholt', row(User, ids['c']).deletion_warned_at is None
          and row(User, ids['c']).anonymized_at is None and len(mails_to('c')) == 1)
    check('d (alte Warnung vor der letzten Anmeldung): neue Warn-Mail', len(mails_to('d')) == 1 and row(User, ids['d']).deletion_warned_at > ago(1))
    check('e (Nutzerin + Anbieter-Konto, beide 1070): genau EINE Mail, beide Zeilen gemerkt', len(mails_to('e')) == 1
          and row(User, ids['e_user']).deletion_warned_at is not None and row(EquipmentOwner, ids['e_owner']).deletion_warned_at is not None)
    check('f (Nutzerin aktiv, Anbieter-Zeile 1100 Tage + alte Warnung): NICHTS -- keine Mail, nicht geloescht', len(mails_to('f')) == 0
          and row(User, ids['f_user']).anonymized_at is None and row(EquipmentOwner, ids['f_owner']).anonymized_at is None
          and row(EquipmentOwner, ids['f_owner']).is_profile_active is True)
    check('solo (nur Anbieter-Konto, 1070 Tage): Mail an dessen Adresse', len(mails_to('solo')) == 1)
    check('k (1100 Tage, Warnung vor 40 Tagen): anonymisiert, keine zweite WARN-Mail (nur die Abschluss-Mail)', row(User, ids['k']).anonymized_at is not None
          and not [m for m in mails_to('k') if 'bald gelöscht' in m[1]], mails_to('k'))
    check('g (340 Tage): genau eine Glocke "Profil wird bald deaktiviert"', SystemNotification.query.filter_by(recipient_id=ids['g'], recipient_type='user').count() == 1)
    check('h (400 Tage): Profil ausgeblendet', row(User, ids['h']).is_profile_active is False)
    community_mail = row(EquipmentOwner, COMMUNITY).email
    check('Community-Konto (System, 1100 Tage): nicht ausgeblendet, nicht geloescht, keine Mail',
          row(EquipmentOwner, COMMUNITY).is_profile_active is community_before and row(EquipmentOwner, COMMUNITY).anonymized_at is None
          and not any(m[0] == community_mail for m in SENT), community_mail)
    check('Jonas (Nutzerin 10 Tage, Anbieter-Zeile 400): Profil UND Anzeigen bleiben (je Person)', row(EquipmentOwner, JONAS_OWNER).is_profile_active is True
          and Equipment.query.filter_by(owner_id=JONAS_OWNER, is_active=True, is_community_owned=False).count() == jonas_active_before)
    check('Sara (beide Zeilen 400 Tage): beide ausgeblendet, Anzeigen der Anbieter-Zeile aus', row(User, SARA).is_profile_active is False
          and row(EquipmentOwner, SARA_OWNER).is_profile_active is False
          and sara_active_before >= 1 and Equipment.query.filter_by(owner_id=SARA_OWNER, is_active=True, is_community_owned=False).count() == 0)

SENT.clear()
run_job()
with app.app_context():
    check('Zweiter Lauf: keine zweite Mail an a, b, d, e, solo', all(len(mails_to(x)) == 0 for x in ('a', 'b', 'd', 'e', 'solo')), [m[0] for m in SENT])
    check('… c wird erneut versucht (eine Mail-Anfrage)', len(mails_to('c')) == 1)
    check('… g: weiterhin genau eine Glocke (nicht 30 gleiche)', SystemNotification.query.filter_by(recipient_id=ids['g'], recipient_type='user').count() == 1)
mail_mod.send_email = real_send

print('  -- Frist zwischen Mail und Loeschung --')
with app.app_context():
    row(User, ids['b']).deletion_warned_at = ago(29)
    row(User, ids['a']).deletion_warned_at = ago(5)
    db.session.commit()
SENT.clear()
run_job()
with app.app_context():
    check('b: Warnung vor 29 Tagen -> noch nicht geloescht', row(User, ids['b']).anonymized_at is None)
    row(User, ids['b']).deletion_warned_at = ago(31)
    row(User, ids['a']).last_login_at = ago(1100)   # a ist jetzt faellig, Warnung aber erst vor 5 Tagen
    db.session.commit()
run_job()
with app.app_context():
    check('b: Warnung vor 31 Tagen -> anonymisiert', row(User, ids['b']).anonymized_at is not None)
    check('a: faellig, aber Warnung erst vor 5 Tagen -> noch da', row(User, ids['a']).anonymized_at is None)
    row(User, ids['c']).last_login_at = ago(1154)
    db.session.commit()
run_job()
with app.app_context():
    check('c: 1154 Tage, Mail nie angekommen -> noch da', row(User, ids['c']).anonymized_at is None)
    row(User, ids['c']).last_login_at = ago(1155)
    db.session.commit()
run_job()
with app.app_context():
    check('c: 1155 Tage (60 Tage nach der Faelligkeit), Mail nie angekommen -> anonymisiert', row(User, ids['c']).anonymized_at is not None)
    row(User, ids['e_user']).deletion_warned_at = row(EquipmentOwner, ids['e_owner']).deletion_warned_at = ago(31)
    row(User, ids['e_user']).last_login_at = row(EquipmentOwner, ids['e_owner']).last_login_at = ago(1100)
    db.session.commit()
run_job()
with app.app_context():
    check('e: Nutzerin und Anbieter-Konto zusammen anonymisiert', row(User, ids['e_user']).anonymized_at is not None and row(EquipmentOwner, ids['e_owner']).anonymized_at is not None)
    row(User, ids['d']).last_login_at = NOW
    db.session.commit()
run_job()
with app.app_context():
    check('d: Anmeldung vor kurzem -> nicht geloescht (die Warnung von frueher zaehlt nicht; das Profil schaltet erst complete_login wieder ein)', row(User, ids['d']).anonymized_at is None)

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 6. Neue Spalte deletion_warned_at: nie fuer Dritte, nie per Profil-PATCH, im Datenexport ==')
with app.app_context():
    row(User, KIRA).deletion_warned_at = ago(3)
    db.session.commit()
for path in (f'/user/{KIRA}', f'/equipment_owner/{KIRA_OWNER}'):
    check(f'Angemeldet fremd {path}: kein deletion_warned_at', 'deletion_warned_at' not in lena.get(path).get_data(as_text=True))
people_now = (lena.get('/people?per_page=60').get_json() or {}).get('items', [])
check('Angemeldet /people: bei keiner fremden Person deletion_warned_at', not any('deletion_warned_at' in p for p in people_now if not (p.get('_type') == 'user' and p['id'] == 6)))
check('Gast /user: kein deletion_warned_at', 'deletion_warned_at' not in guest.get(f'/user/{KIRA}').get_data(as_text=True))
before = None
with app.app_context():
    before = row(User, KIRA).deletion_warned_at
r = Kira.patch(f'/user/{KIRA}', {'deletion_warned_at': '2020-01-01T00:00:00', 'bio': 'Aktiv-Test'})
with app.app_context():
    after = row(User, KIRA).deletion_warned_at
check('Profil-PATCH mit deletion_warned_at: ignoriert (Wert unveraendert)', after == before, (r.status_code, before, after))
from core.data_export import build_export  # noqa: E402
with app.app_context():
    export = str(build_export('user', KIRA))
check('Datenexport (Art. 15) nennt den Zeitpunkt der Warnung', 'loeschwarnung_gesendet_am' in export)

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 7. Nie angemeldet, aber bestaetigt (F206): der Tag der Bestaetigung zaehlt ==')


def make_verified(label, verified_days, login_days=None, warned_days=None):
    u = make_user(label, login_days, warned_days)
    u.email_verified_at = None if verified_days is None else ago(verified_days)
    u.lastName = f'Nie{label}'   # eindeutig fuer die Suche
    return u


SPEC = {'v130': (130,), 'v100': (100,), 'v400login': (400, 10), 'unv': (None,), 'v200': (200,), 'v300': (300,),
        'j400': (400,), 'j340': (340,), 'j1070': (1070,), 'j1100w': (1100, None, 31), 'j1100stale': (1100, None, 1110), 'j1100login': (1100, 10),
        'jshadow': (1070,)}
with app.app_context():
    users7 = {name: make_verified(name, *args) for name, args in SPEC.items()}
    o_v200 = make_owner('v200', None)                # Anbieter-Zeile derselben Person: weder Anmeldung noch Bestaetigung (Shadow-Owner hat die Spalte nie)
    o_v300 = make_owner('v300', None)
    o_v300.email_verified_at = ago(100)              # aeltere Anbieter-Zeile mit EIGENER, spaeterer Bestaetigung -> die fruehere (300) zaehlt
    o_jshadow = make_owner('jshadow', None)
    db.session.commit()
    ids7 = {name: u.id for name, u in users7.items()}
    oids7 = {'v200': o_v200.id, 'v300': o_v300.id, 'jshadow': o_jshadow.id}
set_verified(EquipmentOwner, COMMUNITY, 500)         # System-Konto mit Bestaetigungsdatum: bleibt trotzdem "kein Datum"


def near(value, days, tolerance=timedelta(seconds=5)):
    return value is not None and abs(value - ago(days)) < tolerance


with app.app_context():
    res = last_logins({('user', i) for i in ids7.values()} | {('owner', i) for i in oids7.values()} | {('owner', COMMUNITY)})
    check('Bestaetigt vor 130 Tagen, nie angemeldet: der Tag der Bestaetigung gilt -> Stufe 4', near(res[('user', ids7['v130'])], 130)
          and inactive_months(res[('user', ids7['v130'])]) == 4, res[('user', ids7['v130'])])
    check('Bestaetigt vor 100 Tagen: Datum da, aber keine Stufe', near(res[('user', ids7['v100'])], 100) and inactive_months(res[('user', ids7['v100'])]) is None)
    check('Bestaetigt vor 400 Tagen, aber vor 10 Tagen angemeldet: die Anmeldung gilt, keine Stufe', near(res[('user', ids7['v400login'])], 10)
          and inactive_months(res[('user', ids7['v400login'])]) is None, res[('user', ids7['v400login'])])
    check('Weder angemeldet noch bestaetigt: None (das raeumt der Nachtjob "Unbestaetigte Konten" auf)', res[('user', ids7['unv'])] is None)
    check('Nutzerin bestaetigt vor 200 Tagen + Anbieter-Zeile ohne alles: beide zeigen den Tag der Bestaetigung (Stufe 6)',
          near(res[('user', ids7['v200'])], 200) and near(res[('owner', oids7['v200'])], 200) and inactive_months(res[('owner', oids7['v200'])]) == 6)
    check('Zwei Bestaetigungen (300 und 100 Tage): die fruehere zaehlt, fuer beide Zeilen', near(res[('user', ids7['v300'])], 300) and near(res[('owner', oids7['v300'])], 300))
    check('System-Konto (Community) mit Bestaetigungsdatum: weiter None', res[('owner', COMMUNITY)] is None, res[('owner', COMMUNITY)])

print('  -- Antworten --')
hits = lena.get('/people/search?q=Niev130').get_json() or []
hits100 = lena.get('/people/search?q=Niev100').get_json() or []
check('Team-Suche (eingeloggt): v130 mit Stufe 4', len(hits) == 1 and hits[0].get('inactive_months') == 4, hits)
check('Team-Suche: v100 ohne Stufe', len(hits100) == 1 and hits100[0].get('inactive_months') is None, hits100)
check('Profil (eingeloggt): v130 zeigt inactive_months 4', (lena.get(f"/user/{ids7['v130']}").get_json() or {}).get('inactive_months') == 4)
guest_payload = guest.get(f"/user/{ids7['v130']}").get_json()
check('Profil als Gast: weder Stufe noch Datum', guest_payload is not None and not walk(guest_payload, ACTIVITY_KEYS), walk(guest_payload, ACTIVITY_KEYS))

print('  -- Nachtjob --')
SENT.clear()
run_job()
with app.app_context():
    def bells(name, title):
        return SystemNotification.query.filter_by(recipient_id=ids7[name], recipient_type='user', title=title).count()

    check('j400 (400 Tage seit Bestaetigung, nie angemeldet): Profil ausgeblendet + Glocke "Profil deaktiviert"', row(User, ids7['j400']).is_profile_active is False
          and bells('j400', 'Profil deaktiviert') == 1)
    check('j340: genau eine Glocke "Profil wird bald deaktiviert", Profil noch sichtbar', bells('j340', '⚠️ Dein Profil wird bald deaktiviert') == 1
          and row(User, ids7['j340']).is_profile_active is True)
    check('j1070: genau eine Warn-Mail, Zeitpunkt gemerkt, Konto da', len(mails_to('j1070')) == 1 and row(User, ids7['j1070']).deletion_warned_at is not None
          and row(User, ids7['j1070']).anonymized_at is None)
    body = mails_to('j1070')[0][2] if mails_to('j1070') else ''
    check('… Text: "nicht bei CrewKit angemeldet" (nie angemeldet; kein "nicht mehr")', 'nicht bei CrewKit angemeldet' in body and 'nicht mehr bei CrewKit' not in body, body[:160])
    check('j1100w (bestaetigt vor 1100 Tagen, nie angemeldet, Warnung vor 31 Tagen): anonymisiert', row(User, ids7['j1100w']).anonymized_at is not None)
    check('j1100stale (Warnung vor 1110 Tagen = VOR der Bestaetigung, die alte Erinnerung): nicht anonymisiert, stattdessen neue Warn-Mail',
          row(User, ids7['j1100stale']).anonymized_at is None and len(mails_to('j1100stale')) == 1 and row(User, ids7['j1100stale']).deletion_warned_at > ago(1))
    check('j1100login (angemeldet vor 10 Tagen): nichts', not mails_to('j1100login') and row(User, ids7['j1100login']).anonymized_at is None)
    check('unv (nie bestaetigt, nie angemeldet): der Inaktiv-Job fasst es nicht an', not mails_to('unv') and row(User, ids7['unv']).anonymized_at is None
          and row(User, ids7['unv']).is_profile_active is True)
    check('jshadow (Nutzerin + Anbieter-Zeile, 1070 Tage seit Bestaetigung): EINE Mail, beide Zeilen gemerkt', len(mails_to('jshadow')) == 1
          and row(User, ids7['jshadow']).deletion_warned_at is not None and row(EquipmentOwner, oids7['jshadow']).deletion_warned_at is not None)
    check('v130, v100, v200: Profil bleibt sichtbar, keine Mail', all(row(User, ids7[n]).is_profile_active and not mails_to(n) for n in ('v130', 'v100', 'v200')))

SENT.clear()
run_job()
with app.app_context():
    check('Zweiter Lauf: keine zweite Mail (j1070, j1100stale, jshadow), keine zweite Glocke (j340, j400)', not any(mails_to(n) for n in ('j1070', 'j1100stale', 'jshadow'))
          and bells('j340', '⚠️ Dein Profil wird bald deaktiviert') == 1 and bells('j400', 'Profil deaktiviert') == 1, [m[0] for m in SENT])
    row(User, ids7['j1100stale']).deletion_warned_at = ago(31)
    db.session.commit()
run_job()
with app.app_context():
    check('j1100stale: die NEUE Warnung ist 31 Tage alt -> jetzt anonymisiert', row(User, ids7['j1100stale']).anonymized_at is not None)

flat = ' '.join(open('../client/src/ExtraPageComponents/Datenschutz.jsx', encoding='utf-8').read().split())
check('Datenschutz: Hinweis UND Fristen sagen, dass bei "nie angemeldet" der Tag der Bestaetigung zaehlt',
      'wer sich noch nie angemeldet hat, zählt ab dem Tag, an dem die E-Mail-Adresse bestätigt wurde' in flat
      and 'Hast du dich nie angemeldet, zählt das Jahr ab dem Tag, an dem du deine E-Mail-Adresse bestätigt hast' in flat)

print(f"\n{sum(results)}/{len(results)} OK")
sys.exit(0 if all(results) else 1)
