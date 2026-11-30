"""Suche ohne Umlaut-Sorgen (2026-11-04, Randfall-Runde): "Koeln", "Koln" und "Köln" sind derselbe Suchtext, "Strasse" findet "Straße", Gross/Klein egal.
Gleiche Regel wie im Browser (client/src/utils/search.js) -- Aenderungen immer an beiden Stellen.

SQLite kann Gross/Klein nur fuer ASCII (`ilike('%müller%')` findet "MÜLLER" NICHT) und kennt weder Umlaut-Faltung noch Escape fuer `%`/`_` im Suchtext
("100%" traf alles). Darum: `fold()` als SQL-Funktion (config.py, beim Verbinden registriert) und `contains(spalte, text)` baut daraus einen sicheren LIKE.
"""
import unicodedata


def fold(text):
    text = unicodedata.normalize('NFKD', str(text if text is not None else ''))
    text = ''.join(c for c in text if not unicodedata.combining(c)).lower()
    return text.replace('ß', 'ss').replace('ae', 'a').replace('oe', 'o').replace('ue', 'u').strip()


def escape_like(text):
    return text.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')


def contains(column, text):
    """SQLAlchemy-Bedingung: Spalte enthaelt den Suchtext (gefaltet, ohne LIKE-Platzhalter)."""
    from sqlalchemy import func
    return func.fold(column).like(f'%{escape_like(fold(text))}%', escape='\\')
