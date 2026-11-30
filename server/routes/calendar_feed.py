"""Kalender-Abo "Meine Drehtage" (2026-11-04, Fahrplan I22). Logik und Sicherheitsregeln: core/calendar_feed.py.

GET  /calendar/drehtage/<Schluessel>.ics   oeffentlich (der Schluessel IST die Berechtigung), nur Lesen, nie zwischengespeichert
GET  /my/calendar-feed                      Anmeldung: ist ein Link aktiv, seit wann, zuletzt abgerufen (der Schluessel selbst ist nicht abrufbar)
POST /my/calendar-feed {action}             Anmeldung: "create" (neu erzeugen, alter Link ungueltig; Antwort mit Pfad, EINMALIG) | "revoke" (abschalten)
Nur fuer Nutzerkonten (auch Admin-Konten sind Nutzerkonten); reine Anbieter-Konten haben keine Projekt-Mitgliedschaft als Nutzer."""
from flask import Response, make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource

from config import account_key, api, limiter
from core import calendar_feed
from core.identity import get_current_user_identity
from models import User
from payments.stripe_provider import FRONTEND_URL

NOT_FOUND = {"error": "Nicht gefunden"}


class DrehtageFeed(Resource):
    # Kalender-Dienste (z. B. Google) rufen von wenigen gemeinsamen Adressen ab: grosszuegig, nur gegen Missbrauch
    decorators = [limiter.limit("300 per hour")]

    def get(self, token):
        user = calendar_feed.user_for_token(token)
        if user is None:
            return make_response(NOT_FOUND, 404)
        response = Response(calendar_feed.build_feed(user, FRONTEND_URL.rstrip('/')), mimetype='text/calendar')
        response.headers['Content-Disposition'] = 'inline; filename="crewkit-drehtage.ics"'
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Robots-Tag'] = 'noindex'
        return response


class MyCalendarFeed(Resource):
    decorators = [limiter.limit("30 per hour", key_func=account_key)]

    def _user(self):
        identity = get_current_user_identity()
        if identity.get('role') not in ('user', 'admin'):
            return None, make_response({"error": "Nur für Nutzerkonten"}, 403)
        user = User.query.get(identity.get('id'))
        if user is None or user.anonymized_at:
            return None, make_response({"error": "Konto nicht gefunden"}, 404)
        return user, None

    @jwt_required()
    def get(self):
        user, error = self._user()
        return error or make_response(calendar_feed.status(user.id), 200)

    @jwt_required()
    def post(self):
        user, error = self._user()
        if error:
            return error
        action = (request.get_json(silent=True) or {}).get('action')
        if action == 'create':
            token = calendar_feed.rotate(user)
            response = make_response({**calendar_feed.status(user.id), 'path': f'calendar/drehtage/{token}.ics'}, 200)
            response.headers['Cache-Control'] = 'no-store'
            return response
        if action == 'revoke':
            calendar_feed.revoke(user.id)
            return make_response(calendar_feed.status(user.id), 200)
        return make_response({"error": "Unbekannte Aktion"}, 400)


api.add_resource(DrehtageFeed, '/calendar/drehtage/<string:token>.ics')
api.add_resource(MyCalendarFeed, '/my/calendar-feed')
