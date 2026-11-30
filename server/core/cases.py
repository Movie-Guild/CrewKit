"""Faelle im Admin-Bereich an EINER Stelle (2026-10-20): welche Fall-Arten es gibt, wer beteiligt ist, wohin Glocken fuehren,
Verlauf (interne Notiz / Rueckfrage / Antwort) und Zustaendigkeit. Vorbild Zendesk (Ticket mit internen Notizen und
oeffentlichen Antworten, Uebernehmen), GitHub (ein Verlauf je Fall), Airbnb-Konfliktloesung (Beteiligte antworten im Fall).

Vorher: Lizenz-Anfragen fuehrten in die Institution (Admin konnte nirgends entscheiden), Admin-Glocken zeigten nur auf
/admin, Schadensmeldungen erreichten Admins gar nicht, Notizen waren ein einzelnes ueberschreibbares Feld."""
from datetime import datetime

from config import db
from core.collaborators import person_keys
from core.notifications import create_notification
from models import AdminCase, CaseNote, DamageClaim, Equipment, FeedbackSubmission, Organization, Report, User

# Fall-Art -> Admin-Ansicht (URL /admin/<ansicht>/<nr>) + Bezeichnung
CASE_TYPES = {
    'org_application': ('institutions', 'Bewerbung als Institution'),
    'org_license': ('licenses', 'Lizenz-Anfrage'),
    'community_request': ('community', 'Community-Drehort-Vorschlag'),
    'damage_claim': ('damage_claims', 'Schadensfall'),
    'report': ('reports', 'Meldung'),
    'feedback': ('feedback', 'Feedback'),
    'org': ('orgs', 'Institution'),            # interne Notizen zu bestehenden Institutionen (2026-10-20)
}
# Fall-Arten, bei denen Beteiligte den Verlauf sehen und antworten koennen (Feedback/Meldungen: nur intern)
PARTY_CASES = ('org_application', 'org_license', 'community_request', 'damage_claim')
NOTE_MAX = 2000


def admin_url(case_type, case_id):
    return f'/admin/{CASE_TYPES[case_type][0]}/{case_id}'


def load(case_type, case_id):
    model = {'org_application': Organization, 'org_license': Organization, 'org': Organization, 'community_request': Equipment,
             'damage_claim': DamageClaim, 'report': Report, 'feedback': FeedbackSubmission}.get(case_type)
    return model.query.get(case_id) if model else None


def title_of(case_type, obj):
    if case_type in ('org_application', 'org_license', 'org'):
        return obj.name
    if case_type == 'community_request':
        return obj.name
    if case_type == 'damage_claim':
        from core.rental_flow import label
        return label(obj.agreement) if obj.agreement else f'Schadensfall #{obj.id}'
    if case_type == 'report':
        from core.moderation import CONTENT_CATEGORIES
        from routes.reports import REPORT_CATEGORIES
        extra = {'zuverlaessigkeit_widerspruch': 'Widerspruch Zuverlässigkeit', 'vorschaden_bestritten': 'Vorschaden bestritten'}
        return (CONTENT_CATEGORIES.get(obj.category) or REPORT_CATEGORIES.get(obj.category) or extra.get(obj.category, obj.category)) \
            + (' (Notfall)' if obj.is_emergency else '')
    if case_type == 'feedback':
        text = (obj.subject or obj.message or '').strip().replace('\n', ' ')[:70]
        return {'appeal': 'Widerspruch: ', 'contact': 'Kontakt: '}.get(obj.category, '') + text
    return f'#{getattr(obj, "id", "?")}'


# --- Beteiligte -----------------------------------------------------------------------------

def is_party(case_type, obj, identity):
    """Darf diese Person den Fall (Teil 'parties') sehen und antworten? Admins laufen ueber die Admin-Endpoints."""
    if not obj or not identity or identity.get('role') not in ('user', 'owner'):
        return False
    keys = person_keys(identity.get('role'), identity.get('id'))
    if case_type == 'org_application':
        return (obj.created_by_type, obj.created_by_id) in keys
    if case_type == 'org_license':
        from core.orgs import is_admin as org_admin
        return obj.status == 'active' and org_admin(obj, identity)
    if case_type == 'community_request':
        from core.identity import can_manage_equipment
        return can_manage_equipment(identity, obj)
    if case_type == 'damage_claim':
        from core.identity import agreement_parties
        return bool(obj.agreement) and any(agreement_parties(identity, obj.agreement))
    return False


