"""
Seed script: Create cross-user rental agreements (Buchungen)
Simulates active platform usage with bookings between different users
Run with: python seed_cross_bookings.py
"""

from models import db, Equipment, EquipmentOwner, RentalAgreement, CartItem, Cart, User
from app import app
from datetime import datetime, timedelta
import random

def create_cross_bookings():
    """Create rental agreements between different users for Equipment."""

    # Get all equipment owners and users
    owners = EquipmentOwner.query.all()
    users = User.query.all()
    all_equipment = Equipment.query.all()

    if not owners or not users or not all_equipment:
        print("Keine Owner, User oder Equipment gefunden. Führe erst seed_complete_profiles.py aus.")
        return

    print(f"Gefunden: {len(owners)} Owners, {len(users)} Users, {len(all_equipment)} Equipment-Items")

    # Create some realistic booking scenarios
    bookings_created = 0

    # Scenario 1: Users rent from different owners (10-15 bookings)
    for _ in range(random.randint(10, 15)):
        user = random.choice(users)
        equipment = random.choice(all_equipment)

        # Don't book from yourself (if user is also an owner)
        if hasattr(user, 'equipment') and equipment.owner_id == user.id:
            continue

        # Create booking dates (random in past 3 months or future 2 months)
        days_offset = random.randint(-90, 60)
        start_date = datetime.now().date() + timedelta(days=days_offset)
        duration = random.choice([1, 2, 3, 5, 7, 14])  # days
        end_date = start_date + timedelta(days=duration)

        # Random status
        if days_offset < -7:
            status = 'completed'
        elif days_offset < 0:
            status = random.choice(['active', 'completed'])
        else:
            status = random.choice(['pending', 'active'])

        # Create cart for this user if not exists
        user_cart = Cart.query.filter_by(user_id=user.id).first()
        if not user_cart:
            user_cart = Cart(
                user_id=user.id,
                cart_status='active',
                cart_name=f"Anfrage {user.firstName}"
            )
            db.session.add(user_cart)
            db.session.flush()

        # Create cart item
        cart_item = CartItem(
            cart_id=user_cart.id,
            equipment_id=equipment.id,
            quantity=1,
            rental_rate='daily',
            rental_length=duration
        )
        db.session.add(cart_item)
        db.session.flush()

        # Create rental agreement
        agreement = RentalAgreement(
            user_id=user.id,
            owner_id=equipment.owner_id,
            cart_item_id=cart_item.id,
            agreement_status=status,
            rental_start_date=start_date.strftime('%Y-%m-%d'),
            rental_end_date=end_date.strftime('%Y-%m-%d'),
            user_decision='accept' if status != 'pending' else 'pending',
            owner_decision='accept' if status != 'pending' else 'pending'
        )
        db.session.add(agreement)
        bookings_created += 1

    db.session.commit()

    print(f"\n✅ {bookings_created} Buchungen erstellt")
    print("\nStatus-Verteilung:")
    pending = RentalAgreement.query.filter_by(agreement_status='pending').count()
    active = RentalAgreement.query.filter_by(agreement_status='active').count()
    completed = RentalAgreement.query.filter_by(agreement_status='completed').count()
    print(f"  - Pending: {pending}")
    print(f"  - Active: {active}")
    print(f"  - Completed: {completed}")

    # Show some example bookings
    print("\nBeispiel-Buchungen:")
    sample_agreements = RentalAgreement.query.limit(5).all()
    for agreement in sample_agreements:
        user = User.query.get(agreement.user_id)
        cart_item = CartItem.query.get(agreement.cart_item_id)
        equipment = Equipment.query.get(cart_item.equipment_id) if cart_item else None
        print(f"  - {user.firstName} {user.lastName} → {equipment.name if equipment else 'N/A'} "
              f"({agreement.rental_start_date} bis {agreement.rental_end_date}, Status: {agreement.agreement_status})")


if __name__ == '__main__':
    with app.app_context():
        create_cross_bookings()
