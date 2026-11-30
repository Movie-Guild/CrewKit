#!/usr/bin/env python3
"""Lokale "Testwelt" fuer den Verleih-Kern (2026-10-05): mehr Konten, Anzeigen, Drehorte,
Projekte und Ausleihen in JEDEM Zustand -- damit man im Browser alle Wege durchklicken kann.

Alles laeuft ueber die echten Schnittstellen (wie die Oberflaeche), damit auch Glocken,
Nachrichten und Bestand entstehen wie im echten Betrieb. Nur Ausleihen "in der
Vergangenheit" (abgeschlossen, Rueckgabe ueberfaellig) werden danach direkt in der
Datenbank zurueckdatiert -- in der Vergangenheit anfragen geht ueber die Oberflaeche nicht.

Konten (Passwort ueberall nur-lokal-123, E-Mail bestaetigt):
  jonas@test.example   Kameramann, verleiht Kamera-Set + Licht (Nutzer + Anbieter-Konto)
  mia@test.example     Tonfrau, verleiht Ton + einen Drehort (Hinterhof) (Nutzer + Anbieter-Konto)
  paul@test.example    Student, leiht nur aus, Projekt "Nachtschicht"
  sara@test.example    Regisseurin, Projekt "Stadtrand" mit Team, eigenem + fremdem Equipment
  tim@test.example     verleiht ein Studio, hat einen offenen Schadensfall
Bestehende Konten werden mitbenutzt: anna@test.example (Nutzer + Anbieter-Konto 4), max@test.example (Anbieter).

NUR LOKAL (bricht ab bei Produktions-Anzeichen). Einmal ausfuehren; ein zweiter Lauf
bricht ab, wenn die Testwelt schon existiert.
Aufruf (im Ordner server/):  ./venv/bin/python seed_rental_world.py
"""
import os
import sys
from datetime import date, datetime, timedelta, timezone

if os.getenv('USE_HTTPS', '').strip().lower() in ('true', '1', 'yes', 'on') or os.path.exists('/opt/crewkit'):
    sys.exit("Abbruch: sieht nach Produktion aus -- dieses Skript ist nur fuer die lokale Entwicklung.")

from app import app  # noqa: E402
from config import db, limiter  # noqa: E402
from encryption import hmac_email  # noqa: E402
from flask_jwt_extended import create_access_token, get_csrf_token  # noqa: E402
from models import EquipmentOwner, RentalAgreement, User  # noqa: E402
import core.rental_flow as flow  # noqa: E402

if app.config.get('JWT_COOKIE_SECURE'):
    sys.exit("Abbruch: HTTPS-Modus aktiv -- sieht nach Produktion aus.")

limiter.enabled = False
flow.send_email = lambda *a, **k: None   # lokal keine Mails verschicken
PASSWORD = 'nur-lokal-123'


def day(n):
    return (date.today() + timedelta(days=n)).isoformat()


def iso(n):
    return day(n) + 'T00:00:00.000Z'


class As:
    """Eine eingeloggte Person (wie im Browser, nur ohne Browser)."""
    def __init__(self, kind, pid):
        self.kind, self.pid = kind, pid
        self.c = app.test_client()
        with app.app_context():
            tok = create_access_token(identity={'id': pid, 'role': kind, 'is_super_admin': False},
                                      additional_claims={'session_start': datetime.now(timezone.utc).timestamp()})
            self.h = {'X-CSRF-TOKEN': get_csrf_token(tok)}
        self.c.set_cookie('access_token_cookie', tok)

    def call(self, method, path, body=None, ok=(200, 201, 202, 204)):
        r = getattr(self.c, method)(path, json=body or {}, headers=self.h)
        if r.status_code not in ok:
            raise RuntimeError(f'{method.upper()} {path} -> {r.status_code}: {r.get_data(as_text=True)[:300]}')
        return r.json if r.data else None

    def post(self, path, body=None, **kw):
        return self.call('post', path, body, **kw)

    def patch(self, path, body=None, **kw):
        return self.call('patch', path, body, **kw)