def party_url(case_type, obj):
    if case_type == 'org_application':
        return '/institutionen'
    if case_type == 'org_license':
        return f'/org/{obj.slug}?tab=einstellungen#lizenz'
    if case_type == 'community_request':
        return f'/equipment/{obj.id}'
    if case_type == 'damage_claim':
        return f'/handle/agreements/{obj.agreement_id}'
    return '/'


def notify_parties(case_type, obj, title, body):
    url = party_url(case_type, obj)
    if case_type == 'org_application':
        create_notification(obj.created_by_id, obj.created_by_type, title, body, notif_type='action', action_url=url, action_label='Ansehen')
    elif case_type == 'org_license':
        from core.orgs import notify_managers
        notify_managers(obj, title, body, url)
    elif case_type == 'community_request':
        create_notification(obj.owner_id, 'owner', title, body, notif_type='action', action_url=url, action_label='Ansehen')
    elif case_type == 'damage_claim' and obj.agreement:
        from core.rental_flow import notify_party
        for side in ('user', 'owner'):
            notify_party(obj.agreement, side, title, body, url=url)


def notify_admins(title, body, url, *, only=None):
    """Glocke an alle Admins (oder nur an die zustaendige Person). Immer mit genauem Ziel im Admin-Bereich."""
    admins = [User.query.get(only)] if only else User.query.filter_by(is_admin=True).all()
    for admin in admins:
        if admin and admin.is_admin:
            create_notification(admin.id, 'user', title, body, notif_type='action', action_url=url, action_label='Öffnen')


def announce(case_type, case_id, title, body):
    """Neuer Fall: alle Admins bekommen eine Glocke mit Direktlink."""
    notify_admins(title, body, admin_url(case_type, case_id))


# --- Verlauf und Zustaendigkeit ---------------------------------------------------------------

def case_row(case_type, case_id, create=True):
    row = AdminCase.query.filter_by(case_type=case_type, case_id=case_id).first()
    if not row and create:
        row = AdminCase(case_type=case_type, case_id=case_id)
        db.session.add(row)
    return row


def _author_name(note):
    if note.author_type == 'system':
        return 'CrewKit'
    if note.author_type == 'admin':
        return 'Moderation'
    from models import EquipmentOwner
    person = (EquipmentOwner if note.author_type == 'owner' else User).query.get(note.author_id) if note.author_id else None
    return f'{person.firstName or ""} {person.lastName or ""}'.strip() if person else 'Beteiligte Person'


def note_dict(note, *, for_admin):
    d = {'id': note.id, 'author': _author_name(note), 'author_type': note.author_type, 'body': note.body,
         'visibility': note.visibility, 'created_at': note.created_at.isoformat() + 'Z'}
    if for_admin and note.author_type == 'admin' and note.author_id:
        admin = User.query.get(note.author_id)
        d['admin_name'] = f'{admin.firstName} {admin.lastName}'.strip() if admin else f'Admin #{note.author_id}'
    return d


def notes_for(case_type, case_id, *, for_admin):
    q = CaseNote.query.filter_by(case_type=case_type, case_id=case_id)
    if not for_admin:
        q = q.filter_by(visibility='parties')
    return [note_dict(n, for_admin=for_admin) for n in q.order_by(CaseNote.created_at, CaseNote.id).all()]


def clean_body(text):
    body = text.strip() if isinstance(text, str) else ''   # Zahl/Liste/Objekt: wie leer (400) statt AttributeError (500), F231
    if not body:
        return None, 'Bitte einen Text eingeben'
    if len(body) > NOTE_MAX:
        return None, f'Höchstens {NOTE_MAX} Zeichen'
    return body, None


