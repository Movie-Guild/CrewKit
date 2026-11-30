"""Bewertungen, Antwort-Kennzahlen von Anbietern und App-Score-Punkte. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
from config import db
from datetime import datetime
from models import AppScore, AppScoreHistory, RentalAgreement, Review
# --- Ende Importe ---


RESPONSE_STATS_MIN_REQUESTS = 6

def compute_owner_response_stats(owner_id):
    """Oeffentliche Antwort-Kennzahlen fuer einen Anbieter (Nutzerfeedback 2026-09-29):
    wie hoch die positive Antwortrate ist und wie schnell im Schnitt reagiert wird --
    Ziel: Nutzer:innen sollen schneller erkennen, wer aktiv/verleihbereit ist. Erst ab
    RESPONSE_STATS_MIN_REQUESTS ENTSCHIEDENEN Anfragen sichtbar (sonst wuerde z.B. eine
    einzelne Ablehnung direkt zu Beginn 0% Antwortrate zeigen -- verzerrt bei kleiner
    Stichprobe und unfair gegenueber neuen Anbietern)."""
    decided = RentalAgreement.query.filter(
        RentalAgreement.owner_id == owner_id,
        RentalAgreement.owner_decision.in_(('accept', 'decline')),
        RentalAgreement.owner_decided_at.isnot(None),
    ).all()
    total_requests = RentalAgreement.query.filter(RentalAgreement.owner_id == owner_id).count()

    if len(decided) < RESPONSE_STATS_MIN_REQUESTS:
        return {
            'total_requests': total_requests,
            'decided_requests': len(decided),
            'min_requests_for_stats': RESPONSE_STATS_MIN_REQUESTS,
            'positive_response_rate': None,
            'avg_response_hours': None,
        }

    accepted = sum(1 for a in decided if a.owner_decision == 'accept')
    total_hours = sum(
        (a.owner_decided_at - a.created_at).total_seconds() / 3600
        for a in decided if a.created_at
    )
    return {
        'total_requests': total_requests,
        'decided_requests': len(decided),
        'min_requests_for_stats': RESPONSE_STATS_MIN_REQUESTS,
        'positive_response_rate': round(accepted / len(decided) * 100),
        'avg_response_hours': round(total_hours / len(decided), 1),
    }

# Ab wann gilt eine Bewertung als "genug Datenbasis", um sie als Zahl zu zeigen?
RATING_MIN_REVIEWS = 3

# Doppelblind-Frist: bis beide Seiten bewertet haben, ist nichts sichtbar --
# aber nach dieser Frist wird veroeffentlicht, damit eine schweigende Gegenseite
# eine Bewertung nicht ewig blockieren kann.
RATING_BLIND_DAYS = 14

# Verdiente Eigenschafts-Abzeichen ("Besonders zuverlaessig"): sowohl absolute
# Nennungen als auch Anteil muessen stimmen -- eine einzelne Lobrede reicht nicht.
BADGE_MIN_MENTIONS = 3

BADGE_MIN_SHARE = 0.4

def _reviewer_key(review):
    """Wer hat diese Bewertung GESCHRIEBEN? (fuer die Wiederholungs-Daempfung)"""
    if review.reviewer_type == 'owner':
        return ('owner', review.owner_id)
    return ('user', review.user_id)

def get_visible_reviews(reviews):
    """Doppelblind-Filter: eine Bewertung wird erst sichtbar, wenn die Gegenseite
    fuer dieselbe Vereinbarung ebenfalls bewertet hat -- oder die Frist abgelaufen ist.

    Das ist der wichtigste Schutz gegen Rache-Bewertungen: niemand sieht die
    Bewertung der anderen Seite, bevor er selbst abgegeben hat. Damit lohnt sich
    "ich bewerte schlecht, weil er mich schlecht bewertet hat" schlicht nicht mehr."""
    if not reviews:
        return []

    agreement_ids = {r.agreement_id for r in reviews if r.agreement_id}
    counterparts = {}
    if agreement_ids:
        for other in Review.query.filter(Review.agreement_id.in_(agreement_ids)).all():
            counterparts.setdefault(other.agreement_id, set()).add(other.reviewer_type)

    now = datetime.utcnow()
    visible = []
    for r in reviews:
        types_for_agreement = counterparts.get(r.agreement_id, set())
        both_sides_done = {'user', 'owner'}.issubset(types_for_agreement)
        age_days = (now - r.created_at).days if r.created_at else 0
        if both_sides_done or age_days >= RATING_BLIND_DAYS:
            visible.append(r)
    return visible

# Gesamt-Zufriedenheit wie bei Kleinanzeigen (2026-10-06): Smileys gut/okay/nicht gut = 5/3/1
# Sterne. Oeffentlich ist nur die Stufe (+ positive Eigenschaften), keine Kritik-Texte.
SATISFACTION_STEPS = ((4.5, 'top', 'TOP-Zufriedenheit', '😊'), (4.0, 'gut', 'Gute Zufriedenheit', '🙂'),
                      (3.0, 'ok', 'OK-Zufriedenheit', '😐'), (0.0, 'naja', 'Na ja', '☹️'))


def satisfaction(score, sufficient, total):
    if not total:
        return {'level': 'neu', 'label': 'Noch keine Bewertungen', 'emoji': '🆕'}
    if not sufficient:
        return {'level': 'neu', 'label': 'Noch wenige Bewertungen', 'emoji': '🆕'}
    for limit, level, label, emoji in SATISFACTION_STEPS:
        if score >= limit:
            return {'level': level, 'label': label, 'emoji': emoji}
    return {'level': 'naja', 'label': 'Na ja', 'emoji': '☹️'}


def redact_reviews(items, viewer='other', received_type=None):
    """Bewertungs-Liste (to_dict) fuer die Profil-Antwort anpassen (2026-10-06).
    viewer 'admin': alles. 'self': Bewertungen UEBER die Person erst nach Doppelblind-Freigabe,
    eigene Bewertungen immer. 'other': nur freigegebene; Kritik privat (bei <= 2 Sternen kein
    Kommentar), nur positive Eigenschaften. received_type = reviewer_type der Bewertungen,
    die UEBER die Person geschrieben wurden ('owner' fuer ein Nutzerprofil, 'user' fuer Anbieter)."""
    if viewer == 'admin' or not items:
        return items
    ids = [r.get('id') for r in items if r.get('id')]
    visible = {r.id for r in get_visible_reviews(Review.query.filter(Review.id.in_(ids)).all())} if ids else set()
    out = []
    for r in items:
        written_by_subject = received_type and r.get('reviewer_type') != received_type
        if viewer == 'self' and written_by_subject:
            out.append(r)
            continue
        if r.get('id') not in visible:
            continue
        if viewer == 'other':
            r = dict(r)
            if (r.get('review_stars') or 0) <= 2:
                r['review_comment'] = None
                r['comment_private'] = True
            r['attributes'] = [a for a in (r.get('attributes') or []) if a.get('is_positive')]
        out.append(r)
    return out


def calculate_rating(reviews):
    """Bewertung MIT Fairness-Korrekturen.

    Erwartet ausschliesslich Bewertungen, die ueber die Person geschrieben wurden
    (nicht die, die sie selbst geschrieben hat -- siehe UserRating/OwnerRating).

    Vier Schutzmechanismen:
    1. Doppelblind  -> keine Rache-Bewertungen
    2. Zeitgewichtung -> ein schlechter Tag vor zwei Jahren zaehlt weniger als heute
    3. Bayes-Glaettung -> schuetzt Neulinge vor einer einzelnen Ausreisser-Bewertung
       und verhindert, dass "1x 5 Sterne" wie ein perfekter Ruf aussieht
    4. Wiederholungs-Daempfung -> dieselbe Person, die einen immer wieder bewertet,
       zaehlt mit jedem Mal weniger (gegen gegenseitiges Hochbewerten im Freundeskreis)
    """
    visible = get_visible_reviews(reviews)
    pending = len(reviews) - len(visible)

    if not visible:
        return {
            "score": 0, "raw_score": 0, "total_reviews": 0,
            "sufficient": False, "attributes": {}, "badges": [],
            "pending_reviews": pending, "satisfaction": satisfaction(0, False, 0),
        }

    now = datetime.utcnow()
    weighted_sum = 0.0
    weight_total = 0.0
    seen_from_reviewer = {}

    # Aelteste zuerst: so bekommt die ERSTE Bewertung eines Menschen volles Gewicht
    # und spaetere Wiederholungen desselben Menschen weniger.
    for r in sorted(visible, key=lambda x: x.created_at or now):
        age_days = (now - r.created_at).days if r.created_at else 0
        time_weight = 1.0 / (1.0 + 0.003 * age_days)

        key = _reviewer_key(r)
        seen_from_reviewer[key] = seen_from_reviewer.get(key, 0) + 1
        repeat_weight = 1.0 / seen_from_reviewer[key]   # 1., 2., 3. Mal -> 1, 1/2, 1/3

        w = time_weight * repeat_weight
        weighted_sum += w * (r.review_stars or 0)
        weight_total += w

    raw_score = weighted_sum / weight_total if weight_total > 0 else 0

    # Bayes-Glaettung gegen einen neutralen Startwert C
    C = 3.0
    m = 3
    display_score = (m * C + weighted_sum) / (m + weight_total)

    # Aussagekraft haengt an der Zahl UNTERSCHIEDLICHER Bewertender, nicht an der
    # Gesamtzahl -- sonst koennte eine einzelne Person durch viele Ausleihen einen
    # Ruf im Alleingang erzeugen.
    distinct_reviewers = len(seen_from_reviewer)
    sufficient = distinct_reviewers >= RATING_MIN_REVIEWS

    # Eigenschaften zaehlen (nur aus sichtbaren Bewertungen, nur POSITIVE -- Kritik bleibt privat)
    attr_counts = {}
    for r in visible:
        for attr in r.attributes:
            if attr.is_positive:
                attr_counts[attr.attribute] = attr_counts.get(attr.attribute, 0) + 1

    # Verdiente Abzeichen: haeufig genug UND anteilig bedeutsam
    badges = []
    if sufficient:
        for attribute, count in attr_counts.items():
            share = count / len(visible)
            if count >= BADGE_MIN_MENTIONS and share >= BADGE_MIN_SHARE:
                badges.append({"attribute": attribute, "count": count, "share": round(share, 2)})
        badges.sort(key=lambda b: b["count"], reverse=True)

    return {
        "score": round(display_score, 1),
        "raw_score": round(raw_score, 1),
        "total_reviews": len(visible),
        "distinct_reviewers": distinct_reviewers,
        "sufficient": sufficient,
        "attributes": attr_counts,
        "badges": badges,
        "pending_reviews": pending,   # "noch nicht sichtbar, weil Gegenseite fehlt"
        "satisfaction": satisfaction(display_score, sufficient, len(visible)),
        "smileys": {"good": sum(1 for r in visible if (r.review_stars or 0) >= 4),
                    "okay": sum(1 for r in visible if (r.review_stars or 0) == 3)},
    }

# Punkte-Gewichte aus AppScore.calculate_total_score() -- hier gespiegelt, damit
# AppScoreHistory-Eintraege die tatsaechlich vergebenen Punkte zeigen.
APP_SCORE_FIELD_WEIGHTS = {
    'equipment_shared_count': 10,
    'equipment_rented_count': 5,
    'reviews_given_count': 2,
    'positive_reviews_received': 15,
    'helpful_actions_count': 3,
    'community_contributions': 20,
}

def award_score_points(*, user_id=None, owner_id=None, action_type, points_field, description):
    """Erhoeht ein Zaehlfeld auf AppScore (legt die Zeile bei Bedarf an), rechnet
    total_score neu und schreibt einen AppScoreHistory-Eintrag fuer Transparenz.
    Genau EINES von user_id/owner_id angeben."""
    if not user_id and not owner_id:
        return

    app_score = (
        AppScore.query.filter_by(user_id=user_id).first() if user_id
        else AppScore.query.filter_by(owner_id=owner_id).first()
    )
    if not app_score:
        app_score = AppScore(user_id=user_id, owner_id=owner_id)
        db.session.add(app_score)
        db.session.flush()

    setattr(app_score, points_field, (getattr(app_score, points_field) or 0) + 1)
    app_score.calculate_total_score()  # committet intern

    db.session.add(AppScoreHistory(
        app_score_id=app_score.id,
        action_type=action_type,
        points_change=APP_SCORE_FIELD_WEIGHTS.get(points_field, 0),
        description=description,
    ))
    db.session.commit()
