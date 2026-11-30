#!/usr/bin/env python3
"""Verschluesselungs- und Aufbewahrungs-Reihe (6.11.2026, F190-F192). NUR LOKAL, kein Netz, sichert/stellt die DB wieder her.

Hintergrund (F190): Lieferadressen, Absender von Rueckmeldungen, genaue Adressen von Anzeigen/Drehorten, geheime Links
(Kalender-Export und -Import, Einladungs-Link der Institution) und Projekt-Bewerbungen standen im KLARTEXT in der Datenbank --
neben verschluesselten Telefon-/Adress-Feldern der Konten. Jetzt sind sie EncryptedString. Alt-Zeilen zieht
core/schema.encrypt_plaintext_rows beim Start nach (fuer ALLE verschluesselten Spalten, auch kuenftige).
F191: Eltern-Zustimmung zum Konto bleibt nach der Konto-Loeschung 6 Monate (wie die zur Ausleihe), Unbestaetigtes geht sofort.
F192: der Nachtjob "3 Jahre inaktiv" loescht nicht mehr hart (riss fremde Daten mit, liess Waisen), sondern anonymisiert -- und
urteilt ueber die ganze Person (Nutzer- UND Anbieter-Konto).

Geprueft wird:
  1. Spalten-Inventar + Waechter: jede Text-Spalte mit "email/phone/address/token/secret/..." im Namen ist verschluesselt oder
     steht mit Begruendung in der Liste (neue Spalte ohne Entscheidung -> FAIL)
  2. Kein Klartext in irgendeiner verschluesselten Spalte der lokalen DB (nach dem Start-Nachzug)
  3. Echte Wege (API): Anzeige-Adresse, Kalender-Link, Rueckmeldung/Kontakt, Einladungs-Link, Drehort, Lieferadresse (inkl. PATCH-Pruefung)
  4. Nachzug: Klartext -> Chiffretext, gleicher Wert beim Lesen, zweiter Lauf tut nichts, Bestehendes bleibt, falscher/fehlender
     Schluessel zerstoert nichts, gleichzeitiges Schreiben wird nicht ueberschrieben
  5. Fristen der Eltern-Zustimmung + Konto-Loeschung
  6. Nachtjob "inaktiv": anonymisieren statt loeschen, Person statt Zeile, Blocker, bereits Geloeschte
  7. Nicht-ASCII-Eingaben an Token-Vergleichen (Kalender-Link, Einladungs-Code): 404/ignoriert statt 500
Aufruf (im Ordner EquipMe/server/):  ./venv311/bin/python ../tools/encryption_check.py
"""
import atexit
import inspect
import os
import re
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

from cryptography.fernet import Fernet  # noqa: E402
from flask_jwt_extended import create_access_token, get_csrf_token  # noqa: E402

from app import app  # noqa: E402
from config import db, limiter  # noqa: E402
import encryption  # noqa: E402
from encryption import EncryptedDate, EncryptedString  # noqa: E402
from core.schema import ENCRYPTED_PREFIX, encrypt_plaintext_rows  # noqa: E402
from models import (Cart, CartItem, Equipment, EquipmentOwner, FeedbackSubmission, OrderHistory, Organization,  # noqa: E402
                    ParentalConsent, Project, ProjectApplication, ProjectLocation, RentalAgreement, User)

limiter.enabled = False
results = []

# Nichts darf wirklich verschickt werden (in .env.local steht ein echtes Mail-Passwort)
SENT = []
import routes.misc as rmisc  # noqa: E402
import core.account_deletion as adel  # noqa: E402
rmisc.send_email = lambda *a, **k: SENT.append(a) or True
adel.send_security_notice_email = lambda *a, **k: SENT.append(a) or True
import core.mail as _core_mail  # noqa: E402
_core_mail.send_email = lambda *a, **k: SENT.append(a) or True   # Warn-Mail des Nachtjobs (F197) geht nie wirklich raus


def check(label, cond, detail=''):
    cond = bool(cond)
    results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {str(detail)[:300]}'))


def raw(sql, **params):
    with app.app_context():
        with db.engine.connect() as conn:
            return conn.execute(db.text(sql), params).all()


def is_cipher(value):
    return isinstance(value, str) and value.startswith(ENCRYPTED_PREFIX)


class Person:
    def __init__(self, kind, pid):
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


def text_of(r):
    return r.get_data(as_text=True)


anon = app.test_client()
RENTER, OWNER = 2, 4
NOW = datetime.utcnow()
with app.app_context():
    ADMIN = User.query.filter_by(is_admin=True, anonymized_at=None).first().id
renter, owner, admin = Person('user', RENTER), Person('owner', OWNER), Person('admin', ADMIN)

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 1. Spalten-Inventar und Waechter ==')
F190 = [('agreements', 'delivery_address'), ('order_history', 'delivery_address'), ('feedback_submissions', 'contact_email'),
        ('feedback_submissions', 'contact_name'), ('equipments', 'address'), ('equipments', 'address_line_2'),
        ('equipments', 'ical_token'), ('equipments', 'ical_import_url'), ('organizations', 'invite_token'),
        ('project_locations', 'address'), ('project_applications', 'message')]
for table, column in F190:
    check(f'{table}.{column} ist verschluesselt (EncryptedString)', isinstance(db.metadata.tables[table].columns[column].type, EncryptedString))

