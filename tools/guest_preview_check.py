#!/usr/bin/env python3
"""Gaeste-Vorschau "Wer ist schon dabei?" (core/guest_preview.py, routes/community_preview.py; 30.10.2026). NUR LOKAL, sichert/stellt die DB wieder her.

Geprueft (Kanarienvoegel wie leak_probe.py):
  - Standard: niemand zu sehen. Nur wer eingeschaltet hat, nur Erwachsene, nur bestaetigte/aktive/nicht gesperrte/nicht geloeschte Konten, keine Admins
  - Pro Karte NUR: Vorname, 1. Buchstabe Nachname, Beruf, Stadt, bis 3 Faehigkeiten, eigenes Foto -- keine Nummer, E-Mail, Telefon, Strasse, PLZ, Geburtsdatum
  - Schalter im Profil: nur Ja/Nein, Zeitpunkt der Einwilligung wird gesetzt/geloescht und ist nicht von aussen setzbar, gilt auch fuer das Anbieter-Konto
  - Ausschalten wirkt sofort; Gesamtzahl nur abgerundet auf 5 und erst ab 10; andere sehen den Schalter fremder Personen nie
Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/guest_preview_check.py
"""
import atexit
import json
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

from app import app, db  # noqa: E402
from config import limiter  # noqa: E402
from flask_jwt_extended import create_access_token, get_csrf_token  # noqa: E402
from models import EquipmentOwner, User  # noqa: E402

import core.guest_preview as gp  # noqa: E402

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


guest, _ = client()
anna_c, anna_h = client('user', 2)
lena_c, lena_h = client('user', 6)
URL = '/community/preview'


def cards():
    gp.clear_cache()
    r = guest.get(URL)
    return r, (r.json or {}).get('mitglieder', [])


def reset_all():
    with app.app_context():
        for u in User.query.all():
            u.guest_preview_opt_in, u.guest_preview_at = False, None
        for o in EquipmentOwner.query.all():
            o.guest_preview_opt_in, o.guest_preview_at = False, None
        db.session.commit()


def prepare(user_id, **fields):
    with app.app_context():
        u = db.session.get(User, user_id)
        u.email_verified_at = u.email_verified_at or datetime.utcnow()
        u.is_account_locked, u.anonymized_at, u.deletion_requested_at, u.is_profile_active = False, None, None, True
        u.is_admin = False
        u.date_of_birth = date(1995, 5, 5)
        u.guest_preview_opt_in = True
        for key, value in fields.items():
            setattr(u, key, value)
        db.session.commit()


print('\n== Standard: niemand ==')
reset_all()
r, items = cards()
check('Gast: 200, ohne Login, nie zwischengespeichert, Standard = keine Karte', r.status_code == 200 and items == [] and r.headers.get('Cache-Control') == 'no-store',
      (r.status_code, items))
check('Gesamtzahl nur abgerundet auf 5 und erst ab 10 (oder weggelassen)', r.json.get('anzahl') is None or (r.json['anzahl'] >= 10 and r.json['anzahl'] % 5 == 0), r.json.get('anzahl'))

print('\n== Wer eingeschaltet hat, erscheint -- mit genau diesen Angaben ==')
with app.app_context():
    anna = db.session.get(User, 2)
    anna.phone, anna.address, anna.postal_code, anna.city, anna.profession = '+49 1234 ANNA-TEL', 'ANNA-STRASSE 9', '99999', 'Lippstadt', 'Kamerafrau'
    anna.bio = 'ANNA-BIO-GEHEIM'
    db.session.commit()
    anna_last, anna_email, anna_first = anna.lastName, anna.email, anna.firstName
prepare(2)
r, items = cards()
card = items[0] if items else {}
check('Anna erscheint mit Vorname, 1. Buchstabe, Beruf, Stadt', len(items) == 1 and card.get('vorname') == anna_first and card.get('nachname_anfang') == anna_last[:1].upper()
      and card.get('beruf') == 'Kamerafrau' and card.get('ort') == 'Lippstadt', items)
check('Karte hat genau diese Felder (keine Nummer, kein Link, keine Zeitpunkte)', set(card) == {'vorname', 'nachname_anfang', 'beruf', 'ort', 'faehigkeiten', 'bild'}, sorted(card))
text = r.get_data(as_text=True)
for label, needle in {'Nachname': anna_last if len(anna_last) > 1 else 'x@@', 'Telefon': 'ANNA-TEL', 'E-Mail': anna_email, 'Strasse': 'ANNA-STRASSE', 'PLZ': '99999',
                      'Bio': 'ANNA-BIO', 'Geburtsjahr': '1995', 'E-Mail-Hash': 'email_hash'}.items():
    check(f'Nicht in der Antwort: {label}', needle not in text, needle)
check('Hoechstens 3 Faehigkeiten', len(card.get('faehigkeiten', [])) <= 3)

