"""Altersregeln (2026-10-06, Entscheidung des Nutzers: "okay"). Keine Rechtsberatung.

Hintergrund (CREWKIT_PROJEKTAUFBAU.md 15.3): 7-17-Jaehrige sind beschraenkt geschaeftsfaehig.
Ausleihen mit Haftung/Kaution/Absagegebuehr sind nicht "lediglich rechtlich vorteilhaft" ->
Zustimmung der Eltern noetig; DSGVO Art. 8: unter 16 Zustimmung der Eltern fuer Online-Dienste.

Regeln:
  unter 14  -> kein eigenes Konto (spaeter: Mitglied im Eltern-Konto)
  14-15     -> Konto erst nach Zustimmung der Eltern; keine eigenen Ausleihen (schliessen die Eltern ab)
  16-17     -> Konto nach Zustimmung der Eltern; Ausleihen nur kostenlos und bis Wert-Stufe T1,
               jede verbindliche Ausleihe bestaetigen die Eltern per E-Mail-Link
  unter 18  -> keine eigenen Verleih-Anzeigen (nur Gesuche), kein Anbieter-Konto
Ohne Zustimmung der Eltern sind fuer Minderjaehrige alle schreibenden Aktionen gesperrt
(require_active_permission), Lesen geht.
"""
import hashlib
import secrets
from datetime import datetime

from helpers import calculate_age

T1_MAX_VALUE = 500   # Euro Zeitwert -- entspricht Wert-Stufe T1


def band(person):
    """None (volljaehrig/unbekannt) | 'u14' | '14-15' | '16-17'."""
    age = calculate_age(getattr(person, 'date_of_birth', None)) if person is not None else None
    if age is None or age >= 18:
        return None
    if age < 14:
        return 'u14'
    return '14-15' if age < 16 else '16-17'


def user_of(identity):
    """Nutzerkonto hinter einer Identity (auch ueber das verknuepfte Anbieter-Konto)."""
    from core.collaborators import person_keys
    from models import User
    if not identity or identity.get('role') not in ('user', 'owner'):
        return None
    uid = next((i for t, i in sorted(person_keys(identity.get('role'), identity.get('id'))) if t == 'user'), None)
    return User.query.get(uid) if uid else None


def consent_missing(user):
    return bool(user and band(user) in ('14-15', '16-17') and not user.parental_consent_at)


def write_block_message(user):
    if consent_missing(user):
        return ('Deine Eltern müssen erst zustimmen. Wir haben ihnen eine E-Mail geschickt. '
                'Bis dahin kannst du dich umsehen, aber noch nichts schreiben oder anfragen.')
    return None


def rental_problem(user, equipment):
    """Fehlertext, wenn diese Person (minderjaehrig) dieses Equipment nicht anfragen darf."""
    b = band(user)
    if b is None:
        return None
    if b in ('u14', '14-15'):
        return 'Unter 16 schließen deine Eltern Ausleihen für dich ab.'
    if not user.parental_consent_at:
        return write_block_message(user)
    price = equipment.equipment_price[0] if equipment.equipment_price else None
    if price and any((getattr(price, f) or 0) > 0 for f in ('hourly_rate', 'daily_rate', 'weekly_rate')):
        return 'Mit 16 und 17 kannst du nur kostenlose Angebote ausleihen.'
    value = equipment.estimated_value or equipment.purchase_price or 0
    if (equipment.value_tier or 1) > 1 or value > T1_MAX_VALUE:
        return f'Mit 16 und 17 kannst du Equipment bis {T1_MAX_VALUE} € Wert ausleihen (Stufe T1).'
    return None


def listing_problem(user, intent):
    if band(user) and intent != 'request':
        return 'Verleih-Anzeigen kannst du ab 18 aufgeben. Gesuche („ich suche …“) gehen schon vorher.'
    return None


def new_token():
    token = secrets.token_urlsafe(32)
    return token, hashlib.sha256(token.encode()).hexdigest()


def hash_token(token):
    return hashlib.sha256((token or '').encode()).hexdigest()


def request_consent(user, parent_email, scope='account', agreement=None):
    """Zustimmung anfragen: Eintrag anlegen + E-Mail an die Eltern (best effort)."""
    from config import db
    from core.mail import send_email
    from models import ParentalConsent
    from payments.stripe_provider import FRONTEND_URL
    token, token_hash = new_token()
    consent = ParentalConsent(user_id=user.id, parent_email=parent_email, token_hash=token_hash, scope=scope,
                              agreement_id=agreement.id if agreement else None, created_at=datetime.utcnow())
    db.session.add(consent)
    db.session.flush()
    link = f'{FRONTEND_URL}/eltern/{token}'
    if scope == 'account':
        subject = f'CrewKit: {user.firstName} möchte mitmachen – bitte zustimmen'
        body = (f'Hallo,\n\n{user.firstName} {user.lastName} hat sich bei CrewKit angemeldet, einer Plattform für '
                f'Film-Projekte und das Teilen von Equipment. Weil {user.firstName} noch nicht volljährig ist, brauchen wir '
                f'Ihre Zustimmung.\n\nBitte lesen Sie hier, was das bedeutet, und stimmen Sie zu oder lehnen Sie ab:\n{link}\n\n'
                'Wenn Sie nichts damit zu tun haben, ignorieren Sie diese E-Mail einfach.\n\nIhr CrewKit-Team')
    else:
        subject = f'CrewKit: {user.firstName} möchte etwas ausleihen – bitte bestätigen'
        body = (f'Hallo,\n\n{user.firstName} möchte über CrewKit kostenlos Equipment ausleihen. Bitte prüfen und '
                f'bestätigen Sie die Ausleihe hier:\n{link}\n\nIhr CrewKit-Team')
    send_email(parent_email, subject, body)
    return consent, token