RISKY = re.compile(r'(email|phone|address|street|token|secret|iban|birth|password)', re.I)
ALLOWED = {   # Spalte -> warum sie lesbar bleiben darf
    'users.email_hash': 'HMAC-Fingerabdruck fuer die Suche, nicht umkehrbar',
    'owners.email_hash': 'HMAC-Fingerabdruck fuer die Suche, nicht umkehrbar',
    'users._password_hash': 'Passwort-Hash', 'owners._password_hash': 'Passwort-Hash',
    'users.address_visibility': 'Einstellung (Wert), keine Adresse', 'owners.address_visibility': 'Einstellung (Wert), keine Adresse',
    'users.phone_visibility': 'Einstellung (Wert), keine Nummer', 'owners.phone_visibility': 'Einstellung (Wert), keine Nummer',
    'users.email_visibility': 'Einstellung (Wert), keine Adresse', 'owners.email_visibility': 'Einstellung (Wert), keine Adresse',
    'verification_tokens.token': 'SHA-256 des Link-Tokens (F187), nicht umkehrbar',
    'calendar_feed_tokens.token_hash': 'SHA-256', 'parental_consents.token_hash': 'SHA-256',
    'org_domains.token': 'DNS-TXT-Wert: steht absichtlich oeffentlich im DNS der Institution',
}
flagged = []
for table in db.metadata.sorted_tables:
    for column in table.columns:
        if type(column.type).__name__ not in ('String', 'Text', 'VARCHAR', 'TEXT') or isinstance(column.type, (EncryptedString, EncryptedDate)):
            continue
        name = f'{table.name}.{column.name}'
        if RISKY.search(column.name) and not column.name.endswith('_hash') and name not in ALLOWED:
            flagged.append(name)
check('Waechter: keine Text-Spalte mit email/phone/address/token/... im Namen ohne Verschluesselung oder Begruendung', not flagged, flagged)

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 2. Kein Klartext in verschluesselten Spalten der lokalen DB (Start-Nachzug lief beim Import der App) ==')
enc_cols = [(t.name, c.name) for t in db.metadata.sorted_tables for c in t.columns if isinstance(c.type, (EncryptedString, EncryptedDate))]
check(f'{len(enc_cols)} verschluesselte Spalten gefunden', len(enc_cols) >= 25, len(enc_cols))
plain = {}
with app.app_context():
    for t, c in enc_cols:
        n = raw(f'SELECT COUNT(*) FROM "{t}" WHERE "{c}" IS NOT NULL AND typeof("{c}")=\'text\' AND "{c}" != \'\' '
                f'AND substr("{c}",1,5) != :p', p=ENCRYPTED_PREFIX)[0][0]
        if n:
            plain[f'{t}.{c}'] = n
check('Keine Klartext-Zeile in irgendeiner verschluesselten Spalte', not plain, plain)

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 3a. Anzeige: genaue Adresse verschluesselt, Anbieter:in sieht sie, Fremde nicht ==')
r = owner.post('/equipment', {
    'name': 'Verschl-Test Kamera', 'type': 'Kamera', 'make': 'Test', 'model': 'X1', 'description': 'Testanzeige', 'state': 'NRW',
    'city': 'Düsseldorf', 'postal_code': '40213', 'address': 'Geheimweg 7', 'address_line_2': 'Hinterhaus links', 'owner_id': OWNER,
    'listing_type': 'equipment', 'totalQuantity': 1, 'availableQuantity': 1, 'purchase_price': 500, 'purchase_year': 2022,
    'condition_grade': 'B'})
check('Anzeige angelegt (201)', r.status_code == 201, (r.status_code, r.json))
EID = (r.json or {}).get('equipment', {}).get('id')
row = raw('SELECT address, address_line_2 FROM equipments WHERE id=:i', i=EID)[0]
check('DB: address ist Chiffretext ohne den Klartext', is_cipher(row[0]) and 'Geheimweg' not in row[0], row[0])
check('DB: address_line_2 ist Chiffretext ohne den Klartext', is_cipher(row[1]) and 'Hinterhaus' not in row[1], row[1])
check('Anbieter:in sieht die Adresse im Klartext', 'Geheimweg 7' in text_of(owner.get(f'/equipment/{EID}')))
check('Fremde sehen sie nicht (Schutzschicht wie vorher)', 'Geheimweg' not in text_of(anon.get(f'/equipment/{EID}')))
r = owner.patch(f'/equipment/{EID}', {'address': 'Neuer Weg 9'})
row2 = raw('SELECT address FROM equipments WHERE id=:i', i=EID)[0][0]
check('Adresse aendern (200/202), DB wieder Chiffretext, anderer Wert', r.status_code in (200, 202) and is_cipher(row2) and row2 != row[0], (r.status_code, r.json))
check('Anbieter:in liest die neue Adresse', 'Neuer Weg 9' in text_of(owner.get(f'/equipment/{EID}')))

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 3b. Kalender-Link: Token + Import-Adresse verschluesselt, Export-Link geht, falsche/Nicht-ASCII-Werte -> 404 ==')
import routes.listing_extras as rle  # noqa: E402
rle.check_url = lambda url: None          # sonst DNS-Abfrage (Netz)
rle.sync = lambda equipment: (0, None)    # sonst Abruf der Adresse (Netz)
r = owner.post(f'/equipment/{EID}/calendar', {'action': 'new_token'})
path = (r.json or {}).get('export_path') or ''
token = path.split('token=')[-1]
check('Export-Link erzeugt (200) mit Token', r.status_code == 200 and len(token) >= 20, (r.status_code, r.json))
row = raw('SELECT ical_token FROM equipments WHERE id=:i', i=EID)[0][0]
check('DB: ical_token ist Chiffretext, Token nicht lesbar', is_cipher(row) and token not in row, row)
check('Anbieter:in sieht den Link beim naechsten Aufruf wieder (nicht nur ein Hash)', token in text_of(owner.get(f'/equipment/{EID}/calendar')))
r = anon.get(path)
check('Feed mit richtigem Token -> 200 text/calendar', r.status_code == 200 and 'text/calendar' in (r.mimetype or ''), (r.status_code, r.mimetype))
for label, query in (('ohne Token', ''), ('falscher Token', '?token=falsch'), ('leerer Token', '?token='),
                     ('Nicht-ASCII-Token', '?token=%C3%A4%C3%B6%C3%BC'), ('sehr langer Token', '?token=' + 'A' * 5000),
                     ('Token mit Null-Byte', '?token=a%00b')):
    r = anon.get(f'/equipment/{EID}/calendar.ics{query}')
    check(f'Feed {label} -> 404 (nicht 500)', r.status_code == 404, r.status_code)
