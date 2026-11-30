#!/usr/bin/env python3
"""Vertrags-Reihe: fragt so an wie der ECHTE Client (5.11.2026). NUR LOKAL, sichert/stellt die DB wieder her.

Hintergrund: Die Haertung vom 4.11. (core/inputs, "nur ganze Zahlen") liess "Direkt anfragen" live mit 404 scheitern und machte
"Nachricht an Anbieter" auf der Anbieter-Seite zu einem 400. Grund: der Client schickt Nummern aus der Adresszeile (useParams)
als TEXT ("3", nicht 3). Die anderen Reihen fragten mit Zahlen an und sahen das nicht -- erst der Blick in den Browser.
Diese Reihe haelt fest, was der Client wirklich schickt (siehe client/src: ProductDisplay -> DirectBookingModal/AddToCartModal/ContactModal,
OwnerDisplay -> ContactModal, UserProfile):
  - Text-Nummern gelten wie Zahlen:  Direktanfrage, Nachricht starten (Empfaenger, Anzeige, Unterhaltung), Sammel-Aktion, Blockieren, Warenkorb
  - Unsinn bleibt abgelehnt: true, 3.5, "abc", " 3", "3e0", "-3", "", Liste, Objekt, "٣" (arabische Ziffer), zu lang
  - Gleiche Antwort fuer Zahl und Text (keine stille Abweichung wie "Frage zu einer Anzeige" wird zur normalen Anfrage)
Aufruf (im Ordner EquipMe/server/):  ./venv311/bin/python ../tools/client_contract_check.py
"""
import atexit
import os
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta, timezone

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

from app import app  # noqa: E402
from config import limiter  # noqa: E402
from flask_jwt_extended import create_access_token, get_csrf_token  # noqa: E402

from core.inputs import record_id  # noqa: E402

limiter.enabled = False
results = []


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


def post(who, path, body):
    c, h = who
    return c.post(path, json=body, headers=h)


print('\n== record_id: was als Nummer gilt ==')
for value, want in [(3, 3), ('3', 3), ('0003', 3), (2 ** 31 - 1, 2 ** 31 - 1), ('2147483647', 2 ** 31 - 1)]:
    check(f'record_id({value!r}) = {want}', record_id(value) == want, record_id(value))
for value in [True, False, None, '', ' 3', '3 ', '3.5', 3.5, 3.0, '3e0', '-3', -3, 0, '0', 'abc', '٣', '３', [3], {'a': 3}, 2 ** 31, '2147483648', '1' * 11]:
    check(f'record_id({value!r}) = None', record_id(value) is None, record_id(value))

anna = client('user', 2)        # Mieterin (Nutzer-Konto)
paul = client('user', 11)       # zweite Mieterin/ein zweiter Mieter fuer den Vergleich Zahl <-> Text (siehe Testwelt)
max_owner = client('owner', 1)  # Anbieter Max
ITEM = 3                        # Canon C70, gehoert Max, keine Institution
day = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)


def booking(equipment_id, start_in, days=2, **extra):
    start = day + timedelta(days=start_in)
    return {'equipment_id': equipment_id, 'user_id': 2, 'owner_id': 1, 'quantity': 1, 'delivery': False, 'delivery_address': 'Abholung',
            'rental_start_date': start.strftime('%Y-%m-%dT%H:%M:%S.000Z'),
            'rental_end_date': (start + timedelta(days=days)).strftime('%Y-%m-%dT%H:%M:%S.000Z'), **extra}


print('\n== Direktanfrage: Anzeige-Nummer als Text (ProductDisplay -> DirectBookingModal: equipment_id = id aus der Adresszeile) ==')
r_int = post(anna, '/direct/booking', booking(ITEM, 40))
r_text = post(anna, '/direct/booking', booking(str(ITEM), 50))
check('Zahl: 201', r_int.status_code == 201, (r_int.status_code, r_int.get_json()))
check('TEXT "3": 201 wie bei der Zahl (vorher 404 "Anzeige nicht gefunden" -- Anfragen live kaputt)', r_text.status_code == 201, (r_text.status_code, r_text.get_json()))
for bad in (True, 3.5, 'abc', ' 3', '3e0', '-3', '', [3], {'id': 3}, '٣', 2 ** 31, 10 ** 30, None):
    r = post(anna, '/direct/booking', booking(bad, 60))
    check(f'equipment_id {bad!r}: 404 (10**30: 400 vom Eingabe-Waechter; nie 201, nie 500)', r.status_code in ((400, 404) if bad == 10 ** 30 else (404,)), (r.status_code, r.get_data(as_text=True)[:100]))

