"""Fall-Verlauf und Zustaendigkeit (core/cases.py): Admin-Endpoints (Notizen, Rueckfragen, Uebernehmen, offene Aufgaben)
und Endpoints fuer Beteiligte (Verlauf ihres Falls lesen, antworten)."""
from config import account_key, api, db, limiter
from core import cases
from core.identity import admin_required, get_current_user_identity
from core.restrictions import log_admin_action
from datetime import datetime
from flask import make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource


def _case_or_404(case_type, case_id):
    if case_type not in cases.CASE_TYPES:
        return None, make_response({"error": "Unbekannte Fall-Art"}, 404)
    obj = cases.load(case_type, case_id)
    if obj is None or (case_type == 'org_license' and getattr(obj, 'status', None) != 'active') \
            or (case_type == 'org' and getattr(obj, 'status', None) not in ('active', 'suspended')):
        return None, make_response({"error": "Fall nicht gefunden"}, 404)
    return obj, None


def _meta(case_type, case_id):
    """Zustaendigkeit aus Sicht des anfragenden Admins: Knoepfe 'Uebernehmen'/'Abgeben' richten sich danach (F47)."""
    identity = get_current_user_identity()
    meta = cases.case_meta(case_type, case_id)
    mine = meta['assigned_admin_id'] is not None and meta['assigned_admin_id'] == identity.get('id')
    return {**meta, 'assigned_to_me': mine,
            'can_release': meta['assigned_admin_id'] is not None and (mine or bool(identity.get('is_super_admin')))}


class AdminCaseDetail(Resource):
    @admin_required()
    def get(self, case_type, case_id):
        obj, error = _case_or_404(case_type, case_id)
        if error:
            return error
        return make_response({'notes': cases.notes_for(case_type, case_id, for_admin=True),
                              'parties_can_answer': case_type in cases.PARTY_CASES,
                              **_meta(case_type, case_id)}, 200)


class AdminCaseNotes(Resource):
    @admin_required()
    def post(self, case_type, case_id):
        """{body, visibility: internal|parties, ask: bool}. 'parties' geht als Glocke an die Beteiligten."""
        obj, error = _case_or_404(case_type, case_id)
        if error:
            return error
        data = request.get_json() or {}
        body, err = cases.clean_body(data.get('body'))
        if err:
            return make_response({"error": err}, 400)
        visibility = data.get('visibility', 'internal')
        if visibility not in ('internal', 'parties'):
            return make_response({"error": "visibility: internal oder parties"}, 400)
        if visibility == 'parties' and case_type not in cases.PARTY_CASES:
            return make_response({"error": "Bei dieser Fall-Art gibt es keine Beteiligten, die antworten können"}, 400)
        identity = get_current_user_identity()
        cases.add_note(case_type, case_id, 'admin', identity.get('id'), body, visibility, obj=obj,
                       ask=bool(data.get('ask')) and visibility == 'parties')
        if visibility == 'parties':
            log_admin_action(identity.get('id'), 'case_message', case_type, case_id, {'ask': bool(data.get('ask'))})
        db.session.commit()
        return make_response({'notes': cases.notes_for(case_type, case_id, for_admin=True),
                              **_meta(case_type, case_id)}, 201)


class AdminCaseAssign(Resource):
    @admin_required()
    def post(self, case_type, case_id):
        """{action: take|release}. Uebernehmen geht auch, wenn jemand anderes zustaendig ist (Vertretung) -- steht im Verlauf.
        Wer schon zustaendig ist, kann nicht noch einmal uebernehmen (F47). Abgeben: nur die zustaendige Person oder ein
        Super-Admin (sonst koennte jeder Admin Faelle anderer still freigeben)."""
        obj, error = _case_or_404(case_type, case_id)
        if error:
            return error
        identity = get_current_user_identity()
        me = identity.get('id')
        action = (request.get_json() or {}).get('action')
        row = cases.case_row(case_type, case_id)
        if action == 'take':
            before = row.assigned_admin_id
            if before == me:
                return make_response({"error": "Du bist schon zuständig"}, 409)
            row.assigned_admin_id, row.assigned_at = me, datetime.utcnow()
            db.session.flush()
            name = cases.case_meta(case_type, case_id)['assigned_admin_name']
            cases.system_note(case_type, case_id, f'{name} hat den Fall übernommen' + (' (Vertretung)' if before else ''))
        elif action == 'release':
            if row.assigned_admin_id is None:
                return make_response({"error": "Niemand ist zuständig"}, 409)
            if row.assigned_admin_id != me and not identity.get('is_super_admin'):
                return make_response({"error": "Nur die zuständige Person kann abgeben. Du kannst den Fall übernehmen (Vertretung)."}, 403)
            other = row.assigned_admin_id != me
            name = cases.case_meta(case_type, case_id)['assigned_admin_name'] if other else None
            row.assigned_admin_id, row.assigned_at = None, None
            cases.system_note(case_type, case_id, f'Zuständigkeit von {name} abgegeben (Super-Admin)' if other else 'Zuständigkeit abgegeben')
        else:
            return make_response({"error": "action: take oder release"}, 400)
        log_admin_action(me, f'case_{action}', case_type, case_id)
        db.session.commit()
        return make_response(_meta(case_type, case_id), 200)


class AdminQueue(Resource):
    @admin_required()
    def get(self):
        return make_response(cases.open_items(), 200)


class PartyCaseNotes(Resource):
    """Beteiligte: Verlauf (nur Teil 'parties') lesen und antworten."""
    method_decorators = {'post': [limiter.limit("30 per hour", key_func=account_key)]}

    @jwt_required()
    def get(self, case_type, case_id):
        if case_type not in cases.PARTY_CASES:
            return make_response({"error": "Fall nicht gefunden"}, 404)
        obj, error = _case_or_404(case_type, case_id)
        if error or not cases.is_party(case_type, obj, get_current_user_identity()):
            return make_response({"error": "Fall nicht gefunden"}, 404)
        meta = cases.case_meta(case_type, case_id)
        return make_response({'notes': cases.notes_for(case_type, case_id, for_admin=False),
                              'waiting_on_you': meta['waiting_on'] == 'parties'}, 200)

    @jwt_required()
    def post(self, case_type, case_id):
        if case_type not in cases.PARTY_CASES:
            return make_response({"error": "Fall nicht gefunden"}, 404)
        obj, error = _case_or_404(case_type, case_id)
        identity = get_current_user_identity()
        if error or not cases.is_party(case_type, obj, identity):
            return make_response({"error": "Fall nicht gefunden"}, 404)
        body, err = cases.clean_body((request.get_json() or {}).get('body'))
        if err:
            return make_response({"error": err}, 400)
        cases.add_note(case_type, case_id, identity.get('role'), identity.get('id'), body, 'parties', obj=obj)
        db.session.commit()
        return make_response({'notes': cases.notes_for(case_type, case_id, for_admin=False), 'waiting_on_you': False}, 201)


api.add_resource(AdminQueue, '/admin/queue')
api.add_resource(AdminCaseDetail, '/admin/cases/<string:case_type>/<int:case_id>')
api.add_resource(AdminCaseNotes, '/admin/cases/<string:case_type>/<int:case_id>/notes')
api.add_resource(AdminCaseAssign, '/admin/cases/<string:case_type>/<int:case_id>/assign')
api.add_resource(PartyCaseNotes, '/cases/<string:case_type>/<int:case_id>/notes')
