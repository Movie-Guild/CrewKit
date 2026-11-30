"""Projekte: anlegen/ansehen, Termine, Drehorte, Equipment- und Crew-Bedarf, Mitglieder, Bilder, Links, Aufgaben, Reaktionen, Kommentare, Bewerbungen, Anfragen an Anbieter/Crew, Verlaengerung, erneut anfragen. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
from config import account_key, api, app, db, limiter
from core.identity import _actor_ids, can_manage_equipment, get_current_user_identity, get_optional_viewer
from core.notifications import create_notification
from core.textfold import contains
from core.collaborators import person_keys
from core.project_fields import (
    PUBLIC_LINK_TYPES,
    _date as project_date,
    clean_member,
    clean_crew_need,
    clean_date,
    clean_equipment_need,
    clean_link,
    clean_image,
    clean_location,
    clean_project,
)
from core.project_access import (
    _can_view_project,
    member_is_active,
    can_edit_project,
    get_project_permission,
    is_creator_member,
    is_project_admin,
    current_viewer_is_team,
    is_image_public,
    is_link_public,
    is_published,
    is_project_creator,
    project_access,
    project_visible_to_current_viewer,
    row_belongs_to,
    serialize_project_for_viewer,
    viewer_keys,
)
from core.rental_flow import new_collection, open_thread, renter_user_id_for, request_project_need, unblock_own_need
from core.restrictions import require_active_permission
from routes.project_chat import remove_person_from_channels, unread_for_project
from datetime import datetime
from flask import make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource
from models import (
    Equipment,
    EquipmentOwner,
    Project,
    ProjectApplication,
    ProjectComment,
    ProjectCrew,
    ProjectDate,
    ProjectEquipment,
    ProjectImage,
    ProjectLink,
    ProjectLocation,
    ProjectMember,
    ProjectReaction,
    ProjectTask,
    User,
)
from core.loading import preload_projects
from core.timefmt import utc_iso
from sqlalchemy.orm import selectinload
from core.inputs import clean_text, record_id
# --- Ende Importe ---


class Projects(Resource):
    def get(self):
        """GET alle Projekte (mit Privacy- und Such-Filtern).
        Sichtbarkeit wird pro Betrachter aufgeloest -- kein Login noetig fuer 'public'/
        'members'-Projekte (Gaeste sehen redigierte Version), 'collaborators'/'private'
        werden fuer alle anderen aus der Liste gefiltert."""
        viewer_id, viewer_role = get_optional_viewer()

        q = Project.query.filter(Project.status != 'deleted')

        status = request.args.get('status')
        if status and status != 'all':
            q = q.filter_by(status=status)

        genre = request.args.get('genre')
        if genre:
            q = q.filter_by(genre=genre)

        search = request.args.get('search', '').strip()
        if search:
            q = q.filter(
                db.or_(
                    contains(Project.title, search),
                    contains(Project.description, search),
                    contains(Project.tags, search),
                    contains(Project.genre, search),
                )
            )

        open_only = request.args.get('open_only')
        if open_only == '1':
            # Projekte mit mindestens einem Equipment-Bedarf im Status 'needed'
            q = q.filter(Project.equipment_needs.any(ProjectEquipment.status == 'needed'))

        # Seiten (2026-10-29, GESAMTPRUEFUNG F84): vorher wurde JEDES Projekt fuer jede Anfrage komplett aufbereitet.
        # Jetzt erst die guenstige Sichtbarkeits-Pruefung fuer alle, dann nur die angefragte Seite aufbereiten.
        # Versteckte Projekte tauchen in der oeffentlichen Liste nur fuers eigene Team auf
        # (Eingeladene erreichen sie ueber Benachrichtigung bzw. "Meine Projekte").
        listed = []
        # Mitglieder aller Kandidaten in einer Abfrage (die Sichtbarkeits-Pruefung liest sie je Projekt; F141, 30.10.2026)
        for p in q.options(selectinload(Project.members)).order_by(Project.created_at.desc()).all():
            access = project_access(p, viewer_id, viewer_role)
            if access == 'team' or (access == 'public' and is_published(p)):
                listed.append(p)
        per_page = max(1, min(request.args.get('per_page', 24, type=int), 60))
        page = max(1, request.args.get('page', 1, type=int))
        chunk = listed[(page - 1) * per_page:page * per_page]
        link_cache = preload_projects(db.session, chunk)
        items = [d for d in (serialize_project_for_viewer(p, viewer_id, viewer_role, link_cache=link_cache) for p in chunk) if d is not None]
        return make_response({'items': items, 'total': len(listed), 'page': page, 'per_page': per_page}, 200)

    # Grenze + Aktivitaetssperre (2026-10-27, B8): vorher unbegrenzt und trotz Sperre -- jedes neue Projekt loest Glocken
    # fuer gespeicherte Suchen anderer aus (core/saved_searches.on_new_project).
    method_decorators = {'post': [limiter.limit("20 per day", key_func=account_key)]}

    @jwt_required()
    @require_active_permission()
    def post(self):
        """POST neues Projekt erstellen"""
        data = request.get_json(silent=True) or {}
        identity = get_current_user_identity()
        is_valid_creator = (
            (identity.get('role') == 'user' and identity.get('id') == data.get('user_id') and not data.get('owner_id')) or
            (identity.get('role') == 'owner' and identity.get('id') == data.get('owner_id') and not data.get('user_id'))
        )
        # Auch Admins nur im eigenen Namen (2026-10-20); ein Admin-Konto ist ein Nutzerkonto
        if identity.get('role') == 'admin':
            is_valid_creator = identity.get('id') == data.get('user_id') and not data.get('owner_id')
        if not is_valid_creator:
            return make_response({"error": "Du kannst nur dich selbst als Ersteller:in eintragen"}, 403)
        fields, error = clean_project(data, creating=True)
        if error:
            return make_response({"error": error}, 400)
        # Leere Werte ('' / 0 / false) als "nicht gesetzt": vorher stand '' in der Spalte der Anbieter-Nummer (Feld-Sonde 6.11.2026)
        creator_user_id, creator_owner_id = data.get('user_id') or None, data.get('owner_id') or None
        # Doppelklick auf "Projekt anlegen" (2026-11-04): gleicher Titel, gleiche Person in den letzten 5 s -> nicht noch einmal anlegen
        from datetime import timedelta as _td
        just_now = Project.query.filter(Project.title == fields.get('title'), Project.user_id == creator_user_id, Project.owner_id == creator_owner_id,
                                        Project.created_at >= datetime.utcnow() - _td(seconds=5)).first()
        if just_now:
            return make_response({"error": "Dieses Projekt hast du gerade erst angelegt.", "project_id": just_now.id}, 409)
        try:
            new_project = Project(
                owner_id=creator_owner_id,
                user_id=creator_user_id,
                **{'description': '', 'privacy': 'public', 'status': 'planning', **fields},
            )
            db.session.add(new_project)
            db.session.flush()

            # Ersteller automatisch als Admin-Mitglied eintragen
            if creator_user_id or creator_owner_id:
                creator_member = ProjectMember(
                    project_id=new_project.id,
                    user_id=creator_user_id,
                    owner_id=creator_owner_id,
                    role_display=data.get('creator_role'),
                    permission_level='admin',
                    is_contact_person=True,
                )
                db.session.add(creator_member)

            db.session.commit()
            # Gespeicherte Projekt-Suchen anderer Mitglieder (core/saved_searches.py, 2026-10-06)
            try:
                from core.saved_searches import on_new_project
                on_new_project(new_project, person_keys(identity.get('role'), identity.get('id')))
            except Exception as exc:  # noqa: BLE001
                db.session.rollback()
                print(f'Gespeicherte Suchen (Projekt): {exc}')
            return make_response(new_project.to_dict(), 201)
        except Exception:  # noqa: BLE001
            db.session.rollback()
            app.logger.exception('Projekt anlegen')
            return make_response({"error": "Projekt konnte nicht angelegt werden. Bitte prüfe die Angaben."}, 422)

api.add_resource(Projects, "/projects")


class ProjectGallery(Resource):
    """Galerie "Mit CrewKit gedreht" (2026-10-20, Vorbild Letterboxd/Vimeo-Showcase): abgeschlossene, veroeffentlichte Projekte
    mit Link zum fertigen Film. Sichtbarkeit wie die Projektliste (serialize_project_for_viewer: Gaeste sehen keine Namen).
    Nur Link, kein eingebettetes Video -- eingebettete Player laden Tracker der Video-Plattform."""
    decorators = [limiter.limit("60 per minute")]

    def get(self):
        from urllib.parse import urlparse
        from core.project_fields import valid_link_url
        viewer_id, viewer_role = get_optional_viewer()
        rows = (Project.query.filter(Project.status == 'completed', Project.result_video_url.isnot(None), Project.result_video_url != '')
                .order_by(Project.updated_at.desc()).limit(120).all())
        link_cache = preload_projects(db.session, rows)
        out = []
        for p in rows:
            d = serialize_project_for_viewer(p, viewer_id, viewer_role, link_cache=link_cache)
            if not d or not d.get('is_published') or not valid_link_url(p.result_video_url or ''):
                continue
            credits = []
            for m in d.get('members') or []:
                if (m.get('status') or 'active') != 'active':
                    continue
                person = m.get('user') or m.get('owner') or {}
                name = f"{person.get('firstName') or ''} {person.get('lastName') or ''}".strip()
                credits.append({'role': m.get('role_display') or '', 'name': name or None})
            out.append({'id': p.id, 'title': p.title, 'tagline': p.tagline or '', 'genre': p.genre or '',
                        'cover_image': d.get('cover_image'), 'accent_color': p.accent_color or 'cyan',
                        'result_description': (p.result_description or '')[:400],
                        'video_url': p.result_video_url, 'video_host': (urlparse(p.result_video_url).hostname or '').removeprefix('www.'),
                        'year': p.updated_at.year if p.updated_at else None, 'credits': credits[:8], 'team_size': len(credits)})
            if len(out) >= 60:
                break
        return make_response(out, 200)


api.add_resource(ProjectGallery, "/projects/gallery")


class ProjectSearchVisibility(Resource):
    """Film freiwillig in Suchmaschinen (2026-10-28, core/seo_public.py): Seite /film/<id> ohne Personen-Namen.
    Nur Projekt-Admins. Einschalten nur mit Bestaetigung "alle Abgebildeten volljaehrig und einverstanden";
    Zeit und Person werden festgehalten. Ausschalten geht immer."""
    decorators = [limiter.limit("30 per hour", key_func=account_key)]

    @jwt_required()
    def get(self, id):
        from core.seo_public import film_path, film_problem
        project = Project.query.get(id)
        identity = get_current_user_identity()
        if not project or not is_project_admin(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        problem = film_problem(project)
        return make_response({'visible': bool(project.search_visible) and problem is None,
                              'switched_on': bool(project.search_visible), 'problem': problem,
                              'path': film_path(project)}, 200)

    @jwt_required()
    @require_active_permission()
    def post(self, id):
        from core.seo_public import film_path, film_problem
        project = Project.query.get(id)
        identity = get_current_user_identity()
        if not project or not is_project_admin(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        data = request.get_json() or {}
        if not data.get('visible'):
            project.search_visible = False
            db.session.commit()
            return make_response({'visible': False, 'switched_on': False, 'problem': film_problem(project),
                                  'path': film_path(project)}, 200)
        problem = film_problem(project)
        if problem:
            return make_response({"error": problem}, 400)
        if data.get('consent') is not True:
            return make_response({"error": "Bitte bestätigen: Alle Personen im Film sind volljährig und einverstanden."}, 400)
        project.search_visible = True
        project.search_consent_at = datetime.utcnow()
        project.search_consent_by = f"{identity.get('role')}:{identity.get('id')}"
        db.session.commit()
        return make_response({'visible': True, 'switched_on': True, 'problem': None, 'path': film_path(project)}, 200)


api.add_resource(ProjectSearchVisibility, "/projects/<int:id>/search")

class ProjectById(Resource):
    def get(self, id):
        project = Project.query.filter_by(id=id).first()
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        viewer_id, viewer_role = get_optional_viewer()
        data = serialize_project_for_viewer(project, viewer_id, viewer_role,
                                            preview_public=request.args.get('view') == 'public')
        if data is None:
            # Bewusst 404 statt 403: verrät einem unbefugten Betrachter nicht einmal,
            # dass unter dieser ID ueberhaupt ein (privates) Projekt existiert.
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        return make_response(data, 200)

    @jwt_required()
    def patch(self, id):
        project = Project.query.filter_by(id=id).first()
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        viewer_id, viewer_role = get_current_user_identity().get('id'), get_current_user_identity().get('role')
        if not can_edit_project(project, viewer_id, viewer_role):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)
        # Nur erlaubte Felder, geprueft (core/project_fields.py) -- vorher wurde jedes
        # Modell-Attribut uebernommen (Umbau Projekte, Schritt 1, 2026-10-04).
        data = request.get_json() or {}
        if data.get('cover_image') == project.cover_image:
            data.pop('cover_image', None)   # unveraendert (auch ein altes Bild) -- nicht neu pruefen
        fields, error = clean_project(data)
        if error:
            return make_response({"error": error}, 400)
        # Wer das Projekt sieht (Zielgruppe, veroeffentlicht/versteckt), entscheiden nur
        # Ersteller:in und Admins -- "Bearbeiten" heisst Inhalte pflegen, nicht veroeffentlichen.
        current = {'privacy': project.privacy, 'is_published': project.is_published is not False}
        changes_visibility = any(k in fields and fields[k] != current[k] for k in current)
        if changes_visibility and not is_project_admin(project, viewer_id, viewer_role):
            return make_response({"error": "Sichtbarkeit und Veröffentlichen dürfen nur Admins des Projekts ändern"}, 403)
        if project.moderation_hidden_at and fields.get('is_published'):
            return make_response({"error": f"Die Moderation hat das Projekt verborgen: {project.moderation_reason or ''} "
                                           "Bitte über das Kontaktformular klären."}, 409)
        was_completed = project.status == 'completed'
        for key, value in fields.items():
            setattr(project, key, value)
        # Projekt abgeschlossen -> das Team einladen, sich als Kollaborateure zu verbinden
        # (nur ein Vorschlag; die Verbindung braucht wie immer beide Zusagen).
        if project.status == 'completed' and not was_completed:
            for m in project.members:
                if member_is_active(m):
                    kind, pid = ('user', m.user_id) if m.user_id else ('owner', m.owner_id)
                    create_notification(pid, kind, '🎬 Projekt abgeschlossen',
                                        f'"{project.title}" ist fertig. Verbinde dich mit deinem Team als Kollaborateure!',
                                        action_url=f'/project/{project.id}#team', action_label='Zum Team')
        db.session.commit()
        return make_response(serialize_project_for_viewer(project, viewer_id, viewer_role), 200)

    @jwt_required()
    def delete(self, id):
        project = Project.query.filter_by(id=id).first()
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        viewer_id, viewer_role = identity.get('id'), identity.get('role')
        # Nur die Ersteller:in. CrewKit-Admins verbergen Projekte ueber die Moderation (mit Begruendung + Protokoll) --
        # vorher loeschten sie hier still und ohne Protokoll (F42).
        if project.status == 'deleted' or not is_project_creator(project, viewer_id, viewer_role):
            return make_response({"error": "Nur die Projekt-Ersteller:in kann dieses Projekt löschen"}, 403)
        from core.project_removal import open_rentals, remove_project
        n = open_rentals(project)
        if n:
            return make_response({"error": f"Noch {n} offene oder laufende Ausleihe(n) aus diesem Projekt. Bitte erst "
                                           "abschließen oder zurückziehen."}, 409)
        remove_project(project)
        db.session.commit()
        return make_response({"message": "Projekt gelöscht"}, 204)

api.add_resource(ProjectById, "/project/<int:id>")


class ProjectCopy(Resource):
    """Projekt als Vorlage kopieren (Umbau Projekte Schritt 4). Uebernimmt Texte, Titelbild,
    Drehorte, offene Rollen, Bedarf, Links und Aufgaben (wieder offen) -- aber KEINE Personen,
    Drehtage, Galerie, Kommentare oder Chats. Die Kopie startet VERSTECKT, damit man sie in
    Ruhe anpassen kann, bevor sie jemand sieht."""
    method_decorators = {'post': [limiter.limit("20 per day", key_func=account_key)]}   # wie Anlegen

    @jwt_required()
    @require_active_permission()
    def post(self, project_id):
        source = Project.query.get(project_id)
        if not source or source.status == 'deleted':
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(source, identity.get('id'), identity.get('role')):
            return make_response({"error": "Nur wer das Projekt bearbeiten darf, kann es kopieren"}, 403)
        user_id, owner_id = _actor_ids(identity)
        title = (f'Kopie von {source.title}')[:150]
        copy = Project(
            title=title, tagline=source.tagline, description=source.description, genre=source.genre,
            creator_role=source.creator_role, tags=source.tags, privacy=source.privacy or 'public',
            accent_color=source.accent_color, cover_image=source.cover_image, status='planning',
            is_published=False, copied_from_id=source.id, user_id=user_id, owner_id=owner_id,
        )
        db.session.add(copy)
        db.session.flush()
        db.session.add(ProjectMember(project_id=copy.id, user_id=user_id, owner_id=owner_id,
                                     role_display=source.creator_role, permission_level='admin',
                                     is_contact_person=True, status='active'))
        for loc in source.locations:
            db.session.add(ProjectLocation(project_id=copy.id, name=loc.name, address=loc.address,
                                           postal_code=loc.postal_code, city=loc.city, state=loc.state,
                                           notes=loc.notes))
        for c in source.crew_needs:
            db.session.add(ProjectCrew(project_id=copy.id, role_name=c.role_name, kind=c.kind or 'crew',
                                       department=c.department, description=c.description,
                                       for_dates='all', status='needed'))
        for e in source.equipment_needs:
            db.session.add(ProjectEquipment(project_id=copy.id, description=e.description or (e.equipment.name if e.equipment else None),
                                            category=e.category, location_hint=e.location_hint,
                                            for_dates='all', status='needed'))
        for link in source.links:
            db.session.add(ProjectLink(project_id=copy.id, url=link.url, label=link.label,
                                       link_type=link.link_type, is_public=is_link_public(link)))
        for t in source.tasks:
            db.session.add(ProjectTask(project_id=copy.id, title=t.title, notes=t.notes, is_done=False))
        db.session.commit()
        return make_response(serialize_project_for_viewer(copy, identity.get('id'), identity.get('role')), 201)

api.add_resource(ProjectCopy, "/project/<int:project_id>/copy")

class ProjectDatesResource(Resource):
    @jwt_required()
    def post(self, project_id):
        """Drehtag hinzufügen"""
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)
        fields, error = clean_date(request.get_json() or {}, creating=True)
        if error:
            return make_response({"error": error}, 400)
        from core.callsheet import location_belongs
        if not location_belongs(project_id, fields.get('location_id')):
            return make_response({"error": "Drehort gehört nicht zu diesem Projekt"}, 400)
        new_date = ProjectDate(project_id=project_id, **{'label': '', **fields})
        db.session.add(new_date)
        db.session.commit()
        return make_response(new_date.to_dict(), 201)

api.add_resource(ProjectDatesResource, "/project/<int:project_id>/dates")

class ProjectDateById(Resource):
    @jwt_required()
    def patch(self, project_id, date_id):
        """Drehtag nachtraeglich aendern (Datum, Bezeichnung, Uhrzeiten)."""
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)
        pd = ProjectDate.query.filter_by(id=date_id, project_id=project_id).first()
        if not pd:
            return make_response({"error": "Nicht gefunden"}, 404)
        fields, error = clean_date(request.get_json() or {})
        if error:
            return make_response({"error": error}, 400)
        from core.callsheet import location_belongs
        if not location_belongs(project_id, fields.get('location_id')):
            return make_response({"error": "Drehort gehört nicht zu diesem Projekt"}, 400)
        for key, value in fields.items():
            setattr(pd, key, value)
        db.session.commit()
        return make_response(pd.to_dict(), 200)

    @jwt_required()
    def delete(self, project_id, date_id):
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)

        pd = ProjectDate.query.filter_by(id=date_id, project_id=project_id).first()
        if pd:
            db.session.delete(pd)
            db.session.commit()
            return make_response({"message": "Drehtag gelöscht"}, 204)
        return make_response({"error": "Nicht gefunden"}, 404)

api.add_resource(ProjectDateById, "/project/<int:project_id>/date/<int:date_id>")


class ProjectCallSheet(Resource):
    """Dispo / Call Sheet eines Drehtags (core/callsheet.py, 2026-10-19). Nur das Team (wie genaue Termine/Orte)."""
    @jwt_required()
    def get(self, project_id, date_id):
        project = Project.query.get(project_id)
        pd = ProjectDate.query.filter_by(id=date_id, project_id=project_id).first()
        if not project or not pd or not current_viewer_is_team(project):
            return make_response({"error": "Nicht gefunden"}, 404)
        from core.callsheet import build_callsheet
        identity = get_current_user_identity()
        sheet = build_callsheet(project, pd)
        sheet['can_edit'] = can_edit_project(project, identity.get('id'), identity.get('role'))
        return make_response(sheet, 200)

api.add_resource(ProjectCallSheet, "/project/<int:project_id>/date/<int:date_id>/callsheet")


class ProjectExpenses(Resource):
    """Kosten teilen (core/project_costs.py, 2026-10-20). Nur Team. Jede:r traegt eigene Ausgaben/Zahlungen ein,
    wer bearbeiten darf, auch fuer andere."""
    method_decorators = {'post': [limiter.limit("60 per hour", key_func=account_key)]}

    def _project(self, project_id):
        project = Project.query.get(project_id)
        if not project or not current_viewer_is_team(project):
            return None
        return project

    @jwt_required()
    def get(self, project_id):
        from core.project_costs import overview
        project = self._project(project_id)
        if not project:
            return make_response({"error": "Nicht gefunden"}, 404)
        identity = get_current_user_identity()
        data = overview(project, identity)
        data['can_edit'] = can_edit_project(project, identity.get('id'), identity.get('role'))
        return make_response(data, 200)

    @jwt_required()
    def post(self, project_id):
        import json as _json
        from core.project_costs import MAX_CENTS, my_key, overview, team_people
        from models import ProjectExpense
        project = self._project(project_id)
        if not project:
            return make_response({"error": "Nicht gefunden"}, 404)
        identity = get_current_user_identity()
        me = my_key(project, identity)
        if not me:
            return make_response({"error": "Nur Mitglieder des Teams"}, 403)
        data = request.get_json() or {}
        kind = data.get('kind', 'expense')
        if kind not in ('expense', 'payment'):
            return make_response({"error": "kind: expense oder payment"}, 400)
        try:
            if isinstance(data.get('amount_cents'), bool):
                raise TypeError   # true zaehlte als 1 Cent (Feld-Sonde 22.11., Geschwister)
            amount = int(data.get('amount_cents'))
        except (TypeError, ValueError):
            return make_response({"error": "Betrag fehlt"}, 400)
        if not 1 <= amount <= MAX_CENTS:
            return make_response({"error": "Betrag zwischen 0,01 € und 10.000 €"}, 400)
        people = team_people(project)
        paid_by = data.get('paid_by') or me
        if not isinstance(paid_by, str):
            return make_response({"error": "Nur Personen aus dem Team"}, 400)
        among = data.get('split_among') or []
        if not isinstance(among, list) or not all(isinstance(k, str) for k in among) or len(set(among)) != len(among) or not among:
            return make_response({"error": "Bitte mindestens eine Person wählen"}, 400)
        if paid_by not in people or any(k not in people for k in among):
            return make_response({"error": "Nur Personen aus dem Team"}, 400)
        if paid_by != me and not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Du kannst nur eigene Ausgaben eintragen"}, 403)
        title = ' '.join(str(data.get('title') or '').split())
        if kind == 'payment':
            if len(among) != 1 or among[0] == paid_by:
                return make_response({"error": "Ausgleich: genau eine andere Person"}, 400)
            title = title or 'Ausgleich'
        if not 1 <= len(title) <= 120:
            return make_response({"error": "Wofür? (1–120 Zeichen)"}, 400)
        db.session.add(ProjectExpense(project_id=project.id, kind=kind, title=title, amount_cents=amount, paid_by=paid_by,
                                      split_among=_json.dumps(among), created_by=me))
        if kind == 'payment':
            to_kind, to_id = str(among[0]).split(':')   # oben geprueft: lauter Text und Schluessel aus `people`; str() haelt den Scan (tools/text_scan_check.py) ohne Ausnahmeliste
            create_notification(int(to_id), to_kind, '💶 Ausgleich eingetragen',
                                f'{people[paid_by]} hat dir {f"{amount / 100:.2f}".replace(".", ",")} € gezahlt („{project.title}“). '
                                'Stimmt etwas nicht? Schreib im Team-Chat.',
                                action_url=f'/project/{project.id}#kosten', action_label='Ansehen')
        db.session.commit()
        out = overview(project, identity)
        out['can_edit'] = can_edit_project(project, identity.get('id'), identity.get('role'))
        return make_response(out, 201)


class ProjectExpenseById(Resource):
    @jwt_required()
    def delete(self, project_id, expense_id):
        from core.project_costs import my_key
        from models import ProjectExpense
        project = Project.query.get(project_id)
        row = ProjectExpense.query.filter_by(id=expense_id, project_id=project_id).first()
        if not project or not row or not current_viewer_is_team(project):
            return make_response({"error": "Nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if row.created_by != my_key(project, identity) and not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Nur wer den Eintrag gemacht hat oder bearbeiten darf"}, 403)
        db.session.delete(row)
        db.session.commit()
        return make_response({}, 204)


api.add_resource(ProjectExpenses, "/project/<int:project_id>/expenses")
api.add_resource(ProjectExpenseById, "/project/<int:project_id>/expenses/<int:expense_id>")

class ProjectLocationsResource(Resource):
    @jwt_required()
    def post(self, project_id):
        """Drehort hinzufügen"""
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)
        fields, error = clean_location(request.get_json() or {}, creating=True)
        if error:
            return make_response({"error": error}, 400)
        new_loc = ProjectLocation(project_id=project_id, **fields)
        db.session.add(new_loc)
        db.session.commit()
        return make_response(new_loc.to_dict(), 201)

api.add_resource(ProjectLocationsResource, "/project/<int:project_id>/locations")

class ProjectLocationById(Resource):
    @jwt_required()
    def patch(self, project_id, location_id):
        """Drehort nachtraeglich aendern."""
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)
        loc = ProjectLocation.query.filter_by(id=location_id, project_id=project_id).first()
        if not loc:
            return make_response({"error": "Nicht gefunden"}, 404)
        fields, error = clean_location(request.get_json() or {})
        if error:
            return make_response({"error": error}, 400)
        for key, value in fields.items():
            setattr(loc, key, value)
        db.session.commit()
        return make_response(loc.to_dict(), 200)

    @jwt_required()
    def delete(self, project_id, location_id):
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)

        loc = ProjectLocation.query.filter_by(id=location_id, project_id=project_id).first()
        if loc:
            # Drehtage zeigten sonst weiter auf die Nummer (SQLite vergibt sie neu -- dann auf einen fremden Ort)
            ProjectDate.query.filter_by(project_id=project_id, location_id=loc.id).update({'location_id': None})
            db.session.delete(loc)
            db.session.commit()
            return make_response({"message": "Drehort gelöscht"}, 204)
        return make_response({"error": "Nicht gefunden"}, 404)

api.add_resource(ProjectLocationById, "/project/<int:project_id>/location/<int:location_id>")

def _need_equipment(eq_id, identity):
    """Anzeige fuer einen Projekt-Bedarf: nur, was die Person auch sehen darf (routes/equipment.listing_visible).
    -> (Equipment|None, Fehlertext|None)"""
    if eq_id in (None, ''):
        return None, None
    from routes.equipment import listing_visible
    equipment = db.session.get(Equipment, record_id(eq_id)) if record_id(eq_id) else None
    if not listing_visible(equipment, identity):
        return None, 'Anzeige nicht gefunden'
    return equipment, None


class ProjectEquipmentResource(Resource):
    @jwt_required()
    def post(self, project_id):
        """Equipment-Bedarf hinzufügen"""
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)
        # Gepruefte Felder wie beim Bearbeiten (2026-10-27, B8): vorher alles ungeprueft -- Status direkt "angefragt"/
        # "gesichert", beliebige Laenge, jede Anzeigen-Nummer (auch interne Institutions-Anzeigen, F57-Muster).
        data = request.get_json(silent=True) or {}
        fields, error = clean_equipment_need(data)
        if error:
            return make_response({"error": error}, 400)
        equipment, error = _need_equipment(data.get('equipment_id'), identity)
        if error:
            return make_response({"error": error}, 400)
        # "Gesichert" nur fuer eigenes Equipment (Anzeige: "Zu Projekt"), "angefragt" entsteht nur ueber eine Anfrage
        status = 'secured' if fields.get('status') == 'secured' and equipment and can_manage_equipment(identity, equipment) else 'needed'
        new_pe = ProjectEquipment(
            project_id=project_id,
            equipment_id=equipment.id if equipment else None,
            description=fields.get('description'),
            category=fields.get('category'),
            location_hint=fields.get('location_hint'),
            status=status,
            for_dates=fields.get('for_dates') or 'all',
        )
        db.session.add(new_pe)
        db.session.commit()
        return make_response(new_pe.to_dict(), 201)

api.add_resource(ProjectEquipmentResource, "/project/<int:project_id>/equipment")

class ProjectEquipmentById(Resource):
    @jwt_required()
    def patch(self, project_id, pe_id):
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)

        pe = ProjectEquipment.query.filter_by(id=pe_id, project_id=project_id).first()
        if not pe:
            return make_response({"error": "Nicht gefunden"}, 404)
        # Erlaubt-Liste: vorher liess sich u. a. project_id aendern (Eintrag in ein
        # fremdes Projekt verschieben).
        data = request.get_json() or {}
        fields, error = clean_equipment_need(data)
        if error:
            return make_response({"error": error}, 400)
        if 'equipment_id' in data:
            equipment, error = _need_equipment(data['equipment_id'], identity)
            if error:
                return make_response({"error": error}, 400)
            fields['equipment_id'] = equipment.id if equipment else None
        if fields.get('equipment_id', pe.equipment_id) != pe.equipment_id or fields.get('status', 'secured') != 'secured':
            unblock_own_need(pe)
        if 'equipment_id' in fields and fields['equipment_id'] != pe.equipment_id:
            pe.agreement_id = None   # neue Anzeige = neue Anfrage noetig
            fields.setdefault('status', 'needed')
        for key, value in fields.items():
            setattr(pe, key, value)
        db.session.commit()
        return make_response(pe.to_dict(), 200)

    @jwt_required()
    def delete(self, project_id, pe_id):
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)

        pe = ProjectEquipment.query.filter_by(id=pe_id, project_id=project_id).first()
        if pe:
            unblock_own_need(pe)   # fuers eigene Projekt geblockte Tage freigeben
            db.session.delete(pe)
            db.session.commit()
            return make_response({"message": "Equipment-Bedarf gelöscht"}, 204)
        return make_response({"error": "Nicht gefunden"}, 404)

api.add_resource(ProjectEquipmentById, "/project/<int:project_id>/equipment/<int:pe_id>")

class ProjectCrewResource(Resource):
    @jwt_required()
    def post(self, project_id):
        """Crew-Bedarf hinzufügen"""
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)
        # Offene Rolle anlegen. Personen werden NICHT mehr direkt eingetragen, sondern
        # ueber PATCH .../crew/<id> eingeladen (Team-Modell 2026-10-04).
        data = request.get_json() or {}
        if not clean_text(data.get('role_name')):
            return make_response({"error": "Bitte gib die Rolle an"}, 400)
        fields, error = clean_crew_need(data)
        if error:
            return make_response({"error": error}, 400)
        fields.pop('status', None)
        new_pc = ProjectCrew(project_id=project_id, **{'for_dates': 'all', 'kind': 'crew', **fields}, status='needed')
        db.session.add(new_pc)
        db.session.commit()
        return make_response(new_pc.to_dict(), 201)

api.add_resource(ProjectCrewResource, "/project/<int:project_id>/crew")

class ProjectCrewById(Resource):
    @jwt_required()
    def patch(self, project_id, pc_id):
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)

        pc = ProjectCrew.query.filter_by(id=pc_id, project_id=project_id).first()
        if not pc:
            return make_response({"error": "Nicht gefunden"}, 404)
        # Erlaubt-Liste (vorher jedes Attribut inkl. project_id).
        data = request.get_json() or {}
        fields, error = clean_crew_need(data)
        if error:
            return make_response({"error": error}, 400)
        # "Eingeladen"/"Zugesagt" entstehen NUR ueber Einladung bzw. Bewerbung -- sonst koennte
        # die Leitung jemanden ohne dessen Zustimmung als bestaetigt eintragen. Von Hand gehen
        # nur "Gesucht" und "Extern besetzt" (jemand ohne CrewKit-Konto).
        new_status = fields.pop('status', None)
        if new_status in ('requested', 'confirmed'):
            return make_response({"error": "Zusagen kommen nur über eine Einladung oder Bewerbung zustande"}, 400)
        for key, value in fields.items():
            setattr(pc, key, value)
        # Person zuweisen = EINLADEN (Team-Modell 2026-10-04): die Person bekommt eine
        # Einladung und gilt erst nach Zusage als bestaetigt. Ist sie schon im Team,
        # wird die Rolle direkt bestaetigt.
        if 'user_id' in data or 'owner_id' in data:
            uid, oid = data.get('user_id'), data.get('owner_id')
            old_keys = person_keys('user', pc.user_id) | person_keys('owner', pc.owner_id)
            old_status = pc.status
            if not uid and not oid:
                pc.user_id = pc.owner_id = None
                pc.status = 'needed'
            else:
                invitee, error = _valid_invitee(uid, oid, identity)
                if error:
                    return make_response({"error": error}, 400)
                kind, pid = invitee
                member, status = invite_to_project(
                    project, kind, pid, inviter_name=_viewer_name(identity),
                    role_display=pc.role_name, department=pc.department or ('cast' if pc.kind == 'cast' else None))
                if status == 'declined_recently':
                    db.session.rollback()
                    return make_response({"error": DECLINED_RECENTLY}, 409)
                pc.user_id = pid if kind == 'user' else None
                pc.owner_id = pid if kind == 'owner' else None
                pc.status = 'confirmed' if status == 'already_active' else 'requested'
            if old_status == 'requested' and not row_belongs_to(pc, old_keys):
                _withdraw_invitation_if_unused(project, old_keys)
        elif new_status:
            old_keys = person_keys('user', pc.user_id) | person_keys('owner', pc.owner_id)
            was_requested = pc.status == 'requested'
            pc.user_id = pc.owner_id = None
            pc.status = new_status
            if was_requested:
                _withdraw_invitation_if_unused(project, old_keys)
        db.session.commit()
        return make_response(pc.to_dict(), 200)

    @jwt_required()
    def delete(self, project_id, pc_id):
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)

        pc = ProjectCrew.query.filter_by(id=pc_id, project_id=project_id).first()
        if pc:
            if pc.status == 'requested':
                keys = person_keys('user', pc.user_id) | person_keys('owner', pc.owner_id)
                _withdraw_invitation_if_unused(project, keys, ignore=pc)
            db.session.delete(pc)
            db.session.commit()
            return make_response({"message": "Crew-Bedarf gelöscht"}, 204)
        return make_response({"error": "Nicht gefunden"}, 404)

api.add_resource(ProjectCrewById, "/project/<int:project_id>/crew/<int:pc_id>")


# ---------------- Team-Modell (Umbau Projekte Schritt 3, 2026-10-04) ----------------
# Wer ins Projekt soll, wird EINGELADEN (status 'invited') und ist erst nach eigener Zusage
# dabei ('active'). Gleiches gilt fuer Crew-Zuweisungen. Angenommene Bewerbungen machen
# die Person direkt zum Mitglied (sie hat ja selbst gefragt).

DECLINED_RECENTLY = 'Diese Person hat die Einladung vor Kurzem abgelehnt. Neue Einladung frühestens nach 7 Tagen.'


def _person_name(kind, pid):
    person = (User if kind == 'user' else EquipmentOwner).query.get(pid) if pid else None
    return f"{person.firstName} {person.lastName}".strip() if person else 'Jemand'


def _viewer_name(identity):
    role = identity.get('role')
    return _person_name('owner' if role == 'owner' else 'user', identity.get('id'))


def _valid_invitee(user_id, owner_id, identity=None):
    """(kind, id) einer einladbaren Person oder (None, Fehlertext). Blockiert (egal wer wen): keine Einladung (2026-10-21)."""
    if bool(user_id) == bool(owner_id):
        return None, 'Bitte genau eine Person angeben'
    kind, raw = ('user', user_id) if user_id else ('owner', owner_id)
    pid = record_id(raw)   # Liste/Objekt/Bruch als Nummer gab TypeError (500) in person_keys (Feld-Sonde 6.11.2026); "4" als Text geht
    person = (User if kind == 'user' else EquipmentOwner).query.get(pid) if pid else None
    from core.sessions import is_reachable   # geloescht oder nie bestaetigt: gibt es fuer andere nicht (vorher: Einladung ins Leere + Name im Team)
    if not person or not is_reachable(person) or getattr(person, 'is_admin', False):
        return None, 'Person nicht gefunden'
    if identity and identity.get('role') in ('user', 'owner'):
        from core.rental_flow import is_blocked
        if is_blocked(person_keys(identity.get('role'), identity.get('id')), person_keys(kind, pid)):
            return None, 'Diese Person kannst du gerade nicht einladen.'
    return (kind, pid), None


def _membership_for_keys(project_id, keys):
    """Mitglieds-Zeile einer Person (beide Konten beruecksichtigt) in einem Projekt."""
    for kind, pid in keys:
        col = ProjectMember.user_id if kind == 'user' else ProjectMember.owner_id
        row = ProjectMember.query.filter(ProjectMember.project_id == project_id, col == pid).first()
        if row:
            return row
    return None


def _notify_project_leads(project, title, body, exclude_keys=()):
    """Ersteller:in + Admins des Projekts benachrichtigen (create_notification, ohne commit)."""
    targets = set()
    if project.user_id:
        targets.add(('user', project.user_id))
    if project.owner_id:
        targets.add(('owner', project.owner_id))
    for m in project.members:
        if member_is_active(m) and (m.permission_level == 'admin'):
            targets.add(('user', m.user_id) if m.user_id else ('owner', m.owner_id))
    for kind, pid in targets - set(exclude_keys):
        create_notification(pid, kind, title, body, notif_type='info', action_url=f'/project/{project.id}')


def invite_to_project(project, kind, pid, *, inviter_name, role_display=None, department=None,
                      permission_level='collaborator', brings=None):
    """Legt eine Einladung an (oder erneuert eine abgelehnte). Gibt (member, status) zurueck:
    status = 'invited' | 'already_active' | 'already_invited'. brings = Name des Geraets, das die Person mitbringen soll
    ("Ich bringe es selbst mit", request_bring_along)."""
    keys = person_keys(kind, pid)
    member = _membership_for_keys(project.id, keys)
    if member and member_is_active(member):
        return member, 'already_active'
    if member and member.status == 'invited':
        return member, 'already_invited'
    # Abgelehnt? 7 Tage keine neue Einladung (2026-10-27, B8) -- vorher sofort wieder, je Versuch eine Glocke
    if member and member.status == 'declined' and member.responded_at and \
            (datetime.utcnow() - member.responded_at).days < 7:
        return member, 'declined_recently'
    if member is None:
        member = ProjectMember(project_id=project.id, user_id=pid if kind == 'user' else None,
                               owner_id=pid if kind == 'owner' else None)
        db.session.add(member)
    member.status = 'invited'
    member.invited_at = datetime.utcnow()
    member.responded_at = None
    member.role_display = role_display
    member.department = department
    member.permission_level = permission_level or 'collaborator'
    db.session.flush()
    rolle = f' als {role_display}' if role_display else ''
    gear = f' Gebraucht wird dein Gerät „{brings}“.' if brings else ''
    create_notification(pid, kind, '🎬 Einladung ins Projekt',
                        f'{inviter_name} lädt dich{rolle} zu "{project.title}" ein.{gear} Nimm an oder lehne ab.',
                        notif_type='action', action_url=f'/project/{project.id}', action_label='Ansehen')
    return member, 'invited'


def request_bring_along(pe, project, identity):
    """Equipment "Ich bringe es selbst mit" fuer ein Projekt anfragen = die Person MIT Geraet ins Projekt EINLADEN
    (2026-11-07, core/request_gate.py). Keine Leihe: kein Zeitraum, keine Uebergabe, keine Rueckgabe. Sagt die Person zu,
    wird der Bedarf "gesichert" (ProjectInvitationResponse), sagt sie ab, wieder "gesucht".
    Rueckgabe wie core/rental_flow.request_project_need: (ergebnis, fehlertext)."""
    equipment = pe.equipment
    if not equipment.is_active:
        return None, f'„{equipment.name}“ ist gerade nicht aktiv'
    from core.orgs import can_see_equipment
    if not can_see_equipment(identity, equipment):
        return None, 'Das können nur Mitglieder der Institution anfragen'
    from core.system_accounts import system_kind
    if equipment.org_id or system_kind(equipment.owner):
        return None, 'Diese Anzeige gehört einer Institution – bitte schreib ihr eine Nachricht.'
    invitee, error = _valid_invitee(None, equipment.owner_id, identity)
    if error:
        return None, error
    member, status = invite_to_project(project, *invitee, inviter_name=_viewer_name(identity), brings=equipment.name)
    if status == 'declined_recently':
        return None, DECLINED_RECENTLY
    who = _person_name(*invitee)
    pe.agreement_id = None
    if status == 'already_active':
        pe.status = 'secured'
        text = f'{who} ist schon im Team – „{equipment.name}“ ist als gesichert eingetragen.'
    elif status == 'already_invited':
        pe.status = 'requested'
        text = f'{who} ist schon eingeladen – die Antwort steht noch aus.'
    else:
        pe.status = 'requested'
        text = f'{who} ist eingeladen. Sagt die Person zu, ist „{equipment.name}“ gesichert.'
    return {'own': False, 'bring_along': True, 'pe_status': pe.status, 'message': text}, None


def _bring_rows_of(project, keys, statuses=('requested',)):
    """Bedarfs-Zeilen, die auf ein Geraet DIESER Person zeigen ("Ich bringe es selbst mit"): standardmaessig die, die auf ihre
    Zusage warten; mit statuses=('requested', 'secured') auch die schon gesicherten (Austritt, Entfernen)."""
    from core.request_gate import bring_only
    return [pe for pe in project.equipment_needs
            if pe.status in statuses and not pe.agreement_id and pe.equipment is not None
            and bring_only(pe.equipment) and ('owner', pe.equipment.owner_id) in keys]


def activate_membership(project, kind, pid, *, role_display=None, department=None):
    """Person direkt aufnehmen (angenommene Bewerbung). Bestehende Rechte bleiben."""
    member = _membership_for_keys(project.id, person_keys(kind, pid))
    if member is None:
        member = ProjectMember(project_id=project.id, user_id=pid if kind == 'user' else None,
                               owner_id=pid if kind == 'owner' else None, permission_level='collaborator')
        db.session.add(member)
    if not member_is_active(member):
        member.status = 'active'
        member.responded_at = datetime.utcnow()
    if role_display and not member.role_display:
        member.role_display = role_display
    if department and not member.department:
        member.department = department
    return member


def _crew_rows_of(project, keys):
    return [c for c in project.crew_needs if row_belongs_to(c, keys)]


def _withdraw_invitation_if_unused(project, keys, ignore=None):
    """Offene Einladung zuruecknehmen, wenn keine angefragte Rolle der Person mehr uebrig ist --
    sonst koennte sie eine laengst zurueckgezogene Anfrage noch annehmen und waere im Team."""
    if not keys or any(c is not ignore and c.status == 'requested' for c in _crew_rows_of(project, keys)) \
            or _bring_rows_of(project, keys):   # ein Geraet wartet noch auf die Zusage (2026-11-07)
        return
    member = _membership_for_keys(project.id, keys)
    if member and member.status == 'invited':
        db.session.delete(member)


def _release_crew_rows(project, keys):
    """Rollen einer Person wieder freigeben (Austritt, Entfernen, Einladung zurueckgezogen)."""
    for c in _crew_rows_of(project, keys):
        c.user_id = c.owner_id = None
        c.status = 'needed'
    for pe in _bring_rows_of(project, keys, statuses=('requested', 'secured')):   # Geraet geht mit der Person (2026-11-07)
        pe.status = 'needed'


class ProjectMembersResource(Resource):
    # Jede Einladung = Glocke bei einer fremden Person (2026-10-27, B8). Gemeinsamer Zaehler mit ProjectEquipmentRequest
    # (Geraet "Ich bringe es selbst mit" laedt ebenfalls ein, 2026-11-07).
    method_decorators = {'post': [limiter.shared_limit("40 per day", scope="project_invites", key_func=account_key)]}

    def get(self, project_id):
        """GET Mitglieder eines Projekts. Einladungen/Absagen sieht nur die Projektleitung."""
        # 2026-09-30: Privatsphaere wie GET /project/<id> (siehe project_visible_to_current_viewer)
        if not project_visible_to_current_viewer(project_id):
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        project = Project.query.get(project_id)
        viewer_id, viewer_role = get_optional_viewer()
        is_lead = can_edit_project(project, viewer_id, viewer_role)
        members = [m for m in project.members if is_lead or member_is_active(m)]
        return make_response([m.to_dict() for m in members], 200)

    @jwt_required()
    def post(self, project_id):
        """Person EINLADEN (nicht mehr direkt eintragen) -- nur Admins/Ersteller:in.
        Die Person wird benachrichtigt und ist erst nach eigener Zusage im Team."""
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not is_project_admin(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Nur Admins dieses Projekts können Leute einladen"}, 403)
        data = request.get_json() or {}
        invitee, error = _valid_invitee(data.get('user_id'), data.get('owner_id'), identity)
        if error:
            return make_response({"error": error}, 400)
        fields, error = clean_member(data)
        if error:
            return make_response({"error": error}, 400)
        member, status = invite_to_project(
            project, *invitee, inviter_name=_viewer_name(identity),
            role_display=fields.get('role_display'), department=fields.get('department'),
            permission_level=fields.get('permission_level', 'collaborator'))
        if status == 'already_active':
            return make_response({"error": "Ist schon im Team"}, 409)
        if status == 'already_invited':
            return make_response({"error": "Ist schon eingeladen"}, 409)
        if status == 'declined_recently':
            return make_response({"error": DECLINED_RECENTLY}, 409)
        db.session.commit()
        return make_response(member.to_dict(), 201)

api.add_resource(ProjectMembersResource, "/project/<int:project_id>/members")

class ProjectMemberById(Resource):
    @jwt_required()
    def patch(self, project_id, member_id):
        """Rolle/Berechtigung eines Mitglieds aendern -- nur Admins/Ersteller:in"""
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not is_project_admin(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Nur Admins dieses Projekts können Berechtigungen ändern"}, 403)

        member = ProjectMember.query.filter_by(id=member_id, project_id=project_id).first()
        if not member:
            return make_response({"error": "Nicht gefunden"}, 404)
        # Erlaubte Felder ueber die gemeinsame Liste (core/project_fields.py) -- vorher wurde
        # z.B. role_display ungeprueft gespeichert, der Bereich (department) gar nicht.
        fields, error = clean_member(request.get_json() or {})
        if error:
            return make_response({"error": error}, 400)
        # Die Ersteller:in darf niemand herabstufen -- sonst koennte ein Admin das
        # Projekt uebernehmen und die Gruenderin aussperren.
        if is_creator_member(project, member) and fields.get('permission_level') not in (None, 'admin'):
            return make_response({"error": "Die Ersteller:in des Projekts kann nicht herabgestuft werden"}, 403)
        if fields.get('is_contact_person') and not member.is_contact_person:
            if sum(1 for m in project.members if m.is_contact_person and member_is_active(m)) >= 3:
                return make_response({"error": "Maximal 3 Ansprechpartner:innen möglich"}, 400)
        for key, value in fields.items():
            setattr(member, key, value)
        db.session.commit()
        return make_response(member.to_dict(), 200)

    @jwt_required()
    def delete(self, project_id, member_id):
        """Mitglied entfernen -- Admins, oder man verlaesst selbst das Projekt"""
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        member = ProjectMember.query.filter_by(id=member_id, project_id=project_id).first()
        if not member:
            return make_response({"error": "Nicht gefunden"}, 404)

        # Sich selbst entfernen ("Projekt verlassen") darf jedes Mitglied.
        viewer_id, viewer_role = identity.get('id'), identity.get('role')
        removes_self = row_belongs_to(member, viewer_keys(viewer_id, viewer_role))
        if not removes_self and not is_project_admin(project, viewer_id, viewer_role):
            return make_response({"error": "Nur Admins dieses Projekts können Mitglieder entfernen"}, 403)
        # Die Ersteller:in bleibt immer drin -- auch sie selbst kann sich nicht entfernen,
        # sonst waere das Projekt ohne Verantwortliche.
        if is_creator_member(project, member):
            return make_response({"error": "Die Ersteller:in kann nicht aus dem Projekt entfernt werden"}, 403)

        # Rollen der Person werden wieder "Gesucht" -- vorher blieb z.B. "Ton: Lena (Zugesagt)"
        # stehen, obwohl Lena gar nicht mehr im Team war.
        leaving_keys = person_keys('user', member.user_id) | person_keys('owner', member.owner_id)
        _release_crew_rows(project, leaving_keys)
        remove_person_from_channels(project, leaving_keys)
        db.session.delete(member)
        db.session.commit()
        return make_response({"message": "Mitglied entfernt"}, 204)

api.add_resource(ProjectMemberById, "/project/<int:project_id>/members/<int:member_id>")

class MyProjects(Resource):
    @jwt_required()
    def get(self):
        """Eigene Projekte (erstellt + zugesagte Mitgliedschaft), beide Konten einer Person.
        2026-10-04: vorher OHNE Login und mit user_id/owner_id aus der Adresse -- jeder konnte
        die Projekte jeder Person abrufen, auch private (inkl. Drehorte/-tage)."""
        identity = get_current_user_identity()
        keys = person_keys(identity.get('role'), identity.get('id'))
        uids = [i for t, i in keys if t == 'user']
        oids = [i for t, i in keys if t == 'owner']
        conds = []
        if uids:
            conds.append(Project.user_id.in_(uids))
        if oids:
            conds.append(Project.owner_id.in_(oids))
        created = Project.query.filter(db.or_(*conds)).all() if conds else []
        member_ids = set()
        for m in ProjectMember.query.filter(db.or_(
                ProjectMember.user_id.in_(uids or [-1]), ProjectMember.owner_id.in_(oids or [-1]))).all():
            if member_is_active(m):
                member_ids.add(m.project_id)
        created_ids = {p.id for p in created}
        extra = Project.query.filter(Project.id.in_(member_ids - created_ids)).all() if member_ids - created_ids else []
        projects = created + extra
        projects.sort(key=lambda p: p.updated_at or p.created_at, reverse=True)
        link_cache = preload_projects(db.session, projects)
        out = []
        for p in projects:
            item = serialize_project_for_viewer(p, identity.get('id'), identity.get('role'), link_cache=link_cache)
            if item is not None:
                item['is_creator'] = p.id in created_ids
                item['chat_unread'] = unread_for_project(p, keys)
                out.append(item)
        return make_response(out, 200)

api.add_resource(MyProjects, "/my/projects")


class MyProjectInvitations(Resource):
    @jwt_required()
    def get(self):
        """Offene Einladungen der eingeloggten Person (beide Konten)."""
        identity = get_current_user_identity()
        keys = person_keys(identity.get('role'), identity.get('id'))
        result = []
        for kind, pid in keys:
            col = ProjectMember.user_id if kind == 'user' else ProjectMember.owner_id
            for m in ProjectMember.query.filter(col == pid, ProjectMember.status == 'invited').all():
                p = m.project
                result.append({'member_id': m.id, 'project_id': p.id, 'project_title': p.title,
                               'role_display': m.role_display, 'department': m.department,
                               'permission_level': m.permission_level,
                               'invited_at': utc_iso(m.invited_at)})
        return make_response(result, 200)

api.add_resource(MyProjectInvitations, "/my/project-invitations")


class ProjectInvitationResponse(Resource):
    @jwt_required()
    def post(self, project_id):
        """Eigene Einladung annehmen oder ablehnen: {action: 'accept' | 'decline'}."""
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        keys = person_keys(identity.get('role'), identity.get('id'))
        member = _membership_for_keys(project_id, keys)
        if not member or member.status != 'invited':
            return make_response({"error": "Keine offene Einladung"}, 404)
        action = (request.get_json() or {}).get('action')
        if action not in ('accept', 'decline'):
            return make_response({"error": "action muss 'accept' oder 'decline' sein"}, 400)
        member.responded_at = datetime.utcnow()
        name = _viewer_name(identity)
        crew_rows = _crew_rows_of(project, keys)
        bring_rows = _bring_rows_of(project, keys)   # Geraet, das die Person mitbringt ("Ich bringe es selbst mit")
        if action == 'accept':
            member.status = 'active'
            for c in crew_rows:
                if c.status in ('needed', 'requested'):
                    c.status = 'confirmed'
            for pe in bring_rows:
                pe.status = 'secured'
            _notify_project_leads(project, '✅ Einladung angenommen',
                                  f'{name} ist jetzt im Team von "{project.title}".', exclude_keys=keys)
        else:
            member.status = 'declined'
            for c in crew_rows:
                if c.status == 'requested':
                    c.user_id = c.owner_id = None
                    c.status = 'needed'
            for pe in bring_rows:
                pe.status = 'needed'
            _notify_project_leads(project, 'Einladung abgelehnt',
                                  f'{name} hat die Einladung zu "{project.title}" abgelehnt.', exclude_keys=keys)
        db.session.commit()
        return make_response(member.to_dict(), 200)

api.add_resource(ProjectInvitationResponse, "/project/<int:project_id>/invitation")


# ======================== Projekt-Bilder ========================
class ProjectImagesResource(Resource):
    def get(self, project_id):
        if not project_visible_to_current_viewer(project_id):  # siehe ProjectMembersResource.get
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        project = Project.query.get(project_id)
        team = current_viewer_is_team(project)
        images = ProjectImage.query.filter_by(project_id=project_id).order_by(ProjectImage.id).all()
        out = []
        for img in images:
            if team or is_image_public(img):
                out.append({**img.to_dict(), 'is_public': is_image_public(img)})
        return make_response(out, 200)

    @jwt_required()
    def post(self, project_id):
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)
        # Nur eigene Uploads (vorher jede beliebige Adresse -- fremde Server haetten so die
        # IP-Adressen aller Betrachter:innen gesehen). Neue Bilder starten "nur Team".
        fields, error = clean_image(request.get_json() or {}, creating=True)
        if error:
            return make_response({"error": error}, 400)
        new_image = ProjectImage(project_id=project_id, **{'is_public': False, **fields})
        db.session.add(new_image)
        db.session.commit()
        return make_response({**new_image.to_dict(), 'is_public': is_image_public(new_image)}, 201)

api.add_resource(ProjectImagesResource, "/project/<int:project_id>/images")

class ProjectImageById(Resource):
    @jwt_required()
    def patch(self, project_id, image_id):
        """Bildunterschrift und oeffentlich/nur Team aendern."""
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)
        img = ProjectImage.query.filter_by(id=image_id, project_id=project_id).first()
        if not img:
            return make_response({"error": "Bild nicht gefunden"}, 404)
        data = request.get_json() or {}
        data.pop('image_url', None)   # das Bild selbst tauscht man durch Loeschen + Hochladen
        fields, error = clean_image(data)
        if error:
            return make_response({"error": error}, 400)
        for key, value in fields.items():
            setattr(img, key, value)
        db.session.commit()
        return make_response({**img.to_dict(), 'is_public': is_image_public(img)}, 200)

    @jwt_required()
    def delete(self, project_id, image_id):
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)

        img = ProjectImage.query.filter_by(id=image_id, project_id=project_id).first()
        if not img:
            return make_response({"error": "Bild nicht gefunden"}, 404)
        db.session.delete(img)
        db.session.commit()
        return make_response('', 204)

api.add_resource(ProjectImageById, "/project/<int:project_id>/image/<int:image_id>")

# ======================== Projekt-Links ========================
class ProjectLinksResource(Resource):
    def get(self, project_id):
        if not project_visible_to_current_viewer(project_id):  # siehe ProjectMembersResource.get
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        project = Project.query.get(project_id)
        team = current_viewer_is_team(project)
        links = ProjectLink.query.filter_by(project_id=project_id).all()
        return make_response([{**l.to_dict(), 'is_public': is_link_public(l)} for l in links
                              if team or is_link_public(l)], 200)

    @jwt_required()
    def post(self, project_id):
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)
        # Nur http(s)-Links: ein "javascript:"-Link waere beim Anklicken Schadcode.
        fields, error = clean_link(request.get_json() or {}, creating=True)
        if error:
            return make_response({"error": error}, 400)
        fields.setdefault('is_public', fields.get('link_type', 'other') in PUBLIC_LINK_TYPES)
        new_link = ProjectLink(project_id=project_id, **{'label': '', 'link_type': 'other', **fields})
        db.session.add(new_link)
        db.session.commit()
        return make_response({**new_link.to_dict(), 'is_public': is_link_public(new_link)}, 201)

api.add_resource(ProjectLinksResource, "/project/<int:project_id>/links")

class ProjectLinkById(Resource):
    @jwt_required()
    def patch(self, project_id, link_id):
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)
        link = ProjectLink.query.filter_by(id=link_id, project_id=project_id).first()
        if not link:
            return make_response({"error": "Link nicht gefunden"}, 404)
        fields, error = clean_link(request.get_json() or {})
        if error:
            return make_response({"error": error}, 400)
        for key, value in fields.items():
            setattr(link, key, value)
        db.session.commit()
        return make_response({**link.to_dict(), 'is_public': is_link_public(link)}, 200)

    @jwt_required()
    def delete(self, project_id, link_id):
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)

        link = ProjectLink.query.filter_by(id=link_id, project_id=project_id).first()
        if not link:
            return make_response({"error": "Link nicht gefunden"}, 404)
        db.session.delete(link)
        db.session.commit()
        return make_response('', 204)

api.add_resource(ProjectLinkById, "/project/<int:project_id>/link/<int:link_id>")

def _task_text_error(data, creating=False):
    """Titel 1-200, Notiz bis 2000 Zeichen, Datum als Text (2026-10-27, B8: vorher Zahl als Titel -> 500, Laenge offen)."""
    if creating or 'title' in data:
        if not isinstance(data.get('title'), str) or not data['title'].strip():
            return "Bitte gib der Aufgabe einen Titel"
        if len(data['title'].strip()) > 200:
            return "Titel ist zu lang (max. 200 Zeichen)"
    if data.get('notes') is not None and (not isinstance(data['notes'], str) or len(data['notes']) > 2000):
        return "Notiz: Text bis 2000 Zeichen"
    if data.get('due_date') not in (None, '') and not isinstance(data['due_date'], str):
        return "Datum bitte im Format JJJJ-MM-TT"
    for key in ('assigned_user_id', 'assigned_owner_id'):
        if data.get(key) is not None and (not isinstance(data[key], int) or isinstance(data[key], bool) or not -2 ** 31 <= data[key] <= 2 ** 31 - 1):   # ab +-2**63 lief SQLite ueber (strenger Lauf 22.11.)
            return "Ungültige Person"
    return None


def _task_assignee_error(project, data):
    """Aufgaben duerfen nur ZUGESAGTEN Projektmitgliedern (oder niemandem) zugewiesen werden -- jede genannte Person fuer sich.
    Vorher zaehlte die Vereinigung beider Nummern: mit einem Mitglied als Nutzer:in kam bei der Anbieter-Nummer auch -1 oder jede fremde durch
    und wurde gespeichert (Feld-Sonde 6.11.2026)."""
    for kind, pid in (('user', data.get('assigned_user_id')), ('owner', data.get('assigned_owner_id'))):
        if pid is None:
            continue
        keys = person_keys(kind, pid)
        if row_belongs_to(project, keys) or any(member_is_active(m) and row_belongs_to(m, keys) for m in project.members):
            continue
        return "Aufgaben können nur Projektmitgliedern zugewiesen werden"
    return None

class ProjectTasksResource(Resource):
    @jwt_required()
    def get(self, project_id):
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        # LESEN duerfen alle Projekt-Mitglieder, auch reine Kollaborateure ohne
        # Bearbeitungsrecht (Entscheidung 2026-09-30) -- anlegen/aendern/loeschen bleibt
        # bei can_edit_project (post unten, ProjectTaskById). Vorher bekamen reine
        # Kollaborateure hier 403 und sahen in ProjectDisplay.jsx "Aufgaben (0 offen)".
        if get_project_permission(project, identity.get('id'), identity.get('role')) is None:
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)

        tasks = ProjectTask.query.filter_by(project_id=project_id).order_by(
            ProjectTask.is_done, ProjectTask.due_date.is_(None), ProjectTask.due_date, ProjectTask.id
        ).all()
        return make_response([t.to_dict_slim() for t in tasks], 200)

    @jwt_required()
    def post(self, project_id):
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)

        data = request.get_json() or {}
        text_error = _task_text_error(data, creating=True)
        if text_error:
            return make_response({"error": text_error}, 400)
        title = str(data['title']).strip()   # _task_text_error hat schon Text verlangt; str() haelt den Scan (tools/text_scan_check.py) ohne Ausnahmeliste
        assignee_error = _task_assignee_error(project, data)
        if assignee_error:
            return make_response({"error": assignee_error}, 400)

        due = None
        if data.get('due_date'):
            due, due_error = project_date(data['due_date'], 'Datum')   # 1990 bis heute + 10 Jahre wie alle Datumsfelder (Feld-Sonde 6.11.2026)
            if due_error:
                return make_response({"error": due_error}, 400)

        task = ProjectTask(
            project_id=project_id,
            title=title,
            notes=data.get('notes'),
            due_date=due,
            assigned_user_id=data.get('assigned_user_id'),
            assigned_owner_id=data.get('assigned_owner_id'),
        )
        db.session.add(task)
        db.session.commit()
        return make_response(task.to_dict_slim(), 201)

api.add_resource(ProjectTasksResource, "/project/<int:project_id>/tasks")

class ProjectTaskById(Resource):
    @jwt_required()
    def patch(self, project_id, task_id):
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)

        task = ProjectTask.query.filter_by(id=task_id, project_id=project_id).first()
        if not task:
            return make_response({"error": "Aufgabe nicht gefunden"}, 404)

        data = request.get_json() or {}
        text_error = _task_text_error(data)
        if text_error:
            return make_response({"error": text_error}, 400)
        assignee_error = _task_assignee_error(project, data)
        if assignee_error:
            return make_response({"error": assignee_error}, 400)
        if 'title' in data:
            task.title = str(data['title']).strip()
        if 'notes' in data:
            task.notes = str(data['notes'] or '').strip() or None
        if 'assigned_user_id' in data:
            task.assigned_user_id = data['assigned_user_id']
        if 'assigned_owner_id' in data:
            task.assigned_owner_id = data['assigned_owner_id']
        if 'due_date' in data:
            if data['due_date']:
                due, due_error = project_date(data['due_date'], 'Datum')
                if due_error:
                    return make_response({"error": due_error}, 400)
                task.due_date = due
            else:
                task.due_date = None
        if 'is_done' in data:
            task.is_done = bool(data['is_done'])
            # Zeitstempel mitfuehren, damit spaeter "diese Woche geschafft" moeglich ist
            task.completed_at = datetime.utcnow() if task.is_done else None

        db.session.commit()
        return make_response(task.to_dict_slim(), 200)

    @jwt_required()
    def delete(self, project_id, task_id):
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)

        task = ProjectTask.query.filter_by(id=task_id, project_id=project_id).first()
        if not task:
            return make_response({"error": "Aufgabe nicht gefunden"}, 404)
        db.session.delete(task)
        db.session.commit()
        return make_response({"message": "Aufgabe gelöscht"}, 204)

api.add_resource(ProjectTaskById, "/project/<int:project_id>/task/<int:task_id>")

# Feste Auswahl statt Freitext: verhindert Missbrauch (beliebige Zeichen/Bilder)
# und haelt die Anzeige kompakt.
ALLOWED_REACTIONS = ['🎬', '🔥', '❤️', '👏', '💡']

class ProjectReactions(Resource):
    def get(self, project_id):
        """Zusammenfassung: welches Emoji wie oft, und was habe ICH gewaehlt.
        Ohne Login sichtbar (Resonanz gehoert zum Schaufenster), aber nur bei
        Projekten, die der Betrachter ueberhaupt sehen darf."""
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        viewer_id, viewer_role = get_optional_viewer()
        if project_access(project, viewer_id, viewer_role) is None:
            return make_response({"error": "Projekt nicht gefunden"}, 404)

        counts = {}
        mine = None
        for r in project.reactions:
            counts[r.emoji] = counts.get(r.emoji, 0) + 1
            if viewer_id and ((viewer_role == 'user' and r.user_id == viewer_id) or
                              (viewer_role == 'owner' and r.owner_id == viewer_id)):
                mine = r.emoji
        return make_response({"counts": counts, "mine": mine, "allowed": ALLOWED_REACTIONS}, 200)

    @jwt_required()
    def post(self, project_id):
        """Reaktion setzen/umschalten/entfernen -- ein Klick, kein Formular."""
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not _can_view_project(project, identity):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)

        emoji = (request.get_json() or {}).get('emoji')
        if emoji not in ALLOWED_REACTIONS:
            return make_response({"error": "Diese Reaktion gibt es nicht"}, 400)

        user_id, owner_id = _actor_ids(identity)
        existing = ProjectReaction.query.filter_by(
            project_id=project_id, user_id=user_id, owner_id=owner_id
        ).first()

        if existing and existing.emoji == emoji:
            db.session.delete(existing)      # nochmal dasselbe -> zuruecknehmen
        elif existing:
            existing.emoji = emoji            # andere Reaktion -> umschalten
        else:
            db.session.add(ProjectReaction(
                project_id=project_id, user_id=user_id, owner_id=owner_id, emoji=emoji
            ))
        db.session.commit()

        counts, mine = {}, None
        for r in ProjectReaction.query.filter_by(project_id=project_id).all():
            counts[r.emoji] = counts.get(r.emoji, 0) + 1
            if (user_id and r.user_id == user_id) or (owner_id and r.owner_id == owner_id):
                mine = r.emoji
        return make_response({"counts": counts, "mine": mine}, 200)

api.add_resource(ProjectReactions, "/project/<int:project_id>/reactions")

class ProjectComments(Resource):
    # Jeder Kommentar = Glocke an die Projektleitung -> Grenze je Konto (2026-10-27, B8)
    method_decorators = {'post': [limiter.limit("30 per hour", key_func=account_key)]}

    def get(self, project_id):
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        viewer_id, viewer_role = get_optional_viewer()
        if project_access(project, viewer_id, viewer_role) is None:
            return make_response({"error": "Projekt nicht gefunden"}, 404)

        comments = ProjectComment.query.filter_by(project_id=project_id)\
            .order_by(ProjectComment.created_at.desc()).limit(100).all()
        return make_response([c.to_dict_slim() for c in comments], 200)

    @jwt_required()
    def post(self, project_id):
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not _can_view_project(project, identity):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)

        content = clean_text((request.get_json() or {}).get('content'))
        if not content:
            return make_response({"error": "Bitte schreibe etwas"}, 400)
        if len(content) > 2000:
            return make_response({"error": "Kommentar ist zu lang (max. 2000 Zeichen)"}, 400)

        user_id, owner_id = _actor_ids(identity)
        comment = ProjectComment(
            project_id=project_id, user_id=user_id, owner_id=owner_id, content=content
        )
        db.session.add(comment)
        db.session.commit()

        # Projektleitung benachrichtigen (nicht sich selbst)
        creator_is_self = is_project_creator(project, identity.get('id'), identity.get('role'))
        if not creator_is_self:
            if project.user_id:
                create_notification(project.user_id, 'user', 'Neuer Kommentar',
                                    f'Jemand hat "{project.title}" kommentiert.',
                                    notif_type='info', action_url=f'/project/{project_id}')
            elif project.owner_id:
                create_notification(project.owner_id, 'owner', 'Neuer Kommentar',
                                    f'Jemand hat "{project.title}" kommentiert.',
                                    notif_type='info', action_url=f'/project/{project_id}')
            db.session.commit()   # create_notification schreibt nur in die Session

        return make_response(comment.to_dict_slim(), 201)

api.add_resource(ProjectComments, "/project/<int:project_id>/comments")

class ProjectCommentById(Resource):
    @jwt_required()
    def delete(self, project_id, comment_id):
        """Loeschen darf: die Verfasserin selbst, die Projektleitung, oder Admin.
        (Projektleitung braucht das zur Moderation der eigenen Pinnwand.)"""
        comment = ProjectComment.query.filter_by(id=comment_id, project_id=project_id).first()
        if not comment:
            return make_response({"error": "Kommentar nicht gefunden"}, 404)

        identity = get_current_user_identity()
        user_id, owner_id = _actor_ids(identity)
        is_author = (user_id and comment.user_id == user_id) or (owner_id and comment.owner_id == owner_id)
        project = Project.query.get(project_id)
        is_lead = project and can_edit_project(project, identity.get('id'), identity.get('role'))
        if identity.get('role') != 'admin' and not is_author and not is_lead:
            return make_response({"error": "Keine Berechtigung"}, 403)
        if identity.get('role') == 'admin' and not is_author and not is_lead:
            # Moderation (einziger Weg fuer Pinnwand-Kommentare) -- mit Protokoll wie alle Admin-Massnahmen (F42, 2026-10-27)
            from core.restrictions import log_admin_action
            log_admin_action(identity.get('id'), 'project_comment_delete', 'project', project_id,
                             {'comment_id': comment.id, 'content': (comment.content or '')[:200]})

        db.session.delete(comment)
        db.session.commit()
        return make_response({"message": "Kommentar gelöscht"}, 204)

api.add_resource(ProjectCommentById, "/project/<int:project_id>/comment/<int:comment_id>")

class ProjectApplications(Resource):
    method_decorators = {'post': [limiter.limit("20 per hour", key_func=account_key)]}   # je Meldung eine Glocke

    @jwt_required()
    def get(self, project_id):
        """Bewerbungen sehen: die Projektleitung ALLE, alle anderen nur die eigenen.
        Wer sich wo beworben hat, ist sensibel -- das geht Dritte nichts an."""
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        user_id, owner_id = _actor_ids(identity)
        is_lead = can_edit_project(project, identity.get('id'), identity.get('role'))

        q = ProjectApplication.query.filter_by(project_id=project_id)
        if not is_lead and identity.get('role') != 'admin':
            q = q.filter(
                (ProjectApplication.applicant_user_id == user_id) if user_id
                else (ProjectApplication.applicant_owner_id == owner_id)
            )
        return make_response([a.to_dict_slim() for a in q.order_by(ProjectApplication.created_at.desc()).all()], 200)

    @jwt_required()
    def post(self, project_id):
        """Auf eine offene Stelle bewerben oder Equipment anbieten."""
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not _can_view_project(project, identity):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)

        data = request.get_json() or {}
        crew_id = data.get('project_crew_id')
        equip_need_id = data.get('project_equipment_id')
        if not crew_id and not equip_need_id:
            return make_response({"error": "Bitte gib an, worauf du dich beziehst"}, 400)
        if crew_id and equip_need_id:
            return make_response({"error": "Bitte nur eine Rolle oder einen Bedarf wählen"}, 400)
        # Muss zu DIESEM Projekt gehoeren (vorher ungeprueft) und noch offen sein (2026-10-27: vorher auch auf besetzte Rollen)
        crew_nr, need_nr = record_id(crew_id), record_id(equip_need_id)   # Liste/Objekt/Text als Nummer: sauberes 404 (strikte Sonde 6.11.2026)
        crew = ProjectCrew.query.filter_by(id=crew_nr, project_id=project_id).first() if crew_nr else None
        need = ProjectEquipment.query.filter_by(id=need_nr, project_id=project_id).first() if need_nr else None
        if crew_id and not crew:
            return make_response({"error": "Rolle nicht gefunden"}, 404)
        if equip_need_id and not need:
            return make_response({"error": "Bedarf nicht gefunden"}, 404)
        crew_id, equip_need_id = (crew.id if crew else None), (need.id if need else None)   # ab hier nur noch echte Nummern
        if (crew and crew.status != 'needed') or (need and need.status != 'needed'):
            return make_response({"error": "Das ist schon besetzt oder angefragt"}, 409)
        message = data.get('message')
        if message is not None and (not isinstance(message, str) or len(message) > 1000):
            return make_response({"error": "Nachricht: Text bis 1000 Zeichen"}, 400)
        # Angebotenes Equipment nur aus eigenen Anzeigen (vorher jede Nummer -- beim Annehmen stand dann eine fremde
        # Anzeige als "gesichert" im Projekt)
        offered = data.get('offered_equipment_id')
        if offered is not None:
            eq = db.session.get(Equipment, record_id(offered)) if record_id(offered) else None
            if not eq or not eq.is_active or not can_manage_equipment(identity, eq):
                return make_response({"error": "Du kannst nur eigene, aktive Anzeigen anbieten"}, 400)

        user_id, owner_id = _actor_ids(identity)

        # Nicht zweimal auf dasselbe bewerben
        existing = ProjectApplication.query.filter_by(
            project_id=project_id,
            project_crew_id=crew_id,
            project_equipment_id=equip_need_id,
            applicant_user_id=user_id,
            applicant_owner_id=owner_id,
        ).first()
        if existing:
            return make_response({"error": "Du hast dich darauf bereits gemeldet"}, 409)

        application = ProjectApplication(
            project_id=project_id,
            project_crew_id=crew_id,
            project_equipment_id=equip_need_id,
            offered_equipment_id=offered,
            applicant_user_id=user_id,
            applicant_owner_id=owner_id,
            message=(message or '').strip() or None,
        )
        db.session.add(application)
        db.session.commit()

        # Die Projektleitung MUSS das mitbekommen, sonst verpufft die Bewerbung
        # Artikel mitfuehren, sonst wird daraus "Neue Equipment-Angebot"
        kind = 'Neue Bewerbung auf eine Rolle' if crew_id else 'Neues Equipment-Angebot'
        for target_id, target_role in ((project.user_id, 'user'), (project.owner_id, 'owner')):
            if target_id:
                create_notification(target_id, target_role, kind,
                                    f'Jemand hat sich bei "{project.title}" gemeldet.',
                                    notif_type='action', action_url=f'/project/{project_id}')
        db.session.commit()   # create_notification schreibt nur in die Session
        return make_response(application.to_dict_slim(), 201)

api.add_resource(ProjectApplications, "/project/<int:project_id>/applications")

class ProjectApplicationById(Resource):
    @jwt_required()
    def patch(self, project_id, application_id):
        """Annehmen/Ablehnen -- nur die Projektleitung.
        Beim Annehmen wird die Rolle direkt besetzt bzw. der Bedarf als gesichert
        markiert, damit der Status nicht auseinanderlaeuft."""
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)

        application = ProjectApplication.query.filter_by(id=application_id, project_id=project_id).first()
        if not application:
            return make_response({"error": "Bewerbung nicht gefunden"}, 404)

        status = (request.get_json() or {}).get('status')
        if status not in ('accepted', 'declined'):
            return make_response({"error": "Status muss 'accepted' oder 'declined' sein"}, 400)
        # Nur einmal entscheiden (2026-10-27, wie Admin-Faelle F47): vorher doppelte/widerspruechliche Glocken
        if (application.status or 'pending') != 'pending':
            return make_response({"error": "Über diese Meldung wurde schon entschieden"}, 409)
        if status == 'accepted':
            crew = ProjectCrew.query.get(application.project_crew_id) if application.project_crew_id else None
            need = ProjectEquipment.query.get(application.project_equipment_id) if application.project_equipment_id else None
            # Annehmen ueberschrieb sonst still eine schon besetzte Rolle (die andere Person flog raus)
            if (crew and crew.status != 'needed') or (need and need.status != 'needed'):
                return make_response({"error": "Rolle bzw. Bedarf ist inzwischen besetzt – bitte erst freigeben"}, 409)

        application.status = status
        application.decided_at = datetime.utcnow()

        if status == 'accepted':
            if application.project_crew_id:
                crew = ProjectCrew.query.get(application.project_crew_id)
                if crew:
                    crew.user_id = application.applicant_user_id
                    crew.owner_id = application.applicant_owner_id
                    crew.status = 'confirmed'
                    # Wer angenommen wird, ist ab jetzt im Team (vorher besetzte die Bewerbung nur
                    # die Rolle -- die Person sah dann weder Aufgaben noch Interna).
                    kind = 'user' if application.applicant_user_id else 'owner'
                    pid = application.applicant_user_id or application.applicant_owner_id
                    activate_membership(project, kind, pid, role_display=crew.role_name,
                                        department=crew.department or ('cast' if crew.kind == 'cast' else None))
            if application.project_equipment_id:
                need = ProjectEquipment.query.get(application.project_equipment_id)
                if need:
                    need.status = 'secured'
                    if application.offered_equipment_id:
                        need.equipment_id = application.offered_equipment_id

        db.session.commit()

        # Der/die Bewerbende erfaehrt die Entscheidung
        target_id = application.applicant_user_id or application.applicant_owner_id
        target_role = 'user' if application.applicant_user_id else 'owner'
        if target_id:
            create_notification(
                target_id, target_role,
                'Zusage!' if status == 'accepted' else 'Rückmeldung',
                (f'Du bist bei "{project.title}" dabei!' if status == 'accepted'
                 else f'Deine Meldung bei "{project.title}" wurde leider abgelehnt.'),
                notif_type='action' if status == 'accepted' else 'info',
                action_url=f'/project/{project_id}',
            )
            db.session.commit()   # create_notification schreibt nur in die Session
        return make_response(application.to_dict_slim(), 200)

api.add_resource(ProjectApplicationById, "/project/<int:project_id>/application/<int:application_id>")

def _request_invites():
    """Loest diese Anfrage eine Einladung aus (Geraet "Ich bringe es selbst mit")? Dann zaehlt sie wie POST /project/<id>/members
    (40 pro Tag und Konto, gemeinsamer Zaehler); Leih-Anfragen zaehlen nicht. 2026-11-07"""
    from core.request_gate import bring_only
    pe = ProjectEquipment.query.get((request.view_args or {}).get('pe_id') or 0)
    return pe is not None and pe.equipment is not None and bring_only(pe.equipment)


class ProjectEquipmentRequest(Resource):
    """Equipment/Drehort fuer ein Projekt anfragen. 2026-10-05 neu (Gesamtpruefung Verleih):
    vorher landete die Anfrage nur im Postfach des Anbieter-KONTOS (ohne Teilnehmer-Eintrag,
    ohne Glocke, ohne E-Mail) -- eingeloggt mit dem Nutzerkonto sah man sie nie; eigenes
    Equipment erzeugte eine Vereinbarung mit sich selbst. Ablauf: core/rental_flow.py."""
    method_decorators = {'post': [limiter.shared_limit("40 per day", scope="project_invites", key_func=account_key,
                                                       exempt_when=lambda: not _request_invites())]}
    @jwt_required()
    @require_active_permission()
    def post(self, project_id, pe_id):
        pe = ProjectEquipment.query.filter_by(id=pe_id, project_id=project_id).first()
        if not pe:
            return make_response({"error": "Equipment-Bedarf nicht gefunden"}, 404)
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)
        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)
        # user_id/owner_id aus dem Body werden ignoriert -- wer anfragt, kommt aus dem Login.
        # collection_name (optional): eigener Name fuer diese Anfrage (Sammelbestellung)
        name = clean_text((request.get_json(silent=True) or {}).get('collection_name'))
        collection = None
        if name:
            renter_id = renter_user_id_for(identity)
            collection = (lambda: new_collection(renter_id, name)) if renter_id else None
        result, error = request_project_need(pe, project, identity, collection=collection)
        if error:
            return make_response({"error": error}, 409 if 'schon' in error else 400)
        db.session.commit()
        return make_response(result, 201)

api.add_resource(ProjectEquipmentRequest, "/project/<int:project_id>/equipment/<int:pe_id>/request")

def _project_message(identity, recipient, subject, source, text, *, bell_title, equipment_id=None, project_id=None):
    """Nachricht aus einem Projekt heraus: Gespraech MIT Teilnehmern (sonst unsichtbar, siehe
    core/rental_flow.open_thread) + Glocke. Absender ist immer das Nutzerkonto der Person.
    Gibt None zurueck, wenn Empfaenger:in man selbst ist (eigenes Equipment/eigene Rolle)."""
    sender_user = renter_user_id_for(identity)
    sender = ('user', sender_user) if sender_user else (identity.get('role'), identity.get('id'))
    if recipient in person_keys(sender[0], sender[1]):
        return None
    from core.rental_flow import is_blocked
    if is_blocked(person_keys(*sender), person_keys(*recipient)):   # 2026-10-21: Blockierte bekommen keine Projekt-Anfragen
        return None
    thread = open_thread(subject, source, sender, recipient, text, equipment_id=equipment_id)
    sender_obj = User.query.get(sender[1]) if sender[0] == 'user' else EquipmentOwner.query.get(sender[1])
    name = f'{sender_obj.firstName} {sender_obj.lastName}'.strip() if sender_obj else 'Jemand'
    create_notification(recipient[1], recipient[0], bell_title, f'{name}: {text[:140]}',
                        notif_type='action', action_url=f'/inbox?thread={thread.id}', action_label='Öffnen')
    return thread

# ProjectCrewRequest (/project/<id>/crew/<id>/request) entfernt (2026-10-28, B14, F84): von der Oberflaeche nicht mehr
# benutzt -- Crew kommt ueber Einladungen ins Team (ProjectRoles.jsx / ProjectTeam.jsx).

class ProjectNotifyExtension(Resource):
    """Benachrichtige Kollaborateure über Projektverlängerung"""
    method_decorators = {'post': [limiter.limit("5 per day", key_func=account_key)]}   # schreibt allen Beteiligten

    @jwt_required()
    def post(self, project_id):
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)

        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)

        data = request.get_json() or {}
        notify = data.get('notify', 'all')  # 'all', 'equipment', 'crew', 'none'
        if notify not in ('all', 'equipment', 'crew', 'none'):
            return make_response({"error": "notify: all, equipment, crew oder none"}, 400)
        try:   # Datum pruefen und deutsch schreiben (vorher Freitext direkt in die Nachricht)
            new_end_date = datetime.strptime(str(data.get('new_end_date') or ''), '%Y-%m-%d').strftime('%d.%m.%Y')
        except ValueError:
            return make_response({"error": "Neues Ende bitte als Datum (JJJJ-MM-TT)"}, 400)
        requester_user_id = data.get('user_id')
        requester_owner_id = data.get('owner_id')

        is_requester_self = (
            (identity.get('role') == 'user' and identity.get('id') == requester_user_id and not requester_owner_id) or
            (identity.get('role') == 'owner' and identity.get('id') == requester_owner_id and not requester_user_id)
        )
        if identity.get('role') != 'admin' and not is_requester_self:
            return make_response({"error": "Du kannst nur als du selbst benachrichtigen"}, 403)

        if notify == 'none':
            return make_response({"message": "Keine Benachrichtigungen gesendet"}, 200)

        notified_count = 0

        # Notify equipment collaborators
        if notify in ('all', 'equipment'):
            equipment_needs = ProjectEquipment.query.filter_by(project_id=project_id).filter(
                ProjectEquipment.status.in_(['requested', 'secured'])
            ).all()
            for pe in equipment_needs:
                if not pe.equipment_id:
                    continue
                equipment = Equipment.query.get(pe.equipment_id)
                if not equipment:
                    continue

                msg = (
                    f"Hallo! Das Projekt \"{project.title}\" wurde verlängert "
                    f"bis {new_end_date}. "
                    f"Ist dein Equipment \"{equipment.name}\" weiterhin verfügbar?"
                )
                if _project_message(identity, ('owner', equipment.owner_id), f"Projektverlängerung: \"{project.title}\"",
                                    'equipment', msg, bell_title='📅 Projekt verlängert', equipment_id=equipment.id) is None:
                    continue   # eigenes Equipment: niemandem zu schreiben
                # Status bleibt (2026-10-27): vorher 'extension-pending' -- die Oberflaeche kennt ihn nicht und zeigte
                # gesichertes Equipment und zugesagte Rollen danach als "Gesucht", die Dispo als offene Rollen.
                notified_count += 1

        # Notify crew collaborators
        if notify in ('all', 'crew'):
            crew_needs = ProjectCrew.query.filter_by(project_id=project_id).filter(
                ProjectCrew.status.in_(['requested', 'confirmed'])
            ).all()
            for pc in crew_needs:
                if not pc.user_id and not pc.owner_id:
                    continue

                msg = (
                    f"Hallo! Das Projekt \"{project.title}\" wurde verlängert "
                    f"bis {new_end_date}. "
                    f"Bist du als \"{pc.role_name}\" weiterhin verfügbar?"
                )
                recipient = ('user', pc.user_id) if pc.user_id else ('owner', pc.owner_id)
                if _project_message(identity, recipient, f"Projektverlängerung: \"{project.title}\"",
                                    'profile', msg, bell_title='📅 Projekt verlängert') is None:
                    continue
                notified_count += 1

        db.session.commit()
        return make_response({"message": f"{notified_count} Kollaborateure benachrichtigt", "notified": notified_count}, 200)

api.add_resource(ProjectNotifyExtension, "/project/<int:project_id>/notify-extension")

def _id_list(value, limit=500):
    """Liste von Datensatz-Nummern -- fehlend/null = leere Liste, falsche Form (Text, Zahl, Objekt, Nicht-Nummern im Inhalt, zu lang) = None.
    Vorher gingen null/Text/Objekt direkt in `.in_()` (ArgumentError, 500; Feld-Sonde 6.11.2026)."""
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > limit:
        return None
    ids = [record_id(i) for i in value]
    return None if any(i is None for i in ids) else ids


class ProjectReRequest(Resource):
    """Erneut anfragen: Equipment/Crew aus einem Projekt nochmal anfragen"""
    method_decorators = {'post': [limiter.limit("10 per hour", key_func=account_key)]}

    @jwt_required()
    def post(self, project_id):
        project = Project.query.get(project_id)
        if not project:
            return make_response({"error": "Projekt nicht gefunden"}, 404)

        identity = get_current_user_identity()
        if not can_edit_project(project, identity.get('id'), identity.get('role')):
            return make_response({"error": "Keine Berechtigung für dieses Projekt"}, 403)

        data = request.get_json() or {}
        mode = data.get('mode', 'all')  # 'all' or 'cherry-pick'
        if mode not in ('all', 'cherry-pick'):
            return make_response({"error": "mode: all oder cherry-pick"}, 400)
        equipment_pe_ids, crew_pc_ids = _id_list(data.get('equipment_pe_ids')), _id_list(data.get('crew_pc_ids'))
        if equipment_pe_ids is None or crew_pc_ids is None:
            return make_response({"error": "Bitte Listen von Nummern angeben"}, 400)
        requester_user_id = data.get('user_id')
        requester_owner_id = data.get('owner_id')

        if not requester_user_id and not requester_owner_id:
            return make_response({"error": "user_id oder owner_id erforderlich"}, 400)

        is_requester_self = (
            (identity.get('role') == 'user' and identity.get('id') == requester_user_id and not requester_owner_id) or
            (identity.get('role') == 'owner' and identity.get('id') == requester_owner_id and not requester_user_id)
        )
        if identity.get('role') != 'admin' and not is_requester_self:
            return make_response({"error": "Du kannst nur für dich selbst anfragen"}, 403)

        results = {'equipment_requested': 0, 'crew_requested': 0}

        # Get project dates for context
        project_dates = ProjectDate.query.filter_by(project_id=project_id).order_by(ProjectDate.date).all()
        date_info = ""
        start_date = None
        end_date = None
        if project_dates:
            start_date = project_dates[0].date
            end_date = project_dates[-1].date
            date_info = f" vom {start_date} bis {end_date}"

        # Equipment re-requests — skip already secured items
        if mode == 'all':
            equipment_needs = ProjectEquipment.query.filter_by(project_id=project_id).filter(
                ProjectEquipment.equipment_id.isnot(None),
                ProjectEquipment.status != 'secured'
            ).all()
        else:
            equipment_needs = ProjectEquipment.query.filter(
                ProjectEquipment.id.in_(equipment_pe_ids),
                ProjectEquipment.project_id == project_id,
                ProjectEquipment.equipment_id.isnot(None)
            ).all()

        # EINE Sammelbestellung fuer alle Anfragen dieses Aufrufs (2026-10-06), mit eigenem Namen
        # (Standard: Projektname + Datum). Wird erst angelegt, wenn wirklich angefragt wird.
        collection_name = clean_text(data.get('collection_name')) or \
            f'Projekt „{project.title}“ – {datetime.utcnow().strftime("%d.%m.%Y")}'
        renter_id = renter_user_id_for(identity)
        shared = {}

        def collection():
            if 'cart' not in shared:
                shared['cart'] = new_collection(renter_id, collection_name)
                collection.cart = shared['cart']   # Org-Regeln: diese Sammelbestellung zaehlt als EIN Vorgang
            return shared['cart']

        skipped = []
        for pe in equipment_needs:
            result, error = request_project_need(pe, project, identity, again=True,
                                                 collection=collection if renter_id else None)
            if error:
                skipped.append({'pe_id': pe.id, 'name': pe.equipment.name if pe.equipment else None, 'reason': error})
                continue
            results['equipment_requested'] += 1
        results['equipment_skipped'] = skipped
        results['collection_name'] = shared['cart'].cart_name if 'cart' in shared else None

        # Crew re-requests
        if mode == 'all':
            crew_needs = ProjectCrew.query.filter_by(project_id=project_id).filter(
                db.or_(ProjectCrew.user_id.isnot(None), ProjectCrew.owner_id.isnot(None))
            ).all()
        else:
            crew_needs = ProjectCrew.query.filter(
                ProjectCrew.id.in_(crew_pc_ids),
                ProjectCrew.project_id == project_id,
            ).filter(
                db.or_(ProjectCrew.user_id.isnot(None), ProjectCrew.owner_id.isnot(None))
            ).all()

        for pc in crew_needs:
            if pc.status == 'confirmed':
                continue   # schon zugesagt -- vorher bekam die Person "Ich suche dich erneut" und die Rolle wurde "angefragt"
            msg = (
                f"Hallo! Ich suche dich erneut für die Rolle \"{pc.role_name}\" "
                f"in meinem Projekt \"{project.title}\"{date_info}. "
                f"Bist du verfügbar?"
            )
            recipient = ('user', pc.user_id) if pc.user_id else ('owner', pc.owner_id)
            if _project_message(identity, recipient, f"Erneute Anfrage: {pc.role_name} für \"{project.title}\"",
                                'profile', msg, bell_title='👥 Crew-Anfrage', project_id=project_id) is None:
                continue
            results['crew_requested'] += 1

        try:
            db.session.commit()
        except Exception:  # noqa: BLE001
            db.session.rollback()
            app.logger.exception('Projekt-Anfragen speichern')
            return make_response({"error": "Fehler beim Speichern. Bitte später noch einmal versuchen."}, 500)

        total = results['equipment_requested'] + results['crew_requested']
        return make_response({
            "message": f"{total} Anfragen gesendet",
            **results
        }, 200)

api.add_resource(ProjectReRequest, "/project/<int:project_id>/re-request")
