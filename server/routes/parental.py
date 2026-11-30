"""Zustimmung der Eltern (2026-10-06, core/age.py). Der Link aus der E-Mail fuehrt auf
/eltern/<token> im Client; dieser ruft die Endpunkte hier ohne Login auf."""
from datetime import datetime, timedelta

from flask import make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource

from config import api, db, limiter
from core.age import band, hash_token, request_consent, user_of
from core.identity import get_current_user_identity
from core.rental_flow import label as rental_label, notify_party
from helpers import calculate_age
from models import ParentalConsent, RentalAgreement, User
from core.inputs import clean_text


CONSENT_MAX_AGE = timedelta(days=30)   # Links in alten Mails gelten nicht ewig (2026-10-21, vorher unbegrenzt)


def _consent(token):
    consent = ParentalConsent.query.filter_by(token_hash=hash_token(token)).first()
    if consent and consent.status == 'pending' and consent.created_at < datetime.utcnow() - CONSENT_MAX_AGE:
        return None
    if consent and (User.query.get(consent.user_id) is None or User.query.get(consent.user_id).anonymized_at):
        return None   # Konto des Kindes geloescht
    return consent


class ParentalConsentByToken(Resource):
    decorators = [limiter.limit("30 per hour")]

    def get(self, token):
        consent = _consent(token)
        if not consent:
            return make_response({"error": "Link ungültig oder abgelaufen. Ihr Kind kann im Profil eine neue E-Mail anfordern."}, 404)
        child = User.query.get(consent.user_id)
        out = {'scope': consent.scope, 'status': consent.status, 'child_first_name': child.firstName if child else None,
               'child_age': calculate_age(child.date_of_birth) if child else None}
        if consent.scope == 'rental' and consent.agreement_id:
            agreement = RentalAgreement.query.get(consent.agreement_id)
            if agreement:
                eq = agreement.cart_item.equipment if agreement.cart_item else None
                out['rental'] = {'label': rental_label(agreement), 'start': str(agreement.rental_start_date)[:10],
                                 'end': str(agreement.rental_end_date)[:10], 'value_eur': (eq.estimated_value or eq.purchase_price) if eq else None}
        return make_response(out, 200)

    def post(self, token):
        consent = _consent(token)
        if not consent:
            return make_response({"error": "Link ungültig oder abgelaufen. Ihr Kind kann im Profil eine neue E-Mail anfordern."}, 404)
        if consent.status != 'pending':
            return make_response({"error": "Wurde schon beantwortet", "status": consent.status}, 409)
        data = request.get_json() or {}
        decision = data.get('decision')
        if decision not in ('confirm', 'decline'):
            return make_response({"error": "Bitte zustimmen oder ablehnen"}, 400)
        if decision == 'confirm' and not data.get('accept_liability'):
            return make_response({"error": "Bitte bestätigen Sie die Hinweise zur Haftung"}, 400)
        child = User.query.get(consent.user_id)
        now = datetime.utcnow()
        consent.status, consent.decided_at = ('confirmed' if decision == 'confirm' else 'declined'), now
        consent.liability_accepted = decision == 'confirm'
        if decision == 'confirm' and child:
            if consent.scope == 'account':
                child.parental_consent_at = now
            elif consent.agreement_id:
                agreement = RentalAgreement.query.get(consent.agreement_id)
                if agreement:
                    agreement.parent_approved_at = now
                    notify_party(agreement, 'user', '👍 Eltern haben zugestimmt',
                                 f'Du kannst {rental_label(agreement)} jetzt verbindlich bestätigen.', email=False)
        db.session.commit()
        return make_response({'status': consent.status}, 200)


class MyParentalConsent(Resource):
    @jwt_required()
    def get(self):
        user = user_of(get_current_user_identity())
        b = band(user)
        pending = ParentalConsent.query.filter_by(user_id=user.id, scope='account', status='pending').count() if user else 0
        return make_response({'band': b, 'consent_at': user.parental_consent_at.isoformat() + 'Z' if user and user.parental_consent_at else None,
                              'missing': bool(b and not user.parental_consent_at), 'pending_requests': pending}, 200)

    @jwt_required()
    def post(self):
        """Zustimmungs-E-Mail erneut senden (optional an eine andere Eltern-Adresse)."""
        user = user_of(get_current_user_identity())
        if not user or not band(user):
            return make_response({"error": "Nicht nötig"}, 400)
        if user.parental_consent_at:
            return make_response({"error": "Deine Eltern haben schon zugestimmt"}, 409)
        email = clean_text((request.get_json() or {}).get('parent_email'))
        if '@' not in email or email.lower() == (user.email or '').lower():
            return make_response({"error": "Bitte gib die E-Mail-Adresse eines Elternteils an"}, 400)
        recent = ParentalConsent.query.filter(ParentalConsent.user_id == user.id, ParentalConsent.scope == 'account',
                                              ParentalConsent.created_at > datetime.utcnow() - timedelta(minutes=10)).count()
        if recent:
            return make_response({"error": "Bitte warte 10 Minuten, bevor du die E-Mail erneut sendest"}, 429)
        request_consent(user, email, 'account')
        db.session.commit()
        return make_response({'sent': True}, 201)


api.add_resource(ParentalConsentByToken, '/parental-consent/<string:token>')
api.add_resource(MyParentalConsent, '/my/parental-consent')
