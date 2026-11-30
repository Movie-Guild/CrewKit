"""Zwei-Faktor-Anmeldung (2026-10-20, core/two_factor.py, CREWKIT_PROJEKTAUFBAU.md 27).

Login-Schritt 2 (ohne Sitzung, mit Ticket aus POST /login):
  POST /login/2fa            {ticket, code}   Code aus der App oder Wiederherstellungs-Code -> Sitzung
  POST /login/2fa/setup      {ticket, fresh?} Admin ohne App: QR-Code + Schluessel (24 h gleich, fresh=neu)
  POST /login/2fa/activate   {ticket, code}   ersten Code bestaetigen -> Sitzung + Wiederherstellungs-Codes (einmal sichtbar)
Eingeloggt (Einstellungen -> Sicherheit):
  GET  /account/2fa                           Stand
  POST /account/2fa/setup    {code?, fresh?}  einrichten (bei Geraetewechsel mit aktuellem Code)
  POST /account/2fa/activate {code}           bestaetigen -> Wiederherstellungs-Codes
  POST /account/2fa/recovery {code}           neue Wiederherstellungs-Codes
  POST /account/2fa/disable  {password, code} ausschalten (nicht fuer Admins)
Super-Admin:
  POST /admin/2fa-reset      {person_type, id, reason}  Person hat Handy und Codes verloren
"""
from config import api, db, limiter
from core import two_factor as tf
from core.identity import admin_required, get_current_user_identity
from core.inputs import record_id
from core.mail import send_security_notice_email
from core.notifications import create_notification
from core.restrictions import log_admin_action
from core.sessions import keep_current_session, revoke_sessions
from flask import make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource
from models import EquipmentOwner, User
from routes.auth import complete_login, locked_response

LOGIN_LIMIT = "10 per minute;60 per hour"


def _ticket_account(setup=False):
    data = request.get_json(silent=True) or {}
    found, err = tf.read_ticket(data.get('ticket'), setup=setup)
    if err:
        return None, None, data, make_response({"error": err, "relogin": True}, 401)
    account, kind = found
    blocked = locked_response(account, kind)
    return account, kind, data, blocked


class LoginTwoFactor(Resource):
    decorators = [limiter.limit(LOGIN_LIMIT)]

    def post(self):
        account, kind, data, error = _ticket_account()
        if error:
            return error
        row = tf.row_for(kind, account.id)
        if not row or not row.enabled_at:
            return make_response({"error": "Bitte melde dich neu an.", "relogin": True}, 401)
        ok, err = tf.check_code(row, data.get('code'))
        db.session.commit()
        if not ok:
            return make_response({"error": err}, 429 if err.startswith('Zu viele') else 400)
        left = tf.recovery_left(row)
        return complete_login(account, kind, mfa=True, extra={'recovery_left': left} if left <= 3 else None)


class LoginTwoFactorSetup(Resource):
    decorators = [limiter.limit(LOGIN_LIMIT)]

    def post(self):
        account, kind, data, error = _ticket_account(setup=True)
        if error:
            return error
        if tf.is_enabled(kind, account.id):
            return make_response({"error": "Ist schon eingerichtet. Bitte melde dich neu an.", "relogin": True}, 409)
        out = tf.start_setup(tf.row_for(kind, account.id, create=True), account, fresh=bool(data.get('fresh')))
        db.session.commit()
        return make_response(out, 200)


class LoginTwoFactorActivate(Resource):
    decorators = [limiter.limit(LOGIN_LIMIT)]

    def post(self):
        account, kind, data, error = _ticket_account(setup=True)
        if error:
            return error
        row = tf.row_for(kind, account.id)
        if not row or not row.pending_secret or row.enabled_at:
            return make_response({"error": "Bitte melde dich neu an.", "relogin": True}, 401)
        ok, err = tf.check_code(row, data.get('code'), pending=True)
        if not ok:
            db.session.commit()
            return make_response({"error": err}, 400)
        codes = tf.activate(row)
        db.session.commit()
        return complete_login(account, kind, mfa=True, extra={'recovery_codes': codes})


def _me():
    identity = get_current_user_identity() or {}
    role = identity.get('role')
    Model = EquipmentOwner if role == 'owner' else User if role in ('user', 'admin') else None
    account = Model.query.get(identity.get('id')) if Model else None
    return account, tf.kind_of(role)


class AccountTwoFactor(Resource):
    @jwt_required()
    def get(self):
        account, kind = _me()
        if not account:
            return make_response({"error": "Nicht gefunden"}, 404)
        row = tf.row_for(kind, account.id)
        enabled = bool(row and row.enabled_at)
        return make_response({'enabled': enabled, 'enabled_at': row.enabled_at.isoformat() + 'Z' if enabled else None,
                              'recovery_left': tf.recovery_left(row) if enabled else 0,
                              'required': tf.is_required(account, kind)}, 200)


class AccountTwoFactorSetup(Resource):
    decorators = [limiter.limit("10 per hour")]

    @jwt_required()
    def post(self):
        account, kind = _me()
        if not account:
            return make_response({"error": "Nicht gefunden"}, 404)
        row = tf.row_for(kind, account.id, create=True)
        data = request.get_json(silent=True) or {}
        if row.enabled_at:   # Geraetewechsel: nur mit gueltigem Code der bisherigen App
            ok, err = tf.check_code(row, data.get('code'), allow_recovery=False)
            if not ok:
                db.session.commit()
                return make_response({"error": err}, 400)
        out = tf.start_setup(row, account, fresh=bool(data.get('fresh')))
        db.session.commit()
        return make_response(out, 200)


