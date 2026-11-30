#!/usr/bin/env python3
"""Zwei-Faktor-Anmeldung (2026-10-20, core/two_factor.py): RFC-6238-Testwerte, Login mit Code, Einrichtung (Pflicht fuer
Admins), Wiederherstellungs-Codes, Sperre nach Fehlversuchen, Admin-Sitzung (mfa-Claim, 1 Tag), Super-Admin-Reset,
Geheimnis nie in Antworten. NUR LOKAL; sichert die Datenbank und stellt sie wieder her.

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/two_factor_check.py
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
import time
from datetime import datetime, timedelta, timezone
from app import app, db
import core.mail as _mail
import routes.two_factor as _rtf
from config import limiter
from core import two_factor as tf
from flask_jwt_extended import create_access_token, get_csrf_token
from models import AccountTotp, AdminAuditLog, EquipmentOwner, User

limiter.enabled = False
_mail.send_email = lambda *a, **k: True
_rtf.send_security_notice_email = lambda *a, **k: True
results = []
PW = 'Zwei Faktoren sind besser als einer'


def check(label, cond, detail=''):
    cond = bool(cond); results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {detail}'))


def csrf(c):
    tok = next((ck.value for ck in c.cookie_jar if ck.name == 'csrf_access_token'), None) if hasattr(c, 'cookie_jar') else None
    if tok is None:
        ck = c.get_cookie('csrf_access_token')
        tok = ck.value if ck else None
    return {'X-CSRF-TOKEN': tok}


def fresh_step(min_left=15):
    """Warten, bis im aktuellen 30-s-Schritt noch genug Zeit bleibt (GESAMTPRUEFUNG F36): wechselte der Schritt zwischen
    Einrichten und "Code vom Einrichten gilt nicht noch einmal", war der Code dort neu und der Test schlug selten fehl."""
    left = 30 - time.time() % 30
    if left < min_left:
        time.sleep(left + 0.2)


def current_code(kind, aid, offset=0):
    with app.app_context():
        row = tf.row_for(kind, aid)
        return tf.code_at(row.secret, time.time() + offset)


try:
    print('\n== TOTP nach RFC 6238 (Anhang B, SHA-1) ==')
    k = b'12345678901234567890'
    vectors = [(59, '94287082'), (1111111109, '07081804'), (1111111111, '14050471'), (1234567890, '89005924'),
               (2000000000, '69279037'), (20000000000, '65353130')]
    check('alle 6 Testwerte stimmen', all(tf.hotp(k, t // 30, 8) == exp for t, exp in vectors))
    s = tf.new_secret()
    check('Geheimnis: 32 Zeichen Base32 (160 Bit)', len(s) == 32 and s.isalnum())
    now = 1_800_000_000
    check('Code von jetzt, davor, danach passt; zwei Schritte daneben nicht',
          tf.matching_step(s, tf.code_at(s, now), now) is not None and tf.matching_step(s, tf.code_at(s, now - 30), now) is not None
          and tf.matching_step(s, tf.code_at(s, now + 30), now) is not None and tf.matching_step(s, tf.code_at(s, now - 90), now) is None)
    uri = tf.otpauth_uri(s, 'anna@example.org')
    check('otpauth-Link mit Aussteller und Parametern', uri.startswith('otpauth://totp/CrewKit:anna%40example.org?secret=') and 'issuer=CrewKit' in uri)
    check('QR-Code als SVG-Bild', tf.qr_data_uri(uri).startswith('data:image/svg+xml'))

    with app.app_context():
        anna = User.query.get(2); anna.password_hash = PW; anna.email_verified_at = anna.email_verified_at or datetime.utcnow()
        adm = User.query.get(1); adm.password_hash = PW
        owner = EquipmentOwner.query.get(1); owner.password_hash = PW; owner.email_verified_at = owner.email_verified_at or datetime.utcnow()
        AccountTotp.query.delete()
        db.session.commit()
        anna_mail, adm_mail, owner_mail = anna.email, adm.email, owner.email
        adm_super = adm.is_super_admin

    print('\n== Nutzer:in ohne Zwei-Faktor: Login wie bisher ==')
    c = app.test_client()
    r = c.post('/login', json={'email': anna_mail, 'password': PW})
    check('Login 200 mit Sitzung', r.status_code == 200 and r.json.get('role') == 'user' and c.get_cookie('access_token_cookie'), r.json)
    check('Falsches Passwort -> deutsche Meldung', c.post('/login', json={'email': anna_mail, 'password': 'x'}).json.get('error') == 'E-Mail oder Passwort falsch.')
    st = c.get('/account/2fa').json
    check('Stand: aus, nicht Pflicht', st == {'enabled': False, 'enabled_at': None, 'recovery_left': 0, 'required': False}, st)

    print('\n== Einrichten in den Einstellungen ==')
    r = c.post('/account/2fa/setup', json={}, headers=csrf(c))
    secret = r.json.get('secret')
    check('Setup liefert Schluessel, Link, QR', r.status_code == 200 and secret and r.json['qr'].startswith('data:image/svg') and secret in r.json['otpauth_uri'])
    check('Falscher Code -> 400, noch nicht aktiv', c.post('/account/2fa/activate', json={'code': '000000'}, headers=csrf(c)).status_code == 400
          and not c.get('/account/2fa').json['enabled'])
    fresh_step()
    r = c.post('/account/2fa/activate', json={'code': tf.code_at(secret, time.time())}, headers=csrf(c))
    codes = r.json.get('recovery_codes') or []
    check('Richtiger Code -> aktiv + 10 Wiederherstellungs-Codes', r.status_code == 200 and len(codes) == 10 and c.get('/account/2fa').json['enabled'])
    with app.app_context():
        raw = db.session.execute(db.text("SELECT secret, recovery_hashes FROM account_totp WHERE account_type='user' AND account_id=2")).first()
    check('Geheimnis verschluesselt, Codes nur als Hash gespeichert', raw[0].startswith('gAAAA') and codes[0] not in raw[1])
    sess = c.get('/check_session').get_data(as_text=True)
    check('Geheimnis nie in /check_session', secret not in sess and 'recovery' not in sess)

    print('\n== Login mit Code ==')
    c2 = app.test_client()
    r = c2.post('/login', json={'email': anna_mail, 'password': PW})
    ticket = r.json.get('ticket')
    check('Passwort richtig -> nur Ticket, keine Sitzung', r.status_code == 200 and r.json.get('totp_required') and ticket and not c2.get_cookie('access_token_cookie'))
    check('Ticket verfaelscht -> 401', c2.post('/login/2fa', json={'ticket': ticket[:-2] + 'xx', 'code': '123456'}).status_code == 401)
    check('Setup mit Login-Ticket nicht moeglich', c2.post('/login/2fa/setup', json={'ticket': ticket}).status_code == 401)
    check('Falscher Code -> 400', c2.post('/login/2fa', json={'ticket': ticket, 'code': '000000'}).status_code == 400)
    check('Code vom Einrichten gilt nicht noch einmal', c2.post('/login/2fa', json={'ticket': ticket, 'code': current_code('user', 2)}).status_code == 400)
    code = current_code('user', 2, 30)   # naechster 30-s-Schritt (Toleranz +1)
    # Sonderziffern (F198): "isdigit" ist auch bei Hochzahlen/arabischen/Vollbreite-Ziffern wahr -- compare_digest warf dann TypeError (500)
    for label, bad in (('arabischen Ziffern', '\u0663' * 6), ('Hochzahlen', '\u00b2' * 6), ('Vollbreite-Null', '\uff10' * 6),
                       ('Umlauten', '\u00e4' * 6), ('Hochzahl mitten im Code', code[:3] + '\u00b2' + code[4:]), ('Null-Byte', code[:5] + '\x00')):
        check(f'Code mit {label} -> 400 (kein 500)', c2.post('/login/2fa', json={'ticket': ticket, 'code': bad}).status_code == 400)
    wide = ''.join(chr(0xFF10 + int(ch)) for ch in code)   # derselbe Code in Vollbreite-Ziffern (japanische Tastatur)
    r = c2.post('/login/2fa', json={'ticket': ticket, 'code': wide})
    check('Richtiger Code in Vollbreite-Ziffern -> Sitzung', r.status_code == 200 and r.json.get('role') == 'user' and c2.get_cookie('access_token_cookie'), (r.status_code, r.json))
    c3 = app.test_client()
    t3 = c3.post('/login', json={'email': anna_mail, 'password': PW}).json['ticket']
    check('Derselbe Code ein zweites Mal (jetzt als ASCII) -> abgelehnt', c3.post('/login/2fa', json={'ticket': t3, 'code': code}).status_code == 400)
    r = c3.post('/login/2fa', json={'ticket': t3, 'code': codes[0].upper().replace('-', ' ')})
    check('Wiederherstellungs-Code (gross, mit Leerzeichen) -> Sitzung', r.status_code == 200)
    t4 = app.test_client().post('/login', json={'email': anna_mail, 'password': PW}).json['ticket']
    check('Wiederherstellungs-Code nur einmal', app.test_client().post('/login/2fa', json={'ticket': t4, 'code': codes[0]}).status_code == 400)
    with app.app_context():
        u = User.query.get(2); u.password_hash = PW + '!'; db.session.commit()
    check('Ticket nach Passwort-Wechsel ungueltig', app.test_client().post('/login/2fa', json={'ticket': t4, 'code': current_code('user', 2, 30)}).status_code == 401)
    with app.app_context():
        u = User.query.get(2); u.password_hash = PW; tf.row_for('user', 2).last_step = None; db.session.commit()

    print('\n== Sperre nach 10 Fehlversuchen ==')
    c5 = app.test_client()
    t5 = c5.post('/login', json={'email': anna_mail, 'password': PW}).json['ticket']
    for _ in range(10):
        c5.post('/login/2fa', json={'ticket': t5, 'code': '000000'})
    r = c5.post('/login/2fa', json={'ticket': t5, 'code': current_code('user', 2)})
    check('11. Versuch, selbst mit richtigem Code -> 429 Pause', r.status_code == 429, (r.status_code, r.json))
    with app.app_context():
        row = tf.row_for('user', 2); row.failed_at = datetime.utcnow() - timedelta(minutes=16); db.session.commit()
    r = c5.post('/login/2fa', json={'ticket': c5.post('/login', json={'email': anna_mail, 'password': PW}).json['ticket'],
                                    'code': current_code('user', 2)})
    check('Nach 15 Minuten wieder moeglich', r.status_code == 200, (r.status_code, r.json))

    print('\n== Ausschalten / neue Codes ==')
    check('Neue Codes nur mit App-Code', c.post('/account/2fa/recovery', json={'code': '000000'}, headers=csrf(c)).status_code == 400)
    with app.app_context():
        tf.row_for('user', 2).last_step = None; db.session.commit()
    r = c.post('/account/2fa/recovery', json={'code': current_code('user', 2, -30)}, headers=csrf(c))
    check('Neue Codes -> 10 frische', r.status_code == 200 and len(r.json['recovery_codes']) == 10 and r.json['recovery_codes'][0] not in codes)
    check('Ausschalten ohne Passwort -> 400',
          c.post('/account/2fa/disable', json={'password': 'falsch', 'code': current_code('user', 2)}, headers=csrf(c)).status_code == 400)
    with app.app_context():
        tf.row_for('user', 2).last_step = None; db.session.commit()
    r = c.post('/account/2fa/disable', json={'password': PW, 'code': current_code('user', 2)}, headers=csrf(c))
    check('Ausschalten mit Passwort + Code', r.status_code == 200 and not c.get('/account/2fa').json['enabled'])
    check('Danach Login wieder ohne Code', app.test_client().post('/login', json={'email': anna_mail, 'password': PW}).json.get('role') == 'user')

    print('\n== Anbieter-Konto (eigene Tabelle) ==')
    co = app.test_client()
    co.post('/login', json={'email': owner_mail, 'password': PW})
    sec = co.post('/account/2fa/setup', json={}, headers=csrf(co)).json['secret']
    co.post('/account/2fa/activate', json={'code': tf.code_at(sec, time.time())}, headers=csrf(co))
    r = app.test_client().post('/login', json={'email': owner_mail, 'password': PW})
    check('Anbieter:in mit 2FA -> Ticket', r.json.get('totp_required'), r.json)
    with app.app_context():
        check('Zeile gehoert zum Anbieter-Konto, nicht zum Nutzerkonto mit gleicher Nummer',
              tf.is_enabled('owner', 1) and not tf.is_enabled('user', 1))

    print('\n== Admin: Pflicht ==')
    ca = app.test_client()
    r = ca.post('/login', json={'email': adm_mail, 'password': PW})
    tk = r.json.get('ticket')
    check('Admin ohne App -> Einrichtung verlangt, keine Sitzung', r.json.get('totp_setup_required') and tk and not ca.get_cookie('access_token_cookie'), r.json)
    check('Mit Einrichtungs-Ticket kein Login ohne Code', ca.post('/login/2fa', json={'ticket': tk, 'code': '123456'}).status_code == 401)
    r = ca.post('/login/2fa/setup', json={'ticket': tk})
    asec = r.json.get('secret')
    check('Einrichtung beim Login liefert QR + Serverzeit', r.status_code == 200 and r.json['qr'].startswith('data:image/svg')
          and abs(r.json.get('server_time', 0) / 1000 - time.time()) < 5)
    # Nutzerfund 2026-10-21: neuer Login-Versuch erzeugte einen neuen Schluessel -> App hatte den alten ("falsche Zahlen")
    tk2 = app.test_client().post('/login', json={'email': adm_mail, 'password': PW}).json.get('ticket')
    r2 = ca.post('/login/2fa/setup', json={'ticket': tk2})
    check('Neuer Login-Versuch: gleicher Schluessel (24 h)', r2.json.get('secret') == asec and r2.json.get('reused'), r2.json.get('reused'))
    r3 = ca.post('/login/2fa/setup', json={'ticket': tk2, 'fresh': True})
    check('"Neuen Schluessel erzeugen" -> anderer Schluessel', r3.status_code == 200 and r3.json.get('secret') != asec and not r3.json.get('reused'))
    asec = r3.json['secret']
    with app.app_context():
        row = tf.row_for('user', 1)
        row.pending_at = row.pending_at - timedelta(hours=25)
        db.session.commit()
    r4 = ca.post('/login/2fa/setup', json={'ticket': tk})
    check('Nach 24 h -> neuer Schluessel', r4.json.get('secret') not in (None, asec) and not r4.json.get('reused'))
    asec = r4.json['secret']
    check('Code des alten Schluessels passt nicht', ca.post('/login/2fa/activate', json={'ticket': tk, 'code': tf.code_at(r3.json['secret'], time.time())}).status_code == 400)
    check('Falscher erster Code -> 400', ca.post('/login/2fa/activate', json={'ticket': tk, 'code': '000000'}).status_code == 400)
    r = ca.post('/login/2fa/activate', json={'ticket': tk, 'code': tf.code_at(asec, time.time())})
    check('Richtiger Code -> Admin-Sitzung + 10 Codes', r.status_code == 200 and r.json.get('role') == 'admin' and len(r.json.get('recovery_codes', [])) == 10)
    check('Admin-Bereich erreichbar', ca.get('/admin/stats').status_code == 200)
    check('Admin kann Zwei-Faktor nicht ausschalten (403)',
          ca.post('/account/2fa/disable', json={'password': PW, 'code': current_code('user', 1, 30)}, headers=csrf(ca)).status_code == 403)
    st = ca.get('/account/2fa').json
    check('Stand Admin: an + Pflicht', st['enabled'] and st['required'], st)
    r = app.test_client().post('/login', json={'email': adm_mail, 'password': PW})
    check('Naechster Admin-Login -> Code verlangt', r.json.get('totp_required'))

    print('\n== Admin-Sitzung: nur mit Code, hoechstens 1 Tag ==')
    def admin_client(claims, expires=None):
        cc = app.test_client()
        with app.app_context():
            tok = create_access_token(identity={'id': 1, 'role': 'admin', 'is_super_admin': adm_super}, additional_claims=claims,
                                      expires_delta=expires)
        cc.set_cookie('access_token_cookie', tok)
        return cc
    now_ts = datetime.now(timezone.utc).timestamp()
    r = admin_client({'session_start': now_ts}).get('/admin/stats')
    check('Altes Admin-Token ohne mfa -> 401 neu anmelden', r.status_code == 401 and r.json.get('relogin'))
    check('… auch /check_session', admin_client({'session_start': now_ts}).get('/check_session').status_code == 401)
    r = admin_client({'session_start': now_ts - 25 * 3600, 'mfa': True}, expires=timedelta(hours=2)).get('/admin/stats')
    check('Admin-Sitzung aelter als 1 Tag -> 401', r.status_code == 401)
    cn = admin_client({'session_start': now_ts - 3600, 'mfa': True}, expires=timedelta(minutes=10))
    r = cn.get('/admin/stats')
    fresh = [h for h in r.headers.getlist('Set-Cookie') if h.startswith('access_token_cookie=') and not h.startswith('access_token_cookie=;')]
    check('Admin kurz vor Ablauf: keine stille Verlaengerung', r.status_code == 200 and not fresh)
    with app.app_context():
        uc = app.test_client()
        tok = create_access_token(identity={'id': 6, 'role': 'user'}, expires_delta=timedelta(minutes=10),
                                  additional_claims={'session_start': now_ts - 3600, 'mfa': False})
    uc.set_cookie('access_token_cookie', tok)
    r = uc.get('/my/notifications')
    cookie = next((h for h in r.headers.getlist('Set-Cookie') if h.startswith('access_token_cookie=') and not h.startswith('access_token_cookie=;')), '')
    check('Nutzer:in kurz vor Ablauf: wird weiter verlaengert', r.status_code == 200 and cookie)

    print('\n== Super-Admin setzt zurueck ==')
    if adm_super:
        r = ca.post('/admin/2fa-reset', json={'person_type': 'owner', 'id': 1, 'reason': 'kurz'}, headers=csrf(ca))
        check('Ohne Begruendung -> 400', r.status_code == 400)
        r = ca.post('/admin/2fa-reset', json={'person_type': 'owner', 'id': 1, 'reason': 'Handy verloren, per Video-Anruf ausgewiesen'}, headers=csrf(ca))
        with app.app_context():
            logged = AdminAuditLog.query.filter_by(action='reset_2fa', target_type='owner', target_id=1).count()
            check('Zurueckgesetzt + im Protokoll', r.status_code == 200 and not tf.is_enabled('owner', 1) and logged >= 1, r.json)
    with app.app_context():
        mod = User.query.filter(User.is_admin.is_(True), User.is_super_admin.isnot(True)).first()
        mod_id = mod.id if mod else None
    if mod_id:
        cm = app.test_client()
        with app.app_context():
            tok = create_access_token(identity={'id': mod_id, 'role': 'admin', 'is_super_admin': False},
                                      additional_claims={'session_start': now_ts, 'mfa': True})
        cm.set_cookie('access_token_cookie', tok)
        r = cm.post('/admin/2fa-reset', json={'person_type': 'user', 'id': 1, 'reason': 'Moderator darf das nicht'}, headers=csrf(cm))
        check('Moderator (kein Super-Admin) darf nicht zuruecksetzen (403)', r.status_code == 403, r.status_code)

    print('\n== Konto loeschen entfernt das Geheimnis ==')
    from core.account_deletion import anonymize_account
    with app.app_context():
        u = User.query.get(2)
        row = tf.row_for('user', 2, create=True); row.secret = tf.new_secret(); row.enabled_at = datetime.utcnow(); db.session.commit()
        anonymize_account(u, 'user'); db.session.commit()
        check('Nach Anonymisieren keine Zwei-Faktor-Zeile', tf.row_for('user', 2) is None)
finally:
    with sqlite3.connect(_backup_path) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)
    print('Lokale Datenbank wieder auf den Stand vor dem Test zurueckgesetzt.')

print(f'\n{sum(results)}/{len(results)} OK')
sys.exit(0 if all(results) else 1)
