"""Verwaiste Bilder aufraeumen (2026-10-17, CREWKIT_PROJEKTAUFBAU.md 20.2).

Warum: Ein Bild wird schon beim Auswaehlen hochgeladen (POST /upload), gespeichert wird die Adresse erst mit dem
Formular. Wer das Formular verlaesst, ein Bild austauscht oder eine Anzeige loescht, hinterlaesst Dateien, auf die
nichts mehr zeigt -- Speicher, und Fotos von Personen bleiben ohne Grund liegen.

Wie (vorsichtig, rueckgaengig machbar):
1. Alle Bild-Adressen aus der Datenbank sammeln -- generisch aus JEDER Text-Spalte jeder Tabelle (auch JSON wie
   Schadensbuch-Fotos oder Community-Vorschlaege, seit 2026-10-20 auch verschluesselte wie Meldungs-Snapshots),
   damit keine Stelle vergessen wird.
2. Datei unter uploads/<kategorie>/ ohne Verweis UND aelter als GRACE_DAYS -> in den Papierkorb
   uploads/.papierkorb/<kategorie>/ (wird nicht ausgeliefert, siehe serve_upload).
3. Im Papierkorb laenger als TRASH_DAYS -> endgueltig loeschen.
Sicherung: Findet die Suche gar keine Verweise, obwohl Dateien da sind, bricht der Lauf ab (eher ein Fehler beim
Lesen der Datenbank als "alles verwaist"). Ebenso, wenn mehr als MAX_SHARE aller Bilder auf einmal weg sollen.

Nachts um 3 Uhr ueber run_all_maintenance (core/maintenance.py). Von Hand (zeigt nur an, aendert nichts):
  docker compose -f /opt/crewkit/docker-compose.yml exec web python cleanup_uploads.py
Zurueckholen: Datei aus uploads/.papierkorb/<kategorie>/ zurueck nach uploads/<kategorie>/ verschieben.
"""
import os
import re
import shutil
import time

import models  # noqa: F401 -- alle Tabellen registrieren, sonst sieht referenced_images() im Hand-Skript keine
from config import app, db
from core.uploads import ALLOWED_CATEGORIES, UPLOAD_ROOT
from encryption import EncryptedString
from sqlalchemy import String, Text, select

GRACE_DAYS = 7      # so lange darf ein frisch hochgeladenes Bild ohne gespeichertes Formular liegen
TRASH_DAYS = 30     # so lange bleibt es im Papierkorb
MAX_SHARE = 0.5     # nie mehr als die Haelfte aller Bilder auf einmal
TRASH_DIR = os.path.join(UPLOAD_ROOT, '.papierkorb')

# '/uploads/<kategorie>/<stamm>' -- egal ob mit /api davor, localhost davor oder als WebP-Groesse (_400 usw.)
_REF_RE = re.compile(r'/uploads/([a-z_]+)/([A-Za-z0-9_-]+?)(?:_(?:400|800|1600))?\.(?:png|jpe?g|gif|webp)')
_FILE_RE = re.compile(r'^([A-Za-z0-9_-]+?)(?:_(?:400|800|1600))?\.(?:png|jpe?g|gif|webp)$')


def referenced_images():
    """Menge (kategorie, stamm) aller Bilder, auf die irgendeine Text-Spalte zeigt.
    2026-10-20: auch verschluesselte Spalten (EncryptedString). Dort steht in der Datenbank nur Chiffretext, LIKE findet
    nichts -- vorher galten z. B. Bilder, auf die nur noch der Snapshot einer Meldung zeigt (Profilbild/Anzeige wurde
    danach geaendert oder geloescht), als verwaist und waren nach 7 + 30 Tagen weg. Jetzt: alle Werte entschluesselt lesen."""
    refs = set()
    for table in db.metadata.sorted_tables:
        for col in table.columns:
            if isinstance(col.type, EncryptedString):
                rows = db.session.execute(select(col).where(col.isnot(None))).scalars()
            elif isinstance(col.type, (String, Text)):
                rows = db.session.execute(select(col).where(col.like('%/uploads/%'))).scalars()
            else:
                continue
            for value in rows:
                if value and '/uploads/' in value:
                    refs.update(_REF_RE.findall(value))
    return refs


def _upload_files():
    """[(kategorie, dateiname, pfad, stamm)] aller Bilddateien in den Kategorie-Ordnern."""
    out = []
    for category in sorted(ALLOWED_CATEGORIES):
        folder = os.path.join(UPLOAD_ROOT, category)
        if not os.path.isdir(folder):
            continue
        for name in os.listdir(folder):
            m = _FILE_RE.match(name)
            if m:
                out.append((category, name, os.path.join(folder, name), m.group(1)))
    return out


def cleanup_uploads(apply=True, now=None):
    """Gibt einen Bericht (dict) zurueck. apply=False: nur zaehlen, nichts verschieben oder loeschen."""
    now = now or time.time()
    files = _upload_files()
    refs = referenced_images()
    orphans = [f for f in files if (f[0], f[3]) not in refs and now - os.path.getmtime(f[2]) > GRACE_DAYS * 86400]
    report = {'dateien': len(files), 'verweise': len(refs), 'verwaist': len(orphans), 'verschoben': 0,
              'geloescht': 0, 'abgebrochen': None}
    if files and not refs:
        report['abgebrochen'] = 'keine Verweise in der Datenbank gefunden'
    elif len(orphans) > max(20, MAX_SHARE * len(files)):
        report['abgebrochen'] = f'zu viele auf einmal ({len(orphans)} von {len(files)})'
    if apply and not report['abgebrochen']:
        for category, name, path, _ in orphans:
            target_dir = os.path.join(TRASH_DIR, category)
            os.makedirs(target_dir, exist_ok=True)
            target = os.path.join(target_dir, name)
            shutil.move(path, target)
            os.utime(target, (now, now))   # Papierkorb-Frist zaehlt ab jetzt
            report['verschoben'] += 1
    if apply and os.path.isdir(TRASH_DIR):
        for root, _dirs, names in os.walk(TRASH_DIR):
            for name in names:
                path = os.path.join(root, name)
                if now - os.path.getmtime(path) > TRASH_DAYS * 86400:
                    os.remove(path)
                    report['geloescht'] += 1
    app.logger.info(f'Bilder aufraeumen: {report}')
    return report
