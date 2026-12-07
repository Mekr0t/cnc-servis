"""Language of the answer, decided in code (not by the LLM): Slovak or English."""

from __future__ import annotations

import re
from typing import Literal

_DIACRITICS = re.compile("[áäčďéíĺľňóôŕšťúýž]", re.IGNORECASE)
_WORD = re.compile(r"[^\W\d_]+")

# Common Slovak words, also as typed without diacritics. Words that are also
# English words are left out on purpose.
SLOVAK_WORDS = frozenset(
    """
    ahoj dakujem prosim ano nie ale alebo ci
    aky aka ake akych ako preco kolko kde kedy ktory ktora ktore ktorych kto co
    je su som sme ste sa si ma mam mame mate mozem mozeme moze treba bol bola boli
    stroj stroje stroja stroju strojov stav stavy porucha poruchy poruchu
    odporucanie odporucania odporucanie odporucam zakazka zakazky udrzba udrzbu
    najviac najmenej riziko riziku rizika teplota teplotu teploty nastroj
    ukaz ukazte povedz zobraz vysvetli dnes aktualne kriticky kriticke
    """.split()
)


def detect_language(text: str) -> Literal["en", "sk"]:
    """Slovak with diacritics or a common Slovak word; anything else is English."""
    if _DIACRITICS.search(text):
        return "sk"
    if any(w in SLOVAK_WORDS for w in _WORD.findall(text.lower())):
        return "sk"
    return "en"
