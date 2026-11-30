"""Institutionen (Hochschulen, Vereine ...) mit eigenem Bereich (2026-10-06). Regeln: core/orgs.py."""
import json
import re
from datetime import datetime, timedelta

from flask import make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource

from config import account_key, api, db, limiter
from core import org_domains, org_rules
from core.collaborators import canonical_key
from core.textfold import fold
from core.identity import admin_required, get_current_user_identity, get_optional_viewer
from core.notifications import create_notification
from core.orgs import (ACCENT_COLORS, ADMIN_ROLES, FREE_LIMITS, KINDS, LOCATION_MODES, MANAGER_ROLES, MEMBER_LIST_MODES, ROLES,
                       VISIBILITY, can_view, clean_links, create_owner_account, is_admin, clean_name, is_manager, limits_ok,
                       location_mode, managers_of, membership, new_token, notify_managers, org_links, role_of, slugify,
                       visibility_of)
from core.rental_flow import _person_name
from core.restrictions import log_admin_action, require_active_permission
from core.timefmt import utc_iso
from core.uploads import OWN_IMAGE_ERROR, is_own_image_url
from encryption import hmac_email
from core.mail import find_verification_token
from models import Equipment, EquipmentOwner, Organization, OrgDomain, OrgMember, RentalAgreement, User
from core.inputs import clean_text, record_id


BLOCKED = 'Du kannst dieser Institution gerade nicht beitreten. Frag bei den Admins nach.'
ONLY_FOUNDER_ADMINS = 'Admins ernennen, ändern oder entfernen kann nur die Gründerin/der Gründer.'


def _org_dict(org, identity=None, full=False):
    role = role_of(org, identity) if identity else None
    m = membership(org, identity) if identity else None
    out = {'id': org.id, 'name': org.name, 'slug': org.slug, 'kind': org.kind, 'kind_text': KINDS.get(org.kind, org.kind),
           'description': org.description, 'city': org.city, 'website': org.website, 'logo_url': org.logo_url,
           # Erscheinungsbild + Sichtbarkeit (2026-10-29)
           'tagline': org.tagline, 'cover_image': org.cover_image, 'accent_color': org.accent_color or 'cyan',
           'links': org_links(org), 'pickup_info': org.pickup_info, 'visibility': visibility_of(org),
           'join_policy': org.join_policy, 'plan': org.plan, 'my_role': role, 'my_status': m.status if m else None,
           # auch aktiv: "Austreten" (F7, 2026-10-27)
           'my_member_id': m.id if m and m.status in ('requested', 'domain_pending', 'active') else None,
           # Mitgliederzahl kann die Institution fuer Nicht-Mitglieder ausblenden (Privatsphaere, 2026-10-21)
           'members': (OrgMember.query.filter_by(org_id=org.id, status='active').count()
                       if role or org.show_member_count is not False else None),
           'items': Equipment.query.filter_by(org_id=org.id, is_active=True).count(),
           'domains': org_domains.public_list(org),
           'rules_summary': org_rules.summary(org_rules.effective(org)),
           'briefing_required': bool((org_rules.effective(org) or {}).get('briefing_required')),
           # Eigene Mitgliedschaft per Domain muss neu bestaetigt werden (Knopf auf der Seite der Institution)
           'my_reconfirm_due': bool(m and m.status == 'active' and m.domain_confirmed_at and (m.reconfirm_sent_at
                                    or m.domain_confirmed_at <= datetime.utcnow() - timedelta(days=org_domains.MEMBER_VALID_DAYS)))}
    if full and role in ADMIN_ROLES:
        out.update({'booking_approval': org.booking_approval, 'invite_path': f'/org/{org.slug}?join={org.invite_token}' if org.invite_token else None,
                    'plan_requested_at': utc_iso(org.plan_requested_at), 'limits': None if org.plan == 'pro' else FREE_LIMITS,
                    'plan_request_note': org.plan_request_note, 'plan_review_status': org.plan_review_status,
                    'plan_review_note': org.plan_review_note,
                    'owner_account_id': org.owner_account_id,
                    'privacy': {'location': location_mode(org), 'visibility': visibility_of(org), 'listed': org.listed is not False,
                                'show_member_count': org.show_member_count is not False,
                                'member_list': org.member_list if org.member_list in MEMBER_LIST_MODES else 'members',
                                # Freiwillig in Suchmaschinen (2026-10-28, core/seo_public.py)
                                'search_visible': bool(org.search_visible)},
                    'rules_mode': org.rules_mode or 'none', 'rules': org_rules.effective(org) or dict(org_rules.STANDARD),
                    'rules_standard': org_rules.STANDARD})
    elif full and role:
        out['booking_approval'] = org.booking_approval
        out['member_list'] = org.member_list if org.member_list in MEMBER_LIST_MODES else 'members'
    return out


NOT_FOUND = "Institution nicht gefunden"


def _org_or_404(slug):
    # Nur freigeschaltete Institutionen -- Bewerbungen ('pending'/'rejected') sind fuer alle Org-Endpunkte unsichtbar
    org = Organization.query.filter_by(slug=slug, status='active').first()
    return org, (None if org else make_response({"error": NOT_FOUND}, 404))


def _viewer():
    viewer_id, viewer_role = get_optional_viewer()
    return {'role': viewer_role, 'id': viewer_id} if viewer_id else None


def _visible_org_or_404(slug, token=None):
    """Wie _org_or_404, dazu die Sichtbarkeit (core/orgs.py can_view): versteckt = gleiche Antwort wie 'gibt es nicht'."""
    org, error = _org_or_404(slug)
    if error:
        return None, None, error
    identity = _viewer()
    if not can_view(org, identity, token):
        return None, None, make_response({"error": NOT_FOUND}, 404)
    return org, identity, None


class Organizations(Resource):
    def get(self):
        """Oeffentliche Liste (Name, Art, Ort) -- zum Finden und Beitreten. Ohne Institutionen, die nicht gelistet sein
        wollen (Privatsphaere, 2026-10-21): die findet man nur ueber Einladungs-Link oder die eigene E-Mail-Domain."""
        orgs = (Organization.query.filter_by(status='active').filter(Organization.listed.isnot(False))
                .order_by(Organization.name).limit(200).all())
        # Sichtbarkeit (2026-10-29): 'members' nur fuer Angemeldete, 'hidden' nie in der Liste
        logged_in = _viewer() is not None
        orgs = [o for o in orgs if visibility_of(o) == 'public' or (logged_in and visibility_of(o) == 'members')]
        return make_response([_org_dict(o) for o in orgs], 200)

    @jwt_required()
    @require_active_permission()
    @limiter.limit("10 per day", key_func=account_key)   # zaehlt auch Tippfehler-Versuche
    def post(self):
        """Bewerbung als Institution (2026-10-19). Wird erst nach Pruefung durch CrewKit-Admins eingerichtet
        (AdminOrgApplicationById) -- vorher kein Bereich, kein Anbieter-Konto, nirgends sichtbar."""
        identity = get_current_user_identity()
        if identity.get('role') not in ('user', 'owner'):
            return make_response({"error": "Bitte mit deinem Konto bewerben"}, 400)
        me = canonical_key(identity.get('role'), identity.get('id'))
        from core.booking_lock import take_write_lock
        take_write_lock()   # Doppelklick auf "Bewerbung absenden": sonst zwei offene Bewerbungen (oder IntegrityError beim gleichen Kurznamen), race_check 6.11.2026
        if Organization.query.filter_by(created_by_type=me[0], created_by_id=me[1], status='pending').first():
            return make_response({"error": "Du hast schon eine offene Bewerbung. Wir melden uns."}, 409)
        app_data, error = _validate_application(request.get_json() or {})
        if error:
            return make_response({"error": error}, 400)
        name = app_data.pop('name')
        base = slugify(name)
        slug, n = base, 2
        while Organization.query.filter_by(slug=slug).first():
            slug, n = f'{base}-{n}', n + 1
        org = Organization(name=name, slug=slug, kind=app_data['kind'], city=app_data['city'],
                           description=app_data['description'], website=app_data.get('website'),
                           status='pending', application=json.dumps(app_data, ensure_ascii=False),
                           created_by_type=me[0], created_by_id=me[1], rules_mode='standard')
        db.session.add(org)
        db.session.flush()
        from core.cases import announce   # Glocke fuehrt direkt zur Bewerbung (vorher nur /admin)
        announce('org_application', org.id, '🏫 Neue Bewerbung als Institution',
                 f'{name} ({KINDS.get(org.kind)}, {org.city}) möchte auf CrewKit einen eigenen Bereich.')
        db.session.commit()
        return make_response(_application_dict(org, me), 201)


