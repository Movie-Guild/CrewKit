"""Gilden-Abzeichen (Umbau Projekte Schritt 6, 2026-10-05).

Kleiner spielerischer Anreiz, sich einzubringen: jede Kategorie hat vier Raenge im
Gilden-Stil -- Novize -> Lehrling -> Geselle -> Meister. Dazu Sonderabzeichen.

Alles wird bei jedem Profilaufruf LIVE aus vorhandenen Daten berechnet (nichts wird
gespeichert, nichts muss nachgepflegt werden; wer z. B. ein Projekt verlaesst, verliert
dessen Drehtage automatisch). Nur Zahlen, keine Inhalte -- gleiche Grundregel wie die
Profil-Statistik work_stats() in core/collaborators.py. Wer das Profil sehen darf, sieht
die Abzeichen (eingebaut in routes/users.py und routes/owners.py).

Personen werden ueber BEIDE Konten gezaehlt (Nutzer + verknuepfter Shadow-Owner).
Gestaltung der Sticker: client/src/components/GuildSeal.jsx.
"""
from datetime import date, datetime

from config import db
from core.collaborators import projects_of, work_stats
from core.ratings import get_visible_reviews
from models import (
    Equipment,
    EquipmentOwner,
    LocationReview,
    Project,
    ProjectChatMessage,
    ProjectComment,
    RentalAgreement,
    Review,
    User,
)
from core.timefmt import utc_iso

RANKS = ('Novize', 'Lehrling', 'Geselle', 'Meister')
# Waehrend der Beta registriert = Sonderabzeichen "Beta-Pionier"
BETA_END = datetime(2027, 1, 1)

# key, Name, Emoji (Mitte des Siegels), Einheit (Einzahl, Mehrzahl), Schwellen je Rang, Erklaerung
CATEGORIES = (
    ('leihgabe', 'Leihgabe', '🎁', ('kostenlose Ausleihe', 'kostenlose Ausleihen'), (1, 5, 15, 40),
     'Für Equipment, Studios oder Drehorte, die du kostenlos verliehen hast.'),
    ('set', 'Set-Erfahrung', '🎬', ('Projekt', 'Projekte'), (1, 3, 8, 20),
     'Für jedes Projekt, an dem du mitgearbeitet hast (abgesagte zählen nicht).'),
    ('drehtage', 'Drehtag-Sammler', '🎞️', ('Drehtag', 'Drehtage'), (1, 10, 30, 75),
     'Für jeden vergangenen Drehtag in deinen Projekten.'),
    ('premiere', 'Premiere', '🍿', ('fertiger Film', 'fertige Filme'), (1, 3, 6, 12),
     'Für abgeschlossene Projekte mit eingetragenem Ergebnis – der Film ist fertig!'),
    ('scout', 'Scout', '🧭', ('Drehort-Beitrag', 'Drehort-Beiträge'), (1, 3, 10, 25),
     'Für geteilte Drehorte, Ortsberichte, angenommene Änderungs-Vorschläge und geprüfte Vorschläge zu Community-Drehorten.'),
    ('vertrauen', 'Vertrauen', '🤝', ('gute Bewertung', 'gute Bewertungen'), (1, 5, 15, 40),
     'Für Bewertungen mit 4 oder 5 Sternen nach einer Ausleihe.'),
    ('dauerbrenner', 'Dauerbrenner', '🔥', ('Beitrag', 'Beiträge'), (10, 50, 150, 500),
     'Für alles, was du beiträgst: Anzeigen, Projekte, Kommentare, Team-Chat, Bewertungen.'),
    ('urgestein', 'Urgestein', '🪨', ('Monat dabei', 'Monate dabei'), (1, 6, 12, 24),
     'Für die Zeit, die du schon bei CrewKit bist.'),
)


def _ids(keys):
    return [i for t, i in keys if t == 'user'], [i for t, i in keys if t == 'owner']


def _or(*conds):
    conds = [c for c in conds if c is not None]
    return db.or_(*conds) if conds else None


def _in(column, ids):
    return column.in_(ids) if ids else None


def _count(query, cond):
    return query.filter(cond).count() if cond is not None else 0


def member_since(keys):
    """Fruehestes Registrierungsdatum ueber alle Konten der Person (oder None)."""
    uids, oids = _ids(keys)
    candidates = []
    for model, ids in ((User, uids), (EquipmentOwner, oids)):
        if ids:
            for created, terms, verified in db.session.query(model.created_at, model.accepted_terms_at,
                                                             model.email_verified_at).filter(model.id.in_(ids)).all():
                candidates += [d for d in (created, terms, verified) if d]
    return min(candidates) if candidates else None


