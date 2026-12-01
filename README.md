# Mito

Mito is a queue management system for internet cafés such as Arena in Tibanga, Iligan City. Customers check Standard and VIP PC availability, join with a nickname and optional phone number, and follow their place in line. Staff update PC availability, assign a matching free PC, and manage tickets.

## Run locally

Use Python **3.13.12** and Docker Desktop. From the repository folder, run these commands in PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
Copy-Item .env.example .env
python -m pip install -r requirements.txt
```

Edit `.env` with a private random `SECRET_KEY` and PostgreSQL password. Use the same password in `POSTGRES_PASSWORD` and `DATABASE_URL`. Start Docker Desktop, then run:

```powershell
docker compose up -d
docker compose ps
flask --app app db upgrade
flask --app app seed
flask --app app run --debug
```

Wait for the database to be healthy before applying migrations. Open [Mito](http://127.0.0.1:5000).

Staff pages and API actions currently have no login. Staff authentication is tracked in [issue #4 for Week 11](https://github.com/calvynddb/ccc181/issues/4).

- [Requirements](docs/requirements.md)
- [API documentation](docs/api.md)
