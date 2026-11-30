"""Queue queries with bound parameters."""

from sqlalchemy import text

from models import db


WAITING_LIST = text("""
    SELECT t.id, t.nickname, t.service_id, s.name AS service,
           t.status, t.created_at, t.held_until, p.id AS station_id
    FROM tickets t
    JOIN services s ON s.id = t.service_id
    LEFT JOIN stations p ON p.id = t.station_id
    WHERE t.status IN ('waiting', 'called', 'on-hold')
      AND (CAST(:service_id AS integer) IS NULL OR t.service_id = :service_id)
    ORDER BY t.created_at, t.id
""")


def waiting_list(service_id=None):
    return db.session.execute(
        WAITING_LIST, {"service_id": service_id}
    ).mappings().all()
