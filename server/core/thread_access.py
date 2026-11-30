"""Wer bin ich in einem Gespraech? (2026-10-05, Gesamtpruefung Verleih-Zyklus)

Eine Person hat oft ZWEI Konten: ihr Nutzerkonto und (sobald sie etwas anbietet) ein
verknuepftes Anbieter-Konto ("Shadow-Owner", siehe CREWKIT_CORE.md). Nachrichten zu
Anzeigen und Projekt-Anfragen gehen an das Anbieter-Konto -- eingeloggt ist man aber fast
immer mit dem Nutzerkonto. Bisher sah man solche Gespraeche deshalb NIE (gefunden, als eine
Projekt-Anfrage fuer das eigene Equipment "nie ankam").

Ab jetzt gilt: Ich bin Teil eines Gespraechs, wenn IRGENDEINES meiner Konten teilnimmt, und
ich schreibe dort als genau dieses Konto (damit die Gegenseite nichts davon merkt).
"""
from datetime import datetime

from core.collaborators import person_keys
from models import ThreadParticipant


def identity_keys(identity, include_orgs=False):
    """Alle Konten der eingeloggten Person. Admin-Konten nehmen an Gespraechen als
    'admin' teil (AdminSendMessage), sind technisch aber Nutzerkonten.
    include_orgs=True (2026-10-07): dazu die Anbieter-Konten der Institutionen, in denen die Person
    Manager:in ist -- nur zum LESEN und ANTWORTEN in bestehenden Gespraechen (Posteingang, Chat zur
    Ausleihe). Neue Gespraeche aus dem Profil laufen weiter ueber die eigenen Konten, damit sich
    private Chats und Chats der Institution nicht vermischen."""
    role, pid = identity.get('role'), identity.get('id')
    if not pid:
        return set()
    keys = set(person_keys('user' if role == 'admin' else role, pid))
    if role == 'admin':
        keys.add(('admin', pid))
    if include_orgs and role in ('user', 'owner'):
        from core.orgs import managed_owner_ids
        keys |= {('owner', oid) for oid in managed_owner_ids(identity)}
    return keys


def my_participant(thread_id, identity):
    """Meine Teilnehmer-Zeile in diesem Gespraech -- bevorzugt das eingeloggte Konto,
    sonst das verknuepfte. None, wenn keines meiner Konten teilnimmt."""
    rows = ThreadParticipant.query.filter_by(thread_id=thread_id).all()
    me = (identity.get('role'), identity.get('id'))
    for row in rows:
        if (row.participant_type, row.participant_id) == me:
            return row
    keys = identity_keys(identity, include_orgs=True)
    for row in rows:
        if (row.participant_type, row.participant_id) in keys:
            return row
    return None


def my_participations(identity):
    """Alle meine Teilnehmer-Zeilen, EIN Eintrag pro Gespraech (eingeloggtes Konto bevorzugt)."""
    keys = identity_keys(identity, include_orgs=True)
    if not keys:
        return []
    from config import db
    rows = ThreadParticipant.query.filter(db.or_(*[
        db.and_(ThreadParticipant.participant_type == t, ThreadParticipant.participant_id == i) for t, i in keys
    ])).all()
    me = (identity.get('role'), identity.get('id'))
    best = {}
    for row in rows:
        current = best.get(row.thread_id)
        if current is None or (row.participant_type, row.participant_id) == me:
            best[row.thread_id] = row
    return list(best.values())


# --- Ein Chat pro Person (2026-10-05) -----------------------------------------------------
# Vorher: eigener Chat pro Anzeige, pro Projekt-Anfrage und fuer Direktnachrichten -- mit
# derselben Person entstanden so viele Chats. Jetzt gibt es pro PERSONEN-Paar genau einen;
# der Zusammenhang (Anzeige, Projekt, Ausleihe) steht als Link-Karte an der Nachricht.

def _norm(key):
    """Admin-Teilnahme zaehlt als das Nutzerkonto derselben Person."""
    return ('user', key[1]) if key[0] == 'admin' else tuple(key)


