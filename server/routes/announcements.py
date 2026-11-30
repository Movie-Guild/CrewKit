"""Ankuendigungen fuer alle (2026-10-20, CREWKIT_PROJEKTAUFBAU.md 27): Leiste oben auf jeder Seite.
  GET   /announcements                 laufende (oeffentlich, hoechstens 3)
  GET   /admin/announcements           alle (neueste zuerst)
  POST  /admin/announcements           {text 5-300, level info|warning, link, days 1-30}
  PATCH /admin/announcements/<id>      {action: 'end'}
"""
import re
from datetime import datetime, timedelta

from config import api, db
from core.identity import admin_required, get_current_user_identity
from core.restrictions import log_admin_action
from core.timefmt import utc_iso
from flask import make_response, request
from flask_restful import Resource
from models import Announcement

LINK_RE = re.compile(r'^(/(?![/\\])\S{0,300}|https://\S{1,300})$')  # kein /\ (Browser: wie //)


def _row(a, now=None):
    now = now or datetime.utcnow()
    state = 'beendet' if a.ended_at or a.ends_at <= now else 'geplant' if a.starts_at > now else 'läuft'
    return {'id': a.id, 'text': a.text, 'level': a.level, 'link': a.link, 'starts_at': utc_iso(a.starts_at),
            'ends_at': utc_iso(a.ends_at), 'ended_at': utc_iso(a.ended_at), 'state': state}


def active(now=None):
    now = now or datetime.utcnow()
    return Announcement.query.filter(Announcement.ended_at.is_(None), Announcement.starts_at <= now,
                                     Announcement.ends_at > now).order_by(Announcement.starts_at.desc()).limit(3).all()


class Announcements(Resource):
    def get(self):
        response = make_response([{'id': a.id, 'text': a.text, 'level': a.level, 'link': a.link} for a in active()], 200)
        response.headers['Cache-Control'] = 'no-store'
        return response


class AdminAnnouncements(Resource):
    @admin_required()
    def get(self):
        rows = Announcement.query.order_by(Announcement.created_at.desc()).limit(50).all()
        return make_response([_row(a) for a in rows], 200)

    @admin_required()
    def post(self):
        data = request.get_json(silent=True) or {}
        text = ' '.join(str(data.get('text') or '').split())
        if not 5 <= len(text) <= 300:
            return make_response({"error": "Text: 5 bis 300 Zeichen."}, 400)
        level = data.get('level') if data.get('level') in ('info', 'warning') else 'info'
        link = str(data.get('link') or '').strip() or None
        if link and not LINK_RE.match(link):
            return make_response({"error": "Link: eigene Seite (beginnt mit /) oder https-Adresse."}, 400)
        try:
            if isinstance(data.get('days'), bool):
                raise TypeError   # true zaehlte als 1 Tag
            days = int(data.get('days') or 3)
        except (TypeError, ValueError, OverflowError):
            days = 0
        if not 1 <= days <= 30:
            return make_response({"error": "Dauer: 1 bis 30 Tage."}, 400)
        if len(active()) >= 3:
            return make_response({"error": "Es laufen schon 3 Ankündigungen. Bitte erst eine beenden."}, 409)
        now = datetime.utcnow()
        a = Announcement(text=text, level=level, link=link, starts_at=now, ends_at=now + timedelta(days=days),
                         created_by=get_current_user_identity().get('id'))
        db.session.add(a)
        db.session.flush()
        log_admin_action(a.created_by, 'announcement_create', 'announcement', a.id, {'name': text[:120], 'days': days})
        db.session.commit()
        return make_response(_row(a), 201)


class AdminAnnouncementById(Resource):
    @admin_required()
    def patch(self, aid):
        a = Announcement.query.get(aid)
        if not a:
            return make_response({"error": "Nicht gefunden"}, 404)
        if (request.get_json(silent=True) or {}).get('action') != 'end':
            return make_response({"error": "action: end"}, 400)
        if not a.ended_at:
            a.ended_at = datetime.utcnow()
            log_admin_action(get_current_user_identity().get('id'), 'announcement_end', 'announcement', a.id, {'name': a.text[:120]})
            db.session.commit()
        return make_response(_row(a), 200)


api.add_resource(Announcements, '/announcements')
api.add_resource(AdminAnnouncements, '/admin/announcements')
api.add_resource(AdminAnnouncementById, '/admin/announcements/<int:aid>')
