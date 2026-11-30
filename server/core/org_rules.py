"""Ausleih-Regeln einer Institution (2026-10-07, Wunsch des Nutzers: "eigene Regeln koennen erstellt
werden oder Standard uebernommen werden").

- rules_mode 'standard': Vorlage STANDARD gilt (aendert CrewKit die Vorlage, gilt die neue Fassung).
- rules_mode 'custom': eigene Werte (rules_json), Startpunkt ist eine Kopie von STANDARD.
- rules_mode 'none': keine Regeln (Stand aller Institutionen vor 2026-10-07).

Geprueft wird bei jeder neuen Anfrage fuer Equipment der Institution (Direktanfrage, Anfrage-Korb,
Projekt-Anfrage). Manager:innen, Admins und Gruender:in sind ausgenommen -- sie verwalten den Bestand.
Die Rollen-Regel gilt nur fuer Mitglieder; Nicht-Mitglieder sehen ohnehin nur oeffentliche Anzeigen.
"""
import json

from core.orgs import MANAGER_ROLES, ROLES

OPEN_STATUSES = ('in-progress', 'both-accepted', 'active')
MODES = ('standard', 'custom', 'none')

STANDARD = {
    'max_days': 7,             # hoechstens so viele Tage am Stueck
    'max_active': 3,           # gleichzeitig offene Ausleihen pro Person bei dieser Institution
    'lead_min_days': 1,        # mindestens so viele Tage im Voraus anfragen
    'lead_max_days': 90,       # hoechstens so viele Tage im Voraus
    'booking_roles': list(ROLES),
    'briefing_required': False,
    'briefing_text': '',
    'pickup_times': '',
    'deposit_eur': 0,          # nur als Hinweis (vor Ort), bis das Zahlungssystem steht
    'notes': '',
}
NUMBERS = {'max_days': (1, 365), 'max_active': (1, 50), 'lead_min_days': (0, 60), 'lead_max_days': (1, 365),
           'deposit_eur': (0, 5000)}
TEXTS = {'briefing_text': 500, 'pickup_times': 300, 'notes': 1000}
ROLE_TEXT = {'owner': 'Gründer:in', 'admin': 'Admins', 'manager': 'Manager:innen', 'member': 'Mitglieder'}
LABELS = {'max_days': 'Höchstens Tage am Stück', 'max_active': 'Offene Ausleihen pro Person',
          'lead_min_days': 'Mindestens Tage im Voraus', 'lead_max_days': 'Höchstens Tage im Voraus',
          'deposit_eur': 'Kaution'}