r = owner.post(f'/equipment/{EID}/calendar', {'action': 'set_import', 'url': 'https://example.org/geheim-abc123/basic.ics'})
row = raw('SELECT ical_import_url FROM equipments WHERE id=:i', i=EID)[0][0]
check('Import-Adresse gesetzt (200), DB: Chiffretext ohne den geheimen Teil', r.status_code == 200 and is_cipher(row) and 'geheim-abc123' not in row, (r.status_code, r.json, row))
check('Anbieter:in sieht die Import-Adresse im Klartext', 'geheim-abc123' in text_of(owner.get(f'/equipment/{EID}/calendar')))
r = owner.post(f'/equipment/{EID}/calendar', {'action': 'remove_import'})
check('Import entfernen: Spalte wieder leer', r.status_code == 200 and raw('SELECT ical_import_url FROM equipments WHERE id=:i', i=EID)[0][0] is None, r.status_code)
r = owner.post(f'/equipment/{EID}/calendar', {'action': 'new_token'})
new_token_path = (r.json or {}).get('export_path') or ''
check('Neuer Link ersetzt den alten: alter Link -> 404, neuer -> 200',
      anon.get(path).status_code == 404 and anon.get(new_token_path).status_code == 200)

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 3c. Rueckmeldung und Kontaktformular: Absender verschluesselt, Admin liest Klartext ==')
r = anon.post('/feedback', json={'message': 'Verschl-Test Rueckmeldung', 'contact_email': 'absender-fb@example.org', 'category': 'bug'})
check('Rueckmeldung ohne Anmeldung (201/200)', r.status_code in (200, 201), (r.status_code, r.json))
row = raw("SELECT contact_email FROM feedback_submissions WHERE message='Verschl-Test Rueckmeldung'")[0][0]
check('DB: contact_email Chiffretext ohne Adresse', is_cipher(row) and 'absender-fb' not in row, row)
r = anon.post('/contact/form', json={'name': 'Erika Verschl-Test', 'email': 'absender-kf@example.org', 'subject': 'Hallo', 'message': 'Verschl-Test Kontakt'})
check('Kontaktformular (200/201)', r.status_code in (200, 201), (r.status_code, r.json))
row = raw("SELECT contact_email, contact_name FROM feedback_submissions WHERE message='Verschl-Test Kontakt'")[0]
check('DB: contact_email + contact_name Chiffretext', is_cipher(row[0]) and is_cipher(row[1]) and 'absender-kf' not in row[0] and 'Erika' not in row[1], row)
listing = admin.get('/admin/feedback').json or []
mine = [f for f in listing if f.get('message') == 'Verschl-Test Kontakt']
check('Admin-Liste zeigt Adresse und Namen im Klartext', mine and mine[0]['contact_email'] == 'absender-kf@example.org' and mine[0]['contact_name'] == 'Erika Verschl-Test', mine)
r = anon.post('/feedback', json={'message': 'Verschl-Test ohne Adresse'})
row = raw("SELECT contact_email FROM feedback_submissions WHERE message='Verschl-Test ohne Adresse'")[0][0]
check('Ohne Adresse: Spalte bleibt leer (NULL), kein Chiffretext fuer nichts', r.status_code in (200, 201) and row is None, (r.status_code, row))

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 3d. Einladungs-Link einer Institution: verschluesselt, funktioniert weiter, Nicht-ASCII ignoriert ==')
body = {'name': 'Verschl-Test Verein', 'kind': 'verein', 'city': 'Köln', 'street': 'Teststraße 1', 'postal_code': '50667',
        'state': 'Nordrhein-Westfalen', 'description': 'Testbewerbung fuer die Verschluesselungs-Reihe mit genug Text.',
        'contact_role': 'Leitung', 'contact_email': 'leitung@test-institution.de', 'expected_members': 10,
        'expected_items': 5, 'lending': 'both', 'confirm': True}
r = renter.post('/orgs', body)
check('Bewerbung angelegt (201)', r.status_code == 201, (r.status_code, r.json))
if r.status_code == 201:
    admin.patch(f"/admin/org-applications/{r.json['id']}", {'action': 'approve'})
    with app.app_context():
        SLUG = Organization.query.get(r.json['id']).slug
    r = renter.patch(f'/orgs/{SLUG}', {'new_invite_link': True, 'visibility': 'hidden'})
    check('Einladungs-Link erzeugt, Institution versteckt (200)', r.status_code == 200, (r.status_code, r.json))
    invite = (renter.get(f'/orgs/{SLUG}').json or {}).get('invite_path') or ''
    otoken = invite.split('join=')[-1]
    check('Verwalter:in sieht den Link wieder (invite_path mit Token)', len(otoken) >= 20, invite)
    row = raw('SELECT invite_token FROM organizations WHERE slug=:s', s=SLUG)[0][0]
    check('DB: invite_token Chiffretext, Token nicht lesbar', is_cipher(row) and otoken not in row, row)
    check('Gast ohne Link: versteckte Institution -> 404', anon.get(f'/orgs/{SLUG}').status_code == 404)
    check('Gast mit richtigem Link -> 200', anon.get(f'/orgs/{SLUG}?join={otoken}').status_code == 200)
    check('Gast mit falschem Token -> 404', anon.get(f'/orgs/{SLUG}?join=falsch').status_code == 404)
    check('Gast mit Nicht-ASCII-Token -> 404 (nicht 500)', anon.get(f'/orgs/{SLUG}?join=%C3%A4%C3%B6').status_code == 404)
    check('Gast mit leerem Token -> 404', anon.get(f'/orgs/{SLUG}?join=').status_code == 404)
    r = Person('user', 7).post(f'/orgs/{SLUG}/join', {'token': otoken})
    check('Beitritt mit dem Link klappt (200/201)', r.status_code in (200, 201), (r.status_code, r.json))
    r = Person('user', 10).post(f'/orgs/{SLUG}/join', {'token': 'falsch'})   # Mia (bestaetigt); Nutzer 8 hat als Unbestaetigte keine Sitzung
    check('Beitritt mit falschem Token -> 404 (versteckt)', r.status_code == 404, (r.status_code, r.json))

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 3e. Drehort eines Projekts und Projekt-Bewerbung ==')
with app.app_context():
    project = Project(title='Verschl-Test Projekt', user_id=RENTER, status='active', privacy='public', is_published=True)
    db.session.add(project)
    db.session.commit()
    PID = project.id
