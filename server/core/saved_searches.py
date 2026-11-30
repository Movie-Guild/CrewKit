"""Gespeicherte Suchen mit Benachrichtigung (2026-10-06).

Wunsch des Nutzers: Suche speichern und Bescheid bekommen, wenn etwas Neues passt -- fuer
Equipment, Studios, Drehorte, Projekte und Personen (Skills). Je staerker gefiltert, desto
genauer; ohne Filter = alles Neue dieser Art.

Ausloeser (jeweils nach dem Speichern, Fehler hier brechen nie die eigentliche Aktion ab):
  - neue Anzeige        -> routes/equipment.py Equipments.post
  - neues Projekt       -> routes/projects.py Projects.post (nur oeffentlich + veroeffentlicht)
  - neuer Skill         -> routes/users.py UserSkillsResource.post
Die eigene Aktion loest keine eigene Benachrichtigung aus. Hoechstens MAX_PER_DAY Glocken
pro Suche und Tag.
"""
import json
from datetime import date, datetime

MAX_PER_DAY = 10
MAX_SEARCHES = 20
LISTING_KINDS = ('equipment', 'studio', 'location', 'all')
KINDS = LISTING_KINDS + ('project', 'person')
FILTER_KEYS = {
    'listing': ('search', 'location', 'category', 'sub_type', 'intent'),
    'project': ('search', 'genre', 'open_only'),
    'person': ('search', 'skill', 'category', 'location'),
}
KIND_TEXT = {'equipment': 'Equipment', 'studio': 'Studios', 'location': 'Drehorte', 'all': 'Anzeigen',
             'project': 'Projekte', 'person': 'Personen'}


def group_of(kind):
    return 'listing' if kind in LISTING_KINDS else kind


def clean_filters(kind, raw):
    raw = raw if isinstance(raw, dict) else {}
    out = {}
    for key in FILTER_KEYS[group_of(kind)]:
        value = raw.get(key)
        if key == 'open_only':
            if value:
                out[key] = True
        elif value not in (None, ''):
            out[key] = str(value).strip()[:80]
    return out


def describe(kind, filters):
    parts = [KIND_TEXT.get(kind, kind)]
    for key in ('search', 'skill', 'category', 'sub_type', 'genre', 'location'):
        if filters.get(key):
            parts.append(f'„{filters[key]}“' if key == 'search' else filters[key])
    if filters.get('intent') == 'request':
        parts.append('Gesuche')
    if filters.get('open_only'):
        parts.append('mit offenem Bedarf')
    return ' · '.join(parts)


def _has(text, needle):
    return needle.lower() in (text or '').lower()


def listing_matches(filters, eq):
    if filters.get('search') and not any(_has(getattr(eq, f), filters['search']) for f in ('name', 'make', 'model', 'description', 'sub_type')):
        return False
    if filters.get('location') and filters['location'] not in (eq.state, eq.city):
        return False
    if filters.get('category') and filters['category'] != eq.type:
        return False
    if filters.get('sub_type') and filters['sub_type'] != eq.sub_type:
        return False
    if filters.get('intent') and filters['intent'] != (eq.intent or 'offer'):
        return False
    return True


def project_matches(filters, project):
    if filters.get('search') and not any(_has(getattr(project, f), filters['search']) for f in ('title', 'description', 'tags', 'genre')):
        return False
    if filters.get('genre') and filters['genre'] != project.genre:
        return False
    return True   # open_only: ein neues Projekt hat noch keine Bedarfe -> trotzdem melden


def person_matches(filters, person, skill_name, category_name):
    if filters.get('skill') and filters['skill'] != skill_name:
        return False
    if filters.get('category') and filters['category'] != category_name:
        return False
    if filters.get('location') and filters['location'] not in (getattr(person, 'state', None), getattr(person, 'city', None)):
        return False
    if filters.get('search') and not any(_has(x, filters['search']) for x in (
            f'{person.firstName} {person.lastName}', getattr(person, 'profession', ''), skill_name)):
        return False
    return True


def _notify(search, title, body, url):
    from core.notifications import create_notification
    today = date.today()
    if search.notified_day != today:
        search.notified_day, search.notified_today = today, 0
    search.match_count = (search.match_count or 0) + 1
    search.last_match_at = datetime.utcnow()
    if not search.notify or search.notified_today >= MAX_PER_DAY:
        return
    search.notified_today += 1
    create_notification(search.person_id, search.person_type, title, body, notif_type='saved_search',
                        action_url=url, action_label='Ansehen')


def _searches(kinds, actor_keys):
    from core.collaborators import canonical_key
    from models import SavedSearch
    actor = {canonical_key(t, i) for t, i in actor_keys} if actor_keys else set()
    return [s for s in SavedSearch.query.filter(SavedSearch.kind.in_(kinds)).all()
            if (s.person_type, s.person_id) not in actor]


def on_new_listing(eq, actor_keys):
    from config import db
    if not eq or not eq.is_active or eq.org_visibility == 'internal':
        return 0   # interne Institutions-Anzeigen nie an Fremde melden (F57: Name + Ort gingen als Glocke raus)
    kinds = ('all', eq.listing_type or 'equipment')
    hits = 0
    for s in _searches(kinds, actor_keys):
        if listing_matches(json.loads(s.filters or '{}'), eq):
            what = 'Gesuch' if eq.intent == 'request' else {'location': 'Drehort', 'studio': 'Studio'}.get(eq.listing_type, 'Anzeige')
            _notify(s, f'🔔 Neu: {what} passt zu „{s.name}“', f'{eq.name} in {eq.city or eq.state or "?"}', f'/equipment/{eq.id}')
            hits += 1
    db.session.commit()
    return hits


def on_new_project(project, actor_keys):
    from config import db
    if not project or project.privacy != 'public' or project.is_published is False:
        return 0
    hits = 0
    for s in _searches(('project',), actor_keys):
        if project_matches(json.loads(s.filters or '{}'), project):
            _notify(s, f'🔔 Neues Projekt passt zu „{s.name}“', project.title, f'/project/{project.id}')
            hits += 1
    db.session.commit()
    return hits


def on_new_skill(person, person_kind, skill_name, category_name, actor_keys):
    from config import db
    # Nur Personen, die auch in der Personen-Liste stehen (F57): kein inaktives/geloeschtes Profil, kein Admin, kein System-Konto
    if (not person or getattr(person, 'is_profile_active', True) is False or getattr(person, 'anonymized_at', None)
            or getattr(person, 'deletion_requested_at', None) or getattr(person, 'is_admin', False)):
        return 0
    if person_kind == 'owner':
        from core.system_accounts import system_kind
        if system_kind(person):
            return 0
    hits = 0
    for s in _searches(('person',), actor_keys):
        if person_matches(json.loads(s.filters or '{}'), person, skill_name, category_name):
            path = f'/user/profile/{person.id}' if person_kind == 'user' else f'/equipment_owner/{person.id}'
            _notify(s, f'🔔 Neue Person passt zu „{s.name}“', f'{person.firstName} {person.lastName}: {skill_name}', path)
            hits += 1
    db.session.commit()
    return hits
