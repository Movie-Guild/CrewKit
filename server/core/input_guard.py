"""Eingabe-Waechter (2026-11-04, Randfall-Sonde tools/fuzz_probe.py): faengt Eingaben ab, die nie aus der Oberflaeche kommen und sonst als
Serverfehler (500) enden -- und haelt das Protokoll sauber. Drei Schichten:

1. Nummern in der Adresse (`/equipment/<int:id>`): `SafeInt` lehnt alles ueber 2**31-1 schon beim Routing ab (404). Vorher: 2**63 oder mehr ->
   SQLite "Python int too large to convert to SQLite INTEGER" -> 500 bei JEDER Route mit Nummer.
2. Inhalt (JSON): vor jeder Route geprueft -- hoechstens 8 Ebenen tief, hoechstens 5 000 Eintraege je Liste/Objekt, Texte hoechstens 60 000 Zeichen,
   Zahlen im sicheren Bereich (+-2**53, kein NaN/Infinity), Schluessel sind Texte bis 100 Zeichen. Sonst 400 "Ungültige Eingabe".
   (Die echten Felder haben engere Grenzen -- `core/profile_fields.TEXT_LIMITS` u. a.; das hier ist nur das Netz darunter.)
3. Fehler, die nur durch fremde Eingaben entstehen koennen, werden zu 400 statt 500: `OverflowError` (Zahl zu gross fuer SQLite) und
   SQLAlchemy-Fehler "Typ wird nicht unterstuetzt" (Liste/Objekt statt Zahl/Text an der Datenbank) bzw. "falsche Zahl von Werten fuer den Schluessel".
   Die Ausnahme wird MIT Traceback protokolliert (app.logger.warning), damit echte Fehler nicht verschwinden.
Andere Ausnahmen (AttributeError, TypeError ...) bleiben 500: das sind Fehler im Code (z. B. `.strip()` auf einer Zahl) und gehoeren an der Quelle
behoben -- die Sonde meldet sie. Mit CREWKIT_STRIKT=1 sind Schicht 2 und 3 aus, damit eine Sonde die Ursachen findet. ACHTUNG: Die Sonden setzen den Schalter NICHT von selbst (bis 6.11.2026
stand hier das Gegenteil); fuer einen strengen Lauf: `CREWKIT_STRIKT=1 ./venv311/bin/python ../tools/fuzz_probe.py --schnell`.
"""
import math
import os

from flask import jsonify, request
from werkzeug.routing import IntegerConverter

MAX_DEPTH = 8
MAX_ITEMS = 5000
MAX_TEXT = 60_000
MAX_KEY = 100
SAFE_INT = 2 ** 53
INVALID = {"error": "Ungültige Eingabe"}


class SafeInt(IntegerConverter):
    """`<int:id>` mit Obergrenze 2**31-1 (laengere Nummern gibt es nie; groessere lassen SQLite abstuerzen)."""

    def __init__(self, map, **kwargs):  # noqa: A002 -- Name der Basisklasse
        kwargs.setdefault('max', 2 ** 31 - 1)
        super().__init__(map, **kwargs)


def problem_in(value, depth=0):
    """None oder ein kurzer Grund, warum dieser JSON-Inhalt nicht angenommen wird."""
    if depth > MAX_DEPTH:
        return 'zu tief verschachtelt'
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return None if -SAFE_INT <= value <= SAFE_INT else 'Zahl zu groß'
    if isinstance(value, float):
        return None if math.isfinite(value) and abs(value) <= SAFE_INT else 'Zahl zu groß'
    if isinstance(value, str):
        return None if len(value) <= MAX_TEXT else 'Text zu lang'
    if isinstance(value, list):
        if len(value) > MAX_ITEMS:
            return 'Liste zu lang'
        for item in value:
            reason = problem_in(item, depth + 1)
            if reason:
                return reason
        return None
    if isinstance(value, dict):
        if len(value) > MAX_ITEMS:
            return 'zu viele Felder'
        for key, item in value.items():
            if not isinstance(key, str) or len(key) > MAX_KEY:
                return 'Feldname ungültig'
            reason = problem_in(item, depth + 1)
            if reason:
                return reason
        return None
    return 'unbekannter Typ'


def install(app):
    strict = os.getenv('CREWKIT_STRIKT') == '1'

    @app.before_request
    def _guard_json():
        if strict or request.method not in ('POST', 'PUT', 'PATCH', 'DELETE') or not request.is_json:
            return None
        data = request.get_json(silent=True)
        reason = problem_in(data) if data is not None else None
        if reason:
            app.logger.info('Eingabe abgelehnt (%s): %s %s', reason, request.method, request.path)
            return jsonify(INVALID), 400
        return None

    from core.inputs import BadInput

    def _bad_type(exc):
        app.logger.info('Falscher Typ -> 400: %s %s (%s)', request.method, request.path, str(exc)[:120])
        return jsonify(INVALID), 400

    app.register_error_handler(BadInput, _bad_type)   # bewusste Pruefung (core/inputs.py): auch im strikten Modus
    if strict:
        return

    def _bad_input(exc):
        app.logger.warning('Ungültige Eingabe -> 400: %s %s (%s: %s)', request.method, request.path, type(exc).__name__, str(exc)[:160], exc_info=exc)
        return jsonify(INVALID), 400

    app.register_error_handler(OverflowError, _bad_input)

    from sqlalchemy import exc as sa_exc

    def _db_input(exc):
        text = str(exc)
        if isinstance(exc, sa_exc.InvalidRequestError) and 'in identifier to formulate primary key' not in text:
            raise exc
        if isinstance(exc, sa_exc.StatementError) and not any(m in text for m in ('is not supported', 'Error binding parameter', 'too large to convert')):
            raise exc
        return _bad_input(exc)

    for cls in (sa_exc.StatementError, sa_exc.InvalidRequestError):
        app.register_error_handler(cls, _db_input)
