"""Schadensfaelle als Fall (2026-10-20, Vorbild Airbnb-Konfliktloesung / eBay-Fall): Beteiligte sehen Status und Verlauf,
koennen sich einigen ("Wir haben uns geeinigt" von beiden -> erledigt) und antworten auf Rueckfragen; die Moderation
prueft, fragt nach und entscheidet mit Begruendung an beide. Beta ohne Zahlungen: Kaution/Versicherung nur, wenn es eine
reservierte Kaution gibt."""
from datetime import datetime

from core import cases
from models import ConditionReport, DamageClaim, EquipmentOwner, User

OPEN = ('reported', 'under_review')
STATUS_TEXT = {
    'reported': 'Gemeldet', 'under_review': 'Moderation prüft', 'settled': 'Geeinigt',
    'confirmed': 'Schaden bestätigt', 'dismissed': 'Abgelehnt',
    'resolved_deposit': 'Über Kaution gelöst', 'resolved_insurer': 'Über Versicherung gelöst',
}
SIDE_TEXT = {'user': 'Mieter:in', 'owner': 'Anbieter:in'}
DEPOSIT_STATUSES = ('resolved_deposit', 'resolved_insurer')


def _person(kind, pid):
    p = (EquipmentOwner if kind == 'owner' else User).query.get(pid) if pid else None
    return {'type': kind, 'id': pid, 'name': f'{p.firstName or ""} {p.lastName or ""}'.strip() if p else 'Unbekannt'}


def claim_dict(claim, *, side=None, admin=False):
    from core.rental_flow import label
    ag = claim.agreement
    eq = ag.cart_item.equipment if ag and ag.cart_item else None
    d = {
        'id': claim.id, 'agreement_id': claim.agreement_id, 'status': claim.status,
        'status_text': STATUS_TEXT.get(claim.status, claim.status), 'open': claim.status in OPEN,
        'reported_by': claim.reported_by, 'reported_by_text': SIDE_TEXT.get(claim.reported_by, claim.reported_by),
        'description': claim.description, 'amount_claimed_cents': claim.amount_claimed_cents,
        'photos': [{'id': p.id, 'url': p.url, 'phase': p.phase} for p in claim.photos or []],
        'created_at': claim.created_at.isoformat() + 'Z', 'resolved_at': claim.resolved_at.isoformat() + 'Z' if claim.resolved_at else None,
        'resolution_text': claim.resolution_notes, 'deposit_amount_applied_cents': claim.deposit_amount_applied_cents,
        'settled_user': bool(claim.settled_user_at), 'settled_owner': bool(claim.settled_owner_at),
        'rental': label(ag) if ag else '', 'equipment': {'id': eq.id, 'name': eq.name} if eq else None,
    }
    if side:
        d['my_side'] = side
        d['i_agreed'] = bool(claim.settled_user_at if side == 'user' else claim.settled_owner_at)
        d['waiting_on_you'] = cases.case_meta('damage_claim', claim.id)['waiting_on'] == 'parties'
    if admin and ag:
        d['renter'] = _person('user', ag.user_id)
        d['owner'] = _person('owner', ag.owner_id)
        d['agreement'] = {'id': ag.id, 'status': ag.agreement_status, 'deposit_status': ag.deposit_status,
                          'deposit_amount_cents': ag.deposit_amount_cents,
                          'returned': bool(ag.user_return_confirmed and ag.owner_return_confirmed)}
        d['deposit_possible'] = bool(ag.deposit_status == 'authorized' and ag.deposit_provider_reference)
        d['condition_reports'] = [{
            'phase': r.phase, 'created_by': SIDE_TEXT.get(r.created_by, r.created_by), 'notes': r.notes, 'status': r.status,
            'dispute_notes': r.dispute_notes,
            'created_at': r.created_at.isoformat() + 'Z' if r.created_at else None,
            'photos': [p.image_url for p in r.photos or [] if p.image_url],
        } for r in ConditionReport.query.filter_by(agreement_id=ag.id).order_by(ConditionReport.created_at).all()]
        d.update(cases.case_meta('damage_claim', claim.id))
    return d


def finish_agreement_if_returned(agreement, text):
    """Ausleihe abschliessen, wenn beide die Rueckgabe bestaetigt haben und kein Schadensfall mehr offen ist."""
    from core.rental_flow import label, notify_party, release_stock
    still_open = DamageClaim.query.filter(DamageClaim.agreement_id == agreement.id, DamageClaim.status.in_(OPEN)).first()
    if still_open or not (agreement.user_return_confirmed and agreement.owner_return_confirmed) or agreement.agreement_status != 'active':
        return False
    release_stock(agreement)
    agreement.agreement_status, agreement.completed_at = 'completed', datetime.utcnow()
    for party in ('owner', 'user'):
        notify_party(agreement, party, '✅ Ausleihe abgeschlossen', f'{text} {label(agreement)} ist abgeschlossen.')
    return True


