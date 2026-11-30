"""
Seed script: Create reviews between users and owners
Creates additional completed agreements if needed, then reviews for everyone.
Ensures every user and every owner has at least 3 reviews.
Run with: python seed_reviews.py
"""

from models import db, Review, RentalAgreement, User, EquipmentOwner, Equipment, CartItem, Cart
from app import app
from datetime import datetime, timedelta
import random

POSITIVE_REVIEWS = [
    "Super Equipment, alles wie beschrieben. Gerne wieder!",
    "Reibungslose Abwicklung, sehr professionell. Top Kommunikation!",
    "Klasse Zusammenarbeit! Equipment war in einwandfreiem Zustand.",
    "Sehr zuverlässig und freundlich. Equipment wurde pünktlich übergeben.",
    "Tolles Equipment, hat unsere Produktion sehr bereichert. Danke!",
    "Alles perfekt gelaufen. Kann ich nur weiterempfehlen!",
    "Schnelle Antwort, unkomplizierte Übergabe. Gerne wieder!",
    "Top Zustand, alles dabei was versprochen war. Sehr empfehlenswert.",
    "Hat super funktioniert für unseren Dreh. Vielen Dank!",
    "Professionelle Abwicklung von Anfang bis Ende. Bestnote!",
    "Equipment war sauber, gepflegt und voll funktionsfähig.",
    "Netter Kontakt, flexible Abholung. Equipment wie neu!",
    "Hat uns am Set wirklich weitergeholfen. Danke für die unkomplizierte Ausleihe!",
    "Alles tip-top! Sehr netter Kontakt und faire Konditionen.",
    "Perfekt für unser Kurzfilm-Projekt. Gerne beim nächsten Mal wieder!",
    "Hammer! Genau das was wir gebraucht haben. Absolut zu empfehlen.",
    "Super netter Verleih, Equipment war top gepflegt. 10/10!",
    "Beste Erfahrung bisher auf der Plattform. Immer wieder gern!",
    "Unkompliziert, schnell und zuverlässig. So muss das sein!",
    "Sehr hilfsbereit bei der Einweisung ins Equipment. Danke!",
]

NEUTRAL_REVIEWS = [
    "Equipment war okay, ein paar kleine Gebrauchsspuren aber funktioniert.",
    "Ganz ordentlich. Kommunikation hätte etwas schneller sein können.",
    "Hat seinen Zweck erfüllt. Übergabe war etwas umständlich.",
    "Solides Equipment, nichts Besonderes aber zuverlässig.",
    "Alles in Ordnung, Rückgabe hätte reibungsloser laufen können.",
    "Passt soweit. Würde mir bei der Beschreibung etwas mehr Details wünschen.",
]

CRITICAL_REVIEWS = [
    "Equipment hatte einen kleinen Defekt, der nicht beschrieben war. Sonst okay.",
    "Übergabe war sehr unpünktlich, aber Equipment selbst war in Ordnung.",
]

OWNER_REVIEWS_POSITIVE = [
    "Sehr sorgsamer Umgang mit dem Equipment. Gerne wieder!",
    "Alles pünktlich zurückgegeben, einwandfreier Zustand. Top!",
    "Professionell und zuverlässig. Jederzeit wieder!",
    "Netter Kontakt, Equipment wurde bestens gepflegt zurückgegeben.",
    "Sehr angenehme Zusammenarbeit. Absolut vertrauenswürdig!",
    "Equipment kam in perfektem Zustand zurück. Empfehlenswert!",
    "Kommunikation top, Rückgabe pünktlich. Gerne nochmal!",
    "Verantwortungsvoller Umgang, sehr freundlich. Klare Empfehlung!",
    "Super Zusammenarbeit! Hat sich sehr um das Equipment gekümmert.",
    "Absolut problemlos. Einer der besten Mieter bisher!",
    "Pünktlich, ordentlich, nett. Was will man mehr?",
    "Equipment wurde sogar sauberer zurückgegeben als übergeben. Top!",
]

OWNER_REVIEWS_NEUTRAL = [
    "Equipment kam etwas später zurück als vereinbart, aber okay.",
    "Kommunikation war etwas schleppend, Equipment war aber in Ordnung.",
]


