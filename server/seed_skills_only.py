#!/usr/bin/env python3
"""Legt die Film-/Video-Skill-Kategorien und Skills an (idempotent -- vorhandene werden
uebersprungen, man kann es also gefahrlos mehrfach ausfuehren).

Gehoert zur Ersteinrichtung jeder neuen Datenbank (lokal UND Server): ohne diese Daten
schlaegt jede Skill-Auswahl fehl und der Skill-Filter bei "Personen" ist leer (so live
passiert, siehe CREWKIT_CORE.md). 2026-09-30 aus seeds.py hierher verschoben -- seeds.py
(2136 Zeilen Original-Repo-Demodaten, loeschte beim Ausfuehren die ganze DB) ist entfernt.

Aufruf (im Ordner server/):         ./venv/bin/python seed_skills_only.py
Auf dem Server (im web-Container):   docker compose exec web python3 seed_skills_only.py
"""

from app import app  # legt auf einer neuen, leeren DB zuerst die Tabellen an (core/schema.py)
from config import db
from models import Skill, SkillCategory


def seed_skills():
    """Seed film/video production skills from PDF requirements"""
    print("Seeding film/video production skills...")

    # Define skill categories and their skills based on PDF
    categories_data = [
        {
            'name': 'Vor der Kamera/Mikro',
            'description': 'On-screen and performance roles',
            'order': 1,
            'skills': [
                {'name': 'Schauspiel', 'description': 'Acting and performance', 'icon': '🎭'},
                {'name': 'Instrument', 'description': 'Musical instrument performance', 'icon': '🎸'},
                {'name': 'Gesang', 'description': 'Vocal performance', 'icon': '🎤'},
                {'name': 'Reden/Interviews', 'description': 'Public speaking and interviews', 'icon': '🗣️'},
                {'name': 'Sprecher/Synchronsprecher', 'description': 'Voice-over and dubbing', 'icon': '🎙️'},
                {'name': 'Stunt', 'description': 'Stunt coordination and performance', 'icon': '🤸'},
            ]
        },
        {
            'name': 'Hinter der Kamera/Mikro',
            'description': 'Production crew roles',
            'order': 2,
            'skills': [
                {'name': 'Planung', 'description': 'Production planning and coordination', 'icon': '📋'},
                {'name': 'Aufnahmeleitung', 'description': 'Production management', 'icon': '📊'},
                {'name': 'Schreiben (Drehbuch, Lyrics, Texte)', 'description': 'Writing and scriptwriting', 'icon': '✍️'},
                {'name': 'DOP', 'description': 'Director of Photography', 'icon': '🎬'},
                {'name': 'Kamera', 'description': 'Camera operation', 'icon': '📹'},
                {'name': 'Grip', 'description': 'Grip and rigging', 'icon': '🔧'},
                {'name': 'Licht', 'description': 'Lighting technician', 'icon': '💡'},
                {'name': 'Regie', 'description': 'Directing', 'icon': '🎯'},
                {'name': 'Ton', 'description': 'Sound recording and mixing', 'icon': '🎚️'},
                {'name': 'Kostüm & Make-up', 'description': 'Costume and makeup', 'icon': '💄'},
                {'name': 'Setdesign', 'description': 'Set design and art direction', 'icon': '🎨'},
                {'name': 'Continuity', 'description': 'Script supervision and continuity', 'icon': '📝'},
                {'name': 'Transport', 'description': 'Transportation and logistics', 'icon': '🚚'},
                {'name': 'Catering', 'description': 'Catering and craft services', 'icon': '🍴'},
                {'name': 'FX', 'description': 'Special effects', 'icon': '💥'},
                {'name': 'Produzent/Produzentin', 'description': 'Film and media producer', 'icon': '🎥'},
            ]
        },
        {
            'name': 'Postproduktion',
            'description': 'Post-production roles',
            'order': 3,
            'skills': [
                {'name': 'VFX', 'description': 'Visual effects', 'icon': '✨'},
                {'name': 'Schnitt', 'description': 'Video editing', 'icon': '✂️'},
                {'name': 'Audioproduktion', 'description': 'Audio post-production', 'icon': '🔊'},
                {'name': 'Musikproduktion', 'description': 'Music production and composition', 'icon': '🎵'},
                {'name': 'Komposition', 'description': 'Music composition for film', 'icon': '🎼'},
                {'name': 'Dialog Edit', 'description': 'Dialogue editing and cleanup', 'icon': '💬'},
                {'name': 'Foley Artist', 'description': 'Foley and sound effects creation', 'icon': '👣'},
                {'name': 'Sounddesigner*In', 'description': 'Sound design for film and media', 'icon': '🎧'},
                {'name': 'Filmtonmeister*In', 'description': 'Film sound mixing and mastering', 'icon': '🎛️'},
                {'name': 'Colorgrading', 'description': 'Color grading and correction', 'icon': '🌈'},
            ]
        }
    ]

    # Create categories and skills
    for cat_data in categories_data:
        # Check if category already exists
        category = SkillCategory.query.filter_by(name=cat_data['name']).first()
        if not category:
            category = SkillCategory(
                name=cat_data['name'],
                description=cat_data['description'],
                order=cat_data['order']
            )
            db.session.add(category)
            db.session.flush()  # Get category ID

        # Create skills for this category
        for skill_data in cat_data['skills']:
            # Check if skill already exists
            skill = Skill.query.filter_by(name=skill_data['name']).first()
            if not skill:
                skill = Skill(
                    name=skill_data['name'],
                    description=skill_data['description'],
                    icon=skill_data['icon'],
                    skill_category_id=category.id
                )
                db.session.add(skill)

    db.session.commit()
    print(f"✅ Seeded {SkillCategory.query.count()} skill categories and {Skill.query.count()} skills")


if __name__ == '__main__':
    with app.app_context():
        print("Running skills seed...")
        seed_skills()
        print("\n✅ Skills seeding complete!")
