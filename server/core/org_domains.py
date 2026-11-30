"""Beitritt per E-Mail-Domain (2026-10-07, Wunsch des Nutzers: "automatisch pruefen, ohne viel
Serverlast, mit wenig Fehlern und robust gegen spaetere Aenderungen").

1. Die Institution beweist EINMAL, dass ihr die Domain gehoert:
   - DNS: TXT-Eintrag "crewkit-verify=<token>" bei _crewkit.<domain> oder bei <domain>, oder
   - Mail: Link an eine feste Admin-Adresse der Domain (admin@, webmaster@ ... -- dieselbe Liste, mit
     der Zertifizierungsstellen Domains fuer SSL-Zertifikate pruefen). Gilt 1 Jahr.
2. Mitglieder bestaetigen ihre Adresse name@domain per Link (Knopf auf der Seite, kein GET-Klick --
   Mail-Scanner von Hochschulen oeffnen Links automatisch). Danach Mitglied ohne Admin-Freigabe.
3. Pflege (taeglicher Job, sehr wenig Last): DNS-Domains alle 30 Tage neu pruefen; erst nach ZWEI
   Fehlschlaegen hintereinander pausieren (ein kurzer DNS-Ausfall pausiert nichts). Mitglieder
   bestaetigen ihre Adresse jaehrlich neu, sonst endet die Mitgliedschaft (nur Rolle "Mitglied").

DNS-Abfrage nur mit der Python-Standardbibliothek (keine neue Abhaengigkeit), ueber die Nameserver
des Servers (/etc/resolv.conf) -- kein externer Dienst.
"""
import re
import secrets
import socket
import struct
from datetime import datetime, timedelta

FREEMAIL = {
    'gmail.com', 'googlemail.com', 'web.de', 'gmx.de', 'gmx.net', 'gmx.at', 'gmx.ch', 'gmx.com', 't-online.de',
    'outlook.com', 'outlook.de', 'hotmail.com', 'hotmail.de', 'live.com', 'live.de', 'msn.com', 'yahoo.com',
    'yahoo.de', 'ymail.com', 'icloud.com', 'me.com', 'mac.com', 'aol.com', 'aol.de', 'freenet.de', 'posteo.de',
    'posteo.net', 'mailbox.org', 'proton.me', 'protonmail.com', 'protonmail.ch', 'pm.me', 'tutanota.com',
    'tutanota.de', 'tuta.io', 'tuta.com', 'arcor.de', 'vodafone.de', '1und1.de', 'online.de', 'email.de',
    'mail.de', 'kabelmail.de', 'mail.com', 'zoho.com', 'yandex.com', 'yandex.ru', 'mail.ru', 'gmx.li',
}
# Zweistufige Endungen, die allein KEINE Institution sind (co.uk, ac.at ...)
SUFFIXES_2 = {
    'co.uk', 'ac.uk', 'org.uk', 'gov.uk', 'ac.at', 'co.at', 'or.at', 'gv.at', 'com.au', 'edu.au', 'ac.jp',
    'co.jp', 'com.br', 'ac.nz', 'co.nz', 'ac.za', 'co.za', 'com.tr', 'edu.tr', 'ac.il', 'co.il', 'ac.in',
    'co.in', 'edu.pl', 'com.pl',
}
MAIL_PREFIXES = ('admin', 'administrator', 'webmaster', 'hostmaster', 'postmaster')
MAX_DOMAINS = 10
RECHECK_DAYS = 30
RETRY_DAYS = 1
FAILS_TO_PAUSE = 2
MAIL_VALID_DAYS = 365
MEMBER_VALID_DAYS = 365
RECONFIRM_GRACE_DAYS = 30
PENDING_DAYS = 7               # unbestaetigte Domain-Beitritte nach 7 Tagen loeschen
EXPIRY_WARN_DAYS = 30          # Mail-Domains: Admins 30 Tage vor Ablauf erinnern
DUE_SLACK = timedelta(hours=2)  # Job-Startzeit schwankt um Millisekunden -- sonst rutscht jede 2. Pruefung einen Tag
HEALTH_NAME = 'example.com'    # Gegenprobe: antwortet der eigene Resolver ueberhaupt richtig?
TXT_PREFIX = 'crewkit-verify='
_LABEL = re.compile(r'^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$')


