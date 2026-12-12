# Real-Time Transaction Fraud Monitor

A small, runnable implementation of Project 2 in the supplied guide. It replays transactions as a timestamp-ordered stream, keeps state per card, applies configurable rules, stores transactions and alerts, and shows a live analyst dashboard. The dashboard is static HTML/JavaScript served by FastAPI; SQLite is used for persistence. Alerts are indicators for human review, not proof of fraud.

## Run locally

Requires Python 3.10 or newer.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload
```

Open http://127.0.0.1:8000. Choose **Load demo data** to populate synthetic transactions and see velocity and impossible-travel flags. The API documentation is at `/docs`.

## Run with Docker Compose

Requires Docker Compose v2.

```powershell
Copy-Item .env.example .env
docker compose up --build
```

Open http://localhost:8000. Compose persists the SQLite database in a named volume. `docker compose down` preserves it; removing the volume deletes stored demo data.

## Replay the guide's dataset

Download the Credit Card Transactions Fraud Detection dataset referenced in the guide from Kaggle. Its CSV must include `cc_num`, `amt`, and `unix_time`. Optional columns used by the monitor are `merch_lat`, `merch_long`, `is_fraud`, and `merchant` (or `merchant_name`). Upload a file in the dashboard. Rows are sorted by timestamp and then fed through the rules in sequence.

The first replay of a dataset is expected. Replaying the same CSV again returns HTTP 409 because transaction IDs are unique; clear `data/fraud.db` and restart to reset local demo data. Replay is intentionally synchronous in this starter, so use a manageable file size or add a background queue for large datasets.

## Rules

Thresholds are kept in `config.json` and can be edited from the dashboard or `/api/config`.

- **Velocity:** flag when the configured number of previous transactions falls inside the sliding time window.
- **Impossible travel:** compare the current merchant coordinates with the prior location and estimate travel speed using haversine distance.
- **Unusual amount:** after a minimum history, flag an amount whose z-score exceeds the configured threshold.

Rule checks happen before the current transaction is added to a card's history. Use integer timestamps in seconds (or ISO timestamps through the API). Transactions should arrive in time order for live ingestion; CSV replay sorts them automatically.

## API overview

- `POST /api/transactions` - ingest one transaction.
- `POST /api/replay` - replay an uploaded CSV.
- `GET /api/alerts` and `GET /api/transactions` - inspect recent records.
- `POST /api/alerts/{id}/review` - mark an alert reviewed.
- `GET /api/metrics` - transaction level precision and recall against `is_fraud` labels.
- `GET` / `PUT /api/config` - read or tune rule thresholds.
- `POST /api/demo` - reset and load a small synthetic dataset.

SQLite is used so the project runs without external services. This repository does not currently use React or PostgreSQL. For a production-style extension, replace the small `connect()` persistence layer and add database migrations. For production streaming, use a durable queue, isolate state per partition/card, handle out-of-order events and idempotent retries, and secure the API. The API currently has no authentication; do not expose it to an untrusted network. The bundled version is a learning/demo project, not a payment decision service.

See [PUBLISHING.md](PUBLISHING.md) for the release checklist and [SECURITY.md](SECURITY.md) for vulnerability reporting guidance. No open-source license has been selected yet.
