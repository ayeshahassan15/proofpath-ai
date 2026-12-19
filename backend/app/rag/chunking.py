"""Paragraph-aware chunking with overlap."""

from __future__ import annotations

import re


def chunk_text(text: str, max_chars: int = 1200, overlap: int = 150) -> list[str]:
    text = re.sub(r"\r\n?", "\n", text or "").strip()
    if not text:
        return []
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    cur = ""
    for p in paras:
        while len(p) > max_chars:  # split very long paragraphs on sentence boundaries, else hard
            cut = p.rfind(". ", 0, max_chars)
            cut = cut + 1 if cut > max_chars // 2 else max_chars
            pieces = (p[:cut].strip(), p[cut:].strip())
            if cur:
                chunks.append(cur)
                cur = ""
            chunks.append(pieces[0])
            p = pieces[1]
        if len(cur) + len(p) + 2 <= max_chars:
            cur = f"{cur}\n\n{p}" if cur else p
        else:
            if cur:
                chunks.append(cur)
            tail = cur[-overlap:] if cur and overlap else ""
            cur = f"{tail}\n\n{p}".strip() if tail else p
    if cur:
        chunks.append(cur)
    return chunks


def approx_tokens(text: str) -> int:
    return max(1, len(text) // 4)
