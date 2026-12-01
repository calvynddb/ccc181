"""Mito's versioned JSON API."""

from flask import Blueprint, abort, current_app, request
from sqlalchemy import func
from werkzeug.exceptions import HTTPException

from models import Service, Station, Ticket, db
from queries import queue_position

api = Blueprint("api", __name__, url_prefix="/api/v1")
STATUSES = {"waiting", "on-hold", "called", "served", "no-show", "left"}


def problem(status, title, errors=None):
    body = {"title": title, "status": status}
    if errors:
        body["errors"] = errors
    return body, status


@api.app_errorhandler(HTTPException)
def http_error(error):
    if request.path != "/api/v1" and not request.path.startswith("/api/v1/"):
        return error
    if error.code == 500:
        db.session.rollback()
        current_app.logger.error("API request failed", exc_info=error.original_exception)
        return problem(500, "Something went wrong.")
    return problem(error.code, error.name)


def timestamp(value):
    return value.isoformat() if value is not None else None


def valid_resource_id(resource_id):
    if not 1 <= resource_id <= 2147483647:
        abort(404)


def ticket_json(ticket):
    position, in_line = queue_position(ticket.id)
    return {
        "id": ticket.id,
        "nickname": ticket.nickname,
        "service_id": ticket.service_id,
        "service": ticket.service.name,
        "status": ticket.status,
        "position": position,
        "in_line": in_line,
        "station_id": ticket.station_id,
        "created_at": timestamp(ticket.created_at),
        "held_until": timestamp(ticket.held_until),
        "hold_expired": ticket.hold_expired,
        "called_at": timestamp(ticket.called_at),
        "claim_until": timestamp(ticket.claim_until),
        "left_at": timestamp(ticket.left_at),
    }


def service_json(service):
    free, updated = db.session.execute(
        db.select(
            func.count().filter(Station.status == "free"),
            func.max(Station.updated_at),
        ).where(Station.service_id == service.id)
    ).one()
    return {
        "id": service.id,
        "name": service.name,
        "active": service.active,
        "open_pcs": free,
        "updated_at": timestamp(updated),
    }


def station_json(station):
    return {
        "id": station.id,
        "service_id": station.service_id,
        "service": station.service.name if station.service else None,
        "status": station.status,
        "updated_at": timestamp(station.updated_at),
    }


def list_parameters(filters):
    allowed = {"limit", "offset", *filters}
    errors = {}
    for name in request.args:
        if name not in allowed:
            errors[name] = "Unknown query parameter."
        elif len(request.args.getlist(name)) != 1:
            errors[name] = "Supply this parameter once."
    parameters = {"limit": 20, "offset": 0}
    for name, minimum, maximum in (("limit", 1, 100), ("offset", 0, 2147483647)):
        raw = request.args.get(name)
        if raw is None:
            continue
        if not raw.isascii() or not raw.isdigit() or len(raw) > 10:
            errors[name] = f"Use an integer from {minimum} to {maximum}."
            continue
        value = int(raw)
        if not minimum <= value <= maximum:
            errors[name] = f"Use an integer from {minimum} to {maximum}."
        else:
            parameters[name] = value
    raw_service = request.args.get("service_id")
    if raw_service is not None:
        if (
            not raw_service.isascii()
            or not raw_service.isdigit()
            or len(raw_service) > 10
            or not 1 <= int(raw_service) <= 2147483647
        ):
            errors["service_id"] = "Use a positive PC type ID."
        else:
            parameters["service_id"] = int(raw_service)
    status = request.args.get("status")
    if status is not None:
        if status not in filters.get("status", set()):
            errors["status"] = "Choose a valid status."
        else:
            parameters["status"] = status
    return parameters, errors


def paged(statement, parameters, serializer):
    total = db.session.scalar(db.select(func.count()).select_from(statement.subquery()))
    rows = db.session.scalars(
        statement.limit(parameters["limit"]).offset(parameters["offset"])
    ).all()
    return {
        "items": [serializer(row) for row in rows],
        "total": total,
        "limit": parameters["limit"],
        "offset": parameters["offset"],
    }


@api.get("/services")
def list_services():
    parameters, errors = list_parameters({})
    if errors:
        return problem(400, "Invalid query parameters.", errors)
    statement = db.select(Service).where(Service.active).order_by(Service.name, Service.id)
    return paged(statement, parameters, service_json)


@api.get("/tickets")
def list_tickets():
    parameters, errors = list_parameters({"status": STATUSES, "service_id": None})
    if errors:
        return problem(400, "Invalid query parameters.", errors)
    statement = db.select(Ticket).where(
        Ticket.status == parameters.get("status", "waiting")
    )
    if "service_id" in parameters:
        statement = statement.where(Ticket.service_id == parameters["service_id"])
    return paged(
        statement.order_by(Ticket.created_at, Ticket.id), parameters, ticket_json
    )


@api.get("/tickets/<int:ticket_id>")
def get_ticket(ticket_id):
    valid_resource_id(ticket_id)
    return ticket_json(db.get_or_404(Ticket, ticket_id))


@api.get("/stations")
def list_stations():
    parameters, errors = list_parameters(
        {"status": {"free", "busy"}, "service_id": None}
    )
    if errors:
        return problem(400, "Invalid query parameters.", errors)
    statement = db.select(Station)
    if "service_id" in parameters:
        statement = statement.where(Station.service_id == parameters["service_id"])
    if "status" in parameters:
        statement = statement.where(Station.status == parameters["status"])
    return paged(statement.order_by(Station.id), parameters, station_json)
