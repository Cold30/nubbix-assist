"""Immutable source records. Offsets refer to decoded, newline-normalized text."""

from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import PurePosixPath
import re


def _label(value: str, name: str) -> None:
    if not isinstance(value, str) or not value.strip() or any(ord(c) < 32 for c in value):
        raise ValueError(f"{name} must be nonblank text without control characters")


def _source(value: str) -> None:
    _label(value, "source")
    path = PurePosixPath(value)
    if ("\\" in value or path.is_absolute() or ".." in path.parts
            or ":" in value or path.as_posix() != value or value == "."):
        raise ValueError("source must be a canonical relative POSIX file path")


def digest(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Document:
    source: str
    domain: str
    text: str
    content_hash: str = field(init=False)
    document_id: str = field(init=False)

    def __post_init__(self) -> None:
        _source(self.source)
        _label(self.domain, "domain")
        if not isinstance(self.text, str):
            raise ValueError("text must be a string")
        normalized = self.text.replace("\r\n", "\n").replace("\r", "\n")
        object.__setattr__(self, "text", normalized)
        object.__setattr__(self, "content_hash", digest(normalized))
        object.__setattr__(self, "document_id", "doc_" + digest(
            f"{self.source}\0{self.domain}\0{digest(normalized)}"))


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    document_id: str
    source: str
    domain: str
    document_hash: str
    strategy: str
    strategy_version: str
    parameters: tuple[tuple[str, int], ...]
    ordinal: int
    start_char: int
    end_char: int
    start_line: int
    end_line: int
    heading_paths: tuple[tuple[str, ...], ...]
    text: str

    def __post_init__(self) -> None:
        _source(self.source)
        for name in ("domain", "strategy", "strategy_version"):
            _label(getattr(self, name), name)
        for name, prefix in (("chunk_id", "chk_"), ("document_id", "doc_"),
                             ("document_hash", "")):
            value = getattr(self, name)
            if not isinstance(value, str) or not re.fullmatch(prefix + r"[0-9a-f]{64}", value):
                raise ValueError(f"{name} must contain a full SHA-256 hex digest")
        if (not isinstance(self.text, str) or not self.text.strip() or "\r" in self.text):
            raise ValueError("chunk text must be nonblank and newline-normalized")
        for name in ("ordinal", "start_char", "end_char", "start_line", "end_line"):
            value = getattr(self, name)
            if type(value) is not int or value < (1 if name.endswith("line") else 0):
                raise ValueError(f"{name} has an invalid position")
        if self.end_char - self.start_char != len(self.text):
            raise ValueError("character span must match text length")
        if self.end_line != self.start_line + self.text[:-1].count("\n"):
            raise ValueError("line span must match text lines")
        if (type(self.parameters) is not tuple or any(
                type(pair) is not tuple or len(pair) != 2
                or not isinstance(pair[0], str) or not pair[0].strip()
                or type(pair[1]) is not int for pair in self.parameters)):
            raise ValueError("parameters must be immutable (name, integer) pairs")
        if len({name for name, _ in self.parameters}) != len(self.parameters):
            raise ValueError("parameter names must be unique")
        if (type(self.heading_paths) is not tuple or any(
                type(path) is not tuple or not path
                or any(not isinstance(title, str) for title in path)
                for path in self.heading_paths)):
            raise ValueError("heading_paths must contain immutable tuples of titles")

    @property
    def word_count(self) -> int:
        return len(self.text.split())

    @property
    def context_text(self) -> str:
        """Heading context plus exact source text; prefixes are not source offsets."""
        context = "\n".join(" > ".join(path) for path in self.heading_paths)
        return f"{context}\n\n{self.text}" if context else self.text
