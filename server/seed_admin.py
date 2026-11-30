"""
Create admin user or promote existing user to admin.

Usage: ADMIN_BOOTSTRAP_PASSWORD='...' python seed_admin.py
Pflicht seit 2026-10-15: ADMIN_BOOTSTRAP_EMAIL (eine Adresse auf einer EIGENEN Domain, z. B. @example.org).
Das fruehere Standard-Postfach admin@admin.example liegt auf einer fremden Domain -> nie wieder benutzen.

Sicherheits-Hinweis 2026-09-29: Vorher stand hier ein fest einprogrammiertes
Passwort -- das war live auf der Produktion nutzbar UND fuer
jeden mit Lesezugriff auf dieses (Git-)Repo sichtbar. Passwort kommt jetzt
ausschliesslich aus einer Umgebungsvariable, landet also nie im Code.
"""
import os
from models import db, User
from encryption import hmac_email
from config import app

with app.app_context():
    admin_email = (os.environ.get('ADMIN_BOOTSTRAP_EMAIL') or '').strip().lower()
    if not admin_email or admin_email.endswith('@admin.example'):
        raise SystemExit(
            "ADMIN_BOOTSTRAP_EMAIL fehlt oder liegt auf admin.example (fremde Domain). Beispiel:\n"
            "  ADMIN_BOOTSTRAP_EMAIL='admin@example.org' ADMIN_BOOTSTRAP_PASSWORD='...' python seed_admin.py"
        )
    password = os.environ.get('ADMIN_BOOTSTRAP_PASSWORD')
    if not password:
        raise SystemExit(
            "ADMIN_BOOTSTRAP_PASSWORD ist nicht gesetzt. Beispiel:\n"
            "  ADMIN_BOOTSTRAP_PASSWORD='...' python seed_admin.py"
        )
    from core.passwords import password_problem
    problem = password_problem(password, admin_email)
    if problem:
        raise SystemExit(f"ADMIN_BOOTSTRAP_PASSWORD: {problem}")

    existing = User.query.filter_by(email_hash=hmac_email(admin_email)).first()

    if existing:
        existing.is_admin = True
        existing.password_hash = password
        db.session.commit()
        print(f"Benutzer {existing.firstName} {existing.lastName} ({admin_email}) zum Admin befördert, Passwort gesetzt.")
    else:
        admin = User(
            firstName='Admin',
            lastName='CrewKit',
            email=admin_email,
            phone='',
            profession='Plattform-Administrator',
            city='Berlin',
            state='Berlin',
            country='Deutschland',
            postal_code='10115',
        )
        admin.password_hash = password
        admin.is_admin = True
        db.session.add(admin)
        db.session.commit()
        print(f"Admin-Benutzer erstellt: {admin_email}")
