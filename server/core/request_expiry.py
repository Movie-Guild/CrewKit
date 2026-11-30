"""Anfragen ohne Antwort (F238, 2026-11-21): Erinnerung an die Seite, auf die gewartet wird, danach laeuft die Anfrage ab.

Zwei Stufen derselben Anfrage (Status 'in-progress'):
  owner   Die Verleih-Seite hat noch nicht geantwortet (owner_decision 'pending'). Die Uhr startet mit der Anfrage (created_at).
  renter  Die Verleih-Seite hat zugesagt, die Mieter:in hat noch nicht verbindlich bestaetigt. Die Uhr startet mit der Zusage (owner_decided_at).

Regel (Berliner Kalendertage, Nachtjob):
  Frist       = hoechstens MAX_WAIT_DAYS nach dem Start der Stufe, spaetestens 1 Tag vor Beginn der Ausleihe, mindestens aber bis zum
                Tag nach dem Start der Stufe. Bis einschliesslich dieses Tages kann beantwortet werden.
  Erinnerung  = einmal je Stufe (waiting_reminded_at), sobald die Stufe REMIND_AFTER_DAYS Tage alt ist oder die Frist morgen ablaeuft.
  Ablauf      = nach der Frist Status 'expired' (zaehlt wie "abgelehnt" als beendet ohne Ausleihe, core/rental_flow.DECLINED_STATUSES),
                offene Aenderungsvorschlaege werden zurueckgezogen, ein Projekt-Bedarf wird wieder "gesucht", beide Seiten bekommen Bescheid.
                Fristen, die schon mehr als NOTIFY_WINDOW_DAYS zurueckliegen (hängen gebliebene Alt-Anfragen), laufen still ab.
Nichts ist reserviert, solange eine Anfrage wartet (Bestand wird erst bei 'both-accepted' abgezogen): beim Ablauf gibt es nichts freizugeben.
Pruefung: tools/expiry_check.py
"""
from datetime import datetime, timedelta, timezone

from config import db
from core.rental_flow import (BERLIN, EXPIRED_STATUS, label, local_day, notify_party, owner_name, renter_name, sync_project_need,
                              today_local)
from models import RentalAgreement, RentalChange

REMIND_AFTER_DAYS = 2      # Erinnerung, wenn die Stufe so lange unbeantwortet ist
MAX_WAIT_DAYS = 7          # laenger wartet keine Anfrage
NOTIFY_WINDOW_DAYS = 14    # aeltere, schon laengst abgelaufene Alt-Anfragen enden ohne Meldung


def stage(agreement):
    """'owner' = wartet auf die Verleih-Seite, 'renter' = Zusage wartet auf die verbindliche Bestaetigung, sonst None."""
    if agreement.agreement_status != 'in-progress':
        return None
    if agreement.owner_decision == 'pending':
        return 'owner'
    if agreement.owner_decision == 'accept' and agreement.user_decision != 'accept':
        return 'renter'
    return None


def stage_moment(agreement, which):
    """Zeitpunkt (UTC, ohne Zeitzone), seit dem auf die Antwort gewartet wird."""
    if which == 'owner':
        return agreement.created_at
    return agreement.owner_decided_at or agreement.updated_at or agreement.created_at


def _berlin_day(moment):
    """Berliner Kalendertag eines gespeicherten UTC-Zeitpunkts (datetime.utcnow() hat keine Zeitzone)."""
    if moment is None:
        return None
    return moment.replace(tzinfo=timezone.utc).astimezone(BERLIN).date()


def stage_start_day(agreement, which):
    return _berlin_day(stage_moment(agreement, which)) or today_local()


def deadline_day(agreement, which):
    """Letzter Tag, an dem die Anfrage noch beantwortet werden kann (Berliner Tag). Am Tag danach laeuft sie ab."""
    base = stage_start_day(agreement, which)
    limit = base + timedelta(days=MAX_WAIT_DAYS)
    start = local_day(agreement.rental_start_date)
    if start is None:
        return limit
    return min(limit, max(start - timedelta(days=1), base + timedelta(days=1)))


def waiting():
    """Alle wartenden Anfragen: Liste (Ausleihe, Stufe, Starttag der Stufe, Frist)."""
    out = []
    for ag in RentalAgreement.query.filter(RentalAgreement.agreement_status == 'in-progress').all():
        which = stage(ag)
        if which:
            out.append((ag, which, stage_start_day(ag, which), deadline_day(ag, which)))
    return out


