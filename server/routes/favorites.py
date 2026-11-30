"""Favoriten (Anzeigen und Personen merken). Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
from config import api, db
from core.identity import get_current_user_identity
from flask import make_response
from flask_jwt_extended import jwt_required
from flask_restful import Resource
from models import Equipment, OwnerFavorite, UserFavorite
# --- Ende Importe ---

#-----------------------------------------------Favoriting for Users and Owners Routes-----------------------------------------------------------------------------#
class UserFavoriteEquipment(Resource):
    @jwt_required()
    def post(self, user_id,equipment_id ):
        identity = get_current_user_identity()
        if not (identity.get('role') == 'user' and identity.get('id') == user_id):
            return make_response({"error": "Keine Berechtigung für diese Favoritenliste"}, 403)
        try:
        #need a way to input, owner_id and owner maybe a 2 step process?
            existing_favorite = UserFavorite.query.filter_by(user_id=user_id, equipment_id=equipment_id).first()
            if existing_favorite:
                raise ValueError("You have already favorited this equipment")
            
            # Nummern aus der (geprueften) Adresse, nie aus dem Inhalt (2026-10-21, GESAMTPRUEFUNG F39): vorher konnte
            # man mit {"user_id": ...} Favoriten fuer andere Personen anlegen; ohne Inhalt -> 500.
            # Nur sichtbare Anzeigen merken (F57): vorher auch interne Institutions-Anzeigen per Nummer -- deren Inhalt
            # stand danach in der eigenen Sitzung
            from routes.equipment import listing_visible
            if not listing_visible(Equipment.query.get(equipment_id), identity):
                return make_response({"error": "Anzeige nicht gefunden"}, 404)
            new_favorite = UserFavorite(equipment_id=equipment_id, user_id=user_id)
            db.session.add(new_favorite)
            db.session.commit()

            response = make_response(new_favorite.to_dict(), 201)
            return response
        
        except ValueError:
            return make_response({"error": "Schon gemerkt"}, 409)

api.add_resource(UserFavoriteEquipment, '/user/<int:user_id>/favorite/equipment/<int:equipment_id>')

class UserFavoriteOwner(Resource):
    @jwt_required()
    def post(self, user_id, owner_id):
        identity = get_current_user_identity()
        if not (identity.get('role') == 'user' and identity.get('id') == user_id):
            return make_response({"error": "Keine Berechtigung für diese Favoritenliste"}, 403)
        try:
            existing_favorite = UserFavorite.query.filter_by(user_id=user_id, owner_id=owner_id).first()
            if existing_favorite:
                raise ValueError("You have already favorited this equipment")
            
            new_favorite = UserFavorite(
                user_id=user_id, owner_id=owner_id)   # aus der Adresse (siehe oben)
            db.session.add(new_favorite)
            db.session.commit()

            response = make_response(new_favorite.to_dict(), 201)
            return response
        
        except ValueError:
            return make_response({"error": "Schon gemerkt"}, 409)

api.add_resource(UserFavoriteOwner, '/user/<int:user_id>/favorite/owner/<int:owner_id>')

class RemoveUserEquipmentFavorite(Resource):
    @jwt_required()
    def delete(self, user_id, equipment_id):
        identity = get_current_user_identity()
        if not (identity.get('role') == 'user' and identity.get('id') == user_id):
            return make_response({"error": "Keine Berechtigung für diese Favoritenliste"}, 403)
        favorite = UserFavorite.query.filter_by(user_id=user_id, equipment_id=equipment_id).first()

        if favorite:
            db.session.delete(favorite)
            db.session.commit()
            response = make_response({"message":"Gelöscht"}, 204)
            return response
        else:
            response = make_response({
            "error": "Favorit nicht gefunden"
            }, 404)
            return response

api.add_resource(RemoveUserEquipmentFavorite, '/remove/user/<int:user_id>/favorite/equipment/<int:equipment_id>')

#------------------------------------------OWNER FAVORITING------------------------------
class RemoveUserOwnerFavorite(Resource):
    @jwt_required()
    def delete(self, user_id, owner_id):
        identity = get_current_user_identity()
        if not (identity.get('role') == 'user' and identity.get('id') == user_id):
            return make_response({"error": "Keine Berechtigung für diese Favoritenliste"}, 403)
        favorite = UserFavorite.query.filter_by(user_id=user_id, owner_id=owner_id).first()

        if favorite:
            db.session.delete(favorite)
            db.session.commit()
            response = make_response({"message":"Gelöscht"}, 204)
            return response
        else:
            response = make_response({
            "error": "Favorit nicht gefunden"
            }, 404)
            return response

api.add_resource(RemoveUserOwnerFavorite, '/remove/user/<int:user_id>/favorite/owner/<int:owner_id>')

class OwnerFavoriteUser(Resource):
    @jwt_required()
    def post(self, owner_id, user_id):
        identity = get_current_user_identity()
        if not (identity.get('role') == 'owner' and identity.get('id') == owner_id):
            return make_response({"error": "Keine Berechtigung für diese Favoritenliste"}, 403)
        try:
            existing_favorite = OwnerFavorite.query.filter_by(owner_id=owner_id, user_id=user_id).first()
            if existing_favorite:
                raise ValueError("You have already favorited this user")
            
            new_favorite = OwnerFavorite(owner_id=owner_id, user_id=user_id)   # aus der Adresse (siehe oben)
            db.session.add(new_favorite)
            db.session.commit()

            response = make_response(new_favorite.to_dict(), 201)
            return response
        except ValueError:
            return make_response({"error": "Schon gemerkt"}, 409)

api.add_resource(OwnerFavoriteUser, '/owner/<int:owner_id>/favorite/user/<int:user_id>')

class RemoveOwnerFavorite(Resource):
    @jwt_required()
    def delete(self, owner_id, user_id):
        identity = get_current_user_identity()
        if not (identity.get('role') == 'owner' and identity.get('id') == owner_id):
            return make_response({"error": "Keine Berechtigung für diese Favoritenliste"}, 403)
        favorite = OwnerFavorite.query.filter_by(owner_id=owner_id, user_id=user_id).first()

        if favorite:
            db.session.delete(favorite)
            db.session.commit()
            response = make_response({"message":"Gelöscht"}, 204)
            return response
        else:
            response = make_response({
            "error": "Favorit nicht gefunden"
            }, 404)
            return response

api.add_resource(RemoveOwnerFavorite, '/remove/owner/<int:owner_id>/favorite/user/<int:user_id>')
