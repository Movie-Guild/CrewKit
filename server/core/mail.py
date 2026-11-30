"""E-Mail-Versand (SMTP), Bestaetigungs-Mails, Sicherheits-Hinweise. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
import os
import re
import secrets
import smtplib
import ssl
from config import db
from datetime import datetime, timedelta
from email.message import EmailMessage
from models import VerificationToken
from payments.stripe_provider import FRONTEND_URL
# --- Ende Importe ---


# EINE Adresse fuer alles E-Mail-bezogene (Absender UND Kontaktformular/Feedback-
# Ziel) -- bewusste Entscheidung 2026-09-25: keine verstreuten verschiedenen
# Adressen mehr (vorher u.a. die private Gmail des urspruenglichen Entwicklers).
# Per .env.local auf die echte Domain-Mailbox setzen (z.B. support@example.org),
# kein Code-Aendern noetig. Default hier ist nur ein neutraler Platzhalter fuer
# Umgebungen ohne eigene .env.local (z.B. frische lokale Checkouts).
CONTACT_EMAIL = os.getenv('CONTACT_EMAIL', 'kontakt@example.com')

def _mask_email(email):
    """Fuer Log-Zeilen: 'anna@test.example' -> 'a***@test.example' -- genug zum Debuggen
    (welche Domain, ungefaehr welcher Account), ohne die volle Adresse in
    Server-Logs zu schreiben, die nicht durch die Feld-Verschluesselung
    (encryption.py) geschuetzt sind."""
    if not email or '@' not in email:
        return '***'
    local, _, domain = email.partition('@')
    return f"{local[:1]}***@{domain}"

SMTP_TIMEOUT = 15


def send_email(to_email, subject, body_text):
    """Einziger zentraler E-Mail-Versand-Pfad -- vorher war das SMTP-Snippet
    nur inline in ContactFormSubmission dupliziert. Gibt True/False zurueck
    und wirft NIE, damit ein E-Mail-Ausfall nie eine ganze Anfrage abschiesst
    (gleiches Resilienz-Prinzip wie bei den Stripe-Aufrufen).

    Absender ist bewusst CONTACT_EMAIL (dieselbe Adresse wie das Kontaktformular-
    Ziel) -- SMTP_HOST/SMTP_PORT sind konfigurierbar, weil der Mailserver von der
    tatsaechlichen Mailbox abhaengt (z.B. manches Mailhosting braucht einen anderen
    Server als Gmail); Gmail bleibt nur der Default fuer den Fall, dass die
    Domain-Mailbox ueber ein Gmail-Konto laeuft."""
    email_sender = CONTACT_EMAIL
    email_password = os.getenv('EMAIL_PASSWORD')
    smtp_host = os.getenv('SMTP_HOST', 'smtp.gmail.com')
    smtp_port = int(os.getenv('SMTP_PORT', '465'))
    if not email_password:
        # Keine volle Adresse ins Log -- Server-Logs sind ein Pfad, ueber den PII
        # bisher an der Feld-Verschluesselung (siehe encryption.py) vorbeigeht.
        print(f"send_email: EMAIL_PASSWORD nicht gesetzt, E-Mail an {_mask_email(to_email)} nicht gesendet.")
        return False

    # Zeilenumbrueche im Betreff (z. B. aus einem Namen) liessen EmailMessage abstuerzen -- und zwar
    # ausserhalb des try (Befund 2026-10-07). Jetzt bereinigt und innerhalb des try.
    subject = re.sub(r'[\r\n\x0b\x0c\x1c-\x1e\x85\u2028\u2029]+', ' ', str(subject or ''))
    try:
        em = EmailMessage()
        em['From'] = email_sender
        em['To'] = to_email
        em['Subject'] = subject
        em.set_content(body_text)
        context = ssl.create_default_context()
        # Port 465 = direktes SSL von Anfang an (SMTP_SSL). Port 587 (bei vielen Anbietern)
        # und alle anderen = erst unverschluesselt verbinden, dann per STARTTLS
        # auf TLS umschalten -- zwei unterschiedliche Protokoll-Varianten, ein
        # falsch gewaehltes Paar (Port+Methode) fuehrt sonst zu einem Timeout/
        # Handshake-Fehler statt einer klaren Fehlermeldung.
        if smtp_port == 465:
            # timeout (2026-10-14): ohne Zeitlimit blockierte ein langsamer Mail-Server einen von nur
            # 2 Server-Prozessen bis zu 30 s -- bei einer Registrierungs-Welle stand die ganze Seite
            with smtplib.SMTP_SSL(smtp_host, smtp_port, context=context, timeout=SMTP_TIMEOUT) as smtp:
                smtp.login(email_sender, email_password)
                smtp.sendmail(email_sender, to_email, em.as_string())
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=SMTP_TIMEOUT) as smtp:
                smtp.starttls(context=context)
                smtp.login(email_sender, email_password)
                smtp.sendmail(email_sender, to_email, em.as_string())
        return True
    except Exception as e:
        print(f"send_email an {_mask_email(to_email)} fehlgeschlagen: {e}")
        return False

LINK_TOKEN_HASH_LEN = 64   # SHA-256 als Hex; ein Klartext-Token (token_urlsafe(32)) hat 43 Zeichen


def hash_link_token(raw):
    """SHA-256 des Link-Tokens. In der Datenbank steht nur dieser Wert (seit 2026-11-05, F188): wer die DB liest (Sicherung,
    Fehler im Server), kann daraus keinen Link bauen. Die Tokens sind zufaellig und 256 Bit lang -- ein einfacher Hash genuegt."""
    import hashlib
    return hashlib.sha256((raw if isinstance(raw, str) else '').encode()).hexdigest()


def find_verification_token(raw, purpose=None):
    """Zeile zum Token aus dem Link (Klartext aus der Adresse) oder None. Kein Text / leer / zu lang -> None, nie ein Fehler.
    Der in der DB gespeicherte Hash selbst oeffnet nichts: gesucht wird nach hash(raw), nicht nach raw."""
    if not isinstance(raw, str) or not raw or len(raw) > 200:
        return None
    query = VerificationToken.query.filter_by(token=hash_link_token(raw))
    if purpose:
        query = query.filter_by(purpose=purpose)
    return query.first()


def create_verification_token(*, user_id=None, owner_id=None, purpose, target_value=None, ttl_hours=48):
    """Legt ein neues Einweg-Token an. Alte, noch offene Tokens derselben Art
    fuer denselben Account werden entwertet, damit immer nur der zuletzt
    verschickte Link gueltig ist (verhindert Verwirrung bei mehrfachem Klick
    auf "Erneut senden").
    Der Klartext steht NUR in `vt.raw_token` (im Speicher, fuer den Link in der Mail), nie in der Datenbank (F188)."""
    query = VerificationToken.query.filter_by(purpose=purpose, used_at=None)
    query = query.filter_by(user_id=user_id) if user_id else query.filter_by(owner_id=owner_id)
    for old_token in query.all():
        old_token.used_at = datetime.utcnow()

    raw = secrets.token_urlsafe(32)
    vt = VerificationToken(
        token=hash_link_token(raw),
        purpose=purpose,
        user_id=user_id,
        owner_id=owner_id,
        target_value=target_value,
        expires_at=datetime.utcnow() + timedelta(hours=ttl_hours),
    )
    db.session.add(vt)
    db.session.commit()
    vt.raw_token = raw   # kein DB-Feld: bleibt an der Python-Instanz, auch wenn die Sitzung die Spalten neu laedt
    return vt


PURGE_AFTER_DAYS = 7   # benutzte oder abgelaufene Links: 7 Tage Gnadenfrist ("Link wurde bereits verwendet" statt "ungueltig"), dann weg


def purge_old_link_tokens(now=None):
    """Nachtjob: benutzte oder abgelaufene Link-Tokens nach PURGE_AFTER_DAYS loeschen (F189). Vorher blieben sie fuer immer
    liegen -- samt E-Mail-Adresse. Gibt die Zahl geloeschter Zeilen zurueck."""
    limit = (now or datetime.utcnow()) - timedelta(days=PURGE_AFTER_DAYS)
    n = VerificationToken.query.filter(db.or_(VerificationToken.used_at < limit, VerificationToken.expires_at < limit)) \
        .delete(synchronize_session=False)
    db.session.commit()
    return n


def delete_tokens_of_account(role, account_id):
    """Konto-Loeschung (Art. 17 DSGVO): alle Link-Tokens dieses Kontos entfernen. Kein commit (macht der Aufrufer)."""
    col = VerificationToken.owner_id if role == 'owner' else VerificationToken.user_id
    return VerificationToken.query.filter(col == account_id).delete(synchronize_session=False)


def harden_link_tokens(log=print):
    """Beim Start (billig, mehrfach harmlos): Zeilen aus der Zeit vor 2026-11-05 nachziehen.
    1. Klartext-Token -> SHA-256 (offene Links aus alten Mails gelten weiter: gesucht wird nach hash(Link-Token)).
    2. Klartext-E-Mail in `target_value` -> verschluesselt neu schreiben.
    Gibt (Tokens, Werte) zurueck."""
    from sqlalchemy import text
    from sqlalchemy.orm.attributes import flag_modified
    tokens = values = 0
    for row in VerificationToken.query.filter(db.func.length(VerificationToken.token) != LINK_TOKEN_HASH_LEN).all():
        row.token = hash_link_token(row.token)
        tokens += 1
    plain_ids = [r[0] for r in db.session.execute(text(
        "SELECT id FROM verification_tokens WHERE target_value IS NOT NULL AND target_value != '' AND target_value NOT LIKE 'gAAAA%'")).all()]
    for vt_id in plain_ids:
        vt = db.session.get(VerificationToken, vt_id)
        if vt is not None:
            flag_modified(vt, 'target_value')   # Wert ist gleich geblieben -> ohne Flag schriebe SQLAlchemy nichts zurueck
            values += 1
    if tokens or values:
        db.session.commit()
        log(f'Link-Tokens nachgezogen: {tokens} Token gehasht, {values} Werte verschluesselt')
    return tokens, values

def send_verification_email(email, token, first_name):
    verify_url = f"{FRONTEND_URL}/verify-email/{token}"
    subject = "Bitte bestätige deine E-Mail-Adresse — CrewKit"
    body = (
        f"Hallo {first_name},\n\n"
        f"bitte bestätige deine E-Mail-Adresse, um dein CrewKit-Konto vollständig zu nutzen:\n\n"
        f"{verify_url}\n\n"
        f"Der Link ist 48 Stunden gültig.\n\n"
        f"Falls du dich nicht bei CrewKit registriert hast, kannst du diese E-Mail ignorieren."
    )
    return send_email(email, subject, body)

def send_inactivity_warning_email(email, first_name, delete_on):
    """Warnung 30 Tage vor der automatischen Loeschung eines Kontos ohne Anmeldung (F197, 2026-11-06; core/maintenance.py).
    delete_on: Datum (date/datetime), an dem das Konto geloescht wird, wenn sich die Person bis dahin nicht anmeldet.
    Einmal je Person: Zeitpunkt in `deletion_warned_at`. Gibt True/False zurueck (wirft nie)."""
    if not email:
        return False
    body = (
        f"Hallo {first_name},\n\n"
        f"du hast dich seit fast 3 Jahren nicht bei CrewKit angemeldet. Konten ohne Anmeldung löschen wir nach 3 Jahren.\n\n"
        f"Dein Konto wird deshalb am {delete_on.strftime('%d.%m.%Y')} gelöscht – mit allen persönlichen Daten. "
        f"Das kann niemand rückgängig machen. Laufende Ausleihen oder offene Meldungen schieben die Löschung auf, bis sie abgeschlossen sind.\n\n"
        f"Du willst dein Konto behalten? Dann melde dich vorher einmal an: {FRONTEND_URL}/login\n"
        f"Danach beginnt die Frist von vorn. Passwort vergessen? Hier setzt du es neu: {FRONTEND_URL}/forgot-password\n\n"
        f"Du willst dein Konto nicht behalten? Dann musst du nichts tun.\n\n"
        f"Dein CrewKit-Team"
    )
    return send_email(email, "CrewKit: Dein Konto wird bald gelöscht", body)


def send_unconfirmed_reminder_email(email, first_name, token, delete_on, was_logged_in=False):
    """Erinnerung an ein Konto, dessen E-Mail-Adresse nach 30 Tagen noch nicht bestaetigt ist (2026-11-06, core/maintenance.py).
    token: frischer Link-Klartext (7 Tage gueltig, genau so lange wie die Frist). delete_on: Datum (date/datetime) der Loeschung.
    was_logged_in: das Konto war frueher schon angemeldet (Altbestand, Entscheidung Gruender 6.11.) -> eigener Einleitungssatz, ohne "registriert vor einem Monat".
    Einmal je Konto: Zeitpunkt in `deletion_warned_at`. Gibt True/False zurueck (wirft nie)."""
    if not email:
        return False
    intro = ("du hast dich schon einmal bei CrewKit angemeldet. Seit Kurzem geht das nur noch mit bestätigter E-Mail-Adresse. "
             "Deine Adresse ist noch nicht bestätigt, darum kommst du gerade nicht mehr hinein.\n\n" if was_logged_in else
             "du hast dich vor einem Monat bei CrewKit registriert. Deine E-Mail-Adresse ist noch nicht bestätigt. "
             "Ohne Bestätigung kannst du dich nicht anmelden.\n\n")
    body = (
        f"Hallo {first_name},\n\n"
        f"{intro}"
        f"Bestätige sie hier:\n\n{FRONTEND_URL}/verify-email/{token}\n\n"
        f"Der Link ist 7 Tage gültig. Bestätigst du deine Adresse nicht bis zum {delete_on.strftime('%d.%m.%Y')}, "
        f"löschen wir dein Konto mit allen Angaben aus der Registrierung{' (auch ein Anbieter-Konto mit Anzeigen)' if was_logged_in else ''}. Das kann niemand rückgängig machen. "
        f"Du kannst dich danach jederzeit neu registrieren.\n\n"
        f"Der Link geht nicht mehr? Versuch dich auf {FRONTEND_URL}/login anzumelden. Dort kannst du dir mit „Bestätigungs-E-Mail erneut senden“ einen neuen Link schicken lassen.\n\n"
        f"Du hast dich nicht bei CrewKit registriert? Dann musst du nichts tun. Wir löschen das Konto von selbst.\n\n"
        f"Dein CrewKit-Team"
    )
    return send_email(email, "Erinnerung: Bitte bestätige deine E-Mail-Adresse — CrewKit", body)


def send_already_registered_email(email, first_name):
    """Jemand hat sich mit dieser Adresse registriert, obwohl es schon ein Konto gibt (F143: die Seite verraet das nie, nur diese Mail)."""
    body = (
        f"Hallo {first_name},\n\n"
        f"jemand hat versucht, mit dieser E-Mail-Adresse ein CrewKit-Konto anzulegen. Du hast aber schon eins.\n\n"
        f"Warst du das? Dann melde dich hier an: {FRONTEND_URL}/login\n"
        f"Passwort vergessen? Hier kannst du es neu setzen: {FRONTEND_URL}/forgot-password\n\n"
        f"Warst du das nicht, musst du nichts tun. Dein Konto bleibt unverändert."
    )
    return send_email(email, "Du hast schon ein CrewKit-Konto", body)

# Nachrichten fuer sicherheitsrelevante Kontoaenderungen -- diese werden IMMER
# verschickt, unabhaengig von den Benachrichtigungs-Einstellungen (die gelten
# nur fuer optionale Dinge wie "neue Anfrage erhalten"). Wer sein Passwort
# aendert oder sein Konto loescht, soll das unabhaengig von seinen Einstellungen
# per Mail bestaetigt bekommen -- genau wie bei Banken/gaengigen Diensten
# ueblich (und die einzige Chance, einen fremden Zugriff zu bemerken).
SECURITY_NOTICE_TEXTS = {
    'password_changed': (
        "Dein CrewKit-Passwort wurde soeben geändert.",
        "Falls du das nicht warst, kontaktiere uns bitte umgehend unter support@example.org -- "
        "dein Konto könnte kompromittiert sein.",
    ),
    'account_deleted': (
        "Dein CrewKit-Konto wurde soeben endgültig gelöscht.",
        "Alle deine persönlichen Daten wurden entfernt. Diese Aktion kann nicht rückgängig gemacht werden.",
    ),
    # 2026-10-20: Zwei-Faktor-Anmeldung (core/two_factor.py)
    'two_factor_disabled': (
        "Die Zwei-Faktor-Anmeldung für dein CrewKit-Konto wurde ausgeschaltet.",
        "Falls du das nicht warst, ändere bitte sofort dein Passwort und schreib uns an support@example.org.",
    ),
    'two_factor_reset': (
        "Die Moderation hat die Zwei-Faktor-Anmeldung für dein CrewKit-Konto zurückgesetzt.",
        "Richte sie in den Einstellungen neu ein. Falls du das nicht angefragt hast, schreib uns sofort an support@example.org.",
    ),
    # 2026-10-16: E-Mail-Wechsel (core/email_change.py) -- Hinweis immer an die ALTE Adresse.
    'email_change_requested': (
        "Für dein CrewKit-Konto wurde eine neue E-Mail-Adresse eingetragen.",
        "Die Änderung gilt erst, wenn der Link in der Mail an die neue Adresse geöffnet wird. "
        "Falls du das nicht warst, ändere bitte sofort dein Passwort und schreib uns an support@example.org.",
    ),
    'email_changed': (
        "Die E-Mail-Adresse deines CrewKit-Kontos wurde geändert.",
        "Diese Adresse ist ab jetzt nicht mehr mit deinem Konto verbunden. "
        "Falls du das nicht warst, schreib uns bitte sofort an support@example.org.",
    ),
    'account_deletion_pending': (
        "Du hast die Löschung deines CrewKit-Kontos beantragt.",
        "Wegen noch offener Vorgänge (z.B. einer laufenden Ausleihe) ist dein Konto vorerst nur "
        "versteckt. Sobald diese Vorgänge abgeschlossen sind, wird es automatisch endgültig gelöscht.",
    ),
}

def send_security_notice_email(email, first_name, event):
    """event: 'password_changed' | 'account_deleted' | 'account_deletion_pending' |
    'email_change_requested' | 'email_changed'."""
    if not email or event not in SECURITY_NOTICE_TEXTS:
        return False
    headline, detail = SECURITY_NOTICE_TEXTS[event]
    subject = f"CrewKit — {headline}"
    body = f"Hallo {first_name},\n\n{headline}\n\n{detail}\n\nDein CrewKit-Team"
    return send_email(email, subject, body)
