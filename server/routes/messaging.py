"""Nachrichten (Gespraeche, Teilnehmer, gelesen/geloescht) und Glocken-Benachrichtigungen. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
import json
from config import account_key, api, db, limiter
from core.thread_access import _norm as _norm_key, identity_keys, my_participant, my_participations, pair_thread
from core.collaborators import RUNNING_PROJECT_STATUSES, canonical_key, collaboration_between, person_keys, projects_of
from core.identity import get_current_user_identity
from core.inputs import record_id
from core.moderation import moderation_state
from core.notifications import create_notification, my_notification_filter
from datetime import datetime
from flask import jsonify, make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource
from models import (
    Block,
    Equipment,
    EquipmentOwner,
    Message,
    OwnerInbox,
    SystemNotification,
    Thread,
    ThreadParticipant,
    User,
    UserInbox,
)
from core.timefmt import utc_iso
# --- Ende Importe ---


#--------------------------------------------Inbox handling, and message sending below-----------------------------------------
# 2026-10-05 entfernt: POST /messages ("Antwort in ein Gespraech"). Die Oberflaeche nutzt seit
# dem Teilnehmer-Modell nur noch POST /thread/start -- der alte Weg pruefte nicht, ob man
# ueberhaupt Teilnehmer:in des Gespraechs ist, man konnte damit in FREMDE Unterhaltungen
# schreiben.

MAX_MESSAGE_LEN = 5000


def _is_participant(thread_id, identity):
    """Ist die eingeloggte Person Teilnehmer:in? Plattform-Admins nur, wenn sie selbst im
    Gespraech sind -- private Nachrichten liest ein Admin NUR ueber eine Meldung mit
    Beweis-Ausschnitt (routes/reports.py), nie direkt (Entscheidung 2026-10-05)."""
    # 2026-10-05: auch ueber das verknuepfte zweite Konto derselben Person (core/thread_access.py)
    return my_participant(thread_id, identity)


def _ensure_participants(thread):
    """Alte Gespraeche (v. a. Admin-Nachrichten bis 2026-10-05) hatten nur Postfach-Eintraege,
    keine Teilnehmer -- sie erschienen deshalb bei niemandem in der Nachrichtenliste.
    Fehlende Teilnehmer aus den Postfaechern nachtragen (idempotent)."""
    existing = {(p.participant_type, p.participant_id) for p in thread.participants}
    added = False
    for inbox in UserInbox.query.filter_by(thread_id=thread.id).all():
        user = User.query.get(inbox.user_id)
        ptype = 'admin' if (thread.source == 'admin' and user and user.is_admin) else 'user'
        if (ptype, inbox.user_id) not in existing and ('user', inbox.user_id) not in existing:
            db.session.add(ThreadParticipant(thread_id=thread.id, participant_type=ptype, participant_id=inbox.user_id))
            existing.add((ptype, inbox.user_id))
            added = True
    for inbox in OwnerInbox.query.filter_by(thread_id=thread.id).all():
        if ('owner', inbox.owner_id) not in existing:
            db.session.add(ThreadParticipant(thread_id=thread.id, participant_type='owner', participant_id=inbox.owner_id))
            existing.add(('owner', inbox.owner_id))
            added = True
    return added

class UserInboxByUserId(Resource):
    @jwt_required()
    def get(self, user_id):
        identity = get_current_user_identity()
        # Nur das EIGENE Postfach und nur fuer Admins (AdminInbox.jsx ist der einzige Nutzer). Vorher durfte ein Admin
        # jedes Postfach abrufen; bis 2026-10-21 (B4) lieferte der Weg jedem Nutzer auch den Klartext von Nachrichten,
        # die die Moderation entfernt hatte -- Nutzer lesen ihre Chats ueber /my/threads und /thread/<id>.
        if not (identity.get('role') == 'admin' and identity.get('id') == user_id):
            return make_response({"error": "Keine Berechtigung für dieses Postfach"}, 403)

        out = []
        for inbox in UserInbox.query.filter(UserInbox.user_id == user_id).all():
            row = inbox.to_dict()
            by_id = {m.id: m for m in (inbox.thread.messages if inbox.thread else [])}
            for m in (row.get('thread') or {}).get('messages') or []:
                msg = by_id.get(m.get('id'))
                if msg is not None and moderation_state(msg):
                    m['content'] = None
                m.pop('hidden_by_reports_at', None)
                m.pop('removed_by_moderation_at', None)
            out.append(row)
        return make_response(out, 200)   # leer = [] (vorher 404 "Eintrag nicht gefunden")

api.add_resource(UserInboxByUserId, "/thread/user/<int:user_id>")

# --- Blockieren + Nachrichtenanfragen (2026-10-05, Moderations-Konzept Abschnitt 9) ---------
# Direktnachrichten (source 'profile') von Personen OHNE gemeinsames Projekt und OHNE
# Kollaborateur-Verbindung landen als ANFRAGE (wie bei Signal): eine Glocke fuer die erste
# Nachricht, hoechstens MAX_PENDING_MESSAGES bis zur Annahme, Antworten = Annehmen.
# Nachrichten ueber Anzeigen/Ausleihen kommen immer direkt durch (Nutzer-Entscheidung).
MAX_PENDING_MESSAGES = 3
from core.rental_flow import open_rentals_between, pending_requests_between  # noqa: E402
NOT_DELIVERABLE = "Diese Person kann gerade keine Nachrichten von dir empfangen"


def _keys(ptype, pid):
    return person_keys('user' if ptype == 'admin' else ptype, pid)


def _listing_of(equipment_id, them_keys):
    """Aktive Anzeige, die der Empfaenger-Person gehoert (eigenes Anbieter-Konto oder Institution, die sie verwaltet),
    sonst None. Nur dann ist eine Nachricht eine "Frage zu einer Anzeige" (kommt ohne Nachrichtenanfrage an)."""
    equipment_id = record_id(equipment_id)   # der Client schickt die Nummer aus der Adresszeile als Text ("12")
    if equipment_id is None:
        return None
    eq = db.session.get(Equipment, equipment_id)
    if eq is None or not eq.is_active or eq.owner_id is None:
        return None
    return eq if ('owner', eq.owner_id) in {_norm_key(k) for k in them_keys} else None


def block_between(keys_a, keys_b):
    """Blockier-Eintrag zwischen zwei Personen (egal wer wen) oder None."""
    conds = [db.and_(Block.blocker_type == t, Block.blocker_id == i) for t, i in keys_a | keys_b]
    if not conds:
        return None
    for row in Block.query.filter(db.or_(*conds)).all():
        blocker, blocked = (row.blocker_type, row.blocker_id), (row.blocked_type, row.blocked_id)
        if (blocker in keys_a and blocked in keys_b) or (blocker in keys_b and blocked in keys_a):
            return row
    return None


def _is_trusted(me_keys, them_keys):
    """Kennt man sich schon? Kollaborateur-Verbindung oder gemeinsames Projekt."""
    row = collaboration_between(me_keys, them_keys)
    if row is not None and row.status == 'accepted':
        return True
    return bool(projects_of(me_keys) & projects_of(them_keys))


def _thread_summary(thread, me_type, me_id):
    """Kompakte Thread-Ansicht fuer die Nachrichtenliste: Partner, letzte Nachricht,
    ungelesen-Markierung. Bewusst schlank -- keine tief verschachtelten Objekte."""
    participants = thread.participants
    # Der/die andere(n) -- bei 1:1 genau eine Person
    partner = None
    my_last_read = None
    for p in participants:
        if p.participant_type == me_type and p.participant_id == me_id:
            my_last_read = p.last_read_at
        else:
            partner = p
    partner_obj = None
    if partner:
        # Explizit auf 'owner' pruefen, nicht auf 'user' -- sonst wuerde ein Admin-
        # Gespraechspartner (participant_type='admin', siehe AdminSendMessage/
        # StartDirectThread) faelschlich als EquipmentOwner nachgeschlagen. Admin ist
        # ein User-Datensatz, faellt also korrekt in den 'else'-Zweig.
        if partner.participant_type == 'owner':
            partner_obj = EquipmentOwner.query.get(partner.participant_id)
        else:
            partner_obj = User.query.get(partner.participant_id)

    # Shadow-Owner-Vereinheitlichung (siehe attach_linked_account_ids): ein
    # Owner-Gespraechspartner mit verknuepftem User-Account soll auf dessen EINES
    # oeffentliches Profil verlinken, nicht ein getrenntes Owner-Profil.
    partner_linked_user_id = None
    if partner_obj and partner.participant_type == 'owner' and partner_obj.email_hash:
        linked = User.query.filter_by(email_hash=partner_obj.email_hash).first()
        partner_linked_user_id = linked.id if linked else None

    msgs = sorted(thread.messages, key=lambda m: m.created_at or datetime.min)
    last = msgs[-1] if msgs else None
    unread = sum(1 for m in msgs if (my_last_read is None or (m.created_at and m.created_at > my_last_read))
                 and not (m.sender_id == me_id and m.user_type == me_type))

    return {
        'thread_id': thread.id,
        # Als welches meiner Konten ich hier schreibe (Nutzer- oder Anbieter-Konto) --
        # die Oberflaeche erkennt daran "meine" Nachrichten.
        'me': {'type': me_type, 'id': me_id},
        'subject': thread.subject,
        'source': thread.source,
        'equipment_id': thread.equipment_id,
        'partner': {
            'id': partner_obj.id,
            'type': partner.participant_type,
            'name': f"{partner_obj.firstName} {partner_obj.lastName}",
            'image': getattr(partner_obj, 'profileImage', None),
            'linked_user_id': partner_linked_user_id,
        } if partner_obj else None,
        # Wer bietet die Anzeige an, um die es zuletzt ging? Fuer passende Schnellantworten (B4 2026-10-21: vorher bekam
        # auch die anfragende Person "Ja, ist frei" / "Leider schon vergeben" vorgeschlagen)
        'listing_side': _listing_side(thread, msgs, me_type, me_id),
        'last_message': (None if moderation_state(last) else last.content) if last else None,
        'last_at': utc_iso(last.created_at) if last else None,
        'unread': unread,
        **_request_and_block_info(thread, me_type, me_id, partner),
    }


def _listing_side(thread, msgs, me_type, me_id):
    """'owner', wenn die zuletzt besprochene Anzeige mir gehoert, 'renter', wenn der anderen Person, sonst None."""
    eq_id = None
    for m in reversed(msgs):
        try:
            eq_id = next((l.get('id') for l in json.loads(m.links or '[]') if l.get('kind') == 'equipment'), None)
        except (ValueError, AttributeError):
            eq_id = None
        if eq_id:
            break
    eq_id = eq_id or thread.equipment_id
    eq = Equipment.query.get(eq_id) if eq_id else None
    if eq is None or eq.owner_id is None:
        return None
    return 'owner' if ('owner', eq.owner_id) in _keys(me_type, me_id) else 'renter'


def _request_and_block_info(thread, me_type, me_id, partner):
    is_requester = (thread.request_from_type, thread.request_from_id) == (me_type, me_id)
    request = None
    if thread.request_status == 'pending':
        request = 'outgoing' if is_requester else 'incoming'
    my_block = None
    if partner is not None:
        row = block_between(_keys(me_type, me_id), _keys(partner.participant_type, partner.participant_id))
        # Wer selbst blockiert hat, sieht das (und kann es aufheben). Wer blockiert WURDE,
        # erfaehrt es nicht ausdruecklich -- nur, dass nichts zugestellt werden kann.
        if row is not None and (row.blocker_type, row.blocker_id) in _keys(me_type, me_id):
            my_block = row.id
    rental_open = bool(my_block and open_rentals_between(_keys(me_type, me_id),
                                                         _keys(partner.participant_type, partner.participant_id)))
    return {'request': request, 'blocked_by_me': my_block is not None, 'block_id': my_block,
            'blocked_rental_open': rental_open}   # blockiert, aber Chat bleibt fuer die laufende Ausleihe offen

class StartDirectThread(Resource):
    # Spam-Schutz (2026-10-19): vorher nur die allgemeine Grenze (300/Min.)
    method_decorators = {'post': [limiter.limit("20 per minute;400 per day", key_func=account_key)]}

    @jwt_required()
    def post(self):
        """Gespraech starten (oder bestehendes 1:1-Gespraech wiederverwenden) und
        erste Nachricht senden. Body: {recipient_id, recipient_type, content, subject?,
        source?, equipment_id?}. Der Absender kommt aus dem Login -- nicht spoofbar."""
        # Minderjaehrige ohne Zustimmung der Eltern schreiben noch nicht (core/age.py, 2026-10-06)
        from core.restrictions import minor_block_response
        _blocked = minor_block_response(get_current_user_identity())
        if _blocked is not None:
            return _blocked
        identity = get_current_user_identity()
        me_type, me_id = identity.get('role'), identity.get('id')
        # 2026-09-29 gefunden: Admins konnten ueberhaupt niemandem schreiben -- diese
        # Pruefung dachte nur an "fremde, nicht eingeloggte Besucher blocken", nicht an
        # Admin als legitimen dritten Absender-Typ (z.B. fuer Moderations-Rueckfragen).
        # Admin ist technisch ein User-Datensatz (siehe models.py), daher unten ueberall
        # explizit auf 'owner' geprueft statt auf 'user' -- sonst würde admin faelschlich
        # wie ein Owner behandelt (gleiches Bug-Muster wie beim Shadow-Owner).
        if me_type not in ('user', 'owner', 'admin'):
            return make_response({"error": "Nicht berechtigt, Nachrichten zu senden"}, 403)

        data = request.get_json(silent=True)
        data = data if isinstance(data, dict) else {}
        rid = record_id(data.get('recipient_id'))   # Text-Nummern ("2" aus der Adresszeile) gelten wie Zahlen; bool/Liste/Bruch -> None
        rtype = data.get('recipient_type')
        raw_content = data.get('content')
        content = raw_content.strip() if isinstance(raw_content, str) else ''
        # Nur ganze Zahlen (vorher: Liste als Nummer -> Absturz 500, F51)
        if rid is None or rtype not in ('user', 'owner', 'admin'):
            return make_response({"error": "Empfänger fehlt oder ist ungültig"}, 400)
        thread_id = record_id(data.get('thread_id'))
        if data.get('thread_id') is not None and thread_id is None:
            return make_response({"error": "Unterhaltung ungültig"}, 400)
        if not content:
            return make_response({"error": "Bitte schreibe eine Nachricht"}, 400)
        if len(content) > MAX_MESSAGE_LEN:
            return make_response({"error": f"Nachricht ist zu lang (max. {MAX_MESSAGE_LEN} Zeichen)"}, 400)
        if (rtype, rid) in identity_keys(identity) or (rtype == me_type and rid == me_id):
            return make_response({"error": "Du kannst dir nicht selbst schreiben"}, 400)
        # Antwort in ein bestimmtes Gespraech: dort schreibe ich als das Konto, mit dem ich
        # teilnehme (z. B. als Anbieter-Konto, obwohl ich mit dem Nutzerkonto eingeloggt bin).
        reply_tp = None
        if thread_id:
            reply_tp = my_participant(thread_id, identity)
            if reply_tp is None:
                return make_response({"error": "Du bist kein Teil dieser Unterhaltung"}, 403)
            me_type, me_id = reply_tp.participant_type, reply_tp.participant_id

        recipient = (EquipmentOwner.query.get(rid) if rtype == 'owner' else User.query.get(rid))
        # Geloeschte und nie bestaetigte Konten gibt es fuer andere nicht (Feld-Sonde 6.11.2026): vorher 201 und der Name in der Antwort
        from core.sessions import is_reachable
        if not recipient or (rtype == 'admin' and not recipient.is_admin) or not is_reachable(recipient):
            return make_response({"error": "Empfänger nicht gefunden"}, 404)
        if rtype == 'owner':
            # Community-Konto: niemand liest dort (2026-10-07). Institutions-Konten lesen die Manager:innen.
            from core.system_accounts import system_kind
            if system_kind(recipient) == 'community':
                return make_response({"error": "Das Community-Konto liest keine Nachrichten. Für Hinweise zu einem Ort: "
                                               "„Erfahrung hinzufügen“ oder „Änderung vorschlagen“ in der Anzeige."}, 400)

        me_keys, them_keys = _keys(me_type, me_id), _keys(rtype, rid)
        if block_between(me_keys, them_keys) and not open_rentals_between(me_keys, them_keys):
            # Ausnahme laufende Ausleihe (2026-10-21): Uebergabe/Rueckgabe muessen absprechbar bleiben
            return make_response({"error": NOT_DELIVERABLE}, 403)

        # EIN Chat pro Personen-Paar (2026-10-05): egal ob Direktnachricht, Frage zu einer
        # Anzeige oder Projekt-Anfrage -- und egal mit welchem Konto beider Personen.
        # Der Zusammenhang steht als Link-Karte an der Nachricht (Message.links).
        # Herkunft NICHT dem Absender glauben (F51, 2026-10-21): vorher reichte source='equipment' (oder irgendein
        # Wort), um die eigene Nachrichtenanfrage anzunehmen -- unbegrenzt Nachrichten und Glocken trotz "Ablehnen".
        # 'equipment' zaehlt nur mit einer aktiven Anzeige der Empfaenger-Person, alles andere ist 'profile'.
        equipment_id = data.get('equipment_id')
        listing = _listing_of(equipment_id, them_keys) if data.get('source') == 'equipment' else None
        source = 'equipment' if listing is not None else 'profile'
        # Zwei Absendeklicks im selben Moment: beide fanden "noch kein Gespraech" und legten je EINES an (race_check 6.11.2026, 15 von 15) --
        # Schreib-Sperre VOR der Suche, danach frisch lesen (core/booking_lock.py). Gilt fuer neue Chats; Antworten im Chat finden ihn ohnehin.
        from core.booking_lock import take_write_lock
        take_write_lock()
        existing = reply_tp.thread if reply_tp else None
        if existing is not None:
            partner = next((p for p in existing.participants
                            if _norm_key((p.participant_type, p.participant_id)) in {_norm_key(k) for k in them_keys}), None)
            if partner is None:
                return make_response({"error": "Empfänger gehört nicht zu dieser Unterhaltung"}, 400)
            rtype, rid = partner.participant_type, partner.participant_id
        else:
            admin_chat = 'admin' in (me_type, rtype)
            found, mine_row, their_row = pair_thread(identity_keys(identity),
                                                     them_keys | ({('admin', rid)} if rtype == 'admin' else set()),
                                                     admin=admin_chat)
            if found is not None:
                existing = found
                me_type, me_id = mine_row.participant_type, mine_row.participant_id
                rtype, rid = their_row.participant_type, their_row.participant_id

        # Moderation: Antworten im bestehenden Moderations-Chat ja, NEUE Chats an einzelne Admins nein (F51) -- sonst
        # bekommt jeder Admin, dessen Nummer man kennt, private Nachrichten an der Warteschlange vorbei.
        if rtype == 'admin' and me_type != 'admin' and existing is None:
            return make_response({"error": "An die Moderation schreibst du über das Kontaktformular (Kontakt unten auf der Seite)."}, 403)

        notify_title = 'Neue Nachricht'
        if existing:
            thread = existing
            i_requested = (thread.request_from_type, thread.request_from_id) == (me_type, me_id)
            if thread.request_status in ('pending', 'declined') and i_requested and source != 'profile' and not reply_tp:
                thread.request_status = 'accepted'   # Fragen zu Anzeigen kommen immer direkt an
            elif thread.request_status in ('pending', 'declined') and i_requested:
                if thread.request_status == 'declined':
                    return make_response({"error": NOT_DELIVERABLE}, 403)
                sent = sum(1 for m in thread.messages if m.sender_id == me_id and m.user_type == me_type)
                if sent >= MAX_PENDING_MESSAGES:
                    return make_response({"error": "Bitte warte, bis deine Nachrichtenanfrage angenommen wird"}, 403)
                notify_title = None   # bis zur Annahme nur EINE Glocke (die erste)
            elif thread.request_status in ('pending', 'declined'):
                thread.request_status = 'accepted'   # Antworten = Annehmen
        else:
            thread = Thread(subject=None, source=source, equipment_id=None)
            if source == 'profile' and 'admin' not in (me_type, rtype) and not _is_trusted(me_keys, them_keys):
                thread.request_status = 'pending'
                thread.request_from_type, thread.request_from_id = me_type, me_id
                notify_title = 'Neue Nachrichtenanfrage'
            db.session.add(thread)
            db.session.flush()
            # Teilnehmer (neu) + Alt-Inboxes (parallel, solange Altcode sie liest)
            for ptype, pid in ((me_type, me_id), (rtype, rid)):
                db.session.add(ThreadParticipant(thread_id=thread.id, participant_type=ptype, participant_id=pid))
                if ptype == 'owner':
                    db.session.add(OwnerInbox(owner_id=pid, thread_id=thread.id))
                else:
                    # 'user' UND 'admin' sind beide User-Datensaetze (siehe AdminSendMessage,
                    # das denselben Ansatz schon nutzt) -- UserInbox fuer beide.
                    db.session.add(UserInbox(user_id=pid, thread_id=thread.id))

        # Frage von einer Anzeige aus (nicht beim Antworten im Chat): Link-Karte zur Anzeige
        links = None
        if not reply_tp and listing is not None:
            links = json.dumps([{'kind': 'equipment', 'id': listing.id, 'label': listing.name}])
        new_message = Message(
            recipient_id=rid,
            sender_id=me_id,
            context_id=None,
            user_type=me_type,
            content=content,
            message_status='Delivered',
            created_at=datetime.utcnow(),
            thread_id=thread.id,
            links=links,
        )
        db.session.add(new_message)

        # Absender hat den Thread gerade "gelesen"
        my_tp = ThreadParticipant.query.filter_by(thread_id=thread.id, participant_type=me_type, participant_id=me_id).first()
        if my_tp:
            my_tp.last_read_at = datetime.utcnow()

        # Absendername in der Benachrichtigung + Deeplink direkt in den Thread,
        # damit ein Klick genau dieses Gespraech oeffnet.
        sender = (EquipmentOwner.query.get(me_id) if me_type == 'owner' else User.query.get(me_id))
        sender_name = f"{sender.firstName} {sender.lastName}" if sender else "Jemand"
        # Admin-Konten bekommen Benachrichtigungen als 'user' (core/notifications.py)
        if notify_title:
            body = (f'{sender_name} möchte dir schreiben. Du entscheidest, ob du die Anfrage annimmst.'
                    if notify_title == 'Neue Nachrichtenanfrage' else f'{sender_name} hat dir geschrieben.')
            create_notification(rid, 'user' if rtype == 'admin' else rtype, notify_title, body,
                                notif_type='info', action_url=f'/inbox?thread={thread.id}',
                                action_label='Öffnen')
        db.session.commit()

        return make_response(_thread_summary(thread, me_type, me_id), 201)

api.add_resource(StartDirectThread, "/thread/start")

class MyThreads(Resource):
    @jwt_required()
    def get(self):
        """Alle Gespraeche, in denen ich Teilnehmer bin -- egal ob als User oder Owner.
        Versteckte Threads (siehe ThreadById.delete / ThreadsBulkAction, hidden_at)
        bleiben aussen vor -- ausser es kam SEIT dem Verstecken eine neue Nachricht an,
        dann taucht das Gespraech automatisch wieder auf (wie bei WhatsApp/iMessage)."""
        identity = get_current_user_identity()
        # Alte Gespraeche ohne Teilnehmer-Eintrag (siehe _ensure_participants) reparieren --
        # fuer ALLE Konten der Person (Nutzer + verknuepftes Anbieter-Konto, 2026-10-05).
        repaired = False
        for kind, pid in identity_keys(identity):
            inbox_threads = (OwnerInbox.query.filter_by(owner_id=pid).all() if kind == 'owner'
                             else UserInbox.query.filter_by(user_id=pid).all())
            for inbox in inbox_threads:
                if inbox.thread and not any((p.participant_type, p.participant_id) == (kind, pid)
                                            or (kind == 'user' and (p.participant_type, p.participant_id) == ('admin', pid))
                                            for p in inbox.thread.participants):
                    repaired = _ensure_participants(inbox.thread) or repaired
        if repaired:
            db.session.commit()
        summaries = []
        for tp in my_participations(identity):
            me_type, me_id = tp.participant_type, tp.participant_id
            if not tp.thread:
                continue
            if tp.hidden_at is not None:
                newest = max((m.created_at for m in tp.thread.messages if m.created_at), default=None)
                if not newest or newest <= tp.hidden_at:
                    continue
            summaries.append(_thread_summary(tp.thread, me_type, me_id))
        summaries.sort(key=lambda s: s['last_at'] or '', reverse=True)
        return make_response(summaries, 200)

api.add_resource(MyThreads, "/my/threads")

class ThreadsBulkAction(Resource):
    @jwt_required()
    def post(self):
        """Mehrfachauswahl in der Chat-Uebersicht (Nutzerfeedback 2026-09-29): mehrere
        Threads auf einmal loeschen/als (un)gelesen markieren, ohne dafuer jeden
        einzeln zu oeffnen. Body: {thread_ids: [1,2,3], action: 'hide'|'read'|'unread'}"""
        identity = get_current_user_identity()
        me_type, me_id = identity.get('role'), identity.get('id')
        data = request.get_json() or {}
        thread_ids = data.get('thread_ids') or []
        action = data.get('action')
        if action not in ('hide', 'read', 'unread'):
            return make_response({"error": "Ungültige Aktion"}, 400)
        if not isinstance(thread_ids, list) or not thread_ids or len(thread_ids) > 200 or not all(record_id(t) for t in thread_ids):
            return make_response({"error": "Keine gültigen Chats ausgewählt"}, 400)
        thread_ids = [record_id(t) for t in thread_ids]

        tps = [tp for tp in (my_participant(tid, identity) for tid in thread_ids) if tp is not None]
        now = datetime.utcnow()
        for tp in tps:
            if action == 'hide':
                tp.hidden_at = now
            elif action == 'read':
                tp.last_read_at = now
            elif action == 'unread':
                tp.last_read_at = None
        db.session.commit()
        return make_response({"ok": True, "updated": len(tps)}, 200)

api.add_resource(ThreadsBulkAction, "/threads/bulk")

class MarkThreadRead(Resource):
    @jwt_required()
    def post(self, thread_id):
        identity = get_current_user_identity()
        tp = my_participant(thread_id, identity)
        if not tp:
            return make_response({"error": "Kein Teilnehmer dieses Gesprächs"}, 403)
        tp.last_read_at = datetime.utcnow()
        db.session.commit()
        return make_response({"ok": True}, 200)

api.add_resource(MarkThreadRead, "/thread/<int:thread_id>/read")

class ThreadById(Resource):
    @jwt_required()
    def get(self, thread_id, role=None):   # role: Altpfad /thread/<id>/<role> (vorher 500), wird nicht genutzt
        thread = Thread.query.filter(Thread.id == thread_id).first()

        if thread:
            identity = get_current_user_identity()
            # Zugriff jetzt ueber das generische Teilnehmer-Modell -- deckt auch
            # User<->User / Owner<->Owner ab.
            if not _is_participant(thread_id, identity):
                return make_response({"error": "Du bist kein Teil dieser Unterhaltung"}, 403)
            data = thread.to_dict()
            # Gemeldet (ab 3 Personen vorlaeufig) bzw. von der Moderation entfernt: Platzhalter
            by_id = {m.id: m for m in thread.messages}
            my_keys = {_norm_key(k) for k in identity_keys(identity, include_orgs=True)}
            for m in data.get('messages') or []:
                row = by_id.get(m.get('id'))
                state = moderation_state(row) if row else None
                m['moderation'] = state
                # "meine" Nachricht = von IRGENDEINEM meiner Konten (Chats sind seit 2026-10-05
                # pro Person, beide Konten koennen darin geschrieben haben)
                m['mine'] = _norm_key((m.get('user_type'), m.get('sender_id'))) in my_keys
                try:
                    m['links'] = json.loads(m.get('links') or '[]')
                except ValueError:
                    m['links'] = []
                m.pop('hidden_by_reports_at', None)
                m.pop('removed_by_moderation_at', None)
                if state:
                    m['content'] = None
            return make_response(data, 200)
        else:
            response = make_response({
            "error": "Gespräch nicht gefunden"
            }, 404)
            return response

    @jwt_required()
    def delete(self, thread_id, role=None):
        # 'role' aus der URL wird nur noch geduldet (Altpfad), aber nicht mehr genutzt --
        # die Identitaet kommt aus dem Login.
        # Teilnehmer-bewusst: entfernt NUR den Zugang der anfragenden Person zum Thread
        # (aus dem eigenen Postfach). Wichtig bei User<->User: beide Teilnehmer sind
        # 'user', der alte Code haette blind die erste UserInbox erwischt.
        identity = get_current_user_identity()
        me_type, me_id = identity.get('role'), identity.get('id')

        # Admins duerfen loeschen; sonst muss man selbst Teilnehmer sein.
        my_row = my_participant(thread_id, identity)
        if me_type != 'admin' and not my_row:
            return make_response({"error": "Keine Berechtigung für diese Unterhaltung"}, 403)

        # 2026-09-29 BUG gefunden+behoben: vorher wurde der eigene ThreadParticipant-
        # Eintrag komplett geloescht. thread.participants hatte danach nur noch die
        # GEGENSEITE -- _thread_summary() findet dort keinen "partner" mehr (die Schleife
        # sucht ja "der/die ANDERE"), die Konversation erschien bei der Gegenseite als
        # Geister-Thread ohne Namen/Avatar, obwohl sie fuer sie weiterhin da war. Jetzt
        # stattdessen nur "ausblenden" (wie bei WhatsApp/iMessage: nur aus MEINER Liste
        # weg, siehe hidden_at auf ThreadParticipant) -- Zeile bleibt bestehen, die
        # Gegenseite sieht unveraendert alles.
        if my_row:
            my_row.hidden_at = datetime.utcnow()

        db.session.commit()
        return make_response({"message": "Gelöscht"}, 204)

api.add_resource(ThreadById, "/thread/<int:thread_id>", "/thread/<int:thread_id>/<string:role>")

class MessageByID(Resource):
    """Einzelne Nachricht. 2026-10-05: Lesen nur fuer Teilnehmer:innen (vorher auch jeder
    Admin), Bearbeiten (PATCH) entfernt -- es setzte JEDES Feld, auch thread_id, und damit
    liess sich eine Nachricht in ein fremdes Gespraech verschieben. Loeschen nur durch die
    Absender:in; Moderation laeuft ueber Meldungen (routes/reports.py)."""
    @jwt_required()
    def get(self, id):
        message = Message.query.filter(Message.id == id).first()
        if not message:
            return make_response({"error": "Nachricht nicht gefunden"}, 404)
        if not _is_participant(message.thread_id, get_current_user_identity()):
            return make_response({"error": "Keine Berechtigung für diese Nachricht"}, 403)
        data = message.to_dict()
        # Wie im Chat (ThreadById): gemeldete/entfernte Nachrichten ohne Inhalt (B4 2026-10-21, vorher Klartext)
        data['moderation'] = moderation_state(message)
        if data['moderation']:
            data['content'] = None
        data.pop('hidden_by_reports_at', None)
        data.pop('removed_by_moderation_at', None)
        return make_response(data, 200)

    @jwt_required()
    def delete(self, id):
        message = Message.query.filter(Message.id == id).first()
        if not message:
            return make_response({"error": "Nachricht nicht gefunden"}, 404)
        identity = get_current_user_identity()
        is_sender = (message.user_type, message.sender_id) in identity_keys(identity)
        if not is_sender:
            return make_response({"error": "Keine Berechtigung für diese Nachricht"}, 403)
        db.session.delete(message)
        db.session.commit()
        return make_response({"message": "Gelöscht"}, 204)

api.add_resource(MessageByID, '/message/<int:id>')

class ThreadRequestAnswer(Resource):
    @jwt_required()
    def post(self, thread_id):
        """Nachrichtenanfrage beantworten: {action: 'accept' | 'decline' | 'block'}.
        Ablehnen versteckt das Gespraech; die anfragende Person erfaehrt es nicht."""
        identity = get_current_user_identity()
        thread = Thread.query.get(thread_id)
        my_tp = _is_participant(thread_id, identity) if thread else None
        me_type, me_id = (my_tp.participant_type, my_tp.participant_id) if my_tp else (None, None)
        if not thread or not my_tp or thread.request_status != 'pending' \
                or (thread.request_from_type, thread.request_from_id) == (me_type, me_id):
            return make_response({"error": "Keine offene Anfrage"}, 404)
        action = (request.get_json() or {}).get('action')
        if action not in ('accept', 'decline', 'block'):
            return make_response({"error": "Ungültige Aktion"}, 400)
        if action == 'accept':
            thread.request_status = 'accepted'
        else:
            thread.request_status = 'declined'
            my_tp.hidden_at = datetime.utcnow()
            if action == 'block':
                _create_block(me_type, me_id, thread.request_from_type, thread.request_from_id)
            # Glocke zur Anfrage erledigt (B4 2026-10-21): sonst blieb sie ungelesen und "Oeffnen" fuehrte ins Leere
            SystemNotification.query.filter(my_notification_filter(identity),
                                            SystemNotification.action_url == f'/inbox?thread={thread.id}',
                                            SystemNotification.is_read.is_(False)).update({'is_read': True}, synchronize_session=False)
        db.session.commit()
        return make_response(_thread_summary(thread, me_type, me_id), 200)

api.add_resource(ThreadRequestAnswer, '/thread/<int:thread_id>/request')


def _create_block(me_type, me_id, target_type, target_id):
    from core.booking_lock import take_write_lock
    take_write_lock()   # sonst legen zwei gleichzeitige Klicks zwei Sperr-Zeilen an und "Entsperren" loescht nur eine (race_check 6.11.2026)
    if block_between(_keys(me_type, me_id), _keys(target_type, target_id)):
        return None
    blocker = canonical_key('user' if me_type == 'admin' else me_type, me_id)
    blocked = canonical_key('user' if target_type == 'admin' else target_type, target_id)
    row = Block(blocker_type=blocker[0], blocker_id=blocker[1], blocked_type=blocked[0], blocked_id=blocked[1])
    db.session.add(row)
    # Blockieren beendet auch eine Kollaboration bzw. offene Anfrage (2026-10-21, GESAMTPRUEFUNG F32): vorher sah die
    # blockierte Person weiter die Kontaktdaten auf Stufe "Kollaborateure".
    from core.collaborators import collaboration_between, forget_cached_collaborators
    collab = collaboration_between(_keys(me_type, me_id), _keys(target_type, target_id))
    if collab is not None:
        db.session.delete(collab)
        forget_cached_collaborators()
    return row


class Blocks(Resource):
    @jwt_required()
    def get(self):
        """Personen, die ICH blockiert habe (beide Konten)."""
        identity = get_current_user_identity()
        keys = _keys(identity.get('role'), identity.get('id'))
        rows = Block.query.filter(db.or_(*[db.and_(Block.blocker_type == t, Block.blocker_id == i) for t, i in keys])).all() if keys else []
        out = []
        for r in rows:
            person = EquipmentOwner.query.get(r.blocked_id) if r.blocked_type == 'owner' else User.query.get(r.blocked_id)
            out.append({'id': r.id, 'type': r.blocked_type, 'person_id': r.blocked_id,
                        'name': f'{person.firstName} {person.lastName}' if person else 'Unbekannt',
                        'created_at': utc_iso(r.created_at)})
        return make_response(out, 200)

    @jwt_required()
    def post(self):
        """Person blockieren: {target_type, target_id}. Gilt fuer Nachrichten in beide Richtungen."""
        identity = get_current_user_identity()
        me_type, me_id = identity.get('role'), identity.get('id')
        if me_type not in ('user', 'owner'):
            return make_response({"error": "Nur für Nutzer- und Anbieterkonten"}, 403)
        data = request.get_json() or {}
        ttype, tid = data.get('target_type'), record_id(data.get('target_id'))
        if ttype not in ('user', 'owner') or tid is None:
            return make_response({"error": "Ungültige Person"}, 400)
        target = EquipmentOwner.query.get(tid) if ttype == 'owner' else User.query.get(tid)
        if not target or getattr(target, 'is_admin', False):
            return make_response({"error": "Person nicht gefunden"}, 404)
        if _keys(me_type, me_id) & _keys(ttype, tid):
            return make_response({"error": "Du kannst dich nicht selbst blockieren"}, 400)
        row = _create_block(me_type, me_id, ttype, tid)
        me_keys, them_keys = _keys(me_type, me_id), _keys(ttype, tid)
        # Offene, noch nicht zugesagte Anfragen zwischen beiden enden (2026-10-21, F43) -- wie ein normales Ablehnen
        # bzw. Zurueckziehen; die andere Seite bekommt dieselbe Nachricht wie sonst (kein "du wurdest blockiert").
        from core.rental_flow import label as rental_label, notify_party, owner_name, renter_name, sync_project_need
        ended = 0
        for ag in pending_requests_between(me_keys, them_keys):
            i_am_owner = ('owner', ag.owner_id) in me_keys
            if i_am_owner:
                ag.owner_decision, ag.agreement_status = 'decline', 'Owner has DECLINED this agreement'
                notify_party(ag, 'user', 'Anfrage abgelehnt', f'{owner_name(ag)} kann {rental_label(ag)} leider nicht verleihen.')
            else:
                ag.user_decision, ag.agreement_status = 'decline', 'User has DECLINED this agreement'
                notify_party(ag, 'owner', 'Anfrage zurückgezogen', f'{renter_name(ag)} hat die Anfrage für {rental_label(ag)} zurückgezogen.')
            sync_project_need(ag)
            ended += 1
        db.session.commit()
        from core.collaborators import shared_projects
        projects = [p for p in shared_projects(me_keys, them_keys) if p['status'] in RUNNING_PROJECT_STATUSES]
        return make_response({"ok": True, "id": row.id if row else None, "ended_requests": ended,
                              "open_rentals": len(open_rentals_between(me_keys, them_keys)),
                              "shared_projects": projects}, 201 if row else 200)

api.add_resource(Blocks, '/blocks')


class BlockById(Resource):
    @jwt_required()
    def delete(self, block_id):
        identity = get_current_user_identity()
        row = Block.query.get(block_id)
        if not row or (row.blocker_type, row.blocker_id) not in _keys(identity.get('role'), identity.get('id')):
            return make_response({"error": "Nicht gefunden"}, 404)
        db.session.delete(row)
        db.session.commit()
        return make_response('', 204)

api.add_resource(BlockById, '/blocks/<int:block_id>')


class MyNotifications(Resource):
    @jwt_required()
    def get(self):
        identity = get_current_user_identity()
        notifications = SystemNotification.query.filter(
            my_notification_filter(identity)
        ).order_by(SystemNotification.is_read.asc(), SystemNotification.created_at.desc()).limit(50).all()

        return make_response(jsonify([n.to_dict() for n in notifications]), 200)

api.add_resource(MyNotifications, '/my/notifications')

class NotificationRead(Resource):
    @jwt_required()
    def patch(self, id):
        identity = get_current_user_identity()
        n = SystemNotification.query.filter(SystemNotification.id == id, my_notification_filter(identity)).first()
        if not n:
            return make_response(jsonify({"error": "Nicht gefunden"}), 404)
        n.is_read = True
        db.session.commit()
        return make_response(jsonify({"ok": True}), 200)

api.add_resource(NotificationRead, '/my/notifications/<int:id>/read')

class NotificationReadAll(Resource):
    @jwt_required()
    def patch(self):
        identity = get_current_user_identity()
        SystemNotification.query.filter(
            my_notification_filter(identity), SystemNotification.is_read == False
        ).update({'is_read': True}, synchronize_session=False)
        db.session.commit()
        return make_response(jsonify({"ok": True}), 200)

api.add_resource(NotificationReadAll, '/my/notifications/read-all')
