"""Team-Chat eines Projekts (Umbau Projekte Schritt 5, 2026-10-05).

  GET    /project/<pid>/channels                          Kanaele, die ich sehe (+ ungelesen)
  POST   /project/<pid>/channels                          Kanal anlegen {name, department?}      (Leitung)
  PATCH  /project/<pid>/channel/<cid>                     umbenennen / schliessen / oeffnen      (Leitung)
  POST   /project/<pid>/channel/<cid>/members             Person hinzufuegen {user_id|owner_id}  (Leitung)
  DELETE /project/<pid>/channel/<cid>/members/<mid>       Person entfernen (Leitung) oder selbst austreten
  GET    /project/<pid>/channel/<cid>/messages[?after=ID|?before=ID]   Nachrichten + "gelesen" merken
  POST   /project/<pid>/channel/<cid>/messages            schreiben {content}
  DELETE /project/<pid>/chat-message/<mid>                eigene loeschen (Leitung: jede)

Wer darf was:
  - NUR das zugesagte Team (Ersteller:in + Mitglieder mit Status 'active'). Plattform-Admins
    lesen bewusst NICHT mit -- anders als bei Projekt-Inhalten gibt es hier keinen
    Admin-Zugriff, Team-Absprachen sind privat.
  - Kanal "Alle": das ganze Team. Unterkanaele: ihre Mitglieder + die Leitung.
  - Leitung = Ersteller:in, Admins, "Bearbeiten" (Wunsch 2026-10-04: Editoren duerfen Kanaele
    aufmachen, einsehen, schliessen und Mitglieder verwalten).
  - Wer das Team verlaesst, verliert den Zugang sofort (wird bei jeder Anfrage neu geprueft).
Inhalte liegen verschluesselt in der Datenbank (EncryptedString, wie private Nachrichten).
Neue Nachrichten holt die Oberflaeche per Nachfragen alle paar Sekunden (kein Fremddienst).
"""
from datetime import datetime

from flask import make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource

from config import api, db, limiter
from core.collaborators import canonical_key, person_keys
from core.identity import _actor_ids, get_current_user_identity
from core.inputs import record_id
from core.project_access import member_is_active, row_belongs_to
from core.project_fields import DEPARTMENTS
from models import (
    EquipmentOwner,
    Project,
    ProjectChannel,
    ProjectChannelMember,
    ProjectChannelRead,
    ProjectChatMessage,
    User,
)
from core.timefmt import utc_iso

MAX_MESSAGE_LEN = 2000
MAX_NAME_LEN = 40
PAGE_SIZE = 50
LEAD_LEVELS = ('admin', 'editor')


# --- Wer bin ich in diesem Projekt? ----------------------------------------------------

def _my_keys(identity):
    role, pid = identity.get('role'), identity.get('id')
    if not pid or role not in ('user', 'owner', 'admin'):
        return set()
    return person_keys('user' if role == 'admin' else role, pid)


def team_role(project, keys):
    """'lead' | 'member' | None -- nur echte Team-Zugehoerigkeit zaehlt (kein Admin-Override)."""
    if not keys:
        return None
    if row_belongs_to(project, keys):
        return 'lead'
    for m in project.members:
        if member_is_active(m) and row_belongs_to(m, keys):
            return 'lead' if m.permission_level in LEAD_LEVELS else 'member'
    return None


def can_see_channel(channel, role, keys):
    return channel.is_general or role == 'lead' or any(row_belongs_to(m, keys) for m in channel.members)


