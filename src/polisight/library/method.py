"""`library.documents`: what the documents say, as findings that a reviewer decides on.

It reads the answers that an analyst kept. Each claim becomes one finding, with the document's own words,
their place, and nothing that a check could not verify. No model is called here.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from polisight.findings.model import DocumentBlock, DocumentSource, FilterResult, Filters
from polisight.library.passages import pages_of
from polisight.library.store import Library
from polisight.methods.context import MethodContext
from polisight.methods.spec import MethodResult, MethodSpec, Requirement

LIMITS = [{
    "id": "D1", "family": "documents",
    "limit": "A passage says what a text provides, not what was done. Passages were found by a search and "
             "read by a language model: a passage that was not found is not proof that nothing is written.",
    "limit_fr": "Un passage dit ce qu'un texte prévoit, et non ce qui a été fait. Les passages ont été "
                "trouvés par une recherche et lus par un modèle de langue : un passage non trouvé ne prouve "
                "pas que rien n'est écrit.",
}]


def _place(source: dict[str, Any]) -> str:
    pages = pages_of(source["page"], source["last_page"])
    return ", ".join(part for part in (source["title"], source["section"], pages) if part)


def _statement(claim: str, sources: list[dict[str, Any]], lang: str) -> str:
    mark = ("“", "”") if lang == "en" else ("« ", " »")
    quoted = "; ".join(f"{mark[0]}{s['quote']}{mark[1]} ({_place(s)})" for s in sources)
    if not claim:
        return f"The documents read: {quoted}." if lang == "en" else f"Les documents disent : {quoted}."
    claim = claim.rstrip(" .")
    return f"According to the documents: {claim}. Their words: {quoted}." if lang == "en" \
        else f"Selon les documents : {claim}. Leurs termes : {quoted}."


class Documents:
    spec = MethodSpec(
        id="library.documents",
        version="1",
        family="document",
        title={"en": "Answers from the documents", "fr": "Réponses tirées des documents"},
        answers=frozenset({"consistency_with_rules", "implementation"}),
        requires=(Requirement(shape="document_corpus"),),
        finding_kinds=frozenset({"document_evidence"}),
        needs_locked_plan=False,
        limits=("D1",),
    )

    def run(self, ctx: MethodContext, params: BaseModel) -> MethodResult:
        library = Library(ctx.run_dir)
        documents = {d["id"]: d for d in library.documents}
        passages = {p.id: p for p in library.passages}
        known = {q.id for q in ctx.pack.evaluation.questions}
        for answer in library.kept:
            for claim in answer["claims"]:
                sources = []
                for item in claim["sources"]:
                    passage = passages[item["passage"]]
                    # Checked again: the words stand in the passage as it is stored.
                    if item["quote"] not in passage.text:
                        raise ValueError(f"{answer['id']}: a quote no longer stands in {passage.id}")
                    sources.append({
                        "document": passage.document, "title": documents[passage.document]["title"],
                        "section": passage.section, "page": passage.page, "last_page": passage.last_page,
                        "passage": passage.id,
                        "quote": item["quote"]})
                ctx.findings.add(
                    "document_evidence", _statement(claim["text"], sources, "en"),
                    _statement(claim["text"], sources, "fr"), ctx.findings.stats(),
                    Filters(
                        statistical=FilterResult(status="pass", evidence=[
                            f"{len(sources)} quotes, each found word for word in the passage it cites"]),
                        robustness=FilterResult(status="not_assessed", evidence=[
                            "a claim read by a model: the reviewer compares it with the words quoted"]),
                        interpretability=FilterResult(status="pass", evidence=[
                            "the passage is shown with its document and its place"])),
                    questions=[answer["question_id"]] if answer["question_id"] in known else [],
                    subject={"documents": sorted({s["document"] for s in sources})},
                    document=DocumentBlock(
                        question=answer["question"], answer=answer["id"], claim=claim["text"],
                        language=answer["language"], wording=claim["wording"],
                        sources=[DocumentSource(**s) for s in sources], model=answer["model"],
                        kept_by=answer["kept_by"]),
                    limits=["D1"])
        ctx.journal.log("documents", "library", "answers_kept", "claims of the answers kept by an analyst",
                        counts={"answers": len(library.kept), "findings": len(ctx.findings.findings)})
        return MethodResult(findings=ctx.findings.findings, limits=LIMITS if ctx.findings.findings else [])
