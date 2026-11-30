from sqlalchemy.orm import validates
from sqlalchemy_serializer import SerializerMixin
from core.timefmt import DATETIME_FORMAT, utc_iso

# Alle Zeitpunkte als Weltzeit MIT Kennzeichen ausliefern (core/timefmt.py) -- vorher
# zeigte der Browser jede Uhrzeit 1-2 Stunden zu frueh an.
SerializerMixin.datetime_format = DATETIME_FORMAT
from sqlalchemy.ext.hybrid import hybrid_property
from config import db, bcrypt

#---------------HELPER IMPORTS----------
from datetime import datetime, date
from helpers import calculate_age
from encryption import EncryptedString, EncryptedDate, hmac_email
#---------------------------------------

#---------------Thoughts----------------
# Could include a gender field for international regulations
#---------------------------------------
class User(db.Model, SerializerMixin):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)

    firstName = db.Column(db.String)
    lastName = db.Column(db.String)

    # age = db.Column(db.Integer)
    # 2026-09-27: Geburtsdatum/Adresse/Telefon/E-Mail sind jetzt in der Datenbank
    # selbst verschlüsselt (siehe encryption.py) -- wer nur die DB-Datei oeffnet
    # (statt ueber die laufende Anwendung), sieht nur noch Chiffretext. email_hash
    # ist der zusaetzliche, IMMER gleiche Fingerabdruck fuers Login-Nachschlagen
    # (die verschluesselte email-Spalte selbst kann dafuer nicht genutzt werden,
    # siehe Modul-Docstring in encryption.py).
    date_of_birth = db.Column(EncryptedDate)

    # location = db.Column(db.String)

    country = db.Column(db.String)
    state = db.Column(db.String)
    city = db.Column(db.String)
    address = db.Column(EncryptedString)
    address_line_2 = db.Column(EncryptedString, nullable=True)
    postal_code = db.Column(EncryptedString)

    profession = db.Column(db.String)
    bio = db.Column(db.String, nullable=True)
    phone = db.Column(EncryptedString)
    email = db.Column(EncryptedString)
    email_hash = db.Column(db.String(64), unique=True, index=True)
    profileImage = db.Column(db.String)
    _password_hash = db.Column(db.String, nullable=False)

    # Fahrzeug & Führerschein -- existierte bisher NUR bei EquipmentOwner. Das
    # gemeinsame Bearbeiten-Formular (OwnerEditForm.jsx) zeigt/speichert dieses Feld
    # aber fuer BEIDE Rollen -- bei einer 'user'-Session (auch der haeufige Shadow-
    # Owner-Fall, siehe can_manage_equipment) wurde der Haken beim Speichern bisher
    # STILL verworfen (PATCH /user/<id> erlaubt nur echte Tabellenspalten), ganz
    # ohne Fehlermeldung. Nutzermeldung 2026-09-29.
    has_car = db.Column(db.Boolean, default=False, nullable=False)
    has_drivers_license = db.Column(db.Boolean, default=False, nullable=False)

    # Sichtbarkeit von has_car/has_drivers_license (Nutzerfeedback 2026-09-30) -- gleiches
    # Prinzip wie phone_visibility/email_visibility/address_visibility (siehe
    # redact_contact_fields in app.py), EIN gemeinsames Feld fuer beide, weil sie in der UI
    # als ein "Mobilität"-Block zusammengehoeren.
    mobility_visibility = db.Column(db.String, default="collaborators", nullable=False)

    # location_public: gleiches Muster, systematisch gesucht (Nutzerfrage 2026-09-29:
    # "kommen solche Fehler noch oefter vor?") -- "Exakte Position oeffentlich zeigen"
    # wird in OwnerEditForm.jsx OHNE role-Gate angezeigt (existierte bisher nur bei
    # EquipmentOwner), wurde bei einer 'user'-Session also ebenfalls still verworfen.
    location_public = db.Column(db.Boolean, default=False, nullable=False)

    # Profilaufrufe (Nutzerfeedback 2026-09-29: mehr Einblick in die eigene Sichtbarkeit).
    # Zaehlt nur fremde Aufrufe -- siehe UserByID.get(), wo self-views ausgeschlossen sind.
    profile_view_count = db.Column(db.Integer, default=0, nullable=False)

    # Usage purposes for registration survey (comma-separated values)
    usage_purposes = db.Column(db.String, nullable=True)

    # Admin-Flag
    is_admin = db.Column(db.Boolean, default=False, nullable=False)
    # Super-Admin: kann andere Admins ernennen, Nutzer/Anbieter löschen, alle Audit-Logs sehen
    is_super_admin = db.Column(db.Boolean, default=False, nullable=False)

    # Urlaubsfunktion: User ist temporär nicht verfügbar (Selbstbedienung, eigener Schalter)
    on_vacation = db.Column(db.Boolean, default=False, nullable=False)

    # --- Admin-Sperren (2026-09-24) ---
    # Bewusst GETRENNT von on_vacation: eine Admin-Sperre darf niemals durch eine
    # Nutzeraktion (z.B. den eigenen Urlaubsschalter) veraendert oder aufgehoben
    # werden koennen. *_until = None bedeutet unbefristet, solange das jeweilige
    # is_*-Flag True ist; ein Datum bedeutet befristet bis dahin (Ablauf wird
    # sowohl live bei jeder Pruefung als auch taeglich per Wartungsjob beachtet,
    # siehe account_is_locked()/activity_is_restricted() in app.py).
    is_account_locked = db.Column(db.Boolean, default=False, nullable=False)
    account_locked_until = db.Column(db.DateTime, nullable=True)
    account_locked_reason = db.Column(db.String, nullable=True)
    account_locked_at = db.Column(db.DateTime, nullable=True)

    is_activity_restricted = db.Column(db.Boolean, default=False, nullable=False)
    activity_restricted_until = db.Column(db.DateTime, nullable=True)
    activity_restricted_reason = db.Column(db.String, nullable=True)
    activity_restricted_at = db.Column(db.DateTime, nullable=True)

    # Lifecycle-Management
    last_login_at = db.Column(db.DateTime, nullable=True)
    # Warn-Mail 30 Tage vor der Loeschung nach 3 Jahren ohne Anmeldung (F197, core/maintenance.py): gilt nur, wenn sie NACH der letzten Anmeldung
    # verschickt wurde -- meldet sich die Person an, beginnt alles von vorn (kein Zuruecksetzen noetig).
    # Zweite Verwendung (2026-11-06): bei einem Konto OHNE jede Anmeldung und ohne bestaetigte Adresse ist es die Erinnerungs-Mail nach 30 Tagen;
    # 7 Tage spaeter loescht der Nachtjob das Konto, wenn die Adresse bis dahin nicht bestaetigt ist (maintenance_unconfirmed_accounts).
    deletion_warned_at = db.Column(db.DateTime, nullable=True)
    # Sitzungen, die vor diesem Zeitpunkt begonnen haben, gelten nicht mehr (2026-10-21, core/sessions.py):
    # Passwort geaendert/zurueckgesetzt, "Auf allen anderen Geraeten abmelden"
    sessions_valid_after = db.Column(db.DateTime, nullable=True)
    is_profile_active = db.Column(db.Boolean, default=True, nullable=False)
    last_profile_reminder_at = db.Column(db.DateTime, nullable=True)

    # Rechtliche Zustimmungen
    accepted_terms_at = db.Column(db.DateTime, nullable=True)
    accepted_disclaimer_at = db.Column(db.DateTime, nullable=True)
    has_liability_insurance = db.Column(db.Boolean, default=False, nullable=False)
    is_over_18_confirmed = db.Column(db.Boolean, default=False, nullable=False)
    # Minderjaehrige (2026-10-06, core/age.py): Zustimmung der Eltern fuers Konto
    parental_consent_at = db.Column(db.DateTime, nullable=True)
    # Einladen (2026-10-06): wer hat diese Person geworben (Nutzer-ID)
    referred_by = db.Column(db.Integer, nullable=True)

    # Verifizierung (Grundstein fuer spaetere Stufen: Telefon, Video-Ident etc.)
    email_verified_at = db.Column(db.DateTime, nullable=True)
    # Registriert am (2026-10-05, fuer das Abzeichen "Urgestein"). Altbestand: NULL --
    # dann gilt der fruehere von accepted_terms_at/email_verified_at (core/badges.py).
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=True)

    # --- Konto-Loeschung (2026-09-25, Art. 17 DSGVO) ---
    # deletion_requested_at gesetzt = Nutzer:in hat Loeschung beantragt. Gibt es zu diesem
    # Zeitpunkt noch offene Vorgaenge (laufende Ausleihe, offene Schadensmeldung/Meldung --
    # siehe get_deletion_blockers() in app.py), bleibt der Account nur "versteckt" (fuer
    # alle ausser sich selbst, Admin und den jeweiligen Konfliktpartei:innen unsichtbar),
    # bis ein taeglicher Wartungsjob (maintenance_finalize_pending_deletions) erkennt, dass
    # die Vorgaenge abgeschlossen sind -- erst dann wird anonymized_at gesetzt und alle
    # personenbezogenen Felder unwiderruflich geloescht (siehe anonymize_account()). Ohne
    # offene Vorgaenge passiert das sofort beim Loeschantrag.
    deletion_requested_at = db.Column(db.DateTime, nullable=True)
    anonymized_at = db.Column(db.DateTime, nullable=True)

    # Sichtbarkeit: 'private' (nur ich), 'collaborators' (Projekt-/Ausleih-Partner),
    # 'members' (alle eingeloggten CrewKit-Nutzer), 'public' (auch nicht eingeloggte
    # Besucher) -- gleiche Stufen wie Project.privacy, siehe PRIVACY_LEVELS in app.py.
    address_visibility = db.Column(db.String, default="collaborators", nullable=False)
    phone_visibility = db.Column(db.String, default="collaborators", nullable=False)
    email_visibility = db.Column(db.String, default="collaborators", nullable=False)

    # Aktionsradius in km (0 = deaktiviert, 9999 = Sentinel fuer "deutschlandweit" --
    # siehe RADIUS_NATIONWIDE in app.py, letzter Slider-Schritt in OwnerEditForm.jsx)
    active_radius = db.Column(db.Integer, default=0, nullable=False)

    # Nutzerfeedback 2026-09-30: eigener Schalter, getrennt vom Aktionsradius (der sich
    # nur auf INLAND-Entfernung bezieht) -- "auch bei Produktionen im Ausland dabei sein".
    available_abroad = db.Column(db.Boolean, default=False, nullable=False)
    # Crew-Verfuegbarkeit (2026-10-20, Vorbild Crew United/Mandy, core/profile_fields.py): Wochentage 'mo,di,...',
    # frei ab Datum, kurze Notiz. Gaeste sehen sie nicht (core/privacy.py).
    available_days = db.Column(db.String, nullable=True)
    available_from = db.Column(db.Date, nullable=True)
    available_note = db.Column(db.String, nullable=True)

    # E-Mail-Benachrichtigungen fuer NICHT-sicherheitsrelevante Ereignisse (2026-09-26,
    # in Profileinstellungen abschaltbar). Sicherheitsrelevante Mails (Passwort-Aenderung,
    # Konto-Loeschung, siehe send_security_notice_email() in app.py) laufen NICHT hierueber
    # und werden immer verschickt, unabhaengig von dieser Einstellung.
    notify_new_request_email = db.Column(db.Boolean, default=True, nullable=False)
    awards_opt_out = db.Column(db.Boolean, nullable=False, default=False)   # nicht an Wanderpokalen/Ranglisten teilnehmen (2026-10-28)
    # Gaeste-Vorschau (30.10.2026): freiwillig auf der Startseite fuer Gaeste zeigen (Vorname, 1. Buchstabe Nachname, Beruf, Stadt, Faehigkeiten, eigenes Foto).
    # Standard AUS; guest_preview_at = seit wann eingewilligt (Nachweis, wird beim Ausschalten geloescht). core/guest_preview.py
    guest_preview_opt_in = db.Column(db.Boolean, nullable=False, default=False)
    guest_preview_at = db.Column(db.DateTime, nullable=True)

    # bannerImg = db.Column(db.String)
    # I don't think I'll be requiring / asking for banner images IMO

    #Would I need a document attribute here? To hold a users document such as insurance and such

    #relationships 
    #do a cascade to make life easier
    #may not even need agreements
    agreements = db.relationship('RentalAgreement', back_populates="user", cascade="all, delete")

    user_inboxes = db.relationship("UserInbox", back_populates="user", cascade="all, delete")

    cart = db.relationship('Cart', back_populates='user', cascade="all, delete")

    review = db.relationship ('Review', back_populates='user', cascade="all, delete")

    orders = db.relationship('OrderHistory', back_populates='user', cascade="all, delete")

    user_favorite = db.relationship('UserFavorite', back_populates='user', cascade="all, delete")
    owner_favorite = db.relationship('OwnerFavorite', back_populates='user', cascade="all, delete")

    payment_record = db.relationship('PaymentRecord', back_populates='user')

    # Film platform features - Skills and Community
    user_skills = db.relationship('UserSkill', back_populates='user', cascade="all, delete")
    app_score = db.relationship('AppScore', back_populates='user', uselist=False, cascade="all, delete")
    rankings = db.relationship('RegionalRanking', back_populates='user', cascade="all, delete")

    #Serialization rules
    # serialize_rules = ('-agreements.user', '-user_inboxes.user', '-cart.user', '-review.user', '-review.cart_item','-review_owner', )
    # '-cart.items.review', '-agreements.items.review', '-agreements.owner.review','-review.user_id','-cart.items.agreement' 
    # '-review', '-cart', '-agreements', '-user_inboxes'

    # I may not need the relationship agreements to user directly, if it can be accessed inside of the cart_items, etc.
    # I'll probably clean these up as the time comes near for me to announce the site. But my lord, a lot of rules.

    # '-_password_hash' zuerst: schliesst den bcrypt-Hash IMMER aus, egal ueber welchen
    # verschachtelten Pfad (cart.user, agreements.user, etc.) dieses User-Objekt serialisiert wird.
    # Vorher nur einzeln per rules=('-_password_hash',) pro Endpoint gesetzt -- viele Pfade (v.a.
    # tief verschachtelte wie DamageClaim->agreement->cart_item->cart->user) haben das ausgelassen
    # und den Hash im Klartext zurueckgegeben.
    # Postfach nie mitliefern (B4/F18, 2026-10-21): Sitzung, Login und eigenes Profil enthielten sonst ALLE Chats samt
    # Nachrichten -- auch von der Moderation entfernte. Chats laufen ueber /my/threads und /thread/<id>. Ebenso weg:
    # 'orders' (Stripe-Rest, Oberflaeche holt Bestellungen selbst) und die eigene Person in jedem Korb (cart.user).
    # Achtung: neben '-x' keine Unterregeln '-x.y' -- dann liefert sqlalchemy-serializer x trotzdem mit.
    serialize_rules = ('-user_inboxes', '-cart.user', '-orders', '-_password_hash', '-review.user.cart', '-review.user.user_inboxes', '-review.user.user_favorite', '-review.user.owner_favorite', '-review.owner.owner_favorite', '-review.owner.owner_inboxes', '-review.owner.equipment', '-review.owner.agreements', '-review.cart_item', '-cart.cart_item.agreements.cart_item', '-cart.cart_item.agreements.review.user', '-cart.cart_item.agreements.review.owner', '-cart.cart_item.equipment.featured_equipment', '-cart.cart_item.equipment.state_history', '-cart.cart_item.equipment.equipment_state_summary', '-cart.cart_item.equipment.owner.app_score',   # Sitzung kleiner (B12 2026-10-27): fremde Anzeigen, von der Oberflaeche nicht genutzt
                        '-cart.cart_item.equipment', '-cart.cart_item.equipment.owner.owner_inboxes', '-cart.cart_item.equipment.owner.review', '-agreements', '-user_favorite.owner_favorite', '-cart.cart_item.equipment.user_favorite', '-owner_favorite', '-cart.cart_item.equipment.owner.owner_favorite', '-cart.cart_item.equipment.owner.user_favorite', '-review.owner.user_favorite', '-user_favorite.owner.equipment', '-user_favorite.owner.agreements', '-user_favorite.owner.review', '-user_favorite.owner.owner_favorite', '-user_favorite.owner.user_favorite', '-user_favorite.owner.owner_favorite', '-user_favorite.owner.owner_inboxes', '-user_favorite.equipment.cart_item', '-user_favorite.equipment.equipment_price', '-user_favorite.equipment.featured_equipment', '-user_favorite.equipment.owner', '-user_favorite.user', '-payment_record.user', '-user_skills.user', '-app_score.user', '-rankings.user', '-projects', '-project_memberships', '-project_crew')

    #'-cart.cart_item.equipment.equipment_price' needed for price

    #removed user_favorite and owner_favorites from user and owner in reviews
    #'-cart.cart_item.equipment.owner.user_favorite', 

    #'-review'
    #'-review.cart_item.cart','-review.cart_item.agreements', '-review.cart_item.equipment','-cart.cart_item.user_favorite'

    #'-cart.items.agreements' I think I want the agreements for the items

    # 12/9 allow review to be inside of agreements so I can check the length and allow for editing reviews

    #PROPERTIES

    @property
    def age(self):
        return calculate_age(self.date_of_birth)
    
    @hybrid_property
    def password_hash(self):
        return self._password_hash

    @password_hash.setter
    def password_hash(self, password):
        # utf-8 encoding and decoding is required in python 3
        password_hash = bcrypt.generate_password_hash(
            password.encode('utf-8'))
        self._password_hash = password_hash.decode('utf-8')

    def authenticate(self, password):
        # System-Konten ('!no-login-...') und leere Werte: nie anmelden, nie Absturz (vorher 500 "Invalid salt", 2026-10-21)
        if not password or not isinstance(password, str) or not self._password_hash or not self._password_hash.startswith('$2'):   # Zahl/Liste statt Text -> False (vorher AttributeError, 2026-11-04)
            return False
        try:
            return bcrypt.check_password_hash(self._password_hash, password.encode('utf-8'))
        except ValueError:
            return False

    # 2026-09-27: haelt email_hash automatisch synchron, egal wo im Code
    # user.email = "..." gesetzt wird -- sonst muesste jede Stelle einzeln
    # daran denken, und garantiert wuerde irgendwo eine vergessen.
    @validates("email")
    def _sync_email_hash(self, key, email):
        self.email_hash = hmac_email(email)
        return email

    #VALIDATES HERE

    # @validates("email")
    # def validates_email(self, key, email):
    #     if len(email) > 0 and "@"  in email:
    #         return email
    #     else:
    #         raise ValueError("Please check that you entered your email correctly")
    
    # @validates("name")
    # def validates_name(self, key, name):
    #     if len(name) > 0:
    #         return name
    #     else:
    #         raise ValueError("Please input a name")

    # @validates("age")
    # def validates_age(self, key, age):
    #     age = int(age)
    #     if age >= 18:
    #         return age
    #     else:
    #         raise ValueError("Sorry, but you must be 18 years or older to sign up.")


