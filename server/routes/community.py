"""Community-Drehorte gemeinsam pflegen (Vorschlaege, Pruefung) und Wanderpokale (2026-10-06).
Regeln: core/community.py."""
import json
from datetime import datetime

from flask import make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource

from config import account_key, api, db, limiter
from core.collaborators import canonical_key, person_keys
from core.community import (TRAVELING, apply_changes, community_score, is_trusted, refresh_traveling,
                            serialize_edit, validate_changes)
from core.identity import get_optional_viewer, admin_required, get_current_user_identity
from core.names import short_name
from core.notifications import create_notification
from core.rental_flow import _person_name
from core.restrictions import log_admin_action, require_active_permission
from core.timefmt import utc_iso
from models import CommunityEdit, Equipment, User
from core.inputs import clean_text


def _me(identity):
    role = identity.get('role')
    return ('user', identity.get('id')) if role == 'admin' else (role, identity.get('id'))


class CommunityMe(Resource):
    @jwt_required()
    def get(self):
        identity = get_current_user_identity()
        if identity.get('role') == 'admin':
            return make_response({'score': None, 'trusted': True, 'admin': True}, 200)
        data = community_score(person_keys(identity.get('role'), identity.get('id')))
        data['open_suggestions'] = CommunityEdit.query.filter_by(status='open').count() if data['trusted'] else None
        return make_response(data, 200)


class EquipmentSuggestions(Resource):
    # Grenze ueber alle Orte (2026-10-27, B10): vorher nur "3 offene je Ort" -- 100 Orte = 300 Vorschlaege in der Warteschlange
    method_decorators = {'post': [limiter.limit("20 per day", key_func=account_key)]}

    @jwt_required()
    def get(self, id):
        """Vorschlaege zu einem Community-Ort: Vertrauenswuerdige sehen alle, sonst nur die eigenen."""
        equipment = Equipment.query.get(id)
        if not equipment:
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        identity = get_current_user_identity()
        query = CommunityEdit.query.filter_by(equipment_id=id)
        if not is_trusted(identity):
            mine = person_keys(identity.get('role'), identity.get('id'))
            conds = [db.and_(CommunityEdit.proposer_type == t, CommunityEdit.proposer_id == i) for t, i in mine]
            query = query.filter(db.or_(*conds)) if conds else query.filter(db.false())
        rows = query.order_by(CommunityEdit.created_at.desc()).limit(50).all()
        return make_response({'suggestions': [serialize_edit(e, equipment) for e in rows],
                              'can_review': is_trusted(identity)}, 200)

    @jwt_required()
    @require_active_permission()
    def post(self, id):
        """Jedes Mitglied darf eine Aenderung an einem Community-Ort vorschlagen."""
        equipment = Equipment.query.get(id)
        if not equipment or not equipment.is_community_owned or not equipment.is_active:
            return make_response({"error": "Vorschläge gibt es nur für Community-Drehorte"}, 404)
        identity = get_current_user_identity()
        data = request.get_json() or {}
        changes, error = validate_changes(equipment, data.get('changes'))
        if error:
            return make_response({"error": error}, 400)
        note = clean_text(data.get('note'))
        if len(note) < 5:
            return make_response({"error": "Bitte schreib kurz, warum (z. B. Quelle oder eigener Besuch am …)"}, 400)
        ptype, pid = _me(identity)
        open_mine = CommunityEdit.query.filter_by(equipment_id=id, proposer_type=ptype, proposer_id=pid, status='open').count()
        if open_mine >= 3:
            return make_response({"error": "Du hast hier schon 3 offene Vorschläge. Warte bitte auf die Prüfung."}, 429)
        edit = CommunityEdit(equipment_id=id, proposer_type=ptype, proposer_id=pid,
                             changes=json.dumps(changes, ensure_ascii=False), note=note[:500], status='open')
        db.session.add(edit)
        db.session.commit()
        return make_response(serialize_edit(edit, equipment), 201)


class CommunitySuggestionQueue(Resource):
    @jwt_required()
    def get(self):
        """Pruef-Warteschlange fuer Admins und vertrauenswuerdige Mitglieder."""
        identity = get_current_user_identity()
        if not is_trusted(identity):
            return make_response({"error": "Prüfen dürfen Admins und Mitglieder mit hohem Community-Score"}, 403)
        status = request.args.get('status', 'open')
        query = CommunityEdit.query
        if status != 'all':
            query = query.filter_by(status=status)
        rows = query.order_by(CommunityEdit.created_at.asc()).limit(100).all()
        eqs = {e.id: e for e in Equipment.query.filter(Equipment.id.in_({r.equipment_id for r in rows})).all()} if rows else {}
        return make_response([serialize_edit(r, eqs.get(r.equipment_id)) for r in rows], 200)


