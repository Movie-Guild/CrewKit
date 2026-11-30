#!/usr/bin/env python3
"""Anfrage- und Verleih-Zyklus end-to-end pruefen -- der Kern der Plattform (2026-10-05).

Spielt jeden Weg so durch, wie die Oberflaeche ihn ausloest, und prueft nach jedem Schritt,
was BEIDE Seiten sehen: Glocke (/my/notifications), Liste der Ausleihen (/check_session),
Nachrichten (/my/threads) und Status. Wege:
  A  Direktanfrage, Beta ohne Online-Zahlung (Zusage -> sofort bestaetigt)
  H  Kommentare, Rueckgabe, Abschluss, Bestand
  C/D Drehort-Anzeige, Ablehnen durch den Anbieter (+ E-Mail)
  K  Zurueckziehen und Loeschen durch die Mieterin
  I  Doppelbuchung verhindern (Zeitraum-Pruefung)
  J  Pruefungen beim Anfragen (eigene Anzeige, Vergangenheit, Zeitzone, geblockte Tage)
  B  Anfrage-Korb inkl. Sicherheit (fremde Positionen, nur erlaubte Felder)
  N  Schaden melden
  E  Nutzer-Konto mit eigenen Anzeigen: Anfragen + Nachrichten ueber beide Konten
  F  Projekt: fremdes Equipment/Drehort fuer Drehtage, Ablehnen, erneut anfragen
  G  Projekt: EIGENES Equipment (Fehlerbericht des Nutzers 2026-10-05)
  Q  Projekt-Anfrage mit dem Anbieter-Konto eingeloggt
  X  Projektverlaengerung

NUR LOKAL. Sichert die Datenbank vorher und stellt sie am Ende wieder her.
Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/rental_check.py
"""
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

from app import app  # noqa: E402
from config import limiter  # noqa: E402
from flask_jwt_extended import create_access_token, get_csrf_token  # noqa: E402

limiter.enabled = False
results = []


def check(label, cond, detail=''):
    cond = bool(cond)
    results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {str(detail)[:300]}'))