STATES = ('Baden-Württemberg', 'Bayern', 'Berlin', 'Brandenburg', 'Bremen', 'Hamburg', 'Hessen', 'Mecklenburg-Vorpommern',
          'Niedersachsen', 'Nordrhein-Westfalen', 'Rheinland-Pfalz', 'Saarland', 'Sachsen', 'Sachsen-Anhalt',
          'Schleswig-Holstein', 'Thüringen')
LENDING = {'internal': 'nur an eigene Mitglieder', 'public': 'auch öffentlich an alle', 'both': 'beides'}
_EMAIL = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


def _clean_website(value):
    """-> (adresse oder None, fehler). Ohne https:// wird es ergaenzt (Bewerbung und Einstellungen)."""
    website = str(value or '').strip()[:200]
    if website and not re.match(r'^https?://[^\s/]+\.[^\s]+$', website):
        website = f'https://{website}' if re.match(r'^[^\s/]+\.[^\s]+$', website) else ''
        if not website:
            return None, 'Website: bitte eine Adresse wie „https://uni-beispiel.de“'
    return website or None, None


def _text(data, key, lo, hi, label):
    value = ' '.join(str(data.get(key) or '').split())
    if not lo <= len(value) <= hi:
        return None, f'{label}: {lo} bis {hi} Zeichen'
    return value, None


def _validate_application(data):
    """(daten, fehler) -- alle Angaben, die Admins fuer die Pruefung brauchen. Pflicht ist nur, was dafuer noetig ist."""
    out = {}
    for key, lo, hi, label in (('name', 3, 80, 'Name'), ('city', 2, 80, 'Ort'), ('street', 3, 120, 'Straße und Hausnummer'),
                               ('contact_role', 2, 80, 'Deine Funktion'), ('description', 30, 1500, 'Beschreibung')):
        value, error = _text(data, key, lo, hi, label)
        if error:
            return None, error
        out[key] = value
    out['name'] = clean_name(out['name'])
    if not isinstance(data.get('kind'), str) or data.get('kind') not in KINDS:   # Liste/Objekt: nicht hashbar -> TypeError (500), Feld-Sonde 6.11.2026
        return None, 'Bitte die Art der Institution wählen'
    out['kind'] = data['kind']
    if data.get('state') not in STATES:
        return None, 'Bitte das Bundesland wählen'
    out['state'] = data['state']
    postal = str(data.get('postal_code') or '').strip()
    if not re.fullmatch(r'\d{5}', postal, re.ASCII):
        return None, 'PLZ: 5 Ziffern'
    out['postal_code'] = postal
    email = str(data.get('contact_email') or '').strip().lower()
    if not _EMAIL.match(email) or len(email) > 254:
        return None, 'Bitte eine gültige dienstliche E-Mail-Adresse angeben'
    out['contact_email'] = email
    website, error = _clean_website(data.get('website'))
    if error:
        return None, error
    out['website'] = website
    domain_raw = str(data.get('email_domain') or '').strip()
    if domain_raw:
        domain, error = org_domains.normalize(domain_raw)
        if error:
            return None, f'E-Mail-Domain: {error}'
        out['email_domain'] = domain
    for key, hi, label in (('expected_members', 100000, 'Mitglieder'), ('expected_items', 100000, 'Geräte')):
        try:
            if isinstance(data.get(key), bool):
                raise TypeError   # true zaehlte als 1 (Feld-Sonde 22.11., Geschwister)
            number = int(data.get(key))
        except (TypeError, ValueError):
            return None, f'Bitte ungefähre Zahl angeben: {label}'
        if not 0 <= number <= hi:
            return None, f'{label}: 0 bis {hi}'
        out[key] = number
    if not isinstance(data.get('lending'), str) or data.get('lending') not in LENDING:
        return None, 'Bitte wählen, an wen ihr verleihen wollt'
    out['lending'] = data['lending']
    if data.get('confirm') is not True:
        return None, 'Bitte bestätige, dass du für die Institution handeln darfst'
    return out, None


def _application_dict(org, viewer_key=None, admin=False):
    data = json.loads(org.application or '{}')
    out = {'id': org.id, 'name': org.name, 'kind': org.kind, 'kind_text': KINDS.get(org.kind, org.kind), 'city': org.city,
           'status': org.status, 'slug': org.slug if org.status == 'active' else None,
           'created_at': utc_iso(org.created_at), 'reviewed_at': utc_iso(org.reviewed_at), 'review_note': org.review_note}
    if admin:
        out.update({'application': data, 'lending_text': LENDING.get(data.get('lending')),
                    'applicant': {'type': org.created_by_type, 'id': org.created_by_id,
                                  'name': _person_name(org.created_by_type, org.created_by_id)}})
    return out


class MyOrganizations(Resource):
    @jwt_required()
    def get(self):
        identity = get_current_user_identity()
        if identity.get('role') not in ('user', 'owner'):
            return make_response([], 200)
        me = canonical_key(identity.get('role'), identity.get('id'))
        rows = [r for r in OrgMember.query.filter_by(person_type=me[0], person_id=me[1]).all() if r.status != 'blocked']
        orgs = Organization.query.filter(Organization.id.in_([r.org_id for r in rows]), Organization.status == 'active').all() if rows else []
        return make_response([_org_dict(o, identity) for o in orgs], 200)