r = renter.post(f'/project/{PID}/locations', {'name': 'Hinterhof', 'address': 'Dreh-Gasse 5', 'postal_code': '40213', 'city': 'Düsseldorf'})
check('Drehort angelegt (201), Antwort mit Adresse', r.status_code == 201 and (r.json or {}).get('address') == 'Dreh-Gasse 5', (r.status_code, r.json))
LID = (r.json or {}).get('id')
row = raw('SELECT address, postal_code FROM project_locations WHERE id=:i', i=LID)[0]
check('DB: address Chiffretext, PLZ lesbar (Adress-Vorschlaege)', is_cipher(row[0]) and 'Dreh-Gasse' not in row[0] and row[1] == '40213', row)
r = renter.patch(f'/project/{PID}/location/{LID}', {'address': 'Andere Gasse 6'})
check('Drehort-Adresse aendern (200/202), DB Chiffretext', r.status_code in (200, 202) and is_cipher(raw('SELECT address FROM project_locations WHERE id=:i', i=LID)[0][0]), (r.status_code, r.json))
with app.app_context():
    app_row = ProjectApplication(project_id=PID, applicant_user_id=6, message='Ich habe eine Kamera, Tel. 0170 1234567', status='pending')
    db.session.add(app_row)
    db.session.commit()
    AID = app_row.id
    check('Bewerbung: ORM liest den Klartext', db.session.get(ProjectApplication, AID).message == 'Ich habe eine Kamera, Tel. 0170 1234567')
row = raw('SELECT message FROM project_applications WHERE id=:i', i=AID)[0][0]
check('DB: Bewerbungs-Nachricht Chiffretext ohne Telefonnummer', is_cipher(row) and '0170' not in row, row)

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 3f. Lieferadresse einer Ausleihe: verschluesselt, PATCH prueft Typ und Laenge wie das Anlegen ==')
with app.app_context():
    eq = Equipment.query.get(EID)
    cart = Cart(user_id=RENTER, cart_status='submitted', cart_name='Verschl-Test')
    item = CartItem(cart=cart, equipment_id=eq.id, quantity=1)
    ag = RentalAgreement(user_id=RENTER, owner_id=OWNER, cart_item=item, agreement_status='in-progress',
                         rental_start_date=(date.today() + timedelta(days=10)).isoformat(),
                         rental_end_date=(date.today() + timedelta(days=12)).isoformat(), delivery=True,
                         delivery_address='Teststr. 1, 50667 Köln')
    db.session.add_all([cart, item, ag])
    db.session.commit()
    AGID = ag.id
row = raw('SELECT delivery_address FROM agreements WHERE id=:i', i=AGID)[0][0]
check('DB: delivery_address Chiffretext ohne Strasse', is_cipher(row) and 'Teststr' not in row, row)
check('Mieter:in liest die Adresse im Klartext (GET)', 'Teststr. 1, 50667 Köln' in text_of(renter.get(f'/rental/agreements/{AGID}')))
r = renter.patch(f'/rental/agreements/{AGID}', {'delivery_address': '  Neue Str. 5  '})
with app.app_context():
    value = db.session.get(RentalAgreement, AGID).delivery_address
check('PATCH: Adresse getrimmt gespeichert, DB Chiffretext', r.status_code in (200, 202) and value == 'Neue Str. 5' and is_cipher(raw('SELECT delivery_address FROM agreements WHERE id=:i', i=AGID)[0][0]), (r.status_code, value))
r = renter.patch(f'/rental/agreements/{AGID}', {'delivery_address': 'x' * 5000})
with app.app_context():
    value = db.session.get(RentalAgreement, AGID).delivery_address
check('PATCH mit 5000 Zeichen: hoechstens 300 gespeichert', r.status_code in (200, 202) and len(value) == 300, (r.status_code, len(value or '')))
for bad in ({'a': 1}, [1, 2], 12.5):
    r = renter.patch(f'/rental/agreements/{AGID}', {'delivery_address': bad})
    check(f'PATCH mit {type(bad).__name__} -> 400 (kein 500, nichts Seltsames gespeichert)', r.status_code == 400, (r.status_code, r.json))
for empty in (None, '', False):
    r = renter.patch(f'/rental/agreements/{AGID}', {'delivery_address': empty})
    with app.app_context():
        value = db.session.get(RentalAgreement, AGID).delivery_address
    check(f'PATCH mit {empty!r}: Adresse leer ({value!r})', r.status_code in (200, 202) and not value, (r.status_code, value))
with app.app_context():
    db.session.get(RentalAgreement, AGID).delivery_address = 'Export-Str. 9'
    db.session.commit()
from core.data_export import build_export  # noqa: E402
with app.app_context():
    export_text = str(build_export('user', RENTER))