def _context(project_id, channel_id=None):
    """(ctx, fehler) -- ctx: project, role, keys, identity, channel."""
    project = Project.query.get(project_id)
    if not project:
        return None, make_response({"error": "Projekt nicht gefunden"}, 404)
    identity = get_current_user_identity() or {}
    keys = _my_keys(identity)
    role = team_role(project, keys)
    if role is None:
        return None, make_response({"error": "Den Team-Chat sehen nur Teammitglieder"}, 403)
    channel = None
    if channel_id is not None:
        channel = ProjectChannel.query.filter_by(id=channel_id, project_id=project_id).first()
        if not channel or not can_see_channel(channel, role, keys):
            return None, make_response({"error": "Kanal nicht gefunden"}, 404)
    return {'project': project, 'role': role, 'keys': keys, 'identity': identity, 'channel': channel}, None


def ensure_general_channel(project):
    general = next((c for c in project.channels if c.is_general), None)
    if general is None:
        # Zwei Teammitglieder oeffnen den Team-Chat zum ersten Mal im selben Moment: beide legten "Alle" an (race_check 6.11.2026, 6 von 15).
        # Schreib-Sperre, dann frisch nachsehen (take_write_lock verwirft die geladenen Objekte, project.channels wird neu gelesen).
        from core.booking_lock import take_write_lock
        take_write_lock()
        general = next((c for c in project.channels if c.is_general), None)
    if general is None:
        general = ProjectChannel(project_id=project.id, name='Alle', is_general=True)
        db.session.add(general)
        db.session.flush()
    return general


# --- Personen ---------------------------------------------------------------------------

def _person(user_id, owner_id):
    person = User.query.get(user_id) if user_id else (EquipmentOwner.query.get(owner_id) if owner_id else None)
    if not person:
        return {'name': 'Unbekannt', 'image': None, 'profile_path': None}
    if getattr(person, 'anonymized_at', None):
        return {'name': f'{person.firstName} {person.lastName}'.strip(), 'image': None, 'profile_path': None}
    path = f'/user/profile/{user_id}' if user_id else f'/equipment_owner/{owner_id}'
    return {'name': f'{person.firstName or ""} {person.lastName or ""}'.strip() or 'Unbekannt',
            'image': person.profileImage, 'profile_path': path}


def _team_people(project):
    """Zugesagte Teammitglieder als (user_id, owner_id, name) -- fuer "Person hinzufuegen"."""
    out = []
    for m in project.members:
        if member_is_active(m):
            out.append({'user_id': m.user_id, 'owner_id': m.owner_id, 'department': m.department,
                        'name': _person(m.user_id, m.owner_id)['name']})
    return out


# --- Gelesen / ungelesen ----------------------------------------------------------------

def _read_row(channel, keys):
    return next((r for r in channel.reads if row_belongs_to(r, keys)), None)


def _mark_read(channel, keys, identity, up_to_id):
    if not up_to_id:
        return
    row = _read_row(channel, keys)
    if row is None:
        kind, pid = canonical_key('user' if identity.get('role') == 'admin' else identity.get('role'), identity.get('id'))
        row = ProjectChannelRead(channel_id=channel.id, user_id=pid if kind == 'user' else None,
                                 owner_id=pid if kind == 'owner' else None, last_read_id=0)
        db.session.add(row)
    row.last_read_id = max(row.last_read_id or 0, up_to_id)


def _unread(channel, keys):
    row = _read_row(channel, keys)
    last = row.last_read_id if row else 0
    return sum(1 for m in channel.messages
               if m.id > last and not m.deleted_at and not row_belongs_to(m, keys))


def unread_for_project(project, keys):
    """Summe ungelesener Nachrichten in allen Kanaelen, die die Person sieht (fuer Karten)."""
    role = team_role(project, keys)
    if role is None:
        return 0
    return sum(_unread(c, keys) for c in project.channels if can_see_channel(c, role, keys) and not c.is_closed)


# --- Ausgabe ----------------------------------------------------------------------------

