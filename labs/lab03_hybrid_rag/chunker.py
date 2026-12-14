"""Four document chunking strategies: fixed, recursive, markdown heading, parent-child."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Sequence

DEFAULT_CORPUS_PATH = Path(__file__).with_name("corpus.json")


@dataclass(frozen=True, slots=True)
class Document:
    """Source enterprise document with version and access-control metadata."""

    doc_id: str
    title: str
    tenant_id: str
    acl_roles: tuple[str, ...]
    version: str
    updated_at: str
    content: str


@dataclass(frozen=True, slots=True)
class Chunk:
    """Indexed text segment with structural and authorization metadata."""

    chunk_id: str
    doc_id: str
    title: str
    tenant_id: str
    acl_roles: tuple[str, ...]
    version: str
    updated_at: str
    heading_path: str
    text: str
    strategy: str
    parent_id: str | None = None


def load_corpus(path: Path = DEFAULT_CORPUS_PATH) -> list[Document]:
    """Load corpus documents from JSON."""
    raw_docs = json.loads(path.read_text(encoding="utf-8"))
    return [
        Document(
            doc_id=d["doc_id"],
            title=d["title"],
            tenant_id=d["tenant_id"],
            acl_roles=tuple(d["acl_roles"]),
            version=d["version"],
            updated_at=d["updated_at"],
            content=d["content"],
        )
        for d in raw_docs
    ]


def fixed_chunk(
    doc: Document,
    *,
    chunk_size: int = 160,
    overlap: int = 30,
) -> list[Chunk]:
    """Slice text into fixed character windows with sliding overlap."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be > 0")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must satisfy 0 <= overlap < chunk_size")

    text = doc.content.strip()
    step = chunk_size - overlap
    chunks: list[Chunk] = []
    idx = 0
    for start in range(0, len(text), step):
        part = text[start : start + chunk_size].strip()
        if not part:
            continue
        idx += 1
        chunks.append(
            Chunk(
                chunk_id=f"{doc.doc_id}#fix-{idx}",
                doc_id=doc.doc_id,
                title=doc.title,
                tenant_id=doc.tenant_id,
                acl_roles=doc.acl_roles,
                version=doc.version,
                updated_at=doc.updated_at,
                heading_path=doc.title,
                text=part,
                strategy="fixed",
            )
        )
        if start + chunk_size >= len(text):
            break
    return chunks


def _recursive_split(text: str, max_len: int, separators: Sequence[str]) -> list[str]:
    clean = text.strip()
    if len(clean) <= max_len:
        return [clean] if clean else []
    if not separators:
        return [clean[i : i + max_len] for i in range(0, len(clean), max_len)]

    sep = separators[0]
    rest = separators[1:]
    if sep not in clean:
        return _recursive_split(clean, max_len, rest)

    pieces = clean.split(sep)
    merged: list[str] = []
    buf = ""
    for i, piece in enumerate(pieces):
        token = piece if i == 0 else (sep + piece)
        if not buf:
            buf = token
        elif len(buf) + len(token) <= max_len:
            buf += token
        else:
            if len(buf) > max_len:
                merged.extend(_recursive_split(buf, max_len, rest))
            else:
                merged.append(buf.strip())
            buf = token
    if buf.strip():
        if len(buf) > max_len:
            merged.extend(_recursive_split(buf, max_len, rest))
        else:
            merged.append(buf.strip())
    return [m for m in merged if m]


def recursive_chunk(
    doc: Document,
    *,
    chunk_size: int = 180,
    overlap: int = 24,
    separators: Sequence[str] = ("\n## ", "\n### ", "\n\n", "\n", "。", "；", "，", " "),
) -> list[Chunk]:
    """Split text recursively along natural Markdown/sentence boundaries with tail overlap."""
    raw_parts = _recursive_split(doc.content, chunk_size, separators)
    chunks: list[Chunk] = []
    for idx, part in enumerate(raw_parts, start=1):
        text = part
        if idx > 1 and overlap > 0:
            prev_tail = raw_parts[idx - 2][-overlap:].strip()
            if prev_tail and not text.startswith(prev_tail):
                text = f"{prev_tail}\n{text}"
        chunks.append(
            Chunk(
                chunk_id=f"{doc.doc_id}#rec-{idx}",
                doc_id=doc.doc_id,
                title=doc.title,
                tenant_id=doc.tenant_id,
                acl_roles=doc.acl_roles,
                version=doc.version,
                updated_at=doc.updated_at,
                heading_path=doc.title,
                text=text.strip(),
                strategy="recursive",
            )
        )
    return chunks