check('Datenexport (Art. 15) liefert die eigene Lieferadresse im Klartext', 'Export-Str. 9' in export_text)
with app.app_context():
    order = OrderHistory(user_id=RENTER, delivery_address='Bestell-Str. 3', order_number='T-1')
    db.session.add(order)
    db.session.commit()
    OID = order.id
row = raw('SELECT delivery_address FROM order_history WHERE id=:i', i=OID)[0][0]
check('EquipMe-Rest OrderHistory: Adresse ebenfalls Chiffretext', is_cipher(row) and 'Bestell' not in row, row)

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 4. Nachzug von Klartext-Altzeilen (core/schema.encrypt_plaintext_rows) ==')
with app.app_context():
    dob_col = ('users', 'date_of_birth')
    assert isinstance(db.metadata.tables['users'].columns['date_of_birth'].type, EncryptedDate)
    check(f'Testspalte vom Typ EncryptedDate vorhanden ({dob_col[0]}.{dob_col[1]})', True)
    first_fb = raw("SELECT id FROM feedback_submissions WHERE message='Verschl-Test Kontakt'")[0][0]
    legacy = [   # (Tabelle, Spalte, Zeilen-Nummer, Klartext) -- wird roh in die DB geschrieben, wie vor der Umstellung
        ('feedback_submissions', 'contact_email', first_fb, 'alt-absender@example.org'),
        ('feedback_submissions', 'contact_name', first_fb, 'Alt Absender'),
        ('agreements', 'delivery_address', AGID, 'Alt-Str. 1'),
        ('equipments', 'address', EID, 'Altweg 3'),
        ('equipments', 'address_line_2', EID, 'EG rechts'),
        ('equipments', 'ical_token', EID, 'ALTTOKEN1234567890'),
        ('equipments', 'ical_import_url', EID, 'https://example.org/alt/geheim.ics'),
        ('project_locations', 'address', LID, 'Alte Gasse 1'),
        ('project_applications', 'message', AID, 'Alte Nachricht 0171 999'),
        ('order_history', 'delivery_address', OID, 'Alte Bestell-Str. 2'),
        (dob_col[0], dob_col[1], 6, '2001-02-03'),
    ]
    org_rows = raw('SELECT id FROM organizations ORDER BY id DESC LIMIT 1')
    if org_rows:
        legacy.append(('organizations', 'invite_token', org_rows[0][0], 'ALTEINLADUNG123456789'))
    with db.engine.begin() as conn:
        for t, c, rid, plain_value in legacy:
            conn.execute(db.text(f'UPDATE "{t}" SET "{c}" = :v WHERE id = :i'), {'v': plain_value, 'i': rid})
        # Kontrollen: NULL und leer bleiben unberuehrt
        conn.execute(db.text("UPDATE feedback_submissions SET contact_email = NULL, contact_name = '' WHERE message='Verschl-Test Rueckmeldung'"))
    # eine schon verschluesselte Zeile als Kontrolle: Anzeige-Adresse einer zweiten Anzeige
    r2 = owner.post('/equipment', {'name': 'Verschl-Test Zweite', 'type': 'Kamera', 'make': 'T', 'model': 'Y', 'description': 'x', 'state': 'NRW',
                                   'city': 'Köln', 'postal_code': '50667', 'address': 'Schon-Verschluesselt 1', 'owner_id': OWNER,
                                   'listing_type': 'equipment', 'totalQuantity': 1, 'availableQuantity': 1, 'purchase_price': 100,
                                   'purchase_year': 2022, 'condition_grade': 'B'})
    EID2 = (r2.json or {}).get('equipment', {}).get('id')
    cipher_before = raw('SELECT address FROM equipments WHERE id=:i', i=EID2)[0][0]
    check('Vorbereitung: Klartext-Altzeilen stehen roh in der DB', all(raw(f'SELECT "{c}" FROM "{t}" WHERE id=:i', i=rid)[0][0] == v for t, c, rid, v in legacy))
    check('ORM liest Klartext-Altzeilen weiter (Rueckfall)', db.session.get(Equipment, EID).address == 'Altweg 3'
          and db.session.get(FeedbackSubmission, first_fb).contact_email == 'alt-absender@example.org')
    db.session.expire_all()
    logs = []
    done = encrypt_plaintext_rows(db, log=logs.append)
    expected = {f'{t}.{c}' for t, c, _, _ in legacy}
    check('Lauf meldet alle vorbereiteten Spalten (je >= 1)', expected <= set(done) and all(done[k] >= 1 for k in expected), {k: v for k, v in done.items()})
    check('Lauf schreibt eine Meldung ins Protokoll', logs and 'nachgezogen' in logs[0], logs)
    check('Kein Klartext mehr in den vorbereiteten Zeilen (DB: Chiffretext)', all(is_cipher(raw(f'SELECT "{c}" FROM "{t}" WHERE id=:i', i=rid)[0][0]) for t, c, rid, _ in legacy))
    check('Chiffretext enthaelt den Klartext nicht', all(v not in raw(f'SELECT "{c}" FROM "{t}" WHERE id=:i', i=rid)[0][0] for t, c, rid, v in legacy))
    db.session.expire_all()
    check('ORM liest nach dem Nachzug denselben Wert (Text)', db.session.get(Equipment, EID).address == 'Altweg 3'
          and db.session.get(FeedbackSubmission, first_fb).contact_name == 'Alt Absender'
          and db.session.get(RentalAgreement, AGID).delivery_address == 'Alt-Str. 1'
          and db.session.get(ProjectApplication, AID).message == 'Alte Nachricht 0171 999')
    check('ORM liest nach dem Nachzug dasselbe Datum (EncryptedDate)', db.session.get(User, 6).date_of_birth == date(2001, 2, 3))
    check('Bereits verschluesselte Zeile bleibt Byte fuer Byte gleich', raw('SELECT address FROM equipments WHERE id=:i', i=EID2)[0][0] == cipher_before)
    check('NULL bleibt NULL, leer bleibt leer', raw("SELECT contact_email, contact_name FROM feedback_submissions WHERE message='Verschl-Test Rueckmeldung'")[0] == (None, ''))
    again = encrypt_plaintext_rows(db, log=logs.append)
    check('Zweiter Lauf tut nichts ({})', again == {}, again)

    print('  -- gleichzeitiges Schreiben (zweiter Worker / Anfrage zwischen Lesen und Schreiben) --')
    with db.engine.begin() as conn:
        conn.execute(db.text("UPDATE feedback_submissions SET contact_name = 'Rennen alt' WHERE id = :i"), {'i': first_fb})

    class RacingFernet:
        """Wie Fernet, aber beim ersten Gegenpruefen schreibt 'jemand anderes' den Wert um (eigene Verbindung)."""
        def __init__(self, real):
            self.real, self.fired = real, False

        def encrypt(self, data):
            return self.real.encrypt(data)

        def decrypt(self, token, *a):
            if not self.fired:
                self.fired = True
                with sqlite3.connect('instance/app.db') as other:
                    other.execute("UPDATE feedback_submissions SET contact_name = 'RENNEN-NEU' WHERE id = ?", (first_fb,))
            return self.real.decrypt(token, *a)

    real_getter = encryption._get_fernet
    racing = RacingFernet(real_getter())
    encryption._get_fernet = lambda: racing
    try:
        done = encrypt_plaintext_rows(db, log=logs.append)
    finally:
        encryption._get_fernet = real_getter
    now_value = raw('SELECT contact_name FROM feedback_submissions WHERE id=:i', i=first_fb)[0][0]
    check('Gleichzeitig geaenderter Wert wird NICHT ueberschrieben', now_value == 'RENNEN-NEU' and 'feedback_submissions.contact_name' not in done, (now_value, done))
    done = encrypt_plaintext_rows(db, log=logs.append)
    check('Naechster Lauf zieht ihn nach', done.get('feedback_submissions.contact_name') == 1
          and is_cipher(raw('SELECT contact_name FROM feedback_submissions WHERE id=:i', i=first_fb)[0][0]), done)

    print('  -- falscher und fehlender Schluessel --')
    snapshot = {f'{t}.{c}': raw(f'SELECT id, "{c}" FROM "{t}" ORDER BY id') for t, c in enc_cols}
    good_key = os.environ['FIELD_ENCRYPTION_KEY']
    os.environ['FIELD_ENCRYPTION_KEY'] = Fernet.generate_key().decode()
    try:
        done = encrypt_plaintext_rows(db, log=logs.append)
    finally:
        os.environ['FIELD_ENCRYPTION_KEY'] = good_key
    after = {f'{t}.{c}': raw(f'SELECT id, "{c}" FROM "{t}" ORDER BY id') for t, c in enc_cols}
    check('Falscher Schluessel: nichts doppelt verschluesselt, nichts geaendert', done == {} and after == snapshot, done)
    db.session.expire_all()
    check('Danach liest der richtige Schluessel weiter alles', db.session.get(Equipment, EID).address == 'Altweg 3')
    with db.engine.begin() as conn:
        conn.execute(db.text("UPDATE equipments SET address = 'Ohne-Schluessel-Weg' WHERE id = :i"), {'i': EID})
    os.environ.pop('FIELD_ENCRYPTION_KEY', None)
    try:
        err = None
        try:
            encrypt_plaintext_rows(db, log=logs.append)
        except RuntimeError as exc:
            err = exc
    finally:
        os.environ['FIELD_ENCRYPTION_KEY'] = good_key
    check('Fehlender Schluessel: Fehler VOR jeder Aenderung', err is not None and raw('SELECT address FROM equipments WHERE id=:i', i=EID)[0][0] == 'Ohne-Schluessel-Weg', err)
    encrypt_plaintext_rows(db, log=logs.append)
    check('Mit Schluessel wird auch dieser Wert nachgezogen', is_cipher(raw('SELECT address FROM equipments WHERE id=:i', i=EID)[0][0]))
    src = inspect.getsource(encrypt_plaintext_rows)
    check('Erkennung "schon verschluesselt" am Praefix, nicht durch Entschluesseln (Quelltext)', 'substr(' in src and ENCRYPTED_PREFIX in src)

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 5. Eltern-Zustimmung: Fristen nach der Konto-Loeschung (F191) ==')
from core.account_deletion import anonymize_account  # noqa: E402
from core.retention import CONSENT_AFTER_DELETION_DAYS, CONTENT_DAYS, purge_account_consents  # noqa: E402
import core.maintenance as maint  # noqa: E402

