"""Moderation von Nachrichten, Team-Chat und Kommentaren (Konzept 2026-10-05,
CREWKIT_PROJEKTAUFBAU.md Abschnitt 9). EINE Stelle fuer die Regeln; Endpoints in
routes/reports.py (Melden) und routes/admin.py (Pruefen/Entscheiden).

Grundsaetze (Entscheidung des Nutzers, rechtliche Einordnung siehe Doku):
  - Die Plattform liest NICHT mit. Admins sehen Inhalte nur, wenn ein Mitglied aktiv meldet --
    und dann nur den eingefrorenen Beweis-Ausschnitt: die gemeldete Nachricht plus je 5
    davor/danach, die die meldende Person ohnehin sehen konnte (sie gibt also ihre EIGENE
    Unterhaltung weiter, wie bei WhatsApp/Messenger -- das bleibt auch mit spaeterer
    Ende-zu-Ende-Verschluesselung moeglich, dann liefert das Geraet den Ausschnitt).
  - Mehr Zusammenhang (10/10) nur, wenn ein Admin fragt UND die meldende Person zustimmt.
  - Ab 3 unabhaengigen meldenden PERSONEN (beide Konten = eine Person) wird ein Inhalt
    vorlaeufig ausgeblendet -- nie automatisch gesperrt, das entscheidet immer ein Mensch.
  - Notfall-Kategorien (Bedrohung, Minderjaehrige): sofort Glocke + E-Mail an die
    Moderation (Pflicht zur Meldung an das BKA bei Gefahr fuer Leib/Leben, Art. 18 DSA).
  - Ausschnitte und Snapshots werden 90 Tage nach Abschluss automatisch geloescht (maintenance).
"""
import json
from datetime import datetime, timedelta

from config import db
from sqlalchemy import or_
from core.collaborators import canonical_key, person_keys
from core.mail import CONTACT_EMAIL, send_email
from core.notifications import create_notification
from models import EquipmentOwner, Message, Project, ProjectChannel, ProjectChatMessage, ProjectComment, Report, User
from core.timefmt import utc_iso

CONTENT_KINDS = ('direct', 'team_chat', 'comment')
WINDOW = 5
EXPANDED_WINDOW = 10
HIDE_THRESHOLD = 3
EVIDENCE_RETENTION_DAYS = 90
# Zusaetzliche Kategorien fuer Inhalte (die bestehenden aus routes/reports.py gelten weiter)
CONTENT_CATEGORIES = {
    'harassment': 'Belästigung',
    'fraud': 'Betrug / Täuschung',
    'threat': 'Bedrohung / Gefahr für Leib und Leben',
    'minors': 'Gefährdung von Minderjährigen',
    'spam': 'Spam / Phishing / fremde Bezahlseite',
    'hate': 'Hass / Hetze / Diskriminierung',
    'inappropriate_behavior': 'Unangemessenes Verhalten',
    'other': 'Sonstiges',
}
EMERGENCY_CATEGORIES = ('threat', 'minors')


# --- Inhalte laden / Sichtbarkeit -----------------------------------------------------

def load_item(kind, item_id):
    model = {'direct': Message, 'team_chat': ProjectChatMessage, 'comment': ProjectComment}.get(kind)
    return model.query.get(item_id) if model and item_id else None


def author_key(kind, item):
    """(art, id) der Person, die den Inhalt geschrieben hat."""
    if kind == 'direct':
        return ('owner' if item.user_type == 'owner' else 'user', item.sender_id)
    return ('user', item.user_id) if item.user_id else ('owner', item.owner_id)


def _identity_keys(identity):
    role = identity.get('role')
    return person_keys('user' if role == 'admin' else role, identity.get('id'))


def can_reporter_see(kind, item, identity):
    """Darf diese Person den Inhalt sehen? Nur dann darf sie ihn melden -- und nur das,
    was sie sieht, landet im Ausschnitt."""
    if kind == 'direct':
        from core.thread_access import my_participant   # auch ueber das verknuepfte Konto
        return my_participant(item.thread_id, identity) is not None
    if kind == 'team_chat':
        from routes.project_chat import can_see_channel, team_role  # spaet importiert (Zyklus)
        channel = ProjectChannel.query.get(item.channel_id)
        keys = _identity_keys(identity)
        role = team_role(channel.project, keys) if channel else None
        return bool(role and can_see_channel(channel, role, keys))
    if kind == 'comment':
        from core.project_access import project_access
        project = Project.query.get(item.project_id)
        return bool(project and project_access(project, identity.get('id'), identity.get('role')))
    return False


def moderation_state(item):
    if getattr(item, 'removed_by_moderation_at', None):
        return 'removed'
    if getattr(item, 'hidden_by_reports_at', None):
        return 'hidden'
    return None


# --- Beweis-Ausschnitt ----------------------------------------------------------------

def _name(kind, pid):
    person = EquipmentOwner.query.get(pid) if kind == 'owner' else User.query.get(pid)
    return f'{person.firstName} {person.lastName}'.strip() if person else 'Unbekannt'


