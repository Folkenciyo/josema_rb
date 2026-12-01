"""Finding the saved exercise or food a document means by its loose name.

The document says "press banca" or "pechuga pollo"; the catalog says "Press de
banca con barra" or "Pechuga de pollo". Matching is done here, not by the model,
so the catalog never has to travel in the prompt and the result is repeatable.
"""

import math
import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from difflib import SequenceMatcher

STOPWORDS = frozenset({"de", "del", "la", "el", "los", "las", "con", "en", "a", "al"})

# Below this the guess is worse than no guess: the trainer would have to spot
# and undo it, instead of just picking from the list.
MIN_SCORE = 0.75
# Enough to drop a one-word query matched inside a longer name below MIN_SCORE.
HEAD_MISMATCH_FACTOR = 0.85


def _singular(word: str) -> str:
    # Enough Spanish plural folding for catalog names: "elevaciones" ->
    # "elevacion", "zancadas" -> "zancada", "poleas" -> "polea"; "press" stays.
    if len(word) > 4 and word.endswith("es") and word[-3] in "nrld":
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and word[-2] in "aeiou":
        return word[:-1]
    return word


def normalize(name: str) -> str:
    decomposed = unicodedata.normalize("NFKD", name.lower())
    without_accents = "".join(c for c in decomposed if not unicodedata.combining(c))
    words = re.findall(r"[a-z0-9]+", without_accents)
    return " ".join(_singular(word) for word in words if word not in STOPWORDS)


@dataclass(frozen=True)
class Match[T]:
    item: T
    score: float


class NameIndex[T]:
    """Items with a name and a priority: how often the trainer already uses it.

    "Sentadilla" covers "Sentadilla con barra" and "Sentadilla Frankenstein"
    equally well; the one already in his routines is the one he means, and
    failing that the plainer, shorter name.
    """

    def __init__(self, items: Iterable[tuple[str, T, int]]) -> None:
        self._entries = [
            (normalize(name), item, priority) for name, item, priority in items
        ]
        document_frequency = Counter(
            word for candidate, _, _ in self._entries for word in set(candidate.split())
        )
        total = max(len(self._entries), 1)
        # Rare words decide: "búlgara" names two exercises, "mancuerna" hundreds.
        self._weights = {
            word: math.log(1 + total / count)
            for word, count in document_frequency.items()
        }
        self._unknown_weight = math.log(1 + total)

    def _weight(self, word: str) -> float:
        return self._weights.get(word, self._unknown_weight)

    def _score(self, query: str, candidate: str) -> float:
        if query == candidate:
            return 1.0
        query_words = set(query.split())
        candidate_words = set(candidate.split())
        if not query_words or not candidate_words:
            return 0.0
        # How much of what the document wrote is in the catalog name, minus a
        # little for what the catalog name adds on top.
        covered = sum(self._weight(w) for w in query_words & candidate_words) / sum(
            self._weight(w) for w in query_words
        )
        extra = len(candidate_words - query_words) / len(candidate_words)
        score = covered * (1 - 0.3 * extra)
        # In Spanish the first word says what the thing is: "Hígado de
        # ternera" is liver, not the "ternera" the document asked for.
        if query.split()[0] != candidate.split()[0]:
            score *= HEAD_MISMATCH_FACTOR
        return score

    def best(
        self, name: str, accept: Callable[[T], bool] | None = None
    ) -> Match[T] | None:
        """The closest item `accept` allows (all of them by default)."""
        query = normalize(name)
        entries = [
            entry for entry in self._entries if accept is None or accept(entry[1])
        ]
        if not query or not entries:
            return None
        # Ties: the same kind of thing first — in Spanish the first word says
        # what it is, so "huevo" is "Huevo M" before "Clara de huevo" —, then
        # the one he uses, then one that starts like the query ("remo con
        # barra" is "Remo con barra inclinado", not "Remo al mentón con barra"),
        # then the one written most alike, then the shorter.
        head = query.split()[0]
        ranked = [
            (
                round(self._score(query, candidate), 2),
                candidate.split()[0] == head,
                priority,
                candidate.startswith(query),
                round(SequenceMatcher(None, query, candidate).ratio(), 2),
                -len(candidate),
                item,
            )
            for candidate, item, priority in entries
        ]
        score, *_, item = max(ranked, key=lambda entry: entry[:6])
        if score < MIN_SCORE:
            return None
        return Match(item=item, score=score)
