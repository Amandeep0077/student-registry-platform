"""HTTP client wrapper, error parsing, and request telemetry for the FastAPI backend."""

from __future__ import annotations

import os
import time
from datetime import datetime
from typing import Any

import requests
import streamlit as st

API_PREFIX = "/api/v1"
DEFAULT_API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")


class ApiError(Exception):
    """Structured API error carrying HTTP status code and parsed Pydantic details."""

    def __init__(self, status_code: int, detail: Any) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(self.message)

    @property
    def field_errors(self) -> dict[str, str]:
        out: dict[str, str] = {}
        if isinstance(self.detail, list):
            for entry in self.detail:
                if isinstance(entry, dict):
                    loc = entry.get("loc", ["field"])
                    field_name = str(loc[-1]) if loc else "field"
                    msg = str(entry.get("msg", "Invalid value")).removeprefix("Value error, ")
                    out[field_name] = msg
        return out

    @property
    def message(self) -> str:
        fields = self.field_errors
        if fields:
            return " | ".join(f"{k}: {v}" for k, v in fields.items())
        return str(self.detail)


@st.cache_resource
def get_http_session() -> requests.Session:
    """Reuse a persistent requests.Session across reruns for connection pooling."""
    session = requests.Session()
    session.headers.update({"Accept": "application/json"})
    return session


def get_api_base() -> str:
    """Return the normalized API base URL configured for the current session."""
    return str(st.session_state.get("api_base", DEFAULT_API_BASE)).rstrip("/")


def _record_activity(
    method: str,
    path: str,
    status_code: int | str,
    latency_ms: float,
    ok: bool,
    request_id: str = "",
) -> None:
    log = st.session_state.setdefault("api_log", [])
    entry = {
        "time": datetime.now().strftime("%H:%M:%S"),
        "method": method,
        "path": path,
        "status": str(status_code),
        "ms": round(latency_ms, 1),
        "ok": ok,
        "request_id": request_id or "—",
    }
    log.insert(0, entry)
    del log[150:]
    st.session_state["last_request"] = entry


def api_request(
    method: str,
    path: str,
    *,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
    files: dict[str, Any] | None = None,
    timeout: float = 10.0,
) -> Any:
    """Execute an HTTP request against the FastAPI backend and record metrics."""
    base = get_api_base()
    url = f"{base}{path}"
    session = get_http_session()
    started = time.perf_counter()

    try:
        response = session.request(
            method,
            url,
            params=params,
            json=json_body,
            files=files,
            timeout=timeout,
        )
    except requests.RequestException as exc:
        elapsed = (time.perf_counter() - started) * 1000
        _record_activity(method, path, "offline", elapsed, False)
        raise ApiError(
            0,
            f"Cannot reach FastAPI backend at {base}. "
            "Start it with `uvicorn backend.main:app --reload`.",
        ) from exc

    elapsed = (time.perf_counter() - started) * 1000
    request_id = response.headers.get("X-Request-ID", "")
    _record_activity(method, path, response.status_code, elapsed, response.ok, request_id)

    try:
        data = response.json()
    except ValueError:
        data = response.text

    if not response.ok:
        detail = data.get("detail", response.reason) if isinstance(data, dict) else response.reason
        raise ApiError(response.status_code, detail)

    return data


def api_download_bytes(path: str, *, params: dict[str, Any] | None = None) -> bytes:
    """Download raw bytes (e.g., CSV export) from the FastAPI backend."""
    base = get_api_base()
    url = f"{base}{path}"
    session = get_http_session()
    started = time.perf_counter()
    try:
        response = session.get(url, params=params, timeout=15.0)
    except requests.RequestException as exc:
        elapsed = (time.perf_counter() - started) * 1000
        _record_activity("GET", path, "offline", elapsed, False)
        raise ApiError(0, f"Cannot reach backend at {base}.") from exc

    elapsed = (time.perf_counter() - started) * 1000
    _record_activity(
        "GET",
        path,
        response.status_code,
        elapsed,
        response.ok,
        response.headers.get("X-Request-ID", ""),
    )
    if not response.ok:
        raise ApiError(response.status_code, response.text or response.reason)
    return response.content


