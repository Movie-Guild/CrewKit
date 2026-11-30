"""Der Ausleih-Ablauf an EINER Stelle (Gesamtpruefung des Verleih-Zyklus, 2026-10-05).

Lebenszyklus einer RentalAgreement:
  in-progress   Anfrage gestellt (owner_decision 'pending')
  -> Anbieter:in nimmt an (owner_decision 'accept')     -> Mieter:in bekommt Bescheid
  -> Mieter:in bestaetigt (user_decision 'accept')       -> 'both-accepted'
  -> BETA (Zahlungen aus): sofort 'active' ("Ausleihe bestaetigt"); Miete/Kaution klaeren
     beide direkt miteinander. Mit Zahlungen (PAYMENTS_ENABLED=true): Checkout/Stripe.
  -> beide bestaetigen die Rueckgabe                     -> 'completed' (+ Bitte um Bewertung)
  Abgelehnt/zurueckgezogen: 'Owner has DECLINED…' / 'User has DECLINED…'

Gefunden bei der Gesamtpruefung (vorher):
  - Kaution brauchte Stripe, Stripe ist in der Beta aus -> jede Ausleihe von Equipment mit
    Wert blieb nach der Zusage fuer immer bei 'both-accepted' haengen (nie aktiv, keine
    Rueckgabe, keine Bewertung).
  - Ausser "Neue Anfrage" gab es fuer KEINEN Schritt eine Benachrichtigung.
  - Annehmen stuerzte bei Anzeigen ohne Bestands-Eintrag ab; nach der Rueckgabe wurde der
    Bestand nie zurueckgebucht.
Benachrichtigungen: immer Glocke, zusaetzlich E-Mail wenn notify_new_request_email an ist
(heisst in der Oberflaeche "Ausleih-Neuigkeiten per E-Mail"). Spaeter (App) haengt hier
auch die Push-Benachrichtigung dran -- deshalb laufen ALLE Ausleih-Benachrichtigungen
ueber notify_party().
"""
import os
from datetime import date, datetime

from config import db
from core.collaborators import person_keys
from core.inputs import record_id
from core.mail import send_email
from payments.stripe_provider import FRONTEND_URL   # dieselbe Adresse wie alle anderen Mails
from core.notifications import create_notification
from models import (
    Cart,
    CartItem,
    EquipmentBlockedDate,
    EquipmentOwner,
    EquipmentStateHistory,
    EquipmentStatus,
    Message,
    OwnerInbox,
    ProjectDate,
    ProjectEquipment,
    RentalAgreement,
    RentalChange,
    Thread,
    ThreadParticipant,
    User,
    UserInbox,
)

try:
    from zoneinfo import ZoneInfo
    BERLIN = ZoneInfo('Europe/Berlin')
except Exception:   # ohne Zeitzonen-Daten: Sommerzeit-Naeherung, besser als Weltzeit
    from datetime import timedelta, timezone
    BERLIN = timezone(timedelta(hours=2))

PAYMENTS_ENABLED = os.getenv('PAYMENTS_ENABLED', 'false').lower() == 'true'

EXPIRED_STATUS = 'expired'   # Anfrage ohne Antwort automatisch abgelaufen (core/request_expiry.py, F238, 2026-11-21)
# Beendet, ohne dass es zu einer Ausleihe kam (abgelehnt, zurueckgezogen, abgesagt oder abgelaufen)
DECLINED_STATUSES = ('Owner has DECLINED this agreement', 'User has DECLINED this agreement', 'Both Parties Declined', EXPIRED_STATUS)


# --- Bestand ------------------------------------------------------------------------

def ensure_equipment_status(equipment_id):
    """Aktuellen Bestands-Eintrag holen -- und anlegen, falls es (bei alten/importierten
    Anzeigen) keinen gibt. Vorher stuerzte "Annehmen" dann mit einem Serverfehler ab."""
    status = (EquipmentStatus.query.filter(EquipmentStatus.equipment_id == equipment_id)
              .order_by(EquipmentStatus.id.desc()).first())
    if status is None:
        status = EquipmentStatus(equipment_id=equipment_id, total_quantity=1, available_quantity=1,
                                 reserved_quantity=0, rented_quantity=0, maintenance_quantity=0,
                                 transit_quantity=0)
        db.session.add(status)
        db.session.add(EquipmentStateHistory(
            equipment_id=equipment_id, total_quantity=1, available_quantity=1, reserved_quantity=0,
            rented_quantity=0, maintenance_quantity=0, transit_quantity=0, damaged_quantity=0,
            previous_state='non-existing', new_state='available (nachgetragen)', changed_at=datetime.utcnow()))
        db.session.flush()
    return status


def release_stock(agreement):
    """Bestand nach Rueckgabe/Abbruch zurueckbuchen (reserviert oder verliehen -> verfuegbar)."""
    item = agreement.cart_item
    if not item:
        return
    status = ensure_equipment_status(item.equipment_id)
    qty = item.quantity or 1
    if agreement.agreement_status == 'active':
        status.rented_quantity = max(0, (status.rented_quantity or 0) - qty)
    elif agreement.agreement_status == 'both-accepted':
        status.reserved_quantity = max(0, (status.reserved_quantity or 0) - qty)
    else:
        return   # vor der Zusage war nichts reserviert
    status.available_quantity = min(status.total_quantity or qty, (status.available_quantity or 0) + qty)


