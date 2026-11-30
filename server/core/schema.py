"""Datenbank-Schema beim Start an models.py angleichen (seit 2026-10-04).

Der Live-Deploy (GitHub Actions) fuehrt kein Migrations-Skript aus. Bis 2026-10-01 musste
jede neue Tabelle/Spalte deshalb von Hand per `migrate_schema.py` auf dem Server angelegt
werden -- sonst stuerzte der neue Code ab. Jetzt passiert das Ergaenzen beim Start:

  1. fehlende Tabellen anlegen (db.create_all -- aendert keine bestehende Tabelle),
  2. fehlende Spalten per ALTER TABLE ADD COLUMN ergaenzen (mit Default aus models.py).

Es wird NIE etwas geloescht, umbenannt oder geaendert -- nur ergaenzt. Zwei Gunicorn-Worker
starten gleichzeitig: verliert einer das Rennen ("duplicate column"/"already exists"),
ist das harmlos, der andere hat es bereits erledigt. Umbenennungen/Datenkorrekturen gehoeren
weiterhin in eigene Skripte (siehe migrate_schema.py, Schritte 3-4).
"""


def _default_clause(column):
    default = column.default
    if default is None or not getattr(default, 'is_scalar', False):
        return ''
    value = default.arg
    if isinstance(value, bool):
        return f' DEFAULT {1 if value else 0}'
    if isinstance(value, (int, float)):
        return f' DEFAULT {value}'
    if isinstance(value, str):
        return " DEFAULT '" + value.replace("'", "''") + "'"
    return ''


def add_missing_columns(db, log=print):
    """Ergaenzt fehlende Spalten in bestehenden Tabellen. Gibt die Anzahl zurueck."""
    added = 0
    conn = db.engine.raw_connection()
    try:
        cursor = conn.cursor()
        for table in db.metadata.sorted_tables:
            cursor.execute(f'PRAGMA table_info({table.name})')
            existing = {row[1] for row in cursor.fetchall()}
            if not existing:
                continue  # Tabelle gibt es (noch) nicht -- create_all legt sie komplett an
            for column in table.columns:
                if column.name in existing:
                    continue
                col_type = column.type.compile(db.engine.dialect)
                try:
                    cursor.execute(f'ALTER TABLE {table.name} ADD COLUMN {column.name} {col_type}{_default_clause(column)}')
                    conn.commit()
                    added += 1
                    log(f'Schema: {table.name}.{column.name} ({col_type}) ergaenzt')
                except Exception as exc:  # noqa: BLE001 -- paralleler Worker war schneller
                    log(f'Schema: {table.name}.{column.name} nicht ergaenzt ({exc})')
        cursor.close()
    finally:
        conn.close()
    return added


# Indizes fuer haeufig genutzte Verknuepfungs-Spalten (2026-10-14): SQLite legt fuer Fremdschluessel keine
# Indizes an -- jede Suche "alle Bilder dieser Anzeige", "alle Nachrichten dieses Gespraechs" las die ganze
# Tabelle. Bei wenigen Daten egal, bei tausenden Eintraegen spuerbar. IF NOT EXISTS: mehrfach ausfuehrbar.
HOT_INDEXES = [
    ('equipments', ('owner_id',)), ('equipments', ('org_id',)),
    ('cart_items', ('cart_id',)), ('cart_items', ('equipment_id',)), ('carts', ('user_id',)),
    ('agreements', ('cart_item_id',)), ('agreements', ('user_id',)), ('agreements', ('owner_id',)),
    ('equipment_status', ('equipment_id',)), ('equipment_prices', ('equipment_id',)),
    ('equipment_images', ('equipment_id',)), ('equipment_blocked_dates', ('equipment_id',)),
    ('equipment_state_history', ('equipment_id',)),
    ('system_notifications', ('recipient_type', 'recipient_id')),
    ('messages', ('thread_id',)), ('thread_participants', ('thread_id',)),
    ('thread_participants', ('participant_type', 'participant_id')),
    ('user_inboxes', ('user_id',)), ('user_inboxes', ('thread_id',)),
    ('owner_inboxes', ('owner_id',)), ('owner_inboxes', ('thread_id',)),
    ('project_members', ('project_id',)), ('project_equipment', ('project_id',)),
    ('project_crew', ('project_id',)), ('project_dates', ('project_id',)),
    ('project_chat_messages', ('channel_id',)), ('agreement_comments', ('agreement_id',)),
    ('reviews', ('agreement_id',)), ('user_favorites', ('user_id',)), ('user_favorites', ('equipment_id',)),
    ('location_reviews', ('equipment_id',)), ('org_members', ('person_type', 'person_id')),
    ('analytics_events', ('session_id',)),
]


def ensure_indexes(db, log=print):
    """Fehlende Indizes aus HOT_INDEXES anlegen (nur fuer vorhandene Tabellen/Spalten)."""
    created = 0
    conn = db.engine.raw_connection()
    try:
        cur = conn.cursor()
        for table, cols in HOT_INDEXES:
            have = {row[1] for row in cur.execute(f'PRAGMA table_info("{table}")').fetchall()}
            if not have or not set(cols) <= have:
                continue
            name = 'ix_auto_' + table + '_' + '_'.join(cols)
            exists = cur.execute("SELECT 1 FROM sqlite_master WHERE type='index' AND name=?", (name,)).fetchone()
            if exists:
                continue
            cur.execute(f'CREATE INDEX IF NOT EXISTS "{name}" ON "{table}" ({", ".join(chr(34) + c + chr(34) for c in cols)})')
            created += 1
        conn.commit()
    finally:
        conn.close()
    if created:
        log(f'Schema: {created} Indizes angelegt')
    return created


