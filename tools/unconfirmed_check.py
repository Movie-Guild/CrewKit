#!/usr/bin/env python3
"""Unbestaetigte Konten (6.11.2026, Entscheidung Gruender: "unbestaetigt nach 30 Tagen nochmal reminden und dann loeschen, wenn nach 7 Tagen keine
Aktion"). NUR LOKAL, kein Netz, keine echte Mail, sichert/stellt die DB wieder her.

Nachtjob core/maintenance.maintenance_unconfirmed_accounts:
  1. Zeitplan: vor Tag 30 nichts; ab Tag 30 EINE Erinnerungs-Mail mit frischem Link (7 Tage gueltig, alte Links ungueltig); 7 Tage danach anonymisiert
  2. Bestaetigt die Person den Link, bleibt das Konto
  3. Nie angefasst: bestaetigte Konten, Admins, schon anonymisierte, Konten ohne jedes Datum (Altbestand mit accepted_terms_at zaehlt)
  4. Mail-Probleme: kein Stempel bei Fehler, Wiederholung jede Nacht, ohne Mail erst 60 Tage nach Tag 30; war der Job lange aus: erst erinnern, dann loeschen
  5. Loeschung: ohne "Konto geloescht"-Mail, Adresse wieder frei, Tokens und Eltern-Zustimmung weg, offene Meldung blockiert,
     bestaetigtes Anbieter-Konto mit gleicher Adresse bleibt (und kann sich anmelden)
  6. Ein Fehler bei einem Konto stoppt die anderen nicht; der Schritt steht im Nachtjob
  7. Auch Konten, die sich frueher schon angemeldet haben (Entscheidung Gruender 6.11.: "bis auf Admins auch bisherige Konten, nochmal per Mail warnen"):
     Frist zaehlt ab der letzten Anmeldung, Mail mit eigenem Satz, Loeschung samt Anbieter-Zeile und Anzeigen, offene Meldung am Anbieter-Konto blockiert
Sichtbarkeit: unbestaetigte Konten fehlen in Crew-Liste, Suche, Nutzerliste und Einzelprofil (Admin sieht sie); Einladungs-Zaehler zaehlt sie nicht
Aufruf (im Ordner EquipMe/server/):  ./venv311/bin/python ../tools/unconfirmed_check.py
"""
import atexit
import inspect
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

from flask_jwt_extended import create_access_token  # noqa: E402

from app import app  # noqa: E402
from config import db, limiter  # noqa: E402
import core.mail as mail_mod  # noqa: E402
import core.maintenance as maint  # noqa: E402
from core.badges import guild_badges  # noqa: E402
from core.mail import create_verification_token, find_verification_token  # noqa: E402
from models import Equipment, EquipmentOwner, ParentalConsent, Report, User, VerificationToken  # noqa: E402
from routes.users import hmac_email  # noqa: E402

limiter.enabled = False
results = []
SENT = []          # (an, betreff, text) -- nichts geht wirklich raus (in .env.local steht ein echtes Mail-Passwort)
FAIL_FOR = set()   # Adressen, bei denen der Mailserver ablehnt
mail_mod.send_email = lambda to, subject, body: SENT.append((to, subject, body)) or (to not in FAIL_FOR)

PW, PW2 = 'Kamera leihen 2027 Ruhr', 'Wasser trinkt Lena 2028'
NOW = datetime.utcnow()
LENA = 6


def check(label, cond, detail=''):
    cond = bool(cond)
    results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {str(detail)[:300]}'))


def ago(days=0):
    return NOW - timedelta(days=days)


