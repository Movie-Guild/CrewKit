"""Konto-Sperren und Aktivitaets-Einschraenkungen (Admin), inkl. Admin-Protokoll. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
import json
from config import db
from core.identity import get_current_user_identity
from core.inputs import clean_text
from core.notifications import create_notification
from datetime import datetime, timedelta
from flask import jsonify, make_response
from functools import wraps
from models import AdminAuditLog, EquipmentOwner, User
from core.timefmt import utc_iso
# --- Ende Importe ---


def _restriction_is_active(flag, until):
    """Ob eine Admin-Sperre gerade wirkt. until=None = unbefristet (solange flag
    True ist); ein Datum in der Vergangenheit bedeutet automatisch abgelaufen,
    auch wenn das Flag in der DB noch nicht durch den taeglichen Wartungsjob
    zurueckgesetzt wurde -- die Live-Pruefung ist immer die massgebliche."""
    if not flag:
        return False
    if until is None:
        return True
    return datetime.utcnow() < until

def account_is_locked(account):
    return _restriction_is_active(account.is_account_locked, account.account_locked_until)

def activity_is_restricted(account):
    return _restriction_is_active(account.is_activity_restricted, account.activity_restricted_until)

def _restriction_message(base, reason, until):
    msg = base
    if reason:
        msg += f" Grund: {reason}."
    msg += f" Endet am {until.strftime('%d.%m.%Y')}." if until else " Unbefristet."
    return msg + " Widerspruch oder Fragen: Kontaktformular unter /contact/us."

def activity_restricted_response(account):
    msg = _restriction_message(
        "Diese Aktion ist momentan eingeschränkt.",
        account.activity_restricted_reason, account.activity_restricted_until
    )
    return make_response(jsonify({"error": msg, "activity_restricted": True}), 403)

def minor_block_response(identity):
    """Minderjaehrige ohne Zustimmung der Eltern duerfen nichts schreiben (core/age.py, 2026-10-06)."""
    from core.age import user_of, write_block_message
    message = write_block_message(user_of(identity)) if identity else None
    if message:
        return make_response(jsonify({"error": message, "parental_consent_missing": True}), 403)
    return None


def require_active_permission():
    """Fuer Endpoints, die eine 'aktive' Handlung darstellen (neue Anzeige/Gesuch
    erstellen, mieten/buchen, bewerten, Projekt anlegen...) -- wird bei einer
    Aktivitaetssperre blockiert. NICHT auf Nachrichten/Suche/Projekt-Teilnahme
    anwenden, die bleiben laut Produktentscheidung immer erlaubt. Muss NACH
    @jwt_required()/@admin_required() etc. stehen (braucht eine Identity)."""
    def wrapper(fn):
        @wraps(fn)
        def decorated(*args, **kwargs):
            identity = get_current_user_identity()
            role = identity.get('role') if identity else None
            Model = User if role == 'user' else EquipmentOwner if role == 'owner' else None
            if Model is not None:
                account = Model.query.get(identity.get('id'))
                if account and activity_is_restricted(account):
                    return activity_restricted_response(account)
            blocked = minor_block_response(identity)
            if blocked is not None:
                return blocked
            return fn(*args, **kwargs)
        return decorated
    return wrapper

def notify_admin_restriction(account, rtype, label, *, applied, reason=None, until=None):
    """Benachrichtigt den betroffenen Account per System-Benachrichtigung ueber
    eine angewendete oder aufgehobene Admin-Massnahme (Sperre/Einschraenkung)."""
    if applied:
        body = f"Ein Admin hat folgende Maßnahme auf deinem Konto angewendet: {label}."
        if reason:
            body += f" Grund: {reason}."
        body += f" Gültig bis {until.strftime('%d.%m.%Y')}." if until else " Diese Maßnahme ist unbefristet."
        body += " Wenn du das für falsch hältst, schreib uns über das Kontaktformular."
        create_notification(account.id, rtype, f"⚠️ {label}", body, notif_type='warning',
                            action_url=f'/contact/us?bezug={rtype}:{account.id}', action_label='Widersprechen')
    else:
        create_notification(
            account.id, rtype, f"✅ {label} aufgehoben",
            f"Die Maßnahme \"{label}\" auf deinem Konto wurde aufgehoben.",
            notif_type='info'
        )

def apply_admin_restriction(account, rtype, restriction_type, action, duration_days, reason, admin_identity):
    """Wendet Sperr-Typ 1 ('lock', kompletter Zugriffsentzug) oder Typ 2
    ('activity', gezielte Aktivitaetssperre) an oder hebt sie auf. Gibt
    (ok: bool, error_response_or_None) zurueck -- bei ok=False enthaelt der
    zweite Wert die fertige Fehler-Response, die der Aufrufer direkt
    zurueckgeben kann."""
    if restriction_type not in ('lock', 'activity'):
        return False, make_response(jsonify({"error": "type muss 'lock' oder 'activity' sein"}), 400)
    if action not in ('apply', 'lift'):
        return False, make_response(jsonify({"error": "action muss 'apply' oder 'lift' sein"}), 400)

    flag_attr = 'is_account_locked' if restriction_type == 'lock' else 'is_activity_restricted'
    until_attr = 'account_locked_until' if restriction_type == 'lock' else 'activity_restricted_until'
    reason_attr = 'account_locked_reason' if restriction_type == 'lock' else 'activity_restricted_reason'
    at_attr = 'account_locked_at' if restriction_type == 'lock' else 'activity_restricted_at'
    label = 'Kontosperre' if restriction_type == 'lock' else 'Aktivitätseinschränkung'

    if action == 'lift':
        setattr(account, flag_attr, False)
        setattr(account, until_attr, None)
        setattr(account, reason_attr, None)
        notify_admin_restriction(account, rtype, label, applied=False)
        log_admin_action(admin_identity['id'], f'{restriction_type}_lift', rtype, account.id, {'type': restriction_type})
        return True, None

    # action == 'apply'
    reason = ' '.join(clean_text(reason).split())[:1000] or None   # vorher jeder Typ, jede Laenge -- ging ganz in Glocke und Fehlertext (Feld-Sonde 22.11.)
    until = None
    if duration_days not in (None, ''):
        try:
            if isinstance(duration_days, bool):
                raise TypeError   # true zaehlte als 1 Tag
            duration_days = int(duration_days)
        except (TypeError, ValueError, OverflowError):
            return False, make_response(jsonify({"error": "Dauer (Tage) muss eine Zahl sein"}), 400)
        if not (1 <= duration_days <= 365):
            return False, make_response(jsonify(
                {"error": "Dauer muss zwischen 1 und 365 Tagen liegen (oder leer lassen für unbefristet)"}
            ), 400)
        until = datetime.utcnow() + timedelta(days=duration_days)
    else:
        duration_days = None

    setattr(account, flag_attr, True)
    setattr(account, until_attr, until)
    setattr(account, reason_attr, reason)
    setattr(account, at_attr, datetime.utcnow())
    notify_admin_restriction(account, rtype, label, applied=True, reason=reason, until=until)
    log_admin_action(admin_identity['id'], f'{restriction_type}_apply', rtype, account.id, {
        'type': restriction_type, 'duration_days': duration_days, 'reason': reason,
        'until': utc_iso(until),
    })
    return True, None

def log_admin_action(admin_id, action, target_type, target_id, details=None):
    log = AdminAuditLog(
        admin_id=admin_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        details=json.dumps(details) if details else None
    )
    db.session.add(log)
