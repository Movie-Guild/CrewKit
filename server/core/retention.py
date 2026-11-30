"""Aufbewahrung von Ausleihen (2026-10-28, Entscheidung Gruender, GESAMTPRUEFUNG Frage 5 / F103).

Vorher versprach die Datenschutzerklaerung "3 Jahre nach Abschluss", aber nichts wurde je geloescht.
Entscheidung: nur das steuerlich Noetige 8 Jahre aufbewahren, den Rest nach 6 Monaten loeschen.

Zwei Stufen (laeuft nachts in run_all_maintenance, mehrfach harmlos):
1. INHALTE, CONTENT_DAYS nach dem Ende (Rueckgabe, Absage, Ablehnung, abgelaufene Anfrage):
   Kommentare, Zustandsberichte + Fotos, Lieferadresse, Absage-Grund, Notizen zu Aenderungen, Eltern-Zustimmung
   fuer diese Ausleihe, eingefrorene Crew-Anteile, Texte/Fotos abgeschlossener Schadensfaelle samt Fall-Notizen.
   6 Monate = Verjaehrung von Anspruechen wegen Schaeden an geliehenen/gemieteten Sachen (§§ 548, 606 BGB).
2. KERN-DATENSATZ (wer, was, wann, Status, Absage-Art, Puenktlichkeit), CORE_DAYS nach dem Ende: ganz loeschen.
   CORE_DAYS = Zeitraum der Zuverlaessigkeits-Angaben (core/reliability.WINDOW_DAYS, 2 Jahre) -- so entschieden vom
   Gruender 2026-10-28 (GESAMTPRUEFUNG Frage 5b); 6 Monate wuerde die Zuverlaessigkeit auf 6 Monate verkuerzen.
Ausnahmen: Laeuft ein Fall (Schadensfall, bestrittener Zustandsbericht, Vorschaden in Klaerung, offene Meldung,
Kaution noch reserviert), wird NICHTS geloescht. Ausleihen mit Zahlung behalten den Kern-Datensatz bis 8 Jahre nach
Ende des Jahres (§ 147 AO, Buchungsbelege) -- gibt es zurzeit nicht (keine Zahlungen ueber CrewKit).
Bilder: Sobald keine Zeile mehr auf ein Foto zeigt, raeumt core/upload_cleanup.py die Datei weg (7 + 30 Tage).
"""
from datetime import datetime, timedelta

from config import db
from core.rental_flow import DECLINED_STATUSES, local_day
from core.reliability import WINDOW_DAYS
from models import (AdminCase, AgreementComment, CaseNote, ConditionReport, DamageClaim, EquipmentDamage,
                    EquipmentStateHistory, OrderHistory, ParentalConsent, ProjectEquipment, RentalAgreement, RentalChange,
                    Report, Review)

CONTENT_DAYS = 183
CONSENT_AFTER_DELETION_DAYS = CONTENT_DAYS   # Eltern-Zustimmung zum Konto nach der Konto-Loeschung (F191): wie die zur Ausleihe
CORE_DAYS = WINDOW_DAYS
TAX_YEARS = 8
DAMAGE_OPEN = ('reported', 'under_review')            # wie core/damage_cases.OPEN
DEPOSIT_OPEN = ('authorized', 'partially_captured')   # Kaution noch reserviert / nicht abgerechnet
REPORT_OPEN = ('pending', 'investigating')


def ended_at(a):
    """Wann ist diese Ausleihe zu Ende? None = laeuft noch (nie loeschen)."""
    status = a.agreement_status
    if status == 'completed':
        return a.completed_at or _day(a.rental_end_date)
    if status == 'cancelled':
        return a.cancelled_at or a.updated_at
    if status in DECLINED_STATUSES:
        return a.owner_decided_at or a.updated_at
    if status == 'in-progress':   # nie beantwortete Anfrage: Ende = gewuenschtes Enddatum
        return _day(a.rental_end_date)
    return None


