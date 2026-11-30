"""E-Mail-Adresse sicher aendern (2026-10-16, CREWKIT_PROJEKTAUFBAU.md 20.2).

Vorher: Der Profil-PATCH (/user/<id>, /equipment_owner/<id>) setzte eine neue E-Mail sofort, ohne
Passwort und ohne Bestaetigung. Nutzerkonto und Anbieter-Konto derselben Person sind aber NUR ueber
die gleiche E-Mail verknuepft (email_hash, siehe resolve_my_owner_id in core/identity.py). Wer seine
E-Mail auf die Adresse eines fremden Anbieters aenderte, bekam damit dessen Anzeigen und Ausleihen
(lokal nachgestellt: fremde Anzeige umbenannt). Mit gestohlener Sitzung ging ausserdem: E-Mail
aendern -> Passwort zuruecksetzen -> Konto dauerhaft uebernommen.

Jetzt:
1. Neue E-Mail nur mit dem aktuellen Passwort.
2. Die Adresse darf zu keinem anderen Konto gehoeren (Nutzer- und Anbieter-Tabelle).
3. Die Aenderung gilt erst, wenn die Person den Link in der Mail an die NEUE Adresse oeffnet.
   Die alte Adresse bekommt einen Hinweis. Ein verknuepftes Konto (Shadow-Owner) zieht mit,
   damit die Verknuepfung bleibt.
"""
import re
from config import db
from core.mail import create_verification_token, find_verification_token, send_email, send_security_notice_email
from datetime import datetime
from encryption import hmac_email
from models import EquipmentOwner, User, VerificationToken
from payments.stripe_provider import FRONTEND_URL
from core.inputs import clean_text

PURPOSE = 'email_change'
LINK_TTL_HOURS = 24
_EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
_INVISIBLE = {'Cc', 'Cf', 'Cs', 'Co', 'Zl', 'Zp', 'Zs'}   # Steuer-/Formatzeichen (z. B. Zero-Width-Space), Trenner


def normalize_email(text):
    """NFKC-Form ohne Rand-Leerzeichen (2026-11-04): gleiche Adresse = gleicher Text, egal wie die Tastatur Umlaute schickt."""
    import unicodedata
    return unicodedata.normalize('NFKC', str(text or '')).strip()


def is_valid_email(text):
    """Grobe Form (name@domain.tld), hoechstens 254 Zeichen, KEINE unsichtbaren Zeichen: "alex@example.org\u200b" waere sonst ein zweites, gleich aussehendes
    Konto (und der Hash ist anders)."""
    import unicodedata
    return bool(isinstance(text, str) and len(text) <= 254 and _EMAIL_RE.match(text) and not any(unicodedata.category(c) in _INVISIBLE for c in text))


def _other_model(entity):
    return EquipmentOwner if isinstance(entity, User) else User


def linked_partner(entity):
    """Das Konto in der anderen Tabelle mit derselben E-Mail (Nutzer <-> Anbieter), oder None."""
    if not entity.email_hash:
        return None
    return _other_model(entity).query.filter_by(email_hash=entity.email_hash).first()


def _in_use_by_other(new_hash, entity):
    same = type(entity).query.filter(type(entity).email_hash == new_hash, type(entity).id != entity.id).first()
    other = _other_model(entity).query.filter_by(email_hash=new_hash).first()
    return bool(same or other)


