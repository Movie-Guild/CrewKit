"""Wer darf ein Profil ueber /user/<id> bzw. /equipment_owner/<id> aendern oder loeschen, und welche
Felder sind dort tabu (2026-10-16, CREWKIT_PROJEKTAUFBAU.md 20.2).

Vorher durfte JEDE Person mit Admin-Rolle fremde Profile aendern und loeschen -- auch die E-Mail
eines Super-Admins (danach Passwort zuruecksetzen = Super-Admin uebernommen) und ohne Eintrag im
Admin-Protokoll. Die Admin-Oberflaeche nutzt diese Routen nicht, sondern /admin/user/... und
/admin/owner/... (dort mit Super-Admin-Pruefung und Protokoll). Darum jetzt: nur die Person selbst.

Ausserdem war die Sperrliste zu kurz: Wer eine Aktivitaetssperre hatte, konnte sie per
{"is_activity_restricted": false} selbst aufheben; Zeitstempel, Einwilligungen, Profilaufrufe usw.
liessen sich frei setzen. Felder hier werden im Profil-PATCH still ignoriert (das Formular schickt
immer das ganze Profil mit, darum kein Fehler).
"""
from core.uploads import is_own_image_url

PROFILE_PATCH_BLOCKED = {
    # Konto und Anmeldung
    'id', '_password_hash', 'email', 'email_hash', 'email_verified_at', 'is_profile_active',
    'is_admin', 'is_super_admin', 'stripe_id', 'last_login_at', 'created_at',
    # "Ueberall abmelden"-Zeitpunkt (core/sessions.py): Text gab 500 (SQLite will ein Datum), null hob eine Abmeldung auf (Mass-Assignment-Pruefung 6.11.2026, F228)
    'sessions_valid_after',
    # Sperren (nur Admin, routes/admin.py)
    'is_account_locked', 'account_locked_until', 'account_locked_reason', 'account_locked_at',
    'is_activity_restricted', 'activity_restricted_until', 'activity_restricted_reason', 'activity_restricted_at',
    # Loeschung (nur ueber DELETE, core/account_deletion.py)
    'deletion_requested_at', 'anonymized_at', 'deletion_warned_at',
    # Einwilligungen und Alter (nur bei der Registrierung)
    'accepted_terms_at', 'accepted_disclaimer_at', 'parental_consent_at', 'is_over_18_confirmed',
    # vom System gezaehlt
    'profile_view_count', 'last_profile_reminder_at', 'referred_by', 'guest_preview_at',
}


WEEKDAYS = ('mo', 'di', 'mi', 'do', 'fr', 'sa', 'so')


# Laengen fuer Textfelder (2026-10-21, GESAMTPRUEFUNG B1): vorher ohne Grenze (Registrierung und Profil-PATCH) --
# ein Name mit 100 000 Zeichen oder Zeilenumbruechen landete so in Listen, Karten und Mails.
TEXT_LIMITS = {
    'firstName': 60, 'lastName': 60, 'profession': 100, 'bio': 2000, 'phone': 40, 'country': 60, 'state': 80,
    'city': 80, 'address': 150, 'address_line_2': 100, 'postal_code': 10, 'website': 200, 'instagram': 100,
    'usage_purposes': 300,
}
MULTILINE = ('bio',)
VISIBILITY_FIELDS = ('phone_visibility', 'email_visibility', 'address_visibility', 'mobility_visibility')
VISIBILITY_LEVELS = ('private', 'collaborators', 'members', 'public')


def _column_accepts(column, value):
    """Passt der Wert zum Spaltentyp? (2026-11-04, Randfall-Sonde: eine Liste oder ein Objekt als Wert, None in einer Pflicht-Spalte oder Text in
    einer Zahl-Spalte endeten in IntegrityError/StatementError = 500.) Nur Einzelwerte; Zahlen als Text wie "5" bleiben erlaubt (Formulare)."""
    import re
    import sqlalchemy as sa
    if value is None:
        return bool(column.nullable)
    kind = getattr(column.type, 'impl', column.type)   # EncryptedString u. a. sind TypeDecorator ueber String
    if isinstance(kind, sa.Boolean):
        return isinstance(value, bool)
    if isinstance(kind, sa.Integer):
        return (isinstance(value, int) and not isinstance(value, bool) and abs(value) <= 2 ** 31 - 1) or \
            (isinstance(value, str) and re.fullmatch(r'-?[0-9]{1,9}', value.strip()) is not None)   # nur ASCII-Ziffern: "٣" (arabisch) passt zu \d, bliebe aber als Text in der Zahl-Spalte
    if isinstance(kind, (sa.Float, sa.Numeric)):
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if isinstance(kind, (sa.Date, sa.DateTime)):
        return isinstance(value, str)   # Datum als Text (clean_value prueft das Format fuer die Verfuegbarkeit)
    return isinstance(value, (str, int, float)) and not isinstance(value, bool)


