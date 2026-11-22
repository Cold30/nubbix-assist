"""Two deterministic chunkers, independent of embeddings or external services.

Structure-aware v2 supports ATX Markdown headings outside fenced code. It never
splits a section body, including its paragraphs, lists and conditional rules.
"""

from dataclasses import dataclass
import json
import re

from .models import Chunk, Document, digest


STRATEGY_VERSION = "2"


@dataclass(frozen=True)
class Section:
    start: int
    end: int
    path: tuple[str, ...]


def sections(document: Document) -> list[Section]:
    text = document.text
    result: list[Section] = []
    stack: list[tuple[int, str]] = []
    start = 0
    offset = 0
    has_body = False
    fence: str | None = None
    fence_size = 0
    # Only LF is a Markdown line boundary; Unicode separators remain content.
    for line in re.findall(r"[^\n]*\n|[^\n]+$", text):
        stripped = line.strip()
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if fence is not None:
            if (marker and marker[1][0] == fence
                    and len(marker[1]) >= fence_size and not marker[2].strip()):
                fence = None
            has_body = True
            offset += len(line)
            continue
        if marker and not (marker[1][0] == "`" and "`" in marker[2]):
            fence, fence_size = marker[1][0], len(marker[1])
            has_body = True
            offset += len(line)
            continue
        heading = re.fullmatch(r" {0,3}(#{1,6})(?:[ \t]+(.*))?", line.removesuffix("\n"))
        if heading:
            level = len(heading[1])
            # Only ancestors accompany the first body. Empty sibling sections
            # retain their own path instead of being attributed to the next one.
            if has_body or (stack and level <= stack[-1][0]):
                result.append(Section(start, offset, tuple(t for _, t in stack)))
                start, has_body = offset, False
            title = re.sub(r"(?:^|[ \t]+)#+[ \t]*$", "", heading[2] or "").strip()
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, title))
        elif stripped:
            has_body = True
        offset += len(line)
    if text[start:].strip():
        result.append(Section(start, len(text), tuple(t for _, t in stack)))
    return result


def _chunk(document: Document, strategy: str, parameters: tuple[tuple[str, int], ...],
           ordinal: int, start: int, end: int, all_sections: list[Section]) -> Chunk:
    paths = tuple(dict.fromkeys(s.path for s in all_sections
                              if s.start < end and start < s.end and s.path))
    identity = json.dumps([document.document_id, strategy, STRATEGY_VERSION, parameters,
                           ordinal, start, end], ensure_ascii=False, separators=(",", ":"))
    return Chunk(
        chunk_id="chk_" + digest(identity), document_id=document.document_id,
        source=document.source, domain=document.domain, document_hash=document.content_hash,
        strategy=strategy, strategy_version=STRATEGY_VERSION, parameters=parameters, ordinal=ordinal,
        start_char=start, end_char=end, start_line=document.text.count("\n", 0, start) + 1,
        end_line=document.text.count("\n", 0, end - 1) + 1,
        heading_paths=paths, text=document.text[start:end],
    )


def fixed_size(document: Document, *, size_words: int = 80,
               overlap_words: int = 16) -> list[Chunk]:
    """Windows of whitespace-delimited words; final window may be shorter.

    Words are not model tokens. Exact whitespace inside each span is preserved.
    """
    if (type(size_words) is not int or type(overlap_words) is not int
            or size_words <= 0 or not 0 <= overlap_words < size_words):
        raise ValueError("require integer size > 0 and 0 <= overlap < size")
    words = list(re.finditer(r"\S+", document.text))
    result: list[Chunk] = []
    all_sections = sections(document)
    parameters = (("size_words", size_words), ("overlap_words", overlap_words))
    for index in range(0, len(words), size_words - overlap_words):
        end = min(index + size_words, len(words))
        result.append(_chunk(document, "fixed_size", parameters, len(result),
                             words[index].start(), words[end - 1].end(), all_sections))
        if end == len(words):
            break
    return result


def structure_aware(document: Document) -> list[Chunk]:
    """One complete body per heading path, with no artificial size threshold."""
    all_sections = sections(document)
    return [_chunk(document, "structure_aware", (), i, s.start, s.end, all_sections)
            for i, s in enumerate(all_sections)]
