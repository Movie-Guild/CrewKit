"""Regeln fuer verbindliche Ausleihen: Absage-Fristen, Folgen, Hinweise (2026-10-05).

Alle Grenzwerte stehen HIER OBEN. Nach Erfahrungen mit echten Ausleihen nur hier anpassen.
Bereits bestaetigte Ausleihen behalten ihre Frist (wird bei der Bestaetigung festgeschrieben).

Vorbild BlaBlaCar (AGB, Stand 2026): Absage mehr als 24 h vorher kostenlos; danach 50 %;
Absage innerhalb von 30 Minuten nach der Buchung immer kostenlos; Nichterscheinen = kein Geld
zurueck + schlechte Bewertung. Bei CrewKit haengt die Frist zusaetzlich vom Umfang ab
(Wunsch des Nutzers 2026-10-05): kleine Ausleihe 24 h, mittlere 72 h, grosse 7 Tage.

Stufe einer Ausleihe = die strengste Stufe aus:
  - Gesamtwert   (Zeitwert x Anzahl, alle Teile der Sammelausleihe)
  - Anzahl verschiedener Teile in der Sammelausleihe
  - Mietpreis gesamt
  - Drehort/Studio einer Privatperson: mindestens "mittel", "gross" ab mehreren Tagen/hohem Preis
Sammelausleihe = alle verbindlichen bzw. gerade gemeinsam bestaetigten Ausleihen derselben
Mieter:in bei derselben Anbieter:in mit ueberlappendem Zeitraum (typisch: Bulk-Anfrage).
"""
from datetime import datetime, time, timedelta, timezone

from core.rental_flow import BERLIN, local_day
from models import RentalAgreement

# --- Stufen und Fristen -------------------------------------------------------------------
TIER_HOURS = {'klein': 24, 'mittel': 72, 'gross': 168}
TIER_LABELS = {'klein': 'kleine Ausleihe', 'mittel': 'mittlere Ausleihe', 'gross': 'große Ausleihe'}
TIER_ORDER = ('klein', 'mittel', 'gross')

VALUE_MEDIUM_EUR = 1000      # Gesamtwert ab dem eine Ausleihe "mittel" ist
VALUE_LARGE_EUR = 5000       # ... "gross"
ITEMS_MEDIUM = 4             # verschiedene Teile in der Sammelausleihe
ITEMS_LARGE = 10
PRICE_MEDIUM_EUR = 200       # Mietpreis gesamt
PRICE_LARGE_EUR = 1000
PLACE_LARGE_DAYS = 3         # Drehort/Studio einer Privatperson: ab so vielen Tagen "gross"
PLACE_LARGE_PRICE_EUR = 500

GRACE_MINUTES = 30           # so lange nach der Bestaetigung ist Absagen immer kostenlos

# --- Folgen (Gebuehren erst mit Online-Zahlung; in der Beta wird NICHTS berechnet) --------
PAYMENTS_FEES_ACTIVE = False
LATE_FEE_PERCENT = 10        # kurzfristige Absage: Anteil am Mietpreis
LATE_FEE_MIN_CENTS = 200
LATE_FEE_MAX_CENTS = 2500
NO_SHOW_FEE_PERCENT = 50     # Absage nach Beginn / Nichterscheinen (wie BlaBlaCar)


def _max_tier(*tiers):
    return max(tiers, key=TIER_ORDER.index)


def unit_value_eur(equipment):
    """Zeitwert eines Stuecks (geschaetzt aus Kaufpreis/Jahr/Zustand), sonst Kaufpreis."""
    if equipment is None:
        return 0.0
    return float(equipment.estimated_value or equipment.purchase_price or 0)


def is_place(equipment):
    return equipment is not None and equipment.listing_type in ('location', 'studio')


def rental_days(agreement):
    s, e = local_day(agreement.rental_start_date), local_day(agreement.rental_end_date)
    return max((e - s).days + 1, 1) if s and e else 1