def is_text_like(value):
    """Textfelder (Name, Adresse ...) nehmen Text, Zahlen und leere Werte -- nie Liste, Objekt oder Ja/Nein: clean_value macht daraus sonst per
    str() den Namen "[1]" oder "{'a': 1}" (Registrierung, Adresse auf alle Anzeigen; F233). Der Profil-PATCH prueft das ueber patch_value_allowed."""
    return not isinstance(value, (list, dict, bool))


def patch_value_allowed(key, value, column=None):
    """Profilbild nur aus eigenem Upload (core/uploads.py, 2026-10-16) -- sonst laedt jeder Profilaufruf ein
    fremdes Bild (IP-Adresse an Dritte). Wie die Sperrliste: still ignorieren, das alte Bild bleibt.
    Sichtbarkeit nur bekannte Stufen, Radius 0-1000 km (2026-10-21). Mit `column`: Wert muss zum Spaltentyp passen (2026-11-04)."""
    if isinstance(value, (list, dict)):
        return False
    if column is not None and not _column_accepts(column, value):
        return False
    if key in ('firstName', 'lastName') and not (isinstance(value, str) and value.strip()):   # Vor-/Nachname bleiben Pflicht (leer/None machte das Konto namenlos)
        return False
    if key == 'profileImage':
        return is_own_image_url(value)
    if key in AVAILABILITY_FIELDS:
        return clean_value(key, value)[0]
    if key in VISIBILITY_FIELDS:
        return value in VISIBILITY_LEVELS
    if key in BOOL_FIELDS:   # nur Ja/Nein (2026-10-28): vorher kam z. B. "ja" als Text bis zur Datenbank -> 500
        return isinstance(value, bool)
    if key == 'active_radius':
        try:
            return 0 <= int(value) <= 1000
        except (TypeError, ValueError):
            return False
    return True


AVAILABILITY_FIELDS = ('available_days', 'available_from', 'available_note')
BOOL_FIELDS = ('available_abroad', 'location_public', 'has_car', 'has_drivers_license', 'has_liability_insurance',
               'notify_new_request_email', 'awards_opt_out', 'guest_preview_opt_in')


def clean_value(key, value):
    """(ok, Wert fuer die Spalte). Verfuegbarkeit (2026-10-20): Tage nur aus WEEKDAYS, Datum JJJJ-MM-TT, Notiz max. 120."""
    from datetime import date
    if key in TEXT_LIMITS:
        if value is None:
            return True, None
        text = str(value)
        text = text.strip() if key in MULTILINE else ' '.join(text.split())   # einzeilig: keine Umbrueche/Tabs
        return True, text[:TEXT_LIMITS[key]]
    if key == 'active_radius' and value is not None:   # immer als Zahl speichern (auch aus "25")
        try:
            return True, int(str(value).strip())
        except ValueError:
            return False, None
    if key not in AVAILABILITY_FIELDS:
        return True, value
    if value in (None, ''):
        return True, None
    if key == 'available_days':
        days = [d.strip().lower() for d in str(value).split(',') if d.strip()]
        if not days or any(d not in WEEKDAYS for d in days):
            return False, None
        return True, ','.join(d for d in WEEKDAYS if d in days)
    if key == 'available_from':
        try:
            return True, date.fromisoformat(str(value)[:10])
        except ValueError:
            return False, None
    text = ' '.join(str(value).split())
    return (len(text) <= 120), text


def is_account_holder(identity, kind, account_id):
    """kind 'user': Nutzerkonto (Rolle 'user' oder 'admin' -- Admins sind Nutzerkonten);
    kind 'owner': Anbieter-Konto mit Rolle 'owner'."""
    role = identity.get('role')
    roles = ('user', 'admin') if kind == 'user' else ('owner',)
    return role in roles and identity.get('id') == account_id