def add_note(case_type, case_id, author_type, author_id, body, visibility='internal', *, obj=None, ask=False):
    """Eintrag im Verlauf. Admin + visibility 'parties' = Rueckfrage/Nachricht an die Beteiligten (Glocke, Fall wartet).
    Antwort einer beteiligten Person = Glocke an die zustaendige Person (oder alle Admins), Fall wartet nicht mehr."""
    now = datetime.utcnow()
    note = CaseNote(case_type=case_type, case_id=case_id, author_type=author_type, author_id=author_id,
                    body=body, visibility=visibility, created_at=now)
    db.session.add(note)
    row = case_row(case_type, case_id)
    row.last_activity_at = now
    obj = obj or load(case_type, case_id)
    label = CASE_TYPES[case_type][1]
    if author_type == 'admin' and visibility == 'parties' and obj is not None:
        if ask:
            row.waiting_on = 'parties'
        notify_parties(case_type, obj, f'Rückfrage der Moderation: {label}' if ask else f'Nachricht der Moderation: {label}',
                       f'{title_of(case_type, obj)}: {body[:300]}')
    elif author_type in ('user', 'owner'):
        row.waiting_on = None
        notify_admins(f'Antwort im Fall: {label}', f'{title_of(case_type, obj)}: {body[:200]}',
                      admin_url(case_type, case_id), only=row.assigned_admin_id)
    return note


def system_note(case_type, case_id, body, visibility='internal'):
    """Ereignis im Verlauf (Entscheidung, Uebernahme ...), ohne Glocke."""
    db.session.add(CaseNote(case_type=case_type, case_id=case_id, author_type='system', author_id=None,
                            body=body, visibility=visibility, created_at=datetime.utcnow()))
    row = case_row(case_type, case_id)
    row.last_activity_at = datetime.utcnow()
    if visibility == 'parties':
        row.waiting_on = None


def close(case_type, case_id, text, *, visible_to_parties=True):
    """Entscheidung festhalten: Verlauf-Eintrag, Zustaendigkeit bleibt (wer entschieden hat), Fall wartet nicht mehr."""
    system_note(case_type, case_id, text, 'parties' if visible_to_parties and case_type in PARTY_CASES else 'internal')


def case_meta(case_type, case_id):
    row = case_row(case_type, case_id, create=False)
    assignee = User.query.get(row.assigned_admin_id) if row and row.assigned_admin_id else None
    return {
        'assigned_admin_id': row.assigned_admin_id if row else None,
        'assigned_admin_name': f'{assignee.firstName} {assignee.lastName}'.strip() if assignee else None,
        'waiting_on': row.waiting_on if row else None,
        'last_activity_at': row.last_activity_at.isoformat() + 'Z' if row and row.last_activity_at else None,
    }


# --- Offene Aufgaben (Uebersicht) ---------------------------------------------------------------

def _requested_at(eq):
    import json
    try:
        text = (json.loads(eq.community_request or '{}').get('requested_at') or '').rstrip('Z')
        return datetime.fromisoformat(text) if text else eq.listed_at
    except ValueError:
        return eq.listed_at


