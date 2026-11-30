#!/usr/bin/env python3
"""Datenleck-Sonde (2026-10-21, GESAMTPRUEFUNG.md § 7): legt geheime Testwerte ("Kanarienvoegel") an Stellen ab, die nur
bestimmte Personen sehen duerfen, ruft dann JEDE lesende Route als Gast und als fremde Person auf und meldet jede
Antwort, in der ein Testwert auftaucht.

Kanarienvoegel (alle gehoeren Lena = Nutzerin 6 bzw. ihrem Gespraech mit Anbieter 1):
  MSG     private Nachricht zwischen Lena und Anbieter 1 (Gespraech haengt an einer Anzeige)
  PHONE   Lenas Telefon (Sichtbarkeit: privat)
  MAIL    Lenas E-Mail (Sichtbarkeit: privat)
  BIRTH   Lenas Geburtsdatum (nie oeffentlich)
  HASH    Lenas email_hash / Passwort-Hash
  REPORT  Text einer Meldung von Lena
  ENTFERNT Nachricht, die die Moderation entfernt hat (niemand, auch nicht Max)
  ADDR    Strasse einer privaten Drehort-Anzeige (Adresse nicht oeffentlich) -- Anna hat sie angefragt, noch ohne Zusage
  TOTP    Lenas Zwei-Faktor-Geheimnis
  BESTELL Lenas Bestell-Historie (EquipMe-OrderHistory) an einer Anzeige von Anbieter 1 (B12 2026-10-27: stand in Profilen;
          seit B14 2026-10-28 sieht sie niemand mehr, auch Anbieter 1 nicht)
  SAMMLUNG Name von Lenas Anfrage-Sammlung (Cart) zu dieser Anzeige -- nur Anbieter 1 (B14: stand in Anbieter-Profilen)
  BESTAND Bestands-Verlauf der Anzeige (state_history, frueher "Name has rented ...") -- niemand (B14)
  MERKT   (Struktur) Lena hat die Anzeige gemerkt: user_favorite einer fremden Anzeige muss fehlen (B14)
Betrachter: Gast, Anna (Nutzerin 2, hat mit alldem nichts zu tun). Admins sehen absichtlich mehr -- nicht geprueft.

NUR LOKAL. Sichert die Datenbank vorher und stellt sie danach wieder her (auch nach einem Absturz).
Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/leak_probe.py
"""
import atexit
import os
import re
import sqlite3
import sys
import tempfile
from datetime import date, datetime, timezone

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


atexit.register(_restore)

from app import app, db  # noqa: E402
from config import limiter  # noqa: E402
from flask_jwt_extended import create_access_token  # noqa: E402
from models import (AccountTotp, Equipment, EquipmentOwner, Message, OwnerInbox, Report, Thread, User,  # noqa: E402
                    UserInbox)

limiter.enabled = False
SKIP_RULES = {'/uploads/<path:filename>', '/static/<path:filename>'}
LENA, ANNA, OWNER = 6, 2, 1