# --- Wer ist wer -------------------------------------------------------------------------

def equipment_of(agreement):
    return agreement.cart_item.equipment if agreement.cart_item else None


def label(agreement):
    eq = equipment_of(agreement)
    name = f'„{eq.name}“' if eq else 'deine Ausleihe'
    start, end = local_day(agreement.rental_start_date), local_day(agreement.rental_end_date)
    when = ''
    if start:
        s = start.strftime('%d.%m.%Y')
        e = end.strftime('%d.%m.%Y') if end else s
        when = f' ({s}' + (f' – {e})' if e != s else ')')
    return name + when


def _person_name(kind, pid):
    person = EquipmentOwner.query.get(pid) if kind == 'owner' else User.query.get(pid)
    return f'{person.firstName} {person.lastName}'.strip() if person else 'Jemand'


def renter_name(agreement):
    return _person_name('user', agreement.user_id)


def owner_name(agreement):
    return _person_name('owner', agreement.owner_id)


def _wants_email(kind, pid):
    """E-Mail-Wunsch der PERSON: beim Anbieter-Konto mit verknuepftem Nutzerkonto zaehlt
    die Einstellung des Nutzerkontos (dort stellt man sie im Profil ein)."""
    if kind == 'owner':
        owner = EquipmentOwner.query.get(pid)
        if not owner:
            return None, False
        linked = User.query.filter_by(email_hash=owner.email_hash).first() if owner.email_hash else None
        source = linked or owner
        return owner, bool(source.notify_new_request_email)
    user = User.query.get(pid)
    return user, bool(user and user.notify_new_request_email)


def notify_party(agreement, side, title, body, *, email=True, url=None):
    """Glocke (+ optional E-Mail) an eine Seite der Ausleihe: side 'owner' | 'user'."""
    kind, pid = ('owner', agreement.owner_id) if side == 'owner' else ('user', agreement.user_id)
    if not pid:
        return
    if side == 'owner':
        from core.orgs import notify_managers, org_of_owner_account
        org = org_of_owner_account(pid)
        if org:   # Institutions-Konto hat keinen Login -> Manager:innen bekommen die Glocke
            notify_managers(org, title, f'{org.name}: {body}', url or f'/handle/agreements/{agreement.id}')
            return
    create_notification(pid, kind, title, body, notif_type='action',
                        action_url=url or f'/handle/agreements/{agreement.id}', action_label='Ansehen')
    person, wants = _wants_email(kind, pid)
    if email and wants and person and person.email and not getattr(person, 'anonymized_at', None):
        send_email(person.email, f'CrewKit — {title}',
                   f'Hallo {person.firstName},\n\n{body}\n\n'
                   f'Zur Ausleihe: {FRONTEND_URL}/handle/agreements/{agreement.id}\n\n'
                   'Du bekommst diese Mail, weil „Ausleih-Neuigkeiten per E-Mail“ in deinen '
                   'Profileinstellungen aktiviert ist. Dort kannst du sie auch ausschalten.\n\n'
                   'Dein CrewKit-Team')


# --- Projekt-Bedarf mitziehen -------------------------------------------------------------

def sync_project_need(agreement):
    """Kam die Anfrage aus einem Projekt, spiegelt der Bedarf dort den Stand der Ausleihe."""
    for need in ProjectEquipment.query.filter_by(agreement_id=agreement.id).all():
        if agreement.agreement_status in ('both-accepted', 'active', 'completed'):
            need.status = 'secured'
        elif agreement.agreement_status in DECLINED_STATUSES or agreement.agreement_status == 'cancelled':
            need.status = 'needed'
            need.agreement_id = None
        else:
            need.status = 'requested'


def detach_project_need(agreement_id):
    for need in ProjectEquipment.query.filter_by(agreement_id=agreement_id).all():
        need.status = 'needed'
        need.agreement_id = None


# --- Beta: bestaetigen ohne Online-Zahlung ------------------------------------------------

def confirm_without_payment(agreement):
    """Zahlungen sind in der Beta aus: nach beidseitiger Zusage ist die Ausleihe sofort
    bestaetigt ('active'). Miete und Kaution klaeren beide direkt miteinander -- die
    Oberflaeche sagt das deutlich (RentalAgreementDisplay)."""
    from core.rentals import activate_rental_agreement   # spaet importiert (Zyklus)
    item = agreement.cart_item
    equipment = item.equipment if item else None
    user = agreement.user
    if not item or not equipment or not user or agreement.agreement_status != 'both-accepted':
        return False
    from core.discounts import final_price_cents   # spaet importiert (Zyklus)
    agreement.total_amount_cents = final_price_cents(agreement)   # inkl. Rabatt
    agreement.currency = 'eur'
    status = ensure_equipment_status(equipment.id)
    if (status.reserved_quantity or 0) < (item.quantity or 1):   # alte Daten ohne Reservierung
        status.reserved_quantity = (status.reserved_quantity or 0) + (item.quantity or 1)
    activate_rental_agreement(agreement, item, equipment, user, payment_status='offline', payment_provider=None)
    return True


