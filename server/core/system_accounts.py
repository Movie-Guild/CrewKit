"""System-Konten ohne Login (2026-10-07, Nutzerbefund: "Ich kann CrewKit Community als Kollaborateur
anfragen und sehe Abzeichen und Karte").

Zwei Arten, beide EquipmentOwner mit dem Passwort-Platzhalter '!no-login-':
- 'community': "CrewKit Community" -- ihm gehoeren die oeffentlichen Community-Drehorte
  (core/community_places.py). Niemand liest dort Nachrichten oder Glocken.
- 'org': das Anbieter-Konto einer Institution (core/orgs.py). Dort handeln die Manager:innen.

Diese Konten sind keine Personen: keine Kollaboration, keine Nachrichten an das Konto selbst, keine
Abzeichen, keine Bewertungs-/Zuverlaessigkeits-Anzeige, nicht in Personen-Listen und Ranglisten.
Glocken an ein Institutions-Konto gehen an dessen Manager:innen (core/notifications.py).
"""
NO_LOGIN = '!no-login-'


def is_system_owner(owner):
    return bool(owner is not None and (getattr(owner, '_password_hash', '') or '').startswith(NO_LOGIN))


def system_kind(owner):
    """'community' | 'org' | None."""
    if not is_system_owner(owner):
        return None
    from models import Organization
    return 'org' if Organization.query.filter_by(owner_account_id=owner.id).first() else 'community'


def system_kind_by_id(owner_id):
    from models import EquipmentOwner
    return system_kind(EquipmentOwner.query.get(owner_id)) if owner_id else None


def real_people_filter():
    """SQL-Bedingung: nur echte Anbieter-Konten (fuer Personen-Listen, Suche, Ranglisten)."""
    from models import EquipmentOwner
    return ~EquipmentOwner._password_hash.like(NO_LOGIN + '%')
