"""Bounded local reads from explicitly selected workspaces. No model access."""
from contextlib import ExitStack, contextmanager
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


def _version(info, root):
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or info.st_dev != root[0] or info.st_size > MAX_BYTES):
        raise BoundaryError("Expected a small regular project file with one link")
    return (*_identity(info), info.st_mtime_ns, info.st_ctime_ns, info.st_size)


@contextmanager
def _parent(root, parts, expected_root):
    """Keep the validated parent directory open for descriptor-relative operations."""
    try:
        with ExitStack() as stack:
            fd = _directory(stack, None, "/")
            for name in root.parts[1:]:
                fd = _directory(stack, fd, name)
            base = _identity(os.fstat(fd))
            if expected_root is not None and base != expected_root:
                raise BoundaryError("Workspace changed")
            for name in parts[:-1]:
                fd = _directory(stack, fd, name)
                if os.fstat(fd).st_dev != base[0]:
                    raise BoundaryError("Cross-device directory")
            yield fd, base
    except OSError:
        raise BoundaryError("Workspace or target unavailable") from None


def _inspect(root, relative=None, expected_root=None):
    parts = _parts(relative) if relative is not None else []
    with _parent(root, parts, expected_root) as (fd, base):
        if not parts:
            return base, None
        info = os.stat(parts[-1], dir_fd=fd, follow_symlinks=False)
        return base, _version(info, base)


def _read_checked(root, relative, identity, expected):
    parts = _parts(relative)
    with _parent(root, parts, identity) as (parent, _):
        info = os.stat(parts[-1], dir_fd=parent, follow_symlinks=False)
        if _version(info, identity) != expected:
            raise BoundaryError("Target changed since preview")
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY
        fd = os.open(parts[-1], flags, dir_fd=parent)
        try:
            if _version(os.fstat(fd), identity) != expected:
                raise BoundaryError("Opened file differs from preview")
            data = bytearray()
            # One extra byte detects growth. Short reads are not necessarily EOF.
            while len(data) <= expected[-1]:
                chunk = os.read(fd, min(16384, expected[-1] + 1 - len(data)))
                if not chunk:
                    break
                data.extend(chunk)
            if len(data) != expected[-1] or _version(os.fstat(fd), identity) != expected:
                raise BoundaryError("File changed during read")
            # A directory may have moved while its descriptor remained valid.
            if _inspect(root, relative, identity)[1] != expected:
                raise BoundaryError("Target path changed during read")
        finally:
            os.close(fd)
    return decode_text(bytes(data))


def decode_text(data: bytes) -> str:
    """Reject unsupported encodings and control characters before returning text."""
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

    def _consume(self, preview, decision):
        with self._lock:
            pending, self._pending = self._pending, None
        if pending is None or pending[0] is not preview or decision is not Decision.APPROVE_ONCE:
            raise BoundaryError("Local approval absent or expired")
        _, relative, expected = pending
        if preview != LocalPreview(self._root, relative, expected[-1]):
            raise BoundaryError("Preview changed")
        return relative, expected

    def confirm_local(self, preview, *, decision=Decision.DENY):
        """Consume one preview for a metadata-only check."""
        try:
            relative, expected = self._consume(preview, decision)
            _, version = _inspect(self._root, relative, self._identity)
        except BoundaryError:
            return False
        return version == expected

    def read_local(self, preview: LocalPreview, *, decision=Decision.DENY) -> str:
        """Consume a fresh local decision, returning verified text to the caller only."""
        relative, expected = self._consume(preview, decision)
        return _read_checked(self._root, relative, self._identity, expected)