PEOPLE = [
    dict(email='jonas@test.example', firstName='Jonas', lastName='Krüger', profession='Kameramann', city='Köln',
         state='Nordrhein-Westfalen', postal_code='50667', address='Domkloster 4',
         bio='Ich drehe Kurzfilme und Musikvideos und verleihe mein Kamera-Set gern an Studis.', owner=True),
    dict(email='mia@test.example', firstName='Mia', lastName='Yilmaz', profession='Tonmeisterin', city='Düsseldorf',
         state='Nordrhein-Westfalen', postal_code='40213', address='Königsallee 10',
         bio='Ton, Angel, Funkstrecken. Und ein ruhiger Hinterhof als Drehort.', owner=True),
    dict(email='paul@test.example', firstName='Paul', lastName='Wolf', profession='Filmstudent', city='Bochum',
         state='Nordrhein-Westfalen', postal_code='44787', address='Kortumstraße 1',
         bio='Erstes Semester, erster Kurzfilm. Leihe mir fast alles.', owner=False),
    dict(email='sara@test.example', firstName='Sara', lastName='Hoffmann', profession='Regisseurin', city='Essen',
         state='Nordrhein-Westfalen', postal_code='45127', address='Kettwiger Straße 2',
         bio='Regie und Produktion bei kleinen, ehrlichen Filmen.', owner=True),
    dict(email='tim@test.example', firstName='Tim', lastName='Becker', profession='Fotograf', city='Dortmund',
         state='Nordrhein-Westfalen', postal_code='44135', address='Westenhellweg 5',
         bio='Ich vermiete mein kleines Fotostudio für Drehs.', owner=True),
]


def ensure_person(p):
    """Nutzerkonto (+ verknuepftes Anbieter-Konto) anlegen -- wie Registrierung + 'Anzeige aufgeben'."""
    user = User.query.filter_by(email_hash=hmac_email(p['email'])).first()
    if not user:
        user = User(firstName=p['firstName'], lastName=p['lastName'], email=p['email'], profession=p['profession'],
                    city=p['city'], state=p['state'], postal_code=p['postal_code'], address=p['address'],
                    country='Deutschland', bio=p['bio'], phone='+49 170 0000000', location_public=True)
        user.password_hash = PASSWORD
        user.email_verified_at = datetime.utcnow()
        db.session.add(user)
        db.session.flush()
    owner = None
    if p['owner']:
        owner = EquipmentOwner.query.filter_by(email_hash=hmac_email(p['email'])).first()
        if not owner:
            owner = EquipmentOwner(firstName=user.firstName, lastName=user.lastName, email=p['email'],
                                   country='Deutschland', state=p['state'], city=p['city'], address=p['address'],
                                   postal_code=p['postal_code'], profession=p['profession'], bio=p['bio'],
                                   phone='+49 170 0000000', _password_hash=user._password_hash,
                                   location_public=True)
            owner.email_verified_at = datetime.utcnow()
            db.session.add(owner)
            db.session.flush()
    db.session.commit()
    return user.id, (owner.id if owner else None)


def listing(person, owner_id, name, *, kind='equipment', category='Kamera', daily_eur=0, qty=1,
            value=800, desc='', make='', model='', city='Köln', postal='50667'):
    body = {'name': name, 'type': category, 'make': make or 'CrewKit', 'model': model or '-',
            'description': desc or f'{name} – gepflegt, mit Koffer. Bitte vorsichtig behandeln.',
            'state': 'Nordrhein-Westfalen', 'city': city, 'postal_code': postal, 'address': 'Teststraße 1',
            'owner_id': owner_id, 'listing_type': kind, 'totalQuantity': qty, 'availableQuantity': qty,
            'purchase_price': value, 'purchase_year': 2021, 'condition_grade': 'good'}
    eid = person.post('/equipment', body)['equipment']['id']
    # /equipment/price erwartet EURO und rechnet selbst in Cent um
    person.post('/equipment/price', {'equipment_id': eid, 'hourly_rate': 0, 'daily_rate': daily_eur,
                                     'weekly_rate': daily_eur * 5, 'promo_rate': 0})
    return eid


def request(renter, uid, eid, a, b, **extra):
    return renter.post('/direct/booking', {'equipment_id': eid, 'user_id': uid, 'rental_start_date': iso(a),
                                           'rental_end_date': iso(b), 'quantity': 1,
                                           'delivery': False, 'delivery_address': 'Abholung', **extra})['id']


def backdate(agreement_id, start_offset, end_offset):
    a = RentalAgreement.query.get(agreement_id)
    a.rental_start_date, a.rental_end_date = iso(start_offset), iso(end_offset)
    db.session.commit()