class EquipmentOwner(db.Model, SerializerMixin):
    __tablename__ = "owners"

    id = db.Column(db.Integer, primary_key=True)
    firstName = db.Column(db.String)
    lastName = db.Column(db.String)

    # 2026-09-27: siehe ausfuehrlicher Kommentar bei User -- gleiche Verschluesselung.
    date_of_birth = db.Column(EncryptedDate)
    # age = db.Column(db.Integer)
    # location = db.Column(db.String)

    country = db.Column(db.String)
    state = db.Column(db.String)
    city = db.Column(db.String)
    address = db.Column(EncryptedString)
    address_line_2 = db.Column(EncryptedString, nullable=True)
    postal_code = db.Column(EncryptedString)

    stripe_id = db.Column(db.String, unique=True, nullable=True)
    # stripe_onboard_link = db.Column(db.String, nullable=True)
    profession = db.Column(db.String)
    bio = db.Column(db.String, nullable=True)
    phone = db.Column(EncryptedString)
    email = db.Column(EncryptedString)
    email_hash = db.Column(db.String(64), unique=True, index=True)
    _password_hash = db.Column(db.String, nullable=False)
    profileImage = db.Column(db.String)
    website = db.Column(db.String)

    # Urlaubsfunktion: Owner ist temporär nicht verfügbar (Selbstbedienung, eigener Schalter)
    on_vacation = db.Column(db.Boolean, default=False, nullable=False)

    # --- Admin-Sperren (2026-09-24) -- siehe ausführlichen Kommentar bei User ---
    is_account_locked = db.Column(db.Boolean, default=False, nullable=False)
    account_locked_until = db.Column(db.DateTime, nullable=True)
    account_locked_reason = db.Column(db.String, nullable=True)
    account_locked_at = db.Column(db.DateTime, nullable=True)

    is_activity_restricted = db.Column(db.Boolean, default=False, nullable=False)
    activity_restricted_until = db.Column(db.DateTime, nullable=True)
    activity_restricted_reason = db.Column(db.String, nullable=True)
    activity_restricted_at = db.Column(db.DateTime, nullable=True)

    # Lifecycle-Management
    last_login_at = db.Column(db.DateTime, nullable=True)
    # Warn-Mail 30 Tage vor der Loeschung nach 3 Jahren ohne Anmeldung (F197, core/maintenance.py): gilt nur, wenn sie NACH der letzten Anmeldung
    # verschickt wurde -- meldet sich die Person an, beginnt alles von vorn (kein Zuruecksetzen noetig)
    deletion_warned_at = db.Column(db.DateTime, nullable=True)
    # Sitzungen, die vor diesem Zeitpunkt begonnen haben, gelten nicht mehr (2026-10-21, core/sessions.py):
    # Passwort geaendert/zurueckgesetzt, "Auf allen anderen Geraeten abmelden"
    sessions_valid_after = db.Column(db.DateTime, nullable=True)
    is_profile_active = db.Column(db.Boolean, default=True, nullable=False)
    last_profile_reminder_at = db.Column(db.DateTime, nullable=True)

    # Rechtliche Zustimmungen
    accepted_terms_at = db.Column(db.DateTime, nullable=True)
    accepted_disclaimer_at = db.Column(db.DateTime, nullable=True)
    has_liability_insurance = db.Column(db.Boolean, default=False, nullable=False)
    is_over_18_confirmed = db.Column(db.Boolean, default=False, nullable=False)

    # Verifizierung (Grundstein fuer spaetere Stufen: Telefon, Video-Ident etc.)
    email_verified_at = db.Column(db.DateTime, nullable=True)
    # Registriert am (2026-10-05, fuer das Abzeichen "Urgestein"). Altbestand: NULL --
    # dann gilt der fruehere von accepted_terms_at/email_verified_at (core/badges.py).
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=True)

    # --- Konto-Loeschung (2026-09-25, Art. 17 DSGVO) -- siehe ausfuehrlicher Kommentar bei User ---
    deletion_requested_at = db.Column(db.DateTime, nullable=True)
    anonymized_at = db.Column(db.DateTime, nullable=True)

    # Sichtbarkeit: 'private' (nur ich), 'collaborators' (Projekt-/Ausleih-Partner),
    # 'members' (alle eingeloggten CrewKit-Nutzer), 'public' (auch nicht eingeloggte
    # Besucher) -- gleiche Stufen wie Project.privacy, siehe PRIVACY_LEVELS in app.py.
    address_visibility = db.Column(db.String, default="collaborators", nullable=False)
    phone_visibility = db.Column(db.String, default="collaborators", nullable=False)
    email_visibility = db.Column(db.String, default="collaborators", nullable=False)

    # Aktionsradius in km (0 = deaktiviert, 9999 = Sentinel fuer "deutschlandweit" --
    # siehe RADIUS_NATIONWIDE in app.py, letzter Slider-Schritt in OwnerEditForm.jsx)
    active_radius = db.Column(db.Integer, default=0, nullable=False)

    # Nutzerfeedback 2026-09-30: eigener Schalter, getrennt vom Aktionsradius (der sich
    # nur auf INLAND-Entfernung bezieht) -- "auch bei Produktionen im Ausland dabei sein".
    available_abroad = db.Column(db.Boolean, default=False, nullable=False)
    # Crew-Verfuegbarkeit (2026-10-20, Vorbild Crew United/Mandy, core/profile_fields.py): Wochentage 'mo,di,...',
    # frei ab Datum, kurze Notiz. Gaeste sehen sie nicht (core/privacy.py).
    available_days = db.Column(db.String, nullable=True)
    available_from = db.Column(db.Date, nullable=True)
    available_note = db.Column(db.String, nullable=True)

    # E-Mail-Benachrichtigungen fuer NICHT-sicherheitsrelevante Ereignisse -- siehe
    # ausfuehrlicher Kommentar bei User.notify_new_request_email.
    notify_new_request_email = db.Column(db.Boolean, default=True, nullable=False)
    awards_opt_out = db.Column(db.Boolean, nullable=False, default=False)   # nicht an Wanderpokalen/Ranglisten teilnehmen (2026-10-28)
    # Gaeste-Vorschau (30.10.2026): freiwillig auf der Startseite fuer Gaeste zeigen (Vorname, 1. Buchstabe Nachname, Beruf, Stadt, Faehigkeiten, eigenes Foto).
    # Standard AUS; guest_preview_at = seit wann eingewilligt (Nachweis, wird beim Ausschalten geloescht). core/guest_preview.py
    guest_preview_opt_in = db.Column(db.Boolean, nullable=False, default=False)
    guest_preview_at = db.Column(db.DateTime, nullable=True)

    # Standort-Privacy: Exakte Position öffentlich zeigen?
    location_public = db.Column(db.Boolean, default=False, nullable=False)

    # Profilaufrufe (Nutzerfeedback 2026-09-29: mehr Einblick in die eigene Sichtbarkeit).
    profile_view_count = db.Column(db.Integer, default=0, nullable=False)

    # Soziale Profile
    instagram = db.Column(db.String, nullable=True)

    # Fahrzeug & Führerschein
    has_car = db.Column(db.Boolean, default=False, nullable=False)
    has_drivers_license = db.Column(db.Boolean, default=False, nullable=False)
    mobility_visibility = db.Column(db.String, default="collaborators", nullable=False)

    #relationships
    # agreements = db.relationship('RentalAgreement', back_populates="owner", overlaps="users,owners")

    #do a cascade to make life easier
    equipment = db.relationship('Equipment', back_populates='owner', cascade="all, delete")

    agreements = db.relationship('RentalAgreement', back_populates ='owner', cascade="all, delete")

    owner_inboxes = db.relationship('OwnerInbox', back_populates='owner', cascade="all, delete")
    #you can just do a query EquipmentOwner.query.get(1), or equipment = owner.equipment. Then you can do for equipment in owner.equipment print(equipment) for example

    review = db.relationship ('Review', back_populates='owner', cascade="all, delete")

    owner_favorite = db.relationship('OwnerFavorite', back_populates='owner', cascade="all, delete")
    user_favorite = db.relationship('UserFavorite', back_populates='owner', cascade="all, delete")

    orders = db.relationship('OrderHistory', back_populates='owner', cascade="all, delete")

    # Film platform features - Skills and Community
    owner_skills = db.relationship('UserSkill', back_populates='owner', cascade="all, delete")
    app_score = db.relationship('AppScore', back_populates='owner', uselist=False, cascade="all, delete")
    rankings = db.relationship('RegionalRanking', back_populates='owner', cascade="all, delete")

    # I could include owner here, howeevr I'm not sure it's necessarily required.
    #Serialization rules
    # '-_password_hash' zuerst -- siehe Begruendung bei User.serialize_rules oben.
    # Postfach nie mitliefern (B4/F18, 2026-10-21): Sitzung, Login und eigenes Profil enthielten sonst ALLE Chats samt
    # Nachrichten -- auch von der Moderation entfernte. Chats laufen ueber /my/threads und /thread/<id>.
    serialize_rules = ('-owner_inboxes', '-orders', '-_password_hash', '-equipment.owner', '-agreements.owner', '-review.owner', '-review.user.user_favorite', '-review.user.cart', '-review.user.user_inboxes', '-review.cart_item', '-equipment.cart_item.cart.cart_item', '-owner_favorite.owner', '-owner_favorite.equipment', '-owner_favorite.user.user_inboxes', '-owner_favorite.user.cart', '-owner_favorite.user.review', '-owner_favorite.user.user_favorite', '-user_favorite.owner', '-user_favorite.user', '-agreements.cart_item.equipment.user_favorite', '-agreements.cart_item.review', '-equipment.cart_item.cart.user', '-equipment.user_favorite.user', '-agreements.cart_item.equipment.featured_equipment', '-agreements.review.owner', '-agreements.review.user', '-review.agreements', '-owner_skills.owner', '-app_score.owner', '-rankings.owner', '-projects', '-project_memberships', '-project_crew')

    # '-agreements.review.user.orders'
    # '-review.user.orders', '-owner_favorite.user.orders', '-equipment.orders', '-agreements.cart_item.equipment.orders','-agreements.cart_item.equipment.user.orders','-orders.equipment', '-orders.user', '-equipment.orders.owner', '-equipment.orders.user',

    #Things that I believe can hold orders:
    # Equipment
    # Agreements, with user and equipment -agreements.cart_item.equipment.orders? 
    # Reviews with orders
    # Equipment.cart_item.cart ? Possibly holders orders in cart_item
    # Owner Favorite.users likely has orders
    # -equipment.cart_item. cart item may have equipment which has orders, 
    # Anything with cart items seems to have equipment agreements.cart_item.equipment.
    # review also has user, and owner, but both are removed
    
    #'-equipment.orders', '-review.user.orders', '-owner_favorite.user.orders', '-equipment.orders', '-agreements.cart_item.equipment.orders','-agreements.cart_item.equipment.user.orders',

    # '-owner_favorite.equipment.owner','-owner_favorite.equipment.cart_item', '-owner_favorite.equipment.owner_inboxes','-owner_favorite.featured_equipment', '-owner_favorite.equipment.equipment_price','-agreements.cart_item.equipment.user_favorite'

    #12/9 allow review to be inside of agreements so I can check the length and allow for editing reviews

    #PROPERTIES
    @property
    def age(self):
        return calculate_age(self.date_of_birth)
    
    @hybrid_property
    def password_hash(self):
        return self._password_hash

    @password_hash.setter
    def password_hash(self, password):
        # utf-8 encoding and decoding is required in python 3
        password_hash = bcrypt.generate_password_hash(
            password.encode('utf-8'))
        self._password_hash = password_hash.decode('utf-8')

    def authenticate(self, password):
        # System-Konten ('!no-login-...') und leere Werte: nie anmelden, nie Absturz (vorher 500 "Invalid salt", 2026-10-21)
        if not password or not isinstance(password, str) or not self._password_hash or not self._password_hash.startswith('$2'):   # Zahl/Liste statt Text -> False (vorher AttributeError, 2026-11-04)
            return False
        try:
            return bcrypt.check_password_hash(self._password_hash, password.encode('utf-8'))
        except ValueError:
            return False

    #VALIDATIONS HERE
    @validates("email")
    def validates_email(self, key, email):
        if len(email) > 0 and "@"  in email:
            # 2026-09-27: email_hash automatisch mitpflegen, siehe User._sync_email_hash
            self.email_hash = hmac_email(email)
            return email
        else:
            raise ValueError("Please check that you entered your email correctly")
        
    @validates("name")
    def validates_name(self, key, firstName):
        if len(firstName) > 0:
            return firstName
        else:
            raise ValueError("Please input a first name")

    def __repr__(self):
        return f"My name is {self.firstName}"


class VerificationToken(db.Model, SerializerMixin):
    """Generisches Einweg-Token fuer Verifizierungs-Flows -- nicht nur fuer
    E-Mail-Bestaetigung gebaut, sondern bewusst wiederverwendbar fuer
    Passwort-Reset, Telefon-Verifizierung, Video-Ident-Callback etc.
    Bewusst OHNE db.relationship() zu User/EquipmentOwner, um nicht in die
    "neuer backref -> serialize_rules" Falle zu laufen (siehe CREWKIT_CORE.md)."""
    __tablename__ = "verification_tokens"

    id = db.Column(db.Integer, primary_key=True)
    # Seit 2026-11-05 (F188) steht hier NICHT der Token aus dem Link, sondern sein SHA-256 (64 Hex-Zeichen, core/mail.hash_link_token).
    # Der Spaltenname bleibt (kein Migrations-Werkzeug). Nachschlagen nur ueber core/mail.find_verification_token().
    token = db.Column(db.String, unique=True, nullable=False, index=True)
    # 'email_verify' | 'password_reset' | 'phone_verify' (spaeter)
    purpose = db.Column(db.String, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'), nullable=True)
    # Der zu verifizierende Wert (E-Mail/Telefonnummer) -- erlaubt spaeter auch
    # "E-Mail aendern" Flows, ohne das Modell nochmal anzufassen.
    # Verschluesselt (F187, 2026-11-05): steht eine E-Mail-Adresse drin, gilt dieselbe Regel wie fuer users.email. Nie per SQL filtern.
    target_value = db.Column(EncryptedString, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    used_at = db.Column(db.DateTime, nullable=True)


class Equipment(db.Model, SerializerMixin):
    __tablename__= "equipments"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String)
    type = db.Column(db.String)  # Equipment-Kategorie (Objektiv-Set, Kamera-Monitor, etc.)
    listing_type = db.Column(db.String, default='equipment')  # 'equipment', 'studio', 'location'
    availability_type = db.Column(db.String, default='freely_rentable')  # 'with_owner' or 'freely_rentable'
    make = db.Column(db.String)
    model = db.Column(db.String)
    #THIS WILL BE TEMPORARY UNTIL I HAVE CLOUD HOSTING SET UP
    description = db.Column(db.String, nullable= True)
    equipment_image = db.Column(db.String)
    # location = db.Column(db.String)

    country = db.Column(db.String)
    state = db.Column(db.String)
    city = db.Column(db.String)
    # Genaue Adresse verschluesselt (F190, 2026-11-06): wird nur in Python gelesen (die Schutzschicht blendet sie fuer Fremde aus),
    # nie per SQL gesucht. PLZ/Ort bleiben lesbar (Suche, Karte). Alt-Zeilen zieht core/schema.encrypt_plaintext_rows beim Start nach.
    address = db.Column(EncryptedString)
    address_line_2 = db.Column(EncryptedString, nullable= True)
    postal_code = db.Column(db.String)

    #base_of_operations = db.Column(db.String)
    availability = db.Column(db.String)
    delivery = db.Column(db.String)
    # quantity = db.Column(db.Integer)

    # 'offer' (Angebot, Normalfall) oder 'request' (Gesuch -- "ich suche X").
    # Bewusst dasselbe Model statt eines eigenen "Gesuch"-Typs: ein Gesuch ist
    # strukturell dieselbe Anzeige (Kategorie, Ort, Beschreibung), nur ohne Preis/
    # Verfuegbarkeit -- die sind ohnehin alle nullable. So tauchen Gesuche automatisch
    # in derselben Uebersicht/Suche wie Angebote auf, statt eine Parallelwelt zu bauen.
    intent = db.Column(db.String, default='offer', nullable=False)
    # Drehorte/Studios (2026-10-06, core/place_details.py): Flaeche, Strom, Genehmigung ... als JSON
    place_details = db.Column(db.Text, nullable=True)

    #Should add things like a deposit required, short description, condition to rent vehicle i.e. license required? Y/N? What else could be included needs to be brainstormed

    #relationship
    #do a cascade to make life easier
    owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'))

    owner = db.relationship("EquipmentOwner", back_populates="equipment")

    # agreements = db.relationship('RentalAgreement', back_populates="equipment")

    cart_item = db.relationship('CartItem', back_populates='equipment', cascade="all, delete")

    equipment_price = db.relationship('EquipmentPrice', back_populates='equipment', cascade="all, delete")

    images = db.relationship('EquipmentImage', back_populates='equipment', cascade="all, delete")

    featured_equipment = db.relationship('FeaturedEquipment', back_populates='equipment', cascade="all, delete")

    user_favorite = db.relationship('UserFavorite', back_populates='equipment', cascade="all, delete")
    
    state_history = db.relationship('EquipmentStateHistory', back_populates='equipment', cascade="all, delete")

    status = db.relationship('EquipmentStatus', back_populates='equipment', cascade="all, delete")

    equipment_state_summary = db.relationship('EquipmentStateSummary', back_populates='equipment', cascade="all, delete")

    orders = db.relationship('OrderHistory', back_populates='equipment')

    # Lifecycle-Management
    listed_at = db.Column(db.DateTime, nullable=True)
    renewed_at = db.Column(db.DateTime, nullable=True)
    # Hervorheben (2026-10-22, core/listing_promo.py): angeheftet = ganz oben im eigenen Profil (eine je Anbieter-Konto),
    # hochgeschoben = in Entdecken wieder oben (Liste sortiert nach max(eingestellt, hochgeschoben))
    pinned_at = db.Column(db.DateTime, nullable=True)
    bumped_at = db.Column(db.DateTime, nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    deactivated_at = db.Column(db.DateTime, nullable=True)
    renewal_reminder_sent = db.Column(db.Boolean, default=False, nullable=False)

    # Drehorte: Community-Besitz
    is_community_owned = db.Column(db.Boolean, default=False, nullable=False)
    # Sofort buchen (2026-10-06, core/instant.py): vertrauenswuerdige Mieter:innen werden automatisch angenommen
    instant_booking = db.Column(db.Boolean, default=False, nullable=False)
    # Wer darf anfragen (2026-11-07, core/request_gate.py): 'all' alle Mitglieder | 'verified' nur Ausweis geprueft | 'known' nur Bekannte.
    # Gilt nur fuer Verleih (availability_type 'freely_rentable'); "Ich bringe es selbst mit" wird gar nicht verliehen.
    who_may_request = db.Column(db.String, default='all', nullable=False)
    # Seriennummer (2026-11-07, Paket 3): nur fuer die Verwaltung und fuer Mieter:innen mit zugesagter Ausleihe sichtbar
    # (core/privacy._hide_private_listing_serials); verschluesselt wie die Adresse
    serial_number = db.Column(EncryptedString, nullable=True)
    # Set/Kit (2026-10-06): Inhalt als JSON [{"qty": 2, "name": "Akku"}] -- wird als EINE Ausleihe gebucht
    kit_contents = db.Column(db.Text, nullable=True)
    # Institution (2026-10-06, core/orgs.py): gehoert einer Institution; 'internal' = nur Mitglieder
    org_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=True, index=True)
    org_visibility = db.Column(db.String, nullable=True)   # internal|public
    # Kalender-Abgleich (2026-10-06, core/ical.py): geheimer Export-Link + optionaler Import (https)
    # Beide verschluesselt (F190): der Export-Link muss der Anbieter:in wieder angezeigt werden (also kein Hash), die Import-Adresse
    # kann ein geheimer Kalender-Link sein (Google "geheime Adresse"). Nie per SQL gesucht -- Vergleich in Python.
    ical_token = db.Column(EncryptedString, nullable=True, unique=True)
    ical_import_url = db.Column(EncryptedString, nullable=True)
    ical_synced_at = db.Column(db.DateTime, nullable=True)
    community_since = db.Column(db.DateTime, nullable=True)
    # Uebergabe an die Community nur nach Pruefung (2026-10-19, routes/equipment.py EquipmentPublishToCommunity):
    # vorher wurde jeder eigene Drehort sofort "oeffentlich, keine Genehmigung noetig" -- auch Privatgrund,
    # und die Adresse war sofort oeffentlich. Jetzt: 'pending' -> Admin nimmt an (is_community_owned) oder lehnt ab.
    community_status = db.Column(db.String, nullable=True)      # pending|rejected (None = keine Anfrage / angenommen)
    community_request = db.Column(db.Text, nullable=True)       # JSON: permit_rules, sources, note, Zeitpunkt, Begruendung
    # Von der Moderation entfernt (2026-10-20): Anbieter:in kann nicht selbst reaktivieren
    moderation_hidden_at = db.Column(db.DateTime, nullable=True)
    moderation_reason = db.Column(db.String, nullable=True)
    # Feste Koordinaten (2026-10-07): nur Community-Drehorte -- genauer Pin ohne Geocoding.
    # Private Anzeigen speichern bewusst KEINE Koordinaten.
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)

    # Kategorie-Hierarchie (Ebene 3)
    sub_type = db.Column(db.String, nullable=True)  # z.B. "ARRI ALEXA", "Querflöte", "Wald"

    # Versicherungswert / Tier-System
    purchase_price = db.Column(db.Float, nullable=True)       # Kaufpreis in €
    purchase_year = db.Column(db.Integer, nullable=True)      # Kaufjahr
    condition_grade = db.Column(db.String, default='B', nullable=True)  # A+/A/B/C/D
    estimated_value = db.Column(db.Float, nullable=True)      # auto-berechnet
    value_tier = db.Column(db.Integer, nullable=True)         # 1-4
    value_mode = db.Column(db.String, default='standard', nullable=True)  # standard/vintage/manual
    value_status = db.Column(db.String, default='needs_review', nullable=True)  # auto_approved/needs_review/manual_required

    # Nutzerfeedback 2026-09-29: Anbieter sollen mehr Einblick in ihre eigenen Anzeigen
    # bekommen (Aufrufe, Favoriten, Anfragen). Aufrufe waren bisher nur anonym/aggregiert
    # in AnalyticsEvent erfasst (90-Tage-Loeschung, kein Bezug zu EINER Anzeige) -- fuer
    # einen dauerhaften Zaehler pro Anzeige daher ein eigenes, einfaches Feld.
    view_count = db.Column(db.Integer, default=0, nullable=False)

    #Serialization rules
    # '-threads' (2026-10-21, GESAMTPRUEFUNG F12): Thread.equipment ist ein backref -- jede verschachtelte Anzeige brachte
    # ALLE Gespraeche zu ihr mit Nachrichten mit (Gaeste lasen so private Nachrichten ueber /equipment_owner/<id>).
    serialize_rules = ('-threads', '-owner.equipment','-owner.owner_inboxes','-owner.agreements', '-owner.owner_favorite','-owner.review','-owner.user_favorite','-images.equipment', '-cart_item.equipment','-equipment_price.equipment', '-featured_equipment.equipment','-cart_item.review','-cart_item.agreements', '-cart_item.cart', '-user_favorite.equipment', '-user_favorite.owner', '-user_favorite.user.user_inboxes', '-user_favorite.user.agreement','-user_favorite.user.cart','-user_favorite.user.review', '-state_history.equipment', '-status.equipment', '-equipment_state_summary.equipment', '-state_history.equipment_state_summary', '-equipment_state_summary.state_history', '-orders',   # 2026-10-27 (B12): mit '-orders.x' daneben kam die ganze Bestell-Historie (fremde Mieter:innen) mit -- KI_REFERENZ § 6
                        '-owner.orders', '-project_equipment',)
    
    # '-agreements.equipment', # REMOVED DUE TO AGREEMENTS BEING TO CART ITEMS
    
    #VALIDATIONS BEGIN HERE
        
    # @validates("quantity")
    # def validates_quanity(self, key, quantity):
    #     quantity = int(quantity)
    #     if quantity > 0:
    #         return quantity
    #     else:
    #         raise ValueError("You cannot list nothing, please enter a quantity greater than 0.")

