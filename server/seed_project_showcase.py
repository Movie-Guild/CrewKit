"""Seed: Projekte visuell aufwerten + Testaccounts in verschiedene Rollen setzen.

ADDITIV -- löscht nichts. Beliebig oft ausführbar (idempotent).

Zweck:
1. Projekte bekommen Aufmacher (tagline) und Akzentfarbe -> "Schaufenster"-Wirkung.
   BEWUSST KEIN cover_image aus dem Netz: die Oberfläche erzeugt aus accent_color +
   Genre einen Verlauf, wenn kein Bild da ist (Philosophie: keine externen Bilder).
   Echte Titelbilder lädt der Ersteller später selbst über Firebase hoch.
2. Aufgabenlisten -> "Werkstatt"-Seite wird sichtbar/testbar.
3. Die drei Testaccounts landen in UNTERSCHIEDLICHEN Rollen, damit sich alle
   Berechtigungsstufen durchklicken lassen:
      admin@admin.example       -> Projekt-Admin in einem, Kollaborateur in einem anderen
      testmieter@admin.example  -> Ersteller/Admin in einem, Editor in einem anderen
      testverleiher@admin.example -> Admin in einem, Kollaborateur in einem anderen

Aufruf:
    cd EquipMe/server && ./venv/bin/python seed_project_showcase.py
"""
from datetime import date, timedelta

from app import app, db
from models import User, EquipmentOwner, Project, ProjectMember, ProjectTask
from encryption import hmac_email

# --- Aufmacher + Akzentfarbe pro Projekt (nach Titel gematcht, damit IDs egal sind) ---
SHOWCASE = {
    "Test Projekt": {
        "tagline": "Ein Testprojekt zum Ausprobieren aller Funktionen.",
        "accent_color": "cyan",
    },
    "Der letzte Sommer": {
        "tagline": "Ein Sommer, der nie enden sollte — und doch endete.",
        "accent_color": "amber",
    },
    "Werbespot Getränkemarke": {
        "tagline": "30 Sekunden, die Durst machen sollen.",
        "accent_color": "magenta",
    },
    "Portfolio-Dokumentarfilm (intern)": {
        "tagline": "Drei Handwerker, drei Generationen, eine Werkstatt.",
        "accent_color": "amber",
    },
    "Ideensammlung -- Musikvideo (Entwurf)": {
        "tagline": "Noch roh, noch geheim — aber da ist was.",
        "accent_color": "magenta",
    },
    "Nachwuchsfilm -- Festival-Beitrag": {
        "tagline": "Unser Beitrag für die Kurzfilmtage. Wir suchen noch Verstärkung!",
        "accent_color": "cyan",
    },
}

# --- Aufgaben pro Projekt: Mischung aus erledigt/offen, damit Fortschritt sichtbar wird ---
TASKS = {
    "Der letzte Sommer": [
        ("Drehbuch finalisieren", True, -40),
        ("Drehorte scouten", True, -30),
        ("Kamera-Equipment organisieren", True, -25),
        ("Dreh Tag 1-3", True, -20),
        ("Rohschnitt", True, -10),
        ("Farbkorrektur", True, -5),
        ("Bei Festivals einreichen", False, 14),
    ],
    "Werbespot Getränkemarke": [
        ("Storyboard mit Kunde abstimmen", True, -3),
        ("Casting Sprecher:in", False, 5),
        ("Studio buchen", False, 7),
        ("Requisiten besorgen", False, 9),
        ("Drehtag", False, 12),
    ],
    "Portfolio-Dokumentarfilm (intern)": [
        ("Protagonisten anfragen", True, -14),
        ("Interviewfragen vorbereiten", True, -7),
        ("Ton-Equipment leihen", False, 3),
        ("Interview Werkstatt drehen", False, 6),
        ("Schnittfassung 1", False, 20),
    ],
    "Nachwuchsfilm -- Festival-Beitrag": [
        ("Team zusammenstellen", True, -10),
        ("Förderantrag abschicken", True, -5),
        ("Drehplan erstellen", False, 4),
        ("Licht-Setup testen", False, 8),
        ("Drehwoche", False, 15),
        ("Einreichung Festival", False, 45),
    ],
    "Ideensammlung -- Musikvideo (Entwurf)": [
        ("Moodboard sammeln", False, None),
        ("Band kontaktieren", False, None),
    ],
}

