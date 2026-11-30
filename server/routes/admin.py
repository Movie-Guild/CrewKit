"""Admin-Bereich: Kennzahlen, Nutzer/Anbieter/Anzeigen verwalten, Sperren, Meldungen, Schadensfaelle, Feedback, Protokoll, Nachrichten, Wartung, Statistik. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
import json

from config import api, db
from core import moderation
from core.identity import admin_required, get_current_user_identity
from core.notifications import create_notification
from core.maintenance import run_all_maintenance
from core.rentals import handle_stripe_errors
from core.restrictions import apply_admin_restriction, log_admin_action
from datetime import datetime, timedelta
from flask import jsonify, make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource
from models import (
    AdminAuditLog,
    AnalyticsDailySnapshot,
    AnalyticsEvent,
    DamageClaim,
    Equipment,
    EquipmentOwner,
    Organization,
    FeedbackSubmission,
    Message,
    OwnerInbox,
    RentalAgreement,
    Report,
    Thread,
    User,
    ThreadParticipant,
    UserInbox,
)
from core.timefmt import utc_iso
from core.inputs import clean_text, record_id
from core.listing_fields import MAX_PURCHASE_EUR
# --- Ende Importe ---

MAX_ADMIN_MESSAGE_LEN = 5000   # wie bei Nachrichten unter Personen (routes/messaging.py MAX_MESSAGE_LEN)
MAX_ADMIN_NOTES_LEN = 5000     # Notizfeld bei Meldung und Feedback


def _admin_notes(data):
    """Notiz der Moderation aus dem Inhalt: (Wert, Fehlerantwort). None loescht die Notiz; ein Nicht-Text oder zu langer Text ist ein Fehler."""
    notes = data['admin_notes']
    if notes is not None and (not isinstance(notes, str) or len(notes) > MAX_ADMIN_NOTES_LEN):
        return None, make_response(jsonify({"error": f"Notiz: Text mit höchstens {MAX_ADMIN_NOTES_LEN} Zeichen"}), 400)
    return notes, None


class AdminDamageClaimList(Resource):
    @admin_required()
    def get(self):
        """status: open (Standard) | all | <Status>. Mit Namen, Anzeige, Zustandsberichten und Zustaendigkeit."""
        from core.damage_cases import OPEN, claim_dict
        status_filter = request.args.get('status', 'open')
        query = DamageClaim.query.order_by(DamageClaim.created_at.desc())
        if status_filter == 'open':
            query = query.filter(DamageClaim.status.in_(OPEN))
        elif status_filter != 'all':
            query = query.filter(DamageClaim.status == status_filter)
        return make_response(jsonify([claim_dict(c, admin=True) for c in query.limit(300).all()]), 200)

api.add_resource(AdminDamageClaimList, '/admin/damage_claims')

class AdminResolveDamageClaim(Resource):
    @admin_required()
    @handle_stripe_errors
    def patch(self, id):
        """{status, resolution_notes, deposit_amount_applied_cents}. Status: under_review (Pruefung starten),
        settled (Einigung), confirmed (Schaden bestaetigt -> Eintrag bei der Anzeige), dismissed; resolved_deposit/
        resolved_insurer nur mit reservierter Kaution. Die Begruendung geht an beide Seiten (Pflicht beim Abschluss)."""
        from core.damage_cases import DEPOSIT_STATUSES, OPEN, claim_dict, resolve
        claim = DamageClaim.query.get(id)
        if not claim or not claim.agreement:
            return make_response({"error": "Schadensfall nicht gefunden"}, 404)
        if claim.status not in OPEN:
            return make_response({"error": "Der Fall ist schon abgeschlossen"}, 409)
        data = request.get_json() or {}
        new_status = data.get('status')
        if new_status not in ('under_review', 'settled', 'confirmed', 'dismissed') + DEPOSIT_STATUSES:
            return make_response({"error": "Ungültiger Status"}, 400)
        if new_status == 'under_review' and claim.status == 'under_review':
            return make_response({"error": "Die Prüfung läuft schon"}, 409)   # sonst doppelte Glocke an beide Seiten (F47)
        ag = claim.agreement
        if new_status in DEPOSIT_STATUSES and not (ag.deposit_status == 'authorized' and ag.deposit_provider_reference):
            return make_response({"error": "Es gibt keine reservierte Kaution (Beta ohne Zahlungen) – bitte 'Schaden bestätigt' nutzen"}, 400)
        text = ' '.join(str(data.get('resolution_notes') or '').split())[:1500]
        if new_status != 'under_review' and len(text) < 10:
            return make_response({"error": "Bitte begründen (mind. 10 Zeichen) – beide Seiten bekommen den Text"}, 400)
        try:
            raw = data.get('deposit_amount_applied_cents') or 0
            if isinstance(raw, bool):
                raise TypeError
            applied = max(0, int(raw))
        except (TypeError, ValueError, OverflowError):
            return make_response({"error": "Betrag ungültig"}, 400)
        deposit = ag.deposit_amount_cents or 0
        if applied > deposit:   # vorher wurde jede Zahl gespeichert, auch ohne Kaution (Feld-Sonde 22.11.)
            return make_response({"error": f"Der Betrag ist höher als die Kaution ({deposit / 100:.2f} €)".replace('.', ',') if deposit
                                  else "Es gibt keine Kaution, die angerechnet werden könnte"}, 400)
        resolve(claim, new_status, text, get_current_user_identity()['id'], applied)
        log_admin_action(get_current_user_identity()['id'], 'resolve_damage_claim', 'damage_claim', id,
                         {'status': new_status, 'deposit_amount_applied_cents': applied})
        db.session.commit()
        return make_response(claim_dict(claim, admin=True), 200)

api.add_resource(AdminResolveDamageClaim, '/admin/damage_claims/<int:id>')

class AdminFeedbackList(Resource):
    @admin_required()
    def get(self):
        status_filter = request.args.get('status')
        q = FeedbackSubmission.query
        if status_filter and status_filter != 'all':
            q = q.filter_by(status=status_filter)
        submissions = q.order_by(FeedbackSubmission.created_at.desc()).limit(500).all()
        # Nur was die Liste zeigt (vorher kam das ganze Konto der absendenden Person mit, 2026-10-20)
        def row(f):
            person = f.user or f.owner
            return {'id': f.id, 'category': f.category, 'message': f.message, 'page_url': f.page_url, 'status': f.status,
                    'contact_email': f.contact_email, 'admin_notes': f.admin_notes,
                    'subject': f.subject, 'contact_name': f.contact_name, 'reference': f.reference,
                    'created_at': utc_iso(f.created_at), 'resolved_at': utc_iso(f.resolved_at),
                    'sender': {'type': 'user' if f.user else 'owner', 'id': person.id,
                               'name': f'{person.firstName} {person.lastName}'.strip()} if person else None}
        return make_response([row(f) for f in submissions], 200)

api.add_resource(AdminFeedbackList, '/admin/feedback')

class AdminFeedbackByID(Resource):
    @admin_required()
    def patch(self, id):
        submission = FeedbackSubmission.query.get(id)
        if not submission:
            return make_response({"error": "Feedback nicht gefunden"}, 404)
        data = request.get_json() or {}
        notes, error = _admin_notes(data) if 'admin_notes' in data else (None, None)   # vorher: jeder Typ, jede Laenge (Feld-Sonde 22.11.)
        if error:
            return error
        if 'status' in data and data['status'] in ('open', 'resolved') and data['status'] != submission.status:
            submission.status = data['status']
            submission.resolved_at = datetime.utcnow() if data['status'] == 'resolved' else None
            from core.cases import system_note
            system_note('feedback', id, 'Erledigt' if data['status'] == 'resolved' else 'Wieder geöffnet')
            log_admin_action(get_current_user_identity()['id'], f'feedback_{data["status"]}', 'feedback', id)
        if 'admin_notes' in data:
            submission.admin_notes = notes
        db.session.commit()
        return make_response(submission.to_dict(), 200)

api.add_resource(AdminFeedbackByID, '/admin/feedback/<int:id>')

class AdminStats(Resource):
    @admin_required()
    def get(self):
        stats = {
            'total_users': User.query.count(),
            'total_owners': EquipmentOwner.query.count(),
            'total_equipment': Equipment.query.count(),
            # 'active' = bezahlt/aktiviert, Ausleihe läuft gerade (siehe activate_rental_agreement).
            # 'both-accepted' ist nur "angenommen, Checkout steht noch aus" -- kein aktiver Verleih.
            'active_agreements': RentalAgreement.query.filter(
                RentalAgreement.agreement_status == 'active'
            ).count(),
            'pending_checkout': RentalAgreement.query.filter(
                RentalAgreement.agreement_status == 'both-accepted'
            ).count(),
            'open_reports': Report.query.filter(Report.status.in_(('pending', 'investigating'))).count(),
            'total_reports': Report.query.count(),
            'open_damage_claims': DamageClaim.query.filter(
                DamageClaim.status.in_(['reported', 'under_review'])
            ).count(),
            'open_feedback': FeedbackSubmission.query.filter_by(status='open').count(),
            'open_org_applications': Organization.query.filter_by(status='pending').count(),
            'open_org_licenses': Organization.query.filter(Organization.status == 'active', Organization.plan != 'pro',
                                                           Organization.plan_requested_at.isnot(None),
                                                           Organization.plan_review_status.is_(None)).count(),
            'open_community_requests': Equipment.query.filter_by(community_status='pending').count(),
        }
        from models import CommunityEdit, CspViolation
        stats['open_community_edits'] = CommunityEdit.query.filter_by(status='open').count()
        stats['open_value_reviews'] = Equipment.query.filter(Equipment.is_active.is_(True),
                                                             Equipment.value_status.in_(('needs_review', 'manual_required'))).count()
        stats['csp_violations'] = db.session.query(db.func.coalesce(db.func.sum(CspViolation.count), 0)).scalar()
        stats['open_total'] = sum(stats[k] for k in ('open_reports', 'open_damage_claims', 'open_feedback', 'open_org_applications',
                                                     'open_org_licenses', 'open_community_requests', 'open_community_edits',
                                                     'open_value_reviews'))
        return make_response(jsonify(stats), 200)

api.add_resource(AdminStats, '/admin/stats')

class AdminUserList(Resource):
    @admin_required()
    def get(self):
        return make_response(jsonify([_list_row(u) for u in User.query.all()]), 200)

api.add_resource(AdminUserList, '/admin/users')

# Listen im Admin-Bereich nur mit dem, was die Tabellen zeigen (2026-10-20, Datensparsamkeit Art. 5 DSGVO): vorher kamen
# fuer ALLE Konten Telefon, Adresse, Geburtsdatum, Bio usw. entschluesselt mit. Details gibt es je Person (/admin/user/<id>/detail).
LIST_FIELDS = ('id', 'firstName', 'lastName', 'email', 'city', 'is_admin', 'is_super_admin', 'email_verified_at',
               'is_account_locked', 'account_locked_until', 'account_locked_reason', 'is_activity_restricted',
               'activity_restricted_until', 'activity_restricted_reason', 'anonymized_at', 'created_at', 'last_login_at',
               'deletion_requested_at')


def _list_row(entity):
    row = {}
    for field in LIST_FIELDS:
        if hasattr(entity, field):
            value = getattr(entity, field)
            row[field] = utc_iso(value) if isinstance(value, datetime) else value
    # Minderjaehrig ohne Zustimmung der Eltern (nur der Hinweis, kein Geburtsdatum in der Liste)
    birth = getattr(entity, 'date_of_birth', None)
    if birth:
        from core.rental_flow import today_local
        t = today_local()
        age = t.year - birth.year - ((t.month, t.day) < (birth.month, birth.day))
        row['minor_pending'] = age < 18 and not getattr(entity, 'parental_consent_at', None)
    else:
        row['minor_pending'] = False
    return row


def _admin_anonymize(entity, role, identity):
    """Loeschen durch die Moderation = derselbe Weg wie Selbst-Loeschung (core/account_deletion.py): erst offene Faelle
    pruefen, dann anonymisieren. Vorher db.session.delete() -- riss per cascade Bewertungen, die ANDERE ueber die Person
    geschrieben hatten, mit (genau der Fehler, den anonymize_account behebt). 2026-10-20."""
    from core.account_deletion import anonymize_person, person_blockers
    if getattr(entity, 'anonymized_at', None):
        return make_response(jsonify({"error": "Konto ist schon gelöscht"}), 409)
    blockers = person_blockers(entity, role)   # Nutzerkonto + Anbieter-Konto derselben Person (2026-10-21)
    if blockers:
        return make_response(jsonify({"error": "Erst klären: " + ', '.join(blockers), "blockers": blockers}), 409)
    log_admin_action(identity['id'], f'delete_{role}', role, entity.id, {'name': f'{entity.firstName} {entity.lastName}'})
    anonymize_person(entity)
    db.session.commit()
    return make_response(jsonify({"message": "Konto gelöscht (anonymisiert)"}), 200)


class AdminUserDetail(Resource):
    @admin_required()
    def patch(self, id):
        user = User.query.get(id)
        if not user:
            return make_response(jsonify({"error": "Benutzer nicht gefunden"}), 404)
        identity = get_current_user_identity()
        data = request.get_json(silent=True) or {}
        if 'is_admin' in data and not isinstance(data['is_admin'], bool):   # vorher Text -> 500 beim Speichern (2026-10-27)
            return make_response(jsonify({"error": "is_admin: true oder false"}), 400)
        # Prevent self-demotion
        if 'is_admin' in data and not data['is_admin'] and identity['id'] == id:
            return make_response(jsonify({"error": "Eigene Admin-Rechte können nicht entfernt werden"}), 400)
        # Only super-admins can change admin status
        if 'is_admin' in data and not identity.get('is_super_admin'):
            return make_response(jsonify({"error": "Nur Super-Admins können Admin-Rechte vergeben oder entziehen"}), 403)
        # on_vacation bewusst NICHT hier -- das ist der freiwillige Selbstbedienungs-
        # schalter der Person selbst (siehe OwnerEditForm.jsx), Admin-Massnahmen laufen
        # seit 2026-09-24 ueber die eigenstaendigen Felder/Endpoints (s.u. /restriction).
        for key in ['is_admin']:
            if key in data:
                setattr(user, key, data[key])
        log_admin_action(identity['id'], 'update_user', 'user', id, {key: data[key] for key in ('is_admin',) if key in data})   # nur das Gemeinte, nicht beliebige Zusatzfelder (Feld-Sonde 22.11.)
        db.session.commit()
        return make_response(jsonify(user.to_dict(rules=('-_password_hash',))), 200)

    @admin_required()
    def delete(self, id):
        user = User.query.get(id)
        if not user:
            return make_response(jsonify({"error": "Benutzer nicht gefunden"}), 404)
        identity = get_current_user_identity()
        if identity['id'] == id:
            return make_response(jsonify({"error": "Eigenen Account kann man nicht löschen"}), 400)
        if not identity.get('is_super_admin'):
            return make_response(jsonify({"error": "Nur Super-Admins können Benutzer löschen"}), 403)
        return _admin_anonymize(user, 'user', identity)

api.add_resource(AdminUserDetail, '/admin/user/<int:id>')

class AdminUserRestriction(Resource):
    """Sperr-Typ 1 (kompletter Zugriffsentzug, 'lock') und Typ 2 (gezielte
    Aktivitaetssperre, 'activity') fuer Nutzer. Body: {"type": "lock"|"activity",
    "action": "apply"|"lift", "duration_days": int|null, "reason": str|null}.
    duration_days=null (oder Feld weglassen) bedeutet unbefristet."""
    @admin_required()
    def patch(self, id):
        user = User.query.get(id)
        if not user:
            return make_response(jsonify({"error": "Benutzer nicht gefunden"}), 404)
        data = request.get_json() or {}
        # Aufheben geht auch bei Admins (2026-10-16): Wer gesperrt war und danach Admin wurde, kam sonst nie wieder
        # heraus -- seit Admin-Rechte bei jeder Anfrage geprueft werden, gilt die Sperre auch fuer Admins.
        if user.is_admin and data.get('action') != 'lift':
            return make_response(jsonify({"error": "Admin-Accounts können nicht gesperrt werden"}), 400)
        identity = get_current_user_identity()
        ok, err = apply_admin_restriction(
            user, 'user', data.get('type'), data.get('action'),
            data.get('duration_days'), data.get('reason'), identity
        )
        if not ok:
            return err
        db.session.commit()
        return make_response(jsonify(user.to_dict(rules=('-_password_hash',))), 200)

api.add_resource(AdminUserRestriction, '/admin/user/<int:id>/restriction')

class AdminOwnerList(Resource):
    @admin_required()
    def get(self):
        from core.system_accounts import system_kind
        counts = dict(db.session.query(Equipment.owner_id, db.func.count(Equipment.id)).group_by(Equipment.owner_id).all())
        rows = []
        for o in EquipmentOwner.query.all():
            row = _list_row(o)
            row['equipment_count'], row['system'] = counts.get(o.id, 0), system_kind(o)
            rows.append(row)
        return make_response(jsonify(rows), 200)

api.add_resource(AdminOwnerList, '/admin/owners')

class AdminOwnerDetail(Resource):
    @admin_required()
    def delete(self, id):
        owner = EquipmentOwner.query.get(id)
        if not owner:
            return make_response(jsonify({"error": "Anbieter nicht gefunden"}), 404)
        identity = get_current_user_identity()
        if not identity.get('is_super_admin'):
            return make_response(jsonify({"error": "Nur Super-Admins können Anbieter löschen"}), 403)
        from core.system_accounts import is_system_owner
        if is_system_owner(owner):
            return make_response(jsonify({"error": "System-Konto (Community/Institution) – nicht löschbar"}), 400)
        return _admin_anonymize(owner, 'owner', identity)

api.add_resource(AdminOwnerDetail, '/admin/owner/<int:id>')

class AdminOwnerRestriction(Resource):
    """Wie AdminUserRestriction, fuer Anbieter -- siehe Kommentar dort."""
    @admin_required()
    def patch(self, id):
        owner = EquipmentOwner.query.get(id)
        if not owner:
            return make_response(jsonify({"error": "Anbieter nicht gefunden"}), 404)
        identity = get_current_user_identity()
        data = request.get_json() or {}
        from core.system_accounts import is_system_owner
        if is_system_owner(owner) and data.get('action') != 'lift':
            return make_response(jsonify({"error": "System-Konto (Community/Institution) – nicht sperrbar; bei Institutionen bitte die Personen sperren"}), 400)
        ok, err = apply_admin_restriction(
            owner, 'owner', data.get('type'), data.get('action'),
            data.get('duration_days'), data.get('reason'), identity
        )
        if not ok:
            return err
        db.session.commit()
        return make_response(jsonify(owner.to_dict(rules=('-_password_hash',))), 200)

api.add_resource(AdminOwnerRestriction, '/admin/owner/<int:id>/restriction')

class AdminEquipmentList(Resource):
    @admin_required()
    def get(self):
        # Ohne das ganze Anbieter-Konto (vorher je Anzeige Adresse, Telefon usw. des Anbieters, 2026-10-20)
        fields = ('id', 'name', 'make', 'model', 'type', 'sub_type', 'listing_type', 'intent', 'city', 'state', 'is_active',
                  'is_community_owned', 'community_status', 'estimated_value', 'value_tier', 'value_status', 'condition_grade',
                  'purchase_price', 'purchase_year', 'owner_id', 'org_id', 'listed_at', 'moderation_hidden_at', 'moderation_reason')
        owners = {o.id: o for o in EquipmentOwner.query.all()}
        rows = []
        for e in Equipment.query.all():
            row = {f: (utc_iso(getattr(e, f)) if isinstance(getattr(e, f), datetime) else getattr(e, f)) for f in fields}
            o = owners.get(e.owner_id)
            row['owner'] = {'id': o.id, 'firstName': o.firstName, 'lastName': o.lastName} if o else None
            rows.append(row)
        return make_response(jsonify(rows), 200)

api.add_resource(AdminEquipmentList, '/admin/equipment')

class AdminEquipmentDetail(Resource):
    @admin_required()
    def patch(self, id):
        eq = Equipment.query.get(id)
        if not eq:
            return make_response(jsonify({"error": "Anzeige nicht gefunden"}), 404)
        data = request.get_json() or {}

        if 'value_status' in data and data['value_status'] not in ('auto_approved', 'needs_review', 'manual_required'):
            return make_response(jsonify({"error": "Ungültiger Wert-Status"}), 400)
        if 'value_tier' in data and (isinstance(data['value_tier'], bool) or data['value_tier'] not in (1, 2, 3, 4)):   # true zaehlte als 1
            return make_response(jsonify({"error": "value_tier muss 1-4 sein"}), 400)

        if 'estimated_value' in data:
            try:
                if isinstance(data['estimated_value'], bool):
                    raise TypeError   # true zaehlte vorher als 1
                value = float(data['estimated_value'])
            except (TypeError, ValueError):
                return make_response(jsonify({"error": "estimated_value muss eine Zahl sein"}), 400)
            if not 0 <= value <= MAX_PURCHASE_EUR:   # "nan" und "inf" bestehen float(), nicht diesen Vergleich (F239); vorher auch negativ und unbegrenzt
                return make_response(jsonify({"error": f"estimated_value muss zwischen 0 und {MAX_PURCHASE_EUR} liegen"}), 400)
            eq.estimated_value = value
        if 'value_tier' in data:
            eq.value_tier = data['value_tier']
        if 'value_status' in data:
            eq.value_status = data['value_status']

        identity = get_current_user_identity()
        log_admin_action(identity['id'], 'review_equipment_value', 'equipment', id, {
            'estimated_value': eq.estimated_value, 'value_tier': eq.value_tier, 'value_status': eq.value_status,
        })
        db.session.commit()
        return make_response(jsonify(eq.to_dict(rules=(
            '-owner', '-cart_item', '-equipment_price', '-images', '-featured_equipment',
            '-user_favorite', '-state_history', '-status', '-equipment_state_summary', '-orders',
        ))), 200)

    @admin_required()
    def delete(self, id):
        """Anzeige durch die Moderation entfernen. Mit Begruendung an den Anbieter (wie Art. 17 DSA). Hat sie eine Historie
        (Anfragen/Ausleihen), wird sie nur aus dem Katalog genommen -- ein hartes Loeschen riss per cascade Ausleihen und
        Bewertungen anderer mit (gleiche Regel wie beim Anbieter selbst, EquipmentByID.delete). 2026-10-20."""
        from models import CartItem
        eq = Equipment.query.get(id)
        if not eq:
            return make_response(jsonify({"error": "Anzeige nicht gefunden"}), 404)
        reason = ' '.join(str((request.get_json(silent=True) or {}).get('reason') or request.args.get('reason') or '').split())[:1000]
        if len(reason) < 10:
            return make_response(jsonify({"error": "Bitte begründen (mind. 10 Zeichen) – der Anbieter bekommt den Text"}), 400)
        identity = get_current_user_identity()
        from core.listing_removal import history_counts, remove_listing
        archived = bool(history_counts(id))   # gleiche Regel wie ueberall (F59): Historie -> nur archivieren
        log_admin_action(identity['id'], 'archive_equipment' if archived else 'delete_equipment', 'equipment', id,
                         {'name': eq.name, 'owner_id': eq.owner_id, 'reason': reason})
        create_notification(eq.owner_id, 'owner', 'Anzeige von der Moderation entfernt',
                            f'„{eq.name}“ wurde entfernt. Begründung: {reason} Wenn du das für falsch hältst, schreib uns über '
                            'das Kontaktformular.', notif_type='action', action_url=f'/contact/us?bezug=equipment:{id}', action_label='Widersprechen')
        if archived:
            eq.moderation_hidden_at, eq.moderation_reason = datetime.utcnow(), reason   # Anbieter:in kann nicht selbst reaktivieren
        remove_listing(eq)
        db.session.commit()
        return make_response(jsonify({"message": "Anzeige archiviert (Historie bleibt)" if archived else "Anzeige gelöscht",
                                      "archived": archived}), 200)

api.add_resource(AdminEquipmentDetail, '/admin/equipment/<int:id>')


class AdminEquipmentTip(Resource):
    """Tipp der Woche (core/listing_promo.py): POST {note?, days?} setzt, DELETE beendet. Anbieter:in bekommt eine Glocke."""
    @admin_required()
    def post(self, id):
        from core.listing_promo import MAX_TIPS, TIP_DAYS, current_tips
        from models import FeaturedEquipment
        eq = Equipment.query.get(id)
        if not eq or not eq.is_active or eq.org_visibility == 'internal':
            return make_response(jsonify({"error": "Nur aktive, öffentliche Anzeigen können Tipp sein"}), 400)
        if any(t.equipment_id == id for t in current_tips()):
            return make_response(jsonify({"error": "Ist schon Tipp der Woche"}), 409)
        if len(current_tips()) >= MAX_TIPS:
            return make_response(jsonify({"error": f"Höchstens {MAX_TIPS} Tipps gleichzeitig – beende zuerst einen"}), 409)
        data = request.get_json(silent=True) or {}
        try:
            if isinstance(data.get('days'), bool):
                raise TypeError   # true zaehlte als 1 Tag
            days = max(1, min(31, int(data.get('days') or TIP_DAYS)))
        except (TypeError, ValueError, OverflowError):
            days = TIP_DAYS
        note = ' '.join(str(data.get('note') or '').split())[:200] or None
        now = datetime.utcnow()
        identity = get_current_user_identity()
        db.session.add(FeaturedEquipment(equipment_id=id, admin_id=identity['id'], note=note, starts_at=now,
                                         ends_at=now + timedelta(days=days)))
        create_notification(eq.owner_id, 'owner', '⭐ Deine Anzeige ist Tipp der Woche',
                            f'„{eq.name}“ steht jetzt {days} Tage oben in Entdecken.' + (f' {note}' if note else ''),
                            action_url=f'/equipment/{id}', action_label='Ansehen')
        log_admin_action(identity['id'], 'equipment_tip', 'equipment', id, {'days': days, 'note': note})
        db.session.commit()
        return make_response(jsonify({"ok": True, "ends_at": (now + timedelta(days=days)).isoformat() + 'Z'}), 201)

    @admin_required()
    def delete(self, id):
        from core.listing_promo import current_tips
        rows = [t for t in current_tips() if t.equipment_id == id]
        if not rows:
            return make_response(jsonify({"error": "Kein aktueller Tipp"}), 404)
        for row in rows:
            row.ends_at = datetime.utcnow()
        log_admin_action(get_current_user_identity()['id'], 'equipment_tip_end', 'equipment', id)
        db.session.commit()
        return make_response(jsonify({"ok": True}), 200)

api.add_resource(AdminEquipmentTip, '/admin/equipment/<int:id>/tip')

class AdminReportList(Resource):
    @admin_required()
    def get(self):
        status_filter = request.args.get('status', None)
        query = Report.query.order_by(Report.created_at.desc())
        if status_filter:
            query = query.filter(Report.status == status_filter)
        reports = query.limit(500).all()
        # Namen statt "User #5" (2026-10-20); Admin-Konten melden als Nutzerkonto
        def name(kind, pid):
            p = (EquipmentOwner if kind == 'owner' else User).query.get(pid) if pid else None
            return f'{p.firstName or ""} {p.lastName or ""}'.strip() if p else None
        out = []
        for r in reports:
            d = r.to_dict()
            d['reporter_name'] = name('owner' if r.reporter_type == 'owner' else 'user', r.reporter_id)
            d['reported_name'] = name('owner', r.reported_owner_id) if r.reported_owner_id else name('user', r.reported_user_id)
            d.pop('evidence', None)   # Ausschnitt nur ueber /evidence (mit Protokoll-Eintrag)
            d['evidence_deleted_at'] = utc_iso(r.evidence_deleted_at)   # ISO mit Z (Safari liest das Mixin-Format nicht)
            out.append(d)
        return make_response(jsonify(out), 200)

api.add_resource(AdminReportList, '/admin/reports')

class AdminReportDetail(Resource):
    @admin_required()
    def get(self, id):
        report = Report.query.get(id)
        if not report:
            return make_response(jsonify({"error": "Meldung nicht gefunden"}), 404)
        return make_response(jsonify(report.to_dict()), 200)

    @admin_required()
    def patch(self, id):
        report = Report.query.get(id)
        if not report:
            return make_response(jsonify({"error": "Meldung nicht gefunden"}), 404)
        identity = get_current_user_identity()
        data = request.get_json()   # null/Liste faengt core/session_hooks.py schon vor der Route ab (400)
        notes, error = _admin_notes(data) if 'admin_notes' in data else (None, None)   # vorher: jeder Typ, jede Laenge (Feld-Sonde 22.11.)
        if error:
            return error
        changed = False
        log_details = {}

        # Status-Update
        new_status = data.get('status')
        valid_statuses = ['pending', 'investigating', 'resolved', 'dismissed']
        if new_status in ('resolved', 'dismissed') and report.status in ('resolved', 'dismissed') and new_status != report.status:
            # Entscheidung umdrehen = zweite, widerspruechliche Nachricht an die meldende Person (F47): erst wieder oeffnen
            return make_response(jsonify({"error": "Die Meldung ist schon entschieden. Bitte zuerst wieder öffnen."}), 409)
        if new_status and new_status in valid_statuses and new_status != report.status:
            log_details['old_status'] = report.status
            log_details['new_status'] = new_status
            report.status = new_status
            if new_status not in ('resolved', 'dismissed'):
                report.resolved_by = report.resolved_at = None   # wieder offen: "Bearbeitet am ..." gilt nicht mehr (Feld-Sonde 22.11.)
            if new_status in ('resolved', 'dismissed'):
                report.resolved_by = identity['id']
                report.resolved_at = datetime.utcnow()
                # Meldende Person erfuhr bei Personen-/Anzeigen-/Ausleih-Meldungen nie, dass etwas passiert ist (2026-10-20)
                reason = ' '.join(str(data.get('reason') or '').split())[:1000]
                create_notification(report.reporter_id, 'user' if report.reporter_type == 'admin' else report.reporter_type,
                                    'Deine Meldung wurde bearbeitet',
                                    ('Danke! Die Moderation hat Maßnahmen ergriffen.' if new_status == 'resolved'
                                     else 'Danke! Die Moderation hat keinen Verstoß festgestellt.') + (f' {reason}' if reason else ''),
                                    action_url='/meine-meldungen', action_label='Ansehen')
                from core.cases import close
                close('report', id, ('Erledigt' if new_status == 'resolved' else 'Kein Verstoß') + (f': {reason}' if reason else ''))
            elif new_status == 'investigating':
                from core.cases import system_note
                system_note('report', id, 'In Prüfung')
            changed = True

        # Admin-Notizen
        if 'admin_notes' in data:
            report.admin_notes = notes
            log_details['admin_notes_updated'] = True
            changed = True

        if changed:
            log_admin_action(identity['id'], 'update_report', 'report', id, log_details)
            db.session.commit()
            return make_response(jsonify(report.to_dict()), 200)
        return make_response(jsonify({"error": "Keine Änderungen"}), 400)

api.add_resource(AdminReportDetail, '/admin/report/<int:id>')


# --- Inhalts-Meldungen: Ausschnitt, mehr Zusammenhang, Entscheidung (2026-10-05) ----------
# Regeln: core/moderation.py. Admins sehen NUR den eingefrorenen Ausschnitt; jeder Abruf und
# jede Entscheidung steht im Admin-Protokoll (AdminAuditLog).

def _content_report_or_error(id):
    report = Report.query.get(id)
    if not report or not report.content_kind:
        return None, make_response(jsonify({"error": "Keine Inhalts-Meldung"}), 404)
    return report, None


class AdminReportEvidence(Resource):
    @admin_required()
    def get(self, id):
        report, error = _content_report_or_error(id)
        if error:
            return error
        if report.evidence is None:
            return make_response(jsonify({"error": "Der Ausschnitt wurde nach Ablauf der Frist gelöscht",
                                          "deleted_at": utc_iso(report.evidence_deleted_at)}), 410)
        identity = get_current_user_identity()
        log_admin_action(identity['id'], 'view_report_evidence', 'report', id, {'window': report.evidence_window})
        db.session.commit()
        item = moderation.load_item(report.content_kind, report.content_id)
        return make_response(jsonify({
            'evidence': json.loads(report.evidence),
            'window': report.evidence_window,
            'reporters': moderation.distinct_reporters(report.content_kind, report.content_id),
            'state': moderation.moderation_state(item) if item else 'deleted',
            'expansion_requested_at': utc_iso(report.expansion_requested_at),
            'expansion_answer': report.expansion_answer,
            'is_emergency': bool(report.is_emergency),
        }), 200)

api.add_resource(AdminReportEvidence, '/admin/report/<int:id>/evidence')


class AdminReportExpansionRequest(Resource):
    @admin_required()
    def post(self, id):
        report, error = _content_report_or_error(id)
        if error:
            return error
        if report.content_kind == 'comment':
            return make_response(jsonify({"error": "Kommentare sind öffentlich – da gibt es keinen weiteren Zusammenhang"}), 400)
        if report.expansion_requested_at:
            return make_response(jsonify({"error": "Schon angefragt"}), 409)
        report.expansion_requested_at = datetime.utcnow()
        create_notification(report.reporter_id, report.reporter_type, 'Bitte um mehr Zusammenhang',
                            f'Die Moderation bittet für deine Meldung #{report.id} um mehr Zusammenhang '
                            f'({moderation.EXPANDED_WINDOW} statt {moderation.WINDOW} Nachrichten davor und danach). '
                            'Du entscheidest selbst, ob du das freigibst.',
                            notif_type='action', action_url='/meine-meldungen', action_label='Entscheiden')
        identity = get_current_user_identity()
        log_admin_action(identity['id'], 'request_report_expansion', 'report', id)
        db.session.commit()
        return make_response(jsonify({"ok": True}), 200)

api.add_resource(AdminReportExpansionRequest, '/admin/report/<int:id>/request-expansion')


DECISION_TEXT = {
    'content_removed': 'Der Beitrag wurde entfernt.',
    'warning': 'Du erhältst eine Verwarnung.',
}


class AdminReportDecision(Resource):
    @admin_required()
    def post(self, id):
        """Entscheidung fuer den GANZEN Fall (alle offenen Meldungen zu diesem Inhalt):
        {decision: 'no_violation'|'content_removed'|'warning', reason}. Die gemeldete Person
        bekommt bei einer Massnahme eine Begruendung (wie Art. 17 DSA) und kann widersprechen."""
        report, error = _content_report_or_error(id)
        if error:
            return error
        data = request.get_json() or {}
        decision = data.get('decision')
        reason = clean_text(data.get('reason'))[:2000]
        if decision not in ('no_violation', 'content_removed', 'warning'):
            return make_response(jsonify({"error": "Ungültige Entscheidung"}), 400)
        if decision != 'no_violation' and not reason:
            return make_response(jsonify({"error": "Bitte begründe die Maßnahme – die Begründung geht an die gemeldete Person"}), 400)
        identity = get_current_user_identity()
        now = datetime.utcnow()
        item = moderation.load_item(report.content_kind, report.content_id)
        if item is not None:
            if decision == 'content_removed':
                item.removed_by_moderation_at = now
                item.content = ''
            elif decision == 'no_violation':
                item.hidden_by_reports_at = None
        case = {r.id: r for r in moderation.reports_for(report.content_kind, report.content_id, open_only=True)}
        case[report.id] = report
        for r in case.values():
            r.status = 'dismissed' if decision == 'no_violation' else 'resolved'
            r.resolved_by, r.resolved_at = identity['id'], now
            r.decision, r.decision_reason = decision, reason or None
            create_notification(r.reporter_id, r.reporter_type, 'Deine Meldung wurde bearbeitet',
                                'Danke! ' + ('Die Moderation hat keinen Verstoß festgestellt.' if decision == 'no_violation'
                                             else 'Die Moderation hat Maßnahmen ergriffen.'),
                                action_url='/meine-meldungen', action_label='Ansehen')
        if decision != 'no_violation':
            target_type = 'owner' if report.reported_owner_id else 'user'
            target_id = report.reported_owner_id or report.reported_user_id
            if target_id:
                label = moderation.CONTENT_CATEGORIES.get(report.category, report.category)
                create_notification(target_id, target_type, 'Entscheidung der Moderation',
                                    f'Nach einer Meldung („{label}“) hat die Moderation einen Beitrag von dir geprüft. '
                                    f'{DECISION_TEXT[str(decision)]} Begründung: {reason} '
                                    f'Wenn du das für falsch hältst, schreib uns über das Kontaktformular (Bezug: Meldung #{report.id}).',
                                    notif_type='action', action_url=f'/contact/us?bezug=report:{report.id}', action_label='Widersprechen')
        log_admin_action(identity['id'], 'decide_report', 'report', id,
                         {'decision': decision, 'reports': sorted(case), 'kind': report.content_kind})
        from core.cases import close
        for rid in case:
            close('report', rid, {'no_violation': 'Kein Verstoß', 'content_removed': 'Beitrag entfernt', 'warning': 'Verwarnung'}[decision]
                  + (f': {reason}' if reason else ''))
        db.session.commit()
        return make_response(jsonify({"ok": True, "reports": sorted(case)}), 200)

api.add_resource(AdminReportDecision, '/admin/report/<int:id>/decide')

MODERATION_ACTIONS = {
    'project': ('hide', 'unhide'), 'review': ('remove',), 'place_review': ('remove',), 'equipment': ('unhide',),
    'person': ('clear_image', 'clear_bio'),
}


class AdminModerate(Resource):
    """Gezielte Massnahme an einem Inhalt (2026-10-20, Vorbild Discord/Reddit-Moderation, DSA Art. 17): mit Begruendung an die
    betroffene Person und Widerspruchsweg; im Protokoll; optional Meldung (report_id) gleich als erledigt.
    {kind: project|review|place_review|person, id, action, reason, person_type (bei person), report_id}"""
    @admin_required()
    def post(self):
        from models import LocationReview, Project, Review
        data = request.get_json() or {}
        kind, action, oid = data.get('kind'), data.get('action'), record_id(data.get('id'))   # true zaehlte als Nummer 1 (Feld-Sonde 22.11.)
        reason = ' '.join(str(data.get('reason') or '').split())[:1000]
        if not isinstance(kind, str) or not isinstance(action, str) or action not in MODERATION_ACTIONS.get(kind, ()):   # Liste statt Text: "unhashable" (500)
            return make_response(jsonify({"error": "Unbekannte Maßnahme"}), 400)
        if action != 'unhide' and len(reason) < 10:   # Wieder-Erlauben braucht keine Begruendung
            return make_response(jsonify({"error": "Bitte begründen (mind. 10 Zeichen) – die Person bekommt den Text"}), 400)
        if oid is None:
            return make_response(jsonify({"error": "Nummer ungültig"}), 400)
        report_id = record_id(data.get('report_id')) if data.get('report_id') else None
        if data.get('report_id') and report_id is None:   # sonst wurde die Massnahme getroffen und die Meldung blieb still offen
            return make_response(jsonify({"error": "Meldungs-Nummer ungültig"}), 400)
        identity = get_current_user_identity()
        target, text, details = None, '', {}
        if kind == 'project':
            p = Project.query.get(oid)
            if not p:
                return make_response(jsonify({"error": "Projekt nicht gefunden"}), 404)
            target = ('owner', p.owner_id) if p.owner_id else ('user', p.user_id)
            if action == 'hide':
                p.is_published, p.moderation_hidden_at, p.moderation_reason = False, datetime.utcnow(), reason
                text = f'Dein Projekt „{p.title}“ wurde von der Moderation verborgen. Begründung: {reason}'
            else:
                p.moderation_hidden_at, p.moderation_reason = None, None
                text = f'Dein Projekt „{p.title}“ darf wieder veröffentlicht werden.' + (f' {reason}' if reason else '')
            details = {'title': p.title}
        elif kind == 'equipment':
            eq = Equipment.query.get(oid)
            if not eq:
                return make_response(jsonify({"error": "Anzeige nicht gefunden"}), 404)
            target = ('owner', eq.owner_id)
            eq.moderation_hidden_at, eq.moderation_reason = None, None
            text = f'Deine Anzeige „{eq.name}“ darf wieder aktiviert werden (Meine Anzeigen → Reaktivieren).' + (f' {reason}' if reason else '')
            details = {'name': eq.name}
        elif kind == 'review':
            r = Review.query.get(oid)
            if not r:
                return make_response(jsonify({"error": "Bewertung nicht gefunden"}), 404)
            target = ('owner', r.owner_id) if r.reviewer_type == 'owner' else ('user', r.user_id)
            details = {'stars': r.review_stars, 'comment': (r.review_comment or '')[:300]}
            db.session.delete(r)
            text = f'Eine Bewertung von dir wurde von der Moderation entfernt. Begründung: {reason}'
        elif kind == 'place_review':
            r = LocationReview.query.get(oid)
            if not r:
                return make_response(jsonify({"error": "Ortsbericht nicht gefunden"}), 404)
            target = (r.reviewer_type, r.reviewer_id)
            details = {'equipment_id': r.equipment_id, 'notes': (r.notes or '')[:300]}
            db.session.delete(r)
            text = f'Ein Ortsbericht von dir wurde von der Moderation entfernt. Begründung: {reason}'
        else:
            ptype = data.get('person_type')
            person = (EquipmentOwner if ptype == 'owner' else User).query.get(oid) if ptype in ('user', 'owner') else None
            if not person:
                return make_response(jsonify({"error": "Person nicht gefunden"}), 404)
            target = (ptype, person.id)
            if action == 'clear_image':
                details = {'image': person.profileImage}
                person.profileImage = None
                text = f'Dein Profilbild wurde von der Moderation entfernt. Begründung: {reason}'
            else:
                details = {'bio': (person.bio or '')[:300]}
                person.bio = None
                text = f'Dein Profiltext wurde von der Moderation entfernt. Begründung: {reason}'
        if target and target[1]:
            ref = f'{target[0]}:{target[1]}' if kind == 'person' else f'{kind}:{oid}'
            create_notification(target[1], target[0], 'Entscheidung der Moderation', text + ' Wenn du das für falsch hältst, schreib uns über '
                                'das Kontaktformular.', notif_type='action', action_url=f'/contact/us?bezug={ref}', action_label='Widersprechen')
        # Personen wie bei Sperren als 'user'/'owner' (Protokoll-Filter je Konto, Widerspruch 'user:7' findet beides)
        log_admin_action(identity['id'], f'moderate_{kind}_{action}', target[0] if kind == 'person' else kind, oid, {**details, 'reason': reason})
        rid = report_id
        if rid:
            rep = Report.query.get(rid)
            if rep and rep.status in ('pending', 'investigating'):
                rep.status, rep.resolved_by, rep.resolved_at = 'resolved', identity['id'], datetime.utcnow()
                rep.decision, rep.decision_reason = f'{kind}_{action}', reason
                create_notification(rep.reporter_id, 'user' if rep.reporter_type == 'admin' else rep.reporter_type,
                                    'Deine Meldung wurde bearbeitet', 'Danke! Die Moderation hat Maßnahmen ergriffen.',
                                    action_url='/meine-meldungen', action_label='Ansehen')
                from core.cases import close
                close('report', rid, f'Maßnahme: {kind} {action} – {reason}')
        db.session.commit()
        return make_response(jsonify({"ok": True}), 200)


api.add_resource(AdminModerate, '/admin/moderate')


class AdminCsp(Resource):
    @admin_required()
    def get(self):
        """Gezaehlte CSP-Meldungen (meiste zuerst), fuer die Entscheidung "CSP scharf schalten" (CREWKIT_PROJEKTAUFBAU 20.2)."""
        from models import CspViolation
        rows = CspViolation.query.order_by(CspViolation.count.desc()).limit(300).all()
        return make_response(jsonify([{'id': r.id, 'directive': r.directive, 'blocked': r.blocked, 'page': r.page, 'source': r.source,
                                       'count': r.count, 'first_seen': utc_iso(r.first_seen), 'last_seen': utc_iso(r.last_seen)}
                                      for r in rows]), 200)

    @admin_required()
    def delete(self):
        """Zaehler leeren (nur Super-Admin), z. B. nach einer Korrektur, um neu zu beobachten."""
        from models import CspViolation
        identity = get_current_user_identity()
        if not identity.get('is_super_admin'):
            return make_response(jsonify({"error": "Nur Super-Admins"}), 403)
        CspViolation.query.delete()
        log_admin_action(identity['id'], 'csp_reset', 'system', 0)
        db.session.commit()
        return make_response(jsonify({"ok": True}), 200)


api.add_resource(AdminCsp, '/admin/csp')


class AdminAgreements(Resource):
    @admin_required()
    def get(self):
        """Ausleihen fuer die Moderation: q (Name/Anzeige), status, nur_faelle=1 (offener Schadensfall). Hoechstens 200."""
        from core.admin_agreements import row
        q = RentalAgreement.query.order_by(RentalAgreement.id.desc())
        status = request.args.get('status')
        if status:
            q = q.filter(RentalAgreement.agreement_status == status)
        rows = [row(a) for a in q.limit(600).all()]
        term = (request.args.get('q') or '').strip().lower()
        if term:
            rows = [r for r in rows if term in (r['label'] or '').lower() or term in r['renter']['name'].lower()
                    or term in r['owner']['name'].lower() or term == str(r['id'])]
        if request.args.get('nur_faelle') == '1':
            rows = [r for r in rows if r['open_claims']]
        return make_response(jsonify(rows[:200]), 200)


class AdminAgreementDetail(Resource):
    @admin_required()
    def get(self, id):
        from core.admin_agreements import detail
        ag = RentalAgreement.query.get(id)
        if not ag:
            return make_response(jsonify({"error": "Ausleihe nicht gefunden"}), 404)
        log_admin_action(get_current_user_identity()['id'], 'view_agreement', 'agreement', id)
        db.session.commit()
        return make_response(jsonify(detail(ag)), 200)


api.add_resource(AdminAgreements, '/admin/agreements')
api.add_resource(AdminAgreementDetail, '/admin/agreements/<int:id>')


class AdminAuditLogList(Resource):
    @admin_required()
    def get(self):
        identity = get_current_user_identity()
        query = AdminAuditLog.query.order_by(AdminAuditLog.created_at.desc())
        if not identity.get('is_super_admin'):
            # Moderators only see their own actions
            query = query.filter_by(admin_id=identity['id'])
        # Filter (2026-10-20): Aktion beginnt mit ..., Ziel-Art/-Nummer
        if request.args.get('action'):
            query = query.filter(AdminAuditLog.action.like(request.args['action'].strip()[:40] + '%'))
        if request.args.get('target_type'):
            query = query.filter(AdminAuditLog.target_type == request.args['target_type'])
        if record_id(request.args.get('target_id')):   # F198: "²" oder 5000 Ziffern gaben ValueError (500)
            query = query.filter(AdminAuditLog.target_id == record_id(request.args['target_id']))
        logs = query.limit(300).all()
        # Enrich with admin name
        admin_cache = {}
        result = []
        for l in logs:
            d = l.to_dict()
            if l.admin_id not in admin_cache:
                admin_user = User.query.get(l.admin_id)
                admin_cache[l.admin_id] = f'{admin_user.firstName} {admin_user.lastName}' if admin_user else f'Admin #{l.admin_id}'
            d['admin_name'] = admin_cache[l.admin_id]
            result.append(d)
        return make_response(jsonify(result), 200)

api.add_resource(AdminAuditLogList, '/admin/audit-log')

class AdminSendMessage(Resource):
    @admin_required()
    def post(self):
        identity = get_current_user_identity()
        data = request.get_json() or {}
        recipient_id = record_id(data.get('recipient_id'))   # true zaehlte als Nummer 1, Liste stuerzte ab (Feld-Sonde 22.11.)
        recipient_type = data.get('recipient_type')  # 'user' or 'owner'
        subject = ' '.join(clean_text(data.get('subject')).split())[:200]   # vorher ohne Grenze
        content = clean_text(data.get('content'))   # nur Leerzeichen zaehlten als Nachricht

        if not recipient_id or not recipient_type or not content:
            return make_response(jsonify({"error": "Empfänger und Nachricht sind erforderlich"}), 400)
        if len(content) > MAX_ADMIN_MESSAGE_LEN:
            return make_response(jsonify({"error": f"Nachricht ist zu lang (max. {MAX_ADMIN_MESSAGE_LEN} Zeichen)"}), 400)

        # Verify recipient exists
        if recipient_type == 'user':
            recipient = User.query.get(recipient_id)
        elif recipient_type == 'owner':
            recipient = EquipmentOwner.query.get(recipient_id)
        else:
            return make_response(jsonify({"error": "Ungültiger Empfänger-Typ"}), 400)

        from core.sessions import is_reachable   # geloeschte und nie bestaetigte Konten gibt es fuer andere nicht (wie bei /thread/start, Feld-Sonde 22.11.)
        if not recipient or not is_reachable(recipient):
            return make_response(jsonify({"error": "Empfänger nicht gefunden"}), 404)

        # Create thread
        new_thread = Thread(
            subject=subject or 'Nachricht vom Admin',
            source='admin',
        )
        db.session.add(new_thread)
        db.session.flush()

        # Create message
        new_message = Message(
            sender_id=identity['id'],
            recipient_id=recipient_id,
            user_type='admin',
            content=content,
            message_status='sent',
            created_at=datetime.utcnow(),
            thread_id=new_thread.id
        )
        db.session.add(new_message)

        # Create inbox entries
        # Admin is always a User, so UserInbox for admin
        admin_inbox = UserInbox(user_id=identity['id'], thread_id=new_thread.id)
        db.session.add(admin_inbox)

        # Recipient inbox
        if recipient_type == 'user':
            recipient_inbox = UserInbox(user_id=recipient_id, thread_id=new_thread.id)
        else:
            recipient_inbox = OwnerInbox(owner_id=recipient_id, thread_id=new_thread.id)
        db.session.add(recipient_inbox)
        # Teilnehmer (Nachrichtenliste /my/threads liest NUR diese) -- fehlte bis 2026-10-05:
        # Admin-Nachrichten erschienen bei der Empfaenger:in gar nicht und waren nicht beantwortbar.
        db.session.add(ThreadParticipant(thread_id=new_thread.id, participant_type='admin', participant_id=identity['id']))
        db.session.add(ThreadParticipant(thread_id=new_thread.id, participant_type=recipient_type, participant_id=recipient_id))

        log_admin_action(identity['id'], 'send_message', recipient_type, recipient_id, {
            'subject': subject,
            'thread_id': new_thread.id
        })

        db.session.commit()
        return make_response(jsonify({
            "message": "Nachricht gesendet",
            "thread_id": new_thread.id,
            "message_id": new_message.id
        }), 201)

api.add_resource(AdminSendMessage, '/admin/message')

class AdminUserStats(Resource):
    @admin_required()
    def get(self, id):
        user = User.query.get(id)
        if not user:
            return make_response(jsonify({"error": "Benutzer nicht gefunden"}), 404)

        reports_against = Report.query.filter(Report.reported_user_id == id).count()
        reports_filed = Report.query.filter(
            Report.reporter_id == id,
            Report.reporter_type == 'user'
        ).count()
        agreement_count = RentalAgreement.query.filter(RentalAgreement.user_id == id).count()

        user_data = user.to_dict()
        log_admin_action(get_current_user_identity()['id'], 'view_person', 'user', id)   # Detail = alle Daten -> Protokoll
        db.session.commit()
        user_data['reports_against'] = reports_against
        user_data['reports_filed'] = reports_filed
        user_data['agreement_count'] = agreement_count
        from core.two_factor import is_enabled
        user_data['two_factor'] = is_enabled('user', id)

        return make_response(jsonify(user_data), 200)

api.add_resource(AdminUserStats, '/admin/user/<int:id>/detail')

class AdminOwnerStats(Resource):
    @admin_required()
    def get(self, id):
        owner = EquipmentOwner.query.get(id)
        if not owner:
            return make_response(jsonify({"error": "Anbieter nicht gefunden"}), 404)

        equipment_count = Equipment.query.filter(Equipment.owner_id == id).count()
        log_admin_action(get_current_user_identity()['id'], 'view_person', 'owner', id)
        db.session.commit()
        reports_against = Report.query.filter(Report.reported_owner_id == id).count()
        reports_filed = Report.query.filter(
            Report.reporter_id == id,
            Report.reporter_type == 'owner'
        ).count()
        agreement_count = RentalAgreement.query.filter(RentalAgreement.owner_id == id).count()

        owner_data = owner.to_dict()
        owner_data['equipment_count'] = equipment_count
        owner_data['reports_against'] = reports_against
        owner_data['reports_filed'] = reports_filed
        owner_data['agreement_count'] = agreement_count
        from core.two_factor import is_enabled
        owner_data['two_factor'] = is_enabled('owner', id)

        return make_response(jsonify(owner_data), 200)

api.add_resource(AdminOwnerStats, '/admin/owner/<int:id>/detail')

class AdminRunMaintenance(Resource):
    @jwt_required()
    def post(self):
        identity = get_current_user_identity()
        if not identity.get('is_super_admin'):
            return make_response(jsonify({"error": "Nur Super-Admins"}), 403)
        failed = run_all_maintenance()
        if failed:   # einzelne Schritte gescheitert (Details im Server-Protokoll) -- die uebrigen sind gelaufen
            return make_response(jsonify({"ok": False, "message": "Maintenance-Jobs ausgeführt, aber nicht alle Schritte sind gelungen", "failed": failed}), 200)
        return make_response(jsonify({"ok": True, "message": "Maintenance-Jobs ausgeführt"}), 200)

api.add_resource(AdminRunMaintenance, '/admin/run-maintenance')

class AdminAnalytics(Resource):
    """GET /admin/analytics — Dashboard-Daten für Admins."""
    @jwt_required()
    def get(self):
        identity = get_current_user_identity()
        if identity.get('role') != 'admin':
            return make_response(jsonify({"error": "Kein Zugriff"}), 403)

        days = max(1, min(request.args.get('days', 30, type=int) or 30, 365))   # "?days=abc" -> 30 (vorher ValueError -> 500)

        # Tägliche Snapshots (letzte N Tage)
        from datetime import date as _date
        cutoff = datetime.utcnow().date() - timedelta(days=days)
        snapshots = AnalyticsDailySnapshot.query.filter(
            AnalyticsDailySnapshot.date >= cutoff
        ).order_by(AnalyticsDailySnapshot.date.asc()).all()

        # Heutige Live-Zähler (aus Rohdaten)
        today = datetime.utcnow().date()
        today_events = AnalyticsEvent.query.filter(
            db.func.date(AnalyticsEvent.created_at) == today
        ).all()

        today_stats = {
            'total_events': len(today_events),
            'page_views': sum(1 for e in today_events if e.event_type == 'page_view'),
            'equipment_views': sum(1 for e in today_events if e.event_type == 'equipment_view'),
            'location_views': sum(1 for e in today_events if e.event_type == 'location_view'),
            'searches': sum(1 for e in today_events if e.event_type == 'search'),
            'logins': sum(1 for e in today_events if e.event_type == 'login'),
            'registrations': sum(1 for e in today_events if e.event_type == 'registration'),
            'unique_sessions': len(set(e.session_id for e in today_events if e.session_id)),
        }

        # Aktuelle Plattform-Zahlen
        platform_stats = {
            'total_users': User.query.filter_by(is_admin=False).count(),
            'total_owners': EquipmentOwner.query.count(),
            'total_equipment': Equipment.query.count(),
            'active_equipment': Equipment.query.filter_by(is_active=True).count(),
            'total_locations': Equipment.query.filter_by(listing_type='location', is_active=True).count(),
        }

        return make_response(jsonify({
            'today': today_stats,
            'platform': platform_stats,
            'snapshots': [s.to_dict() for s in snapshots],
            'days': days,
        }), 200)

api.add_resource(AdminAnalytics, '/admin/analytics')
