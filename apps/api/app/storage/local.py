import asyncio
import hashlib
import os
import re
import unicodedata
from collections.abc import AsyncIterator
from pathlib import Path, PurePath

from app.core.exceptions import InvalidFilenameError, StoredFileMissingError

SAFE_FILENAME = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(filename: str) -> str:
    basename = PurePath(filename.replace("\\", "/")).name
    if not basename or basename in {".", ".."} or basename != filename.replace("\\", "/"):
        raise InvalidFilenameError
    normalized = unicodedata.normalize("NFKD", basename).encode("ascii", "ignore").decode()
    sanitized = SAFE_FILENAME.sub("-", normalized).strip(" .-_")
    if not sanitized:
        raise InvalidFilenameError
    stem, suffix = os.path.splitext(sanitized)
    return f"{stem[:180]}{suffix[:20].lower()}"


class LocalFileStorage:
    def __init__(self, base_directory: Path) -> None:
        self._base = base_directory.resolve()
        self._base.mkdir(parents=True, exist_ok=True)

    def _resolve(self, relative_path: str) -> Path:
        candidate = (self._base / relative_path).resolve()
        if candidate == self._base or self._base not in candidate.parents:
            raise InvalidFilenameError
        return candidate

    async def save(
        self,
        relative_path: str,
        chunks: AsyncIterator[bytes],
    ) -> tuple[int, str]:
        target = self._resolve(relative_path)
        await asyncio.to_thread(target.parent.mkdir, parents=True, exist_ok=True)
        digest = hashlib.sha256()
        size = 0
        try:
            with target.open("xb") as destination:
                async for chunk in chunks:
                    destination.write(chunk)
                    digest.update(chunk)
                    size += len(chunk)
        except Exception:
            if target.exists():
                await asyncio.to_thread(target.unlink)
            raise
        return size, digest.hexdigest()

    def open(self, relative_path: str) -> Path:
        path = self._resolve(relative_path)
        if not path.is_file():
            raise StoredFileMissingError
        return path

    async def delete(self, relative_path: str) -> None:
        path = self._resolve(relative_path)
        if path.exists():
            await asyncio.to_thread(path.unlink)
            parent = path.parent
            while parent != self._base:
                try:
                    await asyncio.to_thread(parent.rmdir)
                except OSError:
                    break
                parent = parent.parent

    def exists(self, relative_path: str) -> bool:
        return self._resolve(relative_path).is_file()

    def get_size(self, relative_path: str) -> int:
        return self.open(relative_path).stat().st_size
