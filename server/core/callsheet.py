"""Dispo / Call Sheet je Drehtag (Vorbild StudioBinder/Celtx): Team mit Rolle, Ort, Zeiten, geliehenes Equipment, Notfallkontakt. Nur fuer das Team."""
from urllib.parse import quote

from core.rental_flow import label as agreement_label
from models import ProjectLocation, RentalAgreement

EQUIPMENT_STATUS = {'needed': 'offen', 'requested': 'angefragt', 'secured': 'gesichert'}


def for_day(for_dates, date_id):
    """for_dates: leer/'all' = alle Tage, sonst Komma-Liste von ProjectDate-IDs."""
    if not for_dates or str(for_dates).strip().lower() == 'all':
        return True
    return str(date_id) in {part.strip() for part in str(for_dates).split(',')}


def _name(person):
    return f'{person.firstName or ""} {person.lastName or ""}'.strip() if person else ''


def _osm(loc):
    query = ', '.join(v for v in (loc.address, loc.postal_code, loc.city) if v)
    return f'https://www.openstreetmap.org/search?query={quote(query)}' if query else None


def build_callsheet(project, day):
    dates = sorted(project.dates, key=lambda d: d.date)
    locations = project.locations
    if day.location_id:
        locations = [l for l in locations if l.id == day.location_id] or locations
    team = []
    for m in project.members:
        if (m.status or 'active') != 'active':
            continue
        team.append({'name': _name(m.user or m.owner), 'role': m.role_display or '', 'department': m.department or '',
                     'contact_person': bool(m.is_contact_person), 'user_id': m.user_id, 'owner_id': m.owner_id})
    known = {(t['user_id'], t['owner_id']) for t in team}
    open_roles = []
    for c in project.crew_needs:
        if not for_day(c.for_dates, day.id):
            continue
        if c.status == 'confirmed' and (c.user or c.owner):
            if (c.user_id, c.owner_id) in known:   # schon Mitglied: Rolle ergaenzen statt doppelt zeigen
                row = next(t for t in team if (t['user_id'], t['owner_id']) == (c.user_id, c.owner_id))
                row['role'] = row['role'] or c.role_name
                continue
            team.append({'name': _name(c.user or c.owner), 'role': c.role_name, 'department': c.department or '',
                         'contact_person': False, 'user_id': c.user_id, 'owner_id': c.owner_id,
                         'cast': c.kind == 'cast'})
        else:
            open_roles.append({'role': c.role_name, 'cast': c.kind == 'cast', 'status': c.status})
    equipment = []
    for pe in project.equipment_needs:
        if not for_day(pe.for_dates, day.id):
            continue
        ag = RentalAgreement.query.get(pe.agreement_id) if pe.agreement_id else None
        eq = pe.equipment
        equipment.append({
            'name': eq.name if eq else (pe.description or pe.category or 'Bedarf'),
            'category': pe.category or (eq.type if eq else ''),
            'status': EQUIPMENT_STATUS.get(pe.status, pe.status),
            'from': _name(ag.owner) if ag and ag.owner else '',
            'rental': agreement_label(ag) if ag else '',
            'agreement_id': ag.id if ag else None,
            'equipment_id': eq.id if eq else None,
        })
    for t in team:
        t.pop('user_id'), t.pop('owner_id')
    return {
        'project': {'id': project.id, 'title': project.title, 'genre': project.genre or '', 'tagline': project.tagline or ''},
        'day': {'id': day.id, 'date': day.date.isoformat(), 'label': day.label or '', 'number': dates.index(day) + 1,
                'of': len(dates), 'start_time': day.start_time or '', 'end_time': day.end_time or '',
                'call_time': day.call_time or '', 'meeting_point': day.meeting_point or '',
                'location_id': day.location_id, 'day_notes': day.day_notes or '',
                'emergency_contact': day.emergency_contact or ''},
        'locations': [{'id': l.id, 'name': l.name, 'address': l.address or '', 'postal_code': l.postal_code or '',
                       'city': l.city or '', 'notes': l.notes or '', 'map_url': _osm(l)} for l in locations],
        'all_locations': [{'id': l.id, 'name': l.name} for l in project.locations],
        'days': [{'id': d.id, 'date': d.date.isoformat(), 'label': d.label or ''} for d in dates],
        'team': sorted(team, key=lambda t: (not t['contact_person'], t.get('cast', False), t['department'], t['name'])),
        'open_roles': open_roles,
        'equipment': equipment,
    }


def location_belongs(project_id, location_id):
    return location_id is None or ProjectLocation.query.filter_by(id=location_id, project_id=project_id).first() is not None