def pair_thread(keys_a, keys_b, admin=False):
    """Bestehender Chat zwischen zwei Personen (je alle Konten) oder (None, None, None).
    Rueckgabe (thread, teilnehmer_a, teilnehmer_b); bei mehreren der zuletzt aktive.
    admin=True: NUR den Moderations-Chat (source 'admin') suchen, sonst nur private Chats."""
    from config import db
    from models import Message
    a = {_norm(k) for k in keys_a}
    b = {_norm(k) for k in keys_b}
    if not a or not b or a & b:
        return None, None, None
    query_keys = set(keys_a) | a | {('admin', i) for t, i in a if t == 'user'}
    rows = ThreadParticipant.query.filter(db.or_(*[
        db.and_(ThreadParticipant.participant_type == t, ThreadParticipant.participant_id == i) for t, i in query_keys
    ])).all()
    best, best_at = (None, None, None), None
    for row in rows:
        thread = row.thread
        # Moderations-Chats (Admin) bleiben ein eigener Chat
        if thread is None or len(thread.participants) != 2:
            continue
        is_admin_chat = thread.source == 'admin' or any(p.participant_type == 'admin' for p in thread.participants)
        if is_admin_chat != admin:
            continue
        other = next(p for p in thread.participants if p is not row)
        if _norm((other.participant_type, other.participant_id)) not in b:
            continue
        last = db.session.query(db.func.max(Message.created_at)).filter(Message.thread_id == thread.id).scalar() or datetime.min
        if best_at is None or last > best_at:
            best, best_at = (thread, row, other), last
    return best


def merge_pair_threads(log=print):
    """Einmalig beim Start: doppelte Chats derselben zwei Personen zusammenlegen.
    Genau ein Server-Prozess fuehrt das aus (MaintenanceRun mit eindeutigem Namen)."""
    from sqlalchemy.exc import IntegrityError
    from config import db
    from core.collaborators import canonical_key
    from models import MaintenanceRun, OwnerInbox, Thread, UserInbox
    try:
        db.session.add(MaintenanceRun(name='merge_pair_threads_2026_10_05'))
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return 0
    groups = {}
    for thread in Thread.query.all():
        parts = thread.participants
        if len(parts) != 2 or thread.source == 'admin' or any(p.participant_type == 'admin' for p in parts):
            continue
        persons = frozenset(canonical_key(p.participant_type, p.participant_id) for p in parts)
        if len(persons) != 2:
            continue
        groups.setdefault(persons, []).append(thread)
    merged = 0
    for persons, threads in groups.items():
        if len(threads) < 2:
            continue

        def last_at(t):
            return max((m.created_at for m in t.messages if m.created_at), default=datetime.min)
        threads.sort(key=last_at, reverse=True)
        target, others = threads[0], threads[1:]
        # Lesestand pro Person: der FRUEHESTE wirksame Stand (ungelesenes bleibt ungelesen)
        for tp in target.participants:
            person = canonical_key(tp.participant_type, tp.participant_id)
            effective, hidden_all, hidden_max = [], True, None
            for t in threads:
                row = next((p for p in t.participants if canonical_key(p.participant_type, p.participant_id) == person), None)
                if row is None:
                    continue
                own = [m.created_at for m in t.messages if m.created_at and canonical_key(m.user_type, m.sender_id) == person]
                effective.append(max([x for x in (row.last_read_at, max(own, default=None)) if x], default=datetime.min))
                if row.hidden_at is None:
                    hidden_all = False
                else:
                    hidden_max = max(hidden_max or row.hidden_at, row.hidden_at)
            tp.last_read_at = min(effective) if effective and min(effective) != datetime.min else None
            tp.hidden_at = hidden_max if hidden_all else None
        statuses = [t.request_status for t in threads]
        if any(s in (None, 'accepted') for s in statuses):
            target.request_status = 'accepted' if target.request_status else None
        target.subject = None
        target.source = 'direct'
        target.equipment_id = None
        for t in others:
            # Nachrichten EINZELN umhaengen: Thread.messages loescht beim Loeschen des Threads
            # alle noch daran haengenden Nachrichten mit (cascade "all, delete").
            for m in list(t.messages):
                m.thread = target
            db.session.flush()
            UserInbox.query.filter(UserInbox.thread_id == t.id).delete(synchronize_session=False)
            OwnerInbox.query.filter(OwnerInbox.thread_id == t.id).delete(synchronize_session=False)
            db.session.delete(t)
            merged += 1
        db.session.commit()
    if merged:
        log(f'Chats zusammengelegt: {merged} doppelte Chat(s) in die Chats derselben Personen verschoben')
    return merged