def check_email_change(entity, data):
    """Prueft eine E-Mail-Aenderung aus dem Profil-PATCH, OHNE etwas zu speichern.
    Rueckgabe (fehler, neue_email): fehler ist (body, status) oder None; neue_email ist None,
    wenn sich die Adresse nicht aendert (das Formular schickt die E-Mail immer mit)."""
    new_email = clean_text(data.get('email'))
    if not new_email or hmac_email(new_email) == entity.email_hash:
        return None, None
    password = data.get('current_password') or ''
    if not password or not entity._password_hash or not entity.authenticate(password):
        return ({"error": "Bitte gib zum Ändern der E-Mail dein aktuelles Passwort ein.",
                 "needs_password": True}, 400), None
    new_email = normalize_email(new_email)
    if not is_valid_email(new_email):
        return ({"error": "Das ist keine gültige E-Mail-Adresse."}, 400), None
    if _in_use_by_other(hmac_email(new_email), entity):
        return ({"error": "Diese E-Mail-Adresse gehört schon zu einem anderen Konto."}, 400), None
    return None, new_email


def start_email_change(entity, new_email):
    """Link an die neue Adresse schicken, Hinweis an die alte. Aendert die E-Mail noch NICHT."""
    is_user = isinstance(entity, User)
    vt = create_verification_token(user_id=entity.id if is_user else None,
                                   owner_id=None if is_user else entity.id,
                                   purpose=PURPOSE, target_value=new_email, ttl_hours=LINK_TTL_HOURS)
    url = f"{FRONTEND_URL}/email-bestaetigen/{vt.raw_token}"
    send_email(new_email, "Bitte bestätige deine neue E-Mail-Adresse — CrewKit", (
        f"Hallo {entity.firstName},\n\n"
        f"du möchtest bei CrewKit diese E-Mail-Adresse nutzen. Bitte bestätige das mit diesem Link:\n\n"
        f"{url}\n\n"
        f"Der Link ist {LINK_TTL_HOURS} Stunden gültig. Bis dahin gilt deine bisherige Adresse.\n\n"
        f"Falls du das nicht warst, ignoriere diese E-Mail einfach."))
    send_security_notice_email(entity.email, entity.firstName, 'email_change_requested')


def confirm_email_change(token):
    """Link aus der Mail: neue Adresse uebernehmen. Rueckgabe (body, status)."""
    vt = find_verification_token(token, PURPOSE)
    if not vt:
        return {"error": "Ungültiger Bestätigungslink."}, 400
    if vt.used_at:
        return {"error": "Dieser Link wurde bereits verwendet."}, 400
    if vt.expires_at < datetime.utcnow():
        return {"error": "Dieser Link ist abgelaufen. Bitte ändere die E-Mail im Profil noch einmal."}, 400
    entity = User.query.get(vt.user_id) if vt.user_id else EquipmentOwner.query.get(vt.owner_id) if vt.owner_id else None
    if not entity or getattr(entity, 'anonymized_at', None):
        return {"error": "Konto nicht gefunden."}, 404
    new_email = vt.target_value
    partner = linked_partner(entity)
    new_hash = hmac_email(new_email)
    # Nochmal pruefen: in der Zwischenzeit kann sich jemand mit der Adresse registriert haben.
    if _in_use_by_other(new_hash, entity) and not (partner and partner.email_hash == new_hash):
        vt.used_at = datetime.utcnow()
        db.session.commit()
        return {"error": "Diese E-Mail-Adresse gehört inzwischen zu einem anderen Konto."}, 400
    old_email, now = entity.email, datetime.utcnow()
    entity.email = new_email
    entity.email_verified_at = now
    if partner:
        partner.email = new_email
    # Offene Links zum Passwort-Zuruecksetzen gingen an die alte Adresse -- ab jetzt ungueltig.
    for account in ((entity, partner) if partner else (entity,)):
        col = VerificationToken.user_id if isinstance(account, User) else VerificationToken.owner_id
        for open_vt in VerificationToken.query.filter(col == account.id, VerificationToken.used_at.is_(None),
                                                      VerificationToken.purpose.in_(('password_reset', PURPOSE))).all():
            open_vt.used_at = now
    vt.used_at = now
    db.session.commit()
    send_security_notice_email(old_email, entity.firstName, 'email_changed')
    return {"message": "Deine neue E-Mail-Adresse ist bestätigt und gilt ab sofort."}, 200