def normalize(text):
    """(domain, fehler): 'Uni-X.DE' -> 'uni-x.de'. Umlaut-Domains als xn--…"""
    raw = (text.strip() if isinstance(text, str) else '').lower().lstrip('@')   # Zahl/Liste/Objekt: keine Domain (400) statt AttributeError (500), F232
    if raw.startswith('*.'):
        raw = raw[2:]
    raw = raw.rstrip('.')
    try:
        domain = raw.encode('idna').decode('ascii')
    except UnicodeError:
        return None, 'Ungültige Domain'
    labels = domain.split('.')
    if len(domain) > 253 or len(labels) < 2 or not all(_LABEL.match(p) for p in labels) or labels[-1].isdigit():
        return None, 'Bitte eine Domain wie „uni-beispiel.de“ angeben'
    if domain in FREEMAIL:
        return None, 'Freemail-Adressen (z. B. gmail, web.de) gehören keiner Institution'
    if domain in SUFFIXES_2:
        return None, 'Das ist nur eine Endung, keine Domain einer Institution'
    return domain, None


def email_domain(email):
    email = email.strip().lower() if isinstance(email, str) else ''   # Zahl/Liste -> keine Adresse (vorher AttributeError, 2026-11-04)
    if email.count('@') != 1 or len(email) > 254:
        return None
    local, domain = email.split('@')
    if not local or not domain:
        return None
    domain, error = normalize(domain)
    return None if error else domain


def is_active(d):
    return bool(d.verified_at) and not d.paused_at


def status(d):
    if not d.verified_at:
        return 'pending'
    return 'paused' if d.paused_at else 'active'


def matches(d, domain):
    return bool(domain) and (domain == d.domain or (d.include_subdomains and domain.endswith('.' + d.domain)))


def matching_domain(org, email):
    """Aktive Domain der Institution, zu der die Adresse passt -- oder None."""
    from models import OrgDomain
    domain = email_domain(email)
    if not domain:
        return None
    for d in OrgDomain.query.filter_by(org_id=org.id).all():
        if is_active(d) and matches(d, domain):
            return d
    return None


def taken_by_other(org, domain):
    """Andere Institution, die diese Domain AKTIV bestaetigt hat. Pausierte Anspruesche blockieren nicht
    (Befund 2026-10-07: sonst konnte die echte Besitzerin eine verwaiste Domain nie bestaetigen)."""
    from models import Organization, OrgDomain
    other = (OrgDomain.query.filter(OrgDomain.domain == domain, OrgDomain.org_id != org.id,
                                    OrgDomain.verified_at.isnot(None), OrgDomain.paused_at.is_(None)).first())
    return Organization.query.get(other.org_id) if other else None


def invalidate_tokens(purpose, person=None):
    """Offene Links einer Art entwerten (z. B. wenn die Domain oder Mitgliedschaft geloescht wird)."""
    from models import VerificationToken
    q = VerificationToken.query.filter(VerificationToken.purpose == purpose, VerificationToken.used_at.is_(None))
    if person:
        kind, pid = person
        q = q.filter(VerificationToken.user_id == pid) if kind == 'user' else q.filter(VerificationToken.owner_id == pid)
    for vt in q.all():
        vt.used_at = datetime.utcnow()


def release_members(org, d):
    """Domain weg (geloescht oder an eine andere Institution gegangen): wer ueber sie Mitglied wurde,
    bleibt normales Mitglied -- ohne Domain-Bindung und ohne jaehrliche Neu-Bestaetigung."""
    from models import OrgDomain, OrgMember
    others = [x for x in OrgDomain.query.filter(OrgDomain.org_id == org.id, OrgDomain.id != d.id).all() if is_active(x)]
    for m in OrgMember.query.filter(OrgMember.org_id == org.id, OrgMember.domain_email.isnot(None)).all():
        dom = email_domain(m.domain_email)
        if matches(d, dom) and not any(matches(x, dom) for x in others):
            m.domain_email = None
            m.domain_confirmed_at = None
            m.reconfirm_sent_at = None


