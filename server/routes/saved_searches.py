"""Gespeicherte Suchen verwalten (2026-10-06). Regeln und Abgleich: core/saved_searches.py."""
import json

from flask import make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource

from config import api, db
from core.collaborators import canonical_key
from core.identity import get_current_user_identity
from core.saved_searches import KINDS, MAX_SEARCHES, clean_filters, describe
from core.timefmt import utc_iso
from models import SavedSearch
from core.inputs import clean_text


def _person():
    identity = get_current_user_identity()
    return canonical_key(identity.get('role'), identity.get('id'))


def _dict(s):
    filters = json.loads(s.filters or '{}')
    return {'id': s.id, 'kind': s.kind, 'name': s.name, 'filters': filters, 'notify': s.notify,
            'summary': describe(s.kind, filters), 'match_count': s.match_count or 0,
            'last_match_at': utc_iso(s.last_match_at), 'created_at': utc_iso(s.created_at)}


class MySavedSearches(Resource):
    @jwt_required()
    def get(self):
        ptype, pid = _person()
        rows = SavedSearch.query.filter_by(person_type=ptype, person_id=pid).order_by(SavedSearch.created_at.desc()).all()
        return make_response([_dict(s) for s in rows], 200)

    @jwt_required()
    def post(self):
        ptype, pid = _person()
        data = request.get_json() or {}
        kind = data.get('kind')
        if kind not in KINDS:
            return make_response({"error": "Unbekannte Art"}, 400)
        if SavedSearch.query.filter_by(person_type=ptype, person_id=pid).count() >= MAX_SEARCHES:
            return make_response({"error": f"Höchstens {MAX_SEARCHES} gespeicherte Suchen. Lösch bitte eine alte."}, 409)
        filters = clean_filters(kind, data.get('filters'))
        name = clean_text(data.get('name'))[:80] or describe(kind, filters)
        for s in SavedSearch.query.filter_by(person_type=ptype, person_id=pid, kind=kind).all():
            if json.loads(s.filters or '{}') == filters:
                return make_response({"error": "Diese Suche hast du schon gespeichert", "id": s.id}, 409)
        search = SavedSearch(person_type=ptype, person_id=pid, kind=kind, name=name,
                             filters=json.dumps(filters, ensure_ascii=False), notify=data.get('notify', True) is not False)
        db.session.add(search)
        db.session.commit()
        return make_response(_dict(search), 201)


class MySavedSearchById(Resource):
    def _own(self, sid):
        ptype, pid = _person()
        return SavedSearch.query.filter_by(id=sid, person_type=ptype, person_id=pid).first()

    @jwt_required()
    def patch(self, sid):
        search = self._own(sid)
        if not search:
            return make_response({"error": "Nicht gefunden"}, 404)
        data = request.get_json() or {}
        if 'notify' in data:
            search.notify = bool(data['notify'])
        if data.get('name'):
            search.name = str(data['name']).strip()[:80]
        db.session.commit()
        return make_response(_dict(search), 200)

    @jwt_required()
    def delete(self, sid):
        search = self._own(sid)
        if not search:
            return make_response({"error": "Nicht gefunden"}, 404)
        db.session.delete(search)
        db.session.commit()
        return make_response('', 204)


api.add_resource(MySavedSearches, '/my/saved-searches')
api.add_resource(MySavedSearchById, '/my/saved-searches/<int:sid>')
