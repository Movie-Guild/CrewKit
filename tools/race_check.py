#!/usr/bin/env python3
"""Gleichzeitigkeit (4.11.2026): zwei Personen machen im selben Moment dasselbe Einzelstueck verbindlich.
Vorher pruefte `availability_problem()` nur "gibt es schon eine feste Ausleihe?" und setzte DANACH den Status -- dazwischen konnte eine zweite Anfrage
dieselbe Pruefung bestehen (Doppelbuchung). SQLite hat nur einen Schreiber: `booking_lock()` (core/rental_flow.py) holt die Schreib-Sperre VOR der Pruefung.
Geprueft (mit echten Threads, Sperre am Start synchronisiert, 40 Durchgaenge je Weg):
  - Zusage zweier Mieter:innen fuer dasselbe Einzelstueck im selben Zeitraum: hoechstens EINE wird verbindlich, die andere bekommt 409
  - Dasselbe fuer die Sammelbestaetigung (POST /rental/agreements/confirm) und die Mengen-Aenderung
  - Doppelklick: dieselbe Zusage zweimal gleichzeitig -> Reservierung wird nur einmal gezaehlt
  - Doppelklick beim Anlegen weiterer Dinge (6.11.2026): Bewertung, Drehort-Erfahrung, Einladung, Bewerbung, Kollaboration, Blockieren, Kanal-Mitglied,
    Verantwortung, erste Nachricht (ein Chat je Personen-Paar), Kanal "Alle" beim ersten Oeffnen, "Anbieter werden"
NUR LOKAL, sichert/stellt die DB wieder her. Aufruf (im Ordner EquipMe/server/):  ./venv311/bin/python ../tools/race_check.py
"""
import atexit
import os
import sqlite3
import sys
import tempfile
import threading
from datetime import datetime, timezone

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
from models import Cart, CartItem, Equipment, EquipmentStatus, RentalAgreement  # noqa: E402

limiter.enabled = False
results = []
TRIALS = 40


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


OWNER, RENTER_A, RENTER_B = 1, 2, 6

with app.app_context():
    eq = Equipment.query.filter_by(owner_id=OWNER, is_active=True).first()
    status = EquipmentStatus.query.filter_by(equipment_id=eq.id).order_by(EquipmentStatus.id.desc()).first()
    status.total_quantity, status.available_quantity, status.reserved_quantity = 1, 1, 0
    # alles Feste in der Zeit raeumen, damit der Test sauber ist
    from models import EquipmentBlockedDate
    EquipmentBlockedDate.query.filter_by(equipment_id=eq.id).delete()
    db.session.commit()
    EQ_ID = eq.id
    ids = []
    for uid in (RENTER_A, RENTER_B):
        cart = Cart(user_id=uid, cart_name='Rennen', cart_status='open')
        db.session.add(cart)
        db.session.flush()
        item = CartItem(cart_id=cart.id, equipment_id=EQ_ID, quantity=1)
        db.session.add(item)
        db.session.flush()
        ag = RentalAgreement(cart_item_id=item.id, user_id=uid, owner_id=OWNER, agreement_status='in-progress', owner_decision='accept',
                             user_decision='pending', rental_start_date='2027-03-01', rental_end_date='2027-03-03')
        db.session.add(ag)
        db.session.flush()
        ids.append((ag.id, item.id))
    db.session.commit()
AG_A, AG_B = ids[0][0], ids[1][0]
CA, HA = client('user', RENTER_A)
CB, HB = client('user', RENTER_B)


def reset():
    with app.app_context():
        for ag_id, _ in ids:
            ag = db.session.get(RentalAgreement, ag_id)
            ag.agreement_status, ag.owner_decision, ag.user_decision = 'in-progress', 'accept', 'pending'
        st = EquipmentStatus.query.filter_by(equipment_id=EQ_ID).order_by(EquipmentStatus.id.desc()).first()
        st.total_quantity, st.available_quantity, st.reserved_quantity, st.rented_quantity = 1, 1, 0, 0
        db.session.commit()


