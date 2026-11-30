"""Zuverlaessigkeit als Ausleih-Partner:in (2026-10-05, Vorbild BlaBlaCar).

Nur fuer angemeldete Mitglieder sichtbar. Berechnet live aus den Ausleihen der letzten
WINDOW_DAYS Tage (nichts gespeichert), ueber BEIDE Konten einer Person.

Drei Bereiche:
  1. Absagen: kurzfristige Absagen (nach der Frist) und Nichterscheinen, die DIESE Person
     verursacht hat. Rechtzeitige Absagen zaehlen NICHT ("je frueher, desto besser").
  2. Puenktlichkeit: als Mieter:in bewertet die Anbieter:in die Rueckgabe, als Anbieter:in
     bewertet die Mieter:in die Uebergabe (bei der Rueckgabe-Bestaetigung).
  3. Schaeden: von der Moderation bestaetigte Schadensfaelle als Mieter:in.
Stufen erst ab MIN_RENTALS bewerteten Ausleihen, sonst "neu".

Kontext-Prinzip (Entscheidung des Nutzers 2026-10-06):
  - Es zaehlen nur Ausleihen, nie die Arbeit in der Crew.
  - Allgemein (Profil) sieht man NUR Positives (scope 'positive').
  - Kritisches sieht nur, wer mit der Person gerade eine konkrete Anfrage/Ausleihe hat
    (bzw. in den letzten RELATED_DAYS hatte), die Person selbst und die Moderation (scope 'full').
  - Zu jedem negativen Eintrag kann die Person eine Stellungnahme schreiben und widersprechen.
  - Hoehere Gewalt: Die betroffene Gegenseite (oder die Moderation) kann einen Eintrag
    "nicht werten" -> er zaehlt nicht.
"""
import json
from datetime import datetime, timedelta

from models import DamageClaim, RentalAgreement

WINDOW_DAYS = 730
MIN_RENTALS = 3
NO_SHOW_WEIGHT = 2            # Nichterscheinen zaehlt doppelt
CANCEL_STEPS = ((0, 'nie', 'Sagt nie kurzfristig ab'),
                (0.10, 'selten', 'Sagt selten kurzfristig ab'),
                (0.25, 'manchmal', 'Sagt manchmal kurzfristig ab'),
                (1e9, 'oft', 'Sagt oft kurzfristig ab'))
PUNCTUAL_STEPS = ((0, 'immer', 'immer'), (0.20, 'meist', 'meist'), (1e9, 'oft_nicht', 'öfter nicht'))
CONFIRMED_DAMAGE = ('resolved_deposit', 'resolved_insurer')


RELATED_DAYS = 30
EVENT_TEXT = {'late_cancel': 'Kurzfristige Absage', 'after_start': 'Absage nach Beginn',
              'no_show': 'Nicht erschienen', 'late_return': 'Rückgabe nicht pünktlich',
              'handover_problem': 'Übergabe hat nicht geklappt'}


def notes_of(agreement):
    try:
        data = json.loads(agreement.reliability_notes or '{}')
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def waived(agreement, side):
    return bool((notes_of(agreement).get(side) or {}).get('waived_at'))


def charged_sides(agreement):
    """Welche Seite bekommt durch diese Ausleihe einen negativen Eintrag? {seite: [art, ...]}"""
    out = {}
    if agreement.no_show_of in ('user', 'owner'):
        out.setdefault(agreement.no_show_of, []).append('no_show')
    elif agreement.cancelled_by in ('user', 'owner') and agreement.cancel_class == 'late':
        out.setdefault(agreement.cancelled_by, []).append('late_cancel')
    elif agreement.cancelled_by in ('user', 'owner') and agreement.cancel_class == 'after_start':
        out.setdefault(agreement.cancelled_by, []).append('after_start')
    if agreement.return_on_time is False:
        out.setdefault('user', []).append('late_return')
    if agreement.handover_ok is False:
        out.setdefault('owner', []).append('handover_problem')
    return out


def _step(rate, steps):
    for limit, key, text in steps:
        if rate <= limit:
            return key, text
    return steps[-1][1], steps[-1][2]


def _side_rows(ids, column):
    if not ids:
        return []
    since = datetime.utcnow() - timedelta(days=WINDOW_DAYS)
    return RentalAgreement.query.filter(column.in_(ids), RentalAgreement.created_at >= since,
                                        RentalAgreement.confirmed_at.isnot(None)).all()