print('\n== Nachricht starten (ContactModal): Empfaenger, Anzeige, Unterhaltung als Text ==')
r_prof = post(anna, '/thread/start', {'recipient_id': '1', 'recipient_type': 'owner', 'content': 'Hallo (Profil, Text-Nummer)', 'source': 'profile'})
check('Anbieter-Seite /equipment_owner/<id>: recipient_id "1" -> 201 (vorher 400 "Empfänger fehlt oder ist ungültig")', r_prof.status_code == 201, (r_prof.status_code, r_prof.get_json()))
r_eq_text = post(paul, '/thread/start', {'recipient_id': 1, 'recipient_type': 'owner', 'content': 'Frage zur Anzeige (Text)', 'source': 'equipment', 'equipment_id': str(ITEM)})
r_eq_int = post(client('user', 9), '/thread/start', {'recipient_id': 1, 'recipient_type': 'owner', 'content': 'Frage zur Anzeige (Zahl)', 'source': 'equipment', 'equipment_id': ITEM})
check('Anzeige-Seite: equipment_id "3" -> 201', r_eq_text.status_code == 201, (r_eq_text.status_code, r_eq_text.get_json()))
a, b = r_eq_text.get_json() or {}, r_eq_int.get_json() or {}
check('Text-Nummer und Zahl geben dieselbe Antwort-Art: beides "Frage zu einer Anzeige" (nicht still eine Profil-Anfrage mit Nachrichtenanfrage)',
      a.get('source') == b.get('source') == 'equipment', {k: (a.get(k), b.get(k)) for k in ('source', 'is_request')})
thread_id = (r_prof.get_json() or {}).get('thread_id')
r_reply = post(anna, '/thread/start', {'recipient_id': '1', 'recipient_type': 'owner', 'content': 'Antwort', 'thread_id': str(thread_id), 'source': 'profile'}) if thread_id else None
check('Antwort mit thread_id als Text -> 201', r_reply is not None and r_reply.status_code == 201, r_reply and (r_reply.status_code, r_reply.get_json()))
r_user = post(anna, '/thread/start', {'recipient_id': '9', 'recipient_type': 'user', 'content': 'Hallo Nutzer', 'source': 'profile'})
check('Nutzer-Seite: recipient_id "9" (Nutzer) -> 201', r_user.status_code == 201, (r_user.status_code, r_user.get_json()))
for bad in (True, 2.5, 'x', ' 1', '', [1], {'a': 1}, '٣', 0, '-1'):
    r = post(anna, '/thread/start', {'recipient_id': bad, 'recipient_type': 'owner', 'content': 'x'})
    check(f'recipient_id {bad!r}: 400', r.status_code == 400, (r.status_code, r.get_data(as_text=True)[:80]))
r = post(anna, '/thread/start', {'recipient_id': 1, 'recipient_type': 'owner', 'content': 'x', 'thread_id': 'abc'})
check('thread_id "abc": 400', r.status_code == 400, r.status_code)
r = post(anna, '/thread/start', {'recipient_id': 1, 'recipient_type': 'owner', 'content': 'x', 'thread_id': True})
check('thread_id true: 400', r.status_code == 400, r.status_code)

print('\n== Sammel-Aktion und Blockieren mit Text-Nummern ==')
if thread_id:
    r = post(anna, '/threads/bulk', {'thread_ids': [str(thread_id)], 'action': 'read'})
    check('threads/bulk mit ["<Nummer>"] -> 200', r.status_code == 200, (r.status_code, r.get_json()))
    r = post(anna, '/threads/bulk', {'thread_ids': [str(thread_id), True], 'action': 'read'})
    check('threads/bulk mit true in der Liste -> 400', r.status_code == 400, r.status_code)
r = post(anna, '/blocks', {'target_type': 'user', 'target_id': '9'})
check('Blockieren: target_id "9" -> 200/201', r.status_code in (200, 201), (r.status_code, r.get_json()))
r = post(anna, '/blocks', {'target_type': 'user', 'target_id': True})
check('Blockieren: target_id true -> 400', r.status_code == 400, r.status_code)

print('\n== Warenkorb (AddToCartModal: equipment_id = id aus der Adresszeile) ==')
cart = post(anna, '/carts', {'total': 0, 'cart_name': 'Vertrag', 'cart_status': 'ACTIVE', 'created_at': datetime.utcnow().isoformat() + 'Z', 'user_id': 2})
cart_id = (cart.get_json() or {}).get('id')
check('Warenkorb anlegen', cart.status_code == 201 and cart_id, (cart.status_code, cart.get_json()))
if cart_id:
    r = post(anna, f'/cart/{cart_id}', {'rental_length': 2, 'rental_rate': 'daily', 'quantity': 1, 'equipment_id': str(ITEM)})
    check('Zur Anfrage hinzufuegen mit equipment_id "3" -> 201', r.status_code == 201, (r.status_code, r.get_json()))
    r = post(anna, f'/cart/{cart_id}', {'rental_length': 2, 'rental_rate': 'daily', 'quantity': 1, 'equipment_id': True})
    check('… equipment_id true -> 404/400 (nie 201)', r.status_code in (400, 404), r.status_code)

print(f"\n{sum(results)}/{len(results)} OK")
sys.exit(0 if all(results) else 1)
