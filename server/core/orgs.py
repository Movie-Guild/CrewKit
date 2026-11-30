"""Institutionen: Hochschulen, Schulen, Vereine, Kollektive (2026-10-06, Wunsch des Nutzers:
"wie Microsoft Teams: eine Institution bekommt einen eigenen Bereich mit eigenen Berechtigungen").

- Jede Institution hat ein eigenes System-Anbieter-Konto (owner_account_id, kein Login). Ihr
  Equipment gehoert diesem Konto; org_visibility 'internal' = nur Mitglieder sehen und buchen es,
  'public' = alle (wie eine normale Anzeige, mit Institutions-Name).
- Rollen: owner (Gruenderin), admin (Mitglieder + Einstellungen), manager (Equipment + Buchungen
  bearbeiten), member (sehen + buchen). Manager/Admins handeln bei Ausleihen als Anbieter-Seite.
- Beitritt: Einladungs-Link (sofort Mitglied) oder Anfrage (Admin bestaetigt), je nach join_policy.
- Buchungen von Mitgliedern: 'manager' = Manager:in nimmt an, 'auto' = sofort angenommen.
- Lizenz: 'free' mit Grenzen (FREE_LIMITS), 'pro' ohne -- Freischaltung durch CrewKit (Anfrage),
  Bezahlung kommt mit dem Zahlungssystem.
"""
import json
import re
import secrets
import unicodedata

from core.collaborators import canonical_key

ROLES = ('owner', 'admin', 'manager', 'member')
MANAGER_ROLES = ('owner', 'admin', 'manager')
ADMIN_ROLES = ('owner', 'admin')
KINDS = {'hochschule': 'Hochschule', 'schule': 'Schule', 'verein': 'Verein', 'kollektiv': 'Kollektiv', 'firma': 'Firma'}
FREE_LIMITS = {'members': 50, 'items': 100}


def clean_name(text):
    """Name ohne Zeilenumbrueche/Steuerzeichen (Befund 2026-10-07: ein Umbruch im Namen liess den
    Mail-Versand abstuerzen, weil der Name im Betreff steht)."""
    text = re.sub(r'[\x00-\x1f\x7f-\x9f\u2028\u2029]', ' ', str(text or ''))
    return ' '.join(text.split())


def slugify(name):
    text = unicodedata.normalize('NFKD', name or '').encode('ascii', 'ignore').decode().lower()
    text = re.sub(r'[^a-z0-9]+', '-', text).strip('-')
    return text[:40] or 'org'


def new_token():
    return secrets.token_urlsafe(18)


def _me(identity):
    if not identity or identity.get('role') not in ('user', 'owner'):
        return None
    return canonical_key(identity.get('role'), identity.get('id'))


def membership(org, identity):
    from models import OrgMember
    me = _me(identity)
    if not me or not org:
        return None
    return OrgMember.query.filter_by(org_id=org.id, person_type=me[0], person_id=me[1]).first()


def role_of(org, identity):
    """Rolle (nur aktive Mitgliedschaft) oder None. Plattform-Admin = 'owner'."""
    if identity and identity.get('role') == 'admin':
        return 'owner'
    m = membership(org, identity)
    return m.role if m and m.status == 'active' else None


def is_manager(org, identity):
    return role_of(org, identity) in MANAGER_ROLES


def is_admin(org, identity):
    return role_of(org, identity) in ADMIN_ROLES


def founder_block(person_type, person_id):
    """Konto loeschen erst nach Uebergabe oder Aufloesen (2026-10-27). Vorher blieb die Institution mit einer
    anonymisierten Gruender:in zurueck -- niemand konnte sie mehr aufloesen oder die Rolle weitergeben.
    -> Fehlertext oder None."""
    from models import Organization, OrgMember
    key = canonical_key(person_type, person_id)
    rows = OrgMember.query.filter_by(person_type=key[0], person_id=key[1], role='owner', status='active').all()
    names = [o.name for o in (Organization.query.get(r.org_id) for r in rows) if o and o.status in ('active', 'suspended')]
    if not names:
        return None
    return (f"Du bist Gründer:in von {', '.join(names)}. Gib die Rolle zuerst weiter (Institution → Mitglieder) "
            "oder löse die Institution auf (Institution → Einstellungen). Danach kannst du dein Konto löschen.")


def org_of_owner_account(owner_id):
    from models import Organization
    if not owner_id:
        return None
    return Organization.query.filter_by(owner_account_id=owner_id).first()


def managed_owner_ids(identity):
    """System-Anbieter-Konten der Institutionen, in denen die Person Manager:in/Admin ist."""
    from models import Organization, OrgMember
    me = _me(identity)
    if not me:
        return []
    org_ids = [m.org_id for m in OrgMember.query.filter(OrgMember.person_type == me[0], OrgMember.person_id == me[1],
                                                         OrgMember.status == 'active', OrgMember.role.in_(MANAGER_ROLES)).all()]
    if not org_ids:
        return []
    return [o.owner_account_id for o in Organization.query.filter(Organization.id.in_(org_ids)).all() if o.owner_account_id]


def managers_of(org):
    from models import OrgMember
    return OrgMember.query.filter(OrgMember.org_id == org.id, OrgMember.status == 'active',
                                  OrgMember.role.in_(MANAGER_ROLES)).all()


def can_see_equipment(identity, equipment):
    """Interne Institutions-Anzeigen sehen nur Mitglieder (und Plattform-Admins)."""
    if not getattr(equipment, 'org_id', None) or equipment.org_visibility != 'internal':
        return True
    from models import Organization
    org = Organization.query.get(equipment.org_id)
    return role_of(org, identity) is not None


