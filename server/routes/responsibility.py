"""Verantwortungs-Anteile in Projekt-Ausleihen (2026-10-06). Regeln: core/responsibility.py."""
from datetime import datetime

from flask import make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource

from config import api, db
from core.collaborators import canonical_key
from core.identity import agreement_side, get_current_user_identity
from core.notifications import create_notification
from core.project_access import get_project_permission
from core.responsibility import (booker_of, effective, for_agreement, is_frozen, is_member, project_side,
                                 rows_for, scope_sum)
from core.restrictions import require_active_permission
from core.timefmt import utc_iso
from models import Equipment, Project, ProjectEquipment, ProjectResponsibility, RentalAgreement
from core.inputs import clean_text, mapping, record_id


def _me(identity):
    return canonical_key(identity.get('role'), identity.get('id'))


def _row(r):
    from core.rental_flow import _person_name
    return {'id': r.id, 'pe_id': r.project_equipment_id, 'person': {'type': r.person_type, 'id': r.person_id,
            'name': _person_name(r.person_type, r.person_id)}, 'percent': r.percent, 'status': r.status,
            'proposed_by': {'type': r.proposed_by_type, 'id': r.proposed_by_id,
                            'name': _person_name(r.proposed_by_type, r.proposed_by_id)},
            'replaces_id': r.replaces_id, 'note': r.note, 'created_at': utc_iso(r.created_at),
            'decided_at': utc_iso(r.decided_at)}


class ProjectResponsibilities(Resource):
    @jwt_required()
    def get(self, pid):
        project = Project.query.get(pid)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if get_project_permission(project, identity.get('id'), identity.get('role')) is None:
            return make_response({"error": "Nur für das Projekt-Team"}, 403)
        me = _me(identity)
        rows = ProjectResponsibility.query.filter(ProjectResponsibility.project_id == pid,
                                                  ProjectResponsibility.status.in_(('active', 'proposed'))).all()
        needs = []
        for pe in ProjectEquipment.query.filter(ProjectEquipment.project_id == pid, ProjectEquipment.equipment_id.isnot(None)).all():
            eq = Equipment.query.get(pe.equipment_id)
            booker = booker_of(pe)
            needs.append({'pe_id': pe.id, 'name': eq.name if eq else pe.category, 'agreement_id': pe.agreement_id,
                          'booker': {'type': booker[0], 'id': booker[1]} if booker else None,
                          'frozen': is_frozen(pe), 'effective': effective(project, pe),
                          'can_propose': project_side(project, identity, pe)})
        out = []
        for r in rows:
            item = _row(r)
            pe = ProjectEquipment.query.get(r.project_equipment_id) if r.project_equipment_id else None
            holder_proposed = (r.proposed_by_type, r.proposed_by_id) == (r.person_type, r.person_id)
            item['can_answer'] = r.status == 'proposed' and (
                (not holder_proposed and me == (r.person_type, r.person_id)) or
                (holder_proposed and me != (r.person_type, r.person_id) and project_side(project, identity, pe)))
            item['can_withdraw'] = r.status == 'proposed' and me == (r.proposed_by_type, r.proposed_by_id)
            out.append(item)
        from core.project_access import is_project_admin
        return make_response({'rows': out, 'needs': needs,
                              'project_wide': [x for x in out if x['pe_id'] is None],
                              'can_propose_project_wide': is_project_admin(project, identity.get('id'), identity.get('role'))}, 200)

    @jwt_required()
    @require_active_permission()
    def post(self, pid):
        """Anteil vorschlagen (neu oder Aenderung eines aktiven Anteils, percent 0 = entfernen)."""
        project = Project.query.get(pid)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        data = request.get_json() or {}
        pe = None
        if data.get('pe_id'):
            pe_nr = record_id(data['pe_id'])   # Liste/Objekt/Text als Nummer: sauberes 404 statt Datenbank-Fehler (Feld-Sonde 6.11.2026)
            pe = ProjectEquipment.query.filter_by(id=pe_nr, project_id=pid).first() if pe_nr else None
            if not pe:
                return make_response({"error": "Bedarf nicht gefunden"}, 404)
            if is_frozen(pe):
                return make_response({"error": "Seit der Übergabe ist die Verteilung für dieses Gerät eingefroren"}, 409)
        person = mapping(data.get('person'))
        person_nr = record_id(person.get('id'))   # "abc"/Liste/Objekt gab ValueError/TypeError (500) bei int() (Feld-Sonde 6.11.2026)
        if person.get('type') not in ('user', 'owner') or not person_nr:
            return make_response({"error": "Bitte wähle eine Person"}, 400)
        holder = canonical_key(person['type'], person_nr)
        if not is_member(project, holder):
            return make_response({"error": "Anteile gehen nur an Mitglieder des Projekt-Teams"}, 400)
        try:
            if isinstance(data.get('percent'), bool):
                raise TypeError   # true zaehlte als 1 % (Feld-Sonde 22.11., Geschwister)
            percent = int(data.get('percent'))
        except (TypeError, ValueError):
            return make_response({"error": "Bitte gib Prozent an (0–100)"}, 400)
        if not 0 <= percent <= 100:
            return make_response({"error": "Bitte gib Prozent an (0–100)"}, 400)
        me = _me(identity)
        is_holder = me == holder
        if not is_holder and not (project_side(project, identity, pe) if pe else
                                  get_project_permission(project, identity.get('id'), identity.get('role')) in ('creator', 'admin')):
            return make_response({"error": "Vorschlagen dürfen Projekt-Admins, die buchende Person und die betroffene Person selbst"}, 403)
        pe_id = pe.id if pe else None
        current = next((r for r in rows_for(pid, pe_id) if (r.person_type, r.person_id) == holder), None)
        if not current and percent == 0:
            return make_response({"error": "0 % geht nur, um einen bestehenden Anteil zu entfernen"}, 400)
        if any((r.person_type, r.person_id) == holder for r in rows_for(pid, pe_id, ('proposed',))):
            return make_response({"error": "Für diese Person gibt es schon einen offenen Vorschlag"}, 409)
        if scope_sum(pid, pe_id, exclude_ids={current.id} if current else ()) + percent > 100:
            return make_response({"error": "Zusammen wären es mehr als 100 %"}, 400)
        row = ProjectResponsibility(project_id=pid, project_equipment_id=pe_id, person_type=holder[0], person_id=holder[1],
                                    percent=percent, status='proposed', proposed_by_type=me[0], proposed_by_id=me[1],
                                    replaces_id=current.id if current else None, note=clean_text(data.get('note'))[:300] or None)
        db.session.add(row)
        db.session.flush()
        what = f'{percent} % Verantwortung' + (' für alle Geräte' if pe_id is None else '') + f' im Projekt „{project.title}“'
        if is_holder:
            # Person selbst schlaegt vor -> Projekt-Ersteller:in bekommt Bescheid (Admin oder buchende Person stimmt zu)
            creator = canonical_key('user', project.user_id) if project.user_id else canonical_key('owner', project.owner_id)
            create_notification(creator[1], creator[0], '⚖️ Änderung der Verantwortung', f'Vorschlag: {what}. Bitte prüfen.',
                                action_url=f'/project/{pid}', action_label='Ansehen')
        else:
            create_notification(holder[1], holder[0], '⚖️ Verantwortung vorgeschlagen', f'Vorschlag für dich: {what}. Bitte annehmen oder ablehnen.',
                                action_url=f'/project/{pid}', action_label='Ansehen')
        db.session.commit()
        return make_response(_row(row), 201)


