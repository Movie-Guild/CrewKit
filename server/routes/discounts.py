"""Rabatte: Regeln der Verleiher:in und individuelle Rabatte auf Anfragen (2026-10-06).
Logik in core/discounts.py, Doku CREWKIT_PROJEKTAUFBAU.md Abschnitt 12."""
from datetime import datetime

from config import api, db
from core.collaborators import person_keys
from core.discounts import (
    MAX_PERCENT,
    describe,
    discount_amount_cents,
    price_info,
    rules_for,
    validate_rule,
)
from core.identity import agreement_side, get_current_user_identity
from core.rental_flow import label as rental_label, notify_party
from core.restrictions import require_active_permission
from flask import make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource
from models import DiscountRule, Equipment, RentalAgreement
from core.inputs import clean_text, record_id


def _my_owner_ids(identity):
    keys = person_keys('user' if identity.get('role') == 'admin' else identity.get('role'), identity.get('id'))
    return [i for t, i in keys if t == 'owner']


def _rule_dict(rule):
    d = rule.to_dict()
    d['text'] = describe(rule)
    d['start_date'] = rule.start_date.isoformat() if rule.start_date else None
    d['end_date'] = rule.end_date.isoformat() if rule.end_date else None
    return d


class MyDiscountRules(Resource):
    """Eigene Rabatt-Regeln: GET (alle), POST {kind, percent, ..., equipment_id?}."""
    @jwt_required()
    def get(self):
        owner_ids = _my_owner_ids(get_current_user_identity())
        rows = DiscountRule.query.filter(DiscountRule.owner_id.in_(owner_ids)).order_by(DiscountRule.id).all() if owner_ids else []
        return make_response([_rule_dict(r) for r in rows], 200)

    @jwt_required()
    @require_active_permission()
    def post(self):
        identity = get_current_user_identity()
        owner_ids = _my_owner_ids(identity)
        if not owner_ids:
            return make_response({"error": "Rabatte gibt es erst mit eigenen Anzeigen"}, 403)
        data = request.get_json() or {}
        fields, error = validate_rule(data)
        if error:
            return make_response({"error": error}, 400)
        equipment_id = data.get('equipment_id')
        owner_id = owner_ids[0]
        if equipment_id is not None:
            equipment_id = record_id(equipment_id)   # "3" wie 3; true/Bruch/Liste -> "nicht deine Anzeige"
            eq = db.session.get(Equipment, equipment_id) if equipment_id else None
            if not eq or eq.owner_id not in owner_ids:
                return make_response({"error": "Das ist nicht deine Anzeige"}, 403)
            owner_id = eq.owner_id
        if DiscountRule.query.filter_by(owner_id=owner_id, active=True).count() >= 30:
            return make_response({"error": "Höchstens 30 aktive Rabatt-Regeln"}, 400)
        rule = DiscountRule(owner_id=owner_id, equipment_id=equipment_id, **fields)
        db.session.add(rule)
        db.session.commit()
        return make_response(_rule_dict(rule), 201)

api.add_resource(MyDiscountRules, '/my/discount-rules')


class MyDiscountRuleById(Resource):
    @jwt_required()
    def patch(self, rule_id):
        rule = DiscountRule.query.get(rule_id)
        if not rule or rule.owner_id not in _my_owner_ids(get_current_user_identity()):
            return make_response({"error": "Nicht gefunden"}, 404)
        data = request.get_json() or {}
        if 'active' in data:
            rule.active = bool(data['active'])
        db.session.commit()
        return make_response(_rule_dict(rule), 200)

    @jwt_required()
    def delete(self, rule_id):
        rule = DiscountRule.query.get(rule_id)
        if not rule or rule.owner_id not in _my_owner_ids(get_current_user_identity()):
            return make_response({"error": "Nicht gefunden"}, 404)
        db.session.delete(rule)   # bestehende Ausleihen behalten ihren Rabatt (Kopie in der Ausleihe)
        db.session.commit()
        return make_response({}, 204)

api.add_resource(MyDiscountRuleById, '/my/discount-rules/<int:rule_id>')


