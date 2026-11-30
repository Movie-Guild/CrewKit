#!/usr/bin/env python3
"""Aufbewahrung alter Ausleihen (core/retention.py, 2026-10-28): Inhalte nach 6 Monaten, Kern-Datensatz spaeter,
offene Faelle nie, Ausleihen mit Zahlung 8 Jahre.

NUR LOKAL. Legt eigene Test-Ausleihen an (Nutzerin 2, Anbieter-Konto 4). Sichert die Datenbank vorher und stellt sie
danach wieder her (auch nach einem Absturz).
Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/retention_check.py
"""
import atexit
import os
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta

sys.path.insert(0, '.')
if os.environ.get('FLASK_ENV') == 'production' or not os.path.exists('instance/app.db'):
    sys.exit('Nur lokal im Ordner EquipMe/server/ ausfuehren.')
_backup = os.path.join(tempfile.mkdtemp(), 'app_backup.db')
with sqlite3.connect('instance/app.db') as _src, sqlite3.connect(_backup) as _bak:
    _src.backup(_bak)


def _restore():
    with sqlite3.connect(_backup) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)
    print('Lokale Datenbank wieder auf den Stand vor dem Test zurueckgesetzt.')


atexit.register(_restore)

from app import app  # noqa: E402
from config import db  # noqa: E402
from models import (AgreementComment, Cart, CartItem, ConditionReport, ConditionReportPhoto, DamageClaim,  # noqa: E402
                    Equipment, RentalAgreement, Review)

results = []


def check(label, cond, detail=''):
    cond = bool(cond)
    results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {detail}'))


NOW = datetime.utcnow()


def make(days_ago, status='completed', **extra):
    """Eine Ausleihe in eigener Anfrage-Sammlung, Ende vor days_ago Tagen, mit Kommentar, Adresse, Bericht + Foto."""
    eq = Equipment.query.filter_by(owner_id=4).first() or Equipment.query.first()
    cart = Cart(user_id=2, cart_status='submitted', cart_name='Aufbewahrung-Test')
    item = CartItem(cart=cart, equipment_id=eq.id, quantity=1)
    end = NOW - timedelta(days=days_ago)
    a = RentalAgreement(user_id=2, owner_id=4, cart_item=item, agreement_status=status,
                        rental_start_date=(end - timedelta(days=3)).strftime('%Y-%m-%d'), rental_end_date=end.strftime('%Y-%m-%d'),
                        delivery=True, delivery_address='Teststr. 1, 50667 Köln', cancel_reason='Test-Grund',
                        completed_at=end if status == 'completed' else None, **extra)
    db.session.add_all([cart, item, a])
    db.session.flush()
    db.session.add(AgreementComment(agreement_id=a.id, comment='Treffen am Hbf', origin='user'))
    rep = ConditionReport(agreement_id=a.id, phase='return', created_by='owner', notes='Kratzer links', status='confirmed')
    db.session.add(rep)
    db.session.flush()
    db.session.add(ConditionReportPhoto(report_id=rep.id, image_url='/uploads/condition/test_retention.jpg'))
    db.session.add(Review(agreement_id=a.id, review_stars=3, reviewer_type='user', user_id=2, owner_id=4))
    return a


with app.app_context():
    fresh = make(100)
    content = make(200)
    open_case = make(200)
    db.session.add(DamageClaim(agreement_id=open_case.id, reported_by='owner', description='Riss', status='under_review'))
    core = make(800)
    paid = make(800, payment_status='succeeded', payment_provider='stripe')
    old_request = make(200, status='in-progress')
    running = make(400, status='active')
    db.session.commit()
    ids = {k: v.id for k, v in dict(fresh=fresh, content=content, open_case=open_case, core=core, paid=paid,
                                     old_request=old_request, running=running).items()}
    core_cart = core.cart_item.cart_id

    from core.retention import purge_old_agreements
    stats = purge_old_agreements(now=NOW)
    stats2 = purge_old_agreements(now=NOW)
    db.session.expire_all()

    def state(key):
        a = RentalAgreement.query.get(ids[key])
        if not a:
            return None
        return {'comments': AgreementComment.query.filter_by(agreement_id=a.id).count(),
                'reports': ConditionReport.query.filter_by(agreement_id=a.id).count(),
                'address': a.delivery_address, 'reason': a.cancel_reason, 'purged': a.content_purged_at}

    print('\n== Inhalte nach 6 Monaten ==')
    s = state('content')
    check('Ausleihe vor 200 Tagen: Kommentare + Zustandsberichte weg', s and s['comments'] == 0 and s['reports'] == 0, s)
    check('… Lieferadresse + Absage-Grund weg, Zeitpunkt gemerkt', s and s['address'] is None and s['reason'] is None and s['purged'], s)
    check('… Kern-Datensatz bleibt (Status, Daten)', RentalAgreement.query.get(ids['content']).agreement_status == 'completed')
    left = ConditionReportPhoto.query.filter_by(image_url='/uploads/condition/test_retention.jpg').count()
    check('… Foto-Zeilen weg (nur noch 3: frisch, offener Fall, laufend; Datei raeumt upload_cleanup weg)', left == 3, left)
    s = state('old_request')
    check('Nie beantwortete Anfrage (Ende vor 200 Tagen): Inhalte weg', s and s['comments'] == 0 and s['address'] is None, s)
    s = state('fresh')
    check('Ausleihe vor 100 Tagen: unverändert', s and s['comments'] == 1 and s['address'] and not s['purged'], s)
    s = state('running')
    check('Laufende Ausleihe (aktiv): unverändert, egal wie alt', s and s['comments'] == 1 and s['address'], s)

    print('\n== Offene Fälle ==')
    s = state('open_case')
    check('Offener Schadensfall: nichts gelöscht', s and s['comments'] == 1 and s['address'] and not s['purged'], s)
    check('… Text des Schadensfalls bleibt', DamageClaim.query.filter_by(agreement_id=ids['open_case']).first().description == 'Riss')

    print('\n== Kern-Datensatz ==')
    check('Ausleihe vor 800 Tagen ohne Zahlung: ganz gelöscht', state('core') is None, state('core'))
    check('… ihre Bewertung bleibt (ohne Verknüpfung)', Review.query.filter_by(agreement_id=None, user_id=2, review_stars=3).count() >= 1)
    check('… leere Anfrage-Sammlung mit gelöscht', Cart.query.get(core_cart) is None)
    s = state('paid')
    check('Mit Zahlung (8 Jahre Steuer): Kern bleibt, Inhalte weg', s and s['comments'] == 0 and s['address'] is None, s)

    print('\n== Zweiter Lauf ==')
    check('Mehrfach harmlos: zweiter Lauf ändert nichts', stats2['content'] == 0 and stats2['core'] == 0, (stats, stats2))

print(f"\n{sum(results)}/{len(results)} OK")
sys.exit(0 if all(results) else 1)