with app.app_context():
    lena = User.query.get(LENA)
    lena.phone, lena.phone_visibility = '+49 1111 TELKANARIE', 'private'
    lena.email_visibility = 'private'
    lena.date_of_birth = date(1999, 9, 9)
    eq = Equipment.query.filter_by(owner_id=OWNER, is_active=True).first()
    thread = Thread(subject='Kanarie', source='equipment', equipment_id=eq.id)
    db.session.add(thread)
    db.session.flush()
    db.session.add_all([UserInbox(user_id=LENA, thread_id=thread.id), OwnerInbox(owner_id=OWNER, thread_id=thread.id)])
    db.session.add(Message(thread_id=thread.id, sender_id=LENA, recipient_id=OWNER, user_type='user',
                           content='KANARIE-NACHRICHT-LENA'))
    # Von der Moderation entfernt: darf NIEMAND mehr lesen, auch Max als Empfaenger nicht (B4 2026-10-21)
    db.session.add(Message(thread_id=thread.id, sender_id=LENA, recipient_id=OWNER, user_type='user',
                           content='KANARIE-ENTFERNT', removed_by_moderation_at=datetime.utcnow()))
    db.session.add(Report(reporter_id=LENA, reporter_type='user', report_type='person', reported_owner_id=OWNER,
                          category='other', description='KANARIE-MELDUNG-LENA', status='pending'))
    from models import OrderHistory
    db.session.add(OrderHistory(equipment_id=eq.id, owner_id=OWNER, user_id=LENA, order_status='In-Progress',
                                order_details='KANARIE-BESTELLUNG-LENA', delivery_address='KANARIE-BESTELLADRESSE'))
    place = Equipment.query.filter(Equipment.listing_type == 'location', Equipment.is_community_owned.isnot(True),
                                   Equipment.is_active.is_(True)).first()
    if place:
        place.address = 'Kanarienweg 99'
        place.place_details = '{"address_public": false}'
        # Anna fragt den privaten Drehort an (noch nicht zugesagt): Adresse darf sie NICHT sehen (F6, 2026-10-21)
        from models import Cart, CartItem, RentalAgreement
        cart = Cart(user_id=ANNA, cart_name='Sonde', cart_status='open')
        db.session.add(cart)
        db.session.flush()
        item = CartItem(cart_id=cart.id, equipment_id=place.id, quantity=1)
        db.session.add(item)
        db.session.flush()
        db.session.add(RentalAgreement(cart_item_id=item.id, user_id=ANNA, owner_id=place.owner_id, agreement_status='in-progress',
                                       owner_decision='pending', user_decision='created',
                                       rental_start_date='2026-12-01', rental_end_date='2026-12-02'))
    # Ausleihe Lena <-> Max mit privaten Angaben (B3, 2026-10-21): nur die beiden sehen sie; die 1-Stern-Bewertung ist
    # doppelblind (Max hat noch nicht bewertet) -> auch Max sieht den Text noch nicht
    from models import (AgreementComment, Cart as _Cart, CartItem as _CartItem, ConditionReport, DamageClaim,
                        RentalAgreement as _RA, RentalChange, Review)
    lcart = _Cart(user_id=LENA, cart_name='KANARIE-SAMMLUNG', cart_status='open')
    db.session.add(lcart)
    db.session.flush()
    litem = _CartItem(cart_id=lcart.id, equipment_id=eq.id, quantity=1)
    db.session.add(litem)
    db.session.flush()
    lag = _RA(cart_item_id=litem.id, user_id=LENA, owner_id=OWNER, agreement_status='active', owner_decision='accept',
              user_decision='accept', rental_start_date='2026-11-01', rental_end_date='2026-11-03', delivery=True,
              delivery_address='KANARIE-LIEFERADRESSE')
    db.session.add(lag)
    db.session.flush()
    db.session.add_all([
        AgreementComment(agreement_id=lag.id, user_id=LENA, comment='KANARIE-KOMMENTAR'),
        DamageClaim(agreement_id=lag.id, reported_by='owner', description='KANARIE-SCHADEN'),
        ConditionReport(agreement_id=lag.id, phase='pickup', created_by='user', notes='KANARIE-ZUSTAND'),
        RentalChange(agreement_id=lag.id, proposed_by='user', note='KANARIE-AENDERUNG'),
        Review(agreement_id=lag.id, reviewer_type='user', user_id=LENA, owner_id=OWNER, review_stars=1,
               review_comment='KANARIE-KRITIK'),
    ])
    from models import EquipmentStateHistory, UserFavorite
    db.session.add(EquipmentStateHistory(equipment_id=eq.id, total_quantity=1, available_quantity=1, reserved_quantity=0,
                                         rented_quantity=0, maintenance_quantity=0, transit_quantity=0, damaged_quantity=0,
                                         previous_state='available', new_state='KANARIE-BESTAND'))
    if not UserFavorite.query.filter_by(user_id=LENA, equipment_id=eq.id).first():
        db.session.add(UserFavorite(user_id=LENA, equipment_id=eq.id))
    AccountTotp.query.filter_by(account_type='user', account_id=LENA).delete()
    db.session.add(AccountTotp(account_type='user', account_id=LENA, secret='KANARIETOTPGEHEIMAAAAAAAAAAAAAAA',
                               enabled_at=datetime.utcnow(), failed_count=0))
    db.session.commit()
    canaries = {
        'MSG': 'KANARIE-NACHRICHT-LENA', 'PHONE': 'TELKANARIE', 'REPORT': 'KANARIE-MELDUNG-LENA',
        'BIRTH': '1999-09-09', 'HASH': lena.email_hash, 'PWHASH': lena._password_hash[:20], 'MAIL': lena.email,
        'ADDR': 'Kanarienweg', 'TOTP': 'KANARIETOTPGEHEIM',
        'LIEFER': 'KANARIE-LIEFERADRESSE', 'KOMM': 'KANARIE-KOMMENTAR', 'SCHADEN': 'KANARIE-SCHADEN',
        'ZUSTAND': 'KANARIE-ZUSTAND', 'AENDER': 'KANARIE-AENDERUNG', 'KRITIK': 'KANARIE-KRITIK',
        'ENTFERNT': 'KANARIE-ENTFERNT', 'BESTELL': 'KANARIE-BESTELL', 'SAMMLUNG': 'KANARIE-SAMMLUNG',
        'BESTAND': 'KANARIE-BESTAND',
    }
    ids = sorted({1, 2, 3, 5, 6, 7, 12, eq.id, thread.id, (place.id if place else 1), lag.id,
                  Report.query.order_by(Report.id.desc()).first().id})
    eq_id, thread_id = eq.id, thread.id


