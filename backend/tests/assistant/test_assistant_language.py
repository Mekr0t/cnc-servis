"""detect_language: the answer language is decided in code, English or Slovak only."""

from __future__ import annotations

import pytest

from app.services.assistant.language import detect_language


@pytest.mark.parametrize(
    "text",
    [
        "Ktorý stroj má najvyššie riziko?",
        "Aký je stav stroja CNC-03?",
        "aky je stav stroja CNC-03",
        "preco je CNC-02 cerveny",
        "kolko strojov je offline",
        "Čo mám robiť s CNC-04?",
        "Ake su otvorene odporucania?",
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
        "Quel est l'état de la machine?",  # French
        "¿Cuál es el estado de la máquina?",  # Spanish
        "Qual é o estado da máquina?",  # Portuguese
        "Qual máquina tem maior risco",
        "Wie ist der Zustand der Maschine?",  # German
        "Welche Maschine hat das höchste Risiko",
        "Sì, qual è il rischio?",  # Italian
        "si la máquina falla, qué hago?",
        "CNC-03?",
        "",
        "   ",
    ],
)
def test_english_and_other_languages(text: str) -> None:
    assert detect_language(text) == "en"


def test_shared_acute_vowels_alone_are_not_slovak() -> None:
    assert detect_language("á é í ó ú ý") == "en"


def test_whole_words_only() -> None:
    assert detect_language("The machine is coherent and stable") == "en"