def _day(value):
    d = local_day(value)
    return datetime(d.year, d.month, d.day) if d else None


def has_open_case(a):
    if a.deposit_status in DEPOSIT_OPEN:
        return True
    if DamageClaim.query.filter(DamageClaim.agreement_id == a.id, DamageClaim.status.in_(DAMAGE_OPEN)).first():
        return True
    if ConditionReport.query.filter_by(agreement_id=a.id, status='disputed').first():
        return True
    if EquipmentDamage.query.filter(EquipmentDamage.agreement_id == a.id, EquipmentDamage.status.in_(('pending', 'disputed'))).first():
        return True
    return bool(Report.query.filter(Report.reported_agreement_id == a.id, Report.status.in_(REPORT_OPEN)).first())


def has_payment(a):
    return bool(a.payment_status or a.payment_provider or (a.deposit_status not in (None, 'none')))


def _drop_case_notes(case_type, ids):
    if ids:
        CaseNote.query.filter(CaseNote.case_type == case_type, CaseNote.case_id.in_(ids)).delete(synchronize_session=False)
        AdminCase.query.filter(AdminCase.case_type == case_type, AdminCase.case_id.in_(ids)).delete(synchronize_session=False)


def purge_content(a, now):
    AgreementComment.query.filter_by(agreement_id=a.id).delete(synchronize_session=False)
    for report in ConditionReport.query.filter_by(agreement_id=a.id).all():
        db.session.delete(report)                     # Fotos per cascade
    RentalChange.query.filter_by(agreement_id=a.id).update({'note': None}, synchronize_session=False)
    ParentalConsent.query.filter_by(agreement_id=a.id, scope='rental').delete(synchronize_session=False)
    ProjectEquipment.query.filter_by(agreement_id=a.id).update({'agreement_id': None}, synchronize_session=False)
    claims = DamageClaim.query.filter_by(agreement_id=a.id).all()
    for claim in claims:                             # Status bleibt (zaehlt fuer die Zuverlaessigkeit), Texte/Fotos weg
        claim.description = None
        claim.resolution_notes = None
        for photo in list(claim.photos):
            db.session.delete(photo)
    _drop_case_notes('damage_claim', [c.id for c in claims])
    a.delivery_address = None
    a.cancel_reason = None
    a.responsibility_snapshot = None
    a.content_purged_at = now


def purge_core(a):
    claims = [c.id for c in DamageClaim.query.filter_by(agreement_id=a.id).all()]
    _drop_case_notes('damage_claim', claims)
    Review.query.filter_by(agreement_id=a.id).update({'agreement_id': None}, synchronize_session=False)
    EquipmentDamage.query.filter_by(agreement_id=a.id).update({'agreement_id': None}, synchronize_session=False)
    Report.query.filter_by(reported_agreement_id=a.id).update({'reported_agreement_id': None}, synchronize_session=False)
    ParentalConsent.query.filter_by(agreement_id=a.id).delete(synchronize_session=False)
    ProjectEquipment.query.filter_by(agreement_id=a.id).update({'agreement_id': None}, synchronize_session=False)
    item = a.cart_item
    db.session.delete(a)                              # Kommentare, Aenderungen, Berichte, Schadensfaelle per cascade
    # Anfrage-Sammlung (Cart/CartItem) ohne Ausleihe nicht stehen lassen -- sonst taucht sie als ungesendete Anfrage auf
    if item and all(x.id == a.id for x in item.agreements):
        cart = item.cart
        db.session.delete(item)
        if cart and all(ci.id == item.id for ci in cart.cart_item):
            db.session.delete(cart)


