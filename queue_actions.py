"""Transactional operations shared by Mito's web and API routes."""

from datetime import datetime, timedelta

from models import Station, Ticket, db

CLAIM_DURATION = timedelta(minutes=5)


def assign_next_ticket(service_id, station_id):
    """Assign the oldest available ticket or return a conflict reason."""
    station = db.session.scalar(
        db.select(Station)
        .where(Station.id == station_id, Station.service_id == service_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if station is None or station.status != "free":
        db.session.rollback()
        return None, "station_unavailable"

    ticket = db.session.scalar(
        db.select(Ticket)
        .where(Ticket.status == "waiting", Ticket.service_id == service_id)
        .order_by(Ticket.created_at, Ticket.id)
        .limit(1)
        .with_for_update(skip_locked=True)
        .execution_options(populate_existing=True)
    )
    if ticket is None:
        db.session.rollback()
        return None, "empty_queue"

    called_at = datetime.now().astimezone()
    ticket.status = "called"
    ticket.station = station
    ticket.called_at = called_at
    ticket.claim_until = called_at + CLAIM_DURATION
    station.status = "busy"
    db.session.commit()
    return ticket, None
