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


POSITION = text("""
    WITH line AS (
        SELECT id,
               ROW_NUMBER() OVER (PARTITION BY service_id ORDER BY created_at, id) AS position,
               COUNT(*) OVER (PARTITION BY service_id) AS in_line
        FROM tickets
        WHERE status = 'waiting'
    )
    SELECT position, in_line FROM line WHERE id = :ticket_id
""")


def queue_position(ticket_id):
    """Return a waiting ticket's position and line size, or two None values."""
    row = db.session.execute(POSITION, {"ticket_id": ticket_id}).first()
    return (row.position, row.in_line) if row else (None, None)
