"""Web-Push (2026-11-21, freiwillig). Logik, Verschluesselung und Datenschutz-Regeln: core/push.py.

GET    /push/config          Anmeldung: {enabled, public_key} -- public_key nur, wenn der Server Web-Push eingeschaltet hat (VAPID_PRIVATE_KEY)
GET    /my/push              Anmeldung: {enabled, devices: [{id, device_label, created_at, last_seen_at, last_success_at}]} -- nie Endpunkt oder Schluessel
POST   /push/subscriptions   Anmeldung: Abo aus dem Browser ({endpoint, keys: {p256dh, auth}}) speichern bzw. dem Konto zuordnen (201 neu, 200 bekannt)
DELETE /push/subscriptions   Anmeldung: {endpoint} (dieses Geraet) | {id} | {all: true}
POST   /push/test            Anmeldung: Test-Hinweis an die eigenen Geraete (3 je Stunde)
"""
from flask import make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource

from config import account_key, api, limiter
from core import push
from core.identity import get_current_user_identity

OFF = {"error": "Hinweise aufs Gerät sind auf diesem Server nicht eingeschaltet"}


def _device(row):
    return {'id': row.id, 'device_label': row.device_label,
            'created_at': row.created_at.isoformat() if row.created_at else None,
            'last_seen_at': row.last_seen_at.isoformat() if row.last_seen_at else None,
            'last_success_at': row.last_success_at.isoformat() if row.last_success_at else None}


class PushConfig(Resource):
    decorators = [limiter.limit("120 per hour", key_func=account_key)]

    @jwt_required()
    def get(self):
        response = make_response({'enabled': push.enabled(), 'public_key': push.public_key()}, 200)
        response.headers['Cache-Control'] = 'no-store'
        return response


class MyPush(Resource):
    decorators = [limiter.limit("120 per hour", key_func=account_key)]

    @jwt_required()
    def get(self):
        rows = push.own_subscriptions(get_current_user_identity())
        response = make_response({'enabled': push.enabled(), 'devices': [_device(r) for r in rows]}, 200)
        response.headers['Cache-Control'] = 'no-store'
        return response


class PushSubscriptions(Resource):
    decorators = [limiter.limit("60 per hour", key_func=account_key)]

    @jwt_required()
    def post(self):
        if not push.enabled():
            return make_response(OFF, 503)
        try:
            row, created = push.save_subscription(get_current_user_identity(), request.get_json(silent=True),
                                                  request.headers.get('User-Agent'))
        except ValueError as exc:
            return make_response({"error": str(exc)}, 400)
        return make_response(_device(row), 201 if created else 200)

    @jwt_required()
    def delete(self):
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return make_response({"error": "Bitte gib das Gerät an"}, 400)
        count = push.remove_subscription(get_current_user_identity(), endpoint=body.get('endpoint'), sub_id=body.get('id'),
                                         everything=body.get('all') is True)
        return make_response({'removed': count}, 200)


class PushTest(Resource):
    decorators = [limiter.limit("3 per hour", key_func=account_key)]

    @jwt_required()
    def post(self):
        if not push.enabled():
            return make_response(OFF, 503)
        sent = push.send_test(get_current_user_identity())
        if not sent:
            return make_response({"error": "Auf deinem Konto ist noch kein Gerät eingeschaltet"}, 409)
        return make_response({'sent': sent}, 200)


api.add_resource(PushConfig, '/push/config')
api.add_resource(MyPush, '/my/push')
api.add_resource(PushSubscriptions, '/push/subscriptions')
api.add_resource(PushTest, '/push/test')