# --- Testaccounts in verschiedene Rollen (Projekt-Titel -> Rolle, Berechtigung) ---
# Format: email -> [(projekt_titel, rollenbezeichnung, permission_level), ...]
TEST_ROLES = {
    "admin@admin.example": [
        ("Werbespot Getränkemarke", "Regie", "admin"),
        ("Der letzte Sommer", "Schnitt", "editor"),
        ("Nachwuchsfilm -- Festival-Beitrag", "Beratung", "collaborator"),
    ],
    "testmieter@admin.example": [
        # ist bereits Admin in "Ideensammlung" (eigenes Projekt)
        ("Nachwuchsfilm -- Festival-Beitrag", "Kamera", "editor"),
        ("Werbespot Getränkemarke", "Aufnahmeleitung", "collaborator"),
        ("Portfolio-Dokumentarfilm (intern)", "Ton", "collaborator"),
    ],
    "testverleiher@admin.example": [
        # ist bereits Admin in "Nachwuchsfilm"
        ("Der letzte Sommer", "Equipment", "collaborator"),
        ("Werbespot Getränkemarke", "Licht", "editor"),
    ],
}


def run():
    with app.app_context():
        projects = {p.title: p for p in Project.query.all()}

        # 1. Schaufenster-Felder setzen
        visuals = 0
        for title, cfg in SHOWCASE.items():
            p = projects.get(title)
            if not p:
                continue
            if not p.tagline:
                p.tagline = cfg["tagline"]
                visuals += 1
            if not p.accent_color or p.accent_color == "cyan":
                p.accent_color = cfg["accent_color"]
        db.session.commit()
        print(f"  Aufmacher/Farben gesetzt: {visuals} Projekt(e)")

        # 2. Aufgaben anlegen (nur wenn das Projekt noch keine hat)
        task_count = 0
        today = date.today()
        for title, items in TASKS.items():
            p = projects.get(title)
            if not p:
                continue
            if ProjectTask.query.filter_by(project_id=p.id).first():
                continue  # schon geseedet
            for task_title, is_done, day_offset in items:
                db.session.add(ProjectTask(
                    project_id=p.id,
                    title=task_title,
                    is_done=is_done,
                    due_date=(today + timedelta(days=day_offset)) if day_offset is not None else None,
                ))
                task_count += 1
        db.session.commit()
        print(f"  Aufgaben angelegt: {task_count}")

        # 3. Testaccounts in verschiedene Rollen setzen
        role_count = 0
        for email, assignments in TEST_ROLES.items():
            user = User.query.filter_by(email_hash=hmac_email(email)).first()
            owner = EquipmentOwner.query.filter_by(email_hash=hmac_email(email)).first()
            if not user and not owner:
                print(f"  ! Testaccount nicht gefunden: {email}")
                continue

            for title, role_display, permission in assignments:
                p = projects.get(title)
                if not p:
                    continue
                existing = ProjectMember.query.filter_by(
                    project_id=p.id,
                    user_id=user.id if user else None,
                    owner_id=owner.id if owner else None,
                ).first()
                if existing:
                    # Rolle aktualisieren, damit ein erneuter Lauf die Absicht durchsetzt
                    existing.role_display = role_display
                    existing.permission_level = permission
                    continue
                db.session.add(ProjectMember(
                    project_id=p.id,
                    user_id=user.id if user else None,
                    owner_id=owner.id if owner else None,
                    role_display=role_display,
                    permission_level=permission,
                ))
                role_count += 1
        db.session.commit()
        print(f"  Rollen-Mitgliedschaften angelegt: {role_count}")

        # 4. Übersicht ausgeben
        print("\n  --- Zugriffsmatrix der Testaccounts ---")
        for email in TEST_ROLES:
            user = User.query.filter_by(email_hash=hmac_email(email)).first()
            owner = EquipmentOwner.query.filter_by(email_hash=hmac_email(email)).first()
            memberships = ProjectMember.query.filter_by(
                user_id=user.id if user else None,
                owner_id=owner.id if owner else None,
            ).all() if (user or owner) else []
            print(f"\n  {email}")
            for m in memberships:
                proj = Project.query.get(m.project_id)
                if proj:
                    print(f"    - {proj.title[:42]:44s} {m.permission_level:12s} ({m.role_display}, Sichtbarkeit: {proj.privacy})")


if __name__ == "__main__":
    print("Seed: Projekt-Schaufenster + Testrollen")
    run()
    print("\nFertig.")