class CommunitySuggestionDecide(Resource):
    @jwt_required()
    @require_active_permission()
    def post(self, sid):
        """action: accept | modify (mit geaenderten changes) | reject (mit Begruendung)."""
        edit = CommunityEdit.query.get(sid)
        if not edit:
            return make_response({"error": "Vorschlag nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not is_trusted(identity):
            return make_response({"error": "Prüfen dürfen Admins und Mitglieder mit hohem Community-Score"}, 403)
        if edit.status != 'open':
            return make_response({"error": "Dieser Vorschlag ist schon entschieden"}, 409)
        me = person_keys(identity.get('role'), identity.get('id')) if identity.get('role') != 'admin' else []
        if identity.get('role') != 'admin' and canonical_key(edit.proposer_type, edit.proposer_id) in {canonical_key(t, i) for t, i in me}:
            return make_response({"error": "Den eigenen Vorschlag prüft jemand anderes"}, 403)
        equipment = Equipment.query.get(edit.equipment_id)
        if not equipment:
            return make_response({"error": "Anzeige nicht gefunden"}, 404)
        data = request.get_json() or {}
        action = data.get('action')
        note = clean_text(data.get('note'))[:500]
        if action == 'reject':
            if len(note) < 5:
                return make_response({"error": "Bitte begründe die Ablehnung kurz"}, 400)
            edit.status = 'rejected'
        elif action in ('accept', 'modify'):
            raw = data.get('changes') if action == 'modify' else json.loads(edit.changes or '{}')
            changes, error = validate_changes(equipment, raw)
            if error:
                return make_response({"error": error}, 400)
            apply_changes(equipment, changes)
            edit.status = 'accepted' if action == 'accept' else 'modified'
            edit.applied_changes = json.dumps(changes, ensure_ascii=False)
        else:
            return make_response({"error": "Unbekannte Aktion"}, 400)
        rtype, rid = _me(identity)
        edit.reviewer_type, edit.reviewer_id, edit.review_note, edit.decided_at = rtype, rid, note or None, datetime.utcnow()
        words = {'accepted': 'angenommen ✅', 'modified': 'mit Anpassungen angenommen ✅', 'rejected': 'abgelehnt'}
        create_notification(edit.proposer_id, edit.proposer_type, f'Dein Vorschlag wurde {words[edit.status]}',
                            f'Vorschlag zu „{equipment.name}“' + (f': {note}' if note else ''),
                            action_url=f'/equipment/{equipment.id}', action_label='Ansehen')
        db.session.commit()
        return make_response(serialize_edit(edit, equipment), 200)


class CommunityAwards(Resource):
    def get(self):
        """Aktuelle Wanderpokale mit Halter (Name + Link-Ziel)."""
        viewer_id, _ = get_optional_viewer()
        current = refresh_traveling()
        from core.community import opted_out_keys
        hidden = opted_out_keys()   # Schalter wirkt sofort, nicht erst bei der naechsten Neuvergabe
        out = []
        for kind, meta in TRAVELING.items():
            b = current.get(kind)
            item = {'kind': kind, **meta, 'holder': None}
            if b:
                if b.holder_type == 'equipment':
                    eq = Equipment.query.get(b.holder_id)
                    # Seit der Vergabe unveroeffentlicht/geloescht/intern: nicht mehr zeigen (F59 -- die Nummer einer
                    # geloeschten Anzeige kann eine neue, fremde Anzeige bekommen)
                    if (not eq or not eq.is_active or eq.org_visibility == 'internal'
                            or (eq.owner_id and canonical_key('owner', eq.owner_id) in hidden)
                            or (eq.listed_at and b.since and eq.listed_at > b.since)):   # Pokal aelter als die Anzeige = geerbt
                        out.append(item)
                        continue
                    item['holder'] = {'type': 'equipment', 'id': b.holder_id, 'name': eq.name}
                else:
                    person = User.query.get(b.holder_id) if b.holder_type == 'user' else None
                    if person is not None and person.is_admin:
                        continue
                    if canonical_key(b.holder_type, b.holder_id) in hidden:
                        out.append(item)
                        continue
                    name = _person_name(b.holder_type, b.holder_id)
                    if viewer_id is None:   # Gaeste: Vorname + Initial wie ueberall (F31; Datenschutz 8, 2026-10-27)
                        first, _, last = name.partition(' ')
                        name = short_name(first, last)
                    item['holder'] = {'type': b.holder_type, 'id': b.holder_id, 'name': name}
                item['since'], item['score'] = utc_iso(b.since), round(b.score, 1)
            out.append(item)
        return make_response(out, 200)


class AdminCommunityRequests(Resource):
    """Vorgeschlagene Community-Drehorte pruefen (2026-10-19, Vorschlag: routes/equipment.py EquipmentPublishToCommunity)."""
    @admin_required()
    def get(self):
        """status=pending (Standard) | all (auch entschiedene -- fuer Direktlinks aus Glocken, 2026-10-20)."""
        q = Equipment.query.filter_by(community_status='pending') if request.args.get('status', 'pending') == 'pending' \
            else Equipment.query.filter(Equipment.community_request.isnot(None))
        rows = q.order_by(Equipment.id.desc()).limit(200).all()
        out = []
        for eq in rows:
            req = json.loads(eq.community_request or '{}')
            out.append({'id': eq.id, 'name': eq.name, 'city': eq.city, 'state': eq.state, 'address': eq.address,
                        'postal_code': eq.postal_code, 'description': eq.description, 'image': eq.equipment_image,
                        'owner': {'id': eq.owner_id, 'name': _person_name('owner', eq.owner_id)}, **req,
                        'status': eq.community_status or ('approved' if eq.is_community_owned else 'none')})
        return make_response(out, 200)


class AdminCommunityRequestById(Resource):
    @admin_required()
    def patch(self, eid):
        eq = Equipment.query.get(eid)
        if not eq or eq.community_status != 'pending':
            return make_response({"error": "Kein offener Vorschlag"}, 404)
        data = request.get_json() or {}
        action, note = data.get('action'), ' '.join(str(data.get('note') or '').split())[:1000]
        req = json.loads(eq.community_request or '{}')
        if action == 'approve':
            from core.community_places import DISCLAIMER
            from core.place_details import parse, validate as validate_place
            details = parse(eq.place_details) or {}
            details.update({'permit': 'nicht nötig (Bedingungen beachten)', 'permit_rules': req.get('permit_rules'),
                            'sources': req.get('sources'), 'address_public': True})
            details, error = validate_place('location', details)
            if error:
                return make_response({"error": error}, 400)
            eq.place_details = json.dumps(details, ensure_ascii=False)
            if DISCLAIMER.strip() not in (eq.description or ''):
                eq.description = (eq.description or '') + DISCLAIMER
            eq.is_community_owned, eq.community_since, eq.community_status = True, datetime.utcnow(), None
            title, body = '🌍 Dein Drehort ist jetzt Community-Drehort', f'„{eq.name}“ ist öffentlich. Danke fürs Teilen!'
        elif action == 'reject':
            if len(note) < 10:
                return make_response({"error": "Bitte kurz begründen (mind. 10 Zeichen) – die Person bekommt den Text"}, 400)
            eq.community_status = 'rejected'
            title, body = '🌍 Community-Vorschlag abgelehnt', f'„{eq.name}“: {note}'
        else:
            return make_response({"error": "action: approve oder reject"}, 400)
        req.update({'decided_at': utc_iso(datetime.utcnow()), 'decision_note': note or None})
        eq.community_request = json.dumps(req, ensure_ascii=False)
        identity = get_current_user_identity()
        log_admin_action(identity.get('id'), f'community_request_{action}', 'equipment', eq.id, {'name': eq.name, 'note': note})
        from core.cases import close
        close('community_request', eq.id, ('Angenommen' if action == 'approve' else 'Abgelehnt') + (f': {note}' if note else ''))
        create_notification(eq.owner_id, 'owner', title, body, action_url=f'/equipment/{eq.id}', action_label='Ansehen')
        db.session.commit()
        return make_response({'id': eq.id, 'is_community_owned': eq.is_community_owned, 'community_status': eq.community_status}, 200)


api.add_resource(CommunityMe, '/community/me')
api.add_resource(EquipmentSuggestions, '/equipment/<int:id>/suggestions')
api.add_resource(CommunitySuggestionQueue, '/community/suggestions')
api.add_resource(CommunitySuggestionDecide, '/community/suggestions/<int:sid>/decide')
api.add_resource(CommunityAwards, '/community/awards')
api.add_resource(AdminCommunityRequests, '/admin/community-requests')
api.add_resource(AdminCommunityRequestById, '/admin/community-requests/<int:eid>')