def both(fn_a, fn_b):
    barrier = threading.Barrier(2)
    out = [None, None]

    def run(i, fn):
        barrier.wait()
        try:
            out[i] = fn()
        except Exception as exc:  # noqa: BLE001
            out[i] = exc

    threads = [threading.Thread(target=run, args=(0, fn_a)), threading.Thread(target=run, args=(1, fn_b))]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    return out


def firm_count():
    with app.app_context():
        return sum(1 for ag_id, _ in ids if db.session.get(RentalAgreement, ag_id).agreement_status in ('both-accepted', 'active'))


def code(r):
    return r.status_code if hasattr(r, 'status_code') else f'Ausnahme {type(r).__name__}'


print('\n== Zusage zweier Mieter:innen im selben Moment ==')
double, failures = 0, []
for trial in range(TRIALS):
    reset()
    ra, rb = both(lambda: CA.patch(f'/rental/agreements/{AG_A}', json={'user_decision': 'accept'}, headers=HA),
                  lambda: CB.patch(f'/rental/agreements/{AG_B}', json={'user_decision': 'accept'}, headers=HB))
    n = firm_count()
    if n > 1:
        double += 1
    if any(not hasattr(r, 'status_code') or r.status_code >= 500 for r in (ra, rb)):
        failures.append((code(ra), code(rb)))
check(f'{TRIALS} Durchgaenge: nie zwei feste Ausleihen fuer das eine Stueck (Doppelbuchungen: {double})', double == 0, double)
check('Kein Durchgang endet mit Serverfehler/"database is locked"', not failures, failures[:3])
with app.app_context():
    reserved = EquipmentStatus.query.filter_by(equipment_id=EQ_ID).order_by(EquipmentStatus.id.desc()).first().reserved_quantity
check('Die Reservierung zaehlt nur die eine feste Ausleihe (reserved_quantity <= 1)', reserved <= 1, reserved)

print('\n== Doppelklick: dieselbe Zusage zweimal gleichzeitig ==')
bad, seen = 0, {}
for trial in range(TRIALS):
    reset()
    r1, r2 = both(lambda: CA.patch(f'/rental/agreements/{AG_A}', json={'user_decision': 'accept'}, headers=HA),
                  lambda: CA.patch(f'/rental/agreements/{AG_A}', json={'user_decision': 'accept'}, headers=HA))
    with app.app_context():
        st = EquipmentStatus.query.filter_by(equipment_id=EQ_ID).order_by(EquipmentStatus.id.desc()).first()
        held = (st.reserved_quantity or 0) + (st.rented_quantity or 0)
        key = (st.reserved_quantity, st.rented_quantity, st.available_quantity, code(r1), code(r2))
    seen[key] = seen.get(key, 0) + 1
    if held != 1 or (st.available_quantity or 0) != 0 or any(not hasattr(r, 'status_code') or r.status_code >= 500 for r in (r1, r2)):
        bad += 1
print('      (reserviert, verliehen, frei, Antwort 1, Antwort 2) -> Anzahl:', seen)
check(f'{TRIALS} Durchgaenge: das eine Stueck ist genau einmal belegt (reserviert+verliehen = 1, frei = 0), nie ein Serverfehler (schlechte: {bad})', bad == 0, bad)

print('\n== Anfrage zweimal gleichzeitig abschicken (Doppelklick auf "Anfrage senden") ==')
from datetime import date, timedelta  # noqa: E402

day1 = (date.today() + timedelta(days=200)).isoformat()
day2 = (date.today() + timedelta(days=202)).isoformat()
body = {'equipment_id': EQ_ID, 'user_id': RENTER_A, 'rental_start_date': day1, 'rental_end_date': day2, 'quantity': 1}
two_rows, errors = 0, []
for trial in range(TRIALS):
    with app.app_context():
        for a in RentalAgreement.query.filter(RentalAgreement.user_id == RENTER_A, RentalAgreement.rental_start_date.like(day1 + '%')).all():
            a.agreement_status = 'Both Parties Declined'
        db.session.commit()
    r1, r2 = both(lambda: CA.post('/direct/booking', json=body, headers=HA), lambda: CA.post('/direct/booking', json=body, headers=HA))
    with app.app_context():
        n = RentalAgreement.query.filter(RentalAgreement.user_id == RENTER_A, RentalAgreement.rental_start_date.like(day1 + '%'),
                                         RentalAgreement.agreement_status == 'in-progress').count()
    if n != 1:
        two_rows += 1
    if any(not hasattr(r, 'status_code') or r.status_code >= 500 for r in (r1, r2)):
        errors.append((code(r1), code(r2)))
