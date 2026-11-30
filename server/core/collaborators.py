"""Kollaborateure: wer zaehlt fuer wen als Kollaborateur:in? (Entscheidung 2026-10-01)

Das entscheidet, wer Kontaktfelder mit der Sichtbarkeit 'collaborators' sieht
(E-Mail, Telefon, Adresse, Mobilitaet -- siehe redact_contact_fields in core/privacy.py).
EINE Stelle fuer die Regel; Profil-Endpoints, Listen und die Personen-Schutzschicht
fragen alle collaborator_keys() ab.

Zwei Wege:
  1. MANUELL (wie Freundschaften): Anfrage -> Annahme, Tabelle `collaborations`
     (Endpoints in routes/collaborations.py). Gilt beidseitig, bis eine Seite sie beendet.
  2. AUTOMATISCH ueber Projekte -- NUR fuer die Projektleitung: wer in einem LAUFENDEN
     Projekt (Status planning/active) Ersteller:in, Admin oder Editor ist, sieht die
     Kontaktdaten ALLER Mitglieder dieses Projekts. Reine Lese-Mitglieder ('collaborator')
     bekommen das nicht (Orga-Gruende) -- fuer sie gibt es stattdessen das Abzeichen
     "Ihr habt bereits zusammengearbeitet" (shared_projects) ohne Kontaktdaten.
     Endet automatisch, sobald das Projekt abgeschlossen/abgesagt ist oder die Person
     austritt: hier wird NICHTS gespeichert, die Berechtigung wird bei jeder Anfrage neu
     berechnet -- danach sind die Kontaktdaten wieder geschwaerzt.

Personen werden ueber BEIDE Konten erkannt (Nutzer + verknuepfter Shadow-Owner, gleiche
email_hash). Schluessel sind (art, id)-Paare, z.B. ('user', 7), ('owner', 5) -- nie nur
die Zahl, Nutzer- und Anbieter-IDs ueberschneiden sich.
"""
from datetime import date, timedelta

from flask import g, has_request_context

from config import db
from models import Collaboration, EquipmentOwner, Project, ProjectDate, ProjectMember, User

PROJECT_LEAD_LEVELS = ('creator', 'admin', 'editor')        # sehen automatisch Kontaktdaten
RUNNING_PROJECT_STATUSES = ('planning', 'active', 'post')  # danach erlischt das automatisch ('post' seit 2026-10-28)
WORKED_PROJECT_STATUSES = ('planning', 'active', 'post', 'completed')  # fuer Statistik/Abzeichen (ohne 'cancelled')
DECLINE_COOLDOWN = timedelta(days=30)  # so lange keine neue Anfrage nach einer Ablehnung
# Nur zugesagte Projektmitglieder zaehlen (Eingeladene haben noch nicht ja gesagt)
ACTIVE_MEMBER = db.or_(ProjectMember.status == 'active', ProjectMember.status.is_(None))


# --- Personen-Schluessel -------------------------------------------------------------

def linked_keys(keys):
    """Erweitert (art, id)-Paare um das jeweils verknuepfte zweite Konto derselben Person."""
    keys = {k for k in keys if k and k[1] is not None}
    user_ids = {i for t, i in keys if t == 'user'}
    owner_ids = {i for t, i in keys if t == 'owner'}
    hashes = set()
    if user_ids:
        hashes |= {h for (h,) in db.session.query(User.email_hash).filter(User.id.in_(user_ids)).all() if h}
    if owner_ids:
        hashes |= {h for (h,) in db.session.query(EquipmentOwner.email_hash)
                   .filter(EquipmentOwner.id.in_(owner_ids)).all() if h}
    result = set(keys)
    if hashes:
        result |= {('user', i) for (i,) in db.session.query(User.id).filter(User.email_hash.in_(hashes)).all()}
        result |= {('owner', i) for (i,) in db.session.query(EquipmentOwner.id)
                   .filter(EquipmentOwner.email_hash.in_(hashes)).all()}
    return result


def person_keys(kind, pid):
    """Alle Schluessel einer Person (Admin-Konten sind Nutzerkonten)."""
    if not pid:
        return set()
    return linked_keys({('user' if kind == 'admin' else kind, pid)})


def canonical_key(kind, pid):
    """Haupt-Konto einer Person: das Nutzerkonto, falls es eines gibt -- so wird eine
    Verbindung nur einmal gespeichert, egal ueber welches Konto sie entsteht."""
    users = sorted(i for t, i in person_keys(kind, pid) if t == 'user')
    if users:
        return ('user', users[0])
    return ('user' if kind == 'admin' else kind, pid)