def _channel_dict(channel, role, keys, project):
    visible = [m for m in channel.messages if not m.deleted_at]
    last = max(visible, key=lambda m: m.id) if visible else None
    data = {
        'id': channel.id, 'name': channel.name, 'department': channel.department,
        'is_general': bool(channel.is_general), 'is_closed': bool(channel.is_closed),
        'unread': _unread(channel, keys),
        'last_message_at': utc_iso(last.created_at) if last else None,
        'i_am_member': bool(channel.is_general) or any(row_belongs_to(m, keys) for m in channel.members),
        'member_count': sum(1 for m in project.members if member_is_active(m)) if channel.is_general else len(channel.members),
    }
    if role == 'lead' and not channel.is_general:
        data['members'] = [{'id': m.id, 'user_id': m.user_id, 'owner_id': m.owner_id,
                            'name': _person(m.user_id, m.owner_id)['name']} for m in channel.members]
    return data


def _message_dict(msg, keys):
    author = _person(msg.user_id, msg.owner_id)
    state = 'removed' if msg.removed_by_moderation_at else ('hidden' if msg.hidden_by_reports_at else None)
    return {
        'id': msg.id, 'channel_id': msg.channel_id,
        'content': None if (msg.deleted_at or state) else msg.content,
        'deleted': bool(msg.deleted_at),
        'moderation': state,   # 'hidden' (ab 3 Meldungen, wird geprueft) | 'removed' | None
        'created_at': utc_iso(msg.created_at),
        'author_name': author['name'], 'author_image': author['image'], 'author_path': author['profile_path'],
        'mine': row_belongs_to(msg, keys),
    }


def _clean_name(value):
    name = (value or '').strip() if isinstance(value, str) else ''
    if not name:
        return None, 'Bitte gib dem Kanal einen Namen'
    if len(name) > MAX_NAME_LEN:
        return None, f'Name ist zu lang (max. {MAX_NAME_LEN} Zeichen)'
    name = name.lstrip('#').strip()
    if not name:   # "#" oder "  #  " blieb leer und lief als None in die Datenbank (NOT NULL -> 500, Feld-Sonde 6.11.2026)
        return None, 'Bitte gib dem Kanal einen Namen'
    return name, None


# --- Endpoints --------------------------------------------------------------------------

class ProjectChannels(Resource):
    @jwt_required()
    def get(self, project_id):
        ctx, error = _context(project_id)
        if error:
            return error
        project, role, keys = ctx['project'], ctx['role'], ctx['keys']
        ensure_general_channel(project)
        db.session.commit()
        channels = [c for c in project.channels if can_see_channel(c, role, keys)]
        channels.sort(key=lambda c: (not c.is_general, bool(c.is_closed), (c.name or '').lower()))
        return make_response({
            'can_manage': role == 'lead',
            'channels': [_channel_dict(c, role, keys, project) for c in channels],
            'team': _team_people(project) if role == 'lead' else [],
        }, 200)

    @jwt_required()
    def post(self, project_id):
        ctx, error = _context(project_id)
        if error:
            return error
        if ctx['role'] != 'lead':
            return make_response({"error": "Kanäle legen Ersteller:in, Admins und „Bearbeiten“-Mitglieder an"}, 403)
        project, data = ctx['project'], request.get_json() or {}
        name, error_text = _clean_name(data.get('name'))
        if error_text:
            return make_response({"error": error_text}, 400)
        department = data.get('department') or None
        if department is not None and department not in DEPARTMENTS:
            return make_response({"error": "Bereich: ungültiger Wert"}, 400)
        ensure_general_channel(project)
        channel = ProjectChannel(project_id=project.id, name=name, department=department)
        db.session.add(channel)
        db.session.flush()
        # Department-Kanal: alle zugesagten Mitglieder dieses Bereichs kommen automatisch rein
        creator_added = False
        if department:
            for m in project.members:
                if member_is_active(m) and m.department == department:
                    db.session.add(ProjectChannelMember(channel_id=channel.id, user_id=m.user_id, owner_id=m.owner_id))
                    creator_added = creator_added or row_belongs_to(m, ctx['keys'])
        # Wer anlegt, ist selbst drin
        if not creator_added:
            user_id, owner_id = _actor_ids(ctx['identity'])
            db.session.add(ProjectChannelMember(channel_id=channel.id, user_id=user_id, owner_id=owner_id))
        db.session.commit()
        return make_response(_channel_dict(channel, ctx['role'], ctx['keys'], project), 201)

