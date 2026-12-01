"""Queue queries with bound parameters."""

from sqlalchemy import text

from models import db


WAITING_LIST = text("""
    SELECT t.id, t.nickname, t.service_id, s.name AS service,
           t.status, t.created_at, t.held_until, p.id AS station_id,
           t.status = 'waiting' AND t.created_at < now() - (
               SELECT AVG(called_at - created_at)
               FROM tickets
               WHERE called_at IS NOT NULL
           ) AS waiting_long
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


DAILY_SUMMARY = text("""
    WITH daily AS (
        SELECT (created_at AT TIME ZONE 'Asia/Manila')::date AS day,
               COUNT(*) AS joined,
               COUNT(*) FILTER (WHERE status = 'served') AS served,
               COUNT(*) FILTER (WHERE status = 'no-show') AS no_show,
               COUNT(*) FILTER (WHERE status = 'left') AS left_queue
        FROM tickets
        WHERE (created_at AT TIME ZONE 'Asia/Manila')::date
              BETWEEN (now() AT TIME ZONE 'Asia/Manila')::date - 6
                  AND (now() AT TIME ZONE 'Asia/Manila')::date
        GROUP BY 1
    )
    SELECT day, joined, served, no_show, left_queue,
           ROUND(100.0 * served / joined, 1) AS served_pct
    FROM daily
    ORDER BY day DESC
""")


def daily_summary():
    return db.session.execute(DAILY_SUMMARY).mappings().all()


SERVICES_TODAY = text("""
    SELECT s.name, COUNT(t.id) AS tickets,
           AVG(t.called_at - t.created_at) AS avg_wait
    FROM services s
    LEFT JOIN tickets t ON t.service_id = s.id
          AND (t.created_at AT TIME ZONE 'Asia/Manila')::date
              = (now() AT TIME ZONE 'Asia/Manila')::date
    GROUP BY s.id, s.name
    ORDER BY tickets DESC, s.name, s.id
""")


def services_today():
    return db.session.execute(SERVICES_TODAY).mappings().all()


DEPARTURES_BY_TYPE = text("""
    SELECT (t.left_at AT TIME ZONE 'Asia/Manila')::date AS day,
           s.name AS service, COUNT(*) AS departures
    FROM tickets t
    JOIN services s ON s.id = t.service_id
    WHERE t.status = 'left'
      AND (t.left_at AT TIME ZONE 'Asia/Manila')::date
          BETWEEN (now() AT TIME ZONE 'Asia/Manila')::date - 6
              AND (now() AT TIME ZONE 'Asia/Manila')::date
    GROUP BY 1, s.id, s.name
    ORDER BY day DESC, s.name, s.id
""")


def departures_by_type():
    return db.session.execute(DEPARTURES_BY_TYPE).mappings().all()
