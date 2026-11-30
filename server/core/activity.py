"""Wie lange war eine Person nicht angemeldet? (2026-11-06)

Eine Stelle fuer drei Dinge:
  - den Hinweis "laenger nicht angemeldet" an Personen und Anzeigen -- NUR fuer Eingeloggte, grob in Monaten
    (core/privacy.py, routes/users.py /people/search; Oberflaeche: components/InactiveNotice.jsx),
  - die Warn-Mail 30 Tage vor der Loeschung (core/maintenance.py, core/mail.send_inactivity_warning_email),
  - den Nachtjob "Profil ausblenden nach 1 Jahr, Konto anonymisieren nach 3 Jahren".

Warum PRO PERSON und nicht pro Zeile: Nutzer- und Anbieter-Konto (gleiche E-Mail, "Shadow-Owner", core/sessions.person_accounts)
sind EINE Person, aber die Anmeldung setzt `last_login_at` nur an der Zeile, mit der man sich anmeldet. Wer sich als Nutzerin
anmeldet, hat bei ihrem Anbieter-Konto nie ein frisches Datum -- ihre Anzeigen galten sonst zu Unrecht als "inaktiv".
Nie angemeldet (F206, 6.11.2026): Wer die Adresse bestaetigt, sich aber nie angemeldet hat, zaehlt ab dem Tag der Bestaetigung (frueheste ueber
Nutzer- und Anbieter-Zeile) -- sonst bliebe so ein Konto fuer immer sichtbar und ungeloescht. Ohne Anmeldung UND ohne Bestaetigung gibt es kein Datum
(None): solche Konten raeumt der Nachtjob "Unbestaetigte Konten" auf (core/maintenance.py).
Sitzungen enden spaetestens nach 14 Tagen (config.MAX_SESSION_LIFETIME): wer die Seite benutzt, meldet sich also mindestens
alle zwei Wochen an. "Nicht angemeldet seit ueber 4 Monaten" heisst deshalb wirklich: seit Monaten nicht benutzt.

Datenschutz: Dritte bekommen nie den Zeitpunkt, nur eine grobe Stufe (4, 6, 12 oder 24 Monate) und nur, wenn sie eingeloggt sind.
System-Konten ("CrewKit Community", Institutionen) sind keine Personen und bekommen nie einen Hinweis.
"""
from datetime import datetime

NOTICE_AFTER_DAYS = 120   # ab hier "laenger nicht angemeldet" (so lange galt schon die Marke "Inaktiv" in PeopleList.jsx)
MONTH_STEPS = ((730, 24), (365, 12), (180, 6), (NOTICE_AFTER_DAYS, 4))   # (mehr als N Tage, Stufe in Monaten), groesste zuerst


def inactive_months(last_login, now=None):
    """Stufe in Monaten (4, 6, 12, 24), wenn die Anmeldung laenger her ist als NOTICE_AFTER_DAYS -- sonst None.
    Ohne Datum (nie angemeldet, z. B. frisch angelegt): None -- dann gibt es nichts zu bewerten."""
    if not isinstance(last_login, datetime):
        return None
    days = ((now or datetime.utcnow()) - last_login).days
    for limit, months in MONTH_STEPS:
        if days > limit:
            return months
    return None


def months_from_text(value, now=None):
    """Wie inactive_months, aber fuer ein ISO-Datum als Text ("2026-03-01T..."), wie es in Antworten steht."""
    try:
        day = datetime.strptime(str(value)[:10], '%Y-%m-%d')
    except ValueError:
        return None
    return inactive_months(day, now)


CHUNK = 400   # SQLite kennt je Abfrage nur begrenzt viele Platzhalter (aeltere Versionen 999)


def _chunks(values, size=CHUNK):
    values = sorted(values)
    return [values[i:i + size] for i in range(0, len(values), size)]


def last_logins(keys):
    """{(art, nummer): datetime | None} -- die JUENGSTE Anmeldung der PERSON (Nutzer- und Anbieter-Konto zusammen).
    Wer sich NIE angemeldet hat, aber die Adresse bestaetigt hat, bekommt den Tag der (fruehesten) Bestaetigung als Beginn (F206, 6.11.2026).
    keys: Menge von ('user' | 'owner', Nummer). System-Konten, unbekannte Nummern und Konten ohne Anmeldung UND ohne Bestaetigung kommen mit None
    zurueck (kein Hinweis); andere Arten fehlen. Hoechstens 4 Abfragen je 400 Personen."""
    from config import db
    from core.system_accounts import real_people_filter
    from models import EquipmentOwner, User
    user_ids = {i for k, i in keys if k == 'user' and isinstance(i, int) and not isinstance(i, bool)}
    owner_ids = {i for k, i in keys if k == 'owner' and isinstance(i, int) and not isinstance(i, bool)}
    rows = []
    for ids in _chunks(user_ids):
        rows += [('user', i, h, t, v) for i, h, t, v in
                 db.session.query(User.id, User.email_hash, User.last_login_at, User.email_verified_at).filter(User.id.in_(ids))]
    for ids in _chunks(owner_ids):
        rows += [('owner', i, h, t, v) for i, h, t, v in
                 db.session.query(EquipmentOwner.id, EquipmentOwner.email_hash, EquipmentOwner.last_login_at, EquipmentOwner.email_verified_at)
                 .filter(EquipmentOwner.id.in_(ids), real_people_filter())]
    hashes = {h for _, _, h, _, _ in rows if h}
    newest = {}   # E-Mail-Hash -> juengste Anmeldung ueber BEIDE Tabellen
    began = {}    # E-Mail-Hash -> fruehester Tag, an dem die Adresse bestaetigt war (Beginn fuer Personen ohne jede Anmeldung)
    for chunk in _chunks(hashes):
        for model in (User, EquipmentOwner):
            for h, t, v in db.session.query(model.email_hash, model.last_login_at, model.email_verified_at).filter(model.email_hash.in_(chunk)):
                if t is not None and (h not in newest or t > newest[h]):
                    newest[h] = t
                if v is not None and (h not in began or v < began[h]):
                    began[h] = v
    result = {}
    for kind, i, h, t, v in rows:
        login = max((x for x in (t, newest.get(h)) if x), default=None)
        # Nie angemeldet, aber bestaetigt (F206): ab dem Tag der Bestaetigung gezaehlt -- sonst bliebe so ein Konto fuer immer sichtbar und ungeloescht.
        # Weder angemeldet noch bestaetigt: None (der Nachtjob "Unbestaetigte Konten" raeumt solche Konten auf, core/maintenance.py).
        result[(kind, i)] = login or min((x for x in (v, began.get(h)) if x), default=None)
    for key in keys:   # angefragt, aber nicht gefunden (System-Konto, unbekannte Nummer): ausdruecklich "kein Datum" -- nie auf etwas anderes zurueckfallen
        if key[0] in ('user', 'owner'):
            result.setdefault(key, None)
    return result


def person_last_login(account):
    """Juengste Anmeldung der Person hinter diesem Konto (Nutzer oder Anbieter) -- ohne jede Anmeldung der Tag der Bestaetigung -- oder None."""
    from models import User
    kind = 'user' if isinstance(account, User) else 'owner'
    return last_logins({(kind, account.id)}).get((kind, account.id))
