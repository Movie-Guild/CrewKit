"""Wer ist eingeloggt, und darf diese Person das? Identitaet aus dem Login-Token, Admin-Pflicht, Anbieter-Konto (inkl. Shadow-Owner) und Parteien einer Ausleihe. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
import json
from datetime import datetime, timezone
from encryption import hmac_email
from flask import jsonify, make_response
from flask_jwt_extended import get_jwt_identity, jwt_required, verify_jwt_in_request
from functools import wraps
from models import EquipmentOwner, User
# --- Ende Importe ---


# Helper function to deserialize JWT identity
def get_current_user_identity():
    """Get and deserialize JWT identity (handles JSON string format)"""
    identity = get_jwt_identity()
    if isinstance(identity, str):
        return json.loads(identity)
    return identity

def get_optional_viewer():
    """Wie get_current_user_identity(), aber OHNE Login zu erzwingen -- fuer Endpoints,
    die fuer Gaeste UND eingeloggte Nutzer erreichbar sein muessen (z.B. oeffentliche
    Projekte), aber trotzdem wissen muessen, WER (falls jemand) gerade zuschaut.
    Gibt (None, None) zurueck, wenn kein/ein ungueltiges Token vorliegt."""
    try:
        verify_jwt_in_request(optional=True)
    except Exception:
        return None, None
    identity = get_current_user_identity()
    if not identity:
        return None, None
    return identity.get('id'), identity.get('role')

def admin_required():
    """Decorator that requires admin role in JWT identity"""
    def wrapper(fn):
        @wraps(fn)
        @jwt_required()
        def decorated(*args, **kwargs):
            identity = get_current_user_identity()
            if identity.get('role') != 'admin':
                return make_response(jsonify({"error": "Admin-Berechtigung erforderlich"}), 403)
            return fn(*args, **kwargs)
        return decorated
    return wrapper

def can_manage_equipment(identity, equipment):
    """Ob die aktuelle Identity dieses Equipment verwalten darf (bearbeiten,
    loeschen, Preis setzen, Bilder verwalten, featuren): Admin, der direkte
    Owner-Account, ODER ein User ueber seinen verknuepften Shadow-Owner-Account
    (gleiche E-Mail, siehe UserBecomeOwner/is_own_shadow_owner in Equipments.post).
    2026-09-25 gefunden: acht Endpoints pruefen NUR role=='owner', nicht den
    Shadow-Owner-Fall -- ein User, der gerade zum ersten Mal 'Anzeige aufgeben'
    genutzt hat (und dabei automatisch einen Shadow-Owner bekommt), bleibt aber
    unter seiner eigenen 'user'-Session und wurde dadurch z.B. bei /equipment/price
    mit 403 abgewiesen, obwohl die Anzeige gerade eben erfolgreich unter genau
    diesem Account angelegt wurde. Live im Browser reproduziert (Neuregistrierung
    -> erste Anzeige -> Preis setzen schlug fehl)."""
    if identity.get('role') == 'admin':
        return True
    if getattr(equipment, 'is_community_owned', False):
        # Community-Drehorte (2026-10-06, core/community.py): nur Admins und Personen mit hohem
        # Community-Score -- auch die Person, die den Ort uebergeben hat, nur mit genug Punkten.
        from core.community import is_trusted
        return is_trusted(identity)
    if getattr(equipment, 'org_id', None):
        # Institutions-Equipment (core/orgs.py): Manager:innen, Admins, Gruender:in
        from core.orgs import is_manager
        from models import Organization
        return is_manager(Organization.query.get(equipment.org_id), identity)
    if identity.get('role') == 'owner' and identity.get('id') == equipment.owner_id:
        return True
    if identity.get('role') == 'user':
        requesting_user = User.query.get(identity.get('id'))
        target_owner = EquipmentOwner.query.get(equipment.owner_id)
        if requesting_user and target_owner and requesting_user.email == target_owner.email:
            return True
    return False

def _new_session_claims(mfa=False):
    """Zeitstempel des ORSPRUENGLICHEN Logins als JWT-Claim -- wandert bei jeder
    stillen Token-Verlaengerung (siehe refresh_expiring_jwts) unveraendert mit,
    damit MAX_SESSION_LIFETIME eine echte Obergrenze durchsetzen kann statt einer
    Sitzung, die sich durch blosse Aktivitaet unbegrenzt selbst verlaengert.
    mfa (2026-10-20): Login mit Code aus der Authenticator-App -- Pflicht fuer Admin-Tokens (core/session_hooks.py)."""
    return {'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': bool(mfa)}

def resolve_my_owner_id(identity):
    """Owner-ID der aktuellen Identity: direkt, wenn role=='owner', sonst ueber den
    verknuepften Shadow-Owner-Account (gleiche E-Mail, siehe UserBecomeOwner), sonst
    None (z.B. ein 'user'-Account, der noch nie 'Anzeige aufgeben' genutzt hat).
    Gebraucht, weil mehrere Endpoints (z.B. MyEquipmentList) bisher NUR role=='owner'
    pruefen und dadurch fuer den (haeufigen) Shadow-Owner-Fall leer/leer 403en."""
    if identity.get('role') == 'owner':
        return identity.get('id')
    if identity.get('role') == 'user':
        user = User.query.get(identity.get('id'))
        if user and user.email_hash:
            owner = EquipmentOwner.query.filter_by(email_hash=user.email_hash).first()
            return owner.id if owner else None
    return None

def agreement_parties(identity, agreement):
    """(is_renter, is_owner) fuer eine Ausleih-Vereinbarung -- is_owner INKLUSIVE
    verknuepftem Shadow-Owner (resolve_my_owner_id). 2026-09-30: bisher pruefte jede
    Stelle 'role == "owner" and agreement.owner_id == id' -- ein normales Nutzerkonto,
    das per "Anzeige aufgeben" automatisch einen Shadow-Owner bekommt (der Normalfall!),
    konnte Anfragen fuer die EIGENEN Anzeigen dadurch weder sehen noch annehmen.
    Zwei Stellen (DamageClaims/ConditionReports GET) verglichen sogar nur die nackte ID
    ohne Rolle -- User 1 konnte so Vorgaenge des fremden Owners 1 lesen."""
    is_renter = identity.get('role') == 'user' and agreement.user_id == identity.get('id')
    is_owner = agreement.owner_id is not None and resolve_my_owner_id(identity) == agreement.owner_id
    if not is_owner and agreement.owner_id is not None:
        # Institutionen (2026-10-06, core/orgs.py): Manager:innen handeln fuer das Institutions-Konto
        from core.orgs import managed_owner_ids
        is_owner = agreement.owner_id in managed_owner_ids(identity)
    return is_renter, is_owner

def agreement_side(identity, agreement):
    """'user' (Mieter:in), 'owner' (Anbieter:in, auch ueber Shadow-Owner) oder None.
    Fuer Aktionen, bei denen der Server die Seite selbst bestimmt (Rueckgabe, Schaden,
    Zustandsbericht). Wer beides waere (eigene Anzeige selbst gemietet), handelt als Mieter:in."""
    is_renter, is_owner = agreement_parties(identity, agreement)
    return 'user' if is_renter else 'owner' if is_owner else None

def identity_manages_owner_account(identity, owner_id):
    """Wie can_manage_equipment(), aber auf Owner-Account-Ebene statt pro Anzeige --
    fuer Aktionen, die ALLE Anzeigen eines Anbieters auf einmal betreffen (siehe
    EquipmentAddressSync unten), wo eine Pruefung pro einzelner Anzeige unnoetig waere."""
    if identity.get('role') == 'admin':
        return True
    if identity.get('role') == 'owner':
        return identity.get('id') == owner_id
    if identity.get('role') == 'user':
        owner = EquipmentOwner.query.get(owner_id)
        requesting_user = User.query.get(identity.get('id'))
        return bool(owner and requesting_user and owner.email == requesting_user.email)
    return False

def _find_accounts_by_email(email):
    """Liefert (user, owner) fuer eine E-Mail -- beide koennen existieren (Shadow-
    Owner-Muster, siehe CREWKIT_CORE.md), beide sollen bei einem Passwort-Reset
    dieselbe neue Passphrase bekommen, damit sie nicht auseinanderlaufen (sie
    hatten beim Anlegen des Shadow-Owners denselben _password_hash)."""
    email_hash = hmac_email(email)
    user = User.query.filter(User.email_hash == email_hash).first()
    owner = EquipmentOwner.query.filter(EquipmentOwner.email_hash == email_hash).first()
    return user, owner

def _actor_ids(identity):
    """(user_id, owner_id) fuer die eingeloggte Person -- genau eines ist gesetzt."""
    if identity.get('role') == 'owner':
        return None, identity.get('id')
    return identity.get('id'), None
