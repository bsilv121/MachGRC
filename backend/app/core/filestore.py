"""Local filesystem object store for imported documents and generated deliverables.

Keys are always ``<org_id>/<kind>/<uuid>_<name>`` so that tenant prefixes can be
verified before any read or delete.
"""

from __future__ import annotations

import re
from pathlib import Path
from uuid import UUID

from app.config import get_settings

_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def _root() -> Path:
    root = Path(get_settings().FILESTORE_DIR).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def safe_name(name: str | None, default: str = "file") -> str:
    base = Path(name or default).name
    cleaned = _SAFE.sub("_", base).strip("._") or default
    return cleaned[:120]


def build_key(org_id: UUID | str, kind: str, object_id: UUID | str, name: str) -> str:
    return f"{org_id}/{kind}/{object_id}_{safe_name(name)}"


def _resolve(key: str) -> Path:
    path = (_root() / key).resolve()
    if _root() not in path.parents:
        raise ValueError("Invalid storage key")
    return path


def key_belongs_to_org(key: str, org_id: UUID | str) -> bool:
    return key.split("/", 1)[0] == str(org_id) and ".." not in key


def save_bytes(key: str, data: bytes) -> str:
    path = _resolve(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return key


def read_bytes(key: str) -> bytes:
    return _resolve(key).read_bytes()


def exists(key: str) -> bool:
    try:
        return _resolve(key).is_file()
    except ValueError:
        return False


def delete(key: str) -> None:
    try:
        path = _resolve(key)
        if path.is_file():
            path.unlink()
    except ValueError:
        return
