"""Cleans the answer of the LLM before it is shown."""

from __future__ import annotations

import re

# U+2010 hyphen, U+2011 non-breaking hyphen, U+2012 figure dash, U+2013 en dash,
# only between letters/digits ("CNC‑02"), so machine codes stay searchable.
_UNICODE_HYPHEN_IN_WORD = re.compile(r"(?<=[^\W_])[‐‑‒–](?=[^\W_])")


def normalize_answer(text: str) -> str:
    return _UNICODE_HYPHEN_IN_WORD.sub("-", text)