class EquipmentPrice(db.Model, SerializerMixin):
    __tablename__= "equipment_prices"
    id = db.Column(db.Integer, primary_key = True)

    hourly_rate = db.Column(db.Integer, nullable= True)
    daily_rate = db.Column(db.Integer, nullable= True)
    weekly_rate = db.Column(db.Integer, nullable= True)
    promo_rate = db.Column(db.Integer, nullable= True) # I need to incorporate maybe multiple promo rates

    equipment_id = db.Column(db.Integer, db.ForeignKey('equipments.id'))
    equipment = db.Relationship('Equipment', back_populates ='equipment_price')

    serialize_rules = ('-equipment.equipment_price',)

    #This and FeaturedEquipment don't necessarily have routes yet, so we'll wait to do more serialize rules

class EquipmentImage(db.Model, SerializerMixin):
    __tablename__= "equipment_images"

    id = db.Column(db.Integer, primary_key = True)
    imageURL = db.Column(db.String)
    equipment_id = db.Column(db.Integer, db.ForeignKey('equipments.id'))
    
    #relationship

    equipment = db.relationship('Equipment', back_populates='images')

    #Serialization rules
    serialize_rules = ('-equipment.images', )

class EquipmentStateHistory(db.Model, SerializerMixin):
    __tablename__ = "equipment_state_history"

    # can have different states for the equipment like 'Idle', 'Rented', 'Maintenance', 'Reserved', etc
    id = db.Column(db.Integer, primary_key=True)
    equipment_id = db.Column(db.Integer, db.ForeignKey('equipments.id'))
    total_quantity = db.Column(db.Integer)
    available_quantity = db.Column(db.Integer)
    reserved_quantity = db.Column(db.Integer, default=0)
    rented_quantity = db.Column(db.Integer, default=0)
    maintenance_quantity = db.Column(db.Integer, default=0)
    transit_quantity = db.Column(db.Integer, default=0)
    damaged_quantity = db.Column(db.Integer, default=0)
    previous_state = db.Column(db.String)
    new_state = db.Column(db.String)
    changed_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    equipment = db.relationship('Equipment', back_populates='state_history')
    equipment_state_summary = db.relationship('EquipmentStateSummary', back_populates='state_history')

    serialize_rules = ('-equipment.state_history', '-equipment_state_summary.state_history')


class EquipmentStateSummary(db.Model, SerializerMixin):
    __tablename__ = "equipment_state_summaries"
    
    id = db.Column(db.Integer, primary_key=True)
    equipment_history_id = db.Column(db.Integer, db.ForeignKey('equipment_state_history.id'))
    equipment_id = db.Column(db.Integer, db.ForeignKey('equipments.id'))
    date = db.Column(db.Date)
    state = db.Column(db.String)
    total_quantity = db.Column(db.Integer, default=0)
    total_available = db.Column(db.Integer, default=0)
    total_reserved = db.Column(db.Integer, default=0)
    total_rented_out = db.Column(db.Integer, default=0)
    total_cancelled = db.Column(db.Integer, default=0)
    total_maintenance_quantity = db.Column(db.Integer, default=0)
    total_transit_quantity = db.Column(db.Integer, default=0)

    # I think adding total available would be redundant, I can just take quantity - reserved / rented out / maintenance
    equipment = db.relationship('Equipment', back_populates='equipment_state_summary')

    state_history = db.relationship('EquipmentStateHistory', back_populates='equipment_state_summary', cascade="all, delete")

    serialize_rules = ('-state_history.equipment_state_summary','-equipment.equipment_state_summary', '-equipment.state_history')

class EquipmentStatus(db.Model, SerializerMixin):
    __tablename__ = "equipment_status"
    
    id = db.Column(db.Integer, primary_key=True)
    equipment_id = db.Column(db.Integer, db.ForeignKey('equipments.id'))
    total_quantity = db.Column(db.Integer)
    available_quantity = db.Column(db.Integer)
    reserved_quantity = db.Column(db.Integer, default=0)
    rented_quantity = db.Column(db.Integer, default=0)
    maintenance_quantity = db.Column(db.Integer, default=0)
    transit_quantity = db.Column(db.Integer, default=0)

    equipment = db.relationship('Equipment', back_populates='status')

    serialize_rules = ('-equipment.status', )


class FeaturedEquipment(db.Model, SerializerMixin):
    """Tipp der Woche (2026-10-22): von Admins ausgewaehlte Anzeigen, oben in Entdecken. Vorher (EquipMe) konnte sich jede:r
    selbst "featuren" -- ohne sichtbare Wirkung; alte Zeilen ohne admin_id wurden zu Anheftungen (Equipment.pinned_at)."""
    __tablename__="featured_equipments"
    id = db.Column(db.Integer, primary_key = True)
    equipment_id = db.Column(db.Integer, db.ForeignKey('equipments.id'))
    equipment = db.relationship('Equipment', back_populates='featured_equipment')
    admin_id = db.Column(db.Integer, nullable=True)
    note = db.Column(db.String, nullable=True)            # kurzer Satz, warum (oeffentlich)
    starts_at = db.Column(db.DateTime, nullable=True)
    ends_at = db.Column(db.DateTime, nullable=True)

    #Serialization rules
    serialize_rules = ('-equipment.featured_equipment', )

class UserFavorite(db.Model, SerializerMixin):
    __tablename__="user_favorites"

    id = db.Column(db.Integer, primary_key = True)

    #Should I make it where users can favorite owners? It'd make sense too IMO.

    equipment_id = db.Column(db.Integer, db.ForeignKey('equipments.id'), nullable= True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable= True)
    owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'), nullable= True)

    equipment = db.relationship('Equipment', back_populates='user_favorite')
    user = db.relationship('User', back_populates="user_favorite" )
    owner = db.relationship("EquipmentOwner", back_populates="user_favorite")

    #Serialization rules
    serialize_rules = ('-equipment.user_favorite','-user.user_favorite')

class OwnerFavorite(db.Model, SerializerMixin):
    __tablename__="owner_favorites"

    id = db.Column(db.Integer, primary_key = True)
    # equipment_id = db.Column(db.Integer, db.ForeignKey('equipments.id'), nullable= True)
    owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'), nullable= True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable= True)


    user = db.relationship('User', back_populates="owner_favorite" )
    owner = db.relationship("EquipmentOwner", back_populates="owner_favorite")

    #Serialization rules
    serialize_rules = ('-user','-owner',)

#---------------Rental agreements
class RentalAgreement(db.Model, SerializerMixin):
    __tablename__ = "agreements"

    id = db.Column(db.Integer, primary_key=True)
    
#----------------------------------------------------------------
    rental_start_date = db.Column(db.String) 

    rental_end_date = db.Column(db.String)
    # Yes / No
    delivery = db.Column(db.Boolean, nullable= True)
    delivery_address = db.Column(EncryptedString, nullable= True)   # verschluesselt (F190); core/retention.py loescht sie 6 Monate nach dem Ende

    # user_comments = db.Column(db.String)
    # accept - decline - pending
    user_decision = db.Column(db.String)
    owner_decision = db.Column(db.String)
    # Gesetzt GENAU EINMAL, wenn owner_decision von 'pending' auf 'accept'/'decline'
    # wechselt (siehe PATCH-Handler) -- fuer die oeffentliche Antwortzeit-Kennzahl
    # (Nutzerfeedback 2026-09-29). NICHT ueber das allgemeine updated_at (das aendert
    # sich bei JEDER spaeteren Aenderung der Anfrage, z.B. Rueckgabe-Bestaetigung,
    # und wuerde die urspruengliche Reaktionszeit sonst wieder ueberschreiben).
    owner_decided_at = db.Column(db.DateTime, nullable=True)
    # owner_comments = db.Column(db.String)
    revisions = db.Column(db.Integer, default=0)
    # proof_of_ownership = db.Column(db.String)

    agreement_status = db.Column(db.String)
    # Ex. in progress, user-accepted, owner-accepted, both-accepted (All Parties Accepted),
    # active (bezahlt, Ausleihe läuft), return-confirmed (beide Seiten bestätigen Rückgabe),
    # completed (Rückgabe bestätigt, Kaution final abgewickelt)
#----------------------------------------------------------------
    # Preis-Snapshot zum Zeitpunkt der beiderseitigen Annahme (CartItem-Preis kann sich sonst noch ändern)
    total_amount_cents = db.Column(db.Integer, nullable=True)
    currency = db.Column(db.String(3), nullable=True, default='eur')

    # Kaution (Sicherheitsleistung)
    deposit_amount_cents = db.Column(db.Integer, nullable=True)
    # none | authorized | captured | partially_captured | released
    deposit_status = db.Column(db.String, nullable=True, default='none')
    deposit_provider = db.Column(db.String, nullable=True)
    deposit_provider_reference = db.Column(db.String, nullable=True)
    deposit_authorized_at = db.Column(db.DateTime, nullable=True)
    withdrawal_consent_at = db.Column(db.DateTime, nullable=True)  # Nachweis: Zustimmung Erlöschen Widerrufsrecht, § 356 Abs. 4 BGB

    payment_provider = db.Column(db.String, nullable=True)
    payment_status = db.Column(db.String, nullable=True)

    user_return_confirmed = db.Column(db.Boolean, nullable=True, default=False)
    owner_return_confirmed = db.Column(db.Boolean, nullable=True, default=False)

    # --- Verbindlichkeit & Zuverlaessigkeit (2026-10-05, core/rental_policy.py) ---
    # Zeitpunkt der verbindlichen Bestaetigung + die DANN geltende Absage-Frist
    # (wird festgeschrieben, damit spaetere Regel-Aenderungen alte Ausleihen nicht aendern)
    confirmed_at = db.Column(db.DateTime, nullable=True)
    # Leihregeln der Institution gelesen und bestaetigt (Fahrplan I27, 2026-11-04): Zeitpunkt, NULL = keine Regeln oder Altbestand
    rules_accepted_at = db.Column(db.DateTime, nullable=True)
    cancel_tier = db.Column(db.String, nullable=True)            # klein | mittel | gross
    cancel_deadline_at = db.Column(db.DateTime, nullable=True)   # Weltzeit
    # Absage NACH der Bestaetigung (Status 'cancelled')
    cancelled_at = db.Column(db.DateTime, nullable=True)
    cancelled_by = db.Column(db.String, nullable=True)           # 'user' | 'owner'
    cancel_class = db.Column(db.String, nullable=True)           # free | late | after_start
    cancel_reason = db.Column(db.String, nullable=True)
    no_show_of = db.Column(db.String, nullable=True)             # 'user' | 'owner': wer nicht erschienen ist
    # Bei der Rueckgabe: Anbieter:in bewertet die Rueckgabe, Mieter:in die Uebergabe
    return_on_time = db.Column(db.Boolean, nullable=True)
    handover_ok = db.Column(db.Boolean, nullable=True)
    # Uebergabe (2026-10-06): Schritt "Uebergeben" im Stand der Ausleihe. Spaeter haengt hier
    # der Versand an (delivery_method 'shipping', Sendungsnummer, Zustellung = Uebergabe).
    handed_over_at = db.Column(db.DateTime, nullable=True)
    handed_over_by = db.Column(db.String, nullable=True)        # 'user' | 'owner'
    completed_at = db.Column(db.DateTime, nullable=True)
    # Erinnerung am Vortag (core/reminders.py, 2026-10-19) -- je einmal, sonst doppelte Glocken/Mails
    pickup_reminded_at = db.Column(db.DateTime, nullable=True)
    return_reminded_at = db.Column(db.DateTime, nullable=True)
    # Rabatt (2026-10-06, core/discounts.py): aus einer Regel der Verleiher:in oder individuell
    discount_percent = db.Column(db.Float, nullable=True)
    discount_cents = db.Column(db.Integer, nullable=True)       # fester Betrag (individuell)
    discount_label = db.Column(db.String, nullable=True)
    discount_source = db.Column(db.String, nullable=True)       # 'rule' | 'owner'
    discount_rule_id = db.Column(db.Integer, nullable=True)
    # Zuverlaessigkeit, Kontext-Prinzip (2026-10-06, core/reliability.py): pro Seite ('user'/'owner')
    # {"statement": Stellungnahme, "objected_at": Widerspruch, "waived_at"/"waived_by": "nicht werten"}
    reliability_notes = db.Column(db.Text, nullable=True)
    # Verantwortungs-Anteile der Crew, bei der Uebergabe eingefroren (core/responsibility.py)
    responsibility_snapshot = db.Column(db.Text, nullable=True)
    # Paket 3 (2026-11-07): Wert und Kaution festhalten, Uebergabe-Code, ueberfaellige Rueckgabe
    agreed_value_cents = db.Column(db.Integer, nullable=True)      # Wert (Wiederbeschaffung) -- setzt die Verleih-Seite beim Zusagen; die Mieter:in quittiert mit der Bestaetigung
    agreed_deposit_cents = db.Column(db.Integer, nullable=True)    # vereinbarte Kaution (None = nicht festgelegt, 0 = keine); geklaert wird sie direkt untereinander
    terms_set_at = db.Column(db.DateTime, nullable=True)
    terms_accepted_at = db.Column(db.DateTime, nullable=True)      # Mieter:in hat mit der verbindlichen Bestaetigung Wert und Kaution quittiert
    handover_verified = db.Column(db.Boolean, nullable=True)       # Uebergabe mit dem Code der Mieter:in bestaetigt (core/handover.py)
    handover_code_tries = db.Column(db.Integer, nullable=True, default=0)
    overdue_reported_at = db.Column(db.DateTime, nullable=True)    # Verleih-Seite hat die Rueckgabe als ueberfaellig gemeldet (core/return_overdue.py)
    return_day_reminded_at = db.Column(db.DateTime, nullable=True)
    overdue_reminded_at = db.Column(db.DateTime, nullable=True)
    # F238 (2026-11-21): Anfragen ohne Antwort (core/request_expiry.py)
    waiting_reminded_at = db.Column(db.DateTime, nullable=True)    # Erinnerung an die Seite, auf die gewartet wird (je Stufe einmal)
    expired_at = db.Column(db.DateTime, nullable=True)             # Anfrage ohne Antwort automatisch abgelaufen (Status 'expired')
    # 16-17-Jaehrige: Eltern haben DIESE Ausleihe bestaetigt (core/age.py)
    parent_approved_at = db.Column(db.DateTime, nullable=True)
    # Inhalte nach 6 Monaten geloescht (core/retention.py, 2026-10-28)
    content_purged_at = db.Column(db.DateTime, nullable=True)