def price_cents(agreement):
    item = agreement.cart_item
    if not item:
        return 0
    unit = item.price_cents_if_changed if item.price_cents_if_changed is not None else (item.price_cents_at_addition or 0)
    return int(unit or 0) * (item.quantity or 1) * (item.rental_length or rental_days(agreement))


def _overlaps(a, b):
    sa, ea = local_day(a.rental_start_date), local_day(a.rental_end_date)
    sb, eb = local_day(b.rental_start_date), local_day(b.rental_end_date)
    return bool(sa and ea and sb and eb and sa <= eb and sb <= ea)


def collection_of(agreements):
    """Sammelausleihe: die uebergebenen Ausleihen + schon verbindliche derselben Personen
    mit ueberlappendem Zeitraum."""
    group = {a.id: a for a in agreements}
    for a in agreements:
        firm = RentalAgreement.query.filter(
            RentalAgreement.user_id == a.user_id, RentalAgreement.owner_id == a.owner_id,
            RentalAgreement.agreement_status.in_(('both-accepted', 'active'))).all()
        for other in firm:
            if other.id not in group and _overlaps(a, other):
                group[other.id] = other
    return list(group.values())


def tier_for(agreements):
    """(Stufe, Gruende, Gruppe) -- je verleihender Person gerechnet (eine Sammelausleihe bei
    Max und eine bei Anna sind zwei verschiedene Abmachungen); zurueck kommt die strengste."""
    by_owner = {}
    for a in agreements:
        by_owner.setdefault(a.owner_id, []).append(a)
    if len(by_owner) > 1:
        results = [_tier_for_one_owner(rows) for rows in by_owner.values()]
        tier = max((r[0] for r in results), key=TIER_ORDER.index)
        reasons = [reason for r in results for reason in r[1]]
        group = [a for r in results for a in r[2]]
        return tier, reasons, group
    return _tier_for_one_owner(agreements)


def _tier_for_one_owner(agreements):
    group = collection_of(agreements)
    value = sum(unit_value_eur(a.cart_item.equipment if a.cart_item else None) * ((a.cart_item.quantity or 1) if a.cart_item else 1)
                for a in group)
    price = sum(price_cents(a) for a in group) / 100
    items = len(group)
    reasons = []
    tier = 'klein'
    if value >= VALUE_LARGE_EUR:
        tier = _max_tier(tier, 'gross'); reasons.append(f'Gesamtwert ca. {value:,.0f} €'.replace(',', '.'))
    elif value >= VALUE_MEDIUM_EUR:
        tier = _max_tier(tier, 'mittel'); reasons.append(f'Gesamtwert ca. {value:,.0f} €'.replace(',', '.'))
    if items >= ITEMS_LARGE:
        tier = _max_tier(tier, 'gross'); reasons.append(f'{items} verschiedene Teile')
    elif items >= ITEMS_MEDIUM:
        tier = _max_tier(tier, 'mittel'); reasons.append(f'{items} verschiedene Teile')
    if price >= PRICE_LARGE_EUR:
        tier = _max_tier(tier, 'gross'); reasons.append(f'Mietpreis {price:,.0f} €'.replace(',', '.'))
    elif price >= PRICE_MEDIUM_EUR:
        tier = _max_tier(tier, 'mittel'); reasons.append(f'Mietpreis {price:,.0f} €'.replace(',', '.'))
    extra = len(group) - len({a.id for a in agreements})
    if extra > 0 and reasons:
        reasons.append(f'zusammen mit {extra} schon bestätigten Teil{"en" if extra > 1 else ""} '
                       'bei derselben Person im selben Zeitraum')
    for a in group:
        eq = a.cart_item.equipment if a.cart_item else None
        if is_place(eq) and not eq.is_community_owned:
            if rental_days(a) >= PLACE_LARGE_DAYS or price_cents(a) / 100 >= PLACE_LARGE_PRICE_EUR:
                tier = _max_tier(tier, 'gross'); reasons.append('mehrtägiger Drehort einer Privatperson')
            else:
                tier = _max_tier(tier, 'mittel'); reasons.append('Drehort einer Privatperson')
    return tier, reasons, group


