"""Rabatte (2026-10-06).

Zwei Wege:
  1. Regeln der Verleiher:in (DiscountRule), fuer eine Anzeige oder alle eigenen Anzeigen:
       period    Beginn der Ausleihe liegt im Zeitraum (z. B. Weihnachten: ruhige Zeit fuellen)
       min_days  ab X Tagen (laengere Ausleihen foerdern)
       min_items ab X verschiedenen Teilen in einer Sammelausleihe (Bulk)
     Es gilt die BESTE passende Regel (keine Addition) -- einfach zu verstehen.
  2. Individuell: die Verleiher:in gibt einer Anfrage Prozent oder einen festen Betrag.
     Nach der verbindlichen Bestaetigung darf ein Rabatt nur noch STEIGEN (kein Preisanstieg
     ohne Zustimmung).
Angewendet wird immer der fuer die Mieter:in guenstigere Weg.
"""
from datetime import date

from config import db
from core.rental_flow import local_day
from models import DiscountRule
from core.inputs import clean_text

MAX_PERCENT = 90


def _fmt_day(d):
    return d.strftime('%d.%m.') if d else '?'


def describe(rule):
    pct = f'−{rule.percent:g} %'
    if rule.kind == 'period':
        text = f'{pct} bei Beginn zwischen {_fmt_day(rule.start_date)} und {_fmt_day(rule.end_date)}{rule.end_date.strftime("%Y") if rule.end_date else ""}'
    elif rule.kind == 'min_days':
        text = f'{pct} ab {rule.min_days} Tagen'
    else:
        text = f'{pct} ab {rule.min_items} Teilen in einer Sammelausleihe'
    return f'{rule.label}: {text}' if rule.label else text


def validate_rule(data):
    """(felder, fehlertext) fuer eine neue/geaenderte Regel."""
    kind = data.get('kind')
    if kind not in ('period', 'min_days', 'min_items'):
        return None, 'Bitte wähle die Art des Rabatts'
    try:
        if isinstance(data.get('percent'), bool):
            raise TypeError   # true zaehlte vorher als 1 %
        percent = float(data.get('percent'))
    except (TypeError, ValueError):
        return None, 'Bitte gib den Rabatt in Prozent an'
    if not 1 <= percent <= MAX_PERCENT:
        return None, f'Rabatt zwischen 1 und {MAX_PERCENT} %'
    fields = {'kind': kind, 'percent': round(percent, 1),
              'label': clean_text(data.get('label'))[:60] or None,
              'start_date': None, 'end_date': None, 'min_days': None, 'min_items': None}
    if kind == 'period':
        try:
            fields['start_date'] = date.fromisoformat(str(data.get('start_date'))[:10])
            fields['end_date'] = date.fromisoformat(str(data.get('end_date'))[:10])
        except ValueError:
            return None, 'Bitte gib Start und Ende des Zeitraums an'
        if fields['end_date'] < fields['start_date']:
            return None, 'Das Ende liegt vor dem Start'
    elif kind == 'min_days':
        try:
            if isinstance(data.get('min_days'), bool):
                raise TypeError
            fields['min_days'] = int(data.get('min_days'))
        except (TypeError, ValueError):
            return None, 'Ab wie vielen Tagen?'
        if not 2 <= fields['min_days'] <= 365:
            return None, 'Ab 2 bis 365 Tagen'
    else:
        try:
            if isinstance(data.get('min_items'), bool):
                raise TypeError
            fields['min_items'] = int(data.get('min_items'))
        except (TypeError, ValueError):
            return None, 'Ab wie vielen Teilen?'
        if not 2 <= fields['min_items'] <= 100:
            return None, 'Ab 2 bis 100 Teilen'
    return fields, None


def rules_for(equipment):
    if equipment is None:
        return []
    return (DiscountRule.query.filter(DiscountRule.owner_id == equipment.owner_id, DiscountRule.active.is_(True),
                                      db.or_(DiscountRule.equipment_id.is_(None), DiscountRule.equipment_id == equipment.id))
            .all())


def _rental_days(agreement):
    s, e = local_day(agreement.rental_start_date), local_day(agreement.rental_end_date)
    return max((e - s).days + 1, 1) if s and e else 1


def rule_applies(rule, agreement, collection_size=1):
    if rule.kind == 'period':
        start = local_day(agreement.rental_start_date)
        return bool(start and rule.start_date and rule.end_date and rule.start_date <= start <= rule.end_date)
    if rule.kind == 'min_days':
        return _rental_days(agreement) >= (rule.min_days or 9999)
    return collection_size >= (rule.min_items or 9999)


def base_price_cents(agreement):
    from core.rental_policy import price_cents
    return price_cents(agreement)


def discount_amount_cents(agreement):
    base = base_price_cents(agreement)
    if base <= 0:
        return 0
    cents, percent = getattr(agreement, 'discount_cents', None), getattr(agreement, 'discount_percent', None)   # Vorschau-Entwurf hat keine Spalten
    if cents:
        return min(base, int(cents))
    if percent:
        return min(base, round(base * float(percent) / 100))
    return 0


def final_price_cents(agreement):
    return max(0, base_price_cents(agreement) - discount_amount_cents(agreement))


def apply_rules(agreement, collection_size=None):
    """Beste passende Regel anwenden, wenn sie guenstiger ist als der bisherige Rabatt."""
    if collection_size is None:
        from core.rental_policy import collection_of
        collection_size = len(collection_of([agreement]))
    eq = agreement.cart_item.equipment if agreement.cart_item else None
    best = None
    for rule in rules_for(eq):
        if rule_applies(rule, agreement, collection_size) and (best is None or rule.percent > best.percent):
            best = rule
    if agreement.discount_source == 'rule' and (best is None or best.id != agreement.discount_rule_id):
        # bisherige Regel passt nicht mehr (z. B. weniger Tage) -> zuruecksetzen, dann neu waehlen
        agreement.discount_percent = agreement.discount_label = agreement.discount_rule_id = agreement.discount_source = None
    if best is None:
        return None
    base = base_price_cents(agreement)
    if base <= 0:
        return None   # kostenlose Ausleihe: nichts zu rabattieren
    if round(base * best.percent / 100) > discount_amount_cents(agreement) or not agreement.discount_source:
        agreement.discount_percent = best.percent
        agreement.discount_cents = None
        agreement.discount_label = best.label or describe(best)
        agreement.discount_source = 'rule'
        agreement.discount_rule_id = best.id
    return best


def price_info(agreement):
    """Fuer die Oberflaeche: Grundpreis, Rabatt, Endpreis."""
    return {
        'base_cents': base_price_cents(agreement),
        'discount_cents': discount_amount_cents(agreement),
        'final_cents': final_price_cents(agreement),
        'discount_percent': agreement.discount_percent,
        'discount_label': agreement.discount_label,
        'discount_source': agreement.discount_source,
    }
