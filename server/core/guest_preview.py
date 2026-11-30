"""Gaeste-Vorschau (30.10.2026): "Wer ist schon dabei?" auf der Startseite fuer Gaeste -- NUR Personen, die es selbst eingeschaltet haben.

Datenschutz-Regeln (tools/guest_preview_check.py prueft sie mit Kanarienvoegeln):
  - Nur Opt-in (Profil-Schalter guest_preview_opt_in, Standard AUS; Zeitpunkt der Einwilligung in guest_preview_at). Ausschalten wirkt nach hoechstens 60 s.
  - Nur Erwachsene, nur bestaetigte, aktive, nicht gesperrte, nicht gerade geloeschte, nicht anonymisierte Konten, keine Admins.
  - Pro Person NUR: Vorname, erster Buchstabe des Nachnamens, Beruf, Stadt (nie PLZ/Strasse), bis 3 Faehigkeiten, eigenes Profilfoto.
    Keine Nummer (nichts zum Aufrufen/Durchzaehlen), keine E-Mail, kein Telefon, kein Geburtsdatum, keine Zeitpunkte.
  - Gesamtzahl der Mitglieder nur abgerundet auf 5 und erst ab 10 (kein genaues Mitzaehlen).
  - Reihenfolge wechselt taeglich, hoechstens 8 Karten. Die Antwort kommt von /api (fuer Suchmaschinen und KI-Bots gesperrt).
"""
import random
import time
from datetime import date

from core.names import initial_of
from core.uploads import is_own_image_url

MAX_CARDS = 8
CACHE_SECONDS = 60
_cache = {'at': 0.0, 'data': None}


def clear_cache():
    _cache.update(at=0.0, data=None)


def _adult(born, today):
    if born is None:
        return False
    return (today - born).days >= 18 * 365 + 5 and today.replace(year=today.year - 18) >= born


def _eligible(user, today):
    return bool(user.guest_preview_opt_in and not user.anonymized_at and not user.deletion_requested_at and user.email_verified_at
                and user.is_profile_active is not False and not user.is_account_locked and not user.is_admin and _adult(user.date_of_birth, today))


def _card(user):
    skills = sorted((s for s in user.user_skills if s.skill), key=lambda s: (not s.primary_skill, -(s.years_experience or 0), s.skill.name))
    return {
        'vorname': (user.firstName or '').strip()[:30],
        'nachname_anfang': initial_of(user.lastName),
        'beruf': (user.profession or '').strip()[:60] or None,
        'ort': (user.city or '').strip()[:60] or None,
        'faehigkeiten': [s.skill.name for s in skills[:3]],
        'bild': user.profileImage if user.profileImage and is_own_image_url(user.profileImage) else None,
    }


def preview():
    """{'mitglieder': [Karten], 'anzahl': abgerundete Gesamtzahl oder None} -- 60 s zwischengespeichert."""
    now = time.time()
    if _cache['data'] is not None and now - _cache['at'] < CACHE_SECONDS:
        return _cache['data']
    from models import User
    today = date.today()
    users = User.query.filter(User.email_verified_at.isnot(None), User.anonymized_at.is_(None)).all()
    shown = [u for u in users if _eligible(u, today)]
    random.Random(today.isoformat()).shuffle(shown)
    active = [u for u in users if not u.is_admin and not u.is_account_locked and u.is_profile_active is not False and not u.deletion_requested_at]
    total = (len(active) // 5) * 5 if len(active) >= 10 else None
    data = {'mitglieder': [_card(u) for u in shown[:MAX_CARDS]], 'anzahl': total}
    _cache.update(at=now, data=data)
    return data


def _clear_on_person_change(session, flush_context):
    """JEDE Aenderung an Nutzerkonten oder Faehigkeiten leert den Zwischenspeicher dieses Prozesses (2026-11-04, Randfall-Runde): Admin sperrt,
    Konto wird geloescht/anonymisiert, Alter/Bestaetigung/Foto aendern sich -- die Karte darf nicht bis zu 60 s weiterleben. (Mit mehreren
    Gunicorn-Prozessen gilt weiter "spaetestens nach 60 s": jeder Prozess hat seinen eigenen Zwischenspeicher.)"""
    from models import User, UserSkill
    for obj in (*session.new, *session.dirty, *session.deleted):
        if isinstance(obj, (User, UserSkill)):
            clear_cache()
            return


from sqlalchemy import event  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

event.listen(Session, 'after_flush', _clear_on_person_change)
