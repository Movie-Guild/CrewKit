#!/usr/bin/env python3
"""Setzt die LOKALEN Test-Konten auf einen bekannten Stand -- 2026-09-30.

Wozu? tools/smoke_test.py meldet sich mit festen Test-Konten an (siehe TEST-ACCOUNTS
in CREWKIT_CORE.md). Mit der Zeit driften deren Daten weg (Passwort in einer
Session geaendert, E-Mail seit 2026-09-29 Pflicht-bestaetigt, ...) und der Test
schlaegt dann aus Datengruenden fehl statt wegen echter Fehler. Dieses Skript
setzt nur diese Konten zurueck: Passwort, E-Mail-Bestaetigung, keine Sperre.

NUR LOKAL: bricht ab, sobald es nach Produktion aussieht (USE_HTTPS=true, wie auf
example.org, oder Server-Pfad /opt/crewkit vorhanden).

Aufruf (im Ordner server/):  ./venv/bin/python reset_local_test_accounts.py
"""
import os
import sys
from datetime import datetime

if os.getenv('USE_HTTPS', '').strip().lower() in ('true', '1', 'yes', 'on') or os.path.exists('/opt/crewkit'):
    sys.exit("Abbruch: sieht nach Produktion aus -- dieses Skript ist nur fuer die lokale Entwicklung.")

from config import app  # noqa: E402  (laedt .env.local -- danach nochmal pruefen)
from models import db, User, EquipmentOwner  # noqa: E402
from encryption import hmac_email  # noqa: E402

if app.config.get('JWT_COOKIE_SECURE'):
    sys.exit("Abbruch: HTTPS-Modus aktiv -- sieht nach Produktion aus.")

TEST_PASSWORD = 'nur-lokal-123'  # bewusst schwach: nur lokale Wegwerf-Konten, siehe CREWKIT_CORE.md
ACCOUNTS = [
    (EquipmentOwner, 'max@test.example'),
    (User, 'anna@test.example'),
    # Lokales Admin-Konto (fuer Browser-Tests der Admin-Ansichten, z. B. Meldungen) --
    # live gibt es dieses Passwort NICHT, dort setzt ADMIN_BOOTSTRAP_PASSWORD das Passwort.
    (User, 'admin@admin.example'),
    # Testwelt (seed_rental_world.py)
    (User, 'jonas@test.example'), (EquipmentOwner, 'jonas@test.example'),
    (User, 'mia@test.example'), (EquipmentOwner, 'mia@test.example'),
    (User, 'paul@test.example'),
    (User, 'sara@test.example'), (EquipmentOwner, 'sara@test.example'),
    (User, 'tim@test.example'), (EquipmentOwner, 'tim@test.example'),
]

with app.app_context():
    for Model, email in ACCOUNTS:
        account = Model.query.filter_by(email_hash=hmac_email(email)).first()
        if not account:
            print(f"  fehlt: {email} ({Model.__name__}) -- mit seed_complete_profiles.py anlegen")
            continue
        account.password_hash = TEST_PASSWORD
        account.email_verified_at = account.email_verified_at or datetime.utcnow()
        account.is_account_locked = False
        account.account_locked_until = None
        print(f"  zurueckgesetzt: {email} ({Model.__name__} #{account.id})")
    # Test-Personen, mit denen die Pruefreihen per Token arbeiten (Mobile, Test, Lena): seit 2026-11-06 gilt die E-Mail-Bestaetigung fuer JEDE Sitzung
    # (core/session_hooks.enforce_confirmed_email) -- ohne Bestaetigung weist der Server ihre Tokens ab. Nur die Bestaetigung, kein Passwort.
    # "Unverified" (unverified-test-30@example.com) bleibt absichtlich unbestaetigt.
    for email in ('mobiletest@example.com', 'verschluesselungstest@konto.example', 'lena.testcrew@konto.example'):
        person = User.query.filter_by(email_hash=hmac_email(email)).first()
        if person and not person.email_verified_at:
            person.email_verified_at = datetime.utcnow()
            print(f"  bestaetigt: {email} (Nutzer #{person.id})")
    db.session.commit()
print("Fertig.")
