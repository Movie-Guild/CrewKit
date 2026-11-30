"""Projekt-Rechte (Ersteller/Admin/Editor/Kollaborateur) und Projekt-Sichtbarkeit. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
from flask import g, has_request_context

from core.collaborators import collaborator_keys, person_keys
from core.identity import get_optional_viewer
from core.privacy import attach_linked_account_ids, redact_person_identity, viewer_privacy_clearance
from models import Project
# --- Ende Importe ---


def member_is_active(member):
    """Nur zugesagte Mitglieder zaehlen (Team-Modell 2026-10-04): Eingeladene/Abgelehnte haben
    keine Rechte. NULL = Altdaten von vor der Einfuehrung = aktiv."""
    return (member.status or 'active') == 'active'


def viewer_keys(viewer_id, viewer_role):
    """Alle Konten des Betrachters (Nutzer + verknuepfter Shadow-Owner), pro Request gemerkt.
    2026-10-04: vorher verglichen die Rechte-Pruefungen nur die nackte ID -- wer ueber das
    zweite Konto eingeladen wurde, galt nach dem Annehmen trotzdem nicht als Mitglied."""
    if not viewer_id or viewer_role not in ('user', 'owner', 'admin'):
        return set()
    if viewer_role == 'admin':   # Admin-Konten sind Nutzerkonten -- im Projekt zaehlt nur die eigene Mitgliedschaft
        viewer_role = 'user'
    cache = g.setdefault('_viewer_keys', {}) if has_request_context() else {}
    if (viewer_role, viewer_id) not in cache:
        cache[(viewer_role, viewer_id)] = person_keys(viewer_role, viewer_id)
    return cache[(viewer_role, viewer_id)]


def row_belongs_to(row, keys):
    """Gehoert diese Zeile (Mitglied, Crew-Rolle, Projekt ...) einer der Personen-Schluessel?"""
    return bool((row.user_id and ('user', row.user_id) in keys) or
                (row.owner_id and ('owner', row.owner_id) in keys))


def is_project_creator(project, viewer_id, viewer_role):
    return row_belongs_to(project, viewer_keys(viewer_id, viewer_role))


def viewer_membership(project, viewer_id, viewer_role):
    """Mitglieds-Zeile des Betrachters (egal welcher Status) oder None."""
    keys = viewer_keys(viewer_id, viewer_role)
    rows = [m for m in project.members if row_belongs_to(m, keys)]
    # Falls beide Konten einer Person Zeilen haben: die zugesagte zaehlt
    rows.sort(key=lambda m: not member_is_active(m))
    return rows[0] if rows else None



# --- Projekt-Berechtigungsstufen (Prinzip wie WhatsApp-Gruppen) ------------------
#   creator      -- Ersteller:in. Darf alles, inkl. Projekt loeschen. Nicht entziehbar.
#   admin        -- darf Inhalte bearbeiten UND Mitglieder/Rechte verwalten
#   editor       -- darf Inhalte bearbeiten (Termine, Orte, Crew, Aufgaben, Stammdaten)
#   collaborator -- darf nur lesen und mitreden (Kommentare, Reaktionen, Bewerbungen)
# Vorher pruefte JEDER Schreib-Endpoint nur "ist ueberhaupt Mitglied" -- damit konnte
# jedes Mitglied alles aendern und sogar andere Mitglieder entfernen.
PROJECT_EDIT_LEVELS = {'creator', 'admin', 'editor'}

PROJECT_ADMIN_LEVELS = {'creator', 'admin'}

def get_project_permission(project, viewer_id, viewer_role):
    """Berechtigungsstufe des Betrachters im Projekt, oder None wenn kein Mitglied."""
    # Plattform-Admins sind NICHT automatisch im Team (bis 2026-10-20 galten sie in jedem Projekt als Ersteller:in:
    # sahen versteckte Projekte, Dispo mit Notfallkontakt, konnten alles aendern). Moderation laeuft ueber Meldungen.
    if not viewer_id or project.status == 'deleted':   # Platzhalter (core/project_removal.py): keine Rechte mehr
        return None
    # Ersteller:in gewinnt immer -- unabhaengig davon, was in der Mitglieder-Tabelle steht
    if is_project_creator(project, viewer_id, viewer_role):
        return 'creator'
    member = viewer_membership(project, viewer_id, viewer_role)
    if member and member_is_active(member):
        return member.permission_level or 'collaborator'
    return None

def can_edit_project(project, viewer_id, viewer_role):
    """Darf Projekt-Inhalte aendern (Termine, Orte, Crew, Aufgaben, Stammdaten)."""
    return get_project_permission(project, viewer_id, viewer_role) in PROJECT_EDIT_LEVELS

def is_project_admin(project, viewer_id, viewer_role):
    """Darf zusaetzlich Mitglieder verwalten und Berechtigungen vergeben."""
    return get_project_permission(project, viewer_id, viewer_role) in PROJECT_ADMIN_LEVELS

def is_creator_member(project, member):
    """Ist dieser Mitglieds-Eintrag die Ersteller:in des Projekts?"""
    creator_keys = person_keys('user', project.user_id) | person_keys('owner', project.owner_id)
    return row_belongs_to(member, creator_keys)

def is_profile_collaborator(*, target_user_id=None, target_owner_id=None, viewer_id, viewer_role):
    """Darf dieser Betrachter die 'collaborators'-Kontaktfelder dieser Person sehen?
    Regel (manuelle Verbindung ODER Projektleitung in einem laufenden Projekt) steht in
    core/collaborators.py -- bis 2026-10-01 zaehlte hier JEDE gemeinsame Projekt-
    Mitgliedschaft, auch reines Mitlesen."""
    if viewer_role == 'admin':
        return True
    if not viewer_id:
        return False
    keys = collaborator_keys(viewer_id, viewer_role)
    return bool((target_user_id and ('user', target_user_id) in keys) or
                (target_owner_id and ('owner', target_owner_id) in keys))

# --- Oeffentlich vs. intern (Umbau Projekte Schritt 4, 2026-10-05) -------------------
# Wer ein Projekt sehen darf, bekommt eine von ZWEI Ansichten:
#   Team-Ansicht   -- zugesagte Mitglieder, Ersteller:in, Plattform-Admins: alles.
#   Plakat-Ansicht -- alle anderen (auch Eingeladene, die noch ueberlegen): genug, um
#                     Interesse zu wecken und mitzumachen, aber nichts, was Diebstahl,
#                     Stalking oder Ideenklau erleichtert:
#                     Drehtage nur als Monat + Anzahl, Drehorte nur als Stadt, nur als
#                     oeffentlich markierte Bilder/Links, keine genaue Equipment-Zuordnung.
# Begruendung im Detail: CREWKIT_PROJEKTAUFBAU.md, Abschnitt 8.2.

def is_published(project):
    return project.is_published is not False   # NULL = Altbestand = veroeffentlicht


def is_image_public(image):
    return image.is_public is not False        # NULL = Altbestand = oeffentlich


def is_link_public(link):
    if link.is_public is not None:
        return bool(link.is_public)
    return (link.link_type or 'other') in ('vimeo', 'youtube')   # Teaser ja, Drehbuch nein


def project_access(project, viewer_id, viewer_role):
    """'team' | 'public' | None (darf gar nicht sehen).
    Versteckte Projekte sieht nur das Team. Eingeladene sehen die Plakat-Ansicht auch bei
    privaten/versteckten Projekten -- sonst koennten sie gar nicht entscheiden (und die
    Einladung nicht auf der Projektseite annehmen; Fehler bis 2026-10-05)."""
    if project.status == 'deleted':   # Platzhalter eines geloeschten Projekts (core/project_removal.py)
        return None
    if get_project_permission(project, viewer_id, viewer_role) is not None:
        return 'team'
    membership = viewer_membership(project, viewer_id, viewer_role)
    if membership is not None and membership.status == 'invited':
        return 'public'
    if not is_published(project):
        return None
    if viewer_privacy_clearance(project.privacy, is_authenticated=viewer_id is not None, is_collaborator=False):
        return 'public'
    return None


def project_visible_to_current_viewer(project_id):
    """Darf der aktuelle (ggf. anonyme) Betrachter dieses Projekt ueberhaupt sehen?
    Gleiche Regel wie GET /project/<id> -- fuer die Unter-Endpoints."""
    project = Project.query.get(project_id)
    if not project:
        return False
    viewer_id, viewer_role = get_optional_viewer()
    return project_access(project, viewer_id, viewer_role) is not None


def current_viewer_is_team(project):
    viewer_id, viewer_role = get_optional_viewer()
    return project_access(project, viewer_id, viewer_role) == 'team'


def _month(d):
    return d.strftime('%Y-%m') if d else None


def _public_summaries(project):
    """Grobe, ungefaehrliche Zusammenfassung fuer die Plakat-Ansicht (auch das Team bekommt
    sie, damit Karte und Detailseite dieselben Felder nutzen koennen)."""
    days = sorted(d.date for d in project.dates if d.date)
    cities = sorted({(loc.city or '').strip() for loc in project.locations if (loc.city or '').strip()})
    return (
        {'count': len(days), 'first_month': _month(days[0]) if days else None,
         'last_month': _month(days[-1]) if days else None},
        {'count': len(project.locations), 'cities': cities},
    )


def serialize_project_for_viewer(project, viewer_id, viewer_role, *, preview_public=False, link_cache=None):
    """Zentrale Stelle fuer Projekt-Sichtbarkeit. Gibt None zurueck, wenn der Betrachter das
    Projekt nicht sehen darf; sonst die Team- oder die Plakat-Ansicht.
    preview_public: das Team schaut sich die Plakat-Ansicht an ("Als Gast ansehen").
    link_cache: Seiten-Zwischenspeicher fuer die Konto-Verknuepfung (core/loading.preload_projects liefert ihn vorbefuellt)."""
    access = project_access(project, viewer_id, viewer_role)
    if access is None:
        return None
    if preview_public:
        access = 'public'
    is_team = access == 'team'
    is_authenticated = viewer_id is not None

    data = project.to_dict()
    # Was darf ICH hier? Fertig berechnet (beide Konten beruecksichtigt), damit die
    # Oberflaeche nicht selbst IDs vergleichen muss.
    permission = get_project_permission(project, viewer_id, viewer_role)
    membership = viewer_membership(project, viewer_id, viewer_role)
    data['viewer'] = {
        'permission': permission,
        'is_creator': is_project_creator(project, viewer_id, viewer_role),
        'membership_id': membership.id if membership else None,
        'membership_status': (membership.status or 'active') if membership else None,
        'view': access,   # 'team' | 'public'
    }
    data['is_published'] = is_published(project)
    data['date_summary'], data['location_summary'] = _public_summaries(project)

    # Team-Modell: Einladungen/Absagen sieht nur die Projektleitung (und die eingeladene
    # Person selbst); oeffentlich erscheinen nur zugesagte Mitglieder. Ebenso bei offenen
    # Rollen: wer nur angefragt ist, wird nicht namentlich gezeigt.
    viewer_is_lead = permission in PROJECT_EDIT_LEVELS
    my_keys = viewer_keys(viewer_id, viewer_role)
    # "Ich bringe es selbst mit" (core/request_gate.bring_only): keine Leihe, sondern Einladung. Die eingeladene Person
    # sieht in ihrer Einladung, welches EIGENE Geraet gebraucht wird (sie ist noch nicht im Team und sieht den Bedarf
    # sonst nicht); das Team sieht je Bedarf, ob es eine Einladung statt einer Anfrage ist. 28.11.2026
    from core.request_gate import bring_only
    bring_rows = [pe for pe in project.equipment_needs if bring_only(pe.equipment) and not pe.agreement_id]
    data['viewer']['brings'] = sorted({pe.equipment.name for pe in bring_rows if pe.status in ('requested', 'secured')
                                       and ('owner', pe.equipment.owner_id) in my_keys})

    def _is_viewer(row):
        return bool((row.get('user_id') and ('user', row['user_id']) in my_keys) or
                    (row.get('owner_id') and ('owner', row['owner_id']) in my_keys))

    if not viewer_is_lead:
        data['members'] = [m for m in data.get('members') or []
                           if (m.get('status') or 'active') == 'active' or _is_viewer(m)]
        for crew in data.get('crew_needs') or []:
            if crew.get('status') == 'requested' and not _is_viewer(crew):
                crew['user'] = crew['owner'] = None
                crew['user_id'] = crew['owner_id'] = None

    if not is_team:
        # Plakat-Ansicht: genaue Termine/Orte, interne Links/Bilder, Geraete-Zuordnung raus.
        data['dates'] = []
        data['locations'] = []
        public_links = {l.id for l in project.links if is_link_public(l)}
        data['links'] = [l for l in data.get('links') or [] if l.get('id') in public_links]
        public_images = {i.id for i in project.images if is_image_public(i)}
        data['images'] = [i for i in data.get('images') or [] if i.get('id') in public_images]
        for eq_need in data.get('equipment_needs') or []:
            eq_need['equipment'] = None
            eq_need['equipment_id'] = None
    else:
        bring_ids = {pe.id for pe in bring_rows}
        for eq_need in data.get('equipment_needs') or []:
            eq_need['bring_along'] = eq_need.get('id') in bring_ids
        for link in data.get('links') or []:
            row = next((l for l in project.links if l.id == link.get('id')), None)
            link['is_public'] = is_link_public(row) if row else False
        for image in data.get('images') or []:
            row = next((i for i in project.images if i.id == image.get('id')), None)
            image['is_public'] = is_image_public(row) if row else False

    # Feste Untergrenze, nicht nutzerkonfigurierbar: NUR anonyme Gaeste (nicht eingeloggt
    # UND nicht im Team) sehen generische Platzhalter statt echter Namen/Fotos. Jeder
    # eingeloggte CrewKit-Nutzer sieht echte Identitaeten -- das ist der eigentliche
    # Mitglieder-Mehrwert (Crew/Kollaborateure finden).
    reveal_identity = is_authenticated or is_team

    # Shadow-Owner-Verknuepfung (siehe attach_linked_account_ids): auch in Projekten
    # soll dieselbe Person nur EINEN oeffentlichen Auftritt haben.
    # Alle Personen des Projekts in EINER Runde verknuepfen (je 2 Abfragen fuer Nutzer- und Anbieter-Konten) statt je Person (F141,
    # 30.10.2026). Danach wie bisher schwaerzen; die Verknuepfung steht dann schon in jedem Eintrag.
    holders = [(data, 'owner', True), (data, 'user', False)]
    for member in data.get('members') or []:
        holders += [(member, 'user', False), (member, 'owner', True)]
    for crew in data.get('crew_needs') or []:
        holders += [(crew, 'user', False), (crew, 'owner', True)]
    holders = [(holder, key, is_owner) for holder, key, is_owner in holders if holder.get(key)]
    attach_linked_account_ids([holder[key] for holder, key, is_owner in holders if not is_owner], source_is_owner=False, cache=link_cache)
    attach_linked_account_ids([holder[key] for holder, key, is_owner in holders if is_owner], source_is_owner=True, cache=link_cache)
    for holder, key, _ in holders:
        holder[key] = redact_person_identity(holder[key], reveal=reveal_identity)

    # Fortschritt: aggregierte ZAHL statt Inhalt. Aussenstehende sehen "7 von 12 erledigt"
    # (macht ein Projekt lebendig und glaubwuerdig), aber nie, WAS zu tun ist --
    # Aufgabentitel sind Produktions-Interna (geschuetzter Endpoint /project/<id>/tasks).
    total_tasks = len(project.tasks)
    done_tasks = sum(1 for t in project.tasks if t.is_done)
    data['task_progress'] = {
        'total': total_tasks,
        'done': done_tasks,
        'percent': round(done_tasks / total_tasks * 100) if total_tasks else 0,
    }
    # Ebenfalls fuer die Vorschau nuetzlich und unbedenklich: wie viele Rollen sind offen?
    data['open_roles'] = sum(1 for c in (project.crew_needs or []) if c.status == 'needed' and not (c.user_id or c.owner_id))
    return data


def _can_view_project(project, identity):
    """Darf diese (eingeloggte) Person das Projekt sehen? Basis fuer alle Beteiligung."""
    return project_access(project, identity.get('id'), identity.get('role')) is not None
