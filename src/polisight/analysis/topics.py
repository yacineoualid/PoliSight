"""Free text: language detection, topic model, topic shares by cohort (§6.2.6).

Topic outputs for readers are top terms and shares. Documents stay in the
analysis store.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.decomposition import LatentDirichletAllocation
from sklearn.feature_extraction.text import CountVectorizer

from polisight.core.pack import TopicSpec

# Small function-word lists: enough to tell the expected languages apart on short texts.
FUNCTION_WORDS = {
    "fr": {"le", "la", "les", "des", "du", "de", "un", "une", "et", "en", "pour", "dans", "sur",
           "avec", "est", "qui", "que", "au", "aux", "par", "nous", "notre", "ce", "cette"},
    "en": {"the", "and", "of", "to", "in", "for", "is", "with", "on", "that", "our", "we", "a",
           "an", "by", "from", "are", "this", "based", "which"},
}


def detect_language(text: Any) -> str:
    """Language of a short text: by script first, then by function words. Deterministic.

    Returns a language code, or `und` when the text gives no usable signal.
    """
    if pd.isna(text):
        return "und"
    letters = [c for c in str(text) if c.isalpha()]
    if not letters:
        return "und"
    arabic = sum("\u0600" <= c <= "\u06ff" or "\u0750" <= c <= "\u077f" for c in letters)
    if arabic / len(letters) > 0.5:
        return "ar"
    tokens = re.findall(r"[a-zàâçéèêëîïôûùüÿœ]+", str(text).lower())
    hits = {lang: sum(t in words for t in tokens) for lang, words in FUNCTION_WORDS.items()}
    best = max(hits, key=lambda lang: (hits[lang], lang))
    if hits[best] == 0 or list(hits.values()).count(hits[best]) > 1:
        return "und"
    return best


def clean_latin(text: Any) -> str:
    """Lower-case, unaccented, ASCII letters only. This is the cleaning of the thesis script."""
    plain = unicodedata.normalize("NFKD", str(text).lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z ]", " ", plain)


@dataclass
class TopicModel:
    terms: pd.DataFrame          # topic, rank, term
    documents: pd.DataFrame      # unit level: study id, topic (zone A)
    by_cohort: pd.DataFrame      # cohort, topic, n, share_pct
    shares: pd.DataFrame         # topic, n, share_pct
    languages: dict[str, int]
    counts: dict[str, int]


def topic_model(corpus: pd.DataFrame, text: str, cohort: str | None, spec: TopicSpec,
                stopwords: list[str], seed: int, *, legacy: bool) -> TopicModel:
    """Fit the topic model and summarise it.

    Product mode detects the language first, models the documents written in the
    language of the pack, and leaves documents without any vocabulary term out of the
    shares. `legacy` reproduces the thesis script: every document is modelled, and a
    document without vocabulary falls into the first topic (SPEC quirks T1, T2, T4).
    """
    languages = corpus[text].map(detect_language)
    language_counts = {str(k): int(v) for k, v in languages.value_counts().sort_index().items()}
    docs = corpus if legacy else corpus[languages == spec.language]
    cleaned = docs[text].map(clean_latin)
    vectoriser = CountVectorizer(stop_words=stopwords, min_df=spec.min_df, max_df=spec.max_df,
                                 ngram_range=(1, spec.ngram_max))
    matrix = vectoriser.fit_transform(cleaned)
    lda = LatentDirichletAllocation(n_components=spec.n_topics, random_state=seed,
                                    learning_method="batch", max_iter=spec.max_iter).fit(matrix)
    vocabulary = np.array(vectoriser.get_feature_names_out())
    dominant = lda.transform(matrix).argmax(axis=1)
    empty = np.asarray(matrix.sum(axis=1)).ravel() == 0
    kept = np.ones(len(docs), dtype=bool) if legacy else ~empty

    # Topic numbers: those of the algorithm in legacy mode, by decreasing share otherwise.
    sizes = np.bincount(dominant[kept], minlength=spec.n_topics)
    order = list(range(spec.n_topics)) if legacy else sorted(
        range(spec.n_topics), key=lambda t: (-int(sizes[t]), t))
    number = {raw: rank + 1 for rank, raw in enumerate(order)}

    terms = pd.DataFrame([
        {"topic": number[raw], "rank": rank + 1, "term": term}
        for raw in order
        for rank, term in enumerate(vocabulary[lda.components_[raw].argsort()[::-1][:spec.top_terms]])
    ])
    documents = docs.loc[kept, [docs.columns[0]]].copy()
    documents["topic"] = [number[t] for t in dominant[kept]]
    shares = (documents["topic"].value_counts().reindex(range(1, spec.n_topics + 1), fill_value=0)
              .rename("n").rename_axis("topic").reset_index())
    shares["share_pct"] = 100 * shares["n"] / max(int(shares["n"].sum()), 1)

    by_cohort = pd.DataFrame(columns=["cohort", "topic", "n", "cohort_n", "share_pct"])
    if cohort is not None:
        frame = pd.DataFrame({"cohort": docs.loc[kept, cohort].to_numpy(),
                              "topic": documents["topic"].to_numpy()}).dropna()
        table = pd.crosstab(frame["cohort"], frame["topic"]).reindex(
            columns=range(1, spec.n_topics + 1), fill_value=0)
        by_cohort = table.stack().rename("n").reset_index()
        by_cohort.columns = ["cohort", "topic", "n"]
        by_cohort["cohort_n"] = by_cohort["cohort"].map(table.sum(axis=1))
        by_cohort["share_pct"] = 100 * by_cohort["n"] / by_cohort["cohort_n"]
    counts = {"documents": len(corpus), "modelled": len(docs), "vocabulary": int(matrix.shape[1]),
              "without_vocabulary": int(empty.sum()), "in_shares": int(kept.sum())}
    return TopicModel(terms, documents, by_cohort, shares, language_counts, counts)


def topic_trends(by_cohort: pd.DataFrame, partial: list[int], min_change: float = 5.0,
                 min_rank_correlation: float = 0.8) -> pd.DataFrame:
    """Topics whose share moves steadily across complete cohorts."""
    rows = []
    complete = by_cohort[~by_cohort["cohort"].isin(partial)]
    for topic, part in complete.groupby("topic"):
        part = part.sort_values("cohort")
        if len(part) < 3:
            continue
        rho = (part["cohort"].corr(part["share_pct"], method="spearman")
               if part["share_pct"].nunique() > 1 else float("nan"))
        change = float(part["share_pct"].iloc[-1] - part["share_pct"].iloc[0])
        rows.append({"topic": int(topic), "first_cohort": part["cohort"].iloc[0],
                     "last_cohort": part["cohort"].iloc[-1],
                     "first_share_pct": float(part["share_pct"].iloc[0]),
                     "last_share_pct": float(part["share_pct"].iloc[-1]),
                     "first_n": int(part["n"].iloc[0]), "last_n": int(part["n"].iloc[-1]),
                     "first_cohort_n": int(part["cohort_n"].iloc[0]),
                     "last_cohort_n": int(part["cohort_n"].iloc[-1]),
                     "change_points": change, "rank_correlation": float(rho) if pd.notna(rho) else 0.0,
                     "steady": bool(pd.notna(rho) and abs(rho) >= min_rank_correlation
                                    and abs(change) >= min_change)})
    return pd.DataFrame(rows)


def nomenclature_comparison(documents: pd.DataFrame, official: pd.Series) -> pd.DataFrame:
    """For each topic, the official category that holds most of its documents and its share.

    A topic spread over many official categories is a theme that the nomenclature does not see.
    """
    frame = pd.DataFrame({"topic": documents["topic"].to_numpy(),
                          "official": official.reindex(documents.index).to_numpy()}).dropna()
    rows = []
    for topic, part in frame.groupby("topic"):
        counts = part["official"].value_counts()
        rows.append({"topic": int(topic), "n": len(part), "top_category": str(counts.index[0]),
                     "top_category_n": int(counts.iloc[0]),
                     "top_category_share_pct": float(100 * counts.iloc[0] / len(part)),
                     "categories": len(counts)})
    return pd.DataFrame(rows)
