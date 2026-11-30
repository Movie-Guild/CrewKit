"""Eine Person = Nutzerkonto + Shadow-Owner: Sitzungen, Passwort, Profil-Felder (2026-10-21, GESAMTPRUEFUNG.md F8/F9/F26).

Vorher liefen alle Sitzungen nach "Passwort aendern" oder "Passwort vergessen" weiter -- wer ein Login-Cookie
gestohlen hatte, blieb bis zu 14 Tage drin. Jetzt traegt jedes Konto `sessions_valid_after`; core/session_hooks.py
weist Tokens ab, deren `session_start` davor liegt. Nutzerkonto und Shadow-Owner (gleiche E-Mail) sind EINE Person
und werden immer zusammen behandelt.
"""
from datetime import datetime, timezone

from config import ADMIN_MAX_SESSION_LIFETIME
from flask_jwt_extended import create_access_token, get_jwt, set_access_cookies
from models import EquipmentOwner, User


def person_accounts(account):
    """(user, owner) derselben Person -- ueber den E-Mail-Hash (Shadow-Owner-Muster)."""
    if account is None:
        return None, None
    if not account.email_hash:
        return (account, None) if isinstance(account, User) else (None, account)
    user = account if isinstance(account, User) else User.query.filter_by(email_hash=account.email_hash).first()
    owner = account if isinstance(account, EquipmentOwner) else EquipmentOwner.query.filter_by(email_hash=account.email_hash).first()
    return user, owner


def email_confirmed(account):
    """Darf dieses Konto eine Sitzung haben? (2026-11-06, Entscheidung Gruender: "nur nach Bestaetigung anmelden, vorher kein Zugriff")
    Der Login verweigert unbestaetigte Konten schon (routes/auth.py); core/session_hooks.enforce_confirmed_email wendet dieselbe Regel auf
    JEDES Token an -- aeltere Sitzungen, kuenftige Wege, falsch angelegte Konten.
    - Nutzerkonto: nur mit EIGENER bestaetigter Adresse. Ausnahme Admin: das Bootstrap-Konto (seed_admin.py) lief nie durch eine Mail.
    - Anbieter-Konto: eigene Bestaetigung ODER ein bestaetigtes Nutzerkonto derselben Person (der Shadow-Owner entsteht aus dem bestaetigten
      Nutzerkonto und hat die Spalte selbst nie).
    NIE umgekehrt: eine fremde Registrierung (Nutzerkonto unbestaetigt) erbt nichts von einem bestaetigten Anbieter-Konto."""
    if account is None:
        return False
    if account.email_verified_at:
        return True
    if isinstance(account, User):
        return bool(account.is_admin)
    if not account.email_hash:
        return False
    return User.query.filter(User.email_hash == account.email_hash, User.email_verified_at.isnot(None)).first() is not None


def is_reachable(account):
    """Gibt es diese Person fuer ANDERE? (2026-11-06, Feld-Sonde tools/field_probe.py)
    Nein bei: geloeschtes Konto (anonymisiert) und Adresse nie bestaetigt (F204: unbestaetigte Konten sind unsichtbar). Vorher konnte man an solche
    Konten Nachrichten schreiben (die Antwort nannte sogar den Namen) und sie in Projekte einladen -- die Nachricht kam bei niemandem an.
    Ob das Konto eine Sitzung haben darf, steht in email_confirmed(); System-Konten (Community, Institutionen) sind keine Personen und immer erreichbar."""
    if account is None or getattr(account, 'anonymized_at', None) is not None:
        return False
    if isinstance(account, EquipmentOwner):
        from core.system_accounts import system_kind
        if system_kind(account):
            return True
    return email_confirmed(account)


def revoke_sessions(account, calendar=True):
    """Alle bisherigen Sitzungen der Person beenden. Gibt den Zeitpunkt zurueck (fuer keep_current_session).
    Der Kalender-Link "Meine Drehtage" (core/calendar_feed.py) endet mit: wer mit einem gestohlenen Cookie einen Link erzeugt hat, behielte
    sonst nach Passwort-Aenderung/Abmelden auf allen Geraeten den Zugang. Nur bei der Zwei-Faktor-Einrichtung (calendar=False) bleibt er --
    das ist kein Sicherheitsvorfall. Der Aufrufer committet."""
    now = datetime.utcnow()
    for acc in person_accounts(account):
        if acc is not None:
            acc.sessions_valid_after = now
            if calendar and isinstance(acc, User):
                from core.calendar_feed import revoke
                revoke(acc.id, commit=False)
    return now


