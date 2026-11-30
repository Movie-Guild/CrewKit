"""Ausleih-Schreibzugriffe nacheinander (2026-11-04, tools/race_check.py).

Problem: Die Ausleih-Wege lesen einen Stand, rechnen und schreiben zurueck (`was_both`, `reserved_quantity += qty`, `availability_problem()` dann Status setzen).
Kommen zwei Anfragen im selben Moment (Doppelklick auf "Bestaetigen", zwei Personen fuer dasselbe Einzelstueck), lesen beide den ALTEN Stand:
die Reservierung wurde doppelt gezaehlt (Test: in 40 von 40 Durchgaengen), Bestandszahlen liefen auseinander.

Loesung: Jede AENDERNDE Anfrage an die Module in LOCK_MODULES (Ausleihen, Warenkorb, Schaeden, Favoriten, Projekte, Anzeigen ...) holt als ALLERERSTE
Datenbank-Anweisung die Schreib-Sperre (ein harmloses UPDATE; SQLite hat nur einen Schreiber -- jede weitere Anfrage wartet bis zu `busy_timeout`
= 10 s) und liest danach alles frisch. Die Sperre endet mit dem ersten `commit()` bzw. am Ende der Anfrage (Rollback). Gelesen wird weiter ohne Sperre.
Bei Postgres (spaeter) ersetzt man das UPDATE durch `pg_advisory_xact_lock(1)`.
Nur angemeldete Anfragen holen die Sperre (anonymes Hämmern auf diese Wege serialisiert nicht die echten). Dauert das Warten laenger als 10 s
("database is locked"), antwortet der Server 503 mit Retry-After statt 500.
"""
from flask import jsonify, request
from sqlalchemy import exc as sa_exc
from sqlalchemy import text

from config import db

# Ausleihe/Bestand: routes.rentals, cart, damages, discounts. Dazu die Wege, bei denen "pruefen, ob es das schon gibt" und "anlegen" nacheinander laufen
# (Favoriten, gespeicherte Suchen, Bewertungen, Meldungen, Kollaborationen, Anteile, Projekte, Anzeigen, Community-Vorschlaege, Faehigkeiten, Verifizierung).
# NICHT dabei: routes.payments (Stripe-Aufrufe waehrend der Sperre), Uploads, Geocoder, Mail-Wege, Nachrichten (Doppeltes ist dort harmlos).
LOCK_MODULES = {'routes.rentals', 'routes.cart', 'routes.damages', 'routes.discounts', 'routes.favorites', 'routes.saved_searches', 'routes.reviews',
                'routes.reports', 'routes.collaborations', 'routes.responsibility', 'routes.projects', 'routes.equipment', 'routes.community',
                'routes.skills', 'routes.verification', 'routes.push'}   # routes.push (2026-11-21): Abo "erst suchen, dann anlegen" (ohne Netz in der Anfrage)
WRITE_METHODS = ('POST', 'PATCH', 'PUT', 'DELETE')


def take_write_lock():
    """Schreib-Sperre holen (erste Anweisung der Anfrage) und alle bisher geladenen Objekte verwerfen, damit der Stand frisch gelesen wird.
    Auch mitten in einer Anfrage nutzbar (einzelne Wege ausserhalb von LOCK_MODULES, 6.11.2026): erst `flush()`, sonst wirft `expire_all()` Aenderungen
    weg, die der Weg schon an Objekten gemacht hat (Fund: "Anfrage blockieren" verlor das Abgelehnt-Setzen der Nachrichtenanfrage, messaging_check)."""
    db.session.flush()
    db.session.execute(text('UPDATE agreements SET id = id WHERE id = (SELECT MIN(id) FROM agreements)'))
    db.session.expire_all()


def install(app):
    @app.before_request
    def _serialize_rental_writes():
        if request.method not in WRITE_METHODS or request.url_rule is None:
            return None
        view = app.view_functions.get(request.url_rule.endpoint)
        module = getattr(getattr(view, 'view_class', None), '__module__', None) or getattr(view, '__module__', '')
        if module not in LOCK_MODULES:
            return None
        from core.identity import get_current_user_identity
        from flask_jwt_extended import verify_jwt_in_request
        try:
            verify_jwt_in_request(optional=True)
        except Exception:  # noqa: BLE001 -- ungueltiges Token: die Route selbst antwortet 401
            return None
        if not get_current_user_identity():
            return None
        take_write_lock()
        return None

    def _busy(exc):
        if 'database is locked' not in str(exc):
            raise exc
        app.logger.warning('Datenbank belegt (database is locked): %s %s', request.method, request.path)
        response = jsonify({"error": "Gerade ist viel los. Bitte versuche es in ein paar Sekunden noch einmal."})
        response.status_code = 503
        response.headers['Retry-After'] = '3'
        return response

    app.register_error_handler(sa_exc.OperationalError, _busy)
