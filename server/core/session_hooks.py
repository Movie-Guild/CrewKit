"""Laeuft bei JEDER Anfrage automatisch: Login-Token verlaengern (max. 14 Tage), gesperrte Konten abweisen, Personen-Schutzschicht auf jede JSON-Antwort. Reihenfolge wie vorher in app.py. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
import json
from config import ADMIN_MAX_SESSION_LIFETIME, MAX_SESSION_LIFETIME, app
from core.identity import get_current_user_identity, get_optional_viewer
from core.privacy import (
    PERSON_PRIVATE_FIELDS,
    PERSON_PRIVATE_RELATIONS,
    _PERSON_SANITIZE_EXEMPT_PATHS,
    _collect_person_dicts,
    sanitize_persons_in_payload,
)
from core.restrictions import _restriction_message, account_is_locked
from core.sessions import email_confirmed, session_revoked
from datetime import datetime, timedelta, timezone
from flask import jsonify, make_response, request
from flask_jwt_extended import (
    create_access_token,
    get_jwt,
    get_jwt_identity,
    set_access_cookies,
    unset_jwt_cookies,
    verify_jwt_in_request,
)
from models import EquipmentOwner, User
# --- Ende Importe ---


@app.after_request
def refresh_expiring_jwts(response):
    # 2026-10-16 (Sicherheits-Review): nie verlaengern, wenn die Antwort die Sitzung beendet oder abweist.
    # Vorher bekam z. B. ein Admin ohne Rechte in den letzten 30 Min. des Tokens bei /check_session erst
    # "Cookie loeschen" und direkt danach ein frisches 24-Std.-Token -- auch /logout half dann nicht.
    if response.status_code in (401, 403):
        return response
    cookie_name = app.config.get('JWT_ACCESS_COOKIE_NAME', 'access_token_cookie') + '='
    if any(h.startswith(cookie_name) for h in response.headers.getlist('Set-Cookie')):
        return response
    try:
        claims = get_jwt()
        exp_timestamp = claims["exp"]
        now = datetime.now(timezone.utc)
        target_timestamp = datetime.timestamp(now + timedelta(minutes=30))
        if target_timestamp > exp_timestamp:
            # session_start fehlt = Token von VOR diesem Fix (kein Claim) -- bewusst
            # NICHT verlaengern, sondern natuerlich auslaufen lassen. Einmaliger
            # Zwangs-Login fuer alle bestehenden Sitzungen, danach greift die
            # Obergrenze fuer alle. Siehe MAX_SESSION_LIFETIME in config.py.
            session_start = claims.get('session_start')
            if session_start is None:
                return response
            # Admins: keine Verlaengerung -- die Sitzung endet 1 Tag nach dem Login (2026-10-20, ADMIN_MAX_SESSION_LIFETIME)
            if (get_current_user_identity() or {}).get('role') == 'admin':
                return response
            session_age = now - datetime.fromtimestamp(session_start, tz=timezone.utc)
            if session_age > MAX_SESSION_LIFETIME:
                return response
            access_token = create_access_token(
                identity=get_jwt_identity(),
                additional_claims={'session_start': session_start, 'mfa': bool(claims.get('mfa'))},
            )
            set_access_cookies(response, access_token)
        return response
    except (RuntimeError, KeyError):
        # Case where there is not a valid JWT. Just return the original response
        return response

_ADMIN_SESSION_EXEMPT = ('/login', '/login/2fa', '/login/2fa/setup', '/login/2fa/activate', '/logout')


# Normale JSON-Wege brauchen nie mehr als ein paar KB (laengster Text: 2 000 Zeichen). nginx laesst wegen des Bild-Uploads
# bis 10 MB durch; Bilder kommen aber als multipart (/upload) und sind von dieser Grenze nicht betroffen (F142, 29.10.).
MAX_JSON_BYTES = 256 * 1024


@app.before_request
def reject_non_object_json():
    """JSON-Inhalt muss ein Objekt {...} sein (2026-10-21, GESAMTPRUEFUNG F52). Fast alle Endpunkte lesen
    `request.get_json()` und dann `data.get(...)` -- eine Liste, Zahl oder kaputtes JSON liess sie mit 500 abstuerzen.
    Nur echtes application/json; Browser-Berichte (CSP: application/csp-report, reports+json) bleiben unberuehrt.
    Dazu (F142): JSON ueber MAX_JSON_BYTES -> 413, bevor ein Worker es liest."""
    if request.method in ('POST', 'PUT', 'PATCH', 'DELETE') and request.mimetype == 'application/json' and request.content_length:
        if request.content_length > MAX_JSON_BYTES:
            return make_response(jsonify({"error": "Anfrage zu groß"}), 413)
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return make_response(jsonify({"error": "Ungültige Anfrage (JSON-Objekt erwartet)"}), 400)
    return None


@app.before_request
def enforce_admin_session():
    """Admin-Sitzungen (2026-10-20, Entscheidung Gruender): nur mit Zwei-Faktor-Code (Claim mfa) und hoechstens
    ADMIN_MAX_SESSION_LIFETIME (1 Tag) ab Login. Gilt auch fuer Tokens von vor der Umstellung -> einmal neu anmelden."""
    if request.method == 'OPTIONS' or request.path in _ADMIN_SESSION_EXEMPT or request.path.startswith('/uploads/'):
        return None
    try:
        verify_jwt_in_request(optional=True)
        claims = get_jwt()
    except Exception:
        return None
    if not claims or (get_current_user_identity() or {}).get('role') != 'admin':
        return None
    start = claims.get('session_start')
    too_old = start is None or datetime.now(timezone.utc) - datetime.fromtimestamp(start, tz=timezone.utc) > ADMIN_MAX_SESSION_LIFETIME
    if claims.get('mfa') is not True or too_old:
        response = make_response(jsonify({"error": "Bitte melde dich neu an (Admin: mit Code aus der Authenticator-App).",
                                          "relogin": True}), 401)
        unset_jwt_cookies(response)
        return response
    return None


# Pfade, die auch MIT dem Cookie eines unbestaetigten Kontos laufen muessen: An-/Abmelden und alles, was ein Link-Token als Nachweis hat.
_UNCONFIRMED_EXEMPT = ('/login', '/logout', '/verify-email/', '/resend-verification-email-public', '/forgot-password', '/reset-password/',
                       '/confirm-email-change/')


@app.before_request
def enforce_confirmed_email():
    """Erst nach der E-Mail-Bestaetigung (2026-11-06, Entscheidung Gruender: "vorher kein Zugriff auf die Website"). Der Login verweigert
    unbestaetigte Konten schon (routes/auth.py Login) -- hier gilt dieselbe Regel fuer JEDES Token, auch fuer aeltere Sitzungen und kuenftige Wege,
    die ein Token ausstellen. Das Cookie wird gleich geloescht, damit die Person danach wie ein Gast weiterkommt (Anmeldung, Mail erneut senden)."""
    if request.method == 'OPTIONS' or request.path.startswith('/uploads/') or request.path.startswith(_UNCONFIRMED_EXEMPT):
        return None
    if request.path == '/users' and request.method == 'POST':   # Registrierung
        return None
    try:
        verify_jwt_in_request(optional=True)
    except Exception:
        return None
    identity = get_current_user_identity()
    if not identity:
        return None
    role = identity.get('role')
    Model = User if role in ('user', 'admin') else EquipmentOwner if role == 'owner' else None
    if Model is None:
        return None
    account = Model.query.get(identity.get('id'))
    if account is None or email_confirmed(account):   # fehlendes/geloeschtes Konto: enforce_account_lock
        return None
    response = make_response(jsonify({"error": "Bitte bestätige zuerst deine E-Mail-Adresse. Wir haben dir einen Link geschickt.",
                                      "unverified": True, "relogin": True}), 401)
    unset_jwt_cookies(response)
    return response


# Pfade, die trotz einer aktiven Kontosperre immer erreichbar bleiben muessen:
# /login (damit ueberhaupt der Sperr-Grund als Fehlermeldung ankommt), /logout
# (damit man sich trotzdem abmelden kann), /check_session (damit das Frontend
# den Sperr-Status im eigenen Profil sieht und eine ordentliche Meldung statt
# eines ploetzlichen Ausloggens zeigen kann) und /uploads/... (statische Bilder).
_LOCK_EXEMPT_PATHS = ('/login', '/logout', '/check_session')

@app.before_request
def enforce_account_lock():
    """Globale Durchsetzung der Admin-Kontosperre (Sperr-Typ 1, 'komplett sperren')
    -- laeuft vor JEDEM Request, damit eine Sperre auch bereits eingeloggte
    Sessions sofort betrifft (nicht erst beim naechsten Login). Die
    Aktivitaetssperre (Typ 2) laeuft NICHT hier, sondern gezielt ueber
    @require_active_permission() an einzelnen Endpoints -- siehe Kommentar dort."""
    if request.method == 'OPTIONS' or request.path in _LOCK_EXEMPT_PATHS or request.path.startswith('/uploads/'):
        return None
    try:
        verify_jwt_in_request(optional=True)
    except Exception:
        return None
    identity = get_current_user_identity()
    if not identity:
        return None
    role = identity.get('role')
    Model = User if role in ('user', 'admin') else EquipmentOwner if role == 'owner' else None
    if Model is None:
        return None
    account = Model.query.get(identity.get('id'))
    # Geloeschtes (anonymisiertes) oder nicht mehr vorhandenes Konto: Sitzung beenden (2026-10-16). Vorher
    # blieb ein Token nach der Loeschung bis zu 14 Tage gueltig, bei Admins sogar mit Admin-Rechten.
    # Nur anonymized_at -- bei beantragter Loeschung (deletion_requested_at) bleibt die Sitzung bewusst.
    # Cookie gleich mit loeschen, sonst bekaeme die Person auch auf oeffentlichen Seiten nur noch 401.
    # Sitzung vor "Passwort geaendert"/"Ueberall abmelden" begonnen (core/sessions.py, 2026-10-21): ebenso beenden
    if account is None or getattr(account, 'anonymized_at', None) or session_revoked(account, get_jwt().get('session_start')):
        response = make_response(jsonify({"error": "Bitte melde dich neu an.", "relogin": True}), 401)
        unset_jwt_cookies(response)
        return response
    # Admin-Rechte bei JEDER Anfrage aus der Datenbank pruefen (2026-10-16, CREWKIT_PROJEKTAUFBAU.md 20.2):
    # Vorher galt die Rolle aus dem Login-Token bis zu 14 Tage -- wem die Rechte entzogen wurden, blieb so
    # lange Admin. Jetzt: Token sagt Admin/Super-Admin, Datenbank nicht mehr -> neu anmelden.
    if role == 'admin' and (not account.is_admin
                            or (identity.get('is_super_admin') and not account.is_super_admin)):
        response = make_response(jsonify({"error": "Deine Admin-Rechte haben sich geändert. Bitte melde dich neu an.",
                                          "relogin": True}), 401)
        unset_jwt_cookies(response)
        return response
    if account_is_locked(account):
        msg = _restriction_message(
            "Dein Konto wurde gesperrt.", account.account_locked_reason, account.account_locked_until
        )
        return make_response(jsonify({"error": msg, "locked": True}), 403)
    return None

@app.after_request
def no_store_for_json(response):
    """API-Antworten (JSON) nicht zwischenspeichern (28.11.2026, OWASP: sensible Daten mit Cache-Control: no-store). Vorher hatten
    sie gar keine Cache-Angabe -- Browser durften z. B. Nachrichten oder Profile auf geteilten Rechnern im Cache behalten.
    Wer selbst etwas setzt (SEO-Seiten, Kalender, Bilder), bleibt unberuehrt; Bilder und Dateien sind kein JSON."""
    if response.mimetype == 'application/json' and 'Cache-Control' not in response.headers:
        response.headers['Cache-Control'] = 'no-store'
    return response


@app.after_request
def sanitize_person_data_in_response(response):
    if response.direct_passthrough or response.mimetype != 'application/json':
        return response
    if request.path in _PERSON_SANITIZE_EXEMPT_PATHS:
        return response
    viewer_id, viewer_role = get_optional_viewer()
    if viewer_role == 'admin':
        return response
    try:
        payload = json.loads(response.get_data(as_text=True))
    except (ValueError, TypeError):
        return response
    try:
        changed = sanitize_persons_in_payload(payload, viewer_id, viewer_role)
    except Exception:
        # Dieser Hook laeuft bei JEDER Antwort -- ein unerwarteter Fehler hier darf weder
        # die ganze Seite lahmlegen (500 ueberall) noch ungefiltert Daten durchlassen.
        # Rueckfall ohne jede DB-Abfrage: alle Personen wie fuer Gaeste behandeln.
        app.logger.exception("sanitize_person_data_in_response: Rueckfall auf Gast-Schwaerzung")
        payload = json.loads(response.get_data(as_text=True))
        persons = []
        _collect_person_dicts(payload, persons)
        for person in persons:
            for field in PERSON_PRIVATE_FIELDS + PERSON_PRIVATE_RELATIONS:
                person.pop(field, None)
            for field in ('email', 'phone', 'address', 'address_line_2', 'postal_code'):
                if field in person:
                    person[field] = None
        changed = True
    if changed:
        response.set_data(json.dumps(payload, ensure_ascii=False, default=str))
    return response