def backfill_confirmed_at(log=print):
    """Ausleihen, die VOR 2026-10-05 bestaetigt wurden, haben keinen confirmed_at -- ohne ihn
    zaehlen sie nicht fuer die Zuverlaessigkeit. Einmal nachtragen (ein einziges UPDATE,
    idempotent: trifft nur Zeilen ohne Wert)."""
    from sqlalchemy import text
    done = db.session.execute(text(
        "UPDATE agreements SET confirmed_at = COALESCE(owner_decided_at, updated_at, created_at) "
        "WHERE confirmed_at IS NULL AND agreement_status IN ('active', 'completed')")).rowcount
    db.session.commit()
    if done:
        log(f'Bestaetigungs-Zeitpunkt fuer {done} aeltere Ausleihe(n) nachgetragen')
    return done


def promote_stuck_agreements(log=print):
    """Einmalige Aufraeumarbeit beim Start: Ausleihen, die nach dem ALTEN Ablauf bei
    'both-accepted' haengen geblieben sind (Kaution brauchte Stripe, Stripe ist in der Beta
    aus), werden wie neue behandelt -> 'active'. Nur wenn Zahlungen aus sind.
    Genau-einmal auch mit mehreren Server-Prozessen: jede Ausleihe wird zuerst per
    bedingtem UPDATE "beansprucht" (nur ein Prozess bekommt rowcount 1)."""
    if PAYMENTS_ENABLED:
        return 0
    from sqlalchemy import text
    done = 0
    ids = [row[0] for row in db.session.execute(
        text("SELECT id FROM agreements WHERE agreement_status = 'both-accepted' "
             "AND owner_decision = 'accept' AND user_decision = 'accept'")).fetchall()]
    for agreement_id in ids:
        claimed = db.session.execute(text(
            "UPDATE agreements SET agreement_status = 'promoting' WHERE id = :i AND agreement_status = 'both-accepted'"),
            {'i': agreement_id}).rowcount
        if claimed != 1:
            db.session.rollback()
            continue
        agreement = RentalAgreement.query.get(agreement_id)
        agreement.agreement_status = 'both-accepted'
        try:
            ok = confirm_without_payment(agreement)
        except Exception as exc:  # noqa: BLE001
            ok = False
            log(f'Ausleihe {agreement_id}: Nachtragen fehlgeschlagen ({exc})')
        if not ok:
            agreement.agreement_status = 'both-accepted'
        else:
            for party in ('owner', 'user'):
                notify_party(agreement, party, '🎬 Ausleihe bestätigt',
                             f'{label(agreement)} ist jetzt fest bestätigt. In der Beta gibt es keine Online-Zahlung – '
                             'Übergabe, Miete und Kaution klärt ihr direkt miteinander.', email=False)
        db.session.commit()
        done += 1 if ok else 0
    if done:
        log(f'{done} haengengebliebene Ausleihe(n) (both-accepted, Beta ohne Zahlung) bestaetigt')
    return done


# --- Uebersicht: was wartet auf mich? -----------------------------------------------------

def today_local():
    return datetime.now(BERLIN).date()


def period_over(agreement):
    """Ist der letzte Ausleihtag (Berliner Tag) schon vorbei? Dann darf nichts mehr zugesagt oder bestaetigt werden:
    bis 2026-11-21 (F237) ergab das eine "laufende" Ausleihe in der Vergangenheit mit Rueckgabe-Aufgabe und Pünktlichkeits-Eintrag."""
    end = local_day(agreement.rental_end_date) or local_day(agreement.rental_start_date)
    return end is not None and end < today_local()


def attention_items(owner_ids, user_ids):
    """Ausleihen, bei denen DIE PERSON gerade etwas tun muss (fuer die Zahl am Reiter
    "Anfragen" und den Kasten in der Uebersicht)."""
    items = []
    today = today_local()

    def return_due(a, mine, theirs):
        # Rueckgabe bestaetigen: wenn die andere Seite es schon getan hat ODER der letzte Tag da ist
        end = _day(a.rental_end_date)
        return not mine and (theirs or (end is not None and end <= today))

    if owner_ids:
        for a in RentalAgreement.query.filter(RentalAgreement.owner_id.in_(owner_ids)).all():
            if a.agreement_status == 'in-progress' and a.owner_decision == 'pending':
                items.append(('incoming', a, 'Neue Anfrage – annehmen oder ablehnen'))
            elif a.agreement_status == 'active' and return_due(a, a.owner_return_confirmed, a.user_return_confirmed):
                items.append(('return', a, 'Rückgabe bestätigen'))
    if user_ids:
        for a in RentalAgreement.query.filter(RentalAgreement.user_id.in_(user_ids)).all():
            if a.agreement_status == 'in-progress' and a.owner_decision == 'accept' and a.user_decision != 'accept':
                items.append(('confirm', a, 'Angenommen – bitte bestätigen'))
            elif a.agreement_status == 'both-accepted':
                items.append(('checkout', a, 'Angenommen – Ausleihe abschließen'))
            elif a.agreement_status == 'active' and return_due(a, a.user_return_confirmed, a.owner_return_confirmed):
                items.append(('return_user', a, 'Rückgabe bestätigen'))
    # Offene Aenderungsvorschlaege, die die ANDERE Seite gemacht hat
    seen = {(k, a.id) for k, a, _ in items}
    for side, ids, column in (('owner', owner_ids, RentalAgreement.owner_id), ('user', user_ids, RentalAgreement.user_id)):
        if not ids:
            continue
        rows = (RentalChange.query.join(RentalAgreement, RentalChange.agreement_id == RentalAgreement.id)
                .filter(column.in_(ids), RentalChange.status == 'pending', RentalChange.proposed_by != side).all())
        for change in rows:
            if ('change', change.agreement_id) not in seen:
                seen.add(('change', change.agreement_id))
                items.append(('change' if side == 'owner' else 'change_user', change.agreement, 'Änderung vorgeschlagen – annehmen oder ablehnen'))
    return items


