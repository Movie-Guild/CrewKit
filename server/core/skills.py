"""Skills einer Person (2026-10-21, GESAMTPRUEFUNG F28). Vorher zwei fast gleiche Handler (Nutzer/Anbieter) ohne Pruefung:
unbekannte skill_id legte kaputte Zeilen an, experience_level war beliebiger Text, Fehler kamen als Python-Text zurueck.
Neue Skills legt jede Person fuer alle an (sie erscheinen in der Auswahl) -- darum Laenge, Zeichen und Grenze."""
import re

from config import db
from models import Skill, SkillCategory, UserSkill

LEVELS = ('Beginner', 'Intermediate', 'Advanced', 'Expert')
NAME_RE = re.compile(r"^[\w][\w .,&+'()/-]{1,39}$", re.UNICODE)


def clean_skill_name(name):
    name = ' '.join(str(name or '').split())
    return name if NAME_RE.match(name) else None


def add_skill(kind, account_id, data):
    """(UserSkill, None) oder (None, (fehler, status))."""
    data = data or {}
    try:
        if isinstance(data.get('skill_id'), bool):
            raise TypeError   # true zaehlte als Skill Nr. 1 (Feld-Sonde 22.11., Geschwister)
        skill = Skill.query.get(int(data.get('skill_id')))
    except (TypeError, ValueError):
        skill = None
    if skill is None:
        return None, ('Skill nicht gefunden', 404)
    level = data.get('experience_level') or 'Beginner'
    if level not in LEVELS:
        return None, ('Unbekannte Stufe', 400)
    col = UserSkill.user_id if kind == 'user' else UserSkill.owner_id
    if UserSkill.query.filter(col == account_id, UserSkill.skill_id == skill.id).first():
        return None, ('Diesen Skill hast du schon', 409)
    us = UserSkill(skill_id=skill.id, experience_level=level, **({'user_id': account_id} if kind == 'user' else {'owner_id': account_id}))
    db.session.add(us)
    db.session.commit()
    return us, None


def create_skill(category_id, name, sub_category=None):
    """(Skill, status) oder (None, (fehler, status)). Gleicher Name (ohne Gross/klein) -> vorhandener Skill."""
    if not SkillCategory.query.get(category_id):
        return None, ('Kategorie nicht gefunden', 404)
    clean = clean_skill_name(name)
    if not clean:
        return None, ('Name: 2 bis 40 Zeichen, nur Buchstaben, Zahlen und einfache Zeichen', 400)
    existing = Skill.query.filter(db.func.lower(Skill.name) == clean.lower()).first()
    if existing:
        return existing, 200
    sub = ' '.join(str(sub_category or '').split())[:80] or None
    skill = Skill(name=clean, skill_category_id=category_id, sub_category=sub)
    db.session.add(skill)
    db.session.commit()
    return skill, 201
