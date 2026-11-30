#!/usr/bin/env python3
"""Meine Daten herunterladen (core/data_export.py, routes/data_export.py; Audit I11, 30.10.2026). NUR LOKAL, sichert/stellt die DB wieder her.

Kanarienvoegel-Prinzip wie leak_probe.py: Lena (Nutzerin 6) und Max (Anbieter 1) bekommen geheime Testwerte; Fremde (Anna, ein Gespraech
Anna<->Max, Meldung, Bewertung ueber Lena) bekommen auch welche. Geprueft:
  - nur mit Passwort (+ Code bei Zwei-Faktor), nur angemeldet, Datei-Download, nie zwischengespeichert
  - ALLES Eigene ist drin (Konto, Anzeigen, Ausleihen, Gespraeche, Bewertungen, Merkliste ...)
  - NICHTS Fremdes: Telefon/E-Mail/Adresse/Nachname anderer, fremde Gespraeche, entfernte Nachrichten, Admin-Notizen, Passwort-Hash,
    E-Mail-Hash, Zwei-Faktor-Geheimnis, noch nicht freigegebene Bewertungen ueber die Person, Meldungen anderer ueber sie
Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/export_check.py
"""
import atexit
import json
import os
import sqlite3
import sys
import tempfile
from datetime import date, datetime, timezone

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
from models import (AccountTotp, Cart, CartItem, Equipment, EquipmentOwner, Message, RentalAgreement, Report, Review,  # noqa: E402
                    Thread, ThreadParticipant, User, UserFavorite)

limiter.enabled = False
results = []
PW = 'nur-lokal-123'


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


with app.app_context():
    lena, max_, anna = db.session.get(User, 6), db.session.get(EquipmentOwner, 1), db.session.get(User, 2)
    lena.password_hash = PW
    lena._password_hash = lena.password_hash
    lena.phone, lena.phone_visibility, lena.date_of_birth = '+49 1111 LENA-TEL-EIGEN', 'private', date(1999, 9, 9)
    max_.phone, max_.address = '+49 2222 MAX-TEL-GEHEIM', 'MAX-STRASSE-GEHEIM 7'
    max_.password_hash = PW
    max_._password_hash = max_.password_hash
    anna.phone = '+49 3333 ANNA-TEL-GEHEIM'
    max_last, anna_last, lena_last, max_first = max_.lastName, anna.lastName, lena.lastName, max_.firstName
    equipment = Equipment.query.filter_by(owner_id=1, is_active=True).first()
    eq_id, eq_name = equipment.id, equipment.name
    own = Thread(subject='Mein Gespraech', source='equipment', equipment_id=eq_id)
    foreign = Thread(subject='Fremdes Gespraech', source='equipment', equipment_id=eq_id)
    db.session.add_all([own, foreign])
    db.session.flush()
    db.session.add_all([ThreadParticipant(thread_id=own.id, participant_type='user', participant_id=6),
                        ThreadParticipant(thread_id=own.id, participant_type='owner', participant_id=1),
                        ThreadParticipant(thread_id=foreign.id, participant_type='user', participant_id=2),
                        ThreadParticipant(thread_id=foreign.id, participant_type='owner', participant_id=1)])
    db.session.add_all([Message(thread_id=own.id, sender_id=6, recipient_id=1, user_type='user', content='EIGEN-NACHRICHT-LENA'),
                        Message(thread_id=own.id, sender_id=1, recipient_id=6, user_type='owner', content='EIGEN-ANTWORT-MAX'),
                        Message(thread_id=own.id, sender_id=1, recipient_id=6, user_type='owner', content='KANARIE-ENTFERNT',
                                removed_by_moderation_at=datetime.utcnow()),
                        Message(thread_id=foreign.id, sender_id=2, recipient_id=1, user_type='user', content='KANARIE-FREMDES-GESPRAECH')])
    cart = Cart(user_id=6, cart_name='Export', cart_status='open')
    db.session.add(cart)
    db.session.flush()
    item = CartItem(cart_id=cart.id, equipment_id=eq_id, quantity=1)
    db.session.add(item)
    db.session.flush()
    agreement = RentalAgreement(cart_item_id=item.id, user_id=6, owner_id=1, agreement_status='active', owner_decision='accept', user_decision='accept',
                                rental_start_date='2026-12-01', rental_end_date='2026-12-03', delivery=True, delivery_address='LENA-LIEFERADRESSE-EIGEN',
                                reliability_notes='KANARIE-INTERNE-NOTIZ')
    db.session.add(agreement)
    db.session.flush()
    db.session.add_all([Review(agreement_id=agreement.id, reviewer_type='user', user_id=6, owner_id=1, review_stars=4, review_comment='EIGENE-BEWERTUNG-LENA'),
                        Review(agreement_id=agreement.id, reviewer_type='owner', user_id=6, owner_id=1, review_stars=3,
                               review_comment='FREIGEGEBEN-UEBER-LENA')])   # beide Seiten haben bewertet -> sichtbar (Doppelblind)
    item2 = CartItem(cart_id=cart.id, equipment_id=eq_id, quantity=1)
    db.session.add(item2)
    db.session.flush()
    agreement2 = RentalAgreement(cart_item_id=item2.id, user_id=6, owner_id=1, agreement_status='completed', owner_decision='accept', user_decision='accept',
                                 rental_start_date='2026-11-10', rental_end_date='2026-11-11')
    db.session.add(agreement2)
    db.session.flush()
    db.session.add(Review(agreement_id=agreement2.id, reviewer_type='owner', user_id=6, owner_id=1, review_stars=1,
                          review_comment='KANARIE-KRITIK-UEBER-LENA'))   # Lena hat hier noch nicht bewertet -> Doppelblind: unsichtbar
    db.session.add(Report(reporter_id=2, reporter_type='user', report_type='person', reported_user_id=6, category='other',
                          description='KANARIE-MELDUNG-VON-ANNA', admin_notes='KANARIE-ADMINNOTIZ', status='pending'))
    db.session.add(Report(reporter_id=6, reporter_type='user', report_type='person', reported_owner_id=1, category='other',
                          description='EIGENE-MELDUNG-LENA', admin_notes='KANARIE-ADMINNOTIZ-2', status='pending'))
    if not UserFavorite.query.filter_by(user_id=6, equipment_id=eq_id).first():
        db.session.add(UserFavorite(user_id=6, equipment_id=eq_id))
    AccountTotp.query.filter_by(account_type='user', account_id=6).delete()
    db.session.commit()
    pw_hash, mail_hash = lena._password_hash, lena.email_hash

