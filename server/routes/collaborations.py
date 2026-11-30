"""Kollaborateure (Entscheidung 2026-10-01) -- manuelle Verbindungen wie Freundschaften
plus Abzeichen "Ihr habt bereits zusammengearbeitet". Die Regel, wer welche Kontaktdaten
sieht, steht in core/collaborators.py.

  GET    /collaboration/with/<art>/<id>   Beziehung zu einer Person (fuer die Profilseite)
  POST   /collaborations                  Anfrage schicken {target_type, target_id}
  PATCH  /collaborations/<id>             annehmen/ablehnen {action: 'accept'|'decline'}
  DELETE /collaborations/<id>             eigene Anfrage zurueckziehen / Verbindung beenden
  GET    /my/collaborations               eigene Verbindungen + offene Anfragen
  GET    /my/collaborators                nur die IDs bestaetigter Kollaborateure (Abzeichen)
"""
from datetime import datetime

from flask import make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource

from config import api, db, limiter
from core.account_deletion import is_hidden_pending_deletion
from core.collaborators import (
    DECLINE_COOLDOWN,
    canonical_key,
    collaboration_between,
    collaboration_rows,
    forget_cached_collaborators,
    linked_keys,
    other_party,
    person_keys,
    shared_projects,
)
from core.identity import get_current_user_identity
from core.inputs import record_id
from core.notifications import create_notification
from core.sessions import is_reachable
from models import Collaboration, EquipmentOwner, User
from core.timefmt import utc_iso


def _model(kind):
    return User if kind == 'user' else EquipmentOwner if kind == 'owner' else None


def _profile_path(kind, pid):
    return f'/user/profile/{pid}' if kind == 'user' else f'/equipment_owner/{pid}'


def _load_person(kind, pid):
    """Person, die man ansehen/anfragen darf -- sonst None (Admins, geloeschte und nie bestaetigte Konten: core/sessions.is_reachable, F208)."""
    model = _model(kind)
    person = model.query.get(pid) if model and pid else None
    if not person or getattr(person, 'anonymized_at', None) or is_hidden_pending_deletion(person) or not is_reachable(person):
        return None
    if kind == 'user' and person.is_admin:
        return None
    return person


def _summary(key):
    """Name/Bild fuer Listen -- bewusst KEINE Kontaktfelder."""
    person = _load_person(*key)
    if not person:
        return None
    return {'type': key[0], 'id': key[1], 'firstName': person.firstName, 'lastName': person.lastName,
            'profileImage': person.profileImage, 'profession': person.profession,
            'profile_path': _profile_path(*key)}


def _name(key):
    person = _model(key[0]).query.get(key[1])
    return f"{person.firstName} {person.lastName}".strip() if person else 'Jemand'


def _my_identity():
    identity = get_current_user_identity() or {}
    return identity.get('id'), identity.get('role')


def _status_for(row, my_keys):
    """Beziehungs-Status aus Sicht der eingeloggten Person."""
    if not row:
        return 'none', None
    i_asked = (row.requester_type, row.requester_id) in my_keys
    if row.status == 'accepted':
        return 'accepted', None
    if row.status == 'pending':
        return ('pending_outgoing' if i_asked else 'pending_incoming'), None
    # 'declined': wer abgelehnt wurde, darf erst nach der Wartezeit erneut fragen;
    # wer selbst abgelehnt hat, darf jederzeit selbst anfragen.
    retry_after = (row.responded_at or row.created_at) + DECLINE_COOLDOWN
    if i_asked and retry_after > datetime.utcnow():
        return 'declined_cooldown', retry_after.date().isoformat()
    return 'none', None