def client_for(kind=None, pid=None):
    c = app.test_client()
    if kind:
        with app.app_context():
            tok = create_access_token(identity={'id': pid, 'role': kind, 'is_super_admin': False},
                                      additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
        c.set_cookie('access_token_cookie', tok)
    return c


def make_user(label, created=None, terms=0, verified=False, admin=False, login_days=None, warned=None, birth=date(1990, 5, 5)):
    """created: Tage seit der Registrierung (None = kein Datum); terms: Tage seit der Zustimmung zu den Bedingungen (None = keine);
    warned: Tage seit der Erinnerung."""
    u = User(firstName='Unbest', lastName=f'Verbergtest{label}', email=f'unb-{label}@example.org', date_of_birth=birth, postal_code='40213',
             _password_hash=PW, accepted_terms_at=None if terms is None else ago(terms), accepted_disclaimer_at=NOW, is_over_18_confirmed=True,
             email_verified_at=NOW if verified else None, is_admin=admin, last_login_at=None if login_days is None else ago(login_days),
             deletion_warned_at=None if warned is None else ago(warned))
    db.session.add(u)
    db.session.flush()
    u.password_hash = u._password_hash
    u.created_at = None if created is None else ago(created)
    return u


def mails_to(label):
    return [m for m in SENT if m[0] == f'unb-{label}@example.org']


def run_job():
    with app.app_context():
        stats = maint.maintenance_unconfirmed_accounts(now=NOW)
        db.session.expire_all()
    return stats


def row(uid):
    return db.session.get(User, uid)


def link_token(mail):
    found = re.search(r'/verify-email/(\S+)', mail[2])
    return found.group(1) if found else None


# Altbestand der lokalen Datenbank (unbestaetigte Test-Konten) stoert die Zaehler -- fuer diese Reihe bestaetigen (die DB wird am Ende zurueckgesetzt)
with app.app_context():
    for old in User.query.filter(User.email_verified_at.is_(None)).all():
        old.email_verified_at = NOW
    db.session.commit()

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 1. Zeitplan: Tag 30 erinnern, 7 Tage spaeter loeschen ==')
with app.app_context():
    a = make_user('a', created=29.95)                     # fast 30 Tage: noch nichts
    b = make_user('b', created=30.04)                     # gerade 30 Tage: Erinnerung
    c = make_user('c', created=40, warned=8)              # Erinnerung vor 8 Tagen: faellig
    d = make_user('d', created=40, warned=6.95)           # Erinnerung vor knapp 7 Tagen: noch warten
    db.session.commit()
    ids = dict(a=a.id, b=b.id, c=c.id, d=d.id)
    old_b = create_verification_token(user_id=ids['b'], purpose='email_verify', target_value='unb-b@example.org')   # Link aus der Registrierung
    old_b_raw = old_b.raw_token
    c_token = create_verification_token(user_id=ids['c'], purpose='email_verify', target_value='unb-c@example.org')
    c_old_hash_id = c_token.id
    c_hash_before = hmac_email('unb-c@example.org')
SENT.clear()
stats = run_job()
with app.app_context():
    check('a (29,95 Tage): keine Mail, kein Stempel, Konto da', not mails_to('a') and row(ids['a']).deletion_warned_at is None and row(ids['a']).anonymized_at is None)
    mb = mails_to('b')
    check('b (30 Tage): genau eine Mail an die Adresse', len(mb) == 1, mb)
    check('… Betreff "Erinnerung", Anrede, Anmelde-Link mit Hinweis auf "Bestaetigungs-E-Mail erneut senden", "musst du nichts tun"', mb and 'Erinnerung' in mb[0][1]
          and 'Hallo Unbest' in mb[0][2] and '/login' in mb[0][2] and 'Bestätigungs-E-Mail erneut senden' in mb[0][2] and 'musst du nichts tun' in mb[0][2],
          mb[0][1:] if mb else None)
    check('… nennt die Frist: Datum in 7 Tagen', mb and (NOW + timedelta(days=7)).strftime('%d.%m.%Y') in mb[0][2], mb[0][2][:400] if mb else None)
    check('… und KEIN Satz fuer frueher Angemeldete (b hat sich nie angemeldet)', mb and 'schon einmal bei CrewKit angemeldet' not in mb[0][2], mb[0][2][:300] if mb else None)
    tok = link_token(mb[0]) if mb else None
    vt = find_verification_token(tok, 'email_verify') if tok else None
    check('… Link ist ein gueltiges, ungenutztes email_verify-Token', vt is not None and vt.used_at is None and vt.user_id == ids['b'], vt)
    left = (vt.expires_at - datetime.utcnow()) if vt else None
    check('… 7 Tage gueltig (genau so lange wie die Frist)', left is not None and timedelta(days=6.9) < left <= timedelta(days=7.01), left)
    check('… Stempel gesetzt, Konto da', row(ids['b']).deletion_warned_at is not None and row(ids['b']).anonymized_at is None)
    check('… der Link aus der Registrierung ist entwertet', find_verification_token(old_b_raw, 'email_verify').used_at is not None)
    check('c (Erinnerung vor 8 Tagen): anonymisiert', row(ids['c']).anonymized_at is not None and row(ids['c']).firstName == 'Gelöschter')
    check('d (Erinnerung vor 6,95 Tagen): noch da', row(ids['d']).anonymized_at is None and not mails_to('d'))
    check('Zaehler: 1 erinnert, 1 geloescht, nichts sonst', stats == {'reminded': 1, 'deleted': 1, 'blocked': 0, 'mail_failed': 0, 'undated': 0, 'failed': 0}, stats)

SENT.clear()
run_job()
with app.app_context():
    check('Zweiter Lauf am selben Tag: keine zweite Mail an b, d bleibt', not mails_to('b') and row(ids['b']).anonymized_at is None and row(ids['d']).anonymized_at is None)
    row(ids['d']).deletion_warned_at = ago(7.04)
    db.session.commit()
run_job()
with app.app_context():
    check('d (Erinnerung vor 7 Tagen und 1 Stunde): jetzt anonymisiert', row(ids['d']).anonymized_at is not None)

print('  -- Bestaetigung ueber den Link in der Erinnerung --')
client = app.test_client()
r = client.get(f'/verify-email/{old_b_raw}')
check('Alter Link (aus der Registrierung): 400 "bereits verwendet"', r.status_code == 400 and 'bereits verwendet' in (r.json or {}).get('error', ''), (r.status_code, r.json))
r = client.get(f'/verify-email/{tok}')
with app.app_context():
    check('Link aus der Erinnerung: 200, Adresse bestaetigt', r.status_code == 200 and row(ids['b']).email_verified_at is not None, (r.status_code, r.json))
    check('… und KEIN Cookie (Bestaetigen meldet nicht an)', not any(h.startswith('access_token_cookie=') for h in r.headers.getlist('Set-Cookie')))
    row(ids['b']).deletion_warned_at = ago(30)   # selbst eine uralte Erinnerung loescht ein bestaetigtes Konto nicht
    db.session.commit()
SENT.clear()
run_job()
with app.app_context():
    check('b nach Bestaetigung (Erinnerung vor 30 Tagen): bleibt, keine Mail', row(ids['b']).anonymized_at is None and not mails_to('b'))

print('  -- Loeschung: Folgen --')
with app.app_context():
    check('c: Name/Adresse ersetzt, Adresse nicht mehr die alte', row(ids['c']).email == f"deleted-user-{ids['c']}@deleted.example.org"
          and row(ids['c']).email_hash != c_hash_before)
    check('c: keine Tokens mehr', VerificationToken.query.filter_by(user_id=ids['c']).count() == 0)
    check('Keine "Konto geloescht"-Mail an c oder sonst jemanden (die Adresse hat nie bestaetigt, dass sie dazugehoert)',
          not any('endgültig gelöscht' in m[1] for m in SENT) and not mails_to('c'), [m[:2] for m in SENT])
r = client.post('/login', json={'email': 'unb-c@example.org', 'password': PW})
check('c: Anmeldung mit den alten Daten -> 401 (nicht 403 "bitte bestaetigen"): das Konto gibt es nicht mehr', r.status_code == 401, (r.status_code, r.json))
body = {'firstName': 'Neu', 'lastName': 'Anfang', 'email': 'unb-c@example.org', 'password': PW, 'postal_code': '40213', 'usage_purposes': '',
        'accepted_terms': True, 'accepted_disclaimer': True, 'has_liability_insurance': False, 'is_over_18_confirmed': True, 'website': '',
        'date_of_birth': '1990-01-01'}
SENT.clear()
r = client.post('/users', json=body)
with app.app_context():
    again = User.query.filter_by(email_hash=hmac_email('unb-c@example.org')).first()
    check('Adresse wieder frei: neue Registrierung 201, neues Konto (andere Nummer), unbestaetigt', r.status_code == 201 and again is not None and again.id != ids['c']
          and again.anonymized_at is None and again.email_verified_at is None, (r.status_code, r.json))
    check('… mit neuer Bestaetigungs-Mail', any(m[0] == 'unb-c@example.org' and '/verify-email/' in m[2] for m in SENT), [m[:2] for m in SENT])

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 2. Nie angefasst ==')
with app.app_context():
    ok = make_user('ok', created=100, verified=True, warned=50)
    adm = make_user('adm', created=100, admin=True)
    log = make_user('log', created=100, login_days=5)
    gone = make_user('gone', created=100)
    gone.anonymized_at = NOW
    und = make_user('und', created=None, terms=None)
    leg = make_user('leg', created=None, terms=45)        # Altbestand vor 2026-10-05: kein created_at, aber Zustimmung vor 45 Tagen
    young = make_user('young', created=3)
    db.session.commit()
    ids2 = dict(ok=ok.id, adm=adm.id, log=log.id, gone=gone.id, und=und.id, leg=leg.id, young=young.id)
SENT.clear()
stats = run_job()
with app.app_context():
    check('Bestaetigtes Konto (100 Tage, alte Erinnerung): nichts', not mails_to('ok') and row(ids2['ok']).anonymized_at is None)
    check('Admin ohne Bestaetigung (Bootstrap-Konto): nichts, nicht geloescht', not mails_to('adm') and row(ids2['adm']).anonymized_at is None and row(ids2['adm']).is_admin)
    check('Konto mit Anmeldung vor 5 Tagen (unbestaetigt, Registrierung vor 100 Tagen): noch nichts -- die Frist zaehlt ab der Anmeldung (Abschnitt 7)', not mails_to('log')
          and row(ids2['log']).anonymized_at is None and row(ids2['log']).deletion_warned_at is None)
    check('Schon anonymisiertes Konto: keine Mail', not mails_to('gone'))
    check('Ohne Registrierungsdatum und ohne Zustimmung: nichts, gezaehlt als "undated"', not mails_to('und') and row(ids2['und']).anonymized_at is None and stats['undated'] == 1, stats)
    check('Altbestand ohne created_at, Zustimmung vor 45 Tagen: erinnert', len(mails_to('leg')) == 1 and row(ids2['leg']).deletion_warned_at is not None)
    check('Konto von vor 3 Tagen: nichts', not mails_to('young') and row(ids2['young']).deletion_warned_at is None)
    check('Zaehler', stats['reminded'] == 1 and stats['deleted'] == 0 and stats['failed'] == 0, stats)

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 3. Mail-Probleme ==')
with app.app_context():
    m1 = make_user('m1', created=31)
    m2 = make_user('m2', created=89)
    m3 = make_user('m3', created=91)
    m4 = make_user('m4', created=100)                    # Nachtjob war lange aus: nie erinnert
    db.session.commit()
    ids3 = dict(m1=m1.id, m2=m2.id, m3=m3.id, m4=m4.id)
FAIL_FOR.update({'unb-m1@example.org', 'unb-m2@example.org', 'unb-m3@example.org'})
SENT.clear()
stats = run_job()
with app.app_context():
    check('m1 (31 Tage), Mailserver lehnt ab: kein Stempel, nicht geloescht, ein Versuch', row(ids3['m1']).deletion_warned_at is None and row(ids3['m1']).anonymized_at is None
          and len(mails_to('m1')) == 1)
    check('m2 (89 Tage), Mailserver lehnt ab: noch da', row(ids3['m2']).anonymized_at is None)
    check('m3 (91 Tage = 60 Tage nach Tag 30), Mail kam nie an: trotzdem anonymisiert (nach einem Versuch)', row(ids3['m3']).anonymized_at is not None and len(mails_to('m3')) == 1)
    check('m4 (100 Tage, nie erinnert, Mail geht): ERST erinnert, heute NICHT geloescht', len(mails_to('m4')) == 1 and row(ids3['m4']).anonymized_at is None
          and row(ids3['m4']).deletion_warned_at is not None)
    check('Zaehler: 1 erinnert (m4), 2 Mail-Fehler (m1, m2), 1 geloescht (m3)', stats['reminded'] == 1 and stats['mail_failed'] == 2 and stats['deleted'] == 1, stats)
SENT.clear()
run_job()
with app.app_context():
    check('Naechste Nacht: m1 wird erneut versucht (eine Anfrage), m4 bekommt keine zweite Mail', len(mails_to('m1')) == 1 and not mails_to('m4'))
FAIL_FOR.clear()
SENT.clear()
run_job()
with app.app_context():
    check('Mailserver wieder da: m1 und m2 werden erinnert (Stempel gesetzt)', row(ids3['m1']).deletion_warned_at is not None and row(ids3['m2']).deletion_warned_at is not None
          and len(mails_to('m1')) == 1 and len(mails_to('m2')) == 1)
    row(ids3['m4']).deletion_warned_at = ago(8)
    db.session.commit()
run_job()
with app.app_context():
    check('m4: 8 Tage nach der (verspaeteten) Erinnerung -> anonymisiert', row(ids3['m4']).anonymized_at is not None)

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 4. Loeschung: Blocker, Eltern-Zustimmung, fremde Registrierung, Fehler bei einem Konto ==')
with app.app_context():
    rep = make_user('rep', created=40, warned=8)
    kid = make_user('kid', created=40, warned=8, birth=date.today().replace(year=date.today().year - 15))
    stranger = make_user('strg', created=40, warned=8)
    owner = EquipmentOwner(firstName='Echt', lastName='Anbieter', email='unb-strg@example.org', postal_code='40213', _password_hash='x' * 20,
                           accepted_terms_at=NOW, email_verified_at=NOW, last_login_at=ago(3))
    db.session.add(owner)
    db.session.flush()
    owner.password_hash = PW2
    db.session.flush()
    report = Report(reporter_id=LENA, reporter_type='user', report_type='person', reported_user_id=rep.id, category='spam', description='Test', status='pending')
    db.session.add(report)
    db.session.add(ParentalConsent(user_id=kid.id, parent_email='eltern@example.org', token_hash='k' * 64, scope='account', status='pending'))
    db.session.commit()
    ids4 = dict(rep=rep.id, kid=kid.id, strg=stranger.id, owner=owner.id, report=report.id)
SENT.clear()
stats = run_job()
with app.app_context():
    check('rep (offene Meldung gegen das Konto): NICHT geloescht, gezaehlt als blockiert', row(ids4['rep']).anonymized_at is None and stats['blocked'] == 1, stats)
    check('kid (Minderjaehrige, Eltern-Anfrage offen): anonymisiert, Anfrage weg', row(ids4['kid']).anonymized_at is not None
          and ParentalConsent.query.filter_by(user_id=ids4['kid']).count() == 0)
    check('Fremde Registrierung mit der Adresse eines bestaetigten Anbieters: Nutzerkonto anonymisiert', row(ids4['strg']).anonymized_at is not None)
    own = db.session.get(EquipmentOwner, ids4['owner'])
    check('… das bestaetigte Anbieter-Konto bleibt unberuehrt (nicht anonymisiert, Adresse und Name da)', own.anonymized_at is None and own.email == 'unb-strg@example.org'
          and own.firstName == 'Echt')
    report = db.session.get(Report, ids4['report'])
    report.status = 'resolved'
    db.session.commit()
r = client.post('/login', json={'email': 'unb-strg@example.org', 'password': PW2})
check('… und kann sich anmelden (200)', r.status_code == 200, (r.status_code, r.json))
run_job()
with app.app_context():
    check('rep: Meldung abgeschlossen -> naechste Nacht anonymisiert', row(ids4['rep']).anonymized_at is not None)

print('  -- Fehler bei einem Konto --')
with app.app_context():
    bad = make_user('bad', created=31)
    good = make_user('good', created=31)
    db.session.commit()
    ids5 = dict(bad=bad.id, good=good.id)
real_reminder = mail_mod.send_unconfirmed_reminder_email


def flaky(email, first_name, token, delete_on, **kwargs):
    if email == 'unb-bad@example.org':
        raise RuntimeError('kaputtes Konto')
    return real_reminder(email, first_name, token, delete_on, **kwargs)


mail_mod.send_unconfirmed_reminder_email = flaky
SENT.clear()
stats = run_job()
mail_mod.send_unconfirmed_reminder_email = real_reminder
with app.app_context():
    check('Ein Konto wirft einen Fehler: gezaehlt als "failed", das andere wird trotzdem erinnert', stats['failed'] == 1 and len(mails_to('good')) == 1
          and row(ids5['good']).deletion_warned_at is not None and row(ids5['bad']).deletion_warned_at is None, stats)
    check('… und das kaputte Konto bleibt unveraendert', row(ids5['bad']).anonymized_at is None)

check('Der Schritt steht im Nachtjob (run_all_maintenance)', 'maintenance_unconfirmed_accounts' in inspect.getsource(maint.run_all_maintenance))
with app.app_context():
    plain = maint.maintenance_unconfirmed_accounts()
check('Aufruf ohne Zeitangabe geht (Nachtjob-Weg) und liefert Zaehler', isinstance(plain, dict) and set(plain) >= {'reminded', 'deleted', 'failed'}, plain)
check('Fristen: 30 Tage, 7 Tage, 60 Tage ohne Mail', (maint.UNCONFIRMED_REMIND_DAYS, maint.UNCONFIRMED_DELETE_AFTER_REMINDER_DAYS, maint.UNCONFIRMED_DELETE_WITHOUT_REMINDER_DAYS) == (30, 7, 60))

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 5. Sichtbarkeit: unbestaetigte Konten gibt es fuer andere nicht ==')
with app.app_context():
    vis = make_user('vis', created=5)
    db.session.commit()
    vis_id = vis.id
    admin_id = User.query.filter_by(is_admin=True).first().id
lena, guest, admin = client_for('user', LENA), app.test_client(), client_for('admin', admin_id)


def found_in(response):
    return 'Verbergtestvis' in response.get_data(as_text=True)


r = lena.get('/people?q=Verbergtestvis')
check('Crew-Liste (GET /people?q=): nicht dabei', r.status_code == 200 and (r.json or {}).get('total') == 0 and not found_in(r), (r.status_code, (r.json or {}).get('total')))
r = lena.get('/people/search?q=Verbergtestvis')
check('Team-Suche (GET /people/search): nicht findbar', r.status_code == 200 and r.json == [], (r.status_code, r.json))
r = lena.get('/users?per_page=300')
check('Nutzerliste (GET /users): nicht dabei', r.status_code == 200 and not found_in(r), r.status_code)
r = lena.get(f'/user/{vis_id}')
check('Einzelprofil als Mitglied: 404 "Person nicht gefunden" (nicht nur eine falsche Adresse)', r.status_code == 404 and (r.json or {}).get('error') == 'Person nicht gefunden', (r.status_code, r.json))
r = guest.get(f'/user/{vis_id}')
check('Einzelprofil als Gast: 404 "Person nicht gefunden"', r.status_code == 404 and (r.json or {}).get('error') == 'Person nicht gefunden', (r.status_code, r.json))
r = admin.get(f'/user/{vis_id}')
check('Einzelprofil als Admin: 200 (die Moderation sieht das Konto)', r.status_code == 200 and found_in(r), r.status_code)
with app.app_context():
    row(vis_id).email_verified_at = NOW
    db.session.commit()
r = lena.get('/people?q=Verbergtestvis')
check('Nach der Bestaetigung: in der Crew-Liste', (r.json or {}).get('total') == 1, (r.status_code, r.json if r.status_code != 200 else (r.json or {}).get('total')))
r = lena.get('/people/search?q=Verbergtestvis')
check('… in der Team-Suche', r.status_code == 200 and len(r.json or []) == 1, r.json)
check('… als Einzelprofil (200)', lena.get(f'/user/{vis_id}').status_code == 200)

print('  -- Einladungs-Zaehler --')
with app.app_context():
    before = lena.get('/my/referral').json['count']
    inv = [make_user(f'inv{i}', created=2) for i in range(3)]
    for u in inv:
        u.referred_by = LENA
    db.session.commit()
    inv_ids = [u.id for u in inv]
    special = [s['key'] for s in guild_badges({('user', LENA)})['special']]
after = lena.get('/my/referral').json['count']
check('3 Eingeladene ohne bestaetigte Adresse: Zaehler unveraendert', after == before, (before, after))
with app.app_context():
    check('… und kein Abzeichen "Botschafter:in" daraus', 'botschafter' not in special, special)
    for i in inv_ids:
        row(i).email_verified_at = NOW
    db.session.commit()
    special = [s['key'] for s in guild_badges({('user', LENA)})['special']]
check('Nach der Bestaetigung zaehlen sie (+3)', lena.get('/my/referral').json['count'] == before + 3)
check('… und das Abzeichen "Botschafter:in" kommt (ab 3)', 'botschafter' in special, special)

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 6. Text: Datenschutz-Seite nennt die Fristen ==')
text = open('../client/src/ExtraPageComponents/Datenschutz.jsx', encoding='utf-8').read()
marker = 'Konten ohne bestätigte E-Mail-Adresse:</strong>'
block = ' '.join(text.split(marker, 1)[1].split('</li>', 1)[0].split()) if marker in text else ''   # nur DIESER Punkt, nicht irgendeine "30 Tage" in der Datei
check('Datenschutz: eigener Punkt "Konten ohne bestaetigte E-Mail-Adresse"', bool(block))
check('… nennt die Fristen aus dem Code (30 Tage bis zur Erinnerung, 7 Tage bis zur Loeschung) und den neuen Link',
      f'{maint.UNCONFIRMED_REMIND_DAYS} Tage nach der Registrierung' in block and f'innerhalb von {maint.UNCONFIRMED_DELETE_AFTER_REMINDER_DAYS} Tagen' in block
      and 'Erinnerung' in block and 'neuen Link' in block and 'löschen wir das Konto' in block, block[:300])
check('… sagt, dass man sich ohne Bestaetigung nicht anmelden kann und andere das Konto nicht sehen', 'nicht anmelden' in block and 'andere sehen dein Konto nicht' in block)
check('… nennt auch Konten mit frueherer Anmeldung (30 Tage nach der letzten Anmeldung) und die Anbieter-Zeile samt Anzeigen', 'früher schon einmal angemeldet' in block
      and 'nach deiner letzten Anmeldung' in block and 'Anbieter-Konto derselben Person samt Anzeigen' in block, block[:400])

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 7. Konten, die sich frueher schon angemeldet haben (bis auf Admins, nochmal per Mail warnen) ==')
with app.app_context():
    for old in User.query.filter(User.email_verified_at.is_(None), User.anonymized_at.is_(None)).all():
        old.email_verified_at = NOW   # Reste aus den Abschnitten davor stoeren die Zaehler
    db.session.commit()
    la = make_user('la', created=200, login_days=29.95)                  # Anmeldung vor fast 30 Tagen (Registrierung vor 200): noch nichts
    lb = make_user('lb', created=200, login_days=30.04)                  # Anmeldung vor 30 Tagen: Erinnerung
    lc = make_user('lc', created=200, login_days=40, warned=8)           # Erinnerung vor 8 Tagen: faellig
    ld = make_user('ld', created=200, login_days=40, warned=6.95)        # Erinnerung vor knapp 7 Tagen: warten
    le = make_user('le', created=None, terms=None, login_days=45)        # kein Registrierungsdatum, aber eine Anmeldung: zaehlt ab dieser
    lf = make_user('lf', created=300, login_days=100, warned=150)        # Warnung VOR der letzten Anmeldung: veraltet -> neu erinnern, nicht loeschen
    ladm = make_user('ladm', created=200, login_days=40, admin=True)     # Admin: nie
    lok = make_user('lok', created=200, login_days=40, verified=True)    # bestaetigt: nie
    db.session.commit()
    idsL = dict(la=la.id, lb=lb.id, lc=lc.id, ld=ld.id, le=le.id, lf=lf.id, ladm=ladm.id, lok=lok.id)
SENT.clear()
stats = run_job()
with app.app_context():
    check('la (Anmeldung vor 29,95 Tagen): keine Mail, kein Stempel, Konto da', not mails_to('la') and row(idsL['la']).deletion_warned_at is None and row(idsL['la']).anonymized_at is None)
    ml = mails_to('lb')
    check('lb (Anmeldung vor 30 Tagen, Registrierung vor 200): genau eine Mail, Stempel, Konto da', len(ml) == 1 and row(idsL['lb']).deletion_warned_at is not None
          and row(idsL['lb']).anonymized_at is None, ml)
    check('… die Mail sagt, dass er/sie sich schon einmal angemeldet hat und die Adresse seit kurzem bestaetigt sein muss', ml and 'schon einmal bei CrewKit angemeldet' in ml[0][2]
          and 'bestätigter E-Mail-Adresse' in ml[0][2], ml[0][2][:500] if ml else None)
    check('… und sonst dieselbe Mail: Link (7 Tage), Frist-Datum, "musst du nichts tun", Hinweis auf Anbieter-Konto und Anzeigen', ml and '/verify-email/' in ml[0][2]
          and (NOW + timedelta(days=7)).strftime('%d.%m.%Y') in ml[0][2] and 'musst du nichts tun' in ml[0][2] and 'auch ein Anbieter-Konto mit Anzeigen' in ml[0][2])
    vtl = find_verification_token(link_token(ml[0]), 'email_verify') if ml else None
    check('… Link: gueltiges, ungenutztes email_verify-Token dieses Kontos', vtl is not None and vtl.used_at is None and vtl.user_id == idsL['lb'], vtl)
    check('lc (Erinnerung vor 8 Tagen): anonymisiert', row(idsL['lc']).anonymized_at is not None)
    check('ld (Erinnerung vor 6,95 Tagen): noch da', row(idsL['ld']).anonymized_at is None and not mails_to('ld'))
    check('le (kein Registrierungsdatum, Anmeldung vor 45 Tagen): erinnert (nicht "undated")', len(mails_to('le')) == 1 and row(idsL['le']).deletion_warned_at is not None)
    check('lf (alte Warnung vor der letzten Anmeldung): erinnert, NICHT geloescht', len(mails_to('lf')) == 1 and row(idsL['lf']).anonymized_at is None
          and row(idsL['lf']).deletion_warned_at is not None and row(idsL['lf']).deletion_warned_at > row(idsL['lf']).last_login_at)
    check('Admin mit Anmeldung ohne Bestaetigung: nichts', not mails_to('ladm') and row(idsL['ladm']).anonymized_at is None and row(idsL['ladm']).deletion_warned_at is None)
    check('Bestaetigtes Konto mit Anmeldung: nichts', not mails_to('lok') and row(idsL['lok']).anonymized_at is None)
    check('Zaehler: 3 erinnert (lb, le, lf), 1 geloescht (lc), nichts sonst', stats == {'reminded': 3, 'deleted': 1, 'blocked': 0, 'mail_failed': 0, 'undated': 0, 'failed': 0}, stats)
SENT.clear()
run_job()
with app.app_context():
    check('Zweiter Lauf am selben Tag: keine zweite Mail, nichts weiter geloescht', not SENT and row(idsL['lb']).anonymized_at is None and row(idsL['ld']).anonymized_at is None)
    row(idsL['lb']).deletion_warned_at = ago(7.04)
    db.session.commit()
run_job()
with app.app_context():
    check('lb: 7 Tage und 1 Stunde nach der Erinnerung ohne Bestaetigung -> anonymisiert', row(idsL['lb']).anonymized_at is not None)

print('  -- Loeschung: auch die Anbieter-Zeile derselben Person samt Anzeigen --')
with app.app_context():
    lg = make_user('lg', created=200, login_days=40, warned=8)           # mit Anbieter-Zeile (Shadow-Owner ohne eigene Bestaetigung) und aktiver Anzeige
    lh = make_user('lh', created=200, login_days=40, warned=8)           # fremde Registrierung: bestaetigtes Anbieter-Konto mit derselben Adresse
    li = make_user('li', created=200, login_days=40, warned=8)           # Anbieter-Zeile mit offener Meldung -> blockiert die ganze Person
    shadow_g = EquipmentOwner(firstName='Feld', lastName='Shadowg', email='unb-lg@example.org', postal_code='40213', _password_hash='x' * 20,
                              accepted_terms_at=NOW, last_login_at=ago(40))
    real_h = EquipmentOwner(firstName='Echt', lastName='Anbieterh', email='unb-lh@example.org', postal_code='40213', _password_hash='x' * 20,
                            accepted_terms_at=NOW, email_verified_at=NOW, last_login_at=ago(3))
    shadow_i = EquipmentOwner(firstName='Feld', lastName='Shadowi', email='unb-li@example.org', postal_code='40213', _password_hash='x' * 20,
                              accepted_terms_at=NOW, last_login_at=ago(40))
    db.session.add_all([shadow_g, real_h, shadow_i])
    db.session.flush()
    for acc in (shadow_g, real_h, shadow_i):
        acc.password_hash = PW2
    listing_g = Equipment(name='Feldtest-Stativ', type='Stativ', listing_type='equipment', state='NRW', city='Köln', postal_code='50667',
                          owner_id=shadow_g.id, is_active=True, listed_at=NOW)
    db.session.add(listing_g)
    report_i = Report(reporter_id=LENA, reporter_type='user', report_type='person', reported_owner_id=shadow_i.id, category='spam', description='Test', status='pending')
    db.session.add(report_i)
    db.session.commit()
    idsM = dict(lg=lg.id, lh=lh.id, li=li.id, shadow_g=shadow_g.id, real_h=real_h.id, shadow_i=shadow_i.id, listing_g=listing_g.id, report_i=report_i.id)
SENT.clear()
stats = run_job()
with app.app_context():
    check('lg: Nutzerkonto anonymisiert', row(idsM['lg']).anonymized_at is not None)
    sg = db.session.get(EquipmentOwner, idsM['shadow_g'])
    check('lg: auch die Anbieter-Zeile derselben Person anonymisiert (Name, Adresse weg)', sg.anonymized_at is not None and sg.email == f"deleted-owner-{sg.id}@deleted.example.org"
          and sg.firstName == 'Gelöschter')
    check('lg: die aktive Anzeige ist aus dem Katalog', db.session.get(Equipment, idsM['listing_g']).is_active is False)
    check('Keine "Konto geloescht"-Mail an lg oder sonst jemanden', not any('endgültig gelöscht' in m[1] for m in SENT), [m[:2] for m in SENT])
    check('lh (fremde Registrierung): Nutzerkonto anonymisiert, das bestaetigte Anbieter-Konto mit gleicher Adresse bleibt unberuehrt',
          row(idsM['lh']).anonymized_at is not None and db.session.get(EquipmentOwner, idsM['real_h']).anonymized_at is None
          and db.session.get(EquipmentOwner, idsM['real_h']).email == 'unb-lh@example.org')
    check('li (offene Meldung gegen die Anbieter-Zeile): weder Nutzerkonto noch Anbieter-Zeile geloescht, gezaehlt als blockiert',
          row(idsM['li']).anonymized_at is None and db.session.get(EquipmentOwner, idsM['shadow_i']).anonymized_at is None and stats['blocked'] == 1, stats)
    db.session.get(Report, idsM['report_i']).status = 'resolved'
    db.session.commit()
run_job()
with app.app_context():
    check('li: Meldung abgeschlossen -> naechste Nacht beides anonymisiert', row(idsM['li']).anonymized_at is not None
          and db.session.get(EquipmentOwner, idsM['shadow_i']).anonymized_at is not None)

print(f"\n{sum(results)}/{len(results)} OK")
sys.exit(0 if all(results) else 1)
