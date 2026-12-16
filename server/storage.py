"""Append rows to Google Sheets, falling back to local CSV like the original app."""

import csv
import hashlib
import json
import logging
import os
import threading
import tomllib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import google.auth
import urllib3
from google.auth.transport.urllib3 import AuthorizedHttp
from google.oauth2 import service_account

log = logging.getLogger("storage")
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
OUTPUT_DIR = Path(os.environ.get("OUTPUT_DIR", "output"))
_lock = threading.Lock()
_http: AuthorizedHttp | None = None
_http_lock = threading.Lock()
_key_digest: bytes | None = None
_KEY_DIR = Path(os.environ.get("SECRETS_FILE", "config/credentials.toml")).parent / "gcp"


def get_timestamp() -> str:
    return datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")


def _load_secrets() -> dict:
    """Read config/credentials.toml (same format as the old Streamlit
    secrets.toml) if present, else env vars."""
    path = Path(os.environ.get("SECRETS_FILE", "config/credentials.toml"))
    if not path.is_file() and "SECRETS_FILE" not in os.environ:
        path = Path(".streamlit/secrets.toml")  # old location, still accepted
    if path.is_file():
        with path.open("rb") as f:
            return tomllib.load(f)
    s: dict = {"spreadsheet": {
        "check_in": os.environ.get("SPREADSHEET_CHECKIN", ""),
        "response": os.environ.get("SPREADSHEET_RESPONSE", ""),
    }}
    if os.environ.get("GCP_SERVICE_ACCOUNT_JSON"):
        s["gcp_service_account"] = json.loads(os.environ["GCP_SERVICE_ACCOUNT_JSON"])
    return s


SECRETS = _load_secrets()


def _read_key() -> bytes | None:
    try:
        files = [p for p in _KEY_DIR.iterdir() if p.suffix.lower() == ".json" and p.is_file()]
    except FileNotFoundError:
        return None
    if len(files) > 1:
        raise ValueError("Multiple JSON keys in gcp directory; keep only one")
    return files[0].read_bytes() if files else None


def _get_http() -> AuthorizedHttp:
    global _http, _key_digest
    with _http_lock:
        raw = _read_key()
        digest = hashlib.sha256(raw).digest() if raw is not None else None
        if _http is not None and digest == _key_digest:
            return _http

        if raw is not None:
            try:
                info = json.loads(raw)
                if info["type"] != "service_account" or info["token_uri"] != "https://oauth2.googleapis.com/token":
                    raise ValueError
                creds = service_account.Credentials.from_service_account_info(info, scopes=SCOPES)
            except Exception:
                # Never include key contents in the CSV fallback log.
                raise ValueError("Invalid Google service account JSON key") from None
        elif _key_digest is not None:
            raise ValueError("Google service account JSON key removed")
        elif info := SECRETS.get("gcp_service_account"):
            creds = service_account.Credentials.from_service_account_info(dict(info), scopes=SCOPES)
        else:
            creds, _ = google.auth.default(scopes=SCOPES)
        _http = AuthorizedHttp(creds, http=urllib3.PoolManager(timeout=urllib3.Timeout(total=15)))
        _key_digest = digest
        return _http


def _append_sheet(spreadsheet_id: str, rows: list) -> None:
    if not spreadsheet_id:
        raise RuntimeError("spreadsheet id not configured")
    url = (
        f"https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet_id}/values/A1:append"
        "?valueInputOption=USER_ENTERED&insertDataOption=INSERT_ROWS"
    )
    r = _get_http().request(
        "POST", url,
        body=json.dumps({"values": rows}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    if r.status >= 300:
        raise RuntimeError(f"Sheets API {r.status}: {r.data[:300]!r}")
    log.info("%s cells appended", json.loads(r.data).get("updates", {}).get("updatedCells"))


def _write_csv(name: str, headers: list, rows: list) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUT_DIR / name
    with _lock:
        new = not path.exists()
        with path.open("a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(headers)
            w.writerows(rows)


def append(kind: str, headers: list, rows: list) -> str:
    """kind is 'check_in' or 'response'. Returns 'sheets' or 'csv'."""
    try:
        _append_sheet(SECRETS["spreadsheet"].get(kind, ""), rows)
        return "sheets"
    except Exception as e:  # noqa: BLE001 - any failure falls back to CSV
        # Also log the rows: on Cloud Run the CSV disk is temporary, but logs are kept.
        log.warning("Sheets append failed (%s); writing %s to CSV: %s", e, kind, json.dumps(rows, ensure_ascii=False))
        _write_csv("checkin.csv" if kind == "check_in" else "survey.csv", headers, rows)
        return "csv"