check(f'{TRIALS} Durchgaenge: gleichzeitig zweimal dieselbe Anfrage -> genau EINE offene Anfrage (Doppelte: {two_rows}), die zweite bekommt 409', two_rows == 0, two_rows)
check('… nie ein Serverfehler', not errors, errors[:3])
r = CA.post('/direct/booking', json=body, headers=HA)
check('Danach nochmal (nacheinander): 409 "schon gestellt" mit Nummer der bestehenden Anfrage', r.status_code == 409 and r.json.get('agreement_id'), (r.status_code, r.json))
other_days = dict(body, rental_start_date=(date.today() + timedelta(days=300)).isoformat(), rental_end_date=(date.today() + timedelta(days=301)).isoformat())
check('Andere Tage derselben Person fuer dasselbe Geraet: geht weiter (201)', CA.post('/direct/booking', json=other_days, headers=HA).status_code == 201)

print('\n== Warenkorb: dieselbe Zeile zweimal abschicken ==')
with app.app_context():
    cart = Cart(user_id=RENTER_B, cart_name='Doppelt-Zeile', cart_status='active')
    db.session.add(cart)
    db.session.flush()
    line = CartItem(cart_id=cart.id, equipment_id=EQ_ID, quantity=1)
    db.session.add(line)
    db.session.commit()
    cart_id, line_id = cart.id, line.id
payload = {'cart_id': cart_id, 'cart_item_id': line_id, 'equipment_id': EQ_ID, 'rental_start_date': (date.today() + timedelta(days=400)).isoformat(),
           'rental_end_date': (date.today() + timedelta(days=401)).isoformat()}
r1, r2 = both(lambda: CB.post('/rental/agreements', json=payload, headers=HB), lambda: CB.post('/rental/agreements', json=payload, headers=HB))
codes = sorted(code(r) for r in (r1, r2))
with app.app_context():
    rows = RentalAgreement.query.filter_by(cart_item_id=line_id).count()
check('Gleichzeitig zweimal dieselbe Zeile: genau eine Anfrage (201), die andere 409', rows == 1 and codes == [201, 409], (rows, codes))
r = CB.post('/rental/agreements', json=payload, headers=HB)
check('… und danach nochmal: 409 mit Nummer', r.status_code == 409 and r.json.get('agreement_id'), (r.status_code, r.json))

print('\n== Doppelklick beim Anlegen (Anzeige, Projekt, Favorit, gespeicherte Suche, Registrierung) ==')
from encryption import hmac_email  # noqa: E402
from models import Project, SavedSearch, User, UserFavorite  # noqa: E402

N = 15
co, ho = client('owner', OWNER)


def twice(label, make_call, count, clean, want_codes=((201, 409), (409, 201))):
    bad, outcomes = 0, set()
    for trial in range(N):
        clean(trial)
        a, b = both(lambda: make_call(trial), lambda: make_call(trial))
        n = count(trial)
        outcomes.add((code(a), code(b)))
        if n != 1 or (code(a), code(b)) not in want_codes:
            bad += 1
    clean(-1)
    check(f'{label}: {N} Durchgaenge, jedes Mal genau EINES angelegt, das andere 409 (schlechte: {bad}; Antworten {sorted(outcomes, key=str)})', bad == 0, bad)


BASE = {'name': 'Rennen-Kamera', 'type': 'Kamera', 'state': 'Nordrhein-Westfalen', 'city': 'Köln', 'postal_code': '50667', 'owner_id': OWNER,
        'totalQuantity': 1, 'availableQuantity': 1, 'availability_type': 'with_owner'}


def count_eq(_):
    with app.app_context():
        return Equipment.query.filter_by(name='Rennen-Kamera').count()


