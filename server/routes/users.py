"""Nutzer-Konten: Liste/Profil, Urlaub, Bewertungs-Kennzahl, Skills, App-Score, 'Anzeige aufgeben' (Shadow-Owner), Personen-Suche, Kollaborateure. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
from config import api, db, limiter
from core.account_deletion import can_view_hidden_account, is_hidden_pending_deletion, request_account_deletion
from core.email_change import check_email_change, is_valid_email, normalize_email, start_email_change
from core.textfold import contains
from core.sessions import confirm_identity, sync_person
from core.identity import get_current_user_identity, get_optional_viewer
from core.mail import create_verification_token, send_verification_email
from core.privacy import attach_linked_account_ids, redact_contact_fields, redact_contact_fields_bulk
from core.profile_fields import PROFILE_PATCH_BLOCKED, TEXT_LIMITS, clean_value, is_account_holder, is_text_like, patch_value_allowed
from core.uploads import OWN_IMAGE_ERROR, is_own_image_url
from core.badges import guild_badges
from core.collaborators import person_keys, rental_stats, work_stats
from core.project_access import is_profile_collaborator
from core.ratings import calculate_rating, redact_reviews
import re
from datetime import datetime
from encryption import hmac_email
from flask import make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource
from models import (
    EquipmentOwner,
    Review,
    User,
    UserSkill,
)
from sqlalchemy.exc import IntegrityError
from core.inputs import clean_text, parse_day
# --- Ende Importe ---


# Registrierung antwortet IMMER gleich (F143, 30.10.2026): ob die Adresse schon ein Konto hat, erfaehrt nur, wer das Postfach liest.
# Neue Adresse: Bestaetigungs-Mail. Bekannte Adresse: Hinweis-Mail "du hast schon ein Konto" (hoechstens 2 je Adresse und Tag).
NEUTRAL_SIGNUP = {"message": "Wir haben dir eine E-Mail geschickt."}
MAX_SIGNUP_AGE = 120   # "1900-01-01" ist ein Tippfehler (Feld-Sonde 7.11.2026, F234); das Formular bietet Jahre bis ca. 100 zurueck an


def _neutral_signup_response(existing):
    from config import limiter
    from core.mail import send_already_registered_email
    from limits import parse
    from routes.auth import _DUMMY_ACCOUNT
    _DUMMY_ACCOUNT.authenticate('crewkit-gleiche-rechenzeit')   # neue Konten kosten ein bcrypt-Hashing: gleiche Antwortzeit
    try:
        if limiter.limiter.hit(parse('2 per day'), 'doppelte-registrierung', existing.email_hash):
            send_already_registered_email(existing.email, existing.firstName)
    except Exception as exc:  # noqa: BLE001
        print(f"Hinweis-Mail bei doppelter Registrierung fehlgeschlagen: {type(exc).__name__}")
    return make_response(NEUTRAL_SIGNUP, 201)


def user_list_items(viewer_id, viewer_role, *, has_drivers_license=False, has_car=False, limit=None, offset=0):
    """Nutzer:innen fuer Listen (GET /users, GET /people), schon fuer DIESEN Betrachter geschwaerzt.
    limit=None = alle (GET /people filtert und blaettert selbst)."""
    # Schwere, fuer Listen-Ansichten ungenutzte Relationships ausschliessen -- ohne
    # das war die Antwort >4MB fuer nur 12 Nutzer (review/cart/agreements kaskadieren
    # rekursiv in andere volle User-/Owner-Objekte), verantwortlich fuer sehr lange
    # Ladezeiten auf /people. Kein Konsument von GET /users nutzt diese Felder.
    list_exclusions = (
        '-_password_hash', '-review', '-cart', '-orders', '-payment_record',
        '-user_favorite', '-owner_favorite', '-user_inboxes', '-feedback_submissions',
    )
    # Geloeschte (anonymisierte) Konten und Konten mit beantragter Loeschung gehoeren
    # nicht in die Personen-Liste (2026-10-01: "Geloeschter Nutzer" tauchte als Karte auf;
    # das Einzelprofil versteckte sie laengst, siehe is_hidden_pending_deletion).
    query = User.query.filter(
        User.is_admin != True,
        User.is_profile_active == True,
        User.anonymized_at.is_(None),
        User.deletion_requested_at.is_(None),
        # Adresse nie bestaetigt (2026-11-06): noch keine Person fuer andere -- jemand kann sich mit fremdem Namen und fremder Adresse
        # anmelden; ohne Bestaetigung (Login gesperrt) soll das nirgends erscheinen. Nach 37 Tagen loescht der Nachtjob solche Konten.
        User.email_verified_at.isnot(None),
    )
    # Mobilitaets-Filter (Nutzerfeedback 2026-09-30): DB-seitig vorfiltern ist fuer
    # sich genommen unbedenklich (verlaesst den Server nicht) -- die eigentliche
    # Privacy-Frage ist, ob das ERGEBNIS jemanden preisgibt, der/die das Feld vor
    # DIESEM Betrachter eigentlich verbirgt. Deshalb unten nach der Redaktion nochmal
    # gefiltert: wer redaktiert (None) wurde, fliegt aus einem gefilterten Ergebnis
    # komplett raus, statt nur die Badge zu verstecken -- sonst wuerde die bloße
    # Anwesenheit in der Liste die Information trotzdem verraten.
    if has_drivers_license:
        query = query.filter(User.has_drivers_license == True)
    if has_car:
        query = query.filter(User.has_car == True)
    rows = query.order_by(User.id).limit(limit).offset(offset).all() if limit else query.order_by(User.id).all()
    users = [user.to_dict(rules=list_exclusions) for user in rows]
    users = redact_contact_fields_bulk(
        users, id_key='id', is_owner_target=False, viewer_id=viewer_id, viewer_role=viewer_role
    )
    if has_drivers_license:
        users = [u for u in users if u.get('has_drivers_license') is True]
    if has_car:
        users = [u for u in users if u.get('has_car') is True]
    return attach_linked_account_ids(users, source_is_owner=False)


class Users(Resource):
    decorators = [limiter.limit("30 per minute")]  # Anti-Scraping + Anti-Spam-Signup
    # Registrieren zusaetzlich streng (2026-10-19): vorher 30 neue Konten pro Minute und IP moeglich
    method_decorators = {'post': [limiter.limit("10 per hour")]}

    def get(self):
        page = request.args.get('page', 1, type=int)
        # 300 statt 100: bei ungefiltertem Fetch+Frontend-Filter verschwanden Eintraege jenseits Seite 1 sonst lautlos.
        # Die Personen-Liste nutzt seit 2026-10-29 GET /people (Suche + Seiten auf dem Server, routes/people.py).
        per_page = min(request.args.get('per_page', 50, type=int), 300)
        viewer = get_optional_viewer()
        if not viewer[0]:   # Alt-Weg, von der Oberflaeche nicht benutzt: nur mit Login, Gaeste nutzen GET /people (Seiten, 60/Min.; F132, 29.10.)
            return make_response({"error": "Bitte melde dich an, um die Liste zu sehen."}, 401)
        users = user_list_items(*viewer, has_drivers_license=request.args.get('has_drivers_license') == 'true',
                                has_car=request.args.get('has_car') == 'true', limit=per_page, offset=(page - 1) * per_page)
        return make_response(users, 200)

    def post(self):
        data = request.get_json(silent=True) or {}
        # Textfelder kuerzen/saeubern wie im Profil (core/profile_fields.TEXT_LIMITS, 2026-10-21)
        for key in TEXT_LIMITS:
            if key in data:
                if not is_text_like(data[key]):   # vorher wurde `{"a": 1}` als Vorname "{'a': 1}" gespeichert (F233)
                    return make_response({"error": "Bitte nur Text eingeben."}, 400)
                data[key] = clean_value(key, data[key])[1]
        if not data.get('firstName'):
            return make_response({"error": "Bitte gib deinen Vornamen ein."}, 400)
        # Wie im Formular (lastName verlangt, PLZ ^[0-9]{5}$): vorher legte ein Skript Konten ohne Nachnamen und mit PLZ "abc"/leer an (F234)
        if not data.get('lastName'):
            return make_response({"error": "Bitte gib deinen Nachnamen ein."}, 400)
        if not re.fullmatch(r'[0-9]{5}', data.get('postal_code') or '', re.ASCII):
            return make_response({"error": "Bitte gib eine gültige Postleitzahl mit 5 Ziffern ein."}, 400)
        data['email'] = normalize_email(clean_text(data.get('email')))
        if not is_valid_email(data['email']):
            return make_response({"error": "Bitte gib eine gültige E-Mail-Adresse ein."}, 400)
        try:
            # Honeypot-Feld: Menschen lassen es leer — Bots füllen es aus
            if data.get('website'):
                return make_response({"error": "Ungültige Anfrage."}, 400)

            # Rechtliche Zustimmungen prüfen
            if not data.get('accepted_terms'):
                return make_response({"error": "AGB müssen akzeptiert werden."}, 400)
            if not data.get('accepted_disclaimer'):
                return make_response({"error": "Haftungsausschluss muss akzeptiert werden."}, 400)
            if not is_own_image_url(data.get('profileImage')):   # nur eigene Uploads (core/uploads.py)
                return make_response({"error": OWN_IMAGE_ERROR}, 400)

            birth_date_str = data['date_of_birth']
            birth_date = parse_day(birth_date_str)

            # Alterscheck: Über-18-Bestätigung nur Pflicht wenn tatsächlich 18+
            from helpers import calculate_age
            age = calculate_age(birth_date)
            if age > MAX_SIGNUP_AGE:
                return make_response({"error": "Bitte prüfe dein Geburtsdatum."}, 400)
            if age >= 18 and not data.get('is_over_18_confirmed'):
                return make_response({"error": "Altersbestätigung erforderlich."}, 400)
            # Altersregeln (2026-10-06, core/age.py): unter 14 kein eigenes Konto, 14-17 nur mit Eltern
            if age < 14:
                return make_response({"error": "Unter 14 Jahren geht CrewKit nur zusammen mit deinen Eltern "
                                               "(Eltern-Konto, kommt bald). Bitte frag deine Eltern."}, 400)
            parent_email = clean_text(data.get('parent_email'))
            if age < 18:
                if '@' not in parent_email or parent_email.lower() == clean_text(data.get('email')).lower():
                    return make_response({"error": "Bitte gib die E-Mail-Adresse eines Elternteils an (nicht deine eigene)."}, 400)

            # Passwort-Regel auf dem Server (core/passwords.py, 2026-10-16) -- vorher nur im Browser
            from core.passwords import password_problem
            pw_problem = password_problem(data.get('password'), data.get('email'), (data.get('firstName'), data.get('lastName')))
            if pw_problem:
                return make_response({"error": pw_problem}, 400)

            # E-Mail-Eindeutigkeit: dieser Check gibt die freundliche Fehlermeldung; der
            # DB-Unique-Index auf email_hash (siehe models.py) ist das Sicherheitsnetz gegen die
            # Race Condition, wenn zwei Signups mit derselben E-Mail exakt gleichzeitig ankommen.
            existing = User.query.filter(User.email_hash == hmac_email(data['email'])).first()
            if existing:
                return _neutral_signup_response(existing)

            #need a way to attach to rental agreement
            new_user = User(
                firstName = data['firstName'],
                lastName = data['lastName'],
                date_of_birth = birth_date,
                email = data['email'],
                _password_hash = data['password'],
                phone = data.get('phone', ''),
                country = data.get('country', ''),
                state = data.get('state', ''),
                city = data.get('city', ''),
                address = data.get('address', ''),
                address_line_2 = data.get('address_line_2', ''),
                postal_code = data['postal_code'],
                profession = data.get('profession', ''),
                profileImage = data.get('profileImage', ''),
                bio = data.get('bio', ''),
                usage_purposes = data.get('usage_purposes', ''),
                accepted_terms_at = datetime.utcnow(),
                accepted_disclaimer_at = datetime.utcnow(),
                has_liability_insurance = bool(data.get('has_liability_insurance', False)),
                is_over_18_confirmed = bool(data.get('is_over_18_confirmed', False)),
            )
            if data.get('ref'):   # Einladung (routes/listing_extras.py)
                from routes.listing_extras import user_from_code
                inviter = user_from_code(data.get('ref'))
                if inviter and User.query.get(inviter):
                    new_user.referred_by = inviter

            db.session.add(new_user)

            new_user.password_hash = new_user._password_hash

            db.session.commit()

            if age < 18:
                # Zustimmung der Eltern anfragen (E-Mail mit Link, core/age.py)
                try:
                    from core.age import request_consent
                    request_consent(new_user, parent_email, 'account')
                    db.session.commit()
                except Exception as e:  # noqa: BLE001
                    db.session.rollback()
                    print(f"Eltern-Zustimmung beim Signup fehlgeschlagen: {e}")

            # E-Mail-Verifizierung anstossen -- schlaegt best-effort fehl, blockiert
            # den Signup aber nie (gleiches Resilienz-Prinzip wie beim Stripe-Onboarding).
            try:
                vt = create_verification_token(
                    user_id=new_user.id, purpose='email_verify', target_value=new_user.email,
                )
                send_verification_email(new_user.email, vt.raw_token, new_user.firstName)
            except Exception as e:
                print(f"Verifizierungs-Mail beim User-Signup fehlgeschlagen: {e}")

            return make_response(NEUTRAL_SIGNUP, 201)
        except ValueError:
            return make_response({"error": "Bitte prüfe deine Angaben (z. B. Geburtsdatum)."}, 400)
        except KeyError as e:
            labels = {'date_of_birth': 'Geburtsdatum', 'postal_code': 'Postleitzahl', 'password': 'Passwort',
                      'lastName': 'Nachname', 'email': 'E-Mail'}
            return make_response({"error": f"Bitte ausfüllen: {labels.get(e.args[0], e.args[0])}"}, 400)
        except IntegrityError:
            db.session.rollback()
            return make_response(NEUTRAL_SIGNUP, 201)

api.add_resource(Users, '/users')

class UserByID(Resource):

    #get one user by ID, may not even be necessary
    def get(self, id):
        user = User.query.filter(User.id == id).first()

        if user:
            # Admin-Profile sind nicht öffentlich zugänglich
            if user.is_admin:
                return make_response({"error": "Person nicht gefunden"}, 404)
            viewer_id, viewer_role = get_optional_viewer()
            # Loeschung beantragt, aber wegen offener Vorgaenge noch nicht final
            # -> nur noch fuer sich selbst, Admin und direkt betroffene Gegenpartei sichtbar.
            if is_hidden_pending_deletion(user) and not can_view_hidden_account(user, 'user', viewer_id, viewer_role):
                return make_response({"error": "Person nicht gefunden"}, 404)
            # Adresse nie bestaetigt (2026-11-06): fuer andere nicht da, nur die Moderation sieht das Konto
            if not user.email_verified_at and viewer_role != 'admin':
                return make_response({"error": "Person nicht gefunden"}, 404)

            # Profilaufruf-Zaehler (Nutzerfeedback 2026-09-29) -- eigene Aufrufe (auch
            # ueber den verknuepften Shadow-Owner-Account) zaehlen bewusst nicht mit.
            # user.email_hash muss gesetzt sein: sonst gaelte "None == None" als dieselbe Person.
            is_self_view = (
                (viewer_role == 'user' and viewer_id == user.id) or
                (viewer_role == 'owner' and viewer_id and user.email_hash and EquipmentOwner.query.get(viewer_id) and
                 EquipmentOwner.query.get(viewer_id).email_hash == user.email_hash) or
                viewer_role == 'admin'
            )
            if not is_self_view:
                user.profile_view_count = (user.profile_view_count or 0) + 1
                db.session.commit()

            is_authenticated = viewer_id is not None
            is_collaborator = is_profile_collaborator(
                target_user_id=user.id, viewer_id=viewer_id, viewer_role=viewer_role
            )
            # Das EIGENE Profil (auch ueber den verknuepften Shadow-Owner) wird nicht
            # geschwaerzt (Entscheidung 2026-09-30) -- vorher sah man z.B. die eigene auf
            # "privat" gestellte Telefonnummer selbst nicht. Was ANDERE davon sehen, zeigt
            # UserProfile.jsx per Sichtbarkeits-Hinweis direkt neben jedem Feld.
            data = user.to_dict() if is_self_view else redact_contact_fields(
                user.to_dict(), is_authenticated=is_authenticated, is_collaborator=is_collaborator
            )
            # profile_view_count ist bewusst NUR fuer die Person selbst (bzw. Admin) sichtbar --
            # gleiche Begruendung wie bei Equipment.view_count oben.
            if not is_self_view:
                data.pop('profile_view_count', None)
            # Shadow-Owner-Verknuepfung (siehe attach_linked_account_ids) -- UserProfile.jsx
            # zeigt bei gesetztem linked_owner_id zusaetzlich die Equipment-Anzeigen dieser
            # Person an, damit ein Besucher nicht auf ein getrenntes Owner-Profil muss.
            # Profil-Statistik "hat bei X Projekten / Y Drehtagen mit Z Leuten gearbeitet"
            # (nur Zahlen, fuer alle sichtbar -- siehe core/collaborators.py work_stats)
            data['work_stats'] = work_stats(person_keys('user', user.id))
            data['rental_stats'] = rental_stats(person_keys('user', user.id))
            # Gilden-Abzeichen (core/badges.py) -- gleiche Sichtbarkeit wie die Statistik
            data['guild'] = guild_badges(person_keys('user', user.id))
            from core.verification import badge as verification_badge
            data['verification'] = verification_badge('user', user.id)   # nur ob/bis wann, keine Daten
            # Bewertungen: Doppelblind + Kritik privat (core/ratings.py redact_reviews, 2026-10-06)
            data['review'] = redact_reviews(data.get('review'), received_type='owner',
                                            viewer='admin' if viewer_role == 'admin' else 'self' if is_self_view else 'other')
            if user.email_hash:
                linked_owner = EquipmentOwner.query.filter(EquipmentOwner.email_hash == user.email_hash).first()
                if linked_owner:
                    data['linked_owner_id'] = linked_owner.id
            return make_response(data, 200)
        else:
            response = make_response({
            "error": "Person nicht gefunden"
            }, 404)
            return response

    #PATCH USER DONE
    @jwt_required()
    def patch(self, id):
        # Nur der Account-Inhaber selbst darf sein Profil aendern --
        # vorher komplett ungeschuetzt: jeder, auch nicht eingeloggt, konnte per
        # PATCH /user/<id> fremde Profile aendern und sogar per {"password": "..."}
        # ohne Kenntnis des alten Passworts fremde Accounts uebernehmen.
        # 2026-10-16: nur noch die Person selbst, auch nicht andere Admins (core/profile_fields.py).
        identity = get_current_user_identity()
        if not is_account_holder(identity, 'user', id):
            return make_response({"error": "Keine Berechtigung für dieses Profil"}, 403)

        user = User.query.filter(User.id == id).first()
        if user:
            try:
                data = request.get_json() or {}
                # E-Mail nur mit Passwort und Bestaetigungslink (core/email_change.py) -- vor allem
                # anderen pruefen, damit bei einem Fehler gar nichts gespeichert wird.
                email_error, new_email = check_email_change(user, data)
                if email_error:
                    return make_response(*email_error)
                # 2026-09-21 KRITISCH gefixt: allowed war zuvor JEDE Spalte der Tabelle,
                # inkl. is_admin/is_super_admin/_password_hash/email_verified_at/
                # is_profile_active. Jeder eingeloggte Nutzer konnte sich damit per
                # PATCH /user/<eigene_id> {"is_admin": true} selbst zum Admin machen --
                # live verifiziert und sofort gefixt. Diese Felder duerfen NUR ueber
                # die dedizierten, admin_required()-geschuetzten Endpoints (AdminUserDetail
                # etc.) oder die eigene Passwort-/Verifizierungs-Logik geaendert werden,
                # niemals ueber diesen allgemeinen Profil-PATCH -- auch nicht, wenn der
                # Aufrufer selbst Admin ist (der nutzt dafuer den Admin-Endpoint).
                allowed = {c.key for c in user.__table__.columns} - PROFILE_PATCH_BLOCKED
                # Passwortaenderung NUR ueber UserPasswordChange (prueft das alte Passwort) --
                # ein 'password'-Key hier wird bewusst ignoriert statt akzeptiert.
                for key in data:
                    if key == 'password':
                        continue
                    elif key == 'date_of_birth':
                        birth_date_str = data.get('date_of_birth') or ''
                        if birth_date_str:
                            try:
                                user.date_of_birth = parse_day(birth_date_str)
                            except ValueError:
                                pass
                        else:
                            user.date_of_birth = None
                    elif key in allowed and patch_value_allowed(key, data[key], user.__table__.columns[key]):
                        setattr(user, key, clean_value(key, data[key])[1])   # z. B. Datum-Text -> Datum (Verfuegbarkeit)
                sync_person(user)   # Anbieter-Konto derselben Person mitziehen (core/sessions.py)
                db.session.commit()

                body = user.to_dict()
                if new_email:
                    start_email_change(user, new_email)
                    body['email_change_pending'] = new_email
                response = make_response(body, 202)
                return response
            except ValueError as ve:
                # Log the error message and the data causing the error
                print(f"ValueError occurred: {ve}")
                return make_response({"error": ["Validation errors, check your input and try again", str(ve)]}, 400)

        else:
            response = make_response({
            "error": "Person nicht gefunden"
            }, 404)
            return response
        
    # DELETE USER -- Art. 17 DSGVO. Loescht NICHT mehr hart per db.session.delete()
    # (2026-09-25 gefunden: das riss ueber cascade="all, delete" u.a. Reviews MIT,
    # die ANDERE Personen ueber diesen Account geschrieben hatten -- man haette
    # sich per Selbstloeschung schlechte Bewertungen wegloeschen koennen). Siehe
    # request_account_deletion() oben: sofortige Anonymisierung ohne offene
    # Vorgaenge, sonst nur "versteckt" bis diese geklaert sind.
    @jwt_required()
    def delete(self,id):
        # 2026-10-16: nur die Person selbst. Admins loeschen ueber /admin/user/<id> (Super-Admin + Protokoll).
        identity = get_current_user_identity()
        if not is_account_holder(identity, 'user', id):
            return make_response({"error": "Keine Berechtigung für dieses Profil"}, 403)

        user = User.query.filter(User.id == id).first()
        if user:
            # Passwort (+ Zwei-Faktor-Code) bestaetigen -- unwiderruflich (core/sessions.confirm_identity)
            problem = confirm_identity(user, 'user', request.get_json(silent=True))
            if problem:
                return make_response(*problem)
            from core.orgs import founder_block   # Gruender:in einer Institution: erst uebergeben/aufloesen
            blocked = founder_block('user', id)
            if blocked:
                return make_response({"error": blocked}, 409)
            result, _ = request_account_deletion(user, 'user')
            db.session.commit()
            return make_response(result, 200)
        else:
            response = make_response({
            "error": "Person nicht gefunden"
            }, 404)
            return response

api.add_resource(UserByID, '/user/<int:id>')

class UserVacationToggle(Resource):
    @jwt_required()
    def patch(self, id):
        identity = get_current_user_identity()
        if identity['role'] != 'user' or identity['id'] != id:
            return make_response({"error": "Keine Berechtigung"}, 403)

        user = User.query.get(id)
        if not user:
            return make_response({"error": "Person nicht gefunden"}, 404)

        data = request.get_json(silent=True) or {}
        user.on_vacation = bool(data.get('on_vacation', not user.on_vacation))
        sync_person(user)   # Urlaub wirkt auf die Anzeigen (stehen am Anbieter-Konto) -- vorher ohne Wirkung
        db.session.commit()

        return make_response({
            "message": "Urlaubsmodus aktualisiert",
            "on_vacation": user.on_vacation
        }, 200)

api.add_resource(UserVacationToggle, '/user/<int:id>/vacation')

class UserRating(Resource):
    def get(self, id):
        user = User.query.get(id)
        if not user:
            return make_response({"error": "User nicht gefunden"}, 404)
        # NUR Bewertungen, die ÜBER diesen Nutzer geschrieben wurden.
        # Ein Review-Eintrag speichert beide Beteiligte (user_id UND owner_id);
        # 'reviewer_type' sagt, wer geschrieben hat. Ohne diesen Filter flossen
        # die Sterne, die der Nutzer SELBST anderen gegeben hat, in seine eigene
        # Bewertung ein -- wer streng bewertete, ruinierte seinen eigenen Ruf.
        reviews = Review.query.filter_by(user_id=id, reviewer_type='owner').all()
        rating = calculate_rating(reviews)
        return make_response(rating, 200)

api.add_resource(UserRating, '/user/<int:id>/rating')

def _may_edit_skills(user_id):
    identity = get_current_user_identity()
    if identity.get('role') == 'admin':
        return True
    return ('user', user_id) in person_keys(identity.get('role'), identity.get('id'))


def _notify_skill_searches(person, kind, user_skill):
    """Gespeicherte Personen-Suchen (core/saved_searches.py) -- Fehler hier nie nach aussen."""
    try:
        from core.saved_searches import on_new_skill
        skill = user_skill.skill
        category = skill.skill_category.name if skill and skill.skill_category else None
        if person and skill:
            on_new_skill(person, kind, skill.name, category, person_keys(kind, person.id))
    except Exception as exc:  # noqa: BLE001
        db.session.rollback()
        print(f'Gespeicherte Suchen (Skill): {exc}')


class UserSkillsResource(Resource):
    @jwt_required()
    def post(self, user_id, skill_id=None):   # skill_id: zweiter Pfad gehoert DELETE (vorher 500)
        """Add a skill to a user"""
        # 2026-10-06 gefunden: keine Berechtigungspruefung -- jedes Mitglied konnte bei
        # jeder Person Skills hinzufuegen/loeschen. Jetzt nur die Person selbst (beide Konten) + Admin.
        if not _may_edit_skills(user_id):
            return {'error': 'Du kannst nur deine eigenen Skills ändern'}, 403
        from core.skills import add_skill
        us, error = add_skill('user', user_id, request.get_json(silent=True))
        if error:
            return {'error': error[0]}, error[1]
        _notify_skill_searches(User.query.get(user_id), 'user', us)
        return us.to_dict(), 201

    @jwt_required()
    def delete(self, user_id, skill_id=None):
        """Remove a skill from a user"""
        if not _may_edit_skills(user_id):
            return {'error': 'Du kannst nur deine eigenen Skills ändern'}, 403
        if skill_id is None:
            return {'error': 'Welcher Skill?'}, 400
        try:
            us = UserSkill.query.filter_by(user_id=user_id, skill_id=skill_id).first()
            if not us:
                return {'message': 'Fähigkeit nicht gefunden'}, 404

            db.session.delete(us)
            db.session.commit()
            return {'message': 'Fähigkeit entfernt'}, 200
        except Exception:  # noqa: BLE001
            db.session.rollback()
            return {'error': 'Skill konnte nicht entfernt werden'}, 500

api.add_resource(UserSkillsResource,
    '/users/<int:user_id>/skills',
    '/users/<int:user_id>/skills/<int:skill_id>'
)

# /my/collaborators (MyCollaborators) liegt seit 2026-10-01 in routes/collaborations.py

# App Score Endpoints
class UserAppScore(Resource):
    def get(self, user_id):
        """Punkte (Community Score) fuer das Abzeichen im Profil -- nur die Zahlen (2026-10-21). Vorher kam
        AppScore.to_dict() mit der ganzen Person samt Anzeigen, Gespraechen und privaten Adressen; ein GET legte
        ausserdem fuer jede beliebige Nummer eine Zeile an."""
        account = User.query.get(user_id)
        if not account:
            return {'error': 'Nicht gefunden'}, 404
        score = account.app_score
        fields = ('total_score', 'equipment_shared_count', 'equipment_rented_count', 'reviews_given_count',
                  'positive_reviews_received', 'helpful_actions_count', 'community_contributions')
        return {f: (getattr(score, f) or 0) if score else 0 for f in fields}, 200

api.add_resource(UserAppScore, '/users/<int:user_id>/app_score')

# ======================== Shadow-Owner Brücke ========================
class UserBecomeOwner(Resource):
    @jwt_required()
    def post(self):
        """Auto-erstellt einen EquipmentOwner-Eintrag für einen User,
        damit dieser Equipment listen kann. Gibt die owner_id zurück."""
        data = request.get_json()
        user_id = data.get('user_id')

        identity = get_current_user_identity()
        if identity.get('role') != 'admin' and not (identity.get('role') == 'user' and identity.get('id') == user_id):
            return make_response({"error": "Du kannst das nur für dich selbst tun"}, 403)

        user = User.query.get(user_id)
        if not user:
            return make_response({"error": "User nicht gefunden"}, 404)

        # Doppelklick/zwei Tabs: beide fanden "noch keine Anbieter-Zeile" -- eine bekam IntegrityError (500) (race_check 6.11.2026)
        from core.booking_lock import take_write_lock
        take_write_lock()
        # Prüfe ob Shadow-Owner bereits existiert
        existing_owner = EquipmentOwner.query.filter_by(email_hash=hmac_email(user.email)).first()
        if existing_owner:
            return make_response({"owner_id": existing_owner.id}, 200)

        # Erstelle Shadow-Owner mit User-Daten
        new_owner = EquipmentOwner(
            firstName=user.firstName,
            lastName=user.lastName,
            date_of_birth=user.date_of_birth,
            country=user.country,
            state=user.state,
            city=user.city,
            address=user.address,
            address_line_2=getattr(user, 'address_line_2', ''),
            postal_code=user.postal_code,
            profession=user.profession,
            bio=user.bio,
            phone=user.phone,
            email=user.email,
            _password_hash=user._password_hash,
            profileImage=user.profileImage,
            # Eigene Profil-Einstellung uebernehmen (vorher fest True); massgeblich ist ohnehin die Einstellung
            # im Nutzerprofil, siehe core/place_details.owner_public_map (2026-10-21)
            location_public=bool(user.location_public),
        )
        db.session.add(new_owner)
        sync_person(user)
        db.session.commit()

        return make_response({"owner_id": new_owner.id}, 201)

api.add_resource(UserBecomeOwner, "/user/become_owner")

class UserShadowOwner(Resource):
    """GET /user/<id>/shadow_owner -- nur fuer sich selbst (oder Admin). Sagt, ob
    zu diesem User bereits ein Shadow-Owner-Account existiert (gleiche E-Mail,
    siehe UserBecomeOwner) und liefert dessen Anzeigen mit. 2026-09-27 gefunden:
    ein User, der per 'Anzeige aufgeben' zum ersten Mal automatisch einen Shadow-
    Owner bekommt, sah seine eigene Anzeige danach NIRGENDS in seinem eigenen
    ('user'-Rolle) Dashboard wieder -- "Meine Anzeigen" existierte nur fuer die
    'owner'-Rolle, die dieser Account aber nie explizit hat. Rein lesend, legt
    NICHTS an (anders als /user/become_owner)."""
    @jwt_required()
    def get(self, id):
        identity = get_current_user_identity()
        if identity.get('role') != 'admin' and not (identity.get('role') == 'user' and identity.get('id') == id):
            return make_response({"error": "Keine Berechtigung"}, 403)

        user = User.query.get(id)
        if not user:
            return make_response({"error": "User nicht gefunden"}, 404)

        owner = EquipmentOwner.query.filter_by(email_hash=hmac_email(user.email)).first()
        if not owner:
            return make_response({"exists": False}, 200)

        # 2026-09-30 gefunden: "if eq.is_active" liess unveroeffentlichte Anzeigen hier
        # komplett verschwinden -- fuer ein 'owner'-Rollen-Konto (currentUser.equipment,
        # ungefiltert) blieben sie dagegen sichtbar. Dieser Endpoint ist ausschliesslich
        # fuer die eigene Sicht gedacht (siehe Berechtigungspruefung oben), es gibt also
        # keinen Grund, hier ueberhaupt zu filtern -- Sichtbarkeit fuer ANDERE wird an
        # anderer Stelle (GET /equipment/<id>, GET /equipment) durchgesetzt.
        # '-owner' bewusst NICHT ausgeschlossen: ProductCard.jsx braucht
        # item.owner.linked_user_id fuer die eigene isOwn-Erkennung (z.B. fuer die
        # "ausgegraut aber anklickbar"-Darstellung unveroeffentlichter Anzeigen).
        # 2026-09-30 gefunden: to_dict() allein setzt dieses Feld aber NIE (es ist keine
        # Spalte, sondern wird sonst per attach_linked_account_ids nachgetragen) -- isOwn
        # war dadurch hier immer false, eigene versteckte Anzeigen im eigenen Dashboard
        # ausgegraut UND unanklickbar. Der Shadow-Owner gehoert per Definition zu genau
        # diesem User (gleiche E-Mail, siehe oben), daher direkt user.id eintragen.
        equipment = [eq.to_dict(rules=('-cart_item',)) for eq in owner.equipment]
        for eq_dict in equipment:
            if eq_dict.get('owner'):
                eq_dict['owner']['linked_user_id'] = user.id
        return make_response({
            "exists": True,
            "owner_id": owner.id,
            "equipment": equipment,
        }, 200)

api.add_resource(UserShadowOwner, "/user/<int:id>/shadow_owner")

class PeopleSearch(Resource):
    """Suche nach Personen (Users + Owners) für Crew-Zuweisung.
    Unterstuetzt BROWSEN nach Beruf (Parameter 'profession') -- dann muss man
    keinen Namen kennen. 'q' (Freitext) ist zusaetzlich moeglich. Nur mit Login (2026-10-21): vorher lieferte sie
    Gaesten volle Namen und Profilfotos (Personen-Suche nur in Projekten genutzt)."""
    @jwt_required()
    def get(self):
        q = request.args.get('q', '').strip().lower()
        profession = request.args.get('profession', '').strip().lower()

        # Ohne Namen UND ohne Berufsfilter nicht die ganze Datenbank ausschuetten.
        if len(q) < 2 and not profession:
            return make_response([], 200)

        def build_filters(Model):
            filters = []
            if len(q) >= 2:
                filters.append(db.or_(
                    contains(Model.firstName, q),
                    contains(Model.lastName, q),
                    contains(Model.profession, q),
                ))
            if profession:
                filters.append(contains(Model.profession, profession))
            # Wie in der Personen-Liste: keine geloeschten/inaktiven Konten, keine Admins
            # (2026-10-01: "Geloeschter Nutzer" und Admin-Konten waren hier findbar).
            filters += [Model.is_profile_active == True, Model.anonymized_at.is_(None),
                        Model.deletion_requested_at.is_(None)]
            if Model is User:
                filters.append(User.is_admin != True)
                filters.append(User.email_verified_at.isnot(None))   # Adresse nie bestaetigt: nicht findbar (2026-11-06, s. user_list_items)
            return filters

        results = []
        for Model, ptype in ((User, 'user'), (EquipmentOwner, 'owner')):
            query = Model.query.filter(*build_filters(Model))
            if Model is EquipmentOwner:   # keine System-Konten (Community, Institutionen)
                from core.system_accounts import real_people_filter
                query = query.filter(real_people_filter())
            people = query.limit(15).all()
            if Model is EquipmentOwner:
                # Personen mit Nutzer- UND Anbieter-Konto nur einmal zeigen (als Nutzer) --
                # Projekt-Rechte haengen am Konto, mit dem man sich anmeldet (= Nutzerkonto).
                hashes = [p.email_hash for p in people if p.email_hash]
                linked = {h for (h,) in db.session.query(User.email_hash).filter(User.email_hash.in_(hashes)).all()} if hashes else set()
                people = [p for p in people if p.email_hash not in linked]
            for p in people:
                results.append({
                    'id': p.id,
                    'type': ptype,
                    'name': f"{p.firstName} {p.lastName}",
                    'profession': p.profession or '',
                    'profileImage': p.profileImage,
                })

        results = results[:15]
        # Hinweis "laenger nicht angemeldet" (2026-11-06, core/activity.py): grobe Stufe in Monaten (4/6/12/24) oder None -- damit man vor dem
        # Einladen ins Team sieht, ob die Person die Seite noch benutzt. Je PERSON (Nutzer- und Anbieter-Konto zusammen).
        from core.activity import inactive_months, last_logins
        last = last_logins({(r['type'], r['id']) for r in results})
        for r in results:
            r['inactive_months'] = inactive_months(last.get((r['type'], r['id'])))
        return make_response(results, 200)

api.add_resource(PeopleSearch, "/people/search")
