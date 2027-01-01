# Home Life

A self-hosted household app for tasks and goals ("Ziele"): a small Python (FastAPI) backend, SQLite and a
plain HTML/JavaScript UI. It runs on its own today and is packaged so that it can
later be installed as a Home Assistant App.

## Run with Docker

```
docker compose up --build
```

Open <http://localhost:8099>. Tasks are kept in the `home-life-data` volume;
`docker compose down` keeps it, `docker compose down -v` deletes it.

`HOME_LIFE_HOST_PORT` changes the port.

> [!WARNING]
> **There is no login.** By default, Docker publishes the app on `0.0.0.0:8099`, so
> everyone on your network can read, change and delete everything. Only run it like this
> on a trusted home network. Never forward the port on your router, and do not use it on
> public or guest Wi-Fi.

### Restrict access to this computer

Set `HOME_LIFE_BIND` to `127.0.0.1` and start again. In PowerShell, for this session:

```
$env:HOME_LIFE_BIND = "127.0.0.1"
docker compose up --build
```

To make it permanent, put `HOME_LIFE_BIND=127.0.0.1` into a file named `.env` next to
`docker-compose.yml`.

### Open it from another device

Find the address of the Windows computer that runs Docker, in PowerShell:

```
Get-NetIPConfiguration | Where-Object IPv4DefaultGateway | ForEach-Object { $_.IPv4Address.IPAddress }
```

Or run `ipconfig` and look for "IPv4 Address" of your Wi-Fi or Ethernet adapter. Then open
`http://<that address>:8099` on the other device. If it does not load, check that Windows
treats the network as private and that Windows Firewall allows Docker Desktop on it.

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
| `HOME_LIFE_HOST` | `127.0.0.1` | Listen address; `0.0.0.0` opens it to the network, see the warning above |
| `HOME_LIFE_PORT` | `8099` | Listen port |
| `HOME_LIFE_ALLOWED_CLIENTS` | empty (everyone) | Comma-separated IP addresses that may connect, besides loopback |
| `HOME_LIFE_OPTIONS_FILE` | empty (no MQTT) | JSON file with the [`mqtt_*` options](docs/home-assistant-mqtt.md#options); set by the Home Assistant App |

## Test

```
pytest                # domain, API, packaging and UI text checks (the latter need Node.js)
pytest -m container   # builds and runs both Docker images
```

## API

| Request | Body | Success |
| --- | --- | --- |
| `GET /health` | | `200 {"status": "ok"}` |
| `GET /api/tasks`, optional `?show_in_todos=true` or `false` | | `200 {"tasks": [task, ...]}` |
| `POST /api/tasks` | `title`, optional `goal_id`, `due_date`, `scheduled_at`, `show_in_todos` | `201` task |
| `PATCH /api/tasks/{id}` | any of `title`, `completed`, `goal_id`, `due_date`, `scheduled_at`, `show_in_todos` | `200` task |
| `DELETE /api/tasks/{id}` | | `204` |
| `GET /api/goals` | | `200 {"goals": [goal, ...]}` |
| `POST /api/goals` | `title`, optional `description`, `due_date`, `scheduled_at`, `show_in_todos` | `201` goal |
| `GET /api/goals/{id}` | | `200` goal with its `tasks` |
| `PATCH /api/goals/{id}` | any of `title`, `description`, `status`, `due_date`, `scheduled_at`, `show_in_todos` | `200` goal |
| `DELETE /api/goals/{id}` | | `204`, also deletes the goal's tasks |

`PATCH` leaves omitted fields unchanged; `null` clears `goal_id`, `description`,
`due_date` and `scheduled_at`. Titles have 1 to 200 characters. Invalid input returns `422`, an unknown task or goal `404`. The OpenAPI
schema is at `/openapi.json`.

**Dates:** tasks and goals have two independent, optional dates. Neither changes the
other, and neither completes anything.

| Field | Meaning | Format | In the UI |
| --- | --- | --- | --- |
| `due_date` | Deadline | `2027-01-31` | "Fällig bis", with "Noch X Tage" or "Überfällig seit X Tagen" while open |
| `scheduled_at` | Planned date | `2027-01-31`, or `2027-01-31T18:30` with a time | "Termin am" |

The time is the household's wall-clock time, without seconds or a time zone. The database
stores the same text. There is no calendar sync yet. A goal's `due_date` used to be called
`target_date`; the API still accepts and returns that name, but new clients should not use it.

**To-dos:** `show_in_todos` decides what the global To-dos page lists.

- A task without a goal is always listed. Hiding it returns `422`, and removing a hidden
  task from its goal lists it.
- A task of a goal is hidden unless you ask for it, so that a goal with many steps does not
  flood the list. It is always visible on the goal's page and always counts towards progress.
- In the UI, a task of a goal is a "Schritt", and the switch is "Als To-do anzeigen".
- A goal is not listed by default. If it is, ticking it off is the same as completing it
  on its page, and unticking reactivates it. Its tasks stay as they are. Archived goals are
  not listed.

`GET /api/tasks` returns all tasks unless you filter it. Goals are never part of it.

**Duplicates:** within one goal, or among the tasks without a goal, a title can exist
only once, whether open or completed. Case and extra whitespace do not matter. Violations
return `409` with `detail` and the `existing_task`.

**Goals:** `status` is `active`, `completed` or `archived`. `progress_percent` is the
share of completed tasks, rounded down. A goal without tasks has 0 until it is marked
completed, then 100, also after archiving.

## Code layout

- `src/home_life/tasks/`, `src/home_life/goals/`: domain model, storage and API of each
  concept. Routines can become a sibling package.
- `src/home_life/database.py`: SQLite connection and schema migrations.
- `src/home_life/schedule.py`: the format of planned dates.
- `src/home_life/static/`: the browser UI. `presentation.js` has the logic that works
  without a browser, including the addresses and headings of all pages.
- `src/home_life/mqtt/`: the optional Home Assistant connection. `messages.py` builds the
  messages, `bridge.py` sends them and executes commands.
- `home-assistant-app/`: Home Assistant packaging. Its `app/` folder is a generated
  copy; run `python scripts/sync_home_assistant_app.py` after changing `src/` or
  `requirements.txt`.

## Use it from Home Assistant

With MQTT turned on in the options of the Home Assistant App, Home Assistant discovers
sensors, a button that completes the next task, and a switch for each task and goal to tick
it off. Everything is set up in the Home Assistant UI, without copying files. Steps and open
questions are in [docs/home-assistant-mqtt.md](docs/home-assistant-mqtt.md).

### Recommended dashboard card

For a dashboard list that automatically includes new Home Life tasks and goals, install the
HACS frontend card **auto-entities** once and configure it to find the switches dynamically.
The regular `entities` and `entity-filter` cards need a fixed entity list, so new tasks would
otherwise have to be added to the card manually.

Use a card like this in the dashboard UI's **Manual** card editor:

```yaml
type: custom:auto-entities
card:
  type: entities
  title: Offene Aufgaben und Ziele
  show_header_toggle: false
filter:
  include:
    - entity_id: switch.home_life_task_*
      state: "off"
    - entity_id: switch.home_life_goal_*
      state: "off"
  exclude: []
show_empty: false
```

This keeps only open items visible; checking one off removes it from the card. The Home Life
device page still shows all discovered items, including completed ones.

## Install in Home Assistant later

Push this repository to a Git host, add its URL to the Home Assistant app store and
install **Home Life** from there. This has not been tested on a real Home Assistant
system yet. Steps and open points are in
[home-assistant-app/README.md](home-assistant-app/README.md).
