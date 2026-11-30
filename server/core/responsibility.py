"""Verantwortung in Projekt-Ausleihen (2026-10-06, Entscheidung des Nutzers: "passt").

Aussen (gegenueber der Verleiher:in) haftet die Person, die die Ausleihe bestaetigt hat
("buchende Person"). Innen (in der Crew) gibt es Prozent-Anteile:
  - je Geraet (ProjectEquipment) oder fuer alle Geraete des Projekts (project_equipment_id = None);
    geraetebezogene Anteile gehen vor.
  - Den Rest traegt die buchende Person.
  - Vorschlagen duerfen Projekt-Admins (Ersteller:in, Admin) und die buchende Person. Die betroffene
    Person muss annehmen. Schlaegt die Person selbst eine Aenderung vor (z. B. weniger), muss die
    Projekt-Seite (Admin oder buchende Person, nicht sie selbst) zustimmen. Niemandem kann Haftung
    aufgezwungen werden.
  - Ab der Uebergabe ist der Stand fuer diese Ausleihe eingefroren (RentalAgreement.responsibility_snapshot).
  - Streit: Moderation ("Problem melden") -- die Ersteller:in hat nur das Vorschlagsrecht.
"""
import json
from datetime import datetime

from core.collaborators import canonical_key, person_keys

ACTIVE = 'active'


def _name(kind, pid):
    from core.rental_flow import _person_name
    return _person_name(kind, pid)


def booker_of(pe):
    """Haupt-Konto der buchenden Person einer Projekt-Ausleihe (oder None)."""
    from models import RentalAgreement
    if not pe or not pe.agreement_id:
        return None
    agreement = RentalAgreement.query.get(pe.agreement_id)
    return canonical_key('user', agreement.user_id) if agreement and agreement.user_id else None


def is_frozen(pe):
    from models import RentalAgreement
    if not pe or not pe.agreement_id:
        return False
    agreement = RentalAgreement.query.get(pe.agreement_id)
    return bool(agreement and (agreement.handed_over_at or agreement.agreement_status == 'completed'))


def rows_for(project_id, pe_id, statuses=(ACTIVE,)):
    from models import ProjectResponsibility
    return ProjectResponsibility.query.filter(ProjectResponsibility.project_id == project_id,
                                              ProjectResponsibility.project_equipment_id.is_(None) if pe_id is None
                                              else ProjectResponsibility.project_equipment_id == pe_id,
                                              ProjectResponsibility.status.in_(statuses)).all()


def effective(project, pe):
    """Gueltige Anteile fuer ein Geraet: geraetebezogene, sonst projektweite; Rest = buchende Person."""
    rows = [r for r in rows_for(project.id, pe.id) if r.percent > 0] if pe else []
    scope = 'equipment'
    if not rows:
        rows = [r for r in rows_for(project.id, None) if r.percent > 0]
        scope = 'project'
    shares = [{'person': {'type': r.person_type, 'id': r.person_id, 'name': _name(r.person_type, r.person_id)},
               'percent': r.percent, 'id': r.id} for r in rows]
    booker = booker_of(pe)
    rest = max(0, 100 - sum(s['percent'] for s in shares))
    if booker:
        mine = next((s for s in shares if (s['person']['type'], s['person']['id']) == booker), None)
        if mine:
            mine['percent'] += rest
            mine['booker'] = True
        elif rest:
            shares.append({'person': {'type': booker[0], 'id': booker[1], 'name': _name(*booker)}, 'percent': rest,
                           'booker': True, 'rest': True})
    elif rest:
        shares.append({'person': None, 'percent': rest, 'rest': True})
    return {'scope': scope if rows else 'none', 'shares': shares}


def scope_sum(project_id, pe_id, exclude_ids=()):
    return sum(r.percent for r in rows_for(project_id, pe_id) if r.id not in exclude_ids)


def is_member(project, key):
    from core.project_access import member_is_active, row_belongs_to
    keys = person_keys(*key)
    if row_belongs_to(project, keys):
        return True
    return any(row_belongs_to(m, keys) and member_is_active(m) for m in project.members)


def project_side(project, identity, pe):
    """Darf fuer die Projekt-Seite handeln (Projekt-Admin oder buchende Person dieses Geraets)?"""
    from core.project_access import is_project_admin
    if is_project_admin(project, identity.get('id'), identity.get('role')):
        return True
    booker = booker_of(pe)
    return bool(booker and booker in {canonical_key(t, i) for t, i in person_keys(identity.get('role'), identity.get('id'))})


def snapshot(agreement):
    """Bei der Uebergabe: aktuellen Stand fuer diese Ausleihe einfrieren (einmal)."""
    from models import Project, ProjectEquipment
    if agreement.responsibility_snapshot:
        return
    pe = ProjectEquipment.query.filter_by(agreement_id=agreement.id).first()
    if not pe:
        return
    project = Project.query.get(pe.project_id)
    if not project:
        return
    data = effective(project, pe)
    data.update({'frozen_at': datetime.utcnow().isoformat() + 'Z', 'project_id': project.id,
                 'project_title': project.title, 'pe_id': pe.id})
    agreement.responsibility_snapshot = json.dumps(data, ensure_ascii=False)


def for_agreement(agreement):
    """Anteile fuer die Ansicht einer Ausleihe: eingefroren oder aktuell (+ Aufteilung von Schaeden)."""
    from models import DamageClaim, Project, ProjectEquipment
    if agreement.responsibility_snapshot:
        data = json.loads(agreement.responsibility_snapshot)
        data['frozen'] = True
    else:
        pe = ProjectEquipment.query.filter_by(agreement_id=agreement.id).first()
        project = Project.query.get(pe.project_id) if pe else None
        if not project:
            return None
        data = effective(project, pe)
        data.update({'frozen': False, 'project_id': project.id, 'project_title': project.title, 'pe_id': pe.id})
    claims = DamageClaim.query.filter(DamageClaim.agreement_id == agreement.id,
                                      DamageClaim.status.in_(('resolved_deposit', 'resolved_insurer'))).all()
    total = sum((c.deposit_amount_applied_cents or c.amount_claimed_cents or 0) for c in claims)
    if total:
        data['damage_total_cents'] = total
        for s in data['shares']:
            s['damage_cents'] = round(total * s['percent'] / 100)
    return data
