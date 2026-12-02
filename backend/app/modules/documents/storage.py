"""File validation, EXIF stripping, and storage backend adapters for B15 (D07 §6)."""

from __future__ import annotations

import hashlib
from io import BytesIO
from pathlib import Path
from typing import Protocol
from urllib.parse import quote

import httpx
from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import get_settings
from app.core.errors import AppError, ErrorCode

MAX_PIXEL_COUNT = 40_000_000
DOCUMENTS_BUCKET = "equb-documents"
AVATARS_BUCKET = "equb-avatars"


class StorageBackend(Protocol):
    async def upload_bytes(
        self, bucket: str, path: str, data: bytes, content_type: str
    ) -> None: ...

    async def create_signed_url(self, bucket: str, path: str, expires_in: int = 60) -> str: ...

    async def delete_object(self, bucket: str, path: str) -> None: ...

    async def download_bytes(self, bucket: str, path: str) -> bytes: ...


class InMemoryStorageBackend:
    """In-memory object store for local development and automated tests."""

    def __init__(self) -> None:
        self._objects: dict[tuple[str, str], tuple[bytes, str]] = {}

    async def upload_bytes(self, bucket: str, path: str, data: bytes, content_type: str) -> None:
        self._objects[(bucket, path)] = (data, content_type)

    async def create_signed_url(self, bucket: str, path: str, expires_in: int = 60) -> str:
        payload = self._objects.get((bucket, path))
        sig_input = f"{bucket}/{path}:{len(payload[0]) if payload else 0}".encode()
        token = hashlib.sha256(sig_input).hexdigest()[:24]
        return f"https://storage.local/{bucket}/{quote(path)}?token={token}&expires_in={expires_in}"

    async def delete_object(self, bucket: str, path: str) -> None:
        self._objects.pop((bucket, path), None)

    async def download_bytes(self, bucket: str, path: str) -> bytes:
        entry = self._objects.get((bucket, path))
        if entry is None:
            raise AppError(ErrorCode.NOT_FOUND, message="Stored file not found.")
        return entry[0]


default_memory_storage = InMemoryStorageBackend()


class SupabaseStorageBackend:
    """HTTP adapter for Supabase Storage using the service-role key (server-side proxy)."""

    def __init__(self, supabase_url: str, service_role_key: str) -> None:
        self._base = supabase_url.rstrip("/")
        self._headers = {
            "Authorization": f"Bearer {service_role_key}",
            "apikey": service_role_key,
        }

    async def upload_bytes(self, bucket: str, path: str, data: bytes, content_type: str) -> None:
        url = f"{self._base}/storage/v1/object/{bucket}/{path}"
        headers = {**self._headers, "Content-Type": content_type, "x-upsert": "true"}
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(url, content=data, headers=headers)
            resp.raise_for_status()

    async def create_signed_url(self, bucket: str, path: str, expires_in: int = 60) -> str:
        url = f"{self._base}/storage/v1/object/sign/{bucket}/{path}"
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, json={"expiresIn": expires_in}, headers=self._headers)
            resp.raise_for_status()
            signed_path = resp.json().get("signedURL") or resp.json().get("signedUrl", "")
        if signed_path.startswith("http"):
            return str(signed_path)
        if signed_path.startswith("/storage/v1"):
            return f"{self._base}{signed_path}"
        return f"{self._base}/storage/v1{signed_path}"

    async def delete_object(self, bucket: str, path: str) -> None:
        url = f"{self._base}/storage/v1/object/{bucket}/{path}"
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.delete(url, headers=self._headers)
            if resp.status_code not in (200, 204, 404):
                resp.raise_for_status()

    async def download_bytes(self, bucket: str, path: str) -> bytes:
        url = f"{self._base}/storage/v1/object/{bucket}/{path}"
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(url, headers=self._headers)
            if resp.status_code == 404:
                raise AppError(ErrorCode.NOT_FOUND, message="Stored file not found.")
            resp.raise_for_status()
            return resp.content


def get_storage_backend() -> StorageBackend:
    """Resolve active storage backend from environment settings."""
    settings = get_settings()
    key = settings.supabase_service_role_key.get_secret_value()
    url = settings.supabase_url.strip()
    if (
        not url
        or not key
        or url.startswith("http://localhost")
        or url.startswith("https://example")
        or key.startswith("test-")
    ):
        return default_memory_storage
    return SupabaseStorageBackend(url, key)


def detect_mime_from_magic(raw: bytes, *, allow_pdf: bool = True) -> tuple[str, str]:
    """Detect allowed file type strictly by inspecting magic bytes (D07 §6)."""
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", "jpg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", "png"
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp", "webp"
    if allow_pdf and raw.startswith(b"%PDF-"):
        return "application/pdf", "pdf"
    raise AppError(ErrorCode.FILE_TYPE_NOT_ALLOWED)


def sanitize_filename(filename: str | None) -> str | None:
    if not filename:
        return None
    cleaned = Path(filename.replace("\\", "/")).name.strip()
    return cleaned[:200] if cleaned else None


def _reencode_image(raw: bytes, mime: str) -> bytes:
    """Decode image, guard against pixel floods, and re-encode without EXIF/metadata."""
    try:
        with Image.open(BytesIO(raw)) as opened:
            opened.verify()
        with Image.open(BytesIO(raw)) as img:
            if img.width * img.height > MAX_PIXEL_COUNT:
                raise AppError(
                    ErrorCode.FILE_TOO_LARGE,
                    message="Image dimensions exceed safety limit.",
                )
            transposed = ImageOps.exif_transpose(img)
            out = BytesIO()
            if mime == "image/jpeg":
                clean = transposed.convert("RGB")
                clean.save(out, format="JPEG", quality=90, optimize=True)
            elif mime == "image/png":
                mode = "RGBA" if transposed.mode in ("RGBA", "LA", "P") else "RGB"
                clean = transposed.convert(mode)
                clean.save(out, format="PNG", optimize=True)
            else:
                mode = "RGBA" if transposed.mode in ("RGBA", "LA", "P") else "RGB"
                clean = transposed.convert(mode)
                clean.save(out, format="WEBP", quality=90)
            return out.getvalue()
    except AppError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise AppError(
            ErrorCode.FILE_TYPE_NOT_ALLOWED,
            message="Corrupted or unsupported image payload.",
        ) from exc


def sanitize_and_validate_upload(
    raw: bytes,
    *,
    max_bytes: int,
    allow_pdf: bool = True,
) -> tuple[bytes, str, str, str]:
    """Validate upload size & magic bytes, strip image EXIF, and return (clean, mime, ext, sha)."""
    if not raw:
        raise AppError(ErrorCode.VALIDATION_ERROR, message="Uploaded file is empty.")
    if len(raw) > max_bytes:
        raise AppError(ErrorCode.FILE_TOO_LARGE)
    mime, ext = detect_mime_from_magic(raw, allow_pdf=allow_pdf)
    clean_bytes = raw if mime == "application/pdf" else _reencode_image(raw, mime)
    if len(clean_bytes) > max_bytes:
        raise AppError(ErrorCode.FILE_TOO_LARGE)
    digest = hashlib.sha256(clean_bytes).hexdigest()
    return clean_bytes, mime, ext, digest
