"""Kalender-Abo "Meine Drehtage" (2026-11-04, Fahrplan I22): die Drehtage aller Projekte, in denen ich im Team bin, als iCal-Link
(offener Standard RFC 5545, keine Fremd-Bibliothek) fuer Handy-Kalender (Apple, Google, Thunderbird ...).

Sicherheit:
  - Der Link enthaelt einen zufaelligen Schluessel (32 Byte). Gespeichert wird nur der SHA-256-Hash (CalendarFeedToken) -- der Link wird
    genau einmal angezeigt, ein Datenbank-Leck gibt keinen Zugang. Neu erzeugen macht den alten Link sofort ungueltig, Abschalten loescht ihn.
  - Wer zum Team gehoert, bestimmt dieselbe Regel wie die Dispo (get_project_permission: Ersteller:in oder zugesagtes Mitglied, auch ueber das
    verknuepfte zweite Konto). Eingeladene, Abgelehnte, Entfernte, geloeschte/abgesagte Projekte: nicht drin. Plattform-Admins kommen NICHT automatisch hinein.
  - Inhalt bewusst knapp, weil Kalender-Dienste (z. B. Google) den Link auf ihren eigenen Servern abrufen und speichern: Projekt + Tag, Uhrzeit,
    Treffpunkt/Drehort-Name + Stadt (KEINE Strasse), Link zur Dispo (die nur mit Anmeldung aufgeht). Nie: Team-Namen, Notfallkontakt, Tages-Notizen,
    Telefon, E-Mail, Equipment.
  - Konten, die gesperrt, geloescht oder anonymisiert sind, bekommen "Nicht gefunden" (wie ein falscher Schluessel).
Zeiten ohne Zeitzone ("schwebend"): der Kalender zeigt sie in der Zeitzone des Geraets -- fuer Dreharbeiten in Deutschland richtig, ohne VTIMEZONE.
"""
import hashlib
import re
import secrets
from datetime import datetime, time, timedelta

from sqlalchemy import or_, select

from config import db
from core.collaborators import person_keys
from core.ical import _fold, escape_text as _esc
from core.project_access import get_project_permission
from core.restrictions import account_is_locked
from models import CalendarFeedToken, Project, ProjectDate, ProjectMember, User

PAST_DAYS = 30           # aeltere Drehtage bleiben weg (kleine Datei, nichts Altes im Kalender)
MAX_EVENTS = 400
TOUCH_EVERY = timedelta(hours=1)   # "zuletzt abgerufen" hoechstens stuendlich schreiben (Kalender-Apps fragen oft)
_HHMM = re.compile(r'^([01]?\d|2[0-3]):([0-5]\d)$')


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def rotate(user):
    """Neuen Schluessel erzeugen (der alte ist sofort ungueltig). Gibt den Klartext zurueck -- nur dieses eine Mal."""
    token = secrets.token_urlsafe(32)
    row = CalendarFeedToken.query.filter_by(user_id=user.id).first()
    if row is None:
        row = CalendarFeedToken(user_id=user.id, token_hash=_hash(token))
        db.session.add(row)
    else:
        row.token_hash, row.created_at, row.last_used_at = _hash(token), datetime.utcnow(), None
    db.session.commit()
    return token


def revoke(user_id, commit=True):
    CalendarFeedToken.query.filter_by(user_id=user_id).delete(synchronize_session=False)
    if commit:
        db.session.commit()


def status(user_id):
    row = CalendarFeedToken.query.filter_by(user_id=user_id).first()
    if row is None:
        return {'active': False, 'created_at': None, 'last_used_at': None}
    return {'active': True, 'created_at': row.created_at.isoformat() + 'Z',
            'last_used_at': row.last_used_at.isoformat() + 'Z' if row.last_used_at else None}


def user_for_token(token):
    """Konto zum Schluessel oder None (falscher Schluessel, Konto gesperrt/geloescht/anonymisiert)."""
    token = str(token or '')
    if not 20 <= len(token) <= 100:
        return None
    row = CalendarFeedToken.query.filter_by(token_hash=_hash(token)).first()
    user = db.session.get(User, row.user_id) if row else None
    if user is None or user.anonymized_at or user.deletion_requested_at or account_is_locked(user):
        return None
    now = datetime.utcnow()
    if row.last_used_at is None or now - row.last_used_at > TOUCH_EVERY:
        row.last_used_at = now
        db.session.commit()
    return user