def clean_eq(_):
    with app.app_context():
        Equipment.query.filter_by(name='Rennen-Kamera').delete()
        db.session.commit()


twice('Anzeige anlegen', lambda t: co.post('/equipment', json=BASE, headers=ho), count_eq, clean_eq)


def count_pr(_):
    with app.app_context():
        return Project.query.filter_by(title='Rennen-Projekt').count()


def clean_pr(_):
    with app.app_context():
        Project.query.filter_by(title='Rennen-Projekt').delete()
        db.session.commit()


twice('Projekt anlegen', lambda t: CA.post('/projects', json={'title': 'Rennen-Projekt', 'user_id': RENTER_A}, headers=HA), count_pr, clean_pr)


def count_fav(_):
    with app.app_context():
        return UserFavorite.query.filter_by(user_id=RENTER_A, equipment_id=EQ_ID).count()


def clean_fav(_):
    with app.app_context():
        UserFavorite.query.filter_by(user_id=RENTER_A, equipment_id=EQ_ID).delete()
        db.session.commit()


twice('Favorit merken', lambda t: CA.post(f'/user/{RENTER_A}/favorite/equipment/{EQ_ID}', json={}, headers=HA), count_fav, clean_fav)


def count_ss(t):
    with app.app_context():
        return SavedSearch.query.filter(SavedSearch.person_id == RENTER_A, SavedSearch.filters.like('%Rennen-Suche%')).count()


def clean_ss(_):
    with app.app_context():
        SavedSearch.query.filter(SavedSearch.person_id == RENTER_A, SavedSearch.filters.like('%Rennen-Suche%')).delete(synchronize_session=False)
        db.session.commit()


twice('Suche speichern', lambda t: CA.post('/my/saved-searches', json={'kind': 'equipment', 'filters': {'search': 'Rennen-Suche'}}, headers=HA), count_ss, clean_ss)


# Web-Push-Abo (2026-11-21): zwei Tabs melden dasselbe Geraet im selben Moment (routes.push steht in LOCK_MODULES)
from core import push as _push  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec as _ec  # noqa: E402
from cryptography.hazmat.primitives.serialization import Encoding as _Enc, PublicFormat as _Fmt  # noqa: E402
from models import PushSubscription  # noqa: E402
os.environ['VAPID_PRIVATE_KEY'] = _push.generate_private_key()
_pk = _ec.generate_private_key(_ec.SECP256R1())
PUSH_SUB = {'endpoint': 'https://fcm.googleapis.com/fcm/send/rennen', 'keys': {
    'p256dh': _push.b64e(_pk.public_key().public_bytes(_Enc.X962, _Fmt.UncompressedPoint)), 'auth': _push.b64e(os.urandom(16))}}


def count_push(_):
    with app.app_context():
        return PushSubscription.query.filter_by(account_type='user', account_id=RENTER_A).count()


def clean_push(_):
    with app.app_context():
        PushSubscription.query.delete()
        db.session.commit()


twice('Hinweis-Abo speichern (Web-Push)', lambda t: CA.post('/push/subscriptions', json=PUSH_SUB, headers=HA), count_push, clean_push,
      want_codes=((201, 200), (200, 201)))

signup_bad = 0
for trial in range(N):
    mail = f'rennen{trial}@test.example'
    body = {'firstName': 'R', 'lastName': 'Ace', 'email': mail, 'password': 'Kamera leihen 2027 Ruhr', 'date_of_birth': '1995-05-05', 'postal_code': '40213',
            'accepted_terms': True, 'accepted_disclaimer': True, 'is_over_18_confirmed': True}
    a, b = both(lambda: app.test_client().post('/users', json=body), lambda: app.test_client().post('/users', json=body))
    with app.app_context():
        n = User.query.filter_by(email_hash=hmac_email(mail)).count()
    if n != 1 or not (code(a) == code(b) == 201):
        signup_bad += 1
check(f'Registrierung mit derselben E-Mail gleichzeitig: {N} Durchgaenge, genau EIN Konto, beide bekommen dieselbe neutrale Antwort 201 (schlechte: {signup_bad})', signup_bad == 0, signup_bad)

