#!/usr/bin/env python3
"""Wert und Kaution nach der Zusage aendern oder weglassen (21.11.2026): Vorschlag von einer Seite, Zustimmung der anderen (RentalChange kind 'terms').
Die Kaution ist ein Vorschlag von CrewKit; CrewKit zieht nichts ein -- beide Seiten koennen sie gemeinsam aendern oder weglassen.
NUR LOKAL. Sichert die Datenbank vorher und stellt sie danach wieder her (auch nach einem Absturz).

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/terms_check.py
"""
import atexit
import os
import sqlite3
import sys
import tempfile
import threading
from datetime import date, datetime, timedelta, timezone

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
import core.rental_flow as flow  # noqa: E402
from core.rental_policy import clean_terms_change, eur_text, terms_change_text  # noqa: E402
from flask_jwt_extended import create_access_token, get_csrf_token  # noqa: E402
from models import Equipment, RentalAgreement, RentalChange, SystemNotification  # noqa: E402

limiter.enabled = False
flow.send_email = lambda to, subject, body: True
results = []


def check(label, cond, detail=''):
    results.append(bool(cond))
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {str(detail)[:300]}'))


def client(role, pid):
    c = app.test_client()
    with app.app_context():
        tok = create_access_token(identity={'id': pid, 'role': role, 'is_super_admin': False},
                                  additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
        h = {'X-CSRF-TOKEN': get_csrf_token(tok)}
    c.set_cookie('access_token_cookie', tok)
    return c, h


def call(c, method, url, **kw):
    """Wie live: unbehandelter Fehler = 500 (statt Absturz des Tests)."""
    try:
        return getattr(c, method)(url, **kw)
    except Exception as exc:  # noqa: BLE001
        with app.app_context():
            db.session.rollback()

        class R:
            status_code, json = 500, {'error': type(exc).__name__}

            def get_data(self, as_text=True):
                return ''
        return R()


def body(r):
    try:
        return r.json or {}
    except Exception:  # noqa: BLE001
        return {}


max_, mh = client('owner', 1)
anna, ah = client('user', 2)
Kira, kh = client('user', 7)
guest = app.test_client()
ANNA = 2
TODAY = date.today()
COUNTER = [0]
NEXT = [40]


def day(n):
    return (TODAY + timedelta(days=n)).isoformat()


def make_listing(value=200):
    COUNTER[0] += 1
    r = call(max_, 'post', '/equipment', json={
        'name': f'Kautions-Kamera {COUNTER[0]}', 'type': 'Kamera', 'state': 'Nordrhein-Westfalen', 'city': 'Köln', 'postal_code': '50667',
        'owner_id': 1, 'totalQuantity': 5, 'availableQuantity': 5, 'availability_type': 'freely_rentable'}, headers=mh)
    eid = (r.json or {}).get('equipment', {}).get('id')
    if r.status_code != 201 or not eid:
        sys.exit(f'Anzeige anlegen schlug fehl: {r.status_code} {r.json}')
    call(max_, 'post', '/equipment/price', json={'equipment_id': eid, 'daily_rate': 10}, headers=mh)
    with app.app_context():
        Equipment.query.get(eid).estimated_value = value
        db.session.commit()
    return eid


EQ = make_listing(200)


def new_request():
    n = NEXT[0]
    NEXT[0] += 4
    r = call(anna, 'post', '/direct/booking', headers=ah, json={'equipment_id': EQ, 'user_id': ANNA, 'rental_start_date': day(n),
                                                                  'rental_end_date': day(n + 1), 'quantity': 1})
    ag = (r.json or {}).get('id')
    if r.status_code != 201 or not ag:
        sys.exit(f'Anfrage schlug fehl: {r.status_code} {r.json}')
    return ag


def accepted(value=200, deposit=20):
    """Anfrage, die die Verleih-Seite mit Wert und Kaution zugesagt hat (Mieter:in hat noch nicht bestaetigt)."""
    ag = new_request()
    r = call(max_, 'patch', f'/rental/agreements/{ag}', json={'owner_decision': 'accept', 'agreed_value': value, 'agreed_deposit': deposit}, headers=mh)
    assert r.status_code < 300, (r.status_code, body(r))
    return ag


def confirm(ag):
    r = call(anna, 'post', '/rental/agreements/confirm', json={'ids': [ag], 'terms_accepted': True}, headers=ah)
    assert r.status_code == 200, (r.status_code, body(r))


def propose(c, h, ag, **terms):
    return call(c, 'post', f'/rental/agreements/{ag}/changes', json={'kind': 'terms', **terms}, headers=h)


def answer(c, h, change_id, action):
    return call(c, 'post', f'/rental/changes/{change_id}', json={'action': action}, headers=h)


def row(ag):
    with app.app_context():
        a = RentalAgreement.query.get(ag)
        return {'status': a.agreement_status, 'value': a.agreed_value_cents, 'deposit': a.agreed_deposit_cents, 'set': a.terms_set_at, 'accepted': a.terms_accepted_at,
                'revisions': a.revisions or 0}


def changes(ag, kind='terms'):
    with app.app_context():
        return [(c.id, c.status, c.proposed_by, c.old_deposit_cents, c.new_deposit_cents, c.old_value_cents, c.new_value_cents)
                for c in RentalChange.query.filter_by(agreement_id=ag, kind=kind).order_by(RentalChange.id).all()]


def bells(ag, title, rtype=None):
    with app.app_context():
        q = SystemNotification.query.filter(SystemNotification.title == title, SystemNotification.action_url == f'/handle/agreements/{ag}')
        if rtype:
            q = q.filter(SystemNotification.recipient_type == rtype)
        return q.count()


def bell_text(ag, title):
    with app.app_context():
        n = SystemNotification.query.filter(SystemNotification.title == title, SystemNotification.action_url == f'/handle/agreements/{ag}').order_by(
            SystemNotification.id.desc()).first()
        return n.body if n else ''


# ---------------------------------------------------------------------------------------------------------------------
print('\n== Vor der Zusage gibt es nichts zu aendern ==')
pending = new_request()
r = propose(anna, ah, pending, agreed_deposit=0)
check('Wert/Kaution-Vorschlag bei offener Anfrage -> 409 "beim Zusagen"', r.status_code == 409 and 'beim Zusagen' in str(body(r)), (r.status_code, body(r)))
check('... nichts angelegt', not changes(pending))

# ---------------------------------------------------------------------------------------------------------------------
print('\n== Nach der Zusage, vor der verbindlichen Bestaetigung ==')
ag1 = accepted(200, 20)
check('Ausgangslage: Wert 200 €, Kaution 20 € (Cent), noch nicht quittiert', row(ag1)['value'] == 20000 and row(ag1)['deposit'] == 2000 and row(ag1)['accepted'] is None, row(ag1))
r = propose(anna, ah, ag1, agreed_deposit=0)
d = body(r)
check('Mieter:in schlaegt "keine Kaution" vor -> 201, noch nicht angewendet', r.status_code == 201 and d.get('applied') is False and d['change']['kind'] == 'terms', (r.status_code, d))
check('Vorschlag speichert alten und neuen Stand (Kaution 2000 -> 0, Wert bleibt 20000)', changes(ag1) == [(d['change']['id'], 'pending', 'user', 2000, 0, 20000, 20000)], changes(ag1))
check('... die Ausleihe selbst ist noch unveraendert', row(ag1)['deposit'] == 2000 and row(ag1)['value'] == 20000, row(ag1))
check('Die Verleih-Seite bekommt eine Glocke (die Mieter:in keine)', bells(ag1, '✏️ Kaution/Wert ändern?', 'owner') == 1 and bells(ag1, '✏️ Kaution/Wert ändern?', 'user') == 0,
      (bells(ag1, '✏️ Kaution/Wert ändern?', 'owner'), bells(ag1, '✏️ Kaution/Wert ändern?', 'user')))
text = bell_text(ag1, '✏️ Kaution/Wert ändern?')
check('... Text nennt die Aenderung, "Vorschlag von CrewKit" und dass CrewKit nichts einzieht', 'keine Kaution' in text and 'Vorschlag von CrewKit' in text and 'nichts ein' in text, text)
cid = d['change']['id']
r = propose(anna, ah, ag1, agreed_deposit=5)
check('Zweiter Vorschlag, solange einer offen ist -> 409', r.status_code == 409 and 'offenen' in str(body(r)), (r.status_code, body(r)))
r = call(anna, 'post', f'/rental/agreements/{ag1}/changes', json={'start': day(80), 'end': day(81)}, headers=ah)
check('Auch ein Zeitraum-Vorschlag teilt sich den einen Platz -> 409', r.status_code == 409, r.status_code)
check('Die eigene Seite kann nicht zustimmen -> 403', answer(anna, ah, cid, 'accept').status_code == 403)
check('Fremde Person kann nicht antworten -> 403', answer(Kira, kh, cid, 'accept').status_code == 403)
check('Gast kann nicht antworten -> 401', answer(guest, {}, cid, 'accept').status_code == 401)
r = answer(max_, mh, cid, 'withdraw')
check('Die Gegenseite kann nicht zurueckziehen -> 403', r.status_code == 403, r.status_code)
r = answer(max_, mh, cid, 'decline')
check('Die Verleih-Seite lehnt ab -> 200, Kaution bleibt 20 €', r.status_code == 200 and row(ag1)['deposit'] == 2000 and changes(ag1)[0][1] == 'declined', (r.status_code, row(ag1), changes(ag1)))
check('Die Mieter:in bekommt Bescheid "Änderung abgelehnt"', bells(ag1, 'Änderung abgelehnt') == 1)
r = propose(anna, ah, ag1, agreed_deposit='5.5')
cid2 = body(r)['change']['id']
check('Neuer Vorschlag nach der Ablehnung geht (Kaution als Text "5.5")', r.status_code == 201 and changes(ag1)[-1][4] == 550, (r.status_code, changes(ag1)))
r = answer(anna, ah, cid2, 'withdraw')
check('Wer vorgeschlagen hat, kann zurueckziehen -> 200, Ausleihe unveraendert', r.status_code == 200 and changes(ag1)[-1][1] == 'withdrawn' and row(ag1)['deposit'] == 2000, (r.status_code, changes(ag1)))
r = propose(anna, ah, ag1, agreed_deposit=5)
cid3 = body(r)['change']['id']
r = answer(max_, mh, cid3, 'accept')
a = row(ag1)
check('Die Verleih-Seite stimmt zu -> Kaution 5 €, Zeitpunkt gesetzt', r.status_code == 200 and a['deposit'] == 500 and a['value'] == 20000 and a['set'] is not None, (r.status_code, a))
check('... noch nicht quittiert (die Mieter:in bestaetigt erst noch verbindlich)', a['accepted'] is None, a)
check('... Verlauf: Vorschlag angenommen', changes(ag1)[-1][1] == 'accepted')
check('... die Mieter:in bekommt Bescheid "Änderung angenommen" mit der Kaution', bells(ag1, '✅ Änderung angenommen') == 1 and 'Kaution' in bell_text(ag1, '✅ Änderung angenommen'),
      bell_text(ag1, '✅ Änderung angenommen'))
r = answer(max_, mh, cid3, 'accept')
check('Ein beantworteter Vorschlag laesst sich nicht nochmal beantworten -> 404', r.status_code == 404, r.status_code)

# ---------------------------------------------------------------------------------------------------------------------
print('\n== Nach der verbindlichen Bestaetigung ==')
confirm(ag1)
a = row(ag1)
check('Mieter:in bestaetigt: aktiv und quittiert (Kaution 5 €)', a['status'] == 'active' and a['accepted'] is not None and a['deposit'] == 500, a)
r = call(max_, 'patch', f'/rental/agreements/{ag1}', json={'owner_decision': 'accept', 'agreed_deposit': 99}, headers=mh)
check('Direkt aendern geht nicht mehr (409), die Meldung nennt die Zustimmung', r.status_code == 409 and 'Zustimmung' in str(body(r)), (r.status_code, body(r)))
before = row(ag1)
r = propose(max_, mh, ag1, agreed_deposit=30, agreed_value=250)
cid4 = body(r)['change']['id']
check('Die Verleih-Seite schlaegt Kaution 30 € und Wert 250 € vor -> 201', r.status_code == 201 and changes(ag1)[-1][3:] == (500, 3000, 20000, 25000), (r.status_code, changes(ag1)))
check('Die Mieter:in bekommt die Glocke', bells(ag1, '✏️ Kaution/Wert ändern?', 'user') == 1, bells(ag1, '✏️ Kaution/Wert ändern?', 'user'))
r = answer(anna, ah, cid4, 'accept')
a = row(ag1)
check('Die Mieter:in stimmt zu -> Kaution 30 €, Wert 250 €', r.status_code == 200 and a['deposit'] == 3000 and a['value'] == 25000, (r.status_code, a))
check('... beide haben zugestimmt: Quittung neu gesetzt', a['accepted'] > before['accepted'] and a['set'] > before['set'], (before, a))
check('... Aenderungszaehler erhoeht', a['revisions'] == before['revisions'] + 1, (before['revisions'], a['revisions']))
r = propose(anna, ah, ag1, agreed_deposit=0)
cid5 = body(r)['change']['id']
r = answer(max_, mh, cid5, 'accept')
check('Kaution ganz weglassen: Mieter:in schlaegt 0 vor, Verleih-Seite stimmt zu -> Kaution 0 ("keine Kaution")', r.status_code == 200 and row(ag1)['deposit'] == 0, row(ag1))
r = call(anna, 'get', f'/rental/policy?ids={ag1}')
pol = body(r)
check('Die Uebersicht zeigt 0 als vereinbarte Kaution (nicht "offen") und weiter den Vorschlag von CrewKit', pol.get('agreed_deposit_cents') == 0 and 'deposit_suggestion_cents' in pol, pol)
r = call(anna, 'get', f'/rental/agreements/{ag1}')
hist = [c for c in (body(r).get('changes') or []) if c.get('kind') == 'terms']
check('Die Ausleihe liefert den Verlauf mit kind "terms" und alten/neuen Werten', len(hist) >= 5 and all('new_deposit_cents' in c and 'old_deposit_cents' in c for c in hist), hist[:1])
r = propose(anna, ah, ag1, agreed_deposit=12)
cid6 = body(r)['change']['id']
with app.app_context():
    items = flow.attention_items([1], [ANNA])
check('Offener Vorschlag steht bei der anderen Seite unter "Du bist dran" (Anbieter-Konto)', any(k == 'change' and a.id == ag1 for k, a, _ in items), [(k, a.id) for k, a, _ in items][:5])
check('... und nicht bei der, die ihn gestellt hat', not any(k == 'change_user' and a.id == ag1 for k, a, _ in items))
answer(anna, ah, cid6, 'withdraw')

# ---------------------------------------------------------------------------------------------------------------------
print('\n== Pruefung der Eingaben ==')
n0 = len(changes(ag1))
bad = {
    'Kaution negativ': {'agreed_deposit': -1}, 'Kaution Text': {'agreed_deposit': 'abc'}, 'Kaution Liste': {'agreed_deposit': [1]},
    'Kaution Objekt': {'agreed_deposit': {'a': 1}}, 'Kaution true': {'agreed_deposit': True}, 'Kaution riesig': {'agreed_deposit': 10 ** 9},
    'Kaution NaN-Text': {'agreed_deposit': 'nan'}, 'Wert negativ': {'agreed_value': -5}, 'Wert Text': {'agreed_value': 'viel'},
    'Wert riesig': {'agreed_value': 10 ** 12}, 'Kaution > Wert': {'agreed_value': 10, 'agreed_deposit': 50}, 'nichts angegeben': {},
    'leere Felder': {'agreed_deposit': '', 'agreed_value': None}, 'keine Aenderung': {'agreed_deposit': 0, 'agreed_value': 250},
}
for label_, terms in bad.items():
    r = propose(anna, ah, ag1, **terms)
    check(f'400: {label_}', r.status_code == 400, (r.status_code, body(r)))
check('Nichts davon wurde angelegt', len(changes(ag1)) == n0, (n0, len(changes(ag1))))
r = call(anna, 'post', f'/rental/agreements/{ag1}/changes', json=[1, 2], headers=ah)
check('Koerper als Liste: kein Absturz (400)', r.status_code == 400, r.status_code)
r = call(anna, 'post', f'/rental/agreements/{ag1}/changes', json={'kind': ['terms']}, headers=ah)
check('"kind" als Liste: kein Absturz, kein Wert/Kaution-Vorschlag', r.status_code == 400 and len(changes(ag1)) == n0, (r.status_code, body(r)))
r = call(anna, 'post', f'/rental/agreements/{ag1}/changes', json={'kind': 'irgendwas'}, headers=ah)
check('Unbekanntes "kind": zaehlt als Zeitraum-Vorschlag ohne Aenderung (400)', r.status_code == 400 and len(changes(ag1)) == n0, (r.status_code, body(r)))
check('Fremde Person kann nichts vorschlagen -> 403', propose(Kira, kh, ag1, agreed_deposit=1).status_code == 403)
check('Gast -> 401', call(guest, 'post', f'/rental/agreements/{ag1}/changes', json={'kind': 'terms', 'agreed_deposit': 1}).status_code == 401)
r = call(anna, 'post', f'/rental/agreements/{ag1}/changes', json={'kind': 'terms', 'agreed_deposit': 1})
check('Ohne CSRF-Kopf abgelehnt', r.status_code in (400, 401, 403, 422) and len(changes(ag1)) == n0, r.status_code)
r = propose(anna, ah, ag1, agreed_value='1200.5', agreed_deposit='100')
check('Zahlen als Text mit Punkt ("1200.5") werden verstanden (die Oberflaeche wandelt Komma und Tausenderpunkt vorher um)', r.status_code == 201 and changes(ag1)[-1][6] == 120050, (r.status_code, body(r), changes(ag1)[-1:]))
answer(anna, ah, body(r)['change']['id'], 'withdraw')

print('\n-- Zahlen, die keine sind (F239: "nan" bestand float() und endete in einem 500)')
for odd in ('nan', 'NaN', 'inf', '-inf', 'Infinity', float('nan')):
    r = propose(anna, ah, ag1, agreed_deposit=odd) if not isinstance(odd, float) else call(anna, 'post', f'/rental/agreements/{ag1}/changes', data='{"kind": "terms", "agreed_deposit": NaN}', headers={**ah, 'Content-Type': 'application/json'})
    check(f'Vorschlag mit {odd!r}: 400 statt 500', r.status_code == 400, (r.status_code, body(r)))
odd_req = new_request()
for odd in ('nan', 'inf', 'Infinity'):
    r = call(max_, 'patch', f'/rental/agreements/{odd_req}', json={'owner_decision': 'accept', 'agreed_deposit': odd}, headers=mh)
    check(f'Zusage mit Kaution {odd!r}: 400 statt 500, Anfrage bleibt offen', r.status_code == 400 and row(odd_req)['status'] == 'in-progress', (r.status_code, body(r)))

# ---------------------------------------------------------------------------------------------------------------------
print('\n== Stand hat sich inzwischen geaendert ==')
ag2 = accepted(200, 20)
r = propose(anna, ah, ag2, agreed_deposit=0)
cid7 = body(r)['change']['id']
call(max_, 'patch', f'/rental/agreements/{ag2}', json={'owner_decision': 'accept', 'agreed_deposit': 15}, headers=mh)
check('Vor der Bestaetigung darf die Verleih-Seite noch selbst aendern (Kaution 15 €)', row(ag2)['deposit'] == 1500, row(ag2))
r = answer(max_, mh, cid7, 'accept')
check('Der alte Vorschlag passt nicht mehr: Zustimmung -> 409 "inzwischen geaendert"', r.status_code == 409 and 'inzwischen' in str(body(r)), (r.status_code, body(r)))
check('... die Kaution bleibt 15 €, der Vorschlag ist zurueckgezogen, der Platz ist wieder frei', row(ag2)['deposit'] == 1500 and changes(ag2)[-1][1] == 'withdrawn',
      (row(ag2), changes(ag2)))

# ---------------------------------------------------------------------------------------------------------------------
print('\n== Zustaende ==')
ag3 = accepted(200, 20)
confirm(ag3)
with app.app_context():
    a = RentalAgreement.query.get(ag3)
    a.owner_return_confirmed = True
    db.session.commit()
r = propose(anna, ah, ag3, agreed_deposit=0)
check('Rueckgabe laeuft schon -> 409', r.status_code == 409, (r.status_code, body(r)))
ag4 = accepted(200, 20)
confirm(ag4)
r = call(anna, 'post', f'/rental/agreements/{ag4}/cancel', json={'reason': 'Test'}, headers=ah)
with app.app_context():
    status4 = RentalAgreement.query.get(ag4).agreement_status
check('Abgesagte Ausleihe -> 409', status4 == 'cancelled' and propose(anna, ah, ag4, agreed_deposit=0).status_code == 409, (r.status_code, status4))
ag5 = new_request()
with app.app_context():
    a = RentalAgreement.query.get(ag5)
    a.agreement_status = 'expired'
    db.session.commit()
check('Abgelaufene Anfrage -> 409', propose(anna, ah, ag5, agreed_deposit=0).status_code == 409)
ag6 = accepted(200, 20)
with app.app_context():
    RentalAgreement.query.get(ag6).agreement_status = 'completed'
    db.session.commit()
check('Abgeschlossene Ausleihe -> 409', propose(anna, ah, ag6, agreed_deposit=0).status_code == 409)

# ---------------------------------------------------------------------------------------------------------------------
print('\n== Gleichzeitig ==')
ag7 = accepted(200, 20)
confirm(ag7)
codes = []
barrier = threading.Barrier(2)


def go(client_, headers, amount):
    barrier.wait()
    codes.append(propose(client_, headers, ag7, agreed_deposit=amount).status_code)


t1 = threading.Thread(target=go, args=(anna, ah, 5))
t2 = threading.Thread(target=go, args=(max_, mh, 7))
t1.start(); t2.start(); t1.join(); t2.join()
pending_n = sum(1 for c in changes(ag7) if c[1] == 'pending')
check('Zwei Vorschlaege im selben Moment: genau EINER kommt durch, der andere bekommt 409', sorted(codes) == [201, 409] and pending_n == 1, (codes, changes(ag7)))

# ---------------------------------------------------------------------------------------------------------------------
print('\n== Texte und Einbindung ==')
check('eur_text: 120050 -> "1.200,50 €", 5 -> "0,05 €", None -> "?"', eur_text(120050) == '1.200,50 €' and eur_text(5) == '0,05 €' and eur_text(None) == '?', (eur_text(120050), eur_text(5)))


class Fake:
    kind = 'terms'
    old_value_cents = new_value_cents = old_deposit_cents = new_deposit_cents = None


f = Fake()
f.old_deposit_cents, f.new_deposit_cents = None, 2500
check('Text: Kaution von "nicht festgelegt" auf 25,00 €', terms_change_text(f) == 'Kaution nicht festgelegt → 25,00 €', terms_change_text(f))
f.old_deposit_cents, f.new_deposit_cents = 2500, 0
check('Text: Kaution weggelassen -> "keine Kaution"', terms_change_text(f) == 'Kaution 25,00 € → keine Kaution', terms_change_text(f))
f.old_value_cents, f.new_value_cents = 10000, 15000
check('Text: Kaution und Wert zusammen', terms_change_text(f) == 'Kaution 25,00 € → keine Kaution, Wert 100,00 € → 150,00 €', terms_change_text(f))
with app.app_context():
    probe = RentalAgreement(agreed_value_cents=10000, agreed_deposit_cents=1000)
    check('clean_terms_change: Euro in Cent, Rest bleibt', clean_terms_change({'agreed_deposit': '12.5'}, probe) == ((10000, 1250), None), clean_terms_change({'agreed_deposit': '12.5'}, probe))
    check('clean_terms_change: 0 = keine Kaution ist erlaubt', clean_terms_change({'agreed_deposit': 0}, probe) == ((10000, 0), None))
    check('clean_terms_change: Kaution ueber Wert abgelehnt', clean_terms_change({'agreed_deposit': 200}, probe)[1] is not None)
with sqlite3.connect('instance/app.db') as conn:
    cols = {r_[1] for r_ in conn.execute('PRAGMA table_info(rental_changes)')}
check('Spalten kind, old/new_value_cents, old/new_deposit_cents sind in der Datenbank', {'kind', 'old_value_cents', 'new_value_cents', 'old_deposit_cents', 'new_deposit_cents'} <= cols, cols)
with app.app_context():
    old_style = RentalChange(agreement_id=ag1, proposed_by='user', new_start=day(90), new_end=day(91), status='declined')
    db.session.add(old_style)
    db.session.commit()
    check('Zeitraum-Aenderungen behalten kind "period" (auch Zeilen ohne Angabe)', old_style.kind == 'period', old_style.kind)
src = open('core/admin_agreements.py', encoding='utf-8').read()
check('Administration zeigt Wert/Kaution-Vorschlaege im Verlauf', "c.kind == 'terms'" in src and 'terms_change_text' in src)
for path, needle in (('../client/src/RentalComponents/ChangePanel.jsx', "kind === 'terms'"), ('../client/src/RentalComponents/TermsChangeDialog.jsx', 'Vorschlag von CrewKit'),
                     ('../client/src/RentalComponents/AcceptTermsDialog.jsx', 'Vorschlag von CrewKit'), ('../client/src/RentalComponents/TermsLine.jsx', 'Vorschlag von CrewKit'),
                     ('../client/src/RentalComponents/PolicyBox.jsx', 'Vorschlag von CrewKit')):
    check(f'Oberflaeche: {path.split("/")[-1]} enthaelt "{needle}"', os.path.exists(path) and needle in open(path, encoding='utf-8').read(), path)

ok = all(results)
print(f"\n{sum(results)}/{len(results)} OK" if ok else f"\n{sum(results)}/{len(results)} -- FEHLER")
sys.exit(0 if ok else 1)
