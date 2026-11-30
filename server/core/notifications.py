"""Glocken-Benachrichtigungen (anlegen, 'neue Anfrage', eigene inkl. Shadow-Owner). Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
from config import db
from core.identity import resolve_my_owner_id
from models import EquipmentOwner, SystemNotification, User
# --- Ende Importe ---


def create_notification(recipient_id, recipient_type, title, body,
                        notif_type='info', action_url=None, action_label=None):
    """Creates a SystemNotification and adds it to the session (no commit).
    2026-10-07: Glocken an System-Konten (core/system_accounts.py) -- Institutions-Konto: an die
    Manager:innen (vorher landeten z. B. neue Nachrichten zu Org-Ausleihen bei niemandem);
    Community-Konto: niemand liest dort, also keine Glocke."""
    if recipient_type == 'owner':
        from core.system_accounts import system_kind_by_id
        kind = system_kind_by_id(recipient_id)
        if kind == 'community':
            return
        if kind == 'org':
            from core.orgs import managers_of, org_of_owner_account
            org = org_of_owner_account(recipient_id)
            for m in managers_of(org) if org else []:
                create_notification(m.person_id, m.person_type, title, f'{org.name}: {body}', notif_type=notif_type,
                                    action_url=action_url, action_label=action_label)
            return
    n = SystemNotification(
        recipient_id=recipient_id,
        recipient_type=recipient_type,
        title=title,
        body=body,
        type=notif_type,
        action_url=action_url,
        action_label=action_label
    )
    db.session.add(n)
    # Web-Push (2026-11-21, core/push.py): zusaetzlich ein Hinweis aufs Geraet, wenn die Person das eingeschaltet hat. Nur Ueberschrift + Ziel;
    # notify_push faengt selbst alle Fehler ab -- eine Glocke wird nie davon verhindert.
    from core.push import notify_push
    notify_push(recipient_type, recipient_id, title, notif_type, action_url)

# notify_owner_new_request() entfernt (2026-10-05): alle Ausleih-Benachrichtigungen laufen
# jetzt ueber core/rental_flow.notify_party() -- Glocke + E-Mail fuer JEDEN Schritt.


def my_notification_filter(identity):
    """Benachrichtigungen, die der eingeloggten Person gehoeren -- fuer ein 'user'-Konto
    INKLUSIVE der an den eigenen Shadow-Owner adressierten (z.B. "Neue Anfrage" fuer die
    eigene Anzeige, siehe core/rental_flow.notify_party). 2026-09-30: landeten bisher bei
    recipient_type='owner' und waren fuer das Nutzerkonto unsichtbar."""
    if identity.get('role') == 'owner':
        own = db.and_(SystemNotification.recipient_type == 'owner',
                      SystemNotification.recipient_id == identity.get('id'))
        # 2026-10-01: Gegenrichtung -- wer sich mit dem Anbieter-Konto anmeldet, sieht auch,
        # was an das verknuepfte Nutzerkonto derselben Person ging (z.B. Kollaborations-
        # Anfragen, die immer beim Haupt-Konto = Nutzerkonto landen).
        owner = EquipmentOwner.query.get(identity.get('id'))
        linked = User.query.filter_by(email_hash=owner.email_hash).first() if owner and owner.email_hash else None
        if linked is None:
            return own
        return db.or_(own, db.and_(SystemNotification.recipient_type == 'user',
                                   SystemNotification.recipient_id == linked.id))
    own = db.and_(SystemNotification.recipient_type == 'user',
                  SystemNotification.recipient_id == identity.get('id'))
    shadow_id = resolve_my_owner_id(identity)
    if shadow_id is None:
        return own
    return db.or_(own, db.and_(SystemNotification.recipient_type == 'owner',
                               SystemNotification.recipient_id == shadow_id))
