"""Anzeigen (Equipment, Studios, Drehorte): Liste, Detail, Passende Gesuche, Preise, Hervorheben, Bilder, Verfuegbarkeit, Sperrzeiten, CSV-Massen-Upload, Meine Anzeigen, Verlaengern/Reaktivieren, an die Community uebergeben, Drehort-Bewertungen. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
import json
from core.damages import open_counts as open_damage_counts
from core.collaborators import person_keys
from config import api, app, db, limiter
from core.identity import can_manage_equipment, get_current_user_identity, get_optional_viewer, resolve_my_owner_id
from core.privacy import redact_nested_owners
from core.ratings import compute_owner_response_stats
from core.place_details import is_place_type, owner_public_map, public_view as place_public_view, validate as validate_place
from core.rental_flow import ensure_equipment_status
from core.rentals import calculate_equipment_value, get_current_equipment_status
from core.restrictions import require_active_permission
from core.uploads import MAX_EQUIPMENT_IMAGES, OWN_IMAGE_ERROR, is_own_image_url
from datetime import datetime, timedelta
from flask import jsonify, make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource
from sqlalchemy.orm import selectinload
from models import (
    AppScore,
    CartItem,
    Equipment,
    EquipmentBlockedDate,
    EquipmentImage,
    EquipmentOwner,
    EquipmentPrice,
    EquipmentStateHistory,
    EquipmentStatus,
    LocationReview,
    RentalAgreement,
    User,
)
from core.timefmt import utc_iso
from werkzeug.exceptions import HTTPException
from core.inputs import clean_text, parse_day, record_id
# --- Ende Importe ---


def _may_manage(identity, equipment):
    """Verwalten fuer Verlaengern/Reaktivieren/Unveroeffentlichen: wer can_manage_equipment hat ODER das Anbieter-Konto
    selbst ist (auch wenn die Institution gerade gesperrt ist -- dann kommt die ehrliche Meldung statt "nicht gefunden")."""
    return can_manage_equipment(identity, equipment) or (
        equipment.owner_id is not None and equipment.owner_id == resolve_my_owner_id(identity))


def listing_visible(equipment, viewer=None):
    """Darf diese Person die Anzeige (und alles daran: Verfuegbarkeit, Sperrtage, Wartungsheft, Berichte) sehen?
    Wie die Detailseite: aktiv (oder selbst verwaltet) und keine interne Institutions-Anzeige fuer Nicht-Mitglieder.
    viewer None = aus dem Login lesen. Vorher lieferten die Neben-Endpunkte auch interne/unveroeffentlichte Anzeigen (F57)."""
    if equipment is None:
        return False
    if viewer is None:
        viewer_id, viewer_role = get_optional_viewer()
        viewer = {'id': viewer_id, 'role': viewer_role} if viewer_id else {}
    from core.orgs import can_see_equipment
    if not equipment.is_active and not (viewer and can_manage_equipment(viewer, equipment)):
        return False
    return can_see_equipment(viewer or None, equipment) or viewer.get('role') == 'admin'

class Equipments(Resource):
    decorators = [limiter.limit("60 per minute")]  # Anti-Scraping der Listings

    #get ALL equipment -- DONE
    def get(self):
        page = request.args.get('page', 1, type=int)
        # 300 statt 100: bei ungefiltertem Fetch+Frontend-Filter (PeopleList.jsx/
        # ProductCollection.jsx) verschwanden Eintraege jenseits Seite 1 sonst lautlos
        # aus der Suche. Deckt die Closed-Beta-Grenze (250 User) mit Puffer ab.
        per_page = min(request.args.get('per_page', 50, type=int), 300)
        offset = (page - 1) * per_page

        # Nachlade-Abfragen je Anzeige vermeiden (F141, 29.10.): Preise, Status, Anbieter + dessen Faehigkeiten/Punkte gleich gesammelt laden
        # (je Beziehung 1 Abfrage statt 1 je Anzeige: 119 -> wenige Dutzend). Die Antwort bleibt Byte fuer Byte gleich.
        query = Equipment.query.filter_by(is_active=True).options(
            selectinload(Equipment.equipment_price), selectinload(Equipment.status),
            selectinload(Equipment.owner).options(
                selectinload(EquipmentOwner.owner_skills), selectinload(EquipmentOwner.app_score).selectinload(AppScore.score_history),
                selectinload(EquipmentOwner.rankings), selectinload(EquipmentOwner.feedback_submissions)))
        intent = request.args.get('intent')  # 'offer' | 'request' -- ohne Parameter: beides
        if intent in ('offer', 'request'):
            query = query.filter_by(intent=intent)
        # Interne Institutions-Anzeigen schon in der Abfrage ausblenden (F133, 30.10.2026): vorher erst NACH der Seite -- eine Seite
        # konnte dadurch weniger als per_page liefern und die Gesamtzahl stimmte nicht. Dieselbe Regel wie der Filter weiter unten.
        from core.orgs import visible_org_ids
        _viewer_id, _viewer_role = get_optional_viewer()
        _mine = visible_org_ids({'role': _viewer_role, 'id': _viewer_id}) if _viewer_id else set()
        if _viewer_role != 'admin':
            query = query.filter(db.or_(Equipment.org_visibility.is_(None), Equipment.org_visibility != 'internal',
                                        Equipment.org_id.in_(_mine) if _mine else db.false()))
        total_visible = query.order_by(None).count()

        # 2026-10-05: 'cart_item' + 'orders' entfernt -- zeigten jedem Besucher fremde
        # Korb-Positionen (Anzahl, Tage, Preis, Uhrzeit) und Bestellungen.
        equipment = [equipment.to_dict(
            only=('id', 'model', 'name', 'make', 'type', 'sub_type', 'listing_type', 'availability_type',
                  'address', 'country', 'postal_code', 'state', 'address_line_2', 'city',
                  'availability', 'delivery', 'owner', 'equipment_price', 'equipment_image',
                  'intent', 'place_details',
                  'is_active', 'is_community_owned', 'listed_at', 'renewed_at', 'deactivated_at', 'bumped_at',
                  'condition_grade', 'estimated_value', 'value_tier', 'value_status', 'instant_booking',
                  'who_may_request', 'org_id', 'org_visibility')
        ) for equipment in query.order_by(db.func.coalesce(Equipment.bumped_at, Equipment.listed_at).desc(), Equipment.id.desc())
            .limit(per_page).offset(offset).all()]   # neueste/hochgeschobene zuerst (F58; Verlaengern schiebt nicht, listing_promo)

        # Interne Institutions-Anzeigen nur fuer Mitglieder (core/orgs.py, 2026-10-06); seit 30.10. schon in der Abfrage (oben), hier
        # bleibt die gleiche Regel als zweite Sicherung
        equipment = [e for e in equipment if e.get('org_visibility') != 'internal' or e.get('org_id') in _mine
                     or _viewer_role == 'admin']

        # 2026-09-21: equipment['owner'] enthielt email/phone/address ungeschuetzt --
        # /equipment ist die meistgesehene Seite der App, siehe redact_nested_owners().
        viewer_id, viewer_role = get_optional_viewer()
        equipment = redact_nested_owners(equipment, viewer_id=viewer_id, viewer_role=viewer_role)
        viewer = {'id': viewer_id, 'role': viewer_role}
        by_id = {e.id: e for e in Equipment.query.filter(Equipment.id.in_([item['id'] for item in equipment])).all()} if equipment else {}
        owner_public = owner_public_map([e.owner_id for e in by_id.values()])
        equipment = [place_public_view(item, viewer_id is not None and by_id.get(item['id']) is not None
                                       and can_manage_equipment(viewer, by_id[item['id']]),
                                       owner_public.get(by_id[item['id']].owner_id) if item['id'] in by_id else False)
                     for item in equipment]
        # Bekannte Schaeden (2026-10-06, core/damages.py): Zahl offener Eintraege fuer die Karten
        counts = open_damage_counts([item['id'] for item in equipment])
        for item in equipment:
            item['known_damages'] = counts.get(item['id'], 0)
        # Bild-Karussell auf den Karten (2026-10-19, Vorbild Airbnb): bis zu 4 weitere Bilder je Anzeige, eine Abfrage
        gallery = {}
        if equipment:
            for img in (EquipmentImage.query.filter(EquipmentImage.equipment_id.in_([item['id'] for item in equipment]))
                        .order_by(EquipmentImage.id).all()):
                gallery.setdefault(img.equipment_id, []).append(img.imageURL)
        for item in equipment:
            extra = [u for u in dict.fromkeys(gallery.get(item['id'], [])) if u and u != item.get('equipment_image')]
            item['gallery'] = extra[:4]
        # 7-Tage-Ampel gleich mitliefern (2026-10-27, B12): vorher ein eigener Abruf je Karte
        week = week_availability([by_id.get(item['id']) for item in equipment if item.get('intent') != 'request'])
        for item in equipment:
            if item['id'] in week:
                item['availability_7d'] = week_summary(week[item['id']])
        # Kartenansicht (2026-10-20, core/geo.py): genauer Pin nur, wo die Adresse ohnehin oeffentlich ist (map_mode 'pin'),
        # sonst der Mittelpunkt der PLZ als Bereich -- PLZ und Ort sehen auch Gaeste.
        from core.geo import centroids
        geo = centroids([item.get('postal_code') for item in equipment])
        for item in equipment:
            row = by_id.get(item['id'])
            if item.get('map_mode') == 'pin' and row is not None and row.latitude is not None and row.longitude is not None:
                item['map_lat'], item['map_lon'], item['map_precise'] = row.latitude, row.longitude, True
            elif item.get('postal_code') in geo:
                item['map_lat'], item['map_lon'] = geo[item['postal_code']]
                item['map_precise'] = False

        response = make_response(equipment, 200)
        # F133 (30.10.2026): Gesamtzahl der fuer diese Person sichtbaren aktiven Anzeigen (vor den Seiten). Die Oberflaeche holt damit
        # weitere Seiten nach, statt Anzeigen ab der 301. lautlos zu verlieren (Standard: ein Abruf mit per_page=300).
        response.headers['X-Total-Count'] = str(total_visible)

        return response

    #POST EQUIPMENT, DONE
    #NEED TO UPDATE FOR VALIDATIONS
    @jwt_required()
    @require_active_permission()
    def post(self):
        data = request.get_json()
        identity = get_current_user_identity()
        is_own_owner_account = identity.get('role') == 'owner' and identity.get('id') == data.get('owner_id')
        # User-Rolle darf zusaetzlich unter ihrem eigenen Shadow-Owner-Account listen
        # (siehe UserBecomeOwner) -- Shadow-Owner hat eine ANDERE id als der User, daher
        # ueber die (bei Erstellung kopierte) E-Mail verknuepft statt ueber die id.
        is_own_shadow_owner = False
        if identity.get('role') == 'user':
            requesting_user = User.query.get(identity.get('id'))
            owner_nr = record_id(data.get('owner_id'))   # Liste/Objekt als Nummer: kein Datenbank-Fehler mehr (strikte Sonde 6.11.2026)
            target_owner = EquipmentOwner.query.get(owner_nr) if owner_nr else None
            is_own_shadow_owner = bool(requesting_user and target_owner and requesting_user.email == target_owner.email)
        if not is_own_owner_account and not is_own_shadow_owner and not data.get('org_id'):
            return make_response({"error": "Du kannst Equipment nur unter deinem eigenen Account anlegen"}, 403)
        # Institution (core/orgs.py): Manager:innen stellen unter dem Institutions-Konto ein
        org = None
        if data.get('org_id'):
            from core.orgs import is_manager, limits_ok
            from models import Organization
            org_nr = record_id(data.get('org_id'))
            org = Organization.query.get(org_nr) if org_nr else None
            if not org or not is_manager(org, identity):
                return make_response({"error": "Nur Manager:innen der Institution können dort einstellen"}, 403)
            ok, limit_error = limits_ok(org, 'items')
            if not ok:
                return make_response({"error": limit_error}, 403)
            data['owner_id'] = org.owner_account_id
                # Minderjaehrige: nur Gesuche, keine Verleih-Anzeigen (core/age.py, 2026-10-06)
        from core.age import listing_problem, user_of
        minor_problem = listing_problem(user_of(identity), data.get('intent', 'offer'))
        if minor_problem:
            return make_response({"error": minor_problem}, 403)
        if not is_own_image_url(data.get('equipment_image')):   # nur eigene Uploads (core/uploads.py)
            return make_response({"error": OWN_IMAGE_ERROR}, 400)
        # Alle Felder VOR dem Speichern pruefen (F56): vorher Absturz bei fehlendem Pflichtfeld und halbe Anzeige bei
        # falscher Anzahl (gespeichert wurde vor der Pruefung)
        from core.listing_fields import clean_listing, clean_quantities
        fields, field_error = clean_listing(data, create=True)
        if field_error:
            return make_response({"error": field_error}, 400)
        total_quantity, available_quantity, quantity_error = clean_quantities(data, create=True)
        if quantity_error:
            return make_response({"error": quantity_error}, 400)
        # Doppelklick auf "Anzeige veroeffentlichen" (2026-11-04): gleicher Name, gleiche Anbieter:in in den letzten 5 s -> nicht noch einmal anlegen (5 s: ein
        # zweites, bewusst gleiches Stueck dauert von Hand laenger; ein Doppelklick liegt unter 1 s)
        # (core/booking_lock.py serialisiert gleichzeitige Anfragen, die zweite sieht die erste)
        from datetime import timedelta as _td
        just_now = Equipment.query.filter(Equipment.owner_id == data.get('owner_id'), Equipment.name == fields.get('name'),
                                          Equipment.listed_at >= datetime.utcnow() - _td(seconds=5)).first()
        if just_now:
            return make_response({"error": "Diese Anzeige hast du gerade erst angelegt.", "equipment_id": just_now.id}, 409)
        try:
            description = fields.get('description') or None
            address_line_2 = fields.get('address_line_2') or None
            purchase_price = fields.get('purchase_price')
            purchase_year = fields.get('purchase_year')
            condition_grade = fields.get('condition_grade') or 'B'
            listing_type = fields['listing_type']
            intent = data.get('intent', 'offer') if data.get('intent') in ('offer', 'request') else 'offer'

            place_details, place_error = (validate_place(listing_type, data.get('place_details'))
                                          if is_place_type(listing_type) else ({}, None))
            if place_error:
                return make_response({"error": place_error}, 400)
            if is_place_type(listing_type):
                # Drehorte/Studios: kein Hersteller/Modell, kein Kaufpreis/Zustand, genau 1
                fields['make'], fields['model'] = '', ''
                purchase_price = purchase_year = None
                total_quantity = available_quantity = 1
                fields['delivery'] = 'False'
            if intent == 'request' or is_place_type(listing_type):
                # Gesuch ("ich suche X") ist kein eigener Bestand -- es gibt nichts,
                # dessen Versicherungswert geprueft werden muesste. Ohne diesen Fall
                # landet jedes Gesuch (mangels purchase_price/-year) automatisch als
                # 'needs_review' in der Admin-Wert-Review-Warteschlange.
                est_value, tier, mode, status = None, None, 'standard', 'auto_approved'
            else:
                est_value, tier, mode, status = calculate_equipment_value(
                    purchase_price, purchase_year, condition_grade, data.get('type', '')
                )

        #need a way to input, owner_id and owner maybe a 2 step process?
            new_equipment = Equipment(
                name = fields['name'],
                type = fields['type'],
                # Hersteller/Modell/Bild/Adresse optional (Gesuch: oft unbekannt, noch kein Foto)
                make = fields.get('make', ''),
                model = fields.get('model', ''),
                equipment_image = data.get('equipment_image') or '',
                description = description,
                country = fields.get('country') or 'Deutschland',
                state = fields.get('state', ''),
                city = fields['city'],
                address = fields.get('address', ''),
                address_line_2 = address_line_2,
                postal_code = fields['postal_code'],
                availability = fields.get('availability', 'yes'),
                availability_type = fields.get('availability_type', 'freely_rentable'),
                who_may_request = fields.get('who_may_request', 'all'),
                serial_number = fields.get('serial_number') or None,
                delivery = fields.get('delivery') or 'False',
                owner_id= data['owner_id'],
                listing_type = listing_type,
                purchase_price = purchase_price,
                purchase_year = purchase_year,
                condition_grade = condition_grade,
                estimated_value = est_value,
                value_tier = tier,
                value_mode = mode,
                value_status = status,
                intent = intent,
                place_details = json.dumps(place_details) if place_details else None,
                # 2026-10-06: fehlte -- die Unterkategorie (z. B. "Grafitti-Wand") ging beim Einstellen verloren
                sub_type = fields.get('sub_type') or None,
                instant_booking = bool(data.get('instant_booking', False)),
                listed_at = datetime.utcnow(),   # fehlte (F60): ohne Datum lief keine Anzeige je ab, keine Erinnerung
            )
            from routes.listing_extras import clean_kit
            kit, kit_error = clean_kit(data.get('kit_contents'))
            if kit_error:
                return make_response({"error": kit_error}, 400)
            new_equipment.kit_contents = json.dumps(kit, ensure_ascii=False) if kit else None
            if org:
                new_equipment.org_id = org.id
                new_equipment.org_visibility = 'public' if data.get('org_visibility') == 'public' else 'internal'

            db.session.add(new_equipment)
            db.session.flush()   # Nummer fuer Bestand/Verlauf; gespeichert wird alles zusammen unten
            state_total = total_quantity

            new_equipment_status = EquipmentStatus(
                equipment_id = new_equipment.id,
                total_quantity = state_total,
                available_quantity = available_quantity,
                reserved_quantity = 0,
                rented_quantity = 0,
                maintenance_quantity = 0,
                transit_quantity = 0
            )
            
            new_state_history = EquipmentStateHistory(
                equipment_id = new_equipment.id,
                total_quantity = state_total,
                available_quantity = available_quantity,
                reserved_quantity = 0,
                rented_quantity = 0,
                maintenance_quantity = 0,
                transit_quantity = 0,
                damaged_quantity = 0,
                previous_state = 'non-existing',
                new_state = 'available',
                changed_at = datetime.utcnow(),
            )

            db.session.add(new_equipment_status)
            db.session.add(new_state_history)
            db.session.commit()

            # response = make_response(new_equipment.to_dict(), 201)
            # Since i am also returning state_history, my data object in the front end for ProductForm I needed to make an equipment const. Basically doing const equipment = data.equipment
            response_data = {
                "equipment": new_equipment.to_dict(),
                "state_history": new_state_history.to_dict()  # Assuming to_dict() method is defined for state history
            }

            # Gespeicherte Suchen anderer Mitglieder (core/saved_searches.py, 2026-10-06)
            try:
                from core.saved_searches import on_new_listing
                on_new_listing(new_equipment, person_keys(identity.get('role'), identity.get('id')))
            except Exception as exc:  # noqa: BLE001
                db.session.rollback()
                print(f'Gespeicherte Suchen (Anzeige): {exc}')

            response = make_response(response_data, 201)
            return response
        
            #if data['availability] == 'yes'
            #availability = True
        
        except ValueError:
            db.session.rollback()
            return make_response({"error": "Bitte prüfe deine Angaben"}, 400)

api.add_resource(Equipments, '/equipment')


class EquipmentBusy(Resource):
    """Datums-Suche in Entdecken (2026-10-19, Vorbild Airbnb): welche Anzeigen sind im Zeitraum NICHT frei?
    Gibt nur IDs zurueck -- dieselbe Info zeigt der Verfuegbarkeits-Kalender jeder Anzeige ohnehin oeffentlich."""
    decorators = [limiter.limit("60 per minute")]

    def get(self):
        from datetime import date as _date
        from core.rental_flow import busy_equipment_ids, today_local
        try:
            start = _date.fromisoformat(request.args.get('from', ''))
            end = _date.fromisoformat(request.args.get('to', '') or request.args.get('from', ''))
        except ValueError:
            return make_response({"error": "Bitte Datum als JJJJ-MM-TT angeben"}, 400)
        if end < start:
            return make_response({"error": "Das Ende liegt vor dem Beginn"}, 400)
        if start < today_local():
            return make_response({"error": "Der Zeitraum liegt in der Vergangenheit"}, 400)
        if (end - start).days > 90:
            return make_response({"error": "Höchstens 90 Tage auf einmal"}, 400)
        return make_response({"busy": sorted(busy_equipment_ids(start, end))}, 200)


api.add_resource(EquipmentBusy, '/equipment/busy')


class PostalCentroid(Resource):
    """Mittelpunkt einer PLZ fuer die Umkreis-Suche in Entdecken (2026-10-21, F58). Vorher filterte "Standort (PLZ)" nach
    dem ganzen Bundesland. Oeffentlich wie die PLZ selbst; nur PLZ rein, nur Koordinaten (3 Nachkommastellen) raus."""
    decorators = [limiter.limit("20 per minute")]

    def get(self, plz):
        from core.geo import centroid_for
        hit = centroid_for(plz)
        if not hit:
            return make_response({"error": "Diese PLZ kennen wir nicht"}, 404)
        return make_response({"postal_code": plz, "lat": hit[0], "lon": hit[1]}, 200)


api.add_resource(PostalCentroid, '/geo/plz/<string:plz>')


class EquipmentRelated(Resource):
    """"Passt dazu" (core/related.py, 2026-10-20). Oeffentlich wie die Detailseite; interne Institutions-Anzeigen nie."""
    decorators = [limiter.limit("60 per minute")]

    def get(self, id):
        from core.related import related_for
        eq = Equipment.query.get(id)
        if not eq or not eq.is_active or eq.org_visibility == 'internal':
            return make_response([], 200)
        return make_response(related_for(eq), 200)


api.add_resource(EquipmentRelated, '/equipment/<int:id>/related')

class EquipmentByID(Resource):

    #Get a single piece of equipment -- done
    def get(self, id):
        equipment = Equipment.query.filter(Equipment.id == id).first()
        #need a way to input, owner_id and owner maybe a 2 step process?
        #may be able to do rules to remove agreements, likely not needed information, or is it?
        if equipment:
            # 2026-09-21: gleiches Leck wie bei GET /equipment (Liste) -- siehe
            # redact_nested_owners(). Hier zusaetzlich ueberbreit (equipment.to_dict()
            # ohne only=/rules= liefert praktisch alle Relationships), das Kontaktdaten-
            # Leck ist aber die dringendste Teilmenge davon.
            viewer_id, viewer_role = get_optional_viewer()

            # Aufruf-Zaehler (Nutzerfeedback 2026-09-29: Einblick in die eigene Anzeige) --
            # eigene Aufrufe des/der Besitzer:in zaehlen bewusst nicht mit (sonst wuerde
            # jedes eigene Ansehen/Bearbeiten die Zahl kuenstlich hochtreiben).
            is_own_view = can_manage_equipment({'id': viewer_id, 'role': viewer_role}, equipment)

            # 2026-09-30 gefunden: eine unveroeffentlichte ("versteckte") Anzeige war ueber
            # ihre direkte URL trotzdem fuer JEDEN vollstaendig abrufbar -- "Unveröffent-
            # lichen" schaltete nur die Sichtbarkeit in Listen ab, nicht den Einzelabruf.
            # Betraf z.B. Leute, die die Anzeige vorher favorisiert hatten (weiterhin
            # anklickbar) oder einfach den Link gespeichert hatten.
            if not equipment.is_active and not is_own_view:
                return make_response({"error": "Anzeige nicht gefunden"}, 404)

            # Sichtbarkeit VOR dem Aufruf-Zaehler (vorher zaehlten auch abgewiesene Aufrufe interner Anzeigen)
            from core.orgs import can_see_equipment, visible_org_ids
            if not can_see_equipment({'role': viewer_role, 'id': viewer_id} if viewer_id else None, equipment):
                return make_response({"error": "Anzeige nicht gefunden"}, 404)

            if not is_own_view:
                equipment.view_count = (equipment.view_count or 0) + 1
                db.session.commit()

            # 2026-10-05: ohne fremde Korb-Positionen, Bestellungen und Bestandsverlauf
            # (waren fuer jeden Besucher sichtbar); der aktuelle Bestand kommt als stock_total.
            data = equipment.to_dict(rules=('-cart_item', '-orders', '-state_history',
                                            '-equipment_state_summary', '-project_equipment', '-threads'))
            current = get_current_equipment_status(equipment.id)
            data['stock_total'] = (current.total_quantity if current and current.total_quantity else 1)
            data['known_damages'] = open_damage_counts([equipment.id]).get(equipment.id, 0)
            from core.community import traveling_for
            data['traveling'] = traveling_for('equipment', equipment.id)   # Wanderpokal "… des Moments"
            [data] = redact_nested_owners([data], viewer_id=viewer_id, viewer_role=viewer_role)
            # Genauer Standort: Einstellung von Person/Institution (core/place_details.owner_public_map);
            # Institution mit "nur Mitglieder": Mitglieder sehen Pin und Adresse (2026-10-21)
            from core.orgs import location_mode
            from core.place_details import owner_location_public
            location_public = owner_location_public(equipment.owner_id)
            if not location_public and equipment.org_id and viewer_id:
                from models import Organization
                org_row = Organization.query.get(equipment.org_id)
                location_public = (location_mode(org_row) == 'members'
                                   and equipment.org_id in visible_org_ids({'role': viewer_role, 'id': viewer_id}))
            data = place_public_view(data, is_own_view, location_public)
            # Institution + ihre Ausleih-Regeln (2026-10-07, core/org_rules.py) -- vorher stand auf der
            # Anzeige nirgends, dass sie einer Institution gehoert
            if equipment.org_id:
                from core import org_rules
                from models import Organization
                org = Organization.query.get(equipment.org_id)
                if org:
                    from core.orgs import can_view
                    # Versteckte Institution (2026-10-29): Name bleibt (oeffentliche Anzeige), aber kein Link auf eine 404-Seite
                    data['org'] = {'name': org.name, 'slug': org.slug,
                                   'linked': can_view(org, {'role': viewer_role, 'id': viewer_id} if viewer_id else None),
                                   'rules': org_rules.summary(org_rules.effective(org))}
            # Oeffentliche Antwort-Kennzahlen des Besitzers (Nutzerfeedback 2026-09-29)
            if data.get('owner') and equipment.owner_id:
                data['owner']['response_stats'] = compute_owner_response_stats(equipment.owner_id)
                from core.verification import badge as verification_badge
                data['owner']['verification'] = verification_badge('owner', equipment.owner_id)
                if not is_own_view:
                    data['owner'].pop('profile_view_count', None)
            # view_count ist bewusst NUR fuer den/die Besitzer:in selbst sichtbar (Nutzer-
            # feedback 2026-09-29 wollte "mehr Einblick fuer die eigene Anzeige", nicht
            # oeffentliche Aufrufzahlen) -- dort dann zusammen mit Favoriten/Anfragen.
            data.pop('view_count', None)
            # Wer die Anzeige verwalten darf (eigene, Shadow-Owner, Manager:in der Institution) -- die Oberflaeche
            # zeigte Verwalten-Knoepfe vorher nur bei eigenem Konto, Institutions-Manager:innen sahen keine (F57)
            data['can_manage'] = bool(is_own_view and viewer_role != 'admin')
            from core.request_gate import gate_info   # Was gilt und darf diese Person anfragen? (2026-11-07)
            data['request_gate'] = gate_info({'id': viewer_id, 'role': viewer_role} if viewer_id else None, equipment)
            from core.listing_promo import current_tips, next_bump_at
            tip = next((t for t in current_tips() if t.equipment_id == equipment.id), None)
            data['tip'] = {'note': tip.note, 'ends_at': utc_iso(tip.ends_at)} if tip else None
            if is_own_view:
                nxt = next_bump_at(equipment)
                data['next_bump_at'] = utc_iso(nxt) if nxt else None

            # Community-Vorschlag (2026-10-19): Stand + Begruendung nur fuer den/die Besitzer:in
            community_request = data.pop('community_request', None)
            if is_own_view:
                data['community_request'] = json.loads(community_request) if community_request else None
            else:
                data.pop('community_status', None)
            if is_own_view:
                # OwnerFavorite bezieht sich auf eine PERSON (Anbieter:in favorisieren),
                # nicht auf Equipment (dessen equipment_id-Spalte ist ungenutzt) -- nur
                # UserFavorite zaehlt hier tatsaechlich "dieses Equipment gefaellt mir".
                favorite_count = len(equipment.user_favorite or [])
                request_count = RentalAgreement.query.join(
                    CartItem, RentalAgreement.cart_item_id == CartItem.id
                ).filter(CartItem.equipment_id == equipment.id).count()
                data['owner_insights'] = {
                    'view_count': equipment.view_count or 0,
                    'favorite_count': favorite_count,
                    'request_count': request_count,
                }
            return make_response(data, 200)
        else:
            response = make_response({
            "error": "Anzeige nicht gefunden"
            }, 404)
            return response
        
    @jwt_required()
    @require_active_permission()   # gesperrte Konten bearbeiten keine Anzeigen (wie Anlegen, F56)
    def patch(self, id):
        equipment = Equipment.query.filter(Equipment.id == id).first()
        if equipment:
            identity = get_current_user_identity()
            if not can_manage_equipment(identity, equipment):
                return make_response({"error": "Keine Berechtigung für dieses Equipment"}, 403)

        if not equipment:
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        # Fehlt der Bestands-Eintrag (alte Seed-Anzeigen), stuerzte das Bearbeiten ab (2026-10-06)
        equipment_status = ensure_equipment_status(id)
        previous_quantity = (equipment_status.total_quantity)
        previous_reserved_quantity = (equipment_status.reserved_quantity)
        previous_available_quantity = (equipment_status.available_quantity)

        previous_state_history = EquipmentStateHistory.query.filter_by(
        equipment_id=id).order_by(EquipmentStateHistory.changed_at.desc()).first()
        if equipment:
            try:
                #going to need try and except if and when we do validations
                data = request.get_json()

                # Block server-computed valuation fields + owner_id from direct client overwrite --
                # das Edit-Formular schickt immer die eigene currentUser.id als owner_id mit, was
                # bei einem Admin, der fremdes Equipment bearbeitet, das Equipment stillschweigend
                # auf den Admin-Account umschreiben wuerde.
                protected = {'estimated_value', 'value_tier', 'value_mode', 'value_status', 'owner_id'}
                # Titelbild nur aus eigenem Upload (core/uploads.py). Das Formular schickt das alte Bild
                # immer mit -- ein unveraendertes altes Bild blockiert das Speichern darum nicht.
                if data.get('equipment_image') != equipment.equipment_image \
                        and not is_own_image_url(data.get('equipment_image')):
                    return make_response({"error": OWN_IMAGE_ERROR}, 400)
                # Feste Liste (2026-10-06) + Werte pruefen (F56, core/listing_fields.py): vorher nahm Bearbeiten jeden Wert
                # an (Art "quatsch", 20 000 Zeichen, PLZ "ABC"). is_active: eigene Wege /deactivate und /reactivate.
                from core.listing_fields import clean_listing, clean_quantities
                # Nur GEAENDERTE Felder pruefen: das Formular schickt immer alle -- alte Anzeigen mit Altwerten (z. B. PLZ
                # mit 4 Ziffern, Zustand "good") bleiben so speicherbar, solange man das Feld nicht anfasst
                changed = {k: v for k, v in data.items() if not (hasattr(equipment, k) and getattr(equipment, k) == v)}
                fields, field_error = clean_listing(changed, create=False, current_listing_type=equipment.listing_type or 'equipment')
                if field_error:
                    return make_response({"error": field_error}, 400)
                for key, value in fields.items():
                    if key not in protected:
                        setattr(equipment, key, value)
                if 'equipment_image' in data:
                    equipment.equipment_image = data.get('equipment_image') or ''
                if 'instant_booking' in data:
                    equipment.instant_booking = bool(data['instant_booking'])
                if 'kit_contents' in data:   # Set-Inhalt (routes/listing_extras.py)
                    from routes.listing_extras import clean_kit
                    kit, kit_error = clean_kit(data.get('kit_contents'))
                    if kit_error:
                        return make_response({"error": kit_error}, 400)
                    equipment.kit_contents = json.dumps(kit, ensure_ascii=False) if kit else None
                if is_place_type(equipment.listing_type):
                    if 'place_details' in data:
                        details, place_error = validate_place(equipment.listing_type, data.get('place_details'))
                        if place_error:
                            return make_response({"error": place_error}, 400)
                        equipment.place_details = json.dumps(details) if details else None
                    equipment.make, equipment.model = '', ''
                    data.pop('totalQuantity', None)
                    data.pop('availableQuantity', None)

                # Recalculate valuation if any relevant field was sent
                if not is_place_type(equipment.listing_type) and any(k in data for k in ('purchase_price', 'purchase_year', 'condition_grade', 'type')):
                    est_value, tier, mode, status = calculate_equipment_value(
                        equipment.purchase_price, equipment.purchase_year,
                        equipment.condition_grade, equipment.type
                    )
                    equipment.estimated_value = est_value
                    equipment.value_tier = tier
                    equipment.value_mode = mode
                    equipment.value_status = status

                # .get() statt data[...]: ein Teil-Update (z.B. nur equipment_image oder
                # description aendern) schickt diese beiden Felder oft gar nicht mit --
                # vorher fuehrte das IMMER zu einem KeyError/500, selbst bei Aenderungen,
                # die mit Mengen nichts zu tun haben. Fallback auf den bisherigen Wert,
                # damit ein weggelassenes Feld "unveraendert" statt "auf 0" bedeutet.
                current_total_quantity, updated_available_quantity, quantity_error = clean_quantities(
                    data, create=False, previous_total=previous_quantity, previous_available=previous_available_quantity)
                if quantity_error:
                    db.session.rollback()
                    return make_response({"error": quantity_error}, 400)

                if current_total_quantity < previous_reserved_quantity:
                    return make_response({"error": "Die Anzahl darf nicht kleiner sein als die schon zugesagte Menge"}, 400)

                #Going to write in an if where if you are trying to have 5 available for example, and have a total quantity of 3, it'll just update it to 5 total.
                if updated_available_quantity > current_total_quantity:
                    state_total = updated_available_quantity
                else:
                    state_total = current_total_quantity

                if 'totalQuantity' in data and data['totalQuantity'] is not None:
                    equipment_status.total_quantity = current_total_quantity
                if 'availableQuantity' in data and data['availableQuantity'] is not None:
                    equipment_status.available_quantity = updated_available_quantity

                if 'availableQuantity' in data and updated_available_quantity > current_total_quantity:
                    equipment_status.total_quantity = updated_available_quantity

                # db.session.add(equipment)
                db.session.commit()

                # Can not use equipment.quantity, because it gets updated with the patch and the number was the same.

                if 'availableQuantity' in data and updated_available_quantity != previous_quantity:
                    # Add state history before committing the changes to the equipment
                    if current_total_quantity > previous_quantity:
                        updated_new_state = 'added'
                    else:
                        updated_new_state = 'removed'

                    if updated_available_quantity > previous_available_quantity:
                        updated_new_state = 'added'
                    else:
                        updated_new_state = 'removed'
                    
                    previous_state = 'no_availability' if updated_available_quantity == 0 else 'available'

                    #Going to write in an if where if you are trying to have 5 available for example, and have a total quantity of 3, it'll just update it to 5 total.
                    #Need to impelement what was implemented above also in here.
                    new_state_history = EquipmentStateHistory(
                    equipment_id = id,
                    total_quantity = state_total,
                    available_quantity = updated_available_quantity,
                    reserved_quantity = previous_state_history.reserved_quantity,
                    rented_quantity = previous_state_history.rented_quantity,
                    maintenance_quantity = 0,
                    transit_quantity = 0,
                    damaged_quantity = 0,
                    previous_state = previous_state,
                    new_state = updated_new_state,
                    changed_at = datetime.utcnow(),
                )

                    db.session.add(new_state_history)
                    db.session.commit()

                response = make_response(equipment.to_dict(), 202)
                return response
            
            except ValueError:
                db.session.rollback()
                return make_response({"error": "Bitte prüfe deine Angaben"}, 400)
            except HTTPException:   # z. B. 415 "kein JSON" von request.get_json(): so weitergeben, nicht als 500 verpacken (2026-11-04)
                db.session.rollback()
                raise
            except Exception:  # noqa: BLE001  -- interner Text nur ins Log, nie an Besucher (2026-10-21)
                db.session.rollback()
                app.logger.exception('Anzeige speichern')
                return make_response({"error": "Speichern hat nicht geklappt. Bitte später noch einmal versuchen."}, 500)
        else:
            response = make_response({
            "error": "Anzeige nicht gefunden"
            }, 404)
            return response
        
    #DELETE EQUIPMENT - DONE -- WOULD LIKE TO RETURN A MESSAGE
    @jwt_required()
    def delete(self, id):
        equipment = Equipment.query.filter(Equipment.id == id).first()
        if equipment:
            identity = get_current_user_identity()
            if not can_manage_equipment(identity, equipment):
                return make_response({"error": "Keine Berechtigung für dieses Equipment"}, 403)
            if equipment.is_community_owned and identity.get('role') != 'admin':
                return make_response({"error": "Community-Drehorte kann nur die Moderation entfernen"}, 403)

            # Archivieren statt loeschen, sobald Historie dranhaengt; sonst alles mitloeschen (core/listing_removal.py, F59)
            from core.listing_removal import remove_listing
            if remove_listing(equipment) == 'archived':
                live = (RentalAgreement.query
                        .join(CartItem, RentalAgreement.cart_item_id == CartItem.id)
                        .filter(CartItem.equipment_id == id,
                                RentalAgreement.agreement_status.in_(['both-accepted', 'active']))
                        .count())
                db.session.commit()
                return make_response({
                    "archived": True,
                    "message": ("Anzeige archiviert statt gelöscht: daran hängen bereits Ausleihen, Projekte, "
                                "Bewertungen oder Meldungen, die erhalten bleiben müssen. Sie ist für andere nicht mehr sichtbar."),
                    "open_rentals": live,
                }, 200)
            db.session.commit()
            response = make_response({"message":"Gelöscht"}, 204)
            return response
        else:
            response = make_response({
            "error": "Anzeige nicht gefunden"
            }, 404)
            return response

api.add_resource(EquipmentByID, '/equipment/<int:id>')

class EquipmentMatches(Resource):
    """GET /equipment/<id>/matches -- fuer ein Gesuch (intent='request'): einfacher
    Abgleich gegen bestehende Angebote (intent='offer'). Bewusst simpel gehalten
    (Kategorie + Ort), kein KI-Matching -- siehe CREWKIT_CORE.md, "Gesuche"."""
    decorators = [limiter.limit("60 per minute")]

    def get(self, id):
        gesuch = Equipment.query.get(id)
        if not gesuch or not listing_visible(gesuch):
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        if gesuch.intent != 'request':
            return make_response([], 200)

        # Interne Institutions-Anzeigen nur fuer Mitglieder (vorher sah jeder Gast sie hier, F57)
        from core.orgs import visible_org_ids
        viewer_id, viewer_role = get_optional_viewer()
        mine = list(visible_org_ids({'role': viewer_role, 'id': viewer_id})) if viewer_id else []
        query = Equipment.query.filter(
            Equipment.is_active == True,
            Equipment.intent == 'offer',
            Equipment.listing_type == gesuch.listing_type,
            db.or_(Equipment.org_visibility.is_(None), Equipment.org_visibility != 'internal', Equipment.org_id.in_(mine or [-1])),
        )
        # Kategorie ist der staerkste Signal -- wenn vorhanden, zuerst danach eingrenzen.
        if gesuch.type:
            query = query.filter(Equipment.type == gesuch.type)
        # Gleiches Bundesland bevorzugen, aber nicht hart ausschliessen (sonst evtl. 0
        # Treffer bei duennem Angebot) -- deshalb zwei Abfragen statt einem harten Filter.
        same_state = []
        if gesuch.state:
            same_state = query.filter(Equipment.state == gesuch.state).limit(5).all()
        matches = same_state or query.limit(5).all()

        only = ('id', 'model', 'name', 'make', 'type', 'sub_type', 'listing_type',
                'state', 'city', 'equipment_image', 'owner', 'condition_grade')
        return make_response([m.to_dict(only=only) for m in matches], 200)

api.add_resource(EquipmentMatches, '/equipment/<int:id>/matches')

def _save_rates(equipment, data, require_all):
    """Preise pruefen und speichern (eine Zeile je Anzeige). -> (antwort_dict, fehler)"""
    from core.listing_fields import clean_rates
    pricing = EquipmentPrice.query.filter_by(equipment_id=equipment.id).first()
    # fehlende Saetze = 0 nur bei einer NEUEN Preis-Zeile; vorhandene Saetze bleiben sonst unveraendert
    rates, error = clean_rates(data, require_all=require_all and pricing is None)
    if error:
        return None, error
    if pricing is None:
        pricing = EquipmentPrice(equipment_id=equipment.id, hourly_rate=0, daily_rate=0, weekly_rate=0, promo_rate=0)
        db.session.add(pricing)
    for key, cents in rates.items():
        setattr(pricing, key, cents)
    db.session.commit()
    return pricing.to_dict(), None


class SetEquipmentPrice(Resource):
    """Preise beim Anlegen. Vorher: fehlender Satz -> Absturz, negative Preise und NaN gespeichert, bei jedem Aufruf
    eine NEUE Preis-Zeile (F56). Jetzt: geprueft, eine Zeile je Anzeige (vorhandene wird aktualisiert)."""
    @jwt_required()
    def post(self):
        data = request.get_json() or {}
        equipment = db.session.get(Equipment, record_id(data.get('equipment_id'))) if record_id(data.get('equipment_id')) else None
        if not equipment:
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        if not can_manage_equipment(get_current_user_identity(), equipment):
            return make_response({"error": "Keine Berechtigung für diese Anzeige"}, 403)
        pricing, error = _save_rates(equipment, data, require_all=True)
        if error:
            return make_response({"error": error}, 400)
        return make_response(pricing, 201)

api.add_resource(SetEquipmentPrice, '/equipment/price')

class HandleEquipmentPricing(Resource):
    @jwt_required()
    def patch(self, id):
        data = request.get_json() or {}
        if not data:
            return make_response({"error": "Keine Daten gesendet"}, 400)
        equipment = Equipment.query.get(id)
        if not equipment:
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        if not can_manage_equipment(get_current_user_identity(), equipment):
            return make_response({"error": "Keine Berechtigung für diese Anzeige"}, 403)
        # Fehlte die Preis-Zeile (z. B. Anlegen halb fehlgeschlagen), meldete Bearbeiten "Anzeige nicht gefunden"
        pricing, error = _save_rates(equipment, data, require_all=False)
        if error:
            return make_response({"error": error}, 400)
        return make_response(pricing, 202)

api.add_resource(HandleEquipmentPricing, '/equipment/<int:id>/price')

class EquipmentPin(Resource):
    """Anheften: ganz oben im eigenen Profil, eine je Anbieter-Konto (core/listing_promo.py). Ersetzt das alte
    /feature/equipment (EquipMe-Rest ohne Wirkung, nahm die Nummer aus dem Inhalt)."""
    @jwt_required()
    def post(self, id):
        eq = Equipment.query.get(id)
        if not eq or not can_manage_equipment(get_current_user_identity(), eq) or eq.is_community_owned:
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        from core.listing_promo import pin
        pin(eq, True)
        db.session.commit()
        return make_response({"pinned": True, "pinned_at": utc_iso(eq.pinned_at)}, 200)

    @jwt_required()
    def delete(self, id):
        eq = Equipment.query.get(id)
        if not eq or not can_manage_equipment(get_current_user_identity(), eq):
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        from core.listing_promo import pin
        pin(eq, False)
        db.session.commit()
        return make_response({"pinned": False}, 200)

api.add_resource(EquipmentPin, '/equipment/<int:id>/pin')


class EquipmentBump(Resource):
    """Hochschieben in Entdecken (wie Kleinanzeigen), kostenlos, hoechstens alle 7 Tage je Anzeige."""
    @jwt_required()
    @require_active_permission()
    def post(self, id):
        eq = Equipment.query.get(id)
        if not eq or not can_manage_equipment(get_current_user_identity(), eq) or eq.is_community_owned:
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        if not eq.is_active:
            return make_response({"error": "Nur veröffentlichte Anzeigen lassen sich hochschieben"}, 400)
        from core.listing_promo import BUMP_DAYS, next_bump_at
        nxt = next_bump_at(eq)
        if nxt:
            return make_response({"error": f"Hochschieben geht einmal in {BUMP_DAYS} Tagen – wieder ab {nxt.strftime('%d.%m.%Y, %H:%M')} Uhr (UTC).",
                                  "next_bump_at": utc_iso(nxt)}, 429)
        eq.bumped_at = datetime.utcnow()
        db.session.commit()
        return make_response({"bumped_at": utc_iso(eq.bumped_at), "next_bump_at": utc_iso(next_bump_at(eq))}, 200)

api.add_resource(EquipmentBump, '/equipment/<int:id>/bump')


class EquipmentTips(Resource):
    """Tipp der Woche (von Admins gewaehlt) fuer Entdecken -- oeffentlich, nur aktive, oeffentliche Anzeigen."""
    decorators = [limiter.limit("60 per minute")]

    def get(self):
        from core.listing_promo import current_tips
        out = []
        for row in current_tips():
            eq = row.equipment
            out.append({'id': eq.id, 'name': eq.name, 'type': eq.type, 'sub_type': eq.sub_type, 'listing_type': eq.listing_type,
                        'city': eq.city, 'equipment_image': eq.equipment_image, 'note': row.note,
                        'ends_at': utc_iso(row.ends_at)})
        return make_response(out, 200)

api.add_resource(EquipmentTips, '/equipment/tips')

# 2026-10-16 (Sicherheits-Pruefung): /equipment/images (GET/POST) und /equipment/image/<id> (GET/PATCH) entfernt.
# Nirgends benutzt (Bilder laufen ueber /upload + equipment_image). GET listete die Bilder ALLER Anzeigen, auch
# unveroeffentlichter/interner; PATCH setzte jedes Feld aus der Anfrage (z. B. equipment_id = fremde Anzeige,
# imageURL = beliebige Adresse) und pruefte bei Bildern ohne Anzeige gar keine Berechtigung.

# Massen-Upload (CSV/XML, EquipMe-Rest) entfernt 2026-10-21 (GESAMTPRUEFUNG F19, Gruender-Entscheidung): legte Anzeigen ohne
# die Pruefungen des Formulars an und meldete bei Fehlern Erfolg. Fuer Institutionen bei Bedarf sauber neu bauen.

WEEKDAYS = ('Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So')   # deutsch statt %a (englisch: 'Mon')


def week_availability(equipments):
    """7-Tage-Ampel je Anzeige: {id: [{'date', 'status', 'label'}, ...]}. Sammel-Abfragen fuer Sperrtage und feste
    Ausleihen (2026-10-27, B12) -- vorher fragte jede Karte in Entdecken einzeln (/equipment/<id>/availability)."""
    from core.rental_flow import local_day, today_local
    equipments = [e for e in equipments if e is not None]
    if not equipments:
        return {}
    ids = [e.id for e in equipments]
    today = today_local()   # Berliner Tag (nicht Serverzeit UTC)
    last = today + timedelta(days=6)
    blocked = {}
    for b in EquipmentBlockedDate.query.filter(EquipmentBlockedDate.equipment_id.in_(ids),
                                               EquipmentBlockedDate.date >= today, EquipmentBlockedDate.date <= last).all():
        blocked.setdefault(b.equipment_id, set()).add(b.date)
    agreements = {}
    for ag, eq_id in (db.session.query(RentalAgreement, CartItem.equipment_id).join(CartItem, RentalAgreement.cart_item_id == CartItem.id)
                      .filter(CartItem.equipment_id.in_(ids), RentalAgreement.agreement_status.in_(['both-accepted', 'active'])).all()):
        agreements.setdefault(eq_id, []).append(ag)
    out = {}
    for equipment in equipments:
        status_row = get_current_equipment_status(equipment.id)
        stock_total = status_row.total_quantity if status_row and status_row.total_quantity else 1
        days = []
        for i in range(7):
            check_date = today + timedelta(days=i)
            label = f"{WEEKDAYS[check_date.weekday()]} {check_date.strftime('%d.%m.')}"
            if check_date in blocked.get(equipment.id, ()):
                days.append({'date': check_date.isoformat(), 'status': 'red', 'label': label})
                continue
            booked = 0
            for agreement in agreements.get(equipment.id, []):
                # Berliner Tage statt Textvergleich: '2026-10-11T22:00:00Z' ist der 12.10. (core/rental_flow.local_day)
                start, end = local_day(agreement.rental_start_date), local_day(agreement.rental_end_date)
                if start and end and start <= check_date <= end:
                    booked += (agreement.cart_item.quantity if agreement.cart_item else 1) or 1
            available = stock_total - booked
            status = 'green' if available >= stock_total else 'yellow' if available > 0 else 'red'
            days.append({'date': check_date.isoformat(), 'status': status, 'label': label})
        out[equipment.id] = days
    return out


def week_summary(days):
    """Ampel fuer die Karte: alle Tage frei = green, alle belegt = red, sonst yellow."""
    statuses = [d['status'] for d in days or []]
    if not statuses:
        return None
    return 'green' if all(x == 'green' for x in statuses) else 'red' if all(x == 'red' for x in statuses) else 'yellow'


class EquipmentAvailabilityResource(Resource):
    def get(self, equipment_id):
        """7-Tage-Verfügbarkeitsvorschau für ein Equipment"""
        equipment = Equipment.query.get(equipment_id)
        if not listing_visible(equipment):
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        # {'availability': [...]}: so lesen es Karte und Detailseite -- vorher kam die blanke Liste, beide zeigten nie etwas
        return make_response({'availability': week_availability([equipment]).get(equipment.id, [])}, 200)

api.add_resource(EquipmentAvailabilityResource, "/equipment/<int:equipment_id>/availability")

class EquipmentBlockedDatesResource(Resource):
    """Termine sperren, an denen ein Equipment NICHT ausleihbar ist -- das Modell
    (EquipmentBlockedDate) und die READ-Seite (siehe EquipmentAvailabilityResource
    oben) gab es schon, es fehlte aber komplett die Moeglichkeit, ueberhaupt welche
    anzulegen. Nutzerfeedback 2026-09-29: eigenes Equipment fuer einen Zeitraum
    sperren koennen (Eigenbedarf, Wartung) UND Urlaub im Voraus fuer die Zukunft
    einplanen koennen -- beides ist einfach ein Datumsbereich in der Zukunft, kein
    Sonderfall noetig."""
    def get(self, equipment_id):
        equipment = Equipment.query.get(equipment_id)
        if not listing_visible(equipment):
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        from core.rental_flow import today_local
        rows = EquipmentBlockedDate.query.filter(
            EquipmentBlockedDate.equipment_id == equipment_id,
            EquipmentBlockedDate.date >= today_local(),   # deutscher Tag, nicht Serverzeit (UTC)
        ).order_by(EquipmentBlockedDate.date).all()
        # Grund (z. B. "Urlaub in Spanien") nur fuer die Verwaltenden -- vorher fuer jeden Gast sichtbar (F57)
        viewer_id, viewer_role = get_optional_viewer()
        manager = bool(viewer_id) and can_manage_equipment({'id': viewer_id, 'role': viewer_role}, equipment)
        return make_response([r.to_dict() if manager else {'id': r.id, 'date': r.date.isoformat()} for r in rows], 200)

    @jwt_required()
    def post(self, equipment_id):
        equipment = Equipment.query.get(equipment_id)
        if not equipment:
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_manage_equipment(identity, equipment):
            return make_response({"error": "Keine Berechtigung für diese Anzeige"}, 403)

        data = request.get_json() or {}
        try:
            start = parse_day(data.get('start_date', ''))
            end = parse_day(data.get('end_date', ''))
        except ValueError:
            return make_response({"error": "start_date/end_date im Format JJJJ-MM-TT nötig"}, 400)
        if end < start:
            return make_response({"error": "end_date liegt vor start_date"}, 400)
        if (end - start).days > 366:
            return make_response({"error": "Zeitraum darf maximal 1 Jahr sein"}, 400)
        reason = clean_text(data.get('reason')) or None

        # "einzeln oder mehrere" (Nutzerfeedback): optional gleich auf weitere eigene
        # Anzeigen mit ausweiten, statt es fuer jede einzeln wiederholen zu muessen --
        # gleiches Muster wie schon bei der Adress-Uebernahme (AddressSyncPrompt).
        target_ids = {equipment_id, *(data.get('also_apply_to') or [])}
        valid_targets = []
        for eid in target_ids:
            eq = equipment if eid == equipment_id else Equipment.query.get(eid)
            if eq and can_manage_equipment(identity, eq):
                valid_targets.append(eid)

        created = 0
        d = start
        while d <= end:
            for eid in valid_targets:
                exists = EquipmentBlockedDate.query.filter_by(equipment_id=eid, date=d).first()
                if not exists:
                    db.session.add(EquipmentBlockedDate(equipment_id=eid, date=d, reason=reason))
                    created += 1
            d += timedelta(days=1)
        db.session.commit()
        return make_response({"ok": True, "days_created": created, "equipment_count": len(valid_targets)}, 201)

    @jwt_required()
    def delete(self, equipment_id):
        equipment = Equipment.query.get(equipment_id)
        if not equipment:
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_manage_equipment(identity, equipment):
            return make_response({"error": "Keine Berechtigung für diese Anzeige"}, 403)

        data = request.get_json() or {}
        try:
            start = parse_day(data.get('start_date', ''))
            end = parse_day(data.get('end_date', ''))
        except ValueError:
            return make_response({"error": "start_date/end_date im Format JJJJ-MM-TT nötig"}, 400)

        deleted = EquipmentBlockedDate.query.filter(
            EquipmentBlockedDate.equipment_id == equipment_id,
            EquipmentBlockedDate.date >= start,
            EquipmentBlockedDate.date <= end,
        ).delete()
        db.session.commit()
        return make_response({"ok": True, "days_removed": deleted}, 200)

api.add_resource(EquipmentBlockedDatesResource, "/equipment/<int:equipment_id>/blocked-dates")

class MyEquipmentList(Resource):
    @jwt_required()
    def get(self):
        identity = get_current_user_identity()
        # 2026-09-29 gefunden: role=='owner'-Pruefung uebersah den Shadow-Owner-Fall
        # (User, der 'Anzeige aufgeben' genutzt hat, bleibt in der eigenen 'user'-
        # Session) genau wie EquipmentReactivate/EquipmentRenew -- siehe
        # resolve_my_owner_id(). owner_id jetzt mit ausgeliefert (fuer
        # EquipmentAddressSync im Frontend).
        owner_id = resolve_my_owner_id(identity)
        if owner_id is None:
            return make_response(jsonify([]), 200)
        equipment = Equipment.query.filter_by(owner_id=owner_id).all()
        return make_response(jsonify([e.to_dict(only=(
            'id', 'name', 'type', 'listing_type', 'is_active', 'is_community_owned',
            'listed_at', 'renewed_at', 'deactivated_at', 'renewal_reminder_sent',
            'equipment_image', 'city', 'state', 'owner_id', 'address', 'address_line_2', 'postal_code'
        )) for e in equipment]), 200)

api.add_resource(MyEquipmentList, '/my/equipment')

class EquipmentRenew(Resource):
    @jwt_required()
    def post(self, id):
        identity = get_current_user_identity()
        # Wer die Anzeige verwalten darf (eigenes Konto, Shadow-Owner, Manager:in der Institution) -- vorher nur das
        # eigene Anbieter-Konto, Institutions-Anzeigen liessen sich nicht verlaengern und liefen ab (F57)
        eq = Equipment.query.get(id)
        if not eq or not _may_manage(identity, eq) or eq.is_community_owned:
            return make_response(jsonify({"error": "Anzeige nicht gefunden"}), 404)
        if not eq.is_active:
            return make_response(jsonify({"error": "Deaktivierte Anzeigen müssen reaktiviert werden"}), 400)
        eq.renewed_at = datetime.utcnow()
        eq.renewal_reminder_sent = False
        db.session.commit()
        return make_response(jsonify({"ok": True, "renewed_at": utc_iso(eq.renewed_at)}), 200)

api.add_resource(EquipmentRenew, '/equipment/<int:id>/renew')

class EquipmentReactivate(Resource):
    @jwt_required()
    @require_active_permission()
    def post(self, id):
        identity = get_current_user_identity()
        eq = Equipment.query.get(id)   # wie Verlaengern: alle, die die Anzeige verwalten (F57)
        if not eq or not _may_manage(identity, eq) or eq.is_community_owned:
            return make_response(jsonify({"error": "Anzeige nicht gefunden"}), 404)
        if eq.is_active:
            return make_response(jsonify({"error": "Anzeige ist bereits aktiv"}), 400)
        # Von der Moderation entfernt bzw. Institution gesperrt: nicht selbst reaktivierbar (2026-10-20)
        if eq.moderation_hidden_at:
            return make_response(jsonify({"error": f"Die Moderation hat diese Anzeige entfernt: {eq.moderation_reason or ''} "
                                                   "Bitte über das Kontaktformular klären."}), 409)
        if eq.org_id:
            from models import Organization
            org = Organization.query.get(eq.org_id)
            if org and org.status != 'active':
                return make_response(jsonify({"error": "Die Institution ist gerade gesperrt"}), 409)
        # Only allow reactivation within 240 days of deactivation
        if eq.deactivated_at and (datetime.utcnow() - eq.deactivated_at).days > 240:
            return make_response(jsonify({"error": "Reaktivierungsfrist abgelaufen (8 Monate)"}), 400)
        eq.is_active = True
        eq.deactivated_at = None
        eq.renewed_at = datetime.utcnow()
        eq.renewal_reminder_sent = False
        db.session.commit()
        return make_response(jsonify({"ok": True}), 200)

api.add_resource(EquipmentReactivate, '/equipment/<int:id>/reactivate')


class EquipmentDeactivate(Resource):
    """Selbst unveroeffentlichen (2026-10-21, F56). Der Knopf auf der Detailseite schickte is_active per PATCH -- das
    nimmt PATCH seit 2026-10-06 nicht mehr an, die Anzeige blieb oeffentlich, die Oberflaeche meldete trotzdem Erfolg.
    Zurueck geht es ueber /reactivate (gleiche Regeln: Moderation, Institution gesperrt, 8-Monats-Frist)."""
    @jwt_required()
    def post(self, id):
        eq = Equipment.query.get(id)
        if not eq or not _may_manage(get_current_user_identity(), eq) or eq.is_community_owned:
            return make_response(jsonify({"error": "Anzeige nicht gefunden"}), 404)
        if not eq.is_active:
            return make_response(jsonify({"error": "Anzeige ist schon unveröffentlicht"}), 400)
        eq.is_active = False
        eq.deactivated_at = datetime.utcnow()
        db.session.commit()
        return make_response(jsonify({"ok": True, "deactivated_at": utc_iso(eq.deactivated_at)}), 200)

api.add_resource(EquipmentDeactivate, '/equipment/<int:id>/deactivate')

class EquipmentImagesResource(Resource):
    """Zusaetzliche Fotos (2.-5.) einer Anzeige, ueber das schon vorhandene, bisher
    ungenutzte EquipmentImage-Modell (models.py) -- equipment_image auf Equipment
    selbst bleibt das Titelbild (1.), damit ALLE bestehenden Stellen, die
    equipment_image lesen (ProductCard.jsx etc.), unveraendert weiterfunktionieren.
    Nutzerfeedback 2026-09-29: bis zu 5 Bilder, Mehrfachauswahl beim Upload."""
    def get(self, equipment_id):
        # 2026-10-16: gleiche Sichtbarkeit wie GET /equipment/<id> -- vorher lieferte diese Route die Fotos
        # unveroeffentlichter und organisations-interner Anzeigen an jeden, der die ID kannte.
        equipment = Equipment.query.get(equipment_id)
        if not equipment:
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        viewer_id, viewer_role = get_optional_viewer()
        viewer = {'id': viewer_id, 'role': viewer_role} if viewer_id else None
        from core.orgs import can_see_equipment
        if (not equipment.is_active and not can_manage_equipment(viewer or {}, equipment)) \
                or not can_see_equipment(viewer, equipment):
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        images = EquipmentImage.query.filter_by(equipment_id=equipment_id).all()
        return make_response([i.to_dict() for i in images], 200)

    @jwt_required()
    def post(self, equipment_id):
        equipment = Equipment.query.get(equipment_id)
        if not equipment:
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_manage_equipment(identity, equipment):
            return make_response({"error": "Keine Berechtigung für diese Anzeige"}, 403)

        existing_count = EquipmentImage.query.filter_by(equipment_id=equipment_id).count()
        used_slots = existing_count + (1 if equipment.equipment_image else 0)
        if used_slots >= MAX_EQUIPMENT_IMAGES:
            return make_response({"error": f"Maximal {MAX_EQUIPMENT_IMAGES} Bilder pro Anzeige"}, 400)

        data = request.get_json() or {}
        image_url = data.get('image_url', '')
        if not image_url:
            return make_response({"error": "image_url fehlt"}, 400)
        if not is_own_image_url(image_url):   # 2026-10-16: vorher jede Adresse (core/uploads.py)
            return make_response({"error": OWN_IMAGE_ERROR}, 400)
        new_image = EquipmentImage(equipment_id=equipment_id, imageURL=image_url)
        db.session.add(new_image)
        db.session.commit()
        return make_response(new_image.to_dict(), 201)

api.add_resource(EquipmentImagesResource, "/equipment/<int:equipment_id>/images")

class EquipmentImageById(Resource):
    @jwt_required()
    def delete(self, equipment_id, image_id):
        equipment = Equipment.query.get(equipment_id)
        if not equipment:
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_manage_equipment(identity, equipment):
            return make_response({"error": "Keine Berechtigung für diese Anzeige"}, 403)

        img = EquipmentImage.query.filter_by(id=image_id, equipment_id=equipment_id).first()
        if not img:
            return make_response({"error": "Bild nicht gefunden"}, 404)
        db.session.delete(img)
        db.session.commit()
        return make_response('', 204)

api.add_resource(EquipmentImageById, "/equipment/<int:equipment_id>/image/<int:image_id>")

class EquipmentPublishToCommunity(Resource):
    """Eigenen Drehort der Community VORSCHLAGEN (2026-10-19). Ein CrewKit-Admin prueft Zugang, Regeln und Quelle
    (routes/community.py AdminCommunityRequests). Vorher wurde der Ort sofort "oeffentlich, ohne Genehmigung" --
    auch Privatgrund, mit sofort oeffentlicher Adresse."""
    @jwt_required()
    @require_active_permission()
    def post(self, id):
        identity = get_current_user_identity()
        # resolve_my_owner_id statt role=='owner': auch der Shadow-Owner eines normalen
        # Nutzerkontos darf seine eigene Anzeige verwalten (2026-09-30, siehe agreement_parties).
        my_owner_id = resolve_my_owner_id(identity)
        if my_owner_id is None:
            return make_response(jsonify({"error": "Nur Anbieter"}), 403)
        eq = Equipment.query.filter_by(id=id, owner_id=my_owner_id).first()
        if not eq:
            return make_response(jsonify({"error": "Anzeige nicht gefunden"}), 404)
        if eq.listing_type != 'location':
            return make_response(jsonify({"error": "Nur Drehorte können zur Community übergeben werden"}), 400)
        if eq.is_community_owned:
            return make_response(jsonify({"error": "Bereits Community-Eigentum"}), 400)
        if eq.community_status == 'pending':
            return make_response(jsonify({"error": "Vorschlag liegt schon zur Prüfung vor"}), 409)
        data = request.get_json() or {}
        rules = ' '.join(str(data.get('permit_rules') or '').split())
        sources = '\n'.join(line.strip() for line in str(data.get('sources') or '').splitlines() if line.strip())[:1500]
        if not (data.get('public_access') is True and data.get('address_public_ok') is True):
            return make_response(jsonify({"error": "Bitte bestätige: frei zugänglich, und die Adresse darf öffentlich sein"}), 400)
        if not 30 <= len(rules) <= 1500:
            return make_response(jsonify({"error": "Was ist ohne Genehmigung erlaubt? 30 bis 1500 Zeichen"}), 400)
        if 'https://' not in sources:
            return make_response(jsonify({"error": "Bitte mindestens eine Quelle als Link (https://…), z. B. Stadt oder Betreiber"}), 400)
        eq.community_status = 'pending'
        eq.community_request = json.dumps({'permit_rules': rules, 'sources': sources,
                                           'requested_at': utc_iso(datetime.utcnow())}, ensure_ascii=False)
        from core.cases import announce   # Glocke fuehrt direkt zum Vorschlag (vorher nur /admin)
        announce('community_request', eq.id, '🌍 Drehort für die Community vorgeschlagen',
                 f'„{eq.name}“ ({eq.city or "ohne Ort"}) soll ein öffentlicher Community-Drehort werden.')
        db.session.commit()
        return make_response(jsonify({"community_status": "pending"}), 202)

api.add_resource(EquipmentPublishToCommunity, '/equipment/<int:id>/publish-to-community')

class LocationReviews(Resource):
    decorators = [limiter.limit("20 per minute")]  # Anti-Spam Reviews

    def get(self, id):
        if not listing_visible(Equipment.query.get(id)):
            return make_response(jsonify({"reviews": [], "stats": {"total": 0}}), 200)
        reviews = LocationReview.query.filter_by(equipment_id=id).order_by(LocationReview.created_at.desc()).all()
        # Aggregated stats
        total = len(reviews)
        exists_yes = sum(1 for r in reviews if r.still_exists is True)
        allowed_yes = sum(1 for r in reviews if r.shooting_allowed is True)
        access_scores = [r.access_quality for r in reviews if r.access_quality is not None]
        atm_scores = [r.atmosphere for r in reviews if r.atmosphere is not None]

        return make_response(jsonify({
            "reviews": [r.to_dict() for r in reviews],
            "stats": {
                "total": total,
                "still_exists_pct": round(exists_yes / total * 100) if total else None,
                "shooting_allowed_pct": round(allowed_yes / total * 100) if total else None,
                "avg_access_quality": round(sum(access_scores) / len(access_scores), 1) if access_scores else None,
                "avg_atmosphere": round(sum(atm_scores) / len(atm_scores), 1) if atm_scores else None,
            }
        }), 200)

    @jwt_required()
    @require_active_permission()
    def post(self, id):
        identity = get_current_user_identity()
        reviewer_id = identity.get('id')
        reviewer_type = 'owner' if identity.get('role') == 'owner' else 'user'
        # Nur fuer echte, sichtbare Drehorte und nicht fuer eigene (2026-10-21, GESAMTPRUEFUNG F38): vorher ging es fuer jede
        # Nummer, auch leer -- jeder Bericht bringt Community-Punkte, so liess sich "vertrauenswuerdig" erklicken.
        from core.orgs import can_see_equipment
        place = Equipment.query.get(id)
        if (not place or place.listing_type != 'location' or not place.is_active
                or not can_see_equipment(identity, place)):
            return make_response(jsonify({"error": "Drehort nicht gefunden"}), 404)
        if place.owner_id and place.owner_id == resolve_my_owner_id(identity) and not place.is_community_owned:
            return make_response(jsonify({"error": "Den eigenen Drehort bewerten andere"}), 403)

        # Spam guard: max 1 review per reviewer per location per month
        one_month_ago = datetime.utcnow() - timedelta(days=30)
        existing = LocationReview.query.filter(
            LocationReview.equipment_id == id,
            LocationReview.reviewer_id == reviewer_id,
            LocationReview.reviewer_type == reviewer_type,
            LocationReview.created_at >= one_month_ago
        ).first()
        if existing:
            return make_response(jsonify({"error": "Du hast diesen Drehort diesen Monat bereits bewertet"}), 429)

        data = request.get_json(silent=True) or {}
        visited_at = None
        if data.get('visited_at'):
            try:
                visited_at = parse_day(data['visited_at'])
            except ValueError:
                return make_response(jsonify({"error": "Besuchsdatum bitte als JJJJ-MM-TT"}), 400)
            from core.rental_flow import today_local
            if visited_at > today_local():
                return make_response(jsonify({"error": "Das Besuchsdatum liegt in der Zukunft"}), 400)
            if visited_at.year < 1990:   # wie alle Datumsfelder (core/project_fields._date): "1900-01-01" ist ein Tippfehler (Feld-Sonde 6.11.2026)
                return make_response(jsonify({"error": "Besuchsdatum bitte ab 1990"}), 400)

        def yes_no(key):
            return data.get(key) if isinstance(data.get(key), bool) else None

        def score(key):
            value = data.get(key)
            return value if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 5 else None
        notes = ' '.join(str(data.get('notes') or '').split())[:1000] or None
        answers = (yes_no('still_exists'), yes_no('shooting_allowed'), score('access_quality'), score('atmosphere'), notes)
        if all(a is None for a in answers):
            return make_response(jsonify({"error": "Bitte beantworte mindestens eine Frage."}), 400)

        review = LocationReview(
            equipment_id=id,
            reviewer_id=reviewer_id,
            reviewer_type=reviewer_type,
            still_exists=answers[0],
            shooting_allowed=answers[1],
            access_quality=answers[2],
            atmosphere=answers[3],
            notes=notes,
            visited_at=visited_at
        )
        db.session.add(review)
        db.session.commit()
        return make_response(jsonify(review.to_dict()), 201)

api.add_resource(LocationReviews, '/location/<int:id>/reviews')
