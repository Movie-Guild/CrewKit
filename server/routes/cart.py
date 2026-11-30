"""Anfrage-Koerbe (Warenkorb) und ihre Positionen. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
from config import api, db
from core.inputs import BadInput, number, record_id
from core.identity import get_current_user_identity
from core.collaborators import person_keys
from core.rental_flow import (
    DECLINED_STATUSES,
    COMMUNITY_PLACE,
    NOT_DELIVERABLE,
    is_blocked,
    detach_project_need,
    ensure_equipment_status,
    label as rental_label,
    notify_party,
    release_stock,
    renter_name,
)
from core.restrictions import require_active_permission
from datetime import datetime
from flask import make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource
from models import Cart, CartItem, Equipment
# --- Ende Importe ---


#----------------------------------------------- Cart / Item Routes -----------------------------------------------------------------------------
class Carts(Resource):
    # GET (alle Koerbe/Ausleihen aller Personen mit Adressen) entfernt 2026-10-20: nie von der Oberflaeche genutzt,
    # reiner Daten-Abzug. Moderation: /admin/agreements (core/admin_agreements.py, ohne Adressen, mit Protokoll).
    @jwt_required()
    def post(self):
        data = request.get_json()
        identity = get_current_user_identity()
        if not (identity.get('role') == 'user' and identity.get('id') == data.get('user_id')):
            return make_response({"error": "Keine Berechtigung für diese Anfrage"}, 403)

        new_cart = Cart(
            total = 0,
            cart_name = data['cart_name'],
            cart_status = data['cart_status'],
            created_at = datetime.utcnow(),
            user_id = data['user_id']
        )

        db.session.add(new_cart)

        db.session.commit()

        response = make_response(new_cart.to_dict(), 201)

        return response

api.add_resource(Carts, "/carts")

class CartByUserID(Resource):
    # def get(self,user_id):
    #     carts = Cart.query.filter(Cart.user_id == user_id).all()
    #     if carts:
    #         carts_dict = [cart.to_dict() for cart in carts]
    #         return make_response(carts_dict,200)
    #     else:
    #         response = make_response({
    #         "error": "Eintrag nicht gefunden"
    #         }, 404)
    #         return response
    @jwt_required()
    def get(self, user_id):
        identity = get_current_user_identity()
        if not (identity.get('role') == 'user' and identity.get('id') == user_id):
            return make_response({"error": "Keine Berechtigung für diese Anfrage"}, 403)

        from core.loading import cart_options
        carts = Cart.query.filter(Cart.user_id == user_id).options(*cart_options()).all()   # F141: Beziehungen vorladen
        carts_dict = [cart.to_dict() for cart in carts]
        return make_response(carts_dict, 200)
        
    @jwt_required()
    def patch(self, user_id):
        identity = get_current_user_identity()
        if not (identity.get('role') == 'user' and identity.get('id') == user_id):
            return make_response({"error": "Keine Berechtigung für diese Anfrage"}, 403)

        cart = Cart.query.filter(Cart.user_id == user_id).first()
        if cart:
            data = request.get_json() or {}
            # Nur Name und Status -- vorher jedes Feld (auch user_id: Korb an Fremde "verschieben")
            if 'cart_name' in data:
                cart.cart_name = str(data['cart_name'] or '').strip()[:200] or cart.cart_name
            if data.get('cart_status') in ('active', 'archived'):
                cart.cart_status = data['cart_status']
            db.session.commit()
            response = make_response(cart.to_dict(), 202)
            return response
        else:
            response = make_response({
            "error": "Eintrag nicht gefunden"
            }, 404)
            return response

    @jwt_required()
    def delete(self, user_id):
        identity = get_current_user_identity()
        if not (identity.get('role') == 'user' and identity.get('id') == user_id):
            return make_response({"error": "Keine Berechtigung für diese Anfrage"}, 403)

        cart = Cart.query.filter(Cart.user_id == user_id).first()

        if cart:
            error = withdraw_cart(cart)
            if error:
                return make_response({"error": error}, 409)
            db.session.delete(cart)
            db.session.commit()
            response = make_response({"message":"Gelöscht"}, 204)
            return response
        else:
            response = make_response({
            "error": "Eintrag nicht gefunden"
            }, 404)
            return response

api.add_resource(CartByUserID, "/user/<int:user_id>/cart")

class UserCartByCartID(Resource):
    @jwt_required()
    def get(self,cart_id, user_id):
        identity = get_current_user_identity()
        if not (identity.get('role') == 'user' and identity.get('id') == user_id):
            return make_response({"error": "Keine Berechtigung für diese Anfrage"}, 403)

        cart = Cart.query.filter_by(id = cart_id, user_id = user_id).first()
        if cart:
            return make_response(cart.to_dict(),200)
        else:
            response = make_response({
            "error": "Eintrag nicht gefunden"
            }, 404)
            return response

    @jwt_required()
    def patch(self, cart_id, user_id):
        identity = get_current_user_identity()
        if not (identity.get('role') == 'user' and identity.get('id') == user_id):
            return make_response({"error": "Keine Berechtigung für diese Anfrage"}, 403)

        cart = Cart.query.filter_by(id = cart_id, user_id = user_id).first()

        if cart:
            data = request.get_json() or {}
            # Nur Name und Status -- vorher jedes Feld (auch user_id: Korb an Fremde "verschieben")
            if 'cart_name' in data:
                cart.cart_name = str(data['cart_name'] or '').strip()[:200] or cart.cart_name
            if data.get('cart_status') in ('active', 'archived'):
                cart.cart_status = data['cart_status']
            db.session.commit()
            response = make_response(cart.to_dict(), 202)
            return response
        else:
            response = make_response({
            "error": "Eintrag nicht gefunden"
            }, 404)
            return response
    
    @jwt_required()
    def delete(self, cart_id, user_id):
        identity = get_current_user_identity()
        if not (identity.get('role') == 'user' and identity.get('id') == user_id):
            return make_response({"error": "Keine Berechtigung für diese Anfrage"}, 403)

        cart = Cart.query.filter_by(id = cart_id, user_id = user_id).first()

        if cart:
            error = withdraw_cart(cart)
            if error:
                return make_response({"error": error}, 409)
            db.session.delete(cart)
            db.session.commit()
            response = make_response({"message":"Gelöscht"}, 204)
            return response
        else:
            response = make_response({
            "error": "Eintrag nicht gefunden"
            }, 404)
            return response

api.add_resource(UserCartByCartID, "/user/<int:user_id>/cart/<int:cart_id>")

def withdraw_cart(cart):
    """Ganzen Korb loeschen: offene Anfragen mit Bescheid zurueckziehen. Laufende und
    abgeschlossene Ausleihen blockieren (vorher loeschte das sie still mit -- auch fuer die
    andere Seite)."""
    agreements = [a for item in cart.cart_item for a in item.agreements]
    if any(a.agreement_status == 'active' for a in agreements):
        return 'Darin ist eine laufende Ausleihe – bitte erst die Rückgabe bestätigen'
    if any(a.agreement_status in ('completed', 'cancelled') for a in agreements):
        return 'Darin sind abgeschlossene Ausleihen – die bleiben als Nachweis für euch beide erhalten'
    for agreement in agreements:
        if agreement.agreement_status not in DECLINED_STATUSES:
            notify_party(agreement, 'owner', 'Anfrage zurückgezogen',
                         f'{renter_name(agreement)} hat die Anfrage für {rental_label(agreement)} zurückgezogen.',
                         url='/dashboard')
        release_stock(agreement)
        detach_project_need(agreement.id)
    return None


def apply_item_changes(cart_item, data):
    """Nur Menge und Dauer aendern -- und nur, solange die Anbieter:in noch nicht zugesagt
    hat. Vorher wurde JEDES mitgeschickte Feld uebernommen (Preis, Geraet, Korb ...)."""
    if any(a.owner_decision == 'accept' or a.agreement_status not in ('in-progress',) for a in cart_item.agreements):
        return 'Schon zugesagt – Änderungen bitte im Chat absprechen'
    changes = {}
    for key in ('quantity', 'rental_length'):
        if key in data:
            try:
                value = number(data[key])
            except BadInput:
                return 'Ungültige Menge oder Dauer'
            if value < 1 or (key == 'rental_length' and value > 365):
                return 'Ungültige Menge oder Dauer'
            changes[key] = value
    total = ensure_equipment_status(cart_item.equipment_id).total_quantity or 1
    if changes.get('quantity', cart_item.quantity or 1) > total:
        return f'Davon gibt es nur {total}'
    for key, value in changes.items():
        setattr(cart_item, key, value)
    return None


class AddItemToCart(Resource):
    @jwt_required()
    @require_active_permission()
    def post(self,cart_id):
        data = request.get_json()

        # Look for cart and equipment
        data = data or {}
        cart = Cart.query.filter(Cart.id == cart_id).first()
        equipment = db.session.get(Equipment, record_id(data.get('equipment_id'))) if record_id(data.get('equipment_id')) else None   # "3" ja, true/3.5 nein

        # new_items = [] # Math here, need to add stuff to a list, call function on it, then calculate total. Something is going wrong somewhere.
        # THE ABOVE MIGHT BEEN FIXED BY READING BELOOOOOOOOOOOOOOOOOOOOOW

        # If neither cart or equipment are found, return 404
        if not cart:
            return make_response({'error': 'Sammelanfrage nicht gefunden'}, 404)
        if not equipment:
            return make_response({'error': 'Anzeige nicht gefunden'}, 404)

        identity = get_current_user_identity()
        if not (identity.get('role') == 'user' and identity.get('id') == cart.user_id):
            return make_response({"error": "Keine Berechtigung für diese Anfrage"}, 403)
        
        # 2026-10-05 (Gesamtpruefung Verleih): eigene Anzeigen nicht in den eigenen Korb,
        # Menge/Dauer pruefen -- und KEINE Reservierung mehr beim blossen Hineinlegen. Vorher
        # galt ein Geraet dadurch als "nicht verfuegbar", sobald es in IRGENDEINEM Korb lag,
        # egal fuer welche Tage. Reserviert wird jetzt erst bei der beidseitigen Zusage, und
        # Doppelbuchungen verhindert die Zeitraum-Pruefung (core/rental_flow.availability_problem).
        if not equipment.is_active or getattr(equipment, 'intent', 'offer') == 'request':
            return make_response({'error': 'Diese Anzeige kann gerade nicht angefragt werden'}, 400)
        if getattr(equipment, 'is_community_owned', False):
            return make_response({'error': COMMUNITY_PLACE}, 400)
        from core.age import rental_problem, user_of
        minor = rental_problem(user_of(identity), equipment)   # Altersregeln (core/age.py)
        if minor:
            return make_response({'error': minor}, 403)
        from core.orgs import can_see_equipment
        if not can_see_equipment(identity, equipment):
            return make_response({'error': 'Das können nur Mitglieder der Institution ausleihen'}, 403)
        my_keys = person_keys('user' if identity.get('role') == 'admin' else identity.get('role'), identity.get('id'))
        if ('owner', equipment.owner_id) in my_keys:
            return make_response({'error': 'Das ist deine eigene Anzeige'}, 400)
        if is_blocked(my_keys, person_keys('owner', equipment.owner_id)):
            return make_response({'error': NOT_DELIVERABLE}, 403)
        if not equipment.equipment_price:
            return make_response({'error': 'Für diese Anzeige ist noch kein Preis hinterlegt'}, 400)
        pricing = equipment.equipment_price[0]
        input_rental_rate = data.get('rental_rate', 'daily')
        try:
            quantity = number(data.get('quantity', 1), default=1)
            input_rental_length = number(data.get('rental_length', 1), default=1)
        except BadInput:
            return make_response({'error': 'Ungültige Menge oder Dauer'}, 400)
        if quantity < 1 or input_rental_length < 1 or input_rental_length > 365:
            return make_response({'error': 'Ungültige Menge oder Dauer'}, 400)
        from core.request_gate import gate_problem   # "Ich bringe es selbst mit" + "Wer darf anfragen" + Vertrauensleiter (Wert x Menge)
        gate = gate_problem(identity, equipment, quantity)
        if gate:
            return make_response({'error': gate}, 403)
        rates = {'hourly': pricing.hourly_rate, 'daily': pricing.daily_rate,
                 'weekly': pricing.weekly_rate, 'promo': pricing.promo_rate}
        if not isinstance(input_rental_rate, str) or input_rental_rate not in rates:
            return make_response({'error': 'Invalid rental period'}, 400)
        total = ensure_equipment_status(equipment.id).total_quantity or 1
        if quantity > total:
            return make_response({'error': f'Davon gibt es nur {total}'}, 400)

        new_item = CartItem(
            equipment_id=equipment.id,
            quantity=quantity,
            rental_rate=input_rental_rate,
            rental_length=input_rental_length,
            price_cents_at_addition=rates[input_rental_rate] or 0,
            created_at=datetime.utcnow(),
        )
        cart.cart_item.append(new_item)
        db.session.add(new_item)
        db.session.flush()
        cart.calculate_total()
        db.session.commit()
        response = make_response({'id': new_item.id,'details': new_item.to_dict()}, 201)
        return response
    
        # else:
        #     # If not enough equipment quantity, handle error 
        #     return make_response({'error': 'Not enough equipment available'}, 400)

        # cart.calculate_total()
        # db.session.commit()

    @jwt_required()
    def patch(self, cart_id):
        data = request.get_json()
        cart = Cart.query.filter(Cart.id == cart_id).first()
        if not cart:
            return make_response({"error": "Sammelanfrage nicht gefunden"}, 404)

        identity = get_current_user_identity()
        if not (identity.get('role') == 'user' and identity.get('id') == cart.user_id):
            return make_response({"error": "Keine Berechtigung für diese Anfrage"}, 403)

        # war 'cart.query' -- filterte CartItem.id ueber das Cart-Model statt CartItem
        cart_item = CartItem.query.filter(CartItem.id == (data or {}).get('cart_item_id'),
                                          CartItem.cart_id == cart.id).first()

        if cart_item:
            error = apply_item_changes(cart_item, data)
            if error:
                return make_response({"error": error}, 409 if 'zugesagt' in error else 400)
            cart.calculate_total()
            db.session.commit()
            response = make_response(cart_item.to_dict(), 202)
            return response
        else:
            response = make_response({
            "error": "Eintrag nicht gefunden"
            }, 404)
            return response

api.add_resource(AddItemToCart, '/cart/<int:cart_id>')

class CartItemByIdWithCart(Resource):
    @jwt_required()
    def patch(self, cart_id, cart_item_id):
        cart = Cart.query.filter(Cart.id == cart_id).first()
        cart_item = CartItem.query.filter(CartItem.id == cart_item_id).first()
        if not cart:
            return make_response({"error": "Sammelanfrage nicht gefunden"}, 404)

        identity = get_current_user_identity()
        if not (identity.get('role') == 'user' and identity.get('id') == cart.user_id):
            return make_response({"error": "Keine Berechtigung für diese Anfrage"}, 403)

        # Position muss zu DIESEM Korb gehoeren (vorher nicht geprueft: mit dem eigenen Korb
        # in der Adresse liess sich eine fremde Position aendern)
        if not cart_item or cart_item.cart_id != cart.id:
            return make_response({"error": "Eintrag nicht gefunden"}, 404)

        if cart_item:
            error = apply_item_changes(cart_item, request.get_json() or {})
            if error:
                return make_response({"error": error}, 409 if 'zugesagt' in error else 400)
            cart.calculate_total()
            db.session.commit()

            # Had to re-fetch the updated cart_item to send it in the response after committing the changes. It was having difficulty handling the changes and sending it in the existing one.
            updated_cart_item = CartItem.query.filter(CartItem.id == cart_item_id).first()

            response = make_response(updated_cart_item.to_dict(), 202)
            return response
        else:
            response = make_response({
            "error": "Eintrag nicht gefunden"
            }, 404)
            return response

api.add_resource(CartItemByIdWithCart, "/cart/<int:cart_id>/item/<int:cart_item_id>")

class CartItemById(Resource):
    @jwt_required()
    def get(self,cart_item_id):
        cart_item = CartItem.query.filter(CartItem.id == cart_item_id).first()

        if cart_item:
            identity = get_current_user_identity()
            owns_cart = cart_item.cart and identity.get('role') == 'user' and identity.get('id') == cart_item.cart.user_id
            if not owns_cart:
                return make_response({"error": "Keine Berechtigung für diese Anfrage"}, 403)
            return make_response(cart_item.to_dict(),200)
        else:
            response = make_response({
            "error": "Eintrag nicht gefunden"
            }, 404)
            return response

    @jwt_required()
    def delete(self, cart_item_id):
        cart_item = CartItem.query.filter(CartItem.id == cart_item_id).first()

        if cart_item:
            identity = get_current_user_identity()
            owns_cart = cart_item.cart and identity.get('role') == 'user' and identity.get('id') == cart_item.cart.user_id
            if not owns_cart:
                return make_response({"error": "Keine Berechtigung für diese Anfrage"}, 403)

            # 2026-10-05: Bestand wird nur noch bei fester Zusage gebucht (siehe oben) -- also
            # auch nur dann zurueckbuchen. Laufende Ausleihen bleiben, offene Anfragen werden
            # mit Bescheid an die Anbieter:in zurueckgezogen.
            if any(a.agreement_status == 'active' for a in cart_item.agreements):
                return make_response({"error": "Eine laufende Ausleihe kann nicht entfernt werden – bitte erst die Rückgabe bestätigen"}, 409)
            if any(a.agreement_status in ('completed', 'cancelled') for a in cart_item.agreements):
                return make_response({"error": "Abgeschlossene Ausleihen bleiben als Nachweis für euch beide erhalten"}, 409)
            for agreement in list(cart_item.agreements):
                if agreement.agreement_status not in DECLINED_STATUSES:
                    notify_party(agreement, 'owner', 'Anfrage zurückgezogen',
                                 f'{renter_name(agreement)} hat die Anfrage für {rental_label(agreement)} zurückgezogen.',
                                 url='/dashboard')
                release_stock(agreement)
                detach_project_need(agreement.id)
            cart = cart_item.cart
            db.session.delete(cart_item)
            db.session.flush()
            if cart:
                cart.calculate_total()
            db.session.commit()
            response = make_response({"message":"Gelöscht"}, 204)
            return response
        else:
            response = make_response({
            "error": "Eintrag nicht gefunden"
            }, 404)
            return response

api.add_resource(CartItemById, "/cart/item/<int:cart_item_id>")
