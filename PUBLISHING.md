# Publishing checklist

This repository currently contains a single FastAPI service, a static HTML/JavaScript dashboard, and SQLite persistence. The Docker Compose setup packages that actual design. It does not deploy React or PostgreSQL.

## Before making the repository public

- Choose a repository owner/name and verify the project description and contact details.
- Choose and add an open-source license. No license is included yet; do not assume code is reusable under a particular license until one is selected.
- Review all committed files and history for secrets, personal data, and local database files.
- Confirm the README, Compose startup, API contract, and supported Python/Docker versions against a clean environment.
- Configure private vulnerability reporting on the hosting platform. The API has no authentication and must not be exposed to an untrusted network.
- Use synthetic data for screenshots, examples, and demonstrations. Review the dataset terms before sharing dataset files.

## Run with Docker Compose

```powershell
Copy-Item .env.example .env
docker compose up --build
```

Open `http://localhost:8000`. The `fraudwatch-data` named volume holds the SQLite database. To stop the service while preserving that data, run `docker compose down`. Removing the volume deletes the saved transactions and alerts.

## Build and publish one image

After creating a public repository and choosing a container registry namespace, set `FRAUDWATCH_IMAGE` to a versioned image name in `.env`, then run:

```powershell
docker login
docker compose build
docker compose push
```

Publish immutable version tags and create a matching source release. Do not publish credentials in `.env`, commit `.env`, or overwrite an existing version tag. No registry namespace, Git remote, or public demo URL is configured in this checkout.

## Release notes

Include the version, source tag, container image tag, setup instructions, supported platforms, known limitations, and any reproduced evaluation results. Do not claim production readiness or publish evaluation figures that have not been reproduced from the released code.
