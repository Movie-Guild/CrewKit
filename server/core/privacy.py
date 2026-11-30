"""Privatsphaere: Sichtbarkeits-Stufen, Schwaerzen von Kontaktdaten, Verknuepfung Nutzer/Shadow-Owner und die Logik der zentralen Personen-Schutzschicht. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
from core.activity import inactive_months, last_logins, months_from_text
from core.collaborators import collaborator_keys
from models import EquipmentOwner, User
# --- Ende Importe ---


#-----------------------------------------------------PRIVACY / SICHTBARKEIT------------------------------------------------------------------
# Einheitliches 4-Stufen-Sichtbarkeitssystem, verwendet fuer Projekte, Equipment-Zuordnungen
# und Profil-Kontaktfelder (address/phone/email_visibility). Eine Stelle fuer die Logik statt
# pro Endpoint eigene Redaktions-Sonderfaelle -- siehe CREWKIT_CORE.md fuer die volle Erklaerung.
PRIVACY_LEVELS = ['private', 'collaborators', 'members', 'public']

def privacy_rank(level):
    try:
        return PRIVACY_LEVELS.index(level)
    except ValueError:
        return PRIVACY_LEVELS.index('collaborators')  # unbekannter/fehlender Wert -> restriktiver Default


def viewer_privacy_clearance(target_level, *, is_authenticated, is_collaborator):
    """Darf DIESER Betrachter Inhalte mit target_level sehen?"""
    rank = privacy_rank(target_level)
    if rank == PRIVACY_LEVELS.index('public'):
        return True
    if rank == PRIVACY_LEVELS.index('members'):
        return is_authenticated
    if rank == PRIVACY_LEVELS.index('collaborators'):
        return is_collaborator
    # 'private' -- strenger als 'collaborators': die Ersteller:in ist als ProjectMember
    # automatisch selbst Kollaborateur:in, wer sonst noch is_collaborator ist (z.B. gezielt
    # eingeladen), darf ein privates Projekt ebenfalls sehen.
    return is_collaborator

def redact_person_identity(person_dict, *, reveal):
    """Ersetzt Name/Foto/genaue Adresse durch generische Platzhalter, wenn reveal=False.
    Wird IMMER angewendet (nicht nutzerkonfigurierbar) sobald ein Projekt/Profil einem
    Publikum unterhalb der 'collaborators'-Stufe gezeigt wird -- das ist die feste
    Privacy-Untergrenze, die Konflikte ohne zusätzliche Nutzer-Einstellungen auflöst."""
    if reveal or not person_dict:
        return person_dict
    role = person_dict.get('profession') or person_dict.get('creator_role') or ''
    first = (person_dict.get('firstName') or '')[:1]
    redacted = dict(person_dict)
    redacted['firstName'] = f"{first}." if first else 'Ein'
    redacted['lastName'] = 'CrewKit-Mitglied'
    redacted['profileImage'] = None
    redacted['bio'] = None
    redacted['phone'] = None
    redacted['email'] = None
    redacted['address'] = None
    redacted['address_line_2'] = None
    redacted['postal_code'] = None
    if redacted.get('city'):
        pass  # Stadt bleibt sichtbar -- Grobstandort ist Teil des "Lust auf mehr"-Zwecks
    redacted['_identity_redacted'] = True
    if role:
        redacted['profession'] = role
    return redacted

def redact_contact_fields(person_dict, *, is_authenticated, is_collaborator):
    """Wendet address/phone/email_visibility eines User/Owner tatsaechlich an (vorher
    nur im Model definiert, aber nie durchgesetzt -- siehe CREWKIT_CORE.md 6.6)."""
    if not person_dict:
        return person_dict
    result = dict(person_dict)
    for field, vis_field in (('phone', 'phone_visibility'), ('email', 'email_visibility'), ('address', 'address_visibility')):
        level = result.get(vis_field) or 'collaborators'
        # "Versteckt" (private) heisst bei Kontaktdaten: niemand ausser der Person selbst (2026-10-21). Vorher galt die
        # Projekt-Regel (private = Kollaborateure duerfen) -- Projektpartner sahen "verstecktes" Telefon und E-Mail.
        if level == 'private' or not viewer_privacy_clearance(level, is_authenticated=is_authenticated, is_collaborator=is_collaborator):
            result[field] = None
            if field == 'address':
                result['address_line_2'] = None
                result['postal_code'] = None
    # Mobilitaet (Auto/Fuehrerschein) -- ein gemeinsames Sichtbarkeits-Feld fuer beide
    # (Nutzerfeedback 2026-09-30). None statt False, damit "nicht sichtbar" von "hat
    # tatsaechlich keinen Fuehrerschein" unterscheidbar bleibt -- wichtig fuer den
    # Personen-Filter weiter unten (siehe Users.get), der auf genau dieser Unterscheidung
    # aufbaut, um niemanden ungewollt in gefilterten Ergebnissen preiszugeben.
    # Verfuegbarkeit (2026-10-20): nur fuer eingeloggte Mitglieder -- wann jemand frei ist, geht Gaeste nichts an
    if not is_authenticated:
        for key in ('available_days', 'available_from', 'available_note'):
            if key in result:
                result[key] = None
    mobility_level = result.get('mobility_visibility') or 'collaborators'
    if mobility_level == 'private' or not viewer_privacy_clearance(mobility_level, is_authenticated=is_authenticated, is_collaborator=is_collaborator):
        result['has_car'] = None
        result['has_drivers_license'] = None
    return result

def redact_contact_fields_bulk(items, *, id_key, is_owner_target, viewer_id, viewer_role):
    """Wie redact_contact_fields, aber fuer Listen (GET /users, GET /equipment_owners).

    2026-09-21: diese beiden List-Endpoints lieferten phone/email/address ungeschuetzt
    aus -- redact_contact_fields existierte laengst, wurde aber nur auf den Einzelprofil-
    Endpoints (GET /user/<id>, GET /equipment_owner/<id>) angewendet. Jede Person, die
    /users oder /equipment_owners aufrief (kein Login noetig), bekam die Kontaktdaten
    ALLER Nutzer, unabhaengig von deren visibility-Einstellungen. Ueber PeopleList.jsx
    real ausnutzbar.

    Kollaborateur-Status ueber collaborator_keys() (core/collaborators.py) -- einmal pro
    Anfrage berechnet, nicht pro Person.
    """
    if not items:
        return items
    is_authenticated = viewer_id is not None

    if not is_authenticated or viewer_role == 'admin':
        # Admin sieht immer alles, nicht eingeloggt kann nie Kollaborateur sein.
        is_collaborator = viewer_role == 'admin'
        return [redact_contact_fields(item, is_authenticated=is_authenticated, is_collaborator=is_collaborator) for item in items]

    keys = collaborator_keys(viewer_id, viewer_role)
    kind = 'owner' if is_owner_target else 'user'
    return [redact_contact_fields(item, is_authenticated=is_authenticated,
                                  is_collaborator=(kind, item.get(id_key)) in keys)
            for item in items]

def redact_nested_owners(equipment_list, *, viewer_id, viewer_role):
    """Wie redact_contact_fields_bulk, aber fuer Listen, die den Owner VERSCHACHTELT
    mitliefern (GET /equipment, GET /equipment/<id> serialisieren equipment['owner']
    als volles Objekt).

    2026-09-21: equipment['owner'] enthielt email/phone/address ungeschuetzt fuer
    JEDEN Aufrufer, auch ohne Login -- die /equipment-Route ist die meistgesehene
    Seite der App (Startseite, Haupt-Browse-Seite), also die am staerksten
    exponierte Variante dieser Lueckenklasse. redact_contact_fields_bulk() selbst
    kann das nicht direkt, weil es eine flache Liste erwartet -- hier Owner-Objekte
    herausziehen, redigieren, zurueck einsetzen.
    """
    if not equipment_list:
        return equipment_list
    owners = [eq['owner'] for eq in equipment_list if eq.get('owner')]
    if not owners:
        return equipment_list
    redacted_owners = redact_contact_fields_bulk(
        owners, id_key='id', is_owner_target=True, viewer_id=viewer_id, viewer_role=viewer_role
    )
    redacted_owners = attach_linked_account_ids(redacted_owners, source_is_owner=True)
    redacted_by_id = {o['id']: o for o in redacted_owners if o.get('id') is not None}
    for eq in equipment_list:
        owner = eq.get('owner')
        if owner and owner.get('id') in redacted_by_id:
            eq['owner'] = redacted_by_id[owner['id']]
    return equipment_list

def linked_account_ids(ids, *, source_is_owner):
    """{id: verknuepfte Nummer des anderen Kontos oder None} fuer die angefragten Nummern -- 2 Abfragen fuer beliebig viele Personen."""
    ids = [i for i in set(ids) if i is not None]
    if not ids:
        return {}
    SourceModel = EquipmentOwner if source_is_owner else User
    TargetModel = User if source_is_owner else EquipmentOwner
    source_hashes = {row.email_hash: row.id for row in SourceModel.query.filter(SourceModel.id.in_(ids)).all() if row.email_hash}
    linked = {}
    if source_hashes:
        for match in TargetModel.query.filter(TargetModel.email_hash.in_(source_hashes.keys())).all():
            if match.email_hash in source_hashes:
                linked[source_hashes[match.email_hash]] = match.id
    return {i: linked.get(i) for i in ids}


def attach_linked_account_ids(items, *, source_is_owner, cache=None):
    """Verknuepft Shadow-Owner-Paare (User + EquipmentOwner mit derselben E-Mail,
    siehe UserBecomeOwner/become_owner) serverseitig miteinander -- setzt
    'linked_owner_id' bzw. 'linked_user_id' auf jedem Eintrag. 2026-09-28: bisher
    tauchte dieselbe Person auf /people, bei Equipment-Anzeigen und in Projekt-Crews
    als ZWEI getrennte, unverbundene Eintraege auf ("Alex M." zweimal) -- niemand
    konnte erkennen, dass es dieselbe Person ist. Das Frontend nutzt diese ID jetzt,
    um ueberall nur EINEN oeffentlichen Auftritt zu zeigen (z.B. PeopleList.jsx zeigt
    den Owner-Eintrag nicht mehr separat an, Equipment-Besitzer-Links zeigen direkt
    auf das User-Profil). Gibt bewusst nur die ID zurueck, nie E-Mail/Hash selbst.
    """
    if not items:
        return items
    ids = [item.get('id') for item in items if item.get('id') is not None]
    if not ids:
        return items
    target_field = 'linked_user_id' if source_is_owner else 'linked_owner_id'
    if cache is None:
        linked_by_source_id = linked_account_ids(ids, source_is_owner=source_is_owner)
    else:
        # Seiten-Zwischenspeicher (F141, 30.10.2026): bekannte Nummern aus dem Speicher, nur Fehlende werden gefragt
        missing = [i for i in ids if (source_is_owner, i) not in cache]
        if missing:
            cache.update({(source_is_owner, i): v for i, v in linked_account_ids(missing, source_is_owner=source_is_owner).items()})
        linked_by_source_id = {i: cache.get((source_is_owner, i)) for i in ids}
    for item in items:
        linked_id = linked_by_source_id.get(item.get('id'))
        if linked_id is not None:
            item[target_field] = linked_id
    return items

# --- Zentrale Personen-Schutzschicht fuer ALLE JSON-Antworten (2026-09-30) -----------
# Gefunden bei einem systematischen Test aller GET-Endpoints OHNE Login: to_dict() folgt
# Relationships beliebig tief (User -> cart -> cart_item -> equipment -> owner -> ...), und
# die bisherige Redaktion (redact_contact_fields & Co.) griff immer nur auf der OBERSTEN
# Ebene einzelner Endpoints. Ergebnis: ueber Verschachtelungen kamen E-Mail/Telefon/
# Adresse/Geburtsdatum ANDERER Personen ungefiltert heraus -- GET /user/<id> lieferte
# anonym sogar Inhalte privater Nachrichten (user_inboxes -> thread -> messages). Statt
# jeden der ~30 betroffenen Endpoints einzeln zu flicken (und beim naechsten neuen
# Endpoint wieder zu vergessen, siehe "wiederkehrende Bug-Muster" in CREWKIT_CORE.md),
# prueft dieser after_request-Hook JEDE JSON-Antwort und behandelt jedes darin
# enthaltene Personen-Objekt, das NICHT der/die Betrachter:in selbst ist:
#   - private Felder entfernen (Geburtsdatum, E-Mail-Hash, Sperrgruende, ...)
#   - private Verknuepfungen entfernen (Warenkorb, Nachrichten, Vereinbarungen, ...)
#   - Kontaktfelder nach deren eigener Sichtbarkeits-Einstellung schwaerzen
#   - unveroeffentlichte Anzeigen aus der Anzeigen-Liste eines Anbieters entfernen
# Admins sehen weiterhin alles (Admin-Panel), die eigene Person bleibt vollstaendig.
PERSON_PRIVATE_FIELDS = (
    '_password_hash', 'email_hash', 'date_of_birth', 'stripe_id', 'is_super_admin',
    'account_locked_reason', 'account_locked_at', 'activity_restricted_reason',
    'activity_restricted_at', 'deletion_requested_at', 'anonymized_at', 'email_verified_at',
    # Sperren sind Moderations-Daten: nur Admin und die Person selbst (F131, bis 29.10. fuer Gaeste lesbar)
    'is_account_locked', 'account_locked_until', 'is_activity_restricted', 'activity_restricted_until',
    'notify_new_request_email', 'profile_view_count', 'accepted_terms_at',
    'accepted_disclaimer_at', 'last_profile_reminder_at', 'is_over_18_confirmed',
    'usage_purposes', 'sessions_valid_after', 'awards_opt_out', 'guest_preview_opt_in', 'guest_preview_at', 'deletion_warned_at',
)

# Hinweis "laenger nicht angemeldet": core/activity.py (Schwelle, Stufen, Person statt Konto-Zeile); Oberflaeche components/InactiveNotice.jsx


PERSON_PRIVATE_RELATIONS = (
    'cart', 'orders', 'payment_record', 'user_inboxes', 'owner_inboxes', 'agreements',
    'user_favorite', 'owner_favorite', 'feedback_submissions',
)

_PERSON_MARKER_FIELDS = ('email', 'phone', 'date_of_birth', 'email_hash', 'email_visibility', '_password_hash')

# Antworten, die zwar ohne gueltiges Login-Cookie ankommen, aber per Definition die
# anfragende Person selbst beschreiben (Login setzt das Cookie erst in DIESER Antwort).
_PERSON_SANITIZE_EXEMPT_PATHS = ('/login',)

def _person_kind(d):
    """'user' / 'owner' / None (nicht eindeutig) -- anhand von Spalten, die es nur auf
    einem der beiden Modelle gibt (ids ueberschneiden sich zwischen den Tabellen!)."""
    if 'is_admin' in d or 'usage_purposes' in d or 'is_super_admin' in d:
        return 'user'
    if 'website' in d or 'instagram' in d or 'stripe_id' in d:
        return 'owner'
    return None

def _collect_person_dicts(node, found, listings=None):
    if isinstance(node, dict):
        if 'firstName' in node and any(k in node for k in _PERSON_MARKER_FIELDS):
            found.append(node)
        elif listings is not None and 'listing_type' in node and ('address' in node or 'owner_id' in node):
            listings.append(node)
        for value in node.values():
            _collect_person_dicts(value, found, listings)
    elif isinstance(node, list):
        for value in node:
            _collect_person_dicts(value, found, listings)

def _viewer_self_keys(viewer_id, viewer_role):
    """Alle (kind, id)-Paare, die als 'die Person selbst' gelten -- inkl. verknuepftem
    Shadow-Account (gleiche E-Mail, siehe UserBecomeOwner)."""
    if not viewer_id:
        return set()
    if viewer_role == 'owner':
        keys = {('owner', viewer_id)}
        owner = EquipmentOwner.query.get(viewer_id)
        linked = User.query.filter_by(email_hash=owner.email_hash).first() if owner and owner.email_hash else None
        if linked:
            keys.add(('user', linked.id))
        return keys
    keys = {('user', viewer_id)}
    user = User.query.get(viewer_id)
    shadow = EquipmentOwner.query.filter_by(email_hash=user.email_hash).first() if user and user.email_hash else None
    if shadow:
        keys.add(('owner', shadow.id))
    return keys

def _hide_private_listing_addresses(listings, viewer_id, viewer_role):
    """Strasse/Zusatz aus Anzeigen entfernen, die dieser Person (noch) nicht zustehen. True, wenn etwas geaendert wurde."""
    import json as _json
    from config import db
    from core.collaborators import person_keys
    from core.orgs import managed_owner_ids
    from core.place_details import is_place_type, owner_public_map
    from models import CartItem, RentalAgreement
    todo = [l for l in listings if l.get('address') and not l.get('is_community_owned') and l.get('id') is not None]
    if not todo:
        return False
    keys = person_keys(viewer_role, viewer_id)
    my_owner_ids = {i for t, i in keys if t == 'owner'} | set(managed_owner_ids({'role': viewer_role, 'id': viewer_id}))
    my_user_ids = [i for t, i in keys if t == 'user']
    owner_public = owner_public_map([l.get('owner_id') for l in todo])
    ids = {l['id'] for l in todo}
    accepted = set()
    if my_user_ids:
        accepted = {eid for (eid,) in db.session.query(CartItem.equipment_id).join(
            RentalAgreement, RentalAgreement.cart_item_id == CartItem.id).filter(
            CartItem.equipment_id.in_(ids), RentalAgreement.user_id.in_(my_user_ids),
            RentalAgreement.owner_decision == 'accept').all()}
    # Institution mit "genauer Pin nur fuer Mitglieder" (core/orgs.LOCATION_MODES): Mitglieder sehen die Adresse
    from core.orgs import location_mode, visible_org_ids
    from models import Organization
    org_ids = {l.get('org_id') for l in todo if l.get('org_id')}
    member_orgs = set()
    if org_ids:
        mine = visible_org_ids({'role': viewer_role, 'id': viewer_id})
        member_orgs = {o.id for o in Organization.query.filter(Organization.id.in_(org_ids & mine)).all()
                       if location_mode(o) == 'members'} if mine else set()
    changed = False
    for listing in todo:
        if listing.get('owner_id') in my_owner_ids or listing['id'] in accepted or listing.get('org_id') in member_orgs:
            continue
        details = listing.get('place_details')
        if isinstance(details, str):
            try:
                details = _json.loads(details)
            except ValueError:
                details = {}
        public = (bool((details or {}).get('address_public')) if is_place_type(listing.get('listing_type'))
                  else owner_public.get(listing.get('owner_id'), False))
        if public:
            continue
        listing['address'] = None
        listing['address_line_2'] = None
        listing['address_hidden'] = True
        changed = True
    return changed


def _hide_private_listing_serials(listings, viewer_id, viewer_role):
    """Seriennummer (Paket 3, 2026-11-07) nur fuer die Verwaltung der Anzeige und fuer Mieter:innen mit ZUGESAGTER Ausleihe
    (wie die genaue Adresse); sonst None. True, wenn etwas geaendert wurde."""
    from config import db
    from core.collaborators import person_keys
    from core.orgs import managed_owner_ids
    from models import CartItem, RentalAgreement
    todo = [l for l in listings if l.get('serial_number') and l.get('id') is not None]
    if not todo:
        return False
    keys = person_keys(viewer_role, viewer_id)
    my_owner_ids = {i for t, i in keys if t == 'owner'} | set(managed_owner_ids({'role': viewer_role, 'id': viewer_id}))
    my_user_ids = [i for t, i in keys if t == 'user']
    accepted = set()
    if my_user_ids:
        accepted = {eid for (eid,) in db.session.query(CartItem.equipment_id).join(
            RentalAgreement, RentalAgreement.cart_item_id == CartItem.id).filter(
            CartItem.equipment_id.in_({l['id'] for l in todo}), RentalAgreement.user_id.in_(my_user_ids),
            RentalAgreement.owner_decision == 'accept').all()}
    changed = False
    for listing in todo:
        if listing.get('owner_id') in my_owner_ids or listing['id'] in accepted:
            continue
        listing['serial_number'] = None
        changed = True
    return changed


def _sanitize_reviews(payload, self_keys):
    """Bewertungen ueberall gleich behandeln (2026-10-21, GESAMTPRUEFUNG F37). Vorher galt Doppelblind + "Kritik privat"
    nur im Profil (core/ratings.redact_reviews); verschachtelt (Person.review, Ausleihe.review, Projekt-Crew, Chat-Partner)
    kamen auch verdeckte 1-Stern-Texte an -- und ueber review.agreements die ganze fremde Ausleihe (Lieferadresse,
    Kommentare, Schaden, Zustandsbericht). Jetzt: nie verschachtelte Ausleihen in einer Bewertung; nicht freigegebene
    Bewertungen sieht nur, wer sie geschrieben hat; Kritik (<= 2 Sterne) nur die bewertete Person."""
    reviews = []

    def collect(node):
        if isinstance(node, dict):
            if 'review_stars' in node and 'reviewer_type' in node:
                reviews.append(node)
            for value in node.values():
                collect(value)
        elif isinstance(node, list):
            for value in node:
                collect(value)
    collect(payload)
    if not reviews:
        return False
    from core.ratings import get_visible_reviews
    from models import Review
    ids = {r['id'] for r in reviews if r.get('id')}
    visible = {r.id for r in get_visible_reviews(Review.query.filter(Review.id.in_(ids)).all())} if ids else set()
    drop = set()
    for r in reviews:
        for key in ('agreements', 'cart_item'):
            r.pop(key, None)
        writer = ('user', r.get('user_id')) if r.get('reviewer_type') == 'user' else ('owner', r.get('owner_id'))
        about = ('owner', r.get('owner_id')) if r.get('reviewer_type') == 'user' else ('user', r.get('user_id'))
        if writer in self_keys:
            continue
        if r.get('id') not in visible:
            drop.add(id(r))
            continue
        if (r.get('review_stars') or 0) <= 2 and about not in self_keys and r.get('review_comment'):
            r['review_comment'] = None
            r['comment_private'] = True
    if drop:
        def prune(node):
            if isinstance(node, dict):
                for value in node.values():
                    prune(value)
            elif isinstance(node, list):
                node[:] = [v for v in node if id(v) not in drop]
                for value in node:
                    prune(value)
        prune(payload)
    return True


# Nie mitliefern: Gespraeche, EquipMe-Bestellungen (siehe sanitize_persons_in_payload) und der Bestands-Verlauf einer
# Anzeige (state_history, 2026-10-28, B14): "Anna Muster has rented 1 Sony A7" mit Zeitpunkt stand fuer jede:n -- auch
# Gaeste -- in Anbieter-Profilen (/equipment_owners, /equipment_owner/<id>). Die Oberflaeche liest ihn nirgends.
LISTING_NEVER = ('threads', 'orders', 'state_history')
# Nur fuer die Person, die die Anzeige verwaltet (eigenes Dashboard: RentalMonitor, AgreementFiltering, Diagramme):
# Anfrage-Sammlungen (cart_item -> cart mit user_id und Namen wie "Anna Warenkorb", Zeitraum, Menge), wer die Anzeige
# gemerkt hat (user_favorite) und Monatszahlen (equipment_state_summary). Vorher fuer jede:n sichtbar (B14).
LISTING_MANAGER_ONLY = ('cart_item', 'user_favorite', 'equipment_state_summary')


def _strip_listing_internals(listings, viewer_id, viewer_role):
    todo = [l for l in listings if any(l.get(k) for k in LISTING_MANAGER_ONLY)]
    if not todo:
        return False
    mine = set()
    if viewer_id is not None:
        from core.collaborators import person_keys
        from core.orgs import managed_owner_ids
        mine = {i for t, i in person_keys(viewer_role, viewer_id) if t == 'owner'}
        mine |= set(managed_owner_ids({'role': viewer_role, 'id': viewer_id}))
    changed = False
    for listing in todo:
        if listing.get('owner_id') is not None and listing.get('owner_id') in mine:
            continue
        for key in LISTING_MANAGER_ONLY:
            if key in listing:
                del listing[key]
                changed = True
    return changed


def _strip_score_history(node):
    """Punkte-Verlauf (app_score.score_history) nie mitliefern (2026-10-27): interner Verlauf einer Person
    ("verliehen", "Ausleihe abgeschlossen" mit Zeitpunkt), von der Oberflaeche nirgends genutzt, ~20 KB je Anzeige."""
    changed = False
    if isinstance(node, dict):
        score = node.get('app_score')
        if isinstance(score, dict) and 'score_history' in score:
            del score['score_history']
            changed = True
        for value in node.values():
            changed = _strip_score_history(value) or changed
    elif isinstance(node, list):
        for value in node:
            changed = _strip_score_history(value) or changed
    return changed


def _system_account_names():
    """{owner_id: (firstName, lastName)} der System-Konten ohne Login (core/system_accounts.py) -- wenige Zeilen."""
    from core.system_accounts import NO_LOGIN
    from models import EquipmentOwner
    rows = (EquipmentOwner.query.with_entities(EquipmentOwner.id, EquipmentOwner.firstName, EquipmentOwner.lastName)
            .filter(EquipmentOwner._password_hash.like(NO_LOGIN + '%')).all())
    return {i: (first, last) for i, first, last in rows}


def sanitize_persons_in_payload(payload, viewer_id, viewer_role):
    """Wendet die oben beschriebenen Regeln auf alle Personen-Objekte im payload an
    (in place). Gibt True zurueck, wenn etwas geaendert wurde."""
    persons, listings = [], []
    _collect_person_dicts(payload, persons, listings)
    is_authenticated = viewer_id is not None
    changed = False

    # Anzeigen-Adresse (oft die Wohnadresse) fuer nicht eingeloggte Besucher: die
    # Oberflaeche zeigt Gaesten ohnehin nur Stadt/PLZ und keine Karte (ProductCard.jsx
    # getLocation, ProductDisplay.jsx getPrivateLocation) -- die API lieferte die volle
    # Strasse aber trotzdem mit. PLZ/Stadt bleiben (Standort-Suche/Filter).
    # Ausnahme (2026-10-07): Community-Drehorte sind oeffentliche Orte -- Adresse + Pin fuer alle.
    # Genaue Adresse einer Anzeige fuer Eingeloggte (2026-10-21, GESAMTPRUEFUNG F6): nur wenn sie oeffentlich ist, die
    # Person die Anzeige verwaltet oder eine ZUGESAGTE Ausleihe dafuer hat. Vorher kam die Strasse ueber Warenkorb und
    # Ausleihe sofort mit der Anfrage -- auch bei privaten Drehorten, deren Adresse sonst versteckt ist.
    if is_authenticated and viewer_role != 'admin' and listings:
        changed = _hide_private_listing_addresses(listings, viewer_id, viewer_role) or changed
        changed = _hide_private_listing_serials(listings, viewer_id, viewer_role) or changed

    # Gespraeche haengen nie an einer Anzeige in einer Antwort (2026-10-21): sie kamen ueber verschachtelte
    # Anzeigen mit -- Nachrichten gibt es nur ueber /thread... (core/thread_access.py).
    # Ebenso nie die Bestell-Historie (EquipMe-Modell OrderHistory, 2026-10-27, B12): "Alex hat 1x … gemietet" mit
    # Zeitraum stand fuer jede:n -- auch Gaeste -- in Anbieter-Profilen, Warenkorb und Sitzung. Seit 2026-10-28 (B14)
    # entstehen keine neuen mehr; alte loescht core/retention.scrub_legacy_rows.
    for node in listings + persons:
        for key in LISTING_NEVER:
            if key in node:
                del node[key]
                changed = True
    changed = _strip_listing_internals(listings, viewer_id, viewer_role) or changed
    changed = _strip_score_history(payload) or changed

    if not is_authenticated:
        for listing in listings:   # Seriennummer: nie fuer Gaeste (Paket 3, 2026-11-07)
            if listing.get('serial_number'):
                listing['serial_number'] = None
                changed = True
        for listing in listings:
            if listing.get('is_community_owned'):
                continue
            for field in ('address', 'address_line_2'):
                if listing.get(field):
                    listing[field] = None
                    changed = True

    # Profilfotos fuer nicht eingeloggte Besucher (2026-10-14): die Startseite zeigte sie nur per CSS unscharf --
    # das Originalbild wurde trotzdem geladen und liess sich oeffnen. Jetzt kommt fuer Gaeste gar keins mehr mit.
    if not is_authenticated:
        system_names = _system_account_names() if persons else {}
        for person in persons:
            if person.get('profileImage'):
                person['profileImage'] = None
                changed = True
            # Nachname fuer Gaeste nur als Initial (2026-10-21, GESAMTPRUEFUNG F31): die Personen-Liste zeigte das schon
            # so ("Privacy: Vorname + Initial"), die Schnittstelle lieferte aber den vollen Namen an jeden.
            # Nicht bei System-Konten ("CrewKit Community", Institutionen) und geloeschten Konten.
            # Bis 2026-10-29 erkannte die Regel echte Personen an der E-Mail -- die ist in Listen (/users, /equipment_owners)
            # aber schon vorher geschwaerzt (redact_contact_fields_bulk) -> volle Nachnamen gingen an Gaeste (GESAMTPRUEFUNG F123).
            # Jetzt: System-Konto nur, wenn Nummer UND Name zu einem System-Konto passen (Nummern von User/Owner ueberschneiden sich).
            last = person.get('lastName')
            is_system = (_person_kind(person) != 'user'
                         and system_names.get(person.get('id')) == (person.get('firstName'), last))
            if (isinstance(last, str) and len(last.strip()) > 1 and not last.endswith('.') and not is_system
                    and not person.get('anonymized_at')):
                person['lastName'] = last.strip()[0].upper() + '.'
                changed = True

    self_keys = _viewer_self_keys(viewer_id, viewer_role)
    changed = _sanitize_reviews(payload, self_keys) or changed

    if not persons:
        return changed

    # Kollaborateur-Status einmal pro Anfrage (core/collaborators.py), nicht pro Person.
    collaborators = collaborator_keys(viewer_id, viewer_role) if is_authenticated else set()
    # Anmelde-Stufe je PERSON (Nutzer- und Anbieter-Konto zusammen), nur fuer Eingeloggte und hoechstens 4 Abfragen je Antwort (core/activity.py)
    activity = {}
    if is_authenticated:
        wanted = {(_person_kind(p), p.get('id')) for p in persons if p.get('id') and ('last_login_at' in p or 'created_at' in p)} - self_keys
        activity = last_logins({k for k in wanted if k[0] in ('user', 'owner')}) if wanted else {}

    for person in persons:
        key = (_person_kind(person), person.get('id'))
        if key in self_keys:
            continue
        for field in PERSON_PRIVATE_FIELDS + PERSON_PRIVATE_RELATIONS:
            if field in person:
                del person[field]
                changed = True
        # Zeitpunkte (letzter Login, Anmeldedatum) gehen Dritte nichts an (F132, 29.10.): bis dahin kam das Datum des
        # letzten Logins an jeden Gast. Seit 6.11.: Eingeloggte bekommen eine grobe Stufe in Monaten (`inactive_months`: 4, 6, 12, 24 oder
        # None) und die Ja/Nein-Angabe `is_inactive` -- Gaeste gar nichts davon. Die Stufe zaehlt je PERSON, nicht je Konto-Zeile.
        if 'last_login_at' in person or 'created_at' in person:
            if is_authenticated:
                months = inactive_months(activity[key]) if key in activity else months_from_text(person.get('last_login_at'))
                person['inactive_months'] = months
                person['is_inactive'] = months is not None
            else:
                person.pop('inactive_months', None)
                person.pop('is_inactive', None)
            person.pop('last_login_at', None)
            person.pop('created_at', None)
            changed = True
        is_collaborator = key in collaborators
        redacted = redact_contact_fields(person, is_authenticated=is_authenticated, is_collaborator=is_collaborator)
        if redacted != person:
            person.clear()
            person.update(redacted)
            changed = True
        # Unveroeffentlichte Anzeigen gehoeren nicht auf das oeffentliche Anbieter-Profil
        # (OwnerDisplay.jsx/UserProfile.jsx zeigen owner.equipment ungefiltert an).
        if isinstance(person.get('equipment'), list):
            visible = [eq for eq in person['equipment'] if not (isinstance(eq, dict) and eq.get('is_active') is False)]
            if len(visible) != len(person['equipment']):
                person['equipment'] = visible
                changed = True
    return changed