def attention_dict(kind, agreement, text):
    eq = equipment_of(agreement)
    return {'kind': kind, 'agreement_id': agreement.id, 'text': text,
            'equipment': eq.name if eq else None, 'equipment_id': eq.id if eq else None,
            'listing_type': eq.listing_type if eq else None,
            'start': str(local_day(agreement.rental_start_date) or '') or None,
            'end': str(local_day(agreement.rental_end_date) or '') or None,
            'other': owner_name(agreement) if kind in ('confirm', 'checkout', 'return_user', 'change_user') else renter_name(agreement),
            **other_ref(agreement, kind in ('confirm', 'checkout', 'return_user', 'change_user'))}


def other_ref(agreement, other_is_owner):
    """Wer ist die andere Person? (fuer Links aufs Profil -- Anbieter-Konto mit verknuepftem
    Nutzerkonto zeigt auf das Nutzerprofil)"""
    if not other_is_owner:
        return {'other_type': 'user', 'other_id': agreement.user_id, 'other_linked_user_id': None}
    owner = EquipmentOwner.query.get(agreement.owner_id) if agreement.owner_id else None
    linked = User.query.filter_by(email_hash=owner.email_hash).first() if owner and owner.email_hash else None
    return {'other_type': 'owner', 'other_id': agreement.owner_id, 'other_linked_user_id': linked.id if linked else None}



# --- Verfuegbarkeit: keine Doppelbuchung -------------------------------------------------

def local_day(value):
    """Kalendertag in DEUTSCHER Zeit: '2026-10-12', '2026-10-11T22:00:00.000Z' oder date -> date.
    Die Oberflaeche schickt Zeitpunkte in Weltzeit (toISOString): wer hier den 12.10. waehlt,
    schickt '2026-10-11T22:00:00Z'. Nur die ersten 10 Zeichen zu nehmen, laege einen Tag
    daneben (Doppelbuchungs-Pruefung, "in der Vergangenheit", Anzeige in Mails)."""
    if not value:
        return None
    if isinstance(value, datetime):
        moment = value
    elif isinstance(value, date):
        return value
    else:
        text = str(value).strip()
        if 'T' not in text:
            try:
                return date.fromisoformat(text[:10])
            except ValueError:
                return None
        try:
            moment = datetime.fromisoformat(text[:-1] + '+00:00' if text.endswith('Z') else text)
        except ValueError:
            try:
                return date.fromisoformat(text[:10])
            except ValueError:
                return None
    if moment.tzinfo is None:
        return moment.date()
    try:
        return moment.astimezone(BERLIN).date()
    except (OverflowError, ValueError):   # '9999-12-31T23:59:59Z' liegt in Berlin schon im Jahr 10000 (2026-11-04, Randfall-Runde)
        return None


_day = local_day


def availability_problem(equipment, start_date, end_date, quantity=1, exclude_id=None, extra_busy=0):
    """Text, warum es in diesem Zeitraum NICHT geht -- oder None.
    Prueft geblockte Tage der Anzeige und bereits feste Ausleihen (zugesagt/laufend).
    Vorher gab es keine Pruefung: dasselbe Geraet liess sich doppelt zusagen."""
    start, end = _day(start_date), _day(end_date)
    if not start or not end:
        return None
    blocked = (EquipmentBlockedDate.query
               .filter(EquipmentBlockedDate.equipment_id == equipment.id,
                       EquipmentBlockedDate.date >= start, EquipmentBlockedDate.date <= end)
               .order_by(EquipmentBlockedDate.date).first())
    if blocked:
        return f'Am {blocked.date.strftime("%d.%m.%Y")} ist das nicht verfügbar'
    status = (EquipmentStatus.query.filter(EquipmentStatus.equipment_id == equipment.id)
              .order_by(EquipmentStatus.id.desc()).first())
    total = (status.total_quantity if status and status.total_quantity else 1)
    busy = 0
    firm = (RentalAgreement.query.join(CartItem, RentalAgreement.cart_item_id == CartItem.id)
            .filter(CartItem.equipment_id == equipment.id,
                    RentalAgreement.agreement_status.in_(('both-accepted', 'active'))).all())
    for other in firm:
        if other.id == exclude_id:
            continue
        s, e = _day(other.rental_start_date), _day(other.rental_end_date)
        if s and e and s <= end and e >= start:
            busy += other.cart_item.quantity or 1
    if busy + (extra_busy or 0) + (quantity or 1) > total:
        return 'In diesem Zeitraum ist es schon verliehen'
    return None