# --- Zeitpunkte ---------------------------------------------------------------------------

def start_moment_utc(agreement):
    """Beginn der Ausleihe = 0:00 Uhr (deutsche Zeit) am ersten Ausleihtag, als Weltzeit (naiv)."""
    day = local_day(agreement.rental_start_date)
    if not day:
        return None
    local = datetime.combine(day, time(0, 0), tzinfo=BERLIN)
    return local.astimezone(timezone.utc).replace(tzinfo=None)


def deadline_utc(agreement, tier):
    start = start_moment_utc(agreement)
    return start - timedelta(hours=TIER_HOURS[tier]) if start else None


def effective_deadline(agreement):
    """Festgeschriebene Frist, fuer Altfaelle ohne Festschreibung neu berechnet."""
    if agreement.cancel_deadline_at:
        return agreement.cancel_deadline_at, agreement.cancel_tier or 'klein'
    tier, _, _ = tier_for([agreement])
    return deadline_utc(agreement, tier), tier


def classify_cancel(agreement, now=None):
    """'free' (rechtzeitig/Bedenkzeit) | 'late' (nach der Frist, vor Beginn) | 'after_start'."""
    now = now or datetime.utcnow()
    if agreement.confirmed_at and now <= agreement.confirmed_at + timedelta(minutes=GRACE_MINUTES):
        return 'free'
    deadline, _ = effective_deadline(agreement)
    start = start_moment_utc(agreement)
    if deadline is None or now < deadline:
        return 'free'
    if start is None or now < start:
        return 'late'
    return 'after_start'


def fee_cents(agreement, cancel_class):
    """Gebuehr, die MIT Online-Zahlung faellig waere (in der Beta nur zur Info)."""
    from core.discounts import final_price_cents
    price = final_price_cents(agreement)
    if cancel_class == 'late':
        return 0 if price <= 0 else max(LATE_FEE_MIN_CENTS, min(LATE_FEE_MAX_CENTS, round(price * LATE_FEE_PERCENT / 100)))
    if cancel_class == 'after_start':
        return round(price * NO_SHOW_FEE_PERCENT / 100)
    return 0


def _iso(dt):
    return dt.isoformat() + 'Z' if dt else None


def _sum_or_none(values):
    """Summe der gesetzten Werte; keiner gesetzt -> None (nicht festgelegt)."""
    present = [v for v in values if v is not None]
    return sum(present) if present else None


MAX_VALUE_EUR = 1_000_000       # Wert (Wiederbeschaffung) je Ausleihe, Obergrenze der Eingabe
MAX_DEPOSIT_EUR = 100_000


def terms_suggestion(agreements):
    """Vorschlag fuer Wert und Kaution (Cent): Zeitwert x Anzahl aller Geraete (Studios/Drehorte zaehlen nicht) und die Kaution
    nach der bisherigen Regel (10 % des Zeitwerts, gedeckelt). -> {'value_cents', 'deposit_cents'}"""
    from payments.stripe_provider import DEPOSIT_MAX_CENTS, calculate_deposit_cents
    value = deposit = 0
    for a in agreements:
        eq = a.cart_item.equipment if a.cart_item else None
        if eq is None or is_place(eq):
            continue
        qty = (a.cart_item.quantity or 1)
        value += round(unit_value_eur(eq) * qty * 100)
        deposit += min(DEPOSIT_MAX_CENTS, calculate_deposit_cents(eq) * qty)
    return {'value_cents': value, 'deposit_cents': deposit}