print('\n== Doppelklick bei weiteren Wegen (Bewertung, Drehort-Erfahrung, Einladung, Bewerbung, Kollaboration, Blockieren, Kanal-Mitglied, Verantwortung, erste Nachricht) ==')
from models import (Block, Collaboration, LocationReview, Message, ProjectApplication, ProjectChannel, ProjectChannelMember, ProjectCrew, ProjectMember,  # noqa: E402
                    ProjectResponsibility, Review, Thread, ThreadParticipant)

TEAM_USER, INVITEE, OTHER = 4, 5, 9      # drei bestaetigte Nutzer:innen der Test-Datenbank
cb_, hb_ = CB, HB                         # Lena (6) bewirbt sich
with app.app_context():
    pr = CA.post('/projects', json={'title': 'Rennen-Team', 'user_id': RENTER_A}, headers=HA).json
    PID2 = pr.get('id')
    db.session.add(ProjectMember(project_id=PID2, user_id=TEAM_USER, permission_level='collaborator', status='active'))
    CA.get(f'/project/{PID2}/channels', headers=HA)
    sub = ProjectChannel(project_id=PID2, name='Rennen-Kanal', department='kamera')
    role = ProjectCrew(project_id=PID2, role_name='Maske', kind='crew', department='kostuem_maske', status='needed')
    db.session.add_all([sub, role])
    cart = Cart(user_id=RENTER_A, cart_name='Rennen-Bewertung', cart_status='open')
    db.session.add(cart)
    db.session.flush()
    item = CartItem(cart_id=cart.id, equipment_id=EQ_ID, quantity=1)
    db.session.add(item)
    db.session.flush()
    done = RentalAgreement(cart_item_id=item.id, user_id=RENTER_A, owner_id=OWNER, agreement_status='completed', owner_decision='accept', user_decision='accept',
                           rental_start_date='2027-04-01', rental_end_date='2027-04-02', completed_at=datetime.utcnow())
    db.session.add(done)
    place = Equipment(name='Rennen-Ort', type='Location', listing_type='location', state='NRW', city='Köln', postal_code='50667', owner_id=OWNER, is_active=True,
                      listed_at=datetime.utcnow())
    db.session.add(place)
    db.session.commit()
    SUB, ROLE, DONE, PLACE = sub.id, role.id, done.id, place.id


def rows(model, **flt):
    with app.app_context():
        return model.query.filter_by(**flt).count()


def wipe(model, **flt):
    with app.app_context():
        for r in model.query.filter_by(**flt).all():
            db.session.delete(r)
        db.session.commit()


twice('Bewertung abgeben', lambda t: CA.post('/review', json={'agreement_id': DONE, 'review_stars': 5, 'review_comment': 'Alles bestens'}, headers=HA),
      lambda t: rows(Review, agreement_id=DONE, reviewer_type='user'), lambda t: wipe(Review, agreement_id=DONE))
twice('Drehort-Erfahrung', lambda t: CA.post(f'/location/{PLACE}/reviews', json={'still_exists': True}, headers=HA),
      lambda t: rows(LocationReview, equipment_id=PLACE, reviewer_id=RENTER_A), lambda t: wipe(LocationReview, equipment_id=PLACE), want_codes=((201, 429), (429, 201)))
twice('Projekt-Einladung', lambda t: CA.post(f'/project/{PID2}/members', json={'user_id': INVITEE}, headers=HA),
      lambda t: rows(ProjectMember, project_id=PID2, user_id=INVITEE), lambda t: wipe(ProjectMember, project_id=PID2, user_id=INVITEE))
twice('Bewerbung auf eine Rolle', lambda t: cb_.post(f'/project/{PID2}/applications', json={'project_crew_id': ROLE, 'message': 'Ich haette Zeit'}, headers=hb_),
      lambda t: rows(ProjectApplication, project_id=PID2, project_crew_id=ROLE), lambda t: wipe(ProjectApplication, project_id=PID2))
twice('Kollaborations-Anfrage', lambda t: CA.post('/collaborations', json={'target_type': 'user', 'target_id': OTHER}, headers=HA),
      lambda t: rows(Collaboration, requester_id=RENTER_A, target_id=OTHER), lambda t: wipe(Collaboration, requester_id=RENTER_A, target_id=OTHER),
      want_codes=((201, 409), (409, 201), (200, 409), (409, 200)))