ENCRYPTED_PREFIX = 'gAAAA'   # jedes Fernet-Token beginnt so (Version 0x80 + Zeitstempel; bis zum Jahr 2106)


def encrypt_plaintext_rows(db, log=print):
    """Beim Start (billig, mehrfach harmlos): Klartext-Altzeilen in verschluesselten Spalten verschluesseln (F190, 2026-11-06).

    `EncryptedString` liest Klartext zwar noch (Rueckfall bei InvalidToken), schreibt aber nur beim naechsten Speichern der Zeile
    neu -- was nie passiert, wenn die Zeile niemand mehr aendert. Wer die Datenbank-Datei oeffnet, sah diese Werte lesbar.
    Dieser Durchlauf nimmt ALLE Spalten vom Typ EncryptedString/EncryptedDate (auch kuenftige) und zieht nach.

    Sicherheit:
    - Erkannt wird "schon verschluesselt" am Anfang `gAAAA`, NICHT durch Entschluesseln: mit falschem/fehlendem Schluessel
      wuerde sonst Chiffretext ein zweites Mal verschluesselt. Ohne Schluessel passiert gar nichts (Fehler wird oben gemeldet).
    - Jede Zeile wird vor dem Schreiben entschluesselt gegengeprueft; UPDATE nur, wenn der Wert noch der alte ist
      (aendert ein Request oder der zweite Gunicorn-Worker gleichzeitig, gewinnt der andere).
    - NULL, '' und Nicht-Text bleiben unberuehrt. Nur SQLite (rowid/typeof)."""
    from sqlalchemy import text
    from encryption import EncryptedDate, EncryptedString, _get_fernet
    if db.engine.dialect.name != 'sqlite':
        return {}
    fernet = _get_fernet()   # wirft ohne FIELD_ENCRYPTION_KEY, BEVOR irgendetwas geaendert wird
    done = {}
    for table in db.metadata.sorted_tables:
        for column in table.columns:
            if not isinstance(column.type, (EncryptedString, EncryptedDate)):
                continue
            name = f'{table.name}.{column.name}'
            try:
                rows = db.session.execute(text(
                    f'SELECT rowid, "{column.name}" FROM "{table.name}" WHERE "{column.name}" IS NOT NULL '
                    f'AND typeof("{column.name}") = \'text\' AND "{column.name}" != \'\' '
                    f'AND substr("{column.name}", 1, {len(ENCRYPTED_PREFIX)}) != \'{ENCRYPTED_PREFIX}\'')).all()
                count = 0
                for rowid, old in rows:
                    new = column.type.process_bind_param(old, db.engine.dialect)
                    if not new or fernet.decrypt(new.encode('utf-8')).decode('utf-8') != old:
                        continue   # Gegenprobe fehlgeschlagen: lieber Klartext lassen als etwas Falsches schreiben
                    result = db.session.execute(text(
                        f'UPDATE "{table.name}" SET "{column.name}" = :new WHERE rowid = :rid AND "{column.name}" = :old'),
                        {'new': new, 'rid': rowid, 'old': old})
                    count += result.rowcount or 0
                db.session.commit()
                if count:
                    done[name] = count
            except Exception as exc:  # noqa: BLE001 -- eine Spalte darf die anderen nicht aufhalten (Tabelle fehlt, Datenbank gesperrt ...)
                db.session.rollback()
                log(f'Verschluesselung nachziehen: {name} uebersprungen ({exc})')
    if done:
        log('Verschluesselung nachgezogen: ' + ', '.join(f'{k} {v}' for k, v in done.items()))
    return done


def ensure_schema(app, db):
    with app.app_context():
        try:
            db.create_all()
        except Exception as exc:  # noqa: BLE001
            app.logger.warning(f'create_all beim Start: {exc}')
        try:
            add_missing_columns(db, log=app.logger.warning)
        except Exception as exc:  # noqa: BLE001
            app.logger.warning(f'Spalten-Abgleich beim Start: {exc}')
        try:
            ensure_indexes(db, log=app.logger.warning)
        except Exception as exc:  # noqa: BLE001
            app.logger.warning(f'Indizes beim Start: {exc}')
        try:
            # Alt-Zeilen der Link-Tabelle (Klartext-Token, Klartext-E-Mail) nachziehen -- einzige Daten-Aenderung beim Start,
            # idempotent und klein (F187/F188, 2026-11-05). Offene Links aus alten Mails gelten weiter.
            from core.mail import harden_link_tokens
            harden_link_tokens(log=app.logger.warning)
        except Exception as exc:  # noqa: BLE001
            db.session.rollback()
            app.logger.warning(f'Link-Tokens beim Start: {exc}')
        try:
            # Klartext-Altzeilen in ALLEN verschluesselten Spalten nachziehen (F190, 2026-11-06) -- nach den Link-Tokens, vor dem ersten Request
            encrypt_plaintext_rows(db, log=app.logger.warning)
        except Exception as exc:  # noqa: BLE001
            db.session.rollback()
            app.logger.warning(f'Verschluesselung beim Start: {exc}')