class Person:
    def __init__(self, name, kind, pid):
        self.name, self.kind, self.pid = name, kind, pid
        self.c = app.test_client()
        with app.app_context():
            tok = create_access_token(identity={'id': pid, 'role': kind, 'is_super_admin': False},
                                      additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
            self.h = {'X-CSRF-TOKEN': get_csrf_token(tok)}
        self.c.set_cookie('access_token_cookie', tok)

    def get(self, path):
        return self.c.get(path)

    def post(self, path, body=None):
        return self.c.post(path, json=body or {}, headers=self.h)

    def patch(self, path, body=None):
        return self.c.patch(path, json=body or {}, headers=self.h)

    def notes(self):
        return [f"{n['title']} | {n['body']}" for n in (self.get('/my/notifications').json or [])]

    def create_org(self, name, kind, city='Köln'):
        """Institution seit 2026-10-19 nur per Bewerbung + Freigabe durch CrewKit-Admin (routes/orgs.py)."""
        body = {'name': name, 'kind': kind, 'city': city, 'street': 'Teststraße 1', 'postal_code': '50667',
                'state': 'Nordrhein-Westfalen', 'description': 'Testbewerbung fuer den Ausleih-Check mit genug Text.',
                'contact_role': 'Leitung', 'contact_email': 'leitung@test-institution.de', 'expected_members': 10,
                'expected_items': 5, 'lending': 'both', 'confirm': True}
        r = self.post('/orgs', body)
        if r.status_code != 201:
            return r.status_code, r.json or {}
        with app.app_context():
            from models import User as _UA
            admin_id = _UA.query.filter_by(is_admin=True).first().id
        Person('Admin', 'admin', admin_id).patch(f"/admin/org-applications/{r.json['id']}", {'action': 'approve'})
        with app.app_context():
            from models import Organization as _Org
            slug = _Org.query.get(r.json['id']).slug
        return 201, self.get(f'/orgs/{slug}').json or {}

    def session(self):
        return (self.get('/check_session').json or {}).get('details') or {}

    def outgoing_ids(self):
        s = self.session()
        return {a['id'] for cart in s.get('cart') or [] for item in cart.get('cart_item') or [] for a in item.get('agreements') or []}

    def incoming_ids(self):
        s = self.session()
        src = s.get('agreements') if self.kind == 'owner' else s.get('incoming_agreements')
        return {a['id'] for a in src or []}

    def thread_subjects(self):
        return [t.get('subject') or '' for t in (self.get('/my/threads').json or [])]


def new_notes(person, before):
    return [n for n in person.notes() if n not in before]


def make_equipment(owner, owner_id, name, *, listing_type='equipment', daily_eur=0):
    r = owner.post('/equipment', {
        'name': name, 'type': 'Kamera' if listing_type == 'equipment' else 'Drehort', 'make': 'Test', 'model': 'X1',
        'description': 'Testanzeige', 'state': 'NRW', 'city': 'Düsseldorf', 'postal_code': '40213',
        'address': 'Teststraße 1', 'owner_id': owner_id, 'listing_type': listing_type,
        'totalQuantity': 1, 'availableQuantity': 1, 'purchase_price': 500, 'purchase_year': 2022,
        'condition_grade': 'B',
    })
    assert r.status_code == 201, (r.status_code, r.json)
    eid = r.json['equipment']['id']
    owner.post('/equipment/price', {'equipment_id': eid, 'hourly_rate': 0, 'daily_rate': daily_eur,
                                    'weekly_rate': 0, 'promo_rate': 0})
    return eid


def days(n):
    return (date.today() + timedelta(days=n)).isoformat() + 'T00:00:00.000Z'


import core.rental_flow as _flow  # noqa: E402
from models import EquipmentBlockedDate, EquipmentStatus, Message, RentalAgreement, ThreadParticipant  # noqa: E402
from config import db  # noqa: E402

import core.mail as _mail_mod  # noqa: E402
_REAL_SEND_EMAIL = _mail_mod.send_email   # Original fuer den Betreff-Test (ORGFIX)
SENT = []   # abgefangene E-Mails (nichts geht wirklich raus)
_flow.send_email = lambda to, subject, body: SENT.append((to, subject))


def mails_to(email_start):
    return [subj for to, subj in SENT if to.lower().startswith(email_start)]


def stock(eid):
    with app.app_context():
        st = EquipmentStatus.query.filter_by(equipment_id=eid).order_by(EquipmentStatus.id.desc()).first()
        return (st.total_quantity, st.available_quantity, st.reserved_quantity, st.rented_quantity) if st else None


def status_of(ag):
    with app.app_context():
        a = RentalAgreement.query.get(ag)
        return a.agreement_status if a else None


def summary(person):
    return person.get('/my/rentals/summary').json or {}


def todo_ids(person, kind=None):
    return {t['agreement_id'] for t in summary(person).get('todo', []) if kind is None or t['kind'] == kind}


def book(person, uid, eid, a, b, quantity=1, **extra):
    # rules_accepted=True als Standard: Geraete von Institutionen mit Regeln verlangen den Haken "Regeln gelesen" (I27); die Pruefung dazu steht eigens weiter unten
    return person.post('/direct/booking', {'equipment_id': eid, 'user_id': uid, 'rental_start_date': days(a),
                                           'rental_end_date': days(b), 'quantity': quantity, 'rules_accepted': True, **extra})


def accept_both(owner, renter, ag):
    r1 = owner.patch(f'/rental/agreements/{ag}', {'owner_decision': 'accept'})
    r2 = renter.patch(f'/rental/agreements/{ag}', {'user_decision': 'accept'})
    return r1, r2


try:
    max_ = Person('Max (Anbieter-Konto)', 'owner', 1)
    lena = Person('Lena', 'user', 6)
    anna = Person('Anna (Nutzer mit Anbieter-Konto 4)', 'user', 2)
    anna_owner = Person('Anna als Anbieter-Konto 4', 'owner', 4)
    Kira = Person('Kira', 'user', 7)
    with app.app_context():
        from models import EquipmentOwner, User
        MAX_MAIL = EquipmentOwner.query.get(1).email.lower()[:4]
        LENA_MAIL = User.query.get(6).email.lower()[:4]

    cam = make_equipment(max_, 1, 'Prüfkamera kostenlos')
    loc = make_equipment(max_, 1, 'Prüf-Drehort Hinterhof', listing_type='location')
    anna_cam = make_equipment(anna, 4, 'Annas Tonangel')

    print('\n== A: Direktanfrage (Anbieter Max <- Lena), Beta ohne Online-Zahlung ==')
    before_max, before_lena = max_.notes(), lena.notes()
    r = book(lena, 6, cam, 5, 7)
    check('Lena fragt an -> 201', r.status_code == 201, (r.status_code, r.json))
    ag = (r.json or {}).get('id')
    check('Max: Glocke „Neue Anfrage“', any('Neue Anfrage' in n for n in new_notes(max_, before_max)), new_notes(max_, before_max))
    check('Max: E-Mail „Neue Anfrage“', any('Neue Anfrage' in m for m in mails_to(MAX_MAIL)), SENT[-3:])
    check('Max: Anfrage in seiner Liste', ag in max_.incoming_ids(), max_.incoming_ids())
    check('Max: Zahl am Reiter „Anfragen“ (neue Anfrage)', ag in todo_ids(max_, 'incoming'), summary(max_))
    _t = next((t for t in summary(max_).get('todo', []) if t['agreement_id'] == ag), {})
    check('Max: „zu tun“ verlinkt Lenas Profil (user/6)', (_t.get('other_type'), _t.get('other_id')) == ('user', 6), _t)
    check('Lena: Anfrage in ihrer Liste', ag in lena.outgoing_ids(), lena.outgoing_ids())
    check('Lena: noch nichts zu tun', ag not in todo_ids(lena), summary(lena))
    r = max_.patch(f'/rental/agreements/{ag}', {'owner_decision': 'accept'})
    check('Max nimmt an -> 2xx (kein Serverfehler)', r.status_code in (200, 202), (r.status_code, r.get_data(as_text=True)[:200]))
    check('Lena: Glocke „angenommen“', any('angenommen' in n.lower() for n in new_notes(lena, before_lena)), new_notes(lena, before_lena))
    check('Lena: Zahl am Reiter (bitte bestätigen)', ag in todo_ids(lena, 'confirm'), summary(lena))
    check('Max: Anfrage nicht mehr „zu tun“', ag not in todo_ids(max_), summary(max_))
    before_max, before_lena = max_.notes(), lena.notes()
    r = lena.patch(f'/rental/agreements/{ag}', {'user_decision': 'accept'})
    check('Lena bestätigt -> Ausleihe steht (active, Beta)', r.status_code == 202 and (r.json or {}).get('agreement_status') == 'active', (r.status_code, r.json and r.json.get('agreement_status')))
    check('Max: Glocke „Ausleihe bestätigt“', any('bestätigt' in n for n in new_notes(max_, before_max)), new_notes(max_, before_max))
    check('Lena: Glocke „Ausleihe bestätigt“', any('bestätigt' in n for n in new_notes(lena, before_lena)), new_notes(lena, before_lena))
    check('Bestand: 1 verliehen, 0 verfügbar', stock(cam)[1:] == (0, 0, 1), stock(cam))
    check('Lena: laufende Ausleihe in der Übersicht', any(x['agreement_id'] == ag for x in summary(lena).get('active', [])), summary(lena))
    _x = next((x for x in summary(lena).get('active', []) if x['agreement_id'] == ag), {})
    check('Lena: Übersicht verlinkt Max (Anbieter-Konto 1)', (_x.get('other_type'), _x.get('other_id')) == ('owner', 1) and 'other_linked_user_id' in _x, _x)
    r = lena.patch(f'/rental/agreements/{ag}', {'user_decision': 'decline'})
    check('nach Bestätigung: Absagen per Knopf gesperrt (409)', r.status_code == 409, r.status_code)

    print('\n== H: Kommentar, Rückgabe, Abschluss ==')
    before_max = max_.notes()
    r = lena.post(f'/rental/agreements/{ag}/messages', {'content': 'Hole sie Freitag ab!'})
    check('Lena schreibt zur Ausleihe -> 201', r.status_code == 201, r.status_code)
    check('Max: Glocke „neue Nachricht zur Ausleihe“', any('nachricht' in n.lower() for n in new_notes(max_, before_max)), new_notes(max_, before_max))
    r = lena.post('/rental/comment', {'agreement_id': ag, 'origin': 'user', 'comment': 'alt'})
    check('Alter Kommentar-Weg ist weg (404, B14)', r.status_code == 404, r.status_code)
    before_max, before_lena = max_.notes(), lena.notes()
    r1 = lena.patch(f'/rental/agreements/{ag}/confirm-return')
    check('Max: Glocke „Rückgabe bestätigen“', any('Rückgabe' in n for n in new_notes(max_, before_max)), new_notes(max_, before_max))
    check('Max: Rückgabe in „zu tun“', ag in todo_ids(max_, 'return'), summary(max_))
    r2 = max_.patch(f'/rental/agreements/{ag}/confirm-return')
    check('beide bestätigen Rückgabe -> abgeschlossen', r1.status_code == 200 and r2.status_code == 200 and status_of(ag) == 'completed', (r1.status_code, r2.status_code, status_of(ag)))
    check('Lena: Glocke „abgeschlossen“ (+ Bitte um Bewertung)', any('abgeschlossen' in n.lower() for n in new_notes(lena, before_lena)), new_notes(lena, before_lena))
    check('Bestand nach Rückgabe wieder frei', stock(cam)[1:] == (1, 0, 0), stock(cam))
    r = lena.c.delete(f'/rental/agreements/{ag}/user', headers=lena.h)
    check('abgeschlossene Ausleihe nicht löschbar (409)', r.status_code == 409, r.status_code)

    print('\n== C/D: Drehort anfragen, Anbieter lehnt ab ==')
    before_lena = lena.notes()
    SENT.clear()
    r = book(lena, 6, loc, 10, 11)
    ag2 = (r.json or {}).get('id')
    check('Drehort anfragen -> 201', r.status_code == 201, (r.status_code, r.json))
    r = max_.patch(f'/rental/agreements/{ag2}', {'owner_decision': 'decline'})
    check('Max lehnt ab -> 2xx', r.status_code in (200, 202) and status_of(ag2) == 'Owner has DECLINED this agreement', (r.status_code, status_of(ag2)))
    check('Lena: Glocke „abgelehnt“', any('abgelehnt' in n.lower() for n in new_notes(lena, before_lena)), new_notes(lena, before_lena))
    check('Lena: E-Mail „abgelehnt“', any('abgelehnt' in m.lower() for m in mails_to(LENA_MAIL)), SENT)
    check('Bestand Drehort unverändert', stock(loc)[1:] == (1, 0, 0), stock(loc))

    print('\n== K: Zurückziehen und Löschen durch die Mieterin ==')
    before_max = max_.notes()
    ag5 = book(lena, 6, loc, 12, 12).json.get('id')
    r = lena.patch(f'/rental/agreements/{ag5}', {'user_decision': 'decline'})
    check('Lena zieht zurück -> „User has DECLINED“', status_of(ag5) == 'User has DECLINED this agreement', status_of(ag5))
    check('Max: Glocke „zurückgezogen“', any('zurückgezogen' in n for n in new_notes(max_, before_max)), new_notes(max_, before_max))
    before_max = max_.notes()
    ag6 = book(lena, 6, loc, 13, 13).json.get('id')
    r = lena.c.delete(f'/rental/agreements/{ag6}/user', headers=lena.h)
    check('Lena löscht offene Anfrage -> 204', r.status_code == 204 and status_of(ag6) is None, r.status_code)
    check('Max: Glocke „zurückgezogen“ (Löschen)', sum('zurückgezogen' in n for n in new_notes(max_, before_max)) >= 1, new_notes(max_, before_max))
    r = Kira.c.delete(f'/rental/agreements/{ag5}/user', headers=Kira.h)
    check('Fremde können nicht löschen (403)', r.status_code == 403, r.status_code)

    print('\n== I: Doppelbuchung verhindern ==')
    agK = book(Kira, 7, cam, 30, 32).json.get('id')
    accept_both(max_, Kira, agK)
    check('Kira: Kamera Tag 30–32 bestätigt', status_of(agK) == 'active', status_of(agK))
    r = book(lena, 6, cam, 31, 33)
    check('Lena: überschneidender Zeitraum -> 400 „schon verliehen“', r.status_code == 400 and 'verliehen' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    r = book(lena, 6, cam, 40, 41)
    check('Lena: anderer Zeitraum geht -> 201', r.status_code == 201, (r.status_code, r.json))
    agL1 = book(lena, 6, cam, 50, 51).json.get('id')
    agK2 = book(Kira, 7, cam, 50, 52).json.get('id')
    check('zwei offene Anfragen für denselben Zeitraum sind erlaubt', agL1 and agK2, (agL1, agK2))
    accept_both(max_, lena, agL1)
    r = max_.patch(f'/rental/agreements/{agK2}', {'owner_decision': 'accept'})
    check('Zweite Zusage für denselben Zeitraum -> 409', r.status_code == 409 and status_of(agK2) == 'in-progress', (r.status_code, r.json, status_of(agK2)))

    print('\n== J: Prüfungen beim Anfragen ==')
    r = book(anna, 2, anna_cam, 3, 4)
    check('eigene Anzeige anfragen -> 400', r.status_code == 400 and 'eigene' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    r = book(lena, 6, cam, -5, -3)
    check('Zeitraum in der Vergangenheit -> 400', r.status_code == 400, (r.status_code, r.json))
    r = book(lena, 6, cam, 60, 58)
    check('Ende vor Start -> 400', r.status_code == 400, (r.status_code, r.json))
    r = lena.post('/direct/booking', {'equipment_id': cam, 'user_id': 6, 'rental_start_date': (date.today() + timedelta(days=1)).isoformat() + 'T00:00:00+02:00',
                                      'rental_end_date': (date.today() + timedelta(days=1)).isoformat() + 'T00:00:00+02:00'})
    check('Morgen (deutsche Zeit, als UTC gesendet) ist nicht „Vergangenheit“', r.status_code == 201, (r.status_code, r.json))
    max_.post(f'/equipment/{cam}/blocked-dates', {'start_date': (date.today() + timedelta(days=70)).isoformat(),
                                                  'end_date': (date.today() + timedelta(days=71)).isoformat(), 'reason': 'Wartung'})
    r = book(lena, 6, cam, 69, 70)
    check('geblockter Tag -> 400 „nicht verfügbar“', r.status_code == 400 and 'nicht verfügbar' in (r.json or {}).get('error', ''), (r.status_code, r.json))

    print('\n== B: Anfrage-Korb ==')
    cart = Kira.post('/carts', {'cart_name': 'Kurzfilm', 'cart_status': 'active', 'user_id': 7}).json
    before_stock = stock(loc)
    r = Kira.post(f"/cart/{cart['id']}", {'equipment_id': loc, 'quantity': 1, 'rental_rate': 'daily', 'rental_length': 2})
    item_id = (r.json or {}).get('id')
    check('Position in den Korb -> 201', r.status_code == 201, (r.status_code, r.json))
    check('Hineinlegen reserviert nichts (blockiert keine anderen Tage)', stock(loc) == before_stock, (before_stock, stock(loc)))
    before_max = max_.notes()
    r = Kira.post('/rental/agreements', {'rules_accepted': True, 'cart_id': cart['id'], 'cart_item_id': item_id, 'equipment_id': loc,
                                         'rental_start_date': days(80), 'rental_end_date': days(81), 'user_id': 6})
    agB = (r.json or {}).get('id')
    check('Anfrage aus dem Korb -> 201', r.status_code == 201, (r.status_code, r.json))
    check('Mieter kommt aus dem Korb, nicht vom Browser', (r.json or {}).get('user_id') == 7, (r.json or {}).get('user_id'))
    check('Max: Glocke (Korb-Anfrage)', any('Neue Anfrage' in n for n in new_notes(max_, before_max)), new_notes(max_, before_max))
    lena_cart = lena.post('/carts', {'cart_name': 'x', 'cart_status': 'active', 'user_id': 6}).json
    r = lena.patch(f"/cart/{lena_cart['id']}/item/{item_id}", {'quantity': 3})
    check('fremde Korb-Position über den eigenen Korb ändern -> 404', r.status_code == 404, r.status_code)
    r = lena.patch(f"/cart/{lena_cart['id']}", {'cart_item_id': item_id, 'price_cents_at_addition': 1})
    check('fremde Position über PATCH /cart/<id> -> 404', r.status_code == 404, r.status_code)
    r = Kira.patch(f"/cart/{cart['id']}/item/{item_id}", {'rental_length': 3, 'price_cents_at_addition': 1, 'equipment_id': cam})
    with app.app_context():
        from models import CartItem
        ci = CartItem.query.get(item_id)
        ok = ci.rental_length == 3 and ci.price_cents_at_addition != 1 and ci.equipment_id == loc
    check('eigene Position: nur Dauer/Menge änderbar, Preis/Gerät nicht', r.status_code == 202 and ok, (r.status_code, r.json))
    max_.patch(f'/rental/agreements/{agB}', {'owner_decision': 'accept'})
    r = Kira.patch(f"/cart/{cart['id']}/item/{item_id}", {'quantity': 1, 'rental_length': 9})
    check('nach Zusage keine Änderung mehr (409)', r.status_code == 409, r.status_code)
    r = anna.post('/carts', {'cart_name': 'eigen', 'cart_status': 'active', 'user_id': 2})
    r = anna.post(f"/cart/{r.json['id']}", {'equipment_id': anna_cam, 'quantity': 1, 'rental_rate': 'daily', 'rental_length': 1})
    check('eigene Anzeige in den Korb -> 400', r.status_code == 400, (r.status_code, r.json))
    before_max = max_.notes()
    r = Kira.c.delete(f'/cart/item/{item_id}', headers=Kira.h)
    check('Position mit offener Anfrage entfernen -> 204 + Anfrage weg', r.status_code == 204 and status_of(agB) is None, (r.status_code, status_of(agB)))
    check('Max: Glocke „zurückgezogen“ (Korb)', any('zurückgezogen' in n for n in new_notes(max_, before_max)), new_notes(max_, before_max))
    r = Kira.c.delete(f"/user/7/cart/{(Kira.session().get('cart') or [{}])[0].get('id')}", headers=Kira.h)
    check('Korb mit laufender Ausleihe nicht löschbar (409)', r.status_code == 409, (r.status_code, r.json))

    print('\n== N: Schaden melden ==')
    before_max = max_.notes()
    r = Kira.post('/damage-claims', {'agreement_id': agK, 'description': 'Kratzer am Display'})
    check('Schaden vor der Übergabe -> 409 (F48)', r.status_code == 409, (r.status_code, r.json))
    Kira.post(f'/rental/agreements/{agK}/handover')
    r = Kira.post('/damage-claims', {'agreement_id': agK, 'description': 'Kratzer am Display'})
    check('Kira meldet Schaden -> 201', r.status_code == 201, (r.status_code, r.json))
    check('Max: Glocke „Schaden gemeldet“', any('Schaden' in n for n in new_notes(max_, before_max)), new_notes(max_, before_max))
    Kira.patch(f'/rental/agreements/{agK}/confirm-return')
    max_.patch(f'/rental/agreements/{agK}/confirm-return')
    check('offener Schadensfall: Ausleihe bleibt bis zur Klärung offen', status_of(agK) == 'active', status_of(agK))

    print('\n== E: Nutzer-Konto mit eigenen Anzeigen bekommt Anfrage ==')
    before_anna = anna.notes()
    r = book(Kira, 7, anna_cam, 3, 4)
    ag3 = (r.json or {}).get('id')
    check('Kira fragt Annas Tonangel an -> 201', r.status_code == 201, (r.status_code, r.json))
    check('Anna (als Nutzerin eingeloggt): Glocke', any('Neue Anfrage' in n for n in new_notes(anna, before_anna)), new_notes(anna, before_anna))
    check('Anna: Anfrage in ihrer Liste', ag3 in anna.incoming_ids(), anna.incoming_ids())
    check('Anna: Zahl am Reiter', ag3 in todo_ids(anna, 'incoming'), summary(anna))
    r = anna.patch(f'/rental/agreements/{ag3}', {'owner_decision': 'accept'})
    check('Anna nimmt als Nutzerin an -> 2xx', r.status_code in (200, 202), (r.status_code, r.get_data(as_text=True)[:200]))
    _t = next((t for t in summary(Kira).get('todo', []) if t['agreement_id'] == ag3), {})
    check('Kira: Link führt zu Annas echtem Profil (Anbieter-Konto 4 -> Nutzerin 2)', (_t.get('other_type'), _t.get('other_id'), _t.get('other_linked_user_id')) == ('owner', 4, 2), _t)
    r = Kira.post('/thread/start', {'recipient_id': 4, 'recipient_type': 'owner', 'content': 'Frage zur Tonangel',
                                    'source': 'equipment', 'equipment_id': anna_cam})
    th = (r.json or {}).get('thread_id')
    check('Kira schreibt zur Anzeige -> 201', r.status_code == 201, (r.status_code, r.json))
    threads = anna.get('/my/threads').json or []
    mine = next((t for t in threads if t.get('thread_id') == th), None)
    check('Anna sieht die Nachricht zur Anzeige (ans Anbieter-Konto)', mine is not None, anna.thread_subjects())
    check('… und schreibt dort als eines ihrer Konten (ein Chat pro Person)', mine and (mine['me']['type'], mine['me']['id']) in {('owner', 4), ('user', 2)}, mine and mine.get('me'))
    check('Anna: ungelesen-Zähler zählt die Nachricht', mine and mine.get('unread', 0) >= 1, mine)
    r = anna.post('/thread/start', {'recipient_id': 7, 'recipient_type': 'user', 'thread_id': th, 'content': 'Klar, gern!',
                                    'source': 'equipment', 'equipment_id': anna_cam})
    check('Anna antwortet im selben Gespräch -> 201', r.status_code == 201 and (r.json or {}).get('thread_id') == th, (r.status_code, r.json))
    with app.app_context():
        last = Message.query.filter_by(thread_id=th).order_by(Message.id.desc()).first()
    check('Antwort ist als Annas Konto im Chat gespeichert', (last.user_type, last.sender_id) == (mine['me']['type'], mine['me']['id']), (last.user_type, last.sender_id))
    detail = Kira.get(f'/thread/{th}').json or {}
    check('Kira sieht die Antwort', any(m.get('content') == 'Klar, gern!' for m in detail.get('messages') or []), detail.get('messages'))
    r = anna.post(f'/thread/{th}/read')
    check('Anna: als gelesen markieren geht', r.status_code == 200, r.status_code)
    r = lena.get(f'/thread/{th}')
    check('Unbeteiligte sehen das Gespräch nicht (403)', r.status_code == 403, r.status_code)
    r = anna.post('/thread/start', {'recipient_id': 4, 'recipient_type': 'owner', 'content': 'an mich selbst'})
    check('an das eigene zweite Konto schreiben -> 400', r.status_code == 400, (r.status_code, r.json))

    print('\n== F: Projekt – fremdes Equipment für einen Drehtag ==')
    SENT.clear()
    pid = anna.post('/projects', {'title': 'Verleih-Prüfprojekt', 'user_id': 2}).json['id']
    r = anna.post(f'/project/{pid}/equipment', {'equipment_id': cam, 'category': 'Kamera'})
    pe0 = (r.json or {}).get('id')
    r = anna.post(f'/project/{pid}/equipment/{pe0}/request', {})
    check('ohne Drehtage -> 400 mit Hinweis', r.status_code == 400 and 'Drehtage' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    d1 = anna.post(f'/project/{pid}/dates', {'date': days(20)[:10], 'label': 'Drehtag 1'}).json['id']
    d2 = anna.post(f'/project/{pid}/dates', {'date': days(22)[:10], 'label': 'Drehtag 2'}).json['id']
    r = anna.post(f'/project/{pid}/equipment', {'equipment_id': cam, 'category': 'Kamera', 'for_dates': str(d1)})
    pe = (r.json or {}).get('id')
    check('Bedarf mit konkretem Equipment anlegen', r.status_code in (200, 201) and pe, (r.status_code, r.json))
    before_max = max_.notes()
    r = anna.post(f'/project/{pid}/equipment/{pe}/request', {'user_id': 2, 'owner_id': None})
    check('Anna fragt für den Drehtag an -> 201', r.status_code == 201, (r.status_code, r.json))
    ag4, th4 = (r.json or {}).get('agreement_id'), (r.json or {}).get('thread_id')
    check('Max: Glocke zur Projekt-Anfrage (mit Projektname)', any('Verleih-Prüfprojekt' in n for n in new_notes(max_, before_max)), new_notes(max_, before_max))
    check('Max: E-Mail zur Projekt-Anfrage', any('Neue Anfrage' in m for m in mails_to(MAX_MAIL)), SENT)
    check('Max: Anfrage in seiner Liste', ag4 in max_.incoming_ids(), max_.incoming_ids())
    check('Max: Projekt-Nachricht sichtbar', any(t.get('thread_id') == th4 for t in max_.get('/my/threads').json or []), max_.thread_subjects())
    check('Anna: Anfrage in ihrer Liste', ag4 in anna.outgoing_ids(), anna.outgoing_ids())
    check('Anna: Projekt-Nachricht in ihren Nachrichten', any(t.get('thread_id') == th4 for t in anna.get('/my/threads').json or []), anna.thread_subjects())
    with app.app_context():
        a4 = RentalAgreement.query.get(ag4)
        one_day = (_flow.local_day(a4.rental_start_date), _flow.local_day(a4.rental_end_date))
    check('Zeitraum = nur der gewählte Drehtag', one_day[0] == one_day[1] == date.today() + timedelta(days=20), one_day)
    r = anna.post(f'/project/{pid}/equipment/{pe}/request', {})
    check('doppelt anfragen, solange offen -> 409', r.status_code == 409, (r.status_code, r.json))
    accept_both(max_, anna, ag4)
    need = next(e for e in anna.get(f'/project/{pid}').json['equipment_needs'] if e['id'] == pe)
    check('Projekt zeigt den Bedarf nach beidseitiger Zusage als „gesichert“', need['status'] == 'secured', need['status'])
    r = anna.post(f'/project/{pid}/equipment', {'equipment_id': loc, 'category': 'Drehort', 'for_dates': str(d2)})
    pe3 = r.json['id']
    ag7 = anna.post(f'/project/{pid}/equipment/{pe3}/request', {}).json.get('agreement_id')
    max_.patch(f'/rental/agreements/{ag7}', {'owner_decision': 'decline'})
    need = next(e for e in anna.get(f'/project/{pid}').json['equipment_needs'] if e['id'] == pe3)
    check('Drehort abgelehnt -> Bedarf wieder „gesucht“', need['status'] == 'needed', need['status'])
    r = anna.post(f'/project/{pid}/re-request', {'mode': 'all', 'user_id': 2})
    data = r.json or {}
    check('erneut anfragen: abgelehnter Drehort wird neu angefragt', r.status_code == 200 and data.get('equipment_requested') == 1, data)
    check('… belegte Kamera (Drehtag 1 schon verliehen) wird mit Grund übersprungen',
          any(x.get('pe_id') == pe0 and 'verliehen' in (x.get('reason') or '') for x in data.get('equipment_skipped', [])), data)
    check('… gesicherte Bedarfe werden gar nicht erst angefasst', all(x.get('pe_id') != pe for x in data.get('equipment_skipped', [])), data)

    print('\n== G: Projekt – EIGENES Equipment für einen Drehtag ==')
    r = anna.post(f'/project/{pid}/equipment', {'equipment_id': anna_cam, 'category': 'Ton', 'for_dates': str(d1)})
    pe2 = (r.json or {}).get('id')
    before = (len(anna.incoming_ids()), len(anna.outgoing_ids()))
    r = anna.post(f'/project/{pid}/equipment/{pe2}/request', {'user_id': 2, 'owner_id': None})
    need = next(e for e in anna.get(f'/project/{pid}').json['equipment_needs'] if e['id'] == pe2)
    check('eigenes Equipment: direkt „gesichert“ statt Anfrage an sich selbst', r.status_code in (200, 201) and need['status'] == 'secured' and (r.json or {}).get('own'), (r.status_code, r.json, need['status']))
    check('… keine Vereinbarung mit sich selbst', (len(anna.incoming_ids()), len(anna.outgoing_ids())) == before, before)
    with app.app_context():
        blocked = EquipmentBlockedDate.query.filter_by(equipment_id=anna_cam).all()
    check('… Drehtag in der eigenen Anzeige geblockt', any(b.date == date.today() + timedelta(days=20) for b in blocked), [(b.date, b.reason) for b in blocked])
    r = book(Kira, 7, anna_cam, 20, 20)
    check('… andere können den Tag nicht mehr anfragen', r.status_code == 400, (r.status_code, r.json))
    anna.c.delete(f'/project/{pid}/equipment/{pe2}', headers=anna.h)
    with app.app_context():
        left = EquipmentBlockedDate.query.filter_by(equipment_id=anna_cam).count()
    check('Bedarf entfernt -> Blockierung wieder weg', left == 0, left)

    print('\n== Q: Mit dem Anbieter-Konto eingeloggt im Projekt anfragen ==')
    r = anna.post(f'/project/{pid}/equipment', {'equipment_id': cam, 'category': 'Kamera 2', 'for_dates': str(d2)})
    pe4 = r.json['id']
    r = anna_owner.post(f'/project/{pid}/equipment/{pe4}/request', {})
    ag8 = (r.json or {}).get('agreement_id')
    with app.app_context():
        a8 = RentalAgreement.query.get(ag8) if ag8 else None
    check('Anfrage läuft über das verknüpfte Nutzerkonto (2)', r.status_code == 201 and a8 and a8.user_id == 2, (r.status_code, r.json))

    print('\n== X: Projekt verlängert -> Nachricht an Verleiher (nicht an sich selbst) ==')
    before_max = max_.notes()
    r = anna.post(f'/project/{pid}/notify-extension', {'notify': 'equipment', 'new_end_date': days(25)[:10], 'user_id': 2})
    check('Verlängerung melden -> 200', r.status_code == 200, (r.status_code, r.json))
    check('Max: Glocke „Projekt verlängert“', any('verlängert' in n for n in new_notes(max_, before_max)), new_notes(max_, before_max))

    print('\n== P: Absage-Fristen je nach Umfang (core/rental_policy.py) ==')
    from core import rental_policy as pol  # noqa: E402
    def preview(person, eid, a, b, qty=1):
        return person.get(f'/rental/policy?equipment_id={eid}&start={days(a)}&end={days(b)}&quantity={qty}').json or {}
    pv = preview(lena, cam, 40, 41)
    check('kleines, kostenloses Gerät -> 24 h', pv.get('tier') == 'klein' and pv.get('hours') == 24, pv)
    with app.app_context():
        from models import Equipment as _E
        e = _E.query.get(cam); e.estimated_value = 1500; db.session.commit()
    pv = preview(lena, cam, 40, 41)
    check('Wert ≥ 1.000 € -> 72 h (mittel)', pv.get('tier') == 'mittel' and pv.get('hours') == 72, pv)
    with app.app_context():
        e = _E.query.get(cam); e.estimated_value = 6000; db.session.commit()
    pv = preview(lena, cam, 40, 41)
    check('Wert ≥ 5.000 € -> 7 Tage (groß)', pv.get('tier') == 'gross' and pv.get('hours') == 168, pv)
    with app.app_context():
        e = _E.query.get(cam); e.estimated_value = 100; db.session.commit()
    pv = preview(lena, loc, 40, 40)
    check('Drehort einer Privatperson -> mindestens 72 h', pv.get('tier') == 'mittel', pv)
    pv = preview(lena, loc, 40, 43)
    check('mehrtägiger Drehort einer Privatperson -> 7 Tage', pv.get('tier') == 'gross', pv)
    check('Vorschau nennt eine Frist + Folgen', pv.get('deadline', '').endswith('Z') and pv.get('late_fee', {}).get('percent') == 10, pv)
    r = lena.get(f'/rental/policy?equipment_id={cam}&start=kaputt&end={days(2)}')
    check('Vorschau mit kaputtem Datum -> 400', r.status_code == 400, r.status_code)
    anon = app.test_client()
    check('Vorschau nur angemeldet (401)', anon.get(f'/rental/policy?equipment_id={cam}&start={days(2)}&end={days(3)}').status_code == 401)
    # 28.11.2026: die Vorschau-Ausleihe (_Draft) hatte keine Rabatt-Felder -> bei Anzeigen MIT Preis 500 (alle Tests oben: kostenlos)
    with app.app_context():
        from models import EquipmentPrice as _P
        row = _P.query.filter_by(equipment_id=cam).first()
        old_rate = row.daily_rate if row else None
        if row:
            row.daily_rate = 1500
        else:
            db.session.add(_P(equipment_id=cam, hourly_rate=0, daily_rate=1500, weekly_rate=0, promo_rate=0))
        db.session.commit()
    r = lena.get(f'/rental/policy?equipment_id={cam}&start={days(40)}&end={days(41)}&quantity=1')
    pv = r.json or {}
    check('Vorschau mit Preis -> 200, 2 Tage x 15 € = 30 €', r.status_code == 200 and pv.get('base_price_cents') == 3000
          and pv.get('total_price_cents') == 3000 and pv.get('discount_cents') == 0, (r.status_code, pv))
    with app.app_context():
        row = _P.query.filter_by(equipment_id=cam).first()
        row.daily_rate = old_rate or 0
        db.session.commit()

    print('\n== C2: Sammelausleihe gemeinsam verbindlich bestätigen ==')
    extra = [make_equipment(max_, 1, f'Sammel-Teil {i}') for i in range(4)]
    bulk = [book(Kira, 7, e_id, 90, 91).json['id'] for e_id in extra]
    for ag_id in bulk:
        max_.patch(f'/rental/agreements/{ag_id}', {'owner_decision': 'accept'})
    pv = Kira.get('/rental/policy?ids=' + ','.join(map(str, bulk))).json
    check('Übersicht für 4 Teile -> mittel (72 h) wegen Anzahl', pv.get('tier') == 'mittel' and pv.get('collection_size') == 4, pv)
    r = Kira.post('/rental/agreements/confirm', {'ids': bulk})
    check('ohne „Regeln gelesen“ -> 400', r.status_code == 400, (r.status_code, r.json))
    r = lena.post('/rental/agreements/confirm', {'ids': bulk, 'terms_accepted': True})
    check('Fremde können nicht bestätigen -> 403', r.status_code == 403, r.status_code)
    before_max = max_.notes()
    r = Kira.post('/rental/agreements/confirm', {'ids': bulk, 'terms_accepted': True})
    check('Kira bestätigt alle 4 auf einmal -> 200', r.status_code == 200 and len(r.json['confirmed']) == 4, (r.status_code, r.json))
    check('… alle aktiv mit festgeschriebener Frist', all(status_of(i) == 'active' for i in bulk), [status_of(i) for i in bulk])
    with app.app_context():
        rows = [RentalAgreement.query.get(i) for i in bulk]
        fixed = {(a.cancel_tier, bool(a.cancel_deadline_at), bool(a.confirmed_at)) for a in rows}
    check('… Stufe „mittel“ für alle festgeschrieben', fixed == {('mittel', True, True)}, fixed)
    check('Max: EINE Glocke für die Sammelausleihe', sum('bestätigt' in n for n in new_notes(max_, before_max)) == 1, new_notes(max_, before_max))
    r = Kira.post('/rental/agreements/confirm', {'ids': bulk[:1], 'terms_accepted': True})
    check('doppelt bestätigen -> 409', r.status_code == 409, r.status_code)

    print('\n== X: Absagen nach der Bestätigung (rechtzeitig / kurzfristig / nach Beginn) ==')
    def confirmed(renter, uid, eid, a, b):
        ag_id = book(renter, uid, eid, a, b).json['id']
        max_.patch(f'/rental/agreements/{ag_id}', {'owner_decision': 'accept'})
        renter.post('/rental/agreements/confirm', {'ids': [ag_id], 'terms_accepted': True})
        return ag_id
    rel_before = lena.get('/reliability/user/6').json['as_renter']
    c1 = confirmed(lena, 6, extra[0], 20, 21)
    before_max = max_.notes()
    r = lena.post(f'/rental/agreements/{c1}/cancel', {'reason': 'Dreh verschoben'})
    check('Absage innerhalb der Bedenkzeit -> rechtzeitig (free)', r.status_code == 200 and r.json['cancel_class'] == 'free', (r.status_code, r.json))
    check('… Status „cancelled“, Bestand wieder frei', status_of(c1) == 'cancelled' and stock(extra[0])[3] == 1, (status_of(c1), stock(extra[0])))
    check('Max: Glocke „Ausleihe abgesagt“ mit Grund', any('abgesagt' in n and 'verschoben' in n for n in new_notes(max_, before_max)), new_notes(max_, before_max))
    check('abgesagte Ausleihe bleibt als Nachweis (nicht löschbar)', lena.c.delete(f'/rental/agreements/{c1}/user', headers=lena.h).status_code == 409)
    c2 = confirmed(lena, 6, extra[1], 1, 2)
    with app.app_context():
        a = RentalAgreement.query.get(c2); a.confirmed_at = datetime.utcnow() - timedelta(hours=2); db.session.commit()
    r = lena.post(f'/rental/agreements/{c2}/cancel', {'reason': 'krank'})
    check('Absage nach der 24-h-Frist (Beginn morgen) -> kurzfristig (late)', r.json.get('cancel_class') == 'late', r.json)
    late_ag = c2   # fuer TRUST (c2 wird spaeter neu vergeben)
    c3 = confirmed(lena, 6, extra[2], 0, 1)
    with app.app_context():
        a = RentalAgreement.query.get(c3); a.confirmed_at = datetime.utcnow() - timedelta(hours=2); db.session.commit()
    r = lena.post(f'/rental/agreements/{c3}/cancel', {'no_show': True})
    check('Lena meldet ab Beginn: Max nicht erschienen (after_start)', r.status_code == 200 and r.json['cancel_class'] == 'after_start', (r.status_code, r.json))
    c4 = confirmed(lena, 6, extra[3], 0, 1)
    with app.app_context():
        a = RentalAgreement.query.get(c4); a.confirmed_at = datetime.utcnow() - timedelta(hours=2); db.session.commit()
    before_lena = lena.notes()
    r = max_.post(f'/rental/agreements/{c4}/cancel', {'no_show': True, 'reason': 'kam nicht'})
    check('Max meldet: Lena nicht erschienen', r.status_code == 200 and status_of(c4) == 'cancelled', (r.status_code, r.json))
    check('Lena: Glocke mit Hinweis auf „Problem melden“', any('nicht erschienen' in n for n in new_notes(lena, before_lena)), new_notes(lena, before_lena))
    rel = lena.get('/reliability/user/6').json['as_renter']
    check('Zuverlässigkeit: +1 kurzfristige Absage, +1 Nichterscheinen (rechtzeitige zählt nicht)',
          rel['late_cancels'] - rel_before['late_cancels'] == 1 and rel['no_shows'] - rel_before['no_shows'] == 1, (rel_before, rel))
    relmax = max_.get('/reliability/owner/1').json['as_owner']
    check('Max: zählt nur SEIN Nichterscheinen (c3), nicht Lenas (c4)', relmax['no_shows'] == 1 and relmax['late_cancels'] == 0, relmax)
    check('Zuverlässigkeit nur angemeldet (401)', anon.get('/reliability/user/6').status_code == 401)
    r = lena.post(f'/rental/agreements/{c1}/cancel', {})
    check('schon abgesagt -> 409', r.status_code == 409, r.status_code)

    print('\n== CH: Änderungen (Tage/Anzahl) mit Zustimmung + Verlauf ==')
    multi = make_equipment(max_, 1, 'Uni-Klemmen')
    with app.app_context():
        st = EquipmentStatus.query.filter_by(equipment_id=multi).order_by(EquipmentStatus.id.desc()).first()
        st.total_quantity, st.available_quantity = 20, 20; db.session.commit()
    ch_ag = book(Kira, 7, multi, 50, 52, quantity=5).json['id']
    before_max = max_.notes()
    r = Kira.post(f'/rental/agreements/{ch_ag}/changes', {'quantity': 8})
    check('vor der Zusage: Mieter ändert direkt (applied)', r.status_code == 201 and r.json['applied'] is True, (r.status_code, r.json))
    check('… Max bekommt „Anfrage geändert“', any('geändert' in n for n in new_notes(max_, before_max)), new_notes(max_, before_max))
    max_.patch(f'/rental/agreements/{ch_ag}', {'owner_decision': 'accept'})
    Kira.post('/rental/agreements/confirm', {'ids': [ch_ag], 'terms_accepted': True})
    check('bestätigt mit 8 Stück, Bestand 8 verliehen', stock(multi)[3] == 8, stock(multi))
    r = Kira.post(f'/rental/agreements/{ch_ag}/changes', {'quantity': 30})
    check('mehr als vorhanden -> 400', r.status_code == 400, (r.status_code, r.json))
    before_max = max_.notes()
    r = Kira.post(f'/rental/agreements/{ch_ag}/changes', {'quantity': 12, 'end': days(53)[:10], 'note': 'Ein Drehtag mehr'})
    cid = (r.json or {}).get('change', {}).get('id')
    check('nach Bestätigung: Vorschlag (pending)', r.status_code == 201 and r.json['applied'] is False, (r.status_code, r.json))
    check('… Max bekommt „Änderung vorgeschlagen“ + steht bei „zu tun“', any('vorgeschlagen' in n for n in new_notes(max_, before_max)) and ch_ag in todo_ids(max_, 'change'), summary(max_))
    r = Kira.post(f'/rental/agreements/{ch_ag}/changes', {'quantity': 10})
    check('zweiter Vorschlag, solange einer offen ist -> 409', r.status_code == 409, r.status_code)
    r = Kira.post(f'/rental/changes/{cid}', {'action': 'accept'})
    check('eigenen Vorschlag selbst annehmen -> 403', r.status_code == 403, r.status_code)
    before_Kira = Kira.notes()
    r = max_.post(f'/rental/changes/{cid}', {'action': 'accept'})
    check('Max nimmt an -> übernommen', r.status_code == 200 and r.json['change']['status'] == 'accepted', (r.status_code, r.json))
    with app.app_context():
        a = RentalAgreement.query.get(ch_ag)
        hist = [(c.old_quantity, c.new_quantity, c.status) for c in a.changes]
        now_qty, now_end = a.cart_item.quantity, _flow.local_day(a.rental_end_date)
    check('… Anzahl 12, Ende verschoben, Bestand 12 verliehen', now_qty == 12 and now_end == date.today() + timedelta(days=53) and stock(multi)[3] == 12, (now_qty, now_end, stock(multi)))
    check('… Verlauf: ursprünglich 5→8 (direkt), dann 8→12 (angenommen)', hist == [(5, 8, 'applied'), (8, 12, 'accepted')], hist)
    check('Kira: Glocke „Änderung angenommen“', any('angenommen' in n for n in new_notes(Kira, before_Kira)), new_notes(Kira, before_Kira))
    r = max_.post(f'/rental/agreements/{ch_ag}/changes', {'quantity': 6})
    cid2 = r.json['change']['id']
    r = Kira.post(f'/rental/changes/{cid2}', {'action': 'decline'})
    check('Kira lehnt Max’ Vorschlag ab -> bleibt wie vereinbart', r.status_code == 200 and stock(multi)[3] == 12, (r.status_code, stock(multi)))
    r = Kira.post(f'/rental/agreements/{ch_ag}/changes', {'quantity': 11})
    cid3 = r.json['change']['id']
    check('eigenen Vorschlag zurückziehen', Kira.post(f'/rental/changes/{cid3}', {'action': 'withdraw'}).json['change']['status'] == 'withdrawn')
    other = book(lena, 6, multi, 60, 61, quantity=10).json['id']
    max_.patch(f'/rental/agreements/{other}', {'owner_decision': 'accept'})
    lena.post('/rental/agreements/confirm', {'ids': [other], 'terms_accepted': True})
    r = Kira.post(f'/rental/agreements/{ch_ag}/changes', {'end': days(61)[:10]})
    check('Verlängerung in eine fremde Ausleihe hinein (20 vorhanden, 12+10) -> 409', r.status_code == 409, (r.status_code, r.json))
    started = confirmed(Kira, 7, make_equipment(max_, 1, 'Läuft schon'), 0, 2)
    r = Kira.post(f'/rental/agreements/{started}/changes', {'quantity': 2})
    check('laufende Ausleihe: Anzahl ändern -> 400', r.status_code == 400, (r.status_code, r.json))
    r = Kira.post(f'/rental/agreements/{started}/changes', {'end': days(4)[:10]})
    check('laufende Ausleihe: später zurückgeben vorschlagen -> 201', r.status_code == 201, (r.status_code, r.json))

    print('\n== RT: Rückgabe mit Bewertung (Pünktlichkeit/Übergabe) ==')
    Kira.patch(f'/rental/agreements/{bulk[0]}/confirm-return', {'handover_ok': True})
    max_.patch(f'/rental/agreements/{bulk[0]}/confirm-return', {'on_time': False})
    with app.app_context():
        a = RentalAgreement.query.get(bulk[0])
        marks = (a.handover_ok, a.return_on_time, a.agreement_status)
    check('Bewertungen gespeichert, Ausleihe abgeschlossen', marks == (True, False, 'completed'), marks)
    rel = Kira.get('/reliability/user/7').json
    check('Zuverlässigkeit liefert Stufen für beide Seiten', 'cancel' in rel['as_renter'] and 'punctual' in rel['as_owner'], rel)

    print('\n== CHAT: ein Chat pro Person, Anfrage-Nachricht mit Links ==')
    with app.app_context():
        from core.thread_access import pair_thread as _pair
        from core.collaborators import person_keys as _pk
        t, _, _ = _pair(_pk('user', 7), _pk('owner', 1))
        msgs = sorted(t.messages, key=lambda m: m.id) if t else []
        bulk_msg = next((m for m in msgs if m.auto_kind == 'rental_request' and 'Sammel-Teil 0' in (m.content or '')), None)
        import json as _json
        links = _json.loads(bulk_msg.links) if bulk_msg and bulk_msg.links else []
        threads_between = sum(1 for tp in ThreadParticipant.query.filter_by(participant_type='user', participant_id=7).all()
                              if any((p.participant_type, p.participant_id) == ('owner', 1) for p in tp.thread.participants))
    check('Kira und Max haben genau EINEN Chat', threads_between == 1, threads_between)
    check('4 Anfragen kurz hintereinander = EINE Nachricht (Sammelanfrage)', bulk_msg is not None and all(f'Sammel-Teil {i}' in bulk_msg.content for i in range(4)), bulk_msg and bulk_msg.content)
    check('… mit Link-Karten zu allen Anzeigen und Anfragen', {e for e in extra} <= {l['id'] for l in links if l['kind'] == 'equipment'}
          and set(bulk) <= {l['id'] for l in links if l['kind'] == 'agreement'}, links)
    with app.app_context():
        t, _, _ = _pair(_pk('user', 2), _pk('owner', 1))
        proj_msg = next((m for m in sorted(t.messages, key=lambda m: m.id) if m.auto_kind == 'rental_request' and 'Projekt' in (m.content or '')), None) if t else None
        plinks = _json.loads(proj_msg.links) if proj_msg and proj_msg.links else []
    check('Projekt-Anfrage verlinkt das Projekt', any(l['kind'] == 'project' and l['id'] == pid for l in plinks), plinks)

    print('\n== BL: Blockierte können nicht anfragen ==')
    blk = lena.post('/blocks', {'target_type': 'owner', 'target_id': 1})
    r = book(lena, 6, cam, 95, 96)
    check('Direktanfrage an Blockierte -> 400', r.status_code == 400 and 'empfangen' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    lena.c.delete(f"/blocks/{blk.json['id']}", headers=lena.h)
    check('nach dem Aufheben geht es wieder', book(lena, 6, cam, 95, 96).status_code == 201)

    print('\n== PUB: öffentliche Anzeigen ohne fremde Körbe ==')
    lst = anon.get('/equipment?per_page=300').json
    check('Liste ohne cart_item/orders', all('cart_item' not in e and 'orders' not in e for e in lst), [k for e in lst[:1] for k in e])
    det = anon.get(f'/equipment/{multi}').json
    check('Detail ohne cart_item/orders, mit stock_total', 'cart_item' not in det and 'orders' not in det and det.get('stock_total') == 20, {k: det.get(k) for k in ('stock_total',)})

    print('\n== DISC: Rabatte (Regeln + individuell) ==')
    rabatt = make_equipment(max_, 1, 'Rabatt-Leuchte', daily_eur=20)
    r = max_.post('/my/discount-rules', {'kind': 'min_days', 'percent': 10, 'min_days': 5, 'equipment_id': rabatt, 'label': 'Langzeit'})
    check('Regel „ab 5 Tagen −10 %“ anlegen -> 201', r.status_code == 201, (r.status_code, r.json))
    r = max_.post('/my/discount-rules', {'kind': 'period', 'percent': 25, 'start_date': (date.today() + timedelta(days=100)).isoformat(),
                                         'end_date': (date.today() + timedelta(days=110)).isoformat(), 'label': 'Ruhige Zeit'})
    check('Regel „Zeitraum −25 %“ für alle Anzeigen -> 201', r.status_code == 201, (r.status_code, r.json))
    check('Regel mit 95 % -> 400', max_.post('/my/discount-rules', {'kind': 'min_days', 'percent': 95, 'min_days': 3}).status_code == 400)
    check('fremde Anzeige -> 403', lena.post('/my/discount-rules', {'kind': 'min_days', 'percent': 10, 'min_days': 3, 'equipment_id': rabatt}).status_code in (403,))
    pub = anon.get(f'/equipment/{rabatt}/discounts').json
    check('Anzeige zeigt die Rabatte öffentlich', len(pub) == 2 and any('5 Tagen' in d['text'] for d in pub), pub)
    short = book(lena, 6, rabatt, 60, 61).json
    longr = book(lena, 6, rabatt, 70, 75).json
    check('2 Tage: kein Rabatt', short.get('discount_percent') is None, short.get('discount_percent'))
    check('6 Tage: −10 % (Langzeit)', longr.get('discount_percent') == 10 and longr.get('discount_source') == 'rule', (longr.get('discount_percent'), longr.get('discount_source')))
    xmas = book(lena, 6, rabatt, 101, 107).json
    check('im Zeitraum + 7 Tage: die BESTE Regel (−25 %) gilt', xmas.get('discount_percent') == 25, xmas.get('discount_percent'))
    pol = lena.get(f"/rental/policy?ids={longr['id']}").json
    check('Übersicht: Grundpreis 120 €, Rabatt 12 €, Endpreis 108 €', (pol['base_price_cents'], pol['discount_cents'], pol['total_price_cents']) == (12000, 1200, 10800), pol)
    r = lena.post(f"/rental/agreements/{short['id']}/discount", {'percent': 50})
    check('Mieterin kann sich keinen Rabatt geben -> 403', r.status_code == 403, r.status_code)
    before_lena = lena.notes()
    r = max_.post(f"/rental/agreements/{short['id']}/discount", {'amount_cents': 1000, 'label': 'Studi-Rabatt'})
    check('Max gibt 10 € Rabatt -> Endpreis 30 €', r.status_code == 200 and r.json['price']['final_cents'] == 3000, (r.status_code, r.json))
    check('Lena: Glocke „Rabatt erhalten“', any('Rabatt' in n for n in new_notes(lena, before_lena)), new_notes(lena, before_lena))
    max_.patch(f"/rental/agreements/{short['id']}", {'owner_decision': 'accept'})
    lena.post('/rental/agreements/confirm', {'ids': [short['id']], 'terms_accepted': True})
    with app.app_context():
        total = RentalAgreement.query.get(short['id']).total_amount_cents
    check('bestätigter Preis enthält den Rabatt (30 €)', total == 3000, total)
    r = max_.post(f"/rental/agreements/{short['id']}/discount", {'amount_cents': 500})
    check('nach Bestätigung: Rabatt senken -> 409', r.status_code == 409, r.status_code)
    r = max_.post(f"/rental/agreements/{short['id']}/discount", {'percent': 50})
    check('nach Bestätigung: Rabatt erhöhen -> 200 (Endpreis 20 €)', r.status_code == 200 and r.json['price']['final_cents'] == 2000, (r.status_code, r.json))
    r = lena.post(f"/rental/agreements/{longr['id']}/changes", {'end': days(71)[:10]})
    with app.app_context():
        a = RentalAgreement.query.get(longr['id'])
        after_change = a.discount_percent
    check('Verkürzung auf 2 Tage -> Langzeit-Rabatt entfällt', r.status_code == 201 and after_change is None, (r.status_code, after_change))

    print('\n== HO: Übergabe (Schritt „Übergabe“) ==')
    ho = confirmed(lena, 6, make_equipment(max_, 1, 'Übergabe-Test'), 3, 5)
    r = Kira.post(f'/rental/agreements/{ho}/handover')
    check('Fremde können nicht übergeben -> 403', r.status_code == 403, r.status_code)
    before_max = max_.notes()
    r = lena.post(f'/rental/agreements/{ho}/handover')
    check('Lena bestätigt: erhalten -> 200', r.status_code == 200 and r.json.get('handed_over_at'), (r.status_code, r.json and r.json.get('handed_over_at')))
    check('Max: Glocke „Übergabe bestätigt“', any('Übergabe bestätigt' in n for n in new_notes(max_, before_max)), new_notes(max_, before_max))
    check('doppelt -> 409', max_.post(f'/rental/agreements/{ho}/handover').status_code == 409)
    r = lena.post(f'/rental/agreements/{ho}/cancel', {})
    check('nach der Übergabe kein Absagen mehr -> 409', r.status_code == 409, r.status_code)
    nho = confirmed(lena, 6, make_equipment(max_, 1, 'Ohne Übergabe'), 0, 0)
    lena.patch(f'/rental/agreements/{nho}/confirm-return', {'handover_ok': True})
    max_.patch(f'/rental/agreements/{nho}/confirm-return', {'on_time': True})
    with app.app_context():
        a = RentalAgreement.query.get(nho)
        state = (bool(a.handed_over_at), a.agreement_status, bool(a.completed_at))
    check('Rückgabe ohne vorherige Übergabe: Übergabe wird nachgetragen, Abschluss mit Zeitpunkt', state == (True, 'completed', True), state)

    print('\n== BULK: Sammelbestellungen aus allen Winkeln ==')
    # Ausgangslage: Kira stellt einen benannten Korb mit 3 Teilen von Max + 1 von Anna zusammen
    b_items = [make_equipment(max_, 1, f'Bulk-Teil {i}', daily_eur=10) for i in range(3)]
    b_anna = make_equipment(anna, 4, 'Bulk-Annas Mikro', daily_eur=5)
    max_.post('/my/discount-rules', {'kind': 'min_items', 'percent': 15, 'min_items': 3, 'label': 'Paket-Rabatt'})
    cart = Kira.post('/carts', {'cart_name': 'Musikvideo „Neon“', 'cart_status': 'active', 'user_id': 7}).json
    bulk_ags = {}
    for eid in b_items + [b_anna]:
        item = Kira.post(f"/cart/{cart['id']}", {'equipment_id': eid, 'quantity': 1, 'rental_rate': 'daily', 'rental_length': 2}).json
        r = Kira.post('/rental/agreements', {'rules_accepted': True, 'cart_id': cart['id'], 'cart_item_id': item['id'], 'equipment_id': eid,
                                             'rental_start_date': days(120), 'rental_end_date': days(121)})
        bulk_ags[eid] = r.json['id']
    check('4 Anfragen in EINEM benannten Korb', len(bulk_ags) == 4 and all(bulk_ags.values()), bulk_ags)
    with app.app_context():
        t, _, _ = _pair(_pk('user', 7), _pk('owner', 1))
        last = sorted(t.messages, key=lambda m: m.id)[-1]
    check('Max bekommt EINE Sammel-Nachricht mit allen 3 Teilen', all(f'Bulk-Teil {i}' in (last.content or '') for i in range(3)), last.content)
    for eid in b_items[:2]:
        max_.patch(f'/rental/agreements/{bulk_ags[eid]}', {'owner_decision': 'accept'})
    max_.patch(f'/rental/agreements/{bulk_ags[b_items[2]]}', {'owner_decision': 'decline'})
    anna.patch(f'/rental/agreements/{bulk_ags[b_anna]}', {'owner_decision': 'accept'})
    pv = Kira.get('/rental/policy?ids=' + ','.join(str(bulk_ags[e]) for e in b_items[:2])).json
    check('Übersicht zeigt den Namen der Sammelbestellung', pv.get('collections') == ['Musikvideo „Neon“'], pv.get('collections'))
    r = Kira.post('/rental/agreements/confirm', {'ids': [bulk_ags[b_items[2]]], 'terms_accepted': True})
    check('abgelehntes Teil lässt sich nicht bestätigen -> 409', r.status_code == 409, r.status_code)
    r = Kira.post('/rental/agreements/confirm', {'ids': [bulk_ags[b_items[0]]], 'terms_accepted': True})
    check('erst nur 1 von 2 bestätigen (Teil-Bestätigung) -> 200', r.status_code == 200, (r.status_code, r.json))
    r = Kira.post('/rental/agreements/confirm', {'ids': [bulk_ags[b_items[1]], bulk_ags[b_anna]], 'terms_accepted': True})
    check('Teile von 2 Personen gemeinsam bestätigen -> 200', r.status_code == 200 and len(r.json['confirmed']) == 2, (r.status_code, r.json))
    with app.app_context():
        a1, a2 = (RentalAgreement.query.get(bulk_ags[b_items[i]]) for i in (0, 1))
        disc = (a1.discount_percent, a2.discount_percent)
    check('„ab 3 Teilen“-Rabatt greift NICHT (nur 2 verbindliche Teile bei Max)', disc == (None, None), disc)
    max_.patch(f'/rental/agreements/{bulk_ags[b_items[2]]}', {'owner_decision': 'accept'})
    Kira.post('/rental/agreements/confirm', {'ids': [bulk_ags[b_items[2]]], 'terms_accepted': True})
    with app.app_context():
        a3 = RentalAgreement.query.get(bulk_ags[b_items[2]])
        late = (a3.discount_percent, a3.agreement_status)
    check('Max nimmt das 3. Teil doch an -> beim Bestätigen greift der Paket-Rabatt (3 Teile)', late == (15, 'active'), late)
    r = Kira.post(f'/rental/agreements/{bulk_ags[b_items[0]]}/cancel', {'reason': 'brauche ich doch nicht'})
    check('ein Teil der Sammelbestellung absagen -> die anderen bleiben', r.status_code == 200 and status_of(bulk_ags[b_items[1]]) == 'active', (r.status_code, status_of(bulk_ags[b_items[1]])))
    r = Kira.post(f'/rental/agreements/{bulk_ags[b_items[1]]}/changes', {'end': days(122)[:10]})
    check('ein Teil ändern (Vorschlag) betrifft nur dieses Teil', r.status_code == 201 and status_of(bulk_ags[b_items[2]]) == 'active', r.status_code)
    r = Kira.c.delete(f"/user/7/cart/{cart['id']}", headers=Kira.h)
    check('Korb mit laufenden Teilen nicht löschbar (409)', r.status_code == 409, r.status_code)
    Kira.post('/blocks', {'target_type': 'user', 'target_id': 2})
    item = Kira.post(f"/cart/{cart['id']}", {'equipment_id': b_anna, 'quantity': 1, 'rental_rate': 'daily', 'rental_length': 1})
    check('in die Sammelbestellung bei einer blockierten Person -> 403', item.status_code == 403, (item.status_code, item.json))
    blocks = Kira.get('/blocks').json
    for bl in blocks:
        Kira.c.delete(f"/blocks/{bl['id']}", headers=Kira.h)
    twice = make_equipment(max_, 1, 'Nur einmal da')
    c2 = Kira.post('/carts', {'cart_name': 'Doppelt', 'cart_status': 'active', 'user_id': 7}).json
    ids2 = []
    for _ in range(2):
        it = Kira.post(f"/cart/{c2['id']}", {'equipment_id': twice, 'quantity': 1, 'rental_rate': 'daily', 'rental_length': 1}).json
        ids2.append(Kira.post('/rental/agreements', {'rules_accepted': True, 'cart_id': c2['id'], 'cart_item_id': it['id'], 'equipment_id': twice,
                                                     'rental_start_date': days(130), 'rental_end_date': days(130)}).json['id'])
    for i in ids2:
        max_.patch(f'/rental/agreements/{i}', {'owner_decision': 'accept'})
    r = Kira.post('/rental/agreements/confirm', {'ids': ids2, 'terms_accepted': True})
    check('dasselbe Einzelstück zweimal in einer Sammelbestellung -> 409, nichts gebucht (alles oder nichts)', r.status_code == 409
          and all(status_of(i) == 'in-progress' for i in ids2) and stock(twice)[1:] == (1, 0, 0), (r.status_code, [status_of(i) for i in ids2], stock(twice)))

    print('\n== BULK-P: Sammelbestellung aus einem Projekt (mit Namen) ==')
    bp = anna.post('/projects', {'title': 'Bulk-Projekt', 'user_id': 2}).json['id']
    bd = anna.post(f'/project/{bp}/dates', {'date': days(140)[:10], 'label': 'Drehtag'}).json['id']
    n1 = anna.post(f'/project/{bp}/equipment', {'equipment_id': make_equipment(max_, 1, 'BP-Kamera'), 'category': 'Kamera', 'for_dates': str(bd)}).json['id']
    n2 = anna.post(f'/project/{bp}/equipment', {'equipment_id': make_equipment(max_, 1, 'BP-Licht'), 'category': 'Licht', 'for_dates': str(bd)}).json['id']
    n3 = anna.post(f'/project/{bp}/equipment', {'equipment_id': make_equipment(anna, 4, 'BP-Eigenes'), 'category': 'Ton', 'for_dates': str(bd)}).json['id']
    r = anna.post(f'/project/{bp}/re-request', {'mode': 'all', 'user_id': 2, 'collection_name': 'Bulk-Projekt Drehtag 1'})
    check('Projekt: alle Bedarfe auf einmal anfragen -> 2 Anfragen + eigenes gesichert', r.status_code == 200 and r.json['equipment_requested'] == 3, r.json)
    check('… in EINER Sammelbestellung mit dem gewählten Namen', r.json.get('collection_name') == 'Bulk-Projekt Drehtag 1', r.json)
    needs = {e['id']: e for e in anna.get(f'/project/{bp}').json['equipment_needs']}
    with app.app_context():
        carts = {RentalAgreement.query.get(needs[n]['agreement_id']).cart_item.cart_id for n in (n1, n2)}
        cname = RentalAgreement.query.get(needs[n1]['agreement_id']).cart_item.cart.cart_name
    check('… beide Anfragen im selben Korb, eigenes Teil ohne Anfrage gesichert', len(carts) == 1 and cname == 'Bulk-Projekt Drehtag 1' and needs[n3]['status'] == 'secured', (carts, cname, needs[n3]['status']))
    pv = anna.get('/rental/policy?ids=' + ','.join(str(needs[n]['agreement_id']) for n in (n1, n2))).json
    check('… Übersicht zeigt den Projekt-Sammelnamen', pv.get('collections') == ['Bulk-Projekt Drehtag 1'], pv.get('collections'))
    r = anna.post(f'/project/{bp}/re-request', {'mode': 'all', 'user_id': 2})
    check('nochmal alles anfragen: offene werden nicht doppelt angefragt', r.json['equipment_requested'] == 0 and len(r.json['equipment_skipped']) == 2, r.json)

    print('\n== COMM: öffentliche Community-Drehorte (keine Anfrage, im Projekt sofort gesichert) ==')
    with app.app_context():
        from core.community_places import PLACES, seed_community_places
        from models import Equipment as _Eq, MaintenanceRun as _MR
        seed_community_places(log=lambda *_: None)
        comm = [e for e in _Eq.query.filter_by(is_community_owned=True).all() if e.name in {p['name'] for p in PLACES}]
        comm_ids = [e.id for e in comm]
        comm_owner = (comm[0].owner.firstName, comm[0].owner.email_hash) if comm else None
        n_before = len(comm_ids)
        seed_community_places(log=lambda *_: None)
        n_after = _Eq.query.filter(_Eq.name.in_([p['name'] for p in PLACES]), _Eq.is_community_owned.is_(True)).count()
    check(f'alle {len(PLACES)} Community-Orte angelegt (Startup-Lauf)', n_before == len(PLACES), n_before)
    check('… zweiter Lauf legt nichts doppelt an', n_after == len(PLACES), n_after)
    check('… gehören dem System-Konto ohne Login (keine E-Mail)', comm_owner == ('CrewKit', None), comm_owner)
    cid = comm_ids[0]
    pub = lena.get(f'/equipment/{cid}').json or {}
    pd = pub.get('place_details') or {}
    check('öffentliche Anzeige: Regeln, Quellen und Fotonachweis sichtbar', pd.get('permit_rules') and 'https://' in (pd.get('sources') or '') and 'CC0' in (pd.get('photo_credit') or ''), pd)
    check('… Adresse sichtbar (öffentlicher Ort)', bool(pub.get('address')) and not pub.get('address_hidden'), (pub.get('address'), pub.get('address_hidden')))
    r = book(lena, 6, cid, 30, 31)
    check('Direkt anfragen -> 400 „Community-Drehort“', r.status_code == 400 and 'Community-Drehort' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    kc = Kira.post('/carts', {'cart_name': 'Community-Test', 'cart_status': 'active', 'user_id': 7}).json
    r = Kira.post(f"/cart/{kc['id']}", {'equipment_id': cid, 'quantity': 1, 'rental_rate': 'daily', 'rental_length': 1})
    check('in den Anfrage-Korb -> 400 „Community-Drehort“', r.status_code == 400 and 'Community-Drehort' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    cp = anna.post('/projects', {'title': 'Community-Projekt', 'user_id': 2}).json['id']
    cn = anna.post(f'/project/{cp}/equipment', {'equipment_id': cid, 'category': 'Drehort'}).json['id']
    r = anna.post(f'/project/{cp}/equipment/{cn}/request', {})
    need = next(e for e in anna.get(f'/project/{cp}').json['equipment_needs'] if e['id'] == cn)
    check('Projekt: Community-Ort sofort „gesichert“, auch ohne Drehtage, ohne Anfrage', r.status_code == 201 and need['status'] == 'secured' and not need.get('agreement_id'), (r.status_code, r.json, need.get('status')))

    print('\n== DMG: dokumentierte Schäden (Vorbild MILES) ==')
    dcam = make_equipment(max_, 1, 'Schadens-Kamera')
    PH = [{'url': '/uploads/damage/test-nah.jpg', 'kind': 'closeup'}, {'url': '/uploads/damage/test-ganz.jpg', 'kind': 'overview'}]
    D = {'title': 'Kratzer am Display', 'part': 'Klappdisplay', 'kind': 'kratzer', 'severity': 'optisch'}
    check('ohne Foto -> 400', max_.post(f'/equipment/{dcam}/damages', D).status_code == 400)
    r = max_.post(f'/equipment/{dcam}/damages', {**D, 'severity': 'leicht', 'photos': PH})
    check('Funktion eingeschränkt, aber ohne „was geht nicht“ -> 400', r.status_code == 400, (r.status_code, r.json))
    r = max_.post(f'/equipment/{dcam}/damages', {**D, 'photos': PH})
    d1 = (r.json or {}).get('id')
    check('Max dokumentiert einen Schaden mit Fotos -> 201', r.status_code == 201 and r.json['status'] == 'active', (r.status_code, r.json))
    check('Fremde (Lena) können bei der Anzeige nichts dokumentieren (403)', lena.post(f'/equipment/{dcam}/damages', {**D, 'photos': PH}).status_code == 403)
    pub = anon.get(f'/equipment/{dcam}/damages').json or {}
    check('öffentlich sichtbar: 1 bekannter Schaden mit Fotos und Datum', len(pub.get('active', [])) == 1 and len(pub['active'][0]['photos']) == 2 and pub['active'][0]['created_at'], pub)
    check('Anzeige + Liste zeigen known_damages', (lena.get(f'/equipment/{dcam}').json or {}).get('known_damages') == 1
          and next((e.get('known_damages') for e in (anon.get('/equipment?per_page=300').json or []) if e['id'] == dcam), None) == 1)
    dg = book(lena, 6, dcam, 40, 41).json['id']
    max_.patch(f'/rental/agreements/{dg}', {'owner_decision': 'accept'})
    check('vor der Bestätigung: Lena kann noch keinen Vorschaden melden (409)', lena.post(f'/rental/agreements/{dg}/damages', {**D, 'photos': PH}).status_code == 409)
    lena.post('/rental/agreements/confirm', {'ids': [dg], 'terms_accepted': True})
    view = lena.get(f'/rental/agreements/{dg}/damages').json or {}
    check('Ausleihe zeigt die bekannten Schäden + „melden“ möglich', view.get('can_report') and len(view.get('active', [])) == 1 and view['active'][0]['before_handover'], view)
    before_max = max_.notes()
    r = lena.post(f'/rental/agreements/{dg}/damages', {'title': 'Delle am Griff', 'kind': 'delle', 'severity': 'optisch', 'photos': PH[:1]})
    d2 = (r.json or {}).get('id')
    check('Lena meldet einen Vorschaden -> 201, wartet auf Bestätigung', r.status_code == 201 and r.json['status'] == 'pending', (r.status_code, r.json))
    check('… Max: Glocke „Vorschaden gemeldet“', any('Vorschaden gemeldet' in n for n in new_notes(max_, before_max)), new_notes(max_, before_max))
    check('Max als Anbieter kann keinen Vorschaden „melden“ (403)', max_.post(f'/rental/agreements/{dg}/damages', {**D, 'photos': PH}).status_code == 403)
    r = max_.patch(f'/equipment/{dcam}/damages/{d2}', {'action': 'confirm'})
    check('Max bestätigt den Vorschaden -> bekannt', r.status_code == 200 and r.json['status'] == 'active', (r.status_code, r.json))
    r = lena.post(f'/rental/agreements/{dg}/damages', {'title': 'Akku hält kaum', 'kind': 'funktion', 'severity': 'stark', 'usage_note': 'nur 10 Minuten Laufzeit', 'photos': PH[:1]})
    d3 = (r.json or {}).get('id')
    with app.app_context():
        from models import Report as _Rep
        n_rep = _Rep.query.filter_by(category='vorschaden_bestritten').count()
    r = max_.patch(f'/equipment/{dcam}/damages/{d3}', {'action': 'dispute', 'text': 'Der Akku war beim Verleih voll funktionsfähig.'})
    with app.app_context():
        n_rep2 = _Rep.query.filter_by(category='vorschaden_bestritten').count()
    check('Max bestreitet einen Vorschaden -> „bestritten“ + Meldung an die Moderation', r.status_code == 200 and r.json['status'] == 'disputed' and n_rep2 == n_rep + 1, (r.status_code, r.json and r.json.get('status'), n_rep, n_rep2))
    lena.post(f'/rental/agreements/{dg}/handover', {})
    check('während der Ausleihe: „behoben“ gesperrt (409)', max_.patch(f'/equipment/{dcam}/damages/{d1}', {'action': 'repair'}).status_code == 409)
    check('während der Ausleihe: ändern gesperrt (409)', max_.patch(f'/equipment/{dcam}/damages/{d1}', {'action': 'update', 'title': 'Nur ein kleiner Kratzer'}).status_code == 409)
    with app.app_context():
        a = RentalAgreement.query.get(dg); a.handed_over_at = datetime.utcnow() - timedelta(hours=2); db.session.commit()
    check('2 h nach der Übergabe: Vorschaden melden geschlossen (409)', lena.post(f'/rental/agreements/{dg}/damages', {**D, 'photos': PH}).status_code == 409)
    lena.patch(f'/rental/agreements/{dg}/confirm-return', {'handover_ok': True})
    max_.patch(f'/rental/agreements/{dg}/confirm-return', {'on_time': True})
    check('Ausleihe abgeschlossen', status_of(dg) == 'completed', status_of(dg))
    r = max_.patch(f'/equipment/{dcam}/damages/{d1}', {'action': 'repair', 'note': 'Display getauscht'})
    check('danach: Max markiert als behoben -> 200', r.status_code == 200 and r.json['status'] == 'repaired', (r.status_code, r.json))
    pub = anon.get(f'/equipment/{dcam}/damages').json or {}
    check('… nicht mehr bei „bekannt“, aber im Verlauf „behoben“ sichtbar', d1 not in [x['id'] for x in pub['active']] and d1 in [x['id'] for x in pub['repaired']], pub)
    with app.app_context():
        from models import EquipmentDamage as _ED
        x = _ED.query.get(d1); x.created_at = datetime.utcnow() - timedelta(hours=1); db.session.commit()
    check('Löschen nach 30 Minuten -> 409 (nur „behoben“)', max_.c.delete(f'/equipment/{dcam}/damages/{d1}', headers=max_.h).status_code == 409)
    check('fremde Meldung (von Lena) kann Max nicht löschen (403)', max_.c.delete(f'/equipment/{dcam}/damages/{d2}', headers=max_.h).status_code == 403)
    r = max_.post(f'/equipment/{dcam}/damages', {**D, 'title': 'Tippfehler-Eintrag', 'photos': PH[:1]})
    check('frischer Eintrag: Löschen innerhalb 30 Minuten -> 204', max_.c.delete(f"/equipment/{dcam}/damages/{r.json['id']}", headers=max_.h).status_code == 204)
    with app.app_context():
        from models import DamageClaim as _DC, User as _U
        claim = _DC.query.filter_by(agreement_id=agK).first()
        admin_id = _U.query.filter_by(is_admin=True).first().id
        claim_id = claim.id if claim else None
    admin = Person('Admin', 'admin', admin_id)
    # Beta ohne Kaution: 'confirmed' mit Begruendung an beide Seiten (seit 2026-10-20, core/damage_cases.py)
    r = admin.patch(f'/admin/damage_claims/{claim_id}', {'status': 'confirmed', 'resolution_notes': 'Schaden ist auf den Fotos eindeutig.'})
    with app.app_context():
        official = _ED.query.filter_by(claim_id=claim_id).first()
        official = (official.source, official.status) if official else None
    check('bestätigter Schadensfall -> offizieller Eintrag bei der Anzeige', r.status_code == 200 and official == ('claim', 'active'), (r.status_code, official))

    print('\n== WIKI: Community-Orte pflegen (Score, Vorschläge, Prüfung) + Scout + Wanderpokale ==')
    r = lena.c.patch(f'/equipment/{cid}', json={'description': 'Lena ändert direkt'}, headers=lena.h)
    check('Lena (kein hoher Score) darf Community-Ort nicht direkt ändern (403)', r.status_code == 403, r.status_code)
    r = lena.post(f'/equipment/{cid}/suggestions', {'changes': {'description': 'Neu: Parkplatz am Tor 2 ist frei.'}, 'note': ''})
    check('Vorschlag ohne Begründung -> 400', r.status_code == 400, r.status_code)
    r = lena.post(f'/equipment/{cid}/suggestions', {'changes': {'description': 'Neu: Parkplatz am Tor 2 ist frei.'}, 'note': 'War am 01.10. selbst dort.'})
    s1 = (r.json or {}).get('id')
    check('Lena schlägt eine Änderung vor -> 201 (offen)', r.status_code == 201 and r.json['status'] == 'open', (r.status_code, r.json))
    check('Lena sieht ihren Vorschlag, darf aber nicht prüfen', (lena.get(f'/equipment/{cid}/suggestions').json or {}).get('can_review') is False
          and lena.get('/community/suggestions').status_code == 403
          and lena.post(f'/community/suggestions/{s1}/decide', {'action': 'accept'}).status_code == 403)
    anna_places = [make_equipment(anna, 4, f'Annas Drehort {n}', listing_type='location') for n in range(5)]
    me = anna.get('/community/me').json or {}
    check('Anna: 5 eigene, NICHT geteilte Drehorte -> nicht vertrauenswürdig (B10 2026-10-27)', not me.get('trusted') and me.get('places') == 0, me)
    with app.app_context():   # Admin gibt sie als Community-Drehorte frei
        from models import Equipment as _EqC
        for eid in anna_places:
            _EqC.query.get(eid).is_community_owned = True
        db.session.commit()
    me = anna.get('/community/me').json or {}
    check('Anna: 5 geteilte Drehorte -> Score 50 = vertrauenswürdig', me.get('score', 0) >= 50 and me.get('trusted'), me)
    r = anna.c.patch(f'/equipment/{cid}', json={'description': 'Anna (vertrauenswürdig) ändert direkt.'}, headers=anna.h)
    check('… darf Community-Ort direkt ändern', r.status_code in (200, 202), (r.status_code, r.get_data(as_text=True)[:200]))
    check('… aber nicht löschen (nur Moderation, 403)', anna.c.delete(f'/equipment/{cid}', headers=anna.h).status_code == 403)
    before_lena = lena.notes()
    r = anna.post(f'/community/suggestions/{s1}/decide', {'action': 'modify', 'changes': {'description': 'Parkplatz an Tor 2 (Stand 10/2026).'}, 'note': 'Etwas gekürzt'})
    with app.app_context():
        desc = _Eq.query.get(cid).description
    check('Anna nimmt Lenas Vorschlag geändert an -> Text übernommen', r.status_code == 200 and r.json['status'] == 'modified' and desc == 'Parkplatz an Tor 2 (Stand 10/2026).', (r.status_code, r.json, desc))
    check('… Lena bekommt Bescheid', any('angenommen' in n for n in new_notes(lena, before_lena)), new_notes(lena, before_lena))
    check('… schon entschieden -> 409', anna.post(f'/community/suggestions/{s1}/decide', {'action': 'reject', 'note': 'doppelt geklickt'}).status_code == 409)
    r = anna.post(f'/equipment/{cid}/suggestions', {'changes': {'place_details': {'noise': 'laut'}}, 'note': 'Baustelle nebenan'})
    s2 = (r.json or {}).get('id')
    check('eigenen Vorschlag prüft jemand anderes (403)', anna.post(f'/community/suggestions/{s2}/decide', {'action': 'accept'}).status_code == 403)
    check('Ablehnen ohne Begründung -> 400', admin.post(f'/community/suggestions/{s2}/decide', {'action': 'reject'}).status_code == 400)
    r = admin.post(f'/community/suggestions/{s2}/decide', {'action': 'accept'})
    with app.app_context():
        noise = json.loads(_Eq.query.get(cid).place_details or '{}').get('noise')
    check('Moderation nimmt Annas Vorschlag an -> Ortsangabe geändert', r.status_code == 200 and noise == 'laut', (r.status_code, noise))
    rej = []
    for n in range(3):
        rj = lena.post(f'/equipment/{cid}/suggestions', {'changes': {'description': f'Falscher Text {n} ohne Beleg'}, 'note': 'einfach so'})
        rej.append((rj.json or {}).get('id'))
    for sid in rej:
        admin.post(f'/community/suggestions/{sid}/decide', {'action': 'reject', 'note': 'keine Quelle'})
    me = lena.get('/community/me').json or {}
    check('Abzug schonend: 3 abgelehnte Vorschläge -> nur der 3. kostet 2 Punkte', me.get('rejected') == 3 and me.get('points_lost') == 2
          and me.get('score') == max(0, me.get('points_gained', 0) - 2), me)
    scout = next((b for b in (lena.get('/user/6').json or {}).get('guild', {}).get('badges', []) if b['key'] == 'scout'), {})
    check('Scout-Abzeichen zählt angenommene Vorschläge (Lena ≥ 1)', scout.get('name') == 'Scout' and scout.get('value', 0) >= 1, scout)
    for person, uid in ((lena, 6), (Kira, 7), (anna, 2)):
        person.post(f'/user/{uid}/favorite/equipment/{cam}', {'equipment_id': cam, 'user_id': uid})
    with app.app_context():
        from core.community import refresh_traveling
        refresh_traveling(force=True)
    awards = anon.get('/community/awards').json or []
    eq_award = next((a for a in awards if a['kind'] == 'equipment'), {})
    holder = (eq_award.get('holder') or {}).get('id')
    check('Wanderpokal „Equipment des Moments“ hat einen Halter', holder is not None, awards)
    trav = (anon.get(f'/equipment/{holder}').json or {}).get('traveling') if holder else None
    check('… und die Anzeige zeigt den Pokal', trav and trav[0]['kind'] == 'equipment', trav)

    print('\n== SEARCH: gespeicherte Suchen + Benachrichtigung, Skill-Rechte, Unterkategorie ==')
    r = lena.post('/my/saved-searches', {'kind': 'equipment', 'filters': {'search': 'Sigma'}})
    ss1 = (r.json or {}).get('id')
    check('Lena speichert Suche „Sigma“ (Equipment) -> 201', r.status_code == 201 and r.json['notify'], (r.status_code, r.json))
    check('… dieselbe Suche nochmal -> 409', lena.post('/my/saved-searches', {'kind': 'equipment', 'filters': {'search': 'Sigma'}}).status_code == 409)
    lena.post('/my/saved-searches', {'kind': 'project', 'filters': {'search': 'Musikvideo'}})
    with app.app_context():
        from models import Skill as _Skill
        sk = _Skill.query.first()
        sk_id, sk_name = (sk.id, sk.name) if sk else (None, None)
    lena.post('/my/saved-searches', {'kind': 'person', 'filters': {'skill': sk_name}})
    before_lena = lena.notes()
    make_equipment(max_, 1, 'Sigma 18-35 Art')
    make_equipment(max_, 1, 'Canon Zoom')
    hits = [n for n in new_notes(lena, before_lena) if 'passt zu' in n]
    check('neue passende Anzeige -> Lena bekommt genau 1 Glocke (Canon passt nicht)', len(hits) == 1 and 'Sigma' in hits[0], hits)
    before_lena = lena.notes()
    Kira.post('/projects', {'title': 'Musikvideo im Hafen', 'user_id': 7})
    check('neues passendes Projekt -> Glocke', any('Projekt passt' in n for n in new_notes(lena, before_lena)), new_notes(lena, before_lena))
    check('fremde Skills ändern verboten (403)', lena.post('/users/7/skills', {'skill_id': sk_id}).status_code == 403)
    before_lena = lena.notes()
    r = Kira.post('/users/7/skills', {'skill_id': sk_id, 'experience_level': 'Beginner'})
    check('Kira fügt eigenen Skill hinzu -> Lena (Personen-Suche) bekommt Glocke', r.status_code in (201, 400) and (r.status_code == 400 or any('Person passt' in n for n in new_notes(lena, before_lena))), (r.status_code, new_notes(lena, before_lena)))
    lena.c.patch(f'/my/saved-searches/{ss1}', json={'notify': False}, headers=lena.h)
    before_lena = lena.notes()
    make_equipment(max_, 1, 'Sigma 24-70')
    check('Benachrichtigung aus -> keine Glocke, aber Treffer gezählt', not [n for n in new_notes(lena, before_lena) if 'passt zu' in n]
          and next(x for x in lena.get('/my/saved-searches').json if x['id'] == ss1)['match_count'] >= 2)
    check('Suche löschen -> 204', lena.c.delete(f'/my/saved-searches/{ss1}', headers=lena.h).status_code == 204)
    r = max_.post('/equipment', {'name': 'Wand mit Graffiti', 'type': 'Außenbereich', 'sub_type': 'Grafitti-Wand', 'description': 'x',
                                 'state': 'NRW', 'city': 'Köln', 'postal_code': '50667', 'owner_id': 1, 'listing_type': 'location',
                                 'totalQuantity': 1, 'availableQuantity': 1})
    check('Unterkategorie wird beim Einstellen gespeichert', r.status_code == 201 and r.json['equipment'].get('sub_type') == 'Grafitti-Wand', (r.status_code, r.json and r.json.get('equipment', {}).get('sub_type')))

    print('\n== RESP: Verantwortung in Projekt-Ausleihen (Anteile, Zustimmung, Einfrieren) ==')
    with app.app_context():
        from models import ProjectMember as _PM, DamageClaim as _DC2
        db.session.add(_PM(project_id=bp, user_id=7, permission_level='collaborator', status='active', role_display='Kamera'))
        db.session.commit()
    check('Team-Mitglied Kira sieht die Verteilung, Fremde (Lena) nicht', Kira.get(f'/project/{bp}/responsibility').status_code == 200
          and lena.get(f'/project/{bp}/responsibility').status_code == 403)
    check('Anteil an Nicht-Mitglied -> 400', anna.post(f'/project/{bp}/responsibility', {'pe_id': n1, 'person': {'type': 'user', 'id': 6}, 'percent': 30}).status_code == 400)
    before_Kira = Kira.notes()
    r = anna.post(f'/project/{bp}/responsibility', {'pe_id': n1, 'person': {'type': 'user', 'id': 7}, 'percent': 40, 'note': 'Du bedienst die Kamera'})
    r1 = (r.json or {}).get('id')
    check('Anna schlägt Kira 40 % vor -> offen + Glocke', r.status_code == 201 and r.json['status'] == 'proposed'
          and any('Verantwortung vorgeschlagen' in n for n in new_notes(Kira, before_Kira)), (r.status_code, r.json))
    check('Anna kann ihren eigenen Vorschlag nicht selbst annehmen (403)', anna.post(f'/project/responsibility/{r1}/answer', {'action': 'accept'}).status_code == 403)
    Kira.post(f'/project/responsibility/{r1}/answer', {'action': 'accept'})
    need = next(x for x in Kira.get(f'/project/{bp}/responsibility').json['needs'] if x['pe_id'] == n1)
    pct = {(s['person'] or {}).get('id'): s['percent'] for s in need['effective']['shares']}
    check('Kira nimmt an -> Kira 40 %, Rest 60 % bei der buchenden Person (Anna)', pct.get(7) == 40 and pct.get(2) == 60, need['effective'])
    r = Kira.post(f'/project/{bp}/responsibility', {'pe_id': n1, 'person': {'type': 'user', 'id': 7}, 'percent': 10, 'note': 'Bin nur halbtags da'})
    r2 = (r.json or {}).get('id')
    check('Kira will weniger: eigener Vorschlag, aber nicht selbst annehmbar', r.status_code == 201 and Kira.post(f'/project/responsibility/{r2}/answer', {'action': 'accept'}).status_code == 403)
    anna.post(f'/project/responsibility/{r2}/answer', {'action': 'accept'})
    need = next(x for x in anna.get(f'/project/{bp}/responsibility').json['needs'] if x['pe_id'] == n1)
    pct = {(s['person'] or {}).get('id'): s['percent'] for s in need['effective']['shares']}
    check('… Anna stimmt zu -> Kira 10 %, Anna 90 % (alter Anteil ersetzt)', pct.get(7) == 10 and pct.get(2) == 90, need['effective'])
    check('mehr als 100 % -> 400', anna.post(f'/project/{bp}/responsibility', {'person': {'type': 'user', 'id': 7}, 'percent': 120}).status_code == 400)
    ag_n1 = need['agreement_id']
    accept_both(max_, anna, ag_n1)
    anna.post('/rental/agreements/confirm', {'ids': [ag_n1], 'terms_accepted': True})
    anna.post(f'/rental/agreements/{ag_n1}/handover', {})
    check('nach der Übergabe eingefroren: neuer Vorschlag -> 409',
          anna.post(f'/project/{bp}/responsibility', {'pe_id': n1, 'person': {'type': 'user', 'id': 7}, 'percent': 50}).status_code == 409)
    with app.app_context():
        db.session.add(_DC2(agreement_id=ag_n1, reported_by='owner', description='Display gesprungen',
                            amount_claimed_cents=20000, status='resolved_deposit'))
        db.session.commit()
    resp = max_.get(f'/rental/agreements/{ag_n1}/responsibility').json or {}
    split = {(s['person'] or {}).get('id'): s.get('damage_cents') for s in resp.get('shares', [])}
    check('Ausleihe zeigt eingefrorene Verteilung + Aufteilung des Schadens (200 € -> 20 € / 180 €)',
          resp.get('frozen') and split.get(7) == 2000 and split.get(2) == 18000, resp)

    print('\n== AGE: Altersregeln (unter 14 / 14-15 / 16-17, Eltern-Zustimmung) ==')
    import core.mail as _mail
    import re as _re
    PARENT = []
    _mail.send_email = lambda to, subject, body: PARENT.append((to, subject, body)) or True
    from datetime import date as _date
    def _dob(years, days=40):
        d = _date.today().replace(year=_date.today().year - years) - timedelta(days=days)
        return d.isoformat()
    def _signup(mail, dob, parent=None):
        body = {'firstName': 'Kid', 'lastName': 'Test', 'email': mail, 'password': 'Kamera leihen 2027 Ruhr', 'date_of_birth': dob,
                'postal_code': '40213', 'accepted_terms': True, 'accepted_disclaimer': True}
        if parent:
            body['parent_email'] = parent
        return anon.post('/users', json=body)
    def _uid(mail):   # die Registrierung nennt keine Nummer mehr (F143) -- Konto ueber die E-Mail suchen
        from encryption import hmac_email as _hm
        from models import User
        with app.app_context():
            row = User.query.filter_by(email_hash=_hm(mail)).first()
            return row.id if row else None
    def _token(to):
        mails = [m for m in PARENT if m[0] == to]
        found = _re.search(r'/eltern/([A-Za-z0-9_-]+)', mails[-1][2]) if mails else None
        return found.group(1) if found else None
    def _confirm(mail):   # wie ein Mensch: den Link aus der Bestaetigungs-Mail oeffnen -- seit 6.11.2026 gibt es ohne Bestaetigung keine Sitzung
        found = [m for m in PARENT if m[0] == mail and '/verify-email/' in m[2]]
        tok = _re.search(r'/verify-email/([A-Za-z0-9_-]+)', found[-1][2]).group(1) if found else None
        return bool(tok) and anon.get(f'/verify-email/{tok}').status_code == 200
    check('unter 14 -> kein Konto (400)', _signup('kid12@test.example', _dob(12)).status_code == 400)
    check('15 ohne Eltern-E-Mail -> 400', _signup('kid15@test.example', _dob(15)).status_code == 400)
    r = _signup('kid15@test.example', _dob(15), 'eltern15@test.example')
    kid15_id = _uid('kid15@test.example')
    check('Kind 15: Link aus der Bestaetigungs-Mail oeffnet (200)', _confirm('kid15@test.example'))
    check('15 mit Eltern-E-Mail -> Konto + E-Mail an die Eltern', r.status_code == 201 and _token('eltern15@test.example'), (r.status_code, PARENT[-1:]))
    r_new = _signup('kid15b@test.example', _dob(15), 'eltern15b@test.example')
    n_mail = len(PARENT)
    r_dup = _signup('kid15@test.example', _dob(15), 'eltern15@test.example')
    check('Registrierung antwortet bei neuer und bekannter Adresse gleich (201, gleicher Text, keine Nummer) -- F143',
          r_new.status_code == r_dup.status_code == 201 and r_new.json == r_dup.json and 'id' not in r_dup.json, (r_new.json, r_dup.json))
    _signup('kid15@test.example', _dob(15), 'eltern15@test.example')
    _signup('kid15@test.example', _dob(15), 'eltern15@test.example')
    notices = [m for m in PARENT[n_mail:] if m[0] == 'kid15@test.example' and 'schon ein CrewKit-Konto' in m[1]]
    with app.app_context():
        from encryption import hmac_email as _hm0
        same = User.query.filter_by(email_hash=_hm0('kid15@test.example')).count()
    check('Bekannte Adresse: Hinweis-Mail an das bestehende Konto (hoechstens 2 je Tag), kein zweites Konto, keine Eltern-Mail', len(notices) == 2 and same == 1
          and not [m for m in PARENT[n_mail:] if m[0] == 'eltern15@test.example'], (len(notices), same))
    kid15 = Person('Kid 15', 'user', kid15_id)
    r = kid15.post('/thread/start', {'recipient_id': 1, 'recipient_type': 'owner', 'content': 'Hallo!'})
    check('ohne Zustimmung: nichts schreiben (403, parental_consent_missing)', r.status_code == 403 and (r.json or {}).get('parental_consent_missing'), (r.status_code, r.json))
    t15 = _token('eltern15@test.example')
    info = anon.get(f'/parental-consent/{t15}').json or {}
    check('Eltern-Link zeigt Vorname + Alter', info.get('child_first_name') == 'Kid' and info.get('child_age') == 15, info)
    check('zustimmen ohne Haftungs-Hinweis -> 400', anon.post(f'/parental-consent/{t15}', json={'decision': 'confirm'}).status_code == 400)
    check('Eltern stimmen zu -> 200', anon.post(f'/parental-consent/{t15}', json={'decision': 'confirm', 'accept_liability': True}).status_code == 200)
    r = book(kid15, kid15_id, cam, 50, 51)
    check('15 mit Zustimmung: Ausleihen schließen die Eltern ab (400)', r.status_code == 400 and 'Unter 16' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    r = _signup('kid17@test.example', _dob(17), 'eltern17@test.example')
    kid17_id = _uid('kid17@test.example')
    check('Kind 17: Link aus der Bestaetigungs-Mail oeffnet (200)', _confirm('kid17@test.example'))
    anon.post(f"/parental-consent/{_token('eltern17@test.example')}", json={'decision': 'confirm', 'accept_liability': True})
    kid17 = Person('Kid 17', 'user', kid17_id)
    paid = make_equipment(max_, 1, 'Bezahl-Mikro', daily_eur=10)
    r = book(kid17, kid17_id, paid, 52, 53)
    check('17: kostenpflichtiges Angebot -> 400', r.status_code == 400 and 'kostenlose' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    free = make_equipment(max_, 1, 'Gratis-Kabeltrommel')
    r = book(kid17, kid17_id, free, 52, 53)
    k17ag = (r.json or {}).get('id')
    check('17: kostenloses Angebot bis T1 -> Anfrage 201', r.status_code == 201, (r.status_code, r.json))
    max_.patch(f'/rental/agreements/{k17ag}', {'owner_decision': 'accept'})
    n_before = len(PARENT)
    r = kid17.post('/rental/agreements/confirm', {'ids': [k17ag], 'terms_accepted': True})
    check('17: verbindlich bestätigen -> 409, Eltern bekommen Bestätigungs-E-Mail', r.status_code == 409 and len(PARENT) == n_before + 1, (r.status_code, r.json))
    anon.post(f"/parental-consent/{_token('eltern17@test.example')}", json={'decision': 'confirm', 'accept_liability': True})
    r = kid17.post('/rental/agreements/confirm', {'ids': [k17ag], 'terms_accepted': True})
    check('… nach Zustimmung der Eltern -> bestätigt', r.status_code in (200, 201) and status_of(k17ag) == 'active', (r.status_code, r.json, status_of(k17ag)))
    with app.app_context():
        from core.age import listing_problem as _lp
        from models import User as _U2
        _k = _U2.query.get(kid17_id)
        lp_offer, lp_req = _lp(_k, 'offer'), _lp(_k, 'request')
    check('unter 18: keine Verleih-Anzeigen, Gesuche ja', bool(lp_offer) and lp_req is None, (lp_offer, lp_req))

    print('\n== EXTRA: Ausweis-Prüfung, Sofort buchen, Set, Kalender, Wartungs-Heft, Einladen ==')
    from datetime import date as _d2
    in3y = _d2.today().replace(year=_d2.today().year + 3).isoformat()
    r = admin.post('/admin/verification', {'person': {'type': 'user', 'id': 7}, 'method': 'in_person', 'document_valid_until': in3y, 'note': 'Uni-Termin'})
    check('Moderation: Ausweis vor Ort geprüft -> Abzeichen bis Ausweis-Ablauf (≤ 5 Jahre)', r.status_code == 201 and r.json['verified'] and r.json['until'] == in3y, (r.status_code, r.json))
    check('… öffentlich sichtbar: nur „geprüft“ und Datum', (anon.get('/user/7').json or {}).get('verification', {}).get('verified') is True)
    check('Methode eID ist noch nicht angebunden (400)', admin.post('/admin/verification', {'person': {'type': 'user', 'id': 6}, 'method': 'eid'}).status_code == 400)
    check('nur Moderation darf prüfen (Lena 403)', lena.post('/admin/verification', {'person': {'type': 'user', 'id': 6}}).status_code in (401, 403))
    inst = make_equipment(max_, 1, 'Sofort-Stativ')
    max_.c.patch(f'/equipment/{inst}', json={'instant_booking': True}, headers=max_.h)
    with app.app_context():
        from core.instant import trusted_renter
        Kira_ok, Kira_why = trusted_renter(7)
        lena_ok, _ = trusted_renter(6)
    r = book(Kira, 7, inst, 160, 161)
    with app.app_context():
        dec = RentalAgreement.query.get(r.json['id']).owner_decision
    check(f'Sofort buchen: Kira {"vertrauenswürdig" if Kira_ok else "noch nicht (" + str(Kira_why) + ")"} -> {"angenommen" if Kira_ok else "normale Anfrage"}',
          dec == ('accept' if Kira_ok else 'pending'), (dec, Kira_ok, Kira_why))
    r = book(lena, 6, inst, 170, 171)
    with app.app_context():
        dec = RentalAgreement.query.get(r.json['id']).owner_decision
    check('Sofort buchen: Lena ohne Ausweis-Prüfung -> normale Anfrage', not lena_ok and dec == 'pending', dec)
    r = max_.post('/equipment', {'name': 'Kamera-Set komplett', 'type': 'Kamera', 'description': 'x', 'state': 'NRW', 'city': 'Köln',
                                 'postal_code': '50667', 'owner_id': 1, 'totalQuantity': 1, 'availableQuantity': 1,
                                 'kit_contents': [{'qty': 2, 'name': 'Akku'}, {'qty': 1, 'name': 'Käfig'}, {'name': ''}]})
    kit_id = (r.json or {}).get('equipment', {}).get('id')
    kit = json.loads((anon.get(f'/equipment/{kit_id}').json or {}).get('kit_contents') or '[]')
    check('Set-Inhalt gespeichert (leere Zeile verworfen)', kit == [{'qty': 2, 'name': 'Akku'}, {'qty': 1, 'name': 'Käfig'}], kit)
    r = max_.post(f'/equipment/{kit_id}/calendar', {'action': 'new_token'})
    path = (r.json or {}).get('export_path')
    feed = anon.get(path) if path else None
    check('Kalender-Export mit geheimem Link (text/calendar)', feed is not None and feed.status_code == 200 and b'BEGIN:VCALENDAR' in feed.data, path)
    check('… falscher Link -> 404', anon.get(f'/equipment/{kit_id}/calendar.ics?token=falsch').status_code == 404)
    check('Kalender-Import: nur https', max_.post(f'/equipment/{kit_id}/calendar', {'action': 'set_import', 'url': 'http://example.org/a.ics'}).status_code == 400)
    check('… keine internen Adressen (SSRF)', max_.post(f'/equipment/{kit_id}/calendar', {'action': 'set_import', 'url': 'https://127.0.0.1/a.ics'}).status_code == 400)
    check('… fremde Anzeige: 403', lena.post(f'/equipment/{kit_id}/calendar', {'action': 'new_token'}).status_code == 403)
    with app.app_context():
        from core.ical import parse_busy_days
        busy = parse_busy_days('BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nDTSTART;VALUE=DATE:20270105\r\nDTEND;VALUE=DATE:20270108\r\nEND:VEVENT\r\n'
                               'BEGIN:VEVENT\r\nDTSTART:20270110T090000Z\r\nDTEND:20270110T180000Z\r\nEND:VEVENT\r\nEND:VCALENDAR')
    check('iCal lesen: ganztägig (Ende exklusiv) + mit Uhrzeit', sorted(d.isoformat() for d in busy) == ['2027-01-05', '2027-01-06', '2027-01-07', '2027-01-10'], sorted(busy))
    r = max_.post(f'/equipment/{kit_id}/service', {'title': 'Sensor gereinigt', 'done_on': date.today().isoformat()})
    check('Wartungs-Heft: Eintrag + öffentlich sichtbar', r.status_code == 201 and any(e['title'] == 'Sensor gereinigt' for e in anon.get(f'/equipment/{kit_id}/service').json))
    check('… fremde Anzeige: 403', lena.post(f'/equipment/{kit_id}/service', {'title': 'Ich war das'}).status_code == 403)
    ref = (Kira.get('/my/referral').json or {}).get('code')
    r = anon.post('/users', json={'firstName': 'Neu', 'lastName': 'Geworben', 'email': 'geworben@test.example', 'password': 'Kamera leihen 2027 Ruhr',
                                  'date_of_birth': '1995-05-05', 'postal_code': '40213', 'accepted_terms': True,
                                  'accepted_disclaimer': True, 'is_over_18_confirmed': True, 'ref': ref})
    with app.app_context():
        from models import User as _U3
        from encryption import hmac_email as _hm3
        nu = _U3.query.filter_by(email_hash=_hm3('geworben@test.example')).first()
        rb = nu.referred_by if nu else None
    check('Einladen: Code beim Registrieren -> „geworben von Kira“', ref and rb == 7, (ref, rb))

    print('\n== ORG: Organisationen (Hochschule/Verein) mit eigenem Bereich ==')
    status, org = Kira.create_org('Filmhochschule Test', 'hochschule')
    slug = org.get('slug')
    check('Kira bewirbt sich, Admin schaltet frei -> Gründer, Einladungs-Link', status == 201 and org.get('my_role') == 'owner' and org.get('invite_path'), (status, org))
    item_body = {'name': 'Hochschul-Kamera', 'type': 'Kamera', 'description': 'Nur für Studierende', 'state': 'NRW', 'city': 'Köln',
                 'postal_code': '50667', 'org_id': org.get('id'), 'totalQuantity': 1, 'availableQuantity': 1}
    r = Kira.post('/equipment', item_body)
    item = (r.json or {}).get('equipment', {})
    check('Kira stellt internes Equipment für die Organisation ein', r.status_code == 201 and item.get('org_visibility') == 'internal' and item.get('owner_id') == org.get('owner_account_id'),
          (r.status_code, item.get('org_visibility'), item.get('owner_id')))
    check('Lena darf nicht für die Organisation einstellen (403)', lena.post('/equipment', item_body).status_code == 403)
    check('Nicht-Mitglied: interne Anzeige unsichtbar (404) und nicht in der Liste', lena.get(f"/equipment/{item.get('id')}").status_code == 404
          and item.get('id') not in [e['id'] for e in (anon.get('/equipment?per_page=300').json or [])])
    r = book(lena, 6, item.get('id'), 20, 21)
    check('Nicht-Mitglied kann nicht anfragen', r.status_code in (400, 403), (r.status_code, r.json))
    token = org['invite_path'].split('join=')[1]
    r = lena.post(f'/orgs/{slug}/join', {'token': token})
    check('Lena tritt mit Einladungs-Link bei -> Mitglied', r.status_code == 201 and r.json['status'] == 'active', (r.status_code, r.json))
    check('… sieht jetzt die interne Anzeige', lena.get(f"/equipment/{item.get('id')}").status_code == 200)
    before_Kira = Kira.notes()
    r = book(lena, 6, item.get('id'), 20, 21, rules_accepted=False)
    check('Institutions-Geraet mit Regeln ohne "Regeln gelesen": 400 + needs_rules (I27)', r.status_code == 400 and (r.json or {}).get('needs_rules') is True, (r.status_code, r.json))
    r = book(lena, 6, item.get('id'), 20, 21, rules_accepted=True)
    oag = (r.json or {}).get('id')
    check('Lena fragt an -> Kira (Gründer) bekommt die Glocke', r.status_code == 201 and any('Neue Anfrage' in n for n in new_notes(Kira, before_Kira)), (r.status_code, new_notes(Kira, before_Kira)))
    check('… und hat sie bei „zu tun“', oag in todo_ids(Kira, 'incoming'), summary(Kira))
    r = Kira.patch(f'/rental/agreements/{oag}', {'owner_decision': 'accept'})
    check('Kira nimmt für die Organisation an -> 202', r.status_code in (200, 202), (r.status_code, r.get_data(as_text=True)[:200]))
    check('Mitglied Lena darf Einstellungen nicht ändern (403)', lena.c.patch(f'/orgs/{slug}', json={'booking_approval': 'auto'}, headers=lena.h).status_code == 403)
    Kira.c.patch(f'/orgs/{slug}', json={'booking_approval': 'auto', 'join_policy': 'request'}, headers=Kira.h)
    item2 = Kira.post('/equipment', {**item_body, 'name': 'Hochschul-Licht'}).json['equipment']['id']
    r = book(lena, 6, item2, 22, 23)
    with app.app_context():
        dec = RentalAgreement.query.get(r.json['id']).owner_decision
    check('Organisation „automatisch annehmen“: Mitglied sofort angenommen', dec == 'accept', dec)
    r = anna.post(f'/orgs/{slug}/join', {})
    check('Anna fragt den Beitritt an (ohne Link)', r.status_code == 201 and r.json['status'] == 'requested', (r.status_code, r.json))
    mid = next(m['id'] for m in Kira.get(f'/orgs/{slug}/members').json if m['person']['id'] == 2)
    check('Kira nimmt Anna auf', Kira.c.patch(f'/orgs/{slug}/members/{mid}', json={'action': 'approve'}, headers=Kira.h).status_code == 200
          and anna.get(f"/equipment/{item.get('id')}").status_code == 200)
    check('Buchungs-Übersicht nur für Manager:innen', len(Kira.get(f'/orgs/{slug}/bookings').json) == 2 and lena.get(f'/orgs/{slug}/bookings').status_code == 403)
    r = Kira.post(f'/orgs/{slug}/license', {'note': 'Wir brauchen mehr Platz fuer das Semester.'})
    check('Lizenz anfragen -> Moderation; Admin schaltet frei', r.status_code == 200 and admin.c.patch(f"/admin/org-licenses/{org['id']}", json={'action': 'approve'}, headers=admin.h).status_code == 200)

    print('\n== MAP: Pin oder Bereich -- eine Regel für alle Anzeigen ==')
    with app.app_context():
        from core.community_places import COORDS, PLACES as _PL, fill_community_coords
        from models import EquipmentOwner as _EO
        fill_community_coords(log=lambda *_: None)
        missing = [n for n in COORDS if n not in {p['name'] for p in _PL}]
        no_coords = [e.name for e in _Eq.query.filter(_Eq.id.in_(comm_ids)).all() if e.latitude is None]
    check('alle Community-Orte haben feste Koordinaten', not missing and not no_coords, (missing, no_coords))
    r = anon.get(f'/equipment/{cid}').json or {}
    check('Community-Ort ohne Login: Pin, Koordinaten, Adresse', r.get('map_mode') == 'pin' and r.get('latitude') and r.get('address'), (r.get('map_mode'), r.get('latitude'), r.get('address')))
    lst = [e for e in (anon.get('/equipment?per_page=300').json or []) if e['id'] == cid]
    check('… auch in der Liste als Pin', lst and lst[0].get('map_mode') == 'pin', lst[:1])
    cam_map = make_equipment(max_, 1, 'Karten-Test-Kamera')
    with app.app_context():
        _EO.query.get(1).location_public = False
        db.session.commit()
    r = lena.get(f'/equipment/{cam_map}').json or {}
    check('Anbieter „Position privat“: Bereich, keine Straße im Text', r.get('map_mode') == 'area' and r.get('address') is None and r.get('address_hidden') and r.get('postal_code'),
          (r.get('map_mode'), r.get('address'), r.get('postal_code')))
    lst = [e for e in (lena.get('/equipment?per_page=300').json or []) if e['id'] == cam_map]
    check('… auch in der Liste ohne Straße', lst and lst[0].get('address') is None, lst[:1])
    prof = [e for e in (lena.get('/equipment_owner/1').json or {}).get('equipment', []) if e['id'] == cam_map]
    check('… auch im Profil ohne Straße (vorher Leck)', prof and prof[0].get('address') is None and prof[0].get('map_mode') == 'area', prof[:1])
    lst = [e for o in (lena.get('/equipment_owners').json or []) for e in o.get('equipment') or [] if e['id'] == cam_map]
    check('… auch in der Anbieter-Liste ohne Straße', lst and lst[0].get('address') is None, lst[:1])
    r = max_.get(f'/equipment/{cam_map}').json or {}
    check('Max selbst sieht die Straße, Karte zeigt trotzdem den Bereich', r.get('address') == 'Teststraße 1' and r.get('map_mode') == 'area', (r.get('address'), r.get('map_mode')))
    with app.app_context():
        _EO.query.get(1).location_public = True
        db.session.commit()
    r = lena.get(f'/equipment/{cam_map}').json or {}
    check('Anbieter „Position öffentlich“: Pin + Straße', r.get('map_mode') == 'pin' and r.get('address') == 'Teststraße 1', (r.get('map_mode'), r.get('address')))
    priv_place = make_equipment(max_, 1, 'Karten-Test-Hinterhof', listing_type='location')
    r = lena.get(f'/equipment/{priv_place}').json or {}
    check('privater Drehort: Bereich, auch wenn der Anbieter sonst „öffentlich“ hat', r.get('map_mode') == 'area' and r.get('address') is None, (r.get('map_mode'), r.get('address')))
    prof = [e for e in (anon.get('/equipment_owner/1').json or {}).get('equipment', []) if e['id'] == priv_place]
    check('… private Drehort-Adresse auch im Profil versteckt (vorher Leck)', prof and prof[0].get('address') is None, prof[:1])
    org_item = item.get('id')
    with app.app_context():
        from models import Organization as _Org
        org_owner = _Org.query.filter_by(slug=slug).first().owner_account_id
    # Privatsphaere (2026-10-21): Institutionen starten mit "Bereich"; "nur Mitglieder" zeigt Mitgliedern den Pin
    check('Hochschule: Standort startet als Bereich', ((Kira.get(f'/orgs/{slug}').json or {}).get('privacy') or {}).get('location') == 'area')
    r = lena.get(f'/equipment/{org_item}').json or {}
    check('… Mitglied sieht Org-Anzeige als Bereich', r.get('map_mode') == 'area', r.get('map_mode'))
    Kira.c.patch(f'/orgs/{slug}', json={'location_visibility': 'members'}, headers=Kira.h)
    r = lena.get(f'/equipment/{org_item}').json or {}
    check('Admin schaltet „nur Mitglieder“ -> Mitglied sieht Pin', r.get('map_mode') == 'pin', r.get('map_mode'))
    Kira.c.patch(f'/orgs/{slug}', json={'location_public': False}, headers=Kira.h)
    r = lena.get(f'/equipment/{org_item}').json or {}
    check('Alter Schalter „Bereich“ -> Mitglied sieht Bereich', ((Kira.get(f'/orgs/{slug}').json or {}).get('privacy') or {}).get('location') == 'area' and r.get('map_mode') == 'area', r.get('map_mode'))
    prof = [e['id'] for e in (anon.get(f'/equipment_owner/{org_owner}').json or {}).get('equipment', [])]
    check('interne Org-Anzeige nicht im öffentlichen Profil des Org-Kontos (vorher Leck)', org_item not in prof, prof)
    r = Kira.create_org('Filmkollektiv Test', 'kollektiv')[1]
    check('Kollektiv: Standort startet als Bereich (oft Privatwohnung)', (r.get('privacy') or {}).get('location') == 'area', r.get('privacy'))
    with app.app_context():
        from core.community import apply_changes
        ceq = _Eq.query.get(cid)
        apply_changes(ceq, {'description': 'nur Text'})
        kept = ceq.latitude is not None
        apply_changes(ceq, {'address': 'Neuer Eingang 5'})
        cleared = ceq.latitude is None and ceq.longitude is None
        db.session.rollback()
    check('Community-Pflege: neue Adresse löscht alte Koordinaten, Text-Änderung nicht', kept and cleared, (kept, cleared))

    print('\n== ORGRULES: eigene Ausleih-Regeln der Organisation (Standard oder eigene) ==')
    import re as _re
    from datetime import datetime as _dt, timedelta as _td
    o = Kira.get(f'/orgs/{slug}').json or {}
    check('neue Organisation startet mit Standard-Regeln', o.get('rules_mode') == 'standard' and any('7 Tage' in t for t in o.get('rules_summary') or []), (o.get('rules_mode'), o.get('rules_summary')))
    with app.app_context():
        from models import Organization as _Org2
        from core.orgs import create_owner_account as _coa
        old_org = _Org2(name='Altverein', slug='altverein-test', kind='verein', invite_token='x' * 20, created_by_type='user',
                        created_by_id=7, owner_account_id=_coa('Altverein').id)
        db.session.add(old_org)
        db.session.commit()
        old_mode = _Org2.query.filter_by(slug='altverein-test').first().rules_mode
    check('… bestehende Organisationen ohne Regeln (keine Überraschung)', old_mode == 'none', old_mode)
    item3 = Kira.post('/equipment', {**item_body, 'name': 'Hochschul-Ton'}).json['equipment']['id']
    r = book(lena, 6, item3, 30, 39)
    check('Standard: 10 Tage am Stück -> 400 „höchstens 7 Tage“', r.status_code == 400 and '7 Tage' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    r = book(lena, 6, item3, 0, 1)
    check('Standard: heute anfragen -> 400 „im Voraus“', r.status_code == 400 and 'im Voraus' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    r = book(lena, 6, item3, 100, 101)
    check('Standard: 100 Tage im Voraus -> 400', r.status_code == 400 and '90 Tage' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    r = Kira.c.patch(f'/orgs/{slug}', json={'rules_mode': 'custom', 'rules': {'lead_min_days': 5, 'lead_max_days': 3}}, headers=Kira.h)
    check('eigene Regeln: spätester Vorlauf < frühester -> 400', r.status_code == 400, (r.status_code, r.json))
    r = Kira.c.patch(f'/orgs/{slug}', json={'rules_mode': 'custom', 'rules': {'booking_roles': []}}, headers=Kira.h)
    check('eigene Regeln: keine Rolle darf ausleihen -> 400', r.status_code == 400, (r.status_code, r.json))
    with app.app_context():
        from core.org_rules import _open_count
        lena_open = _open_count(_Org2.query.filter_by(slug=slug).first(), [6])
    r = Kira.c.patch(f'/orgs/{slug}', json={'rules_mode': 'custom', 'rules': {'max_days': 2, 'max_active': lena_open + 1, 'pickup_times': 'Mo–Fr 10–16 Uhr, Raum A 0.12'}}, headers=Kira.h)
    o = r.json or {}
    check('Admin speichert eigene Regeln (2 Tage, Abholzeiten)', r.status_code == 200 and o.get('rules_mode') == 'custom' and o['rules']['max_days'] == 2
          and any('Raum A' in t for t in o.get('rules_summary') or []), (r.status_code, o.get('rules')))
    check('Mitglied darf Regeln nicht ändern (403)', lena.c.patch(f'/orgs/{slug}', json={'rules_mode': 'none'}, headers=lena.h).status_code == 403)
    det = lena.get(f'/equipment/{item3}').json or {}
    check('Anzeige zeigt Organisation + Regeln', (det.get('org') or {}).get('slug') == slug and any('2 Tage' in t for t in det['org'].get('rules') or []), det.get('org'))
    r = book(lena, 6, item3, 30, 32)
    check('eigene Regel: 3 Tage -> 400 „höchstens 2 Tage“', r.status_code == 400 and '2 Tage' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    r = book(lena, 6, item3, 30, 31)
    check('… 2 Tage -> 201', r.status_code == 201, (r.status_code, r.json))
    item4 = Kira.post('/equipment', {**item_body, 'name': 'Hochschul-Stativ'}).json['equipment']['id']
    r = book(lena, 6, item4, 30, 31)
    check(f'max. {lena_open + 1} offene Ausleihen erreicht -> 400', r.status_code == 400 and 'offene Ausleihen' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    r = book(Kira, 7, item4, 50, 54)
    check('Gründer (Manager-Rolle) ist von den Regeln ausgenommen', r.status_code == 201, (r.status_code, r.json))
    Kira.c.patch(f'/orgs/{slug}', json={'rules_mode': 'custom', 'rules': {'max_days': 2, 'max_active': 20, 'booking_roles': ['owner', 'admin', 'manager']}}, headers=Kira.h)
    r = book(anna, 2, item4, 33, 34)
    check('Rolle „Mitglied“ darf nicht ausleihen -> 400', r.status_code == 400 and 'dürfen nur' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    Kira.c.patch(f'/orgs/{slug}', json={'rules_mode': 'custom', 'rules': {'max_days': 2, 'max_active': 20, 'briefing_required': True, 'briefing_text': 'Termin im Medienzentrum'}}, headers=Kira.h)
    r = book(anna, 2, item4, 33, 34)
    check('Pflicht-Einweisung fehlt -> 400 mit Hinweis', r.status_code == 400 and 'Medienzentrum' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    anna_mid = next(m['id'] for m in Kira.get(f'/orgs/{slug}/members').json if m['person']['id'] == 2 and m['person']['type'] == 'user')
    check('Mitglied darf keine Einweisung eintragen (403)', lena.c.patch(f'/orgs/{slug}/members/{anna_mid}', json={'action': 'brief'}, headers=lena.h).status_code == 403)
    Kira.c.patch(f'/orgs/{slug}/members/{anna_mid}', json={'action': 'brief'}, headers=Kira.h)
    r = book(anna, 2, item4, 33, 34)
    check('… nach Einweisung durch Kira -> 201', r.status_code == 201, (r.status_code, r.json))
    ap = anna.post('/projects', {'title': 'Org-Regel-Projekt', 'user_id': 2}).json['id']
    anna.post(f'/project/{ap}/dates', {'date': days(60)[:10], 'label': 'Drehtag 1'})
    anna.post(f'/project/{ap}/dates', {'date': days(63)[:10], 'label': 'Drehtag 2'})
    an = anna.post(f'/project/{ap}/equipment', {'equipment_id': item3, 'category': 'Kamera'}).json['id']
    r = anna.post(f'/project/{ap}/equipment/{an}/request', {})
    check('Projekt-Anfrage: Regeln gelten auch dort (4 Tage > 2)', r.status_code >= 400 and '2 Tage' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    Kira.c.patch(f'/orgs/{slug}', json={'rules_mode': 'none'}, headers=Kira.h)
    check('„Keine Regeln“ -> keine Zusammenfassung', not (Kira.get(f'/orgs/{slug}').json or {}).get('rules_summary'))

    print('\n== ORGDOMAIN: Beitritt per E-Mail-Domain ==')
    import core.mail as _mail
    import core.org_domains as _od
    ORG_MAILS = []
    _mail.send_email = lambda to, subject, body: ORG_MAILS.append((to, subject, body)) or True
    dns = {'answer': [], 'health': 'ok'}

    def _fake_dns(name, **kw):
        if name == _od.HEALTH_NAME:
            return dns['health'], []
        if dns['answer'] is None:
            return 'unreachable', []
        if dns['answer'] == 'servfail':
            return 'servfail', []
        return 'ok', list(dns['answer'])
    _od.txt_query = _fake_dns
    r = Kira.post(f'/orgs/{slug}/domains', {'domain': 'gmail.com'})
    check('Freemail-Domain -> 400', r.status_code == 400, (r.status_code, r.json))
    r = Kira.post(f'/orgs/{slug}/domains', {'domain': '@FilmHS-Test.de'})
    dom = r.json or {}
    check('Domain anlegen -> wartet, mit DNS-Anleitung', r.status_code == 201 and dom.get('domain') == 'filmhs-test.de' and dom.get('status') == 'pending'
          and dom.get('txt_value', '').startswith('crewkit-verify='), (r.status_code, dom))
    check('Mitglied darf keine Domain anlegen (403)', lena.post(f'/orgs/{slug}/domains', {'domain': 'x-test.de'}).status_code == 403)
    r = Kira.c.patch(f"/orgs/{slug}/domains/{dom['id']}", json={'action': 'check_dns'}, headers=Kira.h)
    check('DNS-Eintrag fehlt -> 409 mit Anleitung', r.status_code == 409 and '_crewkit.filmhs-test.de' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    dns['answer'] = None
    r = Kira.c.patch(f"/orgs/{slug}/domains/{dom['id']}", json={'action': 'check_dns'}, headers=Kira.h)
    check('DNS nicht erreichbar -> 503 (nicht „falsch“)', r.status_code == 503, r.status_code)
    dns['answer'] = ['v=spf1 -all', dom['txt_value']]
    r = Kira.c.patch(f"/orgs/{slug}/domains/{dom['id']}", json={'action': 'check_dns'}, headers=Kira.h)
    check('DNS-Eintrag da -> Domain aktiv', r.status_code == 200 and r.json['status'] == 'active' and r.json['method'] == 'dns', (r.status_code, r.json))
    check('… Seite der Organisation zeigt die Domain', 'filmhs-test.de' in ((anon.get(f'/orgs/{slug}').json or {}).get('domains') or []))
    r = Kira.post('/orgs/filmkollektiv-test/domains', {'domain': 'filmhs-test.de'})
    check('andere Organisation: gleiche Domain -> 409', r.status_code == 409 and 'gehört schon' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    r = anon.post('/org-domains/lookup', json={'email': 'jemand@filmhs-test.de'})
    check('Suche nach Adresse findet die Organisation', r.status_code == 200 and any(x['slug'] == slug for x in r.json), (r.status_code, r.json))
    r = max_.post(f'/orgs/{slug}/domain-join', {'email': 'max@andere-domain.de'})
    check('fremde Domain -> 400', r.status_code == 400, (r.status_code, r.json))
    ORG_MAILS.clear()
    r = max_.post(f'/orgs/{slug}/domain-join', {'email': 'Max.M@filmhs-test.de'})
    link = _re.search(r'/org/beitreten/(\S+)', ORG_MAILS[-1][2]).group(1) if ORG_MAILS else ''
    check('Max: Beitritt per Adresse -> Mail mit Link an diese Adresse', r.status_code == 200 and ORG_MAILS and ORG_MAILS[-1][0] == 'max.m@filmhs-test.de' and link, (r.status_code, ORG_MAILS[-1:]))
    check('… noch kein Mitglied', max_.get(f'/orgs/{slug}').json.get('my_role') is None)
    r = lena.post('/org-domains/join-confirm', {'token': link})
    check('fremdes Konto kann den Link nicht nutzen (403)', r.status_code == 403, (r.status_code, r.json))
    r = max_.post('/org-domains/join-confirm', {'token': link})
    check('Max bestätigt -> Mitglied ohne Admin-Freigabe', r.status_code == 200 and max_.get(f'/orgs/{slug}').json.get('my_role') == 'member', (r.status_code, r.json))
    check('… Link nur einmal gültig', max_.post('/org-domains/join-confirm', {'token': link}).status_code == 404)
    mrow = next((m for m in Kira.get(f'/orgs/{slug}/members').json if m['person']['type'] == 'owner' and m['person']['id'] == 1), {})
    check('Admin sieht nur die Domain, nicht die Adresse', mrow.get('via_domain') == 'filmhs-test.de' and 'max.m' not in json.dumps(mrow), mrow)
    r = Kira.post(f'/orgs/{slug}/domains', {'domain': 'filmhs-zwei.de'})
    d2 = (r.json or {}).get('id')
    r = Kira.c.patch(f'/orgs/{slug}/domains/{d2}', json={'action': 'send_mail', 'address': 'chef@filmhs-zwei.de'}, headers=Kira.h)
    check('Mail-Weg: nur feste Admin-Adressen (400)', r.status_code == 400, (r.status_code, r.json))
    ORG_MAILS.clear()
    r = Kira.c.patch(f'/orgs/{slug}/domains/{d2}', json={'action': 'send_mail', 'address': 'webmaster@filmhs-zwei.de'}, headers=Kira.h)
    dlink = _re.search(r'/org/domain/(\S+)', ORG_MAILS[-1][2]).group(1) if ORG_MAILS else ''
    check('Mail an webmaster@ mit Link', r.status_code == 200 and dlink, (r.status_code, ORG_MAILS[-1:]))
    r = anon.post('/org-domains/confirm', json={'token': dlink})
    check('… Bestätigung ohne Login -> Domain aktiv (1 Jahr)', r.status_code == 200 and any(d['domain'] == 'filmhs-zwei.de' and d['status'] == 'active' and d['method'] == 'mail'
          for d in Kira.get(f'/orgs/{slug}/domains').json), (r.status_code, r.json))

    with app.app_context():
        from models import OrgDomain as _ODm, OrgMember as _OM
        now = _dt.utcnow()
        d = _ODm.query.get(dom['id'])
        d.last_check_at = now - _td(days=31)
        db.session.commit()
        dns['answer'] = []
        _od.run_checks(now=now)
        f1 = (_ODm.query.get(dom['id']).fail_count, _ODm.query.get(dom['id']).paused_at)
        _ODm.query.get(dom['id']).last_check_at = now - _td(days=2)
        db.session.commit()
        dns['answer'] = None
        _od.run_checks(now=now)
        f_unreach = _ODm.query.get(dom['id']).fail_count
        dns['answer'] = []
        _od.run_checks(now=now)
        paused = _ODm.query.get(dom['id']).paused_at is not None
    check('Monats-Prüfung: 1. Fehlschlag pausiert noch nicht', f1[0] == 1 and f1[1] is None, f1)
    check('… DNS gestört zählt nicht als Fehlschlag', f_unreach == 1, f_unreach)
    check('… 2. Fehlschlag -> pausiert + Glocke für Admins', paused and any('pausiert' in n for n in Kira.notes()), paused)
    r = lena.post(f'/orgs/{slug}/domain-join', {'email': 'lena@filmhs-test.de'})
    check('pausierte Domain: kein Beitritt per Adresse (400)', r.status_code == 400, (r.status_code, r.json))
    with app.app_context():
        _ODm.query.get(dom['id']).last_check_at = now - _td(days=2)
        db.session.commit()
        dns['answer'] = [dom['txt_value']]
        _od.run_checks(now=now)
        resumed = _ODm.query.get(dom['id']).paused_at is None
        d2row = _ODm.query.get(d2)
        d2row.expires_at = now - _td(days=1)
        db.session.commit()
        _od.run_checks(now=now)
        mail_paused = _ODm.query.get(d2).paused_at is not None
    check('Eintrag wieder da -> Pause endet von selbst', resumed)
    check('Mail-Bestätigung nach 1 Jahr abgelaufen -> pausiert', mail_paused)
    with app.app_context():
        m = _OM.query.filter_by(person_type='owner', person_id=1).filter(_OM.domain_confirmed_at.isnot(None)).first()
        m.domain_confirmed_at = now - _td(days=366)
        db.session.commit()
        ORG_MAILS.clear()
        _od.run_checks(now=now)
        sent = [x for x in ORG_MAILS if x[0] == 'max.m@filmhs-test.de' and 'bestätige deine Mitgliedschaft' in x[1]]
        m = _OM.query.filter_by(person_type='owner', person_id=1).filter(_OM.domain_confirmed_at.isnot(None)).first()
        m.reconfirm_sent_at = now - _td(days=31)
        db.session.commit()
        _od.run_checks(now=now)
        gone = _OM.query.filter_by(person_type='owner', person_id=1, org_id=item_body['org_id']).first() is None
    check('nach 1 Jahr: Neu-Bestätigung per Mail an die Adresse', len(sent) == 1, ORG_MAILS)
    check('… ohne Bestätigung nach 30 Tagen: Mitgliedschaft endet (Rolle Mitglied)', gone)

    print('\n== ORGFIX: Befunde der unabhängigen Prüfung (2026-10-07) ==')
    from types import SimpleNamespace as _NS
    from encryption import hmac_email as _hmac
    # 1) Domain-Link an wiederverwendete Zeilen-Nummer
    r = Kira.post(f'/orgs/{slug}/domains', {'domain': 'eigene-test-domain.de'})
    x_id = r.json['id']
    ORG_MAILS.clear()
    Kira.c.patch(f'/orgs/{slug}/domains/{x_id}', json={'action': 'send_mail', 'address': 'admin@eigene-test-domain.de'}, headers=Kira.h)
    xlink = _re.search(r'/org/domain/(\S+)', ORG_MAILS[-1][2]).group(1)
    Kira.c.delete(f'/orgs/{slug}/domains/{x_id}', headers=Kira.h)
    r = Kira.post(f'/orgs/{slug}/domains', {'domain': 'fremde-uni-test.de'})
    y = r.json
    r = anon.post('/org-domains/confirm', json={'token': xlink})
    ystat = next(d['status'] for d in Kira.get(f'/orgs/{slug}/domains').json if d['id'] == y['id'])
    check('alter Domain-Link bestätigt keine neue Domain (auch bei gleicher Zeilen-Nummer)', r.status_code == 404 and ystat == 'pending', (r.status_code, ystat, x_id, y['id']))
    Kira.c.delete(f"/orgs/{slug}/domains/{y['id']}", headers=Kira.h)
    # 2) Beitritts-Link fuer eine andere Organisation / andere Adresse
    with app.app_context():
        from core.mail import create_verification_token as _cvt
        from models import Organization as _Org3, OrgMember as _OM3
        other_org = _Org3.query.filter_by(slug='filmkollektiv-test').first()
        row = _OM3(org_id=other_org.id, person_type='user', person_id=6, role='member', status='domain_pending',
                   domain_email_pending='lena@irgendwo-test.de')
        db.session.add(row)
        db.session.commit()
        cross = _cvt(user_id=6, purpose=f'org_join_{item_body["org_id"]}', target_value=f'{row.id}:{_hmac("lena@irgendwo-test.de")}').raw_token
        wrong = _cvt(user_id=6, purpose=f'org_join_{other_org.id}', target_value=f'{row.id}:{_hmac("andere@irgendwo-test.de")}').raw_token
        row_id = row.id
    check('Beitritts-Link einer anderen Organisation passt nicht (404)', lena.post('/org-domains/join-confirm', {'token': cross}).status_code == 404)
    check('Beitritts-Link für eine andere Adresse passt nicht (404)', lena.post('/org-domains/join-confirm', {'token': wrong}).status_code == 404)
    with app.app_context():
        st = _OM3.query.get(row_id).status
        db.session.delete(_OM3.query.get(row_id))
        db.session.commit()
    check('… Zeile bleibt unbestätigt', st == 'domain_pending', st)
    # 3) Adresse erst nach Klick gespeichert, Admin sieht vorher nichts
    ORG_MAILS.clear()
    r = anna.post(f'/orgs/{slug}/domain-join', {'email': 'jemand.anders@filmhs-test.de'})
    arow = next(m for m in Kira.get(f'/orgs/{slug}/members').json if m['person']['type'] == 'user' and m['person']['id'] == 2)
    with app.app_context():
        am = _OM3.query.filter_by(org_id=item_body['org_id'], person_type='user', person_id=2).first()
        stored = (am.domain_email, am.domain_email_pending)
    check('unbestätigte Adresse: nicht gespeichert, Admin sieht kein „über @…“', r.status_code == 200 and stored[0] is None
          and stored[1] == 'jemand.anders@filmhs-test.de' and arow.get('via_domain') is None, (r.status_code, stored, arow))
    # 4) Entfernen = Sperre (kein Wiedereintritt per Domain)
    Kira.c.patch(f"/orgs/{slug}/members/{arow['id']}", json={'action': 'remove'}, headers=Kira.h)
    check('entfernt: Domain-Beitritt gesperrt (403)', anna.post(f'/orgs/{slug}/domain-join', {'email': 'anna@filmhs-test.de'}).status_code == 403)
    check('… normaler Beitritt gesperrt (403)', anna.post(f'/orgs/{slug}/join', {}).status_code == 403)
    check('… „Austreten“ hebt die Sperre nicht auf (403)', anna.c.patch(f"/orgs/{slug}/members/{arow['id']}", json={'action': 'leave'}, headers=anna.h).status_code == 403)
    check('… Organisation taucht bei „Meine“ nicht auf', all(o['slug'] != slug for o in anna.get('/my/orgs').json))
    Kira.c.patch(f"/orgs/{slug}/members/{arow['id']}", json={'action': 'unblock'}, headers=Kira.h)
    check('Sperre aufgehoben -> Beitritt wieder möglich', anna.post(f'/orgs/{slug}/join', {}).status_code == 201)
    # 5) Name mit Zeilenumbruch, Mail-Betreff
    r = Kira.c.patch(f'/orgs/{slug}', json={'name': 'Filmhochschule\nTest'}, headers=Kira.h)
    check('Organisations-Name ohne Zeilenumbruch gespeichert', r.status_code == 200 and r.json['name'] == 'Filmhochschule Test', r.json.get('name'))
    import os as _os
    captured = []

    class _FakeSMTP:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def login(self, *a): pass
        def sendmail(self, frm, to, msg): captured.append(msg)
    _old_ssl, _old_pw = _mail_mod.smtplib.SMTP_SSL, _os.environ.get('EMAIL_PASSWORD')
    _mail_mod.smtplib.SMTP_SSL, _os.environ['EMAIL_PASSWORD'] = _FakeSMTP, 'test'
    try:
        ok = _REAL_SEND_EMAIL('a@test.example', 'Hallo\nBcc: boese@test.example', 'Text')
    finally:
        _mail_mod.smtplib.SMTP_SSL = _old_ssl
        if _old_pw is None:
            _os.environ.pop('EMAIL_PASSWORD', None)
        else:
            _os.environ['EMAIL_PASSWORD'] = _old_pw
    check('Mail-Betreff mit Umbruch: kein Absturz, keine eingeschleuste Zeile', ok and captured and 'Subject: Hallo Bcc: boese@test.example' in captured[0]
          and '\nBcc:' not in captured[0], captured[:1])
    # 6) DNS: SERVFAIL zählt, gestörter eigener Resolver zählt nicht
    check('SERVFAIL der Domain = „fehlt“ (wird gezählt)', _od.dns_has_token(_NS(domain='x-test.de', token='t'), lambda n: ('servfail', [])) == 'missing')
    check('ein Name ohne Antwort = nichts werten', _od.dns_has_token(_NS(domain='x-test.de', token='t'),
          lambda n: ('nx', []) if n.startswith('_crewkit.') else ('unreachable', [])) == 'unreachable')
    with app.app_context():
        dd = _ODm.query.get(dom['id'])
        dd.last_check_at, dd.fail_count = _dt.utcnow() - _td(days=31), 0
        db.session.commit()
        dns['answer'], dns['health'] = [], 'servfail'
        _od.run_checks()
        fc = _ODm.query.get(dom['id']).fail_count
        dns['health'] = 'ok'
    check('eigener Resolver gestört -> Prüfung wird nicht gewertet', fc == 0, fc)
    # 7) Mail-Domain: Erinnerung 30 Tage vorher; pausierte Domain mahnt Mitglieder nicht
    with app.app_context():
        r2 = _ODm.query.get(d2)
        r2.paused_at, r2.expires_at, r2.expiry_warned_at = None, _dt.utcnow() + _td(days=10), None
        db.session.commit()
        _od.run_checks()
        warned = _ODm.query.get(d2).expiry_warned_at is not None
    check('Mail-Domain: Erinnerung vor Ablauf an Admins', warned and any('läuft bald ab' in n for n in Kira.notes()))
    ORG_MAILS.clear()
    lena.post(f'/orgs/{slug}/domain-join', {'email': 'lena@filmhs-test.de'})
    llink = _re.search(r'/org/beitreten/(\S+)', ORG_MAILS[-1][2]).group(1)
    check('Lena bestätigt per Domain', lena.post('/org-domains/join-confirm', {'token': llink}).status_code == 200)
    with app.app_context():
        lm = _OM3.query.filter_by(org_id=item_body['org_id'], person_type='user', person_id=6).first()
        lm.domain_confirmed_at, lm.reconfirm_sent_at = _dt.utcnow() - _td(days=400), _dt.utcnow() - _td(days=40)
        _ODm.query.get(dom['id']).paused_at = _dt.utcnow()
        db.session.commit()
        _od.run_checks()
        still = _OM3.query.filter_by(org_id=item_body['org_id'], person_type='user', person_id=6).first() is not None
    check('Domain pausiert -> Mitglied wird nicht entfernt (wartet)', still)
    check('Mitglied mit fälliger Neu-Bestätigung bekommt den Knopf (my_reconfirm_due)', lena.get(f'/orgs/{slug}').json.get('my_reconfirm_due') is True)
    with app.app_context():
        _ODm.query.get(dom['id']).paused_at = None
        lm = _OM3.query.filter_by(org_id=item_body['org_id'], person_type='user', person_id=6).first()
        lm.reconfirm_sent_at, lm.domain_confirmed_at = None, _dt.utcnow()
        db.session.commit()
    check('… nach Neu-Bestätigung kein Knopf mehr', lena.get(f'/orgs/{slug}').json.get('my_reconfirm_due') is False)
    # 8) Uebernahme einer pausierten Domain durch eine andere Organisation; Domain loeschen = normale Mitglieder
    with app.app_context():
        _ODm.query.get(dom['id']).paused_at = _dt.utcnow()
        db.session.commit()
    r = Kira.post('/orgs/filmkollektiv-test/domains', {'domain': 'filmhs-test.de'})
    k = r.json or {}
    dns['answer'] = [k.get('txt_value', '')]
    r2 = Kira.c.patch(f"/orgs/filmkollektiv-test/domains/{k.get('id')}", json={'action': 'check_dns'}, headers=Kira.h)
    with app.app_context():
        gone = _ODm.query.get(dom['id']) is None
        lm = _OM3.query.filter_by(org_id=item_body['org_id'], person_type='user', person_id=6).first()
        released = lm is not None and lm.status == 'active' and lm.domain_email is None
    check('pausierte Domain: andere Organisation darf sie bestätigen und übernimmt sie', r.status_code == 201 and r2.status_code == 200 and gone, (r.status_code, r2.status_code, gone))
    check('… Mitglieder der alten Organisation bleiben normale Mitglieder', released)
    # 9) Konto loeschen: Mitgliedschaft + gespeicherte Adresse weg
    with app.app_context():
        from core.account_deletion import anonymize_account
        from models import User as _U4
        db.session.add(_OM3(org_id=item_body['org_id'], person_type='user', person_id=kid17_id, role='member', status='active',
                            domain_email='kid@filmhs-test.de', domain_confirmed_at=_dt.utcnow()))
        db.session.commit()
        anonymize_account(_U4.query.get(kid17_id), 'user')
        db.session.commit()
        left = _OM3.query.filter_by(person_type='user', person_id=kid17_id).count()
    check('Konto gelöscht -> Mitgliedschaft und Hochschul-Adresse gelöscht', left == 0, left)
    # 10) Regeln: Aenderung, Wiederbeleben, Rollen fuer Nicht-Mitglieder, alte Anfragen, Eingaben
    Kira.c.patch(f'/orgs/{slug}', json={'rules_mode': 'custom', 'rules': {'max_days': 2, 'max_active': 20}}, headers=Kira.h)
    item5 = Kira.post('/equipment', {**item_body, 'name': 'Hochschul-Monitor'}).json['equipment']['id']
    r = book(lena, 6, item5, 40, 41)
    ag5 = (r.json or {}).get('id')
    r = lena.post(f'/rental/agreements/{ag5}/changes', {'start': days(40), 'end': days(70)})
    check('Datum ändern: Regeln gelten auch hier (31 Tage > 2) -> 400', r.status_code == 400 and '2 Tage' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    r = lena.c.patch(f'/rental/agreements/{ag5}', json={'user_decision': 'decline'}, headers=lena.h)
    r = lena.c.patch(f'/rental/agreements/{ag5}', json={'user_decision': 'pending'}, headers=lena.h)
    check('zurückgezogene Anfrage lässt sich nicht wiederbeleben (409)', r.status_code == 409, (r.status_code, r.get_data(as_text=True)[:120]))
    cam_c = make_equipment(max_, 1, 'Absage-Test-Kamera')
    r = book(lena, 6, cam_c, 45, 46)
    agc = r.json['id']
    max_.c.patch(f'/rental/agreements/{agc}', json={'owner_decision': 'accept'}, headers=max_.h)
    lena.c.patch(f'/rental/agreements/{agc}', json={'user_decision': 'accept'}, headers=lena.h)
    lena.post(f'/rental/agreements/{agc}/cancel', {'reason': 'Dreh verschoben'})
    r = lena.c.patch(f'/rental/agreements/{agc}', json={}, headers=lena.h)
    with app.app_context():
        stc = RentalAgreement.query.get(agc).agreement_status
    check('abgesagte Ausleihe lässt sich nicht per PATCH wiederbeleben (alter Fehler)', r.status_code == 409 and stc == 'cancelled', (r.status_code, stc))
    pub_item = Kira.post('/equipment', {**item_body, 'name': 'Hochschul-Leuchte', 'org_visibility': 'public'}).json['equipment']['id']
    Kira.c.patch(f'/orgs/{slug}', json={'rules_mode': 'custom', 'rules': {'max_days': 2, 'max_active': 20, 'booking_roles': ['owner', 'admin', 'manager']}}, headers=Kira.h)
    r = book(anna, 2, pub_item, 40, 41)   # Anna ist nach der Sperre kein Mitglied mehr (nur Anfrage offen)
    check('„nur Manager:innen“ gilt auch für Nicht-Mitglieder (400)', r.status_code == 400 and 'dürfen nur' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    with app.app_context():
        from core.org_rules import _open_count as _oc
        org_obj = _Org3.query.filter_by(slug=slug).first()
        before = _oc(org_obj, [6])
        a = RentalAgreement.query.get(ag5)
        a.agreement_status, a.rental_start_date, a.rental_end_date = 'in-progress', days(-10), days(-9)
        db.session.commit()
        after = _oc(org_obj, [6])
        a.agreement_status = 'User has DECLINED this agreement'
        db.session.commit()
    check('alte, unbeantwortete Anfrage zählt nicht mehr als offen', after == before, (before, after))
    for bad in ({'max_days': float('inf')}, {'max_days': True}, {'max_days': 2.5}, {'booking_roles': 5}, {'booking_roles': 'member'}):
        r = Kira.c.patch(f'/orgs/{slug}', json={'rules_mode': 'custom', 'rules': bad}, headers=Kira.h)
        check(f'ungültige Regel {list(bad.items())[0]} -> 400 (kein Absturz)', r.status_code == 400, (r.status_code, r.get_data(as_text=True)[:100]))
    r = Kira.c.patch(f'/orgs/{slug}', json={'rules_mode': 'custom', 'rules': {'max_days': '', 'max_active': '4'}}, headers=Kira.h)
    check('leeres Feld = Standard, Ziffern-Text erlaubt', r.status_code == 200 and r.json['rules']['max_days'] == 7 and r.json['rules']['max_active'] == 4, (r.status_code, r.json.get('rules')))
    Kira.c.patch(f'/orgs/{slug}', json={'rules_mode': 'none'}, headers=Kira.h)

    print('\n== ORGFIX2: zweite Prüfrunde ==')
    # Set aus 4 Teilen in EINEM Korb zählt als ein Vorgang
    Kira.c.patch(f'/orgs/{slug}', json={'rules_mode': 'custom', 'rules': {'max_days': 3, 'max_active': 1}}, headers=Kira.h)
    with app.app_context():
        from core.org_rules import _open_count as _oc2
        lena_vorgaenge = _oc2(_Org3.query.filter_by(slug=slug).first(), [6])
    Kira.c.patch(f'/orgs/{slug}', json={'rules_mode': 'custom', 'rules': {'max_days': 3, 'max_active': lena_vorgaenge + 1}}, headers=Kira.h)
    kit = []
    for i in range(4):
        eid = Kira.post('/equipment', {**item_body, 'name': f'Set-Teil {i}'}).json['equipment']['id']
        Kira.post('/equipment/price', {'equipment_id': eid, 'hourly_rate': 0, 'daily_rate': 0, 'weekly_rate': 0, 'promo_rate': 0})
        kit.append(eid)
    lc = lena.post('/carts', {'cart_name': 'Set für den Dreh', 'cart_status': 'active', 'user_id': 6}).json
    codes = []
    for eid in kit:
        it = lena.post(f"/cart/{lc['id']}", {'equipment_id': eid, 'quantity': 1, 'rental_rate': 'daily', 'rental_length': 2}).json
        codes.append(lena.post('/rental/agreements', {'rules_accepted': True, 'cart_id': lc['id'], 'cart_item_id': it['id'], 'equipment_id': eid,
                                                      'rental_start_date': days(50), 'rental_end_date': days(51)}).status_code)
    check('Set aus 4 Teilen in einem Korb = 1 Vorgang (alle 4 angefragt)', codes == [201] * 4, codes)
    r = book(lena, 6, item5, 55, 56)
    check('… danach ist das Limit erreicht (neuer Vorgang -> 400)', r.status_code == 400 and 'offene Ausleihen' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    # Kürzen geht immer, Verlängern über die Regel nicht
    with app.app_context():
        kit_ag = RentalAgreement.query.join(_flow.CartItem, RentalAgreement.cart_item_id == _flow.CartItem.id).filter(_flow.CartItem.cart_id == lc['id']).first().id
    Kira.c.patch(f'/orgs/{slug}', json={'rules_mode': 'custom', 'rules': {'max_days': 1, 'max_active': 1, 'briefing_required': True}}, headers=Kira.h)
    r = lena.post(f'/rental/agreements/{kit_ag}/changes', {'start': days(50), 'end': days(50)})
    check('Kürzen trotz strengerer neuer Regeln erlaubt', r.status_code == 201, (r.status_code, r.json))
    # Sperre auch für offene Anfragen; Status-Prüfungen
    with app.app_context():
        pend = _OM3(org_id=item_body['org_id'], person_type='owner', person_id=1, role='member', status='requested')
        db.session.add(pend)
        db.session.commit()
        pend_id = pend.id
    Kira.c.patch(f'/orgs/{slug}/members/{pend_id}', json={'action': 'block'}, headers=Kira.h)
    check('offene Anfrage sperren -> kein Domain-Beitritt (403)', max_.post(f'/orgs/{slug}/domain-join', {'email': 'max@filmhs-zwei.de'}).status_code == 403)
    check('gesperrte Zeile lässt sich nicht „annehmen“ (409)', Kira.c.patch(f'/orgs/{slug}/members/{pend_id}', json={'action': 'approve'}, headers=Kira.h).status_code == 409)
    check('… und bekommt keine Rolle (409)', Kira.c.patch(f'/orgs/{slug}/members/{pend_id}', json={'action': 'role', 'role': 'owner'}, headers=Kira.h).status_code == 409)
    # Pause hält die Frist an; alte unbestätigte Beitritte werden aufgeräumt
    with app.app_context():
        from models import OrgDomain as _ODx
        z = _ODx.query.filter_by(domain='filmhs-zwei.de').first()
        z.paused_at = _dt.utcnow()
        lm = _OM3.query.filter_by(org_id=item_body['org_id'], person_type='user', person_id=6).first()
        lm.domain_email, lm.domain_confirmed_at, lm.reconfirm_sent_at = 'lena@filmhs-zwei.de', _dt.utcnow() - _td(days=400), _dt.utcnow() - _td(days=10)
        old_pending = _OM3(org_id=item_body['org_id'], person_type='user', person_id=2, role='member', status='domain_pending',
                           created_at=_dt.utcnow() - _td(days=8))
        db.session.add(old_pending)
        db.session.commit()
        op_id = old_pending.id
        _od.run_checks()
        reset = _OM3.query.filter_by(org_id=item_body['org_id'], person_type='user', person_id=6).first().reconfirm_sent_at is None
        cleaned = _OM3.query.get(op_id) is None
    check('Domain pausiert -> Frist der Neu-Bestätigung startet später neu', reset)
    check('unbestätigter Domain-Beitritt nach 7 Tagen gelöscht', cleaned)
    Kira.c.patch(f'/orgs/{slug}', json={'rules_mode': 'none'}, headers=Kira.h)

    print('\n== SYSTEM: Konten ohne Person (CrewKit Community, Organisationen) ==')
    with app.app_context():
        comm_owner_id = _Eq.query.get(cid).owner_id
        org_acc = _Org3.query.filter_by(slug=slug).first().owner_account_id
    r = lena.post('/collaborations', {'target_type': 'owner', 'target_id': comm_owner_id})
    check('Community-Konto als Kollaborateur anfragen -> 400', r.status_code == 400, (r.status_code, r.json))
    r = lena.post('/collaborations', {'target_type': 'owner', 'target_id': org_acc})
    check('Organisations-Konto als Kollaborateur anfragen -> 400', r.status_code == 400, (r.status_code, r.json))
    r = lena.post('/thread/start', {'recipient_id': comm_owner_id, 'recipient_type': 'owner', 'content': 'Hallo Community'})
    check('Nachricht an das Community-Konto -> 400 mit Hinweis', r.status_code == 400 and 'Erfahrung' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    p = lena.get(f'/equipment_owner/{comm_owner_id}').json or {}
    check('Community-Profil: Übersicht statt Personen-Profil (keine Abzeichen/Kennzahlen)', p.get('system_kind') == 'community'
          and 'guild' not in p and 'work_stats' not in p and (p.get('community_stats') or {}).get('places', 0) >= 7, {k: p.get(k) for k in ('system_kind', 'community_stats')})
    p = lena.get(f'/equipment_owner/{org_acc}').json or {}
    check('Organisations-Konto-Profil -> Verweis auf die Org-Seite', p.get('system_kind') == 'org' and p.get('org_slug') == slug, (p.get('system_kind'), p.get('org_slug')))
    names = [f"{o.get('firstName')} {o.get('lastName')}".strip() for o in (lena.get('/equipment_owners?per_page=200').json or [])]
    found = [x for x in (lena.get('/people/search?q=Community').json or []) if x.get('type') == 'owner']
    check('System-Konten nicht in Personen-Listen und Suche', 'CrewKit Community' not in names and not found, (found[:2]))
    before_Kira = Kira.notes()
    r = anna.post('/thread/start', {'recipient_id': org_acc, 'recipient_type': 'owner', 'content': 'Frage zur Hochschul-Kamera: gibt es Akkus dazu?'})
    th = (r.json or {}).get('thread_id') or (r.json or {}).get('id')
    check('Nachricht an eine Organisation -> Glocke bei den Manager:innen', r.status_code == 201 and any('Filmhochschule' in n for n in new_notes(Kira, before_Kira)),
          (r.status_code, new_notes(Kira, before_Kira)))
    Kira_threads = [t.get('thread_id', t.get('id')) for t in (Kira.get('/my/threads').json or [])]
    check('… Manager sieht das Gespräch im Posteingang', th in Kira_threads, (th, Kira_threads[:5]))
    r = Kira.post('/thread/start', {'recipient_id': 2, 'recipient_type': 'user', 'thread_id': th, 'content': 'Ja, zwei Akkus sind dabei.'})
    with app.app_context():
        last = Message.query.filter_by(thread_id=th).order_by(Message.id.desc()).first()
        sender = (last.user_type, last.sender_id) if last else None
    check('… und antwortet als Organisation', r.status_code == 201 and sender == ('owner', org_acc), (r.status_code, sender))
    with app.app_context():
        from core.notifications import create_notification as _cn
        from models import SystemNotification as _SN
        n0 = _SN.query.filter_by(recipient_type='owner', recipient_id=comm_owner_id).count()
        _cn(comm_owner_id, 'owner', 'Test', 'an Community')
        db.session.commit()
        n1 = _SN.query.filter_by(recipient_type='owner', recipient_id=comm_owner_id).count()
    check('Glocken an das Community-Konto werden verworfen', n1 == n0, (n0, n1))

    print('\n== UPLOAD: Bilder ohne GPS/EXIF, Ausrichtung, WebP-Größen ==')
    import io as _io
    import os as _os2
    from PIL import Image as _Img
    from core.uploads import UPLOAD_ROOT as _UR, backfill_uploads as _backfill

    def _gps_jpeg(w=1200, h=800, orientation=6):
        img = _Img.new('RGB', (w, h), (200, 30, 30))
        ex = _Img.Exif()
        ex[0x0112] = orientation                     # Orientation: 6 = 90° gedreht (Handy hochkant)
        ex[0x010F] = 'Apple'
        ex[0x0110] = 'iPhone 15 Pro'
        gps = {1: 'N', 2: (51.0, 27.0, 30.0), 3: 'E', 4: (7.0, 0.0, 45.0)}
        ex[0x8825] = gps
        buf = _io.BytesIO()
        img.save(buf, 'JPEG', exif=ex)
        buf.seek(0)
        return buf

    def _upload(person, data, name, category='equipment'):
        return person.c.post('/upload', data={'file': (data, name), 'category': category},
                             headers={'X-CSRF-TOKEN': person.h['X-CSRF-TOKEN']}, content_type='multipart/form-data')

    made = []
    r = _upload(lena, _gps_jpeg(), 'urlaub.jpg')
    url = (r.json or {}).get('url', '')
    path = _os2.path.join(_UR, url[len('/uploads/'):]) if url.startswith('/uploads/') else ''
    stem = _os2.path.splitext(path)[0]
    made += [path] + [f'{stem}_{w}.webp' for w in (400, 800, 1600)]
    check('JPEG mit GPS hochladen -> 201', r.status_code == 201 and _os2.path.exists(path), (r.status_code, r.json))
    with _Img.open(path) as im:
        ex = im.getexif()
        info = (im.size, bool(ex.get_ifd(0x8825)), ex.get(0x0110), ex.get(0x0112))
    check('… GPS, Kamera-Modell und Ausrichtungs-Tag entfernt', info[1] is False and info[2] is None and info[3] in (None, 1), info)
    check('… Ausrichtung angewendet (hochkant: 800x1200)', info[0] == (800, 1200), info[0])
    sizes = {}
    for w in (400, 800, 1600):
        f = f'{stem}_{w}.webp'
        if _os2.path.exists(f):
            with _Img.open(f) as im:
                sizes[w] = (im.format, im.size, bool(im.getexif().get_ifd(0x8825)))
    check('… WebP in 400/800 px (1600 nicht größer als das Original)', sizes.get(400) == ('WEBP', (400, 600), False)
          and sizes.get(800) == ('WEBP', (800, 1200), False) and sizes.get(1600, ('', (0, 0)))[1] == (800, 1200), sizes)
    rv = anon.get(f'{url[:-len(_os2.path.splitext(url)[1])]}_400.webp')
    check('WebP-Variante wird als image/webp ausgeliefert (vorher live: application/octet-stream)',
          rv.status_code == 200 and rv.content_type == 'image/webp', (rv.status_code, rv.content_type))
    import re as _re
    with open(_os2.path.join('..', 'client', 'nginx.conf'), encoding='utf-8') as fh:
        _ngx = fh.read()
    _blocks = [(m.group(1).strip(), m.group(2)) for m in _re.finditer(r'location ([^{]+)\{(.*?)\n    \}', _ngx, _re.S)]
    _missing = [loc for loc, body in _blocks if 'proxy_pass' in body and 'X-Forwarded-Proto' not in body and not loc.startswith('~ ^/tiles/')]   # Kacheln gehen an den Kartendienst, nicht an Flask
    check('nginx: JEDE Weiterleitung an Flask setzt X-Forwarded-Proto (sonst Umleitungs-Schleife, Bilder weg)',
          _blocks and not _missing, _missing)
    with open(_os2.path.join('..', 'tools', 'fixtures', 'test.heic'), 'rb') as _fh:
        r = _upload(lena, _io.BytesIO(_fh.read()), 'iphone.heic')
    hurl = (r.json or {}).get('url', '')
    hpath = _os2.path.join(_UR, hurl[len('/uploads/'):]) if hurl.startswith('/uploads/') else ''
    made += [hpath] + [f'{_os2.path.splitext(hpath)[0]}_{w}.webp' for w in (400, 800, 1600)]
    check('iPhone-Foto (HEIC) wird gelesen und als JPEG gespeichert (pillow-heif)', r.status_code == 201 and hurl.endswith('.jpg') and _os2.path.exists(hpath), (r.status_code, r.json))
    import routes.misc as _rm
    _old_min = _rm.MIN_FREE_BYTES
    _rm.MIN_FREE_BYTES = 10 ** 18          # so tun, als waere der Speicher voll
    r = _upload(lena, _gps_jpeg(), 'voll.jpg')
    _rm.MIN_FREE_BYTES = _old_min
    check('Speicher fast voll -> 507 mit klarer Meldung, nichts gespeichert', r.status_code == 507 and 'Speicher' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    def _small_ok(i):
        r = _upload(lena, _gps_jpeg(120, 80), f'ok{i}.jpg')
        u = (r.json or {}).get('url', '')
        if u.startswith('/uploads/'):
            pth = _os2.path.join(_UR, u[len('/uploads/'):])
            made.extend([pth] + [f'{_os2.path.splitext(pth)[0]}_{w}.webp' for w in (400, 800, 1600)])
        return r

    limiter.enabled = True
    try:
        bad = [_upload(lena, _io.BytesIO(b'kein bild'), f'x{i}.jpg').status_code for i in range(20)]
        first_ok = _small_ok(0).status_code
        oks = [_small_ok(i).status_code for i in range(1, 20)]
        over = _small_ok(20)
        limiter.reset()
        junk = [_upload(lena, _io.BytesIO(b'kein bild'), f'y{i}.jpg').status_code for i in range(51)]
    finally:
        limiter.enabled = False
        limiter.reset()
    check('Upload-Grenze: abgelehnte Dateien (400) kosten kein Kontingent -> danach geht ein echtes Bild (201)',
          bad == [400] * 20 and first_ok == 201, (bad, first_ok))
    check('… nach 20 gespeicherten Bildern -> 429 mit deutscher Meldung im Feld "error"',
          oks == [201] * 19 and over.status_code == 429 and 'Bilder' in (over.json or {}).get('error', ''), (oks, over.status_code, over.json))
    check('… Dauerbeschuss mit kaputten Dateien: nach 50 Versuchen pro Stunde -> 429', junk[:50] == [400] * 50 and junk[50] == 429, junk[-3:])
    r = _upload(lena, _io.BytesIO(b'GIF89a das ist kein Bild'), 'fake.jpg')
    check('kein echtes Bild (nur Endung) -> 400', r.status_code == 400, (r.status_code, r.json))
    png = _io.BytesIO()
    _Img.new('RGBA', (300, 200), (0, 0, 0, 0)).save(png, 'PNG')
    png.seek(0)
    r = _upload(lena, png, 'logo.png', 'profile')
    purl = (r.json or {}).get('url', '')
    ppath = _os2.path.join(_UR, purl[len('/uploads/'):]) if purl.startswith('/uploads/') else ''
    made += [ppath] + [f'{_os2.path.splitext(ppath)[0]}_{w}.webp' for w in (400, 800, 1600)]
    check('PNG mit Transparenz bleibt PNG', r.status_code == 201 and purl.endswith('.png'), (r.status_code, purl))
    big = _io.BytesIO()
    _Img.new('L', (12000, 9000)).save(big, 'PNG')
    big.seek(0)
    r = _upload(lena, big, 'riesig.png')
    check('Pixel-Bombe (108 Mio. Pixel) -> 400', r.status_code == 400 and 'zu groß' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    old = _os2.path.join(_UR, 'equipment', 'alttest' + '0' * 25 + '.jpg')
    with open(old, 'wb') as fh:
        fh.write(_gps_jpeg(600, 400, 1).getvalue())
    made += [old] + [old[:-4] + f'_{w}.webp' for w in (400, 800, 1600)]
    _backfill(log=lambda *_: None)
    with _Img.open(old) as im:
        old_gps = bool(im.getexif().get_ifd(0x8825))
    check('Nachbearbeitung alter Uploads: GPS weg, gleicher Name, WebP angelegt', not old_gps and _os2.path.exists(old[:-4] + '_400.webp'), old_gps)
    for f in made:
        try:
            _os2.remove(f)
        except OSError:
            pass
    with app.app_context():
        from models import User as _U5
        _U5.query.get(6).profileImage = '/uploads/profile/' + 'a' * 32 + '.jpg'
        db.session.commit()
    anon_img = [(anon.get('/user/6').json or {}).get('profileImage')]
    Kira_img = [u.get('profileImage') for u in (Kira.get('/users').json or []) if u.get('id') == 6]
    check('Gäste bekommen keine Profilfotos (vorher nur per CSS unscharf)', anon_img == [None] and Kira_img and Kira_img[0], (anon_img, Kira_img))

    print('\n== TRUST: Kontext-Prinzip (Zuverlässigkeit) + Smiley-Bewertung, Kritik privat ==')
    r = Kira.get('/reliability/user/6').json or {}
    check('Fremde (Kira) sehen bei Lena nur Positives (keine Zahlen, keine Einträge)',
          r.get('scope') == 'positive' and 'late_cancels' not in r.get('as_renter', {}) and 'events' not in r
          and (r['as_renter'].get('cancel') or {}).get('level') in (None, 'nie', 'selten', 'neu'), r)
    r = max_.get('/reliability/user/6').json or {}
    ev = [e for e in r.get('events', []) if e['agreement_id'] == late_ag]
    check('Max (Gegenüber der Absage, < 30 Tage) sieht volle Sicht mit Eintrag', r.get('scope') == 'full' and r.get('relation') == 'related' and ev and 'Kurzfristige Absage' in ev[0]['kinds'], r.get('events'))
    r = lena.post(f'/rental/agreements/{late_ag}/reliability', {'action': 'statement', 'text': 'kurz'})
    check('Stellungnahme zu kurz -> 400', r.status_code == 400, r.status_code)
    r = lena.post(f'/rental/agreements/{late_ag}/reliability', {'action': 'statement', 'text': 'Ich lag mit Fieber im Bett, Attest liegt vor.'})
    check('Lena schreibt Stellungnahme -> 200', r.status_code == 200, (r.status_code, r.json))
    ev = [e for e in (max_.get('/reliability/user/6').json or {}).get('events', []) if e['agreement_id'] == late_ag]
    check('… Max sieht die Stellungnahme beim Eintrag', ev and 'Fieber' in (ev[0].get('statement') or ''), ev)
    with app.app_context():
        from models import Report as _Report
        n_rep = _Report.query.filter_by(category='zuverlaessigkeit_widerspruch').count()
    r = lena.post(f'/rental/agreements/{late_ag}/reliability', {'action': 'objection', 'text': 'Die Absage war wegen Krankheit, bitte prüfen.'})
    with app.app_context():
        n_rep2 = _Report.query.filter_by(category='zuverlaessigkeit_widerspruch').count()
    check('Widerspruch -> Meldung an die Moderation', r.status_code == 200 and n_rep2 == n_rep + 1, (r.status_code, n_rep, n_rep2))
    check('… zweiter Widerspruch -> 409', lena.post(f'/rental/agreements/{late_ag}/reliability', {'action': 'objection', 'text': 'Nochmal bitte prüfen, danke!'}).status_code == 409)
    check('Lena kann ihren eigenen Eintrag nicht selbst „nicht werten“ (400)', lena.post(f'/rental/agreements/{late_ag}/reliability', {'action': 'waive'}).status_code == 400)
    check('Fremde (Kira) dürfen nichts dazu schreiben (403)', Kira.post(f'/rental/agreements/{late_ag}/reliability', {'action': 'statement', 'text': 'Ich mische mich ein hier.'}).status_code == 403)
    before = lena.get('/reliability/user/6').json['as_renter']['late_cancels']
    r = max_.post(f'/rental/agreements/{late_ag}/reliability', {'action': 'waive'})
    after = lena.get('/reliability/user/6').json['as_renter']['late_cancels']
    check('Max: „nicht werten“ (höhere Gewalt) -> zählt nicht mehr', r.status_code == 200 and after == before - 1, (r.status_code, before, after))
    check('… Max kann es nicht zurücknehmen (403)', max_.post(f'/rental/agreements/{late_ag}/reliability', {'action': 'unwaive'}).status_code == 403)

    done = bulk[0]   # Kira (Mieter) <- Max (Anbieter), abgeschlossen
    base = {'agreement_id': done, 'user_id': 7, 'owner_id': 1}
    r = max_.post('/review', {**base, 'reviewer_type': 'owner', 'review_stars': 1, 'review_comment': 'zu kurz'})
    check('Smiley „nicht gut“ ohne Begründung -> 400', r.status_code == 400, (r.status_code, r.json))
    r = max_.post('/review', {**base, 'reviewer_type': 'owner', 'review_stars': 1, 'review_comment': 'Kam zwei Stunden zu spät und hat nicht abgesagt.', 'attributes': ['unpuenktlich']})
    check('Smiley „nicht gut“ mit Begründung -> 201', r.status_code == 201, (r.status_code, r.json))
    r = Kira.post('/review', {**base, 'reviewer_type': 'user', 'review_stars': 5, 'review_comment': 'Super Übergabe, alles top!', 'attributes': ['freundlich']})
    check('Kira bewertet Max mit 😊 -> 201', r.status_code == 201, (r.status_code, r.json))
    # F40 (2026-10-21): Bewertungen nur von Beteiligten einer abgeschlossenen Ausleihe
    r = lena.post('/review', {'agreement_id': done, 'user_id': 6, 'owner_id': 1, 'reviewer_type': 'user', 'review_stars': 1,
                              'review_comment': 'Gefaelschte Bewertung von aussen'})
    check('Fremde (Lena) bewertet Max ueber Kiras Ausleihe -> 403', r.status_code == 403, (r.status_code, r.json))
    r = lena.post('/review', {'agreement_id': 999999, 'user_id': 6, 'owner_id': 1, 'reviewer_type': 'user', 'review_stars': 1,
                              'review_comment': 'Erfundene Ausleihe als Ausrede'})
    check('… mit erfundener Ausleihe -> 404', r.status_code == 404, (r.status_code, r.json))
    r = Kira.post('/review', {**base, 'reviewer_type': 'user', 'review_stars': 5, 'review_comment': 'Nochmal!'})
    check('… zweite Bewertung derselben Seite -> 409', r.status_code == 409, r.status_code)
    el = Kira.get(f'/review/eligibility?agreement_id={done}').json or {}
    check('Eignung: Kira hat schon bewertet -> nicht mehr', el.get('eligible') is False and 'schon' in el.get('reason', ''), el)
    el = lena.get(f'/review/eligibility?agreement_id={done}').json or {}
    check('Eignung: Fremde -> nein', el.get('eligible') is False, el)
    check('Eignung ohne Login -> 401', anon.get(f'/review/eligibility?agreement_id={done}').status_code == 401)
    rev_id = (Kira.get('/user/7').json or {}).get('review', [])
    rid = next((x['id'] for x in (max_.get('/equipment_owner/1').json or {}).get('review', []) if x.get('agreement_id') == done and x.get('reviewer_type') == 'user'), None)
    if rid:
        r = Kira.c.patch(f'/user/7/review/{rid}/', json={'review_stars': 100}, headers=Kira.h)
        check('Bearbeiten: Sterne 100 -> 400', r.status_code == 400, (r.status_code, r.json))
    pub = [x for x in (lena.get('/user/7').json or {}).get('review', []) if x.get('agreement_id') == done and x.get('reviewer_type') == 'owner']
    check('Fremde sehen bei Kira: Smiley ja, Begründung NEIN, keine Kritik-Punkte', pub and pub[0].get('review_comment') is None and pub[0].get('comment_private') and not pub[0].get('attributes'), pub)
    own = [x for x in (Kira.get('/user/7').json or {}).get('review', []) if x.get('agreement_id') == done and x.get('reviewer_type') == 'owner']
    check('Kira selbst sieht die Begründung', own and 'zu spät' in (own[0].get('review_comment') or ''), own)
    rating = anon.get('/user/7/rating').json or {}
    check('Öffentliche Bewertung: Zufriedenheits-Stufe, keine negativen Eigenschaften', 'satisfaction' in rating and 'unpuenktlich' not in (rating.get('attributes') or {}), rating)

    print('\n== ADMINRECHTE: bei jeder Anfrage aus der Datenbank (nicht nur aus dem Login-Token) ==')
    with app.app_context():
        from models import User as _UAd
        _adm = _UAd.query.filter_by(is_admin=True).first()
        _adm_id, _adm_super = _adm.id, _adm.is_super_admin
    adm = Person('Admin', 'admin', _adm_id)
    r = adm.c.get('/admin/stats') if any(rule.rule == '/admin/stats' for rule in app.url_map.iter_rules()) else adm.c.get('/check_session')
    check('Admin mit gültigen Rechten: Admin-Anfrage geht', r.status_code == 200, r.status_code)
    with app.app_context():
        _UAd.query.get(_adm_id).is_admin = False
        db.session.commit()
    r1 = adm.c.get('/check_session')
    check('Rechte in der DB entzogen -> /check_session 401 (relogin) und Cookie gelöscht', r1.status_code == 401 and (r1.json or {}).get('relogin')
          and 'access_token_cookie=;' in (r1.headers.get('Set-Cookie') or '').replace(' ', ''), (r1.status_code, r1.json, r1.headers.get('Set-Cookie')))
    adm = Person('Admin', 'admin', _adm_id)   # /check_session hat das Cookie geloescht -> altes Token neu setzen
    r2 = adm.c.get('/users')
    check('… jede andere Anfrage mit altem Admin-Token -> 401 (relogin) und Cookie gelöscht', r2.status_code == 401 and (r2.json or {}).get('relogin')
          and 'access_token_cookie=;' in (r2.headers.get('Set-Cookie') or '').replace(' ', ''), (r2.status_code, r2.json))
    with app.app_context():
        u = _UAd.query.get(_adm_id)
        u.is_admin, u.is_super_admin = True, False
        db.session.commit()
    adm_super = Person('Admin', 'admin', _adm_id)
    with app.app_context():
        from flask_jwt_extended import create_access_token as _cat
        _tok = _cat(identity={'id': _adm_id, 'role': 'admin', 'is_super_admin': True},
                    additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
    adm_super.c.set_cookie('access_token_cookie', _tok)
    check('Token sagt Super-Admin, DB nicht mehr -> 401', adm_super.c.get('/users').status_code == 401)
    with app.app_context():
        u = _UAd.query.get(_adm_id)
        u.is_admin, u.is_super_admin = True, _adm_super
        db.session.commit()

    print('\n== SPERRE + ADMIN: gesperrtes Konto, das Admin wird ==')
    with app.app_context():
        _sup = _UAd.query.filter_by(is_super_admin=True).first()
        _sup_id = _sup.id if _sup else None
        _k = _UAd.query.get(7)
        _k.password_hash = 'Kira leiht Licht im Herbst'
        db.session.commit()
    sup = Person('Super-Admin', 'admin', _sup_id)
    with app.app_context():
        _tok_sup = create_access_token(identity={'id': _sup_id, 'role': 'admin', 'is_super_admin': True},
                                       additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
        sup.h = {'X-CSRF-TOKEN': get_csrf_token(_tok_sup)}
    sup.c.set_cookie('access_token_cookie', _tok_sup)
    r1 = sup.patch('/admin/user/7/restriction', {'type': 'lock', 'action': 'apply', 'reason': 'Test'})
    with app.app_context():
        _k = _UAd.query.get(7)
        _k.is_admin = True
        _Kira_email = _k.email
        db.session.commit()
    r2 = app.test_client().post('/login', json={'email': _Kira_email, 'password': 'Kira leiht Licht im Herbst'})
    check('Gesperrt, danach Admin geworden: Login zeigt die Sperre (403 locked) statt leerem Admin-Bereich',
          r1.status_code == 200 and r2.status_code == 403 and (r2.json or {}).get('locked'), (r1.status_code, r2.status_code, r2.json))
    check('Gesperrt: Antwort nennt den Bezug fuer den Widerspruch (user:7) und den Weg (/contact/us)',
          (r2.json or {}).get('reference') == 'user:7' and '/contact/us' in (r2.json or {}).get('error', ''), r2.json)
    r3 = sup.patch('/admin/user/7/restriction', {'type': 'lock', 'action': 'apply'})
    r4 = sup.patch('/admin/user/7/restriction', {'type': 'lock', 'action': 'lift'})
    r5 = app.test_client().post('/login', json={'email': _Kira_email, 'password': 'Kira leiht Licht im Herbst'})
    check('… Admin sperren -> 400, Sperre aufheben -> 200, danach Login 200', r3.status_code == 400 and r4.status_code == 200 and r5.status_code == 200,
          (r3.status_code, r4.status_code, r4.json if r4.status_code != 200 else '', r5.status_code))
    with app.app_context():
        _UAd.query.get(7).is_admin = False
        db.session.commit()

    print('\n== PASSWORT: eine Regel auf dem Server fuer alle Wege ==')
    from core.passwords import password_problem as _pp
    cases = {'kurz1234': False, 'Passwort2026!': False, 'qwertz123456': False, '111111111111': False,
             'lena.testcrew-geheim-99': False, 'Kamera leihen statt kaufen 7': True, 'gT7#kq2!Lm9z': True}
    got = {pw: _pp(pw, 'lena.testcrew@konto.example', ('Lena', 'Testcrew')) is None for pw in cases}
    check('Regel: zu kurz, bekannt, Tastaturreihe, gleiche Zeichen, E-Mail im Passwort -> abgelehnt; Passphrase/zufällig -> ok',
          got == cases, {k: v for k, v in got.items() if v != cases[k]})
    check('Regel: mehr als 72 Byte (bcrypt-Grenze) -> abgelehnt', _pp('ä' * 40) is not None)
    r = lena.c.post('/user/6/change_password', json={'old_password': 'egal', 'new_password': 'kurz1234'},
                    headers={'X-CSRF-TOKEN': lena.h['X-CSRF-TOKEN']})
    check('Passwort ändern mit 8 Zeichen -> 400 (vorher reichten 6)', r.status_code == 400 and '12 Zeichen' in (r.json or {}).get('error', ''), (r.status_code, r.json))
    with app.app_context():
        from models import VerificationToken as _VT3
        from core.mail import hash_link_token as _hlt3
        from datetime import datetime as _dt3, timedelta as _td3
        _VT3.query.filter_by(token=_hlt3('pwregeltoken' + 'x' * 20)).delete()
        db.session.add(_VT3(user_id=7, purpose='password_reset', target_value=None,
                            token=_hlt3('pwregeltoken' + 'x' * 20), expires_at=_dt3.utcnow() + _td3(hours=1)))
        db.session.commit()
    r = anon.post('/reset-password/pwregeltoken' + 'x' * 20, json={'new_password': 'Passwort2026!'})
    with app.app_context():
        _still = _VT3.query.filter_by(token=_hlt3('pwregeltoken' + 'x' * 20)).first().used_at is None
    check('Zurücksetzen mit bekanntem Passwort -> 400, Link bleibt gültig', r.status_code == 400 and _still, (r.status_code, r.json, _still))
    r = anon.post('/reset-password/pwregeltoken' + 'x' * 20, json={'new_password': 'Kamera leihen statt kaufen 7'})
    check('… mit Passphrase -> 200', r.status_code == 200, (r.status_code, r.json))
    # Zuruecksetzen beendet alle Sitzungen der Person (core/sessions.py, 2026-10-21) -- Kiras Test-Sitzung danach neu
    check('… Kiras alte Sitzung ist danach abgemeldet', Kira.c.get('/check_session').status_code == 401)
    Kira = Person('Kira', 'user', 7)
    base_signup = {'firstName': 'Pia', 'lastName': 'Probe', 'email': 'pia.probe@example.org', 'date_of_birth': '1999-05-05',
                   'postal_code': '40213', 'accepted_terms': True, 'accepted_disclaimer': True, 'is_over_18_confirmed': True}
    r = anon.post('/users', json={**base_signup, 'password': 'Abc123!x'})
    check('Registrierung mit 8 Zeichen -> 400 (Regel jetzt auch auf dem Server)', r.status_code == 400 and 'Zeichen' in (r.json or {}).get('error', ''), (r.status_code, r.json))

    print('\n== PASSWORT: bekannte Umgehungen aus dem Sicherheits-Review (2026-10-16) ==')
    bypass = ['Lisa12345678', 'kfzx' + ' ' * 8, 'Kino!!!!!!!!', '!Passwort2026', '2026Passwort!', 'passwortpasswort',
              'Passwort Passwort', 'qwertzqwertz', 'abcdabcdabcd', 'movie-guild2026', 'Admin2026Admin',
              'kino' + '\u200b' * 8, 'xPasswort2026', '1234abcd1234', '\uff30\uff41\uff53\uff53\uff57\uff4f\uff52\uff54\uff12\uff10\uff12\uff16',
              'x7#kQ2x7#kQ2', 'Hallo123456789']
    let_through = [pw for pw in bypass if _pp(pw) is None]
    check('Wiederholungen, Füllzeichen, Zahlen vorn, Vollbreite, Reihen -> alle abgelehnt', not let_through, let_through)
    fine = ['Kamera leihen 2027 Ruhr', 'Mein Hund heißt Bello', 'grüne Tasse auf dem Dach', 'Licht-Koffer-Blau-77', 'Tr0mpete!Wald#Nebel']
    blocked = [pw for pw in fine if _pp(pw) is not None]
    check('Echte Sätze und zufällige Passwörter -> weiter erlaubt', not blocked, blocked)

    print('\n== PROFIL: nur die Person selbst, Systemfelder gesperrt, E-Mail nur mit Passwort + Bestaetigung ==')
    import core.email_change as _ec
    from models import EquipmentOwner as _EOp, User as _Up, VerificationToken as _VTp
    _PW = 'Kamera leihen 2027 Ruhr'
    MAILS = []

    def _link_token_from_mail(mails, to):
        """Der Token steht seit 2026-11-05 (F188) nur noch in der Mail, nicht mehr roh in der DB."""
        import re as _re_t
        for m in reversed(mails):
            hit = _re_t.search(r'/email-bestaetigen/(\S+)', m[2]) if m[0] == to else None
            if hit:
                return hit.group(1)
        return None
    _ec_send, _mail_send = _ec.send_email, _mail_mod.send_email
    _ec.send_email = lambda to, subject, body: MAILS.append((to, subject, body)) or True
    _mail_mod.send_email = lambda to, subject, body: MAILS.append((to, subject, body)) or True
    try:
        with app.app_context():
            _l = _Up.query.get(6)
            _l.password_hash = _PW
            _lena_email, _lena_name = _l.email, _l.firstName
            _max_email = _EOp.query.get(1).email
            _anna_email = _Up.query.get(2).email
            db.session.commit()
        adm = Person('Admin', 'admin', _adm_id)   # frisches Token (die Tests oben haben das Cookie geloescht)
        r1 = adm.patch('/user/6', {'firstName': 'Gekapert'})
        r2 = adm.c.delete('/user/6', headers=adm.h)
        r3 = adm.patch('/equipment_owner/1', {'firstName': 'Gekapert'})
        r4 = adm.c.delete('/equipment_owner/1', headers=adm.h)
        with app.app_context():
            _same = _Up.query.get(6).firstName == _lena_name and _Up.query.get(6).anonymized_at is None
        check('Admin ändert/löscht fremdes Profil über /user bzw. /equipment_owner -> 403 (nur über /admin/... mit Protokoll)',
              [r1.status_code, r2.status_code, r3.status_code, r4.status_code] == [403] * 4 and _same,
              (r1.status_code, r2.status_code, r3.status_code, r4.status_code, _same))
        r = adm.c.post('/user/6/change_password', json={'old_password': _PW, 'new_password': 'Neuer Satz für Lena 42'}, headers=adm.h)
        check('Admin ändert fremdes Passwort über /user/<id>/change_password -> 403', r.status_code == 403, r.status_code)
        with app.app_context():
            _l = _Up.query.get(6)
            _l.is_activity_restricted, _l.activity_restricted_until = True, None
            _views = _l.profile_view_count
            db.session.commit()
        r = lena.patch('/user/6', {'is_activity_restricted': False, 'activity_restricted_until': None, 'profile_view_count': 99999,
                                   'anonymized_at': None, 'accepted_terms_at': None, 'email_hash': 'x', 'bio': 'Profil-Test'})
        with app.app_context():
            _l = _Up.query.get(6)
            _ok = _l.is_activity_restricted and _l.profile_view_count == _views and _l.bio == 'Profil-Test'
            _l.is_activity_restricted = False
            db.session.commit()
        check('Eigenes Profil: Sperre, Zähler, Einwilligung werden ignoriert, normale Felder gespeichert', r.status_code == 202 and _ok, (r.status_code, r.json, _ok))
        r = lena.patch('/user/6', {'email': _max_email})
        check('Neue E-Mail ohne Passwort -> 400 (needs_password)', r.status_code == 400 and (r.json or {}).get('needs_password'), (r.status_code, r.json))
        r = lena.patch('/user/6', {'email': _max_email, 'current_password': _PW})
        r_b = lena.patch('/user/6', {'email': _anna_email, 'current_password': _PW})
        with app.app_context():
            _still = _Up.query.get(6).email == _lena_email
        check('E-Mail eines fremden Anbieters bzw. Nutzers -> 400, bleibt unverändert (vorher: fremde Anzeigen übernommen)',
              r.status_code == 400 and r_b.status_code == 400 and 'anderen Konto' in (r.json or {}).get('error', '') and _still,
              (r.status_code, r.json, r_b.status_code, _still))
        r = lena.patch('/user/6', {'email': 'lena.neu@example.org', 'current_password': 'falsch falsch falsch', 'bio': 'nicht speichern'})
        with app.app_context():
            _bio = _Up.query.get(6).bio
        check('Falsches Passwort -> 400, auch die anderen Felder bleiben ungespeichert', r.status_code == 400 and _bio == 'Profil-Test', (r.status_code, _bio))
        with app.app_context():
            db.session.add(_VTp(user_id=6, purpose='password_reset', token='altresetlena' + 'x' * 20,
                                expires_at=datetime.utcnow() + timedelta(hours=1)))
            db.session.commit()
        MAILS.clear()
        r = lena.patch('/user/6', {'email': 'Lena.Neu@example.org', 'current_password': _PW, 'bio': 'Profil-Test 2'})
        with app.app_context():
            _l = _Up.query.get(6)
            _vt = _VTp.query.filter_by(user_id=6, purpose='email_change', used_at=None).first()
            _tok, _email_now, _bio = (_link_token_from_mail(MAILS, 'Lena.Neu@example.org') if _vt else None), _l.email, _l.bio
        to_new = [m for m in MAILS if m[0] == 'Lena.Neu@example.org' and f'/email-bestaetigen/{_tok}' in m[2]]
        to_old = [m for m in MAILS if m[0] == _lena_email and 'neue E-Mail-Adresse eingetragen' in m[2]]
        check('Richtiges Passwort -> 202, Link an NEUE Adresse, Hinweis an alte, E-Mail noch unverändert',
              r.status_code == 202 and (r.json or {}).get('email_change_pending') == 'Lena.Neu@example.org'
              and to_new and to_old and _email_now == _lena_email and _bio == 'Profil-Test 2', (r.status_code, r.json, MAILS, _email_now))
        MAILS.clear()
        r = anon.post(f'/confirm-email-change/{_tok}')
        with app.app_context():
            _l = _Up.query.get(6)
            _old_reset_used = _VTp.query.filter_by(token='altresetlena' + 'x' * 20).first().used_at is not None
            _new_email = _l.email
        check('Link öffnen -> 200, neue E-Mail gilt, alter Reset-Link ungültig, Hinweis an alte Adresse',
              r.status_code == 200 and _new_email == 'Lena.Neu@example.org' and _old_reset_used
              and any(m[0] == _lena_email and 'geändert' in m[1] for m in MAILS), (r.status_code, r.json, _new_email, _old_reset_used, MAILS))
        check('Link ein zweites Mal -> 400', anon.post(f'/confirm-email-change/{_tok}').status_code == 400)
        _rg = app.test_client().get(f'/confirm-email-change/{_tok}')
        check('Link per GET (Mail-Vorschau) ändert nichts', _rg.status_code == 405, _rg.status_code)
        r = lena.patch('/user/6', {'email': 'lena.zwei@example.org', 'current_password': _PW})
        with app.app_context():
            _tok2 = _link_token_from_mail(MAILS, 'lena.zwei@example.org')
            _o = _EOp(firstName='Fremd', lastName='Zwischendurch', email='lena.zwei@example.org')
            _o.password_hash = 'Fremdes Konto Passwort 9'
            db.session.add(_o)
            db.session.commit()
        r = anon.post(f'/confirm-email-change/{_tok2}')
        with app.app_context():
            _email_after = _Up.query.get(6).email
        check('Adresse wird zwischendurch von anderem Konto belegt -> Link 400, E-Mail bleibt', r.status_code == 400 and _email_after == 'Lena.Neu@example.org',
              (r.status_code, r.json, _email_after))
        with app.app_context():
            _a = _Up.query.get(2)
            _a.password_hash = _PW
            db.session.commit()
        r = anna.patch('/user/2', {'email': 'anna.neu@example.org', 'current_password': _PW})
        with app.app_context():
            _tok3 = _link_token_from_mail(MAILS, 'anna.neu@example.org')
        r = anon.post(f'/confirm-email-change/{_tok3}')
        with app.app_context():
            _owner4 = _EOp.query.get(4).email
        check('Anna (mit Anbieter-Konto 4) ändert E-Mail -> Anbieter-Konto zieht mit, Verknüpfung bleibt',
              r.status_code == 200 and _owner4 == 'anna.neu@example.org' and anna.session().get('shadow_owner_id') == 4,
              (r.status_code, _owner4, anna.session().get('shadow_owner_id')))
        with app.app_context():   # alte Adressen zurueck -- spaetere Abschnitte nutzen sie (z. B. RESET: anna@test.example)
            _Up.query.get(2).email = _anna_email
            _EOp.query.get(4).email = _anna_email
            _Up.query.get(6).email = _lena_email
            db.session.commit()
        r = max_.patch('/equipment_owner/1', {'email': 'max.neu@example.org'})
        check('Anbieter-Konto: neue E-Mail ohne Passwort -> 400', r.status_code == 400 and (r.json or {}).get('needs_password'), (r.status_code, r.json))

        print('\n== SITZUNG: geloeschte Konten und Token-Verlaengerung ==')
        with app.app_context():
            _gone = _Up(firstName='Weg', lastName='Konto', email='weg.konto@example.org', email_verified_at=datetime.utcnow())
            _gone_admin = _Up(firstName='Weg', lastName='Admin', email='weg.admin@example.org', email_verified_at=datetime.utcnow(), is_admin=True)
            _gone.password_hash = _gone_admin.password_hash = 'Wegwerf Konto Passwort 8'
            db.session.add_all([_gone, _gone_admin])
            db.session.commit()
            _gone_id, _gone_admin_id = _gone.id, _gone_admin.id
        gone = Person('Weg', 'user', _gone_id)
        gone_admin = Person('Weg-Admin', 'admin', _gone_admin_id)
        r = gone.c.delete(f'/user/{_gone_id}', headers=gone.h)
        check('Konto löschen ohne Passwort -> 400 (2026-10-21)', r.status_code == 400 and (r.json or {}).get('needs_password'), (r.status_code, r.json))
        r = gone.c.delete(f'/user/{_gone_id}', json={'password': 'falsch falsch falsch'}, headers=gone.h)
        check('… mit falschem Passwort -> 400', r.status_code == 400, r.status_code)
        r = gone.c.delete(f'/user/{_gone_id}', json={'password': 'Wegwerf Konto Passwort 8'}, headers=gone.h)
        r_after = gone.c.get('/my/notifications')
        check('Konto gelöscht -> altes Token: 401 relogin und Cookie gelöscht', r.status_code == 200 and r_after.status_code == 401
              and (r_after.json or {}).get('relogin') and 'access_token_cookie=;' in (r_after.headers.get('Set-Cookie') or '').replace(' ', ''),
              (r.status_code, r_after.status_code, r_after.json))
        check('… /check_session ebenso 401 statt 200/404', gone.c.get('/check_session').status_code == 401)
        r = gone_admin.c.delete(f'/user/{_gone_admin_id}', json={'password': 'Wegwerf Konto Passwort 8'}, headers=gone_admin.h)
        with app.app_context():
            _ga = _Up.query.get(_gone_admin_id)
            _flags = (_ga.is_admin, _ga.is_super_admin)
        check('Gelöschter Admin: keine Admin-Rechte mehr (DB und altes Token)', r.status_code == 200 and _flags == (False, False)
              and gone_admin.c.get('/admin/users').status_code == 401, (r.status_code, _flags))

        def _near_expiry(identity):
            c = app.test_client()
            with app.app_context():
                tok = create_access_token(identity=identity, expires_delta=timedelta(minutes=10),
                                          additional_claims={'session_start': (datetime.now(timezone.utc) - timedelta(hours=1)).timestamp(), 'mfa': True})
                h = {'X-CSRF-TOKEN': get_csrf_token(tok)}
            c.set_cookie('access_token_cookie', tok)
            return c, h

        def _fresh_access_cookie(resp):
            return [h for h in resp.headers.getlist('Set-Cookie') if h.startswith('access_token_cookie=') and not h.startswith('access_token_cookie=;')]

        c, h = _near_expiry({'id': 6, 'role': 'user', 'is_super_admin': False})
        check('Normale Sitzung kurz vor Ablauf wird weiter verlängert', _fresh_access_cookie(c.get('/my/notifications')))
        c, h = _near_expiry({'id': 6, 'role': 'admin', 'is_super_admin': False})
        r_cs, r_api = c.get('/check_session'), None
        c2, h2 = _near_expiry({'id': 6, 'role': 'admin', 'is_super_admin': False})
        r_api = c2.get('/users')
        check('Admin ohne Rechte kurz vor Ablauf: /check_session und andere Anfragen geben KEIN neues Token',
              r_cs.status_code == 401 and not _fresh_access_cookie(r_cs) and r_api.status_code == 401 and not _fresh_access_cookie(r_api),
              (r_cs.status_code, r_cs.headers.getlist('Set-Cookie'), r_api.status_code))
        c, h = _near_expiry({'id': 6, 'role': 'user', 'is_super_admin': False})
        r = c.delete('/logout', headers=h)
        check('Abmelden kurz vor Ablauf: kein neues Token (vorher blieb man angemeldet)', r.status_code == 200 and not _fresh_access_cookie(r),
              (r.status_code, r.headers.getlist('Set-Cookie')))
    finally:
        _ec.send_email, _mail_mod.send_email = _ec_send, _mail_send

    print('\n== BILDER: Galerie-Fotos nur wie die Anzeige sichtbar, alte Bild-Routen weg ==')
    _hid = make_equipment(max_, 1, 'Versteckte Kamera Galerie')
    r = max_.post(f'/equipment/{_hid}/images', {'image_url': '/uploads/equipment/test-galerie.jpg'})
    with app.app_context():
        from models import Equipment as _EqB
        _EqB.query.get(_hid).is_active = False
        db.session.commit()
    check('Galerie: Foto anlegen 201; unveröffentlicht -> Fremde/Gäste 404, Besitzer 200',
          r.status_code == 201 and anon.get(f'/equipment/{_hid}/images').status_code == 404
          and lena.get(f'/equipment/{_hid}/images').status_code == 404 and max_.get(f'/equipment/{_hid}/images').status_code == 200,
          (r.status_code, anon.get(f'/equipment/{_hid}/images').status_code, max_.get(f'/equipment/{_hid}/images').status_code))
    check('Alte Routen /equipment/images und /equipment/image/<id> gibt es nicht mehr (404)',
          anon.get('/equipment/images').status_code == 404 and lena.patch('/equipment/image/1', {'equipment_id': _hid}).status_code == 404)

    print('\n== BILDER: nur eigene Bild-Adressen speichern (kein Tracking-Pixel) ==')
    from core.uploads import is_own_image_url as _own
    EVIL = 'https://fremde-seite.example/pixel.gif'
    def _rej(r):   # 400 wegen des Bildes, nicht aus einem anderen Grund
        return r.status_code == 400 and any(w in ((r.json or {}).get('error') or '') for w in ('Bild', 'Foto'))
    good = ['', None, '/uploads/profile/' + 'a' * 32 + '.jpg', '/api/uploads/equipment/x_1.webp',
            'http://localhost:5555/uploads/project/a.png', '/community-orte/zollverein-essen.jpg']
    bad = [EVIL, 'https://fremde-seite.example/uploads/project/a.png', '//fremde-seite.example/uploads/a/b.png',
           '/uploads/../x.png', '/uploads/profile/a.jpg\n', '/uploads/profile/a.svg', 'javascript:alert(1)',
           'http://localhost.fremde-seite.example/uploads/a/b.png', 123, ['/uploads/a/b.png']]
    check('Prüfung: eigene Pfade + leer erlaubt, fremde Adressen/Tricks abgelehnt',
          all(_own(u) for u in good) and not any(_own(u) for u in bad), [u for u in good if not _own(u)] + [u for u in bad if _own(u)])
    own_pic = '/api/uploads/profile/' + 'b' * 32 + '.jpg'
    r1 = lena.patch('/user/6', {'profileImage': own_pic})
    r2 = lena.patch('/user/6', {'profileImage': EVIL, 'bio': 'Bild-Test'})
    check('Profil (Nutzer): eigenes Bild gespeichert; fremdes still ignoriert, Rest gespeichert',
          r1.status_code == 202 and r2.status_code == 202 and r2.json.get('profileImage') == own_pic and r2.json.get('bio') == 'Bild-Test',
          (r1.status_code, r2.status_code, (r2.json or {}).get('profileImage')))
    r = max_.patch('/equipment_owner/1', {'profileImage': EVIL})
    check('Profil (Anbieter): fremdes Bild ignoriert', r.status_code == 202 and r.json.get('profileImage') != EVIL, (r.status_code, (r.json or {}).get('profileImage')))
    r = anon.post('/users', json={'firstName': 'Bild', 'lastName': 'Test', 'email': 'bildtest@test.example', 'password': 'Kamera leihen 2027 Ruhr',
                                  'date_of_birth': '1990-01-01', 'postal_code': '40213', 'accepted_terms': True, 'accepted_disclaimer': True,
                                  'is_over_18_confirmed': True, 'profileImage': EVIL})
    check('Registrierung mit fremdem Profilbild -> 400', _rej(r), (r.status_code, r.json))
    _body = {'name': 'Bildtest', 'type': 'Kamera', 'description': 'Testanzeige', 'state': 'NRW', 'city': 'Düsseldorf',
             'postal_code': '40213', 'address': 'Teststraße 1', 'owner_id': 1, 'totalQuantity': 1, 'availableQuantity': 1}
    r = max_.post('/equipment', {**_body, 'equipment_image': EVIL})
    check('Anzeige anlegen mit fremdem Titelbild -> 400', _rej(r), (r.status_code, r.json))
    r = max_.post('/equipment', {**_body, 'equipment_image': '/api/uploads/equipment/' + 'c' * 32 + '.jpg'})
    _bid = (r.json or {}).get('equipment', {}).get('id')
    check('… mit eigenem Titelbild -> 201', r.status_code == 201 and _bid, (r.status_code, r.json))
    r = max_.patch(f'/equipment/{_bid}', {'equipment_image': EVIL})
    check('Anzeige ändern: fremdes Titelbild -> 400', _rej(r), (r.status_code, r.json))
    with app.app_context():
        from models import Equipment as _EqI
        _EqI.query.get(_bid).equipment_image = 'https://altes-bild.example/x.jpg'   # alter Datensatz von vor dem Fix
        db.session.commit()
    r = max_.patch(f'/equipment/{_bid}', {'equipment_image': 'https://altes-bild.example/x.jpg', 'name': 'Bildtest neu'})
    check('… altes (fremdes) Bild unverändert mitgeschickt: Speichern geht trotzdem', r.status_code in (200, 202), (r.status_code, r.json))
    r = max_.post(f'/equipment/{_bid}/images', {'image_url': EVIL})
    check('Galerie: fremdes Foto -> 400', _rej(r), (r.status_code, r.json))
    r = max_.post(f'/equipment/{_bid}/damages', {**D, 'photos': [{'url': EVIL, 'kind': 'closeup'}]})
    check('Schadensbuch: fremdes Foto -> 400', _rej(r), (r.status_code, r.json))
    _n_claims = len(Kira.get(f'/rental/agreements/{agK}/damage-claims').json or [])
    with app.app_context():   # Schaden melden geht nur bei laufender Ausleihe (F48) -> agK kurz wieder aktiv
        _a = RentalAgreement.query.get(agK)
        _old_status, _a.agreement_status = _a.agreement_status, 'active'
        db.session.commit()
    r = Kira.post('/damage-claims', {'agreement_id': agK, 'description': 'Bildtest', 'photos': [{'url': EVIL, 'phase': 'after'}]})
    with app.app_context():
        RentalAgreement.query.get(agK).agreement_status = _old_status
        db.session.commit()
    check('Schadensmeldung (Ausleihe): fremdes Foto -> 400, keine Meldung angelegt',
          _rej(r) and len(Kira.get(f'/rental/agreements/{agK}/damage-claims').json or []) == _n_claims, (r.status_code, r.json))
    r = Kira.post('/condition-reports', {'agreement_id': agK, 'phase': 'return', 'photos': [{'image_url': EVIL}]})
    check('Zustandsbericht: fremdes Foto -> 400', _rej(r), (r.status_code, r.json))
    _before_max = max_.notes()
    r = Kira.post('/condition-reports', {'agreement_id': agK, 'phase': 'return', 'photos': [{'image_url': '/api/uploads/condition_report/' + 'd' * 32 + '.jpg'}]})
    check('… eigenes Foto -> 201', r.status_code == 201, (r.status_code, r.json))
    # 28.11.2026: die Gegenseite bekommt eine Glocke (vorher erfuhr sie nichts vom Bericht, den sie bestaetigen soll)
    check('Zustandsbericht: Gegenseite bekommt Glocke „Zustandsbericht prüfen“',
          any('Zustandsbericht prüfen' in n for n in new_notes(max_, _before_max)), new_notes(max_, _before_max))
    r = lena.post(f'/equipment/{cid}/suggestions', {'changes': {'add_images': [EVIL]}})
    check('Community-Vorschlag mit fremdem Foto -> 400', _rej(r), (r.status_code, r.json))
    r = anna.post('/projects', {'title': 'Bildtest-Projekt', 'user_id': 2})
    _pid = (r.json or {}).get('id')
    r = anna.patch(f'/project/{_pid}', {'cover_image': 'https://fremde-seite.example/uploads/project/' + 'e' * 32 + '.png'})
    check('Projekt-Titelbild: fremde Domain vor /uploads/project/ -> 400 (ging vorher durch)', _rej(r), (r.status_code, r.json))
    r = Kira.c.patch(f'/orgs/{slug}', json={'logo_url': EVIL}, headers=Kira.h)
    check('Organisations-Logo: fremde Adresse -> 400', _rej(r), (r.status_code, r.json))

    print('\n== CSP: Meldungen ohne Geheimnisse ==')
    # 28.11.2026 (OWASP): JSON der API wird nie zwischengespeichert; wer selbst etwas setzt, behaelt es
    _r = anna.c.get('/check_session', headers=anna.h)
    check('API-Antwort (JSON): Cache-Control no-store', _r.headers.get('Cache-Control') == 'no-store', dict(_r.headers))
    _ngx = open(os.path.join('..', 'client', 'nginx.conf'), encoding='utf-8').read()
    check('nginx: CSP scharf (nicht nur Beobachtung), Skripte nur eigene, Meldungen an /api/csp-report',
          'add_header Content-Security-Policy "default-src \'self\'; script-src \'self\'; style-src' in _ngx
          and 'Content-Security-Policy-Report-Only' not in _ngx and 'report-uri /api/csp-report' in _ngx)
    import re as _re_csp
    _csp = _re_csp.search(r'add_header Content-Security-Policy "([^"]*)"', _ngx).group(1)
    check('nginx: CSP ohne Stripe (Zahlungen aus) und ohne Fremd-Abrufe: connect-src nur eigene, keine Rahmen',
          'stripe' not in _csp and "connect-src 'self';" in _csp and "frame-src 'none'" in _csp and 'nominatim' not in _csp and 'openplz' not in _csp, _csp)
    check('nginx: Sicherheits-Header-Paket (Permissions-Policy, COOP) und www -> Hauptadresse',
          'add_header Permissions-Policy "camera=(), microphone=(), geolocation=()' in _ngx and 'Cross-Origin-Opener-Policy "same-origin-allow-popups"' in _ngx
          and 'Cross-Origin-Resource-Policy "same-origin"' in _ngx and 'report-to csp' in _ngx and 'Reporting-Endpoints' in _ngx
          and 'server_name www.example.org;' in _ngx and 'return 301 https://example.org$request_uri;' in _ngx
          and _ngx.count('proxy_hide_header X-Frame-Options;') == _ngx.count('proxy_pass http://web:5555;') + 1)   # +1: Karten-Kacheln (/tiles/)
    import logging as _lg
    _seen = []

    class _Grab(_lg.Handler):
        def emit(self, rec):
            _seen.append(rec.getMessage())
    _h = _Grab()
    app.logger.addHandler(_h)
    r = anon.post('/csp-report', data=json.dumps({'csp-report': {
        'document-uri': 'https://example.org/reset-password/abcdefghijklmnopqrstuvwxyz12?mail=x@y.de',
        'effective-directive': 'img-src', 'blocked-uri': 'https://tracker.example/p.gif?id=7'}}),
        content_type='application/csp-report')
    r2 = anon.post('/csp-report', data='kein json', content_type='application/csp-report')
    app.logger.removeHandler(_h)
    line = next((m for m in _seen if 'CSP-Verstoss' in m), '')
    check('Meldung -> 204; Log: Regel + nur Herkunft, Link-Geheimnis und Abfrage entfernt; Unsinn -> 204',
          r.status_code == 204 and r2.status_code == 204 and 'regel=img-src' in line and 'quelle=https://tracker.example ' in line
          and '/reset-password/:token' in line and 'abcdefghij' not in line and 'mail=' not in line and 'id=7' not in line, line)
    with open(os.path.join('..', 'client', 'nginx.conf'), encoding='utf-8') as fh:
        _csp = next((l for l in fh if 'Content-Security-Policy' in l and 'add_header' in l), '')
    check('nginx: CSP auf Server-Ebene mit report-uri, kein http:, keine fremden Bild-Quellen (Kacheln kommen seit 30.10. über /tiles/)',
          'report-uri /api/csp-report' in _csp and 'http:' not in _csp
          and "img-src 'self' data: blob:;" in _csp and "'unsafe-eval'" not in _csp, _csp[:200])

    print('\n== BILDER AUFRAEUMEN: verwaiste Dateien in den Papierkorb, nach 30 Tagen weg ==')
    import time as _t
    import core.upload_cleanup as _uc
    from core.uploads import UPLOAD_ROOT as _UR2
    _now = _t.time()
    _old, _fresh = _now - 8 * 86400, _now - 1 * 86400
    _stems = {k: 'ckcleanup' + k + '0' * (23 - len(k)) for k in ('orphan', 'fresh', 'used', 'json', 'snap')}
    _created = []

    def _mk(cat, name, mtime):
        pth = os.path.join(_UR2, cat, name)
        os.makedirs(os.path.dirname(pth), exist_ok=True)
        with open(pth, 'wb') as fh:
            fh.write(b'x')
        os.utime(pth, (mtime, mtime))
        _created.append(pth)
        return pth
    try:
        _mk('equipment', _stems['orphan'] + '.jpg', _old)
        _mk('equipment', _stems['orphan'] + '_400.webp', _old)
        _mk('equipment', _stems['fresh'] + '.jpg', _fresh)
        _mk('equipment', _stems['used'] + '.jpg', _old)
        _mk('damage', _stems['json'] + '.jpg', _old)
        _mk('profile', _stems['snap'] + '.jpg', _old)
        _trash_old = _mk(os.path.join('.papierkorb', 'profile'), 'altimpapierkorb0000000000000.jpg', _now - 31 * 86400)
        _trash_new = _mk(os.path.join('.papierkorb', 'profile'), 'neuimpapierkorb0000000000000.jpg', _now - 2 * 86400)
        with app.app_context():
            from models import Equipment as _EqU, EquipmentDamage as _EDU
            _e = _EqU.query.get(_hid)
            _e.equipment_image = f'/api/uploads/equipment/{_stems["used"]}.jpg'
            _d = _EDU.query.first()
            _had_damage = _d is not None
            if _d:
                _d.photos = json.dumps([{'url': f'/api/uploads/damage/{_stems["json"]}.jpg', 'kind': 'overview'}])
            # 2026-10-20: Bild, auf das NUR der (verschluesselte) Snapshot einer Meldung zeigt -- muss als Beweis bleiben
            from models import Report as _RepU
            _snap_rep = _RepU(reporter_id=1, reporter_type='user', report_type='person', category='other', status='resolved',
                              snapshot=json.dumps({'person': {'profileImage': f'/api/uploads/profile/{_stems["snap"]}.jpg'}}))
            db.session.add(_snap_rep)
            db.session.commit()
            _snap_rep_id = _snap_rep.id
            _orig_refs = _uc.referenced_images
            _uc.referenced_images = lambda: set()
            _safe = _uc.cleanup_uploads(apply=True, now=_now)
            _uc.referenced_images = _orig_refs
            _safe_kept = os.path.exists(os.path.join(_UR2, 'equipment', _stems['orphan'] + '.jpg'))
            _rep = _uc.cleanup_uploads(apply=True, now=_now)
        _here = lambda cat, n: os.path.exists(os.path.join(_UR2, cat, n))
        _intrash = lambda cat, n: os.path.exists(os.path.join(_UR2, '.papierkorb', cat, n))
        check('Sicherung: Datenbank liefert keine Verweise -> Abbruch, nichts verschoben',
              _safe['abgebrochen'] and _safe['verschoben'] == 0 and _safe_kept, _safe)
        check('Verwaist + älter als 7 Tage -> Papierkorb (samt WebP-Größe)',
              _intrash('equipment', _stems['orphan'] + '.jpg') and _intrash('equipment', _stems['orphan'] + '_400.webp')
              and not _here('equipment', _stems['orphan'] + '.jpg'), _rep)
        check('Frisch hochgeladen (Formular noch offen) bleibt', _here('equipment', _stems['fresh'] + '.jpg'))
        check('Verwendet (Titelbild /api/uploads/...) bleibt; Verweis in JSON (Schadensbuch) bleibt',
              _here('equipment', _stems['used'] + '.jpg') and (_here('damage', _stems['json'] + '.jpg') or not _had_damage))
        check('Nur im verschlüsselten Meldungs-Snapshot verwendet -> bleibt (vorher nach 7 Tagen im Papierkorb)',
              _here('profile', _stems['snap'] + '.jpg'), _rep)
        check('Papierkorb: älter als 30 Tage gelöscht, jüngere bleiben', not os.path.exists(_trash_old) and os.path.exists(_trash_new), _rep)
        r1 = anon.get(f'/uploads/.papierkorb/equipment/{_stems["orphan"]}.jpg')
        r2 = anon.get('/uploads/.gitignore')
        r3 = anon.get(f'/uploads/equipment/{_stems["used"]}.jpg')
        check('Papierkorb und Hilfsdateien werden nicht ausgeliefert (404), echte Bilder schon (200)',
              r1.status_code == 404 and r2.status_code == 404 and r3.status_code == 200, (r1.status_code, r2.status_code, r3.status_code))
    finally:
        with app.app_context():
            from models import Report as _RepU
            _RepU.query.filter_by(id=locals().get('_snap_rep_id')).delete()
            db.session.commit()
        for pth in _created + [os.path.join(_UR2, '.papierkorb', cat, _stems[k] + x) for cat, k in (('equipment', 'orphan'), ('profile', 'snap'))
                               for x in ('.jpg', '_400.webp')]:
            try:
                os.remove(pth)
            except OSError:
                pass

    print('\n== STATISTIK: keine geheimen Link-Teile, Groessenlimit ==')
    tok = 'a' * 22 + 'B9_-x'
    r = anon.post('/analytics/event', json={'event_type': 'page_view', 'event_data': {'page': f'/reset-password/{tok}'}, 'session_id': 'smoke'})
    with app.app_context():
        from models import AnalyticsEvent as _AE2
        last = _AE2.query.order_by(_AE2.id.desc()).first()
    check('page_view mit Passwort-Link -> Token unkenntlich gespeichert', r.status_code == 201 and tok not in (last.event_data or '')
          and '/reset-password/:token' in (last.event_data or ''), (r.status_code, last.event_data if last else None))
    r = anon.post('/analytics/event', json={'event_type': 'page_view', 'event_data': {'page': '/x' * 800}, 'session_id': 'smoke'})
    check('riesiges Ereignis -> 413', r.status_code == 413, r.status_code)
    r = anon.post('/analytics/event', json={'event_type': 'page_view', 'event_data': {'page': '/equipment/12'}, 'session_id': 12345})
    check('normale Seite (kurze IDs) bleibt lesbar, session_id als Zahl kein Fehler', r.status_code == 201, r.status_code)

    print('\n== FEEDBACK: nur sichere Seiten-Links (Schutz gegen javascript:-Links im Admin-Panel, 2026-10-19) ==')
    import routes.misc as _rm
    _rm_send = _rm.send_email
    _rm.send_email = lambda *a, **k: True
    anon.post('/feedback', json={'message': 'Test XSS', 'page_url': 'javascript:alert(1)', 'contact_email': 'kein-mail'})
    anon.post('/feedback', json={'message': 'Test Pfad', 'page_url': '/equipment/1', 'contact_email': 'a@b.de'})
    _rm.send_email = _rm_send
    with app.app_context():
        from models import FeedbackSubmission as _FS
        _x = _FS.query.filter_by(message='Test XSS').order_by(_FS.id.desc()).first()
        _p = _FS.query.filter_by(message='Test Pfad').order_by(_FS.id.desc()).first()
        check('javascript:-Link wird nicht gespeichert, ungueltige Kontakt-Mail auch nicht', _x and _x.page_url is None and _x.contact_email is None, (_x and _x.page_url))
        check('eigener Pfad + gueltige Mail bleiben', _p and _p.page_url == '/equipment/1' and _p.contact_email == 'a@b.de', (_p and _p.page_url))

    print('\n== RESET: kein Passwort-Zuruecksetzen per E-Mail fuer admin.example (fremde Domain), Admins sonst normal ==')
    import routes.auth as _ra
    from datetime import datetime as _dt, timedelta as _td
    with app.app_context():
        from models import User as _UA, VerificationToken as _VT
        _crew = [u for u in _UA.query.all() if (u.email or '').lower().endswith('@admin.example')]
        _crew_admin = next((u for u in _crew if u.is_admin), None)
        _crew_email = _crew_admin.email if _crew_admin else None
        _crew_id = _crew_admin.id if _crew_admin else None
        _other = _UA.query.filter_by(id=6).first()          # Lena (konto.example, kein Admin)
        _other.is_admin = True                             # "zu Admin gemachtes Konto" mit eigener Adresse
        db.session.commit()
        _other_email = _other.email
        _n_tok = _VT.query.filter_by(purpose='password_reset').count()
        # Reset-Drossel (5 Min. je Konto, 2026-10-19): fruehere Tokens dieses Laufs altern lassen
        for _t in _VT.query.filter_by(purpose='password_reset').all():
            _t.created_at = _dt.utcnow() - _td(hours=1)
        db.session.commit()
    _ra_send = _ra.send_email
    _ra.send_email = lambda to, subject, body: SENT.append((to, subject)) or True
    SENT.clear()
    r = anon.post('/forgot-password', json={'email': _crew_email})
    with app.app_context():
        _n_tok2 = _VT.query.filter_by(purpose='password_reset').count()
    check('admin.example-Adresse (Test-Admin): gleiche Antwort, aber KEINE Mail, kein Token',
          _crew_email and r.status_code == 200 and not SENT and _n_tok2 == _n_tok, (_crew_email, r.status_code, len(SENT), _n_tok, _n_tok2))
    r = anon.post('/forgot-password', json={'email': _other_email})
    check('Anderer Admin (eigene Adresse, zu Admin gemacht) bekommt den Reset-Link normal', r.status_code == 200 and len(SENT) == 1, (r.status_code, SENT))
    r = anon.post('/forgot-password', json={'email': 'anna@test.example'})
    check('Normales Konto bekommt weiter den Reset-Link', r.status_code == 200 and len(SENT) == 2, (r.status_code, len(SENT)))
    r = anon.post('/forgot-password', json={'email': 'anna@test.example'})
    check('Zweite Anfrage sofort danach: gleiche Antwort, aber keine zweite Mail (Postfach-Flut)', r.status_code == 200 and len(SENT) == 2, (r.status_code, len(SENT)))
    _ra.send_email = _ra_send
    with app.app_context():
        from core.mail import hash_link_token as _hlt
        _old = _VT(user_id=_crew_id, purpose='password_reset', target_value=_crew_email,
                   token=_hlt('altcrewtoken' + 'x' * 20), expires_at=_dt.utcnow() + _td(hours=1))
        db.session.add(_old)
        _UA.query.filter_by(id=6).first().is_admin = False
        db.session.commit()
    r = anon.post('/reset-password/altcrewtoken' + 'x' * 20, json={'new_password': 'NeuesPasswort123'})
    with app.app_context():
        _used = _VT.query.filter_by(token=_hlt('altcrewtoken' + 'x' * 20)).first().used_at
    check('Alter Reset-Link für admin.example -> 403 und Link verbraucht', r.status_code == 403 and _used is not None, (r.status_code, _used))

    print('\n== SEO: Stadt-Seiten nur mit eigenen Texten + grober Anzahl, robots.txt ==')
    from core import seo_pages as _seo
    from urllib.robotparser import RobotFileParser as _RFP
    check('Stufen: 2 -> nichts, 3/10 -> mehrere, 11 -> über 10, 26 -> über 25, 101 -> über 100',
          [_seo.amount_text(n) for n in (2, 3, 10, 11, 26, 101)] == [None, 'mehrere', 'mehrere', 'über 10', 'über 25', 'über 100'])
    check('Ort: PLZ 40629 = Düsseldorf, 40630 (Erkrath/Hilden-Nähe) nicht, 51149 = Köln, 50126 (Bergheim) nicht, „Koeln“ per Name',
          [_seo.city_of('', '40629'), _seo.city_of('', '40630'), _seo.city_of('', '51149'), _seo.city_of('', '50126'), _seo.city_of('Koeln', '')]
          == ['duesseldorf', None, 'koeln', None, 'koeln'])
    secret = 'GEHEIM-Kostuem-Titel-XYZ'
    with app.app_context():
        from models import Equipment as _EqS
        base = _seo.collect_counts()
        k0, r0 = base.get(('koeln', 'kostuem'), 0), base.get(('koeln', 'requisiten'), 0)
        rows = [_EqS(name=f'{secret} {i}', type='Kostüm', listing_type='equipment', city='Köln', postal_code='50667',
                     description='Privatadresse Musterweg 5', intent='offer', is_active=True, owner_id=1) for i in range(3)]
        rows += [_EqS(name=secret + ' gesuch', type='Kostüm', listing_type='equipment', city='Köln', postal_code='50667', intent='request', is_active=True, owner_id=1),
                 _EqS(name=secret + ' intern', type='Kostüm', listing_type='equipment', city='Köln', postal_code='50667', intent='offer', is_active=True, owner_id=1, org_visibility='internal'),
                 _EqS(name=secret + ' inaktiv', type='Kostüm', listing_type='equipment', city='Köln', postal_code='50667', intent='offer', is_active=False, owner_id=1),
                 _EqS(name='SEO-Requisite', type='Setdesign', listing_type='equipment', city='Koeln', postal_code='', intent='offer', is_active=True, owner_id=1)]
        db.session.add_all(rows)
        db.session.commit()
        after = _seo.collect_counts()
    kn, rn = after.get(('koeln', 'kostuem'), 0), after.get(('koeln', 'requisiten'), 0)
    check('Zählt nur aktive, öffentliche Angebote (+3; Gesuch, intern, inaktiv zählen nicht)', kn == k0 + 3, (k0, kn))
    check('Ort per Name ohne PLZ erkannt (Koeln)', rn == r0 + 1, (r0, rn))
    r = anon.get('/leihen/koeln/kostuem')
    html = r.get_data(as_text=True)
    robots_meta = html.split('<meta name="robots" content="')[1].split('"')[0] if '<meta name="robots"' in html else ''
    check('Kategorie-Seite: 200, HTML, kanonische Adresse', r.status_code == 200 and 'text/html' in r.content_type
          and '<link rel="canonical" href="https://example.org/leihen/koeln/kostuem">' in html, r.status_code)
    check('Keine Titel/Beschreibungen aus Anzeigen im HTML', secret not in html and 'Musterweg' not in html)
    check('Ab 3 Angeboten: index + grobe Stufe statt Zahl', robots_meta.startswith('index') and f'Zurzeit {_seo.amount_text(kn)} Angebote' in html, (robots_meta, kn))
    check('Header: noarchive (Bing: kein Copilot/Training) + strenge CSP + Cache',
          r.headers.get('X-Robots-Tag') == 'noarchive' and "default-src 'none'" in r.headers.get('Content-Security-Policy', '')
          and 'max-age=900' in r.headers.get('Cache-Control', ''), dict(r.headers))
    check('Link zur App: gefiltert + nofollow', 'href="/equipment?kategorie=Kost%C3%BCm&amp;ort=K%C3%B6ln" rel="nofollow"' in html)
    r2 = anon.get('/leihen/koeln/requisiten')
    meta2 = r2.get_data(as_text=True).split('<meta name="robots" content="')[1].split('"')[0]
    check('Unter 3 Angeboten: noindex + keine Zahl', (meta2.startswith('noindex') if rn < 3 else meta2.startswith('index'))
          and ('noch wenige Angebote' in r2.get_data(as_text=True) if rn < 3 else True), (meta2, rn))
    sm = anon.get('/sitemap.xml').get_data(as_text=True)
    check('Sitemap: Übersicht + Städte + Kategorie ab 3, nicht darunter',
          '<loc>https://example.org/leihen</loc>' in sm and '/leihen/duesseldorf</loc>' in sm and '/leihen/koeln/kostuem</loc>' in sm
          and (('/leihen/koeln/requisiten</loc>' not in sm) if rn < 3 else True), sm[:300])
    r404 = anon.get('/leihen/berlin')
    check('Unbekannte Stadt/Kategorie -> 404 mit noindex', r404.status_code == 404 and anon.get('/leihen/koeln/xyz').status_code == 404
          and 'noindex' in r404.get_data(as_text=True))
    check('Übersicht und Stadt-Seite erreichbar', anon.get('/leihen').status_code == 200 and anon.get('/leihen/duesseldorf').status_code == 200)
    rp = _RFP()
    with open(os.path.join('..', 'client', 'public', 'robots.txt'), encoding='utf-8') as fh:
        rp.parse(fh.read().splitlines())
    base_url = 'https://example.org'
    check('robots.txt: Googlebot/Bingbot dürfen /leihen und /sitemap.xml',
          all(rp.can_fetch(b, base_url + p) for b in ('Googlebot', 'Bingbot', 'DuckDuckBot') for p in ('/leihen', '/leihen/koeln/kamera', '/sitemap.xml')))
    # Startseite "/" ist seit 28.10. erlaubt (Allow: /$) -- Python kennt "$" nicht, Pruefung nach Google-Regeln: tools/seo_check.py
    check('robots.txt: Googlebot darf KEINE Nutzer-Inhalte (Anzeigen, Profile, API, Bilder)',
          not any(rp.can_fetch('Googlebot', base_url + p) for p in ('/equipment', '/equipment/5', '/user/profile/3', '/api/equipment', '/uploads/equipment/x.webp')))
    check('robots.txt: KI-TRAINING-Crawler und Google-Extended dürfen nichts, auch nicht /leihen (KI-Suche/-Abruf: tools/seo_check.py)',
          not any(rp.can_fetch(b, base_url + '/leihen') for b in ('GPTBot', 'ClaudeBot', 'CCBot', 'Google-Extended', 'Applebot-Extended', 'Bytespider')))
    check('robots.txt: unbekannte Bots dürfen nichts', not rp.can_fetch('IrgendeinBot', base_url + '/leihen'))

finally:
    with sqlite3.connect(_backup) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)
    print('Lokale Datenbank wieder auf den Stand vor dem Test zurueckgesetzt.')

print(f"\n{sum(results)}/{len(results)} bestanden")
sys.exit(0 if all(results) else 1)
