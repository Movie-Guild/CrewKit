"""Konto-Loeschung nach DSGVO Art. 17: Blocker pruefen, anonymisieren, verzoegerte Loeschung. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
import secrets
import stripe
from config import app, db
from core.mail import send_security_notice_email
from core.uploads import _delete_uploaded_file
from datetime import datetime
from models import (
    Collaboration,
    DamageClaim,
    Equipment,
    EquipmentOwner,
    ProjectChannelMember,
    ProjectChannelRead,
    RentalAgreement,
    Report,
    User,
)
# --- Ende Importe ---


# --- Konto-Loeschung (2026-09-25, Art. 17 DSGVO) ---
# Zustand mit rechtlicher Rechtfertigung: geloescht werden darf ein Account SOFORT,
# ausser es haengen noch offene Vorgaenge dran (laufende Ausleihe, offene Schadens-
# oder Verhaltensmeldung) -- diese Daten muessen fuer Streitfaelle/gesetzliche
# Aufbewahrungspflichten erhalten bleiben. In dem Fall wird der Account nur
# "versteckt" (fuer alle ausser sich selbst, Admin und Konfliktpartei:innen
# unsichtbar) und automatisch final geloescht, sobald die Vorgaenge geklaert sind
# (siehe maintenance_finalize_pending_deletions unten).
# 'cancelled' fehlte bis 2026-10-21: eine abgesagte Ausleihe blockierte die Loeschung fuer immer.
CLOSED_AGREEMENT_STATUSES = (
    'completed', 'cancelled', 'Both Parties Declined',
    'Owner has DECLINED this agreement', 'User has DECLINED this agreement',
)

OPEN_REPORT_STATUSES = ('pending', 'investigating')

OPEN_DAMAGE_CLAIM_STATUSES = ('reported', 'under_review')

def get_deletion_blockers(entity, role):
    """Liste menschenlesbarer Gruende (deutsch), warum entity (User oder
    EquipmentOwner, role='user'/'owner') gerade NICHT endgueltig geloescht werden
    darf. Leere Liste = nichts spricht dagegen, sofort loeschen/anonymisieren."""
    blockers = []
    id_field = 'user_id' if role == 'user' else 'owner_id'

    agreements = RentalAgreement.query.filter(getattr(RentalAgreement, id_field) == entity.id).all()
    open_agreements = [a for a in agreements if a.agreement_status not in CLOSED_AGREEMENT_STATUSES]
    if open_agreements:
        blockers.append(f"{len(open_agreements)} laufende Ausleihvereinbarung(en)")

    agreement_ids = [a.id for a in agreements]
    if agreement_ids:
        open_claims = DamageClaim.query.filter(
            DamageClaim.agreement_id.in_(agreement_ids),
            DamageClaim.status.in_(OPEN_DAMAGE_CLAIM_STATUSES),
        ).count()
        if open_claims:
            blockers.append(f"{open_claims} offene Schadensmeldung(en)")

    reported_field = 'reported_user_id' if role == 'user' else 'reported_owner_id'
    open_reports = Report.query.filter(
        db.or_(
            db.and_(Report.reporter_id == entity.id, Report.reporter_type == role),
            getattr(Report, reported_field) == entity.id,
        ),
        Report.status.in_(OPEN_REPORT_STATUSES),
    ).count()
    if open_reports:
        blockers.append(f"{open_reports} offene Meldung(en)/Beschwerde(n)")

    return blockers

def person_blockers(entity, role):
    """Blocker fuer die ganze Person: Nutzerkonto UND Shadow-Owner (gleiche E-Mail). Vorher nur das eine Konto --
    Ausleihen, in denen die Person verleiht, zaehlten beim Loeschen des Nutzerkontos nicht."""
    from core.sessions import person_accounts
    user, owner = person_accounts(entity)
    return ((get_deletion_blockers(user, 'user') if user else [])
            + (get_deletion_blockers(owner, 'owner') if owner else []))


def anonymize_person(entity):
    """Nutzerkonto UND Shadow-Owner anonymisieren (2026-10-21). Vorher blieb beim Loeschen des Nutzerkontos das
    Anbieter-Konto mit Name, Adresse, Telefon, E-Mail und aktiven Anzeigen bestehen -- und liess sich mit dem
    alten Passwort weiter anmelden (Login fand kein Nutzerkonto mehr und nahm das Anbieter-Konto)."""
    from core.sessions import person_accounts
    user, owner = person_accounts(entity)   # vor dem Anonymisieren: danach ist die E-Mail (und damit die Verknuepfung) weg
    first = True
    for acc, role in ((user, 'user'), (owner, 'owner')):
        if acc is not None and not acc.anonymized_at:
            anonymize_account(acc, role, notify=first)
            first = False


def anonymize_account(entity, role, notify=True):
    """Loescht unwiderruflich alle personenbezogenen Felder eines Accounts (Art. 17
    DSGVO). Die Zeile selbst bleibt bestehen -- Nachrichten, Bewertungen und
    Ausleihvereinbarungen anderer Nutzer:innen haengen per Fremdschluessel daran
    und wuerden sonst mitgeloescht (das war der Bug vorher: db.session.delete()
    riss ueber cascade="all, delete" u.a. Reviews MIT, die ANDERE ueber diese
    Person geschrieben hatten -- ein Manipulationsvektor gegen das eigene
    Bewertungssystem). Login wird durch einen niemandem bekannten Zufalls-Hash
    unmoeglich gemacht, ganz ohne die Sperr-Flags anzufassen (die haben eine
    andere Bedeutung: Admin-Massnahme statt Selbstloeschung)."""
    label = 'Nutzer' if role == 'user' else 'Anbieter'
    # VOR dem Scrubben verschicken -- danach ist die echte E-Mail-Adresse weg.
    # Laeuft auch beim spaeteren automatischen Abschluss durch den Wartungsjob
    # (maintenance_finalize_pending_deletions), nicht nur bei der sofortigen
    # Loeschung -- beide Faelle rufen anonymize_account() auf. Bei Nutzer + Anbieter-Konto nur eine Mail.
    if notify:
        send_security_notice_email(entity.email, entity.firstName, 'account_deleted')
    _delete_uploaded_file(entity.profileImage)

    entity.firstName = 'Gelöschter'
    entity.lastName = label
    # Admin-Rechte enden mit dem Konto (2026-10-16, Sicherheits-Review) -- sonst stand ein
    # geloeschtes Konto weiter als Admin/Super-Admin in der Liste und in admin_accounts.py.
    if hasattr(entity, 'is_admin'):
        entity.is_admin = False
        entity.is_super_admin = False
    entity.email = f"deleted-{role}-{entity.id}@deleted.example.org"
    entity.password_hash = secrets.token_urlsafe(32)
    entity.phone = None
    entity.bio = None
    entity.profession = None
    entity.address = None
    entity.address_line_2 = None
    entity.postal_code = None
    entity.city = None
    entity.state = None
    entity.country = None
    entity.date_of_birth = None
    entity.profileImage = None
    if hasattr(entity, 'website'):
        entity.website = None
    if hasattr(entity, 'instagram'):
        entity.instagram = None
    if hasattr(entity, 'usage_purposes'):
        entity.usage_purposes = None
    entity.anonymized_at = datetime.utcnow()
    # Zwei-Faktor-Geheimnis + Wiederherstellungs-Codes (2026-10-20, core/two_factor.py)
    from models import AccountTotp
    AccountTotp.query.filter_by(account_type='owner' if role == 'owner' else 'user', account_id=entity.id).delete(synchronize_session=False)
    # Web-Push-Abos (core/push.py): danach geht kein Hinweis mehr aufs Geraet der geloeschten Person
    from models import PushSubscription
    PushSubscription.query.filter_by(account_type='owner' if role == 'owner' else 'user', account_id=entity.id).delete(synchronize_session=False)
    # Kalender-Link "Meine Drehtage" (core/calendar_feed.py): danach liefert der Link nichts mehr
    if role != 'owner':
        from models import CalendarFeedToken
        CalendarFeedToken.query.filter_by(user_id=entity.id).delete(synchronize_session=False)
    # Link-Tokens (Bestaetigung, Passwort-Reset, E-Mail-Aenderung, Institution): enthalten die E-Mail-Adresse (F189, 2026-11-05)
    from core.mail import delete_tokens_of_account
    delete_tokens_of_account(role, entity.id)
    # Eltern-Zustimmung (F191, 2026-11-06): offene/abgelehnte Anfragen sofort weg (nur die Adresse einer Dritten, kein Nachweis).
    # Bestaetigte bleiben als Nachweis 6 Monate, dann loescht sie der Nachtjob (core/retention.purge_account_consents).
    if role == 'user':
        from models import ParentalConsent
        ParentalConsent.query.filter(ParentalConsent.user_id == entity.id,
                                     ParentalConsent.status != 'confirmed').delete(synchronize_session=False)
    # Kollaborateur-Verbindungen und offene Anfragen dieser Person entfernen
    # (core/collaborators.py) -- danach sieht niemand mehr etwas ueber sie.
    Collaboration.query.filter(db.or_(
        db.and_(Collaboration.requester_type == role, Collaboration.requester_id == entity.id),
        db.and_(Collaboration.target_type == role, Collaboration.target_id == entity.id),
    )).delete(synchronize_session=False)
    # Team-Chat: aus allen Kanaelen nehmen; geschriebene Nachrichten bleiben (wie private
    # Nachrichten), erscheinen aber unter "Geloeschter Nutzer" (routes/project_chat.py).
    col = 'user_id' if role == 'user' else 'owner_id'
    for model in (ProjectChannelMember, ProjectChannelRead):
        model.query.filter(getattr(model, col) == entity.id).delete(synchronize_session=False)
    # Institutionen (Befund 2026-10-07): Mitgliedschaften enden, die gespeicherte Hochschul-Adresse
    # wird geloescht. Gruender-Zeilen bleiben (sonst waere die Institution ohne Gruender:in), aber ohne Adresse.
    from core.collaborators import canonical_key
    from core.org_domains import invalidate_tokens
    from models import OrgMember
    keys = {(role, entity.id), canonical_key(role, entity.id)}
    rows = {r.id: r for k in keys for r in OrgMember.query.filter_by(person_type=k[0], person_id=k[1]).all()}
    for m in rows.values():
        invalidate_tokens(f'org_join_{m.org_id}', (m.person_type, m.person_id))
        if m.role == 'owner':
            m.domain_email = m.domain_email_pending = None
            m.domain_confirmed_at = m.reconfirm_sent_at = None
        else:
            db.session.delete(m)

    if role == 'owner':
        # Aktive Anzeigen dieses Anbieters sind jetzt herrenlos -- aus dem
        # Katalog nehmen, Historie (Ausleihen/Bewertungen) bleibt erhalten,
        # gleiches Muster wie beim Archivieren einzelner Anzeigen.
        for eq in Equipment.query.filter_by(owner_id=entity.id, is_active=True).all():
            eq.is_active = False
        if entity.stripe_id:
            try:
                stripe.Account.delete(entity.stripe_id)
            except Exception as e:
                print(f"Stripe-Account {entity.stripe_id} konnte bei Loeschung nicht entfernt werden: {e}")
            entity.stripe_id = None

def request_account_deletion(entity, role):
    """Zentrale Logik fuer DELETE /user/<id> und DELETE /equipment_owner/<id>.
    Gibt (result_dict, already_anonymized: bool) zurueck. Ruft KEIN db.session.commit()
    auf -- macht der Aufrufer, damit er im gleichen Request weitere Aenderungen
    (z.B. Audit-Log) atomar mit committen kann."""
    if entity.anonymized_at:
        return {"deleted": True, "message": "Dieser Account ist bereits gelöscht."}, True

    from core.sessions import person_accounts
    blockers = person_blockers(entity, role)
    if not blockers:
        anonymize_person(entity)
        return {
            "deleted": True,
            "message": "Account und alle persönlichen Daten wurden endgültig gelöscht.",
        }, True

    if not entity.deletion_requested_at:
        send_security_notice_email(entity.email, entity.firstName, 'account_deletion_pending')
    for acc in person_accounts(entity):   # beide Konten verstecken, nicht nur das eine
        if acc is not None and not acc.deletion_requested_at:
            acc.deletion_requested_at = datetime.utcnow()
    return {
        "deleted": False,
        "hidden": True,
        "message": (
            "Löschung beantragt. Wegen offener Vorgänge kann der Account nicht sofort "
            "endgültig gelöscht werden -- er ist ab sofort für andere unsichtbar (nur du "
            "selbst, Admins und direkt betroffene Gegenparteien sehen ihn noch) und wird "
            "automatisch endgültig gelöscht, sobald diese Vorgänge abgeschlossen sind."
        ),
        "blockers": blockers,
    }, False

def is_hidden_pending_deletion(entity):
    return bool(entity.deletion_requested_at) and not entity.anonymized_at

def can_view_hidden_account(entity, role, viewer_id, viewer_role):
    """Wer darf ein 'versteckt, Loeschung ausstehend'-Profil trotzdem sehen:
    der Account selbst, Admins, und Gegenparteien eines der Gruende, die die
    Loeschung gerade blockieren (laufende Ausleihe oder offene Meldung)."""
    if viewer_role == 'admin':
        return True
    if viewer_id == entity.id and viewer_role == role:
        return True
    if viewer_id is None:
        return False

    id_field = 'user_id' if role == 'user' else 'owner_id'
    viewer_field = 'user_id' if viewer_role == 'user' else 'owner_id' if viewer_role == 'owner' else None
    if viewer_field:
        shared_agreement = RentalAgreement.query.filter(
            getattr(RentalAgreement, id_field) == entity.id,
            getattr(RentalAgreement, viewer_field) == viewer_id,
        ).first()
        if shared_agreement:
            return True

    reported_field = 'reported_user_id' if role == 'user' else 'reported_owner_id'
    shared_report = Report.query.filter(
        getattr(Report, reported_field) == entity.id,
        Report.reporter_id == viewer_id, Report.reporter_type == viewer_role,
    ).first()
    if shared_report:
        return True
    shared_report_reverse = Report.query.filter(
        Report.reporter_id == entity.id, Report.reporter_type == role,
        getattr(Report, 'reported_user_id' if viewer_role == 'user' else 'reported_owner_id') == viewer_id,
    ).first()
    return bool(shared_report_reverse)

def maintenance_finalize_pending_deletions():
    """Taeglicher Job: prueft alle Accounts mit beantragter, aber noch nicht
    abgeschlossener Loeschung erneut -- sind die Blocker (Ausleihe/Meldung) seither
    abgeschlossen worden, wird die Loeschung jetzt automatisch fertiggestellt."""
    with app.app_context():
        for Model, role in ((User, 'user'), (EquipmentOwner, 'owner')):
            pending = Model.query.filter(
                Model.deletion_requested_at.isnot(None), Model.anonymized_at.is_(None)
            ).all()
            for entity in pending:
                if not entity.anonymized_at and not person_blockers(entity, role):
                    anonymize_person(entity)
        db.session.commit()