class ResponsibilityAnswer(Resource):
    @jwt_required()
    @require_active_permission()
    def post(self, rid):
        row = ProjectResponsibility.query.get(rid)
        if not row or row.status != 'proposed':
            return make_response({"error": "Kein offener Vorschlag"}, 404)
        project = Project.query.get(row.project_id)
        pe = ProjectEquipment.query.get(row.project_equipment_id) if row.project_equipment_id else None
        identity = get_current_user_identity()
        me = _me(identity)
        action = (request.get_json() or {}).get('action')
        holder = (row.person_type, row.person_id)
        if action == 'withdraw':
            if me != (row.proposed_by_type, row.proposed_by_id):
                return make_response({"error": "Zurückziehen kann nur, wer vorgeschlagen hat"}, 403)
            row.status, row.decided_at = 'withdrawn', datetime.utcnow()
            db.session.commit()
            return make_response(_row(row), 200)
        holder_proposed = (row.proposed_by_type, row.proposed_by_id) == holder
        allowed = (me == holder) if not holder_proposed else (me != holder and project_side(project, identity, pe))
        if not allowed:
            return make_response({"error": "Zustimmen muss die andere Seite"}, 403)
        if pe and is_frozen(pe):
            return make_response({"error": "Seit der Übergabe ist die Verteilung eingefroren"}, 409)
        if action == 'accept':
            old = ProjectResponsibility.query.get(row.replaces_id) if row.replaces_id else None
            if scope_sum(row.project_id, row.project_equipment_id, exclude_ids={old.id} if old else ()) + row.percent > 100:
                return make_response({"error": "Zusammen wären es inzwischen mehr als 100 %"}, 409)
            if old and old.status == 'active':
                old.status = 'superseded'
            row.status = 'active'
        elif action == 'decline':
            row.status = 'declined'
        else:
            return make_response({"error": "Unbekannte Aktion"}, 400)
        row.decided_at = datetime.utcnow()
        word = 'angenommen ✅' if row.status == 'active' else 'abgelehnt'
        create_notification(row.proposed_by_id, row.proposed_by_type, f'⚖️ Verantwortung {word}',
                            f'{row.percent} % im Projekt „{project.title}“', action_url=f'/project/{project.id}', action_label='Ansehen')
        db.session.commit()
        return make_response(_row(row), 200)


class AgreementResponsibility(Resource):
    @jwt_required()
    def get(self, id):
        agreement = RentalAgreement.query.get(id)
        if not agreement:
            return make_response({"error": "Ausleihe nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if agreement_side(identity, agreement) not in ('user', 'owner') and identity.get('role') != 'admin':
            # Crew-Mitglieder des Projekts duerfen die Verteilung auch sehen
            pe = ProjectEquipment.query.filter_by(agreement_id=id).first()
            project = Project.query.get(pe.project_id) if pe else None
            if not project or get_project_permission(project, identity.get('id'), identity.get('role')) is None:
                return make_response({"error": "Keine Berechtigung"}, 403)
        return make_response(for_agreement(agreement) or {}, 200)


api.add_resource(ProjectResponsibilities, '/project/<int:pid>/responsibility')
api.add_resource(ResponsibilityAnswer, '/project/responsibility/<int:rid>/answer')
api.add_resource(AgreementResponsibility, '/rental/agreements/<int:id>/responsibility')
