"""
Firebase Realtime Database REST API client.
All paths are relative to the database root; credentials come from environment variables.
"""
from __future__ import annotations

import os
import uuid
from typing import Any, Optional

import requests

_session = requests.Session()


def _base_url() -> str:
    url = os.getenv("FIREBASE_DATABASE_URL", "").rstrip("/")
    if not url:
        raise RuntimeError("FIREBASE_DATABASE_URL is not set")
    return url


def _api_key() -> str:
    key = os.getenv("FIREBASE_API_KEY", "")
    if not key:
        raise RuntimeError("FIREBASE_API_KEY is not set")
    return key


def _json_path(path: str) -> str:
    path = path.strip("/")
    return f"{_base_url()}/{path}.json"


def get(path: str, query: Optional[dict] = None) -> Any:
    params: dict = {"key": _api_key()}
    if query:
        params.update(query)
    r = _session.get(_json_path(path), params=params, timeout=30)
    if r.status_code >= 400:
        raise RuntimeError(f"Firebase GET failed: {r.status_code} {r.text}")
    if r.text == "null" or not r.text:
        return None
    return r.json()


def put(path: str, data: Any) -> Any:
    r = _session.put(
        _json_path(path), params={"key": _api_key()}, json=data, timeout=30
    )
    if r.status_code >= 400:
        raise RuntimeError(f"Firebase PUT failed: {r.status_code} {r.text}")
    return r.json() if r.text else None


def patch(path: str, data: dict) -> Any:
    r = _session.patch(
        _json_path(path), params={"key": _api_key()}, json=data, timeout=30
    )
    if r.status_code >= 400:
        raise RuntimeError(f"Firebase PATCH failed: {r.status_code} {r.text}")
    return r.json() if r.text else None


def delete(path: str) -> None:
    r = _session.delete(_json_path(path), params={"key": _api_key()}, timeout=30)
    if r.status_code >= 400:
        raise RuntimeError(f"Firebase DELETE failed: {r.status_code} {r.text}")


def push(path: str, data: dict) -> str:
    """POST to create child with auto-generated key; returns new key."""
    r = _session.post(
        _json_path(path), params={"key": _api_key()}, json=data, timeout=30
    )
    if r.status_code >= 400:
        raise RuntimeError(f"Firebase POST failed: {r.status_code} {r.text}")
    body = r.json()
    return body.get("name", "")


def encode_email_key(email: str) -> str:
    """Safe key segment for Firebase paths (no . # $ [ ])."""
    return (
        email.lower()
        .strip()
        .replace("@", "_at_")
        .replace(".", "_dot_")
        .replace("#", "_")
        .replace("$", "_")
        .replace("[", "_")
        .replace("]", "_")
    )


def generate_id(prefix: str = "") -> str:
    return f"{prefix}{uuid.uuid4().hex[:12].upper()}" if prefix else uuid.uuid4().hex[:16]
