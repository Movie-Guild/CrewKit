#!/usr/bin/env python3
"""Private Nachrichten, Meldungen, Blockieren, Nachrichtenanfragen end-to-end pruefen
(Moderations-Konzept 2026-10-05, CREWKIT_PROJEKTAUFBAU.md Abschnitt 9).

NUR LOKAL. Aendert Daten -- sichert die Datenbank vorher und stellt sie am Ende wieder her.

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/messaging_check.py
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
from config import limiter  # noqa: E402
from flask_jwt_extended import create_access_token, get_csrf_token  # noqa: E402

limiter.enabled = False   # der Test schickt absichtlich viele Meldungen schnell hintereinander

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
            tok = create_access_token(identity={'id': pid, 'role': kind, 'is_super_admin': kind == 'admin'},
                                      additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
            h = {'X-CSRF-TOKEN': get_csrf_token(tok)}
        c.set_cookie('access_token_cookie', tok)
    return c, h


def start(c_, h_, rid, rtype, content, source='profile', equipment_id=None):
    return c_.post('/thread/start', json={'recipient_id': rid, 'recipient_type': rtype, 'content': content,
                                          'source': source, 'equipment_id': equipment_id}, headers=h_)


try:
    ca, ha = client('user', 2)    # Anna
    cl, hl = client('user', 6)    # Lena
    ck, hk = client('user', 7)    # Kira (Aussenstehender)
    cadm, hadm = client('admin', 1)

    print('\n== Sicherheit: private Nachrichten ==')
    r = start(ca, ha, 6, 'user', 'Hallo Lena, Lust auf einen Kurzfilm?')
    check('Anna schreibt Lena -> 201', r.status_code == 201, (r.status_code, r.json))
    tid = (r.json or {}).get('thread_id')
    check('alter Weg POST /messages ist weg (konnte in fremde Gespräche schreiben)',
          ck.post('/messages', json={'thread_id': tid, 'sender_id': 7, 'user_type': 'user', 'recipient_id': 6,
                                     'content': 'eingeschleust', 'context_id': None, 'message_status': 'x'}, headers=hk).status_code in (404, 405))
    check('Außenstehender Kira liest das Gespräch nicht -> 403', ck.get(f'/thread/{tid}').status_code == 403)
    check('Plattform-Admin liest fremdes Gespräch NICHT -> 403', cadm.get(f'/thread/{tid}').status_code == 403)
    msg_id = ca.get(f'/thread/{tid}').json['messages'][0]['id']
    check('Admin liest fremde Einzelnachricht NICHT -> 403', cadm.get(f'/message/{msg_id}').status_code == 403)
    check('Admin liest fremdes Postfach NICHT -> 403', cadm.get('/thread/user/2').status_code == 403)
    check('Admin liest sein eigenes Postfach -> 200', cadm.get('/thread/user/1').status_code == 200)
    check('Nutzerin liest den alten Postfach-Weg nicht (lieferte entfernte Nachrichten im Klartext) -> 403',
          cl.get('/thread/user/6').status_code == 403)
    check('Nachricht bearbeiten (PATCH, setzte jedes Feld) ist weg', ca.patch(f'/message/{msg_id}', json={'thread_id': 1}, headers=ha).status_code == 405)
    check('Admin löscht fremde Nachricht nicht direkt -> 403', cadm.delete(f'/message/{msg_id}', headers=hadm).status_code == 403)
    check('zu lange Nachricht -> 400', start(ca, ha, 6, 'user', 'x' * 5001).status_code == 400)

    print('\n== Admin-Nachrichten erscheinen und sind beantwortbar ==')
    r = cadm.post('/admin/message', json={'recipient_id': 6, 'recipient_type': 'user', 'subject': 'Frage zur Anzeige', 'content': 'Hallo Lena, kurze Rückfrage.'}, headers=hadm)
    check('Admin schreibt Lena -> 201', r.status_code == 201, (r.status_code, r.json))
    admin_tid = (r.json or {}).get('thread_id')
    mine = {t['thread_id']: t for t in cl.get('/my/threads').json}
    check('Lena sieht die Admin-Nachricht in ihrer Liste (fehlte vorher)', admin_tid in mine, list(mine))
    check('… mit Admin als Gesprächspartner:in', (mine.get(admin_tid) or {}).get('partner', {}).get('type') == 'admin', mine.get(admin_tid))
    r = start(cl, hl, 1, 'admin', 'Danke, ist erledigt!', source='admin')
    check('Lena antwortet im selben Gespräch', r.status_code == 201 and r.json.get('thread_id') == admin_tid, (r.status_code, r.json))
    check('Admin liest das eigene Gespräch', cadm.get(f'/thread/{admin_tid}').status_code == 200)
    check('Admin-Konto nur echt: Nicht-Admin als "admin" anschreiben -> 404', start(cl, hl, 2, 'admin', 'hi', source='admin').status_code == 404)
    # Altbestand: Admin-Gespraech 1 (lokale Testdaten) hatte nur Postfach-Eintraege, keine Teilnehmer
    with sqlite3.connect('instance/app.db') as raw:
        legacy = raw.execute("select t.id from threads t where t.source='admin' and not exists "
                             "(select 1 from thread_participants p where p.thread_id=t.id) "
                             "and exists (select 1 from user_inboxes u where u.thread_id=t.id and u.user_id=2)").fetchone()
    if legacy:
        mine = {t['thread_id']: t for t in ca.get('/my/threads').json}
        check('Alte Admin-Nachricht ohne Teilnehmer wird beim Öffnen des Postfachs repariert', legacy[0] in mine and mine[legacy[0]]['partner']['type'] == 'admin', mine.get(legacy[0]))

    print('\n== Nachrichtenanfragen (nur Direktnachrichten von Fremden) ==')
    # Seit 2026-10-05 gibt es EINEN Chat pro Personen-Paar. Damit die Testpersonen sich
    # wirklich "nicht kennen", alte Chats zwischen ihnen aus der lokalen Test-DB entfernen
    # (die DB wird am Ende ohnehin zurueckgesetzt).
    with app.app_context():
        from config import db as _db
        from core.collaborators import person_keys as _pk
        from core.thread_access import pair_thread as _pair
        for a, b in ((('user', 7), ('user', 6)), (('user', 7), ('user', 2)), (('owner', 1), ('user', 6))):
            while True:
                t, _, _ = _pair(_pk(*a), _pk(*b))
                if t is None:
                    break
                _db.session.delete(t)
                _db.session.commit()
    cm, hm = client('owner', 1)   # Max (Anbieter-Konto) -- teilt mit Lena kein Projekt
    summary = {t['thread_id']: t for t in ca.get('/my/threads').json}[tid]
    check('Anna + Lena kennen sich (gemeinsames Projekt) -> keine Anfrage', summary['request'] is None, summary)
    before = len([n for n in cl.get('/my/notifications').json if 'Nachrichtenanfrage' in n['title']])
    r = start(ck, hk, 6, 'user', 'Hi Lena, wir kennen uns noch nicht …')
    Kira_tid = (r.json or {}).get('thread_id')
    check('Kira (fremd) schreibt Lena -> Anfrage „ausgehend“', r.status_code == 201 and r.json['request'] == 'outgoing', (r.status_code, r.json))
    lena_view = {t['thread_id']: t for t in cl.get('/my/threads').json}.get(Kira_tid, {})
    check('… bei Lena „eingehende Anfrage“', lena_view.get('request') == 'incoming', lena_view)
    check('Kira darf bis zu 3 Nachrichten schicken', all(start(ck, hk, 6, 'user', f'Nachtrag {i}').status_code == 201 for i in range(2)))
    check('… die 4. wird abgelehnt (Flut-Schutz)', start(ck, hk, 6, 'user', 'Noch eine').status_code == 403)
    after = len([n for n in cl.get('/my/notifications').json if 'Nachrichtenanfrage' in n['title']])
    check('Lena bekam für die Anfrage nur EINE Glocke', after - before == 1, (before, after))
    r = cl.post(f'/thread/{Kira_tid}/request', json={'action': 'decline'}, headers=hl)
    check('Lena lehnt die Anfrage ab', r.status_code == 200, (r.status_code, r.json))
    check('… Gespräch verschwindet aus Lenas Liste', Kira_tid not in {t['thread_id'] for t in cl.get('/my/threads').json})
    check('… Kira kann dort nicht weiterschreiben', start(ck, hk, 6, 'user', 'Hallo?').status_code == 403)
    # F51 (2026-10-21): vorher reichte source='equipment' (auch mit fremder oder ohne Anzeige) oder ein beliebiges
    # Wort, um die abgelehnte Anfrage selbst wieder zu oeffnen
    for fake in ({'source': 'equipment', 'equipment_id': 1}, {'source': 'equipment'}, {'source': 'admin'}, {'source': 'xyz'}):
        r = start(ck, hk, 6, 'user', 'Frage zu deiner Anzeige', **fake)
        check(f'Abgelehnt bleibt abgelehnt, auch mit {fake} (Lena hat keine Anzeige) -> 403', r.status_code == 403, (r.status_code, r.json))
    check('… keine Nachricht durchgekommen', Kira_tid not in {t['thread_id'] for t in cl.get('/my/threads').json})
    # Echte Frage zu einer Anzeige kommt trotz Ablehnung an (Gruender-Entscheidung 2026-10-05): Paul -> Max (Anzeige 1)
    cp, hp = client('user', 11)
    with app.app_context():
        while True:
            t, _, _ = _pair(_pk('user', 11), _pk('owner', 1))
            if t is None:
                break
            _db.session.delete(t)
            _db.session.commit()
    r = start(cp, hp, 1, 'owner', 'Hallo Max, kennst du mich?')
    paul_tid = (r.json or {}).get('thread_id')
    check('Paul (fremd) schreibt Max -> Anfrage', r.status_code == 201 and r.json['request'] == 'outgoing', (r.status_code, r.json))
    check('Max lehnt ab', cm.post(f'/thread/{paul_tid}/request', json={'action': 'decline'}, headers=hm).status_code == 200)
    bell = [n for n in cm.get('/my/notifications').json if n.get('action_url') == f'/inbox?thread={paul_tid}']
    check('… Glocke zur Anfrage gilt als gelesen', bell and all(n['is_read'] for n in bell), bell)
    r = start(cp, hp, 1, 'owner', 'Ist die Kamera am Samstag frei?', source='equipment', equipment_id=1)
    check('Frage zu Max\' Anzeige kommt trotzdem an – im SELBEN Chat (ein Chat pro Person)',
          r.status_code == 201 and r.json['request'] is None and r.json['thread_id'] == paul_tid, (r.status_code, r.json))
    detail = cm.get(f'/thread/{paul_tid}').json or {}
    last = (detail.get('messages') or [{}])[-1]
    check('… mit Link-Karte zur Anzeige', any(l.get('kind') == 'equipment' and l.get('id') == 1 for l in last.get('links') or []), last)
    check('… und taucht bei Max wieder auf', paul_tid in {t['thread_id'] for t in cm.get('/my/threads').json})
    check('Neuer Chat an einen Admin (ohne Moderations-Chat) -> 403 (F51)', start(cp, hp, 1, 'admin', 'Hallo Admin').status_code == 403)
    check('Empfänger-Nummer als Liste -> 400 statt 500 (F51)', start(cp, hp, [1], 'owner', 'x').status_code == 400)
    check('Inhalt als Liste -> 400 statt 500 (F52)', cp.post('/thread/start', json=[1], headers=hp).status_code == 400)
    check('Mehrfachauswahl mit Text statt Liste -> 400', cp.post('/threads/bulk', json={'thread_ids': 'abc', 'action': 'read'}, headers=hp).status_code == 400)
    detail = cl.get(f'/thread/{Kira_tid}').json or {}
    last = (detail.get('messages') or [{}])[-1]
    check('„mine“ je Nachricht stimmt (Lena sieht Kiras Nachricht nicht als eigene)', last.get('mine') is False, last)
    r = start(cm, hm, 6, 'user', 'Hi Lena, ich bin Max.')
    test_tid = r.json['thread_id']
    check('Max (fremd, Anbieter-Konto) -> Anfrage', r.json['request'] == 'outgoing', r.json)
    r = start(cl, hl, 1, 'owner', 'Hi Max!')
    check('Lena antwortet -> Anfrage automatisch angenommen', r.status_code == 201 and r.json['request'] is None and r.json['thread_id'] == test_tid, (r.status_code, r.json))

    print('\n== Blockieren ==')
    r = cl.post('/blocks', json={'target_type': 'owner', 'target_id': 1}, headers=hl)
    check('Lena blockiert Max', r.status_code == 201, (r.status_code, r.json))
    block_id = r.json['id']
    r = start(cm, hm, 6, 'user', 'Hallo?')
    check('Max kann Lena nicht mehr schreiben', r.status_code == 403, (r.status_code, r.json))
    r = start(cl, hl, 1, 'owner', 'Hallo?')
    check('… und Lena Max auch nicht (beidseitig)', r.status_code == 403, (r.status_code, r.json))
    lena_sum = {t['thread_id']: t for t in cl.get('/my/threads').json}[test_tid]
    max_sum = {t['thread_id']: t for t in cm.get('/my/threads').json}[test_tid]
    check('Lena sieht „von dir blockiert“, Max erfährt es nicht ausdrücklich', lena_sum['blocked_by_me'] and not max_sum['blocked_by_me'], (lena_sum, max_sum))
    check('Blockierte stehen in Lenas Liste', any(b['id'] == block_id for b in cl.get('/blocks').json))
    check('nur Lena kann die Blockierung aufheben', cm.delete(f'/blocks/{block_id}', headers=hm).status_code == 404)
    check('Lena hebt auf -> wieder schreibbar', cl.delete(f'/blocks/{block_id}', headers=hl).status_code == 204 and start(cm, hm, 6, 'user', 'Danke!').status_code == 201)
    r = start(ck, hk, 2, 'user', 'Hi Anna!')
    check('Kira fragt Anna an', r.json.get('request') == 'outgoing', r.json)
    r = ca.post(f"/thread/{r.json['thread_id']}/request", json={'action': 'block'}, headers=ha)
    check('Anna blockiert direkt aus der Anfrage', r.status_code == 200, (r.status_code, r.json))
    ck5, hk5 = client('owner', 5)
    check('Kira über sein Anbieter-Konto ist ebenfalls blockiert', start(ck5, hk5, 2, 'user', 'Und jetzt?').status_code == 403)
    # Blockierte koennen sich nicht mehr ins Projekt einladen (F43, 2026-10-21)
    check('Anna kann Kira nicht ins Projekt einladen, solange blockiert', ca.post('/project/7/members', json={'user_id': 7}, headers=ha).status_code == 400)
    _ab = next((b['id'] for b in (ca.get('/blocks').json or []) if b['person_id'] == 7), None)
    check('Anna hebt die Blockierung von Kira wieder auf', _ab and ca.delete(f'/blocks/{_ab}', headers=ha).status_code == 204)
    r = cadm.post('/admin/message', json={'recipient_id': 7, 'recipient_type': 'user', 'content': 'Hinweis der Moderation'}, headers=hadm)
    Kira_admin = {t['thread_id']: t for t in ck.get('/my/threads').json}.get(r.json.get('thread_id'), {})
    check('Admin-Nachrichten sind nie Anfragen', Kira_admin.get('request') is None, Kira_admin)

    print('\n== Melden mit Beweis-Ausschnitt (private Nachrichten) ==')
    for i in range(12):
        sender, hs, rid = (ca, ha, 6) if i % 2 == 0 else (cl, hl, 2)
        start(sender, hs, rid, 'user', f'Nachricht {i}')
    msgs = sorted(ca.get(f'/thread/{tid}').json['messages'], key=lambda m: m['id'])
    target = next(m for m in msgs if m['content'] == 'Nachricht 6')   # von Anna
    r = cl.post('/report/content', json={'kind': 'direct', 'item_id': target['id'], 'category': 'harassment',
                                          'description': 'Wird ausfallend'}, headers=hl)
    check('Lena meldet Annas Nachricht -> 201', r.status_code == 201, (r.status_code, r.json))
    rep_id = (r.json or {}).get('id')
    check('eigene Nachricht melden -> 400', ca.post('/report/content', json={'kind': 'direct', 'item_id': target['id'], 'category': 'spam'}, headers=ha).status_code == 400)
    check('doppelt melden -> 409', cl.post('/report/content', json={'kind': 'direct', 'item_id': target['id'], 'category': 'spam'}, headers=hl).status_code == 409)
    check('Außenstehender Kira kann fremde Nachricht nicht melden -> 404', ck.post('/report/content', json={'kind': 'direct', 'item_id': target['id'], 'category': 'spam'}, headers=hk).status_code == 404)
    check('ungültige Kategorie -> 400', cl.post('/report/content', json={'kind': 'direct', 'item_id': msgs[0]['id'], 'category': 'quatsch'}, headers=hl).status_code == 400)
    listing = cadm.get('/admin/reports').json
    check('Admin-Liste enthält den Ausschnitt NICHT', all('evidence' not in x for x in listing), [list(x) for x in listing[:1]])
    check('nur Admins sehen den Ausschnitt', cl.get(f'/admin/report/{rep_id}/evidence').status_code in (401, 403))
    r = cadm.get(f'/admin/report/{rep_id}/evidence')
    ev = (r.json or {}).get('evidence', {})
    entries = ev.get('entries', [])
    check('Ausschnitt = gemeldete Nachricht + je 5 davor/danach', r.status_code == 200 and len(entries) == 11 and sum(e['reported'] for e in entries) == 1, (r.status_code, len(entries)))
    check('Rollen im Ausschnitt erkennbar (gemeldet/meldend)', {e['role'] for e in entries} == {'gemeldet', 'meldend'}, {e['role'] for e in entries})
    with sqlite3.connect('instance/app.db') as raw:
        stored = raw.execute('select evidence from reports where id=?', (rep_id,)).fetchone()[0]
        logged = raw.execute("select count(*) from admin_audit_logs where action='view_report_evidence' and target_id=?", (rep_id,)).fetchone()[0]
    check('Ausschnitt liegt verschlüsselt in der Datenbank', 'Nachricht 6' not in (stored or ''), (stored or '')[:40])
    check('Abruf steht im Admin-Protokoll', logged >= 1, logged)
    check('Admin bittet um mehr Zusammenhang', cadm.post(f'/admin/report/{rep_id}/request-expansion', headers=hadm).status_code == 200)
    mine = next(x for x in cl.get('/my/reports').json if x['id'] == rep_id)
    check('Lena sieht die offene Bitte', mine['expansion_pending'], mine)
    check('nur die meldende Person darf zustimmen', ca.post(f'/report/{rep_id}/expansion', json={'approve': True}, headers=ha).status_code == 404)
    r = cl.post(f'/report/{rep_id}/expansion', json={'approve': True}, headers=hl)
    check('Lena stimmt zu -> Fenster 10', r.status_code == 200 and r.json['expansion_answer'] == 'granted', (r.status_code, r.json))
    entries = cadm.get(f'/admin/report/{rep_id}/evidence').json['evidence']['entries']
    all_ids = [m['id'] for m in sorted(ca.get(f'/thread/{tid}').json['messages'], key=lambda m: m['id'])]
    pos = all_ids.index(target['id'])
    expected = len(all_ids[max(0, pos - 10): pos + 11])
    check('Ausschnitt jetzt größer (10/10-Fenster)', len(entries) == expected and expected > 11, (len(entries), expected, len(all_ids)))
    check('Maßnahme ohne Begründung -> 400', cadm.post(f'/admin/report/{rep_id}/decide', json={'decision': 'content_removed'}, headers=hadm).status_code == 400)
    r = cadm.post(f'/admin/report/{rep_id}/decide', json={'decision': 'content_removed', 'reason': 'Beleidigung'}, headers=hadm)
    check('Admin entscheidet: Beitrag entfernt', r.status_code == 200, (r.status_code, r.json))
    removed = next(m for m in ca.get(f'/thread/{tid}').json['messages'] if m['id'] == target['id'])
    check('… Nachricht erscheint als „entfernt“ ohne Inhalt', removed['moderation'] == 'removed' and not removed['content'], removed)
    single = cl.get(f"/message/{target['id']}").json or {}
    check('… auch einzeln abgerufen ohne Inhalt (vorher Klartext, B4)', single.get('moderation') == 'removed' and not single.get('content'), single)
    notes_anna = [n['title'] + ' ' + n['body'] for n in ca.get('/my/notifications').json]
    check('Anna bekommt Entscheidung mit Begründung + Widerspruchsweg', any('Entscheidung der Moderation' in n and 'Beleidigung' in n for n in notes_anna), notes_anna[:2])
    check('Lena bekommt „Meldung bearbeitet“', any('Deine Meldung wurde bearbeitet' in n['title'] for n in cl.get('/my/notifications').json))

    print('\n== Team-Chat: ab 3 Personen vorläufig ausgeblendet ==')
    ct, ht = client('user', 5)
    ca.post('/project/7/members', json={'user_id': 7}, headers=ha)
    ck.post('/project/7/invitation', json={'action': 'accept'}, headers=hk)
    general = next(c for c in ca.get('/project/7/channels').json['channels'] if c['is_general'])
    chat_msg = ca.post(f"/project/7/channel/{general['id']}/messages", json={'content': 'Streitbare Nachricht'}, headers=ha).json['id']
    for who, c_, h_ in (('Lena', cl, hl), ('Test', ct, ht)):
        r = c_.post('/report/content', json={'kind': 'team_chat', 'item_id': chat_msg, 'category': 'harassment'}, headers=h_)
        check(f'{who} meldet', r.status_code == 201 and not r.json['hidden'], (r.status_code, r.json))
    ck5, hk5 = client('owner', 5)
    r = ck.post('/report/content', json={'kind': 'team_chat', 'item_id': chat_msg, 'category': 'harassment'}, headers=hk)
    check('dritte Person (Kira) meldet -> ausgeblendet', r.status_code == 201 and r.json['hidden'], (r.status_code, r.json))
    check('Kira über sein zweites Konto zählt nicht doppelt -> 409', ck5.post('/report/content', json={'kind': 'team_chat', 'item_id': chat_msg, 'category': 'spam'}, headers=hk5).status_code == 409)
    shown = next(m for m in cl.get(f"/project/7/channel/{general['id']}/messages").json['messages'] if m['id'] == chat_msg)
    check('… im Chat Platzhalter „wird geprüft“ statt Inhalt', shown['moderation'] == 'hidden' and shown['content'] is None, shown)
    team_rep = next(x['id'] for x in cl.get('/my/reports').json if x['kind'] == 'team_chat')
    r = cadm.post(f'/admin/report/{team_rep}/decide', json={'decision': 'no_violation'}, headers=hadm)
    shown = next(m for m in cl.get(f"/project/7/channel/{general['id']}/messages").json['messages'] if m['id'] == chat_msg)
    check('Kein Verstoß -> wieder sichtbar, alle 3 Meldungen erledigt', r.status_code == 200 and shown['moderation'] is None and len(r.json['reports']) == 3, (r.json, shown))

    print('\n== Notfall + Kommentare + Löschfrist ==')
    annas = [m for m in msgs if m['content'].startswith('Nachricht') and int(m['content'].split()[1]) % 2 == 0 and m['id'] != target['id']]
    r = cl.post('/report/content', json={'kind': 'direct', 'item_id': annas[0]['id'], 'category': 'threat', 'description': 'Drohung'}, headers=hl)
    check('Notfall-Meldung -> 201, als Notfall markiert', r.status_code == 201 and r.json['emergency'], (r.status_code, r.json))
    check('… Admin bekommt sofort eine Notfall-Glocke', any('Notfall-Meldung' in n['title'] for n in cadm.get('/my/notifications').json))
    comment = ca.post('/project/7/comments', json={'content': 'Öffentlicher Kommentar'}, headers=ha).json
    r = ck.post('/report/content', json={'kind': 'comment', 'item_id': comment['id'], 'category': 'spam'}, headers=hk)
    check('Kommentar melden -> 201', r.status_code == 201, (r.status_code, r.json))
    check('bei Kommentaren keine „mehr Zusammenhang“-Bitte -> 400', cadm.post(f"/admin/report/{r.json['id']}/request-expansion", headers=hadm).status_code == 400)
    with app.app_context():
        from config import db
        from models import Report
        from core.moderation import purge_expired_evidence
        from datetime import timedelta
        old = Report.query.get(rep_id)
        old.resolved_at = datetime.utcnow() - timedelta(days=100)
        db.session.commit()
        purged = purge_expired_evidence()
    check('nach 90 Tagen wird der Ausschnitt gelöscht', purged >= 1 and cadm.get(f'/admin/report/{rep_id}/evidence').status_code == 410, purged)

    print('\n== Chats zusammenlegen (einmalig beim Start, 2026-10-05) ==')
    with app.app_context():
        from config import db as _db
        from datetime import datetime as _dt, timedelta as _td
        from models import MaintenanceRun, Message, Thread, ThreadParticipant, UserInbox, OwnerInbox
        from core.thread_access import merge_pair_threads, pair_thread as _pair
        from core.collaborators import person_keys as _pk
        # Alt-Zustand nachbauen: 3 Chats zwischen Jonas-artigem Paar (Lena user 6 <-> Max owner 1)
        olds = []
        for i, src in enumerate(('profile', 'equipment', 'equipment')):
            t = Thread(subject=f'alt {i}', source=src, equipment_id=1 if src == 'equipment' else None)
            _db.session.add(t); _db.session.flush()
            _db.session.add(ThreadParticipant(thread_id=t.id, participant_type='user', participant_id=6,
                                              last_read_at=_dt.utcnow() - _td(days=1)))
            _db.session.add(ThreadParticipant(thread_id=t.id, participant_type='owner', participant_id=1))
            _db.session.add(UserInbox(user_id=6, thread_id=t.id)); _db.session.add(OwnerInbox(owner_id=1, thread_id=t.id))
            for j in range(2):
                _db.session.add(Message(thread_id=t.id, sender_id=1, user_type='owner', recipient_id=6,
                                        content=f'alt {i}.{j}', created_at=_dt.utcnow() - _td(hours=10 - i - j)))
            olds.append(t.id)
        _db.session.commit()
        pair_before = {tp.thread_id for tp in ThreadParticipant.query.filter_by(participant_type='user', participant_id=6).all()
                       if any((p.participant_type, p.participant_id) == ('owner', 1) for p in tp.thread.participants)}
        msgs_before = Message.query.filter(Message.thread_id.in_(pair_before)).count()
        MaintenanceRun.query.filter_by(name='merge_pair_threads_2026_10_05').delete(); _db.session.commit()
        merged = merge_pair_threads(log=lambda *_: None)
        again = merge_pair_threads(log=lambda *_: None)
        pair_after = {tp.thread_id for tp in ThreadParticipant.query.filter_by(participant_type='user', participant_id=6).all()
                      if any((p.participant_type, p.participant_id) == ('owner', 1) for p in tp.thread.participants)}
        msgs_after = Message.query.filter(Message.thread_id.in_(pair_after)).count() if pair_after else 0
    check('mehrere Chats derselben zwei Personen -> genau einer', len(pair_after) == 1 and merged >= 2, (pair_before, pair_after, merged))
    check('… keine Nachricht verloren', msgs_after == msgs_before, (msgs_before, msgs_after))
    check('… zweiter Lauf tut nichts (genau einmal)', again == 0, again)
    view = {t['thread_id']: t for t in cl.get('/my/threads').json}.get(next(iter(pair_after)), {})
    check('… Lena sieht den Chat mit ungelesenen alten Nachrichten', view.get('unread', 0) >= 6, view)

finally:
    with sqlite3.connect(_backup) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)
    print('Lokale Datenbank wieder auf den Stand vor dem Test zurueckgesetzt.')

print(f"\n{sum(results)}/{len(results)} bestanden")
sys.exit(0 if all(results) else 1)