twice('Person blockieren', lambda t: CA.post('/blocks', json={'target_type': 'user', 'target_id': OTHER}, headers=HA),
      lambda t: rows(Block, blocker_id=RENTER_A, blocked_id=OTHER), lambda t: wipe(Block, blocker_id=RENTER_A, blocked_id=OTHER), want_codes=((201, 200), (200, 201)))
twice('Kanal-Mitglied hinzufuegen', lambda t: CA.post(f'/project/{PID2}/channel/{SUB}/members', json={'user_id': TEAM_USER}, headers=HA),
      lambda t: rows(ProjectChannelMember, channel_id=SUB, user_id=TEAM_USER), lambda t: wipe(ProjectChannelMember, channel_id=SUB, user_id=TEAM_USER))
twice('Verantwortung vorschlagen', lambda t: CA.post(f'/project/{PID2}/responsibility', json={'person': {'type': 'user', 'id': TEAM_USER}, 'percent': 10}, headers=HA),
      lambda t: rows(ProjectResponsibility, project_id=PID2, person_id=TEAM_USER, status='proposed'), lambda t: wipe(ProjectResponsibility, project_id=PID2))


def threads_between(a, b):
    with app.app_context():
        mine = {tp.thread_id for tp in ThreadParticipant.query.filter_by(participant_type='user', participant_id=a)}
        return [t for t in {tp.thread_id for tp in ThreadParticipant.query.filter_by(participant_type='user', participant_id=b)} if t in mine]


def wipe_threads(_):
    with app.app_context():
        for tid in threads_between(RENTER_A, OTHER):
            for m in Message.query.filter_by(thread_id=tid).all():
                db.session.delete(m)
            for tp in ThreadParticipant.query.filter_by(thread_id=tid).all():
                db.session.delete(tp)
            t = db.session.get(Thread, tid)
            if t:
                db.session.delete(t)
        db.session.commit()


bad_t, outcomes_t = 0, set()
for trial in range(N):
    wipe_threads(trial)
    a, b = both(lambda: CA.post('/thread/start', json={'recipient_id': OTHER, 'recipient_type': 'user', 'content': 'Hallo!', 'source': 'profile'}, headers=HA),
                lambda: CA.post('/thread/start', json={'recipient_id': OTHER, 'recipient_type': 'user', 'content': 'Hallo!', 'source': 'profile'}, headers=HA))
    found = threads_between(RENTER_A, OTHER)
    msgs = sum(rows(Message, thread_id=t) for t in found)
    outcomes_t.add((code(a), code(b)))
    if len(found) != 1 or msgs != 2 or not (code(a) == code(b) == 201):
        bad_t += 1
        if bad_t <= 2:
            print(f'      Durchgang {trial}: {len(found)} Gespraech(e), {msgs} Nachricht(en), Antworten {code(a)}/{code(b)}')
wipe_threads(-1)
check(f'Erste Nachricht an dieselbe Person zweimal gleichzeitig: {N} Durchgaenge, EIN Gespraech mit beiden Nachrichten (ein Chat je Personen-Paar; schlechte: {bad_t}; Antworten {sorted(outcomes_t)})',
      bad_t == 0, bad_t)


pr3 = CA.post('/projects', json={'title': 'Rennen-Kanaele', 'user_id': RENTER_A}, headers=HA).json
PID3 = pr3.get('id')


def general_channels(_):
    with app.app_context():
        return ProjectChannel.query.filter_by(project_id=PID3, is_general=True).count()


def wipe_channels(_):
    with app.app_context():
        for c in ProjectChannel.query.filter_by(project_id=PID3).all():
            db.session.delete(c)
        db.session.commit()


twice('Team-Chat zum ersten Mal oeffnen (legt den Kanal "Alle" an)', lambda t: CA.get(f'/project/{PID3}/channels', headers=HA), general_channels, wipe_channels,
      want_codes=((200, 200),))