def _side(rows, side):
    """side 'user' (als Mieter:in) oder 'owner' (als Anbieter:in)."""
    other = 'owner' if side == 'user' else 'user'
    counted = [a for a in rows if not waived(a, side)]   # "nicht werten" (hoehere Gewalt)
    late = sum(1 for a in counted if a.cancel_class == 'late' and a.cancelled_by == side and not a.no_show_of)
    no_show = sum(1 for a in counted if a.no_show_of == side
                  or (a.cancel_class == 'after_start' and a.cancelled_by == side and a.no_show_of != other))
    considered = len(rows)
    out = {'rentals': considered, 'late_cancels': late, 'no_shows': no_show}
    if considered < MIN_RENTALS:
        out['cancel'] = {'level': 'neu', 'text': 'Noch wenige Ausleihen'}
    else:
        key, text = _step((late + NO_SHOW_WEIGHT * no_show) / considered, CANCEL_STEPS)
        out['cancel'] = {'level': key, 'text': text}
    field = 'return_on_time' if side == 'user' else 'handover_ok'
    rated = [getattr(a, field) for a in rows if getattr(a, field) is not None
             and not (getattr(a, field) is False and waived(a, side))]
    bad = sum(1 for v in rated if v is False)
    noun = 'Rückgabe' if side == 'user' else 'Übergabe'
    if len(rated) < MIN_RENTALS:
        out['punctual'] = {'level': 'neu', 'text': f'{noun}: noch wenige Bewertungen', 'rated': len(rated)}
    else:
        key, word = _step(bad / len(rated), PUNCTUAL_STEPS)
        text = f'{noun} {word} pünktlich' if side == 'user' else f'{noun} klappt {word}'
        if side == 'owner' and key == 'oft_nicht':
            text = 'Übergabe klappt öfter nicht'
        out['punctual'] = {'level': key, 'text': text, 'rated': len(rated)}
    return out


POSITIVE_LEVELS = ('nie', 'selten', 'immer', 'meist', 'neu')


def _positive_only(side_data, with_damages):
    """Profil-Sicht: nur Positives. Negative Stufen und Zahlen fallen weg."""
    out = {'rentals': side_data.get('rentals', 0)}
    for key in ('cancel', 'punctual'):
        item = side_data.get(key) or {}
        if item.get('level') in POSITIVE_LEVELS:
            out[key] = item
    if with_damages and side_data.get('damages') == 0:
        out['damages'], out['damage_text'] = 0, side_data.get('damage_text')
    return out


def events(keys):
    """Negative Eintraege (fuer die volle Sicht): Datum, Art, Stellungnahme, Widerspruch."""
    user_ids = [i for t, i in keys if t == 'user']
    owner_ids = [i for t, i in keys if t == 'owner']
    out = []
    for side, ids, column in (('user', user_ids, RentalAgreement.user_id), ('owner', owner_ids, RentalAgreement.owner_id)):
        for a in _side_rows(ids, column):
            kinds = charged_sides(a).get(side)
            if not kinds or waived(a, side):
                continue
            note = notes_of(a).get(side) or {}
            when = a.cancelled_at or a.completed_at or a.created_at
            out.append({'agreement_id': a.id, 'side': side, 'kinds': [EVENT_TEXT[k] for k in kinds],
                        'date': when.date().isoformat() if when else None,
                        'statement': note.get('statement'), 'objected': bool(note.get('objected_at'))})
    out.sort(key=lambda e: e['date'] or '', reverse=True)
    return out


def related_recently(keys_a, keys_b):
    """Haben die beiden Personen gerade eine Anfrage/Ausleihe miteinander (oder hatten sie
    in den letzten RELATED_DAYS Tagen)? Dann sieht jede Seite die volle Zuverlaessigkeit."""
    from core.rental_flow import DECLINED_STATUSES
    since = datetime.utcnow() - timedelta(days=RELATED_DAYS)
    pairs = []
    for (ta, ia) in keys_a:
        for (tb, ib) in keys_b:
            if ta == 'user' and tb == 'owner':
                pairs.append((ia, ib))
            elif ta == 'owner' and tb == 'user':
                pairs.append((ib, ia))
    for user_id, owner_id in pairs:
        for a in RentalAgreement.query.filter_by(user_id=user_id, owner_id=owner_id).all():
            if a.agreement_status in DECLINED_STATUSES:
                continue
            if a.agreement_status not in ('completed', 'cancelled'):
                return True
            ended = a.completed_at or a.cancelled_at
            if ended and ended >= since:
                return True
    return False


def reliability(keys, scope='full'):
    """Zuverlaessigkeit einer Person (alle ihre Konten). scope 'positive' = Profil-Sicht."""
    user_ids = [i for t, i in keys if t == 'user']
    owner_ids = [i for t, i in keys if t == 'owner']
    as_renter = _side(_side_rows(user_ids, RentalAgreement.user_id), 'user')
    as_owner = _side(_side_rows(owner_ids, RentalAgreement.owner_id), 'owner')
    damages = 0
    if user_ids:
        damages = (DamageClaim.query.join(RentalAgreement, DamageClaim.agreement_id == RentalAgreement.id)
                   .filter(RentalAgreement.user_id.in_(user_ids), DamageClaim.status.in_(CONFIRMED_DAMAGE)).count())
    as_renter['damages'] = damages
    as_renter['damage_text'] = ('Keine bestätigten Schäden' if damages == 0
                                else '1 bestätigter Schaden' if damages == 1 else f'{damages} bestätigte Schäden')
    if scope == 'positive':
        return {'as_renter': _positive_only(as_renter, True), 'as_owner': _positive_only(as_owner, False),
                'window_days': WINDOW_DAYS, 'min_rentals': MIN_RENTALS, 'scope': 'positive'}
    return {'as_renter': as_renter, 'as_owner': as_owner, 'window_days': WINDOW_DAYS, 'min_rentals': MIN_RENTALS,
            'scope': 'full', 'events': events(keys)}