#----------------------------------------------------------------
    #relationships
    #do a cascade to make life easier 
    # this is how everything gets linked up
    # So I likely still need to do the rental agreement form
    # equipment_id = db.Column(db.Integer, db.ForeignKey('equipments.id'))
    owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'))
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    cart_item_id = db.Column(db.Integer, db.ForeignKey('cart_items.id'))
#----------------------------------------------------------------
    # Include a created at date, updated at.
    created_at = db.Column(
    db.DateTime, nullable=False,
    default=datetime.utcnow,
    )

    updated_at = db.Column(
    db.DateTime, nullable=False,
    default=datetime.utcnow,
    onupdate=datetime.utcnow
    )
#----------------------------------------------------------------
    # I need to change agreements back_populates to agreement, not good practice to have it as the table name
    #this hopefully connects it
    user = db.relationship(
        "User", back_populates="agreements"
    )
    # equipment = db.relationship(
    #     "Equipment", back_populates="agreements")
    
    owner = db.relationship(
        "EquipmentOwner", back_populates="agreements"
    )
    cart_item = db.relationship(
    'CartItem', back_populates='agreements', cascade="all, delete")
    
    comment = db.relationship('AgreementComment', back_populates='agreements', cascade="all, delete")

    review = db.relationship('Review', back_populates="agreements")
    #, cascade="all, delete"

    damage_claims = db.relationship('DamageClaim', back_populates='agreement', cascade="all, delete")

    condition_reports = db.relationship('ConditionReport', back_populates='agreement', cascade="all, delete")

    changes = db.relationship('RentalChange', back_populates='agreement', cascade="all, delete",
                              order_by='RentalChange.id')

    #Serialization rules
    serialize_rules = ('-owner', '-user', '-cart_item.agreements', '-cart_item.cart.user.user_favorite','-comment.agreements', '-cart_item.equipment.featured_equipment', '-cart_item.equipment.user_favorite', '-review.agreements', '-damage_claims.agreement', '-condition_reports.agreement', '-changes.agreement')

    # def __repr__(self):

    #     return f"<Rental Agreement: Equipment in {self.location}, Total Price: {self.total_price}, Rental Dates: {self.rental_dates}>"

class RentalChange(db.Model, SerializerMixin):
    """Aenderung einer Ausleihe (Tage/Anzahl) -- 2026-10-05.
    Vor der Zusage aendert die Mieterin direkt (status 'applied'). Danach braucht jede
    Aenderung die ausdrueckliche Zustimmung der anderen Seite. Alle Zeilen bleiben als
    Verlauf sichtbar ("urspruenglich ..., geaendert am ... um ...")."""
    __tablename__ = "rental_changes"

    id = db.Column(db.Integer, primary_key=True)
    agreement_id = db.Column(db.Integer, db.ForeignKey('agreements.id'))
    proposed_by = db.Column(db.String, nullable=False)      # 'user' | 'owner'
    old_start = db.Column(db.String, nullable=True)
    old_end = db.Column(db.String, nullable=True)
    old_quantity = db.Column(db.Integer, nullable=True)
    new_start = db.Column(db.String, nullable=True)
    new_end = db.Column(db.String, nullable=True)
    new_quantity = db.Column(db.Integer, nullable=True)
    note = db.Column(EncryptedString, nullable=True)
    status = db.Column(db.String, default='pending')       # pending | accepted | declined | withdrawn | applied
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    decided_at = db.Column(db.DateTime, nullable=True)
    # Wert und Kaution aendern (2026-11-21): kind 'terms'; beide Werte immer als ganzer neuer Stand (None = nicht festgelegt, 0 = keine Kaution)
    kind = db.Column(db.String, default='period')           # 'period' (Zeitraum/Anzahl) | 'terms' (Wert/Kaution)
    old_value_cents = db.Column(db.Integer, nullable=True)
    new_value_cents = db.Column(db.Integer, nullable=True)
    old_deposit_cents = db.Column(db.Integer, nullable=True)
    new_deposit_cents = db.Column(db.Integer, nullable=True)

    agreement = db.relationship('RentalAgreement', back_populates='changes')
    serialize_rules = ('-agreement',)


class DiscountRule(db.Model, SerializerMixin):
    """Rabatt-Regel einer Verleiher:in (2026-10-06, core/discounts.py) -- fuer eine Anzeige
    oder (equipment_id leer) fuer alle eigenen Anzeigen.
    kind: 'period' (Zeitraum, z. B. Weihnachten) | 'min_days' (ab X Tagen) | 'min_items' (ab X Teilen
    in einer Sammelausleihe)."""
    __tablename__ = "discount_rules"

    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'), nullable=False)
    equipment_id = db.Column(db.Integer, db.ForeignKey('equipments.id'), nullable=True)
    kind = db.Column(db.String, nullable=False)
    percent = db.Column(db.Float, nullable=False)
    start_date = db.Column(db.Date, nullable=True)
    end_date = db.Column(db.Date, nullable=True)
    min_days = db.Column(db.Integer, nullable=True)
    min_items = db.Column(db.Integer, nullable=True)
    label = db.Column(db.String, nullable=True)
    active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    serialize_only = ('id', 'owner_id', 'equipment_id', 'kind', 'percent', 'start_date', 'end_date',
                      'min_days', 'min_items', 'label', 'active', 'created_at')


class MaintenanceRun(db.Model):
    """Einmalige Wartungslaeufe beim Serverstart (z. B. Chats zusammenlegen). Der eindeutige
    Name sorgt dafuer, dass genau EIN Server-Prozess den Lauf ausfuehrt."""
    __tablename__ = "maintenance_runs"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String, unique=True, nullable=False)
    ran_at = db.Column(db.DateTime, default=datetime.utcnow)


#-------------------------Review Comment System---------------

class AgreementComment(db.Model, SerializerMixin):
    __tablename__="agreement_comments"

    id = db.Column(db.Integer, primary_key=True)

    # 2026-09-27: verschluesselt, siehe encryption.py -- private Kommunikation
    # zwischen den beiden Vertragsparteien.
    comment = db.Column(EncryptedString)

    origin = db.Column(db.String)

    created_at = db.Column(
    db.DateTime, nullable=True,
    default=datetime.utcnow,
    )

    updated_at = db.Column(
    db.DateTime, nullable=True,
    default=datetime.utcnow,
    onupdate=datetime.utcnow
    )

    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable= True)
    owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'), nullable= True)
    agreement_id = db.Column(db.Integer, db.ForeignKey('agreements.id'))

    # May need to include an origin column

    agreements = db.relationship('RentalAgreement', back_populates ='comment')

    serialize_rules = ('-agreements.comment', )
    
#-------------------------Cart System---------------
class Cart(db.Model, SerializerMixin):
    __tablename__ = "carts"
    id = db.Column(db.Integer, primary_key=True)
    total = db.Column(db.Integer)
    cart_name = db.Column(db.String, nullable=True)
    cart_status = db.Column(db.String)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=True, default=datetime.utcnow, onupdate=datetime.utcnow)

    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    
    #We'll try this cascade delete first : https://docs.sqlalchemy.org/en/20/orm/cascades.html#cascade-delete-orphan
    cart_item = db.relationship('CartItem', back_populates='cart', cascade="all, delete")
    user = db.relationship ('User', back_populates='cart')

    serialize_rules = ('-cart_item.cart','-cart_item.equipment.agreements','-cart_item.equipment.owner','-user.cart','-user.user_inboxes','-user.agreements', '-user.review','-cart_item.review')

    # Removed this so I can have access to cart_id in cart
    # '-cart_item.cart_id'
    # '-cart_item.equipment.owner.owner_inboxes',
    # Removed the whole owner, no need

    def calculate_total(self):
        #Calculate the total price of all items in the cart
        # self.total = sum(cart_item.total_cost for cart_item in self.cart_item)
        self.total = sum(cart_item.total_cost for cart_item in self.cart_item if cart_item.agreements and cart_item.agreements[0].agreement_status == 'both-accepted')
        db.session.add(self)  # Assuming you want to make the changes in the current session
        db.session.commit()   # Save the changes to the database
        return self.total


class CartItem(db.Model, SerializerMixin):
    __tablename__ = "cart_items"
    id = db.Column(db.Integer, primary_key= True)

    price_cents_at_addition = db.Column(db.Integer)
    price_cents_if_changed = db.Column(db.Integer, nullable = True)
    quantity = db.Column(db.Integer, default=1)
    rental_rate = db.Column(db.String)
    rental_length = db.Column(db.Integer, default=1)

    created_at = db.Column(
    db.DateTime, nullable=False,
    default=datetime.utcnow,
    )

    updated_at = db.Column(
    db.DateTime, nullable=False,
    default=datetime.utcnow,
    onupdate=datetime.utcnow
    )
    
    #Maybe length of rental here,
    cart_id = db.Column(db.Integer, db.ForeignKey('carts.id'))
    equipment_id = db.Column(db.Integer, db.ForeignKey('equipments.id'))

    cart = db.relationship('Cart', back_populates='cart_item')
    equipment = db.relationship('Equipment', back_populates='cart_item')
    agreements = db.relationship('RentalAgreement',back_populates="cart_item", cascade="all, delete")

    # , cascade="all, delete-orphan"

    # review = db.relationship('Review', back_populates="cart_item")

    # serialize_rules = ('-cart.items','-cart.user','-equipment.agreements','-equipment.cart_item','-equipment.owner.owner_inboxes', '-agreements.items', '-agreements.user', '-agreements.owner', '-review.cart_item')

    serialize_rules = ('-cart.cart_item', '-equipment.cart_item', '-agreements,','-agreements.owner','-agreements.user','-review.cart_item','-review.user', '-review.owner' ,'-equipment.owner')

    #not sure if user or owner required here really, they both are referenced in cart (USER) and equipment (OWNER)

    # _total = db.Column('total', db.Integer)
    #Need validations to test for positive integers,
    # @property
    # def total(self):
    #     return self._total
    # @total.setter
    # def total(self, price_cents_at_addition, price_cents_if_changed):
    #     if price_cents_at_addition and isinstance(price_cents_at_addition, int) and price_cents_at_addition > 0:
    #         self.total = (price_cents_at_addition * self.rental_length) * self.quantity
    #     elif price_cents_if_changed and isinstance(price_cents_if_changed, int) and price_cents_if_changed > 0:
    #         self.total = (price_cents_at_addition * self.rental_length) * self.quantity
    #     else:
    #         raise Exception

    # @property
    # def total_cost(self):
    #     price = self.price_cents_if_changed if self.price_cents_if_changed else self.price_cents_at_addition
    #     if isinstance(price, int) and price > 0:
    #         return (price * self.rental_length) * self.quantity
    #     else:
    #     # Handle the case where price is not an int.
    #         raise ValueError("The price must be an integer.")

    @property
    def total_cost(self):
        # Use price_cents_if_changed if it exists and is a valid integer, otherwise use price_cents_at_addition
        price = self.price_cents_if_changed if self.price_cents_if_changed is not None else self.price_cents_at_addition

        # Ensure all components are integers and greater than 0
        if all(isinstance(value, int) and value > 0 for value in [price, self.rental_length, self.quantity]):
            return (price * self.rental_length) * self.quantity
        else:
            raise ValueError("Invalid values for price, rental length, or quantity. All must be positive integers.")
        

    # Need to consider taxes, negative values, need validations here ASAP
        
class OrderHistory(db.Model, SerializerMixin):
    __tablename__="order_history"

    id = db.Column(db.Integer, primary_key=True)
    order_datetime = db.Column(db.DateTime, default=datetime.utcnow)
    total_amount = db.Column(db.Integer)  # For monetary values
    payment_status = db.Column(db.String(50))
    payment_method = db.Column(db.String(50))
    order_status = db.Column(db.String(50))
    delivery_address = db.Column(EncryptedString)   # EquipMe-Rest: Tabelle wird nachts geleert (retention.scrub_legacy_rows); trotzdem verschluesselt (F190)
    order_details = db.Column(db.String)
    estimated_delivery_date = db.Column(db.DateTime)
    actual_delivery_date = db.Column(db.DateTime)
    cancellation_date = db.Column(db.DateTime)
    return_date = db.Column(db.DateTime)
    actual_return_date = db.Column(db.DateTime)
    notes = db.Column(db.String)
    order_number = db.Column(db.String)

    individual_item_total = db.Column(db.Integer)
    
    # Foreign Keys
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'))
    equipment_id = db.Column(db.Integer, db.ForeignKey('equipments.id'))

    # Relationships
    user = db.relationship('User', back_populates='orders')
    owner = db.relationship("EquipmentOwner", back_populates="orders")
    equipment = db.relationship('Equipment', back_populates='orders')

    #Serialize Rules
    # I had to remove the move back to 'equipment.orders' here to remove the order data from my owners orders object
    serialize_rules = ('-user.review','-user.agreements','-user.user_inboxes','-user.cart','-user.orders', '-user.user_favorite','-user.owner_favorite','-owner.agreements','-owner.owner_inboxes','-owner.review','-owner.owner_favorite','-owner.user_favorite','-owner.orders','-owner.equipment','-equipment.cart_item', '-equipment.equipment_price', '-equipment.featured_equipment',  '-equipment.user_favorite', '-equipment.state_history', '-equipment.status', '-equipment.equipment_state_summary', '-equipment.orders',)


class PaymentRecord(db.Model, SerializerMixin):
    __tablename__="payment_records"

    id = db.Column(db.Integer, primary_key=True)
    payment_intent_id = db.Column(db.String(255), nullable=True, unique=True)
    status = db.Column(db.String(50), nullable=True)
    amount_received = db.Column(db.Integer, nullable=True)
    currency = db.Column(db.String(3), nullable=True, default='eur')
    payment_method = db.Column(db.String(50), nullable=True)
    order_datetime = db.Column(db.DateTime, default=datetime.utcnow)
    # Foreign Keys
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    # Reine Referenz-Spalten (bewusst ohne db.relationship) fuer Payout-Abgleich,
    # um keine neuen backrefs auf User/EquipmentOwner/Equipment serialize_rules zu ziehen
    owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'), nullable=True)
    equipment_id = db.Column(db.Integer, db.ForeignKey('equipments.id'), nullable=True)

    # Relationships
    user = db.relationship('User', back_populates='payment_record')

    #Serialize Rules
    serialize_rules = ('user.payment_record',)


class DamageClaim(db.Model, SerializerMixin):
    __tablename__ = "damage_claims"

    id = db.Column(db.Integer, primary_key=True)
    agreement_id = db.Column(db.Integer, db.ForeignKey('agreements.id'))

    # 'user' | 'owner' -- wer die Meldung erstellt hat
    reported_by = db.Column(db.String, nullable=False)
    description = db.Column(db.String, nullable=True)
    amount_claimed_cents = db.Column(db.Integer, nullable=True)
    deposit_amount_applied_cents = db.Column(db.Integer, nullable=True)

    # reported | under_review | settled (Einigung) | confirmed (Schaden bestaetigt) | dismissed
    # | resolved_deposit | resolved_insurer (nur mit Zahlungen/Kaution)
    status = db.Column(db.String, nullable=False, default='reported')
    resolution_notes = db.Column(db.String, nullable=True)
    # Einigung der Beteiligten (Vorbild Airbnb-Konfliktloesung, 2026-10-20): beide bestaetigen -> 'settled'
    settled_user_at = db.Column(db.DateTime, nullable=True)
    settled_owner_at = db.Column(db.DateTime, nullable=True)

    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    resolved_at = db.Column(db.DateTime, nullable=True)

    agreement = db.relationship('RentalAgreement', back_populates='damage_claims')
    photos = db.relationship('DamageClaimPhoto', back_populates='claim', cascade="all, delete")

    serialize_rules = ('-agreement.damage_claims', '-photos.claim')


