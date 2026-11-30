"""Zeitpunkte fuer die Oberflaeche (2026-10-05).

Der Server speichert Zeitpunkte in Weltzeit (datetime.utcnow, ohne Zeitzonen-Angabe).
Ohne Kennzeichen hielt der Browser sie fuer ORTSzeit -- jede angezeigte Uhrzeit war in
Deutschland 1-2 Stunden zu frueh (Nachrichten, Meldungen, Benachrichtigungen ...).
Mit angehaengtem 'Z' (= Weltzeit) rechnet jeder Browser selbst richtig um.
"""
from datetime import datetime

# Gleiches Format fuer alle Datenbank-Objekte (SerializerMixin.to_dict), siehe models.py
DATETIME_FORMAT = '%Y-%m-%dT%H:%M:%SZ'


def utc_iso(value):
    """datetime (naiv = Weltzeit) -> '2026-10-05T13:58:50Z'; date bleibt '2026-10-05'."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat() + 'Z' if value.tzinfo is None else value.isoformat()
    return value.isoformat()
