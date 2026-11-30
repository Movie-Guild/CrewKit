"""Melde-System: Personen, Anzeigen, Projekte oder Ausleihen melden. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
import json
from config import account_key, api, db, limiter
from core import moderation
from core.collaborators import person_keys
from core.identity import get_current_user_identity
from datetime import datetime
from flask import make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource
from models import RentalAgreement, Report
from core.timefmt import utc_iso
from core.inputs import clean_text, record_id
# --- Ende Importe ---


REPORT_CATEGORIES = {
    'inappropriate_behavior': 'Unangemessenes Verhalten',
    'fraud': 'Betrug / Täuschung',
    'suspicious': 'Verdächtiges Verhalten',
    'harassment': 'Belästigung',
    'fake_listing': 'Gefälschte Anzeige',
    'damaged_equipment': 'Beschädigtes Equipment (nicht wie beschrieben)',
    'no_show': 'Nicht erschienen / Nicht geliefert',
    'overdue_return': 'Rückgabe überfällig',
    'other': 'Sonstiges',
}

REPORT_TYPE_TEXT = {'person': 'Person', 'equipment': 'Anzeige', 'rental': 'Ausleihe', 'project': 'Projekt', 'review': 'Bewertung', 'place_review': 'Ortsbericht'}


class ReportCreate(Resource):
    # Je Meldung eine Admin-Glocke: zusaetzlich 30/Tag je Konto (2026-10-27, B11 -- vorher nur 10/Minute je Adresse)
    decorators = [limiter.limit("10 per minute"), limiter.limit("30 per day", key_func=account_key)]

    @jwt_required()
    def post(self):
        data = request.get_json()
        reporter_id = data.get('reporter_id')
        reporter_type = data.get('reporter_type')
        report_type = data.get('report_type')
        category = data.get('category')
        description = data.get('description') or ''
        if not isinstance(description, str) or len(description) > 2000:   # vorher ohne Grenze (2026-10-27)
            return make_response({"error": "Beschreibung: Text bis 2000 Zeichen"}, 400)
        description = description.strip()

        if not all([reporter_id, reporter_type, report_type, category]):
            return make_response({"error": "Fehlende Pflichtfelder"}, 400)

        # Meldung muss von der eingeloggten Person selbst kommen, nicht spoofbar.
        identity = get_current_user_identity()
        # Auch Admins nur als sie selbst (vorher durften Admins im Namen beliebiger Personen melden, 2026-10-20)
        own_types = ('user', 'admin') if identity.get('role') == 'admin' else (identity.get('role'),)
        if reporter_type not in own_types or identity.get('id') != reporter_id:
            return make_response({"error": "Du kannst nur als du selbst melden"}, 403)

        if not isinstance(category, str) or category not in REPORT_CATEGORIES:   # Liste/Objekt: nicht hashbar -> TypeError (500), Feld-Sonde 6.11.2026
            return make_response({"error": "Ungültige Kategorie"}, 400)

        # Snapshot = Stand zum Meldezeitpunkt (core/report_snapshot.py)
        from core import report_snapshot as rs
        # Nummern: leer/0/false = nicht gesetzt (vorher stand '' in der Spalte), sonst nur ganze Zahlen ("5" als Text geht), alles andere gilt als nicht
        # gesetzt und scheitert unten mit "nicht gefunden" (Feld-Sonde 6.11.2026)
        def _nr(value):
            return record_id(value) if value else None
        reported_user_id, reported_owner_id = _nr(data.get('reported_user_id')), _nr(data.get('reported_owner_id'))
        reported_equipment_id, reported_agreement_id = _nr(data.get('reported_equipment_id')), _nr(data.get('reported_agreement_id'))
        if report_type == 'person':
            snapshot, err = rs.person_snapshot('user' if reported_user_id else 'owner', reported_user_id or reported_owner_id)
        elif report_type == 'equipment':
            snapshot, err = rs.equipment_snapshot(reported_equipment_id)
            # Gemeldete Person immer aus der Anzeige, nie aus dem Browser (2026-10-27, B11: vorher frei waehlbar --
            # eine Meldung liess sich einer unbeteiligten Person anhaengen)
            reported_user_id = None
            reported_owner_id = (snapshot['equipment'].get('owner') or {}).get('id') if snapshot else None
        elif report_type == 'rental':
            my_keys = person_keys(identity.get('role') if identity.get('role') != 'admin' else 'user', identity.get('id'))
            snapshot, err = rs.rental_snapshot(reported_agreement_id, my_keys)
            if snapshot:   # gemeldet wird die andere Seite der Ausleihe (nicht frei waehlbar, s. o.)
                ag = RentalAgreement.query.get(reported_agreement_id)
                reporter_is_renter = bool(person_keys('user', ag.user_id) & my_keys)
                reported_user_id, reported_owner_id = (None, ag.owner_id) if reporter_is_renter else (ag.user_id, None)
        elif report_type in ('project', 'review', 'place_review'):
            # Neue Melde-Ziele (2026-10-20): Projekte, Bewertungen, Ortsberichte -- vorher nicht meldbar
            tid = _nr(data.get('target_id'))
            builder = {'project': lambda: rs.project_snapshot(tid, identity.get('id'), identity.get('role')),
                       'review': lambda: rs.review_snapshot(tid), 'place_review': lambda: rs.place_review_snapshot(tid)}[report_type]
            snapshot, author, err = builder()
            if author:
                reported_user_id, reported_owner_id = (author[1], None) if author[0] == 'user' else (None, author[1])
        else:
            snapshot, err = None, 'Unbekannte Meldungs-Art'
        if err:
            return make_response({"error": err}, 404 if 'nicht gefunden' in err else 400 if 'Meldezeitraum' in err else 403)
        # Sich selbst (oder die eigene Anzeige/Ausleihe-Seite) melden ergibt nichts: Meldung gegen sich selbst wurde bisher angenommen (Feld-Sonde 6.11.2026)
        own = person_keys(identity.get('role') if identity.get('role') != 'admin' else 'user', identity.get('id'))
        if any(rid and person_keys(kind, rid) & own for kind, rid in (('user', reported_user_id), ('owner', reported_owner_id))):
            return make_response({"error": "Du kannst dich nicht selbst melden"}, 400)
        # Dieselbe Sache aus demselben Grund nicht doppelt melden, solange die Meldung offen ist (2026-10-27)
        dup = Report.query.filter(Report.reporter_type == reporter_type, Report.reporter_id == reporter_id,
                                  Report.report_type == report_type, Report.category == category,   # anderer Grund = neuer Vorfall
                                  Report.status.in_(('pending', 'investigating')),
                                  Report.reported_user_id.is_(reported_user_id) if reported_user_id is None else Report.reported_user_id == reported_user_id,
                                  Report.reported_owner_id.is_(reported_owner_id) if reported_owner_id is None else Report.reported_owner_id == reported_owner_id,
                                  Report.reported_equipment_id.is_(reported_equipment_id) if reported_equipment_id is None else Report.reported_equipment_id == reported_equipment_id,
                                  Report.reported_agreement_id.is_(reported_agreement_id) if reported_agreement_id is None else Report.reported_agreement_id == reported_agreement_id,
                                  ).first()
        if dup and (report_type not in ('project', 'review', 'place_review') or dup.target_id == tid):
            return make_response({"error": "Du hast das schon gemeldet – wir prüfen es"}, 409)

        new_report = Report(
            reporter_id=reporter_id,
            reporter_type=reporter_type,
            report_type=report_type,
            reported_user_id=reported_user_id,
            reported_owner_id=reported_owner_id,
            reported_equipment_id=reported_equipment_id,
            reported_agreement_id=reported_agreement_id,
            target_kind=report_type if report_type in ('project', 'review', 'place_review') else None,
            target_id=tid if report_type in ('project', 'review', 'place_review') else None,
            category=category,
            description=description,
            snapshot=json.dumps(snapshot, ensure_ascii=False),
            status='pending',
            created_at=datetime.utcnow()
        )
        db.session.add(new_report)
        db.session.flush()
        from core.cases import announce   # Admins erfuhren von normalen Meldungen bisher nur ueber den Zaehler
        announce('report', new_report.id, '⚠️ Neue Meldung', f'{REPORT_TYPE_TEXT.get(str(report_type), report_type)}: {REPORT_CATEGORIES.get(category, category)}')
        db.session.commit()

        return make_response({"message": "Meldung erfolgreich eingereicht", "id": new_report.id}, 201)

api.add_resource(ReportCreate, '/report')

class ReportCategories(Resource):
    def get(self):
        return make_response(REPORT_CATEGORIES, 200)

api.add_resource(ReportCategories, '/report/categories')


# ======================== Inhalte melden (Moderations-Konzept 2026-10-05) ========================
# Regeln + Begruendung: core/moderation.py und CREWKIT_PROJEKTAUFBAU.md Abschnitt 9.

class ContentReportCreate(Resource):
    decorators = [limiter.limit("10 per minute"), limiter.limit("30 per day", key_func=account_key)]

    @jwt_required()
    def post(self):
        """Nachricht / Team-Chat-Nachricht / Kommentar melden: {kind, item_id, category, description}.
        Legt den eingefrorenen Beweis-Ausschnitt an (je 5 Nachrichten davor/danach, die die
        meldende Person sehen kann)."""
        identity = get_current_user_identity()
        if identity.get('role') not in ('user', 'owner'):
            return make_response({"error": "Nur Nutzer- und Anbieterkonten können melden"}, 403)
        data = request.get_json() or {}
        kind, category = data.get('kind'), data.get('category')
        description = clean_text(data.get('description'))[:2000]
        if kind not in moderation.CONTENT_KINDS:
            return make_response({"error": "Unbekannte Art von Inhalt"}, 400)
        if not isinstance(category, str) or category not in moderation.CONTENT_CATEGORIES:   # wie oben: Liste/Objekt -> TypeError
            return make_response({"error": "Bitte wähle aus, worum es geht"}, 400)
        item_id = record_id(data.get('item_id'))   # true zaehlte als Nr. 1, ab 2**63 lief SQLite ueber (Feld-Sonde 22.11., Geschwister)
        if item_id is None:
            return make_response({"error": "Inhalt fehlt"}, 400)
        item = moderation.load_item(kind, item_id)
        if not item or not moderation.can_reporter_see(kind, item, identity):
            return make_response({"error": "Inhalt nicht gefunden"}, 404)
        keys = person_keys(identity.get('role'), identity.get('id'))
        author_kind, author_id = moderation.author_key(kind, item)
        if person_keys(author_kind, author_id) & keys:
            return make_response({"error": "Eigene Beiträge kannst du löschen statt melden"}, 400)
        if moderation.already_reported_by(kind, item_id, keys):
            return make_response({"error": "Du hast diesen Inhalt schon gemeldet"}, 409)

        evidence = moderation.build_evidence(kind, item, moderation.WINDOW, keys)
        report = Report(
            reporter_id=identity.get('id'), reporter_type=identity.get('role'),
            report_type='content', category=category, description=description,
            reported_user_id=author_id if author_kind in ('user', 'admin') else None,
            reported_owner_id=author_id if author_kind == 'owner' else None,
            content_kind=kind, content_id=item_id,
            evidence=json.dumps(evidence, ensure_ascii=False), evidence_window=moderation.WINDOW,
            is_emergency=category in moderation.EMERGENCY_CATEGORIES,
            snapshot=json.dumps({'content': {'context': evidence['context']}}, ensure_ascii=False),
        )
        db.session.add(report)
        db.session.flush()
        hidden = moderation.apply_threshold(kind, item)
        if report.is_emergency:
            moderation.alert_moderation(report)
        else:
            from core.cases import announce
            announce('report', report.id, '⚠️ Inhalt gemeldet', moderation.CONTENT_CATEGORIES.get(category, category))
        db.session.commit()
        return make_response({"id": report.id, "hidden": bool(item.hidden_by_reports_at),
                              "newly_hidden": hidden, "emergency": report.is_emergency}, 201)

api.add_resource(ContentReportCreate, '/report/content')


def _my_report_dict(r):
    return {
        'id': r.id, 'category': r.category, 'kind': r.content_kind or r.report_type,
        'label': moderation.CONTENT_CATEGORIES.get(r.category) or REPORT_CATEGORIES.get(r.category, r.category),
        'status': r.status, 'created_at': utc_iso(r.created_at),
        'decision': r.decision,
        'expansion_pending': bool(r.expansion_requested_at and not r.expansion_answer),
        'expansion_answer': r.expansion_answer,
        'context': (json.loads(r.snapshot or '{}').get('content') or {}).get('context'),
    }


class MyReports(Resource):
    @jwt_required()
    def get(self):
        """Eigene Meldungen (beide Konten) -- inkl. offener Bitten um mehr Zusammenhang."""
        identity = get_current_user_identity()
        keys = person_keys(identity.get('role'), identity.get('id'))
        conds = [db.and_(Report.reporter_type == t, Report.reporter_id == i) for t, i in keys]
        rows = Report.query.filter(db.or_(*conds)).order_by(Report.created_at.desc()).all() if conds else []
        return make_response([_my_report_dict(r) for r in rows], 200)

api.add_resource(MyReports, '/my/reports')


class ReportExpansionAnswer(Resource):
    @jwt_required()
    def post(self, report_id):
        """Meldende Person stimmt zu (oder nicht), dass der Ausschnitt auf 10/10 waechst."""
        identity = get_current_user_identity()
        keys = person_keys(identity.get('role'), identity.get('id'))
        report = Report.query.get(report_id)
        if not report or (report.reporter_type, report.reporter_id) not in keys:
            return make_response({"error": "Meldung nicht gefunden"}, 404)
        if not report.expansion_requested_at or report.expansion_answer:
            return make_response({"error": "Keine offene Bitte um mehr Zusammenhang"}, 409)
        approve = bool((request.get_json() or {}).get('approve'))
        if approve:
            item = moderation.load_item(report.content_kind, report.content_id)
            if not item or not moderation.can_reporter_see(report.content_kind, item, identity):
                return make_response({"error": "Du siehst diesen Chat nicht mehr – erweitern ist nicht möglich"}, 403)
            bigger = moderation.build_evidence(report.content_kind, item, moderation.EXPANDED_WINDOW, keys)
            report.evidence = json.dumps(moderation.merge_evidence(report.evidence, bigger), ensure_ascii=False)
            report.evidence_window = moderation.EXPANDED_WINDOW
        report.expansion_answer = 'granted' if approve else 'declined'
        db.session.commit()
        return make_response(_my_report_dict(report), 200)

api.add_resource(ReportExpansionAnswer, '/report/<int:report_id>/expansion')


class ContentReportCategories(Resource):
    def get(self):
        return make_response({'categories': moderation.CONTENT_CATEGORIES,
                              'emergency': list(moderation.EMERGENCY_CATEGORIES),
                              'window': moderation.WINDOW}, 200)

api.add_resource(ContentReportCategories, '/report/content/categories')