lena_c, lena_h = client('user', 6)
max_c, max_h = client('owner', 1)
guest = app.test_client()
URL = '/my/data-export'


def export(c, h, body=None):
    return c.post(URL, json=body if body is not None else {'password': PW}, headers=h)


print('\n== Zugang: nur angemeldet, nur mit Passwort ==')
check('Gast: 401', guest.post(URL, json={'password': PW}).status_code == 401)
r = lena_c.post(URL, json={}, headers=lena_h)
check('Ohne Passwort: 400 (needs_password)', r.status_code == 400 and r.json.get('needs_password'), (r.status_code, r.json))
r = lena_c.post(URL, json={'password': 'falsch'}, headers=lena_h)
check('Falsches Passwort: 400, keine Daten', r.status_code == 400 and 'konto' not in (r.json or {}), (r.status_code, r.json))
check('GET geht nicht (nur POST mit Passwort)', lena_c.get(URL).status_code == 405)
r = lena_c.post(URL, json={'password': PW})
check('Ohne CSRF-Kopfzeile: abgelehnt (nicht 200)', r.status_code in (400, 401, 403), r.status_code)

print('\n== Lena (Nutzerin): alles Eigene ist drin ==')
r = export(lena_c, lena_h)
text = r.get_data(as_text=True)
data = json.loads(text) if r.status_code == 200 else {}
check('200 als Datei-Download, nie zwischengespeichert', r.status_code == 200 and 'attachment' in r.headers.get('Content-Disposition', '')
      and r.headers.get('Cache-Control') == 'no-store' and r.mimetype == 'application/json', (r.status_code, dict(r.headers)))
konto = (data.get('konto') or [{}])[0]
check('Konto: Name, Telefon (auch privat), Geburtsdatum, E-Mail', konto.get('vorname') and konto.get('telefon') == '+49 1111 LENA-TEL-EIGEN'
      and konto.get('geburtsdatum') == '1999-09-09' and konto.get('email'), konto)
