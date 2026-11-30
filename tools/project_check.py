#!/usr/bin/env python3
"""Projekt-System end-to-end pruefen (Umbau Projekte, CREWKIT_PROJEKTAUFBAU.md Abschnitt 8).

NUR LOKAL. Legt ein Testprojekt an (Ersteller:in Anna = Nutzer 2), prueft Rechte,
Erlaubt-Listen, Bearbeiten/Loeschen aller Projekt-Bestandteile. Aendert Daten -- sichert
die Datenbank deshalb vorher und stellt sie am Ende wieder her.

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/project_check.py
"""
import os
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone

sys.path.insert(0, '.')
if os.environ.get('FLASK_ENV') == 'production' or not os.path.exists('instance/app.db'):
    sys.exit('Nur lokal im Ordner EquipMe/server/ ausfuehren.')
_backup = os.path.join(tempfile.mkdtemp(), 'app_backup.db')
with sqlite3.connect('instance/app.db') as _src, sqlite3.connect(_backup) as _bak:
    _src.backup(_bak)

from app import app  # noqa: E402
from flask_jwt_extended import create_access_token, get_csrf_token  # noqa: E402

results = []


def check(label, cond, detail=''):
    cond = bool(cond)
    results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {detail}'))


def client(kind, pid):
    c = app.test_client()
    h = {}
    if kind:
        with app.app_context():
            tok = create_access_token(identity={'id': pid, 'role': kind, 'is_super_admin': False},
                                      additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
            h = {'X-CSRF-TOKEN': get_csrf_token(tok)}
        c.set_cookie('access_token_cookie', tok)
    return c, h


ANNA = ('user', 2)      # Ersteller:in
LENA = ('user', 6)      # wird Mitglied "Nur lesen"
KIRA = ('user', 7)      # Aussenstehend
try:
    ca, ha = client(*ANNA)
    cl, hl = client(*LENA)
    ck, hk = client(*KIRA)

    print('\n== Schritt 1: Anlegen + Erlaubt-Listen ==')
    r = ca.post('/projects', json={'title': 'Prüfprojekt', 'user_id': 2, 'tagline': 'Ein Test',
                                   'accent_color': 'amber', 'status': 'planning'}, headers=ha)
    check('Projekt anlegen -> 201', r.status_code == 201, (r.status_code, r.json))
    pid = (r.json or {}).get('id')
    check('Aufmacher + Farbe beim Anlegen gespeichert', r.json.get('tagline') == 'Ein Test' and r.json.get('accent_color') == 'amber', r.json)
    r = ca.post('/projects', json={'title': '   ', 'user_id': 2}, headers=ha)
    check('leerer Titel -> 400', r.status_code == 400, r.status_code)
    r = ca.post('/projects', json={'title': 'X', 'user_id': 2, 'status': 'quatsch'}, headers=ha)
    check('ungültiger Status beim Anlegen -> 400', r.status_code == 400, r.status_code)

    r = ca.patch(f'/project/{pid}', json={'title': 'Prüfprojekt 2', 'user_id': 7, 'owner_id': 3,
                                         'created_at': '2000-01-01', 'id': 999, 'genre': 'Kurzfilm'}, headers=ha)
    check('PATCH mit fremden Feldern -> 200', r.status_code == 200, (r.status_code, r.json))
    d = ca.get(f'/project/{pid}').json
    check('Titel/Genre geändert', d.get('title') == 'Prüfprojekt 2' and d.get('genre') == 'Kurzfilm', d.get('title'))
    check('user_id/owner_id/id NICHT übernommen', d.get('user_id') == 2 and not d.get('owner_id') and d.get('id') == pid, (d.get('user_id'), d.get('owner_id')))
    r = ca.patch(f'/project/{pid}', json={'status': 'irgendwas'}, headers=ha)
    check('ungültiger Status -> 400', r.status_code == 400, r.status_code)
    # Stand „In Postproduktion“ (2026-10-28): gültig, zählt als laufendes Projekt; zurück auf Planung
    r = ca.patch(f'/project/{pid}', json={'status': 'post'}, headers=ha)
    check('Stand „post“ (In Postproduktion) erlaubt', r.status_code == 200 and r.json.get('status') == 'post', (r.status_code, r.json))
    from core.collaborators import RUNNING_PROJECT_STATUSES, WORKED_PROJECT_STATUSES
    check('… zählt als laufend (Kollaboration, Nachrichten) und als Zusammenarbeit', 'post' in RUNNING_PROJECT_STATUSES and 'post' in WORKED_PROJECT_STATUSES)
    ca.patch(f'/project/{pid}', json={'status': 'planning'}, headers=ha)
    r = ca.patch(f'/project/{pid}', json={'cover_image': 'https://fremde-seite.example/bild.jpg'}, headers=ha)
    check('fremdes Titelbild -> 400', r.status_code == 400, r.status_code)
    r = ca.patch(f'/project/{pid}', json={'cover_image': '/api/uploads/project/abc123.jpg'}, headers=ha)
    check('eigener Upload als Titelbild -> 200', r.status_code == 200, (r.status_code, r.json))
    r = ca.patch(f'/project/{pid}', json={'cover_image': None}, headers=ha)
    check('Titelbild entfernen -> 200', r.status_code == 200 and not r.json.get('cover_image'), r.json)
    r = ca.patch(f'/project/{pid}', json={'result_video_url': 'javascript:alert(1)'}, headers=ha)
    check('javascript:-Link als Film-Link -> 400', r.status_code == 400, r.status_code)
    r = ck.patch(f'/project/{pid}', json={'title': 'gekapert'}, headers=hk)
    check('Außenstehende dürfen nicht bearbeiten -> 403', r.status_code == 403, r.status_code)

    print('\n== Schritt 1/2: Drehtage, Drehorte, Links ==')
    r = ca.post(f'/project/{pid}/dates', json={'date': '31.12.2026'}, headers=ha)
    check('falsches Datumsformat -> 400 (vorher Absturz)', r.status_code == 400, r.status_code)
    r = ca.post(f'/project/{pid}/dates', json={'date': '2026-12-01', 'label': 'Drehtag 1', 'start_time': '09:00'}, headers=ha)
    check('Drehtag anlegen -> 201', r.status_code == 201, (r.status_code, r.json))
    did = r.json.get('id')
    r = ca.patch(f'/project/{pid}/date/{did}', json={'date': '2026-12-02', 'label': 'Tag A', 'end_time': '18:30'}, headers=ha)
    check('Drehtag bearbeiten -> 200', r.status_code == 200 and r.json.get('label') == 'Tag A' and r.json.get('date') == '2026-12-02', (r.status_code, r.json))
    r = ca.patch(f'/project/{pid}/date/{did}', json={'start_time': '25:00'}, headers=ha)
    check('ungültige Uhrzeit -> 400', r.status_code == 400, r.status_code)
    r = cl.patch(f'/project/{pid}/date/{did}', json={'label': 'x'}, headers=hl)
    check('Nicht-Mitglied darf Drehtag nicht ändern -> 403', r.status_code == 403, r.status_code)

    r = ca.post(f'/project/{pid}/locations', json={'name': 'Rheinufer', 'address': 'Mannesmannufer 1',
                                                   'postal_code': '40213', 'city': 'Düsseldorf'}, headers=ha)
    check('Drehort mit PLZ anlegen -> 201', r.status_code == 201 and r.json.get('postal_code') == '40213', (r.status_code, r.json))
    lid = r.json.get('id')
    r = ca.patch(f'/project/{pid}/location/{lid}', json={'name': 'Rheinwiesen', 'notes': 'Treffpunkt Brücke'}, headers=ha)
    check('Drehort bearbeiten -> 200', r.status_code == 200 and r.json.get('name') == 'Rheinwiesen', (r.status_code, r.json))
    r = ca.patch(f'/project/{pid}/location/{lid}', json={'name': ''}, headers=ha)
    check('Drehort ohne Namen -> 400', r.status_code == 400, r.status_code)

    r = ca.post(f'/project/{pid}/links', json={'url': 'javascript:alert(1)', 'label': 'böse'}, headers=ha)
    check('javascript:-Link -> 400', r.status_code == 400, r.status_code)
    r = ca.post(f'/project/{pid}/links', json={'url': 'https://vimeo.com/123', 'label': 'Teaser', 'link_type': 'vimeo'}, headers=ha)
    check('Link anlegen -> 201', r.status_code == 201, (r.status_code, r.json))
    linkid = r.json.get('id')
    r = ca.patch(f'/project/{pid}/link/{linkid}', json={'label': 'Trailer'}, headers=ha)
    check('Link bearbeiten -> 200', r.status_code == 200 and r.json.get('label') == 'Trailer', (r.status_code, r.json))

    print('\n== Schritt 1: Bedarf/Crew ohne Verschieben in fremde Projekte ==')
    r = ca.post(f'/project/{pid}/crew', json={'role_name': 'Ton'}, headers=ha)
    check('Crew-Position anlegen -> 201', r.status_code in (200, 201), (r.status_code, r.json))
    cid = r.json.get('id')
    r = ca.patch(f'/project/{pid}/crew/{cid}', json={'project_id': 1, 'role_name': 'Tonmeister:in'}, headers=ha)
    d = ca.get(f'/project/{pid}').json
    check('Crew: project_id ignoriert, Rolle geändert', any(c['id'] == cid and c['role_name'] == 'Tonmeister:in' for c in d.get('crew_needs', [])), (r.status_code, r.json))
    r = ca.patch(f'/project/{pid}/crew/{cid}', json={'user_id': 1}, headers=ha)
    check('Crew: Admin-Konto zuweisen -> 400', r.status_code == 400, r.status_code)
    r = ca.post(f'/project/{pid}/equipment', json={'category': 'Kamera', 'description': 'Sony'}, headers=ha)
    check('Equipment-Bedarf anlegen', r.status_code in (200, 201), (r.status_code, r.json))
    eid = r.json.get('id')
    r = ca.patch(f'/project/{pid}/equipment/{eid}', json={'project_id': 1, 'description': 'Sony FX3', 'status': 'secured'}, headers=ha)
    d = ca.get(f'/project/{pid}').json
    check('Bedarf: project_id ignoriert, Beschreibung geändert', any(e['id'] == eid and e['description'] == 'Sony FX3' for e in d.get('equipment_needs', [])), (r.status_code, r.json))
    r = ca.patch(f'/project/{pid}/equipment/{eid}', json={'status': 'quatsch'}, headers=ha)
    check('Bedarf: ungültiger Status -> 400', r.status_code == 400, r.status_code)

    print('\n== Aufgaben ==')
    r = ca.post(f'/project/{pid}/tasks', json={'title': 'Genehmigung', 'assigned_user_id': 7}, headers=ha)
    check('Aufgabe an Nicht-Mitglied -> 400', r.status_code == 400, (r.status_code, r.json))
    r = ca.post(f'/project/{pid}/tasks', json={'title': 'Genehmigung', 'assigned_user_id': 2}, headers=ha)
    check('Aufgabe an Ersteller:in -> 201', r.status_code == 201, (r.status_code, r.json))
    tid = r.json.get('id')
    r = ca.patch(f'/project/{pid}/task/{tid}', json={'title': 'Genehmigung Stadt', 'due_date': '2026-11-30', 'assigned_user_id': None}, headers=ha)
    check('Aufgabe bearbeiten (Titel, Frist, niemand zuständig)', r.status_code == 200 and r.json.get('title') == 'Genehmigung Stadt' and not r.json.get('assigned_name'), (r.status_code, r.json))
    r = ca.patch(f'/project/{pid}/task/{tid}', json={'assigned_user_id': 7}, headers=ha)
    check('Aufgabe nachträglich an Nicht-Mitglied -> 400', r.status_code == 400, r.status_code)
    check('Aufgabe löschen', ca.delete(f'/project/{pid}/task/{tid}', headers=ha).status_code in (200, 204))

    print('\n== Schritt 3: Team-Modell (Einladungen) ==')
    ct, ht = client('user', 5)   # "Test" -- bewirbt sich
    r = ca.post(f'/project/{pid}/members', json={'user_id': 6, 'role_display': 'Ton', 'department': 'ton'}, headers=ha)
    check('Lena einladen -> 201, Status eingeladen', r.status_code == 201 and r.json.get('status') == 'invited', (r.status_code, r.json))
    r = ca.post(f'/project/{pid}/members', json={'user_id': 6}, headers=ha)
    check('doppelt einladen -> 409', r.status_code == 409, r.status_code)
    r = ca.post(f'/project/{pid}/members', json={'user_id': 1}, headers=ha)
    check('Admin-Konto einladen -> 400', r.status_code == 400, r.status_code)
    r = ca.post(f'/project/{pid}/members', json={'user_id': 6, 'department': 'quatsch'}, headers=ha)
    check('ungültiger Bereich -> 400', r.status_code == 400, r.status_code)
    check('Eingeladene sieht Aufgaben NICHT (403)', cl.get(f'/project/{pid}/tasks').status_code == 403)
    inv = cl.get('/my/project-invitations').json or []
    check('Einladung erscheint bei Lena', any(i['project_id'] == pid for i in inv), inv)
    members_for_Kira = ck.get(f'/project/{pid}/members').json or []
    check('Außenstehende sehen Eingeladene nicht', all(m.get('user_id') != 6 for m in members_for_Kira), members_for_Kira)
    members_for_anna = ca.get(f'/project/{pid}/members').json or []
    check('Leitung sieht die Einladung', any(m.get('user_id') == 6 and m.get('status') == 'invited' for m in members_for_anna))
    r = cl.post(f'/project/{pid}/invitation', json={'action': 'accept'}, headers=hl)
    check('Lena nimmt an -> active', r.status_code == 200 and r.json.get('status') == 'active', (r.status_code, r.json))
    check('jetzt sieht Lena die Aufgaben', cl.get(f'/project/{pid}/tasks').status_code == 200)
    check('Lena darf nicht einladen (nur lesen) -> 403', cl.post(f'/project/{pid}/members', json={'user_id': 7}, headers=hl).status_code == 403)
    my = cl.get('/my/projects').json or []
    check('/my/projects zeigt Lena das Projekt (nicht als Erstellerin)', any(p_['id'] == pid and not p_['is_creator'] for p_ in my))
    check('/my/projects ohne Login -> 401', client(None, None)[0].get('/my/projects').status_code == 401)

    r = ca.post(f'/project/{pid}/crew', json={'role_name': 'Hauptrolle', 'kind': 'cast', 'description': 'Mitte 20', 'user_id': 7}, headers=ha)
    check('Cast-Rolle anlegen (Person wird dabei ignoriert)', r.status_code == 201 and r.json.get('kind') == 'cast' and not r.json.get('user_id'), (r.status_code, r.json))
    cast_id = r.json.get('id')
    r = ca.patch(f'/project/{pid}/crew/{cast_id}', json={'user_id': 7}, headers=ha)
    check('Kira der Rolle zuweisen -> angefragt', r.status_code == 200 and r.json.get('status') == 'requested', (r.status_code, r.json))
    inv = ck.get('/my/project-invitations').json or []
    check('Kira hat eine Einladung als Hauptrolle', any(i['project_id'] == pid and i['role_display'] == 'Hauptrolle' for i in inv), inv)
    r = ck.post(f'/project/{pid}/invitation', json={'action': 'decline'}, headers=hk)
    check('Kira lehnt ab', r.status_code == 200 and r.json.get('status') == 'declined', (r.status_code, r.json))
    d = ca.get(f'/project/{pid}').json
    cast = next(c for c in d['crew_needs'] if c['id'] == cast_id)
    check('Rolle ist wieder offen', cast['status'] == 'needed' and not cast.get('user_id'), cast)

    r = ct.post(f'/project/{pid}/applications', json={'project_crew_id': cast_id, 'message': 'Ich spiele gern!'}, headers=ht)
    check('Test bewirbt sich auf die Rolle -> 201', r.status_code == 201, (r.status_code, r.json))
    app_id = r.json.get('id')
    r = ct.post(f'/project/{pid}/applications', json={'project_crew_id': 1}, headers=ht)
    check('Bewerbung auf Rolle eines fremden Projekts -> 404', r.status_code == 404, r.status_code)
    r = ca.patch(f'/project/{pid}/application/{app_id}', json={'status': 'accepted'}, headers=ha)
    check('Bewerbung annehmen -> 200', r.status_code == 200, (r.status_code, r.json))
    members = ca.get(f'/project/{pid}/members').json or []
    test_m = next((m for m in members if m.get('user_id') == 5), None)
    check('Test ist jetzt aktives Mitglied (Cast, Hauptrolle)', test_m and test_m.get('status') == 'active' and test_m.get('department') == 'cast' and test_m.get('role_display') == 'Hauptrolle', test_m)
    check('Test sieht jetzt die Aufgaben', ct.get(f'/project/{pid}/tasks').status_code == 200)

    print('\n== Schritt 3: beide Konten einer Person + "viewer"-Angabe ==')
    v = ca.get(f'/project/{pid}').json.get('viewer') or {}
    check('viewer: Anna = Erstellerin', v.get('permission') == 'creator' and v.get('is_creator'), v)
    v = cl.get(f'/project/{pid}').json.get('viewer') or {}
    check('viewer: Lena = Nur lesen, zugesagt', v.get('permission') == 'collaborator' and v.get('membership_status') == 'active', v)
    v = ck.get(f'/project/{pid}').json.get('viewer') or {}
    check('viewer: Kira = keine Rechte, abgelehnt', v.get('permission') is None and v.get('membership_status') == 'declined', v)
    ca4, ha4 = client('owner', 4)   # Annas Anbieter-Konto (gleiche Person)
    v = ca4.get(f'/project/{pid}').json.get('viewer') or {}
    check('Anna über ihr Anbieter-Konto = weiterhin Erstellerin', v.get('permission') == 'creator', v)
    check('… und darf darüber bearbeiten', ca4.patch(f'/project/{pid}', json={'genre': 'Doku'}, headers=ha4).status_code == 200)
    r = ca.post(f'/project/{pid}/members', json={'owner_id': 5, 'role_display': 'Licht', 'department': 'licht'}, headers=ha)
    check('Kira direkt nach seiner Absage erneut einladen -> 409 (7 Tage Pause, B8)', r.status_code == 409, (r.status_code, r.json))
    with sqlite3.connect('instance/app.db') as raw:   # Zeit vorspulen
        raw.execute("UPDATE project_members SET responded_at = datetime(responded_at, '-8 days') "
                    "WHERE project_id = ? AND status = 'declined'", (pid,))
    r = ca.post(f'/project/{pid}/members', json={'owner_id': 5, 'role_display': 'Licht', 'department': 'licht'}, headers=ha)
    check('Kira erneut einladen (über sein Anbieter-Konto) -> 201', r.status_code == 201, (r.status_code, r.json))
    Kira_mid = (r.json or {}).get('id')
    r = ca.post(f'/project/{pid}/tasks', json={'title': 'Lampen', 'assigned_user_id': 7}, headers=ha)
    check('Aufgabe an nur Eingeladenen -> 400', r.status_code == 400, (r.status_code, r.json))
    r = ck.post(f'/project/{pid}/invitation', json={'action': 'accept'}, headers=hk)
    check('Kira nimmt über sein Nutzer-Konto an', r.status_code == 200 and r.json.get('status') == 'active', (r.status_code, r.json))
    ck5, hk5 = client('owner', 5)
    check('Kira über sein Anbieter-Konto = Mitglied (sieht Aufgaben)', ck5.get(f'/project/{pid}/tasks').status_code == 200)
    r = ca.post(f'/project/{pid}/tasks', json={'title': 'Lampen', 'assigned_owner_id': 5}, headers=ha)
    check('Aufgabe an Kiras Anbieter-Konto -> 201', r.status_code == 201, (r.status_code, r.json))
    r = ca.patch(f'/project/{pid}/members/{Kira_mid}', json={'department': 'kamera', 'permission_level': 'editor'}, headers=ha)
    check('Mitglied: Bereich + Rechte ändern', r.status_code == 200 and r.json.get('department') == 'kamera' and r.json.get('permission_level') == 'editor', (r.status_code, r.json))
    check('ungültiger Bereich beim Ändern -> 400', ca.patch(f'/project/{pid}/members/{Kira_mid}', json={'department': 'quatsch'}, headers=ha).status_code == 400)
    check('zu lange Funktion -> 400', ca.patch(f'/project/{pid}/members/{Kira_mid}', json={'role_display': 'x' * 200}, headers=ha).status_code == 400)
    check('Editor darf Rechte nicht ändern -> 403', ck.patch(f'/project/{pid}/members/{Kira_mid}', json={'permission_level': 'admin'}, headers=hk).status_code == 403)
    check('Editor darf bearbeiten', ck5.patch(f'/project/{pid}', json={'tagline': 'Neu'}, headers=hk5).status_code == 200)
    check('Kira verlässt das Projekt über sein Anbieter-Konto', ck5.delete(f'/project/{pid}/members/{Kira_mid}', headers=hk5).status_code in (200, 204))
    check('danach keine Aufgaben mehr', ck.get(f'/project/{pid}/tasks').status_code == 403)

    print('\n== Schritt 3: Rollen und Einladungen bleiben stimmig ==')
    test_mid = next(m['id'] for m in ca.get(f'/project/{pid}/members').json if m.get('user_id') == 5)
    check('Test aus dem Team entfernen', ca.delete(f'/project/{pid}/members/{test_mid}', headers=ha).status_code in (200, 204))
    cast = next(c for c in ca.get(f'/project/{pid}').json['crew_needs'] if c['id'] == cast_id)
    check('… seine Rolle ist wieder „Gesucht“', cast['status'] == 'needed' and not cast.get('user_id'), cast)
    ca.patch(f'/project/{pid}/crew/{cast_id}', json={'user_id': 7}, headers=ha)
    check('Kira wieder angefragt -> Einladung offen', any(i['project_id'] == pid for i in ck.get('/my/project-invitations').json or []))
    r = ca.patch(f'/project/{pid}/crew/{cast_id}', json={'user_id': None, 'owner_id': None}, headers=ha)
    check('Person aus Rolle nehmen -> Rolle offen', r.status_code == 200 and r.json.get('status') == 'needed', (r.status_code, r.json))
    check('… und Kiras Einladung ist zurückgenommen', not any(i['project_id'] == pid for i in ck.get('/my/project-invitations').json or []))
    ca.patch(f'/project/{pid}/crew/{cast_id}', json={'user_id': 7}, headers=ha)
    check('Rolle löschen, während Kira angefragt ist', ca.delete(f'/project/{pid}/crew/{cast_id}', headers=ha).status_code in (200, 204))
    check('… nimmt seine Einladung ebenfalls zurück', not any(i['project_id'] == pid for i in ck.get('/my/project-invitations').json or []))
    check('Annehmen geht dann nicht mehr -> 404', ck.post(f'/project/{pid}/invitation', json={'action': 'accept'}, headers=hk).status_code == 404)
    r = ca.post(f'/project/{pid}/crew', json={'role_name': 'Maske', 'department': 'kostuem_maske'}, headers=ha)
    mask_id = r.json.get('id')
    ca.patch(f'/project/{pid}/crew/{mask_id}', json={'user_id': 7}, headers=ha)
    r = ca.patch(f'/project/{pid}/crew/{mask_id}', json={'status': 'confirmed'}, headers=ha)
    check('Status „Zugesagt“ von Hand setzen -> 400 (nur per Zusage)', r.status_code == 400, (r.status_code, r.json))
    r = ca.patch(f'/project/{pid}/crew/{mask_id}', json={'status': 'secured'}, headers=ha)
    check('„Extern besetzt“ -> 200, Person entfernt', r.status_code == 200 and r.json.get('status') == 'secured' and not r.json.get('user_id'), (r.status_code, r.json))
    check('… Kiras Einladung zurückgenommen', not any(i['project_id'] == pid for i in ck.get('/my/project-invitations').json or []))

    r = ca.patch(f'/project/{pid}', json={'status': 'completed'}, headers=ha)
    notes = [n['title'] for n in (cl.get('/my/notifications').json or [])]
    check('Abschluss: Team bekommt Verbinden-Vorschlag', r.status_code == 200 and any('abgeschlossen' in t for t in notes), notes[:3])

    print('\n== Schritt 4: öffentlich (Plakat) vs. intern (Team) ==')
    cg, _ = client(None, None)   # Gast ohne Login
    extra_did = ca.post(f'/project/{pid}/dates', json={'date': '2026-12-05'}, headers=ha).json.get('id')
    script = ca.post(f'/project/{pid}/links', json={'url': 'https://example.org/drehbuch.pdf', 'label': 'Drehbuch', 'link_type': 'script'}, headers=ha).json
    check('Drehbuch-Link startet intern, Vimeo-Link öffentlich', script.get('is_public') is False and
          next(l for l in ca.get(f'/project/{pid}').json['links'] if l['id'] == linkid).get('is_public') is True, script)
    for who, c_ in (('Gast', cg), ('Kira (eingeloggt, außen)', ck)):
        d = c_.get(f'/project/{pid}').json
        check(f'{who}: Plakat-Ansicht', (d.get('viewer') or {}).get('view') == 'public', d.get('viewer'))
        check(f'{who}: keine genauen Drehtage, aber Monat + Anzahl', d.get('dates') == [] and d['date_summary']['count'] == 2 and d['date_summary']['first_month'] == '2026-12', d.get('date_summary'))
        check(f'{who}: keine Drehorte, nur Stadt', d.get('locations') == [] and d['location_summary']['cities'] == ['Düsseldorf'], d.get('location_summary'))
        check(f'{who}: nur öffentliche Links', [l['label'] for l in d.get('links', [])] == ['Trailer'], d.get('links'))
        check(f'{who}: keine Geräte-Zuordnung', all(e.get('equipment') is None and e.get('equipment_id') is None for e in d.get('equipment_needs', [])))
        check(f'{who}: Link-Liste gefiltert', [l['label'] for l in c_.get(f'/project/{pid}/links').json] == ['Trailer'])
    d = cl.get(f'/project/{pid}').json
    check('Lena (Team): Team-Ansicht mit Drehtagen, Drehorten, allen Links', d['viewer']['view'] == 'team' and len(d['dates']) == 2 and len(d['locations']) == 1 and len(d['links']) == 2, (d['viewer'], len(d['dates']), len(d['links'])))

    r = ca.post(f'/project/{pid}/images', json={'image_url': 'https://fremde-seite.example/x.jpg'}, headers=ha)
    check('Galerie: fremde Bild-Adresse -> 400', r.status_code == 400, r.status_code)
    r = ca.post(f'/project/{pid}/images', json={'image_url': '/api/uploads/project/lageplan1.png', 'caption': 'Lageplan'}, headers=ha)
    check('Galerie: eigenes Bild mit Unterschrift, startet „nur Team“', r.status_code == 201 and r.json.get('caption') == 'Lageplan' and r.json.get('is_public') is False, (r.status_code, r.json))
    img_id = r.json.get('id')
    check('Gast sieht internes Bild nicht', all(i['id'] != img_id for i in cg.get(f'/project/{pid}/images').json))
    check('Lena (Team) sieht es', any(i['id'] == img_id for i in cl.get(f'/project/{pid}/images').json))
    r = ca.patch(f'/project/{pid}/image/{img_id}', json={'caption': 'Behind the Scenes', 'is_public': True, 'image_url': 'https://boese.example/x.jpg'}, headers=ha)
    check('Unterschrift ändern + öffentlich schalten (Bild-Adresse bleibt)', r.status_code == 200 and r.json.get('caption') == 'Behind the Scenes' and r.json.get('image_url') == '/api/uploads/project/lageplan1.png', (r.status_code, r.json))
    check('jetzt sieht der Gast es mit Unterschrift', any(i['id'] == img_id and i['caption'] == 'Behind the Scenes' for i in cg.get(f'/project/{pid}').json['images']))
    check('Nur-lesen darf Bild nicht ändern -> 403', cl.patch(f'/project/{pid}/image/{img_id}', json={'caption': 'x'}, headers=hl).status_code == 403)

    print('\n== Schritt 4: Verstecken / Veröffentlichen ==')
    lena_mid = next(m['id'] for m in ca.get(f'/project/{pid}/members').json if m.get('user_id') == 6)
    ca.patch(f'/project/{pid}/members/{lena_mid}', json={'permission_level': 'editor'}, headers=ha)
    check('Editor darf nicht verstecken -> 403', cl.patch(f'/project/{pid}', json={'is_published': False}, headers=hl).status_code == 403)
    check('Editor darf Inhalte trotzdem ändern', cl.patch(f'/project/{pid}', json={'tagline': 'Von Lena'}, headers=hl).status_code == 200)
    r = ca.patch(f'/project/{pid}', json={'is_published': False}, headers=ha)
    check('Admin versteckt das Projekt', r.status_code == 200 and r.json.get('is_published') is False, (r.status_code, r.json and r.json.get('is_published')))
    check('Gast: verstecktes Projekt -> 404', cg.get(f'/project/{pid}').status_code == 404)
    check('Kira: verstecktes Projekt -> 404', ck.get(f'/project/{pid}').status_code == 404)
    check('… und nicht in der Projektliste', all(p_['id'] != pid for p_ in ck.get('/projects?per_page=60').json['items']))
    check('… auch Unter-Seiten gesperrt (Kommentare, Bilder)', ck.get(f'/project/{pid}/comments').status_code == 404 and cg.get(f'/project/{pid}/images').status_code == 404)
    check('Team sieht es weiterhin (auch in der Liste)', cl.get(f'/project/{pid}').status_code == 200 and any(p_['id'] == pid for p_ in cl.get('/projects?per_page=60').json['items']))
    ca.post(f'/project/{pid}/members', json={'user_id': 7, 'role_display': 'Licht'}, headers=ha)
    d = ck.get(f'/project/{pid}').json or {}
    check('Eingeladener Kira sieht verstecktes Projekt als Plakat (zum Entscheiden)', (d.get('viewer') or {}).get('view') == 'public' and d.get('dates') == [], d.get('viewer'))
    check('… aber nicht in der öffentlichen Liste', all(p_['id'] != pid for p_ in ck.get('/projects?per_page=60').json['items']))
    # Seiten (2026-10-29, GESAMTPRUEFUNG F84): Liste kommt seitenweise, Summe und Seiten passen zusammen
    full = cl.get('/projects?per_page=60').json
    ids, page_no = [], 1
    while True:
        chunk = cl.get(f'/projects?per_page=2&page={page_no}').json
        if not chunk['items']:
            break
        ids += [p_['id'] for p_ in chunk['items']]
        page_no += 1
    check('Projekt-Liste in Seiten zu je 2: alle da, keins doppelt, gleiche Reihenfolge', ids == [p_['id'] for p_ in full['items']]
          and len(ids) == full['total'], (len(ids), full['total']))
    check('per_page hoechstens 60', cl.get('/projects?per_page=999').json['per_page'] == 60)
    ca.patch(f'/project/{pid}', json={'is_published': True, 'privacy': 'private'}, headers=ha)
    check('Privates Projekt: Eingeladener sieht es trotzdem', ck.get(f'/project/{pid}').status_code == 200)
    check('Privates Projekt: Gast nicht', cg.get(f'/project/{pid}').status_code == 404)
    ck.post(f'/project/{pid}/invitation', json={'action': 'decline'}, headers=hk)
    check('nach Absage: Kira sieht das private Projekt nicht mehr', ck.get(f'/project/{pid}').status_code == 404)
    ca.patch(f'/project/{pid}', json={'privacy': 'public'}, headers=ha)

    print('\n== Schritt 4: Kopieren ==')
    check('Außenstehende dürfen nicht kopieren -> 403', ck.post(f'/project/{pid}/copy', headers=hk).status_code == 403)
    r = ca.post(f'/project/{pid}/copy', headers=ha)
    check('Kopie anlegen -> 201', r.status_code == 201, (r.status_code, r.json))
    cp = r.json or {}
    copy_id = cp.get('id')
    check('Kopie startet versteckt + „Kopie von …“', cp.get('is_published') is False and cp.get('title', '').startswith('Kopie von') and cp.get('copied_from_id') == pid, (cp.get('is_published'), cp.get('title')))
    check('Kopie: nur Anna im Team, keine Drehtage', [m.get('user_id') for m in cp.get('members', [])] == [2] and cp.get('dates') == [], (cp.get('members'), cp.get('dates')))
    check('Kopie: Rollen offen, ohne Personen', cp.get('crew_needs') and all(c['status'] == 'needed' and not c.get('user_id') and not c.get('owner_id') for c in cp['crew_needs']), cp.get('crew_needs'))
    check('Kopie: Drehorte + Links übernommen, Galerie nicht', len(cp.get('locations', [])) == 1 and len(cp.get('links', [])) == 2 and cp.get('images') == [], (len(cp.get('locations', [])), len(cp.get('links', []))))
    tasks_copy = ca.get(f'/project/{copy_id}/tasks').json or []
    check('Kopie: Aufgaben wieder offen, niemand zuständig', tasks_copy and all(not t['is_done'] and not t.get('assigned_name') for t in tasks_copy), tasks_copy)
    check('Lena (Team im Original) sieht die versteckte Kopie nicht', cl.get(f'/project/{copy_id}').status_code == 404)
    check('Kopie löschen', ca.delete(f'/project/{copy_id}', headers=ha).status_code in (200, 204))

    print('\n== Schritt 5: Team-Chat ==')
    ct, ht = client('user', 5)
    ca.post(f'/project/{pid}/members', json={'user_id': 5, 'department': 'ton', 'role_display': 'Tonangel'}, headers=ha)
    ct.post(f'/project/{pid}/invitation', json={'action': 'accept'}, headers=ht)
    check('Gast ohne Login: Chat -> 401', cg.get(f'/project/{pid}/channels').status_code == 401)
    check('Außenstehender Kira: Chat -> 403', ck.get(f'/project/{pid}/channels').status_code == 403)
    cadm, hadm = client('admin', 1)
    check('Plattform-Admin liest NICHT mit -> 403', cadm.get(f'/project/{pid}/channels').status_code == 403)
    r = ca.get(f'/project/{pid}/channels')
    general = next((c for c in (r.json or {}).get('channels', []) if c['is_general']), None)
    check('Kanal „Alle“ entsteht automatisch, Anna darf verwalten', r.status_code == 200 and general and r.json['can_manage'], r.json)
    r = ct.get(f'/project/{pid}/channels')
    check('Test („Nur lesen“): sieht „Alle“, darf nicht verwalten', r.status_code == 200 and not r.json['can_manage'] and [c['name'] for c in r.json['channels']] == ['Alle'], r.json)
    check('Nur-lesen darf keinen Kanal anlegen -> 403', ct.post(f'/project/{pid}/channels', json={'name': 'Spam'}, headers=ht).status_code == 403)
    r = cl.post(f'/project/{pid}/channels', json={'name': '#Ton', 'department': 'ton'}, headers=hl)
    ton = r.json or {}
    check('Editorin Lena legt Department-Kanal an -> Ton-Leute automatisch drin', r.status_code == 201 and ton.get('name') == 'Ton' and {m.get('user_id') for m in ton.get('members', [])} == {5, 6}, (r.status_code, r.json))
    r = ca.post(f'/project/{pid}/channels', json={'name': 'Regie intern'}, headers=ha)
    regie = r.json or {}
    check('Anna legt „Regie intern“ an (nur sie drin)', r.status_code == 201 and [m.get('user_id') for m in regie.get('members', [])] == [2], r.json)
    check('ungültiger Bereich -> 400', ca.post(f'/project/{pid}/channels', json={'name': 'X', 'department': 'quatsch'}, headers=ha).status_code == 400)
    names = [c['name'] for c in ct.get(f'/project/{pid}/channels').json['channels']]
    check('Test sieht „Alle“ + „Ton“, aber nicht „Regie intern“', names == ['Alle', 'Ton'], names)
    check('Test kann „Regie intern“ nicht lesen -> 404', ct.get(f'/project/{pid}/channel/{regie["id"]}/messages').status_code == 404)
    check('Editorin Lena sieht alle Kanäle ein', cl.get(f'/project/{pid}/channel/{regie["id"]}/messages').status_code == 200)
    r = ct.post(f'/project/{pid}/channel/{general["id"]}/messages', json={'content': 'Hallo Team, Tonangel ist da!'}, headers=ht)
    msg_id = (r.json or {}).get('id')
    check('Test schreibt in „Alle“', r.status_code == 201 and r.json.get('mine'), (r.status_code, r.json))
    check('leere Nachricht -> 400', ct.post(f'/project/{pid}/channel/{general["id"]}/messages', json={'content': '  '}, headers=ht).status_code == 400)
    check('zu lange Nachricht -> 400', ct.post(f'/project/{pid}/channel/{general["id"]}/messages', json={'content': 'x' * 2001}, headers=ht).status_code == 400)
    with sqlite3.connect('instance/app.db') as raw:
        stored = raw.execute('select content from project_chat_messages where id=?', (msg_id,)).fetchone()
    check('Nachricht liegt verschlüsselt in der Datenbank', stored and 'Tonangel' not in (stored[0] or ''), stored)
    unread = next(c['unread'] for c in ca.get(f'/project/{pid}/channels').json['channels'] if c['is_general'])
    check('Anna: 1 ungelesen in „Alle“', unread == 1, unread)
    my = next(p_ for p_ in cl.get('/my/projects').json if p_['id'] == pid)
    check('Lena: „Meine Projekte“ zeigt ungelesene Chat-Nachrichten', my.get('chat_unread', 0) >= 1, my.get('chat_unread'))
    r = ca.get(f'/project/{pid}/channel/{general["id"]}/messages')
    check('Anna liest -> Nachricht mit Name, danach 0 ungelesen', r.status_code == 200 and r.json['messages'][-1]['author_name'].startswith('Test') and
          next(c['unread'] for c in ca.get(f'/project/{pid}/channels').json['channels'] if c['is_general']) == 0, r.json)
    r = ca.get(f'/project/{pid}/channel/{general["id"]}/messages?after={msg_id}')
    check('Nachladen „nach ID“ liefert nur Neues', r.status_code == 200 and r.json['messages'] == [], r.json)
    check('Test darf Annas Kanal nicht schließen -> 403', ct.patch(f'/project/{pid}/channel/{ton["id"]}', json={'is_closed': True}, headers=ht).status_code == 403)
    check('„Alle“ lässt sich nicht schließen -> 400', ca.patch(f'/project/{pid}/channel/{general["id"]}', json={'is_closed': True}, headers=ha).status_code == 400)
    r = ca.patch(f'/project/{pid}/channel/{ton["id"]}', json={'is_closed': True, 'name': 'Ton (Archiv)'}, headers=ha)
    check('Anna schließt + benennt „Ton“ um', r.status_code == 200 and r.json['is_closed'] and r.json['name'] == 'Ton (Archiv)', r.json)
    check('geschlossener Kanal: schreiben -> 403', ct.post(f'/project/{pid}/channel/{ton["id"]}/messages', json={'content': 'hi'}, headers=ht).status_code == 403)
    check('… lesen geht weiter', ct.get(f'/project/{pid}/channel/{ton["id"]}/messages').status_code == 200)
    check('Kira (nicht im Team) in Kanal aufnehmen -> 400', ca.post(f'/project/{pid}/channel/{regie["id"]}/members', json={'user_id': 7}, headers=ha).status_code == 400)
    r = ca.post(f'/project/{pid}/channel/{regie["id"]}/members', json={'user_id': 5}, headers=ha)
    check('Test in „Regie intern“ aufnehmen -> sieht ihn jetzt', r.status_code == 201 and ct.get(f'/project/{pid}/channel/{regie["id"]}/messages').status_code == 200, (r.status_code, r.json))
    anna_msg = ca.post(f'/project/{pid}/channel/{general["id"]}/messages', json={'content': 'Dreh am Samstag'}, headers=ha).json['id']
    check('Test darf Annas Nachricht nicht löschen -> 403', ct.delete(f'/project/{pid}/chat-message/{anna_msg}', headers=ht).status_code == 403)
    check('Test löscht eigene Nachricht', ct.delete(f'/project/{pid}/chat-message/{msg_id}', headers=ht).status_code == 204)
    gone = next(m for m in ca.get(f'/project/{pid}/channel/{general["id"]}/messages').json['messages'] if m['id'] == msg_id)
    check('… Inhalt weg, Platzhalter bleibt', gone['deleted'] and gone['content'] is None, gone)
    test_mid = next(m['id'] for m in ca.get(f'/project/{pid}/members').json if m.get('user_id') == 5)
    ca.delete(f'/project/{pid}/members/{test_mid}', headers=ha)
    check('Test aus dem Team -> kein Chat-Zugang mehr', ct.get(f'/project/{pid}/channels').status_code == 403)
    regie_now = next(c for c in ca.get(f'/project/{pid}/channels').json['channels'] if c['id'] == regie['id'])
    check('… und aus den Kanal-Mitgliedern entfernt', all(m.get('user_id') != 5 for m in regie_now.get('members', [])), regie_now)

    print('\n== Schritt 6: Gilden-Abzeichen ==')
    def guild_of(c_, uid):
        return {b['key']: b for b in (c_.get(f'/user/{uid}').json or {}).get('guild', {}).get('badges', [])}
    g = guild_of(ck, 2)
    check('Profil enthält 8 Gilden (auch für andere sichtbar)', len(g) == 8, list(g))
    check('Rang passt zu den Schwellen (Novize..Meister)', all(b['rank'] == sum(1 for t in b['thresholds'] if b['value'] >= t) for b in g.values()), g)
    check('Beta-Pionier als Sonderabzeichen', any(s['key'] == 'beta' for s in ck.get('/user/2').json['guild']['special']))
    before_set = guild_of(ca, 6)['set']['value']
    lena_mid = next(m['id'] for m in ca.get(f'/project/{pid}/members').json if m.get('user_id') == 6)
    cl.delete(f'/project/{pid}/members/{lena_mid}', headers=hl)
    check('Austritt: Lenas Set-Erfahrung sinkt automatisch um 1', guild_of(ca, 6)['set']['value'] == before_set - 1, (before_set, guild_of(ca, 6)['set']))
    before_prem = guild_of(ca, 2)['premiere']['value']
    ca.patch(f'/project/{pid}', json={'result_description': 'Premiere im Kino um die Ecke'}, headers=ha)
    check('Abgeschlossenes Projekt mit Ergebnis -> Premiere +1', guild_of(ca, 2)['premiere']['value'] == before_prem + 1, guild_of(ca, 2)['premiere'])
    before_act = guild_of(ca, 2)['dauerbrenner']['value']
    ca.post(f'/project/{pid}/comments', json={'content': 'Danke an alle!'}, headers=ha)
    check('Kommentar zählt als Beitrag (Dauerbrenner +1)', guild_of(ca, 2)['dauerbrenner']['value'] == before_act + 1, guild_of(ca, 2)['dauerbrenner'])

    print('\n== Löschen ==')
    check('Drehtag löschen', ca.delete(f'/project/{pid}/date/{did}', headers=ha).status_code in (200, 204))
    ca.delete(f'/project/{pid}/date/{extra_did}', headers=ha)
    check('Drehort löschen', ca.delete(f'/project/{pid}/location/{lid}', headers=ha).status_code in (200, 204))
    check('Link löschen', ca.delete(f'/project/{pid}/link/{linkid}', headers=ha).status_code in (200, 204))
    d = ca.get(f'/project/{pid}').json
    check('alles weg', not d.get('dates') and not d.get('locations'), (d.get('dates'), d.get('locations')))

    print('\n== B8 (2026-10-27): Bedarf, Bewerbungen, Verlängerung, Aufgaben, Sperre, Löschen ==')
    r = ca.post(f'/project/{pid}/equipment', json={'equipment_id': 14, 'status': 'secured'}, headers=ha)
    check('Fremde Anzeige als "gesichert" -> angelegt als "gesucht"', r.status_code == 201 and r.json.get('status') == 'needed', (r.status_code, r.json))
    foreign_pe = r.json.get('id')
    r = ca.post(f'/project/{pid}/equipment', json={'equipment_id': 11, 'status': 'secured'}, headers=ha)
    check('Eigene Anzeige (Anbieter-Konto) als "gesichert" -> gesichert', r.status_code == 201 and r.json.get('status') == 'secured', (r.status_code, r.json))
    r = ca.post(f'/project/{pid}/equipment', json={'description': 'Dolly', 'status': 'requested'}, headers=ha)
    check('Status "angefragt" von Hand -> "gesucht"', r.status_code == 201 and r.json.get('status') == 'needed', r.json)
    check('Beschreibung 600 Zeichen -> 400', ca.post(f'/project/{pid}/equipment', json={'description': 'x' * 600}, headers=ha).status_code == 400)
    check('Anzeigen-Nummer als Text -> 400', ca.post(f'/project/{pid}/equipment', json={'equipment_id': 'abc'}, headers=ha).status_code == 400)
    with sqlite3.connect('instance/app.db') as raw:
        raw.execute('UPDATE equipments SET is_active = 0 WHERE id = 13')
    r = ca.post(f'/project/{pid}/equipment', json={'equipment_id': 13}, headers=ha)
    check('Unveröffentlichte fremde Anzeige -> 400', r.status_code == 400, (r.status_code, r.json))
    r = ca.patch(f'/project/{pid}/equipment/{foreign_pe}', json={'equipment_id': 13}, headers=ha)
    check('… auch beim Ändern -> 400', r.status_code == 400, (r.status_code, r.json))

    r = ca.post(f'/project/{pid}/crew', json={'role_name': 'Kamera-Assistenz'}, headers=ha)
    crew_id = r.json.get('id')
    check('Bewerbung mit fremder Anzeige als Angebot -> 400',
          ck.post(f'/project/{pid}/applications', json={'project_equipment_id': foreign_pe, 'offered_equipment_id': 14}, headers=hk).status_code == 400)
    check('Bewerbung mit 1500 Zeichen -> 400',
          ck.post(f'/project/{pid}/applications', json={'project_crew_id': crew_id, 'message': 'x' * 1500}, headers=hk).status_code == 400)
    r = ck.post(f'/project/{pid}/applications', json={'project_crew_id': crew_id, 'message': 'Ich kann das'}, headers=hk)
    check('Bewerbung auf offene Rolle -> 201', r.status_code == 201, (r.status_code, r.json))
    app_id = r.json.get('id')
    r = ca.patch(f'/project/{pid}/application/{app_id}', json={'status': 'accepted'}, headers=ha)
    check('Annehmen -> 200', r.status_code == 200, r.json)
    r = ca.patch(f'/project/{pid}/application/{app_id}', json={'status': 'declined'}, headers=ha)
    check('Zweite Entscheidung -> 409', r.status_code == 409, r.status_code)
    r = cl.post(f'/project/{pid}/applications', json={'project_crew_id': crew_id}, headers=hl)
    check('Bewerbung auf besetzte Rolle -> 409', r.status_code == 409, (r.status_code, r.json))

    r = ca.post(f'/project/{pid}/notify-extension', json={'notify': 'all', 'new_end_date': 'irgendwann', 'user_id': 2}, headers=ha)
    check('Verlängerung mit Freitext-Datum -> 400', r.status_code == 400, r.status_code)
    r = ca.post(f'/project/{pid}/notify-extension', json={'notify': 'all', 'new_end_date': '2026-12-24', 'user_id': 2}, headers=ha)
    d = ca.get(f'/project/{pid}').json
    crew_now = next((c for c in d.get('crew_needs') or [] if c['id'] == crew_id), {})
    check('Verlängerung: zugesagte Rolle bleibt "bestätigt"', r.status_code == 200 and crew_now.get('status') == 'confirmed', (r.status_code, crew_now.get('status')))

    check('Aufgabe mit Zahl als Titel -> 400 (vorher 500)', ca.post(f'/project/{pid}/tasks', json={'title': 123}, headers=ha).status_code == 400)
    check('Aufgabe mit 3000 Zeichen Notiz -> 400', ca.post(f'/project/{pid}/tasks', json={'title': 'X', 'notes': 'n' * 3000}, headers=ha).status_code == 400)

    with sqlite3.connect('instance/app.db') as raw:
        raw.execute('UPDATE users SET is_activity_restricted = 1 WHERE id = 7')
    r = ck.post('/projects', json={'title': 'Trotz Sperre', 'user_id': 7}, headers=hk)
    check('Aktivitäts-Sperre: Projekt anlegen -> 403', r.status_code == 403, (r.status_code, r.json))
    with sqlite3.connect('instance/app.db') as raw:
        raw.execute('UPDATE users SET is_activity_restricted = 0 WHERE id = 7')

    # Löschen ohne Reste: Ausgabe + eigener Sperrtag am Projekt
    r = ca.post(f'/project/{pid}/expenses', json={'title': 'Pizza', 'amount_cents': 2400, 'split_among': ['user:2']}, headers=ha)
    check('Ausgabe eintragen -> 201', r.status_code == 201, (r.status_code, r.json))
    with sqlite3.connect('instance/app.db') as raw:
        raw.execute("INSERT INTO equipment_blocked_dates (equipment_id, date, reason) VALUES (11, date('now','+40 day'), ?)",
                    (f'Eigenes Projekt „Alter Titel“ (#{pid})',))
    r = cl.delete(f'/project/{pid}', headers=hl)
    check('Löschen durch Nicht-Erstellerin -> 403', r.status_code == 403, r.status_code)
    r = ca.delete(f'/project/{pid}', headers=ha)
    check('Löschen durch Erstellerin -> 204', r.status_code == 204, r.status_code)
    with sqlite3.connect('instance/app.db') as raw:
        row = raw.execute('SELECT status, title, is_published FROM projects WHERE id = ?', (pid,)).fetchone()
        n_exp = raw.execute('SELECT count(*) FROM project_expenses WHERE project_id = ?', (pid,)).fetchone()[0]
        n_blk = raw.execute('SELECT count(*) FROM equipment_blocked_dates WHERE reason LIKE ?', (f'%(#{pid})',)).fetchone()[0]
        n_mem = raw.execute('SELECT count(*) FROM project_members WHERE project_id = ?', (pid,)).fetchone()[0]
    check('Platzhalter bleibt (Nummer wird nie neu vergeben)', row and row[0] == 'deleted' and not row[2], row)
    check('Ausgaben, Sperrtage (auch nach Umbenennung), Mitglieder weg', (n_exp, n_blk, n_mem) == (0, 0, 0), (n_exp, n_blk, n_mem))
    check('Gelöschtes Projekt -> 404 und nicht in Listen', ca.get(f'/project/{pid}').status_code == 404
          and all(p['id'] != pid for p in (ca.get('/projects?per_page=60').json or {}).get('items', []) + (ca.get('/my/projects').json or [])))
    r = ca.post('/projects', json={'title': 'Danach', 'user_id': 2}, headers=ha)
    check('Neues Projekt bekommt eine neue Nummer', r.status_code == 201 and r.json.get('id') != pid, (r.json or {}).get('id'))
finally:
    with sqlite3.connect(_backup) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)
    print('Lokale Datenbank wieder auf den Stand vor dem Test zurueckgesetzt.')

print(f"\n{sum(results)}/{len(results)} bestanden")
sys.exit(0 if all(results) else 1)