def claim(org, d):
    """Nach erfolgreicher Bestaetigung: pausierte Anspruesche ANDERER Institutionen auf dieselbe Domain
    aufloesen (deren Mitglieder bleiben normale Mitglieder, Admins bekommen Bescheid)."""
    from config import db
    from models import Organization, OrgDomain
    for other in OrgDomain.query.filter(OrgDomain.domain == d.domain, OrgDomain.org_id != org.id,
                                        OrgDomain.verified_at.isnot(None)).all():
        other_org = Organization.query.get(other.org_id)
        if other_org:
            release_members(other_org, other)
            notify_admins(other_org, f'🌐 Domain {other.domain} entfernt', f'„{org.name}“ hat die Domain neu bestätigt. '
                          'Eure Bestätigung war pausiert, deshalb gehört sie jetzt dort hin.', f'/org/{other_org.slug}')
        invalidate_tokens(f'org_domain_{other.id}')
        db.session.delete(other)


def new_token():
    return secrets.token_hex(16)


def serialize(d):
    from core.timefmt import utc_iso
    return {'id': d.id, 'domain': d.domain, 'include_subdomains': d.include_subdomains, 'status': status(d),
            'method': d.method, 'verified_at': utc_iso(d.verified_at), 'expires_at': utc_iso(d.expires_at),
            'paused_at': utc_iso(d.paused_at), 'txt_name': f'_crewkit.{d.domain}', 'txt_value': TXT_PREFIX + d.token,
            'mail_options': [f'{p}@{d.domain}' for p in MAIL_PREFIXES]}


def public_list(org):
    """Aktive Domains fuer die Seite der Institution ('*.' = Subdomains erlaubt)."""
    from models import OrgDomain
    out = []
    for d in OrgDomain.query.filter_by(org_id=org.id).order_by(OrgDomain.domain).all():
        if is_active(d):
            out.append(d.domain)
            if d.include_subdomains:
                out.append('*.' + d.domain)
    return out


# --- DNS (Standardbibliothek) ---------------------------------------------------------------

def _nameservers():
    try:
        with open('/etc/resolv.conf') as fh:
            lines = fh.read().splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        parts = line.split()
        if len(parts) >= 2 and parts[0] == 'nameserver':
            out.append(parts[1])   # IPv6 mit %scope bleibt (fe80::1%eth0) -- getaddrinfo loest das auf
    return out[:3]


def _skip_name(buf, pos):
    while True:
        length = buf[pos]
        if length == 0:
            return pos + 1
        if length & 0xC0 == 0xC0:
            return pos + 2
        pos += 1 + length


def _build_query(name, qid):
    header = struct.pack('>HHHHHH', qid, 0x0100, 1, 0, 0, 1)   # Rekursion erwuenscht, 1 Frage, 1 Zusatz (EDNS0)
    qname = b''.join(bytes([len(p)]) + p.encode('ascii') for p in name.split('.')) + b'\x00'
    opt = b'\x00' + struct.pack('>HHIH', 41, 4096, 0, 0)       # EDNS0: Antworten bis 4096 Bytes per UDP
    return header + qname + struct.pack('>HH', 16, 1) + opt  # TXT, IN


def _parse_txt(buf, qid):
    """('ok'|'nx'|'servfail'|'bad', [Texte])."""
    if len(buf) < 12:
        return 'bad', []
    rid, flags, qd, an, _, _ = struct.unpack('>HHHHHH', buf[:12])
    if rid != qid:
        return 'bad', []
    rcode = flags & 0x000F
    if rcode == 3:
        return 'nx', []
    if rcode != 0:
        return 'servfail', []   # SERVFAIL/REFUSED: der Server hat geantwortet, die Domain ist kaputt
    pos = 12
    for _ in range(qd):
        pos = _skip_name(buf, pos) + 4
    texts = []
    for _ in range(an):
        pos = _skip_name(buf, pos)
        rtype, _, _, rdlen = struct.unpack('>HHIH', buf[pos:pos + 10])
        pos += 10
        rdata = buf[pos:pos + rdlen]
        pos += rdlen
        if rtype == 16:
            parts, i = [], 0
            while i < len(rdata):
                n = rdata[i]
                parts.append(rdata[i + 1:i + 1 + n])
                i += 1 + n
            texts.append(b''.join(parts).decode('utf-8', 'replace'))
    return 'ok', texts