class EquipmentDiscounts(Resource):
    """Oeffentlich: aktive Rabatte einer Anzeige (zum Werben auf der Anzeige)."""
    def get(self, equipment_id):
        eq = Equipment.query.get(equipment_id)
        from routes.equipment import listing_visible
        if not eq or not eq.is_active or not listing_visible(eq):
            return make_response([], 200)
        today = datetime.utcnow().date()
        rules = [r for r in rules_for(eq) if r.kind != 'period' or (r.end_date and r.end_date >= today)]
        return make_response([{'id': r.id, 'kind': r.kind, 'percent': r.percent, 'text': describe(r)} for r in rules], 200)

api.add_resource(EquipmentDiscounts, '/equipment/<int:equipment_id>/discounts')


class AgreementDiscount(Resource):
    """Individueller Rabatt der Verleiher:in: {percent} ODER {amount_cents}, optional {label}.
    Vor der Bestaetigung frei aenderbar (auch 0 = entfernen), danach nur noch hoeher."""
    @jwt_required()
    def post(self, id):
        agreement = RentalAgreement.query.get(id)
        if not agreement:
            return make_response({"error": "Ausleihe nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if agreement_side(identity, agreement) != 'owner':
            return make_response({"error": "Nur die verleihende Person kann Rabatt geben"}, 403)
        if agreement.agreement_status not in ('in-progress', 'both-accepted', 'active'):
            return make_response({"error": "Für diese Ausleihe geht das nicht mehr"}, 409)
        data = request.get_json() or {}
        old_amount = discount_amount_cents(agreement)
        before = (agreement.discount_percent, agreement.discount_cents, agreement.discount_label,
                  agreement.discount_source, agreement.discount_rule_id)
        if data.get('amount_cents') is not None:
            try:
                cents = int(data['amount_cents'])
            except (TypeError, ValueError):
                return make_response({"error": "Ungültiger Betrag"}, 400)
            if cents < 0 or cents > 10_000_000:   # höchstens 100 000 € (vorher unbegrenzt)
                return make_response({"error": "Ungültiger Betrag"}, 400)
            agreement.discount_cents, agreement.discount_percent = (cents or None), None
        else:
            try:
                pct = float(data.get('percent'))
            except (TypeError, ValueError):
                return make_response({"error": "Bitte Prozent oder Betrag angeben"}, 400)
            if not 0 <= pct <= MAX_PERCENT:
                return make_response({"error": f'Rabatt zwischen 0 und {MAX_PERCENT} %'}, 400)
            agreement.discount_percent, agreement.discount_cents = (round(pct, 1) or None), None
        agreement.discount_label = clean_text(data.get('label'))[:60] or 'Rabatt von der verleihenden Person'
        agreement.discount_source = 'owner' if (agreement.discount_percent or agreement.discount_cents) else None
        agreement.discount_rule_id = None
        new_amount = discount_amount_cents(agreement)
        if agreement.confirmed_at and new_amount < old_amount:
            (agreement.discount_percent, agreement.discount_cents, agreement.discount_label,
             agreement.discount_source, agreement.discount_rule_id) = before
            return make_response({"error": "Nach der Bestätigung kann der Rabatt nur noch steigen"}, 409)
        if not agreement.discount_source:
            agreement.discount_label = None
        if agreement.agreement_status == 'active' or agreement.confirmed_at:
            from core.discounts import final_price_cents
            agreement.total_amount_cents = final_price_cents(agreement)
        if new_amount > old_amount:
            euros = f'{new_amount / 100:.2f}'.replace('.', ',')
            notify_party(agreement, 'user', '🎁 Rabatt erhalten',
                         f'Für {rental_label(agreement)} gibt es jetzt {euros} € Rabatt'
                         + (f' („{agreement.discount_label}“).' if agreement.discount_label else '.'), email=False)
        db.session.commit()
        return make_response({'price': price_info(agreement)}, 200)

api.add_resource(AgreementDiscount, '/rental/agreements/<int:id>/discount')
