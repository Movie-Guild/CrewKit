"""Erlaubte Felder + Pruefregeln fuer Projekt-Eingaben (Umbau Projekte, Schritt 1, 2026-10-04).

Vorher uebernahmen mehrere PATCH-Endpoints JEDES Attribut, das das Modell kennt
(`for key in data: setattr(...)`). Damit konnte z. B. ein Editor eine Crew-Position per
`project_id` in ein fremdes Projekt verschieben. Jetzt: feste Erlaubt-Listen, Werte geprueft.

Jede `clean_*`-Funktion gibt (werte_dict, fehlertext) zurueck; fehlertext ist None, wenn
alles passt. Unbekannte Felder werden still ignoriert (alte Frontends schicken mehr mit).
"""
import re
from datetime import datetime

from core.uploads import is_own_image_url
from core.inputs import clean_text, record_id

# 'post' = In Postproduktion (2026-10-28). Texte: client/src/data/projectStatus.js
PROJECT_STATUSES = ('planning', 'active', 'post', 'completed', 'cancelled')
PROJECT_PRIVACY = ('public', 'members', 'collaborators', 'private')
ACCENT_COLORS = ('cyan', 'amber', 'magenta')          # wie ACCENTS in ProjectCard.jsx
NEED_STATUSES = ('needed', 'requested', 'secured')
CREW_STATUSES = ('needed', 'requested', 'confirmed', 'secured')
PERMISSION_LEVELS = ('admin', 'editor', 'collaborator')
# Bereiche im Team (Umbau Projekte Schritt 3) -- gleiche Liste in client/src/data/departments.js
DEPARTMENTS = ('cast', 'regie', 'produktion', 'kamera', 'licht', 'ton', 'ausstattung',
               'kostuem_maske', 'post', 'sonstiges')
CREW_KINDS = ('crew', 'cast')
LINK_TYPES = ('vimeo', 'youtube', 'drive', 'script', 'other')
PUBLIC_LINK_TYPES = ('vimeo', 'youtube')   # Teaser/Trailer -- ohne Angabe oeffentlich

_TIME_RE = re.compile(r'^([01]\d|2[0-3]):[0-5]\d$')
_URL_RE = re.compile(r'^https?://[^\s<>"]+$', re.IGNORECASE)


def _text(value, max_len, *, required=False, name='Feld'):
    if value is None:
        return (None, f'{name} fehlt') if required else (None, None)
    if not isinstance(value, str):
        return None, f'{name}: ungültiger Wert'
    value = value.strip()
    if required and not value:
        return None, f'{name} darf nicht leer sein'
    if len(value) > max_len:
        return None, f'{name} ist zu lang (max. {max_len} Zeichen)'
    return value, None


def _choice(value, allowed, name):
    if value not in allowed:
        return None, f'{name}: ungültiger Wert'
    return value, None


def _date(value, name='Datum'):
    try:
        day = datetime.strptime(value, '%Y-%m-%d').date()
    except (TypeError, ValueError):
        return None, f'{name} bitte im Format JJJJ-MM-TT'
    if not 1990 <= day.year <= datetime.utcnow().year + 10:   # "1900-01-01" und "9999-12-31" sind Tippfehler (2026-11-04)
        return None, f'{name}: bitte ein Datum zwischen 1990 und {datetime.utcnow().year + 10}'
    return day, None


def _time(value, name):
    if value in (None, ''):
        return None, None
    if not isinstance(value, str) or not _TIME_RE.match(value):
        return None, f'{name} bitte als HH:MM'
    return value, None


def valid_cover_url(value):
    # Titelbild UND Galerie-Bilder nur aus dem EIGENEN Upload -- fremde Bild-URLs wuerden die IP-Adressen
    # aller Betrachter an Dritte weitergeben. Bis 2026-10-16 ging hier noch jede Domain vor '/uploads/project/'
    # durch (z. B. https://fremde-seite.de/uploads/project/x.png); jetzt die gemeinsame Pruefung in core/uploads.py.
    return is_own_image_url(value)


def valid_link_url(value):
    return isinstance(value, str) and bool(_URL_RE.match(value.strip())) and len(value) <= 1000


def _flag(value):
    return bool(value), None


def _apply(data, spec):
    """spec: {feld: pruefer(wert) -> (wert, fehler)}. Nur Felder, die in data stehen."""
    out = {}
    for field, check in spec.items():
        if field in data:
            value, error = check(data[field])
            if error:
                return None, error
            out[field] = value
    return out, None