def busy_equipment_ids(start, end):
    """IDs der Anzeigen, die im Zeitraum [start, end] (Berliner Tage) NICHT frei sind -- fuer die Datums-Suche
    in Entdecken (2026-10-19). Gleiche Regeln wie availability_problem(): geblockte Tage, feste Ausleihen
    ueber dem Bestand; dazu Anbieter:innen im Urlaub. Community-Orte und Gesuche sind nie belegt."""
    from models import Equipment
    busy = {row[0] for row in db.session.query(EquipmentBlockedDate.equipment_id)
            .filter(EquipmentBlockedDate.date >= start, EquipmentBlockedDate.date <= end).distinct()}
    booked = {}
    firm = (RentalAgreement.query.join(CartItem, RentalAgreement.cart_item_id == CartItem.id)
            .filter(RentalAgreement.agreement_status.in_(('both-accepted', 'active'))).all())
    for ag in firm:
        s, e = _day(ag.rental_start_date), _day(ag.rental_end_date)
        if s and e and s <= end and e >= start and ag.cart_item.equipment_id:
            booked[ag.cart_item.equipment_id] = booked.get(ag.cart_item.equipment_id, 0) + (ag.cart_item.quantity or 1)
    if booked:
        totals = {}
        for st in (EquipmentStatus.query.filter(EquipmentStatus.equipment_id.in_(list(booked)))
                   .order_by(EquipmentStatus.id).all()):
            totals[st.equipment_id] = st.total_quantity or 1   # neuester Eintrag gewinnt
        busy |= {eid for eid, n in booked.items() if n >= totals.get(eid, 1)}
    away = db.session.query(Equipment.id).join(EquipmentOwner, Equipment.owner_id == EquipmentOwner.id).filter(
        EquipmentOwner.on_vacation.is_(True), Equipment.is_active.is_(True))
    busy |= {row[0] for row in away}
    if busy:
        never = db.session.query(Equipment.id).filter(Equipment.id.in_(busy), db.or_(
            Equipment.is_community_owned.is_(True), Equipment.intent == 'request'))
        busy -= {row[0] for row in never}
    return busy


# --- Neue Anfrage anlegen (Direktanfrage, Projekt, erneute Anfrage) ----------------------

def _days_between(start, end):
    s, e = _day(start), _day(end)
    return max((e - s).days + 1, 1) if s and e else 1


def open_rentals_between(keys_a, keys_b):
    """Zugesagte, noch nicht beendete Ausleihen zwischen zwei Personen (egal wer mietet). Fuer die Regel "Blockieren
    sperrt den Chat -- ausser fuer eine laufende Ausleihe" (2026-10-21, GESAMTPRUEFUNG F43): Uebergabe und Rueckgabe
    muessen absprechbar bleiben."""
    from models import RentalAgreement
    a_users = [i for t, i in keys_a if t == 'user']
    a_owners = [i for t, i in keys_a if t == 'owner']
    b_users = [i for t, i in keys_b if t == 'user']
    b_owners = [i for t, i in keys_b if t == 'owner']
    conds = []
    if a_users and b_owners:
        conds.append(db.and_(RentalAgreement.user_id.in_(a_users), RentalAgreement.owner_id.in_(b_owners)))
    if b_users and a_owners:
        conds.append(db.and_(RentalAgreement.user_id.in_(b_users), RentalAgreement.owner_id.in_(a_owners)))
    if not conds:
        return []
    return RentalAgreement.query.filter(db.or_(*conds), RentalAgreement.owner_decision == 'accept',
                                        ~RentalAgreement.agreement_status.in_(DECLINED_STATUSES + ('completed', 'cancelled'))).all()


def pending_requests_between(keys_a, keys_b):
    """Offene, noch nicht zugesagte Anfragen zwischen zwei Personen (beide Richtungen)."""
    from models import RentalAgreement
    a_users = [i for t, i in keys_a if t == 'user']
    a_owners = [i for t, i in keys_a if t == 'owner']
    b_users = [i for t, i in keys_b if t == 'user']
    b_owners = [i for t, i in keys_b if t == 'owner']
    conds = []
    if a_users and b_owners:
        conds.append(db.and_(RentalAgreement.user_id.in_(a_users), RentalAgreement.owner_id.in_(b_owners)))
    if b_users and a_owners:
        conds.append(db.and_(RentalAgreement.user_id.in_(b_users), RentalAgreement.owner_id.in_(a_owners)))
    if not conds:
        return []
    return RentalAgreement.query.filter(db.or_(*conds), RentalAgreement.agreement_status == 'in-progress',
                                        RentalAgreement.owner_decision == 'pending').all()


