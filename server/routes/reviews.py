"""Bewertungen nach einer Ausleihe: abgeben, bearbeiten, loeschen, Berechtigung pruefen. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
from config import api, db
from core.identity import get_current_user_identity, resolve_my_owner_id
from core.inputs import record_id
from core.ratings import award_score_points
from datetime import datetime
from flask import make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource
from models import (
    RentalAgreement,
    Review,
    ReviewAttribute,
)
# --- Ende Importe ---


POSITIVE_ATTRIBUTES = ('zuverlaessig', 'freundlich', 'puenktlich', 'professionell', 'gute_kommunikation')
NEGATIVE_ATTRIBUTES = ('unzuverlaessig', 'unfreundlich', 'unpuenktlich', 'unprofessionell', 'schlechte_kommunikation')


def _clean_review(data, current_stars=None):
    """(sterne, kommentar, attribute, fehler) -- gleiche Regeln fuer Abgeben und Bearbeiten (2026-10-21, GESAMTPRUEFUNG F40).
    Vorher: Bearbeiten nahm beliebige Sterne (0, 100) und Texte; Eigenschaften waren freier Text."""
    stars = data.get('review_stars', current_stars)
    if not isinstance(stars, int) or isinstance(stars, bool) or not 1 <= stars <= 5:
        return None, None, None, 'Bitte wähle einen Smiley'
    comment = ' '.join(str(data.get('review_comment') or '').split())[:1000] if 'review_comment' in data else None
    if stars <= 2 and len(comment or '') < 10:
        return None, None, None, 'Bitte schreib kurz, was nicht gut war (mind. 10 Zeichen)'
    allowed = POSITIVE_ATTRIBUTES if stars >= 4 else NEGATIVE_ATTRIBUTES if stars <= 2 else ()
    attributes = None
    if 'attributes' in data:
        raw = data.get('attributes')
        attributes = [a for a in dict.fromkeys(x for x in (raw if isinstance(raw, list) else []) if isinstance(x, str)) if a in allowed]   # Zahl/Liste in Liste: vorher TypeError (2026-11-04)
    return stars, comment, attributes, None


class ReviewHandling(Resource):
    @jwt_required()
    def post(self):
        """Bewertung nach einer ABGESCHLOSSENEN Ausleihe abgeben. Wer bewertet und wer bewertet wird, ergibt sich aus der
        Ausleihe selbst (2026-10-21, GESAMTPRUEFUNG F40, S1): vorher kamen agreement_id, user_id und owner_id aus dem
        Inhalt und wurden nicht mit der Ausleihe verglichen -- jede Person konnte jede Anbieter:in beliebig oft
        (mit erfundenen Ausleihe-Nummern) bewerten."""
        from core.identity import agreement_side
        data = request.get_json(silent=True) or {}
        identity = get_current_user_identity()
        agreement = db.session.get(RentalAgreement, record_id(data.get('agreement_id'))) if record_id(data.get('agreement_id')) else None
        if agreement is None:
            return make_response({"error": "Ausleihe nicht gefunden"}, 404)
        side = agreement_side(identity, agreement)
        if side is None:
            return make_response({"error": "Bewerten können nur die Beteiligten dieser Ausleihe"}, 403)
        if agreement.agreement_status != 'completed':
            return make_response({"error": "Bewerten geht nach der Rückgabe"}, 409)
        stars, comment, attributes, error = _clean_review(data)
        if error:
            return make_response({"error": error}, 400)
        if Review.query.filter_by(agreement_id=agreement.id, reviewer_type=side).first():
            return make_response({"error": "Du hast bereits eine Bewertung für diese Vereinbarung abgegeben"}, 409)
        user_id, owner_id = agreement.user_id, agreement.owner_id
        now = datetime.utcnow()
        new_review = Review(review_stars=stars, review_comment=comment or '', reviewer_type=side, created_at=now,
                            updated_at=now, agreement_id=agreement.id, user_id=user_id, owner_id=owner_id)
        db.session.add(new_review)
        db.session.flush()
        for attr_key in attributes or []:
            db.session.add(ReviewAttribute(review_id=new_review.id, attribute=attr_key, is_positive=stars >= 4))
        db.session.commit()

        # Pro-Bono-Score: wer bewertet bekommt Punkte, bei >=4 Sternen bekommt
        # die bewertete Gegenseite zusaetzlich "positive_reviews_received".
        is_positive = stars >= 4
        if side == 'user':
            award_score_points(user_id=user_id, action_type='review_given',
                               points_field='reviews_given_count', description='Bewertung abgegeben')
            if is_positive:
                award_score_points(owner_id=owner_id, action_type='positive_review_received',
                                   points_field='positive_reviews_received', description='Positive Bewertung erhalten')
        else:
            award_score_points(owner_id=owner_id, action_type='review_given',
                               points_field='reviews_given_count', description='Bewertung abgegeben')
            if is_positive:
                award_score_points(user_id=user_id, action_type='positive_review_received',
                                   points_field='positive_reviews_received', description='Positive Bewertung erhalten')
        return make_response(new_review.to_dict(), 201)

api.add_resource(ReviewHandling, '/review')

class UserReviewEditing(Resource):
    @jwt_required()
    def patch(self, user_id, review_id):
        selected_review = Review.query.filter_by(user_id = user_id, id = review_id).first()
        if not selected_review:
            return make_response({"error": "Bewertung nicht gefunden"}, 404)

        # user_id auf der Review kann auch die bewertete (nicht die bewertende) Seite sein --
        # nur bearbeiten, wenn dieser Nutzer wirklich der Autor (reviewer_type='user') war.
        identity = get_current_user_identity()
        is_author = (
            selected_review.reviewer_type == 'user' and
            identity.get('role') == 'user' and identity.get('id') == user_id
        )
        if not is_author:
            return make_response({"error": "Keine Berechtigung für diese Bewertung"}, 403)

        data = request.get_json(silent=True) or {}
        if 'review_comment' not in data:
            data['review_comment'] = selected_review.review_comment   # Regel "Kritik braucht Begruendung" pruefen
        stars, comment, attributes, error = _clean_review(data, selected_review.review_stars)
        if error:
            return make_response({"error": error}, 400)
        selected_review.review_stars, selected_review.review_comment = stars, comment or ''
        selected_review.updated_at = datetime.utcnow()

        # Eigenschaften neu (nur bekannte, passend zum Smiley)
        if attributes is not None:
            ReviewAttribute.query.filter_by(review_id=selected_review.id).delete()
            for attr_key in attributes:
                db.session.add(ReviewAttribute(review_id=selected_review.id, attribute=attr_key, is_positive=stars >= 4))

        db.session.commit()
        return make_response(selected_review.to_dict(), 202)

api.add_resource(UserReviewEditing, '/user/<int:user_id>/review/<int:review_id>/')

class OwnerReviewEditing(Resource):
    @jwt_required()
    def patch(self, owner_id, review_id):
        selected_review = Review.query.filter_by(owner_id = owner_id, id = review_id).first()
        if not selected_review:
            return make_response({"error": "Bewertung nicht gefunden"}, 404)

        identity = get_current_user_identity()
        is_author = (
            selected_review.reviewer_type == 'owner' and
            resolve_my_owner_id(identity) == owner_id  # inkl. Shadow-Owner (2026-09-30)
        )
        if not is_author:
            return make_response({"error": "Keine Berechtigung für diese Bewertung"}, 403)

        data = request.get_json(silent=True) or {}
        if 'review_comment' not in data:
            data['review_comment'] = selected_review.review_comment   # Regel "Kritik braucht Begruendung" pruefen
        stars, comment, attributes, error = _clean_review(data, selected_review.review_stars)
        if error:
            return make_response({"error": error}, 400)
        selected_review.review_stars, selected_review.review_comment = stars, comment or ''
        selected_review.updated_at = datetime.utcnow()

        # Eigenschaften neu (nur bekannte, passend zum Smiley)
        if attributes is not None:
            ReviewAttribute.query.filter_by(review_id=selected_review.id).delete()
            for attr_key in attributes:
                db.session.add(ReviewAttribute(review_id=selected_review.id, attribute=attr_key, is_positive=stars >= 4))

        db.session.commit()
        return make_response(selected_review.to_dict(), 202)

api.add_resource(OwnerReviewEditing, '/owner/<int:owner_id>/review/<int:review_id>/')

class ReviewDeleting(Resource):
    @jwt_required()
    def delete(self, review_id, role):
        selected_review = Review.query.filter_by(reviewer_type = role, id = review_id).first()

        # Nur die Verfasser:in (F42, 2026-10-27): Admins loeschten/aenderten hier fremde Bewertungen ohne Begruendung und
        # Protokoll -- die Moderation nutzt die Massnahme "Bewertung" im Admin-Bereich (mit Begruendung + Protokoll).
        identity = get_current_user_identity()
        if identity.get('role') != role:
            return make_response({"error": "Keine Berechtigung für diese Bewertung"}, 403)
        if selected_review:
            owns_review = (
                (role == 'user' and selected_review.user_id == identity.get('id')) or
                (role == 'owner' and selected_review.owner_id == identity.get('id'))
            )
            if not owns_review:
                return make_response({"error": "Keine Berechtigung für diese Bewertung"}, 403)

        if selected_review:
            db.session.delete(selected_review)
            db.session.commit()
            response = make_response({"message":"Gelöscht"}, 204)
            return response
        else:
            response = make_response({
            "error": "Bewertung nicht gefunden"
            }, 404)
            return response

api.add_resource(ReviewDeleting, '/review/<int:review_id>/<string:role>')

class ReviewEligibility(Resource):
    """Darf die eingeloggte Person diese Ausleihe bewerten? (2026-10-21, GESAMTPRUEFUNG F41) Gleiche Regel wie
    POST /review: beteiligt + Ausleihe abgeschlossen. Vorher: "mindestens 3 Nachrichten im Chat zur Anzeige" --
    seit es einen Chat pro Personen-Paar gibt, passte das oft nicht und echte Ausleihen blieben unbewertbar;
    gleichzeitig pruefte POST /review gar nichts. reviewer_role/reviewer_id werden nicht mehr gebraucht."""
    @jwt_required()
    def get(self):
        from core.identity import agreement_side
        agreement = RentalAgreement.query.get(request.args.get('agreement_id', type=int) or 0)
        if not agreement:
            return make_response({"eligible": False, "reason": "Ausleihe nicht gefunden"}, 404)
        side = agreement_side(get_current_user_identity(), agreement)
        if side is None:
            return make_response({"eligible": False, "reason": "Bewerten können nur die Beteiligten"}, 200)
        if agreement.agreement_status != 'completed':
            return make_response({"eligible": False, "reason": "Bewerten geht nach der Rückgabe"}, 200)
        if Review.query.filter_by(agreement_id=agreement.id, reviewer_type=side).first():
            return make_response({"eligible": False, "reason": "Du hast diese Ausleihe schon bewertet"}, 200)
        return make_response({"eligible": True, "reason": "Berechtigt", "side": side}, 200)

api.add_resource(ReviewEligibility, '/review/eligibility')