def visible_org_ids(identity):
    """Institutionen, deren interne Anzeigen die Person sehen darf."""
    from models import OrgMember
    me = _me(identity)
    if not me:
        return set()
    return {m.org_id for m in OrgMember.query.filter_by(person_type=me[0], person_id=me[1], status='active').all()}


# Privatsphaere der Institution (2026-10-21, Nutzerwunsch "seltsam, dass man sofort den genauen Pin sieht"):
# Standort der Anzeigen: 'area' (Default fuer alle, auch alte Institutionen ohne Wahl) | 'members' (genauer Pin nur
# fuer Mitglieder) | 'public'. Vorher: genauer Pin ab Freischaltung fuer alle Arten ausser Kollektiv.
LOCATION_MODES = ('area', 'members', 'public')
MEMBER_LIST_MODES = ('members', 'staff')   # wer die Mitgliederliste sieht: alle Mitglieder | nur Admins + Manager:innen


def location_mode(org):
    return org.location_visibility if org and org.location_visibility in LOCATION_MODES else 'area'


# Wer findet und sieht die Institution? (2026-10-29, Gruender: "einstellen koennen, ob man sie von aussen finden soll",
# wie bei Projekten). Vorher war die Seite /org/<slug> fuer alle offen; 'listed' blendete nur die Liste aus.
#   public  = alle, auch Gaeste (Standard, auch fuer alte Institutionen ohne Wahl)
#   members = nur angemeldete CrewKit-Nutzer:innen
#   hidden  = nur Mitglieder, wer den Einladungs-Link hat und wer per E-Mail-Domain beitritt (Suche nach Adresse)
# Fuer alle anderen antwortet der Server wie bei einer Institution, die es nicht gibt (404).
VISIBILITY = ('public', 'members', 'hidden')


def visibility_of(org):
    return org.visibility if org and org.visibility in VISIBILITY else 'public'


def can_view(org, identity, token=None):
    mode = visibility_of(org)
    if mode == 'public' or (identity and identity.get('role') == 'admin'):
        return True
    # Einladungs-Link: auch Gaeste sehen, wem sie beitreten (danach Anmelden/Registrieren mit demselben Link)
    if token and org.invite_token and token == org.invite_token:
        return True
    if not identity or not identity.get('id'):
        return False
    return mode == 'members' or membership(org, identity) is not None   # auch offene Anfrage/Bestaetigung/gesperrt


# Erscheinungsbild (2026-10-29)
ACCENT_COLORS = ('cyan', 'amber', 'magenta')          # wie ACCENTS in client/src/ProjectComponents/ProjectCard.jsx
LINK_TYPES = {'instagram': 'Instagram', 'youtube': 'YouTube', 'vimeo': 'Vimeo', 'tiktok': 'TikTok', 'other': 'Link'}
MAX_LINKS = 4


def org_links(org):
    try:
        rows = json.loads(org.links_json or '[]')
    except ValueError:
        return []
    return [r for r in rows if isinstance(r, dict) and isinstance(r.get('type'), str) and r.get('type') in LINK_TYPES and isinstance(r.get('url'), str)]


def clean_links(value):
    """-> (liste, fehler). Nur http(s)-Adressen, hoechstens MAX_LINKS."""
    if not isinstance(value, list):
        return None, 'Links: ungültiger Wert'
    out = []
    for row in value:
        url = str((row or {}).get('url') or '').strip() if isinstance(row, dict) else ''
        if not url:
            continue
        if not re.match(r'^https?://[^\s<>"]+$', url, re.IGNORECASE) or len(url) > 300:
            return None, f'Link „{url[:40]}“: bitte mit https:// beginnen'
        kind = row.get('type') if isinstance(row.get('type'), str) and row.get('type') in LINK_TYPES else 'other'   # Liste/Objekt: TypeError (500), Feld-Sonde 6.11.2026
        out.append({'type': kind, 'url': url})
    if len(out) > MAX_LINKS:
        return None, f'Höchstens {MAX_LINKS} Links'
    return out, None


def create_owner_account(name, location_public=False):
    """System-Anbieter-Konto fuer die Institution (kein Login, keine E-Mail)."""
    from config import db
    from models import EquipmentOwner
    owner = EquipmentOwner(firstName=name[:60], lastName='', profession='Institution', country='Deutschland',
                           location_public=bool(location_public),
                           _password_hash='!no-login-' + secrets.token_hex(16))
    db.session.add(owner)
    db.session.flush()
    return owner


def limits_ok(org, what):
    """(ok, fehler) fuer die kostenlose Stufe."""
    from models import Equipment, OrgMember
    if org.plan == 'pro':
        return True, None
    if what == 'members':
        n = OrgMember.query.filter(OrgMember.org_id == org.id, OrgMember.status.in_(('active', 'invited'))).count()
        if n >= FREE_LIMITS['members']:
            return False, f'Die kostenlose Stufe hat bis zu {FREE_LIMITS["members"]} Mitglieder. Bitte Lizenz anfragen.'
    if what == 'items':
        n = Equipment.query.filter_by(org_id=org.id).count()
        if n >= FREE_LIMITS['items']:
            return False, f'Die kostenlose Stufe hat bis zu {FREE_LIMITS["items"]} Anzeigen. Bitte Lizenz anfragen.'
    return True, None


def notify_managers(org, title, body, url, label='Ansehen'):
    from core.notifications import create_notification
    for m in managers_of(org):
        create_notification(m.person_id, m.person_type, title, body, notif_type='action', action_url=url, action_label=label)


