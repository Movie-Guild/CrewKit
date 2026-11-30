"""Sonstiges: Bild-Upload und -Auslieferung, robots.txt, Kontaktformular, Feedback, anonyme Nutzungsstatistik. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
import mimetypes
import re
import os
import uuid as uuid_lib
from datetime import datetime
from config import account_key, api, app, db, limiter
from core.identity import get_optional_viewer
from core.mail import CONTACT_EMAIL, send_email
from core.uploads import (
    ALLOWED_CATEGORIES,
    ALLOWED_IMAGE_EXT,
    HEIC_EXTENSIONS,
    MAX_UPLOAD_BYTES,
    UPLOAD_ROOT,
    ImageError,
    process_image,
    save_processed,
)
from flask import (
    Response,
    jsonify,
    make_response,
    request,
    send_from_directory,
)
from flask_jwt_extended import jwt_required
from flask_restful import Resource
from models import AnalyticsEvent, FeedbackSubmission
from core.inputs import clean_text
# --- Ende Importe ---

@app.route('/robots.txt')
def robots_txt():
    content = (
        "User-agent: *\n"
        "Disallow: /admin\n"
        "Disallow: /dashboard\n"
        "Disallow: /inbox\n"
        "Disallow: /my/\n"
        "Disallow: /owner/\n"
        "\n"
        "# KI-Crawler blockieren\n"
        "User-agent: GPTBot\n"
        "Disallow: /\n"
        "\n"
        "User-agent: CCBot\n"
        "Disallow: /\n"
        "\n"
        "User-agent: anthropic-ai\n"
        "Disallow: /\n"
        "\n"
        "User-agent: Google-Extended\n"
        "Disallow: /\n"
    )
    return Response(content, mimetype='text/plain')

# Bezug eines Widerspruchs: Art des Objekts + Nummer (Links in den Mitteilungen der Moderation, /contact/us?bezug=...)
REFERENCE_RE = re.compile(r'^(report|project|review|place_review|equipment|user|owner|org):\d{1,10}$')


class ContactFormSubmission(Resource):
    """Kontaktformular (/contact/us). Seit 2026-10-20 wie Feedback: landet im Admin-Bereich (Reiter Feedback, Glocke an
    die Admins) UND per Mail (best effort). Vorher NUR eine Mail -- scheiterte sie, war die Nachricht weg, und Widersprueche
    gegen Massnahmen der Moderation hatten keinen Bezug zum Fall. Mit `reference` (z. B. 'report:12') = Widerspruch."""
    decorators = [limiter.limit("5 per minute;30 per day")]  # Anti-Spam

    def post(self):
        data = request.get_json(silent=True) or {}
        clean = lambda v, n: ' '.join(str(v or '').split())[:n]
        subject, name = clean(data.get('subject'), 200), clean(data.get('name'), 100)
        message = str(data.get('message') or '').strip()
        if not message:
            return make_response({"error": "Bitte eine Nachricht angeben."}, 400)
        if len(message) > 5000:
            return make_response({"error": "Nachricht ist zu lang (max. 5000 Zeichen)."}, 400)
        viewer_id, viewer_role = get_optional_viewer()
        if viewer_role not in ('user', 'owner'):
            viewer_id = viewer_role = None
        email = str(data.get('email') or '').strip()[:254]
        if email and not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email):
            return make_response({"error": "Bitte eine gültige E-Mail-Adresse angeben."}, 400)
        if not viewer_id and not email:
            return make_response({"error": "Bitte gib deine E-Mail-Adresse an, damit wir antworten können."}, 400)
        reference = str(data.get('reference') or '').strip()
        reference = reference if REFERENCE_RE.match(reference) else None
        category = 'appeal' if reference or data.get('appeal') else 'contact'
        submission = FeedbackSubmission(
            user_id=viewer_id if viewer_role == 'user' else None,
            owner_id=viewer_id if viewer_role == 'owner' else None,
            contact_email=email or None, contact_name=name or None,
            category=category, subject=subject or None, reference=reference, message=message,
        )
        db.session.add(submission)
        db.session.flush()
        from core.cases import announce
        announce('feedback', submission.id, '⚖️ Widerspruch' if category == 'appeal' else '✉️ Kontakt-Anfrage',
                 (subject or message)[:150] + (f' (Bezug: {reference})' if reference else ''))
        db.session.commit()

        try:
            body = (
                f"Art: {'Widerspruch' if category == 'appeal' else 'Kontakt'}{f' (Bezug: {reference})' if reference else ''}\n"
                f"Name: {name or '-'}\n"
                f"E-Mail: {email or '-'}\n"
                f"Konto: {viewer_role + ' #' + str(viewer_id) if viewer_id else '-'}\n"
                f"Im Admin-Bereich: /admin/feedback/{submission.id}\n"
                f"----------------------------\n"
                f"{subject}\n\n{message}"
            )
            send_email(CONTACT_EMAIL, f"CrewKit {'Widerspruch' if category == 'appeal' else 'Kontakt'}: {subject or 'ohne Betreff'}", body)
        except Exception as e:
            print(f"Kontakt-Mail fehlgeschlagen: {e}")
        return make_response({"message": "Danke! Deine Nachricht ist angekommen.", "id": submission.id}, 201)

api.add_resource(ContactFormSubmission, '/contact/form')

class FeedbackSubmissionResource(Resource):
    """Öffentlicher Feedback-/Bug-Report-Endpoint -- auch ohne Login nutzbar. Landet in
    der DB (Admin-Panel) UND per Mail (best-effort, blockiert nie), damit Fehler auch
    ohne eigenes Support-Team auffallen (siehe CREWKIT_CORE.md Philosophie)."""
    # Tagesgrenze (2026-10-27, B12): jede Eingabe schickt eine Mail an CONTACT_EMAIL -- vorher bis 14 400 am Tag je Adresse
    decorators = [limiter.limit("10 per minute;40 per day")]

    def post(self):
        data = request.get_json() or {}
        message = clean_text(data.get('message'))
        if not message:
            return make_response({"error": "Bitte eine Nachricht angeben."}, 400)
        if len(message) > 5000:
            return make_response({"error": "Nachricht ist zu lang (max. 5000 Zeichen)."}, 400)

        category = data.get('category') if data.get('category') in ('bug', 'idea', 'other') else 'other'

        viewer_id, viewer_role = get_optional_viewer()
        user_id = viewer_id if viewer_role == 'user' else None
        owner_id = viewer_id if viewer_role == 'owner' else None

        # Nur eigene Seiten-Pfade und gueltige Adressen speichern (2026-10-19): vorher landete jeder Text als Link
        # im Admin-Panel -- ein "javascript:"-Link haette beim Klick im Admin-Konto Code ausgefuehrt.
        page_url = str(data.get('page_url') or '').strip()[:500]
        if not re.match(r'^(/(?![/\\])[^\s]*|https?://[^\s]+)$', page_url):
            page_url = None
        contact_email = str(data.get('contact_email') or '').strip()[:254] if not viewer_id else ''
        if contact_email and not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', contact_email):
            contact_email = ''
        submission = FeedbackSubmission(
            user_id=user_id,
            owner_id=owner_id,
            contact_email=contact_email or None,
            category=category,
            message=message,
            page_url=page_url,
        )
        db.session.add(submission)
        db.session.commit()

        try:
            label = {'bug': 'Bug', 'idea': 'Idee', 'other': 'Feedback'}[category]
            body = (
                f"Kategorie: {label}\n"
                f"Seite: {page_url or '-'}\n"
                f"Absender: {'User #' + str(user_id) if user_id else 'Owner #' + str(owner_id) if owner_id else (contact_email or 'anonym')}\n"
                f"----------------------------\n"
                f"{message}"
            )
            send_email(CONTACT_EMAIL, f"CrewKit Feedback: {label}", body)
        except Exception as e:
            print(f"Feedback-Mail fehlgeschlagen: {e}")

        return make_response({"message": "Danke für dein Feedback!"}, 201)

api.add_resource(FeedbackSubmissionResource, '/feedback')

# Geheime Link-Teile (Passwort-, Eltern-, Beitritts-, Kalender-Token) nie in die Statistik (2026-10-15):
# jedes Pfad-Stueck mit 16+ Zeichen aus Buchstaben/Ziffern/-/_ wird zu ":token".
_TOKEN_SEGMENT = re.compile(r'/[A-Za-z0-9_-]{16,}')
MAX_EVENT_DATA = 1000   # Zeichen; schuetzt die Datenbank vor riesigen Eintraegen

class AnalyticsIngest(Resource):
    """POST /analytics/event — Nimmt anonyme Ereignisse entgegen. Keine Auth nötig."""
    decorators = [limiter.limit("30 per minute;3000 per day")]   # Tagesgrenze: Datenbank waechst sonst unbegrenzt (2026-10-27)

    def post(self):
        data = request.get_json(silent=True) or {}
        event_type = data.get('event_type', '')
        if not isinstance(event_type, str):   # Liste/Objekt: `in {set}` wuerde "unhashable" melden (500)
            return make_response(jsonify({"error": "Unbekannter Event-Typ"}), 400)
        # Whitelist erlaubter Ereignistypen
        allowed = {'page_view', 'equipment_view', 'location_view', 'search',
                   'login', 'registration', 'message_sent', 'rental_request'}
        if event_type not in allowed:
            return make_response(jsonify({"error": "Unbekannter Event-Typ"}), 400)

        event_data = data.get('event_data')
        if not isinstance(event_data, str):
            import json as _json
            event_data = _json.dumps(event_data) if event_data else None   # leere Liste/leeres Objekt ging roh an die Datenbank (strenger Lauf 22.11.)
        if event_data:
            event_data = _TOKEN_SEGMENT.sub('/:token', event_data)
            if len(event_data) > MAX_EVENT_DATA:
                return make_response(jsonify({"error": "Ereignis zu groß"}), 413)

        event = AnalyticsEvent(
            event_type=event_type,
            event_data=event_data,
            session_id=str(data.get('session_id') or '')[:64],  # max 64 Zeichen
        )
        db.session.add(event)
        db.session.commit()
        return make_response(jsonify({"ok": True}), 201)

api.add_resource(AnalyticsIngest, '/analytics/event')

def _csp_source(value):
    """Nur Herkunft oder Schluesselwort ('inline', 'eval', 'data', 'https://tile.example') -- nie den vollen Link."""
    value = value.strip() if isinstance(value, str) else ''   # Zahl/Liste/Objekt (kein Browser sendet das, jedes Skript schon): `.strip()` = AttributeError, 500 an einem offenen Weg (F230)
    m = re.match(r'^([a-z][a-z0-9+.-]*://[^/?#]+)', value, re.I)
    return (m.group(1) if m else value.split(':')[0])[:100]

def _count_csp(directive, blocked, page, source):
    """Fuer die Admin-Ansicht "CSP-Meldungen" zaehlen (2026-10-20). Hoechstens 2000 verschiedene Zeilen."""
    from models import CspViolation
    try:
        row = CspViolation.query.filter_by(directive=directive or '?', blocked=blocked or '?', page=page or '/').first()
        if not row:
            if CspViolation.query.count() >= 2000:
                return
            row = CspViolation(directive=directive or '?', blocked=blocked or '?', page=page or '/', source=source, count=0)
            db.session.add(row)
        row.count += 1
        row.last_seen = datetime.utcnow()
        db.session.commit()
    except Exception:  # noqa: BLE001 -- Zaehlen darf die Meldung nie verhindern
        db.session.rollback()


class CspReport(Resource):
    """Meldungen der Content-Security-Policy (2026-10-17, CREWKIT_PROJEKTAUFBAU.md 20.2). Bis 2026-10-28 Beobachtungsmodus
    (nginx: Content-Security-Policy-Report-Only), seit 2026-10-29 scharf: der Browser blockiert und meldet, was er
    blockiert hat (GESAMTPRUEFUNG F72). Ins Server-Log (wird nach 30 Tagen geloescht) geht nur: Regel, Herkunft der Quelle, Seite ohne
    Link-Geheimnisse (wie die Statistik: Pfad-Teile ab 16 Zeichen -> :token). Keine IP-Adresse, kein Nutzerkonto.
    Auswerten: docker compose logs web | grep CSP-Verstoss"""
    decorators = [limiter.limit("60 per minute")]

    def post(self):
        data = request.get_json(force=True, silent=True)
        reports = data if isinstance(data, list) else [data]   # Reporting-API (Liste) oder report-uri (ein Objekt)
        for item in reports[:10]:
            if not isinstance(item, dict):
                continue
            rep = item.get('csp-report') or item.get('body') or {}
            if not isinstance(rep, dict):
                continue
            directive = str(rep.get('effective-directive') or rep.get('effectiveDirective')
                            or rep.get('violated-directive') or '')[:60]
            blocked = _csp_source(rep.get('blocked-uri') or rep.get('blockedURL'))
            page = str(rep.get('document-uri') or rep.get('documentURL') or '')
            page = _TOKEN_SEGMENT.sub('/:token', re.sub(r'^[a-z]+://[^/]+', '', page).split('?')[0].split('#')[0])[:200]
            source = _csp_source(rep.get('source-file') or rep.get('sourceFile'))
            app.logger.warning(f'CSP-Verstoss: regel={directive} quelle={blocked} seite={page} datei={source}')
            _count_csp(directive, blocked, page, source)
        return make_response('', 204)

api.add_resource(CspReport, '/csp-report')

# Speicher-Schutz (2026-10-16, CREWKIT_PROJEKTAUFBAU.md 20.2): Ein Bild belegt mit WebP-Varianten bis ca. 10 MB.
# Unter dieser Grenze freien Speichers nimmt der Server keine Bilder mehr an -- lieber eine klare Meldung als ein
# voller Datentraeger (dann stehen auch Datenbank und Logs).
MIN_FREE_BYTES = int(os.getenv('UPLOAD_MIN_FREE_MB', '1000')) * 1024 * 1024

def _upload_limit_reached(_limit):
    # Eigene Antwort mit "error" -- sonst baut Flask-RESTful {"message": "20 per 1 hour"} und die Oberflaeche
    # (uploadImage.jsx liest err.error) zeigt nur "Upload fehlgeschlagen".
    return make_response(jsonify({"error": "Du hast gerade sehr viele Bilder hochgeladen (höchstens 20 pro Stunde, "
                                           "60 pro Tag). Bitte versuche es später noch einmal."}), 429)

class ImageUpload(Resource):
    # Pro Konto: 20 Bilder pro Stunde, 60 pro Tag -- reicht fuer Anzeigen mit vielen Fotos, verhindert Massen-Uploads.
    # 2026-10-16 (Sicherheits-Review): nur gespeicherte Bilder (201) zaehlen -- vorher kosteten auch abgelehnte
    # Dateien (falsches Format, kaputtes HEIC, Speicher voll) Kontingent. Gegen Dauerbeschuss mit kaputten Dateien
    # zaehlt die zweite Grenze JEDEN Versuch. Hinweis: Zaehler liegen im Speicher je Gunicorn-Worker (memory://),
    # real also bis zu doppelt so hoch, und ein Neustart setzt sie zurueck (CREWKIT_PROJEKTAUFBAU.md 20.2).
    decorators = [
        limiter.limit("20 per hour;60 per day", key_func=account_key,
                      deduct_when=lambda r: r.status_code == 201, on_breach=_upload_limit_reached),
        limiter.limit("50 per hour", key_func=account_key, on_breach=_upload_limit_reached),
    ]

    @jwt_required()
    def post(self):
        """Nimmt EINE Bilddatei (multipart, Feld 'file'), speichert sie lokal und
        gibt eine relative URL zurueck ('/uploads/<kategorie>/<datei>')."""
        if 'file' not in request.files:
            return make_response({"error": "Keine Datei erhalten"}, 400)
        file = request.files['file']
        if not file or file.filename == '':
            return make_response({"error": "Keine Datei ausgewählt"}, 400)

        category = request.form.get('category', 'project')
        if category not in ALLOWED_CATEGORIES:
            category = 'project'

        ext = file.filename.rsplit('.', 1)[-1].lower() if '.' in file.filename else ''
        if ext not in ALLOWED_IMAGE_EXT:
            # Ohne/mit fremder Endung (manche Apps teilen "bild" oder "image.jfif"): Art aus dem Datei-Typ nehmen --
            # ob es wirklich ein Bild ist, prueft process_image ohnehin am Inhalt (B5 2026-10-21)
            ext = {'image/jpeg': 'jpg', 'image/pjpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp', 'image/gif': 'gif',
                   'image/heic': 'heic', 'image/heif': 'heif'}.get((file.mimetype or '').lower(), ext)
        if ext not in ALLOWED_IMAGE_EXT:
            return make_response({"error": "Nur Bilder erlaubt (png, jpg, gif, webp, heic)"}, 400)

        # Groesse pruefen ohne alles in den Speicher zu ziehen
        file.seek(0, os.SEEK_END)
        size = file.tell()
        file.seek(0)
        if size > MAX_UPLOAD_BYTES:
            return make_response({"error": "Datei zu groß (max. 8 MB)"}, 400)

        folder = os.path.join(UPLOAD_ROOT, category)
        os.makedirs(folder, exist_ok=True)
        import shutil
        free = shutil.disk_usage(UPLOAD_ROOT).free
        if free < MIN_FREE_BYTES:
            app.logger.error(f'Upload abgelehnt: nur {free // (1024 * 1024)} MB frei (Grenze {MIN_FREE_BYTES // (1024 * 1024)} MB)')
            return make_response({"error": "Der Speicher ist gerade fast voll. Bitte versuche es später noch einmal."}, 507)

        # 2026-10-14: jedes Bild wird geprueft und neu gespeichert -- ohne GPS/EXIF, Ausrichtung angewendet,
        # max. 2048 px -- plus WebP in 400/800/1600 px (core/uploads.py process_image). HEIC wird dabei zu JPEG.
        try:
            master, master_ext, variants = process_image(file.stream, ext)
        except ImageError as exc:
            if ext in HEIC_EXTENSIONS:
                return make_response({"error": "Dieses iPhone-Foto (HEIC) konnte nicht verarbeitet werden. Bitte als JPEG exportieren und erneut versuchen."}, 400)
            return make_response({"error": str(exc)}, 400)
        filename = save_processed(folder, uuid_lib.uuid4().hex, master, master_ext, variants)

        # Relative URL: klappt in Dev ueber den CRA-Proxy und in Prod ueber nginx
        # (gleiche Herkunft). Kein absoluter Host gespeichert -> umzugssicher.
        return make_response({"url": f"/uploads/{category}/{filename}"}, 201)

api.add_resource(ImageUpload, '/upload')

# WebP-Varianten (core/uploads.py): das schlanke Server-Image kennt .webp nicht -> sonst
# "application/octet-stream" statt "image/webp" (2026-10-14, live gefunden).
mimetypes.add_type('image/webp', '.webp')

@app.route('/uploads/<path:filename>')
def serve_upload(filename):
    """Liefert hochgeladene Bilder aus. Bewusst oeffentlich (wie ein CDN) --
    die URLs sind unrat­bar (UUID) und Bilder sind ohnehin fuer Betrachter gedacht.
    2026-10-17: nur aus den Bild-Ordnern (profile, equipment ...) -- nicht aus dem Papierkorb
    (uploads/.papierkorb, core/upload_cleanup.py) und keine Hilfsdateien wie .gitignore."""
    if filename.split('/', 1)[0] not in ALLOWED_CATEGORIES:
        return make_response({"error": "Nicht gefunden"}, 404)
    return send_from_directory(UPLOAD_ROOT, filename)