check('Eigene Nachricht und die Antwort im eigenen Gespraech', 'EIGEN-NACHRICHT-LENA' in text and 'EIGEN-ANTWORT-MAX' in text)
check('Ausleihe mit der eigenen Lieferadresse und dem Namen der Anzeige', 'LENA-LIEFERADRESSE-EIGEN' in text and eq_name in text)
check('Eigene Bewertung, eigene Meldung, Merkliste', 'EIGENE-BEWERTUNG-LENA' in text and 'EIGENE-MELDUNG-LENA' in text and data.get('merkliste'))
check('Bewertung ueber Lena: freigegebene mit Text, noch nicht freigegebene nur als Zahl (Doppelblind)', 'FREIGEGEBEN-UEBER-LENA' in text and 'KANARIE-KRITIK-UEBER-LENA' not in text
      and data['bewertungen']['ueber_mich_noch_nicht_freigegeben'] == 1, data.get('bewertungen'))

print('\n== NICHTS Fremdes ==')
forbidden = {'Max Telefon': 'MAX-TEL-GEHEIM', 'Max Adresse': 'MAX-STRASSE-GEHEIM', 'Anna Telefon': 'ANNA-TEL-GEHEIM',
             'fremdes Gespraech': 'KANARIE-FREMDES-GESPRAECH', 'Fremder Betreff': 'Fremdes Gespraech', 'entfernte Nachricht': 'KANARIE-ENTFERNT',
             'Meldung von Anna': 'KANARIE-MELDUNG-VON-ANNA', 'Admin-Notiz': 'KANARIE-ADMINNOTIZ', 'interne Ausleih-Notiz': 'KANARIE-INTERNE-NOTIZ',
             'Passwort-Hash': pw_hash[:12], 'E-Mail-Hash': mail_hash, 'Hash-Schluessel': 'password_hash', 'Maxens E-Mail': 'max@test.example'}
for label, needle in forbidden.items():
    check(f'Nicht enthalten: {label}', needle and needle not in text, needle)
check('Fremde Nachnamen nur als Initial: Max, Anna', (len(max_last) < 2 or max_last not in text) and (len(anna_last) < 2 or anna_last not in text), (max_last, anna_last))
check('Gegenueber der Ausleihe/Nachricht heisst „Vorname N.“', f'{max_first} {max_last[:1]}.' in text, f'{max_first} {max_last[:1]}.')
check('Keine Schluessel „firstName“/„email_hash“ (Datenschutz-Schicht nicht ausgetrickst, nichts Rohes)', '"firstName"' not in text and 'email_hash' not in text)

print('\n== Max (Anbieter-Konto): eigene Anzeigen und Ausleihen, nichts von Lena ==')
r = export(max_c, max_h)
mtext = r.get_data(as_text=True)
mdata = json.loads(mtext) if r.status_code == 200 else {}
check('200, Anbieter-Konto mit Telefon und Adresse', r.status_code == 200 and 'MAX-TEL-GEHEIM' in mtext and 'MAX-STRASSE-GEHEIM' in mtext, r.status_code)
check('Eigene Anzeige mit Namen, Ausleihe, beide Gespraeche (Lena und Anna)', eq_name in mtext and mdata.get('ausleihen') and 'KANARIE-FREMDES-GESPRAECH' in mtext
      and 'EIGEN-NACHRICHT-LENA' in mtext, len(mdata.get('gespraeche') or []))
for label, needle in {'Lenas Telefon': 'LENA-TEL-EIGEN', 'Lenas Lieferadresse': 'LENA-LIEFERADRESSE-EIGEN', 'Lenas Geburtsdatum': '1999-09-09',
                      'Annas Telefon': 'ANNA-TEL-GEHEIM', 'entfernte Nachricht': 'KANARIE-ENTFERNT', 'Admin-Notiz': 'KANARIE-ADMINNOTIZ',
                      'interne Notiz': 'KANARIE-INTERNE-NOTIZ', 'Lenas Nachname': lena_last if len(lena_last) > 1 else 'x@@'}.items():
    check(f'Max sieht nicht: {label}', needle not in mtext, needle)

print('\n== Zwei-Faktor: Code noetig, wenn eingerichtet ==')
with app.app_context():
    db.session.add(AccountTotp(account_type='user', account_id=6, secret='KANARIETOTPGEHEIMAAAAAAAAAAAAAAA', enabled_at=datetime.utcnow(), failed_count=0))
    db.session.commit()
r = export(lena_c, lena_h)
check('Zwei-Faktor an, kein Code: 400 (needs_code), keine Daten', r.status_code == 400 and r.json.get('needs_code') and 'konto' not in r.json, (r.status_code, r.json))
check('Zwei-Faktor-Geheimnis steht nie in einer Datei', 'KANARIETOTP' not in text and 'KANARIETOTP' not in mtext)

print(f"\n{sum(results)}/{len(results)} OK")
sys.exit(0 if all(results) else 1)
