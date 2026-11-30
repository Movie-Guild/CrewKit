"""
Seed script to complete all test profiles with:
- German addresses
- Skills
- Active radius
- Privacy settings (varied: all, collaborators, none)
- Complete contact info

Run with: python seed_complete_profiles.py
"""

from models import db, User, EquipmentOwner, Skill, UserSkill
from encryption import hmac_email
from app import app
import random

# German cities with realistic data
GERMAN_CITIES = [
    {"city": "Berlin", "state": "Berlin", "postal_code": "10115", "country": "Deutschland"},
    {"city": "München", "state": "Bayern", "postal_code": "80331", "country": "Deutschland"},
    {"city": "Hamburg", "state": "Hamburg", "postal_code": "20095", "country": "Deutschland"},
    {"city": "Köln", "state": "Nordrhein-Westfalen", "postal_code": "50667", "country": "Deutschland"},
    {"city": "Frankfurt am Main", "state": "Hessen", "postal_code": "60311", "country": "Deutschland"},
    {"city": "Stuttgart", "state": "Baden-Württemberg", "postal_code": "70173", "country": "Deutschland"},
    {"city": "Düsseldorf", "state": "Nordrhein-Westfalen", "postal_code": "40213", "country": "Deutschland"},
    {"city": "Leipzig", "state": "Sachsen", "postal_code": "04109", "country": "Deutschland"},
    {"city": "Dresden", "state": "Sachsen", "postal_code": "01067", "country": "Deutschland"},
    {"city": "Hannover", "state": "Niedersachsen", "postal_code": "30159", "country": "Deutschland"},
    {"city": "Nürnberg", "state": "Bayern", "postal_code": "90402", "country": "Deutschland"},
    {"city": "Potsdam", "state": "Brandenburg", "postal_code": "14467", "country": "Deutschland"},
    {"city": "Heidelberg", "state": "Baden-Württemberg", "postal_code": "69117", "country": "Deutschland"},
    {"city": "Freiburg", "state": "Baden-Württemberg", "postal_code": "79098", "country": "Deutschland"},
    {"city": "Mainz", "state": "Rheinland-Pfalz", "postal_code": "55116", "country": "Deutschland"},
]

GERMAN_STREETS = [
    "Hauptstraße", "Berliner Straße", "Schillerstraße", "Goethestraße", "Bahnhofstraße",
    "Gartenstraße", "Waldstraße", "Parkstraße", "Lindenstraße", "Mozartstraße",
    "Kirchstraße", "Schulstraße", "Bergstraße", "Rosenstraße", "Friedrichstraße"
]

GERMAN_FIRST_NAMES = [
    "Max", "Anna", "Lukas", "Sophie", "Felix", "Emma", "Leon", "Mia", "Paul", "Laura",
    "Jonas", "Lena", "Tim", "Julia", "David", "Lisa", "Niklas", "Sarah", "Jan", "Hannah"
]

GERMAN_LAST_NAMES = [
    "Müller", "Schmidt", "Wolf", "Fischer", "Weber", "Meyer", "Wagner", "Becker",
    "Schulz", "Hoffmann", "Koch", "Richter", "Klein", "Wolf", "Schröder", "Neumann"
]

PROFESSIONS = [
    "Kameramann/frau", "Regisseur/in", "Cutter/in", "Tonmeister/in", "Produzent/in",
    "Schauspieler/in", "Beleuchter/in", "Student/in Film", "Filmemacher/in", "VFX Artist",
    "Colorist", "Sounddesigner/in", "Drehbuchautor/in", "Kameraassistent/in", "Gaffer"
]

