"""Ausleih-Vereinbarungen: anlegen (Anfrage-Korb + Direktanfrage), ansehen/annehmen/loeschen, Kommentare, Rueckgabe, Schaeden, Zustandsberichte, Monatsauswertung, Bestellhistorie. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
import json
from config import account_key, api, db, limiter
from core.identity import (
    agreement_parties,
    agreement_side,
    get_current_user_identity,
    identity_manages_owner_account,
)
from core.collaborators import person_keys
from core.rental_flow import (
    DECLINED_STATUSES,
    EXPIRED_STATUS,
    COMMUNITY_PLACE,
    NOT_DELIVERABLE,
    PAYMENTS_ENABLED,
    is_blocked,
    post_request_message,
    attention_dict,
    attention_items,
    availability_problem,
    confirm_without_payment,
    detach_project_need,
    ensure_equipment_status,
    label as rental_label,
    local_day,
    period_over,
    today_local,
    notify_party,
    other_ref,
    owner_name,
    release_stock,
    renter_name,
    sync_project_need,
)
from core.rental_policy import (
    classify_cancel,
    clean_terms,
    clean_terms_change,
    fee_cents,
    fix_terms,
    is_place,
    policy_summary,
    start_moment_utc,
    terms_change_text,
    tier_for,
    deadline_utc,
)
from core.discounts import apply_rules
from core.reliability import charged_sides, notes_of, related_recently, reliability
from core.timefmt import utc_iso
from core.uploads import OWN_IMAGE_ERROR, is_own_image_url
from core.restrictions import require_active_permission
from datetime import datetime, timedelta
from flask import jsonify, make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource
from models import (
    RentalChange,
    Cart,
    CartItem,
    ConditionReport,
    ConditionReportPhoto,
    DamageClaim,
    DamageClaimPhoto,
    Equipment,
    EquipmentOwner,
    EquipmentStateHistory,
    EquipmentStateSummary,
    RentalAgreement,
    Report,
    User,
)
from payments.stripe_provider import PROVIDERS
from sqlalchemy.exc import IntegrityError
from core.inputs import BadInput, clean_text, number, record_id
# --- Ende Importe ---


def request_problem(identity, equipment, start_date, end_date, quantity=1, cart_id=None):
    """Gemeinsame Pruefung fuer jede neue Anfrage (Direktanfrage + Anfrage-Korb)."""
    if not equipment.is_active:
        return 'Diese Anzeige ist gerade nicht aktiv'
    if getattr(equipment, 'intent', 'offer') == 'request':
        return 'Das ist ein Gesuch, keine Anzeige zum Ausleihen'
    if getattr(equipment, 'is_community_owned', False):
        return COMMUNITY_PLACE
    from core.age import rental_problem, user_of
    minor = rental_problem(user_of(identity), equipment)   # Altersregeln (core/age.py)
    if minor:
        return minor
    from core.orgs import can_see_equipment
    if not can_see_equipment(identity, equipment):   # internes Institutions-Equipment
        return 'Das können nur Mitglieder der Institution ausleihen'
    renter_keys = person_keys('user' if identity.get('role') == 'admin' else identity.get('role'), identity.get('id'))
    if ('owner', equipment.owner_id) in renter_keys:
        return 'Das ist deine eigene Anzeige'
    if is_blocked(renter_keys, person_keys('owner', equipment.owner_id)):
        return NOT_DELIVERABLE
    from core.request_gate import gate_problem   # "Ich bringe es selbst mit" + "Wer darf anfragen" (2026-11-07)
    gate = gate_problem(identity, equipment, quantity)
    if gate:
        return gate
    if not start_date or not end_date:
        return 'Bitte wähle Start- und Enddatum'
    start, end = local_day(start_date), local_day(end_date)
    if not start or not end:
        return 'Bitte gib gültige Daten an'
    if end < start:
        return 'Das Enddatum liegt vor dem Startdatum'
    if end < today_local():
        return 'Der Zeitraum liegt in der Vergangenheit'
    if start > today_local() + timedelta(days=3 * 365):   # "2030-..." bis "9999-..." sind Tippfehler; Kalender/Frist rechnen sonst mit absurden Zeiten (2026-11-04)
        return 'Der Zeitraum liegt zu weit in der Zukunft (höchstens 3 Jahre im Voraus)'
    if (end - start).days + 1 > 365:
        return 'Höchstens 365 Tage am Stück'
    if is_place(equipment) and (quantity or 1) != 1:
        return 'Drehorte und Studios gibt es nur einmal'
    total = ensure_equipment_status(equipment.id).total_quantity or 1
    if (quantity or 1) > total:
        return f'Davon gibt es nur {total}'
    from core.org_rules import problem as org_rules_problem
    rule = org_rules_problem(identity, equipment, start, end, cart_id=cart_id)   # Ausleih-Regeln der Institution
    if rule:
        return rule
    return availability_problem(equipment, start_date, end_date, quantity)


OPEN_STATUSES = ('in-progress', 'both-accepted', 'active')


def already_requested(user_id, equipment_id, start_date, end_date, quantity, cart_item_id=None, by_days=True):
    """Offene Anfrage derselben Person fuer dasselbe Geraet, dieselben Tage, dieselbe Menge -> die Nummer, sonst None.
    Doppelklick auf "Anfrage senden" (oder zweimal abgeschickt) erzeugte bisher zwei gleiche Anfragen mit zwei Benachrichtigungen an die Verleih-Seite
    (2026-11-04, Randfall-Runde). Wegen core/booking_lock.py laufen zwei gleichzeitige Anfragen nacheinander, die zweite sieht die erste."""
    query = (RentalAgreement.query.join(CartItem, RentalAgreement.cart_item_id == CartItem.id)
             .filter(RentalAgreement.user_id == user_id, RentalAgreement.agreement_status.in_(OPEN_STATUSES)))
    if cart_item_id is not None:
        same_item = query.filter(RentalAgreement.cart_item_id == cart_item_id).first()
        if same_item:
            return same_item.id
    if not by_days:   # Warenkorb: dasselbe Geraet darf als eigene Zeile nochmal im Korb liegen (z. B. 2 Stueck als 2 Zeilen) -- nur dieselbe Zeile zaehlt doppelt
        return None
    s_day, e_day = local_day(start_date), local_day(end_date)
    for other in query.filter(CartItem.equipment_id == equipment_id).all():
        if local_day(other.rental_start_date) == s_day and local_day(other.rental_end_date) == e_day and (other.cart_item.quantity or 1) == (quantity or 1):
            return other.id
    return None


class RentalAgreements(Resource):
    # GET (alle Koerbe/Ausleihen aller Personen mit Adressen) entfernt 2026-10-20: nie von der Oberflaeche genutzt,
    # reiner Daten-Abzug. Moderation: /admin/agreements (core/admin_agreements.py, ohne Adressen, mit Protokoll).
    @jwt_required()
    @require_active_permission()
    def post(self):
        data = request.get_json()

        #try:
        equipment_id = data.get('equipment_id')
        start_date = data.get('rental_start_date')
        end_date = data.get('rental_end_date')
        cart_item_id = data.get('cart_item_id')
        cart_id = data.get('cart_id')


        cart = Cart.query.filter(Cart.id == cart_id).first()
        # If neither cart or equipment are found, return 404
        if not cart:
            return make_response({'error': 'Sammelanfrage nicht gefunden'}, 404)

        # Nur der Warenkorb-Inhaber darf daraus eine Vereinbarung erstellen.
        identity = get_current_user_identity()
        if not (identity.get('role') == 'user' and identity.get('id') == cart.user_id):
            return make_response({"error": "Keine Berechtigung für diese Anfrage"}, 403)

        cart_item_received = CartItem.query.filter(CartItem.id == cart_item_id).first()
        if not cart_item_received or cart_item_received.cart_id != cart_id:
            return make_response({'error': 'Position nicht in dieser Anfrage gefunden'}, 404)
        
        equipment = Equipment.query.filter(Equipment.id == equipment_id).first()
        if not equipment:
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        error = request_problem(identity, equipment, start_date, end_date, cart_item_received.quantity or 1, cart_id=cart_id)
        if error:
            return make_response({"error": error}, 400)
        duplicate = already_requested(cart.user_id, equipment.id, start_date, end_date, cart_item_received.quantity or 1, cart_item_id=cart_item_id, by_days=False)
        if duplicate:
            return make_response({"error": "Diese Anfrage hast du schon gestellt.", "agreement_id": duplicate}, 409)
        from core.org_rules import acceptance_needed
        needs_rules = acceptance_needed(equipment)
        if needs_rules and data.get('rules_accepted') is not True:
            return make_response({"error": "Bitte bestätige, dass du die Leihregeln der Institution gelesen hast.", "needs_rules": True}, 400)

        # previous_state_history = EquipmentStateHistory.query.filter_by(
        # equipment_id=cart_item_received.equipment_id
        # ).order_by(EquipmentStateHistory.changed_at.desc()).first()

        # equipment_status = EquipmentStatus.query.filter(EquipmentStatus.equipment_id == equipment_id).first()


        #This block likely just going to the 
        # if equipment_status.available_quantity >= cart_item_received.quantity:
        #     equipment_status.available_quantity -= cart_item_received.quantity
        #     equipment_status.reserved_quantity += cart_item_received.quantity
        #     db.session.commit()  # Commit the changes for both new_item and updated equipment quantity
        #     # response = make_response(response_data, 201)
        #     # return response
        # else:
        #     # If not enough equipment quantity, handle error 
        #     return make_response({'error': 'Not enough equipment available'}, 400)

        #may need a way to write in validations
        # I have to think about how this is going to work, an agreement-status is likely initiated by a user in my application, so it would be either in-progress or user-accepted.
        new_rental_agreement = RentalAgreement(
            rental_start_date = start_date,
            rental_end_date = end_date,
            delivery = data.get('delivery', False),
            delivery_address = data.get('delivery_address', False),
            user_decision = 'created',
            owner_decision = 'pending',
            revisions = 0,
            agreement_status = 'in-progress',
            # Aus der Anzeige selbst statt vom Client (2026-09-30) -- sonst konnte eine
            # Anfrage einem beliebigen fremden "Anbieter" zugeordnet werden, der sie dann
            # annehmen konnte, waehrend der echte Anbieter sie nie sah.
            owner_id = equipment.owner_id,
            user_id = cart.user_id,   # aus dem Warenkorb, nicht vom Client
            cart_item_id = cart_item_id,
            rules_accepted_at = datetime.utcnow() if needs_rules else None,
            created_at = data.get('created_at') or datetime.utcnow(),
            updated_at = datetime.utcnow(),
        )
        db.session.add(new_rental_agreement)
        db.session.commit()
        apply_rules(new_rental_agreement)            # Rabatt-Regeln der Verleiher:in
        post_request_message(new_rental_agreement)   # automatische Nachricht in den Chat (mit Links)
        notify_party(new_rental_agreement, 'owner', '📩 Neue Anfrage',
                     f'{renter_name(new_rental_agreement)} möchte {rental_label(new_rental_agreement)} ausleihen.')
        db.session.commit()
        from core.instant import maybe_instant_accept
        if maybe_instant_accept(new_rental_agreement, equipment):   # Sofort buchen (core/instant.py)
            db.session.commit()

        # new_state_history = EquipmentStateHistory(
        #     equipment_id = cart_item_received.equipment_id,  # Lawnmower
        #     total_quantity = previous_state_history.total_quantity,
        #     available_quantity = previous_state_history.total_quantity - cart_item_received.quantity,
        #     reserved_quantity = cart_item_received.quantity,
        #     rented_quantity = 0,
        #     previous_state = previous_state_history.new_state,
        #     new_state = f'User added {cart_item_received.quantity} item or items to their cart, reserved',
        #     changed_at = datetime.utcnow(),
        # )

        # db.session.add(new_state_history)
        # db.session.commit()

        # response_data = {
        #     "equipment": new_rental_agreement.to_dict(),
        #     "state_history": new_state_history.to_dict()  # Assuming to_dict() method is defined for state history
        # }

        # response = make_response(response_data, 201)
        # return response

        response = make_response(new_rental_agreement.to_dict(), 201)
        return response

api.add_resource(RentalAgreements, '/rental/agreements')

# Direct Booking: Creates Cart + CartItem + RentalAgreement in one step
class DirectBooking(Resource):
    @jwt_required()
    @require_active_permission()
    def post(self):
        data = request.get_json()

        equipment_id = data.get('equipment_id')
        user_id = data.get('user_id')
        owner_id = data.get('owner_id')
        start_date = data.get('rental_start_date')
        end_date = data.get('rental_end_date')
        delivery = data.get('delivery', False)
        delivery_address = data.get('delivery_address', '')
        try:   # Menge: ganze Zahl >= 1 (vorher: -1 und 0 wurden gespeichert, "3" oder eine Liste stuerzte ab -- Randfall-Runde 2026-11-04)
            quantity = number(data.get('quantity', 1), default=1, lo=1, hi=100000)
        except BadInput:
            return make_response({"error": "Bitte gib eine gültige Menge an (ganze Zahl ab 1)"}, 400)
        if not isinstance(delivery, bool):
            delivery = bool(delivery) if isinstance(delivery, (int, str)) else False
        delivery_address = clean_text(delivery_address)[:300]

        # Nur der Nutzer selbst darf in seinem Namen eine Direktanfrage stellen.
        identity = get_current_user_identity()
        if not (identity.get('role') == 'user' and identity.get('id') == user_id):
            return make_response({"error": "Du kannst nur für dich selbst anfragen"}, 403)

        equipment = db.session.get(Equipment, record_id(equipment_id)) if record_id(equipment_id) else None
        if not equipment:
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        # Anbieter:in aus der Anzeige selbst, nie vom Client (2026-09-30, gleiche Luecke wie
        # in RentalAgreements.post) -- sonst landete die Anfrage bei einem beliebigen Fremden.
        owner_id = equipment.owner_id
        error = request_problem(identity, equipment, start_date, end_date, quantity or 1)
        if error:
            return make_response({"error": error}, 400)
        duplicate = already_requested(user_id, equipment.id, start_date, end_date, quantity or 1)
        if duplicate:
            return make_response({"error": "Diese Anfrage hast du schon gestellt.", "agreement_id": duplicate}, 409)
        from core.org_rules import acceptance_needed
        needs_rules = acceptance_needed(equipment)
        if needs_rules and data.get('rules_accepted') is not True:
            return make_response({"error": "Bitte bestätige, dass du die Leihregeln der Institution gelesen hast.", "needs_rules": True}, 400)

        # 1. Auto-create a Cart
        cart_name = f"Direktanfrage: {equipment.name}"   # vorher mit Marke davor -> "Canon Canon C70" (2026-10-21)
        new_cart = Cart(
            total=0,
            cart_name=cart_name,
            cart_status='active',
            created_at=datetime.utcnow(),
            user_id=user_id
        )
        db.session.add(new_cart)
        db.session.flush()  # get cart.id

        # 2. Create CartItem
        # Tage inklusiv in deutscher Zeit (Mo–Di = 2 Tage), gleiche Zaehlung wie Projekte/Regeln
        s_day, e_day = local_day(start_date), local_day(end_date)
        diff_days = max((e_day - s_day).days + 1, 1) if s_day and e_day else 1

        # equipment.equipment_price ist eine Liste (siehe AddItemToCart) -- war hier
        # bisher direkt (als Liste!) in price_cents_at_addition geschrieben worden,
        # was beim tatsaechlichen Speichern mit einem SQL-Bindungsfehler crashte.
        equipment_price_row = equipment.equipment_price[0] if equipment.equipment_price else None
        new_item = CartItem(
            price_cents_at_addition=(equipment_price_row.daily_rate if equipment_price_row else 0) or 0,
            quantity=quantity,
            rental_rate='daily',
            rental_length=diff_days,
            cart_id=new_cart.id,
            equipment_id=equipment_id
        )
        db.session.add(new_item)
        db.session.flush()  # get item.id

        # 3. Create RentalAgreement
        new_agreement = RentalAgreement(
            rental_start_date=start_date,
            rental_end_date=end_date,
            delivery=delivery,
            delivery_address=delivery_address,
            user_decision='created',
            owner_decision='pending',
            revisions=0,
            agreement_status='in-progress',
            owner_id=owner_id,
            user_id=user_id,
            cart_item_id=new_item.id,
            rules_accepted_at=datetime.utcnow() if needs_rules else None,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        db.session.add(new_agreement)
        db.session.commit()
        apply_rules(new_agreement)            # Rabatt-Regeln der Verleiher:in
        post_request_message(new_agreement)   # automatische Nachricht in den Chat (mit Links)
        notify_party(new_agreement, 'owner', '📩 Neue Anfrage',
                     f'{renter_name(new_agreement)} möchte {rental_label(new_agreement)} ausleihen.')
        db.session.commit()
        from core.instant import maybe_instant_accept
        if maybe_instant_accept(new_agreement, equipment):   # Sofort buchen (core/instant.py)
            db.session.commit()

        return make_response(new_agreement.to_dict(), 201)

api.add_resource(DirectBooking, '/direct/booking')

#Get a rental agreement by ID
class RentalAgreementsByID(Resource):

    #Get a single rental agreement by ID
    # 2026-09-30: war ohne Login fuer JEDE Vereinbarung abrufbar (Lieferadresse, Preise,
    # Kommentare, Zustandsberichte). Jetzt dieselbe Parteien-Pruefung wie im PATCH unten,
    # zusaetzlich mit Shadow-Owner (resolve_my_owner_id) -- sonst saehe ein 'user'-Konto
    # die Vereinbarungen seiner EIGENEN Anzeigen nicht.
    @jwt_required()
    def get(self, id):
        agreement = RentalAgreement.query.filter(RentalAgreement.id == id).first()

        if agreement:
            identity = get_current_user_identity()
            is_renter, is_owner = agreement_parties(identity, agreement)
            if identity.get('role') != 'admin' and not is_renter and not is_owner:   # Lesen fuer Faelle: erlaubt, protokolliert
                return make_response({"error": "Ausleihe nicht gefunden"}, 404)
            if not is_renter and not is_owner:
                # Admins sehen fremde Ausleihen nur fuer Faelle (Schaden, Meldung) -- jeder Abruf steht im Protokoll (2026-10-20)
                from core.restrictions import log_admin_action
                log_admin_action(identity.get('id'), 'view_agreement', 'agreement', agreement.id)
                db.session.commit()
            return make_response(agreement.to_dict(), 200)
        else:
            response = make_response({
            "error": "Ausleihe nicht gefunden"
            }, 404)
            return response
         
    #patch a rental agreement
    @jwt_required()
    def patch(self, id):
        """Annehmen/ablehnen/bestaetigen + Logistik (Lieferung). Ablauf und Benachrichtigungen:
        core/rental_flow.py. 2026-10-05 neu geschrieben: vorher keine einzige Benachrichtigung,
        Absturz bei Anzeigen ohne Bestands-Eintrag, und in der Beta (ohne Zahlungen) blieb jede
        Ausleihe mit Kaution nach der Zusage fuer immer haengen."""
        agreement = RentalAgreement.query.filter(RentalAgreement.id == id).first()
        if not agreement:
            return make_response({"error": "Ausleihe nicht gefunden"}, 404)

        # Nur die beiden beteiligten Seiten. Admins entscheiden NICHT im Namen von Mieter:in/Anbieter:in
        # (bis 2026-10-20 konnten sie Zusage/Bestaetigung fuer beide Seiten setzen).
        identity = get_current_user_identity()
        requester_role = identity.get('role')
        is_renter, is_owner = agreement_parties(identity, agreement)
        if not is_renter and not is_owner:
            return make_response({"error": "Keine Berechtigung für diese Vereinbarung"}, 403)
        if agreement.agreement_status in ('active', 'completed'):
            return make_response({"error": "Diese Ausleihe ist schon bestätigt – Zeitraum, Anzahl, Wert und Kaution änderst du nur noch mit Zustimmung der anderen Seite: schlag die Änderung in der Ausleihe vor"}, 409)
        # Befund 2026-10-07 (alter Fehler): eine abgesagte Ausleihe liess sich per PATCH wiederbeleben, und
        # eine selbst zurueckgezogene Anfrage per user_decision='pending' -- ohne Zustimmung der anderen
        # Seite und ohne Pruefung (Regeln, offene Ausleihen). Die Anbieter-Seite darf ihre EIGENE Absage
        # weiter zuruecknehmen (dabei laeuft die Verfuegbarkeits-Pruefung unten).
        if agreement.agreement_status == 'cancelled':
            return make_response({"error": "Diese Ausleihe ist abgesagt – bitte stelle eine neue Anfrage"}, 409)
        if agreement.agreement_status == EXPIRED_STATUS:
            return make_response({"error": "Diese Anfrage ist abgelaufen – bitte stelle eine neue Anfrage"}, 409)
        if agreement.agreement_status in DECLINED_STATUSES and agreement.user_decision == 'decline' \
                and 'user_decision' in (request.get_json(silent=True) or {}) \
                and (request.get_json(silent=True) or {}).get('user_decision') != 'decline':
            return make_response({"error": "Du hast die Anfrage zurückgezogen – bitte stelle eine neue Anfrage"}, 409)

        data = request.get_json() or {}
        # F237 (2026-11-21): nach dem letzten Ausleihtag gibt es nichts mehr zuzusagen (vorher: "laufende" Ausleihe in der Vergangenheit)
        if ((data.get('owner_decision') == 'accept' and is_owner) or (data.get('user_decision') == 'accept' and is_renter)) \
                and period_over(agreement):
            return make_response({"error": "Der Zeitraum ist schon vorbei – diese Anfrage lässt sich nicht mehr zusagen. Bitte stelle eine neue Anfrage."}, 409)
        item = agreement.cart_item
        was_both = agreement.agreement_status == 'both-accepted'
        old_owner, old_user = agreement.owner_decision, agreement.user_decision
        allowed = ('accept', 'decline', 'pending')
        # Whitelist statt blindem setattr: jede Seite setzt nur die EIGENE Entscheidung.
        if 'user_decision' in data and is_renter:
            if data['user_decision'] not in allowed:
                return make_response({"error": "Ungültige Entscheidung"}, 400)
            agreement.user_decision = data['user_decision']
        if 'owner_decision' in data and is_owner:
            if data['owner_decision'] not in allowed:
                return make_response({"error": "Ungültige Entscheidung"}, 400)
            # Antwortzeit-Kennzahl: nur beim ERSTEN Wechsel weg von 'pending'
            if agreement.owner_decision == 'pending' and data['owner_decision'] != 'pending':
                agreement.owner_decided_at = datetime.utcnow()
            agreement.owner_decision = data['owner_decision']
        # Wert und Kaution festhalten (Paket 3, B4, 2026-11-07): beim Zusagen, solange die Mieter:in noch nicht verbindlich bestaetigt hat.
        # Die Mieter:in quittiert mit ihrer Bestaetigung (rules_accepted_at); danach sind beide Angaben eingefroren.
        if is_owner and agreement.owner_decision == 'accept' and (
                data.get('owner_decision') == 'accept' or 'agreed_value' in data or 'agreed_deposit' in data):
            if agreement.user_decision == 'accept' or was_both:
                if 'agreed_value' in data or 'agreed_deposit' in data:
                    db.session.rollback()
                    return make_response({"error": "Wert und Kaution lassen sich nach der verbindlichen Bestätigung nur noch mit Zustimmung der anderen Seite ändern – schlag die Änderung in der Ausleihe vor"}, 409)
            else:
                terms, terms_error = clean_terms(data, agreement)
                if terms_error:
                    db.session.rollback()
                    return make_response({"error": terms_error}, 400)
                if terms[0] is not None or terms[1] is not None:
                    agreement.agreed_value_cents, agreement.agreed_deposit_cents = terms
                    agreement.terms_set_at = datetime.utcnow()
        # Logistik duerfen beide Seiten waehrend der Absprache setzen
        if 'delivery' in data:
            agreement.delivery = bool(data['delivery'])
        if 'delivery_address' in data:
            agreement.delivery_address = clean_text(data['delivery_address'])[:300]   # wie beim Anlegen (F190: vorher ungeprueft, beliebig lang)
        agreement.revisions = (agreement.revisions or 0) + 1
        agreement.updated_at = datetime.utcnow()

        u, o = agreement.user_decision, agreement.owner_decision
        if o == 'accept' and old_owner != 'accept' or (u == 'accept' and o == 'accept' and not was_both):
            # Doppelbuchung verhindern: zwischen Anfrage und Zusage kann das Geraet schon
            # an jemand anderen gegangen sein.
            eq = item.equipment if item else None
            problem = availability_problem(eq, agreement.rental_start_date, agreement.rental_end_date,
                                           item.quantity or 1, exclude_id=agreement.id) if eq else None
            if problem:
                db.session.rollback()
                return make_response({"error": problem}, 409)
        if u == 'accept' and o == 'accept':
            agreement.agreement_status = 'both-accepted'
            if not was_both:
                tier, _, _ = tier_for([agreement])
                fix_terms(agreement, tier)   # Absage-Frist festschreiben (core/rental_policy.py)
            if not was_both and item:
                status = ensure_equipment_status(item.equipment_id)
                qty = item.quantity or 1
                status.reserved_quantity = (status.reserved_quantity or 0) + qty
                status.available_quantity = max(0, (status.available_quantity or 0) - qty)
        elif o == 'decline' and u == 'decline':
            agreement.agreement_status = 'Both Parties Declined'
        elif o == 'decline':
            agreement.agreement_status = 'Owner has DECLINED this agreement'
        elif u == 'decline':
            agreement.agreement_status = 'User has DECLINED this agreement'
        else:
            agreement.agreement_status = 'in-progress'
        if was_both and agreement.agreement_status != 'both-accepted':
            # Zusage zurueckgenommen: Reservierung wieder freigeben
            agreement.agreement_status, current = 'both-accepted', agreement.agreement_status
            release_stock(agreement)
            agreement.agreement_status = current
        db.session.commit()

        # --- Benachrichtigungen (nur bei echten Aenderungen) ---
        what = rental_label(agreement)
        if agreement.agreement_status == 'both-accepted' and not was_both:
            if PAYMENTS_ENABLED:
                notify_party(agreement, 'owner', '🤝 Ausleihe zugesagt', f'{renter_name(agreement)} hat {what} bestätigt. Sobald der Checkout abgeschlossen ist, ist die Ausleihe fest.')
                notify_party(agreement, 'user', '🤝 Beide haben zugesagt', f'Für {what} haben beide zugesagt. Schließe die Ausleihe jetzt unter „Anfragen“ ab.')
            elif confirm_without_payment(agreement):
                notify_party(agreement, 'owner', '🎬 Ausleihe bestätigt', f'Die Ausleihe von {what} an {renter_name(agreement)} steht. Übergabe, Miete und Kaution klärt ihr direkt miteinander.')
                notify_party(agreement, 'user', '🎬 Ausleihe bestätigt', f'Deine Ausleihe {what} bei {owner_name(agreement)} steht. Übergabe, Miete und Kaution klärt ihr direkt miteinander.')
        elif o != old_owner and o == 'accept':
            notify_party(agreement, 'user', '✅ Anfrage angenommen', f'{owner_name(agreement)} hat deine Anfrage für {what} angenommen. Bitte bestätige die Ausleihe.')
        elif o != old_owner and o == 'decline':
            notify_party(agreement, 'user', 'Anfrage abgelehnt', f'{owner_name(agreement)} kann {what} leider nicht verleihen.')
        if u != old_user and u == 'decline':
            notify_party(agreement, 'owner', 'Anfrage zurückgezogen', f'{renter_name(agreement)} hat die Anfrage für {what} zurückgezogen.')
        sync_project_need(agreement)
        db.session.commit()
        return make_response(agreement.to_dict(), 202)

api.add_resource(RentalAgreementsByID, '/rental/agreements/<int:id>')

class RentalAgreementDeleteByID(Resource):
    #delete a single rental agreement
    @jwt_required()
    def delete(self, id, role):
        """Anfrage zurueckziehen/loeschen. 2026-10-05: gibt Reservierungen korrekt frei (vorher
        wurde auch bei offenen Anfragen "reserviert" abgezogen -> negativer Bestand), informiert
        die andere Seite und setzt einen Projekt-Bedarf wieder auf "gesucht"."""
        agreement = RentalAgreement.query.filter(RentalAgreement.id == id).first()
        if not agreement:
            return make_response({"error": "Ausleihe nicht gefunden"}, 404)
        identity = get_current_user_identity()
        is_renter, is_owner = agreement_parties(identity, agreement)
        # Moderation (nicht beteiligt): nur Super-Admins, mit Protokoll und ehrlicher Nachricht an beide Seiten.
        # Vorher konnte jeder Admin "als" Mieter:in/Anbieter:in zurueckziehen -- die andere Seite las dann
        # "<Name> hat die Anfrage zurueckgezogen" (2026-10-20).
        moderation = not is_renter and not is_owner
        if moderation and not (identity.get('role') == 'admin' and identity.get('is_super_admin')):
            return make_response({"error": "Keine Berechtigung für diese Vereinbarung"}, 403)
        if not moderation and (role not in ('user', 'owner') or not (is_renter if role == 'user' else is_owner)):
            return make_response({"error": "Ungültige Rolle für diese Vereinbarung"}, 400)
        if agreement.agreement_status == 'active':
            return make_response({"error": "Eine laufende Ausleihe kann nicht gelöscht werden – bitte erst die Rückgabe bestätigen"}, 409)
        if agreement.agreement_status in ('completed', 'cancelled') and not moderation:
            # Nachweis fuer beide Seiten (Bewertungen, Schadensfaelle) -- loeschen wuerde ihn
            # auch der anderen Person wegnehmen.
            return make_response({"error": "Abgeschlossene Ausleihen bleiben als Nachweis für euch beide erhalten"}, 409)
        if moderation:
            from core.restrictions import log_admin_action
            log_admin_action(identity.get('id'), 'delete_agreement', 'agreement', agreement.id,
                             {'status': agreement.agreement_status, 'label': rental_label(agreement)})
            for party in ('user', 'owner'):
                notify_party(agreement, party, 'Ausleihe von der Moderation entfernt',
                             f'Die Moderation hat {rental_label(agreement)} entfernt. Fragen? Schreib uns über das Kontaktformular.',
                             url='/dashboard')
        elif agreement.agreement_status not in DECLINED_STATUSES:
            other = 'owner' if role == 'user' else 'user'
            notify_party(agreement, other, 'Anfrage zurückgezogen',
                         f'{renter_name(agreement) if role == "user" else owner_name(agreement)} hat die Anfrage für {rental_label(agreement)} zurückgezogen.',
                         url='/dashboard')
        release_stock(agreement)
        detach_project_need(agreement.id)
        db.session.delete(agreement)
        db.session.commit()
        return make_response({"message": "Gelöscht"}, 204)

api.add_resource(RentalAgreementDeleteByID, '/rental/agreements/<int:id>/<string:role>')

# POST /rental/comment entfernt (2026-10-28, B14): seit 2026-10-06 schreiben beide Seiten ueber RentalMessages in den
# Chat (/rental/agreements/<id>/messages); die Oberflaeche rief den alten Weg nicht mehr auf. Alte Kommentare bleiben lesbar.

class RentalAgreementConfirmReturn(Resource):
    @jwt_required()
    def patch(self, id):
        current_user = get_current_user_identity()
        current_id = current_user.get('id')
        current_role = current_user.get('role')

        agreement = RentalAgreement.query.get(id)
        if not agreement:
            return make_response({"error": "Ausleihe nicht gefunden"}, 404)

        side = agreement_side(current_user, agreement)
        if side not in ('user', 'owner'):
            return make_response({"error": "Keine Berechtigung"}, 403)
        if agreement.agreement_status != 'active':
            return make_response({"error": "Ausleihe ist nicht aktiv"}, 400)
        data = request.get_json(silent=True) or {}
        if not agreement.handed_over_at:
            # Uebergabe wurde nie bestaetigt -- wer die Rueckgabe bestaetigt, hatte das Geraet
            agreement.handed_over_at, agreement.handed_over_by = datetime.utcnow(), side
            from core.responsibility import snapshot as freeze_responsibility
            freeze_responsibility(agreement)   # Rueckgabe ohne vorherige Uebergabe-Bestaetigung
        if side == 'user':
            agreement.user_return_confirmed = True
            if isinstance(data.get('handover_ok'), bool):
                agreement.handover_ok = data['handover_ok']     # Uebergabe ok? (fuer die Zuverlaessigkeit)
        else:
            agreement.owner_return_confirmed = True
            if isinstance(data.get('on_time'), bool):
                agreement.return_on_time = data['on_time']      # Rueckgabe puenktlich?
        db.session.commit()

        if not (agreement.user_return_confirmed and agreement.owner_return_confirmed):
            other = 'owner' if side == 'user' else 'user'
            notify_party(agreement, other, '📦 Rückgabe bestätigen',
                         f'{renter_name(agreement) if side == "user" else owner_name(agreement)} hat die Rückgabe von '
                         f'{rental_label(agreement)} bestätigt. Bitte bestätige sie auch.')
            db.session.commit()

        if agreement.user_return_confirmed and agreement.owner_return_confirmed:
            open_claim = DamageClaim.query.filter(
                DamageClaim.agreement_id == agreement.id,
                DamageClaim.status.in_(['reported', 'under_review']),
            ).first()

            if not open_claim:
                if agreement.deposit_status == 'authorized' and agreement.deposit_provider_reference:
                    PROVIDERS[agreement.deposit_provider or 'stripe'].release_deposit(
                        provider_reference=agreement.deposit_provider_reference
                    )
                    agreement.deposit_status = 'released'
                release_stock(agreement)   # Geraet wieder verfuegbar (vorher blieb es "verliehen")
                agreement.agreement_status = 'completed'
                agreement.completed_at = datetime.utcnow()
                for party in ('owner', 'user'):
                    notify_party(agreement, party, '✅ Ausleihe abgeschlossen',
                                 f'{rental_label(agreement)} ist zurückgegeben. Magst du eine kurze Bewertung schreiben? '
                                 'Das hilft der ganzen Community.')
            # Bei offener Schadensmeldung bleibt die Kaution autorisiert, bis ein
            # Admin den Fall ueber /admin/damage_claims/<id> aufloest.

            db.session.commit()

        return make_response(agreement.to_dict(), 200)

api.add_resource(RentalAgreementConfirmReturn, '/rental/agreements/<int:id>/confirm-return')

class DamageClaims(Resource):
    method_decorators = {'post': [limiter.limit("10 per day", key_func=account_key)]}   # jede Meldung = Glocke an Gegenseite + Admins

    @jwt_required()
    def post(self):
        current_user = get_current_user_identity()

        data = request.get_json() or {}
        agreement = db.session.get(RentalAgreement, record_id(data.get('agreement_id'))) if record_id(data.get('agreement_id')) else None
        if not agreement:
            return make_response({"error": "Ausleihe nicht gefunden"}, 404)

        reported_by = agreement_side(current_user, agreement)
        if not reported_by:
            return make_response({"error": "Keine Berechtigung"}, 403)
        # Erst nach der Uebergabe (wie die Oberflaeche sagt, F48): vorher ging es bei jeder Anfrage -- auch abgelehnten oder
        # abgesagten -- und jede Meldung schickte Glocken an die Gegenseite und alle Admins
        if agreement.agreement_status != 'active' or not (agreement.handed_over_at or agreement.user_return_confirmed
                                                          or agreement.owner_return_confirmed):
            return make_response({"error": "Schaden melden geht erst nach der Übergabe. Vorher: Zustand mit Fotos dokumentieren."}, 409)
        from core.damage_cases import OPEN
        if DamageClaim.query.filter(DamageClaim.agreement_id == agreement.id, DamageClaim.reported_by == reported_by,
                                    DamageClaim.status.in_(OPEN)).first():
            return make_response({"error": "Du hast schon einen offenen Schadensfall zu dieser Ausleihe. Schreib bitte dort weiter."}, 409)
        photos = data.get('photos') or []
        if not isinstance(photos, list) or not all(isinstance(p, dict) and is_own_image_url(p.get('url')) for p in photos):
            return make_response({"error": OWN_IMAGE_ERROR}, 400)   # nur eigene Uploads (core/uploads.py)
        description = ' '.join(str(data.get('description') or '').split())
        if not 10 <= len(description) <= 2000:
            return make_response({"error": "Bitte den Schaden beschreiben (10–2000 Zeichen)"}, 400)
        amount = data.get('amount_claimed_cents')
        if amount is not None and (not isinstance(amount, int) or isinstance(amount, bool) or not 0 <= amount <= 100_000_00):
            return make_response({"error": "Betrag bitte als Zahl zwischen 0 und 100.000 €"}, 400)

        claim = DamageClaim(
            agreement_id=agreement.id,
            reported_by=reported_by,
            description=description,
            amount_claimed_cents=amount,
            status='reported',
        )
        db.session.add(claim)
        db.session.commit()

        for photo in photos:
            if photo.get('url') and photo.get('phase') in ('before', 'after'):
                db.session.add(DamageClaimPhoto(claim_id=claim.id, url=photo['url'], phase=photo['phase']))
        other = 'owner' if reported_by == 'user' else 'user'
        notify_party(agreement, other, '⚠️ Schaden gemeldet',
                     f'Zu {rental_label(agreement)} wurde ein Schaden gemeldet. Die Ausleihe wird erst abgeschlossen, '
                     'wenn der Fall geklärt ist. Schreibt euch im Fall unter der Ausleihe – dort liest auch die Moderation mit.')
        # Fall fuer die Moderation (vorher bekam kein Admin eine Glocke, 2026-10-20)
        from core.cases import announce, system_note
        from core.damage_cases import SIDE_TEXT, claim_dict
        system_note('damage_claim', claim.id, f'Schaden gemeldet von {SIDE_TEXT[reported_by]}', 'parties')
        announce('damage_claim', claim.id, '🛡️ Neuer Schadensfall', f'{rental_label(agreement)}: {description[:150]}')
        db.session.commit()

        return make_response(claim_dict(claim, side=reported_by), 201)

api.add_resource(DamageClaims, '/damage-claims')

class DamageClaimsByAgreementID(Resource):
    @jwt_required()
    def get(self, agreement_id):
        current_user = get_current_user_identity()
        current_id = current_user.get('id')
        current_role = current_user.get('role')

        agreement = RentalAgreement.query.get(agreement_id)
        if not agreement:
            return make_response({"error": "Ausleihe nicht gefunden"}, 404)
        # Vorher 'current_id not in (user_id, owner_id)' OHNE Rolle -- User- und Owner-IDs
        # ueberschneiden sich (beide Tabellen zaehlen ab 1), siehe agreement_parties().
        if current_role != 'admin' and not any(agreement_parties(current_user, agreement)):
            return make_response({"error": "Keine Berechtigung"}, 403)

        from core.damage_cases import claim_dict
        side = agreement_side(current_user, agreement) if current_role != 'admin' else None
        claims = DamageClaim.query.filter_by(agreement_id=agreement_id).order_by(DamageClaim.created_at).all()
        return make_response([claim_dict(c, side=side, admin=current_role == 'admin') for c in claims], 200)

api.add_resource(DamageClaimsByAgreementID, '/rental/agreements/<int:agreement_id>/damage-claims')


class DamageClaimSettle(Resource):
    """Beteiligte: "Wir haben uns geeinigt" (agree=true) oder zuruecknehmen (agree=false). Beide -> Fall erledigt."""
    @jwt_required()
    def post(self, claim_id):
        claim = DamageClaim.query.get(claim_id)
        identity = get_current_user_identity()
        side = agreement_side(identity, claim.agreement) if claim and claim.agreement else None
        if not side:
            return make_response({"error": "Fall nicht gefunden"}, 404)
        from core.damage_cases import OPEN, claim_dict, settle
        if claim.status not in OPEN:
            return make_response({"error": "Der Fall ist schon abgeschlossen"}, 409)
        result = settle(claim, side, bool((request.get_json() or {}).get('agree', True)))
        db.session.commit()
        return make_response({'result': result, 'claim': claim_dict(claim, side=side)}, 200)

api.add_resource(DamageClaimSettle, '/damage-claims/<int:claim_id>/settle')

class ConditionReports(Resource):
    @jwt_required()
    def post(self):
        current_user = get_current_user_identity()
        current_id = current_user.get('id')
        current_role = current_user.get('role')

        data = request.get_json() or {}
        agreement = db.session.get(RentalAgreement, record_id(data.get('agreement_id'))) if record_id(data.get('agreement_id')) else None
        if not agreement:
            return make_response({"error": "Ausleihe nicht gefunden"}, 404)

        created_by = agreement_side(current_user, agreement)
        if not created_by:
            return make_response({"error": "Keine Berechtigung"}, 403)

        phase = data.get('phase')
        if phase not in ('pickup', 'return'):
            return make_response({"error": "phase muss 'pickup' oder 'return' sein"}, 400)
        photos = data.get('photos') or []
        if not isinstance(photos, list) or not all(isinstance(p, dict) and is_own_image_url(p.get('image_url')) for p in photos):
            return make_response({"error": OWN_IMAGE_ERROR}, 400)   # nur eigene Uploads (core/uploads.py)
        if len(photos) > 10:   # wie die Oberflaeche (ConditionReportSection: MAX_REPORT_PHOTOS)
            return make_response({"error": "Höchstens 10 Fotos pro Bericht"}, 400)
        # Checkliste und Notiz (2026-11-04, Feld-Sonde): vorher ungeprueft gespeichert (beliebiger Typ/Laenge); jetzt Liste von {label, checked}, Notiz <= 2000
        checklist = data.get('checklist')
        if checklist is not None:
            if not isinstance(checklist, list) or len(checklist) > 30 or not all(
                    isinstance(i, dict) and isinstance(i.get('label'), str) and 1 <= len(i['label'].strip()) <= 120 and isinstance(i.get('checked'), bool) for i in checklist):
                return make_response({"error": "Checkliste ungültig"}, 400)
            checklist = [{'label': i['label'].strip(), 'checked': i['checked']} for i in checklist]
        try:
            notes = clean_text(data.get('notes'))
        except BadInput:
            return make_response({"error": "Notiz ungültig"}, 400)
        if len(notes) > 2000:
            return make_response({"error": "Die Notiz darf höchstens 2000 Zeichen haben"}, 400)

        report = ConditionReport(
            agreement_id=agreement.id,
            phase=phase,
            created_by=created_by,
            checklist=checklist,
            notes=notes or None,
            status='pending',
        )
        db.session.add(report)
        db.session.commit()

        for photo in photos:
            if photo.get('image_url'):
                db.session.add(ConditionReportPhoto(
                    report_id=report.id,
                    image_url=photo['image_url'],
                    caption=str(photo.get('caption') or '')[:200] or None,
                ))
        db.session.commit()
        # Die Gegenseite soll den Bericht bestaetigen oder anfechten -- vorher erfuhr sie davon nur, wenn sie zufaellig nachsah
        # (am Handy ist der Bereich eingeklappt). Nur Glocke, keine E-Mail: kein neuer Mail-Anlass (28.11.2026).
        other = 'owner' if created_by == 'user' else 'user'
        who = renter_name(agreement) if created_by == 'user' else owner_name(agreement)
        eq = agreement.cart_item.equipment if agreement.cart_item else None
        place = eq is not None and (eq.listing_type or 'equipment') in ('studio', 'location')
        when = ('zu Beginn' if phase == 'pickup' else 'am Ende') if place else ('bei der Abholung' if phase == 'pickup' else 'bei der Rückgabe')
        notify_party(agreement, other, '📋 Zustandsbericht prüfen',
                     f'{who} hat den Zustand {when} von {rental_label(agreement)} festgehalten. Bestätige oder fechte ihn an.', email=False)
        db.session.commit()

        return make_response(report.to_dict(), 201)

api.add_resource(ConditionReports, '/condition-reports')

class ConditionReportsByAgreementID(Resource):
    @jwt_required()
    def get(self, agreement_id):
        current_user = get_current_user_identity()
        current_id = current_user.get('id')
        current_role = current_user.get('role')

        agreement = RentalAgreement.query.get(agreement_id)
        if not agreement:
            return make_response({"error": "Ausleihe nicht gefunden"}, 404)
        # Vorher 'current_id not in (user_id, owner_id)' OHNE Rolle -- User- und Owner-IDs
        # ueberschneiden sich (beide Tabellen zaehlen ab 1), siehe agreement_parties().
        if current_role != 'admin' and not any(agreement_parties(current_user, agreement)):
            return make_response({"error": "Keine Berechtigung"}, 403)

        reports = ConditionReport.query.filter_by(agreement_id=agreement_id).order_by(ConditionReport.created_at.asc()).all()
        return make_response([r.to_dict() for r in reports], 200)

api.add_resource(ConditionReportsByAgreementID, '/rental/agreements/<int:agreement_id>/condition-reports')

class ConditionReportByID(Resource):
    @jwt_required()
    def patch(self, id):
        current_user = get_current_user_identity()
        current_id = current_user.get('id')
        current_role = current_user.get('role')

        report = ConditionReport.query.get(id)
        if not report:
            return make_response({"error": "Zustandsbericht nicht gefunden"}, 404)

        agreement = report.agreement
        acting_as = agreement_side(current_user, agreement)
        if not acting_as:
            return make_response({"error": "Keine Berechtigung"}, 403)

        # Nur die jeweils andere Partei darf einen Bericht bestaetigen/anfechten,
        # nicht der Ersteller selbst.
        if acting_as == report.created_by:
            return make_response({"error": "Du kannst deinen eigenen Bericht nicht bestätigen"}, 403)

        data = request.get_json() or {}
        action = data.get('action')

        if action == 'confirm':
            report.status = 'confirmed'
            report.confirmed_at = datetime.utcnow()
        elif action == 'dispute':
            try:
                dispute = clean_text(data.get('dispute_notes'))
            except BadInput:
                return make_response({"error": "Begründung ungültig"}, 400)
            if not dispute or len(dispute) > 1000:
                return make_response({"error": "Bitte begründe den Einwand (höchstens 1000 Zeichen)"}, 400)
            report.status = 'disputed'
            report.dispute_notes = dispute
        else:
            return make_response({"error": "action muss 'confirm' oder 'dispute' sein"}, 400)

        db.session.commit()
        return make_response(report.to_dict(), 200)

api.add_resource(ConditionReportByID, '/condition-reports/<int:id>')

class CalculateMonthlyTotals(Resource):
    # 2026-09-30: war ohne Login fuer jede owner_id abrufbar (Monatsumsaetze fremder
    # Anbieter) -- und schreibt nebenbei in die DB (EquipmentStateSummary).
    @jwt_required()
    def get(self, month, year, owner_id):
        if not identity_manages_owner_account(get_current_user_identity(), owner_id):
            return make_response({"error": "Keine Berechtigung"}, 403)
        try:   # vorher 500 bei ungueltigen Werten (2026-10-21)
            intYear, intMonth = int(year), int(month)
            datetime(intYear, intMonth, 1)
        except (TypeError, ValueError):
            return {"error": "Monat/Jahr ungültig"}, 400
        start_of_month = datetime(intYear, intMonth, 1).date()
        end_of_month = datetime(intYear, intMonth + 1, 1).date() if intMonth < 12 else datetime(intYear + 1, 1, 1).date()
        

        # unique_equipment_ids = EquipmentStateHistory.query.with_entities(EquipmentStateHistory.equipment_id).distinct().all()
        
        # Select only equipment belonging to the specified owner
        unique_equipment_ids = EquipmentStateHistory.query.join(Equipment, Equipment.id == EquipmentStateHistory.equipment_id).filter(Equipment.owner_id == owner_id).with_entities(EquipmentStateHistory.equipment_id).distinct().all()


        all_summaries = {}

        # EquipmentStateSummary.query.delete()
        
        for equipment_id_tuple in unique_equipment_ids:
            equipment_id = equipment_id_tuple[0]
            monthly_history_records = EquipmentStateHistory.query.filter(
                EquipmentStateHistory.equipment_id == equipment_id,
                EquipmentStateHistory.changed_at >= start_of_month,
                EquipmentStateHistory.changed_at < end_of_month
            ).order_by(EquipmentStateHistory.changed_at).all()
            
            if not monthly_history_records:
                continue
            
            summary_data = all_summaries.setdefault(equipment_id, {
                'total_quantity': 0,
                'total_available': 0,
                'total_reserved': 0,
                'total_rented_out': 0,
                'total_maintenance': 0,
                'total_cancelled': 0,
                'equipment_history_id': monthly_history_records[-1].id
            })

            for record in monthly_history_records:
                summary_data['total_quantity'] = max(summary_data['total_quantity'], record.total_quantity)
                if 'reserved' in record.new_state.lower():
                    summary_data['total_reserved'] += record.reserved_quantity
                # summary_data['total_reserved'] += record.reserved_quantity
                # summary_data['total_rented_out'] += record.rented_quantity
                if 'rented' in record.new_state.lower():
                    summary_data['total_rented_out'] += record.rented_quantity
                summary_data['total_available'] = record.available_quantity 
                if 'maintenance' in record.new_state.lower():
                    summary_data['total_maintenance'] += record.maintenance_quantity
                    
            last_record = monthly_history_records[-1]
            summary_data['total_available'] = last_record.available_quantity
        
        for equipment_id, summary_data in all_summaries.items():
            existing_summary = EquipmentStateSummary.query.filter_by(
                equipment_id=equipment_id,
                date=start_of_month
            ).first()
            
            if existing_summary:
                for key, value in summary_data.items():
                    setattr(existing_summary, key, value)
            else:
                new_summary = EquipmentStateSummary(
                    equipment_history_id=summary_data['equipment_history_id'],
                    date=start_of_month,
                    state='summary',
                    total_quantity=summary_data['total_quantity'],
                    total_available=summary_data['total_available'],
                    total_reserved=summary_data['total_reserved'],
                    total_rented_out=summary_data['total_rented_out'],
                    total_cancelled=summary_data['total_cancelled'],
                    total_maintenance_quantity=summary_data['total_maintenance'],
                    equipment_id=equipment_id
                )
                db.session.add(new_summary)
        try:
            db.session.commit()
            all_summaries_serializable = {
                str(equipment_id): {
                    'date': start_of_month,
                    'total_quantity': summary_data['total_quantity'],
                    'total_available': summary_data['total_available'],
                    'total_reserved': summary_data['total_reserved'],
                    'total_rented_out': summary_data['total_rented_out'],
                    'total_maintenance_quantity': summary_data['total_maintenance'],
                    'total_cancelled': summary_data['total_cancelled'],
                    'equipment_history_id': summary_data['equipment_history_id'],
                    'equipment_id': equipment_id
                } for equipment_id, summary_data in all_summaries.items()
            }
            

            return jsonify(all_summaries_serializable)
        except IntegrityError:
            print(f"Commit failed")
            db.session.rollback()
            return {"message": "Monatssummen konnten nicht berechnet werden"}, 500

api.add_resource(CalculateMonthlyTotals, '/summarize/<string:month>/<string:year>/<int:owner_id>')

# /user|owner/order/history entfernt (2026-10-28, B14): EquipMe-"Bestellungen", nur von einer nie erreichbaren
# Dashboard-Ansicht gelesen. Die eigenen Ausleihen stehen unter /rental/agreements.


class MyRentalSummary(Resource):
    """Was wartet gerade auf mich? Fuer die Zahl am Reiter "Anfragen" und den Kasten
    "Anfragen & Ausleihen" in der Uebersicht -- ueber BEIDE Konten der Person
    (Nutzerkonto = als Mieter:in, verknuepftes Anbieter-Konto = als Verleiher:in)."""
    @jwt_required()
    def get(self):
        identity = get_current_user_identity()
        keys = person_keys('user' if identity.get('role') == 'admin' else identity.get('role'), identity.get('id'))
        owner_ids = [i for t, i in keys if t == 'owner']
        from core.orgs import managed_owner_ids
        owner_ids += [i for i in managed_owner_ids(identity) if i not in owner_ids]   # Institutionen
        user_ids = [i for t, i in keys if t == 'user']
        todo = [attention_dict(*row) for row in attention_items(owner_ids, user_ids)]
        today = today_local()
        upcoming = []
        conds = []
        if owner_ids:
            conds.append(RentalAgreement.owner_id.in_(owner_ids))
        if user_ids:
            conds.append(RentalAgreement.user_id.in_(user_ids))
        if conds:
            for a in RentalAgreement.query.filter(db.or_(*conds), RentalAgreement.agreement_status == 'active').all():
                end = local_day(a.rental_end_date)
                if end is None or end >= today:
                    side = 'owner' if a.owner_id in owner_ids else 'user'
                    d = attention_dict('lent' if side == 'owner' else 'borrowed', a,
                                       'Verliehen' if side == 'owner' else 'Ausgeliehen')
                    d['other'] = renter_name(a) if side == 'owner' else owner_name(a)
                    d.update(other_ref(a, side != 'owner'))
                    upcoming.append(d)
        upcoming.sort(key=lambda d: d['start'] or '')
        return make_response({'count': len(todo), 'todo': todo, 'active': upcoming[:10]}, 200)

api.add_resource(MyRentalSummary, '/my/rentals/summary')



# ======================= Verbindlichkeit: Uebersicht, Bestaetigen, Absagen, Aendern =======================
# (2026-10-05, Regeln in core/rental_policy.py, Doku CREWKIT_PROJEKTAUFBAU.md Abschnitt 11)

def _my_agreements(identity, ids, side=None):
    """Ausleihen aus ids, bei denen ich (auf der Seite side) beteiligt bin -- sonst Fehlertext."""
    rows = []
    for i in ids:
        a = RentalAgreement.query.get(i)
        if not a:
            return None, f'Ausleihe {i} nicht gefunden'
        is_renter, is_owner = agreement_parties(identity, a)
        ok = (is_renter if side == 'user' else is_owner if side == 'owner' else (is_renter or is_owner))
        if not ok:
            return None, 'Keine Berechtigung für diese Ausleihe'
        rows.append(a)
    return rows, None


def _ids(raw):
    try:
        ids = [int(x) for x in (raw if isinstance(raw, list) else str(raw or '').split(',')) if str(x).strip()]
    except (TypeError, ValueError):
        return []
    return list(dict.fromkeys(ids))[:50]


class _Draft:
    """Gedachte Ausleihe fuer die Vorschau VOR dem Anfragen (noch keine Datenbank-Zeile)."""
    def __init__(self, equipment, renter_id, start, end, quantity):
        days = 1
        s, e = local_day(start), local_day(end)
        if s and e:
            days = max((e - s).days + 1, 1)
        price_row = equipment.equipment_price[0] if equipment.equipment_price else None

        class _Item:
            pass
        self.cart_item = _Item()
        self.cart_item.equipment = equipment
        self.cart_item.quantity = max(1, int(quantity or 1))
        self.cart_item.rental_length = days
        self.cart_item.price_cents_if_changed = None
        self.cart_item.price_cents_at_addition = (price_row.daily_rate if price_row else 0) or 0
        self.id = None
        self.user_id, self.owner_id = renter_id, equipment.owner_id
        self.rental_start_date, self.rental_end_date = start, end
        self.cancel_deadline_at = None
        self.cancel_tier = None
        self.confirmed_at = None
        # Rabatt-Felder (seit den Rabatten, core/discounts.py): fehlten hier -> Vorschau bei Anzeigen MIT Preis 500 (28.11.2026)
        self.discount_cents = self.discount_percent = self.discount_source = self.discount_label = None


class RentalPolicyPreview(Resource):
    """Regeln (Absage-Frist, Folgen, Kaution-Vorschlag) fuer
       - bestehende Ausleihen:  GET /rental/policy?ids=1,2
       - eine geplante Anfrage: GET /rental/policy?equipment_id=..&start=..&end=..&quantity=.."""
    @jwt_required()
    def get(self):
        identity = get_current_user_identity()
        ids = _ids(request.args.get('ids'))
        if ids:
            rows, error = _my_agreements(identity, ids)
            if error:
                return make_response({"error": error}, 403)
            fixed = len(rows) == 1 and rows[0].cancel_deadline_at is not None
            return make_response(policy_summary(rows, fixed=fixed), 200)
        equipment = Equipment.query.get(request.args.get('equipment_id', type=int) or 0)
        if not equipment:
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        start, end = request.args.get('start'), request.args.get('end')
        if not local_day(start) or not local_day(end):
            return make_response({"error": "Bitte wähle Start- und Enddatum"}, 400)
        renter = person_keys('user' if identity.get('role') == 'admin' else identity.get('role'), identity.get('id'))
        renter_id = next((i for t, i in sorted(renter) if t == 'user'), None)
        draft = _Draft(equipment, renter_id, start, end, request.args.get('quantity', 1))
        return make_response(policy_summary([draft]), 200)

api.add_resource(RentalPolicyPreview, '/rental/policy')


class RentalConfirm(Resource):
    """Verbindlich bestaetigen (Mieter:in), eine oder mehrere angenommene Anfragen auf einmal
    (Sammelausleihe). Body: {ids: [..], terms_accepted: true}. Die Oberflaeche zeigt vorher
    die Uebersicht aus /rental/policy (Frist, Folgen, Kaution)."""
    @jwt_required()
    @require_active_permission()
    def post(self):
        identity = get_current_user_identity()
        data = request.get_json() or {}
        ids = _ids(data.get('ids'))
        if not ids:
            return make_response({"error": "Keine Ausleihe ausgewählt"}, 400)
        if data.get('terms_accepted') is not True:
            return make_response({"error": "Bitte bestätige, dass du die Absage-Regeln gelesen hast"}, 400)
        rows, error = _my_agreements(identity, ids, side='user')
        if error:
            return make_response({"error": error}, 403)
        for a in rows:
            if a.agreement_status != 'in-progress' or a.owner_decision != 'accept':
                return make_response({"error": f'{rental_label(a)} ist nicht (mehr) zum Bestätigen offen'}, 409)
            if period_over(a):   # F237 (2026-11-21)
                return make_response({"error": f'{rental_label(a)}: Der Zeitraum ist schon vorbei – bitte stelle eine neue Anfrage'}, 409)
        # 16-17: jede verbindliche Ausleihe bestaetigen die Eltern (core/age.py, 2026-10-06)
        from core.age import band, request_consent, user_of
        from models import ParentalConsent
        renter = user_of(identity)
        if band(renter) == '16-17':
            waiting = [a for a in rows if not a.parent_approved_at]
            if waiting:
                account = (ParentalConsent.query.filter_by(user_id=renter.id, scope='account', status='confirmed')
                           .order_by(ParentalConsent.decided_at.desc()).first())
                if not account:
                    return make_response({"error": "Deine Eltern müssen zuerst deinem Konto zustimmen."}, 403)
                for a in waiting:
                    if not ParentalConsent.query.filter_by(agreement_id=a.id, scope='rental', status='pending').first():
                        request_consent(renter, account.parent_email, 'rental', a)
                db.session.commit()
                return make_response({"error": "Deine Eltern bestätigen diese Ausleihe per E-Mail. Danach kannst du sie hier verbindlich bestätigen.",
                                      "parent_approval_pending": [a.id for a in waiting]}, 409)
        # Je verleihender Person eine eigene Sammelausleihe (Frist + Rabatt "ab X Teilen")
        by_owner = {}
        for a in rows:
            by_owner.setdefault(a.owner_id, []).append(a)
        terms = {}
        for owner_rows in by_owner.values():
            owner_tier, _, group = tier_for(owner_rows)
            for a in owner_rows:
                terms[a.id] = (owner_tier, len(group))
        # ALLE Teile pruefen, BEVOR etwas gebucht wird (alles oder nichts). Andere Teile
        # derselben Anzeige in DIESER Sammelbestellung zaehlen mit -- sonst wurde dasselbe
        # Einzelstueck doppelt gebucht (gefunden 2026-10-06).
        for i, a in enumerate(rows):
            item = a.cart_item
            if not item or not item.equipment:
                continue
            s_a, e_a = local_day(a.rental_start_date), local_day(a.rental_end_date)
            extra = 0
            for b in rows[:i]:
                if b.cart_item and b.cart_item.equipment_id == item.equipment_id:
                    s_b, e_b = local_day(b.rental_start_date), local_day(b.rental_end_date)
                    if s_a and e_a and s_b and e_b and s_a <= e_b and s_b <= e_a:
                        extra += b.cart_item.quantity or 1
            problem = availability_problem(item.equipment, a.rental_start_date, a.rental_end_date,
                                           item.quantity or 1, exclude_id=a.id, extra_busy=extra)
            if problem:
                return make_response({"error": f'{rental_label(a)}: {problem}'
                                      + (' (mehrfach in dieser Sammelbestellung)' if extra else '')}, 409)
        now = datetime.utcnow()
        for a in rows:
            a_tier, size = terms[a.id]
            apply_rules(a, collection_size=size)   # z. B. "ab 4 Teilen" greift erst jetzt
            a.user_decision = 'accept'
            a.agreement_status = 'both-accepted'
            a.updated_at = now
            a.terms_accepted_at = now   # Wert und Kaution quittiert (Paket 3, B4)
            fix_terms(a, a_tier, now)
            status = ensure_equipment_status(a.cart_item.equipment_id)
            qty = a.cart_item.quantity or 1
            status.reserved_quantity = (status.reserved_quantity or 0) + qty
            status.available_quantity = max(0, (status.available_quantity or 0) - qty)
            if not PAYMENTS_ENABLED:
                confirm_without_payment(a)
            sync_project_need(a)
            db.session.flush()   # fuer die Pruefung des naechsten Teils sichtbar machen
        db.session.commit()
        tier = max((terms[a.id][0] for a in rows), key=('klein', 'mittel', 'gross').index)
        first = rows[0]
        what = rental_label(first) if len(rows) == 1 else f'{len(rows)} Teile (Sammelausleihe)'
        notify_party(first, 'owner', '🎬 Ausleihe bestätigt',
                     f'{renter_name(first)} hat {what} verbindlich bestätigt. Übergabe, Miete und Kaution klärt ihr direkt miteinander.')
        notify_party(first, 'user', '🎬 Ausleihe bestätigt',
                     f'Deine Ausleihe {what} bei {owner_name(first)} steht. Kostenlos absagen kannst du bis zur Frist in der Ausleihe.')
        db.session.commit()
        return make_response({'confirmed': [a.id for a in rows], 'tier': tier,
                              'policy': policy_summary(rows, fixed=len(rows) == 1)}, 200)

api.add_resource(RentalConfirm, '/rental/agreements/confirm')


CANCEL_TEXT = {
    'free': 'rechtzeitig',
    'late': 'kurzfristig (nach der Absage-Frist)',
    'after_start': 'nach Beginn der Ausleihe',
}


class RentalCancel(Resource):
    """Bestaetigte Ausleihe absagen (beide Seiten). Body: {reason, no_show: bool}.
    no_show=true (erst ab Beginn): die ANDERE Seite ist nicht erschienen."""
    @jwt_required()
    def post(self, id):
        agreement = RentalAgreement.query.get(id)
        if not agreement:
            return make_response({"error": "Ausleihe nicht gefunden"}, 404)
        identity = get_current_user_identity()
        side = agreement_side(identity, agreement)
        if side not in ('user', 'owner'):
            return make_response({"error": "Keine Berechtigung für diese Ausleihe"}, 403)
        if agreement.agreement_status not in ('both-accepted', 'active'):
            return make_response({"error": "Nur bestätigte Ausleihen lassen sich so absagen – offene Anfragen kannst du zurückziehen"}, 409)
        if agreement.user_return_confirmed or agreement.owner_return_confirmed:
            return make_response({"error": "Die Rückgabe ist schon bestätigt – bitte die Ausleihe normal abschließen"}, 409)
        if agreement.handed_over_at:
            return make_response({"error": "Das Equipment ist schon übergeben – bitte vorzeitig zurückgeben (Rückgabe-Datum ändern) statt absagen"}, 409)
        data = request.get_json() or {}
        reason = clean_text(data.get('reason'))[:500]
        end_day = local_day(agreement.rental_end_date)
        if end_day and end_day < today_local():
            return make_response({"error": "Die Ausleihzeit ist vorbei – bitte die Rückgabe bestätigen oder ein Problem melden"}, 409)
        cls = classify_cancel(agreement)
        no_show = data.get('no_show') is True
        if no_show and cls != 'after_start':
            return make_response({"error": "„Nicht erschienen“ geht erst ab Beginn der Ausleihe"}, 400)
        other = 'owner' if side == 'user' else 'user'
        release_stock(agreement)
        agreement.agreement_status = 'cancelled'
        agreement.cancelled_at = datetime.utcnow()
        agreement.cancelled_by = side
        agreement.cancel_class = cls
        agreement.cancel_reason = reason or None
        agreement.no_show_of = other if no_show else None
        sync_project_need(agreement)
        who = renter_name(agreement) if side == 'user' else owner_name(agreement)
        if no_show:
            body = f'{who} hat {rental_label(agreement)} abgesagt: Du bist laut {who} nicht erschienen. Stimmt das nicht? Melde dich über „Problem melden“.'
        else:
            body = f'{who} hat {rental_label(agreement)} {CANCEL_TEXT[cls]} abgesagt.' + (f' Grund: „{reason}“' if reason else '')
        notify_party(agreement, other, '❌ Ausleihe abgesagt', body)
        db.session.commit()
        return make_response({'agreement': agreement.to_dict(), 'cancel_class': cls,
                              'fee_cents_later': fee_cents(agreement, cls)}, 200)

api.add_resource(RentalCancel, '/rental/agreements/<int:id>/cancel')


def _apply_change(agreement, change):
    """Aenderung uebernehmen: Tage, Anzahl, Bestand, Frist."""
    item = agreement.cart_item
    old_qty = item.quantity or 1
    new_qty = change.new_quantity or old_qty
    agreement.rental_start_date = change.new_start or agreement.rental_start_date
    agreement.rental_end_date = change.new_end or agreement.rental_end_date
    s, e = local_day(agreement.rental_start_date), local_day(agreement.rental_end_date)
    item.quantity = new_qty
    item.rental_length = max((e - s).days + 1, 1) if s and e else item.rental_length
    diff = new_qty - old_qty
    if diff and agreement.agreement_status in ('both-accepted', 'active'):
        status = ensure_equipment_status(item.equipment_id)
        if agreement.agreement_status == 'active':
            status.rented_quantity = max(0, (status.rented_quantity or 0) + diff)
        else:
            status.reserved_quantity = max(0, (status.reserved_quantity or 0) + diff)
        status.available_quantity = max(0, (status.available_quantity or 0) - diff)
    if agreement.confirmed_at:
        # Frist neu ab dem neuen Beginn; die Stufe wird nie milder als vorher
        tier, _, _ = tier_for([agreement])
        order = ('klein', 'mittel', 'gross')
        old = agreement.cancel_tier or 'klein'
        tier = tier if order.index(tier) > order.index(old) else old
        agreement.cancel_tier = tier
        agreement.cancel_deadline_at = deadline_utc(agreement, tier)
    apply_rules(agreement)   # z. B. "ab 7 Tagen" nach einer Verlaengerung
    if agreement.agreement_status == 'active':
        from core.discounts import final_price_cents
        agreement.total_amount_cents = final_price_cents(agreement)
    agreement.updated_at = datetime.utcnow()
    agreement.revisions = (agreement.revisions or 0) + 1


def _apply_terms_change(agreement, change):
    """Angenommene Wert-/Kaution-Aenderung uebernehmen (2026-11-21). Ab der verbindlichen Bestaetigung quittieren beide (Vorschlag + Zustimmung):
    terms_accepted_at wird neu gesetzt; vorher quittiert die Mieter:in weiter mit ihrer Bestaetigung."""
    now = datetime.utcnow()
    agreement.agreed_value_cents, agreement.agreed_deposit_cents = change.new_value_cents, change.new_deposit_cents
    agreement.terms_set_at = now
    if agreement.agreement_status in ('both-accepted', 'active') or agreement.terms_accepted_at:
        agreement.terms_accepted_at = now
    agreement.updated_at = now
    agreement.revisions = (agreement.revisions or 0) + 1


def _propose_terms(agreement, side, data):
    """Wert und/oder Kaution aendern oder weglassen vorschlagen (2026-11-21; Wunsch des Gruenders: die Kaution ist ein Vorschlag von CrewKit, den
    beide Seiten gemeinsam aendern oder weglassen koennen). Gilt ab der Zusage der Verleih-Seite bis zur Rueckgabe; die andere Seite muss annehmen."""
    if agreement.agreement_status == 'in-progress' and agreement.owner_decision != 'accept':
        return make_response({"error": "Wert und Kaution legt die Verleih-Seite beim Zusagen fest – vorher gibt es nichts zu ändern"}, 409)
    terms, error = clean_terms_change(data, agreement)
    if error:
        return make_response({"error": error}, 400)
    change = RentalChange(agreement_id=agreement.id, kind='terms', proposed_by=side,
                          old_value_cents=agreement.agreed_value_cents, new_value_cents=terms[0],
                          old_deposit_cents=agreement.agreed_deposit_cents, new_deposit_cents=terms[1],
                          note=clean_text(data.get('note'))[:500] or None)
    db.session.add(change)
    other = 'owner' if side == 'user' else 'user'
    who = renter_name(agreement) if side == 'user' else owner_name(agreement)
    notify_party(agreement, other, '✏️ Kaution/Wert ändern?',
                 f'{who} schlägt für {rental_label(agreement)} vor: {_change_text(change)}. Bitte annehmen oder ablehnen. '
                 'Die Kaution war ein Vorschlag von CrewKit; ihr klärt sie direkt, CrewKit zieht nichts ein.')
    db.session.commit()
    return make_response({'change': change.to_dict(), 'applied': False, 'agreement': agreement.to_dict()}, 201)


def _change_text(change):
    if change.kind == 'terms':
        return terms_change_text(change)
    parts = []

    def d(v):
        day = local_day(v)
        return day.strftime('%d.%m.%Y') if day else '?'
    if (local_day(change.new_start) != local_day(change.old_start)) or (local_day(change.new_end) != local_day(change.old_end)):
        parts.append(f'Zeitraum {d(change.old_start)}–{d(change.old_end)} → {d(change.new_start or change.old_start)}–{d(change.new_end or change.old_end)}')
    if change.new_quantity and change.new_quantity != change.old_quantity:
        parts.append(f'Anzahl {change.old_quantity} → {change.new_quantity}')
    return ', '.join(parts) or 'keine Änderung'


class RentalChanges(Resource):
    """Aenderung vorschlagen: {start, end, quantity, note}. Vor der Zusage aendert die
    Mieterin direkt; danach muss die andere Seite ausdruecklich zustimmen."""
    @jwt_required()
    @require_active_permission()
    def post(self, id):
        agreement = RentalAgreement.query.get(id)
        if not agreement:
            return make_response({"error": "Ausleihe nicht gefunden"}, 404)
        identity = get_current_user_identity()
        side = agreement_side(identity, agreement)
        if side not in ('user', 'owner'):
            return make_response({"error": "Keine Berechtigung für diese Ausleihe"}, 403)
        if agreement.agreement_status not in ('in-progress', 'both-accepted', 'active'):
            return make_response({"error": "Diese Ausleihe lässt sich nicht mehr ändern"}, 409)
        if agreement.user_return_confirmed or agreement.owner_return_confirmed:
            return make_response({"error": "Die Rückgabe läuft schon – Änderungen gehen nicht mehr"}, 409)
        if any(c.status == 'pending' for c in agreement.changes):
            return make_response({"error": "Es gibt schon einen offenen Änderungsvorschlag – erst beantworten oder zurückziehen"}, 409)
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            data = {}
        if data.get('kind') == 'terms':   # Wert/Kaution aendern (2026-11-21): immer ein Vorschlag, die andere Seite muss zustimmen
            return _propose_terms(agreement, side, data)
        item = agreement.cart_item
        old_start, old_end, old_qty = agreement.rental_start_date, agreement.rental_end_date, item.quantity or 1
        new_start = data.get('start') or old_start
        new_end = data.get('end') or old_end
        try:
            new_qty = number(data.get('quantity') or old_qty, default=old_qty)   # ganze Zahl (1.5 wird nicht still zu 1, true ist keine Zahl)
        except BadInput:
            return make_response({"error": "Ungültige Anzahl"}, 400)
        s, e = local_day(new_start), local_day(new_end)
        if not s or not e:
            return make_response({"error": "Bitte gib gültige Daten an"}, 400)
        started = start_moment_utc(agreement) is not None and datetime.utcnow() >= start_moment_utc(agreement)
        if started and (local_day(new_start) != local_day(old_start) or new_qty != old_qty):
            return make_response({"error": "Die Ausleihe läuft schon – jetzt lässt sich nur noch das Rückgabedatum ändern"}, 400)
        if e < s:
            return make_response({"error": "Das Enddatum liegt vor dem Startdatum"}, 400)
        if (e - s).days + 1 > 365:
            return make_response({"error": "Höchstens 365 Tage"}, 400)
        if s > today_local() + timedelta(days=3 * 365):
            return make_response({"error": "Der Zeitraum liegt zu weit in der Zukunft (höchstens 3 Jahre im Voraus)"}, 400)
        if e < today_local() or (not started and s < today_local()):
            return make_response({"error": "Der Zeitraum liegt in der Vergangenheit"}, 400)
        if new_qty < 1:
            return make_response({"error": "Mindestens 1 Stück"}, 400)
        total = ensure_equipment_status(item.equipment_id).total_quantity or 1
        if new_qty > total:
            return make_response({"error": f'Davon gibt es nur {total}'}, 400)
        if is_place(item.equipment) and new_qty != 1:
            return make_response({"error": "Drehorte und Studios gibt es nur einmal"}, 400)
        if local_day(new_start) == local_day(old_start) and local_day(new_end) == local_day(old_end) and new_qty == old_qty:
            return make_response({"error": "Das ist keine Änderung"}, 400)
        problem = availability_problem(item.equipment, new_start, new_end, new_qty, exclude_id=agreement.id)
        if problem:
            return make_response({"error": problem}, 409)
        old_s, old_e = local_day(old_start), local_day(old_end)
        if side == 'user' and (s != old_s or e > old_e):
            # Regeln der Institution auch bei Aenderungen (Befund 2026-10-07: vorher liess sich eine erlaubte
            # 2-Tage-Anfrage direkt auf 40 Tage aendern). Nur Dauer + Vorlauf; Kuerzen geht immer.
            from core.org_rules import problem as org_rules_problem
            rule = org_rules_problem(identity, item.equipment, s, e,
                                     check_lead=True if s < old_s else ('max' if s > old_s else False),
                                     exclude_id=agreement.id, change=True)
            if rule:
                return make_response({"error": rule}, 400)
        change = RentalChange(agreement_id=agreement.id, proposed_by=side, old_start=old_start, old_end=old_end,
                              old_quantity=old_qty, new_start=str(s), new_end=str(e), new_quantity=new_qty,
                              note=clean_text(data.get('note'))[:500] or None)
        db.session.add(change)
        other = 'owner' if side == 'user' else 'user'
        who = renter_name(agreement) if side == 'user' else owner_name(agreement)
        direct = agreement.agreement_status == 'in-progress' and agreement.owner_decision == 'pending' and side == 'user'
        if direct:
            change.status, change.decided_at = 'applied', datetime.utcnow()
            _apply_change(agreement, change)
            notify_party(agreement, 'owner', '✏️ Anfrage geändert', f'{who} hat die Anfrage geändert: {_change_text(change)}.')
        else:
            notify_party(agreement, other, '✏️ Änderung vorgeschlagen',
                         f'{who} schlägt für {rental_label(agreement)} vor: {_change_text(change)}. Bitte annehmen oder ablehnen.')
        db.session.commit()
        return make_response({'change': change.to_dict(), 'applied': direct, 'agreement': agreement.to_dict()}, 201)

api.add_resource(RentalChanges, '/rental/agreements/<int:id>/changes')


class RentalChangeAnswer(Resource):
    """Vorschlag beantworten: {action: 'accept' | 'decline' | 'withdraw'}."""
    @jwt_required()
    def post(self, change_id):
        change = RentalChange.query.get(change_id)
        if not change or change.status != 'pending':
            return make_response({"error": "Kein offener Änderungsvorschlag"}, 404)
        agreement = change.agreement
        identity = get_current_user_identity()
        side = agreement_side(identity, agreement)
        if side not in ('user', 'owner'):
            return make_response({"error": "Keine Berechtigung für diese Ausleihe"}, 403)
        action = (request.get_json() or {}).get('action')
        if action == 'withdraw':
            if side != change.proposed_by:
                return make_response({"error": "Nur wer vorgeschlagen hat, kann zurückziehen"}, 403)
            change.status, change.decided_at = 'withdrawn', datetime.utcnow()
            db.session.commit()
            return make_response({'change': change.to_dict()}, 200)
        if action not in ('accept', 'decline'):
            return make_response({"error": "Ungültige Aktion"}, 400)
        if side == change.proposed_by:
            return make_response({"error": "Die andere Seite muss zustimmen"}, 403)
        if agreement.agreement_status not in ('in-progress', 'both-accepted', 'active'):
            return make_response({"error": "Diese Ausleihe lässt sich nicht mehr ändern"}, 409)
        who = renter_name(agreement) if side == 'user' else owner_name(agreement)
        if action == 'accept':
            if change.kind == 'terms':
                # Stand seit dem Vorschlag unveraendert? (Die Verleih-Seite kann vor der Bestaetigung noch selbst aendern.)
                if (agreement.agreed_value_cents, agreement.agreed_deposit_cents) != (change.old_value_cents, change.old_deposit_cents):
                    change.status, change.decided_at = 'withdrawn', datetime.utcnow()
                    db.session.commit()
                    return make_response({"error": "Wert und Kaution haben sich inzwischen geändert – bitte schlag die Änderung neu vor"}, 409)
                _apply_terms_change(agreement, change)
            else:
                item = agreement.cart_item
                problem = availability_problem(item.equipment, change.new_start, change.new_end,
                                               change.new_quantity or item.quantity or 1, exclude_id=agreement.id)
                if problem:
                    return make_response({"error": problem}, 409)
                _apply_change(agreement, change)
            change.status = 'accepted'
            title, text = '✅ Änderung angenommen', f'{who} hat deine Änderung für {rental_label(agreement)} angenommen: {_change_text(change)}.'
        else:
            change.status = 'declined'
            title, text = 'Änderung abgelehnt', f'{who} hat deine Änderung für {rental_label(agreement)} abgelehnt. Es bleibt wie vereinbart.'
        change.decided_at = datetime.utcnow()
        notify_party(agreement, change.proposed_by, title, text)
        db.session.commit()
        return make_response({'change': change.to_dict(), 'agreement': agreement.to_dict()}, 200)

api.add_resource(RentalChangeAnswer, '/rental/changes/<int:change_id>')


class PersonReliability(Resource):
    """Zuverlaessigkeit einer Person -- nur fuer angemeldete Mitglieder (core/reliability.py).
    Kontext-Prinzip: volle Sicht (auch Kritisches + Stellungnahmen) nur fuer die Person selbst,
    die Moderation und wer gerade eine Anfrage/Ausleihe mit ihr hat. Alle anderen: nur Positives."""
    @jwt_required()
    def get(self, kind, pid):
        if kind not in ('user', 'owner'):
            return make_response({"error": "Ungültige Art"}, 400)
        person = User.query.get(pid) if kind == 'user' else EquipmentOwner.query.get(pid)
        if not person:
            return make_response({"error": "Nicht gefunden"}, 404)
        identity = get_current_user_identity()
        target = person_keys(kind, pid)
        if identity.get('role') == 'admin':
            relation = 'admin'
        else:
            viewer = person_keys(identity.get('role'), identity.get('id'))
            relation = 'self' if set(viewer) & set(target) else 'related' if related_recently(viewer, target) else 'other'
        data = reliability(target, scope='positive' if relation == 'other' else 'full')
        data['relation'] = relation
        return make_response(data, 200)

api.add_resource(PersonReliability, '/reliability/<string:kind>/<int:pid>')


class PersonTrustCard(Resource):
    """Vertrauens-Karte einer Person fuer Verleihende, die eine Anfrage pruefen (2026-11-07, Paket 2): Ausweis geprueft,
    dabei seit, abgeschlossene Ausleihen, gemeinsame Projekte, woher man sich kennt. Kontext-Prinzip wie /reliability:
    Zahlen und Beziehung nur fuer die Person selbst, die Moderation und wer gerade eine Anfrage/Ausleihe mit ihr hat;
    alle anderen sehen nur das oeffentliche Abzeichen und „dabei seit“."""
    @jwt_required()
    def get(self, kind, pid):
        if kind not in ('user', 'owner'):
            return make_response({"error": "Ungültige Art"}, 400)
        person = User.query.get(pid) if kind == 'user' else EquipmentOwner.query.get(pid)
        from core.sessions import is_reachable
        if not person or not is_reachable(person):
            return make_response({"error": "Nicht gefunden"}, 404)
        identity = get_current_user_identity()
        target = person_keys(kind, pid)
        viewer = set() if identity.get('role') == 'admin' else person_keys(identity.get('role'), identity.get('id'))
        if identity.get('role') == 'admin':
            relation = 'admin'
        else:
            relation = 'self' if viewer & target else 'related' if related_recently(viewer, target) else 'other'
        from core.badges import member_since
        from core.collaborators import rental_stats, shared_projects
        from core.request_gate import known_reasons
        from core.verification import badge
        since = member_since(target)
        data = {'relation': relation, 'verified': bool(badge(kind, pid).get('verified')),
                'member_since': utc_iso(since) if since else None}
        if relation != 'other':
            data['completed'] = rental_stats(target)['completed']
        if relation == 'related':
            data['shared_projects'] = len(shared_projects(viewer, target))
            data['known_reasons'] = list(known_reasons(viewer, target))
            from core.trust_level import level_for_keys   # Stufe der Person (Paket 3, B8)
            level = level_for_keys(target)
            data['level'] = {'name': level['name'], 'stage': level['stage']}
        return make_response(data, 200)

api.add_resource(PersonTrustCard, '/trust-card/<string:kind>/<int:pid>')


class RentalReliabilityNote(Resource):
    """Negativer Zuverlaessigkeits-Eintrag einer Ausleihe (2026-10-06, Kontext-Prinzip):
      statement  -- die betroffene Person schreibt eine Stellungnahme (sehen alle mit voller Sicht)
      objection  -- die betroffene Person widerspricht -> Meldung an die Moderation
      waive      -- die GEGENSEITE (oder Admin) wertet den Eintrag nicht (hoehere Gewalt)
      unwaive    -- nur Admin: "nicht werten" zuruecknehmen"""
    @jwt_required()
    def post(self, id):
        agreement = RentalAgreement.query.get(id)
        if not agreement:
            return make_response({"error": "Ausleihe nicht gefunden"}, 404)
        identity = get_current_user_identity()
        is_admin = identity.get('role') == 'admin'
        data = request.get_json() or {}
        action = data.get('action')
        text = clean_text(data.get('text'))
        charged = charged_sides(agreement)
        side = agreement_side(identity, agreement)
        if not is_admin and side not in ('user', 'owner'):
            return make_response({"error": "Keine Berechtigung für diese Ausleihe"}, 403)
        notes = notes_of(agreement)
        now = datetime.utcnow()

        if action in ('statement', 'objection'):
            if side not in charged:
                return make_response({"error": "Für dich gibt es bei dieser Ausleihe keinen negativen Eintrag"}, 400)
            if not 10 <= len(text) <= 500:
                return make_response({"error": "Bitte schreib 10 bis 500 Zeichen"}, 400)
            entry = notes.setdefault(side, {})
            if action == 'statement':
                entry['statement'] = text
            else:
                if entry.get('objected_at'):
                    return make_response({"error": "Du hast schon widersprochen. Die Moderation prüft das."}, 409)
                entry['objected_at'] = utc_iso(now)
                objection = Report(
                    reporter_id=identity.get('id'), reporter_type=identity.get('role'), report_type='rental',
                    reported_agreement_id=agreement.id, category='zuverlaessigkeit_widerspruch',
                    description=f'Widerspruch gegen Zuverlässigkeits-Eintrag ({", ".join(charged[side])}): {text}')
                db.session.add(objection)
                db.session.flush()
                from core.cases import announce   # vorher erfuhr die Moderation nur ueber den Zaehler davon
                announce('report', objection.id, '⚖️ Widerspruch Zuverlässigkeit', f'{rental_label(agreement)}: {text[:150]}')
            other = 'owner' if side == 'user' else 'user'
            if action == 'statement':
                notify_party(agreement, other, '💬 Stellungnahme',
                             f'Zur Ausleihe {rental_label(agreement)} gibt es eine Stellungnahme: „{text[:120]}“', email=False)
        elif action in ('waive', 'unwaive'):
            target = data.get('side') if is_admin else ('owner' if side == 'user' else 'user')
            if target not in charged:
                return make_response({"error": "Die andere Seite hat bei dieser Ausleihe keinen negativen Eintrag"}, 400)
            if action == 'unwaive' and not is_admin:
                return make_response({"error": "Nur die Moderation kann das zurücknehmen"}, 403)
            entry = notes.setdefault(target, {})
            if action == 'waive':
                entry['waived_at'], entry['waived_by'] = utc_iso(now), ('admin' if is_admin else side)
                if text:
                    entry['waived_reason'] = text[:300]
                notify_party(agreement, target, '🤝 Wird nicht gewertet',
                             f'Der Eintrag zur Ausleihe {rental_label(agreement)} zählt nicht für deine Zuverlässigkeit.', email=False)
            else:
                entry.pop('waived_at', None)
                entry.pop('waived_by', None)
        else:
            return make_response({"error": "Unbekannte Aktion"}, 400)
        agreement.reliability_notes = json.dumps(notes, ensure_ascii=False)
        if is_admin and side not in ('user', 'owner') and action in ('waive', 'unwaive'):
            from core.restrictions import log_admin_action
            log_admin_action(identity.get('id'), f'reliability_{action}', 'agreement', agreement.id, {'side': data.get('side'), 'reason': text[:300]})
        db.session.commit()
        return make_response({'reliability_notes': notes, 'charged': charged}, 200)

api.add_resource(RentalReliabilityNote, '/rental/agreements/<int:id>/reliability')



class RentalHandover(Resource):
    """Uebergabe bestaetigen (2026-10-06): Schritt "Uebergeben" im Stand der Ausleihe.
    Eine Seite reicht (wer das Geraet hat bzw. gegeben hat). Spaeter: Versand -- dann setzt
    die Zustellung (Sendungsverfolgung) diesen Schritt."""
    @jwt_required()
    def post(self, id):
        agreement = RentalAgreement.query.get(id)
        if not agreement:
            return make_response({"error": "Ausleihe nicht gefunden"}, 404)
        side = agreement_side(get_current_user_identity(), agreement)
        if side not in ('user', 'owner'):
            return make_response({"error": "Keine Berechtigung für diese Ausleihe"}, 403)
        if agreement.agreement_status != 'active':
            return make_response({"error": "Die Übergabe geht erst bei einer bestätigten Ausleihe"}, 409)
        if agreement.handed_over_at:
            return make_response({"error": "Ist schon als übergeben vermerkt"}, 409)
        # Uebergabe-Code (Paket 3, B6, 2026-11-07): die Verleih-Seite gibt den Code der Mieter:in ein = die richtige Person ist da.
        # Freiwillig (Handy leer, kein Netz): ohne Code geht es weiter, `handover_verified` bleibt dann leer.
        from core import handover
        body = request.get_json(silent=True)
        given = body.get('code') if isinstance(body, dict) else None
        verified = None
        if side == 'owner' and given not in (None, ''):
            if handover.tries_left(agreement) <= 0:
                return make_response({"error": "Zu viele falsche Codes. Bestätigt die Übergabe ohne Code.", "tries_left": 0}, 429)
            if not handover.code_matches(agreement, given):
                agreement.handover_code_tries = (agreement.handover_code_tries or 0) + 1
                db.session.commit()
                return make_response({"error": "Der Code stimmt nicht.", "tries_left": handover.tries_left(agreement)}, 400)
            verified = True
        agreement.handed_over_at, agreement.handed_over_by = datetime.utcnow(), side
        agreement.handover_verified = verified
        from core.responsibility import snapshot as freeze_responsibility
        freeze_responsibility(agreement)   # Verantwortungs-Anteile der Crew einfrieren
        other = 'owner' if side == 'user' else 'user'
        who = renter_name(agreement) if side == 'user' else owner_name(agreement)
        notify_party(agreement, other, '📦 Übergabe bestätigt',
                     f'{who} hat die Übergabe von {rental_label(agreement)} {"mit Code " if verified else ""}bestätigt. Viel Erfolg beim Dreh!', email=False)
        db.session.commit()
        return make_response(agreement.to_dict(), 200)

api.add_resource(RentalHandover, '/rental/agreements/<int:id>/handover')


class RentalHandoverCode(Resource):
    """Uebergabe-Code der Mieter:in (Paket 3, B6, core/handover.py): nur sie sieht ihn, solange noch nichts uebergeben ist."""
    @jwt_required()
    def get(self, id):
        from core import handover
        agreement = RentalAgreement.query.get(id)
        if not agreement:
            return make_response({"error": "Ausleihe nicht gefunden"}, 404)
        if agreement_side(get_current_user_identity(), agreement) != 'user':
            return make_response({"error": "Den Code sieht nur die Mieter:in"}, 403)
        if agreement.agreement_status != 'active':
            return make_response({"error": "Den Code gibt es erst bei einer bestätigten Ausleihe"}, 409)
        if agreement.handed_over_at:
            return make_response({"error": "Die Übergabe ist schon bestätigt"}, 409)
        response = make_response({"code": handover.code_for(agreement), "digits": handover.DIGITS, "qr": handover.qr_rows(agreement)}, 200)
        response.headers['Cache-Control'] = 'no-store'
        return response

api.add_resource(RentalHandoverCode, '/rental/agreements/<int:id>/handover-code')


class RentalOverdue(Resource):
    """Rueckgabe als ueberfaellig melden (Paket 3, B7, core/return_overdue.py): nur die Verleih-Seite, nur nach dem letzten Ausleihtag."""
    @jwt_required()
    def post(self, id):
        from core.return_overdue import report_overdue
        agreement = RentalAgreement.query.get(id)
        if not agreement:
            return make_response({"error": "Ausleihe nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if agreement_side(identity, agreement) != 'owner':
            return make_response({"error": "Nur die Verleih-Seite kann die Rückgabe als überfällig melden"}, 403)
        ok, error = report_overdue(agreement, person_keys(identity.get('role'), identity.get('id')))
        if not ok:
            db.session.rollback()
            return make_response({"error": error}, 409)
        db.session.commit()
        return make_response(agreement.to_dict(), 200)

api.add_resource(RentalOverdue, '/rental/agreements/<int:id>/overdue')


class RentalMessages(Resource):
    """Der Chat der beiden Personen -- AUSSCHNITT dieser Ausleihe (2026-10-06): Nachrichten von
    der Anfrage bis zum Abschluss (plus alle, die per Link-Karte auf diese Ausleihe zeigen).
    Alles bleibt auch im normalen Chat. Schreiben hier = Schreiben in den Chat (mit Link-Karte).
    Die alten Ausleih-Kommentare (AgreementComment) werden weiter angezeigt."""

    @staticmethod
    def _window(agreement):
        from datetime import timedelta
        start = (agreement.created_at or datetime.utcnow()) - timedelta(minutes=2)
        end = agreement.completed_at or agreement.cancelled_at
        if end is None and agreement.agreement_status in DECLINED_STATUSES:
            end = agreement.updated_at
        return start, end

    @jwt_required()
    def get(self, id):
        import json as _json
        from core.moderation import moderation_state
        from core.thread_access import _norm, identity_keys, pair_thread
        agreement = RentalAgreement.query.get(id)
        if not agreement:
            return make_response({"error": "Ausleihe nicht gefunden"}, 404)
        identity = get_current_user_identity()
        side = agreement_side(identity, agreement)
        if side not in ('user', 'owner'):
            return make_response({"error": "Keine Berechtigung für diese Ausleihe"}, 403)
        thread, _, _ = pair_thread(person_keys('user', agreement.user_id), person_keys('owner', agreement.owner_id))
        start, end = self._window(agreement)
        mine = {_norm(k) for k in identity_keys(identity, include_orgs=True)}
        messages = []
        if thread is not None:
            for m in sorted(thread.messages, key=lambda m: m.created_at or datetime.min):
                try:
                    links = _json.loads(m.links or '[]')
                except ValueError:
                    links = []
                linked_here = any(l.get('kind') == 'agreement' and l.get('id') == agreement.id for l in links)
                in_window = m.created_at and m.created_at >= start and (end is None or m.created_at <= end)
                if not (in_window or linked_here):
                    continue
                state = moderation_state(m)
                messages.append({'id': m.id, 'content': None if state else m.content, 'moderation': state,
                                 'created_at': utc_iso(m.created_at), 'links': links,
                                 'mine': _norm((m.user_type, m.sender_id)) in mine})
        comments = [{'id': c.id, 'content': c.comment, 'created_at': utc_iso(c.created_at),
                     'mine': c.origin == side} for c in (agreement.comment or [])]
        return make_response({'thread_id': thread.id if thread else None, 'messages': messages,
                              'legacy_comments': comments, 'window_end': utc_iso(end)}, 200)

    @jwt_required()
    @require_active_permission()
    def post(self, id):
        from core.rental_flow import NOT_DELIVERABLE, is_blocked, open_thread
        agreement = RentalAgreement.query.get(id)
        if not agreement:
            return make_response({"error": "Ausleihe nicht gefunden"}, 404)
        identity = get_current_user_identity()
        side = agreement_side(identity, agreement)
        if side not in ('user', 'owner'):
            return make_response({"error": "Keine Berechtigung für diese Ausleihe"}, 403)
        content = clean_text((request.get_json() or {}).get('content'))
        if not content:
            return make_response({"error": "Bitte schreibe eine Nachricht"}, 400)
        if len(content) > 5000:
            return make_response({"error": "Nachricht ist zu lang (max. 5000 Zeichen)"}, 400)
        renter, owner = ('user', agreement.user_id), ('owner', agreement.owner_id)
        if is_blocked(person_keys(*renter), person_keys(*owner)):
            return make_response({"error": NOT_DELIVERABLE}, 403)
        sender, recipient = (renter, owner) if side == 'user' else (owner, renter)
        eq = agreement.cart_item.equipment if agreement.cart_item else None
        thread = open_thread(None, 'equipment', sender, recipient, content,
                             links=[{'kind': 'agreement', 'id': agreement.id, 'label': f'Ausleihe: {eq.name}' if eq else 'Ausleihe'}])
        other = 'owner' if side == 'user' else 'user'
        writer = renter_name(agreement) if side == 'user' else owner_name(agreement)
        notify_party(agreement, other, '💬 Neue Nachricht zur Ausleihe',
                     f'{writer} hat zu {rental_label(agreement)} geschrieben.', email=False)
        db.session.commit()
        return make_response({'thread_id': thread.id}, 201)

api.add_resource(RentalMessages, '/rental/agreements/<int:id>/messages')