class AccountTwoFactorActivate(Resource):
    decorators = [limiter.limit("20 per hour")]

    @jwt_required()
    def post(self):
        account, kind = _me()
        row = tf.row_for(kind, account.id) if account else None
        if not row or not row.pending_secret:
            return make_response({"error": "Bitte zuerst einrichten."}, 409)
        ok, err = tf.check_code(row, (request.get_json(silent=True) or {}).get('code'), pending=True)
        if not ok:
            db.session.commit()
            return make_response({"error": err}, 400)
        codes = tf.activate(row)
        create_notification(account.id, 'owner' if kind == 'owner' else 'user', '🔐 Zwei-Faktor-Anmeldung aktiv',
                            'Ab jetzt fragt CrewKit beim Anmelden nach dem Code aus deiner Authenticator-App.', notif_type='info')
        since = revoke_sessions(account, calendar=False)   # Sitzungen anderer Geraete liefen ohne Code -> beenden, diese bleibt (Kalender-Link bleibt: kein Vorfall)
        db.session.commit()
        return keep_current_session(make_response({'enabled': True, 'recovery_codes': codes}, 200), get_current_user_identity(), since)


class AccountTwoFactorRecovery(Resource):
    decorators = [limiter.limit("10 per hour")]

    @jwt_required()
    def post(self):
        account, kind = _me()
        row = tf.row_for(kind, account.id) if account else None
        if not row or not row.enabled_at:
            return make_response({"error": "Zwei-Faktor ist nicht eingerichtet."}, 409)
        ok, err = tf.check_code(row, (request.get_json(silent=True) or {}).get('code'), allow_recovery=False)
        if not ok:
            db.session.commit()
            return make_response({"error": err}, 400)
        codes = tf.new_recovery_codes(row)
        db.session.commit()
        return make_response({'recovery_codes': codes}, 200)


class AccountTwoFactorDisable(Resource):
    decorators = [limiter.limit("10 per hour")]

    @jwt_required()
    def post(self):
        account, kind = _me()
        row = tf.row_for(kind, account.id) if account else None
        if not row or not row.enabled_at:
            return make_response({"error": "Zwei-Faktor ist nicht eingerichtet."}, 409)
        if tf.is_required(account, kind):
            return make_response({"error": "Für Admin-Konten ist die Zwei-Faktor-Anmeldung Pflicht."}, 403)
        data = request.get_json(silent=True) or {}
        if not account.authenticate(data.get('password') or ''):
            return make_response({"error": "Passwort stimmt nicht."}, 400)
        ok, err = tf.check_code(row, data.get('code'))
        if not ok:
            db.session.commit()
            return make_response({"error": err}, 400)
        db.session.delete(row)
        create_notification(account.id, 'owner' if kind == 'owner' else 'user', 'Zwei-Faktor-Anmeldung ausgeschaltet',
                            'Falls du das nicht warst: Passwort sofort ändern und uns schreiben.', notif_type='warning',
                            action_url='/contact/us', action_label='Kontakt')
        db.session.commit()
        send_security_notice_email(account.email, account.firstName, 'two_factor_disabled')
        return make_response({'enabled': False}, 200)


class AdminTwoFactorReset(Resource):
    """Person hat Handy UND Wiederherstellungs-Codes verloren. Nur Super-Admin, mit Begruendung, im Protokoll,
    Glocke + Mail an die Person. Admins muessen beim naechsten Login neu einrichten (Pflicht bleibt)."""
    @admin_required()
    def post(self):
        if not get_current_user_identity().get('is_super_admin'):
            return make_response({"error": "Nur Super-Admins dürfen das."}, 403)
        data = request.get_json(silent=True) or {}
        ptype, pid = data.get('person_type'), record_id(data.get('id'))   # true zaehlte als Nummer 1 -- und setzte das Konto Nr. 1 zurueck (Feld-Sonde 22.11.)
        reason = ' '.join(str(data.get('reason') or '').split())[:500]
        if ptype not in ('user', 'owner'):
            return make_response({"error": "person_type: user oder owner"}, 400)
        if len(reason) < 10:
            return make_response({"error": "Bitte begründen (mind. 10 Zeichen), z. B. wie die Person sich ausgewiesen hat."}, 400)
        account = (EquipmentOwner if ptype == 'owner' else User).query.get(pid)
        row = tf.row_for(ptype, pid)
        if not account or not row:
            return make_response({"error": "Keine Zwei-Faktor-Anmeldung eingerichtet."}, 404)
        db.session.delete(row)
        revoke_sessions(account)   # Handy weg/gestohlen: offene Sitzungen dort beenden (2026-10-21)
        log_admin_action(get_current_user_identity()['id'], 'reset_2fa', ptype, pid, {'reason': reason})
        create_notification(pid, ptype, 'Zwei-Faktor-Anmeldung zurückgesetzt',
                            'Die Moderation hat deine Zwei-Faktor-Anmeldung zurückgesetzt. Richte sie in den Einstellungen neu ein.',
                            notif_type='warning')
        db.session.commit()
        send_security_notice_email(account.email, account.firstName, 'two_factor_reset')
        return make_response({'reset': True}, 200)


api.add_resource(LoginTwoFactor, '/login/2fa')
api.add_resource(LoginTwoFactorSetup, '/login/2fa/setup')
api.add_resource(LoginTwoFactorActivate, '/login/2fa/activate')
api.add_resource(AccountTwoFactor, '/account/2fa')
api.add_resource(AccountTwoFactorSetup, '/account/2fa/setup')
api.add_resource(AccountTwoFactorActivate, '/account/2fa/activate')
api.add_resource(AccountTwoFactorRecovery, '/account/2fa/recovery')
api.add_resource(AccountTwoFactorDisable, '/account/2fa/disable')
api.add_resource(AdminTwoFactorReset, '/admin/2fa-reset')