def purge_old_agreements(now=None):
    """-> {'content': n, 'core': n, 'kept_open': n}"""
    now = now or datetime.utcnow()
    content_cut = now - timedelta(days=CONTENT_DAYS)
    core_cut = now - timedelta(days=CORE_DAYS)
    stats = {'content': 0, 'core': 0, 'kept_open': 0}
    for a in RentalAgreement.query.filter(RentalAgreement.agreement_status.notin_(('active', 'both-accepted', 'promoting'))).all():
        end = ended_at(a)
        if not end or end >= content_cut:
            continue
        if has_open_case(a):
            stats['kept_open'] += 1
            continue
        if end < core_cut:
            if not has_payment(a) or end.year + TAX_YEARS < now.year:
                purge_core(a)
                stats['core'] += 1
                continue
        if not a.content_purged_at:
            purge_content(a, now)
            stats['content'] += 1
    if stats['content'] or stats['core']:
        db.session.commit()
    return stats


def purge_account_consents(now=None):
    """Eltern-Zustimmung zum KONTO nach der Konto-Loeschung (F191, 2026-11-06; Entscheidung Gruender: "an die Fristen aehnlicher
    Felder halten" = Eltern-Zustimmung zur Ausleihe, 6 Monate, s. o. CONTENT_DAYS). Laeuft nachts (run_all_maintenance), mehrfach harmlos.
    - BESTAETIGTE Zustimmung (scope 'account'): CONSENT_AFTER_DELETION_DAYS nach `users.anonymized_at` -- bis dahin bleibt sie als
      Nachweis, falls Eltern oder Kind nach der Loeschung streiten, ob das Konto erlaubt war. Danach ganz weg.
    - NICHT bestaetigte (offen/abgelehnt, jeder scope): sofort. Sie beweisen nichts und enthalten nur die Adresse einer Dritten.
      (anonymize_account loescht sie schon beim Loeschen; dieser Lauf faengt Nachzuegler.)
    - Zeilen OHNE Konto (Konto wurde hart geloescht): sofort.
    Zustimmungen zu einer AUSLEIHE (scope 'rental', bestaetigt) folgen der Ausleihe (purge_content/purge_core) -- nicht hier:
    bei einem offenen Fall bleiben sie, auch wenn das Konto schon geloescht ist.
    -> {'expired': n, 'unconfirmed': n, 'orphans': n}"""
    from sqlalchemy import select
    from models import User
    now = now or datetime.utcnow()
    cut = now - timedelta(days=CONSENT_AFTER_DELETION_DAYS)
    deleted = select(User.id).where(User.anonymized_at.isnot(None))
    stats = {
        'expired': ParentalConsent.query.filter(
            ParentalConsent.scope == 'account',
            ParentalConsent.user_id.in_(select(User.id).where(User.anonymized_at.isnot(None), User.anonymized_at < cut)),
        ).delete(synchronize_session=False),
        'unconfirmed': ParentalConsent.query.filter(
            ParentalConsent.status != 'confirmed', ParentalConsent.user_id.in_(deleted),
        ).delete(synchronize_session=False),
        'orphans': ParentalConsent.query.filter(~ParentalConsent.user_id.in_(select(User.id))).delete(synchronize_session=False),
    }
    if any(stats.values()):
        db.session.commit()
    return stats


def scrub_legacy_rows():
    """EquipMe-Reste mit Personendaten (2026-10-28, GESAMTPRUEFUNG B14), mehrfach harmlos:
    - OrderHistory ("Bestellungen"): Kopie jeder bestaetigten Ausleihe mit Name, Geraet, Zeitraum und Lieferadresse.
      Nie angezeigt, entsteht seit 2026-10-28 nicht mehr -- alles loeschen (die Ausleihe selbst bleibt).
    - Bestands-Verlauf (EquipmentStateHistory): "Anna Muster has rented 1 Sony A7" -> "rented" (Mengen bleiben).
    -> {'orders': n, 'state_names': n}"""
    orders = OrderHistory.query.delete(synchronize_session=False)
    named = 0
    for col in (EquipmentStateHistory.new_state, EquipmentStateHistory.previous_state):
        named += EquipmentStateHistory.query.filter(col.like('% has rented %')).update(
            {col: 'rented'}, synchronize_session=False)
    if orders or named:
        db.session.commit()
    return {'orders': orders, 'state_names': named}