def is_blocked(keys_a, keys_b):
    """Hat eine der beiden Personen die andere blockiert? (gleiche Regel wie bei Nachrichten)"""
    from models import Block
    conds = [db.and_(Block.blocker_type == t, Block.blocker_id == i) for t, i in set(keys_a) | set(keys_b)]
    if not conds:
        return False
    for row in Block.query.filter(db.or_(*conds)).all():
        blocker, blocked = (row.blocker_type, row.blocker_id), (row.blocked_type, row.blocked_id)
        if (blocker in keys_a and blocked in keys_b) or (blocker in keys_b and blocked in keys_a):
            return True
    return False


COMMUNITY_PLACE = ('Das ist ein öffentlicher Community-Drehort. Du brauchst keine Anfrage – '
                   'beachte die Regeln in der Anzeige.')
NOT_DELIVERABLE = 'Diese Person kann gerade keine Anfragen von dir empfangen'
AUTO_APPEND_MINUTES = 10   # weitere Anfragen in diesem Zeitraum -> in dieselbe Nachricht (Sammelanfrage)


def open_thread(subject, source, sender, recipient, text, equipment_id=None, links=None, auto_kind=None):
    """Nachricht in DEN Chat der beiden Personen (seit 2026-10-05 genau einer pro Personen-
    Paar, core/thread_access.pair_thread); gibt es noch keinen, wird er MIT Teilnehmern
    angelegt. links: Link-Karten [{kind, id, label}]. auto_kind: automatische Nachricht --
    weitere automatische Nachrichten derselben Art innerhalb von AUTO_APPEND_MINUTES werden
    angehaengt statt neu geschickt (Sammelanfrage = eine Nachricht)."""
    import json
    from datetime import timedelta
    from core.thread_access import pair_thread
    now = datetime.utcnow()
    thread, mine, theirs = pair_thread(person_keys(*sender), person_keys(*recipient))
    if thread is None:
        thread = Thread(subject=None, source='direct', equipment_id=None)
        db.session.add(thread)
        db.session.flush()
        for kind, pid in (sender, recipient):
            db.session.add(ThreadParticipant(thread_id=thread.id, participant_type=kind, participant_id=pid))
            db.session.add(OwnerInbox(owner_id=pid, thread_id=thread.id) if kind == 'owner'
                           else UserInbox(user_id=pid, thread_id=thread.id))
        db.session.flush()
        mine_key, their_key = sender, recipient
    else:
        mine_key = (mine.participant_type, mine.participant_id)
        their_key = (theirs.participant_type, theirs.participant_id)
        if source != 'profile' and thread.request_status in ('pending', 'declined'):
            thread.request_status = 'accepted'   # Anzeigen/Ausleihen kommen immer direkt an
    my_row = ThreadParticipant.query.filter_by(thread_id=thread.id, participant_type=mine_key[0],
                                               participant_id=mine_key[1]).first()
    if my_row:
        my_row.last_read_at = now
    if auto_kind:
        last = Message.query.filter_by(thread_id=thread.id).order_by(Message.id.desc()).first()
        if (last and last.auto_kind == auto_kind and (last.user_type, last.sender_id) == tuple(mine_key)
                and last.created_at and now - last.created_at < timedelta(minutes=AUTO_APPEND_MINUTES)
                and not last.hidden_by_reports_at and not last.removed_by_moderation_at):
            line = text.split('\n')[-1]
            last.content = (last.content or '') + '\n' + line
            known = json.loads(last.links or '[]')
            keys = {(l.get('kind'), l.get('id')) for l in known}
            last.links = json.dumps(known + [l for l in (links or []) if (l.get('kind'), l.get('id')) not in keys])
            return thread
    db.session.add(Message(recipient_id=their_key[1], sender_id=mine_key[1], context_id=None, user_type=mine_key[0],
                           content=text, message_status='Delivered', created_at=now, thread_id=thread.id,
                           links=json.dumps(links) if links else None, auto_kind=auto_kind))
    return thread


def post_request_message(agreement, project=None):
    """Automatische Nachricht zu einer neuen Anfrage in den Chat der beiden Personen."""
    eq = equipment_of(agreement)
    if eq is None:
        return None
    qty = agreement.cart_item.quantity if agreement.cart_item else 1
    s, e = local_day(agreement.rental_start_date), local_day(agreement.rental_end_date)
    when = (s.strftime('%d.%m.') + (f'–{e.strftime("%d.%m.%Y")}' if e and e != s else s.strftime('%Y'))) if s else ''
    line = f'• „{eq.name}“ · {when} · {qty} Stück' + (f' · Projekt „{project.title}“' if project else '')
    head = (f'Hallo! Für unser Projekt „{project.title}“ würde ich gern ausleihen:' if project
            else 'Hallo! Ich würde gern ausleihen:')
    links = [{'kind': 'equipment', 'id': eq.id, 'label': eq.name},
             {'kind': 'agreement', 'id': agreement.id, 'label': f'Anfrage: {eq.name}'}]
    if project:
        links.append({'kind': 'project', 'id': project.id, 'label': project.title})
    return open_thread(None, 'equipment', ('user', agreement.user_id), ('owner', agreement.owner_id),
                       f'{head}\n{line}', links=links, auto_kind='rental_request')


