"""Ausleihe: Bestand/Status einer Anzeige, Wert-Schaetzung, Ausleihe aktivieren, Datums-Parser, Stripe-Fehlerbehandlung, Community-Konto. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
import stripe
from config import db
from core.ratings import award_score_points
from datetime import datetime
from flask import make_response
from functools import wraps
from models import EquipmentStateHistory, EquipmentStatus
# --- Ende Importe ---


def handle_stripe_errors(fn):
    """Faengt stripe.error.StripeError ab (z.B. ungueltiger/fehlender API-Key,
    unbekannte Account-ID) und gibt eine saubere JSON-Antwort statt eines
    rohen 500ers/Debug-Tracebacks zurueck."""
    @wraps(fn)
    def decorated(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except stripe.error.StripeError:
            from config import app
            app.logger.exception('Stripe')
            return make_response({"error": "Der Zahlungsdienst ist gerade nicht erreichbar."}, 502)
    return decorated

def parse_iso_datetime(date_str):
    """datetime.fromisoformat() mit 'Z'-Suffix (z.B. '2026-10-15T00:00:00.000Z',
    das Standardformat von JS' Date.toISOString()) funktioniert erst ab Python
    3.11 -- auf 3.9/3.10 (z.B. lokale Dev-Umgebungen) wirft es einen ValueError.
    Bewusst zentral statt an jeder einzelnen Stelle einzeln behandelt (frueher
    mehrfach dupliziert, u.a. als lokale Funktion in CompleteRentalAgreement)."""
    if not date_str:
        return None
    date_str = str(date_str)
    if date_str.endswith('Z'):
        date_str = date_str[:-1] + '+00:00'
    return datetime.fromisoformat(date_str)

def get_current_equipment_status(equipment_id):
    """Aktuellsten EquipmentStatus-Datensatz fuer ein Equipment holen.

    EquipmentStatus wird bei jeder Bestandsaenderung (Reservierung, Ausleihe,
    Rueckgabe...) als NEUE Zeile angelegt statt die bestehende zu aktualisieren
    (aehnlich einer History-Tabelle) -- 'equipment.status[0]' oder ein
    '.first()' ohne ORDER BY liefert dabei aber (bei SQLite typischerweise)
    die AELTESTE Zeile, nicht die aktuelle. Das fuehrte dazu, dass z.B. eine
    gerade erst reservierte Menge beim naechsten Checkout-Schritt wieder als
    'nicht verfuegbar' galt, weil die Pruefung auf dem laengst veralteten
    ersten Datensatz lief. Zentral statt an jeder Stelle einzeln, siehe
    parse_iso_datetime() oben fuer das gleiche Muster bei einem anderen Bug."""
    return (
        EquipmentStatus.query
        .filter(EquipmentStatus.equipment_id == equipment_id)
        .order_by(EquipmentStatus.id.desc())
        .first()
    )

EQUIPMENT_DEPRECIATION_RATES = {
    'Cameras': 0.18, 'Lenses': 0.08, 'Lighting': 0.12,
    'Audio': 0.10, 'Grip': 0.12, 'Support': 0.12,
    'Post-Production': 0.15, 'Power & Connectivity': 0.18,
    # Drehorte halten Wert länger
    'exterior': 0.05, 'interior': 0.05, 'industrial': 0.05,
    'historical': 0.03, 'nature': 0.05, 'urban': 0.05, 'greenscreen': 0.08,
}

CONDITION_MULTIPLIERS = {
    'A+': 1.00, 'A': 0.85, 'B': 0.70, 'C': 0.50, 'D': 0.20
}

def calculate_equipment_value(purchase_price, purchase_year, condition_grade, equipment_type):
    """Berechnet Schätzwert, Tier, Modus und Status für Equipment-Versicherung."""
    if not purchase_price or not purchase_year:
        return None, None, 'manual', 'needs_review'

    current_year = datetime.now().year
    age = max(0, current_year - int(purchase_year))
    rate = EQUIPMENT_DEPRECIATION_RATES.get(equipment_type, 0.15)
    cond_mult = CONDITION_MULTIPLIERS.get(condition_grade or 'B', 0.70)
    confidence = 1.0

    if age > 20 and (condition_grade or 'B') in ('A+', 'A', 'B'):
        # Vintage: Wert steigt mit Alter statt zu fallen
        vintage_premium = 1.0 + min(0.03 * (age - 20), 1.5)
        value = float(purchase_price) * cond_mult * vintage_premium
        mode = 'vintage'
        confidence -= 0.2
    else:
        depreciation = max(0.2, (1 - rate) ** age)
        value = float(purchase_price) * depreciation * cond_mult
        mode = 'standard'

    # Tier
    if value < 300: tier = 1
    elif value < 1500: tier = 2
    elif value < 5000: tier = 3
    else: tier = 4

    # Sehr hoher Wert → immer Review
    if value > 15000:
        confidence -= 0.3
    if mode == 'vintage':
        confidence -= 0.1

    if confidence >= 0.75: status = 'auto_approved'
    elif confidence >= 0.45: status = 'needs_review'
    else: status = 'manual_required'

    return round(value, 2), tier, mode, status

def activate_rental_agreement(agreement, cart_item, equipment, user, payment_status, payment_provider=None):
    """Setzt eine Rental Agreement nach erfolgreicher (oder nicht noetiger) Zahlung
    auf 'active' und bucht den Equipment-Bestand um. (Bis 2026-10-28 legte sie zusaetzlich eine EquipMe-
    "Bestellung" (OrderHistory) mit Name, Geraet und Lieferadresse an, die nirgends angezeigt wurde -- entfernt, B14.)
    Genutzt vom kostenlosen Sofort-Pfad in CheckingOut UND vom Stripe-Webhook,
    damit die Bestandslogik nur an einer Stelle existiert.
    """
    if agreement.agreement_status == 'active':
        return  # bereits verarbeitet (Idempotenz)

    current_status = get_current_equipment_status(equipment.id)
    if current_status.reserved_quantity < cart_item.quantity:
        raise ValueError("Nicht genug Bestand frei für diese Ausleihe.")

    last_state = EquipmentStateHistory.query.filter_by(
        equipment_id=equipment.id
    ).order_by(EquipmentStateHistory.changed_at.desc()).first()

    current_status.reserved_quantity -= cart_item.quantity
    current_status.rented_quantity += cart_item.quantity

    if last_state:
        db.session.add(EquipmentStateHistory(
            equipment_id=equipment.id,
            total_quantity=last_state.total_quantity,
            available_quantity=last_state.available_quantity,
            reserved_quantity=last_state.reserved_quantity - cart_item.quantity,
            rented_quantity=last_state.rented_quantity + cart_item.quantity,
            maintenance_quantity=last_state.maintenance_quantity,
            transit_quantity=last_state.transit_quantity,
            damaged_quantity=last_state.damaged_quantity,
            previous_state=last_state.new_state,
            # 2026-10-28 (B14): ohne Namen -- vorher "Anna Muster has rented 1 Sony A7" (auch fuer Gaeste sichtbar).
            # 'rented' bleibt das Stichwort fuer CalculateMonthlyTotals (routes/rentals.py).
            new_state=f'rented {cart_item.quantity}x (Ausleihe {agreement.id})',
            changed_at=datetime.utcnow(),
        ))


    agreement.agreement_status = 'active'
    agreement.payment_status = payment_status
    if payment_provider:
        agreement.payment_provider = payment_provider
    db.session.commit()

    # Pro-Bono-Score: Owner bekommt Punkte fuers Verleihen, User fuers Mieten.
    # Kostenlose Ausleihen bringen dem Owner zusaetzlich den hoechst-gewichteten
    # "community_contributions"-Bonus -- das ist der Community-Score-Hebel dafuer,
    # dass guenstiges/kostenloses Verleihen staerker belohnt wird als normale Vermietung.
    award_score_points(
        owner_id=equipment.owner_id, action_type='equipment_shared',
        points_field='equipment_shared_count',
        description=f'{equipment.make} {equipment.model} verliehen',
    )
    award_score_points(
        user_id=user.id, action_type='equipment_rented',
        points_field='equipment_rented_count',
        description=f'{equipment.make} {equipment.model} gemietet',
    )
    if not agreement.total_amount_cents:
        award_score_points(
            owner_id=equipment.owner_id, action_type='generosity_bonus',
            points_field='community_contributions',
            description=f'Kostenlose Ausleihe von {equipment.make} {equipment.model} ermöglicht',
        )
