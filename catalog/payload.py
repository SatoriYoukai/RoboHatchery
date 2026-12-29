"""Verify and export opaque artifact bytes. No model or archive loaders here.

Cards and existing paths are untrusted. Use a checkout and an output directory
whose parent directories cannot be concurrently replaced by other users.
"""

import hashlib
from http.client import HTTPException, HTTPSConnection
import os
from pathlib import Path
import re
import stat
from tempfile import TemporaryDirectory
from typing import BinaryIO


MAX_BYTES = 100 * 1024**2
MAX_TOTAL = 1024**3
MAX_FILES = 1024
_CHUNK = 1024**2
_HOST = "raw.githubusercontent.com"
_SUFFIXES = {".npz", ".safetensors", ".parquet", ".jsonl", ".csv", ".onnx"}
_FIELDS = {"path", "sha256", "bytes"}
_DEVICE = re.compile(r"con|prn|aux|nul|com[0-9]|lpt[0-9]", re.IGNORECASE)


def _parts(path: str) -> list[str]:
    if not isinstance(path, str) or len(path) > 1024:
        raise ValueError("invalid artifact path")
    parts = path.split("/")
    for name in parts:
        if (not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,254}", name)
                or name.endswith(".") or _DEVICE.fullmatch(name.split(".")[0])):
            raise ValueError(f"unsafe artifact path: {path!r}")
    return parts


def validate_artifact(item: dict) -> None:
    """Check card syntax without touching the network or filesystem."""
    if not isinstance(item, dict) or item.keys() not in (_FIELDS, _FIELDS | {"url"}):
        raise ValueError("expected path, bytes, sha256 and optionally url")
    if type(item["bytes"]) is not int or not 1 <= item["bytes"] <= MAX_BYTES:
        raise ValueError(f"artifact bytes must be an integer in 1..{MAX_BYTES}")
    if not isinstance(item["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", item["sha256"]):
        raise ValueError("expected a lowercase SHA-256 digest")
    parts = _parts(item["path"])
    if Path(parts[-1]).suffix not in _SUFFIXES:
        raise ValueError(f"unsupported artifact suffix: {parts[-1]}")
    if "url" not in item:
        if parts[:2] != ["catalog", "assets"]:
            raise ValueError("local artifacts must be under catalog/assets/")
        return
    url = item["url"]
    prefix = f"https://{_HOST}/"
    if len(parts) != 1 or not isinstance(url, str) or not url.startswith(prefix):
        raise ValueError("remote artifacts require a basename and a raw GitHub HTTPS URL")
    remote = _parts(url[len(prefix):])
    if (len(remote) < 4 or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}", remote[0])
            or not re.fullmatch(r"[0-9a-f]{40}", remote[2]) or remote[-1] != parts[0]):
        raise ValueError("URL must pin a full commit and end in the artifact basename")


def _linked(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _directory(path: Path, *, create: bool = False) -> None:
    # Check from the anchor down so that mkdir never follows an existing link.
    path = path.absolute()
    for directory in (*reversed(path.parents), path):
        try:
            info = directory.lstat()
        except FileNotFoundError:
            if not create:
                raise
            directory.mkdir()
            info = directory.lstat()
        if _linked(info) or not stat.S_ISDIR(info.st_mode):
            raise ValueError(f"unsafe directory: {directory}")


def _stream(source: BinaryIO, item: dict, target: BinaryIO | None) -> None:
    digest = hashlib.sha256()
    left = item["bytes"]
    while left:
        block = source.read(min(left, _CHUNK))
        if not block:
            raise ValueError(f"too few bytes: {item['path']}")
        left -= len(block)
        digest.update(block)
        if target is not None:
            target.write(block)
    if source.read(1):
        raise ValueError(f"too many bytes: {item['path']}")
    if digest.hexdigest() != item["sha256"]:
        raise ValueError(f"SHA-256 mismatch: {item['path']}")


def _local(path: Path, item: dict, target: BinaryIO | None) -> None:
    _directory(path.parent)
    info = path.lstat()
    if _linked(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError(f"expected a regular file without links: {path}")
    if info.st_size != item["bytes"]:
        raise ValueError(f"wrong byte count: {path}")
    with path.open("rb") as source:
        if not os.path.samestat(info, os.fstat(source.fileno())):
            raise ValueError(f"file changed while opening: {path}")
        _stream(source, item, target)


def verify(path: Path, item: dict) -> None:
    """Stream a local file and reject any mismatch with its card."""
    validate_artifact(item)
    try:
        _local(path, item, None)
    except OSError as exc:
        raise ValueError(f"cannot verify {path}: {exc}") from exc


def _download(item: dict, target: BinaryIO) -> None:
    # A direct connection to a constant host, with no redirect handler.
    connection = HTTPSConnection(_HOST, timeout=30)
    try:
        connection.request("GET", item["url"].removeprefix(f"https://{_HOST}"))
        with connection.getresponse() as response:
            if response.status != 200:
                raise ValueError(f"expected HTTP 200, got {response.status}")
            if response.length is not None and response.length != item["bytes"]:
                raise ValueError("wrong HTTP response byte count")
            _stream(response, item, target)
    finally:
        connection.close()


def fetch(root: Path, items: list[dict], out: Path, remote: bool = False) -> list[str]:
    """Stage all new files before publication. Never overwrite existing files."""
    if not isinstance(items, list) or len(items) > MAX_FILES:
        raise ValueError(f"expected at most {MAX_FILES} artifacts")
    files = {}
    for item in items:
        validate_artifact(item)
        files[Path(item["path"]).name] = item
    if len({name.casefold() for name in files}) != len(items):
        raise ValueError("duplicate artifact basename")
    if sum(item["bytes"] for item in items) > MAX_TOTAL:
        raise ValueError("artifact batch exceeds 1 GiB")

    try:
        _directory(out, create=True)
        pending = {}
        for name, item in files.items():
            try:
                (out / name).lstat()
            except FileNotFoundError:
                if "url" in item and remote is not True:
                    raise ValueError(f"pass --remote to download {name}")
                pending[name] = item
            else:
                verify(out / name, item)
        if not pending:
            return list(files)
        with TemporaryDirectory(dir=out) as staging:
            for name, item in pending.items():
                with (Path(staging) / name).open("xb") as target:
                    if "url" in item:
                        _download(item, target)
                    else:
                        _local(root / item["path"], item, target)
            for name in pending:
                # Atomic no-clobber publication, even if another fetch won a race.
                path = Path(staging) / name
                if os.name == "nt":
                    path.rename(out / name)
                else:
                    os.link(path, out / name)
                    path.unlink()
        return list(files)
    except (OSError, HTTPException) as exc:
        raise ValueError(f"artifact fetch failed: {exc}") from exc
