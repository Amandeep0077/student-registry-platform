# Student Registry — Full-Stack FastAPI & Streamlit Platform

A production-structured **Student Management & Analytics** application built with **FastAPI**, **Pydantic v2**, **SQLite (WAL mode)**, and a multi-page **Streamlit 1.68** dashboard powered by **Apache ECharts**.

## Architecture

```mermaid
flowchart LR
    UI["Streamlit Frontend<br/>(Multipage UI + ECharts)"]
    API["FastAPI Backend<br/>(Versioned REST + Middleware)"]
    VAL["Pydantic v2<br/>(Validation + Computed Fields)"]
    SVC["Service & Repository<br/>(Parameterized SQL)"]
    DB[("SQLite (WAL Mode)<br/>Constraints + Indexes")]

    UI -->|HTTP / JSON| API
    API --> VAL
    VAL --> SVC
    SVC --> DB
```

## Key Features

### Backend (`backend/`)
- **Layered Architecture**: Clean separation across `routers/`, `services.py`, `repository.py`, `schemas.py`, `database.py`, and `config.py`.
- **SQLite Persistence**: Automatic schema initialization, `UNIQUE` case-insensitive email constraint, `CHECK` constraints, secondary indexes, WAL journaling mode, and idempotent seeding from `data/seed_students.json`.
- **Strict Pydantic v2 Validation**: Automatic normalization (`id`, `name`, `email`), email validation via `email-validator`, strict update payloads (`extra="forbid"`), and computed `grade` / `passed` fields.
- **Versioned REST API (`/api/v1`)**: Full CRUD (`POST`, `GET`, `PUT`/`PATCH`, `DELETE`), multi-field search, filtering by course/grade/marks range, SQL-injection-safe dynamic sorting, and pagination.
- **Bulk CSV Workflows**: Streamed CSV export respecting active filters, plus CSV upload with a `dry_run=true` validation preview and row-level error reporting.
- **Observability & Readiness**: `X-Request-ID` and `X-Process-Time-Ms` middleware headers, `/api/v1/health` database readiness probe, and automatic Swagger UI (`/docs`) + ReDoc (`/redoc`).

### Frontend (`frontend/`)
- **Modern Multipage Streamlit UI**: Uses `st.navigation` with `app_pages/`, Material Symbols icons, and a dual light/dark native theme in `.streamlit/config.toml` (no brittle CSS hacks).
- **Overview Dashboard**: Equal-height KPI cards, interactive Apache ECharts visualizations (course averages with cohort average mark line, grade distribution, age vs marks scatter plot with pass threshold), and top performers leaderboard.
- **Student Roster**: URL-shareable filters (`bind="query-params"`), server-side search/sort/pagination, per-row `ButtonColumn` actions opening a side-drawer profile (`@st.dialog(position="right")`), live diff preview when editing, and typed confirmation before deletion.
- **Bulk Tools & API Logs**: Downloadable CSV template, dry-run validation & commit workflow, full export, and live session API telemetry table.
- **Architecture & API Explorer**: Embedded Mermaid diagram, backend health metrics, and REST endpoint catalog.

## Project Structure

```text
.
├── backend/
│   ├── config.py           # Environment-driven Settings
│   ├── database.py         # SQLite WAL setup, schema, idempotent seeding
│   ├── dependencies.py     # FastAPI dependency injection
│   ├── main.py             # App factory, lifespan, CORS, middleware
│   ├── repository.py       # Parameterized SQLite queries
│   ├── schemas.py          # Pydantic v2 models & computed fields
│   ├── services.py         # Business logic & CSV import/export
│   └── routers/
│       ├── analytics.py    # /api/v1/analytics/summary
│       ├── health.py       # /api/v1/health
│       └── students.py     # /api/v1/students CRUD, pagination, CSV
├── frontend/
│   ├── streamlit_app.py    # Multipage navigation entrypoint
│   ├── api_client.py       # Pooled HTTP client, caching, telemetry
│   ├── components.py       # Validation & CRUD/profile dialogs
│   └── app_pages/
│       ├── overview.py     # KPIs & ECharts dashboard
│       ├── roster.py       # Server-side directory & row actions
│       ├── bulk_tools.py   # CSV import/export & API log viewer
│       └── architecture.py # System diagram & endpoint catalog
├── .streamlit/
│   └── config.toml         # Dual light/dark native theme
├── data/
│   └── seed_students.json  # Initial seed dataset (12 records)
├── tests/
│   └── test_backend.py     # Unit & service tests (unittest / pytest)
├── Dockerfile.backend
├── Dockerfile.frontend
├── docker-compose.yml
├── main.py                 # Backward-compatible ASGI re-export
├── requirements.txt
└── .env.example
```

## Quickstart (Local)

### 1. Install dependencies
```bash
python -m venv venv
# Windows PowerShell
.\venv\Scripts\Activate.ps1
# macOS / Linux
source venv/bin/activate

pip install -r requirements.txt
```

### 2. Run the FastAPI backend
```bash
uvicorn backend.main:app --reload
```
- API root: http://127.0.0.1:8000
- Interactive Swagger docs: http://127.0.0.1:8000/docs
- Health probe: http://127.0.0.1:8000/api/v1/health

### 3. Run the Streamlit frontend (in a second terminal)
```bash
streamlit run frontend/streamlit_app.py
```
- Dashboard UI: http://localhost:8501

## Run with Docker Compose

```bash
docker compose up --build
```

SQLite data is persisted in a named Docker volume (`sqlite_data`), and the frontend waits for the backend `/api/v1/health` probe before starting.

## Running Tests

Works out of the box with Python's standard test runner or `pytest`:

```bash
python -m unittest discover -s tests -v
```

## REST API Overview

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/v1/health` | Service status, DB connectivity, row count, uptime |
| `GET` | `/api/v1/students` | Filter (`search`, `course`, `grade`, `min_marks`, `max_marks`), sort, paginate |
| `GET` | `/api/v1/students/courses` | List distinct courses |
| `GET` | `/api/v1/students/next-id` | Suggest next sequential ID |
| `GET` | `/api/v1/students/{id}` | Retrieve single student |
| `POST` | `/api/v1/students` | Create student (returns `201` or `409` on conflict) |
| `PUT / PATCH` | `/api/v1/students/{id}` | Full or partial student update |
| `DELETE` | `/api/v1/students/{id}` | Delete student by ID |
| `GET` | `/api/v1/students/export/csv` | Export filtered records as CSV |
| `POST` | `/api/v1/students/import/csv` | Bulk validate (`dry_run=true`) or import CSV |
| `GET` | `/api/v1/analytics/summary` | Cohort KPIs, course stats, and grade distribution |

## Resume Bullet Ideas

- *Engineered a full-stack student management and analytics platform using **FastAPI**, **Pydantic v2**, **SQLite (WAL mode)**, and **Streamlit**, replacing flat JSON storage with an indexed, constraint-enforced relational schema.*
- *Designed a layered REST API (`/api/v1`) with parameterized SQL filtering/sorting/pagination, `dry_run` CSV bulk ingestion, request-ID/latency middleware, and automated OpenAPI documentation.*
- *Built a multi-page **Streamlit** dashboard with **Apache ECharts**, URL-synced filters, per-row `ButtonColumn` actions, side-drawer profile views, and live API request telemetry, containerized with **Docker Compose**.*
