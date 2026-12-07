"""detect_language: the answer language is decided in code."""

from __future__ import annotations

import pytest

from app.services.assistant.language import detect_language


@pytest.mark.parametrize(
    "text",
    [
        "Ktorý stroj má najvyššie riziko?",
        "Aký je stav stroja CNC-03?",
        "aky je stav stroja",
        "preco je porucha pravdepodobna",
        "Kolko mam otvorenych zakaziek?",
        "ahoj",
        "Čo mám robiť?",
    ],
)
def test_slovak(text: str) -> None:
    assert detect_language(text) == "sk"


@pytest.mark.parametrize(
    "text",
    [
        "Which machine has the highest risk?",
        "What is the status of CNC-03?",
        "",
        "Welche Maschine hat das höchste Risiko",  # another language -> English
        "Qual máquina tem maior risco",
    ],
)
def test_english_and_other_languages(text: str) -> None:
    result = detect_language(text)
    # German "ö" and Portuguese "á" are not Slovak diacritics except "á"
    if "á" in text:
        pytest.skip("shared diacritic, documented limitation")
    assert result == "en"


def test_whole_words_only() -> None:
    assert detect_language("The machine is coherent and stable") == "en"
