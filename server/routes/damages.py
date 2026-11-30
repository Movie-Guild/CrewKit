"""Dokumentierte Schaeden an Anzeigen und in Ausleihen (2026-10-06, Vorbild MILES).
Regeln und Felder: core/damages.py."""
from datetime import datetime, timedelta

from flask import make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource

from config import api, db
from core.damages import (DELETE_WINDOW_MIN, REPORT_WINDOW_MIN, _json_list, grouped, history_add, in_active_rental,
                          photo_ok, serialize, validate)
from core.identity import agreement_side, can_manage_equipment, get_current_user_identity
from core.rental_flow import label as rental_label, notify_party
from core.restrictions import require_active_permission
from models import Equipment, EquipmentDamage, RentalAgreement, Report
from core.inputs import clean_text


def _actor(identity, manages):
    if identity.get('role') == 'admin':
        return 'admin'
    return 'owner' if manages else identity.get('role')


class EquipmentDamages(Resource):
    def get(self, id):
        """Oeffentlich: bekannte, gemeldete, bestrittene und behobene Schaeden einer Anzeige."""
        equipment = Equipment.query.get(id)
        if not equipment:
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        data = grouped(id)
        data['in_active_rental'] = in_active_rental(id)
        return make_response(data, 200)

    @jwt_required()
    @require_active_permission()
    def post(self, id):
        """Anbieter:in dokumentiert einen Schaden (beim Einstellen oder spaeter)."""
        equipment = Equipment.query.get(id)
        if not equipment:
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_manage_equipment(identity, equipment):
            return make_response({"error": "Nur die Anbieter:in kann hier Schäden dokumentieren"}, 403)
        if equipment.listing_type in ('location', 'studio') and equipment.is_community_owned:
            return make_response({"error": "Bei Community-Drehorten gibt es keine Schadens-Doku"}, 400)
        fields, error = validate(request.get_json() or {})
        if error:
            return make_response({"error": error}, 400)
        now = datetime.utcnow()
        damage = EquipmentDamage(equipment_id=id, source='admin' if identity.get('role') == 'admin' else 'listing',
                                 reported_by_type=_actor(identity, True), reported_by_id=identity.get('id'),
                                 status='active', created_at=now, confirmed_at=now, **fields)
        history_add(damage, _actor(identity, True), 'dokumentiert')
        db.session.add(damage)
        db.session.commit()
        return make_response(serialize(damage), 201)


