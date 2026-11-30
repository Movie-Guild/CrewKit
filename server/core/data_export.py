"""Meine Daten herunterladen (Audit I11, 30.10.2026; DSGVO Art. 15 Auskunft + Art. 20 Uebertragbarkeit).

`build_export(kind, account_id)` liefert ein Woerterbuch mit ALLEM, was CrewKit ueber die anfragende Person gespeichert hat -- beide Konten
einer Person (Nutzer + Anbieter, `person_keys`). Gebaut mit festen Feld-Listen (nie `to_dict()` auf fremde Objekte), damit nichts
Fremdes mitkommt, auch wenn neue Felder entstehen:
  - Passwort-Hashes, Zwei-Faktor-Geheimnisse, interne Schluessel (email_hash), Admin-Notizen, Stripe-Kennungen: nie.
  - Andere Personen: nur "Vorname N." (z. B. Gegenueber einer Ausleihe, Absender einer Nachricht); nie deren Adresse, Telefon, E-Mail.
  - Von der Moderation entfernte Nachrichten: ohne Text. Bewertungen UEBER die Person: nur nach der Doppelblind-Freigabe (core/ratings).
Schluessel sind deutsch und heissen NIE `firstName` -- sonst wuerde die Personen-Schutzschicht (core/privacy) die eigenen Angaben
als "fremde Person" schwaerzen. Test: tools/export_check.py (Kanarienvoegel-Prinzip wie leak_probe.py).
"""
from datetime import date, datetime

from core.collaborators import person_keys

FORMAT_VERSION = 1

ACCOUNT_FIELDS = {   # Spalte -> Schluessel im Export (Nutzer- und Anbieter-Konto)
    'id': 'nummer', 'firstName': 'vorname', 'lastName': 'nachname', 'date_of_birth': 'geburtsdatum', 'email': 'email', 'phone': 'telefon',
    'address': 'strasse', 'address_line_2': 'adresszusatz', 'postal_code': 'plz', 'city': 'ort', 'state': 'bundesland', 'country': 'land',
    'profession': 'beruf', 'bio': 'ueber_mich', 'profileImage': 'profilbild', 'website': 'webseite', 'instagram': 'instagram',
    'has_car': 'hat_auto', 'has_drivers_license': 'hat_fuehrerschein', 'mobility_visibility': 'sichtbarkeit_mobilitaet',
    'location_public': 'standort_oeffentlich', 'address_visibility': 'sichtbarkeit_adresse', 'phone_visibility': 'sichtbarkeit_telefon',
    'email_visibility': 'sichtbarkeit_email', 'on_vacation': 'urlaub', 'is_profile_active': 'profil_aktiv', 'active_radius': 'umkreis_km',
    'available_abroad': 'auch_im_ausland', 'available_days': 'verfuegbare_tage', 'available_from': 'verfuegbar_ab',
    'available_note': 'verfuegbar_hinweis', 'notify_new_request_email': 'mail_bei_neuer_anfrage', 'awards_opt_out': 'ranglisten_aus',
    'guest_preview_opt_in': 'in_gaeste_vorschau', 'guest_preview_at': 'in_gaeste_vorschau_seit',
    'usage_purposes': 'nutzungszwecke', 'has_liability_insurance': 'haftpflicht', 'is_over_18_confirmed': 'ueber_18_bestaetigt',
    'accepted_terms_at': 'nutzungsbedingungen_akzeptiert_am', 'accepted_disclaimer_at': 'haftungsausschluss_akzeptiert_am',
    'parental_consent_at': 'zustimmung_eltern_am', 'email_verified_at': 'email_bestaetigt_am', 'created_at': 'registriert_am',
    'last_login_at': 'letzte_anmeldung', 'profile_view_count': 'profilaufrufe', 'deletion_requested_at': 'loeschung_beantragt_am',
    'deletion_warned_at': 'loeschwarnung_gesendet_am',
    'is_account_locked': 'konto_gesperrt', 'account_locked_until': 'konto_gesperrt_bis', 'account_locked_reason': 'konto_sperrgrund',
    'is_activity_restricted': 'aktivitaet_eingeschraenkt', 'activity_restricted_until': 'einschraenkung_bis',
    'activity_restricted_reason': 'einschraenkung_grund',
}
EQUIPMENT_FIELDS = ('id', 'name', 'type', 'sub_type', 'listing_type', 'availability_type', 'make', 'model', 'description', 'country', 'state',
                    'city', 'address', 'address_line_2', 'postal_code', 'availability', 'delivery', 'intent', 'listed_at', 'renewed_at',
                    'is_active', 'deactivated_at', 'instant_booking', 'who_may_request', 'serial_number', 'kit_contents', 'condition_grade', 'estimated_value', 'purchase_price',
                    'purchase_year', 'view_count', 'moderation_hidden_at', 'moderation_reason')
