"""Language of the answer, decided in code (not by the LLM): Slovak or English.

Only positive Slovak evidence that other languages do not share counts for Slovak:

* letters of the Slovak alphabet that Romance and Germanic languages do not use
  (``ä č ď ĺ ľ ň ô ŕ š ť ž``); the acute vowels ``á é í ó ú ý`` are shared with
  French, Spanish, Portuguese and Italian, so on their own they prove nothing;
* distinctive Slovak words matched as whole words after removing diacritics, so
  Slovak typed without diacritics is still recognised. Short words that also
  exist in other languages ("si", "ma", "co", "je", "su", "a", ...) are left out.

Evidence for another language counts against Slovak: letters outside the Slovak
and Czech alphabets (``à è ñ ç ö ü ł``, any non-Latin script ...), the Spanish
``¿ ¡`` and common English, Spanish, French, Portuguese, Italian and German
words. Slovak wins only with a strictly higher score; everything else, including
empty text, is English.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

LETTER_WEIGHT = 2
WORD_WEIGHT = 1

# Slovak letters that the Romance and Germanic languages do not share
# (č š ž ď ť ň also occur in Czech and other Slavic languages, which is accepted).
SLOVAK_LETTERS = frozenset("äčďĺľňôŕšťž")
# Neither evidence for nor against Slovak: shared acute vowels, Czech letters.
NEUTRAL_LETTERS = frozenset("áéíóúýěřů")
# Punctuation used only by Spanish.
FOREIGN_MARKS = frozenset("¿¡")

_WORD = re.compile(r"[^\W\d_]+")

# Distinctive Slovak words, compared without diacritics. Words that also exist in
# English, Spanish, French, Portuguese, Italian or German are left out on purpose.
SLOVAK_WORDS = frozenset(
    """
    ahoj dakujem prosim alebo
    aky aka ake akych akom ako preco kolko kolkych kde kedy
    ktory ktora ktore ktorych ktorom kto
    sme mam mame mozem mozeme moze mozno treba robit urobit spravit
    stroj stroje stroja stroju strojov stroji strojoch stav stavy stave
    porucha poruchy poruchu poruch
    odporucanie odporucania odporucani odporucam zakazka zakazky zakaziek
    udrzba udrzbu udrzby najviac najmenej najvyssie najvyssiu najvacsie
    riziko riziku rizika rizikom teplota teplotu teploty nastroj nastroja
    ukaz ukazte povedz zobraz vysvetli dnes aktualne aktualny kriticky kriticke
    cerveny cervena cervene oranzovy zeleny otvorene otvorenych otvoreny
    pravdepodobna pravdepodobnost preto lebo teraz vsetky vsetko ziadne
    """.split()
)

# Common words of the other languages the assistant is likely to be asked in.
FOREIGN_WORDS = frozenset(
    """
    the what which who whom how why when where is are was were has have had does
    do did can could should will would of in on at for with from this that these
    there my your our their machine machines highest risk status state
    el la los las es son que cual cuales como por para una del estado maquina
    hago hacer tiene esta este
    le les est sont quel quelle quels quelles une des du et pour avec dans etat
    os da das do dos tem qual quais maior uma com
    il gli che sono rischio stato macchina questa questo
    der die ist sind wie welche welcher hat und nicht mit zustand maschine
    """.split()
)


def _strip_diacritics(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def _is_foreign_letter(c: str) -> bool:
    if c in FOREIGN_MARKS:
        return True
    if not c.isalpha() or c.isascii():
        return False
    return c not in SLOVAK_LETTERS and c not in NEUTRAL_LETTERS


def detect_language(text: str) -> Literal["en", "sk"]:
    """Slovak only when Slovak evidence outweighs foreign evidence; else English."""
    lower = unicodedata.normalize("NFC", text.lower())
    slovak = LETTER_WEIGHT * sum(c in SLOVAK_LETTERS for c in lower)
    foreign = LETTER_WEIGHT * sum(_is_foreign_letter(c) for c in lower)
    for word in _WORD.findall(_strip_diacritics(lower)):
        if word in SLOVAK_WORDS:
            slovak += WORD_WEIGHT
        elif word in FOREIGN_WORDS:
            foreign += WORD_WEIGHT
    return "sk" if slovak > foreign else "en"