def clean_project(data, *, creating=False):
    spec = {
        'title': lambda v: _text(v, 150, required=True, name='Titel'),
        'tagline': lambda v: _text(v, 160, name='Aufmacher'),
        'description': lambda v: _text(v, 10000, name='Beschreibung'),
        'genre': lambda v: _text(v, 80, name='Genre'),
        'creator_role': lambda v: _text(v, 80, name='Eigene Rolle'),
        'tags': lambda v: _text(v, 300, name='Tags'),
        'status': lambda v: _choice(v, PROJECT_STATUSES, 'Status'),
        'privacy': lambda v: _choice(v, PROJECT_PRIVACY, 'Sichtbarkeit'),
        'accent_color': lambda v: _choice(v, ACCENT_COLORS, 'Farbe'),
        'cover_image': lambda v: ((v or None), None) if valid_cover_url(v)
        else (None, 'Titelbild bitte über „Bild hochladen“ hinzufügen'),
        'result_description': lambda v: _text(v, 5000, name='Ergebnis'),
        # null/'' = Link entfernen (vorher: None.strip() -> AttributeError, 500; Feld-Sonde 6.11.2026)
        'result_video_url': lambda v: (None, None) if v in ('', None)
        else ((v.strip(), None) if valid_link_url(v) else (None, 'Link zum Film bitte mit http:// oder https://')),
        'is_published': _flag,
    }
    if creating and 'title' not in data:
        return None, 'Titel fehlt'
    return _apply(data, spec)


def clean_date(data, *, creating=False):
    if creating and not data.get('date'):
        return None, 'Datum fehlt'
    return _apply(data, {
        'date': _date,
        'label': lambda v: _text(v, 80, name='Bezeichnung'),
        'start_time': lambda v: _time(v, 'Startzeit'),
        'end_time': lambda v: _time(v, 'Endzeit'),
        # Dispo (2026-10-19); location_id prueft die Route (muss zum Projekt gehoeren)
        'call_time': lambda v: _time(v, 'Treffzeit'),
        'meeting_point': lambda v: _text(v, 200, name='Treffpunkt'),
        'day_notes': lambda v: _text(v, 1500, name='Ablauf/Hinweise'),
        'emergency_contact': lambda v: _text(v, 200, name='Notfallkontakt'),
        'location_id': lambda v: (None, None) if v in (None, '') else ((record_id(v), None) if record_id(v) else (None, 'Drehort ungültig')),   # F198: "²" gab ValueError (500)
    })


def clean_location(data, *, creating=False):
    spec = {
        'name': lambda v: _text(v, 120, required=True, name='Name des Drehorts'),
        'address': lambda v: _text(v, 200, name='Adresse'),
        'postal_code': lambda v: _text(v, 10, name='PLZ'),
        'city': lambda v: _text(v, 120, name='Stadt'),
        'state': lambda v: _text(v, 80, name='Bundesland'),
        'notes': lambda v: _text(v, 1000, name='Notizen'),
    }
    if creating and not clean_text(data.get('name')):
        return None, 'Name des Drehorts fehlt'
    return _apply(data, spec)


def clean_link(data, *, creating=False):
    if creating and 'url' not in data:
        return None, 'Link fehlt'
    return _apply(data, {
        'url': lambda v: (v.strip(), None) if valid_link_url(v)
        else (None, 'Link bitte mit http:// oder https://'),
        'label': lambda v: _text(v, 120, name='Bezeichnung'),
        'link_type': lambda v: _choice(v or 'other', LINK_TYPES, 'Link-Typ'),
        'is_public': _flag,
    })


def clean_image(data, *, creating=False):
    if creating and not data.get('image_url'):
        return None, 'Bild fehlt'
    return _apply(data, {
        'image_url': lambda v: (v, None) if v and valid_cover_url(v)
        else (None, 'Bilder bitte über „Bild hochladen“ hinzufügen'),
        'caption': lambda v: _text(v, 80, name='Bildunterschrift'),
        'is_public': _flag,
    })


def clean_equipment_need(data):
    return _apply(data, {
        'description': lambda v: _text(v, 500, name='Beschreibung'),
        'category': lambda v: _text(v, 80, name='Kategorie'),
        'location_hint': lambda v: _text(v, 200, name='Ort-Hinweis'),
        'status': lambda v: _choice(v, NEED_STATUSES, 'Status'),
        'for_dates': lambda v: _text(v, 200, name='Drehtage'),
    })


def _optional_choice(allowed, name):
    return lambda v: (None, None) if v in (None, '') else _choice(v, allowed, name)


def clean_crew_need(data):
    return _apply(data, {
        'role_name': lambda v: _text(v, 80, required=True, name='Rolle'),
        'status': lambda v: _choice(v, CREW_STATUSES, 'Status'),
        'for_dates': lambda v: _text(v, 200, name='Drehtage'),
        'kind': lambda v: _choice(v or 'crew', CREW_KINDS, 'Art'),
        'department': _optional_choice(DEPARTMENTS, 'Bereich'),
        'description': lambda v: _text(v, 300, name='Beschreibung'),
    })


def clean_member(data):
    return _apply(data, {
        'role_display': lambda v: _text(v, 80, name='Funktion'),
        'permission_level': lambda v: _choice(v or 'collaborator', PERMISSION_LEVELS, 'Rechte'),
        'department': _optional_choice(DEPARTMENTS, 'Bereich'),
        'is_contact_person': lambda v: (bool(v), None),
    })