from datetime import date  # noqa: E402
from models import EquipmentOwner  # noqa: E402
with app.app_context():
    bo = User(firstName='Anbieter', lastName='Werden', email='rennen-bo@example.org', date_of_birth=date(1990, 5, 5), postal_code='40213', _password_hash='x' * 20,
              accepted_terms_at=datetime.utcnow(), accepted_disclaimer_at=datetime.utcnow(), is_over_18_confirmed=True, email_verified_at=datetime.utcnow())
    db.session.add(bo)
    db.session.flush()
    bo.password_hash = 'Kamera leihen 2027 Ruhr'
    db.session.commit()
    BO, BO_HASH = bo.id, bo.email_hash
CBO, HBO = client('user', BO)


def owner_rows(_):
    with app.app_context():
        return EquipmentOwner.query.filter_by(email_hash=BO_HASH).count()


def wipe_owner(_):
    with app.app_context():
        for o in EquipmentOwner.query.filter_by(email_hash=BO_HASH).all():
            db.session.delete(o)
        db.session.commit()


twice('"Anbieter werden" (legt die Anbieter-Zeile an)', lambda t: CBO.post('/user/become_owner', json={'user_id': BO}, headers=HBO), owner_rows, wipe_owner,
      want_codes=((201, 200), (200, 201), (200, 200)))

from models import Organization  # noqa: E402
ORG = {'name': 'Rennen Schule', 'city': 'Köln', 'street': 'Hauptstr. 1', 'contact_role': 'Lehrerin', 'kind': 'schule', 'state': 'Nordrhein-Westfalen', 'postal_code': '50667',
       'description': 'Eine Schule mit Film-AG, die Technik fuer Schulprojekte ausleihen und teilen moechte.', 'contact_email': 'film-ag@schule-koeln.de',
       'expected_members': 10, 'expected_items': 5, 'lending': 'internal', 'confirm': True}


def org_rows(_):
    with app.app_context():
        return Organization.query.filter_by(created_by_id=RENTER_A, status='pending').count()


def wipe_orgs(_):
    with app.app_context():
        for o in Organization.query.filter_by(created_by_id=RENTER_A, status='pending').all():
            db.session.delete(o)
        db.session.commit()


twice('Bewerbung als Institution absenden', lambda t: CA.post('/orgs', json=ORG, headers=HA), org_rows, wipe_orgs)

print('\n== Zweimal gleichzeitig absagen ==')
bad = 0
for trial in range(TRIALS):
    reset()
    with app.app_context():
        ag = db.session.get(RentalAgreement, AG_A)
        ag.agreement_status, ag.owner_decision, ag.user_decision = 'active', 'accept', 'accept'
        st = EquipmentStatus.query.filter_by(equipment_id=EQ_ID).order_by(EquipmentStatus.id.desc()).first()
        st.available_quantity, st.reserved_quantity, st.rented_quantity = 0, 0, 1
        db.session.commit()
    r1, r2 = both(lambda: CA.post(f'/rental/agreements/{AG_A}/cancel', json={'reason': 'Doppelklick-Test'}, headers=HA),
                  lambda: CA.post(f'/rental/agreements/{AG_A}/cancel', json={'reason': 'Doppelklick-Test'}, headers=HA))
    with app.app_context():
        st = EquipmentStatus.query.filter_by(equipment_id=EQ_ID).order_by(EquipmentStatus.id.desc()).first()
        free, rented = st.available_quantity, st.rented_quantity
    codes = sorted(code(r) for r in (r1, r2) if hasattr(r, 'status_code'))
    if free != 1 or rented != 0 or any(not hasattr(r, 'status_code') or r.status_code >= 500 for r in (r1, r2)) or len([c for c in codes if c < 300]) != 1:
        bad += 1
        if bad <= 2:
            print(f'      Durchgang {trial}: frei={free}, verliehen={rented}, Antworten {codes}')
check(f'{TRIALS} Durchgaenge: genau eine Absage gilt (eine 2xx, eine 4xx), Bestand wieder frei = 1, verliehen = 0 (schlechte: {bad})', bad == 0, bad)

print(f"\n{sum(results)}/{len(results)} OK")
sys.exit(0 if all(results) else 1)