class OrganizationBySlug(Resource):
    def get(self, slug):
        org, identity, error = _visible_org_or_404(slug, request.args.get('join'))
        if error:
            return error
        return make_response(_org_dict(org, identity, full=True), 200)

    @jwt_required()
    def patch(self, slug):
        org, error = _org_or_404(slug)
        if error:
            return error
        identity = get_current_user_identity()
        if not is_admin(org, identity):
            return make_response({"error": "Nur Admins der Institution"}, 403)
        data = request.get_json() or {}
        # Logo nur aus eigenem Upload (core/uploads.py, 2026-10-16) -- wird noch nirgends angezeigt, aber
        # sobald es angezeigt wird, waere eine fremde Adresse ein Tracking-Pixel.
        for key in ('logo_url', 'cover_image'):
            value = data.get(key)
            # Zahl/Liste/Objekt statt Adresse: ungueltig (400) -- vorher `.strip()` auf Nicht-Text = AttributeError (500), F229
            if key in data and value != getattr(org, key) and not is_own_image_url(value.strip() if isinstance(value, str) else value):
                return make_response({"error": OWN_IMAGE_ERROR}, 400)
        if 'website' in data:
            data['website'], website_error = _clean_website(data['website'])
            if website_error:
                return make_response({"error": website_error}, 400)
        for key, limit in (('description', 2000), ('city', 80), ('website', 200), ('logo_url', 300), ('cover_image', 300),
                           ('tagline', 120), ('pickup_info', 300)):
            if key in data:
                value = str(data.get(key) or '')
                # Beschreibung behaelt Absaetze, alle anderen Felder sind einzeilig
                value = value.strip() if key == 'description' else ' '.join(value.split())
                setattr(org, key, value[:limit] or None)
        if 'links' in data:
            links, links_error = clean_links(data['links'])
            if links_error:
                return make_response({"error": links_error}, 400)
            org.links_json = json.dumps(links, ensure_ascii=False) if links else None
        if 'accent_color' in data:
            if data['accent_color'] not in ACCENT_COLORS:
                return make_response({"error": "Farbe: cyan, amber oder magenta"}, 400)
            org.accent_color = data['accent_color']
        if 'visibility' in data:
            if data['visibility'] not in VISIBILITY:
                return make_response({"error": "Sichtbarkeit: public, members oder hidden"}, 400)
            org.visibility = data['visibility']
        if data.get('name'):
            name = clean_name(data['name'])
            if not 3 <= len(name) <= 80:
                return make_response({"error": "Name: 3 bis 80 Zeichen"}, 400)
            org.name = name
        if isinstance(data.get('kind'), str) and data.get('kind') in KINDS:
            org.kind = data['kind']
        if data.get('join_policy') in ('invite', 'request'):
            org.join_policy = data['join_policy']
        if data.get('booking_approval') in ('manager', 'auto'):
            org.booking_approval = data['booking_approval']
        if data.get('new_invite_link'):
            org.invite_token = new_token()
        if data.get('rules_mode') in org_rules.MODES:
            if data['rules_mode'] == 'custom':
                rules, rules_error = org_rules.validate(data.get('rules') or org_rules.effective(org) or org_rules.STANDARD)
                if rules_error:
                    return make_response({"error": rules_error}, 400)
                org.rules_json = json.dumps(rules, ensure_ascii=False)
            org.rules_mode = data['rules_mode']
        # Privatsphaere (2026-10-21). 'location_public' (alter Schalter) bleibt als Kurzform: an = fuer alle, aus = Bereich.
        mode = data.get('location_visibility')
        if mode is None and 'location_public' in data:
            mode = 'public' if data['location_public'] else 'area'
        if mode is not None:
            if mode not in LOCATION_MODES:
                return make_response({"error": "Standort: area, members oder public"}, 400)
            org.location_visibility = mode
            owner = EquipmentOwner.query.get(org.owner_account_id) if org.owner_account_id else None
            if owner:
                owner.location_public = mode == 'public'   # gleiche Angabe am Anbieter-Konto (Profil, alte Abfragen)
        for key in ('listed', 'show_member_count', 'search_visible'):
            if key in data:
                setattr(org, key, bool(data[key]))
        if visibility_of(org) != 'public':
            org.search_visible = False   # Suchmaschinen nur, wenn auch Gaeste die Institution sehen duerfen
        if data.get('member_list') in MEMBER_LIST_MODES:
            org.member_list = data['member_list']
        db.session.commit()
        return make_response(_org_dict(org, identity, full=True), 200)


class OrganizationJoin(Resource):
    @jwt_required()
    @require_active_permission()
    def post(self, slug):
        """Mit Einladungs-Link (token) sofort Mitglied, sonst Beitritts-Anfrage (wenn erlaubt)."""
        org, error = _org_or_404(slug)
        if error:
            return error
        identity = get_current_user_identity()
        if identity.get('role') not in ('user', 'owner'):
            return make_response({"error": "Bitte mit deinem Konto beitreten"}, 400)
        me = canonical_key(identity.get('role'), identity.get('id'))
        existing = membership(org, identity)
        if existing and existing.status == 'blocked':
            return make_response({"error": BLOCKED}, 403)
        if existing and existing.status == 'active':
            return make_response({"error": "Du bist schon Mitglied"}, 409)
        token = (request.get_json() or {}).get('token')
        via_link = bool(token and org.invite_token and token == org.invite_token)
        if not can_view(org, identity, token):
            return make_response({"error": NOT_FOUND}, 404)
        if not via_link and org.join_policy != 'request':
            return make_response({"error": "Beitritt nur mit Einladungs-Link"}, 403)
        ok, limit_error = limits_ok(org, 'members')
        if not ok:
            return make_response({"error": limit_error}, 403)
        status = 'active' if via_link else 'requested'
        if existing:
            existing.status = status
        else:
            db.session.add(OrgMember(org_id=org.id, person_type=me[0], person_id=me[1], role='member', status=status))
        if status == 'requested':
            from core.orgs import managers_of
            for m in managers_of(org):
                if m.role in ADMIN_ROLES:
                    create_notification(m.person_id, m.person_type, '🏫 Beitritts-Anfrage', f'{_person_name(*me)} möchte {org.name} beitreten.',
                                        action_url=f'/org/{org.slug}', action_label='Ansehen')
        db.session.commit()
        return make_response({'status': status}, 201)


class OrganizationMembers(Resource):
    @jwt_required()
    def get(self, slug):
        org, error = _org_or_404(slug)
        if error:
            return error
        identity = get_current_user_identity()
        if not role_of(org, identity):
            return make_response({"error": "Nur für Mitglieder"}, 403)
        admin_view = is_admin(org, identity)
        rows = OrgMember.query.filter_by(org_id=org.id).all()
        manager_view = is_manager(org, identity)
        # "Mitgliederliste nur fuer Admins und Manager:innen" (Privatsphaere, 2026-10-21, z. B. Schulen mit
        # Minderjaehrigen): andere Mitglieder sehen nur die Ansprechpersonen und sich selbst.
        if org.member_list == 'staff' and not manager_view:
            me = membership(org, identity)
            rows = [m for m in rows if m.role in MANAGER_ROLES or (me and m.id == me.id)]
        out = [{'id': m.id, 'person': {'type': m.person_type, 'id': m.person_id, 'name': _person_name(m.person_type, m.person_id)},
                'role': m.role, 'status': m.status, 'since': utc_iso(m.created_at),
                # Nur die Domain, nie die volle Adresse (2026-10-07)
                'via_domain': (m.domain_email or '').split('@')[-1] if (admin_view and m.domain_email and m.domain_confirmed_at) else None,
                'briefed_at': utc_iso(m.briefed_at) if manager_view else None}
               for m in rows if m.status == 'active' or admin_view]
        return make_response(out, 200)