def ensure_enough_agreements():
    """Create additional completed agreements to ensure variety."""
    users = User.query.all()
    owners = EquipmentOwner.query.all()
    all_equipment = Equipment.query.all()

    if not users or not owners or not all_equipment:
        print("Nicht genug Daten. Führe erst die anderen Seeds aus.")
        return

    # Group equipment by owner
    equipment_by_owner = {}
    for eq in all_equipment:
        equipment_by_owner.setdefault(eq.owner_id, []).append(eq)

    agreements_created = 0

    # For each user, ensure they have agreements with at least 4 different owners
    for user in users:
        existing = RentalAgreement.query.filter_by(user_id=user.id).filter(
            RentalAgreement.agreement_status.in_(['completed', 'both-accepted'])
        ).all()
        existing_owner_ids = {a.owner_id for a in existing}

        target = random.randint(3, 5)
        needed = max(0, target - len(existing_owner_ids))

        available_owners = [o for o in owners if o.id not in existing_owner_ids]
        random.shuffle(available_owners)

        for owner in available_owners[:needed]:
            owner_equipment = equipment_by_owner.get(owner.id, [])
            if not owner_equipment:
                continue

            equipment = random.choice(owner_equipment)

            days_ago = random.randint(14, 180)
            start_date = datetime.now().date() - timedelta(days=days_ago)
            duration = random.choice([1, 2, 3, 5, 7])
            end_date = start_date + timedelta(days=duration)

            user_cart = Cart.query.filter_by(user_id=user.id).first()
            if not user_cart:
                user_cart = Cart(
                    user_id=user.id,
                    cart_status='active',
                    cart_name=f"Anfrage {user.firstName}"
                )
                db.session.add(user_cart)
                db.session.flush()

            cart_item = CartItem(
                cart_id=user_cart.id,
                equipment_id=equipment.id,
                quantity=1,
                rental_rate='daily',
                rental_length=duration
            )
            db.session.add(cart_item)
            db.session.flush()

            agreement = RentalAgreement(
                user_id=user.id,
                owner_id=owner.id,
                cart_item_id=cart_item.id,
                agreement_status='completed',
                rental_start_date=start_date.strftime('%Y-%m-%d'),
                rental_end_date=end_date.strftime('%Y-%m-%d'),
                user_decision='accepted',
                owner_decision='accepted',
                created_at=datetime.now() - timedelta(days=days_ago),
                updated_at=datetime.now() - timedelta(days=days_ago - duration)
            )
            db.session.add(agreement)
            agreements_created += 1

    db.session.commit()
    print(f"  {agreements_created} zusätzliche Agreements erstellt")


def seed_reviews():
    """Create reviews for all completed/accepted agreements."""

    # First ensure we have enough agreements
    print("Prüfe Agreements...")
    ensure_enough_agreements()

    # Clear existing reviews for a fresh start
    existing_count = Review.query.count()
    if existing_count > 0:
        print(f"  Lösche {existing_count} bestehende Reviews...")
        Review.query.delete()
        db.session.commit()

    # Get all reviewable agreements
    agreements = RentalAgreement.query.filter(
        RentalAgreement.agreement_status.in_(['completed', 'both-accepted', 'active'])
    ).all()

    if not agreements:
        print("Keine Agreements gefunden!")
        return

    print(f"  {len(agreements)} Agreements gefunden")

    reviews_created = 0

    for agreement in agreements:
        # User reviews the Owner (85% chance)
        if random.random() < 0.85:
            stars = random.choices([2, 3, 4, 4, 5, 5, 5], weights=[2, 5, 15, 20, 25, 20, 13])[0]
            if stars >= 4:
                comment = random.choice(POSITIVE_REVIEWS)
            elif stars == 3:
                comment = random.choice(NEUTRAL_REVIEWS)
            else:
                comment = random.choice(CRITICAL_REVIEWS)

            review = Review(
                review_stars=stars,
                review_comment=comment,
                reviewer_type='user',
                agreement_id=agreement.id,
                user_id=agreement.user_id,
                owner_id=agreement.owner_id,
                created_at=datetime.utcnow() - timedelta(days=random.randint(1, 90)),
            )
            db.session.add(review)
            reviews_created += 1

        # Owner reviews the User (75% chance)
        if random.random() < 0.75:
            stars = random.choices([3, 4, 4, 5, 5, 5], weights=[5, 15, 20, 25, 20, 15])[0]
            if stars >= 4:
                comment = random.choice(OWNER_REVIEWS_POSITIVE)
            else:
                comment = random.choice(OWNER_REVIEWS_NEUTRAL)

            review = Review(
                review_stars=stars,
                review_comment=comment,
                reviewer_type='owner',
                agreement_id=agreement.id,
                user_id=agreement.user_id,
                owner_id=agreement.owner_id,
                created_at=datetime.utcnow() - timedelta(days=random.randint(1, 90)),
            )
            db.session.add(review)
            reviews_created += 1

    db.session.commit()

    total_reviews = Review.query.count()
    print(f"\n✅ {reviews_created} Reviews erstellt (Gesamt: {total_reviews})")

    # Show distribution
    print("\nBewertungs-Verteilung:")
    for stars in range(1, 6):
        count = Review.query.filter_by(review_stars=stars).count()
        bar = '█' * count
        print(f"  {'⭐' * stars}: {count} {bar}")

    print(f"\nReviewer-Typen:")
    user_reviews = Review.query.filter_by(reviewer_type='user').count()
    owner_reviews = Review.query.filter_by(reviewer_type='owner').count()
    print(f"  User → Owner: {user_reviews}")
    print(f"  Owner → User: {owner_reviews}")

    # Show per-person breakdown
    print("\nReviews pro Owner (erhalten von Usern):")
    for owner in EquipmentOwner.query.all():
        count = Review.query.filter_by(owner_id=owner.id, reviewer_type='user').count()
        avg = db.session.query(db.func.avg(Review.review_stars)).filter_by(
            owner_id=owner.id, reviewer_type='user'
        ).scalar()
        avg_str = f"{avg:.1f}" if avg else "–"
        print(f"  {owner.firstName} {owner.lastName}: {count} Reviews (Ø {avg_str})")

    print("\nReviews pro User (erhalten von Ownern):")
    for user in User.query.all():
        count = Review.query.filter_by(user_id=user.id, reviewer_type='owner').count()
        avg = db.session.query(db.func.avg(Review.review_stars)).filter_by(
            user_id=user.id, reviewer_type='owner'
        ).scalar()
        avg_str = f"{avg:.1f}" if avg else "–"
        print(f"  {user.firstName} {user.lastName}: {count} Reviews (Ø {avg_str})")


if __name__ == '__main__':
    with app.app_context():
        seed_reviews()
