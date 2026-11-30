"""Admin-Ansicht von Ausleihen (2026-10-20, Vorbild Airbnb-Buchungsansicht): Beteiligte, Gegenstand, Zeitstrahl, Aenderungen,
Zustandsberichte, Schadensfaelle, Zuverlaessigkeit. Fuer Faelle (Schaden, Meldung, Widerspruch). Keine privaten Kommentare/Chats,
keine Liefer-Adresse. Jeder Detail-Abruf steht im Admin-Protokoll."""
from core.damage_cases import STATUS_TEXT as CLAIM_TEXT
from core.reliability import EVENT_TEXT, charged_sides, notes_of
from core.rental_flow import label, local_day
from models import ConditionReport, DamageClaim, EquipmentOwner, RentalChange, Report, User

STATUS_TEXT = {'in-progress': 'angefragt', 'both-accepted': 'zugesagt', 'active': 'bestätigt/läuft', 'completed': 'abgeschlossen',
               'cancelled': 'abgesagt', 'Owner has DECLINED this agreement': 'vom Anbieter abgelehnt',
               'User has DECLINED this agreement': 'zurückgezogen', 'expired': 'abgelaufen (keine Antwort)'}
SIDE = {'user': 'Mieter:in', 'owner': 'Anbieter:in'}


def _iso(dt):
    return dt.isoformat() + 'Z' if dt else None


def _person(kind, pid):
    p = (EquipmentOwner if kind == 'owner' else User).query.get(pid) if pid else None
    return {'type': kind, 'id': pid, 'name': f'{p.firstName or ""} {p.lastName or ""}'.strip() if p else 'Unbekannt'}


def row(ag):
    eq = ag.cart_item.equipment if ag.cart_item else None
    s, e = local_day(ag.rental_start_date), local_day(ag.rental_end_date)
    return {'id': ag.id, 'label': label(ag), 'status': ag.agreement_status, 'status_text': STATUS_TEXT.get(ag.agreement_status, ag.agreement_status),
            'start': s.isoformat() if s else None, 'end': e.isoformat() if e else None,
            'equipment': {'id': eq.id, 'name': eq.name} if eq else None,
            'renter': _person('user', ag.user_id), 'owner': _person('owner', ag.owner_id),
            'open_claims': DamageClaim.query.filter(DamageClaim.agreement_id == ag.id, DamageClaim.status.in_(('reported', 'under_review'))).count(),
            'created_at': _iso(ag.created_at)}


def detail(ag):
    d = row(ag)
    t = []
    def ev(when, text):
        if when:
            t.append({'at': _iso(when) if not isinstance(when, str) else when, 'text': text})
    ev(ag.created_at, 'Anfrage gestellt')
    if ag.owner_decided_at:
        ev(ag.owner_decided_at, 'Anbieter:in hat ' + ('zugesagt' if ag.owner_decision == 'accept' else 'abgelehnt' if ag.owner_decision == 'decline' else 'entschieden'))
    ev(ag.confirmed_at, 'Mieter:in hat verbindlich bestätigt')
    ev(ag.pickup_reminded_at, 'Erinnerung an die Übergabe gesendet')
    ev(ag.handed_over_at, f'Übergabe bestätigt ({SIDE.get(ag.handed_over_by, "?")})')
    ev(ag.return_reminded_at, 'Erinnerung an die Rückgabe gesendet')
    ev(ag.cancelled_at, f'Abgesagt von {SIDE.get(ag.cancelled_by, "?")}' + (f' ({ag.cancel_class})' if ag.cancel_class else ''))
    ev(ag.completed_at, 'Abgeschlossen')
    for c in RentalChange.query.filter_by(agreement_id=ag.id).all():
        if c.kind == 'terms':
            from core.rental_policy import terms_change_text
            ev(c.created_at, f'Wert/Kaution ändern vorgeschlagen von {SIDE.get(c.proposed_by, "?")}: {terms_change_text(c)} ({c.status})')
            continue
        ev(c.created_at, f'Änderung vorgeschlagen von {SIDE.get(c.proposed_by, "?")}: {c.old_start or "?"}–{c.old_end or "?"} → '
                         f'{c.new_start or "?"}–{c.new_end or "?"} ({c.status})')
    t.sort(key=lambda x: x['at'] or '')
    d['timeline'] = t
    d['returned'] = {'user': bool(ag.user_return_confirmed), 'owner': bool(ag.owner_return_confirmed)}
    d['on_time'], d['handover_ok'] = ag.return_on_time, ag.handover_ok
    d['delivery'] = bool(ag.delivery)
    notes = notes_of(ag)
    d['reliability'] = [{'side': side, 'side_text': SIDE[side], 'events': [EVENT_TEXT.get(x, x) for x in kinds],
                         'statement': (notes.get(side) or {}).get('statement'), 'objected': bool((notes.get(side) or {}).get('objected_at')),
                         'waived': bool((notes.get(side) or {}).get('waived_at')), 'waived_by': (notes.get(side) or {}).get('waived_by')}
                        for side, kinds in charged_sides(ag).items()]
    d['condition_reports'] = [{'phase': r.phase, 'by': SIDE.get(r.created_by, r.created_by), 'status': r.status, 'notes': r.notes,
                               'dispute_notes': r.dispute_notes, 'at': _iso(r.created_at),
                               'photos': [p.image_url for p in r.photos or [] if p.image_url]}
                              for r in ConditionReport.query.filter_by(agreement_id=ag.id).order_by(ConditionReport.created_at).all()]
    d['claims'] = [{'id': c.id, 'status': c.status, 'status_text': CLAIM_TEXT.get(c.status, c.status), 'by': SIDE.get(c.reported_by),
                    'description': c.description, 'at': _iso(c.created_at)}
                   for c in DamageClaim.query.filter_by(agreement_id=ag.id).order_by(DamageClaim.created_at).all()]
    d['reports'] = [{'id': r.id, 'category': r.category, 'status': r.status, 'at': _iso(r.created_at)}
                    for r in Report.query.filter_by(reported_agreement_id=ag.id).order_by(Report.created_at).all()]
    return d