class OrganizationMemberById(Resource):
    @jwt_required()
    def patch(self, slug, mid):
        """Admin: Anfrage annehmen/ablehnen, Rolle aendern, entfernen. Mitglied: selbst austreten."""
        org, error = _org_or_404(slug)
        if error:
            return error
        identity = get_current_user_identity()
        m = OrgMember.query.filter_by(id=mid, org_id=org.id).first()
        if not m:
            return make_response({"error": "Mitglied nicht gefunden"}, 404)
        data = request.get_json() or {}
        action = data.get('action')
        me = canonical_key(identity.get('role'), identity.get('id')) if identity.get('role') in ('user', 'owner') else None
        if action == 'leave' and me == (m.person_type, m.person_id):
            if m.role == 'owner':
                return make_response({"error": "Gib die Gründer-Rolle zuerst an jemand anderen weiter"}, 409)
            if m.status == 'blocked':
                return make_response({"error": BLOCKED}, 403)
            org_domains.invalidate_tokens(f'org_join_{org.id}', (m.person_type, m.person_id))
            db.session.delete(m)
            db.session.commit()
            return make_response({'left': True}, 200)
        if action in ('brief', 'unbrief'):
            # Pflicht-Einweisung (core/org_rules.py): Manager:innen tragen sie ein
            if not is_manager(org, identity):
                return make_response({"error": "Nur Manager:innen der Institution"}, 403)
            m.briefed_at = datetime.utcnow() if action == 'brief' else None
            db.session.commit()
            return make_response({'ok': True}, 200)
        if not is_admin(org, identity):
            return make_response({"error": "Nur Admins der Institution"}, 403)
        if action == 'approve':
            if m.status != 'requested':
                return make_response({"error": "Nur offene Beitritts-Anfragen lassen sich annehmen"}, 409)
            ok, limit_error = limits_ok(org, 'members')
            if not ok:
                return make_response({"error": limit_error}, 403)
            m.status = 'active'
            create_notification(m.person_id, m.person_type, f'🏫 Willkommen bei {org.name}', 'Deine Beitritts-Anfrage wurde angenommen.',
                                action_url=f'/org/{org.slug}', action_label='Ansehen')
        elif action == 'reject':
            org_domains.invalidate_tokens(f'org_join_{org.id}', (m.person_type, m.person_id))
            db.session.delete(m)
        elif action == 'role':
            if m.status != 'active':
                return make_response({"error": "Rollen gibt es nur für aktive Mitglieder"}, 409)
            role = data.get('role')
            if role not in ROLES:
                return make_response({"error": "Unbekannte Rolle"}, 400)
            # Admins ernennen, aendern oder entfernen nur Gruender:innen (2026-10-27): vorher konnte jede:r Admin die
            # anderen Admins herabstufen oder sperren und sich so die Institution allein sichern.
            if (role == 'admin' or m.role == 'admin') and role_of(org, identity) != 'owner':
                return make_response({"error": ONLY_FOUNDER_ADMINS}, 403)
            if (role == 'owner' or m.role == 'owner') and role_of(org, identity) != 'owner':
                return make_response({"error": "Nur die Gründerin/der Gründer kann die Gründer-Rolle weitergeben"}, 403)
            if role == 'owner':
                current = OrgMember.query.filter_by(org_id=org.id, role='owner').first()
                if current:
                    current.role = 'admin'
            m.role = role
        elif action in ('remove', 'block'):
            # 'block' auch fuer offene Anfragen: "Ablehnen" sperrt bewusst nicht (wer die Domain nachweist, darf
            # beitreten) -- wer wirklich draussen bleiben soll, wird gesperrt
            if m.role == 'owner':
                return make_response({"error": "Die Gründerin/der Gründer kann nicht entfernt werden"}, 409)
            if m.role == 'admin' and role_of(org, identity) != 'owner':
                return make_response({"error": ONLY_FOUNDER_ADMINS}, 403)
            # Gesperrt statt geloescht (Befund 2026-10-07): sonst kam die Person per Domain-Beitritt sofort zurueck
            org_domains.invalidate_tokens(f'org_join_{org.id}', (m.person_type, m.person_id))
            m.status, m.role, m.briefed_at = 'blocked', 'member', None
            m.domain_email = m.domain_email_pending = None
            m.domain_confirmed_at = m.reconfirm_sent_at = None
        elif action == 'unblock':
            if m.status != 'blocked':
                return make_response({"error": "Nicht gesperrt"}, 409)
            db.session.delete(m)
        else:
            return make_response({"error": "Unbekannte Aktion"}, 400)
        db.session.commit()
        return make_response({'ok': True}, 200)


class OrganizationDissolve(Resource):
    @jwt_required()
    def post(self, slug):
        """Gruender:in loest die Institution auf (2026-10-27, Wunsch des Gruenders). Unwiderruflich, deshalb: Name eintippen,
        keine offenen/laufenden Ausleihen. Anzeigen ueber remove_listing (Historie -> Archiv), Mitglieder bekommen eine
        Glocke und werden entfernt, Domains geloescht. Die Zeile bleibt mit Status 'dissolved' (nicht loeschen: SQLite
        vergibt die Nummer neu, alte Ausleihen/Faelle zeigen auf sie -- F59)."""
        org, error = _org_or_404(slug)
        if error:
            return error
        identity = get_current_user_identity()
        me = membership(org, identity)   # bewusst nicht role_of: Plattform-Admins loesen nicht im Namen anderer auf (Sperren s. Admin)
        if not me or me.status != 'active' or me.role != 'owner':
            return make_response({"error": "Nur die Gründerin/der Gründer kann die Institution auflösen"}, 403)
        data = request.get_json(silent=True) or {}
        if ' '.join(str(data.get('confirm') or '').split()).casefold() != org.name.casefold():
            return make_response({"error": f"Bitte zur Bestätigung den Namen „{org.name}“ genau eintippen"}, 400)
        from core.account_deletion import CLOSED_AGREEMENT_STATUSES
        from core.listing_removal import remove_listing
        open_n = (RentalAgreement.query.filter(RentalAgreement.owner_id == org.owner_account_id,
                                               RentalAgreement.agreement_status.notin_(CLOSED_AGREEMENT_STATUSES)).count()
                  if org.owner_account_id else 0)
        if open_n:
            return make_response({"error": f"Noch {open_n} offene oder laufende Ausleihe(n). Bitte erst abschließen, ablehnen oder "
                                           "zurückgeben lassen (Reiter „Buchungen“)."}, 409)
        removed = {'archived': 0, 'deleted': 0}
        for e in Equipment.query.filter_by(org_id=org.id).all():
            removed[remove_listing(e)] += 1
        founder = _person_name(me.person_type, me.person_id)
        for m in OrgMember.query.filter_by(org_id=org.id).all():
            if m.status == 'active' and m.id != me.id:
                create_notification(m.person_id, m.person_type, '🏫 Institution aufgelöst',
                                    f'{founder} hat {org.name} auf CrewKit aufgelöst. Deine Mitgliedschaft ist beendet.')
            org_domains.invalidate_tokens(f'org_join_{org.id}', (m.person_type, m.person_id))
            db.session.delete(m)
        OrgDomain.query.filter_by(org_id=org.id).delete(synchronize_session=False)
        org.status, org.dissolved_at = 'dissolved', datetime.utcnow()
        org.invite_token, org.listed, org.application = None, False, None   # Bewerbung enthaelt Kontakt-E-Mail
        db.session.commit()
        return make_response({'dissolved': True, **removed}, 200)


class OrganizationEquipment(Resource):
    def get(self, slug):
        """Oeffentliche Anzeigen fuer alle (auch Gaeste, 2026-10-27 -- vorher Login noetig, Gaeste sahen "Interne Anzeigen sehen
        nur Mitglieder" und gar nichts), interne nur fuer Mitglieder."""
        org, identity, error = _visible_org_or_404(slug, request.args.get('join'))
        if error:
            return error
        member = role_of(org, identity) is not None
        q = Equipment.query.filter_by(org_id=org.id, is_active=True)
        if not member:
            q = q.filter(Equipment.org_visibility == 'public')
        rows = q.order_by(Equipment.name).all()
        return make_response([{'id': e.id, 'name': e.name, 'type': e.type, 'sub_type': e.sub_type, 'listing_type': e.listing_type,
                               'equipment_image': e.equipment_image, 'org_visibility': e.org_visibility,
                               'instant_booking': e.instant_booking} for e in rows], 200)


class OrganizationBookings(Resource):
    @jwt_required()
    def get(self, slug):
        org, error = _org_or_404(slug)
        if error:
            return error
        identity = get_current_user_identity()
        if not is_manager(org, identity):
            return make_response({"error": "Nur für Manager:innen"}, 403)
        rows = RentalAgreement.query.filter_by(owner_id=org.owner_account_id).order_by(RentalAgreement.created_at.desc()).limit(200).all()
        out = []
        for a in rows:
            eq = a.cart_item.equipment if a.cart_item else None
            out.append({'id': a.id, 'equipment': eq.name if eq else None, 'equipment_id': eq.id if eq else None,
                        'renter': {'type': 'user', 'id': a.user_id, 'name': _person_name('user', a.user_id)},
                        'status': a.agreement_status, 'owner_decision': a.owner_decision,
                        'start': str(a.rental_start_date)[:10], 'end': str(a.rental_end_date)[:10]})
        return make_response(out, 200)