def open_items():
    """Alle offenen Faelle aller Arten, dringende zuerst, dann die aeltesten (Vorbild Moderations-Warteschlange)."""
    items = []
    def add(case_type, obj, created, urgent=False):
        meta = case_meta(case_type, obj.id)
        items.append({'case_type': case_type, 'case_id': obj.id, 'label': CASE_TYPES[case_type][1],
                      'title': title_of(case_type, obj), 'created_at': created.isoformat() + 'Z' if created else None,
                      'urgent': bool(urgent), 'url': admin_url(case_type, obj.id), **meta})
    for o in Organization.query.filter(Organization.status == 'pending', Organization.application.isnot(None)).all():
        add('org_application', o, o.created_at)
    for o in Organization.query.filter(Organization.status == 'active', Organization.plan != 'pro',
                                       Organization.plan_requested_at.isnot(None), Organization.plan_review_status.is_(None)).all():
        add('org_license', o, o.plan_requested_at)
    for e in Equipment.query.filter_by(community_status='pending').all():
        add('community_request', e, _requested_at(e))
    for c in DamageClaim.query.filter(DamageClaim.status.in_(('reported', 'under_review'))).all():
        add('damage_claim', c, c.created_at)
    for r in Report.query.filter(Report.status.in_(('pending', 'investigating'))).all():
        add('report', r, r.created_at, urgent=r.is_emergency)
    for f in FeedbackSubmission.query.filter_by(status='open').all():
        add('feedback', f, f.created_at)
    # Ohne eigenen Fall-Verlauf: Wiki-Vorschlaege und Wert-Pruefung (2026-10-20), je eine Sammel-Zeile
    from models import CommunityEdit
    edits = CommunityEdit.query.filter_by(status='open').order_by(CommunityEdit.id).all()
    if edits:
        items.append({'case_type': 'community_edit', 'case_id': 0, 'label': 'Community-Vorschläge', 'title': f'{len(edits)} offene Änderung(en) an Community-Orten',
                      'created_at': edits[0].created_at.isoformat() + 'Z' if getattr(edits[0], 'created_at', None) else None, 'urgent': False,
                      'url': '/admin/community_edits', 'assigned_admin_id': None, 'assigned_admin_name': None, 'waiting_on': None, 'last_activity_at': None})
    review = Equipment.query.filter(Equipment.is_active.is_(True), Equipment.value_status.in_(('needs_review', 'manual_required'))).count()
    if review:
        items.append({'case_type': 'value_review', 'case_id': 0, 'label': 'Wert prüfen', 'title': f'{review} Anzeige(n) mit ungeprüftem Wert',
                      'created_at': None, 'urgent': False, 'url': '/admin/equipment', 'assigned_admin_id': None, 'assigned_admin_name': None,
                      'waiting_on': None, 'last_activity_at': None})
    # Rueckfrage offen = wartet auf andere -> nach hinten; sonst dringend, dann aelteste zuerst
    items.sort(key=lambda i: (not i['urgent'], i['waiting_on'] == 'parties', i['created_at'] or ''))
    return items


# --- Einmalig: alte Admin-Glocken auf den Fall umbiegen (2026-10-20) ---------------------------
LINKS_RUN = 'admin_case_links_2026_10_20'


def fix_old_admin_links(log=print):
    """Glocken von vor dem 20.10. zeigten auf /admin oder (Lizenz) in die Institution. Ziel jetzt: der Fall selbst."""
    import re
    from sqlalchemy.exc import IntegrityError
    from models import MaintenanceRun, SystemNotification
    try:
        db.session.add(MaintenanceRun(name=LINKS_RUN))
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return 0
    admin_ids = [u.id for u in User.query.filter_by(is_admin=True).all()]
    if not admin_ids:
        return 0
    orgs = Organization.query.all()

    def org_by_prefix(body):
        hits = [o for o in orgs if (body or '').startswith(f'{o.name} (')]
        return max(hits, key=lambda o: len(o.name)) if hits else None

    fixed = 0
    rows = SystemNotification.query.filter(SystemNotification.recipient_type == 'user',
                                           SystemNotification.recipient_id.in_(admin_ids)).all()
    for n in rows:
        url = None
        if 'Lizenz-Anfrage' in (n.title or '') and (n.action_url or '').startswith('/org/'):
            org = org_by_prefix(n.body)
            url = admin_url('org_license', org.id) if org else '/admin/licenses'
        elif 'Neue Bewerbung als Institution' in (n.title or '') and n.action_url == '/admin':
            org = org_by_prefix(n.body)
            url = admin_url('org_application', org.id) if org else '/admin/institutions'
        elif 'Community vorgeschlagen' in (n.title or '') and n.action_url == '/admin':
            m = re.search(r'„(.+?)“', n.body or '')
            eq = Equipment.query.filter(Equipment.name == m.group(1), Equipment.community_request.isnot(None)).first() if m else None
            url = admin_url('community_request', eq.id) if eq else '/admin/community'
        elif (n.title or '').startswith('🚨 Notfall-Meldung #') and n.action_url == '/admin':
            m = re.search(r'#(\d+)', n.title)
            url = admin_url('report', int(m.group(1))) if m else '/admin/reports'
        if url and url != n.action_url:
            n.action_url, n.action_label = url, 'Öffnen'
            fixed += 1
    db.session.commit()
    if fixed:
        log(f'{fixed} alte Admin-Glocken auf den Fall umgestellt')
    return fixed
