"""Anmeldung & Konto-Zugang: Login, Logout, Sitzungspruefung, E-Mail-Bestaetigung, Passwort vergessen/zuruecksetzen/aendern. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
from config import ADMIN_MAX_SESSION_LIFETIME, account_key, api, app, db, limiter
from core import two_factor
from core.identity import _find_accounts_by_email, _new_session_claims, get_current_user_identity
from core.mail import create_verification_token, find_verification_token, send_email, send_security_notice_email, send_verification_email
from core.notifications import create_notification
from core.email_change import confirm_email_change
from core.passwords import password_problem
from core.profile_fields import is_account_holder
from core.restrictions import _restriction_message, account_is_locked
from core.sessions import keep_current_session, revoke_sessions, set_password
from datetime import datetime, timedelta
from encryption import hmac_email
from flask import jsonify, make_response, request
from flask_jwt_extended import create_access_token, jwt_required, set_access_cookies, unset_jwt_cookies
from flask_restful import Resource
from models import EquipmentOwner, User, VerificationToken
from payments.stripe_provider import FRONTEND_URL
from core.inputs import clean_text
# --- Ende Importe ---


def locked_response(account, kind):
    """403 mit Sperr-Grund und Bezug fuer den Widerspruch -- oder None. Erst nach richtigem Passwort."""
    if not account_is_locked(account):   # 2026-10-16: auch Admins -- sonst Admin-Bereich mit lauter 403 (session_hooks.py)
        return None
    msg = _restriction_message("Dein Konto wurde gesperrt.", account.account_locked_reason, account.account_locked_until)
    # reference: Bezug fuer den Widerspruch (Login-Seite verlinkt /contact/us?bezug=...)
    return make_response(jsonify({"error": msg, "locked": True, "reference": f'{kind}:{account.id}'}), 403)


def complete_login(account, kind, mfa=False, extra=None):
    """Letzter Schritt jedes Logins (nur Passwort bzw. Passwort + Code aus der App, routes/two_factor.py): Sitzung ausstellen.
    mfa=True steht als Claim im Token; Admin-Tokens ohne mfa weist core/session_hooks.py ab, Admin-Sitzungen enden nach
    ADMIN_MAX_SESSION_LIFETIME (1 Tag, ohne Verlaengerung)."""
    account.last_login_at = datetime.utcnow()
    if not account.is_profile_active:
        account.is_profile_active = True
        create_notification(account.id, kind, 'Willkommen zurück!', 'Dein Profil ist wieder aktiv.', notif_type='info')
    db.session.commit()
    if kind == 'owner':
        access_token = create_access_token(identity={'id': account.id, 'role': 'owner'}, additional_claims=_new_session_claims(mfa))
        from core.loading import load_owner_session
        account = load_owner_session(db.session, account.id) or account   # F141: vorladen
        body = {"msg": "Owner login successful", "owner": account.to_dict(rules=('-_password_hash',)), "role": "owner"}
    else:
        role = 'admin' if account.is_admin else 'user'
        access_token = create_access_token(
            identity={'id': account.id, 'role': role, 'is_super_admin': account.is_super_admin},
            additional_claims=_new_session_claims(mfa),
            expires_delta=ADMIN_MAX_SESSION_LIFETIME if role == 'admin' else None,
        )
        # Gleiche Daten wie /check_session (2026-10-05): vorher fehlten hier shadow_owner_id
        # und incoming_agreements -- direkt nach dem Anmelden waren Anfragen fuer die
        # EIGENEN Anzeigen deshalb unsichtbar, bis man die Seite neu lud.
        body = {"msg": "Login successful", "user": user_session_details(account, role), "role": role}
    # Personen-Schutzschicht auch hier (2026-10-21): /login ist von der automatischen Schicht ausgenommen (das Cookie
    # entsteht erst in dieser Antwort), dadurch kamen verschachtelte FREMDE Personen ungefiltert mit -- z. B. sah ein
    # Anbieter beim Anmelden Telefon ("versteckt"), Geburtsdatum und E-Mail-Hash seiner Mieter:innen.
    from core.privacy import sanitize_persons_in_payload
    if kind != 'user' or not account.is_admin:
        sanitize_persons_in_payload(body, account.id, 'owner' if kind == 'owner' else 'user')
    response = make_response(jsonify({**body, **(extra or {})}), 200)
    set_access_cookies(response, access_token)
    return response


class _DummyAccount:
    """bcrypt-Vergleich fuer unbekannte Adressen (gleiche Dauer wie bei echten Konten)."""
    _hash = None

    def authenticate(self, password):
        from config import bcrypt
        if self._hash is None:
            type(self)._hash = bcrypt.generate_password_hash('crewkit-dummy-password-' + 'x' * 8).decode()
        bcrypt.check_password_hash(self._hash, password or '')
        return False


_DUMMY_ACCOUNT = _DummyAccount()


class Login(Resource):
    decorators = [limiter.limit("10 per minute")]  # Brute-Force-Schutz

    def post(self):
        data = request.get_json(silent=True) or {}
        email = data.get('email') or ''
        password = data.get('password') or ''
        if not isinstance(email, str) or not isinstance(password, str):   # Zahl/Liste statt Text (nie aus der Oberflaeche)
            return make_response(jsonify(error='Bitte E-Mail und Passwort eingeben.'), 400)

        # Gibt es ein Nutzerkonto, zaehlt NUR dessen Passwort (2026-10-21). Vorher Rueckfall auf das Anbieter-Konto
        # (Shadow-Owner, gleiche E-Mail): nach "Passwort aendern" kam man mit dem ALTEN Passwort als Anbieter:in rein --
        # ohne Zwei-Faktor, auch bei Admins. Reine Anbieter-Konten ohne Nutzerkonto melden sich wie bisher an.
        # Ausnahme: Nutzerkonto noch unbestaetigt -- dann ist es (noch) nicht sicher dieselbe Person; ein bestehendes
        # Anbieter-Konto soll sich nicht durch eine fremde Registrierung mit seiner Adresse aussperren lassen.
        if not email.strip() or not password:
            return make_response(jsonify(error='Bitte E-Mail und Passwort eingeben.'), 400)
        email_hash = hmac_email(email)
        user = User.query.filter(User.email_hash == email_hash).first()
        account, kind = (user, 'user') if user and user.authenticate(password) else (None, None)
        if account is None and not (user and (user.email_verified_at or user.is_admin)):
            owner = EquipmentOwner.query.filter(EquipmentOwner.email_hash == email_hash).first()
            account, kind = (owner, 'owner') if owner and owner.authenticate(password) else (None, None)
            if owner is None and user is None:
                _DUMMY_ACCOUNT.authenticate(password)   # gleiche Rechenzeit: Antwortzeit verraet nicht, ob es die Adresse gibt
        if account is None:
            return make_response(jsonify(error='E-Mail oder Passwort falsch.'), 401)
        blocked = locked_response(account, kind)
        if blocked:
            return blocked
        # Nutzerfeedback 2026-09-30: E-Mail-Verifizierung war bisher NUR beim
        # bezahlten Checkout Pflicht (siehe Kommentar dort, "kostenlose Ausleihe
        # soll frictionless bleiben") -- Login/allgemeine Nutzung war auch ohne
        # Verifizierung moeglich. Admin-Accounts ausgenommen (z.B. das Bootstrap-
        # Konto aus seed_admin.py hat nie eine Verifizierungsmail durchlaufen).
        if not (kind == 'user' and account.is_admin) and not account.email_verified_at:
            return make_response(jsonify({
                "error": "Bitte bestätige zuerst deine E-Mail-Adresse. Wir haben dir einen Link geschickt.",
                "unverified": True,
            }), 403)
        # Zwei-Faktor (2026-10-20): eingerichtet -> Code abfragen; Admin ohne App -> erst einrichten (core/two_factor.py)
        step_two = two_factor.login_gate(account, kind)
        if step_two:
            return make_response(jsonify(step_two), 200)
        return complete_login(account, kind)

api.add_resource(Login, '/login')

# Sitzung kleiner (B12 2026-10-27): Zustands-Verlauf, Sperrtage, Punktestand der Mieter:innen braucht die Ansicht der
# Anfragen nicht -- sie kamen bei jedem Seitenaufruf mit (Jonas: 58 KB fuer 8 Anfragen).
_INCOMING_TRIM = ('-cart_item.equipment.state_history', '-cart_item.equipment.equipment_state_summary',
                  '-cart_item.equipment.blocked_dates', '-cart_item.cart.user.app_score')


def user_session_details(user, role):
    """Sitzungsdaten eines Nutzerkontos -- fuer Login UND /check_session (eine Quelle).
    Shadow-Owner (2026-09-30): Anfragen fuer die EIGENEN Anzeigen eines normalen
    Nutzerkontos (incoming_agreements). Das Frontend (RentalAgreementsCollection/-Display)
    behandelt diese Liste aus Anbieter-Sicht, pro Vereinbarung statt pro Login-Rolle."""
    from core.loading import incoming_agreement_options, load_with, user_session_options
    from models import RentalAgreement
    # Beziehungen je Ebene in einer Abfrage vorladen statt eine Abfrage je Zeile (F141, 30.10.2026) -- gleiche Ausgabe
    user = load_with(db.session, User, user.id, user_session_options()) or user
    details = user.to_dict(rules=('-_password_hash', '-password_hash'))
    shadow = EquipmentOwner.query.filter_by(email_hash=user.email_hash).first() \
        if role == 'user' and user.email_hash else None
    if shadow:
        details['shadow_owner_id'] = shadow.id
        incoming = RentalAgreement.query.filter_by(owner_id=shadow.id).options(*incoming_agreement_options()).all()
        details['incoming_agreements'] = [a.to_dict(rules=_INCOMING_TRIM) for a in incoming]
    # Institutionen (core/orgs.py): Anfragen an Institutionen, die die Person verwaltet
    from core.orgs import managed_owner_ids
    org_owner_ids = managed_owner_ids({'role': role, 'id': user.id})
    if org_owner_ids:
        org_rows = RentalAgreement.query.filter(RentalAgreement.owner_id.in_(org_owner_ids)).options(*incoming_agreement_options()).all()
        details['incoming_agreements'] = (details.get('incoming_agreements') or []) + [a.to_dict(rules=_INCOMING_TRIM) for a in org_rows]
    return details


class Logout(Resource):

    def delete(self):
        response = make_response({'message': 'Abgemeldet'}, 200)
        unset_jwt_cookies(response)
        return response

api.add_resource(Logout, '/logout')


class LogoutOtherDevices(Resource):
    """Auf allen anderen Geraeten abmelden (2026-10-21): z. B. Handy verloren, fremder Rechner. Diese Sitzung bleibt."""
    decorators = [limiter.limit("10 per hour")]

    @jwt_required()
    def post(self):
        identity = get_current_user_identity()
        role = identity.get('role')
        account = (EquipmentOwner if role == 'owner' else User).query.get(identity.get('id'))
        if account is None:
            return make_response({"error": "Konto nicht gefunden"}, 404)
        since = revoke_sessions(account)
        db.session.commit()
        return keep_current_session(make_response({'message': 'Alle anderen Geräte sind abgemeldet.'}, 200), identity, since)

api.add_resource(LogoutOtherDevices, '/logout/others')

#------------------------------------------------------------------------------------------------------------------------------
class CheckSession(Resource):
    @jwt_required()
    def get(self):
        identity = get_current_user_identity() #https://flask-jwt-extended.readthedocs.io/en/stable/api.html#flask_jwt_extended.get_jwt_identity
                                      # I use this to grab the access token identity information.
        identity_id = identity['id']  # Extract the ID from the identity object by grabbing the ['id']
        identity_role = identity['role']       # Extract the role from the identity object by grabbing the ['role']
        Model = User if identity_role in ('user', 'admin') else EquipmentOwner if identity_role == 'owner' else None
        account = Model.query.get(identity_id) if Model else None
        from core.sessions import session_revoked
        from flask_jwt_extended import get_jwt
        if Model and (account is None or account.anonymized_at or session_revoked(account, get_jwt().get('session_start'))):
            # Konto geloescht/anonymisiert (2026-10-16, wie core/session_hooks.py): abmelden statt 404 mit Cookie
            response = make_response({'message': 'Bitte melde dich neu an.', 'relogin': True}, 401)
            unset_jwt_cookies(response)
            return response
        if identity_role in ('user', 'admin'):
            user = account
            if identity_role == 'admin' and (not user or not user.is_admin
                                             or (identity.get('is_super_admin') and not user.is_super_admin)):
                # Admin-Rechte entzogen (core/session_hooks.py): abmelden, beim naechsten Login neue Rolle
                response = make_response({'message': 'Deine Admin-Rechte haben sich geändert. Bitte melde dich neu an.',
                                          'relogin': True}, 401)
                unset_jwt_cookies(response)
                return response
            if user:
                return {'role': identity_role, 'details': user_session_details(user, identity_role)}, 200
            else:
                return {'message': 'Person nicht gefunden'}, 404
        elif identity_role == 'owner':
            owner = account
            if owner:
                # session_response = {'role': identity_role, 'details': owner.to_dict(rules=('-password_hash',))}, 200
                # response = refresh_jwt_if_needed(session_response)
                # return response
                from core.loading import load_owner_session
                owner = load_owner_session(db.session, owner.id) or owner   # F141: vorladen
                return {'role': identity_role, 'details': owner.to_dict(rules=('-password_hash',))}, 200
            else:
                return {'message': 'Anbieter-Konto nicht gefunden'}, 404

        return {'message': 'Sitzung ungültig'}, 401

api.add_resource(CheckSession, '/check_session')

#------------------------------------------------------------------------------------------------------------------------------
# SECURE PASSWORD CHANGE - Requires old password verification
#------------------------------------------------------------------------------------------------------------------------------
class UserPasswordChange(Resource):
    # 28.11.2026: eigene Grenze je Konto -- vorher nur die allgemeine (300/Min.); mit einer fremden Sitzung liess sich das alte
    # Passwort sonst durchprobieren. 10/Std. wie Zwei-Faktor ausschalten (routes/two_factor.py).
    decorators = [limiter.limit("10 per hour", key_func=account_key)]

    @jwt_required()
    def post(self, id):
        """Change user password with old password verification"""
        # 2026-09-26 gefunden: hier fehlte die sonst ueberall vorhandene Eigentuemer-
        # Pruefung -- jede eingeloggte Person konnte den Endpoint fuer eine FREMDE
        # id aufrufen. Ausnutzbar war das trotzdem nicht (man braucht das alte
        # Passwort der Zielperson, das gaebe sowieso vollen Zugriff), aber die
        # Pruefung gehoert aus Prinzip hierher wie bei jedem anderen Profil-Endpoint.
        identity = get_current_user_identity()
        if not is_account_holder(identity, 'user', id):  # 2026-10-16: nur die Person selbst (core/profile_fields.py)
            return make_response({"error": "Keine Berechtigung für dieses Profil"}, 403)

        user = User.query.filter(User.id == id).first()
        if not user:
            return {'error': 'Benutzer nicht gefunden'}, 404

        data = request.get_json()
        old_password = data.get('old_password')
        new_password = data.get('new_password')

        if not old_password or not new_password:
            return {'error': 'Altes und neues Passwort erforderlich'}, 400

        problem = password_problem(new_password, user.email, (user.firstName, user.lastName))
        if problem:
            return {'error': problem}, 400

        # Verify old password
        if not user.authenticate(old_password):
            return {'error': 'Aktuelles Passwort ist falsch'}, 401

        # Neues Passwort auf Nutzerkonto + Shadow-Owner, alle anderen Sitzungen beenden, diese weiterfuehren (core/sessions.py)
        set_password(user, new_password)
        since = revoke_sessions(user)
        db.session.commit()
        send_security_notice_email(user.email, user.firstName, 'password_changed')
        response = make_response({'message': 'Passwort geändert. Andere Geräte sind jetzt abgemeldet.'}, 200)
        return keep_current_session(response, identity, since)

api.add_resource(UserPasswordChange, '/user/<int:id>/change_password')

class OwnerPasswordChange(Resource):
    # 28.11.2026: eigene Grenze je Konto -- vorher nur die allgemeine (300/Min.); mit einer fremden Sitzung liess sich das alte
    # Passwort sonst durchprobieren. 10/Std. wie Zwei-Faktor ausschalten (routes/two_factor.py).
    decorators = [limiter.limit("10 per hour", key_func=account_key)]

    @jwt_required()
    def post(self, id):
        """Change owner password with old password verification"""
        identity = get_current_user_identity()
        if not is_account_holder(identity, 'owner', id):  # 2026-10-16: nur die Person selbst
            return make_response({"error": "Keine Berechtigung für dieses Profil"}, 403)

        owner = EquipmentOwner.query.filter(EquipmentOwner.id == id).first()
        if not owner:
            return {'error': 'Benutzer nicht gefunden'}, 404

        data = request.get_json()
        old_password = data.get('old_password')
        new_password = data.get('new_password')

        if not old_password or not new_password:
            return {'error': 'Altes und neues Passwort erforderlich'}, 400

        problem = password_problem(new_password, owner.email, (owner.firstName, owner.lastName))
        if problem:
            return {'error': problem}, 400

        # Verify old password
        if not owner.authenticate(old_password):
            return {'error': 'Aktuelles Passwort ist falsch'}, 401

        set_password(owner, new_password)
        since = revoke_sessions(owner)
        db.session.commit()
        send_security_notice_email(owner.email, owner.firstName, 'password_changed')
        response = make_response({'message': 'Passwort geändert. Andere Geräte sind jetzt abgemeldet.'}, 200)
        return keep_current_session(response, identity, since)

api.add_resource(OwnerPasswordChange, '/owner/<int:id>/change_password')

class VerifyEmail(Resource):
    """Wird vom Link in der Verifizierungs-Mail aufgerufen (kein JWT --
    das Token selbst ist der Berechtigungsnachweis, einmalig, befristet)."""
    def get(self, token):
        vt = find_verification_token(token, 'email_verify')
        if not vt:
            return make_response({"error": "Ungültiger Verifizierungslink"}, 400)
        if vt.used_at:
            return make_response({"error": "Dieser Link wurde bereits verwendet"}, 400)
        if vt.expires_at < datetime.utcnow():
            return make_response({"error": "Dieser Link ist abgelaufen"}, 400)

        if vt.user_id:
            entity = User.query.get(vt.user_id)
        elif vt.owner_id:
            entity = EquipmentOwner.query.get(vt.owner_id)
        else:
            entity = None

        if not entity:
            return make_response({"error": "Konto nicht gefunden"}, 404)

        entity.email_verified_at = datetime.utcnow()
        vt.used_at = datetime.utcnow()
        db.session.commit()
        return make_response({"message": "E-Mail-Adresse bestätigt"}, 200)

api.add_resource(VerifyEmail, '/verify-email/<string:token>')

class ConfirmEmailChange(Resource):
    """Link aus der Mail an die NEUE Adresse (core/email_change.py, 2026-10-16). Kein JWT --
    das Token ist der Nachweis. POST statt GET, damit Mail-Programme, die Links vorab oeffnen,
    die Aenderung nicht ausloesen; die Seite /email-bestaetigen/<token> schickt den POST."""
    decorators = [limiter.limit("30 per hour")]

    def post(self, token):
        body, status = confirm_email_change(token)
        return make_response(body, status)

api.add_resource(ConfirmEmailChange, '/confirm-email-change/<string:token>')

class ResendVerificationEmail(Resource):
    @jwt_required()
    def post(self):
        identity = get_current_user_identity()
        role = identity.get('role')

        if role == 'user':
            entity = User.query.get(identity['id'])
        elif role == 'owner':
            entity = EquipmentOwner.query.get(identity['id'])
        else:
            return make_response({"error": "Für diese Rolle nicht verfügbar"}, 400)

        if not entity:
            return make_response({"error": "Konto nicht gefunden"}, 404)
        if entity.email_verified_at:
            return make_response({"message": "E-Mail ist bereits bestätigt"}, 200)

        vt = create_verification_token(
            user_id=entity.id if role == 'user' else None,
            owner_id=entity.id if role == 'owner' else None,
            purpose='email_verify', target_value=entity.email,
        )
        sent = send_verification_email(entity.email, vt.raw_token, entity.firstName)
        if not sent:
            return make_response({"error": "E-Mail konnte nicht gesendet werden, bitte später erneut versuchen"}, 502)
        return make_response({"message": "Bestätigungs-E-Mail erneut gesendet"}, 200)

api.add_resource(ResendVerificationEmail, '/resend-verification-email')

# Domains, die uns NICHT gehoeren: admin.example hat einen fremden Mailserver. Fuer Adressen dort gibt es
# kein Passwort-Zuruecksetzen per E-Mail (2026-10-15). Andere Admins und zu Admins gemachte Konten mit
# eigener Adresse koennen ihr Passwort normal per E-Mail zuruecksetzen (Entscheidung Gruender 15.10.).
RESET_BLOCKED_DOMAINS = ('admin.example',)


def _reset_blocked(email):
    domain = (email or '').strip().lower().rpartition('@')[2]
    return domain in RESET_BLOCKED_DOMAINS


class ForgotPassword(Resource):
    """Kein JWT noetig -- genau der Fall, in dem man sich NICHT einloggen kann.
    Antwortet IMMER gleich, egal ob die E-Mail existiert (verhindert, dass man
    ueber diesen Endpoint herausfinden kann, welche Adressen registriert sind).
    2026-10-19: eigene Grenze je IP + hoechstens eine Mail je Konto und 5 Minuten -- vorher galt nur die
    allgemeine Grenze (300/Min.), ein fremdes Postfach liess sich mit Reset-Mails fluten."""
    decorators = [limiter.limit("5 per minute;20 per hour")]

    def post(self):
        data = request.get_json() or {}
        email = clean_text(data.get('email'))
        generic_response = make_response({
            "message": "Falls ein Konto mit dieser E-Mail-Adresse existiert, haben wir "
                        "einen Link zum Zurücksetzen des Passworts gesendet."
        }, 200)
        if not email:
            return generic_response

        user, owner = _find_accounts_by_email(email)
        entity = user or owner
        if not entity:
            return generic_response
        # Fremde Domain (admin.example, z. B. das Test-Admin-Konto): KEIN Zuruecksetzen per E-Mail -- wer
        # dort Mails liest, koennte sonst das Passwort neu setzen. Antwort bleibt gleich (keine Hinweise).
        if _reset_blocked(email):
            app.logger.warning('forgot-password fuer eine Adresse auf gesperrter Domain abgelehnt (kein Mailversand)')
            return generic_response
        recent = VerificationToken.query.filter(
            VerificationToken.purpose == 'password_reset',
            VerificationToken.created_at >= datetime.utcnow() - timedelta(minutes=5),
            (VerificationToken.user_id == user.id) if user else (VerificationToken.owner_id == owner.id),
        ).first()
        if recent:
            return generic_response   # gleiche Antwort, aber keine zweite Mail

        vt = create_verification_token(
            user_id=user.id if user else None,
            owner_id=owner.id if owner and not user else None,
            purpose='password_reset', target_value=email, ttl_hours=2,
        )
        reset_url = f"{FRONTEND_URL}/reset-password/{vt.raw_token}"
        subject = "Passwort zurücksetzen — CrewKit"
        body = (
            f"Hallo {entity.firstName},\n\n"
            f"für dein CrewKit-Konto wurde ein neues Passwort angefordert:\n\n"
            f"{reset_url}\n\n"
            f"Der Link ist 2 Stunden gültig. Falls du das nicht warst, kannst du diese "
            f"E-Mail ignorieren – dein Passwort bleibt unverändert."
        )
        send_email(email, subject, body)
        return generic_response

api.add_resource(ForgotPassword, '/forgot-password')

class ResendVerificationEmailPublic(Resource):
    """Nutzerfeedback 2026-09-30: Login jetzt erst nach E-Mail-Verifizierung moeglich
    (siehe Login-Klasse). Der bisherige /resend-verification-email-Endpoint verlangt
    @jwt_required() -- fuer genau die Leute, die diesen Link brauchen (noch nicht
    verifiziert, koennen sich also nicht einloggen, haben also kein JWT), war er damit
    unerreichbar. Gleiches Muster wie ForgotPassword: kein JWT noetig, immer dieselbe
    Antwort (kein Enumerations-Leck)."""
    decorators = [limiter.limit("5 per minute")]

    def post(self):
        data = request.get_json() or {}
        email = clean_text(data.get('email'))
        generic_response = make_response({
            "message": "Falls ein Konto mit dieser E-Mail-Adresse existiert und noch nicht "
                        "bestätigt ist, haben wir einen neuen Bestätigungslink gesendet."
        }, 200)
        if not email:
            return generic_response

        user, owner = _find_accounts_by_email(email)
        entity = user or owner
        if not entity or entity.email_verified_at:
            return generic_response

        vt = create_verification_token(
            user_id=user.id if user else None,
            owner_id=owner.id if owner and not user else None,
            purpose='email_verify', target_value=email,
        )
        send_verification_email(entity.email, vt.raw_token, entity.firstName)
        return generic_response

api.add_resource(ResendVerificationEmailPublic, '/resend-verification-email-public')

class ResetPassword(Resource):
    """Setzt das Passwort ueber ein Einweg-Token -- kein JWT, das Token selbst
    ist der Berechtigungsnachweis (wie bei VerifyEmail)."""
    decorators = [limiter.limit("20 per hour")]
    def post(self, token):
        data = request.get_json() or {}
        new_password = data.get('new_password')
        if not new_password:
            return make_response({"error": "Bitte gib ein neues Passwort ein."}, 400)

        vt = find_verification_token(token, 'password_reset')
        if not vt:
            return make_response({"error": "Ungültiger Link zum Zurücksetzen"}, 400)
        if vt.used_at:
            return make_response({"error": "Dieser Link wurde bereits verwendet"}, 400)
        if vt.expires_at < datetime.utcnow():
            return make_response({"error": "Dieser Link ist abgelaufen. Bitte fordere einen neuen an."}, 400)

        user = User.query.get(vt.user_id) if vt.user_id else None
        owner = EquipmentOwner.query.get(vt.owner_id) if vt.owner_id else None
        # Ueber die E-Mail nochmal BEIDE Konten nachschlagen (nicht nur das im
        # Token verlinkte) -- siehe _find_accounts_by_email, Shadow-Owner-Muster.
        if vt.target_value:
            user, owner = _find_accounts_by_email(vt.target_value)
        entity = user or owner
        if not entity:
            return make_response({"error": "Konto nicht gefunden"}, 404)
        if _reset_blocked(vt.target_value or entity.email):
            # Alte Links aus der Zeit vor der Sperre (s. ForgotPassword) ebenfalls ungueltig machen
            vt.used_at = datetime.utcnow()
            db.session.commit()
            return make_response({"error": "Für diese Adresse ist das Zurücksetzen per E-Mail gesperrt. Bitte an support@example.org wenden."}, 403)

        problem = password_problem(new_password, entity.email, (entity.firstName, entity.lastName))
        if problem:
            return make_response({"error": problem}, 400)   # Link bleibt gueltig, neuer Versuch moeglich

        set_password(entity, new_password)
        revoke_sessions(entity)   # wer das alte Passwort oder ein gestohlenes Cookie hatte, ist jetzt draussen
        vt.used_at = datetime.utcnow()
        db.session.commit()
        send_security_notice_email(entity.email, entity.firstName, 'password_changed')

        return make_response({"message": "Passwort erfolgreich zurückgesetzt"}, 200)

api.add_resource(ResetPassword, '/reset-password/<string:token>')
