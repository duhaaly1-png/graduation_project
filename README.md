# UniMate Smart Education

UniMate is a Flutter student support application backed by a FastAPI service. It combines student dashboards and academic tools with course recommendations and a smart timetable optimizer.

## Features

- Flutter interface for students, instructors, and administrators.
- FastAPI endpoints for authentication, student academic data, GPA simulation, recommendations, and timetable features.
- PostgreSQL integration for the live API and synthetic CSV import workflow.
- CP-SAT timetable optimization using OR-Tools.
- SQLite migration and inspection utilities for local development data.

## Technologies

- Flutter / Dart (SDK constraint in `pubspec.yaml`)
- Python 3.10 or newer, FastAPI, SQLAlchemy, PostgreSQL
- OR-Tools, SQLite, pandas

## Repository layout

```text
lib/                         Flutter application and UI
Backend/                     FastAPI service, data tools, and tests
  smart_timetable/           Timetable API, schemas, solver adapter
  timetable_solver/          Timetable solver and validation logic
  tests/                     Backend feature tests
  uni_assist_dataset/        Synthetic CSV dataset and import utility
android/, ios/, web/, ...    Flutter platform runners
test/                        Flutter widget tests
```

## Prerequisites

- Flutter SDK compatible with the `environment.sdk` constraint in `pubspec.yaml` and the Dart SDK it includes.
- Python 3.10+ and pip.
- PostgreSQL 14+ for API features that use the live database, with a database and schema provisioned for the team.
- Git. Android/iOS desktop builds also require the respective Flutter platform toolchains.

## Setup

### Flutter client

From the repository root:

```bash
flutter pub get
flutter run --dart-define=API_BASE_URL=http://127.0.0.1:8001
```

Use `http://10.0.2.2:8001` for the Android emulator to reach a backend on the host machine. For a physical device, use the host's LAN address and ensure the API is reachable on that network. The default URL is `http://127.0.0.1:8001`.

### Python API

From the repository root:

```bash
python -m venv Backend/.venv
# Windows PowerShell
Backend/.venv/Scripts/Activate.ps1
# macOS/Linux: source Backend/.venv/bin/activate
python -m pip install -r Backend/requirements.txt
Copy-Item Backend/.env.example Backend/.env  # PowerShell; edit values before starting
```

Set valid PostgreSQL connection values and a long, random JWT secret in `Backend/.env`. Never commit `.env` or production credentials. Then start the API from the `Backend` directory:

```bash
cd Backend
uvicorn main:app --reload --host 0.0.0.0 --port 8001
```

The API expects PostgreSQL tables to be provisioned before use; the repository currently provides migration/import utilities but does not include a complete PostgreSQL schema bootstrap. `/health` checks the database connection. API docs are available at `http://127.0.0.1:8001/docs` while the service is running.

### Synthetic dataset

`Backend/uni_assist_dataset/` contains the documented synthetic CSVs. To load them into a prepared PostgreSQL database, set the same `DB_*` values in `Backend/.env`, install backend requirements, then run:

```bash
cd Backend/uni_assist_dataset
python import_data.py
```

This loader replaces destination tables with the CSV contents. Run it only against a disposable or intentionally prepared database. The CSVs are synthetic; the separately maintained SQLite SIS files are not included in this repository because they contain student personal-data columns.

## Local database files

The following files are intentionally ignored by Git:

- `Backend/sis_database.db`
- `Backend/timetable_source.db` (the current local source file may be named `timetable_source.db.db`)

Several migration and inspection scripts expect the SIS database at `Backend/sis_database.db`, and timetable migration scripts expect a timetable source database under `Backend/`. Obtain authorized, privacy-safe copies through the project team and place them at the paths required by the chosen script. Do not add real student records or credentials to the repository. The timetable source should be renamed to `timetable_source.db` when using scripts that reference that name.

## Configuration

Copy `Backend/.env.example` to `Backend/.env` and configure:

| Variable | Purpose |
| --- | --- |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | PostgreSQL connection |
| `JWT_SECRET_KEY` | Signing key for API access tokens; generate a unique secret |
| `JWT_ALGORITHM` | JWT algorithm (default `HS256`) |

The Flutter API address can be overridden at build/run time with `--dart-define=API_BASE_URL=...`.

## Validation

```bash
flutter analyze
flutter test
python -m pytest Backend/tests
```

The backend integration tests may require local database fixtures and project-specific PostgreSQL setup. The root `Backend/test_*.py` scripts are manual checks and may contact a running local API or database.

## Troubleshooting

- **API connection refused:** start Uvicorn, check port 8001, and use the correct host address for the client device/emulator.
- **Database connection failure:** confirm PostgreSQL is running and `Backend/.env` matches an existing database and user.
- **Missing JWT secret:** set `JWT_SECRET_KEY` in `Backend/.env`; do not use a committed/example value in deployment.
- **Missing local SQLite file:** obtain an authorized local copy as described above. These data files are not distributed by Git.
- **Flutter dependency or SDK errors:** run `flutter doctor -v`, check the SDK constraint, and rerun `flutter pub get`.
