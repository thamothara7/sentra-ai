"""Content-addressed raw document store with hash verification."""

import hashlib
import os
import stat
import uuid
from pathlib import Path


class BlobStore:
    """Stores raw document bytes addressed by SHA-256 hash without overwriting."""

    def __init__(self, root_dir: Path) -> None:
        self._root = root_dir.resolve()
        self._root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def compute_sha256(raw_bytes: bytes) -> str:
        return hashlib.sha256(raw_bytes).hexdigest()

    def write_bytes(self, raw_bytes: bytes, content_sha256: str) -> str:
        """Persist raw bytes under `<prefix>/<sha256>.bin` with read-only permissions."""
        if len(content_sha256) != 64 or any(c not in "0123456789abcdef" for c in content_sha256):
            raise ValueError("Invalid SHA-256 digest")
        relpath = Path(content_sha256[:2]) / f"{content_sha256}.bin"
        target = (self._root / relpath).resolve()
        if self._root not in target.parents:
            raise ValueError("Resolved blob path escaped store root")

        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            tmp_path = target.with_name(f".{content_sha256}.{uuid.uuid4().hex[:8]}.tmp")
            try:
                tmp_path.write_bytes(raw_bytes)
                os.chmod(tmp_path, stat.S_IRUSR)
                tmp_path.replace(target)
            finally:
                tmp_path.unlink(missing_ok=True)
        return relpath.as_posix()

    def read_bytes(self, relpath: str) -> bytes:
        target = (self._root / relpath).resolve()
        if self._root not in target.parents or not target.is_file():
            raise FileNotFoundError(f"Raw artifact not found: {relpath}")
        return target.read_bytes()