api.add_resource(ProjectChannels, '/project/<int:project_id>/channels')


class ProjectChannelById(Resource):
    @jwt_required()
    def patch(self, project_id, channel_id):
        ctx, error = _context(project_id, channel_id)
        if error:
            return error
        if ctx['role'] != 'lead':
            return make_response({"error": "Nur die Projektleitung verwaltet Kanäle"}, 403)
        channel, data = ctx['channel'], request.get_json() or {}
        if channel.is_general and ('name' in data or 'is_closed' in data):
            return make_response({"error": "Der Kanal „Alle“ bleibt immer offen und heißt immer so"}, 400)
        if 'name' in data:
            name, error_text = _clean_name(data.get('name'))
            if error_text:
                return make_response({"error": error_text}, 400)
            channel.name = name
        if 'is_closed' in data:
            channel.is_closed = bool(data.get('is_closed'))
        db.session.commit()
        return make_response(_channel_dict(channel, ctx['role'], ctx['keys'], ctx['project']), 200)

api.add_resource(ProjectChannelById, '/project/<int:project_id>/channel/<int:channel_id>')


class ProjectChannelMembers(Resource):
    @jwt_required()
    def post(self, project_id, channel_id):
        ctx, error = _context(project_id, channel_id)
        if error:
            return error
        if ctx['role'] != 'lead':
            return make_response({"error": "Nur die Projektleitung verwaltet Kanäle"}, 403)
        channel, project = ctx['channel'], ctx['project']
        if channel.is_general:
            return make_response({"error": "Im Kanal „Alle“ ist automatisch das ganze Team"}, 400)
        data = request.get_json() or {}
        raw_uid, raw_oid = data.get('user_id'), data.get('owner_id')
        if bool(raw_uid) == bool(raw_oid):   # genau eine Person: sonst wurde nur die eine gespeichert, geprueft aber beide (Feld-Sonde 6.11.2026)
            return make_response({"error": "Bitte genau eine Person angeben"}, 400)
        uid, oid = record_id(raw_uid), record_id(raw_oid)   # Liste/Objekt als Nummer gab TypeError (500) in person_keys
        keys = person_keys('user', uid) | person_keys('owner', oid)
        if not keys or team_role(project, keys) is None:
            return make_response({"error": "Nur zugesagte Teammitglieder können in Kanäle"}, 400)
        from core.booking_lock import take_write_lock
        take_write_lock()   # sonst steht die Person nach zwei gleichzeitigen Klicks doppelt im Kanal (race_check 6.11.2026)
        if any(row_belongs_to(m, keys) for m in channel.members):
            return make_response({"error": "Ist schon im Kanal"}, 409)
        db.session.add(ProjectChannelMember(channel_id=channel.id, user_id=uid if uid else None,
                                            owner_id=None if uid else oid))
        db.session.commit()
        return make_response(_channel_dict(channel, ctx['role'], ctx['keys'], project), 201)

api.add_resource(ProjectChannelMembers, '/project/<int:project_id>/channel/<int:channel_id>/members')


class ProjectChannelMemberById(Resource):
    @jwt_required()
    def delete(self, project_id, channel_id, member_id):
        ctx, error = _context(project_id, channel_id)
        if error:
            return error
        row = ProjectChannelMember.query.filter_by(id=member_id, channel_id=channel_id).first()
        if not row:
            return make_response({"error": "Nicht gefunden"}, 404)
        if ctx['role'] != 'lead' and not row_belongs_to(row, ctx['keys']):
            return make_response({"error": "Nur die Projektleitung verwaltet Kanäle"}, 403)
        db.session.delete(row)
        db.session.commit()
        return make_response('', 204)