class DamageClaimPhoto(db.Model, SerializerMixin):
    __tablename__ = "damage_claim_photos"

    id = db.Column(db.Integer, primary_key=True)
    claim_id = db.Column(db.Integer, db.ForeignKey('damage_claims.id'))
    url = db.Column(db.String, nullable=False)
    # 'before' | 'after'
    phase = db.Column(db.String, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    claim = db.relationship('DamageClaim', back_populates='photos')

    serialize_rules = ('-claim.photos',)


class EquipmentDamage(db.Model, SerializerMixin):
    """Dokumentierter Schaden an einer Anzeige (2026-10-06, Vorbild MILES "Vorschaeden").
    Steht bei der Anzeige und in jeder Ausleihe. Zeitstempel setzt der Server und sind nicht
    aenderbar -> klar, ob ein Schaden VOR einer Ausleihe bekannt war. Details: core/damages.py."""
    __tablename__ = "equipment_damages"

    id = db.Column(db.Integer, primary_key=True)
    equipment_id = db.Column(db.Integer, db.ForeignKey('equipments.id'), nullable=False, index=True)
    agreement_id = db.Column(db.Integer, db.ForeignKey('agreements.id'), nullable=True)
    title = db.Column(db.String, nullable=False)          # "Kratzer am Display"
    part = db.Column(db.String, nullable=True)            # Bauteil/Stelle
    kind = db.Column(db.String, nullable=False)           # kratzer|delle|riss|funktion|fehlt|verschmutzung|sonstiges
    severity = db.Column(db.String, nullable=False)       # optisch|leicht|stark
    usage_note = db.Column(db.String, nullable=True)      # Was geht nicht / worauf achten?
    description = db.Column(db.Text, nullable=True)
    unit = db.Column(db.String, nullable=True)            # welches Stueck (Seriennummer), bei mehreren
    photos = db.Column(db.Text, nullable=True)            # JSON [{url, kind: overview|closeup}]
    source = db.Column(db.String, nullable=False)         # listing|handover|claim|admin
    reported_by_type = db.Column(db.String, nullable=True)   # user|owner|admin
    reported_by_id = db.Column(db.Integer, nullable=True)
    status = db.Column(db.String, nullable=False, default='active')  # active|pending|disputed|repaired
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    confirmed_at = db.Column(db.DateTime, nullable=True)
    repaired_at = db.Column(db.DateTime, nullable=True)
    repaired_note = db.Column(db.String, nullable=True)
    repair_photo = db.Column(db.String, nullable=True)
    claim_id = db.Column(db.Integer, db.ForeignKey('damage_claims.id'), nullable=True)
    history = db.Column(db.Text, nullable=True)           # JSON [{at, by, what}]


class CommunityEdit(db.Model, SerializerMixin):
    """Aenderungs-Vorschlag fuer einen Community-Drehort (2026-10-06, Wikipedia-Prinzip).
    Jedes Mitglied darf vorschlagen; Admins und Personen mit hohem Community-Score
    (core/community.py TRUSTED_SCORE) nehmen an, lehnen ab oder aendern vorher ab."""
    __tablename__ = "community_edits"

    id = db.Column(db.Integer, primary_key=True)
    equipment_id = db.Column(db.Integer, db.ForeignKey('equipments.id'), nullable=False, index=True)
    proposer_type = db.Column(db.String, nullable=False)
    proposer_id = db.Column(db.Integer, nullable=False)
    changes = db.Column(db.Text, nullable=False)          # JSON {feld: neuer Wert}
    note = db.Column(db.String, nullable=True)            # Begruendung/Quelle
    status = db.Column(db.String, nullable=False, default='open')  # open|accepted|modified|rejected
    reviewer_type = db.Column(db.String, nullable=True)
    reviewer_id = db.Column(db.Integer, nullable=True)
    review_note = db.Column(db.String, nullable=True)
    applied_changes = db.Column(db.Text, nullable=True)   # JSON, was wirklich uebernommen wurde
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    decided_at = db.Column(db.DateTime, nullable=True)


class TravelingBadge(db.Model, SerializerMixin):
    """Wanderpokal (2026-10-06): gehoert immer der aktuell fuehrenden Person bzw. Anzeige.
    Wechselt der Fuehrende, bekommt die alte Zeile ended_at und es entsteht eine neue."""
    __tablename__ = "traveling_badges"

    id = db.Column(db.Integer, primary_key=True)
    kind = db.Column(db.String, nullable=False, index=True)   # person|equipment|location
    holder_type = db.Column(db.String, nullable=False)        # user|owner|equipment
    holder_id = db.Column(db.Integer, nullable=False)
    score = db.Column(db.Float, nullable=False, default=0)
    since = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    ended_at = db.Column(db.DateTime, nullable=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class SavedSearch(db.Model, SerializerMixin):
    """Gespeicherte Suche mit Benachrichtigung (2026-10-06, core/saved_searches.py).
    kind: equipment|studio|location|all (Anzeigen), project, person. filters: JSON wie im Client."""
    __tablename__ = "saved_searches"

    id = db.Column(db.Integer, primary_key=True)
    person_type = db.Column(db.String, nullable=False)   # immer das Haupt-Konto (canonical_key)
    person_id = db.Column(db.Integer, nullable=False, index=True)
    kind = db.Column(db.String, nullable=False)
    name = db.Column(db.String, nullable=False)
    filters = db.Column(db.Text, nullable=True)
    notify = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    last_match_at = db.Column(db.DateTime, nullable=True)
    match_count = db.Column(db.Integer, nullable=False, default=0)
    notified_day = db.Column(db.Date, nullable=True)
    notified_today = db.Column(db.Integer, nullable=False, default=0)


class ProjectResponsibility(db.Model, SerializerMixin):
    """Verantwortungs-Anteil in einer Projekt-Ausleihe (2026-10-06, core/responsibility.py).
    Innenverhaeltnis der Crew: wer traegt wie viel Prozent, wenn etwas kaputtgeht. Nach aussen
    haftet weiter die buchende Person. Jede Aenderung braucht die Zustimmung der Gegenseite."""
    __tablename__ = "project_responsibilities"

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('projects.id'), nullable=False, index=True)
    project_equipment_id = db.Column(db.Integer, db.ForeignKey('project_equipment.id'), nullable=True)  # None = alle Geraete
    person_type = db.Column(db.String, nullable=False)
    person_id = db.Column(db.Integer, nullable=False)
    percent = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String, nullable=False, default='proposed')  # proposed|active|declined|superseded|withdrawn
    proposed_by_type = db.Column(db.String, nullable=False)
    proposed_by_id = db.Column(db.Integer, nullable=False)
    replaces_id = db.Column(db.Integer, nullable=True)
    note = db.Column(db.String, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    decided_at = db.Column(db.DateTime, nullable=True)


class ParentalConsent(db.Model, SerializerMixin):
    """Zustimmung der Eltern fuer Minderjaehrige (2026-10-06, core/age.py).
    scope 'account': Konto nutzen (14-17); scope 'rental': eine bestimmte Ausleihe (16-17)."""
    __tablename__ = "parental_consents"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    parent_email = db.Column(EncryptedString, nullable=False)
    token_hash = db.Column(db.String(64), nullable=False, unique=True)
    scope = db.Column(db.String, nullable=False, default='account')
    agreement_id = db.Column(db.Integer, db.ForeignKey('agreements.id'), nullable=True)
    status = db.Column(db.String, nullable=False, default='pending')   # pending|confirmed|declined
    liability_accepted = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    decided_at = db.Column(db.DateTime, nullable=True)

    serialize_rules = ('-parent_email', '-token_hash')


class IdentityVerification(db.Model, SerializerMixin):
    """Ausweis-Pruefung (2026-10-06, core/verification.py). Datensparsam: KEINE Ausweis-Bilder,
    keine Ausweisnummer -- nur Ergebnis, Methode, Zeitpunkt, Ablauf und (verschluesselt) das
    bestaetigte Geburtsdatum fuer die Altersregeln."""
    __tablename__ = "identity_verifications"

    id = db.Column(db.Integer, primary_key=True)
    person_type = db.Column(db.String, nullable=False)     # Haupt-Konto (canonical_key)
    person_id = db.Column(db.Integer, nullable=False, index=True)
    method = db.Column(db.String, nullable=False)          # eid|eudi|provider|in_person
    status = db.Column(db.String, nullable=False, default='verified')  # verified|revoked
    name_matches = db.Column(db.Boolean, nullable=False, default=True)
    verified_birth_date = db.Column(EncryptedDate, nullable=True)
    provider_ref = db.Column(db.String, nullable=True)     # undurchsichtige Referenz beim Anbieter
    verified_by = db.Column(db.Integer, nullable=True)     # Admin-ID bei in_person
    note = db.Column(db.String, nullable=True)
    verified_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    expires_at = db.Column(db.DateTime, nullable=False)

    serialize_rules = ('-verified_birth_date', '-provider_ref')


class EquipmentServiceEntry(db.Model, SerializerMixin):
    """Wartungs-/Service-Heft einer Anzeige (2026-10-06): z. B. "Sensor gereinigt", oeffentlich."""
    __tablename__ = "equipment_service_entries"

    id = db.Column(db.Integer, primary_key=True)
    equipment_id = db.Column(db.Integer, db.ForeignKey('equipments.id'), nullable=False, index=True)
    done_on = db.Column(db.Date, nullable=False)
    title = db.Column(db.String, nullable=False)
    note = db.Column(db.String, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class Organization(db.Model, SerializerMixin):
    """Institution (Hochschule, Verein, Kollektiv ...) mit eigenem Bereich (2026-10-06, core/orgs.py).
    Verleiht ueber ein eigenes System-Anbieter-Konto (owner_account_id) -- intern an Mitglieder
    oder oeffentlich. Lizenz: plan 'free' (Grenzen) oder 'pro' (freigeschaltet durch CrewKit)."""
    __tablename__ = "organizations"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String, nullable=False)
    slug = db.Column(db.String, nullable=False, unique=True, index=True)
    kind = db.Column(db.String, nullable=False, default='verein')   # hochschule|schule|verein|kollektiv|firma
    description = db.Column(db.Text, nullable=True)
    city = db.Column(db.String, nullable=True)
    website = db.Column(db.String, nullable=True)
    logo_url = db.Column(db.String, nullable=True)
    join_policy = db.Column(db.String, nullable=False, default='request')   # invite|request
    booking_approval = db.Column(db.String, nullable=False, default='manager')   # manager|auto
    invite_token = db.Column(EncryptedString, nullable=True, unique=True)   # verschluesselt (F190): wird Verwalter:innen wieder angezeigt, Vergleich in Python
    plan = db.Column(db.String, nullable=False, default='free')     # free|pro
    plan_requested_at = db.Column(db.DateTime, nullable=True)
    # Lizenz-Anfrage als Fall (core/cases.py, 2026-10-20): Wunsch der Institution, Stand der Pruefung, Begruendung
    plan_request_note = db.Column(db.String, nullable=True)
    plan_review_status = db.Column(db.String, nullable=True)   # None (offen) | rejected
    plan_review_note = db.Column(db.String, nullable=True)
    plan_decided_at = db.Column(db.DateTime, nullable=True)
    owner_account_id = db.Column(db.Integer, db.ForeignKey('owners.id'), nullable=True)
    created_by_type = db.Column(db.String, nullable=False)
    created_by_id = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    # Ausleih-Regeln (2026-10-07, core/org_rules.py): 'standard' (Vorlage), 'custom' (rules_json), 'none'.
    # Bestehende Institutionen starten mit 'none' -- keine Ueberraschung; neue mit 'standard'.
    rules_mode = db.Column(db.String, nullable=False, default='none')
    rules_json = db.Column(db.Text, nullable=True)
    # Bewerbung statt Selbst-Anlegen (2026-10-19, routes/orgs.py OrgApplications): neue Institutionen starten
    # als 'pending' und sind ueberall unsichtbar, bis ein CrewKit-Admin freischaltet. Bestehende Zeilen: 'active'.
    status = db.Column(db.String, nullable=False, default='active')   # pending|active|rejected|suspended|dissolved
    # Sperre durch die Moderation (2026-10-20): Bereich unsichtbar, Anzeigen vorruebergehend aus (IDs hier zum Wiederherstellen)
    suspended_at = db.Column(db.DateTime, nullable=True)
    suspend_note = db.Column(db.String, nullable=True)
    dissolved_at = db.Column(db.DateTime, nullable=True)   # Gruender:in hat aufgeloest (status 'dissolved', 2026-10-27)
    suspended_listing_ids = db.Column(db.Text, nullable=True)
    application = db.Column(EncryptedString, nullable=True)   # JSON der Bewerbung (enthaelt Kontakt-E-Mail)
    review_note = db.Column(db.String, nullable=True)         # Begruendung bei Ablehnung / Notiz der Admins
    reviewed_at = db.Column(db.DateTime, nullable=True)
    reviewed_by = db.Column(db.Integer, nullable=True)        # users.id des Admins
    # Privatsphaere (2026-10-21, core/orgs.py LOCATION_MODES): None = noch nie gewaehlt -> 'area'
    location_visibility = db.Column(db.String, nullable=True)  # area|members|public
    listed = db.Column(db.Boolean, nullable=False, default=True)             # in "Alle Institutionen" zeigen
    show_member_count = db.Column(db.Boolean, nullable=False, default=True)  # Mitgliederzahl fuer Nicht-Mitglieder
    member_list = db.Column(db.String, nullable=False, default='members')    # members|staff
    # Freiwillig in Suchmaschinen (2026-10-28, core/seo_public.py): oeffentliche Seite /institution/<slug>
    # ohne Personen. Standard aus; nur die Leitung schaltet.
    search_visible = db.Column(db.Boolean, nullable=False, default=False)
    # Sichtbarkeit wie bei Projekten (2026-10-29, core/orgs.py VISIBILITY): None = noch nie gewaehlt -> 'public'
    visibility = db.Column(db.String, nullable=True)   # public|members|hidden
    # Erscheinungsbild (2026-10-29): Kurzzeile, Titelbild (eigener Upload), Akzentfarbe, Links, Ausgabe-Zeiten
    tagline = db.Column(db.String, nullable=True)
    cover_image = db.Column(db.String, nullable=True)
    accent_color = db.Column(db.String, nullable=True)   # cyan|amber|magenta (wie Projekte)
    links_json = db.Column(db.Text, nullable=True)       # [{"type": "instagram", "url": "https://…"}, …]
    pickup_info = db.Column(db.String, nullable=True)    # z. B. "Ausgabe Di + Do 14–16 Uhr, Raum B 0.12"


class OrgDomain(db.Model, SerializerMixin):
    """E-Mail-Domain einer Institution (2026-10-07, core/org_domains.py): wer eine bestaetigte Adresse
    dieser Domain hat, wird ohne Admin-Freigabe Mitglied. Die Institution beweist den Besitz einmal
    per DNS-TXT-Eintrag oder per Mail an eine feste Admin-Adresse der Domain (wie bei SSL-Zertifikaten)."""
    __tablename__ = "org_domains"
    # Zeilen-Nummern nie neu vergeben (Befund 2026-10-07: Bestaetigungs-Links zeigten sonst auf eine neue Domain)
    __table_args__ = {'sqlite_autoincrement': True}

    id = db.Column(db.Integer, primary_key=True)
    org_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=False, index=True)
    domain = db.Column(db.String, nullable=False, index=True)          # klein geschrieben, ohne @
    include_subdomains = db.Column(db.Boolean, nullable=False, default=False)
    token = db.Column(db.String(64), nullable=False)                   # fuer crewkit-verify=<token>
    method = db.Column(db.String, nullable=True)                       # dns|mail (nach Bestaetigung)
    verified_at = db.Column(db.DateTime, nullable=True)
    expires_at = db.Column(db.DateTime, nullable=True)                 # nur 'mail': nach 1 Jahr neu bestaetigen
    last_check_at = db.Column(db.DateTime, nullable=True)
    fail_count = db.Column(db.Integer, nullable=False, default=0)      # DNS-Pruefungen hintereinander fehlgeschlagen
    paused_at = db.Column(db.DateTime, nullable=True)                  # Auto-Beitritt pausiert
    expiry_warned_at = db.Column(db.DateTime, nullable=True)           # 'mail': Erinnerung vor Ablauf verschickt
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class OrgMember(db.Model, SerializerMixin):
    __tablename__ = "org_members"

    id = db.Column(db.Integer, primary_key=True)
    org_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=False, index=True)
    person_type = db.Column(db.String, nullable=False)    # Haupt-Konto (canonical_key)
    person_id = db.Column(db.Integer, nullable=False)
    role = db.Column(db.String, nullable=False, default='member')    # owner|admin|manager|member
    status = db.Column(db.String, nullable=False, default='active')  # active|requested|invited|domain_pending|blocked
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    # Beitritt per E-Mail-Domain (2026-10-07): bestaetigte Adresse (verschluesselt), jaehrlich neu bestaetigen
    domain_email = db.Column(EncryptedString, nullable=True)
    domain_email_pending = db.Column(EncryptedString, nullable=True)   # angefragt, noch nicht bestaetigt
    domain_confirmed_at = db.Column(db.DateTime, nullable=True)
    reconfirm_sent_at = db.Column(db.DateTime, nullable=True)
    # Pflicht-Einweisung (Org-Regel briefing_required): von Manager:innen gesetzt
    briefed_at = db.Column(db.DateTime, nullable=True)