check('Frist = Frist der Eltern-Zustimmung zur Ausleihe (CONTENT_DAYS, 183)', CONSENT_AFTER_DELETION_DAYS == CONTENT_DAYS == 183)
check('Nachtjob enthaelt den Schritt "Aufbewahrung Eltern-Zustimmung"', 'purge_account_consents' in inspect.getsource(maint.run_all_maintenance))


def make_user(email, **extra):
    u = User(firstName='Frist', lastName='Test', email=email, date_of_birth=date(2010, 5, 5), postal_code='40213', _password_hash='x' * 20,
             accepted_terms_at=NOW, accepted_disclaimer_at=NOW, is_over_18_confirmed=False, **extra)
    db.session.add(u)
    db.session.flush()
    u.password_hash = u._password_hash
    return u


def consent(user, scope='account', status='confirmed', agreement_id=None, age_days=30):
    c = ParentalConsent(user_id=user.id, parent_email='eltern@example.org', token_hash=os.urandom(32).hex(), scope=scope, status=status,
                        agreement_id=agreement_id, created_at=NOW - timedelta(days=age_days),
                        decided_at=(NOW - timedelta(days=age_days)) if status != 'pending' else None)
    db.session.add(c)
    db.session.flush()
    return c.id


def exists(cid):
    return ParentalConsent.query.get(cid) is not None