def new_collection(renter_user_id, name):
    """Sammelbestellung = ein benannter Anfrage-Korb (Cart). Mehrere Anfragen auf einmal
    (z. B. alle Bedarfe eines Projekts) landen darin -- der Name steht oben in der Uebersicht."""
    cart = Cart(total=0, cart_name=(name or 'Sammelbestellung').strip()[:120], cart_status='active',
                created_at=datetime.utcnow(), user_id=renter_user_id)
    db.session.add(cart)
    db.session.flush()
    return cart


def create_rental_request(equipment, renter_user_id, start_date, end_date, *, cart_name,
                          quantity=1, delivery=False, delivery_address='', project=None, notify_text=None,
                          cart=None):
    """Warenkorb + Position + Vereinbarung anlegen, Anbieter:in benachrichtigen und (mit
    note) ein Gespraech eroeffnen. Gemeinsamer Weg fuer alle Anfragen ausser dem
    Anfrage-Korb (der seine Positionen schon hat)."""
    if cart is None:
        cart = Cart(total=0, cart_name=cart_name[:200], cart_status='active', created_at=datetime.utcnow(),
                    user_id=renter_user_id)
        db.session.add(cart)
        db.session.flush()
    price_row = equipment.equipment_price[0] if equipment.equipment_price else None
    item = CartItem(price_cents_at_addition=(price_row.daily_rate if price_row else 0) or 0,
                    quantity=quantity or 1, rental_rate='daily',
                    rental_length=_days_between(start_date, end_date),
                    cart_id=cart.id, equipment_id=equipment.id)
    db.session.add(item)
    db.session.flush()
    agreement = RentalAgreement(
        rental_start_date=str(start_date), rental_end_date=str(end_date),
        delivery=bool(delivery), delivery_address=delivery_address or '',
        user_decision='created', owner_decision='pending', revisions=0,
        agreement_status='in-progress', owner_id=equipment.owner_id, user_id=renter_user_id,
        cart_item_id=item.id, created_at=datetime.utcnow(), updated_at=datetime.utcnow())
    db.session.add(agreement)
    db.session.flush()
    from core.discounts import apply_rules   # spaet importiert (Zyklus)
    apply_rules(agreement)
    thread = post_request_message(agreement, project=project)
    notify_party(agreement, 'owner', '📩 Neue Anfrage',
                 notify_text or f'{renter_name(agreement)} möchte {label(agreement)} ausleihen.')
    from core.instant import maybe_instant_accept
    if maybe_instant_accept(agreement, equipment):   # Sofort buchen (core/instant.py)
        db.session.commit()
    return agreement, thread


# --- Projekt-Bedarf anfragen ---------------------------------------------------------------

def renter_user_id_for(identity):
    """Ausleihen laufen immer ueber das NUTZERkonto. Wer mit dem Anbieter-Konto
    eingeloggt ist, fragt ueber das verknuepfte Nutzerkonto an."""
    role, pid = identity.get('role'), identity.get('id')
    if role in ('user', 'admin'):
        return pid
    user_ids = sorted(i for t, i in person_keys(role, pid) if t == 'user')
    return user_ids[0] if user_ids else None


def need_dates(pe):
    """Die Drehtage, fuer die dieser Bedarf gilt (sortierte Datums-Strings)."""
    dates = ProjectDate.query.filter_by(project_id=pe.project_id).order_by(ProjectDate.date).all()
    if pe.for_dates and pe.for_dates != 'all':
        wanted = {i for i in (record_id(x.strip()) for x in str(pe.for_dates).split(',')) if i}   # F198: freier Text ("²") gab ValueError -> dauerhaft 500 beim Buchen
        chosen = [d for d in dates if d.id in wanted]
        dates = chosen or dates
    return [str(d.date)[:10] for d in dates if d.date]


def _own_block_reason(project):
    return f'Eigenes Projekt „{project.title}“ (#{project.id})'


def unblock_own_need(pe):
    """Fuer das eigene Projekt geblockte Tage wieder freigeben (Bedarf entfernt/geaendert)."""
    if not pe.equipment_id or not pe.project:
        return
    # Ueber die Projekt-Nummer statt den Titel (2026-10-27): nach einer Umbenennung blieben die Tage sonst fuer immer gesperrt
    from core.project_removal import own_block_filter
    EquipmentBlockedDate.query.filter(EquipmentBlockedDate.equipment_id == pe.equipment_id,
                                      own_block_filter(pe.project.id)).delete(synchronize_session=False)


