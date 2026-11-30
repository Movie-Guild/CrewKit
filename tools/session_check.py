#!/usr/bin/env python3
"""Sitzungen und Passwort-Wechsel pruefen (2026-10-21, GESAMTPRUEFUNG.md B1: F8, F9).

- Passwort aendern setzt das Passwort auf Nutzerkonto UND Shadow-Owner; das alte Passwort gilt nirgends mehr
  (vorher: Login fiel auf das Anbieter-Konto mit dem alten Passwort zurueck -- ohne Zwei-Faktor).
- Passwort aendern / zuruecksetzen / "Auf allen anderen Geraeten abmelden" beendet andere Sitzungen; die eigene bleibt.
- Zwei-Faktor einschalten beendet andere Sitzungen; Super-Admin-Zuruecksetzen beendet alle.

NUR LOKAL. Sichert die Datenbank vorher und stellt sie am Ende wieder her.
Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/session_check.py
"""
import os
import sqlite3
import sys
import tempfile
import time
sys.path.insert(0, '.')
if os.environ.get('FLASK_ENV') == 'production' or not os.path.exists('instance/app.db'):
    sys.exit('Nur lokal im Ordner EquipMe/server/ ausfuehren.')
_backup_path = os.path.join(tempfile.mkdtemp(), 'app_backup.db')
with sqlite3.connect('instance/app.db') as _src, sqlite3.connect(_backup_path) as _bak:
    _src.backup(_bak)


def _restore():
    with sqlite3.connect(_backup_path) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)
    print('Lokale Datenbank wieder auf den Stand vor dem Test zurueckgesetzt.')


import atexit  # noqa: E402
atexit.register(_restore)   # auch nach einem Absturz mitten im Test (2026-10-21)
from datetime import datetime
from app import app, db
from config import limiter
from core import two_factor as tf
from flask_jwt_extended import get_csrf_token
from models import AccountTotp, EquipmentOwner, User, VerificationToken

limiter.enabled = False
results = []
def check(label, cond, detail=''):
    cond = bool(cond); results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {detail}'))

PW = 'Startpasswort fuer den Sitzungstest'
NEW = 'Lila Wolken ueber dem Filmset'
NEWER = 'Gruene Scheinwerfer im Nebel'
with app.app_context():
    anna = User.query.get(2)
    shadow = EquipmentOwner.query.filter_by(email_hash=anna.email_hash).first()
    anna.password_hash = PW; anna.email_verified_at = anna.email_verified_at or datetime.utcnow()
    anna.sessions_valid_after = None
    if shadow:
        shadow._password_hash = anna._password_hash; shadow.email_verified_at = anna.email_verified_at
        shadow.sessions_valid_after = None
    AccountTotp.query.filter_by(account_type='user', account_id=2).delete()
    db.session.commit()
    mail, shadow_id = anna.email, shadow.id if shadow else None
check('Anna hat ein Anbieter-Konto mit gleicher E-Mail (Shadow-Owner)', shadow_id is not None)

def login(pw):
    c = app.test_client()
    r = c.post('/login', json={'email': mail, 'password': pw})
    return c, r

def client_as_lena():
    from flask_jwt_extended import create_access_token
    c = app.test_client()
    with app.app_context():
        c.set_cookie('access_token_cookie', create_access_token(identity={'id': 6, 'role': 'user', 'is_super_admin': False},
                     additional_claims={'session_start': time.time(), 'mfa': False}))
    return c


def headers(c):
    with app.app_context():
        return {'X-CSRF-TOKEN': get_csrf_token(c.get_cookie('access_token_cookie').value)}

print('\n== Passwort aendern ==')
a, r = login(PW)
b, _ = login(PW)          # zweites Geraet
check('Login Geraet A und B', r.status_code == 200 and b.get('/check_session').status_code == 200)
time.sleep(0.01)
r = a.post('/user/2/change_password', json={'old_password': PW, 'new_password': NEW}, headers=headers(a))
check('Passwort aendern -> 200 + Hinweis', r.status_code == 200 and 'abgemeldet' in r.json.get('message', ''), r.json)
check('Geraet A bleibt angemeldet (neues Cookie)', a.get('/check_session').status_code == 200)
check('… und kann weiter schreiben (CSRF passt zum neuen Cookie)',
      a.patch('/user/2', json={'bio': 'Sitzungstest'}, headers=headers(a)).status_code == 202)
r = b.get('/check_session')
check('Geraet B ist abgemeldet (401 + relogin)', r.status_code == 401 and r.json.get('relogin'), (r.status_code, r.json))
check('… auch bei anderen Anfragen', b.get('/my/notifications').status_code == 401)
_, r = login(PW)
check('Altes Passwort: kein Login (auch nicht ueber das Anbieter-Konto)', r.status_code == 401, (r.status_code, r.json))
_, r = login(NEW)
check('Neues Passwort: Login als Nutzer:in', r.status_code == 200 and r.json.get('role') == 'user', r.json)
with app.app_context():
    sh = EquipmentOwner.query.get(shadow_id)
    check('Anbieter-Konto hat das neue Passwort', sh.authenticate(NEW) and not sh.authenticate(PW))
    check('sessions_valid_after nicht in fremden Antworten', 'sessions_valid_after' not in (app.test_client().get('/user/2').json or {}))

