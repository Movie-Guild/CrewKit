"""Anzeigen-Extras (2026-10-06): Kalender-Abgleich (iCal), Wartungs-Heft, Set-Inhalt, Einladen."""
import hashlib
import hmac
from datetime import datetime

from flask import Response, make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource

from config import api, app, db
from core.ical import check_url, export, new_token, sync
from core.identity import can_manage_equipment, get_current_user_identity
from core.restrictions import require_active_permission
from models import Equipment, EquipmentServiceEntry, User
from core.inputs import clean_text, parse_day

MAX_KIT_ITEMS = 30


def clean_kit(raw):
    """[{qty, name}] -> (liste, fehler)."""
    if raw in (None, '', []):
        return [], None
    if not isinstance(raw, list) or len(raw) > MAX_KIT_ITEMS:
        return None, f'Höchstens {MAX_KIT_ITEMS} Teile im Set'
    out = []
    for item in raw:
        name = str((item or {}).get('name') or '').strip()[:80]
        try:
            qty = max(1, min(99, int((item or {}).get('qty') or 1)))
        except (TypeError, ValueError):
            qty = 1
        if name:
            out.append({'qty': qty, 'name': name})
    return out, None


class EquipmentCalendarFeed(Resource):
    def get(self, id):
        equipment = Equipment.query.get(id)
        token = request.args.get('token') or ''
        # Als Bytes vergleichen: compare_digest wirft bei Nicht-ASCII-Text ("?token=%C3%A4") einen TypeError -> 500 statt 404
        if not equipment or not equipment.ical_token or not hmac.compare_digest(token.encode('utf-8'), equipment.ical_token.encode('utf-8')):
            return make_response({"error": "Nicht gefunden"}, 404)
        return Response(export(equipment), mimetype='text/calendar',
                        headers={'Content-Disposition': f'inline; filename="crewkit-{id}.ics"'})


class EquipmentCalendarSettings(Resource):
    def _own(self, id):
        equipment = Equipment.query.get(id)
        if not equipment:
            return None, make_response({"error": "Anzeige nicht gefunden"}, 404)
        if not can_manage_equipment(get_current_user_identity(), equipment):
            return None, make_response({"error": "Nur für die Anbieter:in"}, 403)
        return equipment, None

    @jwt_required()
    def get(self, id):
        equipment, error = self._own(id)
        if error:
            return error
        return make_response({'export_path': f'/equipment/{id}/calendar.ics?token={equipment.ical_token}' if equipment.ical_token else None,
                              'import_url': equipment.ical_import_url,
                              'synced_at': equipment.ical_synced_at.isoformat() + 'Z' if equipment.ical_synced_at else None}, 200)

    @jwt_required()
    @require_active_permission()
    def post(self, id):
        """action: new_token (Export-Link erzeugen/erneuern) | set_import {url} | sync | remove_import"""
        equipment, error = self._own(id)
        if error:
            return error
        data = request.get_json() or {}
        action = data.get('action')
        if action == 'new_token':
            equipment.ical_token = new_token()
            db.session.commit()
        elif action == 'set_import':
            url = clean_text(data.get('url'))
            problem = check_url(url)
            if problem:
                return make_response({"error": problem}, 400)
            equipment.ical_import_url = url[:1000]
            db.session.commit()
            n, problem = sync(equipment)
            if problem:
                return make_response({"error": problem}, 400)
            return make_response({'imported_days': n}, 200)
        elif action == 'sync':
            n, problem = sync(equipment)
            if problem:
                return make_response({"error": problem}, 400)
            return make_response({'imported_days': n}, 200)
        elif action == 'remove_import':
            from core.ical import IMPORT_REASON
            from models import EquipmentBlockedDate
            EquipmentBlockedDate.query.filter_by(equipment_id=id, reason=IMPORT_REASON).delete()
            equipment.ical_import_url, equipment.ical_synced_at = None, None
            db.session.commit()
        else:
            return make_response({"error": "Unbekannte Aktion"}, 400)
        return self.get(id)