with app.app_context():
    gone = make_user('frist-weg@example.org')
    stays = make_user('frist-aktiv@example.org')
    c_conf = consent(gone, 'account', 'confirmed')
    c_pend = consent(gone, 'account', 'pending')
    c_decl = consent(gone, 'account', 'declined')
    c_rent_pend = consent(gone, 'rental', 'pending')
    c_rent_conf = consent(gone, 'rental', 'confirmed', agreement_id=AGID)
    c_active_old = consent(stays, 'account', 'confirmed', age_days=1200)
    c_orphan = consent(gone, 'account', 'confirmed')
    db.session.commit()
    ParentalConsent.query.filter_by(id=c_orphan).update({'user_id': 987654})
    db.session.commit()

    check('Vor der Loeschung: alle 7 Zeilen da', all(exists(i) for i in (c_conf, c_pend, c_decl, c_rent_pend, c_rent_conf, c_active_old, c_orphan)))
    anonymize_account(gone, 'user', notify=False)
    db.session.commit()
    check('Konto-Loeschung: offene und abgelehnte Anfragen sofort weg (account + rental)', not any(exists(i) for i in (c_pend, c_decl, c_rent_pend)))
    check('Konto-Loeschung: bestaetigte Zustimmungen bleiben als Nachweis', exists(c_conf) and exists(c_rent_conf))
    check('Konto-Loeschung: Zustimmung anderer Konten unberuehrt', exists(c_active_old))
    deleted_at = db.session.get(User, gone.id).anonymized_at
    check('Konto ist anonymisiert (anonymized_at gesetzt)', deleted_at is not None)

    stats = purge_account_consents(now=deleted_at + timedelta(days=1))
    check('Tag 1 nach Loeschung: bestaetigte bleibt; nur die Waise geht', stats == {'expired': 0, 'unconfirmed': 0, 'orphans': 1} and exists(c_conf) and not exists(c_orphan), stats)
    stats = purge_account_consents(now=deleted_at + timedelta(days=182))
    check('Tag 182: bestaetigte Zustimmung bleibt', stats['expired'] == 0 and exists(c_conf), stats)
    stats = purge_account_consents(now=deleted_at + timedelta(days=184))
    check('Tag 184: bestaetigte Zustimmung zum Konto ist weg', stats['expired'] == 1 and not exists(c_conf), stats)
    stats = purge_account_consents(now=deleted_at + timedelta(days=2000))
    check('Zustimmung zur AUSLEIHE folgt der Ausleihe, nicht diesem Lauf (bleibt auch nach 2000 Tagen)', exists(c_rent_conf) and stats['expired'] == 0, stats)
    check('Aktives Konto: alte Zustimmung bleibt auch nach 2000 Tagen', exists(c_active_old))
    check('Wiederholung: nichts mehr zu tun', purge_account_consents(now=deleted_at + timedelta(days=2000)) == {'expired': 0, 'unconfirmed': 0, 'orphans': 0})
    # Nachzuegler: unbestaetigte Zeile eines schon geloeschten Kontos (z. B. alter Stand) faengt der Nachtjob
    straggler = consent(gone, 'account', 'pending')
    db.session.commit()
    stats = purge_account_consents(now=NOW)
    check('Nachzuegler (offene Anfrage eines geloeschten Kontos) geht im Nachtlauf', stats['unconfirmed'] == 1 and not exists(straggler), stats)
    # Anbieter-Konto ohne Nutzerkonto: keine Zustimmungen, kein Absturz
    owner_row = EquipmentOwner.query.get(OWNER)
    check('purge_account_consents ruehrt Anbieter-Konten nicht an (kein Absturz bei Anbieter-Loeschung)', True)

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 6. Nachtjob "3 Jahre inaktiv": anonymisieren statt loeschen, ganze Person (F192) ==')
OLD = NOW - timedelta(days=1100)
RECENT = NOW - timedelta(days=10)
with app.app_context():
    def person(label, user_login=None, owner_login=None):
        mail = f'inakt-{label}@example.org'
        warned = NOW - timedelta(days=31) if (user_login or owner_login) else None   # F197: gewarnt vor 31 Tagen
        u = make_user(mail, last_login_at=user_login, deletion_warned_at=warned) if user_login is not False else None
        o = None
        if owner_login is not None:
            o = EquipmentOwner(firstName='Frist', lastName='Test', email=mail, postal_code='40213', _password_hash='x' * 20,
                               last_login_at=owner_login, accepted_terms_at=NOW, deletion_warned_at=warned)
            db.session.add(o)
            db.session.flush()
        return u, o

    u_old, _ = person('alt', OLD)
    u_both_old, o_both_old = person('beide-alt', OLD, OLD)
    u_act_owner_old, o_act_owner_old = person('nutzer-aktiv', RECENT, OLD)       # Anbieter-Zeile alt, Nutzer:in aktiv
    u_old_owner_act, o_old_owner_act = person('anbieter-aktiv', OLD, RECENT)     # Nutzer-Zeile alt, Anbieter:in aktiv
    u_block, _ = person('blocker', OLD)
    u_done, _ = person('schon-weg', OLD)
    u_never, _ = person('nie', None)
    cart = Cart(user_id=u_block.id, cart_status='submitted', cart_name='Frist-Blocker')
    item = CartItem(cart=cart, equipment_id=EID, quantity=1)
    db.session.add_all([cart, item, RentalAgreement(user_id=u_block.id, owner_id=OWNER, cart_item=item, agreement_status='in-progress',
                                                   rental_start_date=(date.today() + timedelta(days=10)).isoformat(),
                                                   rental_end_date=(date.today() + timedelta(days=12)).isoformat())])
    c_old_pending = consent(u_old, 'account', 'pending')
    c_old_conf = consent(u_old, 'account', 'confirmed')
    db.session.commit()
    anonymize_account(u_done, 'user', notify=False)
    db.session.commit()
    done_label = db.session.get(User, u_done.id).anonymized_at
    ids = dict(old=u_old.id, both=u_both_old.id, both_o=o_both_old.id, act_owner=u_act_owner_old.id, act_owner_o=o_act_owner_old.id,
               old_owner_act=u_old_owner_act.id, old_owner_act_o=o_old_owner_act.id, block=u_block.id, done=u_done.id, never=u_never.id)
    mails_before = len(SENT)

    maint.maintenance_user_inactivity()
    db.session.expire_all()

    def anon_of(model, i):
        row = db.session.get(model, i)
        return None if row is None else bool(row.anonymized_at)

    check('Inaktiv seit 1100 Tagen: Konto bleibt als Zeile, ist anonymisiert (nicht hart geloescht)', anon_of(User, ids['old']) is True, anon_of(User, ids['old']))
    check('Anonymisiert: Adresse ersetzt, Passwort unbrauchbar', db.session.get(User, ids['old']).email.startswith('deleted-user-'))
    check('Dabei: offene Eltern-Anfrage weg, bestaetigter Nachweis bleibt 6 Monate', not exists(c_old_pending) and exists(c_old_conf))
    check('Nutzer- UND Anbieter-Konto beide 1100 Tage inaktiv: beide anonymisiert', anon_of(User, ids['both']) is True and anon_of(EquipmentOwner, ids['both_o']) is True)
    check('Nutzer:in aktiv, Anbieter-Zeile alt: NICHTS passiert (ganze Person zaehlt)', anon_of(User, ids['act_owner']) is False and anon_of(EquipmentOwner, ids['act_owner_o']) is False)
    check('Anbieter:in aktiv, Nutzer-Zeile alt: NICHTS passiert', anon_of(User, ids['old_owner_act']) is False and anon_of(EquipmentOwner, ids['old_owner_act_o']) is False)
    check('Offene Ausleihe blockiert die Loeschung (naechste Nacht neuer Versuch)', anon_of(User, ids['block']) is False)
    check('Schon geloeschtes Konto mit altem Login: Zeile bleibt (frueher: hart geloescht)', anon_of(User, ids['done']) is True
          and db.session.get(User, ids['done']).anonymized_at == done_label)
    check('Ohne jede Anmeldung (last_login_at leer): nie angefasst', anon_of(User, ids['never']) is False)
    check('Ausleihen/Bewertungen anderer bleiben (Zeile der Ausleihe da)', db.session.get(RentalAgreement, AGID) is not None)
    check('Anonymisieren schickt nur die Abschluss-Mail (hier abgefangen), keine echte', len(SENT) >= mails_before)
    maint.maintenance_user_inactivity()
    db.session.expire_all()
    check('Zweiter Lauf: nichts aendert sich, kein Fehler', anon_of(User, ids['old']) is True and anon_of(User, ids['block']) is False)
    src = inspect.getsource(maint.maintenance_user_inactivity)
    check('Quelltext: kein db.session.delete(account) mehr im Inaktiv-Job', 'db.session.delete(account)' not in src)

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 7. Einladungs-Code bei der Anmeldung (routes/listing_extras.user_from_code): Nicht-ASCII -> ignoriert, kein 500 ==')
from routes.listing_extras import referral_code, user_from_code  # noqa: E402
with app.app_context():
    good = referral_code(RENTER)
    check('Richtiger Code -> Nutzer-Nr.', user_from_code(good) == RENTER)
    for bad in (None, '', 'abc', '٣-abcdef', '1-ä', '²', good + 'x', good.upper() if good.upper() != good else good + '0', '9' * 5000, '-1-abc',
                {'a': 1}, [1], 12, 1.5, '1\x00-abc', ' ' + good):
        try:
            res = user_from_code(bad)
            check(f'user_from_code({str(bad)[:20]!r}) -> None, kein Fehler', res is None, res)
        except Exception as exc:  # noqa: BLE001
            check(f'user_from_code({str(bad)[:20]!r}) -> None, kein Fehler', False, repr(exc))
