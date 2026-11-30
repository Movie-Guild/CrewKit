"""Sofort buchen (2026-10-06, Vorbild ShareGrid/Airbnb).

Die Anbieter:in schaltet es pro Anzeige ein (Equipment.instant_booking). Dann wird eine Anfrage
automatisch angenommen, wenn die anfragende Person vertrauenswuerdig ist:
  - Ausweis geprueft (core/verification.py)
  - mind. MIN_COMPLETED abgeschlossene Ausleihen als Mieter:in
  - Absagen hoechstens "selten", keine bestaetigten Schaeden (core/reliability.py)
  - volljaehrig
Die Mieter:in bestaetigt danach wie immer verbindlich in der Uebersicht. Sonst bleibt es eine
normale Anfrage.
"""
from datetime import datetime

MIN_COMPLETED = 3


def trusted_renter(user_id):
    """(ja/nein, Grund) -- Grund fuer die Anzeige "Warum nicht sofort?"."""
    from core.age import band
    from core.collaborators import person_keys
    from core.reliability import reliability
    from core.verification import current
    from models import RentalAgreement, User
    user = User.query.get(user_id)
    if not user:
        return False, 'unbekannt'
    if band(user):
        return False, 'erst ab 18'
    if not current('user', user_id):
        return False, 'Ausweis noch nicht geprüft'
    done = RentalAgreement.query.filter_by(user_id=user_id, agreement_status='completed').count()
    if done < MIN_COMPLETED:
        return False, f'erst {done} von {MIN_COMPLETED} abgeschlossenen Ausleihen'
    rel = reliability(person_keys('user', user_id))['as_renter']
    if (rel.get('cancel') or {}).get('level') not in ('nie', 'selten', 'neu') or rel.get('damages', 0) > 0:
        return False, 'Zuverlässigkeit'
    return True, None


def maybe_instant_accept(agreement, equipment):
    """Nach dem Anlegen einer Anfrage aufrufen. Nimmt bei Sofort-Buchung automatisch an."""
    from core.rental_flow import label, notify_party, owner_name, renter_name
    if not equipment or agreement.owner_decision != 'pending':
        return False
    org_auto = False
    if getattr(equipment, 'org_id', None):
        # Institution mit "Buchungen automatisch annehmen": Mitglieder werden sofort angenommen
        from core.orgs import role_of
        from models import Organization
        org = Organization.query.get(equipment.org_id)
        org_auto = bool(org and org.booking_approval == 'auto' and role_of(org, {'role': 'user', 'id': agreement.user_id}))
    if not org_auto:
        if not getattr(equipment, 'instant_booking', False):
            return False
        ok, _ = trusted_renter(agreement.user_id)
        if not ok:
            return False
    agreement.owner_decision, agreement.owner_decided_at = 'accept', datetime.utcnow()
    from core.rental_policy import terms_suggestion   # Wert festhalten (Paket 3, B4): Zeitwert als Vorschlag; Kaution bleibt offen
    suggested = terms_suggestion([agreement])['value_cents']
    if suggested > 0 and agreement.agreed_value_cents is None:
        agreement.agreed_value_cents, agreement.terms_set_at = suggested, datetime.utcnow()
    what = label(agreement)
    notify_party(agreement, 'user', '⚡ Sofort angenommen',
                 f'{owner_name(agreement)} nutzt „Sofort buchen“: {what} ist angenommen. Bitte bestätige die Ausleihe verbindlich.')
    notify_party(agreement, 'owner', '⚡ Sofort-Buchung',
                 f'{renter_name(agreement)} (geprüft, zuverlässig) hat {what} angefragt – automatisch angenommen.', email=False)
    return True
