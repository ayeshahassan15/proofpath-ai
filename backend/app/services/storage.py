"""File storage for user uploads: local disk (development, Docker volume) or a private Vercel Blob store.

`storage_path` on UserDocument is either a filesystem path or "blob:<pathname>". Blob objects are private
(no public URL); the API streams them to the owner after its own ownership check.
"""

from __future__ import annotations

from pathlib import Path

from app.core.config import get_settings

BLOB_PREFIX = "blob:"


def save(key: str, data: bytes, content_type: str) -> str:
    """Store bytes under `key` (e.g. "<user_id>/<doc_id>.pdf") and return the storage_path to persist."""
    if get_settings().resolved_storage_backend == "blob":
        from vercel.blob import sync as blob

        res = blob.put_blob(f"uploads/{key}", data, access="private", content_type=content_type,
                            add_random_suffix=False)  # key already holds a random UUID
        return BLOB_PREFIX + res.pathname
    path = Path(get_settings().upload_dir) / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return str(path)


def read(storage_path: str) -> bytes:
    if storage_path.startswith(BLOB_PREFIX):
        from vercel.blob import sync as blob

        return bytes(blob.get_blob(storage_path[len(BLOB_PREFIX):], access="private").body)
    return Path(storage_path).read_bytes()


def delete(storage_path: str) -> None:
    try:
        if storage_path.startswith(BLOB_PREFIX):
            from vercel.blob import sync as blob

            blob.delete_blob(storage_path[len(BLOB_PREFIX):])
        else:
            Path(storage_path).unlink(missing_ok=True)
    except Exception:
        from app.core.logging import get_logger

        get_logger(__name__).warning("could not delete stored file")


def suffix(storage_path: str) -> str:
    return Path(storage_path.removeprefix(BLOB_PREFIX)).suffix.lower()