class EquipmentDamageById(Resource):
    @jwt_required()
    @require_active_permission()
    def patch(self, id, did):
        """action: update | repair | confirm | dispute (nur Anbieter:in bzw. Moderation)."""
        equipment = Equipment.query.get(id)
        damage = EquipmentDamage.query.filter_by(id=did, equipment_id=id).first()
        if not equipment or not damage:
            return make_response({"error": "Eintrag nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_manage_equipment(identity, equipment):
            return make_response({"error": "Nur die Anbieter:in kann das ändern"}, 403)
        is_admin = identity.get('role') == 'admin'
        data = request.get_json() or {}
        action = data.get('action')
        who = _actor(identity, True)
        locked = in_active_rental(id) and not is_admin

        if action == 'update':
            if damage.status == 'repaired':
                return make_response({"error": "Behobene Einträge kann man nicht mehr ändern"}, 409)
            if locked:
                return make_response({"error": "Während einer laufenden Ausleihe kannst du Einträge nicht ändern"}, 409)
            # schon gespeicherte Fotos bleiben erlaubt (das Formular schickt sie mit, core/uploads.py)
            known = {p.get('url') for p in _json_list(damage.photos) if isinstance(p, dict)}
            fields, error = validate(data, partial=True, known_urls=known)
            if error:
                return make_response({"error": error}, 400)
            for key, value in fields.items():
                setattr(damage, key, value)
            history_add(damage, who, 'geändert: ' + ', '.join(sorted(fields)) if fields else 'geändert')
        elif action == 'repair':
            if damage.status == 'repaired':
                return make_response({"error": "Ist schon als behoben markiert"}, 409)
            if locked:
                return make_response({"error": "Während einer laufenden Ausleihe kannst du nichts als behoben markieren"}, 409)
            note = clean_text(data.get('note'))[:300]
            photo = clean_text(data.get('photo'))
            if photo and not photo_ok(photo):
                return make_response({"error": "Ungültiges Foto – bitte über „Foto hochladen“ hinzufügen"}, 400)
            damage.status, damage.repaired_at = 'repaired', datetime.utcnow()
            damage.repaired_note, damage.repair_photo = note or None, photo or None
            history_add(damage, who, 'als behoben markiert' + (f': {note}' if note else ''))
        elif action == 'confirm':
            if damage.status not in ('pending', 'disputed'):
                return make_response({"error": "Nur gemeldete Einträge kann man bestätigen"}, 409)
            damage.status, damage.confirmed_at = 'active', datetime.utcnow()
            history_add(damage, who, 'von der Moderation bestätigt' if is_admin else 'von der Anbieter:in bestätigt')
            if is_admin:
                from core.restrictions import log_admin_action
                log_admin_action(identity.get('id'), 'confirm_damage_entry', 'equipment', id, {'title': damage.title})
            if damage.agreement_id:
                agreement = RentalAgreement.query.get(damage.agreement_id)
                if agreement:
                    notify_party(agreement, 'user', '✅ Vorschaden bestätigt',
                                 f'Der gemeldete Vorschaden „{damage.title}“ an {rental_label(agreement)} ist bestätigt.', email=False)
        elif action == 'dispute':
            if damage.status != 'pending':
                return make_response({"error": "Nur offene Meldungen kann man bestreiten"}, 409)
            text = clean_text(data.get('text'))
            if len(text) < 10:
                return make_response({"error": "Bitte begründe kurz (mind. 10 Zeichen)"}, 400)
            damage.status = 'disputed'
            history_add(damage, who, f'bestritten: {text[:300]}')
            dispute = Report(reporter_id=identity.get('id'), reporter_type=identity.get('role'), report_type='rental',
                             reported_agreement_id=damage.agreement_id, reported_equipment_id=id,
                             category='vorschaden_bestritten',
                             description=f'Vorschaden „{damage.title}“ (Eintrag {damage.id}) bestritten: {text[:500]}')
            db.session.add(dispute)
            db.session.flush()
            from core.cases import announce   # vorher keine Glocke an die Moderation (2026-10-20)
            announce('report', dispute.id, '⚖️ Vorschaden bestritten', f'„{damage.title}“: {text[:150]}')
            if damage.agreement_id:
                agreement = RentalAgreement.query.get(damage.agreement_id)
                if agreement:
                    notify_party(agreement, 'user', '⚠️ Vorschaden bestritten',
                                 f'Die Anbieter:in bestreitet den gemeldeten Vorschaden „{damage.title}“. Die Moderation prüft das.', email=False)
        else:
            return make_response({"error": "Unbekannte Aktion"}, 400)
        db.session.commit()
        return make_response(serialize(damage), 200)

    @jwt_required()
    def delete(self, id, did):
        """Loeschen nur kurz nach dem Anlegen (Tippfehler) durch die anlegende Seite, sonst Moderation."""
        damage = EquipmentDamage.query.filter_by(id=did, equipment_id=id).first()
        if not damage:
            return make_response({"error": "Eintrag nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if identity.get('role') != 'admin':
            equipment = Equipment.query.get(id)
            mine = (damage.reported_by_type == 'owner' and equipment and can_manage_equipment(identity, equipment)) or \
                   (damage.reported_by_type == identity.get('role') and damage.reported_by_id == identity.get('id'))
            if not mine:
                return make_response({"error": "Keine Berechtigung"}, 403)
            if datetime.utcnow() > damage.created_at + timedelta(minutes=DELETE_WINDOW_MIN):
                return make_response({"error": f"Löschen geht nur in den ersten {DELETE_WINDOW_MIN} Minuten. "
                                               "Danach: als behoben markieren oder die Moderation fragen."}, 409)
        if identity.get('role') == 'admin':
            from core.restrictions import log_admin_action
            log_admin_action(identity.get('id'), 'delete_damage_entry', 'equipment', id, {'title': damage.title, 'status': damage.status})
        db.session.delete(damage)
        db.session.commit()
        return make_response('', 204)


class AgreementDamages(Resource):
    @jwt_required()
    def get(self, id):
        """Schaeden der Anzeige aus Sicht dieser Ausleihe (vor/nach der Uebergabe)."""
        agreement = RentalAgreement.query.get(id)
        if not agreement or not agreement.cart_item:
            return make_response({"error": "Ausleihe nicht gefunden"}, 404)
        identity = get_current_user_identity()
        side = agreement_side(identity, agreement)
        if side not in ('user', 'owner') and identity.get('role') != 'admin':
            return make_response({"error": "Keine Berechtigung"}, 403)
        data = grouped(agreement.cart_item.equipment_id, agreement)
        now = datetime.utcnow()
        handed = agreement.handed_over_at
        data['can_report'] = bool(side == 'user' and agreement.confirmed_at and agreement.agreement_status == 'active'
                                  and (handed is None or now <= handed + timedelta(minutes=REPORT_WINDOW_MIN)))
        data['report_until'] = (handed + timedelta(minutes=REPORT_WINDOW_MIN)).isoformat() + 'Z' if handed else None
        return make_response(data, 200)

    @jwt_required()
    @require_active_permission()
    def post(self, id):
        """Mieter:in meldet einen Vorschaden -- bis zur Uebergabe + REPORT_WINDOW_MIN Minuten."""
        agreement = RentalAgreement.query.get(id)
        if not agreement or not agreement.cart_item:
            return make_response({"error": "Ausleihe nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if agreement_side(identity, agreement) != 'user':
            return make_response({"error": "Vorschäden meldet die Mieter:in. Als Anbieter:in dokumentierst du sie bei der Anzeige."}, 403)
        if not agreement.confirmed_at or agreement.agreement_status != 'active':
            return make_response({"error": "Vorschäden kannst du ab der verbindlichen Bestätigung melden"}, 409)
        handed = agreement.handed_over_at
        if handed and datetime.utcnow() > handed + timedelta(minutes=REPORT_WINDOW_MIN):
            return make_response({"error": f"Vorschäden kannst du bis {REPORT_WINDOW_MIN} Minuten nach der Übergabe melden. "
                                           "Später: „Schaden melden“ bzw. „Problem melden“."}, 409)
        fields, error = validate(request.get_json() or {})
        if error:
            return make_response({"error": error}, 400)
        damage = EquipmentDamage(equipment_id=agreement.cart_item.equipment_id, agreement_id=agreement.id,
                                 source='handover', reported_by_type='user', reported_by_id=identity.get('id'),
                                 status='pending', created_at=datetime.utcnow(), **fields)
        history_add(damage, 'user', 'als Vorschaden gemeldet')
        db.session.add(damage)
        notify_party(agreement, 'owner', '🔎 Vorschaden gemeldet',
                     f'Bei {rental_label(agreement)} wurde ein Vorschaden gemeldet: „{damage.title}“. Bitte bestätige oder bestreite ihn.')
        db.session.commit()
        return make_response(serialize(damage, agreement), 201)


api.add_resource(EquipmentDamages, '/equipment/<int:id>/damages')
api.add_resource(EquipmentDamageById, '/equipment/<int:id>/damages/<int:did>')
api.add_resource(AgreementDamages, '/rental/agreements/<int:id>/damages')