def count_persons(keys):
    """Wie viele verschiedene PERSONEN stecken in diesen Schluesseln? (Nutzer + Shadow-Owner = 1)"""
    user_ids = [i for t, i in keys if t == 'user']
    owner_ids = [i for t, i in keys if t == 'owner']
    persons = set()
    if user_ids:
        persons |= {h or f'user-{i}' for i, h in db.session.query(User.id, User.email_hash)
                    .filter(User.id.in_(user_ids)).all()}
    if owner_ids:
        persons |= {h or f'owner-{i}' for i, h in db.session.query(EquipmentOwner.id, EquipmentOwner.email_hash)
                    .filter(EquipmentOwner.id.in_(owner_ids)).all()}
    return len(persons)


def _or_for_keys(user_col, owner_col, keys):
    user_ids = [i for t, i in keys if t == 'user']
    owner_ids = [i for t, i in keys if t == 'owner']
    conds = []
    if user_ids:
        conds.append(user_col.in_(user_ids))
    if owner_ids:
        conds.append(owner_col.in_(owner_ids))
    return db.or_(*conds) if conds else None


# --- Projekte ------------------------------------------------------------------------

def _status_filter(statuses):
    cond = Project.status.in_(statuses)
    if 'planning' in statuses:  # alte Zeilen ohne Status gelten als 'planning' (Model-Default)
        cond = db.or_(cond, Project.status.is_(None))
    return cond


def projects_of(keys, *, levels=None, statuses=None):
    """IDs der Projekte, in denen einer der Schluessel Mitglied oder Ersteller:in ist.
    levels: nur Mitgliedschaften mit diesen Stufen ('creator' = Ersteller:in zaehlt dann mit)."""
    member_cond = _or_for_keys(ProjectMember.user_id, ProjectMember.owner_id, keys)
    if member_cond is None:
        return set()
    query = db.session.query(ProjectMember.project_id).filter(member_cond, ACTIVE_MEMBER)
    if levels is not None:
        query = query.filter(ProjectMember.permission_level.in_([lv for lv in levels if lv != 'creator']))
    pids = {p for (p,) in query.all()}
    if levels is None or 'creator' in levels:
        creator_cond = _or_for_keys(Project.user_id, Project.owner_id, keys)
        pids |= {p for (p,) in db.session.query(Project.id).filter(creator_cond).all()}
    if statuses is not None and pids:
        pids = {p for (p,) in db.session.query(Project.id)
                .filter(Project.id.in_(pids), _status_filter(statuses)).all()}
    return pids


def members_of(project_ids):
    """Schluessel aller Mitglieder + Ersteller:innen dieser Projekte."""
    keys = set()
    if not project_ids:
        return keys
    for user_id, owner_id in db.session.query(ProjectMember.user_id, ProjectMember.owner_id) \
            .filter(ProjectMember.project_id.in_(project_ids), ACTIVE_MEMBER).all():
        if user_id:
            keys.add(('user', user_id))
        if owner_id:
            keys.add(('owner', owner_id))
    for user_id, owner_id in db.session.query(Project.user_id, Project.owner_id) \
            .filter(Project.id.in_(project_ids)).all():
        if user_id:
            keys.add(('user', user_id))
        if owner_id:
            keys.add(('owner', owner_id))
    return keys


def shared_projects(keys_a, keys_b):
    """Projekte (ohne abgesagte), in denen BEIDE Personen Mitglied oder Ersteller:in sind --
    fuer das Abzeichen "Ihr habt bereits zusammengearbeitet". Beide sind Mitglied, duerfen
    das Projekt also ohnehin sehen."""
    pids = projects_of(keys_a, statuses=WORKED_PROJECT_STATUSES) & projects_of(keys_b, statuses=WORKED_PROJECT_STATUSES)
    if not pids:
        return []
    projects = Project.query.filter(Project.id.in_(pids)).order_by(Project.created_at.desc()).all()
    return [{'id': p.id, 'title': p.title, 'status': p.status or 'planning'} for p in projects]


def work_stats(keys):
    """Profil-Statistik: an wie vielen Projekten, Drehtagen (bis heute) und mit wie vielen
    Leuten diese Person gearbeitet hat. Nur Zahlen -- verraet keine Projekt-Inhalte."""
    pids = projects_of(keys, statuses=WORKED_PROJECT_STATUSES)
    if not pids:
        return {'projects': 0, 'shooting_days': 0, 'people': 0}
    shooting_days = db.session.query(ProjectDate.project_id, ProjectDate.date) \
        .filter(ProjectDate.project_id.in_(pids), ProjectDate.date <= date.today()).distinct().count()
    others = members_of(pids) - linked_keys(keys)
    return {'projects': len(pids), 'shooting_days': shooting_days, 'people': count_persons(others)}