def request_project_need(pe, project, identity, again=False, collection=None):
    """Einen Projekt-Bedarf anfragen. Rueckgabe (ergebnis_dict, fehlertext).
    - Eigenes Equipment: keine Anfrage an sich selbst (frueher: Vereinbarung mit sich
      selbst, die nirgends sichtbar war) -- stattdessen direkt "gesichert" und die Drehtage
      in der eigenen Anzeige geblockt, damit niemand anderes sie bucht.
    - Fremdes Equipment: echte Ausleih-Anfrage + Gespraech + Glocke/E-Mail."""
    equipment = pe.equipment
    if not equipment:
        return None, 'Kein konkretes Equipment zugewiesen'
    if pe.status == 'secured':
        return None, 'Ist schon gesichert'
    if pe.agreement_id:
        open_one = RentalAgreement.query.get(pe.agreement_id)
        if open_one and open_one.agreement_status == 'in-progress':
            return None, 'Ist schon angefragt – die Antwort steht noch aus'
    if getattr(equipment, 'is_community_owned', False):
        # Oeffentlicher Community-Ort: niemand kann annehmen, viele duerfen gleichzeitig dort sein
        # -> sofort gesichert, keine Anfrage, keine geblockten Tage (2026-10-06)
        pe.status = 'secured'
        pe.agreement_id = None
        return {'own': False, 'community': True, 'pe_status': pe.status,
                'message': f'„{equipment.name}“ ist ein öffentlicher Community-Drehort – keine Anfrage nötig. '
                           'Bitte beachte die Regeln in der Anzeige.'}, None
    # "Ich bringe es selbst mit" (2026-11-07, core/request_gate.py): keine Leihe, sondern Einladung ins Projekt (ohne
    # Zeitraum, ohne Uebergabe). Eigenes Geraet bleibt wie bisher "gesichert" (Zweig weiter unten).
    from core.request_gate import bring_only, gate_problem
    if bring_only(equipment) and ('owner', equipment.owner_id) not in person_keys(
            'user' if identity.get('role') == 'admin' else identity.get('role'), identity.get('id')):
        from routes.projects import request_bring_along   # spaet importiert (Zyklus)
        return request_bring_along(pe, project, identity)
    dates = need_dates(pe)
    if not dates:
        return None, 'Bitte trage zuerst die Drehtage ein, damit die Anfrage einen Zeitraum hat'
    start, end = dates[0], dates[-1]
    if not equipment.is_active:
        return None, f'„{equipment.name}“ ist gerade nicht aktiv'
    problem = availability_problem(equipment, start, end)
    me = person_keys('user' if identity.get('role') == 'admin' else identity.get('role'), identity.get('id'))

    if ('owner', equipment.owner_id) in me:
        if problem:
            return None, f'Dein „{equipment.name}“: {problem}'
        reason = _own_block_reason(project)
        for d in dates:
            day = _day(d)
            if day and not EquipmentBlockedDate.query.filter_by(equipment_id=equipment.id, date=day).first():
                db.session.add(EquipmentBlockedDate(equipment_id=equipment.id, date=day, reason=reason))
        pe.status = 'secured'
        pe.agreement_id = None
        return {'own': True, 'pe_status': pe.status,
                'message': f'Dein eigenes Equipment – direkt als gesichert eingetragen und für die Drehtage in deiner Anzeige geblockt.'}, None

    if problem:
        return None, f'„{equipment.name}“: {problem}'
    from core.age import rental_problem, user_of
    minor = rental_problem(user_of(identity), equipment)   # Altersregeln (core/age.py)
    if minor:
        return None, minor
    # 2026-10-07 gefunden: hier fehlte die Mitglieder-Pruefung fuer interne Org-Anzeigen (Direktanfrage
    # und Korb hatten sie). Dazu die Ausleih-Regeln der Institution (core/org_rules.py).
    from core.orgs import can_see_equipment
    if not can_see_equipment(identity, equipment):
        return None, 'Das können nur Mitglieder der Institution ausleihen'
    gate = gate_problem(identity, equipment)   # "Wer darf anfragen" (2026-11-07)
    if gate:
        return None, gate
    from core.org_rules import problem as org_rules_problem
    current_cart = getattr(collection, 'cart', None) if callable(collection) else collection
    rule = org_rules_problem(identity, equipment, _day(start), _day(end),
                             cart_id=current_cart.id if current_cart is not None else None)
    if rule:
        return None, rule
    renter_id = renter_user_id_for(identity)
    if not renter_id:
        return None, 'Anfragen laufen über dein Nutzerkonto – bitte melde dich damit an'
    days = ', '.join(_day(d).strftime('%d.%m.') for d in dates[:6]) + (' …' if len(dates) > 6 else '')
    if is_blocked(person_keys('user', renter_id), person_keys('owner', equipment.owner_id)):
        return None, NOT_DELIVERABLE
    agreement, thread = create_rental_request(
        equipment, renter_id, start, end,
        cart_name=f'Projekt „{project.title}“: {equipment.name}',
        project=project,
        cart=collection() if callable(collection) else collection,
        notify_text=f'{_person_name("user", renter_id)} möchte „{equipment.name}“ für das Projekt „{project.title}“ '
                    f'ausleihen (Drehtage: {days}).')
    pe.status = 'requested'
    pe.agreement_id = agreement.id
    return {'own': False, 'pe_status': pe.status, 'agreement_id': agreement.id,
            'thread_id': thread.id if thread else None, 'message': 'Anfrage gesendet'}, None