BIOS = [
    "Leidenschaftlicher Filmemacher mit Fokus auf Dokumentarfilme. Immer auf der Suche nach spannenden Projekten.",
    "Student an der Filmhochschule, spezialisiert auf Kameraarbeit und Lichtgestaltung.",
    "Freiberuflicher Cutter mit 5 Jahren Erfahrung in Kurzfilm und Werbung.",
    "Musikerin und Sounddesignerin. Kreiere einzigartige Klangwelten für Film und Medien.",
    "Regieassistent mit Erfahrung bei verschiedenen Low-Budget-Produktionen.",
    "Ambitionierte Schauspielerin, offen für Theater und Filmrollen.",
    "Technischer Allrounder - von Kamera bis Schnitt, ich kann alles bedienen.",
    "Colorist und VFX-Enthusiast. Spezialisiert auf DaVinci Resolve.",
    "Kreatives Multitalent mit Schwerpunkt Drehbuchentwicklung und Produktion.",
    "Erfahrener Tonmeister für On-Set-Aufnahmen und Postproduktion.",
]

VISIBILITY_OPTIONS = ["all", "collaborators", "none"]

def seed_complete_profiles():
    """Update all existing users and owners with complete German data"""
    print("Updating profiles with complete German data...")

    # Get all skills
    skills = Skill.query.all()
    skill_ids = [s.id for s in skills]

    if not skill_ids:
        print("Keine Fähigkeiten gefunden. Erst seed_skills_only.py ausführen.")
        return

    # Update all Users
    users = User.query.all()
    print(f"Updating {len(users)} users...")

    for i, user in enumerate(users):
        city_data = GERMAN_CITIES[i % len(GERMAN_CITIES)]

        # Update location
        user.city = city_data["city"]
        user.state = city_data["state"]
        user.postal_code = city_data["postal_code"]
        user.country = city_data["country"]
        user.address = f"{random.choice(GERMAN_STREETS)} {random.randint(1, 150)}"
        user.address_line_2 = random.choice(["", "", "", "Hinterhaus", "2. OG", "EG links"])

        # Update name (optional - keep existing or update)
        # user.firstName = random.choice(GERMAN_FIRST_NAMES)
        # user.lastName = random.choice(GERMAN_LAST_NAMES)

        # Update profession and bio
        user.profession = random.choice(PROFESSIONS)
        user.bio = random.choice(BIOS)

        # Update phone
        user.phone = f"+49 {random.randint(151, 179)} {random.randint(1000000, 9999999)}"

        # Update privacy settings (varied distribution)
        user.address_visibility = random.choice(VISIBILITY_OPTIONS)
        user.phone_visibility = random.choice(VISIBILITY_OPTIONS)
        user.email_visibility = random.choice(["all", "collaborators", "collaborators"])  # More likely to share email

        # Update active radius (0 = off, or 5-50km)
        user.active_radius = random.choice([0, 0, 5, 10, 15, 20, 25, 30, 40, 50])

        # Add random skills (2-6 skills per user)
        existing_skill_ids = [us.skill_id for us in user.user_skills]
        num_skills_to_add = random.randint(2, 6)
        available_skills = [sid for sid in skill_ids if sid not in existing_skill_ids]

        if available_skills:
            skills_to_add = random.sample(available_skills, min(num_skills_to_add, len(available_skills)))
            for skill_id in skills_to_add:
                user_skill = UserSkill(
                    user_id=user.id,
                    skill_id=skill_id,
                    experience_level=random.choice(["Beginner", "Intermediate", "Advanced", "Professional"])
                )
                db.session.add(user_skill)

        print(f"  Updated user: {user.firstName} {user.lastName} ({user.city})")

    # Update all Owners
    owners = EquipmentOwner.query.all()
    print(f"Updating {len(owners)} owners...")

    for i, owner in enumerate(owners):
        city_data = GERMAN_CITIES[(i + 5) % len(GERMAN_CITIES)]  # Offset to vary locations

        # Update location
        owner.city = city_data["city"]
        owner.state = city_data["state"]
        owner.postal_code = city_data["postal_code"]
        owner.country = city_data["country"]
        owner.address = f"{random.choice(GERMAN_STREETS)} {random.randint(1, 150)}"
        owner.address_line_2 = random.choice(["", "", "", "Hinterhaus", "Studio", "Werkstatt"])

        # Update profession and bio
        owner.profession = random.choice(PROFESSIONS)
        owner.bio = random.choice(BIOS)

        # Update phone
        owner.phone = f"+49 {random.randint(151, 179)} {random.randint(1000000, 9999999)}"

        # Update privacy settings
        owner.address_visibility = random.choice(VISIBILITY_OPTIONS)
        owner.phone_visibility = random.choice(VISIBILITY_OPTIONS)
        owner.email_visibility = random.choice(["all", "collaborators", "collaborators"])

        # Update active radius
        owner.active_radius = random.choice([0, 10, 15, 20, 25, 30, 40, 50, 60, 80])

        # Location public: Die meisten Owner zeigen ihren genauen Standort
        owner.location_public = random.choice([True, True, True, False])

        # Add random skills (3-8 skills per owner - more skills since they're providers)
        existing_skill_ids = [os.skill_id for os in owner.owner_skills]
        num_skills_to_add = random.randint(3, 8)
        available_skills = [sid for sid in skill_ids if sid not in existing_skill_ids]

        if available_skills:
            skills_to_add = random.sample(available_skills, min(num_skills_to_add, len(available_skills)))
            for skill_id in skills_to_add:
                owner_skill = UserSkill(
                    owner_id=owner.id,
                    skill_id=skill_id,
                    experience_level=random.choice(["Intermediate", "Advanced", "Professional"])
                )
                db.session.add(owner_skill)

        print(f"  Updated owner: {owner.firstName} {owner.lastName} ({owner.city})")

    # Commit all changes
    db.session.commit()
    print("All profiles updated successfully!")


