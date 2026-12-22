"""Finding the passages that speak of a question: words, and meaning when a model server helps."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer

from polisight.library.passages import Passage

# Under both, nothing in the library speaks of the question, and the model is not asked. The floors are
# low on purpose: they only save a hopeless question. Whether a passage answers is for the model to say
# and for the checks on its quotes to confirm; a wrong "Not found" would mislead more than a question asked.
COVERED_FLOOR, SEMANTIC_FLOOR = 0.15, 0.30
RANK_CONSTANT = 60  # reciprocal rank fusion (Cormack, Clarke and Buettcher, 2009)
STEM = 6  # letters: a plural or a verb form is found without a dictionary of each language
FRENCH = """au aucun aussi autre autres aux avec avoir ce cela ces cet cette ceux chaque combien comme
comment dans de des depuis donc dont du elle elles en encore entre est et etait ete etre eux
fait font ici il ils je la laquelle le lequel les leur leurs lui mais meme mes moins mon ne ni
non nos notre nous on ont ou par pas pendant peu peut plus pour pourquoi quand que quel quelle
quelles quels qui quoi sa sans se selon sera ses si son sont sous sur ta tel telle tes ton tous
tout toute toutes tres tu un une vos votre vous y"""
ARABIC = "في من على إلى عن هذا هذه ما هل كيف متى أين التي الذي مع أن إن كل بعد قبل بين هو هي أو ثم قد لا"
ASKING = "say says does what which when who whom whose how many much state states according document text"


def _plain(text: str) -> str:
    """Lower case, without accents nor the signs above and below Arabic letters."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))


STOP = {_plain(w) for w in (*ENGLISH_STOP_WORDS, *FRENCH.split(), *ARABIC.split(), *ASKING.split())}


def tokens(text: str) -> list[str]:
    """Content words, without accents or endings. Numbers are kept whole."""
    out = []
    for word in re.findall(r"\d+|[^\W\d_]+", _plain(text)):
        if word in STOP:
            continue
        word = re.sub(r"^(?:وال|بال|لل|ال)(?=\w{3})", "", word)
        if word.isdigit() or len(word) > 2:
            out.append(word if word.isdigit() else word[:STEM])
    return out


@dataclass(frozen=True)
class Hit:
    passage: Passage
    lexical: float  # cosine of the weighted words
    covered: float  # share of the question's words that the passage holds, rare words weighing more
    semantic: float | None

    @property
    def relevant(self) -> bool:
        return self.covered >= COVERED_FLOOR or (self.semantic or 0.0) >= SEMANTIC_FLOOR


def search(passages: list[Passage], question: str, *, vectors: NDArray[np.float32] | None = None,
           query: NDArray[np.float32] | None = None, top: int = 6) -> list[Hit]:
    """Best passages first. The rankings by words and by meaning are merged by rank, because their
    scores are not alike."""
    asked = sorted(set(tokens(question)))
    if not passages:
        return []
    texts = [f"{p.section} {p.text}" for p in passages]
    size = len(texts)
    lexical, covered = np.zeros(size), np.zeros(size)
    held = [set(tokens(text)) for text in texts]
    if asked and any(held):
        weighted = TfidfVectorizer(analyzer=tokens, sublinear_tf=True)
        matrix = weighted.fit_transform(texts)
        lexical = np.asarray((matrix @ weighted.transform([question]).T).todense()).ravel()
        # A word that no passage holds weighs as much as the rarest one: it is what is missing.
        weight = np.array([np.log((1 + size) / (1 + sum(word in h for h in held))) + 1 for word in asked])
        covered = np.array([weight[[word in h for word in asked]].sum() for h in held]) / weight.sum()
    semantic = None
    if vectors is not None and query is not None and len(vectors) == size:
        length = float(np.linalg.norm(query)) or 1.0
        semantic = np.asarray(vectors @ (query / length)).ravel()
    fused = np.zeros(size)
    for scores in (lexical, semantic):
        if scores is not None:
            order = np.argsort(-scores, kind="stable")
            rank = np.empty(size)
            rank[order] = np.arange(1, size + 1)
            fused += np.where(scores > 0, 1 / (RANK_CONSTANT + rank), 0)
    best = np.argsort(-fused, kind="stable")[:top]
    return [Hit(passages[i], float(lexical[i]), float(covered[i]),
                None if semantic is None else float(semantic[i])) for i in best if fused[i] > 0]