print('\n== Passwort aendern: Grenze je Konto (28.11.2026) ==')
limiter.enabled = True
limiter.reset()
c, _ = login(NEW)
codes = [c.post('/user/2/change_password', json={'old_password': 'falsch-falsch-falsch-1', 'new_password': NEW + 'x'}, headers=headers(c)).status_code
         for _ in range(11)]
check('10 Fehlversuche je Stunde, der 11. -> 429', codes[:10] == [401] * 10 and codes[10] == 429, codes)
limiter.reset()
limiter.enabled = False

print('\n== Login nur ueber das Nutzerkonto ==')
with app.app_context():
    EquipmentOwner.query.get(shadow_id).password_hash = 'Ein ganz anderes Anbieter Passwort'
    db.session.commit()
_, r = login('Ein ganz anderes Anbieter Passwort')
check('Abweichendes Anbieter-Passwort (Altbestand) -> kein Login', r.status_code == 401, (r.status_code, r.json))
_, r = login(NEW)
check('Nutzer-Passwort -> Login', r.status_code == 200)
with app.app_context():
    User.query.get(2).email_verified_at = None
    db.session.commit()
_, r = login('Ein ganz anderes Anbieter Passwort')
check('Nutzerkonto unbestaetigt (fremde Registrierung?) -> Anbieter-Konto meldet sich weiter an', r.status_code == 200 and r.json.get('role') == 'owner', (r.status_code, r.json))
with app.app_context():
    User.query.get(2).email_verified_at = datetime.utcnow()
    EquipmentOwner.query.get(shadow_id)._password_hash = User.query.get(2)._password_hash
    db.session.commit()
_, r = app.test_client().post('/login', json={'email': 'gibt-es-nicht@example.org', 'password': 'x'}), None
check('Unbekannte Adresse -> gleiche Meldung', app.test_client().post('/login', json={'email': 'gibt-es-nicht@example.org', 'password': 'x'}).json.get('error') == 'E-Mail oder Passwort falsch.')

print('\n== Auf allen anderen Geraeten abmelden ==')
a, _ = login(NEW)
b, _ = login(NEW)
time.sleep(0.01)
r = a.post('/logout/others', headers=headers(a))
check('Abmelden -> 200', r.status_code == 200, r.json)
check('A bleibt, B ist draussen', a.get('/check_session').status_code == 200 and b.get('/check_session').status_code == 401)
check('Ohne Login -> 401', app.test_client().post('/logout/others').status_code == 401)

print('\n== Passwort vergessen ==')
a, _ = login(NEW)
with app.app_context():
    from core.mail import hash_link_token   # DB speichert den Hash (F188)
    vt = VerificationToken(token=hash_link_token('sitzungstest-token-123456789'), purpose='password_reset', user_id=2, target_value=mail,
                           expires_at=datetime.utcnow().replace(year=datetime.utcnow().year + 1))
    db.session.add(vt); db.session.commit()
time.sleep(0.01)
r = app.test_client().post('/reset-password/sitzungstest-token-123456789', json={'new_password': NEWER})
check('Zuruecksetzen -> 200', r.status_code == 200, r.json)
check('Alle Sitzungen beendet', a.get('/check_session').status_code == 401)
_, r = login(NEWER)
check('Neues Passwort gilt', r.status_code == 200)

print('\n== Zwei-Faktor einschalten ==')
a, _ = login(NEWER)
b, _ = login(NEWER)
sec = a.post('/account/2fa/setup', json={}, headers=headers(a)).json['secret']
time.sleep(0.01)
r = a.post('/account/2fa/activate', json={'code': tf.code_at(sec, time.time())}, headers=headers(a))
check('Einschalten -> 200', r.status_code == 200, r.json)
check('A bleibt, B ist draussen', a.get('/check_session').status_code == 200 and b.get('/check_session').status_code == 401)

print('\n== Profil gilt fuer beide Konten (F26) ==')
with app.app_context():
    AccountTotp.query.filter_by(account_type='user', account_id=2).delete()   # Login ohne Code-Schritt
    db.session.commit()
a, _ = login(NEWER)
r = a.patch('/user/2', json={'firstName': 'Annika', 'phone': '+49 170 SYNCTEST', 'phone_visibility': 'private'}, headers=headers(a))
check('Profil speichern -> 202', r.status_code == 202, r.status_code)
with app.app_context():
    sh = EquipmentOwner.query.get(shadow_id)
    check('Anbieter-Konto: Name, Telefon, Sichtbarkeit mitgezogen', (sh.firstName, sh.phone, sh.phone_visibility) == ('Annika', '+49 170 SYNCTEST', 'private'),
          (sh.firstName, sh.phone_visibility))