def clean_terms(data, agreement):
    """Wert und Kaution beim Zusagen (2026-11-07, Paket 3, B4). data: agreed_value, agreed_deposit in Euro (Zahl oder Text).
    -> ((wert_cents, kaution_cents), fehlertext). Fehlt der Wert beim Zusagen, gilt der Vorschlag (Zeitwert); fehlt die Kaution,
    bleibt der bisherige Eintrag (leer = nicht festgelegt, 0 = keine Kaution). Die Kaution darf den Wert nicht uebersteigen."""
    from core.inputs import BadInput, number
    value_cents, deposit_cents = agreement.agreed_value_cents, agreement.agreed_deposit_cents
    try:
        if data.get('agreed_value') not in (None, ''):
            value_cents = round(number(data.get('agreed_value'), lo=0, hi=MAX_VALUE_EUR, integer=False) * 100)
        if data.get('agreed_deposit') not in (None, ''):
            deposit_cents = round(number(data.get('agreed_deposit'), lo=0, hi=MAX_DEPOSIT_EUR, integer=False) * 100)
    except BadInput:
        return None, f'Wert: eine Zahl von 0 bis {MAX_VALUE_EUR:,}'.replace(',', '.') + f' €, Kaution: von 0 bis {MAX_DEPOSIT_EUR:,}'.replace(',', '.') + ' €'
    if value_cents is None:
        suggested = terms_suggestion([agreement])['value_cents']
        value_cents = suggested if suggested > 0 else None
    if deposit_cents is not None and value_cents is not None and deposit_cents > value_cents:
        return None, 'Die Kaution darf nicht höher sein als der Wert des Geräts.'
    return (value_cents, deposit_cents), None


def clean_terms_change(data, agreement):
    """Vorschlag, Wert und/oder Kaution nach der Zusage zu aendern (2026-11-21). data: agreed_value, agreed_deposit in Euro (Zahl oder Text);
    was fehlt, bleibt wie es ist (0 = keine Kaution). -> ((wert_cents, kaution_cents), fehlertext). Die andere Seite muss zustimmen (RentalChange 'terms')."""
    from core.inputs import BadInput, number
    value_cents, deposit_cents = agreement.agreed_value_cents, agreement.agreed_deposit_cents
    given = False
    try:
        if data.get('agreed_value') not in (None, ''):
            value_cents, given = round(number(data.get('agreed_value'), lo=0, hi=MAX_VALUE_EUR, integer=False) * 100), True
        if data.get('agreed_deposit') not in (None, ''):
            deposit_cents, given = round(number(data.get('agreed_deposit'), lo=0, hi=MAX_DEPOSIT_EUR, integer=False) * 100), True
    except BadInput:
        return None, (f'Wert: eine Zahl von 0 bis {MAX_VALUE_EUR:,}'.replace(',', '.') + f' €, Kaution: von 0 bis {MAX_DEPOSIT_EUR:,}'.replace(',', '.')
                      + ' € (0 = keine Kaution)')
    if not given:
        return None, 'Bitte gib eine neue Kaution oder einen neuen Wert an (0 = keine Kaution).'
    if deposit_cents is not None and value_cents is not None and deposit_cents > value_cents:
        return None, 'Die Kaution darf nicht höher sein als der Wert des Geräts.'
    if (value_cents, deposit_cents) == (agreement.agreed_value_cents, agreement.agreed_deposit_cents):
        return None, 'Das ist keine Änderung.'
    return (value_cents, deposit_cents), None


def eur_text(cents):
    """Betrag in Cent als deutscher Text: 1234 -> "12,34 €", 120000 -> "1.200,00 €"."""
    if cents is None:
        return '?'
    whole, frac = divmod(abs(int(cents)), 100)
    return f'{whole:,}'.replace(',', '.') + f',{frac:02d} €'


def terms_change_text(change):
    """"Kaution 20,00 € → keine Kaution", "Wert 180,00 € → 150,00 €" (Benachrichtigung, Verlauf, Administration)."""
    parts = []
    if change.new_deposit_cents != change.old_deposit_cents:
        old = 'nicht festgelegt' if change.old_deposit_cents is None else 'keine Kaution' if change.old_deposit_cents == 0 else eur_text(change.old_deposit_cents)
        new = 'keine Kaution' if change.new_deposit_cents == 0 else eur_text(change.new_deposit_cents)
        parts.append(f'Kaution {old} → {new}')
    if change.new_value_cents != change.old_value_cents:
        old = 'nicht festgelegt' if change.old_value_cents is None else eur_text(change.old_value_cents)
        parts.append(f'Wert {old} → {eur_text(change.new_value_cents)}')
    return ', '.join(parts) or 'keine Änderung'


