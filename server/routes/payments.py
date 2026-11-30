"""Zahlungen ueber Stripe (in der Beta deaktiviert): Connect-Konten, Checkout, Webhook, Zahlungs-Historie. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
import os
import stripe
from config import api, app, db
from core.identity import get_current_user_identity
from core.rentals import activate_rental_agreement, get_current_equipment_status, handle_stripe_errors
from datetime import datetime
from flask import Response, jsonify, make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource
from models import (
    Cart,
    CartItem,
    Equipment,
    EquipmentOwner,
    PaymentRecord,
    RentalAgreement,
    User,
)
from payments.stripe_provider import FRONTEND_URL, PROVIDERS, calculate_deposit_cents, calculate_platform_fee_cents
# --- Ende Importe ---


class PaymentsResource(Resource):
    """Alle Zahlungs-Endpunkte antworten 404, solange PAYMENTS_ENABLED aus ist (2026-10-21, GESAMTPRUEFUNG F44). Vorher
    blendete nur die Oberflaeche sie aus -- per direktem Aufruf liessen sich Stripe-Konten anlegen, Checkouts starten und
    der Webhook ansprechen."""
    def dispatch_request(self, *args, **kwargs):
        from core.rental_flow import PAYMENTS_ENABLED
        if not PAYMENTS_ENABLED:
            return make_response({"error": "Zahlungen über CrewKit sind in der Beta ausgeschaltet"}, 404)
        return super().dispatch_request(*args, **kwargs)


class StripeCreateConnectAccount(PaymentsResource):
    @jwt_required()
    @handle_stripe_errors
    def post(self):
        current_user = get_current_user_identity()
        owner_id = current_user.get('id')
        owner_role = current_user.get('role')
        equip_owner = EquipmentOwner.query.filter(EquipmentOwner.id == owner_id).first()

        if owner_role != 'owner':
            return {'error': 'Keine Berechtigung'}, 403
        if not equip_owner:
            return {'error': 'Anbieter-Konto nicht gefunden'}, 404

        # Verhindert verwaiste Doppel-Accounts: gibt einen bereits existierenden
        # Stripe-Account zurueck statt einen zweiten anzulegen.
        if equip_owner.stripe_id:
            existing_account = stripe.Account.retrieve(equip_owner.stripe_id)
            return make_response(existing_account, 200)

        # Bewusst OHNE company/individual KYC-Stub-Daten (frueher Fake-Geburtsdatum/
        # Steuer-ID) -- Stripe fragt diese Angaben im gehosteten Onboarding
        # (StripeCreateAccountLink) direkt beim Owner ab.
        account = stripe.Account.create(
            type='express',
            country=equip_owner.country,
            email=equip_owner.email,
            business_type='individual',
            company={
                'address': {
                    'city': equip_owner.city,
                    'country': equip_owner.country,
                    'line1': equip_owner.address,
                    'line2': equip_owner.address_line_2,
                    'postal_code': equip_owner.postal_code,
                    'state': equip_owner.state,
                },
                'name': f'{equip_owner.firstName} {equip_owner.lastName} CrewKit Rentals',
                'phone': equip_owner.phone,
            },
            individual={
                'address': {
                    'city': equip_owner.city,
                    'country': equip_owner.country,
                    'line1': equip_owner.address,
                    'line2': equip_owner.address_line_2,
                    'postal_code': equip_owner.postal_code,
                    'state': equip_owner.state,
                },
                'email': equip_owner.email,
                'first_name': equip_owner.firstName,
                'last_name': equip_owner.lastName,
                'phone': equip_owner.phone,
            },
            business_profile={
                'url': FRONTEND_URL,
                'support_phone': equip_owner.phone,
                'support_email': equip_owner.email,
                'name': f"{equip_owner.firstName} {equip_owner.lastName}",
                'support_address': {
                    'city': equip_owner.city,
                    'country': equip_owner.country,
                    'line1': equip_owner.address,
                    'line2': equip_owner.address_line_2,
                    'postal_code': equip_owner.postal_code,
                    'state': equip_owner.state,
                },
            },
            capabilities={
                'card_payments': {'requested': True},
                'transfers': {'requested': True},
            },
        )

        equip_owner.stripe_id = account.id
        db.session.commit()

        return make_response(account, 200)

api.add_resource(StripeCreateConnectAccount, '/v1/accounts')

class StripeHandleConnectAccount(PaymentsResource):
    @jwt_required()
    @handle_stripe_errors
    def get(self, id):
        current_user = get_current_user_identity()
        current_id = current_user.get('id')
        current_role = current_user.get('role')

        equip_owner = EquipmentOwner.query.filter(EquipmentOwner.stripe_id == id).first()
        if not equip_owner:
            return make_response({"error": "Zahlungskonto nicht gefunden"}, 404)
        if current_role != 'admin' and not (current_role == 'owner' and equip_owner.id == current_id):
            return make_response({"error": "Keine Berechtigung"}, 403)

        stripe_account = stripe.Account.retrieve(equip_owner.stripe_id)
        return make_response(stripe_account, 200)

    @jwt_required()
    @handle_stripe_errors
    def delete(self, id):
        current_user = get_current_user_identity()
        current_id = current_user.get('id')
        current_role = current_user.get('role')

        equip_owner = EquipmentOwner.query.filter(EquipmentOwner.stripe_id == id).first()
        if not equip_owner:
            return make_response({"error": "Zahlungskonto nicht gefunden"}, 404)
        if current_role != 'admin' and not (current_role == 'owner' and equip_owner.id == current_id):
            return make_response({"error": "Keine Berechtigung"}, 403)

        stripe.Account.delete(equip_owner.stripe_id)
        equip_owner.stripe_id = None
        db.session.commit()
        return make_response({}, 204)

api.add_resource(StripeHandleConnectAccount, '/v1/accounts/<string:id>')

class StripeCreateAccountLink(PaymentsResource):
    @jwt_required()
    @handle_stripe_errors
    def post(self):
        current_user = get_current_user_identity()
        owner_id = current_user.get('id')
        owner_role = current_user.get('role')
        equip_owner = EquipmentOwner.query.filter(EquipmentOwner.id == owner_id).first()

        if owner_role != 'owner':
            return {'error': 'Keine Berechtigung'}, 403
        if not equip_owner or not equip_owner.stripe_id:
            return {'error': 'Anbieter-Konto oder Stripe-Konto nicht gefunden'}, 404

        account_link = stripe.AccountLink.create(
            account=equip_owner.stripe_id,
            refresh_url=f'{FRONTEND_URL}/dashboard',
            return_url=f'{FRONTEND_URL}/dashboard',
            type='account_onboarding',
        )

        if account_link:
            response = make_response(account_link, 201)
        else:
            response = make_response({"error": "Zahlungskonto nicht gefunden"}, 404)
        return response

api.add_resource(StripeCreateAccountLink, '/v1/account_links')

class CheckingOut(PaymentsResource):
    @jwt_required()
    def post(self):
        current_user = get_current_user_identity()
        requester_id = current_user.get('id')
        requester_role = current_user.get('role')

        payload = request.get_json()
        if not isinstance(payload, dict) or not isinstance(payload.get('items'), list) or not payload['items']:
            return make_response({"error": "Keine gültigen Einträge"}, 400)
        data = payload['items']
        withdrawal_consent = bool(payload.get('withdrawal_consent'))

        # E-Mail-Verifizierung NUR verlangen, wenn im Warenkorb tatsaechlich Geld bewegt
        # wird (Miete > 0 oder Kaution). Die KOSTENLOSE Pro-Bono-Ausleihe ist der
        # frictionfreie Einstieg der Plattform und darf nicht an einer Verifizierung
        # haengen -- vorher blockierte die Sperre pauschal JEDEN Checkout, auch 0-EUR.
        if requester_role != 'admin':
            requester = User.query.get(requester_id)
            if requester and not requester.email_verified_at:
                checkout_has_payment = False
                for item in data:
                    ci = CartItem.query.filter_by(id=item.get('cart_item_id')).first()
                    if not ci or not ci.agreements:
                        continue
                    ag = ci.agreements[0]
                    unit = ci.price_cents_if_changed if ci.price_cents_if_changed is not None else (ci.price_cents_at_addition or 0)
                    price = unit * (ci.quantity or 0) * (ci.rental_length or 0)
                    deposit = bool(ag.deposit_amount_cents) and ag.deposit_status == 'none'
                    if price > 0 or deposit:
                        checkout_has_payment = True
                        break
                if checkout_has_payment:
                    return make_response({
                        "error": "Bitte bestätige zuerst deine E-Mail-Adresse, bevor du eine bezahlte Ausleihe abschließt.",
                        "email_verification_required": True,
                    }, 403)
        deposit_consent = bool(payload.get('deposit_consent'))

        # owner_id -> gebuendelte Stripe-Connect-Checkout-Session fuer GENAU DIESEN Owner
        # (behebt den Bug, dass bei mehreren Owners im Warenkorb nur der letzte bezahlt wurde)
        owner_groups = {}
        # agreement_id -> Kaution-Session-Ziel
        deposit_targets = {}
        # Damit "alles war kostenlos + depositlos, sofort aktiviert" nicht faelschlich
        # als "No valid items" (400) erscheint -- das ist ein Erfolgsfall, kein Fehler.
        any_item_processed = False

        try:
            for item in data:
                user, equipment, cart, cart_item = None, None, None, None

                if 'user_id' in item:
                    user = User.query.filter(User.id == item['user_id']).first()
                if 'equipment_id' in item:
                    equipment = Equipment.query.filter(Equipment.id == item['equipment_id']).first()
                if 'cart_id' in item:
                    cart = Cart.query.filter(Cart.id == item['cart_id']).first()
                if 'cart_item_id' in item:
                    cart_item = CartItem.query.filter_by(id=item.get('cart_item_id')).first()

                if not cart_item or not cart or not equipment or not cart_item.agreements:
                    continue
                agreement = cart_item.agreements[0]
                if agreement.agreement_status != 'both-accepted':
                    continue

                # Nur der Mieter selbst darf seinen eigenen Checkout ausloesen
                if requester_role != 'admin' and (not user or user.id != requester_id):
                    continue

                if (cart_item.quantity != int(item['quantity'])
                        or cart_item.rental_length != int(item['rental_length'])
                        or cart_item.rental_rate != item['rental_rate']):
                    continue  # Mismatch zwischen Anfrage und DB-Stand

                if get_current_equipment_status(equipment.id).reserved_quantity < cart_item.quantity:
                    raise ValueError("Nicht genug Bestand frei für diese Ausleihe.")

                owner = EquipmentOwner.query.filter(EquipmentOwner.id == equipment.owner_id).first()
                if not owner:
                    continue

                # Preis ZUERST berechnen -- die Stripe-Pflicht haengt davon ab.
                if cart_item.price_cents_if_changed is not None:
                    unit_price = cart_item.price_cents_if_changed
                else:
                    unit_price = cart_item.price_cents_at_addition or 0
                total_price = unit_price * cart_item.quantity * cart_item.rental_length

                agreement.total_amount_cents = total_price
                agreement.currency = 'eur'
                if agreement.deposit_amount_cents is None:
                    agreement.deposit_amount_cents = calculate_deposit_cents(equipment)
                db.session.commit()

                needs_deposit = bool(agreement.deposit_amount_cents) and agreement.deposit_status == 'none'

                # Stripe-Onboarding NUR verlangen, wenn wirklich Geld fliesst (Miete > 0
                # oder eine Kaution eingezogen wird). Frueher wurde JEDES Item ohne
                # Owner-Stripe-ID uebersprungen -- dadurch scheiterte der KOSTENLOSE
                # Checkout komplett ("No valid items"), obwohl bei 0 EUR kein Stripe
                # noetig ist. Das war der Grund, warum die Pro-Bono-Ausleihe (der
                # eigentliche Kern der Plattform) am Checkout haengenblieb.
                if (total_price > 0 or needs_deposit) and not owner.stripe_id:
                    continue  # zahlungspflichtig, aber Owner hat kein Stripe-Onboarding

                any_item_processed = True

                amount_of_time = {
                    'daily': 'Tage', 'hourly': 'Stunden', 'weekly': 'Wochen',
                }.get(cart_item.rental_rate, 'vereinbarter Zeitraum')

                # Widerrufs-/Kaution-Zustimmung ist ein rechtliches Muss, kein optionaler
                # Hinweis -- ohne sie wird der komplette Checkout abgelehnt, nicht nur
                # dieses eine Item stillschweigend uebersprungen (siehe CREWKIT_CORE.md 5.2).
                if total_price > 0 and not withdrawal_consent:
                    return make_response({
                        "error": "Bitte bestätige zuerst die Zustimmung zum Widerrufsrecht.",
                        "withdrawal_consent_required": True,
                    }, 400)
                if needs_deposit and not deposit_consent:
                    return make_response({
                        "error": "Bitte bestätige zuerst die Kenntnisnahme zur Kaution.",
                        "deposit_consent_required": True,
                    }, 400)

                if total_price <= 0 and not needs_deposit:
                    # Komplett kostenlos, keine Kaution noetig: sofort aktiv, kein Stripe noetig
                    activate_rental_agreement(agreement, cart_item, equipment, user,
                                               payment_status='not_required', payment_provider=None)
                    continue

                if total_price > 0:
                    agreement.withdrawal_consent_at = datetime.utcnow()
                    group = owner_groups.setdefault(owner.id, {
                        "owner": owner, "line_items": [], "total_cents": 0,
                        "user_ids": [],
                    })
                    group["line_items"].append({
                        "price_data": {
                            "currency": "eur",
                            "product_data": {
                                "name": f"Cart: {cart.cart_name.upper()} | Make: {equipment.make} Model: {equipment.model}",
                                "description": (
                                    f"{user.firstName} {user.lastName} mietet ({cart_item.quantity}) "
                                    f"{equipment.make} {equipment.model} zum {cart_item.rental_rate}-Satz von "
                                    f"{unit_price / 100} EUR fuer {cart_item.rental_length} {amount_of_time} "
                                    f"von {owner.firstName} {owner.lastName}."
                                ),
                                "images": [equipment.equipment_image] if equipment.equipment_image else [],
                            },
                            "unit_amount": total_price,
                            "tax_behavior": "exclusive",
                        },
                        "quantity": 1,
                        # metadata je Line Item, damit der Webhook alle betroffenen cart_items kennt
                        "_cart_item_id": str(cart_item.id),
                    })
                    group["total_cents"] += total_price
                    group["user_ids"].append(str(user.id))

                if needs_deposit:
                    deposit_targets[agreement.id] = agreement

            if not any_item_processed:
                return make_response({"error": "Keine gültigen Einträge"}, 400)

            if not owner_groups and not deposit_targets:
                # Alles war kostenlos und ohne Kaution-Pflicht -- bereits oben direkt aktiviert.
                return make_response({"sessions": [], "activated_without_payment": True}, 200)

            provider = PROVIDERS["stripe"]
            sessions = []

            for owner_id, group in owner_groups.items():
                cart_item_ids = [li.pop("_cart_item_id") for li in group["line_items"]]
                fee_cents = calculate_platform_fee_cents(group["total_cents"])
                checkout = provider.create_marketplace_checkout(
                    seller_reference=group["owner"].stripe_id,
                    line_items=group["line_items"],
                    metadata={
                        "kind": "rental",
                        "cart_item_ids": ",".join(cart_item_ids),
                    },
                    application_fee_cents=fee_cents,
                    currency="eur",
                )
                sessions.append({
                    "type": "rental", "owner_id": owner_id,
                    "id": checkout.id, "client_secret": checkout.client_secret,
                })

            for agreement_id, agreement in deposit_targets.items():
                checkout = provider.create_deposit_hold(
                    amount_cents=agreement.deposit_amount_cents,
                    currency="eur",
                    metadata={"kind": "deposit", "agreement_id": str(agreement_id)},
                )
                sessions.append({
                    "type": "deposit", "agreement_id": agreement_id,
                    "id": checkout.id, "client_secret": checkout.client_secret,
                })
        except ValueError as e:
            db.session.rollback()
            return make_response({"error": str(e)}, 400)
        except Exception:  # noqa: BLE001
            db.session.rollback()
            app.logger.exception('Zahlung anlegen')
            return make_response({"error": "Zahlung konnte nicht vorbereitet werden."}, 500)

        if not sessions:
            # Alles war kostenlos/depositlos und wurde oben schon direkt aktiviert
            return make_response({"sessions": [], "activated_without_payment": True}, 200)

        return make_response({"sessions": sessions}, 200)

api.add_resource(CheckingOut, '/v1/checkout/sessions')

class CreateLoginLinkStripeDash(PaymentsResource):
    @jwt_required()
    @handle_stripe_errors
    def post(self, id):
        current_user = get_current_user_identity()
        current_id = current_user.get('id')
        current_role = current_user.get('role')

        equip_owner = EquipmentOwner.query.filter(EquipmentOwner.stripe_id == id).first()
        if not equip_owner:
            return make_response({"error": "Zahlungskonto nicht gefunden"}, 404)
        if current_role != 'admin' and not (current_role == 'owner' and equip_owner.id == current_id):
            return make_response({"error": "Keine Berechtigung"}, 403)

        login_link = stripe.Account.create_login_link(id)
        return make_response(login_link, 200)

api.add_resource(CreateLoginLinkStripeDash, '/v1/accounts/<string:id>/login_links')

class WebHookForStripeSuccess(PaymentsResource):
    def post(self):
        endpoint_secret = os.getenv('WEBHOOK_SECRET')
        if not endpoint_secret:   # leer = jede Person koennte mit leerem Schluessel "Zahlung erhalten" faelschen
            return Response(status=503)
        signature = request.headers.get("stripe-signature")

        try:
            event = PROVIDERS["stripe"].verify_webhook(
                payload=request.data, signature=signature, secret=endpoint_secret
            )
        except ValueError:
            return Response(status=400)
        except stripe.error.SignatureVerificationError:
            return Response(status=400)

        try:
            if event['type'] == 'payment_intent.succeeded':
                self.handle_successful_payment_intent(event['data']['object'])
            elif event['type'] == 'payment_intent.payment_failed':
                self.handle_payment_intent_failed(event['data']['object'])
            elif event['type'] == 'payment_intent.canceled':
                self.handle_payment_intent_canceled(event['data']['object'])
            # payment_intent.created / application_fee.created / checkout.session.expired:
            # aktuell keine Aktion noetig -- wir verlassen uns auf payment_intent.succeeded.
        except Exception as e:
            db.session.rollback()
            print(f"Webhook-Verarbeitung fehlgeschlagen ({event.get('type')}): {e}")
            return Response(status=500)

        return make_response(jsonify(success=True), 200)

    def handle_successful_payment_intent(self, payment_intent):
        metadata = payment_intent.get("metadata", {}) or {}
        kind = metadata.get("kind", "rental")

        # Idempotenz: Stripe kann denselben Event mehrfach zustellen
        if PaymentRecord.query.filter_by(payment_intent_id=payment_intent.get("id")).first():
            return

        if kind == "deposit":
            agreement = RentalAgreement.query.get(metadata.get("agreement_id"))
            if not agreement:
                return
            agreement.deposit_status = 'authorized'
            agreement.deposit_provider = 'stripe'
            agreement.deposit_provider_reference = payment_intent.get('id')
            agreement.deposit_authorized_at = datetime.utcnow()
            db.session.commit()

            # Kostenlose Ausleihe ohne eigene Mietzahlung: die Kaution-Autorisierung
            # ist hier das einzige Zahlungsereignis, das die Ausleihe aktiv schaltet.
            if agreement.agreement_status == 'both-accepted' and not agreement.total_amount_cents:
                cart_item = agreement.cart_item
                equipment = cart_item.equipment if cart_item else None
                user = agreement.user
                if cart_item and equipment and user:
                    activate_rental_agreement(agreement, cart_item, equipment, user,
                                               payment_status='deposit_only', payment_provider='stripe')
            return

        cart_item_ids = [cid for cid in metadata.get("cart_item_ids", "").split(',') if cid]
        first_equipment, first_owner_id, first_user = None, None, None

        for cart_item_id in cart_item_ids:
            cart_item = CartItem.query.get(cart_item_id)
            if not cart_item or not cart_item.agreements:
                continue
            agreement = cart_item.agreements[0]
            equipment = cart_item.equipment
            user = agreement.user
            if not equipment or not user:
                continue

            activate_rental_agreement(agreement, cart_item, equipment, user,
                                       payment_status=payment_intent.get('status'),
                                       payment_provider='stripe')

            if first_equipment is None:
                first_equipment = equipment
                first_owner_id = equipment.owner_id
                first_user = user

        if first_user is None:
            return  # kein gueltiges Item gefunden -- keinen PaymentRecord anlegen

        payment_method_id = payment_intent.get('payment_method')
        payment_method_label = 'card'
        if payment_method_id:
            try:
                incoming_payment_method = stripe.PaymentMethod.retrieve(payment_method_id)
                if incoming_payment_method.type == 'card' and incoming_payment_method.card:
                    payment_method_label = f"card - {incoming_payment_method.card.brand}: {incoming_payment_method.card.last4}"
            except stripe.error.StripeError as e:
                print("Error fetching payment method:", e)

        db.session.add(PaymentRecord(
            payment_intent_id=payment_intent.get('id'),
            status=payment_intent.get('status'),
            amount_received=payment_intent.get('amount_received'),
            currency=payment_intent.get('currency'),
            payment_method=payment_method_label,
            user_id=first_user.id,
            owner_id=first_owner_id,
            equipment_id=first_equipment.id,
        ))
        db.session.commit()

    def handle_payment_intent_failed(self, payment_intent):
        self._reset_on_failure_or_cancel(payment_intent)

    def handle_payment_intent_canceled(self, payment_intent):
        self._reset_on_failure_or_cancel(payment_intent)

    def _reset_on_failure_or_cancel(self, payment_intent):
        metadata = payment_intent.get("metadata", {}) or {}
        if metadata.get("kind") == "deposit":
            agreement = RentalAgreement.query.get(metadata.get("agreement_id"))
            if agreement:
                agreement.deposit_status = 'none'
                db.session.commit()
            return

        for cart_item_id in metadata.get("cart_item_ids", "").split(','):
            if not cart_item_id:
                continue
            cart_item = CartItem.query.get(cart_item_id)
            if cart_item and cart_item.agreements:
                cart_item.agreements[0].payment_status = 'failed'
        db.session.commit()

api.add_resource(WebHookForStripeSuccess, '/webhook')

class PaymentRecordByUserID(PaymentsResource):
    @jwt_required()
    def get(self, user_id):
        current_user = get_current_user_identity()
        if current_user.get('role') != 'admin' and current_user.get('id') != user_id:
            return make_response({"error": "Keine Berechtigung"}, 403)

        payment_record = PaymentRecord.query.filter_by(user_id=user_id).order_by(PaymentRecord.order_datetime.desc()).first()
        if payment_record:
            return make_response(payment_record.to_dict(), 200)
        return make_response({"error": "Keine Zahlungen gefunden"}, 404)

api.add_resource(PaymentRecordByUserID, '/payment/record/user/<int:user_id>')
