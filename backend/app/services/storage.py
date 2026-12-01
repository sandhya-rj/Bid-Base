"""Content-addressed local file store for workspace evidence and exports."""

import hashlib
import re
import uuid
from pathlib import Path

from app.core.config import get_settings


def _sanitize_filename(filename: str) -> str:
    base = Path(filename).name if filename else "upload.bin"
    sanitized = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    return sanitized or "upload.bin"


def save_workspace_file(
    workspace_id: uuid.UUID,
    category: str,
    filename: str,
    data: bytes,
    storage_root: str | None = None,
) -> tuple[str, str, int]:
    """Persist bytes under <storage_root>/<category>/<workspace_id>/<sha16>_<name>."""
    root = Path(storage_root or get_settings().STORAGE_ROOT).resolve()
    sha256_hex = hashlib.sha256(data).hexdigest()
    safe_name = _sanitize_filename(filename)

    target_dir = root / category / str(workspace_id)
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / f"{sha256_hex[:16]}_{safe_name}"
    target_path.write_bytes(data)

    return str(target_path), sha256_hex, len(data)