r = a.patch('/user/2/vacation', json={'on_vacation': True}, headers=headers(a))
with app.app_context():
    check('Urlaubsmodus wirkt aufs Anbieter-Konto (Anzeigen)', r.status_code == 200 and EquipmentOwner.query.get(shadow_id).on_vacation is True)
a.patch('/user/2/vacation', json={'on_vacation': False}, headers=headers(a))
with app.app_context():
    from models import Equipment as _EqS
    eqs = _EqS.query.filter_by(owner_id=shadow_id).first()
if eqs:
    body = client_as_lena().get(f'/equipment/{eqs.id}').get_data(as_text=True)
    check('Telefon "versteckt" auch bei der Anzeige nicht sichtbar', 'SYNCTEST' not in body)

print('\n== Konto loeschen = ganze Person (Nutzerkonto + Anbieter-Konto) ==')
from models import Equipment, RentalAgreement
with app.app_context():
    own = [a.id for a in RentalAgreement.query.filter_by(owner_id=shadow_id).all()]
    rent = [a.id for a in RentalAgreement.query.filter_by(user_id=2).all()]
    for a in RentalAgreement.query.filter(RentalAgreement.id.in_(rent)).all():
        a.agreement_status = 'completed'
    for a in RentalAgreement.query.filter(RentalAgreement.id.in_(own)).all():
        a.agreement_status = 'cancelled'
    # Eigene offene Anfrage an das Anbieter-Konto anlegen (nicht von vorhandenen Daten abhaengen)
    _ag = RentalAgreement(user_id=7, owner_id=shadow_id, rental_start_date='2026-12-01', rental_end_date='2026-12-03',
                          agreement_status='in-progress', owner_decision='pending', user_decision='pending')
    db.session.add(_ag)
    db.session.flush()
    keep = _ag.id
    AccountTotp.query.filter_by(account_type='user', account_id=2).delete()   # Login ohne Code-Schritt
    from models import Report
    for rep in Report.query.filter(db.or_(db.and_(Report.reporter_id == 2, Report.reporter_type == 'user'),
                                          Report.reported_user_id == 2, Report.reported_owner_id == shadow_id)).all():
        rep.status = 'resolved'   # offene Meldungen wuerden die Loeschung (richtig) blockieren
    if keep:
        RentalAgreement.query.get(keep).agreement_status = 'in-progress'   # offene Anfrage an das Anbieter-Konto
    db.session.commit()
a, _ = login(NEWER)
check('Vorbereitung: offene Anfrage an das Anbieter-Konto', keep is not None)
time.sleep(0.01)
r = a.delete('/user/2', json={'password': NEWER}, headers=headers(a))
check('Offene Ausleihe als Anbieter:in blockiert die Loeschung (vorher nicht gezaehlt)',
      r.status_code == 200 and r.json.get('deleted') is False and r.json.get('blockers'), r.json)
with app.app_context():
    check('… beide Konten versteckt', User.query.get(2).deletion_requested_at and EquipmentOwner.query.get(shadow_id).deletion_requested_at)
    RentalAgreement.query.get(keep).agreement_status = 'cancelled'
    db.session.commit()
    check('Abgesagte Ausleihe blockiert nicht mehr (vorher fuer immer)', not __import__('core.account_deletion', fromlist=['x']).person_blockers(User.query.get(2), 'user'))
    from core.account_deletion import maintenance_finalize_pending_deletions
maintenance_finalize_pending_deletions()
with app.app_context():
    u, o = User.query.get(2), EquipmentOwner.query.get(shadow_id)
    check('Nachtjob: Nutzerkonto anonymisiert', u.anonymized_at is not None and u.firstName == 'Gelöschter')
    check('… Anbieter-Konto auch (Name, Telefon, Adresse, E-Mail weg)', o.anonymized_at is not None and o.phone is None
          and o.address is None and o.email.startswith('deleted-'), (o.anonymized_at, o.email))
    check('… Anzeigen der Person offline', Equipment.query.filter_by(owner_id=shadow_id, is_active=True).count() == 0)
_, r = login(NEWER)
check('Login mit altem Passwort und alter Adresse nicht mehr moeglich', r.status_code == 401, (r.status_code, r.json))

r = app.test_client().post('/login', json={'email': 'x' * 300_000, 'password': 'y'})
check('JSON ueber 256 KB -> 413 statt Verarbeitung (F142)', r.status_code == 413 and 'zu groß' in ((r.json or {}).get('error') or ''), (r.status_code, r.get_data(as_text=True)[:80]))
r = app.test_client().post('/login', json={'email': 'a@b.de', 'password': 'y'})
check('… normales JSON geht weiter (falsche Daten -> 401)', r.status_code == 401, r.status_code)

print(f"\n{sum(results)}/{len(results)} OK")
sys.exit(0 if all(results) else 1)
