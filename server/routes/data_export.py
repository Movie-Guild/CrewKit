"""Meine Daten herunterladen (I11, 30.10.2026): POST /my/data-export mit Passwort (+ Zwei-Faktor-Code) -> JSON-Datei. Inhalt: core/data_export.py."""
import json
from datetime import date

from flask import make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource

from config import account_key, api, limiter
from core.identity import get_current_user_identity
from core.sessions import confirm_identity
from models import EquipmentOwner, User


class MyDataExport(Resource):
    # Eine Datei mit allen persoenlichen Daten: nur mit Passwort (und Code, falls Zwei-Faktor an), selten, nie zwischengespeichert.
    decorators = [limiter.limit("5 per hour", key_func=account_key)]

    @jwt_required()
    def post(self):
        identity = get_current_user_identity()
        kind = 'owner' if identity.get('role') == 'owner' else 'user'
        account = (EquipmentOwner if kind == 'owner' else User).query.get(identity.get('id'))
        if account is None or account.anonymized_at:
            return make_response({"error": "Konto nicht gefunden"}, 404)
        problem = confirm_identity(account, kind, request.get_json(silent=True))
        if problem:
            return make_response(*problem)
        from core.data_export import build_export
        body = json.dumps(build_export(kind, account.id), ensure_ascii=False, indent=2).encode('utf-8')
        response = make_response(body, 200)
        response.headers['Content-Type'] = 'application/json; charset=utf-8'
        response.headers['Content-Disposition'] = f'attachment; filename="crewkit-meine-daten-{date.today().isoformat()}.json"'
        response.headers['Cache-Control'] = 'no-store'
        return response


api.add_resource(MyDataExport, '/my/data-export')
