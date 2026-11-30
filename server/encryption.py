"""Feld-Verschlüsselung für besonders sensible Spalten (Telefon, Geburtsdatum,
genaue Adresse, private Nachrichten/Kommentare) -- 2026-09-27.

Hintergrund: Wer administrativen Server-Zugriff hat (SSH, Datenbank direkt
öffnen), konnte diese Felder bisher im Klartext sehen, auch bei rein
struktureller Fehlersuche (z.B. "wie viele Zeilen hat die Tabelle"). Diese
Spalten werden jetzt AUCH in der Datenbank selbst verschlüsselt gespeichert --
wer nur die Datenbankdatei öffnet (statt über die laufende Anwendung, die den
Schlüssel zur Laufzeit aus der Umgebung bekommt), sieht nur noch Chiffretext.

WICHTIG, ehrlich: Das schützt gegen beiläufiges Nachschauen in der
Datenbank -- es schützt NICHT gegen jemanden, der auch den Anwendungscode
ändern und neu deployen darf (der könnte jederzeit Code schreiben, der die
Werte zur Laufzeit ausliest und protokolliert). Es ist eine zusätzliche
Sicherheitsebene, keine absolute Garantie -- siehe CREWKIT_CORE.md,
Abschnitt "ZUGRIFFSMODELL" für die vollständige Einordnung.

E-Mail ist ein Sonderfall: sie wird beim Login/bei der Registrierung per
exaktem Datenbank-Vergleich gesucht. Eine normale (nicht-deterministische)
Verschlüsselung würde das kaputt machen, weil derselbe Klartext jedes Mal
einen ANDEREN Chiffretext ergibt. Deshalb gibt es zusätzlich `email_hash`
(HMAC-SHA256, IMMER gleich für dieselbe E-Mail) -- die eigentliche
`email`-Spalte bleibt trotzdem normal verschlüsselt, nur die Suche läuft
über den Hash, nicht über die verschlüsselte Spalte selbst.
"""
import os
import hashlib
import hmac as hmac_lib
from datetime import date, datetime

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.types import TypeDecorator, Text


def require_field_key():
    """Schlüssel für Feld-Verschlüsselung und Fingerabdrücke. Nie ein leerer Ersatzwert: sonst könnte jede Person mit dem
    offenen Quellcode die Fingerabdrücke selbst nachrechnen."""
    key = os.getenv('FIELD_ENCRYPTION_KEY')
    if not key:
        raise RuntimeError(
            "FIELD_ENCRYPTION_KEY ist nicht gesetzt -- ohne diesen Schlüssel können "
            "verschlüsselte Felder weder gelesen noch geschrieben werden. Siehe "
            "CREWKIT_CORE.md, Abschnitt 'FELD-VERSCHLÜSSELUNG'."
        )
    return key


def _get_fernet():
    """Lazy statt Modul-Ebene: der Schlüssel kommt aus der Umgebung, die beim
    Import von models.py (z.B. in Migrationsskripten, die .env erst danach
    laden) noch nicht unbedingt gesetzt ist."""
    key = require_field_key()
    return Fernet(key.encode() if isinstance(key, str) else key)


class EncryptedString(TypeDecorator):
    """Verschlüsselt eine Text-Spalte transparent beim Schreiben/Lesen. Die
    Datenbank-Spalte selbst ist TEXT (Chiffretext ist länger als der Klartext
    und nicht vorhersagbar lang -- ein normales VARCHAR mit fester Länge
    würde irgendwann nicht mehr reichen)."""
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None or value == '':
            return value
        token = _get_fernet().encrypt(str(value).encode('utf-8'))
        return token.decode('utf-8')

    def process_result_value(self, value, dialect):
        if value is None or value == '':
            return value
        try:
            return _get_fernet().decrypt(value.encode('utf-8')).decode('utf-8')
        except InvalidToken:
            # Fängt NUR den Fall ab, dass hier noch unverschlüsselter Alt-
            # Klartext steht (z.B. während der Umstellung, bevor das
            # Migrationsskript gelaufen ist) -- gibt ihn dann einfach so
            # zurück, statt die ganze Anfrage abstürzen zu lassen.
            return value


class EncryptedDate(TypeDecorator):
    """Wie EncryptedString, aber für echte Date-Werte (Geburtsdatum) --
    speichert intern als ISO-String (YYYY-MM-DD), gibt beim Lesen wieder ein
    echtes datetime.date zurück, damit der Rest der App (z.B. die
    Altersberechnung) nichts von der Verschlüsselung merkt."""
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None or value == '':
            return None
        if isinstance(value, (date, datetime)):
            value = value.isoformat()[:10]
        token = _get_fernet().encrypt(str(value).encode('utf-8'))
        return token.decode('utf-8')

    def process_result_value(self, value, dialect):
        if value is None or value == '':
            return None
        try:
            plain = _get_fernet().decrypt(value.encode('utf-8')).decode('utf-8')
        except InvalidToken:
            plain = value  # Alt-Klartext, siehe EncryptedString
        try:
            return date.fromisoformat(plain)
        except ValueError:
            return None


def hmac_email(email):
    """Deterministischer Fingerabdruck einer E-Mail-Adresse fürs Nachschlagen
    (Login, Duplikat-Check) -- IMMER derselbe Wert für dieselbe Adresse,
    anders als die verschlüsselte email-Spalte selbst. Groß-/Kleinschreibung
    und Leerzeichen werden vor dem Hashen normalisiert, damit
    "Test@Foo.de" und "test@foo.de " als dieselbe Adresse gelten -- so wie
    es E-Mail-Adressen ohnehin sind."""
    if not email:
        return None
    key = require_field_key()
    # NFKC (2026-11-04): "Jörg" als ein Zeichen (ö) oder als o + Trema (so tippen manche Tastaturen) und Vollbreiten-Buchstaben sind dieselbe Adresse --
    # sonst entstehen zwei "gleiche" Konten bzw. der Login findet das Konto nicht. Reines ASCII aendert sich nicht (alle bestehenden Hashes bleiben gleich).
    import unicodedata
    normalized = unicodedata.normalize('NFKC', email.strip()).lower()
    return hmac_lib.new(key.encode('utf-8'), normalized.encode('utf-8'), hashlib.sha256).hexdigest()