def session_revoked(account, session_start):
    """True, wenn das Token vor dem letzten "Sitzungen beenden" ausgestellt wurde."""
    valid_after = getattr(account, 'sessions_valid_after', None)
    if not valid_after:
        return False
    return session_start is None or session_start < valid_after.replace(tzinfo=timezone.utc).timestamp()


def keep_current_session(response, identity, since):
    """Die aktuelle Sitzung weiterfuehren: neues Token mit Start nach `since` (Zwei-Faktor-Claim bleibt)."""
    claims = get_jwt()
    start = since.replace(tzinfo=timezone.utc).timestamp() + 0.001
    token = create_access_token(identity=identity, additional_claims={'session_start': start, 'mfa': bool(claims.get('mfa'))},
                                expires_delta=ADMIN_MAX_SESSION_LIFETIME if identity.get('role') == 'admin' else None)
    set_access_cookies(response, token)
    return response


def set_password(account, new_password):
    """Neues Passwort fuer die Person setzen -- auf Nutzerkonto UND Shadow-Owner. Vorher aenderte "Passwort aendern" nur
    das eine Konto; mit dem alten Passwort kam man ueber das andere weiter rein (Login faellt auf das Anbieter-Konto zurueck)."""
    for acc in person_accounts(account):
        if acc is not None:
            acc.password_hash = new_password


# Profil-Felder, die bei Nutzerkonto und Shadow-Owner gleich sein muessen (2026-10-21, GESAMTPRUEFUNG F26). Vorher war das
# Anbieter-Konto eine Kopie vom Zeitpunkt der ersten Anzeige: spaetere Profil-Aenderungen (Name, Foto, Telefon "versteckt",
# Urlaubsmodus ...) kamen bei den Anzeigen nie an -- dort steht das Anbieter-Konto.
PERSON_FIELDS = (
    'firstName', 'lastName', 'phone', 'bio', 'profession', 'country', 'state', 'city', 'address', 'address_line_2',
    'postal_code', 'profileImage', 'date_of_birth', 'phone_visibility', 'email_visibility', 'address_visibility',
    'mobility_visibility', 'location_public', 'active_radius', 'available_abroad', 'available_days', 'available_from',
    'available_note', 'has_car', 'has_drivers_license', 'has_liability_insurance', 'on_vacation', 'notify_new_request_email',
    'awards_opt_out', 'guest_preview_opt_in',
)


def _stamp_guest_preview(account):
    """Einwilligung "in der Gaeste-Vorschau zeigen": Zeitpunkt merken, beim Ausschalten loeschen (Nachweis nach Art. 7 DSGVO)."""
    if account is None:
        return
    from core.guest_preview import clear_cache
    clear_cache()   # an-/ausgeschaltet: sofort neu berechnen (andere Gunicorn-Worker hoechstens 60 s spaeter)
    if account.guest_preview_opt_in and not account.guest_preview_at:
        from datetime import datetime
        account.guest_preview_at = datetime.utcnow()
    elif not account.guest_preview_opt_in:
        account.guest_preview_at = None


def sync_person(account):
    """Gemeinsame Felder vom gerade geaenderten Konto auf das verknuepfte Konto uebertragen (ohne commit)."""
    _stamp_guest_preview(account)
    user, owner = person_accounts(account)
    if user is None or owner is None:
        return
    src, dst = (user, owner) if account is user else (owner, user)
    for field in PERSON_FIELDS:
        if getattr(dst, field) != getattr(src, field):
            setattr(dst, field, getattr(src, field))
    _stamp_guest_preview(dst)


def confirm_identity(account, kind, data):
    """Fuer folgenschwere Schritte (Konto loeschen): Passwort und -- wenn eingerichtet -- Code aus der Authenticator-App.
    Gibt None zurueck oder (fehler_dict, status). 2026-10-21 (GESAMTPRUEFUNG F34): vorher reichte eine offene Sitzung."""
    from config import db
    from core import two_factor as tf
    data = data if isinstance(data, dict) else {}   # Liste/Zahl als Inhalt -> wie leer (2026-11-04)
    if not account.authenticate(data.get('password') or ''):
        text = "Passwort stimmt nicht." if data.get('password') else "Bitte gib zur Bestätigung dein Passwort ein."
        return {"error": text, "needs_password": True}, 400
    row = tf.row_for(kind, account.id)
    if row and row.enabled_at:
        ok, err = tf.check_code(row, data.get('code'))
        db.session.commit()   # Fehlversuche zaehlen
        if not ok:
            return {"error": err if data.get('code') else "Bitte gib auch den Code aus deiner Authenticator-App ein.",
                    "needs_code": True}, 400
    return None
