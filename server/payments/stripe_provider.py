import os
import stripe
from dotenv import load_dotenv

from .base import PaymentProvider

# Eigenstaendig geladen (nicht auf die Reihenfolge der app.py-Imports verlassen) --
# .env.local liegt im Repo-Root, server/ ist das cwd beim Start von app.py.
load_dotenv('../.env.local')

# 'live' oder 'test' (Default) -- steuert, welcher Stripe-Key geladen wird.
STRIPE_MODE = os.getenv('STRIPE_MODE', 'test')
stripe.api_key = (
    os.getenv('STRIPE_LIVE_SECRET_KEY') if STRIPE_MODE == 'live'
    else os.getenv('STRIPE_TEST_SECRET_KEY')
)

FRONTEND_URL = os.getenv('FRONTEND_URL', 'https://example.org')
PLATFORM_FEE_PERCENT = float(os.getenv('PLATFORM_FEE_PERCENT', '10'))
DEPOSIT_PERCENT = float(os.getenv('DEPOSIT_PERCENT', '10'))
DEPOSIT_MIN_CENTS = int(os.getenv('DEPOSIT_MIN_CENTS', '2000'))
DEPOSIT_MAX_CENTS = int(os.getenv('DEPOSIT_MAX_CENTS', '50000'))
# Stripe storniert nicht eingezogene manual-capture Holds nach ca. 7 Tagen automatisch.
DEPOSIT_MAX_HOLD_DAYS = int(os.getenv('DEPOSIT_MAX_HOLD_DAYS', '7'))


def calculate_platform_fee_cents(total_amount_cents):
    """0 fuer kostenlose Ausleihen -- wer gratis verleiht, verursacht keine Gebuehr."""
    if not total_amount_cents:
        return 0
    return round(total_amount_cents * (PLATFORM_FEE_PERCENT / 100))


def calculate_deposit_cents(equipment):
    """Kaution haengt am Versicherungswert des Equipments, nicht am Mietpreis --
    ein kostenlos verliehenes Geraet braucht trotzdem Schutz vor Schaden."""
    base_value_eur = equipment.estimated_value or 0
    if base_value_eur <= 0:
        return 0
    deposit = round(base_value_eur * 100 * (DEPOSIT_PERCENT / 100))
    return max(DEPOSIT_MIN_CENTS, min(deposit, DEPOSIT_MAX_CENTS))


def default_return_url():
    return f"{FRONTEND_URL}/checkout/successful/return?session_id={{CHECKOUT_SESSION_ID}}"


class StripeProvider(PaymentProvider):
    name = "stripe"

    def create_marketplace_checkout(self, *, seller_reference, line_items, metadata,
                                     application_fee_cents, currency, return_url=None):
        payment_intent_data = {
            "metadata": metadata,
            "transfer_data": {"destination": seller_reference},
        }
        if application_fee_cents:
            payment_intent_data["application_fee_amount"] = application_fee_cents

        return stripe.checkout.Session.create(
            line_items=line_items,
            payment_intent_data=payment_intent_data,
            # "card" traegt Apple Pay/Google Pay automatisch mit (laufen technisch
            # ueber Kartennetze, kein eigener payment_method_type noetig). PayPal ist
            # in DE wichtiger als die Kreditkarte selbst (siehe CREWKIT_CORE.md 5.1) --
            # geht nur bei der Miete, NICHT bei der Kaution (kein manual-capture Hold).
            payment_method_types=["card", "paypal"],
            mode="payment",
            ui_mode="embedded",
            return_url=return_url or default_return_url(),
        )

    def create_deposit_hold(self, *, amount_cents, currency, metadata, return_url=None):
        # Bewusst KEIN transfer_data/destination: das Geld geht nie an den Owner,
        # sondern bleibt bis zur Freigabe oder Teil-Belastung auf dem Plattform-Konto.
        return stripe.checkout.Session.create(
            line_items=[{
                "price_data": {
                    "currency": currency,
                    "product_data": {"name": "Kaution (Sicherheitsleistung)"},
                    "unit_amount": amount_cents,
                    "tax_behavior": "exclusive",
                },
                "quantity": 1,
            }],
            payment_intent_data={
                "capture_method": "manual",
                "metadata": {**metadata, "kind": "deposit"},
            },
            # Nur "card" (traegt Apple Pay/Google Pay automatisch mit) -- PayPal und
            # SEPA-Lastschrift unterstuetzen keinen manual-capture Hold, daher fuer die
            # Kaution nicht anbieten, siehe CREWKIT_CORE.md 5.1.
            payment_method_types=["card"],
            mode="payment",
            ui_mode="embedded",
            return_url=return_url or default_return_url(),
        )

    def capture_deposit(self, *, provider_reference, amount_cents=None):
        kwargs = {}
        if amount_cents is not None:
            kwargs["amount_to_capture"] = amount_cents
        return stripe.PaymentIntent.capture(provider_reference, **kwargs)

    def release_deposit(self, *, provider_reference):
        return stripe.PaymentIntent.cancel(provider_reference)

    def refund(self, *, provider_reference, amount_cents=None):
        kwargs = {"payment_intent": provider_reference}
        if amount_cents is not None:
            kwargs["amount"] = amount_cents
        return stripe.Refund.create(**kwargs)

    def verify_webhook(self, *, payload, signature, secret):
        return stripe.Webhook.construct_event(payload=payload, sig_header=signature, secret=secret)


PROVIDERS = {"stripe": StripeProvider()}
