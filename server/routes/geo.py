"""Ortssuche ueber den eigenen Server (Audit F148/F151, 29.10.2026): Strassen-Vorschlaege, Adresse -> Punkt, PLZ -> Ort.
Logik und Regeln (1 Abruf/Sekunde bei Nominatim, Zwischenspeicher, kein Autocomplete): core/geocode.py."""
from config import account_key, api, limiter
from core import geocode
from flask import make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource

BUSY = "Die Ortssuche ist gerade ausgelastet. Bitte tippe in einer Sekunde noch einmal auf „Suchen“."
DOWN = "Die Ortssuche ist gerade nicht erreichbar. Du kannst PLZ, Stadt und Straße auch von Hand eintragen."


def _answer(call):
    try:
        return make_response(call(), 200)
    except geocode.GeoBusy:
        return make_response({"error": BUSY}, 429)
    except geocode.GeoUnavailable:
        return make_response({"error": DOWN}, 502)


class GeoStreetSearch(Resource):
    """GET /geo/search?q=... -- Strassen-Vorschlaege fuer Anzeigen-Formulare. Nur Angemeldete, nur auf Knopfdruck der Oberflaeche."""
    decorators = [limiter.limit("20 per minute", key_func=account_key)]

    @jwt_required()
    def get(self):
        return _answer(lambda: {"items": geocode.search_streets(request.args.get('q'))})


class GeoPlace(Resource):
    """GET /geo/place?q=... -- Adresse -> Punkt fuer die Karte auf Detailseiten (auch Gaeste; die Adresse stammt aus dem, was die
    Person ohnehin sehen darf). Antwort {lat, lon, street_level} oder {}."""
    decorators = [limiter.limit("30 per minute")]

    def get(self):
        return _answer(lambda: geocode.place(request.args.get('q')))


class GeoLocality(Resource):
    """GET /geo/ort?plz=12345 -- Ort + Bundesland zu einer PLZ, die die Daten im Browser nicht kennen. Antwort {city, state} oder {}."""
    decorators = [limiter.limit("30 per minute")]

    def get(self):
        return _answer(lambda: geocode.locality(request.args.get('plz')))


api.add_resource(GeoStreetSearch, '/geo/search')
api.add_resource(GeoPlace, '/geo/place')
api.add_resource(GeoLocality, '/geo/ort')