def badge_values(keys):
    """Rohwerte je Kategorie (Zahlen) fuer eine Person."""
    uids, oids = _ids(keys)
    stats = work_stats(keys)

    free_loans = _count(RentalAgreement.query, db.and_(
        _in(RentalAgreement.owner_id, oids) if oids else db.false(),
        RentalAgreement.agreement_status.in_(('active', 'completed')),
        db.or_(RentalAgreement.total_amount_cents.is_(None), RentalAgreement.total_amount_cents == 0),
    ))

    completed = projects_of(keys, statuses=('completed',))
    premieres = 0
    if completed:
        premieres = Project.query.filter(Project.id.in_(completed), db.or_(
            db.and_(Project.result_video_url.isnot(None), Project.result_video_url != ''),
            db.and_(Project.result_description.isnot(None), Project.result_description != ''),
        )).count()

    locations = _count(Equipment.query, db.and_(_in(Equipment.owner_id, oids), Equipment.listing_type == 'location')) if oids else 0
    reviewer_conds = [db.and_(LocationReview.reviewer_type == 'user', LocationReview.reviewer_id.in_(uids))] if uids else []
    if oids:
        reviewer_conds.append(db.and_(LocationReview.reviewer_type == 'owner', LocationReview.reviewer_id.in_(oids)))
    location_reports = LocationReview.query.filter(db.or_(*reviewer_conds)).count() if reviewer_conds else 0

    # Bewertungen UEBER die Person: ein Review von einer Nutzerin ('user') bewertet den
    # Anbieter (owner_id) und umgekehrt. Nur sichtbare (Doppelblind-Regel, core/ratings.py).
    received_cond = _or(
        db.and_(Review.reviewer_type == 'user', Review.owner_id.in_(oids)) if oids else None,
        db.and_(Review.reviewer_type == 'owner', Review.user_id.in_(uids)) if uids else None,
    )
    received = Review.query.filter(received_cond).all() if received_cond is not None else []
    good_reviews = sum(1 for r in get_visible_reviews(received) if (r.review_stars or 0) >= 4)

    written_cond = _or(
        db.and_(Review.reviewer_type == 'user', Review.user_id.in_(uids)) if uids else None,
        db.and_(Review.reviewer_type == 'owner', Review.owner_id.in_(oids)) if oids else None,
    )
    contributions = sum((
        _count(Equipment.query, _in(Equipment.owner_id, oids)),
        _count(Project.query, _or(_in(Project.user_id, uids), _in(Project.owner_id, oids))),
        _count(ProjectComment.query, _or(_in(ProjectComment.user_id, uids), _in(ProjectComment.owner_id, oids))),
        _count(ProjectChatMessage.query, db.and_(ProjectChatMessage.deleted_at.is_(None),
                                                 _or(_in(ProjectChatMessage.user_id, uids), _in(ProjectChatMessage.owner_id, oids)))
               if (uids or oids) else None),
        _count(Review.query, written_cond),
        location_reports,
    ))

    # Community-Drehorte pflegen (2026-10-06, core/community.py): angenommene + gepruefte Vorschlaege
    from core.community import community_score
    cs = community_score(keys)
    scout_extra = cs['edits_accepted'] + cs['reviews_done']

    since = member_since(keys)
    months = 0
    if since:
        today = date.today()
        months = (today.year - since.year) * 12 + (today.month - since.month) - (1 if today.day < since.day else 0)

    return {
        'leihgabe': free_loans,
        'set': stats['projects'],
        'drehtage': stats['shooting_days'],
        'premiere': premieres,
        'scout': locations + location_reports + scout_extra,
        'vertrauen': good_reviews,
        'dauerbrenner': contributions,
        'urgestein': max(months, 0),
    }, since


def guild_badges(keys):
    """Alle Kategorien mit Rang (0 = noch nicht erreicht, 1-4 = Novize..Meister),
    naechster Schwelle und Erklaerung -- plus Sonderabzeichen."""
    values, since = badge_values(keys)
    from core.community import community_score
    cs = community_score(keys)
    badges = []
    for key, name, emoji, (one, many), thresholds, hint in CATEGORIES:
        value = values[key]
        rank = sum(1 for t in thresholds if value >= t)
        badges.append({
            'key': key, 'name': name, 'emoji': emoji, 'hint': hint,
            'value': value, 'unit': one if value == 1 else many,
            'rank': rank, 'rank_name': RANKS[rank - 1] if rank else None,
            'next_rank_name': RANKS[rank] if rank < len(RANKS) else None,
            'next_threshold': thresholds[rank] if rank < len(thresholds) else None,
            'thresholds': list(thresholds),
        })
    special = []
    if since is None or since < BETA_END:
        special.append({'key': 'beta', 'name': 'Beta-Pionier', 'emoji': '🚀',
                        'hint': 'War schon in der Beta-Phase dabei und hat CrewKit mit aufgebaut.'})
    # Einladen (2026-10-06): ab 3 geworbenen Mitgliedern
    uids = [i for t, i in keys if t == 'user']
    # Nur Eingeladene mit bestaetigter Adresse (2026-11-06): drei Schein-Registrierungen mit erfundenen Adressen gaben sonst das Abzeichen
    invited = User.query.filter(User.referred_by.in_(uids), User.email_verified_at.isnot(None)).count() if uids else 0
    if invited >= 3:
        special.append({'key': 'botschafter', 'name': 'Botschafter:in', 'emoji': '📣',
                        'hint': f'Hat {invited} Leute zu CrewKit eingeladen.'})
    # Wanderpokale (core/community.py): gehoeren gerade dieser Person
    from core.community import traveling_for
    keys_list = sorted(keys)
    main = next(((t, i) for t, i in keys_list if t == 'user'), keys_list[0] if keys_list else None)
    traveling = traveling_for(*main) if main else []
    return {'ranks': list(RANKS), 'badges': badges, 'special': special, 'traveling': traveling,
            'community_score': cs['score'], 'community_trusted': cs['trusted'],
            'member_since': utc_iso(since)}