class ConditionReport(db.Model, SerializerMixin):
    __tablename__ = "condition_reports"

    id = db.Column(db.Integer, primary_key=True)
    agreement_id = db.Column(db.Integer, db.ForeignKey('agreements.id'), nullable=False)
    # 'pickup' | 'return'
    phase = db.Column(db.String, nullable=False, default='pickup')
    # 'user' | 'owner' -- wer hat den Bericht erstellt
    created_by = db.Column(db.String, nullable=False)
    # Checkliste als JSON, z.B. [{"label": "Kratzer am Gehäuse", "checked": true}, ...]
    checklist = db.Column(db.JSON, nullable=True)
    notes = db.Column(db.String, nullable=True)
    # 'pending' | 'confirmed' | 'disputed'
    status = db.Column(db.String, nullable=False, default='pending')
    dispute_notes = db.Column(db.String, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    confirmed_at = db.Column(db.DateTime, nullable=True)

    agreement = db.relationship('RentalAgreement', back_populates='condition_reports')
    photos = db.relationship('ConditionReportPhoto', back_populates='report', cascade="all, delete")

    serialize_rules = ('-agreement.condition_reports', '-photos.report')


class ConditionReportPhoto(db.Model, SerializerMixin):
    __tablename__ = "condition_report_photos"

    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(db.Integer, db.ForeignKey('condition_reports.id'))
    image_url = db.Column(db.String, nullable=False)
    caption = db.Column(db.String, nullable=True)

    report = db.relationship('ConditionReport', back_populates='photos')

    serialize_rules = ('-report',)


class Review(db.Model, SerializerMixin):
    __tablename__ = "reviews"
    id = db.Column(db.Integer, primary_key=True)

    review_stars = db.Column(db.Integer)
    review_comment = db.Column(db.String)
    reviewer_type = db.Column(db.String) # Owner Or User 

    created_at = db.Column(
    db.DateTime, nullable=True,
    default=datetime.utcnow,
    )

    updated_at = db.Column(
    db.DateTime, nullable=True,
    default=datetime.utcnow,
    onupdate=datetime.utcnow
    )

    # cart_item_id = db.Column(db.Integer, db.ForeignKey('cart_items.id'))
    agreement_id = db.Column(db.Integer, db.ForeignKey('agreements.id'))
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'))

    # cart_item = db.relationship('CartItem', back_populates='review')
    agreements = db.relationship('RentalAgreement',back_populates="review")
    user = db.relationship ('User', back_populates='review')
    owner = db.relationship("EquipmentOwner", back_populates="review")
    attributes = db.relationship('ReviewAttribute', back_populates='review', cascade="all, delete-orphan")

    #Serialize Rules
    serialize_rules = ('-cart_item.review', '-user.review', '-owner.review', '-agreements.review', '-attributes.review')


class ReviewAttribute(db.Model, SerializerMixin):
    __tablename__ = "review_attributes"
    id = db.Column(db.Integer, primary_key=True)
    review_id = db.Column(db.Integer, db.ForeignKey('reviews.id'))
    attribute = db.Column(db.String, nullable=False)
    is_positive = db.Column(db.Boolean)

    review = db.relationship('Review', back_populates='attributes')

    serialize_rules = ('-review',)

#-------------------------Message System---------------

class Message(db.Model, SerializerMixin):
    __tablename__ = "messages"

    id = db.Column(db.Integer, primary_key=True)
    recipient_id = db.Column(db.Integer)
    sender_id = db.Column(db.Integer)

    context_id = db.Column(db.Integer, nullable = True)
    user_type = db.Column(db.String)

    # subject = db.Column(db.String, nullable = True)
    # 2026-09-27: verschluesselt, siehe encryption.py -- private Nachrichten.
    content = db.Column(EncryptedString)
    message_status = db.Column(db.String, nullable = True)
    # Moderation (2026-10-05): ab 3 unabhaengigen Meldungen vorlaeufig ausgeblendet,
    # nach Pruefung ggf. entfernt (Inhalt geloescht, Platzhalter bleibt)
    hidden_by_reports_at = db.Column(db.DateTime, nullable=True)
    removed_by_moderation_at = db.Column(db.DateTime, nullable=True)
    # Link-Karten unter der Nachricht (JSON-Liste [{kind, id, label}], kind: equipment |
    # project | agreement) und Art der Nachricht ('rental_request' = automatische Anfrage-
    # Nachricht). Seit 2026-10-05 (ein Chat pro Person, Kontext ueber Links statt Themen).
    links = db.Column(db.Text, nullable=True)
    auto_kind = db.Column(db.String, nullable=True)

    created_at = db.Column(
    db.DateTime, nullable=False,
    default=datetime.utcnow,
    )

    thread_id = db.Column(db.Integer, db.ForeignKey('threads.id'))
    thread = db.relationship('Thread', back_populates='messages')


    serialize_rules = ('-thread.user_inboxes', '-thread.user_inboxes.thread', '-thread.owner_inboxes', '-thread.owner_inboxes.thread' )

    # I also have to consider attaching an equipment ID. Maybe equipment quotes can be a table also?


class Thread(db.Model, SerializerMixin):
    __tablename__ = "threads"

    id = db.Column(db.Integer, primary_key=True)
    subject = db.Column(db.String, nullable=True)
    source = db.Column(db.String, nullable=True)  # 'profile' or 'equipment'
    equipment_id = db.Column(db.Integer, db.ForeignKey('equipments.id'), nullable=True)
    # Nachrichtenanfrage (2026-10-05, wie bei Signal): Direktnachrichten (source 'profile') von
    # Personen ohne gemeinsames Projekt/Kollaborateur-Verbindung landen als Anfrage.
    # None = normales Gespraech | 'pending' | 'accepted' | 'declined'
    request_status = db.Column(db.String, nullable=True)
    request_from_type = db.Column(db.String, nullable=True)
    request_from_id = db.Column(db.Integer, nullable=True)
    #Need to incorporate something like user_delete & owner_delete

    messages = db.relationship('Message', back_populates='thread', cascade="all, delete")
    user_inboxes = db.relationship("UserInbox", back_populates="thread")
    owner_inboxes = db.relationship("OwnerInbox", back_populates="thread")
    equipment = db.relationship('Equipment', backref='threads')

    serialize_rules = ('-user_inboxes.thread', '-owner_inboxes.thread','-user_inboxes.user.agreements', '-user_inboxes.user.cart', '-user_inboxes.user.review', '-user_inboxes.user.orders', '-user_inboxes.user.user_favorite','-user_inboxes.user.owner_favorite', '-user_inboxes.user._password_hash','-owner_inboxes.owner._password_hash','-owner_inboxes.owner.equipment', '-owner_inboxes.owner.agreements', '-owner_inboxes.owner.owner_favorite', '-owner_inboxes.owner.orders', '-owner_inboxes.owner.user_favorite', '-owner_inboxes.owner.user_favorite','-messages.thread', '-equipment.cart_item', '-equipment.owner', '-equipment.images', '-equipment.featured_equipment', '-equipment.user_favorite', '-equipment.state_history', '-equipment.status', '-equipment.equipment_state_summary', '-equipment.orders', '-equipment.equipment_price', '-equipment.threads')

class UserInbox(db.Model, SerializerMixin):
    __tablename__ = "user_inboxes"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    thread_id = db.Column(db.Integer, db.ForeignKey('threads.id'))

    user = db.relationship("User", back_populates="user_inboxes")
    thread = db.relationship("Thread", back_populates="user_inboxes", cascade="all, delete")

    serialize_rules = ('-user.user_inboxes', '-thread.user_inboxes', '-thread.owner_inboxes')

class OwnerInbox(db.Model, SerializerMixin):
    __tablename__ = "owner_inboxes"

    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'))
    thread_id = db.Column(db.Integer, db.ForeignKey('threads.id'))

    owner = db.relationship("EquipmentOwner", back_populates="owner_inboxes")
    thread = db.relationship("Thread", back_populates="owner_inboxes", cascade="all, delete")

    serialize_rules = ('-owner.owner_inboxes', '-thread.owner_inboxes', '-thread.user_inboxes')

#-------------------------Film/Video Skills System---------------

class SkillCategory(db.Model, SerializerMixin):
    """Categories for grouping film/video production skills"""
    __tablename__ = "skill_categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String, unique=True, nullable=False)
    description = db.Column(db.String, nullable=True)
    order = db.Column(db.Integer, default=0)  # For display ordering

    # Relationships
    skills = db.relationship('Skill', back_populates='skill_category', cascade="all, delete")

    serialize_rules = ('-skills.skill_category',)

class Skill(db.Model, SerializerMixin):
    """Represents a film/video production skill"""
    __tablename__ = "skills"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String, unique=True, nullable=False)
    skill_category_id = db.Column(db.Integer, db.ForeignKey('skill_categories.id'))
    description = db.Column(db.String, nullable=True)
    icon = db.Column(db.String, nullable=True)  # Icon/emoji for UI display
    sub_category = db.Column(db.String, nullable=True)  # Gruppe innerhalb Kategorie (z.B. "Instrumente — Holzbläser")

    # Relationships
    skill_category = db.relationship('SkillCategory', back_populates='skills')
    user_skills = db.relationship('UserSkill', back_populates='skill', cascade="all, delete")

    serialize_rules = ('-skill_category.skills', '-user_skills.skill')

class UserSkill(db.Model, SerializerMixin):
    """Junction table linking users/owners to their skills with experience level"""
    __tablename__ = "user_skills"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'), nullable=True)
    skill_id = db.Column(db.Integer, db.ForeignKey('skills.id'))
    experience_level = db.Column(db.String, default='Beginner')  # Beginner, Intermediate, Advanced, Professional
    years_experience = db.Column(db.Integer, nullable=True)
    primary_skill = db.Column(db.Boolean, default=False)  # Flag for primary/main skill
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationships
    user = db.relationship('User', back_populates='user_skills')
    owner = db.relationship('EquipmentOwner', back_populates='owner_skills')
    skill = db.relationship('Skill', back_populates='user_skills')

    serialize_rules = ('-user.user_skills', '-owner.owner_skills', '-skill.user_skills')

#-------------------------Community Features---------------

class AppScore(db.Model, SerializerMixin):
    """Tracks community helpfulness scores for users and owners"""
    __tablename__ = "app_scores"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'), nullable=True)
    total_score = db.Column(db.Integer, default=0)
    equipment_shared_count = db.Column(db.Integer, default=0)
    equipment_rented_count = db.Column(db.Integer, default=0)
    reviews_given_count = db.Column(db.Integer, default=0)
    positive_reviews_received = db.Column(db.Integer, default=0)
    helpful_actions_count = db.Column(db.Integer, default=0)
    community_contributions = db.Column(db.Integer, default=0)
    last_updated = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    user = db.relationship('User', back_populates='app_score', uselist=False)
    owner = db.relationship('EquipmentOwner', back_populates='app_score', uselist=False)
    score_history = db.relationship('AppScoreHistory', back_populates='app_score', cascade="all, delete")

    serialize_rules = ('-user.app_score', '-owner.app_score', '-score_history.app_score')

    def calculate_total_score(self):
        """Calculate total app score based on various metrics"""
        self.total_score = (
            (self.equipment_shared_count * 10) +
            (self.equipment_rented_count * 5) +
            (self.reviews_given_count * 2) +
            (self.positive_reviews_received * 15) +
            (self.helpful_actions_count * 3) +
            (self.community_contributions * 20)
        )
        self.last_updated = datetime.utcnow()
        db.session.commit()
        return self.total_score

class AppScoreHistory(db.Model, SerializerMixin):
    """Tracks historical changes to app scores for transparency"""
    __tablename__ = "app_score_history"

    id = db.Column(db.Integer, primary_key=True)
    app_score_id = db.Column(db.Integer, db.ForeignKey('app_scores.id'))
    action_type = db.Column(db.String)  # equipment_shared, positive_review, etc.
    points_change = db.Column(db.Integer)
    description = db.Column(db.String, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationships
    app_score = db.relationship('AppScore', back_populates='score_history')

    serialize_rules = ('-app_score.score_history',)

class RegionalRanking(db.Model, SerializerMixin):
    """Stores regional leaderboards based on location and app scores"""
    __tablename__ = "regional_rankings"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'), nullable=True)
    region_type = db.Column(db.String)  # city, state, country
    region_name = db.Column(db.String)  # e.g., "Chicago", "IL", "US"
    rank = db.Column(db.Integer)
    app_score = db.Column(db.Integer)
    last_calculated = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationships
    user = db.relationship('User', back_populates='rankings')
    owner = db.relationship('EquipmentOwner', back_populates='rankings')

    serialize_rules = ('-user.rankings', '-owner.rankings')


#-------------------------Projekte / Sammelbestellungen---------------

class Project(db.Model, SerializerMixin):
    """Film-Projekte mit Drehtagen, Drehorten, Equipment- und Crew-Bedarf"""
    __tablename__ = "projects"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String, nullable=False)
    description = db.Column(db.Text, nullable=True)
    privacy = db.Column(db.String, default='public')  # 'public' or 'collaborators'
    status = db.Column(db.String, default='planning')  # 'planning', 'active', 'completed', 'cancelled'
    genre = db.Column(db.String, nullable=True)  # 'Kurzfilm', 'Musikvideo', 'Dokumentarfilm', etc.
    creator_role = db.Column(db.String, nullable=True)  # Rolle des Erstellers, z.B. "Regie"
    tags = db.Column(db.String, nullable=True)  # Kommagetrennte Suchbegriffe
    result_description = db.Column(db.Text, nullable=True)  # Endergebnis-Text (für abgeschlossene Projekte)
    result_video_url = db.Column(db.String, nullable=True)  # Link zum fertigen Film

    # --- Schaufenster: das, was ein Projekt von außen attraktiv macht ---
    # Ein Titelbild ist der mit Abstand groesste Hebel dafuer, ob jemand ueberhaupt
    # klickt. Bewusst EIN Bild (nicht die ganze Galerie) -- die Vorschaukarte laedt
    # nur dieses eine, damit die Uebersichtsseite schnell bleibt.
    cover_image = db.Column(db.String, nullable=True)
    # Kleine, kuratierte Gestaltungsfreiheit fuer den Ersteller: eine Akzentfarbe aus
    # dem fp-Theme. Bewusst KEIN freies Farbfeld -- sonst zerfaellt das Design und
    # Texte werden unlesbar (Kontrast). Erlaubt: cyan | amber | magenta
    accent_color = db.Column(db.String, default='cyan')
    # Kurzer Aufmacher fuer die Vorschaukarte (die lange description bleibt innen).
    tagline = db.Column(db.String, nullable=True)
    # Veroeffentlicht (sichtbar fuer die Zielgruppe aus `privacy`) oder versteckt (nur das
    # Team sieht es -- Entwurf/pausiert), wie bei Anzeigen. NULL = Altbestand = veroeffentlicht.
    is_published = db.Column(db.Boolean, default=True, nullable=True)
    # Kopie eines anderen Projekts (nur zur Info, bewusst ohne Fremdschluessel/Kaskade)
    copied_from_id = db.Column(db.Integer, nullable=True)
    # Von der Moderation verborgen (2026-10-20): das Team kann es nicht selbst wieder veroeffentlichen
    moderation_hidden_at = db.Column(db.DateTime, nullable=True)
    moderation_reason = db.Column(db.String, nullable=True)
    # Freiwillig in Suchmaschinen (2026-10-28, core/seo_public.py): Seite /film/<id> ohne Personen-Namen.
    # Nur Projekt-Admins, nur fertige Filme ohne Minderjaehrige; Zustimmung mit Zeit + Person festgehalten.
    search_visible = db.Column(db.Boolean, nullable=False, default=False)
    search_consent_at = db.Column(db.DateTime, nullable=True)
    search_consent_by = db.Column(db.String, nullable=True)   # 'user:3' / 'owner:5'

    owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'), nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    owner = db.relationship('EquipmentOwner', backref='projects')
    user = db.relationship('User', backref='projects')
    dates = db.relationship('ProjectDate', back_populates='project', cascade="all, delete")
    locations = db.relationship('ProjectLocation', back_populates='project', cascade="all, delete")
    equipment_needs = db.relationship('ProjectEquipment', back_populates='project', cascade="all, delete")
    crew_needs = db.relationship('ProjectCrew', back_populates='project', cascade="all, delete")
    images = db.relationship('ProjectImage', back_populates='project', cascade="all, delete")
    links = db.relationship('ProjectLink', back_populates='project', cascade="all, delete")
    members = db.relationship('ProjectMember', back_populates='project', cascade="all, delete")
    tasks = db.relationship('ProjectTask', back_populates='project', cascade="all, delete")
    reactions = db.relationship('ProjectReaction', back_populates='project', cascade="all, delete")
    comments = db.relationship('ProjectComment', back_populates='project', cascade="all, delete")
    applications = db.relationship('ProjectApplication', back_populates='project', cascade="all, delete")
    channels = db.relationship('ProjectChannel', back_populates='project', cascade="all, delete")

    serialize_rules = (
        # '-tasks' ist PFLICHT: Aufgaben sind Produktions-Interna und duerfen NIE
        # ueber to_dict() nach aussen gelangen. Sie werden ausschliesslich ueber den
        # eigenen, geschuetzten Endpoint /project/<id>/tasks ausgeliefert; nach aussen
        # gibt es nur die aggregierte Fortschrittszahl (siehe serialize_project_for_viewer).
        '-tasks',
        # Gleiche Begruendung: Reaktionen/Kommentare/Bewerbungen haben eigene Endpoints
        # mit eigener Zugriffslogik. Bewerbungen sind besonders heikel -- wer sich wo
        # beworben hat, geht nur die Projektleitung und die Person selbst etwas an.
        '-reactions', '-comments', '-applications', '-search_consent_by',
        # Team-Chat: nur ueber die geschuetzten Endpoints in routes/project_chat.py
        '-channels',
        '-owner.projects', '-user.projects',
        '-dates.project', '-locations.project',
        '-equipment_needs.project', '-crew_needs.project', '-images.project', '-links.project',
        '-members.project',
        '-owner.equipment', '-owner.agreements', '-owner.owner_inboxes', '-owner.review',
        '-owner.owner_favorite', '-owner.user_favorite', '-owner.orders', '-owner.owner_skills',
        '-owner.app_score', '-owner.rankings', '-owner._password_hash',
        '-user.agreements', '-user.user_inboxes', '-user.cart', '-user.review',
        '-user.orders', '-user.user_favorite', '-user.owner_favorite', '-user.user_skills',
        '-user.app_score', '-user.rankings', '-user._password_hash',
        '-members.user.agreements', '-members.user.cart', '-members.user.review',
        '-members.user.user_inboxes', '-members.user.orders', '-members.user.user_favorite',
        '-members.user.owner_favorite', '-members.user.user_skills', '-members.user.app_score',
        '-members.user.rankings', '-members.user._password_hash',
        '-members.owner.equipment', '-members.owner.agreements', '-members.owner.owner_inboxes',
        '-members.owner.review', '-members.owner.owner_favorite', '-members.owner.user_favorite',
        '-members.owner.orders', '-members.owner.owner_skills', '-members.owner.app_score',
        '-members.owner.rankings', '-members.owner._password_hash',
    )


class ProjectDate(db.Model, SerializerMixin):
    """Drehtage eines Projekts"""
    __tablename__ = "project_dates"

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('projects.id'))
    date = db.Column(db.Date, nullable=False)
    label = db.Column(db.String, nullable=True)  # z.B. "Drehtag 1", "Aufbau", "Abbau"
    start_time = db.Column(db.String, nullable=True)
    end_time = db.Column(db.String, nullable=True)
    # Dispo / Call Sheet je Drehtag (core/callsheet.py, 2026-10-19). Notfallkontakt verschluesselt (Name + Telefon).
    call_time = db.Column(db.String, nullable=True)          # Treffen am Set, HH:MM
    meeting_point = db.Column(db.String, nullable=True)
    location_id = db.Column(db.Integer, nullable=True)       # ProjectLocation dieses Tages; leer = alle Drehorte
    day_notes = db.Column(db.Text, nullable=True)            # Ablauf, Kleidung, Verpflegung ...
    emergency_contact = db.Column(EncryptedString, nullable=True)

    project = db.relationship('Project', back_populates='dates')

    serialize_rules = ('-project',)


class CalendarFeedToken(db.Model):
    """Geheimer Kalender-Link "Meine Drehtage" (core/calendar_feed.py, 2026-11-04, Fahrplan I22).
    Hoechstens einer je Nutzerkonto, NUR der Hash des Schluessels wird gespeichert (ein Datenbank-Leck gibt keinen Zugang).
    Bewusst ohne SerializerMixin: wird nie ausgeliefert. Beim Loeschen des Kontos entfernt (core/account_deletion.py)."""
    __tablename__ = "calendar_feed_tokens"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, unique=True)
    token_hash = db.Column(db.String(64), nullable=False, unique=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    last_used_at = db.Column(db.DateTime, nullable=True)


class ProjectLocation(db.Model, SerializerMixin):
    """Drehorte eines Projekts"""
    __tablename__ = "project_locations"

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('projects.id'))
    name = db.Column(db.String, nullable=False)
    address = db.Column(EncryptedString, nullable=True)   # Strasse/Hausnummer verschluesselt (F190); PLZ/Ort lesbar
    postal_code = db.Column(db.String, nullable=True)  # 2026-10-04, fuer Adress-Vorschlaege (AddressFields.jsx)
    city = db.Column(db.String, nullable=True)
    state = db.Column(db.String, nullable=True)
    notes = db.Column(db.String, nullable=True)

    project = db.relationship('Project', back_populates='locations')

    serialize_rules = ('-project',)


class ProjectEquipment(db.Model, SerializerMixin):
    """Equipment-Bedarf eines Projekts"""
    __tablename__ = "project_equipment"

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('projects.id'))
    equipment_id = db.Column(db.Integer, db.ForeignKey('equipments.id'), nullable=True)
    description = db.Column(db.String, nullable=True)
    category = db.Column(db.String, nullable=True)  # 'Kamera', 'Licht', 'Drehort', etc. (offene Suche)
    location_hint = db.Column(db.String, nullable=True)  # z.B. "Wald nähe Düsseldorf" für Drehort-Suche
    status = db.Column(db.String, default='needed')  # 'needed', 'requested', 'secured'
    for_dates = db.Column(db.String, nullable=True)  # Comma-separated date IDs or "all"
    # Ausleihe, die aus diesem Bedarf angefragt wurde -- der Bedarf zieht ihren Stand mit
    # (core/rental_flow.py sync_project_need; vorher blieb er nach der Zusage "angefragt").
    agreement_id = db.Column(db.Integer, nullable=True)

    project = db.relationship('Project', back_populates='equipment_needs')
    equipment = db.relationship('Equipment', backref='project_equipment')

    serialize_rules = ('-project', '-equipment.project_equipment', '-equipment.cart_item', '-equipment.owner', '-equipment.images', '-equipment.featured_equipment', '-equipment.user_favorite', '-equipment.state_history', '-equipment.status', '-equipment.equipment_state_summary', '-equipment.orders', '-equipment.equipment_price', '-equipment.threads')