def build_evidence(kind, item, window, reporter_keys):
    """Eingefrorener Ausschnitt um den gemeldeten Inhalt herum (Liste von Eintraegen)."""
    if kind == 'direct':
        rows = Message.query.filter_by(thread_id=item.thread_id).order_by(Message.created_at, Message.id).all()
        context = 'Private Nachricht'
    elif kind == 'team_chat':
        rows = ProjectChatMessage.query.filter_by(channel_id=item.channel_id).order_by(ProjectChatMessage.id).all()
        channel = ProjectChannel.query.get(item.channel_id)
        context = f'Team-Chat #{channel.name} – Projekt „{channel.project.title}“' if channel else 'Team-Chat'
    else:
        rows = [item]
        project = Project.query.get(item.project_id)
        context = f'Kommentar zu „{project.title}“' if project else 'Kommentar'
    ids = [r.id for r in rows]
    pos = ids.index(item.id) if item.id in ids else 0
    excerpt = rows[max(0, pos - window): pos + window + 1]
    reported_author = person_keys(*author_key(kind, item))
    entries = []
    for row in excerpt:
        akind, aid = author_key(kind, row)
        keys = person_keys(akind, aid)
        removed = bool(getattr(row, 'deleted_at', None) or getattr(row, 'removed_by_moderation_at', None))
        entries.append({
            'id': row.id,
            'author': _name(akind, aid),
            'role': 'gemeldet' if keys & reported_author else ('meldend' if keys & reporter_keys else 'andere'),
            'created_at': utc_iso(row.created_at),
            'content': '' if removed else (row.content or ''),
            'removed': removed,
            'reported': row.id == item.id,
        })
    return {'kind': kind, 'context': context, 'window': window, 'entries': entries}


def merge_evidence(old_json, new):
    """Erweiterung: alte (eingefrorene) Eintraege behalten -- auch wenn die Nachricht
    inzwischen geloescht wurde --, neue aus dem groesseren Fenster ergaenzen."""
    old = json.loads(old_json) if old_json else {'entries': []}
    known = {e['id']: e for e in old.get('entries', [])}
    for e in new['entries']:
        known.setdefault(e['id'], e)
    new['entries'] = sorted(known.values(), key=lambda e: (e.get('created_at') or '', e['id']))
    return new


# --- Mehrere Meldungen -> vorlaeufig ausblenden ---------------------------------------

def reports_for(kind, item_id, *, open_only=False):
    q = Report.query.filter(Report.content_kind == kind, Report.content_id == item_id)
    if open_only:
        q = q.filter(Report.status.in_(('pending', 'investigating')))
    return q.all()


def distinct_reporters(kind, item_id):
    """Anzahl verschiedener PERSONEN (beide Konten = eine Person), abgelehnte zaehlen nicht."""
    return len({canonical_key(r.reporter_type, r.reporter_id)
                for r in reports_for(kind, item_id) if r.status != 'dismissed'})


def apply_threshold(kind, item):
    if not item.hidden_by_reports_at and distinct_reporters(kind, item.id) >= HIDE_THRESHOLD:
        item.hidden_by_reports_at = datetime.utcnow()
        return True
    return False


def already_reported_by(kind, item_id, keys):
    return any((r.reporter_type, r.reporter_id) in keys for r in reports_for(kind, item_id))


# --- Notfall --------------------------------------------------------------------------

def alert_moderation(report):
    """Notfall: Glocke an alle Admins + E-Mail ans Moderations-Postfach. Bewusst OHNE
    Inhalt in der Mail -- der Ausschnitt bleibt verschluesselt im Admin-Bereich."""
    label = CONTENT_CATEGORIES.get(report.category, report.category)
    for admin in User.query.filter_by(is_admin=True).all():
        create_notification(admin.id, 'user', f'🚨 Notfall-Meldung #{report.id}',
                            f'Kategorie: {label}. Bitte sofort im Admin-Bereich prüfen (ggf. Meldung an das BKA, Art. 18 DSA).',
                            notif_type='action', action_url=f'/admin/reports/{report.id}', action_label='Prüfen')
    send_email(CONTACT_EMAIL, f'CrewKit: Notfall-Meldung #{report.id} ({label})',
               f'Es ist eine Meldung der Kategorie „{label}“ eingegangen (Meldung #{report.id}).\n\n'
               'Bitte sofort im Admin-Bereich unter „Meldungen“ prüfen. Bei Gefahr für Leib oder Leben: '
               'Meldung an das BKA (https://u-entrance.bka.de, Art. 18 DSA).\n\n'
               'Der Inhalt steht absichtlich nicht in dieser Mail.')


# --- Aufraeumen -----------------------------------------------------------------------

def purge_expired_evidence():
    """Ausschnitte UND Snapshots 90 Tage nach Abschluss loeschen (laeuft nachts; mehrfach harmlos).
    Snapshots seit 2026-10-20: vorher blieben sie fuer immer (Name, Profiltext, Bilder der gemeldeten Person) -- und seit
    die Bild-Aufraeumung Snapshot-Bilder schuetzt, haetten auch die Bilder nie geloescht werden koennen. Die Meldung selbst
    (Art, Entscheidung, Begruendung) bleibt fuer wiederholte Verstoesse."""
    cutoff = datetime.utcnow() - timedelta(days=EVIDENCE_RETENTION_DAYS)
    rows = Report.query.filter(or_(Report.evidence.isnot(None), Report.snapshot.isnot(None)),
                               Report.status.in_(('resolved', 'dismissed')), Report.resolved_at.isnot(None),
                               Report.resolved_at < cutoff).all()
    for r in rows:
        r.evidence = None
        r.snapshot = None
        r.evidence_deleted_at = r.evidence_deleted_at or datetime.utcnow()
    if rows:
        db.session.commit()
    return len(rows)