def client(ident):
    c = app.test_client()
    if ident:
        with app.app_context():
            tok = create_access_token(identity=ident, additional_claims={
                'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
        c.set_cookie('access_token_cookie', tok)
    return c


VIEWERS = {'Gast': client(None), 'Anna': client({'id': ANNA, 'role': 'user', 'is_super_admin': False}),
           # Max = Anbieter 1, Gegenueber von Lena (Gespraech, Ausleihen): darf die Nachricht sehen, private Felder nie
           'Max': client({'id': OWNER, 'role': 'owner', 'is_super_admin': False})}
# ADDR: Max ist Anbieter der privaten Drehort-Anzeige (sieht eigene Adresse); SAMMLUNG: Anfrage zu seiner Anzeige
ALLOWED = {'Max': {'MSG', 'ADDR', 'LIEFER', 'KOMM', 'SCHADEN', 'ZUSTAND', 'AENDER', 'SAMMLUNG'}}
OWN_OWNER_IDS = {'Gast': set(), 'Anna': {4}, 'Max': {OWNER}}   # Anbieter-Konten, deren Anzeigen die Person verwaltet


def foreign_favorites(node, own):
    """MERKT: Anzeigen anderer mit nicht-leerer Merk-Liste (wer hat sie gemerkt?) -- darf es nicht geben."""
    if isinstance(node, dict):
        if 'listing_type' in node and node.get('user_favorite') and node.get('owner_id') not in own:
            return True
        return any(foreign_favorites(v, own) for v in node.values())
    if isinstance(node, list):
        return any(foreign_favorites(v, own) for v in node)
    return False


def urls(rule):
    if '<' not in rule:
        return [rule]
    out = []
    for i in ids:
        u = re.sub(r'<int:\w+>', str(i), rule)
        u = re.sub(r'<string:postal_code>', '80331', u)
        u = re.sub(r'<(?:string:)?\w+>', 'x', u)
        out.append(u)
        if '<int:' not in rule:
            break
    return out


hits, calls, errors = [], 0, []
for rule in sorted(r.rule for r in app.url_map.iter_rules() if 'GET' in r.methods):
    if rule in SKIP_RULES:
        continue
    for url in urls(rule):
        for name, c in VIEWERS.items():
            calls += 1
            try:
                r = c.get(url)
            except Exception as exc:  # noqa: BLE001  (wie live: unbehandelter Fehler = 500)
                errors.append(f'{name} {url} -> {type(exc).__name__}: {str(exc)[:80]}')
                with app.app_context():
                    db.session.rollback()
                continue
            if r.status_code >= 500:
                errors.append(f'{name} {url} -> {r.status_code}')
            body = r.get_data(as_text=True)
            if 'user_favorite' in body and r.is_json and foreign_favorites(r.get_json(silent=True), OWN_OWNER_IDS[name]):
                hits.append(f'MERKT  {name:5} {url}')
            for key, value in canaries.items():
                if key in ALLOWED.get(name, ()):
                    continue
                if value and value in body and '--pfade' in sys.argv:
                    try:
                        import json as _json
                        def _paths(n, p=''):
                            if isinstance(n, dict):
                                for k, v in n.items():
                                    yield from _paths(v, f'{p}.{k}')
                            elif isinstance(n, list):
                                for v in n:
                                    yield from _paths(v, p + '[]')
                            elif isinstance(n, str) and value in n:
                                yield p
                        print(f'    {key} {name} {url}: {sorted(set(_paths(_json.loads(body))))[:3]}')
                    except ValueError:
                        pass
                if value and value in body:
                    # Eigene Daten zaehlen nicht: Lena ist hier nie Betrachterin
                    hits.append(f'{key:6} {name:5} {url}')

# Login-Antwort (eigener Weg, ohne automatische Schutzschicht): Max meldet sich an
with app.app_context():
    owner = EquipmentOwner.query.get(OWNER)
    owner.password_hash = 'Sonde Passwort fuer Max und Lena'
    owner.email_verified_at = owner.email_verified_at or datetime.utcnow()
    max_mail = owner.email
    linked = User.query.filter_by(email_hash=owner.email_hash).first()
    if linked:
        linked.password_hash = 'Sonde Passwort fuer Max und Lena'
    db.session.commit()
r = app.test_client().post('/login', json={'email': max_mail, 'password': 'Sonde Passwort fuer Max und Lena'})
calls += 1
for key, value in canaries.items():
    if key not in ALLOWED['Max'] and value and value in r.get_data(as_text=True):
        hits.append(f'{key:6} Max   POST /login (Antwort)')

print(f'{calls} Aufrufe.')
if errors:
    print(f'\n{len(errors)} Serverfehler (500):')
    for e in sorted(set(errors)):
        print('  ' + e)
if hits:
    print(f'\n{len(hits)} LECKS:')
    for h in sorted(set(hits)):
        print('  ' + h)
else:
    print('Keine Lecks gefunden.')
sys.exit(1 if hits or errors else 0)