class ProjectCrew(db.Model, SerializerMixin):
    """Crew-Bedarf eines Projekts"""
    __tablename__ = "project_crew"

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('projects.id'))
    owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'), nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    role_name = db.Column(db.String, nullable=False)  # "Kamera", "Ton", "Regie" etc.
    status = db.Column(db.String, default='needed')  # 'needed', 'requested' (eingeladen), 'confirmed' (zugesagt)
    # Offene Rolle: vor (Cast) oder hinter der Kamera (Crew) + Department (2026-10-04)
    kind = db.Column(db.String, default='crew', nullable=True)  # 'crew' | 'cast'
    department = db.Column(db.String, nullable=True)
    description = db.Column(db.String, nullable=True)  # z. B. Frau, Mitte 20, Tanzerfahrung
    for_dates = db.Column(db.String, nullable=True)

    project = db.relationship('Project', back_populates='crew_needs')
    owner = db.relationship('EquipmentOwner', backref='project_crew')
    user = db.relationship('User', backref='project_crew')

    serialize_rules = ('-project', '-owner.project_crew', '-user.project_crew', '-owner._password_hash', '-user._password_hash')


class ProjectImage(db.Model, SerializerMixin):
    """Bilder eines Projekts"""
    __tablename__ = "project_images"

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('projects.id'))
    image_url = db.Column(db.String, nullable=False)
    # Bildunterschrift, z. B. "Drehort", "Lageplan", "Behind the Scenes" (2026-10-05)
    caption = db.Column(db.String, nullable=True)
    # Oeffentlich (Plakat-Ansicht) oder nur fuers Team. NULL = Altbestand = oeffentlich;
    # neue Bilder starten "nur Team" (ein Lageplan gehoert nicht ins Netz).
    is_public = db.Column(db.Boolean, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=True)

    project = db.relationship('Project', back_populates='images')

    serialize_rules = ('-project',)


class ProjectLink(db.Model, SerializerMixin):
    """Links eines Projekts (Vimeo, YouTube, etc.)"""
    __tablename__ = "project_links"

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('projects.id'))
    url = db.Column(db.String, nullable=False)
    label = db.Column(db.String, nullable=True)
    link_type = db.Column(db.String, nullable=True)  # 'vimeo', 'youtube', 'drive', 'script', 'other'
    # Oeffentlich oder nur fuers Team (Drehbuch, Dispo ...). NULL = Altbestand: Vimeo/YouTube
    # gelten als oeffentlich (Teaser), alles andere als intern -- siehe is_link_public().
    is_public = db.Column(db.Boolean, nullable=True)

    project = db.relationship('Project', back_populates='links')

    serialize_rules = ('-project',)


class ProjectMember(db.Model, SerializerMixin):
    """Mitglieder eines Projekts mit Rollen und Berechtigungen"""
    __tablename__ = "project_members"

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('projects.id'))
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'), nullable=True)
    role_display = db.Column(db.String, nullable=True)  # Funktion: Regie, Hauptrolle, 1st AC ...
    permission_level = db.Column(db.String, default='collaborator')  # 'admin', 'editor', 'collaborator' (= Nur lesen)
    is_contact_person = db.Column(db.Boolean, default=False)
    added_at = db.Column(db.DateTime, default=datetime.utcnow)
    # Team-Modell (Umbau Projekte Schritt 3, 2026-10-04): wer eingeladen wird, ist erst nach
    # eigener Zusage dabei. 'invited' | 'active' | 'declined'; NULL (Altdaten) = 'active'.
    # Nur 'active' zaehlt fuer Rechte, Aufgaben, Kontaktdaten (core/project_access.py).
    status = db.Column(db.String, default='active', nullable=True)
    # Bereich: 'cast' oder ein Crew-Department (siehe core/project_fields.DEPARTMENTS)
    department = db.Column(db.String, nullable=True)
    invited_at = db.Column(db.DateTime, nullable=True)
    responded_at = db.Column(db.DateTime, nullable=True)

    project = db.relationship('Project', back_populates='members')
    user = db.relationship('User', backref='project_memberships')
    owner = db.relationship('EquipmentOwner', backref='project_memberships')

    serialize_rules = (
        '-project',
        '-user.project_memberships', '-user.projects',
        '-user.agreements', '-user.user_inboxes', '-user.cart', '-user.review',
        '-user.orders', '-user.user_favorite', '-user.owner_favorite', '-user.user_skills',
        '-user.app_score', '-user.rankings', '-user._password_hash', '-user.project_crew',
        '-owner.project_memberships', '-owner.projects',
        '-owner.equipment', '-owner.agreements', '-owner.owner_inboxes', '-owner.review',
        '-owner.owner_favorite', '-owner.user_favorite', '-owner.orders', '-owner.owner_skills',
        '-owner.app_score', '-owner.rankings', '-owner._password_hash', '-owner.project_crew',
    )


class ProjectTask(db.Model, SerializerMixin):
    """Aufgaben innerhalb eines Projekts -- die 'Werkstatt'-Seite.

    BEWUSST SCHLANK: eine flache Liste mit erledigt/offen, optionaler Zuweisung
    und optionalem Termin. Kein Gantt, keine Unteraufgaben, keine Abhaengigkeiten.
    Begruendung: Amateur-/Indie-Crews brauchen eine gemeinsame Liste, kein
    Projektmanagement-Werkzeug -- alles darueber hinaus wird nicht benutzt und
    macht die Oberflaeche langsam und einschuechternd. Der Fortschrittsbalken
    ergibt sich einfach aus erledigt/gesamt.
    """
    __tablename__ = "project_tasks"

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('projects.id'))
    title = db.Column(db.String, nullable=False)
    notes = db.Column(db.Text, nullable=True)
    is_done = db.Column(db.Boolean, default=False)
    due_date = db.Column(db.Date, nullable=True)
    # Wem gehoert die Aufgabe? Beide optional -- eine Aufgabe darf auch niemandem
    # zugewiesen sein ("muss noch jemand machen").
    assigned_user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    assigned_owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    completed_at = db.Column(db.DateTime, nullable=True)

    project = db.relationship('Project', back_populates='tasks')
    assigned_user = db.relationship('User', foreign_keys=[assigned_user_id])
    assigned_owner = db.relationship('EquipmentOwner', foreign_keys=[assigned_owner_id])

    # Nur die Anzeigefelder der zugewiesenen Person -- sonst zieht die Aufgabenliste
    # komplette Nutzerobjekte nach (Leak + Ladezeit, siehe CREWKIT_CORE.md 6.6).
    serialize_rules = (
        '-project',
        '-assigned_user', '-assigned_owner',
    )

    def to_dict_slim(self):
        """Kompakte Form fuer die Aufgabenliste inkl. Name der zugewiesenen Person."""
        person = self.assigned_user or self.assigned_owner
        return {
            'id': self.id,
            'title': self.title,
            'notes': self.notes,
            'is_done': self.is_done,
            'due_date': self.due_date.isoformat() if self.due_date else None,
            'assigned_user_id': self.assigned_user_id,
            'assigned_owner_id': self.assigned_owner_id,
            'assigned_name': f"{person.firstName} {person.lastName}" if person else None,
            'assigned_image': getattr(person, 'profileImage', None) if person else None,
            'completed_at': utc_iso(self.completed_at),
        }


class Block(db.Model):
    """Blockieren (2026-10-05): wer blockiert ist, kann der anderen Person keine Nachrichten
    mehr schicken -- und umgekehrt. Gespeichert wird das HAUPT-Konto beider Personen
    (canonical_key, core/collaborators.py), geprueft ueber beide Konten."""
    __tablename__ = "blocks"

    id = db.Column(db.Integer, primary_key=True)
    blocker_type = db.Column(db.String, nullable=False)
    blocker_id = db.Column(db.Integer, nullable=False)
    blocked_type = db.Column(db.String, nullable=False)
    blocked_id = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class ThreadParticipant(db.Model, SerializerMixin):
    """Wer nimmt an einem Gespräch teil -- generisch, für BELIEBIGE Kombinationen.

    Ersetzt die alte Annahme "ein Thread = genau ein User + ein Owner". Damit können
    sich auch zwei User (zwei Filmschaffende) oder zwei Owner schreiben -- die
    eigentliche Vernetzungs-Funktion der Plattform. Ein Thread hat i.d.R. zwei
    Teilnehmer, das Modell erlaubt aber auch mehr (spätere Gruppen-Threads).

    participant_type: 'user' | 'owner'
    Die alten UserInbox/OwnerInbox-Tabellen bleiben vorerst bestehen (werden beim
    Anlegen parallel mitgeschrieben, solange Altcode sie noch liest), aber das
    Lesen/Zugriffsprüfen läuft ab jetzt über dieses Modell.
    """
    __tablename__ = "thread_participants"

    id = db.Column(db.Integer, primary_key=True)
    thread_id = db.Column(db.Integer, db.ForeignKey('threads.id'))
    participant_type = db.Column(db.String, nullable=False)   # 'user' | 'owner'
    participant_id = db.Column(db.Integer, nullable=False)
    # Ungelesen-Zähler pro Teilnehmer: bis wann hat diese Person den Thread gesehen?
    last_read_at = db.Column(db.DateTime, nullable=True)
    # "Chat löschen" (Nutzerfeedback 2026-09-29): entfernt den Thread NUR aus MEINER
    # eigenen Übersicht (wie bei WhatsApp/iMessage üblich) -- der/die andere Teilnehmer*in
    # sieht weiterhin alles, nichts wird wirklich geloescht. Kommt eine neue Nachricht
    # nach diesem Zeitpunkt an, taucht der Thread bei mir automatisch wieder auf.
    hidden_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    thread = db.relationship('Thread', backref=db.backref('participants', cascade='all, delete-orphan'))

    serialize_rules = ('-thread',)


class ProjectReaction(db.Model, SerializerMixin):
    """Emoji-Reaktion auf ein Projekt -- die niedrigschwelligste Form der Beteiligung.

    Absicht: Wer ein Projekt spannend findet, soll das mit EINEM Klick zeigen können,
    ohne einen Kommentar formulieren zu müssen. Das erzeugt frühe Resonanz für
    Erstellende (psychologisch wichtig: ein Projekt, auf das niemand reagiert, fühlt
    sich tot an) und ist die Einstiegsdroge für echte Beteiligung.

    Eine Reaktion pro Person pro Projekt -- erneutes Klicken schaltet um/entfernt.
    """
    __tablename__ = "project_reactions"

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('projects.id'))
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'), nullable=True)
    emoji = db.Column(db.String, nullable=False)   # aus fester Auswahl, siehe app.py
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    project = db.relationship('Project', back_populates='reactions')
    user = db.relationship('User', foreign_keys=[user_id])
    owner = db.relationship('EquipmentOwner', foreign_keys=[owner_id])

    serialize_rules = ('-project', '-user', '-owner')


class ProjectChannel(db.Model):
    """Team-Chat eines Projekts (Umbau Projekte Schritt 5, 2026-10-05): ein Kanal "Alle"
    (is_general, alle zugesagten Teammitglieder) plus Unterkanaele, z. B. pro Department.
    NUR fuers Team -- oeffentliche Fragen laufen ueber ProjectComment. Getrennt vom privaten
    Nachrichtensystem (Thread/Message). Regeln: routes/project_chat.py."""
    __tablename__ = "project_channels"

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('projects.id'), nullable=False)
    name = db.Column(db.String, nullable=False)
    department = db.Column(db.String, nullable=True)   # wie DEPARTMENTS in core/project_fields.py
    is_general = db.Column(db.Boolean, default=False)
    is_closed = db.Column(db.Boolean, default=False)   # geschlossen = nur noch lesen (Archiv)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    project = db.relationship('Project', back_populates='channels')
    members = db.relationship('ProjectChannelMember', back_populates='channel', cascade="all, delete-orphan")
    messages = db.relationship('ProjectChatMessage', back_populates='channel', cascade="all, delete-orphan")
    reads = db.relationship('ProjectChannelRead', back_populates='channel', cascade="all, delete-orphan")


class ProjectChannelMember(db.Model):
    """Wer ist in einem Unterkanal? (Der Kanal "Alle" braucht keine Zeilen.)"""
    __tablename__ = "project_channel_members"

    id = db.Column(db.Integer, primary_key=True)
    channel_id = db.Column(db.Integer, db.ForeignKey('project_channels.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'), nullable=True)
    added_at = db.Column(db.DateTime, default=datetime.utcnow)

    channel = db.relationship('ProjectChannel', back_populates='members')


class ProjectChatMessage(db.Model):
    __tablename__ = "project_chat_messages"

    id = db.Column(db.Integer, primary_key=True)
    channel_id = db.Column(db.Integer, db.ForeignKey('project_channels.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'), nullable=True)
    # verschluesselt wie private Nachrichten (encryption.py)
    content = db.Column(EncryptedString)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    deleted_at = db.Column(db.DateTime, nullable=True)   # geloescht: Zeile bleibt, Inhalt weg
    hidden_by_reports_at = db.Column(db.DateTime, nullable=True)      # siehe Message
    removed_by_moderation_at = db.Column(db.DateTime, nullable=True)

    channel = db.relationship('ProjectChannel', back_populates='messages')
    user = db.relationship('User', foreign_keys=[user_id])
    owner = db.relationship('EquipmentOwner', foreign_keys=[owner_id])


class ProjectChannelRead(db.Model):
    """Bis zu welcher Nachricht hat eine Person einen Kanal gelesen? (fuer "3 neu")"""
    __tablename__ = "project_channel_reads"

    id = db.Column(db.Integer, primary_key=True)
    channel_id = db.Column(db.Integer, db.ForeignKey('project_channels.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'), nullable=True)
    last_read_id = db.Column(db.Integer, default=0)

    channel = db.relationship('ProjectChannel', back_populates='reads')


class ProjectComment(db.Model, SerializerMixin):
    """Öffentlicher Kommentar am Projekt (die "Pinnwand").

    Bewusst KEIN Chat: Beiträge bleiben stehen, sind durchsuchbar und für später
    Dazukommende lesbar. Ein Chat verliert Informationen; eine Pinnwand baut sie auf.
    Wer das Projekt sehen darf, darf auch kommentieren -- die Sichtbarkeitsstufe des
    Projekts steuert also automatisch mit, wer mitreden kann.
    """
    __tablename__ = "project_comments"

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('projects.id'))
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'), nullable=True)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    hidden_by_reports_at = db.Column(db.DateTime, nullable=True)      # siehe Message
    removed_by_moderation_at = db.Column(db.DateTime, nullable=True)

    project = db.relationship('Project', back_populates='comments')
    user = db.relationship('User', foreign_keys=[user_id])
    owner = db.relationship('EquipmentOwner', foreign_keys=[owner_id])

    serialize_rules = ('-project', '-user', '-owner')

    def to_dict_slim(self):
        person = self.user or self.owner
        # Shadow-Owner-Vereinheitlichung (siehe attach_linked_account_ids in app.py):
        # ein Owner-Autor mit verknuepftem User-Account soll auf dessen EINES
        # oeffentliches Profil verlinken, nicht ein getrenntes Owner-Profil.
        author_linked_user_id = None
        if self.owner and self.owner.email_hash:
            linked = User.query.filter_by(email_hash=self.owner.email_hash).first()
            author_linked_user_id = linked.id if linked else None
        moderation = 'removed' if self.removed_by_moderation_at else ('hidden' if self.hidden_by_reports_at else None)
        return {
            'id': self.id,
            'content': None if moderation else self.content,
            'moderation': moderation,
            'created_at': utc_iso(self.created_at),
            'author_name': f"{person.firstName} {person.lastName}" if person else 'Unbekannt',
            'author_image': getattr(person, 'profileImage', None) if person else None,
            'author_id': person.id if person else None,
            'author_type': 'user' if self.user else ('owner' if self.owner else None),
            'author_linked_user_id': author_linked_user_id,
        }


class ProjectApplication(db.Model, SerializerMixin):
    """Bewerbung auf eine offene Stelle ODER Angebot von Equipment.

    Das Gegenstück zu den bestehenden Anfragen: bisher konnte nur das PROJEKT auf
    Leute zugehen (ProjectCrewRequest/ProjectEquipmentRequest). Von außen konnte
    niemand sagen "ich mache mit". Genau das ist aber der natürliche Weg, wenn
    jemand ein Projekt entdeckt -- und der wichtigste Hebel, damit offene Stellen
    tatsächlich besetzt werden.

    Genau EINES von beiden ist gesetzt:
      project_crew_id      -> Bewerbung auf eine Rolle
      project_equipment_id -> Angebot für einen Equipment-Bedarf
    """
    __tablename__ = "project_applications"

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('projects.id'))
    project_crew_id = db.Column(db.Integer, db.ForeignKey('project_crew.id'), nullable=True)
    project_equipment_id = db.Column(db.Integer, db.ForeignKey('project_equipment.id'), nullable=True)
    # Welches eigene Equipment wird konkret angeboten (optional -- man darf auch
    # unverbindlich "ich hätte da was" schreiben)
    offered_equipment_id = db.Column(db.Integer, db.ForeignKey('equipments.id'), nullable=True)

    applicant_user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    applicant_owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'), nullable=True)
    message = db.Column(EncryptedString, nullable=True)   # private Nachricht an die Projekt-Leitung -> verschluesselt wie Chats (F190)
    status = db.Column(db.String, default='pending')   # pending | accepted | declined
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    decided_at = db.Column(db.DateTime, nullable=True)

    project = db.relationship('Project', back_populates='applications')
    applicant_user = db.relationship('User', foreign_keys=[applicant_user_id])
    applicant_owner = db.relationship('EquipmentOwner', foreign_keys=[applicant_owner_id])
    offered_equipment = db.relationship('Equipment', foreign_keys=[offered_equipment_id])

    serialize_rules = ('-project', '-applicant_user', '-applicant_owner', '-offered_equipment')

    def to_dict_slim(self):
        person = self.applicant_user or self.applicant_owner
        eq = self.offered_equipment
        return {
            'id': self.id,
            'project_crew_id': self.project_crew_id,
            'project_equipment_id': self.project_equipment_id,
            'message': self.message,
            'status': self.status,
            'created_at': utc_iso(self.created_at),
            'applicant_name': f"{person.firstName} {person.lastName}" if person else 'Unbekannt',
            'applicant_image': getattr(person, 'profileImage', None) if person else None,
            'applicant_id': person.id if person else None,
            'applicant_type': 'user' if self.applicant_user else ('owner' if self.applicant_owner else None),
            'offered_equipment': {'id': eq.id, 'name': eq.name, 'make': eq.make} if eq else None,
        }