def settle(claim, side, agree):
    """Eine Seite bestaetigt (oder nimmt zurueck): "Wir haben uns geeinigt". Beide -> Fall erledigt."""
    now = datetime.utcnow()
    if side == 'user':
        claim.settled_user_at = now if agree else None
    else:
        claim.settled_owner_at = now if agree else None
    who = SIDE_TEXT[side]
    cases.system_note('damage_claim', claim.id, f'{who}: ' + ('„Wir haben uns geeinigt“' if agree else 'Einigung zurückgenommen'), 'parties')
    if claim.settled_user_at and claim.settled_owner_at:
        claim.status, claim.resolved_at = 'settled', now
        claim.resolution_notes = claim.resolution_notes or 'Beide Seiten haben sich geeinigt.'
        cases.close('damage_claim', claim.id, 'Erledigt: beide Seiten haben sich geeinigt')
        cases.notify_admins('Schadensfall: Einigung', f'{claim_dict(claim)["rental"]}: beide Seiten haben sich geeinigt.',
                            cases.admin_url('damage_claim', claim.id))
        finish_agreement_if_returned(claim.agreement, 'Der Schadensfall ist geklärt.')
        return 'settled'
    from core.rental_flow import notify_party
    other = 'owner' if side == 'user' else 'user'
    if agree:
        notify_party(claim.agreement, other, 'Schadensfall: Einigung bestätigen?',
                     f'Die andere Seite meldet zu {claim_dict(claim)["rental"]}: „Wir haben uns geeinigt“. Stimmt das, bestätige es auch.')
    return 'waiting'


def resolve(claim, status, public_text, admin_id, applied_cents=0):
    """Entscheidung der Moderation. public_text geht an beide Seiten (Pflicht ausser bei 'under_review')."""
    from core.rental_flow import notify_party
    ag = claim.agreement
    if status == 'under_review':
        claim.status = 'under_review'
        cases.system_note('damage_claim', claim.id, 'Die Moderation prüft den Fall' + (f': {public_text}' if public_text else ''), 'parties')
        for party in ('user', 'owner'):
            notify_party(ag, party, 'Schadensfall: Moderation prüft',
                         f'Die Moderation prüft den Schadensfall zu {claim_dict(claim)["rental"]}.' + (f' {public_text}' if public_text else ''),
                         url=cases.party_url('damage_claim', claim))
        return
    if status in DEPOSIT_STATUSES and ag.deposit_status == 'authorized' and ag.deposit_provider_reference:
        from payments.stripe_provider import PROVIDERS
        provider = PROVIDERS[ag.deposit_provider or 'stripe']
        if status == 'resolved_deposit' and applied_cents > 0:
            provider.capture_deposit(provider_reference=ag.deposit_provider_reference,
                                     amount_cents=min(applied_cents, ag.deposit_amount_cents or applied_cents))
            ag.deposit_status = 'captured' if applied_cents >= (ag.deposit_amount_cents or applied_cents) else 'partially_captured'
        else:
            provider.release_deposit(provider_reference=ag.deposit_provider_reference)
            ag.deposit_status = 'released'
    elif ag.deposit_status == 'authorized' and ag.deposit_provider_reference and status in ('settled', 'dismissed', 'confirmed'):
        from payments.stripe_provider import PROVIDERS
        PROVIDERS[ag.deposit_provider or 'stripe'].release_deposit(provider_reference=ag.deposit_provider_reference)
        ag.deposit_status = 'released'
    claim.status, claim.resolution_notes, claim.resolved_at = status, public_text, datetime.utcnow()
    claim.deposit_amount_applied_cents = applied_cents or 0
    if status in ('confirmed',) + DEPOSIT_STATUSES:
        from core.damages import create_from_claim   # bestaetigter Schaden -> Eintrag bei der Anzeige
        create_from_claim(claim)
    cases.close('damage_claim', claim.id, f'{STATUS_TEXT[status]}: {public_text}')
    if not finish_agreement_if_returned(ag, 'Der Schadensfall ist geklärt.'):
        for party in ('user', 'owner'):
            notify_party(ag, party, f'Schadensfall: {STATUS_TEXT[status]}', f'{claim_dict(claim)["rental"]}: {public_text}',
                         url=cases.party_url('damage_claim', claim))
