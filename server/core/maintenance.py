"""Naechtliche Wartungs- und Statistik-Jobs (Anzeigen-Lebenszyklus, Inaktivitaet, Profil-Erinnerungen, Sperr-Ablauf, Kautionen, Rankings) und der Zeitplaner. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
from apscheduler.schedulers.background import BackgroundScheduler
import os

from config import app, db
from core.account_deletion import (
    anonymize_account,
    anonymize_person,
    get_deletion_blockers,
    maintenance_finalize_pending_deletions,
    person_blockers,
)
from core.notifications import create_notification
from core.restrictions import notify_admin_restriction
from datetime import datetime, timedelta
from models import (
    AgreementComment,
    AnalyticsDailySnapshot,
    AnalyticsEvent,
    AppScore,
    Equipment,
    EquipmentOwner,
    RegionalRanking,
    RentalAgreement,
    User,
)
from payments.stripe_provider import DEPOSIT_MAX_HOLD_DAYS
# --- Ende Importe ---


def maintenance_equipment_lifecycle():
    """
    Daily job:
    - Sends renewal reminder 14 days before expiry (120 days after listed/renewed)
    - Deactivates expired listings
    - Deletes listings inactive for >240 days
    """
    now = datetime.utcnow()
    active_listings = Equipment.query.filter_by(is_active=True, is_community_owned=False).all()
    for eq in active_listings:
        base = eq.renewed_at or eq.listed_at
        if base is None:
            continue
        expires_at = base + timedelta(days=120)
        days_left = (expires_at - now).days

        if days_left <= 14 and not eq.renewal_reminder_sent:
            create_notification(
                eq.owner_id, 'owner',
                'Anzeige läuft bald ab',
                f'Deine Anzeige „{eq.name}" läuft in {days_left} Tag(en) ab. Verlängere sie jetzt, damit sie sichtbar bleibt.',
                notif_type='warning',
                action_url=f'/equipment/{eq.id}',
                action_label='Jetzt verlängern'
            )
            eq.renewal_reminder_sent = True

        if expires_at < now:
            eq.is_active = False
            eq.deactivated_at = now
            eq.renewal_reminder_sent = False
            create_notification(
                eq.owner_id, 'owner',
                'Anzeige deaktiviert',
                f'Deine Anzeige „{eq.name}" wurde deaktiviert, weil sie nicht rechtzeitig verlängert wurde. Du kannst sie innerhalb von 8 Monaten reaktivieren.',
                notif_type='warning',
                action_url=f'/equipment/{eq.id}',
                action_label='Reaktivieren'
            )

    # Nach 240 Tagen deaktiviert: unbenutzte Anzeigen wirklich loeschen, solche mit Historie nur archiviert lassen
    # (core/listing_removal.py, F59). Vorher loeschte dieser Job JEDE solche Anzeige -- samt fremder Ausleihen,
    # Schadensfaelle und Zustandsberichte (cascade).
    from core.listing_removal import remove_listing
    deactivated = Equipment.query.filter_by(is_active=False, is_community_owned=False).all()
    for eq in deactivated:
        if eq.deactivated_at and (now - eq.deactivated_at).days > 240:
            remove_listing(eq, now=now)

    db.session.commit()

# Fristen "Konto ohne Anmeldung" -- in Tagen ohne Anmeldung der PERSON (Nutzer- und Anbieter-Konto zusammen, core/activity.py)
PROFILE_WARN_DAYS = 335            # Glocke: das Profil wird bald ausgeblendet
PROFILE_HIDE_DAYS = 365            # Profil aus Listen und Suche, Anzeigen aus
DELETE_WARN_DAYS = 1065            # E-Mail: das Konto wird in 30 Tagen geloescht (F197)
DELETE_DAYS = 1095                 # 3 Jahre: Konto anonymisieren (F192)
DELETE_AFTER_WARNING_DAYS = 30     # so viele Tage mindestens zwischen Warn-Mail und Loeschung
DELETE_WITHOUT_WARNING_DAYS = 60   # kommt die Mail nie an (falsche Adresse, Mailserver aus): trotzdem so viele Tage nach der Faelligkeit loeschen


def _person_inactive_days(account, now):
    """Tage seit der letzten Anmeldung der PERSON (Nutzer- und Anbieter-Konto zusammen); ohne jede Anmeldung seit der Bestaetigung der Adresse (F206).
    Weder angemeldet noch bestaetigt: 0 (nie loeschen -- das raeumt maintenance_unconfirmed_accounts auf)."""
    from core.activity import person_last_login
    last = person_last_login(account)
    return (now - last).days if last else 0


def _notified_since_last_login(account, rtype, title):
    """True, wenn es diese Glocke seit der letzten Anmeldung schon gibt -- sonst kaeme sie jede Nacht neu (30 gleiche Glocken am Stueck)."""
    from models import SystemNotification
    query = SystemNotification.query.filter_by(recipient_id=account.id, recipient_type=rtype, title=title)
    if account.last_login_at:
        query = query.filter(SystemNotification.created_at > account.last_login_at)
    return query.first() is not None


def _warn_before_deletion(account, last_login, days, now):
    """Warn-Mail einmal je Person und Anmelde-Zeitraum (F197). Gibt den Zeitpunkt der geltenden Warnung zurueck -- oder None, wenn noch
    keine verschickt werden konnte (dann naechste Nacht neuer Versuch). Eine Warnung gilt nur, wenn sie NACH der letzten Anmeldung kam."""
    from core.mail import send_inactivity_warning_email
    from core.sessions import person_accounts
    rows = [a for a in person_accounts(account) if a is not None]
    valid = [a.deletion_warned_at for a in rows if a.deletion_warned_at and a.deletion_warned_at > last_login]
    if valid:
        return max(valid)
    recipient = next((a for a in rows if isinstance(a, User)), rows[0])   # Nutzerkonto zuerst: dort steht dieselbe Adresse
    delete_on = max(last_login + timedelta(days=DELETE_DAYS), now + timedelta(days=DELETE_AFTER_WARNING_DAYS))
    if not send_inactivity_warning_email(recipient.email, recipient.firstName, delete_on):
        return None
    for a in rows:
        a.deletion_warned_at = now
    return now


def maintenance_user_inactivity():
    """
    Daily job (alles je PERSON, nicht je Konto-Zeile -- core/activity.py). "Letzte Anmeldung" = bei einer Person, die sich nie angemeldet hat,
    der Tag der Bestaetigung ihrer Adresse (F206); ohne Anmeldung und ohne Bestaetigung greift maintenance_unconfirmed_accounts.
    - Bell 30 days before the profile is hidden (335 days without login), once per absence
    - Hides the profile after 365 days (lists, search; listings off) -- a login brings it back
    - E-mail 30 days before deletion (1065 days) -- once (F197)
    - Anonymizes the person after 1095 days (3 years) and at least 30 days after that e-mail, like a self-deletion (F192)
    System accounts (community, institutions) are never touched.
    """
    from core.activity import last_logins
    now = datetime.utcnow()
    accounts = [(rtype, a) for Model, rtype in [(User, 'user'), (EquipmentOwner, 'owner')]
                for a in Model.query.filter(Model.anonymized_at.is_(None)).all()]
    last = last_logins({(rtype, a.id) for rtype, a in accounts})   # System-Konten und Konten ohne Anmeldung UND ohne Bestaetigung: None -> uebersprungen; ohne Anmeldung zaehlt die Bestaetigung (F206)

    for rtype, account in accounts:
        last_login = last.get((rtype, account.id))
        if last_login is None or account.anonymized_at:   # (anonymisiert: die andere Zeile derselben Person war in dieser Nacht schon dran)
            continue
        days_inactive = (now - last_login).days

        if days_inactive >= DELETE_WARN_DAYS:
            warned_at = _warn_before_deletion(account, last_login, days_inactive, now)
            due = days_inactive >= DELETE_DAYS and (
                (warned_at is not None and (now - warned_at).days >= DELETE_AFTER_WARNING_DAYS)
                or days_inactive >= DELETE_DAYS + DELETE_WITHOUT_WARNING_DAYS)
            # Offene Vorgaenge (Ausleihe, Meldung) blockieren wie bei der Selbst-Loeschung -- naechste Nacht neuer Versuch.
            if due and not person_blockers(account, rtype):
                anonymize_person(account)   # beide Konten der Person; db.session.delete() riss fruehere fremde Daten mit (F192)
            if account.anonymized_at:
                continue

        if days_inactive >= PROFILE_HIDE_DAYS and account.is_profile_active:
            account.is_profile_active = False
            create_notification(
                account.id, rtype,
                'Profil deaktiviert',
                'Du hast dich seit über einem Jahr nicht eingeloggt. Dein Profil wurde deaktiviert. Logge dich ein, um es zu reaktivieren.',
                notif_type='warning'
            )
            # Deactivate all equipment for owners
            if rtype == 'owner':
                Equipment.query.filter_by(owner_id=account.id, is_active=True, is_community_owned=False).update(
                    {'is_active': False, 'deactivated_at': now}
                )
            continue

        title = '⚠️ Dein Profil wird bald deaktiviert'
        if days_inactive >= PROFILE_WARN_DAYS and account.is_profile_active and not _notified_since_last_login(account, rtype, title):
            create_notification(
                account.id, rtype, title,
                'Du hast dich seit fast einem Jahr nicht eingeloggt. Logge dich ein, um aktiv zu bleiben und dein Profil zu behalten.',
                notif_type='warning'
            )

    db.session.commit()

# Fristen "E-Mail-Adresse nie bestaetigt" (2026-11-06, Entscheidung Gruender: "nach 30 Tagen nochmal erinnern, 7 Tage spaeter loeschen";
# danach: "bis auf Admins auch bisherige Konten, nochmal per Mail warnen" -> auch Konten, die sich frueher schon angemeldet haben)
UNCONFIRMED_REMIND_DAYS = 30                                            # Tage nach der Registrierung (frueher angemeldet: nach der letzten Anmeldung): Erinnerungs-Mail mit frischem Link
UNCONFIRMED_DELETE_AFTER_REMINDER_DAYS = 7                              # Tage nach dieser Mail: Konto loeschen (der Link gilt genauso lange)
UNCONFIRMED_DELETE_WITHOUT_REMINDER_DAYS = DELETE_WITHOUT_WARNING_DAYS  # kommt die Mail nie an: so viele Tage nach Tag 30 trotzdem loeschen


def _remind_unconfirmed(user, now):
    """Erinnerungs-Mail mit frischem Bestaetigungs-Link. Gibt den Zeitpunkt zurueck (in `deletion_warned_at` gemerkt) oder None, wenn die Mail
    nicht rausging (dann naechste Nacht neuer Versuch). Der neue Link entwertet die alten (core/mail.create_verification_token)."""
    from core.mail import create_verification_token, send_unconfirmed_reminder_email
    vt = create_verification_token(user_id=user.id, purpose='email_verify', target_value=user.email,
                                   ttl_hours=UNCONFIRMED_DELETE_AFTER_REMINDER_DAYS * 24)
    delete_on = now + timedelta(days=UNCONFIRMED_DELETE_AFTER_REMINDER_DAYS)
    if not send_unconfirmed_reminder_email(user.email, user.firstName, vt.raw_token, delete_on, was_logged_in=user.last_login_at is not None):
        return None
    user.deletion_warned_at = now
    db.session.commit()
    return now


def _handle_unconfirmed(user, now):
    """Ein Konto ohne bestaetigte Adresse. -> 'wait' | 'undated' | 'reminded' | 'mail_failed' | 'blocked' | 'deleted'."""
    registered = user.created_at or user.accepted_terms_at   # Altbestand vor 2026-10-05 hat kein created_at (core/badges.py)
    # Frueher angemeldet (Entscheidung Gruender 6.11.: "bis auf Admins auch bisherige Konten"): die Frist zaehlt ab der letzten Anmeldung -- sonst
    # bekaeme eine Person, die vor Kurzem noch drin war, die Loeschung schon wenige Tage nach der Erinnerung, obwohl die Registrierung lange her ist.
    began = max((d for d in (registered, user.last_login_at) if d is not None), default=None)
    if began is None:
        return 'undated'   # ohne Datum nie loeschen
    age = now - began
    if age < timedelta(days=UNCONFIRMED_REMIND_DAYS):
        return 'wait'
    warned = user.deletion_warned_at   # nur die Erinnerung dieses Jobs zaehlt; eine Warnung VOR der letzten Anmeldung ist veraltet (wie beim Inaktiv-Job)
    if warned is not None and user.last_login_at is not None and warned <= user.last_login_at:
        warned = None
    if warned is None:
        warned = _remind_unconfirmed(user, now)
        if warned is not None:
            return 'reminded'
        if age < timedelta(days=UNCONFIRMED_REMIND_DAYS + UNCONFIRMED_DELETE_WITHOUT_REMINDER_DAYS):
            return 'mail_failed'
    elif now - warned < timedelta(days=UNCONFIRMED_DELETE_AFTER_REMINDER_DAYS):
        return 'wait'
    # Anbieter-Zeile derselben Person (Shadow-Owner, entsteht nach einer Anmeldung): mit loeschen, samt Anzeigen. NICHT, wenn sie selbst bestaetigt ist:
    # dann hat sich ein fremder mit der Adresse eines bestaetigten Anbieter-Kontos registriert (core/sessions.email_confirmed) -- dessen Konto bleibt.
    from core.sessions import email_confirmed
    owner = EquipmentOwner.query.filter_by(email_hash=user.email_hash).first() if user.email_hash else None   # VOR dem Anonymisieren: danach ist die Adresse weg
    if owner is not None and (owner.anonymized_at is not None or email_confirmed(owner)):
        owner = None
    # Meldung/Ausleihe offen (am Nutzer- ODER am Anbieter-Konto): wie bei jeder Loeschung warten, naechste Nacht neuer Versuch.
    if get_deletion_blockers(user, 'user') or (owner is not None and get_deletion_blockers(owner, 'owner')):
        return 'blocked'
    # Keine "Konto geloescht"-Mail: die Adresse hat nie bestaetigt, dass sie dazugehoert.
    anonymize_account(user, 'user', notify=False)
    if owner is not None:
        anonymize_account(owner, 'owner', notify=False)
    db.session.commit()
    return 'deleted'


def maintenance_unconfirmed_accounts(now=None):
    """
    Daily job: Konten, deren E-Mail-Adresse nie bestaetigt wurde (Entscheidung Gruender 2026-11-06).
    - 30 Tage nach der Registrierung -- bei einem Konto, das sich frueher schon angemeldet hat, nach der letzten Anmeldung (spaeteres Datum):
      Erinnerungs-Mail mit frischem Link (einmal; fuer frueher Angemeldete mit eigenem Satz)
    - 7 Tage danach ohne Bestaetigung: Konto anonymisieren (bei frueher Angemeldeten auch die Anbieter-Zeile derselben Person samt Anzeigen),
      die Adresse ist wieder frei
    Nie angefasst: bestaetigte Konten, Admins (auch mit Anmeldung), Konten ganz ohne Datum (weder Registrierung noch Zustimmung noch Anmeldung).
    Kommt die Mail nie an (falsche Adresse), faellt das Konto 60 Tage nach Tag 30 trotzdem weg -- wie beim Inaktiv-Job.
    Ein Fehler bei einem Konto hindert die anderen nicht. Gibt die Zaehler zurueck.
    """
    now = now or datetime.utcnow()
    stats = {'reminded': 0, 'deleted': 0, 'blocked': 0, 'mail_failed': 0, 'undated': 0, 'failed': 0}
    candidates = User.query.filter(User.email_verified_at.is_(None), User.anonymized_at.is_(None)).all()
    ids = [u.id for u in candidates if not u.is_admin]
    for user_id in ids:
        try:
            user = db.session.get(User, user_id)
            outcome = _handle_unconfirmed(user, now)
        except Exception:  # noqa: BLE001
            db.session.rollback()
            app.logger.exception('Unbestaetigtes Konto %s: Nachtjob fehlgeschlagen', user_id)
            stats['failed'] += 1
            continue
        if outcome in stats:
            stats[outcome] += 1
    return stats


def maintenance_profile_reminders():
    """
    Daily job: Sends annual reminder to verify profile information.
    """
    now = datetime.utcnow()
    one_year_ago = now - timedelta(days=365)

    for Model, rtype in [(User, 'user'), (EquipmentOwner, 'owner')]:
        accounts = Model.query.filter_by(is_profile_active=True).all()
        for account in accounts:
            if account.last_profile_reminder_at is None or account.last_profile_reminder_at < one_year_ago:
                create_notification(
                    account.id, rtype,
                    '📋 Bitte überprüfe dein Profil',
                    'Sind deine Angaben noch aktuell? Versicherung, Adresse, Führerschein — eine kurze Überprüfung hält die Plattform vertrauenswürdig.',
                    notif_type='info',
                    # '/profil/bearbeiten' existiert nicht als Route -- die Profil-
                    # bearbeitung liegt im Dashboard unter "Mein Profil".
                    action_url='/dashboard',
                    action_label='Profil öffnen'
                )
                account.last_profile_reminder_at = now

    db.session.commit()

def maintenance_expire_admin_restrictions():
    """Daily job: setzt abgelaufene, befristete Admin-Sperren/-Einschränkungen
    zurueck, damit das Admin-Panel keine veralteten 'Gesperrt'-Badges mehr zeigt.
    Reine Aufraeum-Arbeit -- die eigentliche Durchsetzung (enforce_account_lock(),
    require_active_permission()) prueft das Ablaufdatum ohnehin live bei jedem
    Request, ist also auch ohne diesen Job schon korrekt."""
    now = datetime.utcnow()
    for Model, rtype in [(User, 'user'), (EquipmentOwner, 'owner')]:
        for account in Model.query.filter(
            db.or_(
                db.and_(Model.is_account_locked == True, Model.account_locked_until != None, Model.account_locked_until <= now),
                db.and_(Model.is_activity_restricted == True, Model.activity_restricted_until != None, Model.activity_restricted_until <= now),
            )
        ).all():
            if account.is_account_locked and account.account_locked_until and account.account_locked_until <= now:
                account.is_account_locked = False
                account.account_locked_until = None
                account.account_locked_reason = None
                notify_admin_restriction(account, rtype, 'Kontosperre', applied=False)
            if account.is_activity_restricted and account.activity_restricted_until and account.activity_restricted_until <= now:
                account.is_activity_restricted = False
                account.activity_restricted_until = None
                account.activity_restricted_reason = None
                notify_admin_restriction(account, rtype, 'Aktivitätseinschränkung', applied=False)
    db.session.commit()

def _step(name, fn, *args):
    """Ein Schritt des Nachtjobs. Ein Fehler (z. B. eine Zeile mit leerem Datum) darf die uebrigen Schritte NICHT verhindern -- vor 2026-11-04 stoppte
    ein Fehler in `maintenance_equipment_lifecycle` alles danach, auch die Aufbewahrungsfristen (Loeschpflicht, DSGVO), und das nur im Protokoll."""
    try:
        result = fn(*args)
        if result is not None:
            app.logger.info('%s: %s', name, result)
        return True
    except Exception:  # noqa: BLE001
        db.session.rollback()
        app.logger.exception('Nachtjob-Schritt fehlgeschlagen: %s', name)
        return False


def run_all_maintenance():
    """Alle Schritte nacheinander, jeder fuer sich abgesichert. Gibt die Namen der fehlgeschlagenen Schritte zurueck (fuer Tests/Protokoll)."""
    from core.bring_hint import announce_bring_option
    from core.mail import purge_old_link_tokens
    from core.moderation import purge_expired_evidence
    from core.push import purge_stale as purge_stale_push
    from core.request_expiry import run as handle_waiting_requests
    from core.retention import purge_account_consents, purge_old_agreements, scrub_legacy_rows
    from core.upload_cleanup import cleanup_uploads
    steps = (
        ('Anzeigen-Lebenszyklus', maintenance_equipment_lifecycle),
        # Einmaliger Hinweis „Ich bringe es selbst mit“ an bestehende Anbieter:innen (core/bring_hint.py, 2026-11-07).
        ('Hinweis „Selbst mitbringen“ (einmalig)', announce_bring_option),
        # Anfragen ohne Antwort: Erinnerung nach 2 Tagen, Ablauf nach der Frist (core/request_expiry.py, F238, 2026-11-21).
        ('Anfragen ohne Antwort', lambda: handle_waiting_requests(log=app.logger.info)),
        ('Inaktive Konten', maintenance_user_inactivity),
        # Adresse nie bestaetigt: Erinnerung nach 30 Tagen, Loeschung 7 Tage spaeter (2026-11-06).
        ('Unbestaetigte Konten', maintenance_unconfirmed_accounts),
        ('Profil-Erinnerungen', maintenance_profile_reminders),
        ('Admin-Einschraenkungen ablaufen', maintenance_expire_admin_restrictions),
        ('Konto-Loeschungen abschliessen', maintenance_finalize_pending_deletions),
        ('Beweise nach Frist loeschen', purge_expired_evidence),
        # Alte Ausleihen: Inhalte nach 6 Monaten, Kern-Datensatz spaeter (core/retention.py, 2026-10-28).
        ('Aufbewahrung Ausleihen', purge_old_agreements),
        # Eltern-Zustimmung zum Konto: 6 Monate nach der Konto-Loeschung, Unbestaetigtes und Waisen sofort (F191, 2026-11-06).
        ('Aufbewahrung Eltern-Zustimmung', purge_account_consents),
        # Web-Push-Abos von Geraeten, die sich 6 Monate nicht gemeldet haben (core/push.py, 2026-11-21; Frist wie CONTENT_DAYS der Ausleihen).
        ('Web-Push-Abos aufraeumen', lambda: purge_stale_push(log_fn=app.logger.info)),
        ('EquipMe-Reste mit Personendaten', scrub_legacy_rows),
        # Benutzte/abgelaufene Link-Tokens (enthalten die E-Mail-Adresse) nach 7 Tagen loeschen (core/mail.py, F189, 2026-11-05).
        ('Alte Link-Tokens loeschen', purge_old_link_tokens),
        # Verwaiste Bilder in den Papierkorb, alte Papierkorb-Dateien loeschen (core/upload_cleanup.py, 2026-10-17) -- zuletzt.
        ('Bilder aufraeumen', lambda: cleanup_uploads(apply=True)),
    )
    failed = []
    with app.app_context():
        for name, fn in steps:
            if not _step(name, fn):
                failed.append(name)
    if failed:
        app.logger.error('Nachtjob: %d Schritt(e) fehlgeschlagen: %s', len(failed), ', '.join(failed))
        _alert_admins(failed)
    return failed


def _alert_admins(failed):
    """Glocke an die Super-Admins: ein stiller Fehler im Nachtjob (Aufbewahrungsfristen!) darf nicht nur im Server-Protokoll stehen (2026-11-04).
    Selbst abgesichert -- eine kaputte Meldung darf den Nachtjob nie selbst abbrechen."""
    try:
        from core.notifications import create_notification
        with app.app_context():
            for admin in User.query.filter(User.is_super_admin.is_(True), User.anonymized_at.is_(None)).all():
                create_notification(admin.id, 'user', '⚠️ Nachtjob: Schritte fehlgeschlagen',
                                    'Nicht gelaufen: ' + ', '.join(failed) + '. Einzelheiten stehen im Server-Protokoll (docker compose logs web).',
                                    notif_type='warning')
            db.session.commit()
    except Exception:  # noqa: BLE001
        db.session.rollback()
        app.logger.exception('Nachtjob-Alarm konnte nicht zugestellt werden')

def handover_reminders():
    """Erinnerung am Vortag von Abholung/Rueckgabe (core/reminders.py). Zweimal am Tag, je Ausleihe nur einmal."""
    with app.app_context():
        try:
            from core.reminders import send_handover_reminders, send_return_reminders
            send_handover_reminders(log=app.logger.info)
            send_return_reminders(log=app.logger.info)   # Rueckgabetag + ueberfaellig (Paket 3, 2026-11-07)
        except Exception:  # noqa: BLE001
            db.session.rollback()
            app.logger.exception('Uebergabe-Erinnerungen fehlgeschlagen')


def geo_fill():
    """PLZ-Mittelpunkte fuer die Kartenansicht nachschlagen (core/geo.py), hoechstens 30 je Lauf, 1/Sekunde."""
    with app.app_context():
        try:
            from core.geo import fill_missing
            fill_missing(log=app.logger.info)
        except Exception:  # noqa: BLE001
            db.session.rollback()
            app.logger.exception('PLZ-Mittelpunkte fehlgeschlagen')


def analytics_create_daily_snapshot():
    """Erstellt täglichen Snapshot für gestern (läuft um 01:00 Uhr)."""
    with app.app_context():
        yesterday = (datetime.utcnow() - timedelta(days=1)).date()
        existing = AnalyticsDailySnapshot.query.filter_by(date=yesterday).first()
        if existing:
            return  # Bereits erstellt

        events = AnalyticsEvent.query.filter(
            db.func.date(AnalyticsEvent.created_at) == yesterday
        ).all()

        snapshot = AnalyticsDailySnapshot(
            date=yesterday,
            total_events=len(events),
            page_views=sum(1 for e in events if e.event_type == 'page_view'),
            equipment_views=sum(1 for e in events if e.event_type == 'equipment_view'),
            location_views=sum(1 for e in events if e.event_type == 'location_view'),
            searches=sum(1 for e in events if e.event_type == 'search'),
            logins=sum(1 for e in events if e.event_type == 'login'),
            registrations=sum(1 for e in events if e.event_type == 'registration'),
            unique_sessions=len(set(e.session_id for e in events if e.session_id)),
            total_users=User.query.filter_by(is_admin=False).count(),
            total_owners=EquipmentOwner.query.count(),
            total_equipment=Equipment.query.count(),
            active_equipment=Equipment.query.filter_by(is_active=True).count(),
        )
        db.session.add(snapshot)
        try:
            db.session.commit()
        except Exception:
            db.session.rollback()  # Anderer Worker war schneller — kein Problem

def analytics_cleanup_old_events():
    """Löscht Rohdaten älter als 90 Tage (läuft um 02:00 Uhr)."""
    with app.app_context():
        cutoff = datetime.utcnow() - timedelta(days=90)
        deleted = AnalyticsEvent.query.filter(AnalyticsEvent.created_at < cutoff).delete()
        db.session.commit()

def check_expiring_deposit_holds():
    """Stripe storniert nicht eingezogene manual-capture Kautions-Holds nach ca.
    7 Tagen automatisch. Eine echte Re-Autorisierung braucht eine gespeicherte
    Karte (nicht Teil dieser Phase) -- deshalb warnt dieser Job stattdessen beide
    Seiten rechtzeitig per Kommentar, wenn eine noch laufende Ausleihe eine bald
    ablaufende Kaution hat."""
    with app.app_context():
        warn_after = datetime.utcnow() - timedelta(days=DEPOSIT_MAX_HOLD_DAYS - 1)
        expiring = RentalAgreement.query.filter(
            RentalAgreement.agreement_status == 'active',
            RentalAgreement.deposit_status == 'authorized',
            RentalAgreement.deposit_authorized_at != None,
            RentalAgreement.deposit_authorized_at <= warn_after,
        ).all()

        for agreement in expiring:
            already_warned = AgreementComment.query.filter_by(
                agreement_id=agreement.id, origin='system_deposit_expiry_warning'
            ).first()
            if already_warned:
                continue
            db.session.add(AgreementComment(
                comment=(
                    "Automatischer Hinweis: Die Kaution für diese Ausleihe läuft in Kürze ab "
                    "(Kartenautorisierungen sind auf ca. 7 Tage begrenzt). Bitte Rückgabe zeitnah "
                    "bestätigen oder Kontakt aufnehmen."
                ),
                origin='system_deposit_expiry_warning',
                agreement_id=agreement.id,
            ))
        db.session.commit()

def regional_rankings_rows():
    """Ranglisten je PERSON (2026-10-28, Entscheidung Gruender): Punkte von Nutzer- und Anbieter-Konto zusammen, eine
    Zeile je Person und Region (Stadt, Bundesland). Ohne Admins, System-Konten, geloeschte/versteckte Konten und
    Personen mit Schalter awards_opt_out. -> Liste von RegionalRanking (nicht gespeichert)."""
    from core.collaborators import canonical_key
    from core.community import opted_out_keys
    from core.system_accounts import system_kind
    hidden = opted_out_keys()
    totals = {}
    for score in AppScore.query.all():
        if not score.total_score:
            continue
        key = canonical_key('user', score.user_id) if score.user_id else canonical_key('owner', score.owner_id) if score.owner_id else None
        if key:
            totals[key] = totals.get(key, 0) + score.total_score
    groups = {}
    for (kind, pid), total in totals.items():
        if total <= 0 or (kind, pid) in hidden:
            continue
        person = (User if kind == 'user' else EquipmentOwner).query.get(pid)
        if (person is None or getattr(person, 'is_admin', False) or person.anonymized_at or person.deletion_requested_at
                or (kind == 'owner' and system_kind(person))):
            continue
        for region_type, value in (('city', (person.city or '').strip()), ('state', (person.state or '').strip())):
            if value:
                groups.setdefault((region_type, value), []).append((kind, pid, total))
    rows = []
    for (region_type, value), people in groups.items():
        people.sort(key=lambda p: (-p[2], p[0], p[1]))
        for rank, (kind, pid, total) in enumerate(people, start=1):
            rows.append(RegionalRanking(user_id=pid if kind == 'user' else None, owner_id=pid if kind == 'owner' else None,
                                        region_type=region_type, region_name=value, rank=rank, app_score=total))
    return rows


def recalculate_regional_rankings():
    """Ranglisten nachts neu aufbauen (05:00 Uhr). Vorher getrennt nach Nutzer- und Anbieter-Konto (eine Person
    erschien doppelt) und je Land statt Bundesland."""
    with app.app_context():
        rows = regional_rankings_rows()
        RegionalRanking.query.delete()
        db.session.add_all(rows)
        db.session.commit()


def refresh_traveling_badges():
    """Wanderpokale (core/community.py) naechtlich neu vergeben (06:00 Uhr)."""
    from core.community import refresh_traveling
    with app.app_context():
        refresh_traveling(force=True)


def sync_calendar_imports():
    """Kalender-Importe (core/ical.py) naechtlich abgleichen (06:30 Uhr)."""
    from core.ical import sync
    with app.app_context():
        for eq in Equipment.query.filter(Equipment.ical_import_url.isnot(None), Equipment.is_active.is_(True)).all():
            try:
                sync(eq)
            except Exception:  # noqa: BLE001
                db.session.rollback()


def check_org_domains():
    """Institutions-Domains + jaehrliche Neu-Bestaetigung (core/org_domains.py), 05:30 Uhr.
    Zwei gunicorn-Worker starten je einen Zeitplaner -- MaintenanceRun sorgt dafuer, dass nur einer
    pro Tag laeuft (sonst kaemen Erinnerungs-Mails doppelt)."""
    from sqlalchemy.exc import IntegrityError
    from core.org_domains import run_checks
    from models import MaintenanceRun
    with app.app_context():
        try:
            db.session.add(MaintenanceRun(name=f'org_domains_{datetime.utcnow():%Y-%m-%d}'))
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return
        try:
            stats = run_checks(log=app.logger.warning)
            if stats.get('errors'):
                app.logger.warning(f'Org-Domains: {stats}')
        except Exception:  # noqa: BLE001
            db.session.rollback()
            app.logger.exception('Org-Domains: taeglicher Lauf abgebrochen')


# misfire_grace_time (2026-10-27, B7): APScheduler 3 laesst einen Job standardmaessig AUSFALLEN, wenn er mehr als 1 s
# zu spaet startet (z. B. Prozess gerade beschaeftigt) -- dann fehlte z. B. die Uebergabe-Erinnerung des Tages.
# Jetzt bis 10 Min. Verspaetung erlaubt; coalesce: verpasste Laeufe zaehlen als einer.
scheduler = BackgroundScheduler(job_defaults={'misfire_grace_time': 600, 'coalesce': True})
_scheduler_lock = None


def _take_scheduler_lock():
    """Nur EIN Prozess startet den Zeitplaner (2026-10-14): gunicorn startet 2 Worker, jeder lud app.py und
    startete einen eigenen Zeitplaner -- alle naechtlichen Jobs liefen doppelt. Eine Datei-Sperre entscheidet:
    wer sie bekommt, plant; die Sperre faellt automatisch weg, wenn der Prozess endet."""
    global _scheduler_lock
    import fcntl
    try:
        os.makedirs(app.instance_path, exist_ok=True)
        handle = open(os.path.join(app.instance_path, 'scheduler.lock'), 'w')
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    _scheduler_lock = handle
    return True


def start_scheduler():
    """Meldet die naechtlichen Jobs an und startet den Zeitplaner (Serverzeit).
    Wird von app.py beim Laden aufgerufen -- an derselben Stelle wie vor dem Umbau."""
    if not _take_scheduler_lock():
        return
    scheduler.add_job(run_all_maintenance, 'cron', hour=3, minute=0)
    scheduler.add_job(analytics_create_daily_snapshot, 'cron', hour=1, minute=0)
    scheduler.add_job(analytics_cleanup_old_events, 'cron', hour=2, minute=0)
    scheduler.add_job(check_expiring_deposit_holds, 'cron', hour=4, minute=0)
    scheduler.add_job(recalculate_regional_rankings, 'cron', hour=5, minute=0)
    scheduler.add_job(refresh_traveling_badges, 'cron', hour=6, minute=0)
    scheduler.add_job(sync_calendar_imports, 'cron', hour=6, minute=30)
    scheduler.add_job(check_org_domains, 'cron', hour=5, minute=30)
    scheduler.add_job(handover_reminders, 'cron', hour='8,17', minute=0)   # Serverzeit (UTC) = 9/10 und 18/19 Uhr Berlin
    scheduler.add_job(geo_fill, 'interval', minutes=20)   # neue PLZ fuer die Kartenansicht (Nominatim, 1/s)
    scheduler.start()