class EquipmentBlockedDate(db.Model, SerializerMixin):
    """Manuell geblockte Tage für Equipment (Owner-seitig)"""
    __tablename__ = "equipment_blocked_dates"

    id = db.Column(db.Integer, primary_key=True)
    equipment_id = db.Column(db.Integer, db.ForeignKey('equipments.id'))
    date = db.Column(db.Date, nullable=False)
    reason = db.Column(db.String, nullable=True)  # z.B. "Eigener Dreh", "Wartung"

    equipment = db.relationship('Equipment', backref='blocked_dates')

    serialize_rules = ('-equipment',)


class Report(db.Model, SerializerMixin):
    __tablename__ = "reports"
    id = db.Column(db.Integer, primary_key=True)

    # Wer meldet
    reporter_id = db.Column(db.Integer, nullable=False)
    reporter_type = db.Column(db.String)  # 'user' oder 'owner'

    # Was wird gemeldet
    report_type = db.Column(db.String)  # 'person', 'equipment', 'rental'
    reported_user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    reported_owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'), nullable=True)
    reported_equipment_id = db.Column(db.Integer, db.ForeignKey('equipments.id'), nullable=True)
    reported_agreement_id = db.Column(db.Integer, db.ForeignKey('agreements.id'), nullable=True)

    # Kategorie + Beschreibung
    category = db.Column(db.String, nullable=False)
    description = db.Column(db.Text, nullable=True)

    # Snapshot (JSON-String)
    snapshot = db.Column(EncryptedString, nullable=True)   # seit 2026-10-20 verschluesselt (Alt-Zeilen: Klartext, wird gelesen)
    # Weitere Melde-Ziele (2026-10-20): project | review | place_review -> target_id
    target_kind = db.Column(db.String, nullable=True)
    target_id = db.Column(db.Integer, nullable=True)

    # Gemeldeter INHALT (Moderations-Konzept 2026-10-05, CREWKIT_PROJEKTAUFBAU.md Abschnitt 9):
    # eine Nachricht/Chat-Nachricht/Kommentar + eingefrorener Beweis-Ausschnitt (je 5 Nachrichten
    # davor/danach, die die meldende Person ohnehin sehen konnte; auf Anfrage + Zustimmung 10).
    # Admins sehen NUR diesen Ausschnitt, nie den ganzen Chat; jeder Abruf wird protokolliert.
    content_kind = db.Column(db.String, nullable=True)   # 'direct' | 'team_chat' | 'comment'
    content_id = db.Column(db.Integer, nullable=True)
    evidence = db.Column(EncryptedString, nullable=True)  # JSON, verschluesselt
    evidence_window = db.Column(db.Integer, nullable=True)
    evidence_deleted_at = db.Column(db.DateTime, nullable=True)  # 90 Tage nach Abschluss geloescht
    expansion_requested_at = db.Column(db.DateTime, nullable=True)
    expansion_answer = db.Column(db.String, nullable=True)  # 'granted' | 'declined'
    is_emergency = db.Column(db.Boolean, default=False)
    decision = db.Column(db.String, nullable=True)  # 'no_violation' | 'content_removed' | 'warning'
    decision_reason = db.Column(db.Text, nullable=True)  # geht als Begruendung an die gemeldete Person

    # Status
    status = db.Column(db.String, default='pending')

    # Admin-Bearbeitung
    admin_notes = db.Column(db.Text, nullable=True)
    resolved_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    resolved_at = db.Column(db.DateTime, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # '-evidence': der Beweis-Ausschnitt geht NIE ueber die Listen raus, nur ueber den
    # protokollierten Einzelabruf GET /admin/report/<id>/evidence
    serialize_rules = ('-reported_user', '-reported_owner', '-reported_equipment', '-reported_agreement', '-evidence')


class FeedbackSubmission(db.Model, SerializerMixin):
    """Freiform-Feedback/Bug-Reports frueher Nutzer -- bewusst getrennt vom `Report`-Modell
    (das meldet Fehlverhalten anderer Nutzer, hier geht es um die Plattform selbst).
    Ermoeglicht Fehlererkennung ohne eigenes Support-Team, siehe CREWKIT_CORE.md."""
    __tablename__ = "feedback_submissions"
    id = db.Column(db.Integer, primary_key=True)

    # Absender optional -- auch nicht eingeloggte Besucher koennen Feedback geben
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('owners.id'), nullable=True)
    contact_email = db.Column(EncryptedString, nullable=True)  # falls nicht eingeloggt und Rückmeldung gewünscht; verschluesselt (F190)

    category = db.Column(db.String, nullable=False, default='other')  # 'bug', 'idea', 'other'; Kontaktformular: 'contact', 'appeal'
    message = db.Column(db.Text, nullable=False)
    page_url = db.Column(db.String, nullable=True)  # von welcher Seite abgeschickt
    # Kontaktformular (2026-10-20; vorher nur eine Mail, nichts im Admin-Bereich): Betreff, Name (ohne Login),
    # Bezug eines Widerspruchs auf eine Massnahme der Moderation, z. B. 'report:12', 'project:5', 'user:7', 'org:3'
    subject = db.Column(db.String, nullable=True)
    contact_name = db.Column(EncryptedString, nullable=True)   # verschluesselt (F190)
    reference = db.Column(db.String, nullable=True)

    status = db.Column(db.String, default='open')  # 'open', 'resolved'
    admin_notes = db.Column(db.Text, nullable=True)
    resolved_at = db.Column(db.DateTime, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', backref='feedback_submissions')
    owner = db.relationship('EquipmentOwner', backref='feedback_submissions')

    serialize_rules = (
        '-user.feedback_submissions', '-user._password_hash', '-user.agreements', '-user.user_inboxes',
        '-user.cart', '-user.review', '-user.orders', '-user.user_favorite', '-user.owner_favorite',
        '-user.user_skills', '-user.app_score', '-user.rankings', '-user.projects', '-user.project_memberships',
        '-user.project_crew',
        '-owner.feedback_submissions', '-owner._password_hash', '-owner.equipment', '-owner.agreements',
        '-owner.owner_inboxes', '-owner.review', '-owner.owner_favorite', '-owner.user_favorite',
        '-owner.orders', '-owner.owner_skills', '-owner.app_score', '-owner.rankings', '-owner.projects',
        '-owner.project_memberships', '-owner.project_crew',
    )


class AdminAuditLog(db.Model, SerializerMixin):
    __tablename__ = "admin_audit_logs"
    id = db.Column(db.Integer, primary_key=True)
    admin_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    action = db.Column(db.String, nullable=False)
    target_type = db.Column(db.String)
    target_id = db.Column(db.Integer)
    details = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    serialize_rules = ()


class SystemNotification(db.Model, SerializerMixin):
    __tablename__ = "system_notifications"
    id = db.Column(db.Integer, primary_key=True)
    recipient_id = db.Column(db.Integer, nullable=False)
    recipient_type = db.Column(db.String, nullable=False)  # 'user' | 'owner'
    title = db.Column(db.String, nullable=False)
    body = db.Column(db.String, nullable=False)
    type = db.Column(db.String, default='info')  # 'info' | 'warning' | 'action'
    action_url = db.Column(db.String, nullable=True)
    action_label = db.Column(db.String, nullable=True)
    is_read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    serialize_rules = ()


class PushSubscription(db.Model, SerializerMixin):
    """Web-Push-Abo eines Browsers/Geraets (2026-11-21, core/push.py). Freiwillig. Endpunkt und beide Schluessel liegen verschluesselt in der DB;
    gesucht wird ueber endpoint_hash (HMAC). Ein Konto hat hoechstens core/push.MAX_PER_ACCOUNT Geraete. Nichts davon geht je in eine Antwort."""
    __tablename__ = "push_subscriptions"
    id = db.Column(db.Integer, primary_key=True)
    account_type = db.Column(db.String, nullable=False)       # 'user' | 'owner' (Anmelde-Konto; die Nummern ueberschneiden sich!)
    account_id = db.Column(db.Integer, nullable=False, index=True)
    endpoint_hash = db.Column(db.String, nullable=False, unique=True)
    endpoint = db.Column(EncryptedString, nullable=False)
    p256dh = db.Column(EncryptedString, nullable=False)
    auth = db.Column(EncryptedString, nullable=False)
    device_label = db.Column(db.String, nullable=True)         # grob ("Chrome · Android"), nie der volle User-Agent
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_seen_at = db.Column(db.DateTime, default=datetime.utcnow)   # Lebenszeichen des Geraets (Einschalten, App-Start)
    last_success_at = db.Column(db.DateTime, nullable=True)
    failures = db.Column(db.Integer, default=0)

    serialize_rules = ('-endpoint', '-p256dh', '-auth', '-endpoint_hash')


class LocationReview(db.Model, SerializerMixin):
    __tablename__ = "location_reviews"
    id = db.Column(db.Integer, primary_key=True)
    equipment_id = db.Column(db.Integer, db.ForeignKey('equipments.id'), nullable=False)
    reviewer_id = db.Column(db.Integer, nullable=False)
    reviewer_type = db.Column(db.String, nullable=False)  # 'user' | 'owner'
    still_exists = db.Column(db.Boolean, nullable=True)
    shooting_allowed = db.Column(db.Boolean, nullable=True)
    access_quality = db.Column(db.Integer, nullable=True)   # 1-5
    atmosphere = db.Column(db.Integer, nullable=True)        # 1-5
    notes = db.Column(db.Text, nullable=True)
    visited_at = db.Column(db.Date, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    serialize_rules = ()


# ================================ SPRINT 9: ANONYME ANALYTICS ================================

class AnalyticsEvent(db.Model, SerializerMixin):
    """Anonymes Ereignis-Tracking. KEINE personenbezogenen Daten."""
    __tablename__ = "analytics_events"
    id = db.Column(db.Integer, primary_key=True)
    # Ereignistyp: 'page_view', 'equipment_view', 'search', 'login',
    #              'registration', 'message_sent', 'rental_request', 'location_view'
    event_type = db.Column(db.String, nullable=False)
    # JSON-Metadaten (anonymisiert): z.B. {"page": "/equipment", "listing_type": "studio"}
    event_data = db.Column(db.Text, nullable=True)
    # Browser-Session-ID (aus sessionStorage, KEIN persistentes Cookie)
    session_id = db.Column(db.String, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    serialize_rules = ()


class AnalyticsDailySnapshot(db.Model, SerializerMixin):
    """Tägliche Zusammenfassung — Rohdaten werden nach 90 Tagen gelöscht."""
    __tablename__ = "analytics_daily_snapshots"
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.Date, unique=True, nullable=False)
    # Event-Zähler (aus analytics_events berechnet)
    total_events = db.Column(db.Integer, default=0)
    page_views = db.Column(db.Integer, default=0)
    equipment_views = db.Column(db.Integer, default=0)
    location_views = db.Column(db.Integer, default=0)
    searches = db.Column(db.Integer, default=0)
    logins = db.Column(db.Integer, default=0)
    registrations = db.Column(db.Integer, default=0)
    unique_sessions = db.Column(db.Integer, default=0)
    # Plattform-Zustand (aus DB gezählt)
    total_users = db.Column(db.Integer, default=0)
    total_owners = db.Column(db.Integer, default=0)
    total_equipment = db.Column(db.Integer, default=0)
    active_equipment = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    serialize_rules = ()



class Collaboration(db.Model, SerializerMixin):
    """Manuelle Kollaborateur-Verbindung zwischen zwei Personen (wie Freundschaften:
    Anfrage -> Annahme, Entscheidung 2026-10-01). Die AUTOMATISCHEN Kollaborateure
    ueber Projekte werden NICHT gespeichert, sondern bei jeder Anfrage neu berechnet
    -- siehe core/collaborators.py.

    Personen werden mit ihrem "Haupt-Konto" gespeichert: das Nutzerkonto, falls es
    eines gibt, sonst das Anbieter-Konto (canonical_key in core/collaborators.py).
    status: 'pending' (wartet auf Antwort), 'accepted', 'declined' (bleibt 30 Tage
    stehen, damit niemand mit Anfragen zugeschuettet werden kann)."""
    __tablename__ = "collaborations"
    id = db.Column(db.Integer, primary_key=True)
    requester_type = db.Column(db.String, nullable=False)  # 'user' | 'owner'
    requester_id = db.Column(db.Integer, nullable=False)
    target_type = db.Column(db.String, nullable=False)     # 'user' | 'owner'
    target_id = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String, default='pending', nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    responded_at = db.Column(db.DateTime, nullable=True)

    serialize_rules = ()


class AdminCase(db.Model):
    """Wer kuemmert sich, wartet der Fall auf eine Antwort? Je Fall eine Zeile (core/cases.py, 2026-10-20).
    Vorbild Zendesk/Freshdesk: "Uebernehmen" verhindert, dass zwei Admins denselben Fall bearbeiten."""
    __tablename__ = 'admin_cases'
    __table_args__ = (db.UniqueConstraint('case_type', 'case_id', name='uq_admin_case'),)
    id = db.Column(db.Integer, primary_key=True)
    case_type = db.Column(db.String, nullable=False)
    case_id = db.Column(db.Integer, nullable=False)
    assigned_admin_id = db.Column(db.Integer, nullable=True)
    assigned_at = db.Column(db.DateTime, nullable=True)
    waiting_on = db.Column(db.String, nullable=True)       # None | 'parties' (Rueckfrage offen)
    last_activity_at = db.Column(db.DateTime, nullable=True)


class CaseNote(db.Model):
    """Verlauf eines Falls (Vorbild GitHub/Zendesk): interne Notizen der Admins und Rueckfragen/Antworten mit den
    Beteiligten haengen am Fall statt in einem allgemeinen Kommentarfeld. Text verschluesselt."""
    __tablename__ = 'case_notes'
    id = db.Column(db.Integer, primary_key=True)
    case_type = db.Column(db.String, nullable=False, index=True)
    case_id = db.Column(db.Integer, nullable=False, index=True)
    author_type = db.Column(db.String, nullable=False)     # admin | user | owner | system
    author_id = db.Column(db.Integer, nullable=True)
    body = db.Column(EncryptedString, nullable=False)
    visibility = db.Column(db.String, nullable=False, default='internal')   # internal | parties
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class PostalGeo(db.Model):
    """Mittelpunkt einer PLZ fuer die Kartenansicht in Entdecken (core/geo.py, 2026-10-20). Einmal bei OpenStreetMap
    (Nominatim) nachgeschlagen und gespeichert -- keine Personendaten, nur PLZ -> Bereich."""
    __tablename__ = 'postal_geo'
    postal_code = db.Column(db.String, primary_key=True)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    failed = db.Column(db.Boolean, default=False, nullable=False)
    looked_up_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class ProjectExpense(db.Model):
    """Kosten im Projekt teilen (2026-10-20, Vorbild Splitwise/Tricount, core/project_costs.py). kind 'expense' = Ausgabe,
    die sich die genannten Personen teilen; 'payment' = Ausgleich (paid_by hat an split_among[0] gezahlt).
    Personen als Schluessel 'user:12' / 'owner:3' (bleiben gueltig, wenn jemand das Team verlaesst)."""
    __tablename__ = 'project_expenses'
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('projects.id'), nullable=False, index=True)
    kind = db.Column(db.String, nullable=False, default='expense')
    title = db.Column(db.String, nullable=False)
    amount_cents = db.Column(db.Integer, nullable=False)
    paid_by = db.Column(db.String, nullable=False)
    split_among = db.Column(db.Text, nullable=False)          # JSON-Liste von Schluesseln
    created_by = db.Column(db.String, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class CspViolation(db.Model):
    """Gezaehlte CSP-Meldungen der Browser (2026-10-20): Grundlage fuer "CSP scharf schalten" ohne Server-Logs.
    Keine IP, kein Konto -- nur Regel, blockierte Quelle, Seite (ohne Tokens) und Zaehler."""
    __tablename__ = 'csp_violations'
    __table_args__ = (db.UniqueConstraint('directive', 'blocked', 'page', name='uq_csp_violation'),)
    id = db.Column(db.Integer, primary_key=True)
    directive = db.Column(db.String, nullable=False)
    blocked = db.Column(db.String, nullable=False)
    page = db.Column(db.String, nullable=False)
    source = db.Column(db.String, nullable=True)
    count = db.Column(db.Integer, nullable=False, default=0)
    first_seen = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    last_seen = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class AccountTotp(db.Model):
    """Zwei-Faktor-Anmeldung per Authenticator-App (TOTP, RFC 6238; 2026-10-20, core/two_factor.py). Eigene Tabelle statt
    Spalten an User/EquipmentOwner: Geheimnis und Codes koennen so nie ueber ein to_dict() eines Kontos nach aussen gelangen.
    Pflicht fuer Admins, freiwillig fuer alle anderen. account_type 'user' (auch Admins) | 'owner'."""
    __tablename__ = 'account_totp'
    __table_args__ = (db.UniqueConstraint('account_type', 'account_id', name='uq_account_totp'),)
    id = db.Column(db.Integer, primary_key=True)
    account_type = db.Column(db.String, nullable=False)
    account_id = db.Column(db.Integer, nullable=False)
    secret = db.Column(EncryptedString, nullable=True)           # aktiv (Base32)
    pending_secret = db.Column(EncryptedString, nullable=True)   # Einrichtung laeuft, noch nicht bestaetigt
    pending_at = db.Column(db.DateTime, nullable=True)           # seit wann; 24 h lang bleibt der Schluessel gleich
    enabled_at = db.Column(db.DateTime, nullable=True)
    last_step = db.Column(db.Integer, nullable=True)             # zuletzt benutzter 30-s-Schritt (Code nur einmal gueltig)
    recovery_hashes = db.Column(db.Text, nullable=True)          # JSON-Liste, HMAC-SHA256 der Wiederherstellungs-Codes
    failed_count = db.Column(db.Integer, nullable=False, default=0)
    failed_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class Announcement(db.Model):
    """Ankuendigung fuer alle (2026-10-20, Entscheidung Gruender): Leiste oben auf jeder Seite, z. B. Wartung oder neue
    Regeln. Nur Admins legen an; endet automatisch (ends_at) oder von Hand (ended_at). routes/announcements.py."""
    __tablename__ = 'announcements'
    id = db.Column(db.Integer, primary_key=True)
    text = db.Column(db.String, nullable=False)
    level = db.Column(db.String, nullable=False, default='info')   # info | warning
    link = db.Column(db.String, nullable=True)                     # eigener Pfad (/...) oder https-Adresse
    starts_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    ends_at = db.Column(db.DateTime, nullable=False)
    ended_at = db.Column(db.DateTime, nullable=True)
    created_by = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