class OrganizationDomains(Resource):
    """Domains der Institution (Admins): anlegen, Liste mit DNS-Anleitung."""
    @jwt_required()
    def get(self, slug):
        org, error = _org_or_404(slug)
        if error:
            return error
        if not is_admin(org, get_current_user_identity()):
            return make_response({"error": "Nur Admins der Institution"}, 403)
        rows = OrgDomain.query.filter_by(org_id=org.id).order_by(OrgDomain.domain).all()
        return make_response([org_domains.serialize(d) for d in rows], 200)

    @jwt_required()
    def post(self, slug):
        org, error = _org_or_404(slug)
        if error:
            return error
        if not is_admin(org, get_current_user_identity()):
            return make_response({"error": "Nur Admins der Institution"}, 403)
        data = request.get_json() or {}
        domain, domain_error = org_domains.normalize(data.get('domain'))
        if domain_error:
            return make_response({"error": domain_error}, 400)
        from core.booking_lock import take_write_lock
        take_write_lock()   # Doppelklick: sonst zweimal dieselbe Domain (race_check 6.11.2026)
        if OrgDomain.query.filter_by(org_id=org.id, domain=domain).first():
            return make_response({"error": "Diese Domain ist schon eingetragen"}, 409)
        if OrgDomain.query.filter_by(org_id=org.id).count() >= org_domains.MAX_DOMAINS:
            return make_response({"error": f"Höchstens {org_domains.MAX_DOMAINS} Domains"}, 400)
        other = org_domains.taken_by_other(org, domain)
        if other:
            return make_response({"error": f"Die Domain gehört schon zu „{other.name}“"}, 409)
        d = OrgDomain(org_id=org.id, domain=domain, include_subdomains=bool(data.get('include_subdomains')),
                      token=org_domains.new_token())
        db.session.add(d)
        db.session.commit()
        return make_response(org_domains.serialize(d), 201)


class OrganizationDomainById(Resource):
    # nur Pruefen/Mail begrenzen (pro Konto), Loeschen und Schalter nicht
    method_decorators = {'patch': [limiter.limit("30 per hour", key_func=account_key)]}

    def _load(self, slug, did):
        org, error = _org_or_404(slug)
        if error:
            return None, None, error
        if not is_admin(org, get_current_user_identity()):
            return None, None, make_response({"error": "Nur Admins der Institution"}, 403)
        d = OrgDomain.query.filter_by(id=did, org_id=org.id).first()
        if not d:
            return None, None, make_response({"error": "Domain nicht gefunden"}, 404)
        return org, d, None

    @jwt_required()
    def patch(self, slug, did):
        """action: check_dns | send_mail (address) | subdomains (include_subdomains)."""
        org, d, error = self._load(slug, did)
        if error:
            return error
        data = request.get_json() or {}
        action = data.get('action')
        if action == 'subdomains':
            d.include_subdomains = bool(data.get('include_subdomains'))
            db.session.commit()
            return make_response(org_domains.serialize(d), 200)
        other = org_domains.taken_by_other(org, d.domain)
        if other:
            return make_response({"error": f"Die Domain gehört schon zu „{other.name}“"}, 409)
        if action == 'check_dns':
            result = org_domains.dns_has_token(d)
            if result != 'ok' and not org_domains.resolver_healthy():
                result = 'unreachable'   # eigener DNS gestoert -- nicht "fehlt" melden
            if result == 'unreachable':
                return make_response({"error": "DNS gerade nicht erreichbar – bitte später nochmal"}, 503)
            if result != 'ok':
                return make_response({"error": f"Eintrag noch nicht gefunden. Lege einen TXT-Eintrag bei _crewkit.{d.domain} an "
                                               f"mit dem Wert {org_domains.TXT_PREFIX}{d.token}. Neue Einträge brauchen manchmal "
                                               "bis zu einer Stunde."}, 409)
            now = datetime.utcnow()
            d.method, d.verified_at, d.last_check_at, d.fail_count, d.paused_at, d.expires_at = 'dns', now, now, 0, None, None
            d.expiry_warned_at = None
            org_domains.claim(org, d)
            db.session.commit()
            return make_response(org_domains.serialize(d), 200)
        if action == 'send_mail':
            address = clean_text(data.get('address')).lower()
            if address not in [f'{p}@{d.domain}' for p in org_domains.MAIL_PREFIXES]:
                return make_response({"error": "Bitte eine der festen Admin-Adressen der Domain wählen"}, 400)
            if not org_domains.send_domain_mail(org, d, address, get_current_user_identity()):
                return make_response({"error": "E-Mail konnte nicht gesendet werden"}, 502)
            return make_response({'sent': True}, 200)
        return make_response({"error": "Unbekannte Aktion"}, 400)

    @jwt_required()
    def delete(self, slug, did):
        org, d, error = self._load(slug, did)
        if error:
            return error
        # Mitglieder ueber diese Domain bleiben normale Mitglieder; offene Bestaetigungs-Links verfallen
        org_domains.release_members(org, d)
        org_domains.invalidate_tokens(f'org_domain_{d.id}')
        db.session.delete(d)
        db.session.commit()
        return make_response({'deleted': True}, 200)


def _token_row(token, purpose_prefix):
    vt = find_verification_token(token)
    if not vt or not (vt.purpose or '').startswith(purpose_prefix) or vt.used_at or vt.expires_at < datetime.utcnow():
        return None
    return vt


class OrganizationDomainConfirm(Resource):
    """Link aus der Mail an admin@/webmaster@ der Domain -- ohne Login (die Person hat oft kein Konto)."""
    decorators = [limiter.limit("20 per hour")]

    def post(self):
        vt = _token_row((request.get_json() or {}).get('token'), 'org_domain_')
        did, _, row_token = (vt.target_value or '').partition(':') if vt else ('', '', '')
        d = OrgDomain.query.get(int(did)) if did.isdigit() else None
        # Link gilt nur fuer genau diese Zeile: Zweck, Zeilen-Nummer UND Zufalls-Token muessen passen
        if not d or vt.purpose != f'org_domain_{d.id}' or not row_token or row_token != d.token:
            return make_response({"error": "Link ungültig oder abgelaufen"}, 404)
        org = Organization.query.get(d.org_id)
        if not org or org.status != 'active':   # gesperrte/abgelehnte Institution: keine Domain-Bestaetigung (2026-10-20)
            return make_response({"error": "Link ungültig oder abgelaufen"}, 404)
        now = datetime.utcnow()
        if d.method == 'dns' and org_domains.is_active(d):
            vt.used_at = now   # schon per DNS bestaetigt (staerker, mit Monats-Pruefung) -- nicht herabstufen
            db.session.commit()
            return make_response({'org': org.name, 'domain': d.domain}, 200)
        other = org_domains.taken_by_other(org, d.domain)
        if other:
            return make_response({"error": f"Die Domain gehört schon zu „{other.name}“"}, 409)
        d.method, d.verified_at, d.paused_at, d.fail_count, d.expiry_warned_at = 'mail', now, None, 0, None
        d.expires_at = now + timedelta(days=org_domains.MAIL_VALID_DAYS)
        vt.used_at = now
        org_domains.claim(org, d)
        org_domains.notify_admins(org, f'🌐 Domain {d.domain} bestätigt', 'Neue Mitglieder können jetzt mit ihrer '
                                  f'Adresse @{d.domain} beitreten.', f'/org/{org.slug}')
        db.session.commit()
        return make_response({'org': org.name, 'domain': d.domain}, 200)