with app.app_context():
    if User.query.filter_by(email_hash=hmac_email('jonas@test.example')).first():
        sys.exit('Die Testwelt existiert schon (jonas@test.example gefunden). Zum Neu-Anlegen erst die DB zuruecksetzen.')

    ids = {p['email'].split('@')[0]: ensure_person(p) for p in PEOPLE}
    anna_u = User.query.filter_by(email_hash=hmac_email('anna@test.example')).first()
    max_o = EquipmentOwner.query.filter_by(email_hash=hmac_email('max@test.example')).first()
    if not anna_u or not max_o:
        sys.exit('anna@test.example / max@test.example fehlen -- erst seed_complete_profiles.py ausfuehren.')
    anna_owner = EquipmentOwner.query.filter_by(email_hash=anna_u.email_hash).first()

    jonas, mia, paul, sara, tim = (As('user', ids[n][0]) for n in ('jonas', 'mia', 'paul', 'sara', 'tim'))
    J, M, P, S, T = (ids[n][0] for n in ('jonas', 'mia', 'paul', 'sara', 'tim'))
    JO, MO, SO, TO = ids['jonas'][1], ids['mia'][1], ids['sara'][1], ids['tim'][1]
    anna = As('user', anna_u.id)
    max_ = As('owner', max_o.id)

    print('Anzeigen ...')
    j_cam = listing(jonas, JO, 'Sony FX3 Kamera-Set', category='Kamera', daily_eur=35, value=4200,
                    make='Sony', model='FX3', desc='FX3 mit 3 Akkus, 2 CFexpress-Karten, Käfig und Top-Handle.')
    j_light = listing(jonas, JO, 'Aputure 300d Licht (2 Stück)', category='Licht', daily_eur=20, qty=2,
                      value=1400, make='Aputure', model='300d II')
    j_tripod = listing(jonas, JO, 'Sachtler Stativ', category='Stativ', daily_eur=0, value=600,
                       make='Sachtler', model='Flowtech 75', desc='Kostenlos für Studi-Projekte.')
    m_audio = listing(mia, MO, 'Tonangel + Rode NTG5', category='Ton', daily_eur=15, value=900,
                      make='Rode', model='NTG5', city='Düsseldorf', postal='40213')
    m_yard = listing(mia, MO, 'Ruhiger Hinterhof mit Efeu', kind='location', category='Hinterhof', daily_eur=0,
                     value=0, city='Düsseldorf', postal='40213',
                     desc='Innenhof, kaum Straßenlärm, Strom vorhanden. Bitte nur bis 22 Uhr.')
    s_slider = listing(sara, SO, 'Edelkrone Slider', category='Grip', daily_eur=10, value=500,
                       make='Edelkrone', model='SliderPLUS', city='Essen', postal='45127')
    t_studio = listing(tim, TO, 'Fotostudio mit Hohlkehle', kind='studio', category='Studio', daily_eur=60,
                       value=0, city='Dortmund', postal='44135',
                       desc='40 m², weiße Hohlkehle, Blitzanlage, Umkleide.')
    t_gimbal = listing(tim, TO, 'DJI RS3 Gimbal', category='Gimbal', daily_eur=15, value=550,
                       make='DJI', model='RS3', city='Dortmund', postal='44135')
    jonas.post(f'/equipment/{j_cam}/blocked-dates', {'start_date': day(45), 'end_date': day(48), 'reason': 'Eigener Dreh'})

    print('Ausleihen in allen Zuständen ...')
    # 1) Neue Anfrage, wartet auf Jonas (Zahl am Reiter bei Jonas)
    request(paul, P, j_cam, 6, 8)
    # 2) Jonas hat angenommen, Paul muss bestaetigen (Zahl am Reiter bei Paul)
    a2 = request(paul, P, j_light, 6, 8)
    jonas.patch(f'/rental/agreements/{a2}', {'owner_decision': 'accept'})
    # 3) Bestaetigt, startet bald (laufend in der Uebersicht)
    a3 = request(sara, S, m_audio, 3, 5)
    mia.patch(f'/rental/agreements/{a3}', {'owner_decision': 'accept'})
    sara.patch(f'/rental/agreements/{a3}', {'user_decision': 'accept'})
    sara.post(f'/rental/agreements/{a3}/messages', {'content': 'Kann ich die Angel Freitag ab 17 Uhr abholen?'})
    mia.post(f'/rental/agreements/{a3}/messages', {'content': 'Ja, klingel einfach bei Yilmaz.'})
    # 4) Laufend, Rueckgabe faellig (Ende gestern) -- beide sehen "Rueckgabe bestaetigen"
    a4 = request(paul, P, t_gimbal, 2, 3)
    tim.patch(f'/rental/agreements/{a4}', {'owner_decision': 'accept'})
    paul.patch(f'/rental/agreements/{a4}', {'user_decision': 'accept'})
    backdate(a4, -4, -1)
    # 5) Laufend, Paul hat Rueckgabe schon bestaetigt -> Jonas ist dran
    a5 = request(paul, P, j_tripod, 1, 2)
    jonas.patch(f'/rental/agreements/{a5}', {'owner_decision': 'accept'})
    paul.patch(f'/rental/agreements/{a5}', {'user_decision': 'accept'})
    backdate(a5, -3, -1)
    paul.patch(f'/rental/agreements/{a5}/confirm-return')
    # 6) Abgeschlossen (mit Kommentar) -- vergangene Ausleihe
    a6 = request(anna, anna_u.id, j_tripod, 9, 10)
    jonas.patch(f'/rental/agreements/{a6}', {'owner_decision': 'accept'})
    anna.patch(f'/rental/agreements/{a6}', {'user_decision': 'accept'})
    backdate(a6, -20, -18)
    anna.patch(f'/rental/agreements/{a6}/confirm-return')
    jonas.patch(f'/rental/agreements/{a6}/confirm-return')
    # 7) Abgelehnt durch Anbieter
    a7 = request(paul, P, t_studio, 12, 12)
    tim.patch(f'/rental/agreements/{a7}', {'owner_decision': 'decline'})
    # 8) Von der Mieterin zurueckgezogen
    a8 = request(sara, S, j_cam, 20, 21)
    sara.patch(f'/rental/agreements/{a8}', {'user_decision': 'decline'})
    # 9) Laufend mit offenem Schadensfall (Tim wartet auf Klaerung)
    a9 = request(mia, M, t_studio, 1, 1)
    tim.patch(f'/rental/agreements/{a9}', {'owner_decision': 'accept'})
    mia.patch(f'/rental/agreements/{a9}', {'user_decision': 'accept'})
    backdate(a9, -2, -2)
    tim.post(f'/rental/agreements/{a9}/handover', {})   # Schaden melden geht erst nach der Uebergabe (F48)
    tim.post('/damage-claims', {'agreement_id': a9, 'description': 'Hohlkehle hat einen Schuhabdruck, Reinigung nötig.',
                                'amount_claimed_cents': 3000})
    # 10) Drehort angefragt, wartet auf Mia
    request(paul, P, m_yard, 15, 15)
    # 11) Max (reines Anbieter-Konto) bekommt eine Anfrage fuer eine bestehende Anzeige, falls vorhanden
    from models import Equipment
    max_eq = Equipment.query.filter_by(owner_id=max_o.id, is_active=True).filter(Equipment.intent != 'request').first()
    if max_eq:
        try:
            request(jonas, J, max_eq.id, 25, 26)
        except RuntimeError as e:
            print('  (Max-Anfrage übersprungen:', e, ')')
    # 12) Anfrage-Korb mit zwei Positionen (Jonas fragt bei Tim und Mia)
    cart = jonas.post('/carts', {'cart_name': 'Musikvideo „Neon“', 'cart_status': 'active', 'user_id': J})
    for eid in (t_gimbal, m_audio):
        item = jonas.post(f"/cart/{cart['id']}", {'equipment_id': eid, 'quantity': 1, 'rental_rate': 'daily', 'rental_length': 2})
        jonas.post('/rental/agreements', {'cart_id': cart['id'], 'cart_item_id': item['id'], 'equipment_id': eid,
                                          'rental_start_date': iso(30), 'rental_end_date': iso(31), 'user_id': J})

    print('Nachrichten ...')
    paul.post('/thread/start', {'recipient_id': JO, 'recipient_type': 'owner', 'source': 'equipment', 'equipment_id': j_cam,
                                'content': 'Hi Jonas, ist bei der FX3 auch ein ND-Filter dabei?'})
    sara.post('/thread/start', {'recipient_id': M, 'recipient_type': 'user', 'source': 'profile',
                                'content': 'Hallo Mia, hättest du im November Zeit für Ton bei „Stadtrand“?'})

    print('Projekte ...')
    p1 = sara.post('/projects', {'title': 'Stadtrand', 'user_id': S, 'tagline': 'Ein Kurzfilm über das Ankommen',
                                 'description': 'Zwei Drehtage am Stadtrand von Essen, kleines Team, viel Herz.',
                                 'genre': 'Kurzfilm', 'creator_role': 'Regie', 'status': 'planning',
                                 'privacy': 'public', 'tags': 'kurzfilm, essen, drama'})['id']
    d1 = sara.post(f'/project/{p1}/dates', {'date': day(20), 'label': 'Drehtag 1 – Außen', 'start_time': '08:00', 'end_time': '18:00'})['id']
    d2 = sara.post(f'/project/{p1}/dates', {'date': day(21), 'label': 'Drehtag 2 – Innen', 'start_time': '10:00', 'end_time': '20:00'})['id']
    sara.post(f'/project/{p1}/locations', {'name': 'Brachfläche Zeche', 'city': 'Essen', 'postal_code': '45141',
                                           'notes': 'Genehmigung liegt vor'})
    # Team: Jonas als Kamera (eingeladen + angenommen), Mia eingeladen (offen)
    sara.post(f'/project/{p1}/members', {'user_id': J, 'role_display': 'Kamera', 'permission_level': 'collaborator', 'department': 'kamera'})
    jonas.post(f'/project/{p1}/invitation', {'action': 'accept'})
    sara.post(f'/project/{p1}/members', {'user_id': M, 'role_display': 'Ton', 'permission_level': 'collaborator', 'department': 'ton'})
    # Bedarfe: eigenes Equipment (gesichert + geblockt), fremdes angefragt, fremdes gesichert, offene Suche
    own = sara.post(f'/project/{p1}/equipment', {'equipment_id': s_slider, 'category': 'Grip', 'for_dates': str(d1)})['id']
    sara.post(f'/project/{p1}/equipment/{own}/request', {})
    cam_need = sara.post(f'/project/{p1}/equipment', {'equipment_id': j_cam, 'category': 'Kamera', 'for_dates': f'{d1},{d2}'})['id']
    sara.post(f'/project/{p1}/equipment/{cam_need}/request', {})          # wartet auf Jonas
    yard_need = sara.post(f'/project/{p1}/equipment', {'equipment_id': m_yard, 'category': 'Drehort', 'for_dates': str(d2)})['id']
    res = sara.post(f'/project/{p1}/equipment/{yard_need}/request', {})
    mia.patch(f"/rental/agreements/{res['agreement_id']}", {'owner_decision': 'accept'})
    sara.patch(f"/rental/agreements/{res['agreement_id']}", {'user_decision': 'accept'})   # -> gesichert
    sara.post(f'/project/{p1}/equipment', {'category': 'Licht', 'description': 'Zwei weiche Flächenleuchten',
                                           'location_hint': 'Raum Essen', 'for_dates': 'all'})
    sara.post(f'/project/{p1}/crew', {'role_name': 'Maske', 'description': 'Natürlicher Look, 2 Personen'})

    p2 = paul.post('/projects', {'title': 'Nachtschicht', 'user_id': P, 'tagline': 'Mein erster Kurzfilm',
                                 'description': 'Ein Nachtdreh an einer Tankstelle.', 'genre': 'Kurzfilm',
                                 'creator_role': 'Regie & Buch', 'privacy': 'collaborators'})['id']
    pd = paul.post(f'/project/{p2}/dates', {'date': day(35), 'label': 'Nachtdreh', 'start_time': '20:00', 'end_time': '04:00'})['id']
    need = paul.post(f'/project/{p2}/equipment', {'equipment_id': t_gimbal, 'category': 'Gimbal', 'for_dates': str(pd)})['id']
    res = paul.post(f'/project/{p2}/equipment/{need}/request', {})
    tim.patch(f"/rental/agreements/{res['agreement_id']}", {'owner_decision': 'decline'})   # -> wieder gesucht
    paul.post(f'/project/{p2}/equipment', {'equipment_id': j_light, 'category': 'Licht', 'for_dates': str(pd)})  # noch nicht angefragt

    p3 = anna.post('/projects', {'title': 'Abschlussfilm „Kreise“', 'user_id': anna_u.id, 'genre': 'Abschlussfilm',
                                 'status': 'completed', 'result_description': 'Lief auf zwei Festivals.',
                                 'tagline': 'Abgeschlossen im Sommer'})['id']
    anna.post(f'/project/{p3}/dates', {'date': day(-60), 'label': 'Drehtag'})

    print('\nFertig. Konten (Passwort nur-lokal-123):')
    for p in PEOPLE:
        uid, oid = ids[p['email'].split('@')[0]]
        print(f"  {p['email']:<15} Nutzer #{uid}" + (f", Anbieter-Konto #{oid}" if oid else ''))
    print('Projekte:', p1, p2, p3)
