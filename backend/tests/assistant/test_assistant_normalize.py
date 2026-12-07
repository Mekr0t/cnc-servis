"""Unicode hyphens inside codes become plain hyphens."""

from __future__ import annotations

import pytest

from app.services.assistant.normalize import normalize_answer


@pytest.mark.parametrize("dash", ["‐", "‑", "‒", "–"])
def test_hyphens_between_alphanumerics(dash: str) -> None:
    assert normalize_answer(f"CNC{dash}02 and CNC{dash}10") == "CNC-02 and CNC-10"


def test_dashes_around_spaces_are_kept() -> None:
    assert normalize_answer("risk – high") == "risk – high"


def test_plain_text_is_unchanged() -> None:
    assert normalize_answer("CNC-02 is fine.") == "CNC-02 is fine."