def _whole(value):
    """Ganze Zahl aus int oder Ziffern-Text -- sonst None (kein bool, kein 2.5, kein Infinity)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else None
    if isinstance(value, str):
        text = value.strip()
        if text.isascii() and text.isdigit() and len(text) <= 9:   # "²" (isdigit, aber nicht int-faehig) und 5000 Ziffern gaben ValueError -> 500 (F198)
            return int(text)
    return None


def effective(org):
    """Die geltenden Regeln als dict -- oder None (keine Regeln)."""
    mode = getattr(org, 'rules_mode', None) or 'none'
    if mode == 'standard':
        return dict(STANDARD)
    if mode == 'custom':
        try:
            stored = json.loads(org.rules_json or '{}')
        except ValueError:
            stored = {}
        return {**STANDARD, **(stored if isinstance(stored, dict) else {})}
    return None


def validate(raw):
    """(rules, fehler) fuer eigene Regeln."""
    if not isinstance(raw, dict):
        return None, 'Regeln fehlen'
    out = dict(STANDARD)
    for key, (lo, hi) in NUMBERS.items():
        if key in raw and raw[key] not in (None, ''):   # leeres Feld = Standard-Wert
            value = _whole(raw[key])
            if value is None:
                return None, f'{LABELS[key]}: bitte eine ganze Zahl'
            if not lo <= value <= hi:
                return None, f'{LABELS[key]}: erlaubt sind {lo} bis {hi}'
            out[key] = value
    if out['lead_max_days'] < out['lead_min_days']:
        return None, 'Der späteste Vorlauf muss größer sein als der früheste'
    if 'booking_roles' in raw:
        if not isinstance(raw.get('booking_roles'), list):
            return None, 'Rollen: bitte als Liste'
        roles = [r for r in raw['booking_roles'] if isinstance(r, str) and r in ROLES]
        if not roles:
            return None, 'Mindestens eine Rolle muss ausleihen dürfen'
        out['booking_roles'] = sorted(set(roles), key=ROLES.index)
    if 'briefing_required' in raw:
        out['briefing_required'] = bool(raw['briefing_required'])
    for key, limit in TEXTS.items():
        if key in raw:
            out[key] = str(raw.get(key) or '').strip()[:limit]
    return out, None


def acceptance_needed(equipment):
    """Muss die anfragende Person die Leihregeln bestaetigen? Ja, wenn das Geraet einer Institution mit Regeln gehoert (I27)."""
    if not getattr(equipment, 'org_id', None):
        return False
    from models import Organization
    org = Organization.query.get(equipment.org_id)
    return bool(org and effective(org))


def _days(n):
    return f'{n} Tag' if n == 1 else f'{n} Tage'


def summary(rules):
    """Kurze Saetze fuer die Anzeige und den Bereich der Institution."""
    if not rules:
        return []
    out = [f'Höchstens {_days(rules["max_days"])} am Stück',
           f'Höchstens {rules["max_active"]} offene Ausleihen pro Person (ein Anfrage-Korb oder Projekt zählt einmal)']
    if rules['lead_min_days']:
        out.append(f'Mindestens {_days(rules["lead_min_days"])} im Voraus anfragen')
    out.append(f'Höchstens {_days(rules["lead_max_days"])} im Voraus')
    if set(rules['booking_roles']) != set(ROLES):
        out.append('Ausleihen dürfen nur: ' + ', '.join(ROLE_TEXT[r] for r in rules['booking_roles']))
    if rules['briefing_required']:
        out.append('Vor der ersten Ausleihe: Einweisung' + (f' – {rules["briefing_text"]}' if rules['briefing_text'] else '')
                   + ' (nur für Mitglieder möglich)')
    if rules['pickup_times']:
        out.append(f'Abholung: {rules["pickup_times"]}')
    if rules['deposit_eur']:
        out.append(f'Kaution: {rules["deposit_eur"]} € (vor Ort)')
    if rules['notes']:
        out.append(rules['notes'])
    return out


def _open_count(org, user_ids, exclude_id=None, exclude_cart_id=None):
    """Offene Ausleih-VORGAENGE der Person bei der Institution: ein Anfrage-Korb oder eine Projekt-
    Sammelbestellung zaehlt einmal, egal wie viele Teile (Befund 2026-10-07: sonst scheiterte ein Set aus
    4 Teilen am Standard "3"). Unbeantwortete Anfragen mit vergangenem Zeitraum zaehlen nicht."""
    from models import Cart, CartItem, Equipment, RentalAgreement
    from core.rental_flow import local_day, today_local
    if not user_ids:
        return 0
    rows = (RentalAgreement.query.join(CartItem, RentalAgreement.cart_item_id == CartItem.id)
            .join(Equipment, CartItem.equipment_id == Equipment.id)
            .join(Cart, CartItem.cart_id == Cart.id)
            .filter(Equipment.org_id == org.id, Cart.user_id.in_(user_ids),
                    RentalAgreement.agreement_status.in_(OPEN_STATUSES))
            .all())
    today = today_local()
    carts = set()
    for a in rows:
        if a.id == exclude_id or not a.cart_item or a.cart_item.cart_id == exclude_cart_id:
            continue
        end = local_day(a.rental_end_date)
        if a.agreement_status == 'in-progress' and end and end < today:
            continue
        carts.add(a.cart_item.cart_id)
    return len(carts)


def problem(identity, equipment, start, end, check_lead=True, exclude_id=None, cart_id=None, change=False):
    """Text, warum die Anfrage gegen die Regeln der Institution verstoesst -- oder None.
    start/end: datetime.date (lokale Tage). check_lead=False bei Aenderungen, die den Start nicht
    verschieben (eine laufende Ausleihe darf nur das Ende aendern). exclude_id: diese Ausleihe selbst
    nicht als "offen" mitzaehlen. cart_id: der Korb/die Sammelbestellung, zu der die Anfrage gehoert.
    change=True: Aenderung einer bestehenden Ausleihe -- nur Dauer und Vorlauf pruefen (Rolle, Einweisung
    und offene Vorgaenge galten schon bei der Anfrage)."""
    if not getattr(equipment, 'org_id', None) or not start or not end:
        return None
    from models import Organization
    from core.collaborators import person_keys
    from core.orgs import membership, role_of
    from core.rental_flow import today_local
    org = Organization.query.get(equipment.org_id)
    rules = effective(org) if org else None
    if not rules or not identity:
        return None
    role = role_of(org, identity)
    if role in MANAGER_ROLES:
        return None
    if change:
        length = (end - start).days + 1
        if length > rules['max_days']:
            return f'{org.name}: höchstens {_days(rules["max_days"])} am Stück'
        ahead = (start - today_local()).days
        # check_lead: True = Start frueher (beide Grenzen), 'max' = Start spaeter (nur die Obergrenze)
        if check_lead and ahead > rules['lead_max_days']:
            return f'{org.name}: höchstens {_days(rules["lead_max_days"])} im Voraus anfragen'
        if check_lead is True and ahead < rules['lead_min_days']:
            return f'{org.name}: bitte mindestens {_days(rules["lead_min_days"])} im Voraus anfragen'
        return None
    # Rollen-Regel: Nicht-Mitglieder zaehlen wie "Mitglied" (Befund 2026-10-07: sonst konnte man durch
    # Austreten eine Regel "nur Manager:innen" umgehen)
    if (role or 'member') not in rules['booking_roles']:
        return f'Bei {org.name} dürfen nur ' + ', '.join(ROLE_TEXT[r] for r in rules['booking_roles']) + ' ausleihen'
    length = (end - start).days + 1
    if length > rules['max_days']:
        return f'{org.name}: höchstens {_days(rules["max_days"])} am Stück'
    ahead = (start - today_local()).days
    if check_lead and ahead < rules['lead_min_days']:
        return f'{org.name}: bitte mindestens {_days(rules["lead_min_days"])} im Voraus anfragen'
    if check_lead and ahead > rules['lead_max_days']:
        return f'{org.name}: höchstens {_days(rules["lead_max_days"])} im Voraus anfragen'
    if rules['briefing_required']:
        m = membership(org, identity)
        if not (m and m.status == 'active' and m.briefed_at):
            if not role:
                return (f'{org.name} verlangt vor der ersten Ausleihe eine Einweisung. Die gibt es nur für '
                        'Mitglieder – tritt zuerst der Institution bei.')
            return (f'{org.name} verlangt vor der ersten Ausleihe eine Einweisung. '
                    + (rules['briefing_text'] or 'Bitte melde dich bei der Institution.'))
    role_name = identity.get('role')
    keys = person_keys('user' if role_name == 'admin' else role_name, identity.get('id'))
    user_ids = [i for t, i in keys if t == 'user']
    if _open_count(org, user_ids, exclude_id, cart_id) >= rules['max_active']:
        return f'Du hast schon {rules["max_active"]} offene Ausleihen bei {org.name} – mehr erlaubt die Institution nicht'
    return None