def _days(n):
    return f'{n} {"Tag" if n == 1 else "Tagen"}'


def send_request_reminders(today=None, log=print):
    """Je Stufe einmal erinnern (Glocke + Mail nach Profil-Einstellung). Wer die Frist schon verpasst hat, bekommt keine Erinnerung mehr."""
    today = today or today_local()
    now = datetime.utcnow()
    sent = 0
    for ag, which, base, deadline in waiting():
        if today <= base or today > deadline:
            continue   # am Tag der Anfrage nie; nach der Frist laeuft sie ab
        if today < base + timedelta(days=REMIND_AFTER_DAYS) and today < deadline - timedelta(days=1):
            continue   # noch nicht lange genug, und die Frist ist nicht morgen
        moment = stage_moment(ag, which)
        if ag.waiting_reminded_at is not None and moment is not None and ag.waiting_reminded_at >= moment:
            continue   # in dieser Stufe schon erinnert
        what, until, days = label(ag), deadline.strftime('%d.%m.%Y'), (today - base).days
        if which == 'owner':
            notify_party(ag, 'owner', 'Anfrage wartet auf deine Antwort',
                         f'{renter_name(ag)} wartet seit {_days(days)} auf deine Antwort zu {what}. Sag zu oder lehne ab: '
                         f'Bis einschließlich {until} kannst du antworten, danach läuft die Anfrage ab.')
        else:
            notify_party(ag, 'user', 'Bitte bestätigen',
                         f'{owner_name(ag)} hat {what} zugesagt. Bestätige die Ausleihe verbindlich: '
                         f'Bis einschließlich {until} kannst du bestätigen, danach läuft die Zusage ab.')
        ag.waiting_reminded_at = now
        sent += 1
    db.session.commit()
    if sent:
        log(f'{sent} Erinnerungen an wartende Anfragen gesendet')
    return sent


def expire_stale_requests(today=None, log=print):
    """Anfragen nach ihrer Frist beenden. Bedingtes UPDATE: hat die Gegenseite kurz vorher noch geantwortet, passiert nichts."""
    today = today or today_local()
    now = datetime.utcnow()
    done = 0
    for ag, which, base, deadline in waiting():
        if today <= deadline:
            continue
        cond = [RentalAgreement.id == ag.id, RentalAgreement.agreement_status == 'in-progress']
        if which == 'owner':
            cond.append(RentalAgreement.owner_decision == 'pending')
        else:
            cond += [RentalAgreement.owner_decision == 'accept',
                     db.or_(RentalAgreement.user_decision.is_(None), RentalAgreement.user_decision != 'accept')]
        changed = RentalAgreement.query.filter(*cond).update(
            {'agreement_status': EXPIRED_STATUS, 'expired_at': now, 'updated_at': now}, synchronize_session=False)
        if not changed:
            continue
        db.session.expire(ag)
        RentalChange.query.filter_by(agreement_id=ag.id, status='pending').update(
            {'status': 'withdrawn', 'decided_at': now}, synchronize_session=False)
        sync_project_need(ag)
        done += 1
        if (today - deadline).days > NOTIFY_WINDOW_DAYS:
            continue   # haengen gebliebene Alt-Anfrage: still beenden
        what, owner, renter = label(ag), owner_name(ag), renter_name(ag)
        if which == 'owner':
            notify_party(ag, 'user', 'Anfrage abgelaufen',
                         f'{owner} hat nicht auf deine Anfrage für {what} geantwortet. Sie ist jetzt abgelaufen. '
                         'Schau nach einer Alternative oder frag später noch einmal an.')
            notify_party(ag, 'owner', 'Anfrage abgelaufen', f'Die Anfrage von {renter} für {what} ist abgelaufen, weil sie nicht beantwortet wurde.')
        else:
            notify_party(ag, 'user', 'Zusage abgelaufen',
                         f'Du hast die Zusage von {owner} für {what} nicht rechtzeitig bestätigt. Sie ist abgelaufen. Du kannst neu anfragen.')
            notify_party(ag, 'owner', 'Zusage abgelaufen', f'{renter} hat deine Zusage für {what} nicht rechtzeitig bestätigt. Die Anfrage ist abgelaufen.')
    db.session.commit()
    if done:
        log(f'{done} Anfragen ohne Antwort abgelaufen')
    return done


def run(log=print):
    """Ein Schritt des Nachtjobs (core/maintenance.py): erst erinnern, dann abgelaufene beenden."""
    send_request_reminders(log=log)
    expire_stale_requests(log=log)