class OrganizationDomainLookup(Resource):
    """Welche Institutionen passen zu dieser Adresse? (POST: keine Adresse in der URL)"""
    decorators = [limiter.limit("60 per hour", key_func=account_key)]

    def post(self):
        domain = org_domains.email_domain((request.get_json() or {}).get('email'))
        if not domain:
            return make_response({"error": "Bitte eine gültige E-Mail-Adresse"}, 400)
        out = []
        for d in OrgDomain.query.filter(OrgDomain.verified_at.isnot(None), OrgDomain.paused_at.is_(None)).all():
            if org_domains.matches(d, domain):
                org = Organization.query.get(d.org_id)
                if org and org.status == 'active' and all(o['id'] != org.id for o in out):
                    out.append({'id': org.id, 'name': org.name, 'slug': org.slug, 'kind_text': KINDS.get(org.kind, org.kind)})
        return make_response(out, 200)


class OrganizationDomainJoin(Resource):
    """Mitglied werden mit der Adresse name@domain: Bestaetigungs-Link an diese Adresse."""
    decorators = [limiter.limit("5 per hour", key_func=account_key)]

    @jwt_required()
    @require_active_permission()
    def post(self, slug):
        org, error = _org_or_404(slug)
        if error:
            return error
        identity = get_current_user_identity()
        if identity.get('role') not in ('user', 'owner'):
            return make_response({"error": "Bitte mit deinem Konto beitreten"}, 400)
        email = clean_text((request.get_json() or {}).get('email')).lower()
        if not org_domains.matching_domain(org, email):
            if not can_view(org, identity):   # versteckt: nicht verraten, dass es die Institution gibt
                return make_response({"error": NOT_FOUND}, 404)
            return make_response({"error": "Diese Adresse gehört nicht zu den bestätigten Domains der Institution"}, 400)
        existing = membership(org, identity)
        if existing and existing.status == 'blocked':
            return make_response({"error": BLOCKED}, 403)
        if existing and existing.status == 'active' and existing.domain_confirmed_at and not existing.reconfirm_sent_at \
                and existing.domain_confirmed_at > datetime.utcnow() - timedelta(days=org_domains.MEMBER_VALID_DAYS):
            return make_response({"error": "Du bist schon Mitglied"}, 409)
        if not existing or existing.status != 'active':
            ok, limit_error = limits_ok(org, 'members')
            if not ok:
                return make_response({"error": limit_error}, 403)
        me = canonical_key(identity.get('role'), identity.get('id'))
        if not existing:
            existing = OrgMember(org_id=org.id, person_type=me[0], person_id=me[1], role='member', status='domain_pending')
            db.session.add(existing)
            db.session.flush()
        # Adresse erst nach dem Klick als bestaetigt speichern (send_member_link setzt domain_email_pending)
        ok = org_domains.send_member_link(org, existing, email)
        db.session.commit()
        if not ok:
            return make_response({"error": "E-Mail konnte nicht gesendet werden"}, 502)
        return make_response({'sent': True}, 200)


class OrganizationDomainJoinConfirm(Resource):
    """Link aus der Mail an name@domain: nur die Person, die ihn angefordert hat (eingeloggt)."""
    decorators = [limiter.limit("20 per hour", key_func=account_key)]

    @jwt_required()
    def post(self):
        vt = _token_row((request.get_json() or {}).get('token'), 'org_join_')
        if not vt:
            return make_response({"error": "Link ungültig oder abgelaufen"}, 404)
        identity = get_current_user_identity()
        me = canonical_key(identity.get('role'), identity.get('id')) if identity.get('role') in ('user', 'owner') else None
        owner_of_token = ('user', vt.user_id) if vt.user_id else ('owner', vt.owner_id)
        if me != owner_of_token:
            return make_response({"error": "Bitte mit dem Konto anmelden, mit dem du den Beitritt angefragt hast"}, 403)
        mid, _, address_hash = (vt.target_value or '').partition(':')
        m = OrgMember.query.get(int(mid)) if mid.isdigit() else None
        org = Organization.query.get(m.org_id) if m else None
        # Link gilt nur fuer genau diese Institution, Zeile, Person und Adresse (Befund 2026-10-07); nur aktive Institution
        if not m or not org or org.status != 'active' or (m.person_type, m.person_id) != me or vt.purpose != f'org_join_{org.id}' \
                or not m.domain_email_pending or not address_hash or hmac_email(m.domain_email_pending) != address_hash:
            return make_response({"error": "Link ungültig oder abgelaufen"}, 404)
        if m.status == 'blocked':
            return make_response({"error": BLOCKED}, 403)
        if not org_domains.matching_domain(org, m.domain_email_pending):
            return make_response({"error": "Die Domain ist bei der Institution gerade nicht freigeschaltet"}, 409)
        now = datetime.utcnow()
        was_active = m.status == 'active'
        if not was_active:
            ok, limit_error = limits_ok(org, 'members')
            if not ok:
                return make_response({"error": limit_error}, 403)
        m.status, m.domain_confirmed_at, m.reconfirm_sent_at = 'active', now, None
        m.domain_email, m.domain_email_pending = m.domain_email_pending, None
        vt.used_at = now
        db.session.commit()
        return make_response({'org': org.name, 'slug': org.slug, 'renewed': was_active}, 200)


class OrganizationLicense(Resource):
    method_decorators = {'post': [limiter.limit("5 per day", key_func=account_key)]}

    @jwt_required()
    def post(self, slug):
        """Lizenz anfragen (ohne Grenzen) mit kurzer Begruendung. Wird ein Fall im Admin-Bereich (Lizenzen):
        Freischalten, Ablehnen oder Rueckfrage (core/cases.py). Bezahlung kommt mit dem Zahlungssystem."""
        org, error = _org_or_404(slug)
        if error:
            return error
        if not is_admin(org, get_current_user_identity()):
            return make_response({"error": "Nur Admins der Institution"}, 403)
        if org.plan == 'pro':
            return make_response({"error": "Ist schon freigeschaltet"}, 409)
        if org.plan_requested_at and org.plan_review_status is None:
            return make_response({"error": "Die Anfrage läuft schon – Antworten gehen über den Verlauf"}, 409)
        note = ' '.join(str((request.get_json() or {}).get('note') or '').split())
        if not 10 <= len(note) <= 600:
            return make_response({"error": "Bitte kurz beschreiben, wofür ihr mehr braucht (10–600 Zeichen)"}, 400)
        org.plan_requested_at, org.plan_request_note = datetime.utcnow(), note
        org.plan_review_status = org.plan_review_note = org.plan_decided_at = None
        from core.cases import announce
        announce('org_license', org.id, '🏫 Lizenz-Anfrage', f'{org.name} ({KINDS.get(org.kind)}): {note[:200]}')
        db.session.commit()
        return make_response(_org_dict(org, get_current_user_identity(), full=True), 200)


def _license_dict(org):
    from core.cases import case_meta
    managers = []
    for m in managers_of(org):
        person = (EquipmentOwner if m.person_type == 'owner' else User).query.get(m.person_id)
        if person:
            managers.append({'name': f'{person.firstName} {person.lastName}'.strip(), 'type': m.person_type, 'id': m.person_id, 'role': m.role})
    return {'id': org.id, 'name': org.name, 'slug': org.slug, 'kind_text': KINDS.get(org.kind, org.kind), 'city': org.city,
            'plan': org.plan, 'plan_requested_at': utc_iso(org.plan_requested_at), 'plan_request_note': org.plan_request_note,
            'plan_review_status': org.plan_review_status, 'plan_review_note': org.plan_review_note,
            'plan_decided_at': utc_iso(org.plan_decided_at), 'created_at': utc_iso(org.created_at),
            'members': OrgMember.query.filter_by(org_id=org.id, status='active').count(),
            'items': Equipment.query.filter_by(org_id=org.id, is_active=True).count(),
            'limits': FREE_LIMITS, 'managers': managers, **case_meta('org_license', org.id)}