print('\n== Wer nicht erscheinen darf ==')
cases = {
    'minderjaehrig (16)': {'date_of_birth': date.today() - timedelta(days=16 * 365)},
    'gesperrt': {'is_account_locked': True},
    'E-Mail unbestaetigt': {'email_verified_at': None},
    'Loeschung beantragt': {'deletion_requested_at': datetime.utcnow()},
    'anonymisiert': {'anonymized_at': datetime.utcnow()},
    'Profil pausiert': {'is_profile_active': False},
    'Admin': {'is_admin': True},
    'ohne Geburtsdatum': {'date_of_birth': None},
}
for label, fields in cases.items():
    reset_all()
    prepare(6, **fields)
    check(f'Eingeschaltet, aber {label}: nicht zu sehen', cards()[1] == [], cards()[1])
reset_all()
prepare(6)
check('Gleiche Person, wieder alles in Ordnung (volljaehrig, bestaetigt): erscheint', len(cards()[1]) == 1)
prepare(6, profileImage='https://fremd.example/bild.jpg')
check('Fremde Bild-Adresse wird nie ausgeliefert', cards()[1][0]['bild'] is None, cards()[1])
prepare(6, profileImage='/api/uploads/profiles/' + 'a' * 32 + '.jpg')
check('Eigenes Foto (Upload) wird gezeigt', cards()[1][0]['bild'] == '/api/uploads/profiles/' + 'a' * 32 + '.jpg', cards()[1])
reset_all()
for uid in range(1, 20):
    with app.app_context():
        if db.session.get(User, uid):
            prepare(uid)
check('Hoechstens 8 Karten', len(cards()[1]) <= gp.MAX_CARDS, len(cards()[1]))

print('\n== Schalter im Profil ==')
reset_all()
r = anna_c.patch('/user/2', json={'guest_preview_opt_in': 'ja'}, headers=anna_h)
with app.app_context():
    check('Text statt Ja/Nein wird nicht gespeichert', db.session.get(User, 2).guest_preview_opt_in is False, r.status_code)
r = anna_c.patch('/user/2', json={'guest_preview_opt_in': True, 'guest_preview_at': '2020-01-01T00:00:00'}, headers=anna_h)
with app.app_context():
    anna, shadow = db.session.get(User, 2), EquipmentOwner.query.filter_by(email_hash=db.session.get(User, 2).email_hash).first()
    stamp = anna.guest_preview_at
    check('Einschalten gespeichert, Zeitpunkt = jetzt (der mitgeschickte alte Zeitpunkt zaehlt nicht)', r.status_code in (200, 202) and anna.guest_preview_opt_in
          and stamp and stamp.year == date.today().year, (r.status_code, stamp))
    check('Gilt auch fuer das Anbieter-Konto derselben Person (mit Zeitpunkt)', shadow is None or (shadow.guest_preview_opt_in and shadow.guest_preview_at), shadow and shadow.guest_preview_opt_in)
with app.app_context():
    u = db.session.get(User, 2)
    u.email_verified_at = u.email_verified_at or datetime.utcnow()
    u.date_of_birth = date(1995, 5, 5)
    db.session.commit()
check('Ueber das Profil eingeschaltet -> erscheint auf der Startseite (sofort)', any(c['vorname'] == anna_first for c in guest.get(URL).json['mitglieder']))
r = anna_c.patch('/user/2', json={'guest_preview_opt_in': False}, headers=anna_h)
with app.app_context():
    anna = db.session.get(User, 2)
    check('Ausschalten: Zeitpunkt geloescht', r.status_code in (200, 202) and anna.guest_preview_opt_in is False and anna.guest_preview_at is None, (anna.guest_preview_opt_in, anna.guest_preview_at))
check('… und die Karte ist sofort weg (ohne den Zwischenspeicher von Hand zu leeren)', not any(c['vorname'] == anna_first for c in guest.get(URL).json['mitglieder']))

print('\n== Andere sehen den Schalter nie ==')
prepare(2)
for label, c in (('Gast', guest), ('Lena (andere Person)', lena_c)):
    body = c.get('/user/2').get_data(as_text=True)
    check(f'{label}: /user/2 enthaelt weder Schalter noch Zeitpunkt', 'guest_preview' not in body, body[:80])
check('Anna sieht den eigenen Schalter in /check_session', '"guest_preview_opt_in": true' in anna_c.get('/check_session').get_data(as_text=True))
export = anna_c.post('/my/data-export', json={'password': 'nur-lokal-123'}, headers=anna_h)
with app.app_context():
    ok_pw = db.session.get(User, 2).authenticate('nur-lokal-123')
check('Daten-Download nennt den Schalter und seit wann (falls das Test-Passwort passt)', (not ok_pw) or 'in_gaeste_vorschau' in export.get_data(as_text=True))

print(f"\n{sum(results)}/{len(results)} OK")
sys.exit(0 if all(results) else 1)