def rental_stats(keys):
    """Abgeschlossene Ausleihen der Person (als Mieter:in und Verleiher:in, beide Konten) -- nur Zahlen fuers Profil
    (2026-10-21, GESAMTPRUEFUNG F33: der Zaehler im Profil zaehlte den alten Status 'both-accepted' und war fuer
    fremde Profile immer 0, weil die Ausleihen dort gar nicht mitkommen)."""
    from models import RentalAgreement
    user_ids = [i for t, i in keys if t == 'user']
    owner_ids = [i for t, i in keys if t == 'owner']
    conds = []
    if user_ids:
        conds.append(RentalAgreement.user_id.in_(user_ids))
    if owner_ids:
        conds.append(RentalAgreement.owner_id.in_(owner_ids))
    if not conds:
        return {'completed': 0}
    count = RentalAgreement.query.filter(db.or_(*conds), RentalAgreement.agreement_status == 'completed').count()
    return {'completed': count}


# --- Manuelle Verbindungen --------------------------------------------------------------

def _party_conditions(type_col, id_col, keys):
    conds = []
    user_ids = [i for t, i in keys if t == 'user']
    owner_ids = [i for t, i in keys if t == 'owner']
    if user_ids:
        conds.append(db.and_(type_col == 'user', id_col.in_(user_ids)))
    if owner_ids:
        conds.append(db.and_(type_col == 'owner', id_col.in_(owner_ids)))
    return conds


def collaboration_rows(keys, statuses=('accepted',)):
    """Verbindungen, an denen eine der Personen (Schluessel) beteiligt ist."""
    conds = _party_conditions(Collaboration.requester_type, Collaboration.requester_id, keys) + \
        _party_conditions(Collaboration.target_type, Collaboration.target_id, keys)
    if not conds:
        return []
    return Collaboration.query.filter(Collaboration.status.in_(statuses), db.or_(*conds)).all()


def collaboration_between(keys_a, keys_b):
    """Die (eine) Verbindungs-Zeile zwischen zwei Personen, egal in welche Richtung."""
    for row in collaboration_rows(keys_a, statuses=('pending', 'accepted', 'declined')):
        if (row.requester_type, row.requester_id) in keys_b or (row.target_type, row.target_id) in keys_b:
            return row
    return None


def other_party(row, my_keys):
    requester = (row.requester_type, row.requester_id)
    return (row.target_type, row.target_id) if requester in my_keys else requester


# --- Die eigentliche Frage ----------------------------------------------------------------

def collaborator_keys(viewer_id, viewer_role):
    """Alle Personen-Schluessel, deren 'collaborators'-Felder dieser Betrachter sehen darf.
    Admins sehen ohnehin alles (pruefen die Aufrufer vorher). Pro Anfrage zwischengespeichert,
    weil die Personen-Schutzschicht das bei jeder Antwort braucht."""
    if not viewer_id or viewer_role not in ('user', 'owner'):
        return set()
    cache = g.setdefault('_collaborator_keys', {}) if has_request_context() else {}
    cache_key = (viewer_role, viewer_id)
    if cache_key in cache:
        return cache[cache_key]
    my_keys = person_keys(viewer_role, viewer_id)
    manual = {other_party(row, my_keys) for row in collaboration_rows(my_keys)}
    lead_projects = projects_of(my_keys, levels=PROJECT_LEAD_LEVELS, statuses=RUNNING_PROJECT_STATUSES)
    automatic = members_of(lead_projects)
    result = linked_keys(manual | automatic) - my_keys
    # Blockiert (egal wer wen): nie Kontaktdaten ueber "Kollaborateure" -- auch nicht, wenn beide im selben Projekt sind
    # und eine Seite es leitet (2026-10-21, GESAMTPRUEFUNG F43)
    from models import Block
    conds = [db.and_(Block.blocker_type == t, Block.blocker_id == i) for t, i in my_keys] + \
            [db.and_(Block.blocked_type == t, Block.blocked_id == i) for t, i in my_keys]
    if conds and result:
        blocked = set()
        for row in Block.query.filter(db.or_(*conds)).all():
            blocker, target = (row.blocker_type, row.blocker_id), (row.blocked_type, row.blocked_id)
            blocked.add(target if blocker in my_keys else blocker)
        if blocked:
            result = result - linked_keys(blocked)
    cache[cache_key] = result
    return result


def forget_cached_collaborators():
    """Nach dem Anlegen/Annehmen/Beenden einer Verbindung im selben Request aufrufen."""
    if has_request_context():
        g.pop('_collaborator_keys', None)
