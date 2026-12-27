"""Metadata-only workspace preflight. No file contents, model calls or CLI access."""
from contextlib import ExitStack
from dataclasses import dataclass
import os
from pathlib import Path
import re
import stat
from threading import Lock

from .permissions import Decision

MAX_BYTES = 128 * 1024
_DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
_TEXT_SUFFIXES = {".py", ".md", ".txt", ".c", ".h", ".cpp", ".js", ".ts", ".v", ".sv"}
_PRIVATE = re.compile(r"(?:^|[._ -])(?:secrets?|credentials?|passwords?|tokens?|api[-_ ]?keys?|id_rsa|id_ed25519|private[-_ ]?key)(?:[._ -]|$)", re.I)


class BoundaryError(ValueError):
    """The target is outside the supported workspace policy."""


@dataclass(frozen=True, slots=True)
class LocalPreview:
    root: Path
    relative: str
    size: int


def _parts(relative):
    if type(relative) is not str:
        raise BoundaryError("Expected a project-relative path")
    parts = relative.split("/")
    for part in parts:
        if (not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_. -]*", part)
                or part.endswith((" ", ".")) or _PRIVATE.search(part)):
            raise BoundaryError("Unsupported or sensitive path")
    if Path(parts[-1]).suffix.lower() not in _TEXT_SUFFIXES:
        raise BoundaryError("Unsupported file type")
    return parts


def _directory(stack, parent, name):
    fd = os.open(name, _DIRECTORY, dir_fd=parent)
    stack.callback(os.close, fd)
    return fd


def _identity(info):
    return info.st_dev, info.st_ino


def _inspect(root, relative=None, expected_root=None):
    """Walk from / without following aliases. Only directories are opened."""
    parts = _parts(relative) if relative is not None else None
    try:
        with ExitStack() as stack:
            fd = _directory(stack, None, "/")
            for name in root.parts[1:]:
                fd = _directory(stack, fd, name)
            base = _identity(os.fstat(fd))
            if expected_root is not None and base != expected_root:
                raise BoundaryError("Workspace changed")
            if parts is None:
                return base, None
            for name in parts[:-1]:
                fd = _directory(stack, fd, name)
                if os.fstat(fd).st_dev != base[0]:
                    raise BoundaryError("Cross-device directory")
            info = os.stat(parts[-1], dir_fd=fd, follow_symlinks=False)
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or info.st_dev != base[0] or info.st_size > MAX_BYTES):
                raise BoundaryError("Expected a small regular project file with one link")
            return base, (*_identity(info), info.st_mtime_ns, info.st_ctime_ns, info.st_size)
    except OSError:
        raise BoundaryError("Workspace or target unavailable") from None


def decode_text(data: bytes) -> str:
    """Check bounded bytes supplied by a future reader. Never open a file here."""
    if type(data) is not bytes or len(data) > MAX_BYTES:
        raise BoundaryError("Unsupported content size or type")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise BoundaryError("Expected UTF-8 text") from None
    if any(not c.isprintable() and c not in "\t\r\n" for c in text):
        raise BoundaryError("Unsupported control characters")
    return text


class Workspace:
    """One explicitly supplied root and one pending local preview per session."""

    def __init__(self, root: Path):
        root = Path(root)
        if root.anchor != "/" or root == Path("/") or ".." in root.parts:
            raise BoundaryError("Select an absolute project directory")
        self._root = root
        self._identity, _ = _inspect(root)
        self._pending = None
        self._lock = Lock()

    def preview(self, relative: str) -> LocalPreview:
        with self._lock:
            self._pending = None
            if relative is None:
                raise BoundaryError("Missing target")
            _, version = _inspect(self._root, relative, self._identity)
            preview = LocalPreview(self._root, relative, version[-1])
            self._pending = (preview, relative, version)
            return preview

    def confirm_local(self, preview, *, decision=Decision.DENY):
        """Consume one preview. Success is a metadata check, never a read or share grant."""
        with self._lock:
            pending, self._pending = self._pending, None
        if pending is None or pending[0] is not preview or decision is not Decision.APPROVE_ONCE:
            return False
        _, relative, expected = pending
        if preview != LocalPreview(self._root, relative, expected[-1]):
            return False
        try:
            _, version = _inspect(self._root, relative, self._identity)
        except BoundaryError:
            return False
        return version == expected