class CollaborationWith(Resource):
    @jwt_required()
    def get(self, kind, pid):
        if kind not in ('user', 'owner') or not _load_person(kind, pid):
            return make_response({"error": "Person nicht gefunden"}, 404)
        viewer_id, viewer_role = _my_identity()
        my_keys = person_keys(viewer_role, viewer_id)
        their_keys = person_keys(kind, pid)
        if my_keys & their_keys:
            return make_response({"status": "self", "shared_projects": []}, 200)
        row = collaboration_between(my_keys, their_keys)
        status, retry_after = _status_for(row, my_keys)
        if viewer_role not in ('user', 'owner'):
            status = 'unavailable'  # Admins sehen ohnehin alles, brauchen keine Verbindungen
        return make_response({
            "status": status,
            "collaboration_id": row.id if row and status not in ('none', 'unavailable') else None,
            "retry_after": retry_after,
            "shared_projects": shared_projects(my_keys, their_keys),
        }, 200)


class Collaborations(Resource):
    decorators = [limiter.limit("20 per hour")]  # niemand soll mit Anfragen zugeschuettet werden

    @jwt_required()
    def post(self):
        viewer_id, viewer_role = _my_identity()
        if viewer_role not in ('user', 'owner'):
            return make_response({"error": "Nur für Nutzer- und Anbieterkonten"}, 403)
        data = request.get_json() or {}
        kind, pid = data.get('target_type'), record_id(data.get('target_id'))   # true zaehlte als Nr. 1, ab 2**63 lief SQLite ueber (Feld-Sonde 22.11.)
        if pid is None:
            return make_response({"error": "Ungültige Person"}, 400)
        if kind not in ('user', 'owner') or not _load_person(kind, pid):
            return make_response({"error": "Person nicht gefunden"}, 404)
        if kind == 'owner':
            from core.system_accounts import system_kind_by_id
            if system_kind_by_id(pid):
                return make_response({"error": "Das ist ein Konto von CrewKit bzw. einer Institution, keine Person"}, 400)
        my_keys = person_keys(viewer_role, viewer_id)
        their_keys = person_keys(kind, pid)
        if my_keys & their_keys:
            return make_response({"error": "Das bist du selbst"}, 400)
        from core.rental_flow import is_blocked
        if is_blocked(my_keys, their_keys):   # 2026-10-21: Blockierte konnten weiter Anfragen (und Glocken) schicken
            return make_response({"error": "Mit dieser Person kannst du dich gerade nicht verbinden."}, 403)

        me, them = canonical_key(viewer_role, viewer_id), canonical_key(kind, pid)
        row = collaboration_between(my_keys, their_keys)
        status, retry_after = _status_for(row, my_keys)
        if status == 'accepted':
            return make_response({"error": "Ihr seid bereits Kollaborateure"}, 409)
        if status == 'pending_outgoing':
            return make_response({"error": "Deine Anfrage läuft schon"}, 409)
        if status == 'declined_cooldown':
            return make_response({"error": "Diese Person hat deine Anfrage nicht angenommen. "
                                           f"Du kannst es ab {retry_after} erneut versuchen.",
                                  "retry_after": retry_after}, 429)
        if status == 'pending_incoming':
            # Beide wollen es -- die offene Gegen-Anfrage einfach annehmen.
            row.status, row.responded_at = 'accepted', datetime.utcnow()
            create_notification(row.requester_id, row.requester_type, '🤝 Ihr seid jetzt Kollaborateure',
                                f'{_name(me)} hat deine Kollaborations-Anfrage angenommen.',
                                action_url=_profile_path(*me), action_label='Profil ansehen')
            db.session.commit()
            forget_cached_collaborators()
            return make_response({"status": "accepted", "collaboration_id": row.id}, 200)

        if row is None:
            row = Collaboration()
            db.session.add(row)
        row.requester_type, row.requester_id = me
        row.target_type, row.target_id = them
        row.status, row.created_at, row.responded_at = 'pending', datetime.utcnow(), None
        create_notification(them[1], them[0], '🤝 Kollaborations-Anfrage',
                            f'{_name(me)} möchte sich mit dir als Kollaborateur:in verbinden. '
                            'Kollaborateure sehen gegenseitig die Kontaktdaten, die ihr auf '
                            '„Kollaborateure“ gestellt habt.',
                            notif_type='action', action_url=_profile_path(*me), action_label='Ansehen')
        db.session.commit()
        forget_cached_collaborators()
        return make_response({"status": "pending_outgoing", "collaboration_id": row.id}, 201)


