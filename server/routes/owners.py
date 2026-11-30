"""Anbieter-Konten: Liste/Profil, Adresse auf alle Anzeigen uebertragen, Urlaub, Bewertungs-Kennzahl, Skills, App-Score. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
from config import api, db, limiter
from core.account_deletion import can_view_hidden_account, is_hidden_pending_deletion, request_account_deletion
from core.email_change import check_email_change, start_email_change
from core.identity import get_current_user_identity, get_optional_viewer, identity_manages_owner_account
from core.privacy import attach_linked_account_ids, redact_contact_fields, redact_contact_fields_bulk
from core.profile_fields import PROFILE_PATCH_BLOCKED, clean_value, is_account_holder, is_text_like, patch_value_allowed
from core.sessions import confirm_identity, sync_person
from core.badges import guild_badges
from core.collaborators import person_keys, rental_stats, work_stats
from core.project_access import is_profile_collaborator
from core.ratings import calculate_rating, compute_owner_response_stats, redact_reviews
from datetime import datetime
from flask import make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource
from models import (
    Equipment,
    EquipmentOwner,
    Review,
    User,
    UserSkill,
)
from core.inputs import parse_day
# --- Ende Importe ---


class OwnerVacationToggle(Resource):
    @jwt_required()
    def patch(self, id):
        identity = get_current_user_identity()
        if identity['role'] != 'owner' or identity['id'] != id:
            return make_response({"error": "Keine Berechtigung"}, 403)

        owner = EquipmentOwner.query.get(id)
        if not owner:
            return make_response({"error": "Anbieter-Konto nicht gefunden"}, 404)

        data = request.get_json(silent=True) or {}
        owner.on_vacation = bool(data.get('on_vacation', not owner.on_vacation))
        sync_person(owner)
        db.session.commit()

        return make_response({
            "message": "Urlaubsmodus aktualisiert",
            "on_vacation": owner.on_vacation
        }, 200)

api.add_resource(OwnerVacationToggle, '/owner/<int:id>/vacation')

class OwnerRating(Resource):
    def get(self, id):
        owner = EquipmentOwner.query.get(id)
        if not owner:
            return make_response({"error": "Anbieter-Konto nicht gefunden"}, 404)
        # Spiegelbild zu UserRating: nur Bewertungen ÜBER diesen Anbieter,
        # also die vom Mieter (reviewer_type='user') geschriebenen.
        reviews = Review.query.filter_by(owner_id=id, reviewer_type='user').all()
        rating = calculate_rating(reviews)
        return make_response(rating, 200)

api.add_resource(OwnerRating, '/owner/<int:id>/rating')

#Display all Owners of Equipment who list their stuff to rent, users should be able to click the Owner and get taken to their page with all their equipment
def public_equipment(items, owner, viewer_id, viewer_role, can_see_address=False):
    """Anzeigen, die im Profil mitkommen: interne Institutions-Anzeigen nur fuer Mitglieder,
    Adresse/Karte nach derselben Regel wie GET /equipment (core/place_details.public_view).
    2026-10-07 gefunden: hier kamen private Drehort-Adressen und interne Org-Anzeigen ungefiltert mit."""
    from core.orgs import visible_org_ids
    from core.place_details import owner_location_public, public_view
    if not items:
        return items or []
    is_admin = viewer_role == 'admin'
    mine = visible_org_ids({'role': viewer_role, 'id': viewer_id}) if viewer_id else set()
    public = owner_location_public(owner.id)
    out = []
    for item in items:
        if item.get('org_visibility') == 'internal' and item.get('org_id') not in mine and not is_admin:
            continue
        # Unveroeffentlichte nur fuer die Person selbst (2026-10-22: standen fuer alle im Profil, ausgegraut)
        if item.get('is_active') is False and not (can_see_address or is_admin):
            continue
        out.append(public_view(item, can_see_address or is_admin, public))
    # Angeheftete zuerst (core/listing_promo.py), dann neueste
    out.sort(key=lambda i: (i.get('pinned_at') is None, -(i.get('id') or 0)))
    return out


def owner_list_items(viewer_id, viewer_role, *, has_drivers_license=False, has_car=False, limit=None, offset=0, with_equipment=True):
    """Anbieter-Konten fuer Listen (GET /equipment_owners, GET /people), schon fuer DIESEN Betrachter geschwaerzt.
    limit=None = alle (GET /people filtert und blaettert selbst).
    with_equipment=False (GET /people, seit 29.10. F141): ohne die verschachtelten Anzeigen -- die Personen-Liste zeigt sie nie, und jede
    Anzeige zog ~14 Nachlade-Abfragen nach sich (307 Abfragen fuer 12 Personen)."""
    # 'stripe_id' und 'owner_skills' fehlten hier -- PeopleList.jsx kann Owner ohne
    # stripe_id nicht von Usern unterscheiden (navigiert dann faelschlich zu
    # /user/profile/<id> statt /equipment_owner/<id>) und ohne owner_skills tauchen
    # Owner nie in der Skill-/Kategorie-Filterung auf.
    from core.system_accounts import real_people_filter
    owner_query = EquipmentOwner.query.filter(real_people_filter()).filter(  # ohne System-Konten + geloeschte Konten
        EquipmentOwner.is_profile_active == True,
        EquipmentOwner.anonymized_at.is_(None),
        EquipmentOwner.deletion_requested_at.is_(None),
    )
    # Mobilitaets-Filter -- siehe ausfuehrliche Begruendung bei routes/users.user_list_items, gleiches Prinzip.
    if has_drivers_license:
        owner_query = owner_query.filter(EquipmentOwner.has_drivers_license == True)
    if has_car:
        owner_query = owner_query.filter(EquipmentOwner.has_car == True)
    owner_query = owner_query.order_by(EquipmentOwner.id)
    rows = owner_query.limit(limit).offset(offset).all() if limit else owner_query.all()
    equip_owners = []
    for owner in rows:
        fields = ('id', 'profession', 'email', 'address', 'country', 'postal_code',
                  'state', 'address_line_2', 'city', 'firstName', 'lastName',
                  'phone', 'profileImage', 'stripe_id', 'last_login_at',
                  'owner_skills', 'owner_skills.skill', 'owner_skills.experience_level',
                  'has_car', 'has_drivers_license', 'mobility_visibility')
        item = owner.to_dict(only=fields + (('equipment',) if with_equipment else ()))
        if with_equipment:
            item['equipment'] = public_equipment(item.get('equipment'), owner, viewer_id, viewer_role)
        equip_owners.append(item)

    equip_owners = redact_contact_fields_bulk(
        equip_owners, id_key='id', is_owner_target=True, viewer_id=viewer_id, viewer_role=viewer_role
    )
    if has_drivers_license:
        equip_owners = [o for o in equip_owners if o.get('has_drivers_license') is True]
    if has_car:
        equip_owners = [o for o in equip_owners if o.get('has_car') is True]
    return attach_linked_account_ids(equip_owners, source_is_owner=True)


class EquipmentOwners(Resource):
    decorators = [limiter.limit("30 per minute")]  # Anti-Scraping + Anti-Spam-Signup

    def get(self):
        page = request.args.get('page', 1, type=int)
        # 300 statt 100: bei ungefiltertem Fetch+Frontend-Filter verschwanden Eintraege jenseits Seite 1 sonst lautlos.
        # Die Personen-Liste nutzt seit 2026-10-29 GET /people (Suche + Seiten auf dem Server, routes/people.py).
        per_page = min(request.args.get('per_page', 50, type=int), 300)
        viewer = get_optional_viewer()
        if not viewer[0]:   # Alt-Weg, von der Oberflaeche nicht benutzt: nur mit Login, Gaeste nutzen GET /people (F132, 29.10.)
            return make_response({"error": "Bitte melde dich an, um die Liste zu sehen."}, 401)
        owners = owner_list_items(*viewer, has_drivers_license=request.args.get('has_drivers_license') == 'true',
                                  has_car=request.args.get('has_car') == 'true', limit=per_page, offset=(page - 1) * per_page)
        return make_response(owners, 200)
    
    # POST (Registrierung nur als Anbieter:in, EquipMe-Rest) entfernt 2026-10-21 (Entscheidung Gruender, GESAMTPRUEFUNG F20):
    # die Oberflaeche nutzte ihn nicht mehr -- Anbieter-Konten entstehen beim ersten "Anzeige aufgeben" (UserBecomeOwner).
    # Der offene Weg umging Eltern-Zustimmung und Altersregeln des Nutzerkontos.

api.add_resource(EquipmentOwners, '/equipment_owners')

#Get a specific owner of an equipment.
class EquipmentOwnerById(Resource):

    #succesfully GET OWNER by ID
    def get(self, id):
        equip_owner = EquipmentOwner.query.filter(EquipmentOwner.id == id).first()

        if equip_owner:
            viewer_id, viewer_role = get_optional_viewer()
            if is_hidden_pending_deletion(equip_owner) and not can_view_hidden_account(equip_owner, 'owner', viewer_id, viewer_role):
                return make_response({"error": "Anbieter-Konto nicht gefunden"}, 404)

            # Profilaufruf-Zaehler (Nutzerfeedback 2026-09-29) -- eigene Aufrufe (auch
            # ueber den verknuepften Shadow-User-Account) zaehlen bewusst nicht mit.
            is_self_view = (
                (viewer_role == 'owner' and viewer_id == equip_owner.id) or
                (viewer_role == 'user' and viewer_id and equip_owner.email_hash and User.query.get(viewer_id) and
                 User.query.get(viewer_id).email_hash == equip_owner.email_hash) or
                viewer_role == 'admin'
            )
            if not is_self_view:
                equip_owner.profile_view_count = (equip_owner.profile_view_count or 0) + 1
                db.session.commit()

            is_authenticated = viewer_id is not None
            is_collaborator = is_profile_collaborator(
                target_owner_id=equip_owner.id, viewer_id=viewer_id, viewer_role=viewer_role
            )
            # Eigenes Profil ungeschwaerzt -- siehe UserByID.get (routes/users.py).
            data = equip_owner.to_dict() if is_self_view else redact_contact_fields(
                equip_owner.to_dict(), is_authenticated=is_authenticated, is_collaborator=is_collaborator
            )
            # profile_view_count ist bewusst NUR fuer die Person selbst (bzw. Admin) sichtbar.
            if not is_self_view:
                data.pop('profile_view_count', None)
            # Anzeigen im Profil: gleiche Karten-/Adress-Regel wie GET /equipment (2026-10-07)
            data['equipment'] = public_equipment(data.get('equipment'), equip_owner, viewer_id, viewer_role,
                                                 can_see_address=is_self_view)
            # Shadow-Owner-Verknuepfung (siehe attach_linked_account_ids) -- OwnerDisplay.jsx
            # leitet bei gesetztem linked_user_id direkt auf das vereinheitlichte
            # User-Profil weiter, statt ein getrenntes Owner-Profil zu zeigen.
            if equip_owner.email_hash:
                linked_user = User.query.filter(User.email_hash == equip_owner.email_hash).first()
                if linked_user:
                    data['linked_user_id'] = linked_user.id
            # System-Konten (core/system_accounts.py): keine Person -- keine Abzeichen, Kennzahlen, Bewertungen
            from core.system_accounts import system_kind
            kind = system_kind(equip_owner)
            if kind:
                data['system_kind'] = kind
                for key in ('review', 'owner_skills', 'email', 'phone', 'address', 'address_line_2', 'postal_code'):
                    data.pop(key, None)
                if kind == 'org':
                    from models import Organization
                    org = Organization.query.filter_by(owner_account_id=equip_owner.id).first()
                    data['org_slug'] = org.slug if org else None
                else:
                    from models import CommunityEdit
                    places = [e for e in (data.get('equipment') or []) if e.get('is_active') is not False]
                    edits = CommunityEdit.query.filter(CommunityEdit.status.in_(('accepted', 'modified'))).all()
                    data['community_stats'] = {'places': len(places), 'edits': len(edits),
                                               'contributors': len({(e.proposer_type, e.proposer_id) for e in edits})}
                return make_response(data, 200)
            data['response_stats'] = compute_owner_response_stats(equip_owner.id)
            data['work_stats'] = work_stats(person_keys('owner', equip_owner.id))
            data['rental_stats'] = rental_stats(person_keys('owner', equip_owner.id))  # siehe UserByID.get
            data['guild'] = guild_badges(person_keys('owner', equip_owner.id))
            from core.verification import badge as verification_badge
            data['verification'] = verification_badge('owner', equip_owner.id)
            # Bewertungen: Doppelblind + Kritik privat (core/ratings.py redact_reviews, 2026-10-06)
            data['review'] = redact_reviews(data.get('review'), received_type='user',
                                            viewer='admin' if viewer_role == 'admin' else 'self' if is_self_view else 'other')
            return make_response(data, 200)
        else:
            response = make_response({
            "error": "Anbieter-Konto nicht gefunden"
            }, 404)
            return response

    #PATCH OWNER by ID -- DONE
    @jwt_required()
    def patch(self, id):
        # Nur der Account-Inhaber selbst darf sein Profil aendern --
        # vorher komplett ungeschuetzt: jeder, auch nicht eingeloggt, konnte per
        # PATCH /equipment_owner/<id> fremde Profile aendern und sogar per
        # {"password": "..."} ohne Kenntnis des alten Passworts fremde Accounts uebernehmen.
        # 2026-10-16: nur noch die Person selbst, auch nicht Admins (core/profile_fields.py).
        identity = get_current_user_identity()
        if not is_account_holder(identity, 'owner', id):
            return make_response({"error": "Keine Berechtigung für dieses Profil"}, 403)

        equip_owner = EquipmentOwner.query.filter(EquipmentOwner.id == id).first()
        if equip_owner:
            try:
                data = request.get_json() or {}
                # E-Mail nur mit Passwort und Bestaetigungslink (core/email_change.py), siehe UserByID.patch.
                email_error, new_email = check_email_change(equip_owner, data)
                if email_error:
                    return make_response(*email_error)
                # 2026-09-21 KRITISCH gefixt: gleiches Problem wie bei UserByID.patch()
                # (siehe Kommentar dort) -- allowed war jede Spalte, inkl. _password_hash/
                # email_verified_at/is_profile_active/stripe_id. stripe_id zusaetzlich
                # blockiert: darf nur ueber den Stripe-Onboarding-Flow gesetzt werden,
                # nicht per direktem Profil-PATCH.
                allowed = {c.key for c in equip_owner.__table__.columns} - PROFILE_PATCH_BLOCKED
                # Passwortaenderung NUR ueber OwnerPasswordChange (prueft das alte Passwort) --
                # ein 'password'-Key hier wird bewusst ignoriert statt akzeptiert.
                for key in data:
                    if key == 'password':
                        continue
                    elif key == 'date_of_birth':
                        birth_date_str = data.get('date_of_birth') or ''
                        if birth_date_str:
                            try:
                                equip_owner.date_of_birth = parse_day(birth_date_str)
                            except ValueError:
                                pass
                        else:
                            equip_owner.date_of_birth = None
                    elif key in allowed and patch_value_allowed(key, data[key], equip_owner.__table__.columns[key]):
                        setattr(equip_owner, key, clean_value(key, data[key])[1])   # z. B. Datum-Text -> Datum (Verfuegbarkeit)
                sync_person(equip_owner)   # Nutzerkonto derselben Person mitziehen (core/sessions.py)
                db.session.commit()

                body = equip_owner.to_dict()
                if new_email:
                    start_email_change(equip_owner, new_email)
                    body['email_change_pending'] = new_email
                response = make_response(body, 202)
                return response
            except ValueError:
                return make_response({"error": "Bitte prüfe deine Angaben"}, 400)
        else:
            response = make_response({
            "error": "Anbieter-Konto nicht gefunden"
            }, 404)
            return response
        
    # DELETE OWNER by ID -- Art. 17 DSGVO, gleiche Logik wie UserByID.delete.
    # 2026-09-25 gefunden: vorher UNBEDINGTER stripe.Account.delete(equip_owner.stripe_id)
    # -- ohne try/except, sogar wenn stripe_id None war (garantierter Crash) oder
    # der Stripe-Account noch ein Guthaben/offene Auszahlungen hatte (Stripe lehnt
    # das dann ab, ebenfalls ungefangen). Jetzt Teil von anonymize_account(): nur
    # wenn wirklich final geloescht wird, mit stripe_id-Check und try/except.
    @jwt_required()
    def delete(self, id):
        # 2026-10-16: nur die Person selbst. Admins loeschen ueber /admin/owner/<id> (Super-Admin + Protokoll).
        identity = get_current_user_identity()
        if not is_account_holder(identity, 'owner', id):
            return make_response({"error": "Keine Berechtigung für dieses Profil"}, 403)

        equip_owner = EquipmentOwner.query.filter(EquipmentOwner.id == id).first()
        if equip_owner:
            # Passwort (+ Zwei-Faktor-Code) bestaetigen -- unwiderruflich (core/sessions.confirm_identity)
            problem = confirm_identity(equip_owner, 'owner', request.get_json(silent=True))
            if problem:
                return make_response(*problem)
            from core.orgs import founder_block   # Gruender:in einer Institution: erst uebergeben/aufloesen
            blocked = founder_block('owner', id)
            if blocked:
                return make_response({"error": blocked}, 409)
            result, _ = request_account_deletion(equip_owner, 'owner')
            db.session.commit()
            return make_response(result, 200)
        else:
            response = make_response({
            "error": "Anbieter-Konto nicht gefunden"
            }, 404)
            return response

api.add_resource(EquipmentOwnerById, '/equipment_owner/<int:id>')

class EquipmentAddressSync(Resource):
    """Adresse einer Anzeige auf alle (oder ausgewaehlte) anderen Anzeigen desselben
    Anbieters uebertragen (Nutzerfeedback 2026-09-29: "wenn man bei einem Equipment
    die neue Adresse fuer alle anderen Equipments uebernehmen" moechte, mit
    Ausnahme-Moeglichkeit). Body: {address, address_line_2, city, state, postal_code,
    exclude_equipment_ids: [...]}."""
    @jwt_required()
    def post(self, owner_id):
        identity = get_current_user_identity()
        if not identity_manages_owner_account(identity, owner_id):
            return make_response({"error": "Keine Berechtigung für diesen Anbieter-Account"}, 403)

        data = request.get_json(silent=True) or {}
        raw_ids = data.get('exclude_equipment_ids')
        exclude_ids = {i for i in (raw_ids if isinstance(raw_ids, list) else []) if isinstance(i, int) and not isinstance(i, bool)}
        # Laengen wie im Profil (core/profile_fields.TEXT_LIMITS, 2026-10-21)
        address_fields = {
            k: clean_value(k, data.get(k))[1] for k in ('address', 'address_line_2', 'city', 'state', 'postal_code')
            if k in data
        }
        if not address_fields:
            return make_response({"error": "Keine Adressfelder übergeben"}, 400)
        if not all(is_text_like(data[k]) for k in address_fields):   # Liste/Objekt/true wurde als "[1]" auf alle Anzeigen geschrieben (F233)
            return make_response({"error": "Bitte nur Text eingeben."}, 400)

        # Community-Drehorte nie mitnehmen (2026-10-21): sie gehoeren der Community, ihre Adresse + Koordinaten sind
        # ein oeffentlicher Ort -- vorher ueberschrieb "fuer alle Anzeigen uebernehmen" auch sie mit der Wohnadresse.
        query = Equipment.query.filter(Equipment.owner_id == owner_id, Equipment.is_community_owned.isnot(True))
        targets = query.filter(~Equipment.id.in_(exclude_ids)).all() if exclude_ids else query.all()

        for eq in targets:
            for field, value in address_fields.items():
                setattr(eq, field, value)
        db.session.commit()
        return make_response({"ok": True, "updated": len(targets)}, 200)

api.add_resource(EquipmentAddressSync, '/equipment_owner/<int:owner_id>/sync-address')

class OwnerSkillsResource(Resource):
    @jwt_required()
    def post(self, owner_id, skill_id=None):   # skill_id: zweiter Pfad gehoert DELETE (vorher 500)
        """Add a skill to an owner"""
        # 2026-10-06: fehlende Berechtigungspruefung ergaenzt (wie bei Nutzer-Skills)
        if not identity_manages_owner_account(get_current_user_identity(), owner_id):
            return {'error': 'Du kannst nur deine eigenen Skills ändern'}, 403
        from core.skills import add_skill
        us, error = add_skill('owner', owner_id, request.get_json(silent=True))
        if error:
            return {'error': error[0]}, error[1]
        try:
            from core.saved_searches import on_new_skill
            skill = us.skill
            category = skill.skill_category.name if skill and skill.skill_category else None
            owner = EquipmentOwner.query.get(owner_id)
            if owner and skill:
                on_new_skill(owner, 'owner', skill.name, category, person_keys('owner', owner_id))
        except Exception as exc:  # noqa: BLE001
            db.session.rollback()
            print(f'Gespeicherte Suchen (Skill): {exc}')
        return us.to_dict(), 201

    @jwt_required()
    def delete(self, owner_id, skill_id=None):
        """Remove a skill from an owner"""
        if not identity_manages_owner_account(get_current_user_identity(), owner_id):
            return {'error': 'Du kannst nur deine eigenen Skills ändern'}, 403
        if skill_id is None:
            return {'error': 'Welcher Skill?'}, 400
        try:
            us = UserSkill.query.filter_by(owner_id=owner_id, skill_id=skill_id).first()
            if not us:
                return {'message': 'Fähigkeit nicht gefunden'}, 404

            db.session.delete(us)
            db.session.commit()
            return {'message': 'Fähigkeit entfernt'}, 200
        except Exception:  # noqa: BLE001
            db.session.rollback()
            return {'error': 'Skill konnte nicht entfernt werden'}, 500

api.add_resource(OwnerSkillsResource,
    '/owners/<int:owner_id>/skills',
    '/owners/<int:owner_id>/skills/<int:skill_id>'
)

class OwnerAppScore(Resource):
    def get(self, owner_id):
        """Punkte (Community Score) fuer das Abzeichen im Profil -- nur die Zahlen (2026-10-21). Vorher kam
        AppScore.to_dict() mit der ganzen Person samt Anzeigen, Gespraechen und privaten Adressen; ein GET legte
        ausserdem fuer jede beliebige Nummer eine Zeile an."""
        account = EquipmentOwner.query.get(owner_id)
        if not account:
            return {'error': 'Nicht gefunden'}, 404
        score = account.app_score
        fields = ('total_score', 'equipment_shared_count', 'equipment_rented_count', 'reviews_given_count',
                  'positive_reviews_received', 'helpful_actions_count', 'community_contributions')
        return {f: (getattr(score, f) or 0) if score else 0 for f in fields}, 200

api.add_resource(OwnerAppScore, '/owners/<int:owner_id>/app_score')