def _ask(server, payload, qid, timeout):
    family, _, _, _, sockaddr = socket.getaddrinfo(server, 53, type=socket.SOCK_DGRAM)[0]
    with socket.socket(family, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        sock.sendto(payload, sockaddr)
        buf = sock.recv(4096)
    if len(buf) > 2 and buf[2] & 0x02:   # TC-Bit: Antwort abgeschnitten -> per TCP nochmal
        with socket.create_connection((server, 53), timeout=timeout) as sock:
            sock.sendall(struct.pack('>H', len(payload)) + payload)
            size = struct.unpack('>H', _recv_exact(sock, 2))[0]
            buf = _recv_exact(sock, size)
    return _parse_txt(buf, qid)


def _recv_exact(sock, n):
    data = b''
    while len(data) < n:
        chunk = sock.recv(n - len(data))
        if not chunk:
            raise OSError('DNS-Verbindung abgebrochen')
        data += chunk
    return data


def txt_query(name, timeout=3.0, servers=None):
    """(Zustand, [Texte]). Zustand: 'ok' | 'nx' (gibt es nicht) | 'servfail' (Server antwortet mit Fehler)
    | 'unreachable' (kein Server hat geantwortet)."""
    had_error = False
    for server in (servers or _nameservers()):
        qid = secrets.randbelow(65536)
        try:
            state, texts = _ask(server, _build_query(name, qid), qid, timeout)
        except (OSError, struct.error, IndexError, ValueError):
            continue
        if state in ('ok', 'nx'):
            return state, texts
        had_error = had_error or state == 'servfail'
    return ('servfail' if had_error else 'unreachable'), []


def resolver_healthy(lookup=None):
    """Gegenprobe vor dem Werten: liefert der eigene Resolver fuer eine sichere Domain eine Antwort?"""
    state, _ = (lookup or txt_query)(HEALTH_NAME)
    return state in ('ok', 'nx')


def dns_has_token(d, lookup=None):
    """'ok' (Eintrag gefunden), 'missing' (alle Namen beantwortet, kein Eintrag) oder 'unreachable'
    (mindestens ein Name ohne Antwort -- dann nichts werten, Befund 2026-10-07)."""
    lookup = lookup or txt_query
    wanted = TXT_PREFIX + d.token
    states = []
    for name in (f'_crewkit.{d.domain}', d.domain):
        state, texts = lookup(name)
        if any(t.strip() == wanted for t in texts):
            return 'ok'
        states.append(state)
    return 'missing' if all(st in ('ok', 'nx', 'servfail') for st in states) else 'unreachable'


# --- Pflege (taeglicher Job) -----------------------------------------------------------------

def notify_admins(org, title, body, url):
    from core.notifications import create_notification
    from core.orgs import ADMIN_ROLES
    from models import OrgMember
    for m in OrgMember.query.filter(OrgMember.org_id == org.id, OrgMember.status == 'active',
                                    OrgMember.role.in_(ADMIN_ROLES)).all():
        create_notification(m.person_id, m.person_type, title, body, notif_type='action', action_url=url, action_label='Ansehen')


def send_member_link(org, member, email, reconfirm=False):
    """Bestaetigungs-Link an name@domain. Die Adresse liegt bis zur Bestaetigung nur als
    domain_email_pending vor. Der Link ist an Konto, Institution, Mitglieds-Zeile UND Adresse
    gebunden (Befund 2026-10-07: vorher nur an die Zeilen-Nummer, die SQLite nach dem Loeschen neu vergibt)."""
    from core.mail import create_verification_token, send_email
    from encryption import hmac_email
    from payments.stripe_provider import FRONTEND_URL
    member.domain_email_pending = email
    kwargs = {'user_id': member.person_id} if member.person_type == 'user' else {'owner_id': member.person_id}
    hours = RECONFIRM_GRACE_DAYS * 24 if reconfirm else 72
    vt = create_verification_token(purpose=f'org_join_{org.id}', target_value=f'{member.id}:{hmac_email(email)}',
                                   ttl_hours=hours, **kwargs)
    url = f'{FRONTEND_URL}/org/beitreten/{vt.raw_token}'
    valid = f'{RECONFIRM_GRACE_DAYS} Tage' if reconfirm else '72 Stunden'
    if reconfirm:
        subject = f'Bitte bestätige deine Mitgliedschaft bei {org.name} — CrewKit'
        intro = (f'deine Mitgliedschaft bei {org.name} läuft über diese Adresse. Einmal im Jahr bestätigen '
                 f'wir, dass sie noch zu dir gehört. Ohne Bestätigung endet die Mitgliedschaft in {RECONFIRM_GRACE_DAYS} Tagen.')
    else:
        subject = f'Beitritt zu {org.name} bestätigen — CrewKit'
        intro = f'du möchtest mit dieser Adresse {org.name} auf CrewKit beitreten.'
    body = (f'Hallo,\n\n{intro}\n\nÖffne den Link und tippe auf „Bestätigen“ (du musst bei CrewKit angemeldet sein):\n\n'
            f'{url}\n\nDer Link ist {valid} gültig. Warst du das nicht? Dann ignoriere diese E-Mail.')
    return send_email(email, subject, body)


def send_domain_mail(org, d, address, identity):
    from core.mail import create_verification_token, send_email
    from payments.stripe_provider import FRONTEND_URL
    from core.collaborators import canonical_key
    kind, pid = canonical_key(identity.get('role'), identity.get('id'))
    kwargs = {'user_id': pid} if kind == 'user' else {'owner_id': pid}
    # an Zeile UND ihren Zufalls-Token gebunden (Zeilen-Nummern vergibt SQLite nach dem Loeschen neu)
    vt = create_verification_token(purpose=f'org_domain_{d.id}', target_value=f'{d.id}:{d.token}', ttl_hours=72, **kwargs)
    url = f'{FRONTEND_URL}/org/domain/{vt.raw_token}'
    body = (f'Hallo,\n\ndie Institution „{org.name}“ möchte auf CrewKit (Plattform zum Teilen von Film-Equipment) '
            f'die Domain {d.domain} nutzen: Wer eine bestätigte Adresse @{d.domain} hat, kann dann ohne Freigabe '
            f'Mitglied werden.\n\nWenn das in Ordnung ist, öffne den Link und tippe auf „Bestätigen“:\n\n{url}\n\n'
            f'Der Link ist 72 Stunden gültig. Kennst du die Institution nicht? Dann ignoriere diese E-Mail – '
            f'ohne Bestätigung passiert nichts.')
    return send_email(address, f'Domain {d.domain} für {org.name} bestätigen — CrewKit', body)


def _older(ts, days, now):
    return ts is None or ts <= now - timedelta(days=days) + DUE_SLACK


def _anonymized(m):
    from models import EquipmentOwner, User
    person = (User if m.person_type == 'user' else EquipmentOwner).query.get(m.person_id)
    return person is None or getattr(person, 'anonymized_at', None) is not None


def _member_domain_state(org, email):
    """'active' (passende aktive Domain), 'paused' (nur pausiert) oder 'gone' (keine mehr)."""
    from models import OrgDomain
    dom = email_domain(email)
    rows = [d for d in OrgDomain.query.filter_by(org_id=org.id).all() if d.verified_at and matches(d, dom)]
    if any(is_active(d) for d in rows):
        return 'active'
    return 'paused' if rows else 'gone'


def run_checks(now=None, lookup=None, log=print):
    """Taeglich: Mail-Domains vor Ablauf erinnern/pausieren, DNS neu pruefen, Mitglieder jaehrlich neu
    bestaetigen lassen. Jede Zeile einzeln gespeichert -- ein Fehler stoppt nicht den ganzen Lauf.
    Netzwerk-Abfragen laufen OHNE offene Schreib-Transaktion (SQLite-Sperre, Befund 2026-10-07)."""
    from types import SimpleNamespace
    from config import db
    from core.notifications import create_notification
    from models import Organization, OrgDomain, OrgMember
    now = now or datetime.utcnow()
    lookup = lookup or txt_query
    stats = {'checked': 0, 'paused': 0, 'warned': 0, 'reconfirm_sent': 0, 'ended': 0, 'released': 0, 'errors': 0}

    # 1) Mail-bestaetigte Domains: 30 Tage vorher erinnern, nach 1 Jahr pausieren
    for d in OrgDomain.query.filter(OrgDomain.verified_at.isnot(None), OrgDomain.method == 'mail').all():
        try:
            org = Organization.query.get(d.org_id)
            if not org or d.paused_at or not d.expires_at:
                continue
            if d.expires_at <= now:
                d.paused_at = now
                stats['paused'] += 1
                notify_admins(org, f'🌐 Domain {d.domain} pausiert', 'Die Bestätigung per Mail ist ein Jahr alt. '
                              'Bitte bestätige die Domain neu, dann läuft der Beitritt per E-Mail wieder.', f'/org/{org.slug}')
            elif d.expires_at <= now + timedelta(days=EXPIRY_WARN_DAYS) and not d.expiry_warned_at:
                d.expiry_warned_at = now
                stats['warned'] += 1
                notify_admins(org, f'🌐 Domain {d.domain} läuft bald ab', 'Die Bestätigung per Mail gilt noch '
                              f'bis {d.expires_at:%d.%m.%Y}. Bitte jetzt erneuern (Mail oder DNS-Eintrag).', f'/org/{org.slug}')
            db.session.commit()
        except Exception as exc:  # noqa: BLE001
            db.session.rollback()
            stats['errors'] += 1
            log(f'Org-Domain {d.id}: {exc}')

    # 2) DNS: erst faellige Domains sammeln, dann abfragen, dann werten
    due = [(d.id, d.domain, d.token) for d in OrgDomain.query.filter(OrgDomain.verified_at.isnot(None),
                                                                      OrgDomain.method == 'dns').all()
           if _older(d.last_check_at, RECHECK_DAYS, now) or (d.fail_count and _older(d.last_check_at, RETRY_DAYS, now))]
    db.session.commit()   # Lese-Transaktion beenden, bevor das Netzwerk dran ist
    if due and resolver_healthy(lookup):
        results = [(did, dns_has_token(SimpleNamespace(domain=dom, token=tok), lookup)) for did, dom, tok in due]
        for did, result in results:
            try:
                stats['checked'] += 1
                d = OrgDomain.query.get(did)
                org = Organization.query.get(d.org_id) if d else None
                if not d or not org or result == 'unreachable':
                    continue   # Domain inzwischen weg, oder keine Antwort -- nichts werten, morgen nochmal
                d.last_check_at = now
                if result == 'ok':
                    d.fail_count = 0
                    d.paused_at = None
                else:
                    d.fail_count = (d.fail_count or 0) + 1
                    if d.fail_count >= FAILS_TO_PAUSE and not d.paused_at:
                        d.paused_at = now
                        stats['paused'] += 1
                        notify_admins(org, f'🌐 Domain {d.domain} pausiert', 'Der DNS-Eintrag crewkit-verify fehlt. Neue '
                                      'Mitglieder können nicht mehr per E-Mail beitreten. Bitte den Eintrag wieder anlegen '
                                      'und neu prüfen.', f'/org/{org.slug}')
                db.session.commit()
            except Exception as exc:  # noqa: BLE001
                db.session.rollback()
                stats['errors'] += 1
                log(f'Org-Domain {did}: {exc}')

    # 3) Nie bestaetigte Domain-Beitritte nach 7 Tagen aufraeumen (der Link galt nur 72 Stunden)
    for m in OrgMember.query.filter(OrgMember.status == 'domain_pending',
                                    OrgMember.created_at <= now - timedelta(days=PENDING_DAYS)).all():
        try:
            invalidate_tokens(f'org_join_{m.org_id}', (m.person_type, m.person_id))
            db.session.delete(m)
            db.session.commit()
            stats['expired_pending'] = stats.get('expired_pending', 0) + 1
        except Exception as exc:  # noqa: BLE001
            db.session.rollback()
            stats['errors'] += 1
            log(f'Org-Mitglied {m.id}: {exc}')

    # 4) Mitglieder: jaehrlich neu bestaetigen
    member_ids = [m.id for m in OrgMember.query.filter(OrgMember.domain_confirmed_at.isnot(None),
                                                       OrgMember.status == 'active').all()]
    for mid in member_ids:
        try:
            m = OrgMember.query.get(mid)
            org = Organization.query.get(m.org_id) if m else None
            if not m or not org or not _older(m.domain_confirmed_at, MEMBER_VALID_DAYS, now):
                continue
            if _anonymized(m):
                m.domain_email = m.domain_email_pending = None
                m.domain_confirmed_at = m.reconfirm_sent_at = None
                db.session.commit()
                continue
            state = _member_domain_state(org, m.domain_email)
            if state == 'gone':   # Domain entfernt: normales Mitglied, keine Mails mehr
                m.domain_email = m.domain_email_pending = None
                m.domain_confirmed_at = m.reconfirm_sent_at = None
                stats['released'] += 1
                db.session.commit()
                continue
            if state == 'paused':
                # Domain pausiert: nicht mahnen, nicht entfernen. Die Frist startet neu, sobald die Domain wieder
                # aktiv ist (vorher lief sie weiter -- Befund Runde 2).
                if m.reconfirm_sent_at:
                    m.reconfirm_sent_at = None
                    db.session.commit()
                continue
            if not m.reconfirm_sent_at:
                m.reconfirm_sent_at = now   # vor dem Versand speichern: lieber keine als doppelte Mail
                db.session.commit()
                sent = False
                try:
                    sent = bool(m.domain_email and send_member_link(org, m, m.domain_email, reconfirm=True))
                    db.session.commit()
                except Exception as exc:  # noqa: BLE001
                    db.session.rollback()
                    log(f'Neu-Bestaetigung {mid}: {exc}')
                if sent:
                    stats['reconfirm_sent'] += 1
                else:
                    m = OrgMember.query.get(mid)   # Mail ging nicht raus: morgen nochmal, niemanden ungefragt entfernen
                    m.reconfirm_sent_at = None
                    db.session.commit()
                continue
            if not _older(m.reconfirm_sent_at, RECONFIRM_GRACE_DAYS, now):
                continue
            if m.role == 'member':
                person = (m.person_type, m.person_id)
                invalidate_tokens(f'org_join_{org.id}', person)
                db.session.delete(m)
                stats['ended'] += 1
                create_notification(person[1], person[0], f'🏫 Mitgliedschaft bei {org.name} beendet',
                                    'Deine E-Mail-Adresse wurde nicht neu bestätigt. Du kannst jederzeit wieder beitreten.',
                                    action_url=f'/org/{org.slug}', action_label='Ansehen')
            else:
                # Admins/Manager:innen nicht automatisch entfernen -- nur Bescheid geben (alle 30 Tage erneut)
                from core.rental_flow import _person_name
                m.reconfirm_sent_at = now
                notify_admins(org, '🏫 Rolle ohne bestätigte Adresse', f'{_person_name(m.person_type, m.person_id)} hat die '
                              'Adresse der Institution nicht neu bestätigt. Bitte prüfe die Rolle.', f'/org/{org.slug}')
            db.session.commit()
        except Exception as exc:  # noqa: BLE001
            db.session.rollback()
            stats['errors'] += 1
            log(f'Org-Mitglied {mid}: {exc}')
    return stats