def bump_data_version() -> None:
    """Invalidate read caches after any create, update, delete, or import."""
    st.session_state["data_version"] = st.session_state.get("data_version", 0) + 1


def data_version() -> int:
    return int(st.session_state.get("data_version", 0))


@st.cache_data(ttl=15, show_spinner=False)
def cached_health(base_url: str, _version: int) -> dict[str, Any]:
    return _plain_get(base_url, f"{API_PREFIX}/health")


@st.cache_data(ttl=15, show_spinner=False)
def cached_analytics(base_url: str, _version: int) -> dict[str, Any]:
    return _plain_get(base_url, f"{API_PREFIX}/analytics/summary")


@st.cache_data(ttl=15, show_spinner=False)
def cached_courses(base_url: str, _version: int) -> list[str]:
    return _plain_get(base_url, f"{API_PREFIX}/students/courses")


@st.cache_data(ttl=15, show_spinner=False)
def cached_all_students(base_url: str, _version: int) -> list[dict[str, Any]]:
    payload = _plain_get(base_url, f"{API_PREFIX}/students", params={"page": 1, "limit": 200})
    return list(payload.get("items", []))


def _plain_get(base_url: str, path: str, *, params: dict[str, Any] | None = None) -> Any:
    """Cached helper that avoids mutating session_state inside cache_data."""
    session = get_http_session()
    response = session.get(f"{base_url.rstrip('/')}{path}", params=params, timeout=10.0)
    response.raise_for_status()
    return response.json()


def fetch_health() -> tuple[bool, dict[str, Any] | None, str | None]:
    try:
        data = api_request("GET", f"{API_PREFIX}/health", timeout=4.0)
        return True, data, None
    except ApiError as exc:
        return False, None, exc.message


def fetch_analytics() -> dict[str, Any]:
    return api_request("GET", f"{API_PREFIX}/analytics/summary")


def fetch_courses() -> list[str]:
    return list(api_request("GET", f"{API_PREFIX}/students/courses"))


def fetch_students(
    *,
    search: str | None = None,
    course: str | None = None,
    grade: str | None = None,
    min_marks: int | None = None,
    max_marks: int | None = None,
    sort_by: str = "id",
    order: str = "asc",
    page: int = 1,
    limit: int = 10,
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "sort_by": sort_by,
        "order": order,
        "page": page,
        "limit": limit,
    }
    if search:
        params["search"] = search
    if course:
        params["course"] = course
    if grade:
        params["grade"] = grade
    if min_marks is not None:
        params["min_marks"] = min_marks
    if max_marks is not None:
        params["max_marks"] = max_marks
    return api_request("GET", f"{API_PREFIX}/students", params=params)


def fetch_next_id() -> str:
    data = api_request("GET", f"{API_PREFIX}/students/next-id")
    return str(data["next_id"])


def create_student(payload: dict[str, Any]) -> dict[str, Any]:
    result = api_request("POST", f"{API_PREFIX}/students", json_body=payload)
    bump_data_version()
    return result


def update_student(student_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    result = api_request("PATCH", f"{API_PREFIX}/students/{student_id}", json_body=payload)
    bump_data_version()
    return result


def delete_student(student_id: str) -> dict[str, Any]:
    result = api_request("DELETE", f"{API_PREFIX}/students/{student_id}")
    bump_data_version()
    return result


def import_students_csv(filename: str, content: bytes, *, dry_run: bool) -> dict[str, Any]:
    result = api_request(
        "POST",
        f"{API_PREFIX}/students/import/csv",
        params={"dry_run": str(dry_run).lower()},
        files={"file": (filename, content, "text/csv")},
        timeout=20.0,
    )
    if not dry_run:
        bump_data_version()
    return result
