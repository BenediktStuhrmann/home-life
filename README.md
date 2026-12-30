# Home Life

A self-hosted household task list: a small Python (FastAPI) backend, SQLite and a
plain HTML/JavaScript UI. It runs on its own today and is packaged so that it can
later be installed as a Home Assistant App.

## Run with Docker

```
docker compose up --build
```

Open <http://localhost:8099>. Tasks are kept in the `home-life-data` volume;
`docker compose down` keeps it, `docker compose down -v` deletes it.

There is no login, so the app only listens on this computer. To open it to your
whole network, set `HOME_LIFE_BIND=0.0.0.0`. `HOME_LIFE_HOST_PORT` changes the port.

## Develop without Docker

Needs Python 3.11 or newer. In PowerShell:

```
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python -m home_life
```

On Linux or macOS, activate with `source .venv/bin/activate`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `HOME_LIFE_DATA_DIR` | `data` | Folder for `home-life.db` |
| `HOME_LIFE_HOST` | `127.0.0.1` | Listen address |
| `HOME_LIFE_PORT` | `8099` | Listen port |
| `HOME_LIFE_ALLOWED_CLIENTS` | empty (everyone) | Comma-separated IP addresses that may connect, besides loopback |

## Test

```
pytest                # domain, API and packaging checks
pytest -m container   # builds and runs both Docker images
```

## API

| Request | Body | Success |
| --- | --- | --- |
| `GET /health` | | `200 {"status": "ok"}` |
| `GET /api/tasks` | | `200 {"tasks": [task, ...]}` |
| `POST /api/tasks` | `{"title": "Buy milk"}` | `201` task |
| `PATCH /api/tasks/{id}` | `{"completed": true}` or `false` | `200` task |
| `DELETE /api/tasks/{id}` | | `204` |

A task has `id`, `title` (1 to 200 characters), `completed`, `created_at` and
`completed_at`. Invalid input returns `422`, an unknown task `404`. The OpenAPI
schema is at `/openapi.json`.

## Code layout

- `src/home_life/tasks/`: domain model, storage and API for tasks. Routines or
  projects can become sibling packages.
- `src/home_life/database.py`: SQLite connection and schema migrations.
- `src/home_life/static/`: the browser UI.
- `home-assistant-app/`: Home Assistant packaging. Its `app/` folder is a generated
  copy; run `python scripts/sync_home_assistant_app.py` after changing `src/` or
  `requirements.txt`.

## Install in Home Assistant later

Push this repository to a Git host, add its URL to the Home Assistant app store and
install **Home Life** from there. This has not been tested on a real Home Assistant
system yet. Steps and open points are in
[home-assistant-app/README.md](home-assistant-app/README.md).
