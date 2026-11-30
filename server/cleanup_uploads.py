"""Verwaiste Bilder anzeigen oder aufraeumen (2026-10-17, core/upload_cleanup.py, CREWKIT_PROJEKTAUFBAU.md 20.2).

Laeuft sonst automatisch jede Nacht um 3 Uhr. Von Hand auf dem Server:
  docker compose -f /opt/crewkit/docker-compose.yml exec web python cleanup_uploads.py
      -> zeigt nur an, aendert nichts
  docker compose -f /opt/crewkit/docker-compose.yml exec web python cleanup_uploads.py --apply
      -> verschiebt verwaiste Bilder (aelter als 7 Tage) in uploads/.papierkorb, loescht dort nach 30 Tagen
  ... --apply --force
      -> auch wenn mehr als die Haelfte aller Bilder verwaist ist (sonst Abbruch zur Sicherheit)
"""
import sys

import core.upload_cleanup as cu
from config import app

with app.app_context():
    if '--force' in sys.argv:
        cu.MAX_SHARE = 1.0
    print(cu.cleanup_uploads(apply='--apply' in sys.argv))