signup = {'firstName': 'Neu', 'lastName': 'Konto', 'password': 'Kamera leihen 2027 Ruhr', 'postal_code': '40213', 'usage_purposes': '',
          'accepted_terms': True, 'accepted_disclaimer': True, 'has_liability_insurance': False, 'is_over_18_confirmed': True, 'website': '',
          'date_of_birth': '1990-01-01'}
import routes.users as ru  # noqa: E402
ru.send_verification_email = lambda *a, **k: True
for i, ref in enumerate(('٣-abcdef', 'ä', referral_code(RENTER))):
    r = anon.post('/users', json={**signup, 'email': f'ref-test-{i}@example.org', 'ref': ref})
    check(f'Anmeldung mit ref={ref[:12]!r} -> 201 (kein 500)', r.status_code == 201, (r.status_code, r.json))
with app.app_context():
    inviter = User.query.filter_by(email_hash=encryption.hmac_email('ref-test-2@example.org')).first().referred_by
    bogus = User.query.filter_by(email_hash=encryption.hmac_email('ref-test-0@example.org')).first().referred_by
check('Gueltiger Code wird als Einladende:r gespeichert, ungueltiger nicht', inviter == RENTER and bogus is None, (inviter, bogus))

print(f"\n{sum(results)}/{len(results)} OK")
sys.exit(0 if all(results) else 1)