def _parse_markdown_sections(doc: Document) -> list[tuple[str, str]]:
    """Return `(heading_path, body_text)` tuples from Markdown `#`/`##`/`###` structure."""
    stack: list[tuple[int, str]] = []
    sections: list[tuple[str, str]] = []
    current_lines: list[str] = []

    def flush() -> None:
        body = "\n".join(current_lines).strip()
        current_lines.clear()
        if not body:
            return
        path = " > ".join(label for _, label in stack) if stack else doc.title
        sections.append((path, body))

    for raw_line in doc.content.splitlines():
        line = raw_line.strip()
        if line.startswith("#"):
            hashes = len(line) - len(line.lstrip("#"))
            heading_text = line[hashes:].strip()
            if 1 <= hashes <= 4 and heading_text:
                flush()
                while stack and stack[-1][0] >= hashes:
                    stack.pop()
                stack.append((hashes, heading_text))
                continue
        if line:
            current_lines.append(line)
    flush()
    return sections or [(doc.title, doc.content.strip())]


def markdown_heading_chunk(doc: Document, *, max_chars: int = 320) -> list[Chunk]:
    """Chunk by Markdown heading sections while preserving hierarchical `heading_path`."""
    sections = _parse_markdown_sections(doc)
    chunks: list[Chunk] = []
    idx = 0
    for heading_path, body in sections:
        sub_parts = _recursive_split(body, max_chars, ("\n\n", "\n", "。", "；", "，"))
        for sub in sub_parts:
            idx += 1
            chunks.append(
                Chunk(
                    chunk_id=f"{doc.doc_id}#md-{idx}",
                    doc_id=doc.doc_id,
                    title=doc.title,
                    tenant_id=doc.tenant_id,
                    acl_roles=doc.acl_roles,
                    version=doc.version,
                    updated_at=doc.updated_at,
                    heading_path=heading_path,
                    text=f"[{heading_path}]\n{sub}",
                    strategy="markdown_heading",
                )
            )
    return chunks


def parent_child_chunk(
    doc: Document,
    *,
    parent_max_chars: int = 360,
    child_size: int = 110,
    child_overlap: int = 20,
) -> tuple[list[Chunk], list[Chunk]]:
    """Create larger parent chunks (for generation context) and smaller linked child chunks (for search)."""
    sections = _parse_markdown_sections(doc)
    parents: list[Chunk] = []
    children: list[Chunk] = []
    p_idx = 0
    c_idx = 0

    for heading_path, body in sections:
        parent_texts = _recursive_split(body, parent_max_chars, ("\n\n", "\n", "。"))
        for p_text in parent_texts:
            p_idx += 1
            parent_id = f"{doc.doc_id}#p{p_idx}"
            parent = Chunk(
                chunk_id=parent_id,
                doc_id=doc.doc_id,
                title=doc.title,
                tenant_id=doc.tenant_id,
                acl_roles=doc.acl_roles,
                version=doc.version,
                updated_at=doc.updated_at,
                heading_path=heading_path,
                text=f"[{heading_path}]\n{p_text}",
                strategy="parent",
                parent_id=None,
            )
            parents.append(parent)

            child_parts = _recursive_split(p_text, child_size, ("。", "；", "\n", "，", " "))
            for local_i, c_part in enumerate(child_parts):
                c_idx += 1
                merged_text = c_part
                if local_i > 0 and child_overlap > 0:
                    tail = child_parts[local_i - 1][-child_overlap:].strip()
                    if tail and not merged_text.startswith(tail):
                        merged_text = f"{tail}{merged_text}"
                children.append(
                    Chunk(
                        chunk_id=f"{doc.doc_id}#c{c_idx}",
                        doc_id=doc.doc_id,
                        title=doc.title,
                        tenant_id=doc.tenant_id,
                        acl_roles=doc.acl_roles,
                        version=doc.version,
                        updated_at=doc.updated_at,
                        heading_path=heading_path,
                        text=f"[{heading_path}] {merged_text}",
                        strategy="child",
                        parent_id=parent_id,
                    )
                )

    return parents, children