class CollaborationById(Resource):
    def _load(self, collaboration_id):
        viewer_id, viewer_role = _my_identity()
        my_keys = person_keys(viewer_role, viewer_id)
        row = Collaboration.query.get(collaboration_id)
        if not row or not ({(row.requester_type, row.requester_id), (row.target_type, row.target_id)} & my_keys):
            return None, my_keys
        return row, my_keys

    @jwt_required()
    def patch(self, collaboration_id):
        row, my_keys = self._load(collaboration_id)
        if not row:
            return make_response({"error": "Anfrage nicht gefunden"}, 404)
        if row.status != 'pending' or (row.target_type, row.target_id) not in my_keys:
            return make_response({"error": "Nur die angefragte Person kann eine offene Anfrage beantworten"}, 403)
        action = (request.get_json() or {}).get('action')
        if action not in ('accept', 'decline'):
            return make_response({"error": "action muss 'accept' oder 'decline' sein"}, 400)
        row.responded_at = datetime.utcnow()
        if action == 'accept':
            row.status = 'accepted'
            me = (row.target_type, row.target_id)
            create_notification(row.requester_id, row.requester_type, '🤝 Ihr seid jetzt Kollaborateure',
                                f'{_name(me)} hat deine Kollaborations-Anfrage angenommen.',
                                action_url=_profile_path(*me), action_label='Profil ansehen')
        else:
            row.status = 'declined'  # bewusst ohne Benachrichtigung
        db.session.commit()
        forget_cached_collaborators()
        return make_response({"status": row.status, "collaboration_id": row.id}, 200)

    @jwt_required()
    def delete(self, collaboration_id):
        row, my_keys = self._load(collaboration_id)
        if not row:
            return make_response({"error": "Anfrage nicht gefunden"}, 404)
        i_asked = (row.requester_type, row.requester_id) in my_keys
        if not (row.status == 'accepted' or (row.status == 'pending' and i_asked)):
            return make_response({"error": "Offene Anfragen an dich bitte annehmen oder ablehnen"}, 400)
        db.session.delete(row)  # beenden = still, ohne Benachrichtigung
        db.session.commit()
        forget_cached_collaborators()
        return make_response({"status": "none"}, 200)


class MyCollaborations(Resource):
    @jwt_required()
    def get(self):
        viewer_id, viewer_role = _my_identity()
        my_keys = person_keys(viewer_role, viewer_id)
        result = {'accepted': [], 'incoming': [], 'outgoing': []}
        for row in collaboration_rows(my_keys, statuses=('pending', 'accepted')):
            summary = _summary(other_party(row, my_keys))
            if not summary:
                continue
            summary['collaboration_id'] = row.id
            summary['since'] = utc_iso(row.responded_at or row.created_at)
            if row.status == 'accepted':
                result['accepted'].append(summary)
            elif (row.requester_type, row.requester_id) in my_keys:
                result['outgoing'].append(summary)
            else:
                result['incoming'].append(summary)
        return make_response(result, 200)


class MyCollaborators(Resource):
    @jwt_required()
    def get(self):
        """IDs bestaetigter Kollaborateure (beide Konten einer Person) -- fuer das
        Abzeichen in PeopleList.jsx. Bis 2026-10-01: Partner beidseitig angenommener Ausleihen."""
        viewer_id, viewer_role = _my_identity()
        my_keys = person_keys(viewer_role, viewer_id)
        keys = linked_keys({other_party(row, my_keys) for row in collaboration_rows(my_keys)})
        return make_response({
            'collaborator_user_ids': sorted(i for t, i in keys if t == 'user'),
            'collaborator_owner_ids': sorted(i for t, i in keys if t == 'owner'),
        }, 200)


api.add_resource(CollaborationWith, '/collaboration/with/<string:kind>/<int:pid>')
api.add_resource(Collaborations, '/collaborations')
api.add_resource(CollaborationById, '/collaborations/<int:collaboration_id>')
api.add_resource(MyCollaborations, '/my/collaborations')
api.add_resource(MyCollaborators, '/my/collaborators')
