from abc import ABC, abstractmethod


class PaymentProvider(ABC):
    """Gemeinsames Interface fuer Zahlungs-Provider (aktuell: Stripe, geplant: Mollie).

    Ein Adapter kapselt alles Provider-Spezifische, damit app.py und die
    Checkout-/Kaution-Logik nie direkt gegen ein SDK programmieren. Neue
    Provider (z.B. Mollie) implementieren nur dieses Interface.
    """

    name = "base"

    @abstractmethod
    def create_marketplace_checkout(self, *, seller_reference, line_items, metadata,
                                     application_fee_cents, currency, return_url):
        """Erstellt eine Zahlung fuer GENAU EINEN Verkaeufer/Owner (Marketplace-Split).

        Gibt ein Objekt mit mindestens 'id' und 'client_secret' zurueck.
        """
        raise NotImplementedError

    @abstractmethod
    def create_deposit_hold(self, *, amount_cents, currency, metadata, return_url):
        """Autorisiert eine Kaution (manual capture). Das Geld bleibt bis zur
        Freigabe oder Teil-Belastung auf dem Plattform-Konto reserviert, nicht
        beim Owner. Gibt ein Objekt mit mindestens 'id' und 'client_secret' zurueck.
        """
        raise NotImplementedError

    @abstractmethod
    def capture_deposit(self, *, provider_reference, amount_cents=None):
        """Zieht eine zuvor autorisierte Kaution ganz oder teilweise ein (Schadensfall)."""
        raise NotImplementedError

    @abstractmethod
    def release_deposit(self, *, provider_reference):
        """Gibt eine autorisierte Kaution vollstaendig frei (keine Belastung)."""
        raise NotImplementedError

    @abstractmethod
    def refund(self, *, provider_reference, amount_cents=None):
        """Erstattet eine bereits abgebuchte Zahlung ganz oder teilweise."""
        raise NotImplementedError

    @abstractmethod
    def verify_webhook(self, *, payload, signature, secret):
        """Prueft die Webhook-Signatur und gibt das geparste Event zurueck."""
        raise NotImplementedError
