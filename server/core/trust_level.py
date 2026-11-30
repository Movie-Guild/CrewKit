"""Vertrauensleiter fuer neue Konten (2026-11-07, Paket 3, B8).

Betrueger bauen Vertrauen erst mit kleinen, ehrlichen Ausleihen auf (recherche/2026-10-07_Gearbooker_Versicherung_Marketing.md). Darum
darf ein NEUES Konto zuerst nur Geraete bis zu einer kleinen Wertgrenze anfragen; die Grenze waechst mit abgeschlossenen Ausleihen.
  Neu      0 abgeschlossene Ausleihen            -> Geraete bis LEVELS[0].limit_eur
  Dabei    1 bis 2 abgeschlossene Ausleihen      -> bis LEVELS[1].limit_eur
  Bewaehrt 3+ abgeschlossene Ausleihen ODER Ausweis geprueft -> keine Grenze
Bestaetigte Schaeden als Mieter:in deckeln das Konto bei „Dabei“ (auch mit Ausweis). Gerechnet wird je Anfrage: Zeitwert x Anzahl.
Keine Grenze bei: Bekannten der Verleih-Seite (Verbindung, Projekt, Institution, fruehere Ausleihe -- das prueft core/request_gate.py),
Studios/Drehorten, Geraeten ohne Wertangabe. Alle Zahlen stehen HIER OBEN.
"""
from models import RentalAgreement, db

LEVELS = (
    {'stage': 0, 'name': 'Neu', 'min_completed': 0, 'limit_eur': 300},
    {'stage': 1, 'name': 'Dabei', 'min_completed': 1, 'limit_eur': 1000},
    {'stage': 2, 'name': 'Bewährt', 'min_completed': 3, 'limit_eur': None},   # None = ohne Grenze
)
DAMAGE_CAP_STAGE = 1


def completed_as_renter(keys):
    """Abgeschlossene Ausleihen als Mieter:in (beide Konten der Person)."""
    user_ids = [i for t, i in keys if t == 'user']
    if not user_ids:
        return 0
    return RentalAgreement.query.filter(RentalAgreement.user_id.in_(user_ids), RentalAgreement.agreement_status == 'completed').count()


def _euro(value):
    return f'{value:,.0f} €'.replace(',', '.')


def level_for_keys(keys):
    """{'stage', 'name', 'completed', 'damages', 'verified', 'limit_eur', 'next'} -- next = Satz, wie es weitergeht (oder None)."""
    from core.reliability import reliability
    from core.verification import current
    completed = completed_as_renter(keys)
    damages = int(((reliability(keys).get('as_renter') or {}).get('damages')) or 0)
    verified = any(current(kind, pid) for kind, pid in keys)
    stage = max(level['stage'] for level in LEVELS if completed >= level['min_completed'])
    if verified and damages == 0:
        stage = LEVELS[-1]['stage']
    if damages > 0:
        stage = min(stage, DAMAGE_CAP_STAGE)
    level = LEVELS[stage]
    if damages > 0:
        following = (f'Bestätigte Schäden begrenzen dein Konto auf Geräte bis {_euro(level["limit_eur"])}. '
                     'Schreib uns, wenn das nicht stimmt.')
    elif stage == 0:
        following = (f'Mit einer abgeschlossenen Ausleihe geht es bis {_euro(LEVELS[1]["limit_eur"])}, '
                     f'mit {LEVELS[2]["min_completed"]} abgeschlossenen Ausleihen oder geprüftem Ausweis ohne Grenze.')
    elif stage == 1:
        missing = max(LEVELS[2]['min_completed'] - completed, 1)
        following = (f'Mit {missing} weiteren abgeschlossenen {"Ausleihe" if missing == 1 else "Ausleihen"} '
                     'oder geprüftem Ausweis geht es ohne Grenze.')
    else:
        following = None
    return {'stage': stage, 'name': level['name'], 'completed': completed, 'damages': damages, 'verified': verified,
            'limit_eur': level['limit_eur'], 'next': following}


def request_value_eur(equipment, quantity=1):
    """Zeitwert x Anzahl (0 bei Studios/Drehorten und Geraeten ohne Wertangabe)."""
    from core.rental_policy import is_place, unit_value_eur
    if equipment is None or is_place(equipment):
        return 0.0
    try:
        count = max(int(quantity or 1), 1)
    except (TypeError, ValueError):
        count = 1
    return unit_value_eur(equipment) * count


def needs_level(equipment, quantity=1):
    """Lohnt die Abfrage der Stufe? Nein bei kleinem Wert (unter der kleinsten Grenze) -- spart Datenbank-Abfragen bei fast jeder Anzeige."""
    return request_value_eur(equipment, quantity) > LEVELS[0]['limit_eur']


def limit_problem(keys, equipment, quantity=1, level=None):
    """Text, warum ein Konto dieses Geraet (noch) nicht anfragen darf -- sonst None. level: schon berechnete Stufe (spart Abfragen)."""
    value = request_value_eur(equipment, quantity)
    if value <= LEVELS[0]['limit_eur']:
        return None   # kleiner Wert: nie ein Problem (und keine Abfrage noetig)
    level = level or level_for_keys(keys)
    limit = level['limit_eur']
    if limit is None or value <= limit:
        return None
    return (f'Für dein Konto gilt noch eine Grenze: Geräte bis {_euro(limit)} Wert (dieses hat ca. {_euro(value)}). '
            f'{level["next"] or ""}').strip()