class AdminOrgLicenses(Resource):
    @admin_required()
    def get(self):
        """status=open (Standard): offene Anfragen; all: alle freigeschalteten Institutionen mit Stufe und Auslastung."""
        q = Organization.query.filter(Organization.status == 'active')
        if request.args.get('status', 'open') == 'open':
            q = q.filter(Organization.plan != 'pro', Organization.plan_requested_at.isnot(None),
                         Organization.plan_review_status.is_(None))
        rows = q.order_by(Organization.plan_requested_at.desc().nullslast(), Organization.name).limit(300).all()
        return make_response([_license_dict(o) for o in rows], 200)


class AdminOrgLicenseById(Resource):
    @admin_required()
    def patch(self, oid):
        """{action: approve|reject|downgrade, note}. Ablehnen/Zurueckstufen brauchen eine Begruendung (geht an die Institution).
        Rueckfragen laufen ueber den Fall-Verlauf (POST /admin/cases/org_license/<id>/notes, visibility=parties)."""
        from core.cases import close
        org = Organization.query.get(oid)
        if not org or org.status != 'active':
            return make_response({"error": "Nicht gefunden"}, 404)
        data = request.get_json() or {}
        action, note = data.get('action'), ' '.join(str(data.get('note') or '').split())[:1000]
        identity = get_current_user_identity()
        if action == 'approve':
            if org.plan == 'pro':
                return make_response({"error": "Ist schon freigeschaltet"}, 409)
            org.plan, org.plan_review_status = 'pro', None
            text = f'{org.name} hat jetzt die Lizenz ohne Grenzen.' + (f' {note}' if note else '')
            notify_managers(org, '🏫 Lizenz freigeschaltet', text, f'/org/{org.slug}?tab=einstellungen#lizenz')
            close('org_license', org.id, 'Lizenz freigeschaltet' + (f': {note}' if note else ''))
        elif action in ('reject', 'downgrade'):
            if len(note) < 10:
                return make_response({"error": "Bitte kurz begründen (mind. 10 Zeichen) – die Institution bekommt den Text"}, 400)
            if action == 'reject':
                if org.plan == 'pro' or not org.plan_requested_at or org.plan_review_status == 'rejected':
                    return make_response({"error": "Keine offene Anfrage"}, 409)   # zweimal ablehnen = doppelte Glocke (F47)
                org.plan_review_status = 'rejected'
                notify_managers(org, '🏫 Lizenz-Anfrage abgelehnt', f'{org.name}: {note}', f'/org/{org.slug}?tab=einstellungen#lizenz')
                close('org_license', org.id, f'Anfrage abgelehnt: {note}')
            else:
                if org.plan != 'pro':
                    return make_response({"error": "Ist schon auf der kostenlosen Stufe"}, 409)
                org.plan, org.plan_requested_at = 'free', None
                notify_managers(org, '🏫 Lizenz beendet', f'{org.name} ist wieder auf der kostenlosen Stufe: {note}', f'/org/{org.slug}?tab=einstellungen#lizenz')
                close('org_license', org.id, f'Zurück auf die kostenlose Stufe: {note}')
        else:
            return make_response({"error": "action: approve, reject oder downgrade"}, 400)
        org.plan_review_note, org.plan_decided_at = note or None, datetime.utcnow()
        log_admin_action(identity.get('id'), f'org_license_{action}', 'organization', org.id, {'name': org.name, 'note': note})
        db.session.commit()
        return make_response(_license_dict(org), 200)


class MyOrgApplications(Resource):
    @jwt_required()
    def get(self):
        identity = get_current_user_identity()
        if identity.get('role') not in ('user', 'owner'):
            return make_response([], 200)
        me = canonical_key(identity.get('role'), identity.get('id'))
        rows = Organization.query.filter_by(created_by_type=me[0], created_by_id=me[1]).filter(
            Organization.application.isnot(None)).order_by(Organization.created_at.desc()).limit(20).all()
        return make_response([_application_dict(o, me) for o in rows], 200)


class AdminOrgApplications(Resource):
    @admin_required()
    def get(self):
        status = request.args.get('status', 'pending')
        q = Organization.query.filter(Organization.application.isnot(None))
        if status in ('pending', 'active', 'rejected'):
            q = q.filter_by(status=status)
        rows = q.order_by(Organization.created_at.desc()).limit(200).all()
        return make_response([_application_dict(o, admin=True) for o in rows], 200)


class AdminOrgApplicationById(Resource):
    @admin_required()
    def patch(self, oid):
        """Bewerbung annehmen (Bereich + Anbieter-Konto einrichten) oder ablehnen (mit Begruendung).
        Rueckfragen ("Bedingungen klaeren") laufen ueber den Fall-Verlauf (core/cases.py)."""
        from core.cases import close
        org = Organization.query.get(oid)
        if not org or not org.application:
            return make_response({"error": "Nicht gefunden"}, 404)
        if org.status != 'pending':
            return make_response({"error": "Ist schon entschieden"}, 409)
        data = request.get_json() or {}
        action, note = data.get('action'), ' '.join(str(data.get('note') or '').split())[:1000]
        identity = get_current_user_identity()
        if action == 'approve':
            app_data = json.loads(org.application or '{}')
            owner = create_owner_account(org.name)          # Standort startet als Bereich, die Institution waehlt selbst
            org.location_visibility = 'area'
            owner.profession = 'Institution'
            owner.city, owner.state = app_data.get('city'), app_data.get('state')
            owner.address, owner.postal_code = app_data.get('street'), app_data.get('postal_code')
            org.owner_account_id, org.invite_token = owner.id, new_token()
            org.status, org.review_note = 'active', note or None
            db.session.add(OrgMember(org_id=org.id, person_type=org.created_by_type, person_id=org.created_by_id,
                                     role='owner', status='active'))
            close('org_application', org.id, 'Freigeschaltet' + (f': {note}' if note else ''))
            create_notification(org.created_by_id, org.created_by_type, '🏫 Eure Institution ist freigeschaltet',
                                f'{org.name} hat jetzt einen eigenen Bereich auf CrewKit. Du bist Gründer:in und kannst Mitglieder einladen.',
                                action_url=f'/org/{org.slug}', action_label='Zum Bereich')
        elif action == 'reject':
            if len(note) < 10:
                return make_response({"error": "Bitte kurz begründen (mind. 10 Zeichen) – die Person bekommt den Text"}, 400)
            org.status, org.review_note = 'rejected', note
            close('org_application', org.id, f'Abgelehnt: {note}')
            create_notification(org.created_by_id, org.created_by_type, '🏫 Bewerbung als Institution abgelehnt',
                                f'{org.name}: {note}', action_url='/institutionen', action_label='Ansehen')
        else:
            return make_response({"error": "action: approve oder reject"}, 400)
        org.reviewed_at, org.reviewed_by = datetime.utcnow(), identity.get('id')
        log_admin_action(identity.get('id'), f'org_application_{action}', 'organization', org.id, {'name': org.name, 'note': note})
        db.session.commit()
        return make_response(_application_dict(org, admin=True), 200)