def policy_summary(agreements, *, fixed=False):
    """Alles, was die Oberflaeche vor dem Bestaetigen und in der Ausleihe zeigt.
    fixed=True: festgeschriebene Frist der (einzelnen, bestaetigten) Ausleihe verwenden."""
    from payments.stripe_provider import calculate_deposit_cents, DEPOSIT_MAX_CENTS
    if fixed and len(agreements) == 1 and agreements[0].cancel_deadline_at:
        a = agreements[0]
        tier, reasons, group = a.cancel_tier or 'klein', [], [a]
        deadline = a.cancel_deadline_at
    else:
        tier, reasons, group = tier_for(agreements)
        starts = [start_moment_utc(a) for a in agreements if start_moment_utc(a)]
        deadline = (min(starts) - timedelta(hours=TIER_HOURS[tier])) if starts else None
    deposit = 0
    for a in agreements:
        eq = a.cart_item.equipment if a.cart_item else None
        if eq is not None and not is_place(eq):
            deposit += min(DEPOSIT_MAX_CENTS, calculate_deposit_cents(eq) * ((a.cart_item.quantity or 1)))
    from core.discounts import discount_amount_cents
    base_price = sum(price_cents(a) for a in agreements)
    discount = sum(discount_amount_cents(a) for a in agreements)
    total_price = base_price - discount
    return {
        'tier': tier,
        'tier_label': TIER_LABELS[tier],
        'hours': TIER_HOURS[tier],
        'deadline': _iso(deadline),
        'deadline_passed': bool(deadline and datetime.utcnow() >= deadline),
        'grace_minutes': GRACE_MINUTES,
        'reasons': reasons,
        'collection_size': len(group),
        # Namen der Sammelbestellungen (Anfrage-Koerbe) -- oben in der Uebersicht
        'collections': sorted({getattr(getattr(a.cart_item, 'cart', None), 'cart_name', None)
                               for a in agreements if a.cart_item} - {None}),
        'total_price_cents': total_price,
        'base_price_cents': base_price,
        'discount_cents': discount,
        'discounts': [{'agreement_id': a.id, 'label': a.discount_label, 'percent': a.discount_percent,
                       'cents': discount_amount_cents(a)} for a in agreements if getattr(a, 'discount_source', None)],
        'deposit_suggestion_cents': deposit,
        # Paket 3 (B4): Vorschlag + was die Verleih-Seite beim Zusagen festgehalten hat (Mieter:in quittiert mit der Bestaetigung)
        'value_suggestion_cents': terms_suggestion(agreements)['value_cents'],
        'agreed_value_cents': _sum_or_none([getattr(a, 'agreed_value_cents', None) for a in agreements]),
        'agreed_deposit_cents': _sum_or_none([getattr(a, 'agreed_deposit_cents', None) for a in agreements]),
        'fees_active': PAYMENTS_FEES_ACTIVE,
        'late_fee': {'percent': LATE_FEE_PERCENT, 'min_cents': LATE_FEE_MIN_CENTS, 'max_cents': LATE_FEE_MAX_CENTS},
        'no_show_fee_percent': NO_SHOW_FEE_PERCENT,
        'rules': {'tier_hours': TIER_HOURS, 'value_medium_eur': VALUE_MEDIUM_EUR, 'value_large_eur': VALUE_LARGE_EUR,
                  'items_medium': ITEMS_MEDIUM, 'items_large': ITEMS_LARGE},
    }


def fix_terms(agreement, tier, now=None):
    """Bei der verbindlichen Bestaetigung: Zeitpunkt + Frist festschreiben."""
    agreement.confirmed_at = now or datetime.utcnow()
    agreement.cancel_tier = tier
    agreement.cancel_deadline_at = deadline_utc(agreement, tier)
