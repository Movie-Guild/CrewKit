"""Ausweis-Pruefung (2026-10-06). Regeln: core/verification.py."""
from datetime import date, datetime

from flask import make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource

from config import api, db
from core.collaborators import canonical_key
from core.identity import admin_required, get_current_user_identity
from core.notifications import create_notification
from core.verification import AVAILABLE, METHODS, VALID_YEARS, badge, expiry_for
from models import EquipmentOwner, IdentityVerification, User
from core.inputs import clean_text, mapping, parse_day, record_id


class MyVerification(Resource):
    @jwt_required()
    def get(self):
        identity = get_current_user_identity()
        data = badge(identity.get('role'), identity.get('id'))
        data.update({'available_methods': [{'key': k, 'text': METHODS[k]} for k in AVAILABLE],
                     'planned_methods': [{'key': k, 'text': METHODS[k]} for k in METHODS if k not in AVAILABLE],
                     'valid_years': VALID_YEARS})
        return make_response(data, 200)


class MyTrustLevel(Resource):
    """Vertrauensstufe des eigenen Kontos (Paket 3, B8, core/trust_level.py): Stufe, Wertgrenze je Anfrage, wie es weitergeht."""
    @jwt_required()
    def get(self):
        from core.collaborators import person_keys
        from core.trust_level import LEVELS, level_for_keys
        identity = get_current_user_identity()
        if identity.get('role') not in ('user', 'owner'):
            return make_response({"error": "Nur für Mitglieder"}, 403)
        level = level_for_keys(person_keys(identity.get('role'), identity.get('id')))
        level['levels'] = [{'stage': l['stage'], 'name': l['name'], 'min_completed': l['min_completed'], 'limit_eur': l['limit_eur']}
                           for l in LEVELS]
        return make_response(level, 200)


class AdminVerify(Resource):
    @admin_required()
    def post(self):
        """Moderation bestaetigt: Ausweis vor Ort gesehen (keine Kopie, keine Nummer)."""
        data = request.get_json() or {}
        person = mapping(data.get('person'))
        kind, pid = person.get('type'), record_id(person.get('id'))   # true zaehlte als Nummer 1, eine Liste stuerzte ab (Feld-Sonde 22.11.)
        model = User if kind == 'user' else EquipmentOwner if kind == 'owner' else None
        if not model or not pid or not model.query.get(pid):
            return make_response({"error": "Person nicht gefunden"}, 404)
        if data.get('method', 'in_person') != 'in_person':
            return make_response({"error": "Diese Methode ist noch nicht angebunden"}, 400)
        name_matches = data.get('name_matches', True)
        if not isinstance(name_matches, bool):   # "false" als Text zaehlte als wahr
            return make_response({"error": "name_matches: true oder false"}, 400)
        valid_until = None
        if data.get('document_valid_until'):
            try:
                valid_until = parse_day(data['document_valid_until'])
            except ValueError:
                return make_response({"error": "Ablaufdatum bitte als JJJJ-MM-TT"}, 400)
            from core.rental_flow import today_local
            if valid_until <= today_local():
                return make_response({"error": "Der Ausweis ist abgelaufen"}, 400)
        birth = None
        if data.get('birth_date'):
            try:
                birth = parse_day(data['birth_date'])
            except ValueError:
                return make_response({"error": "Geburtsdatum bitte als JJJJ-MM-TT"}, 400)
            from core.rental_flow import today_local
            if not date(1900, 1, 1) <= birth <= today_local():   # vorher auch 9999-12-31 -- floss in die Altersregeln des Kontos
                return make_response({"error": "Dieses Geburtsdatum ist nicht möglich"}, 400)
        t, i = canonical_key(kind, pid)
        identity = get_current_user_identity()
        row = IdentityVerification(person_type=t, person_id=i, method='in_person', status='verified',
                                   name_matches=name_matches, verified_birth_date=birth,
                                   verified_by=identity.get('id'), note=clean_text(data.get('note'))[:200] or None,
                                   expires_at=expiry_for(valid_until))
        db.session.add(row)
        if birth and t == 'user':
            user = User.query.get(i)
            if user:
                user.date_of_birth = birth   # bestaetigtes Geburtsdatum gilt fuer die Altersregeln
        from core.restrictions import log_admin_action   # vorher ohne Protokoll (2026-10-20)
        log_admin_action(identity.get('id'), 'verify_identity', t, i, {'valid_until': str(valid_until) if valid_until else None})
        create_notification(i, t, '✔ Ausweis geprüft', f'Dein Profil zeigt jetzt „Ausweis geprüft“ (gültig bis {row.expires_at.date().strftime("%d.%m.%Y")}).')
        db.session.commit()
        return make_response(badge(t, i), 201)


class AdminRevokeVerification(Resource):
    @admin_required()
    def post(self, vid):
        row = IdentityVerification.query.get(vid)
        if not row:
            return make_response({"error": "Nicht gefunden"}, 404)
        reason = ' '.join(clean_text((request.get_json() or {}).get('reason')).split())[:500]   # ging vorher ungekuerzt in die Glocke
        row.status = 'revoked'
        row.note = ((row.note or '') + ' | widerrufen: ' + reason)[:200]
        from core.restrictions import log_admin_action
        log_admin_action(get_current_user_identity().get('id'), 'revoke_verification', row.person_type, row.person_id, {'reason': reason[:200]})
        create_notification(row.person_id, row.person_type, 'Ausweis-Prüfung zurückgenommen',
                            'Das Abzeichen „Ausweis geprüft“ wurde entfernt.' + (f' Grund: {reason}' if reason else ''),
                            notif_type='action', action_url=f'/contact/us?bezug={row.person_type}:{row.person_id}', action_label='Widersprechen')
        db.session.commit()
        return make_response({'revoked': True}, 200)


class AdminVerifications(Resource):
    @admin_required()
    def get(self):
        """Alle Ausweis-Pruefungen (neueste zuerst): Person, Stand, gueltig bis, wer geprueft hat."""
        def name(kind, pid):
            p = (EquipmentOwner if kind == 'owner' else User).query.get(pid)
            return f'{p.firstName} {p.lastName}'.strip() if p else 'Unbekannt'
        rows = IdentityVerification.query.order_by(IdentityVerification.id.desc()).limit(500).all()
        return make_response([{'id': r.id, 'person': {'type': r.person_type, 'id': r.person_id, 'name': name(r.person_type, r.person_id)},
                               'status': r.status, 'method': r.method, 'note': r.note,
                               'expires_at': r.expires_at.isoformat() + 'Z' if r.expires_at else None,
                               'verified_by': name('user', r.verified_by) if r.verified_by else None,
                               'verified_at': r.verified_at.isoformat() + 'Z' if r.verified_at else None} for r in rows], 200)


api.add_resource(AdminVerifications, '/admin/verifications')
api.add_resource(MyVerification, '/my/verification')
api.add_resource(MyTrustLevel, '/my/trust-level')
api.add_resource(AdminVerify, '/admin/verification')
api.add_resource(AdminRevokeVerification, '/admin/verification/<int:vid>/revoke')
