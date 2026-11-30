"""
Seed script: Testprojekte quer durch alle 4 Sichtbarkeits-Stufen
(private/collaborators/members/public), inkl. eines bewussten Konfliktfalls
(oeffentliches Projekt + real verknuepftes, aber automatisch redigiertes Equipment).
Loescht KEINE bestehenden Projekte -- legt nur neue an.
Run with: python seed_test_projects.py
"""

from datetime import date, timedelta
from app import app
from models import (
    db, Project, ProjectMember, ProjectCrew, ProjectEquipment, ProjectDate, ProjectLocation,
)


def add_project(*, title, description, privacy, status, genre, creator_role,
                 owner_id=None, user_id=None, tags=None, result_description=None):
    project = Project(
        title=title,
        description=description,
        privacy=privacy,
        status=status,
        genre=genre,
        creator_role=creator_role,
        tags=tags,
        owner_id=owner_id,
        user_id=user_id,
        result_description=result_description,
    )
    db.session.add(project)
    db.session.flush()
    db.session.add(ProjectMember(
        project_id=project.id, user_id=user_id, owner_id=owner_id,
        role_display=creator_role, permission_level='admin', is_contact_person=True,
    ))
    return project


def seed_test_projects():
    with app.app_context():
        created = []

        # 1) OEFFENTLICH -- das Aushaengeschild. Zeigt den Konfliktfall: das Projekt ist
        # public, ein verknuepftes Equipment (echte Sony A7S III von Owner 3) UND die
        # beteiligten Personen (Regie, Ton) werden fuer Gaeste/Nicht-Mitglieder trotzdem
        # automatisch redigiert -- die "restriktivste Einstellung gewinnt"-Regel greift
        # hier nicht ueber eine Nutzer-Einstellung, sondern ueber die feste Public-Untergrenze.
        p1 = add_project(
            title="Der letzte Sommer",
            description="Ein Kurzfilm über drei Freund:innen, die nach dem Abitur ein letztes Mal gemeinsam ans Meer fahren. Gedreht an der Ostseeküste und in einem alten Fabrikgelände im Ruhrgebiet.",
            privacy='public',
            status='completed',
            genre='Kurzfilm',
            creator_role='Regie',
            user_id=9,  # Max Mustermann
            tags='Coming-of-Age,Drama,Ostsee',
            result_description="Fertiggestellt und auf zwei Kurzfilmfestivals eingereicht. Feedback war durchweg positiv -- besonders die Bildsprache an der Küste kam gut an.",
        )
        db.session.add(ProjectMember(
            project_id=p1.id, owner_id=3, role_display='Kamera',
            permission_level='collaborator', is_contact_person=False,
        ))
        db.session.add(ProjectCrew(
            project_id=p1.id, user_id=10, role_name='Ton', status='confirmed',
        ))
        db.session.add(ProjectEquipment(
            project_id=p1.id, equipment_id=6, category='Kamera', status='secured',
            description='Hauptkamera für die Ostsee-Szenen',
        ))
        db.session.add(ProjectDate(project_id=p1.id, date=date.today() - timedelta(days=120), label='Drehtag 1 -- Ostseeküste'))
        db.session.add(ProjectDate(project_id=p1.id, date=date.today() - timedelta(days=118), label='Drehtag 2 -- Fabrikgelände'))
        db.session.add(ProjectLocation(project_id=p1.id, name='Sandstrand & Dünen Ostseeküste', city='Stralsund', state='Mecklenburg-Vorpommern'))
        db.session.add(ProjectLocation(project_id=p1.id, name='Altes Fabrikgelände Ruhr', city='Duisburg', state='Nordrhein-Westfalen'))
        created.append(p1)

        # 2) MEMBERS -- fuer eingeloggte CrewKit-Nutzer sichtbar, aber NICHT fuer Gaeste
        # (erscheint fuer sie gar nicht erst in der Liste, nicht nur redigiert).
        p2 = add_project(
            title="Werbespot Getränkemarke",
            description="60-Sekunden-Werbespot für ein regionales Getränke-Startup. Suche noch Beleuchter:in und ein zweites Kamera-Team für den zweiten Drehtag.",
            privacy='members',
            status='planning',
            genre='Werbung',
            creator_role='Produktion',
            owner_id=1,  # Mark Davis
            tags='Werbung,Studio',
        )
        db.session.add(ProjectCrew(project_id=p2.id, role_name='Beleuchter:in', status='needed'))
        db.session.add(ProjectEquipment(project_id=p2.id, category='Licht', status='needed', description='2x LED-Panel-Set für Studio-Setup'))
        created.append(p2)

        # 3) COLLABORATORS -- nur fuer die eingetragenen Projekt-Mitglieder sichtbar.
        p3 = add_project(
            title="Portfolio-Dokumentarfilm (intern)",
            description="Noch unfertiger Rohschnitt für ein Bewerbungsportfolio -- bewusst nicht öffentlich, bis der Schnitt steht.",
            privacy='collaborators',
            status='active',
            genre='Dokumentarfilm',
            creator_role='Regie & Schnitt',
            user_id=8,  # Test User
            tags='Portfolio,Dokumentation',
        )
        db.session.add(ProjectMember(
            project_id=p3.id, user_id=11, role_display='Kamera',
            permission_level='collaborator', is_contact_person=False,
        ))
        created.append(p3)

        # 4) PRIVATE -- nur fuer die Ersteller:in selbst sichtbar (frueher Entwurf).
        p4 = add_project(
            title="Ideensammlung -- Musikvideo (Entwurf)",
            description="Rohe Ideensammlung, noch nicht mit irgendjemandem geteilt.",
            privacy='private',
            status='planning',
            genre='Musikvideo',
            creator_role='Regie',
            user_id=13,  # Test Mieter
        )
        created.append(p4)

        # 5) OEFFENTLICH mit gemischtem Equipment-Bedarf -- ein Teil noch offen (rein
        # generisch, kein Konflikt moeglich), ein Teil bereits mit echtem, aber fuer
        # Gaeste redigiertem Equipment gedeckt. Zusaetzliche Crew zur Demo der
        # Mehrfach-Redaktion.
        p5 = add_project(
            title="Nachwuchsfilm -- Festival-Beitrag",
            description="Ein Genre-Kurzfilm für den Nachwuchswettbewerb. Wir suchen noch ein Tonteam, die Kamera ist bereits organisiert.",
            privacy='public',
            status='active',
            genre='Kurzfilm',
            creator_role='Produktion',
            owner_id=13,  # Test Verleiher
            tags='Festival,Nachwuchs',
        )
        db.session.add(ProjectCrew(project_id=p5.id, user_id=2, role_name='Kamera', status='confirmed'))
        db.session.add(ProjectCrew(project_id=p5.id, owner_id=5, role_name='Licht', status='confirmed'))
        db.session.add(ProjectCrew(project_id=p5.id, role_name='Ton', status='needed'))
        db.session.add(ProjectEquipment(project_id=p5.id, equipment_id=19, category='Kamera', status='secured', description='Hauptkamera'))
        db.session.add(ProjectEquipment(project_id=p5.id, category='Audio', status='needed', description='Funkmikrofon-Set wird noch gesucht'))
        created.append(p5)

        db.session.commit()
        for p in created:
            print(f"  ✓ [{p.privacy:13s}] {p.title} (id={p.id})")
        print(f"\n{len(created)} Testprojekte erfolgreich erstellt.")


if __name__ == '__main__':
    seed_test_projects()