api.add_resource(ProjectChannelMemberById, '/project/<int:project_id>/channel/<int:channel_id>/members/<int:member_id>')


class ProjectChannelMessages(Resource):
    # Schreiben begrenzen (Spam); Lesen nicht -- die Oberflaeche fragt regelmaessig nach.
    method_decorators = {'post': [limiter.limit("30 per minute")]}

    @jwt_required()
    def get(self, project_id, channel_id):
        ctx, error = _context(project_id, channel_id)
        if error:
            return error
        channel = ctx['channel']
        q = ProjectChatMessage.query.filter_by(channel_id=channel.id)
        after, before = request.args.get('after', type=int), request.args.get('before', type=int)
        if after is not None:
            msgs = q.filter(ProjectChatMessage.id > after).order_by(ProjectChatMessage.id.asc()).limit(200).all()
        else:
            if before is not None:
                q = q.filter(ProjectChatMessage.id < before)
            msgs = list(reversed(q.order_by(ProjectChatMessage.id.desc()).limit(PAGE_SIZE).all()))
        if msgs and before is None:
            _mark_read(channel, ctx['keys'], ctx['identity'], msgs[-1].id)
            db.session.commit()
        return make_response({
            'messages': [_message_dict(m, ctx['keys']) for m in msgs],
            'has_more': before is None and after is None and len(msgs) == PAGE_SIZE,
        }, 200)

    @jwt_required()
    def post(self, project_id, channel_id):
        ctx, error = _context(project_id, channel_id)
        if error:
            return error
        channel = ctx['channel']
        if channel.is_closed:
            return make_response({"error": "Dieser Kanal ist geschlossen – nur noch lesen"}, 403)
        content = (request.get_json() or {}).get('content')
        content = content.strip() if isinstance(content, str) else ''
        if not content:
            return make_response({"error": "Bitte schreibe etwas"}, 400)
        if len(content) > MAX_MESSAGE_LEN:
            return make_response({"error": f"Nachricht ist zu lang (max. {MAX_MESSAGE_LEN} Zeichen)"}, 400)
        user_id, owner_id = _actor_ids(ctx['identity'])
        msg = ProjectChatMessage(channel_id=channel.id, user_id=user_id, owner_id=owner_id, content=content)
        db.session.add(msg)
        db.session.flush()
        _mark_read(channel, ctx['keys'], ctx['identity'], msg.id)
        db.session.commit()
        return make_response(_message_dict(msg, ctx['keys']), 201)

api.add_resource(ProjectChannelMessages, '/project/<int:project_id>/channel/<int:channel_id>/messages')


class ProjectChatMessageById(Resource):
    @jwt_required()
    def delete(self, project_id, message_id):
        msg = ProjectChatMessage.query.get(message_id)
        if not msg or not msg.channel or msg.channel.project_id != project_id:
            return make_response({"error": "Nachricht nicht gefunden"}, 404)
        ctx, error = _context(project_id, msg.channel_id)
        if error:
            return error
        if not row_belongs_to(msg, ctx['keys']) and ctx['role'] != 'lead':
            return make_response({"error": "Du kannst nur eigene Nachrichten löschen"}, 403)
        msg.deleted_at = datetime.utcnow()
        msg.content = ''
        db.session.commit()
        return make_response('', 204)

api.add_resource(ProjectChatMessageById, '/project/<int:project_id>/chat-message/<int:message_id>')


def remove_person_from_channels(project, keys):
    """Beim Austritt aus dem Team: aus allen Unterkanaelen nehmen (der Zugriff endet ohnehin,
    so taucht die Person aber auch nicht mehr in Mitgliederlisten auf)."""
    for channel in project.channels:
        for m in list(channel.members):
            if row_belongs_to(m, keys):
                db.session.delete(m)
