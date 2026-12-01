"""Prepare and serve a separate Mito database for the seven-minute demo."""

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import socket
import sys
from uuid import uuid4

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


ROOT = Path(__file__).resolve().parents[1]
PORT = 5001


def main():
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    load_dotenv(ROOT / ".env")
    source_url = make_url(os.environ["DATABASE_URL"])
    with socket.socket() as check:
        try:
            check.bind(("127.0.0.1", PORT))
        except OSError:
            raise SystemExit("Port 5001 is already in use. Stop the previous demo before starting again.")

    database_name = "mito_demo_" + uuid4().hex[:12]
    admin = create_engine(source_url, isolation_level="AUTOCOMMIT", connect_args={"connect_timeout": 5})
    try:
        with admin.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{database_name}"'))
    finally:
        admin.dispose()
    os.environ["DATABASE_URL"] = source_url.set(database=database_name).render_as_string(
        hide_password=False
    )

    from flask_migrate import upgrade
    from werkzeug.serving import make_server
    from app import app
    from models import Service, Station, Ticket, db

    with app.app_context():
        upgrade(directory=str(ROOT / "migrations"))
        seeded = app.test_cli_runner().invoke(args=["seed"])
        if seeded.exit_code:
            raise RuntimeError("The demo database seed failed.") from seeded.exception

        standard = db.session.scalar(db.select(Service).filter_by(name="Standard PCs"))
        vip = db.session.scalar(db.select(Service).filter_by(name="VIP PCs"))
        api_type = Service(name="API demo PCs")
        db.session.add(api_type)
        db.session.flush()
        db.session.add(Station(id="PC-90", service=api_type, status="free"))
        stations = {station.id: station for station in db.session.scalars(db.select(Station))}
        now = datetime.now(timezone.utc)
        tickets = [
            Ticket(nickname="Ada", service=standard, station=stations["PC-01"],
                   status="served", created_at=now - timedelta(minutes=30),
                   called_at=now - timedelta(minutes=25)),
            Ticket(nickname="Bruno", service=standard, station=stations["PC-02"],
                   status="served", created_at=now - timedelta(days=1, minutes=30),
                   called_at=now - timedelta(days=1, minutes=26)),
            Ticket(nickname="Cora", service=standard, status="left",
                   created_at=now - timedelta(minutes=25), left_at=now - timedelta(minutes=15)),
            Ticket(nickname="Gio", service=vip, status="no-show", station=stations["PC-09"],
                   created_at=now - timedelta(days=2, minutes=30),
                   called_at=now - timedelta(days=2, minutes=25)),
            Ticket(nickname="Dana", service=standard, status="waiting",
                   created_at=now - timedelta(minutes=12)),
            Ticket(nickname="Eli", service=standard, status="waiting",
                   created_at=now - timedelta(minutes=10)),
        ]
        stations["PC-01"].status = "busy"
        db.session.add_all(tickets)
        db.session.commit()
        example_id = tickets[-1].id
        standard_id, vip_id, api_id = standard.id, vip.id, api_type.id

    output = ROOT / "tmp" / "demo"
    output.mkdir(parents=True, exist_ok=True)
    collection = json.loads((ROOT / "docs/week6/mito.postman_collection.json").read_text())
    collection["info"]["name"] = "Mito initial demonstration"
    for variable in collection["variable"]:
        if variable["key"] == "base_url":
            variable["value"] = f"http://127.0.0.1:{PORT}"
    collection_path = output / "mito-demo.postman_collection.json"
    collection_path.write_text(json.dumps(collection, indent=2), encoding="utf-8")
    sql_path = output / "ticket.sql"
    sql_path.write_text(
        "SELECT id, nickname, service_id, station_id, status, created_at "
        f"FROM tickets WHERE id = {example_id};\n", encoding="utf-8"
    )
    ready = {
        "database": database_name,
        "base_url": f"http://127.0.0.1:{PORT}",
        "example_ticket": example_id,
        "standard_service": standard_id,
        "vip_service": vip_id,
        "api_service": api_id,
        "collection": str(collection_path.relative_to(ROOT)),
        "row_query": str(sql_path.relative_to(ROOT)),
    }
    (output / "ready.json").write_text(json.dumps(ready, indent=2), encoding="utf-8")
    print("\nMito demonstration is ready.", flush=True)
    print(f"App: http://127.0.0.1:{PORT}", flush=True)
    print(f"Existing position example: http://127.0.0.1:{PORT}/queue/{example_id}", flush=True)
    print("Web walkthrough: join VIP PCs, then call that ticket to PC-09 and serve it.", flush=True)
    print(f"Postman: import {collection_path.relative_to(ROOT)} and run all requests.", flush=True)
    print("The collection uses the empty API demo PCs queue and PC-90.", flush=True)
    print(f"Database: {database_name}", flush=True)
    print(
        f"Row command: docker compose exec db psql -U mito -d {database_name} "
        f'-c "SELECT id, nickname, service_id, station_id, status FROM tickets WHERE id = {example_id};"',
        flush=True,
    )
    print("Press Ctrl+C to stop. The demo database is retained for inspection.", flush=True)
    try:
        make_server("127.0.0.1", PORT, app).serve_forever()
    except KeyboardInterrupt:
        print("\nDemo stopped. Run this script again for fresh demo data.")
    finally:
        with app.app_context():
            db.session.remove()
            db.engine.dispose()


if __name__ == "__main__":
    main()