class AdminOrgs(Resource):
    @admin_required()
    def get(self):
        """Bestehende Institutionen (2026-10-20): status=active (Standard) | suspended | all, q = Name/Ort."""
        status = request.args.get('status', 'active')
        q = Organization.query.filter(Organization.status.in_(('active', 'suspended') if status == 'all' else (status,)))
        term = fold(request.args.get('q') or '')
        rows = [o for o in q.order_by(Organization.name).limit(500).all()
                if not term or term in fold(o.name) or term in fold(o.city)]
        return make_response([_admin_org_dict(o) for o in rows], 200)


def _admin_org_dict(org, full=False):
    managers = [{'name': _person_name(m.person_type, m.person_id), 'type': m.person_type, 'id': m.person_id, 'role': m.role}
                for m in managers_of(org)]
    out = {'id': org.id, 'name': org.name, 'slug': org.slug, 'kind_text': KINDS.get(org.kind, org.kind), 'city': org.city,
           'status': org.status, 'plan': org.plan, 'created_at': utc_iso(org.created_at), 'website': org.website,
           'members': OrgMember.query.filter_by(org_id=org.id, status='active').count(),
           'items': Equipment.query.filter_by(org_id=org.id, is_active=True).count(),
           'managers': managers, 'domains': org_domains.public_list(org),
           'suspended_at': utc_iso(org.suspended_at), 'suspend_note': org.suspend_note,
           'owner_account_id': org.owner_account_id, 'has_application': bool(org.application)}
    if full:
        out['member_list'] = [{'id': m.id, 'name': _person_name(m.person_type, m.person_id), 'type': m.person_type,
                               'person_id': m.person_id, 'role': m.role, 'status': m.status,
                               'domain_confirmed': bool(m.domain_confirmed_at)}
                              for m in OrgMember.query.filter_by(org_id=org.id).order_by(OrgMember.role, OrgMember.id).all()]
        out['rules_summary'] = org_rules.summary(org_rules.effective(org))
        out['bookings'] = RentalAgreement.query.filter(RentalAgreement.owner_id == org.owner_account_id).count() if org.owner_account_id else 0
    return out


class AdminOrgById(Resource):
    @admin_required()
    def get(self, oid):
        org = Organization.query.get(oid)
        if not org or org.status not in ('active', 'suspended'):
            return make_response({"error": "Nicht gefunden"}, 404)
        return make_response(_admin_org_dict(org, full=True), 200)

    @admin_required()
    def patch(self, oid):
        """{action: suspend|reactivate|transfer_owner, note, member_id}. Sperren: Bereich unsichtbar, Anzeigen aus, Begruendung an
        die Verantwortlichen. Uebertragen: aktive:r Mitglied wird Gruender:in (bisherige Gruender:in -> Admin)."""
        org = Organization.query.get(oid)
        if not org or org.status not in ('active', 'suspended'):
            return make_response({"error": "Nicht gefunden"}, 404)
        data = request.get_json() or {}
        action, note = data.get('action'), ' '.join(str(data.get('note') or '').split())[:1000]
        identity = get_current_user_identity()
        url = f'/org/{org.slug}'
        if action == 'suspend':
            if org.status == 'suspended':
                return make_response({"error": "Ist schon gesperrt"}, 409)
            if len(note) < 10:
                return make_response({"error": "Bitte begründen (mind. 10 Zeichen) – die Verantwortlichen bekommen den Text"}, 400)
            listings = Equipment.query.filter_by(org_id=org.id, is_active=True).all()
            for e in listings:
                e.is_active = False
            org.suspended_listing_ids = json.dumps([e.id for e in listings])
            org.status, org.suspended_at, org.suspend_note = 'suspended', datetime.utcnow(), note
            notify_managers(org, '🏫 Institution gesperrt', f'{org.name} wurde von der Moderation gesperrt: {note} '
                            'Fragen oder Widerspruch? Schreib uns über das Kontaktformular.', f'/contact/us?bezug=org:{org.id}', 'Widersprechen')
        elif action == 'reactivate':
            if org.status != 'suspended':
                return make_response({"error": "Ist nicht gesperrt"}, 409)
            for eid in json.loads(org.suspended_listing_ids or '[]'):
                e = Equipment.query.get(eid)
                if e and e.org_id == org.id:
                    e.is_active = True
            org.status, org.suspended_at, org.suspended_listing_ids = 'active', None, None
            notify_managers(org, '🏫 Institution wieder freigeschaltet', f'{org.name} ist wieder aktiv.' + (f' {note}' if note else ''), url)
        elif action == 'transfer_owner':
            member_id = record_id(data.get('member_id'))   # true zaehlte als Nummer 1, 2**63 stuerzte ab (strenger Lauf der Feld-Sonde 22.11.)
            new = OrgMember.query.filter_by(id=member_id, org_id=org.id, status='active').first() if member_id else None
            if not new:
                return make_response({"error": "Bitte ein aktives Mitglied wählen"}, 400)
            if new.role == 'owner':
                return make_response({"error": "Ist schon Gründer:in"}, 409)
            for old in OrgMember.query.filter_by(org_id=org.id, role='owner').all():
                old.role = 'admin'
                create_notification(old.person_id, old.person_type, '🏫 Gründer:in übertragen',
                                    f'Die Moderation hat die Gründer-Rolle von {org.name} übertragen. Du bist jetzt Admin.' + (f' {note}' if note else ''),
                                    action_url=url, action_label='Zum Bereich')
            new.role = 'owner'
            create_notification(new.person_id, new.person_type, '🏫 Du bist jetzt Gründer:in',
                                f'Du verantwortest jetzt {org.name} auf CrewKit.' + (f' {note}' if note else ''), action_url=url, action_label='Zum Bereich')
        else:
            return make_response({"error": "action: suspend, reactivate oder transfer_owner"}, 400)
        log_admin_action(identity.get('id'), f'org_{action}', 'organization', org.id, {'name': org.name, 'note': note, 'member_id': record_id(data.get('member_id'))})
        db.session.commit()
        return make_response(_admin_org_dict(org, full=True), 200)


api.add_resource(Organizations, '/orgs')
api.add_resource(MyOrganizations, '/my/orgs')
api.add_resource(OrganizationBySlug, '/orgs/<string:slug>')
api.add_resource(OrganizationJoin, '/orgs/<string:slug>/join')
api.add_resource(OrganizationMembers, '/orgs/<string:slug>/members')
api.add_resource(OrganizationMemberById, '/orgs/<string:slug>/members/<int:mid>')
api.add_resource(OrganizationDissolve, '/orgs/<string:slug>/dissolve')
api.add_resource(OrganizationEquipment, '/orgs/<string:slug>/equipment')
api.add_resource(OrganizationBookings, '/orgs/<string:slug>/bookings')
api.add_resource(OrganizationLicense, '/orgs/<string:slug>/license')
api.add_resource(OrganizationDomains, '/orgs/<string:slug>/domains')
api.add_resource(OrganizationDomainById, '/orgs/<string:slug>/domains/<int:did>')
api.add_resource(OrganizationDomainJoin, '/orgs/<string:slug>/domain-join')
api.add_resource(OrganizationDomainConfirm, '/org-domains/confirm')
api.add_resource(OrganizationDomainLookup, '/org-domains/lookup')
api.add_resource(OrganizationDomainJoinConfirm, '/org-domains/join-confirm')
api.add_resource(AdminOrgLicenses, '/admin/org-licenses')
api.add_resource(AdminOrgs, '/admin/orgs')
api.add_resource(AdminOrgById, '/admin/orgs/<int:oid>')
api.add_resource(AdminOrgLicenseById, '/admin/org-licenses/<int:oid>')
api.add_resource(MyOrgApplications, '/my/org-applications')
api.add_resource(AdminOrgApplications, '/admin/org-applications')
api.add_resource(AdminOrgApplicationById, '/admin/org-applications/<int:oid>')