def add_test_accounts():
    """Add/update the standard test accounts with German data"""
    print("Setting up test accounts...")

    # Test Owner: max@test.example
    owner = EquipmentOwner.query.filter_by(email_hash=hmac_email("max@test.example")).first()
    if not owner:
        owner = EquipmentOwner(
            firstName="Max",
            lastName="Mustermann",
            email="max@test.example",
            phone="+49 170 1234567",
            profession="Filmemacher & Kameramann",
            city="Berlin",
            state="Berlin",
            postal_code="10115",
            country="Deutschland",
            address="Friedrichstraße 123",
        )
        db.session.add(owner)
        owner.password_hash = "nur-lokal-123"
        db.session.flush()
        print("  Created test owner: max@test.example / nur-lokal-123")
    else:
        owner.password_hash = "nur-lokal-123"
        print("  Updated test owner: max@test.example")
    owner.bio = "Professioneller Filmemacher mit 10 Jahren Erfahrung. Spezialisiert auf Dokumentarfilme und Imagefilme. Equipment-Sharing ist meine Leidenschaft!"
    owner.address_visibility = "collaborators"
    owner.phone_visibility = "collaborators"
    owner.email_visibility = "all"
    owner.active_radius = 30
    owner.location_public = True

    # Test User: anna@test.example
    user = User.query.filter_by(email_hash=hmac_email("anna@test.example")).first()
    if not user:
        user = User(
            firstName="Anna",
            lastName="Beispiel",
            email="anna@test.example",
            phone="+49 171 7654321",
            profession="Regieassistentin",
            city="München",
            state="Bayern",
            postal_code="80331",
            country="Deutschland",
            address="Maximilianstraße 45",
        )
        db.session.add(user)
        user.password_hash = "nur-lokal-123"
        db.session.flush()
        print("  Created test user: anna@test.example / nur-lokal-123")
    else:
        user.password_hash = "nur-lokal-123"
        print("  Updated test user: anna@test.example")
    user.bio = "Ambitionierte Filmstudentin auf der Suche nach spannenden Projekten. Immer bereit, Neues zu lernen!"
    user.address_visibility = "collaborators"
    user.phone_visibility = "none"
    user.email_visibility = "collaborators"
    user.active_radius = 20

    db.session.commit()


if __name__ == "__main__":
    with app.app_context():
        seed_complete_profiles()
        add_test_accounts()
        print("\nDone! All profiles now have complete German data.")
