"""Gaeste-Vorschau: GET /community/preview (oeffentlich, ohne Login). Regeln und Felder: core/guest_preview.py."""
from flask import make_response
from flask_restful import Resource

from config import api, limiter
from core.guest_preview import preview


class CommunityPreview(Resource):
    decorators = [limiter.limit("30 per minute")]

    def get(self):
        response = make_response(preview(), 200)
        response.headers['Cache-Control'] = 'no-store'
        return response


api.add_resource(CommunityPreview, '/community/preview')
