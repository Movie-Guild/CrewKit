"""Personen-Liste mit Suche, Filtern und Seiten auf dem Server: GET /people (2026-10-29, GESAMTPRUEFUNG F35).

Vorher lud PeopleList.jsx bis zu 300 Nutzer:innen + 300 Anbieter-Konten und filterte im Browser -- ab 300 fehlten Personen
still in Suche und Filtern. Jetzt filtert und blaettert der Server.

Datenschutz: Es wird auf dem gefiltert, was DIESER Betrachter sieht (Kopie durch dieselbe Schwaerzung wie jede Antwort,
core/privacy.sanitize_persons_in_payload). Sonst verriete die Suche Geschwaerztes -- z. B. fand ein Gast mit „Müller“ eine
Person, deren Nachname er nur als „M.“ sieht. Zurueck gehen die UNGESCHWAERZTEN Eintraege der Treffer: die Schwaerzung
laeuft danach wie bei jeder Antwort genau einmal (core/session_hooks.py).
"""
import copy
from datetime import date

from flask import make_response, request
from flask_restful import Resource

from config import api, limiter
from core.identity import get_optional_viewer
from core.privacy import sanitize_persons_in_payload
from core.textfold import fold
from routes.owners import owner_list_items
from routes.users import user_list_items

PER_PAGE = 24
MAX_PER_PAGE = 60
_WEEKDAY_KEYS = ('mo', 'di', 'mi', 'do', 'fr', 'sa', 'so')   # date.weekday(): 0 = Montag (wie client/src/data/availability.js)


MAX_BRINGS = 4   # Kategorien je Person auf der Karte


def _attach_brings(items, viewer):
    """„Bringt mit“ (2026-11-07): Kategorien der Anzeigen, die die Person als „Ich bringe es selbst mit“ anbietet
    (nur Equipment, aktiv, nicht ausgeblendet, fuer DIESEN Betrachter sichtbar). Setzt item['brings'] (Liste, evtl. leer).
    Zeigt nichts, was die Anzeigen selbst nicht ohnehin oeffentlich zeigen (Kategorie-Namen)."""
    from collections import Counter

    from models import Equipment
    from routes.equipment import listing_visible
    by_owner = {}
    for item in items:
        if 'brings' in item:
            continue
        item['brings'] = []
        owner_id = item.get('id') if item.get('_type') == 'owner' else item.get('linked_owner_id')
        if owner_id:
            by_owner.setdefault(owner_id, []).append(item)
    ids = list(by_owner)
    for i in range(0, len(ids), 400):
        rows = Equipment.query.filter(
            Equipment.owner_id.in_(ids[i:i + 400]), Equipment.is_active.is_(True), Equipment.listing_type == 'equipment',
            Equipment.availability_type == 'with_owner', Equipment.intent != 'request',
            Equipment.moderation_hidden_at.is_(None)).all()
        counts = {}
        for eq in rows:
            if eq.type and listing_visible(eq, viewer):
                counts.setdefault(eq.owner_id, Counter())[eq.type] += 1
        for owner_id, counter in counts.items():
            names = [name for name, _ in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))][:MAX_BRINGS]
            for item in by_owner[owner_id]:
                item['brings'] = names
    return items


def _skills(person):
    return [s for s in (person.get('user_skills') or person.get('owner_skills') or []) if isinstance(s, dict)]


def _skill_name(s):
    return ((s.get('skill') or {}).get('name') or '').strip()


def _skill_category(s):
    return (s.get('skill') or {}).get('skill_category_id')


def available_on(person, iso_day):
    """Wie availableOn() im Browser: ohne Angaben = unbekannt -> nicht frei (Filter zeigt nur, wer etwas angegeben hat)."""
    days = [d for d in str(person.get('available_days') or '').split(',') if d]
    available_from = person.get('available_from')
    if not days and not available_from:
        return False
    if available_from and str(available_from)[:10] > iso_day:
        return False
    if days:
        try:
            weekday = _WEEKDAY_KEYS[date.fromisoformat(iso_day).weekday()]
        except ValueError:
            return True
        if weekday not in days:
            return False
    return True


def _matches(p, q, state, skill, category, day):
    if q:
        haystack = ' '.join([f"{p.get('firstName') or ''} {p.get('lastName') or ''}", p.get('profession') or '',
                             *[_skill_name(s) for s in _skills(p)]])
        haystack = fold(haystack)
        if not all(word in haystack for word in q.split()):
            return False
    if state and (p.get('state') or p.get('city') or '') != state:
        return False
    if skill and skill not in [_skill_name(s) for s in _skills(p)]:
        return False
    if category is not None and not any(_skill_category(s) == category for s in _skills(p)):
        return False
    if day and not available_on(p, day):
        return False
    return True


class People(Resource):
    decorators = [limiter.limit("60 per minute")]   # Suche tippt mit (Browser wartet 300 ms), Blaettern

    def get(self):
        viewer_id, viewer_role = get_optional_viewer()
        if not viewer_id:   # Entscheidung Gruender 29.10.: Crew-Liste nur fuer Angemeldete (F132); Gaeste sehen in der Oberflaeche einen Hinweis
            return make_response({"error": "Die Crew-Liste sehen nur angemeldete Mitglieder. Bitte melde dich an."}, 401)
        args = request.args
        license_only, car_only = args.get('has_drivers_license') == 'true', args.get('has_car') == 'true'
        users = [{**u, '_type': 'user'} for u in user_list_items(viewer_id, viewer_role, has_drivers_license=license_only,
                                                                   has_car=car_only)]
        # Anbieter-Konten mit Nutzerkonto (Shadow-Owner) erscheinen ueber ihr Nutzerkonto -- sonst zwei Karten fuer eine Person
        owners = [{**o, '_type': 'owner'} for o in owner_list_items(viewer_id, viewer_role, has_drivers_license=license_only,
                                                                     has_car=car_only, with_equipment=False)
                  if not o.get('linked_user_id')]   # ohne verschachtelte Anzeigen: die Liste zeigt sie nie (F141)
        people = users + owners
        visible = copy.deepcopy(people)
        if viewer_role != 'admin':
            sanitize_persons_in_payload(visible, viewer_id, viewer_role)

        q = ' '.join(fold(args.get('q') or '').split())[:80]
        state = (args.get('state') or '').strip()[:60]
        skill = (args.get('skill') or '').strip()[:80]
        category = args.get('category', type=int)
        day = (args.get('day') or '')[:10]

        # Auswahl fuer den Skill-Filter: alle sichtbaren Skills, passend zur gewaehlten Kategorie
        skill_options = sorted({_skill_name(s) for p in visible for s in _skills(p)
                                if _skill_name(s) and (category is None or _skill_category(s) == category)})
        hits = [i for i, p in enumerate(visible) if _matches(p, q, state, skill, category, day)]
        viewer = {'id': viewer_id, 'role': viewer_role}
        if args.get('bringt') == '1':   # Filter "Bringt Equipment mit" (2026-11-07): erst fuer alle Treffer ausrechnen, dann filtern
            _attach_brings([people[i] for i in hits], viewer)
            hits = [i for i in hits if people[i].get('brings')]

        per_page = max(1, min(args.get('per_page', PER_PAGE, type=int), MAX_PER_PAGE))
        page = max(1, args.get('page', 1, type=int))
        start = (page - 1) * per_page
        items = [people[i] for i in hits[start:start + per_page]]
        _attach_brings(items, viewer)
        return make_response({'items': items, 'total': len(hits), 'page': page, 'per_page': per_page,
                              'skills': skill_options}, 200)


api.add_resource(People, '/people')