def team_projects(user):
    keys = person_keys('user', user.id)
    user_ids = {i for kind, i in keys if kind == 'user'}
    owner_ids = {i for kind, i in keys if kind == 'owner'}
    as_member = [ProjectMember.user_id.in_(user_ids)] + ([ProjectMember.owner_id.in_(owner_ids)] if owner_ids else [])
    as_creator = [Project.user_id.in_(user_ids)] + ([Project.owner_id.in_(owner_ids)] if owner_ids else [])
    mine = or_(*as_creator, Project.id.in_(select(ProjectMember.project_id).where(or_(*as_member))))
    rows = Project.query.filter(mine, or_(Project.status.is_(None), Project.status.notin_(('deleted', 'cancelled')))).all()
    return [p for p in rows if get_project_permission(p, user.id, 'user') is not None]


def _hhmm(value):
    match = _HHMM.match(str(value or '').strip())
    return time(int(match.group(1)), int(match.group(2))) if match else None


def _place(project, day):
    """Kurzer Ort: Treffpunkt, sonst Name + Stadt des Drehorts (nie die Strasse)."""
    if (day.meeting_point or '').strip():
        return day.meeting_point.strip()[:120]
    places = [loc for loc in project.locations if loc.id == day.location_id] or (project.locations if len(project.locations) == 1 else [])
    if not places:
        return ''
    loc = places[0]
    return ', '.join(part.strip() for part in (loc.name, loc.city) if (part or '').strip())[:120]


def build_feed(user, frontend_url):
    stamp = datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')
    lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//CrewKit//Drehtage//DE', 'CALSCALE:GREGORIAN',
             _fold('X-WR-CALNAME:CrewKit – Meine Drehtage'), 'REFRESH-INTERVAL;VALUE=DURATION:PT6H', 'X-PUBLISHED-TTL:PT6H']
    oldest = (datetime.utcnow() - timedelta(days=PAST_DAYS)).date()
    events = []
    for project in team_projects(user):
        days = sorted(project.dates, key=lambda d: (d.date, d.id))
        for number, day in enumerate(days, start=1):
            if day.date >= oldest:
                events.append((day.date, project, day, number))
    events.sort(key=lambda e: (e[0], e[1].id, e[3]))
    for date_, project, day, number in events[:MAX_EVENTS]:
        start_t = _hhmm(day.call_time) or _hhmm(day.start_time)
        end_t = _hhmm(day.end_time)
        lines += ['BEGIN:VEVENT', f'UID:crewkit-day-{day.id}@crewkit', f'DTSTAMP:{stamp}']
        if start_t:
            start = datetime.combine(date_, start_t)
            end = datetime.combine(date_, end_t) if end_t and end_t > start_t else start + timedelta(hours=1)
            lines += [f'DTSTART:{start.strftime("%Y%m%dT%H%M%S")}', f'DTEND:{end.strftime("%Y%m%dT%H%M%S")}']
        else:
            lines += [f'DTSTART;VALUE=DATE:{date_.strftime("%Y%m%d")}', f'DTEND;VALUE=DATE:{(date_ + timedelta(days=1)).strftime("%Y%m%d")}']
        lines.append(_fold('SUMMARY:' + _esc(f'{project.title or "Projekt"} – {(day.label or "").strip() or f"Drehtag {number}"}')))
        place = _place(project, day)
        if place:
            lines.append(_fold('LOCATION:' + _esc(place)))
        info = []
        if _hhmm(day.call_time):
            info.append(f'Treffen am Set: {day.call_time.strip()}')
        info.append(f'Dispo (nur mit Anmeldung): {frontend_url}/project/{project.id}/dispo/{day.id}')
        lines += [_fold('DESCRIPTION:' + _esc('\n'.join(info))), 'END:VEVENT']
    lines.append('END:VCALENDAR')
    return '\r\n'.join(lines) + '\r\n'
