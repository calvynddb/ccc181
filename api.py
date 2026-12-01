"""Mito's versioned JSON API."""

from datetime import datetime, timedelta
import re

from flask import Blueprint, abort, current_app, request, url_for
from sqlalchemy import func
from werkzeug.exceptions import BadRequest, HTTPException

from models import Service, Station, Ticket, db
from queries import queue_position
from queue_actions import assign_next_ticket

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


@api.errorhandler(Exception)
def unexpected_error(error):
    """Keep failures in Mito's JSON shape, including when Flask runs with --debug."""
    if isinstance(error, HTTPException):
        return http_error(error)
    db.session.rollback()
    current_app.logger.error("API request failed", exc_info=error)
    return problem(500, "Something went wrong.")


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


def json_body():
    if not request.is_json:
        return None, problem(400, "Send a JSON request body.")
    try:
        data = request.get_json()
    except BadRequest:
        return None, problem(400, "Malformed JSON request body.")
    if not isinstance(data, dict):
        return None, problem(422, "Send a JSON object.")
    return data, None


def unknown_fields(data, allowed):
    return {name: "Unknown field." for name in data if name not in allowed}


def locked_ticket(ticket_id):
    valid_resource_id(ticket_id)
    ticket = db.session.scalar(
        db.select(Ticket)
        .where(Ticket.id == ticket_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if ticket is None:
        abort(404)
    return ticket


@api.post("/tickets")
def create_ticket():
    data, error = json_body()
    if error:
        return error
    errors = unknown_fields(data, {"nickname", "phone", "service_id"})
    nickname = data.get("nickname")
    if (
        not isinstance(nickname, str)
        or not 1 <= len(nickname.strip()) <= 24
        or re.search(r"[\x00\ud800-\udfff]", nickname)
    ):
        errors["nickname"] = "Enter a nickname of 1 to 24 characters."
    phone = data.get("phone")
    if phone is not None:
        if not isinstance(phone, str):
            errors["phone"] = "Enter a phone number or leave it blank."
        else:
            phone = phone.strip()
            if phone and (
                len(phone) > 32
                or not re.fullmatch(r"[0-9+() .-]+", phone)
                or not 7 <= len(re.sub(r"[^0-9]", "", phone)) <= 15
            ):
                errors["phone"] = "Enter a valid phone number or leave it blank."
    service_id = data.get("service_id")
    service = None
    if type(service_id) is int and 1 <= service_id <= 2147483647:
        service = db.session.scalar(
            db.select(Service).where(Service.id == service_id).with_for_update()
        )
    if service is None or not service.active:
        errors["service_id"] = "Choose an active PC type."
    if errors:
        return problem(422, "Invalid ticket.", errors)
    ticket = Ticket(nickname=nickname.strip(), phone=phone or None, service=service)
    db.session.add(ticket)
    db.session.commit()
    return ticket_json(ticket), 201, {
        "Location": url_for("api.get_ticket", ticket_id=ticket.id)
    }


@api.patch("/tickets/<int:ticket_id>")
def update_ticket(ticket_id):
    ticket = locked_ticket(ticket_id)
    data, error = json_body()
    if error:
        return error
    errors = unknown_fields(data, {"status"})
    status = data.get("status")
    if not isinstance(status, str) or status not in STATUSES:
        errors["status"] = "Choose a valid ticket status."
    if errors:
        return problem(422, "Invalid change.", errors)
    transitions = {
        "waiting": {"on-hold", "left"},
        "on-hold": {"waiting", "left"},
        "called": {"served", "no-show", "left"},
    }
    if status not in transitions.get(ticket.status, set()):
        return problem(409, f"Cannot go from {ticket.status} to {status}.")
    now = datetime.now().astimezone()
    if ticket.status == "on-hold" and ticket.held_until <= now:
        return problem(409, "This hold has expired.")
    if ticket.status == "called" and ticket.claim_until <= now:
        return problem(409, "This call has expired.")
    if ticket.status == "called" and status in {"no-show", "left"}:
        station = db.session.scalar(
            db.select(Station).where(Station.id == ticket.station_id).with_for_update()
        )
        station.status = "free"
    ticket.status = status
    ticket.held_until = now + timedelta(minutes=10) if status == "on-hold" else None
    if status == "left":
        ticket.left_at = now
    db.session.commit()
    return ticket_json(ticket)


@api.delete("/tickets/<int:ticket_id>")
def delete_ticket(ticket_id):
    ticket = locked_ticket(ticket_id)
    if ticket.status == "called":
        station = db.session.scalar(
            db.select(Station).where(Station.id == ticket.station_id).with_for_update()
        )
        station.status = "free"
    db.session.delete(ticket)
    db.session.commit()
    return "", 204


@api.post("/services/<int:service_id>/call-next")
def call_next(service_id):
    valid_resource_id(service_id)
    db.get_or_404(Service, service_id)
    data, error = json_body()
    if error:
        return error
    errors = unknown_fields(data, {"station_id"})
    station_id = data.get("station_id")
    if not isinstance(station_id, str) or not re.fullmatch(r"PC-[0-9]{2}", station_id):
        errors["station_id"] = "Choose a PC ID in the format PC-05."
    if errors:
        return problem(422, "Invalid assignment.", errors)
    db.get_or_404(Station, station_id)
    ticket, conflict = assign_next_ticket(service_id, station_id)
    if conflict == "station_unavailable":
        return problem(409, "Choose a free PC of this type.")
    if conflict == "empty_queue":
        return problem(409, "No one is waiting for this PC type.")
    return ticket_json(ticket)


@api.patch("/stations/<station_id>")
def update_station(station_id):
    if not re.fullmatch(r"PC-[0-9]{2}", station_id):
        abort(404)
    station = db.session.scalar(
        db.select(Station)
        .where(Station.id == station_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if station is None:
        abort(404)
    data, error = json_body()
    if error:
        return error
    errors = unknown_fields(data, {"status"})
    status = data.get("status")
    if not isinstance(status, str) or status not in {"free", "busy"}:
        errors["status"] = "Choose free or busy."
    if errors:
        return problem(422, "Invalid station.", errors)
    assigned = db.session.scalar(
        db.select(Ticket.id)
        .where(Ticket.station_id == station_id, Ticket.status == "called")
        .limit(1)
    )
    if status == "free" and assigned is not None:
        return problem(409, "This PC has an active called ticket.")
    station.status = status
    db.session.commit()
    return station_json(station)