AGREEMENT_FIELDS = ('id', 'rental_start_date', 'rental_end_date', 'delivery', 'agreement_status', 'user_decision', 'owner_decision',
                    'total_amount_cents', 'currency', 'deposit_amount_cents', 'deposit_status', 'agreed_value_cents', 'agreed_deposit_cents', 'handover_verified', 'overdue_reported_at', 'payment_status', 'cancelled_at', 'cancelled_by',
                    'cancel_reason', 'handed_over_at', 'completed_at', 'expired_at', 'created_at', 'updated_at')


def _value(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    return v


def _row(obj, fields, names=None):
    return {(names or {}).get(f, f): _value(getattr(obj, f, None)) for f in fields}


def _short_name(kind, ident):
    """"Vorname N." einer anderen Person -- mehr geben wir ueber Dritte nie heraus."""
    from models import EquipmentOwner, User
    row = (User if kind in ('user', 'admin') else EquipmentOwner).query.get(ident) if ident else None
    if row is None or row.anonymized_at:
        return 'gelöschtes Konto'
    from core.names import short_name
    return short_name(row.firstName, row.lastName)


def build_export(kind, account_id):
    from models import (Equipment, EquipmentOwner, Message, Project, ProjectComment, ProjectMember, RentalAgreement, Report, Review,
                        SavedSearch, FeedbackSubmission, Thread, ThreadParticipant, User, UserFavorite, UserSkill)
    from core.ratings import get_visible_reviews
    keys = person_keys(kind, account_id)
    user_ids = sorted(i for t, i in keys if t == 'user')
    owner_ids = sorted(i for t, i in keys if t == 'owner')
    out = {'format': FORMAT_VERSION, 'erstellt_am': datetime.utcnow().isoformat() + 'Z',
           'hinweis': ('Alle Daten, die CrewKit zu deinem Konto gespeichert hat (DSGVO Art. 15 und 20). Angaben zu anderen Personen sind auf '
                       '"Vorname N." gekürzt; Passwörter, Sicherheitsschlüssel und interne Moderations-Notizen sind nicht enthalten. '
                       'Server-Sicherungen (14 Tage) und Zugriffs-Protokolle mit IP-Adresse (14 Tage) liegen nur beim Betreiber.')}
    out['konto'] = [_row(a, [f for f in ACCOUNT_FIELDS if hasattr(a, f)], ACCOUNT_FIELDS)
                    for a in [User.query.get(i) for i in user_ids] if a]
    out['anbieter_konto'] = [_row(a, [f for f in ACCOUNT_FIELDS if hasattr(a, f)], ACCOUNT_FIELDS)
                             for a in [EquipmentOwner.query.get(i) for i in owner_ids] if a]

    items = Equipment.query.filter(Equipment.owner_id.in_(owner_ids)).order_by(Equipment.id).all() if owner_ids else []
    out['anzeigen'] = [dict(_row(e, EQUIPMENT_FIELDS), preise=[_row(p, ('hourly_rate', 'daily_rate', 'weekly_rate', 'promo_rate')) for p in e.equipment_price])
                       for e in items]

    agreements = []
    renter = RentalAgreement.query.filter(RentalAgreement.user_id.in_(user_ids)).all() if user_ids else []
    lender = RentalAgreement.query.filter(RentalAgreement.owner_id.in_(owner_ids)).all() if owner_ids else []
    for rows, my_role in ((renter, 'ausleihende Person'), (lender, 'verleihende Person')):
        for a in rows:
            item = a.cart_item.equipment if a.cart_item else None
            entry = dict(_row(a, AGREEMENT_FIELDS), meine_rolle=my_role, anzeige=item.name if item else None,
                         gegenueber=_short_name('owner', a.owner_id) if my_role == 'ausleihende Person' else _short_name('user', a.user_id))
            if my_role == 'ausleihende Person':
                entry['meine_lieferadresse'] = a.delivery_address   # eigene Angabe; die des Gegenuebers geben wir nie heraus
            agreements.append(entry)
    out['ausleihen'] = sorted(agreements, key=lambda e: e['id'])

    threads = []
    for kind_, ident in sorted(keys):
        for tp in ThreadParticipant.query.filter_by(participant_type=kind_, participant_id=ident).all():
            thread = Thread.query.get(tp.thread_id)
            if not thread or any(t['nummer'] == thread.id for t in threads):
                continue
            others = sorted({_short_name(p.participant_type, p.participant_id) for p in ThreadParticipant.query.filter_by(thread_id=thread.id).all()
                             if (p.participant_type, p.participant_id) not in keys})
            messages = []
            for m in Message.query.filter_by(thread_id=thread.id).order_by(Message.id).all():
                mine = (m.user_type, m.sender_id) in keys
                removed = m.removed_by_moderation_at is not None
                messages.append({'von': 'ich' if mine else _short_name(m.user_type, m.sender_id), 'am': _value(m.created_at),
                                 'text': None if removed else m.content, 'von_der_moderation_entfernt': removed})
            threads.append({'nummer': thread.id, 'betreff': thread.subject, 'mit': others, 'nachrichten': messages})
    out['gespraeche'] = threads

    written, received = [], []
    for r in Review.query.order_by(Review.id).all() if (user_ids or owner_ids) else []:
        by_me = (r.reviewer_type == 'user' and r.user_id in user_ids) or (r.reviewer_type == 'owner' and r.owner_id in owner_ids)
        about_me = (r.reviewer_type == 'owner' and r.user_id in user_ids) or (r.reviewer_type == 'user' and r.owner_id in owner_ids)
        if by_me:
            written.append({'sterne': r.review_stars, 'kommentar': r.review_comment, 'am': _value(r.created_at)})
        elif about_me:
            received.append(r)
    visible_ids = {r.id for r in get_visible_reviews(received)}
    out['bewertungen'] = {'geschrieben': written,
                          'ueber_mich_freigegeben': [{'sterne': r.review_stars, 'kommentar': r.review_comment, 'am': _value(r.created_at)}
                                                     for r in received if r.id in visible_ids],
                          'ueber_mich_noch_nicht_freigegeben': len(received) - len(visible_ids)}

    members = ProjectMember.query.filter(ProjectMember.user_id.in_(user_ids) | ProjectMember.owner_id.in_(owner_ids)).all() \
        if (user_ids and owner_ids) else (ProjectMember.query.filter(ProjectMember.user_id.in_(user_ids)).all() if user_ids else
                                          ProjectMember.query.filter(ProjectMember.owner_id.in_(owner_ids)).all())
    created = [p for p in Project.query.all() if (p.user_id in user_ids and p.user_id) or (p.owner_id in owner_ids and p.owner_id)]
    projects = {p.id: {'nummer': p.id, 'titel': p.title, 'status': p.status, 'selbst_angelegt': True, 'beschreibung': p.description,
                       'angelegt_am': _value(p.created_at)} for p in created}
    for m in members:
        if m.project_id not in projects and m.project is not None:
            projects[m.project_id] = {'nummer': m.project_id, 'titel': m.project.title, 'status': m.project.status, 'selbst_angelegt': False}
        if m.project_id in projects:
            projects[m.project_id].update({'meine_rolle': m.role_display, 'meine_rechte': m.permission_level, 'mitgliedschaft': m.status})
    out['projekte'] = sorted(projects.values(), key=lambda p: p['nummer'])
    comments = ProjectComment.query.filter((ProjectComment.user_id.in_(user_ids)) | (ProjectComment.owner_id.in_(owner_ids))).all()
    out['projekt_kommentare'] = [{'projekt': c.project_id, 'text': None if c.removed_by_moderation_at else c.content, 'am': _value(c.created_at)}
                                 for c in comments if (c.user_id in user_ids and c.user_id) or (c.owner_id in owner_ids and c.owner_id)]

    favorites = UserFavorite.query.filter((UserFavorite.user_id.in_(user_ids)) | (UserFavorite.owner_id.in_(owner_ids))).all()
    out['merkliste'] = [{'anzeige': f.equipment.name if f.equipment else None, 'anzeige_nummer': f.equipment_id} for f in favorites
                        if (f.user_id in user_ids and f.user_id) or (f.owner_id in owner_ids and f.owner_id)]
    skills = UserSkill.query.filter((UserSkill.user_id.in_(user_ids)) | (UserSkill.owner_id.in_(owner_ids))).all()
    out['faehigkeiten'] = [{'name': s.skill.name if s.skill else None, 'erfahrung': s.experience_level, 'jahre': s.years_experience,
                            'hauptfaehigkeit': s.primary_skill} for s in skills
                           if (s.user_id in user_ids and s.user_id) or (s.owner_id in owner_ids and s.owner_id)]
    searches = [s for s in SavedSearch.query.all() if (s.person_type, s.person_id) in keys]
    out['gespeicherte_suchen'] = [{'name': s.name, 'art': s.kind, 'filter': s.filters, 'mit_benachrichtigung': s.notify, 'angelegt_am': _value(s.created_at)}
                                  for s in searches]
    reports = [r for r in Report.query.order_by(Report.id).all() if (r.reporter_type, r.reporter_id) in keys]
    out['meine_meldungen'] = [{'art': r.report_type, 'kategorie': r.category, 'text': r.description, 'status': r.status, 'am': _value(r.created_at)}
                              for r in reports]
    feedback = [f for f in FeedbackSubmission.query.order_by(FeedbackSubmission.id).all()
                if (f.user_id and f.user_id in user_ids) or (f.owner_id and f.owner_id in owner_ids)]
    out['rueckmeldungen_an_uns'] = [{'kategorie': f.category, 'betreff': f.subject, 'text': f.message, 'seite': f.page_url, 'am': _value(f.created_at)}
                                    for f in feedback]
    from models import CalendarFeedToken
    feeds = CalendarFeedToken.query.filter(CalendarFeedToken.user_id.in_(user_ids)).all() if user_ids else []
    out['kalender_abo'] = [{'eingerichtet_am': _value(f.created_at), 'zuletzt_abgerufen': _value(f.last_used_at)} for f in feeds]   # der Schlüssel selbst nie (nur sein Hash ist gespeichert)
    from models import PushSubscription
    out['hinweise_aufs_geraet'] = [{'geraet': p.device_label, 'eingeschaltet_am': _value(p.created_at), 'zuletzt_gemeldet': _value(p.last_seen_at)}
                                   for p in PushSubscription.query.order_by(PushSubscription.id).all() if (p.account_type, p.account_id) in keys]   # Endpunkt/Schlüssel nie
    return out