class EquipmentServiceLog(Resource):
    def get(self, id):
        from routes.equipment import listing_visible   # interne/unveroeffentlichte Anzeigen nicht (F57)
        if not listing_visible(Equipment.query.get(id)):
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        rows = EquipmentServiceEntry.query.filter_by(equipment_id=id).order_by(EquipmentServiceEntry.done_on.desc()).limit(50).all()
        return make_response([{'id': r.id, 'done_on': r.done_on.isoformat(), 'title': r.title, 'note': r.note} for r in rows], 200)

    @jwt_required()
    @require_active_permission()
    def post(self, id):
        equipment = Equipment.query.get(id)
        if not equipment:
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        if not can_manage_equipment(get_current_user_identity(), equipment):
            return make_response({"error": "Nur für die Anbieter:in"}, 403)
        data = request.get_json() or {}
        title = clean_text(data.get('title'))
        if len(title) < 3:
            return make_response({"error": "Was wurde gemacht? (mind. 3 Zeichen)"}, 400)
        from core.rental_flow import today_local   # deutsches Datum, nicht UTC
        try:
            done_on = parse_day(data.get('done_on') or today_local().isoformat())
        except ValueError:
            return make_response({"error": "Datum bitte als JJJJ-MM-TT"}, 400)
        if done_on > today_local():
            return make_response({"error": "Das Datum liegt in der Zukunft"}, 400)
        row = EquipmentServiceEntry(equipment_id=id, done_on=done_on, title=title[:120], note=clean_text(data.get('note'))[:300] or None)
        db.session.add(row)
        db.session.commit()
        return make_response({'id': row.id, 'done_on': row.done_on.isoformat(), 'title': row.title, 'note': row.note}, 201)


class EquipmentServiceLogById(Resource):
    @jwt_required()
    def delete(self, id, sid):
        equipment = Equipment.query.get(id)
        row = EquipmentServiceEntry.query.filter_by(id=sid, equipment_id=id).first()
        if not equipment or not row:
            return make_response({"error": "Nicht gefunden"}, 404)
        if not can_manage_equipment(get_current_user_identity(), equipment):
            return make_response({"error": "Nur für die Anbieter:in"}, 403)
        db.session.delete(row)
        db.session.commit()
        return make_response('', 204)


def referral_code(user_id):
    secret = app.config.get('SECRET_KEY') or app.config.get('JWT_SECRET_KEY')   # nie ein fester Ersatzwert (offener Quellcode)
    if not secret:
        raise RuntimeError('Kein Server-Schluessel fuer Einladungs-Codes')
    sig = hmac.new(str(secret).encode(), f'ref-{user_id}'.encode(), hashlib.sha256).hexdigest()[:6]
    return f'{user_id}-{sig}'


def user_from_code(code):
    code = str(code or '')
    if not code.isascii():   # compare_digest wirft bei Nicht-ASCII einen TypeError (und int() nimmt auch arabische Ziffern) -> sonst 500 bei der Anmeldung
        return None
    try:
        uid = int(code.split('-')[0])
    except ValueError:
        return None
    return uid if hmac.compare_digest(referral_code(uid).encode(), code.encode()) else None


class MyReferral(Resource):
    @jwt_required()
    def get(self):
        from core.age import user_of
        user = user_of(get_current_user_identity())
        if not user:
            return make_response({"error": "Nur mit Nutzerkonto"}, 400)
        # Nur Eingeladene mit bestaetigter Adresse zaehlen (2026-11-06): sonst reichten drei Schein-Registrierungen fuer "Botschafter:in"
        count = User.query.filter(User.referred_by == user.id, User.email_verified_at.isnot(None)).count()
        return make_response({'code': referral_code(user.id), 'path': f'/signup?ref={referral_code(user.id)}', 'count': count}, 200)


api.add_resource(EquipmentCalendarFeed, '/equipment/<int:id>/calendar.ics')
api.add_resource(EquipmentCalendarSettings, '/equipment/<int:id>/calendar')
api.add_resource(EquipmentServiceLog, '/equipment/<int:id>/service')
api.add_resource(EquipmentServiceLogById, '/equipment/<int:id>/service/<int:sid>')
api.add_resource(MyReferral, '/my/referral')
