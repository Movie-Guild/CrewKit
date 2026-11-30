"""Projekt loeschen ohne Reste (2026-10-27, B8 Gesamtpruefung).

Vorher: db.session.delete(project). Per cascade gingen Termine, Orte, Bedarf, Crew, Mitglieder, Aufgaben, Kommentare,
Bewerbungen und Team-Chat mit -- aber NICHT:
- Kosten (ProjectExpense) und Verantwortungs-Anteile (ProjectResponsibility): ohne Beziehung, blieben als Waisen.
  SQLite vergibt die Nummer der zuletzt angelegten Zeile neu -- das naechste Projekt "erbte" fremde Ausgaben (F59-Muster).
- fuers eigene Projekt geblockte Tage am eigenen Equipment (Grund "Eigenes Projekt „…“ (#id)"): blieben fuer immer gesperrt.
Jetzt: diese Reste loeschen, Inhalte loeschen, die Zeile als leerer Platzhalter (status 'deleted') behalten -- damit die
Nummer nie neu vergeben wird (Glocken, Chat-Verweise, Meldungen zeigen sonst auf ein fremdes neues Projekt).
"""
from config import db

DELETED = 'deleted'


def own_block_filter(project_id):
    """Sperrtage, die fuer dieses Projekt am eigenen Equipment gesetzt wurden (core/rental_flow._own_block_reason).
    Ueber die Nummer, nicht den Titel: nach einer Umbenennung fand die alte Suche sie nicht mehr."""
    from models import EquipmentBlockedDate
    return db.and_(EquipmentBlockedDate.reason.like('Eigenes Projekt%'),
                   EquipmentBlockedDate.reason.like(f'%(#{int(project_id)})'))


def open_rentals(project):
    """Anzahl offener/laufender Ausleihen aus dem Projekt-Bedarf (Loeschen wuerde den Bezug zerreissen)."""
    from core.account_deletion import CLOSED_AGREEMENT_STATUSES
    from models import RentalAgreement
    ids = [pe.agreement_id for pe in project.equipment_needs if pe.agreement_id]
    if not ids:
        return 0
    return RentalAgreement.query.filter(RentalAgreement.id.in_(ids),
                                        RentalAgreement.agreement_status.notin_(CLOSED_AGREEMENT_STATUSES)).count()


def remove_project(project):
    """Inhalte und Reste loeschen, Platzhalter-Zeile behalten. Commit macht der Aufrufer."""
    from models import EquipmentBlockedDate, ProjectExpense, ProjectResponsibility
    pid = project.id
    ProjectExpense.query.filter_by(project_id=pid).delete(synchronize_session=False)
    ProjectResponsibility.query.filter_by(project_id=pid).delete(synchronize_session=False)
    EquipmentBlockedDate.query.filter(own_block_filter(pid)).delete(synchronize_session=False)
    for rel in ('dates', 'locations', 'equipment_needs', 'crew_needs', 'images', 'links', 'members', 'tasks',
                'reactions', 'comments', 'applications', 'channels'):
        for row in list(getattr(project, rel)):
            db.session.delete(row)
    project.status = DELETED
    project.is_published = False
    project.privacy = 'private'
    project.title = 'Gelöschtes Projekt'
    for field in ('description', 'genre', 'creator_role', 'tags', 'result_description', 'result_video_url', 'cover_image',
                  'tagline', 'moderation_reason'):
        setattr(project, field, None)
