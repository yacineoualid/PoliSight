"""Commands on documents (`polisight library`) and on contributions (`polisight qual`).

A document is a policy text: an answer is printed with the words that support it. A contribution is
personal data: these commands print counts, never a text; what a person has to read is written to a file
of the run (zone A).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from polisight.core.pack import load_pack
from polisight.library.answers import NOT_FOUND, ask
from polisight.library.passages import pages_of
from polisight.library.store import Library
from polisight.llm.client import Client, LLMConfig
from polisight.qualitative.agreement import (
    BLIND,
    DEFAULT_SAMPLE,
    agreement,
    read_sample,
    still_blind,
    write_sample,
)
from polisight.qualitative.codebook import approve, approved
from polisight.qualitative.coding import SECOND_PASS, code_corpus, propose
from polisight.qualitative.corpus import QualitativeError, folder, load_contributions
from polisight.qualitative.method import MIN_KAPPA
from polisight.qualitative.records import MIN_SAMPLE, load_coding

ConfigOf = Callable[[argparse.Namespace], LLMConfig]


def _run(args: argparse.Namespace) -> Path:
    run = Path(args.run)
    if not (run / "registry.json").is_file():
        raise QualitativeError("not a prepared run directory")
    return run


def _seed(run: Path) -> int:
    return int(json.loads((run / "registry.json").read_text(encoding="utf-8"))["seed"])


# ---- documents


def _library_list(args: argparse.Namespace) -> int:
    library = Library(_run(args))
    for d in library.documents:
        unread = f", {d['unread_pages']} pages without a text layer (not read)" if d["unread_pages"] else ""
        held = f", {d['withheld_passages']} not supplied to a model (they address one)" \
            if d["withheld_passages"] else ""
        print(f"{d['id']}  {d['kind']:<5} {d['passages']:>4} passages  {d['title']}{unread}{held}")
    index = library.index
    print(f"documents: {len(library.documents)}   answers recorded: {len(library.answers)}   search by "
          + (f"words and meaning ({index['model']})" if index else "words"))
    return 0


def _library_add(args: argparse.Namespace) -> int:
    library = Library(_run(args))
    for name in args.file:
        library.add(Path(name), title=args.title if len(args.file) == 1 else "", language=args.language,
                    source=args.source)
    return _library_list(args)


def _library_index(args: argparse.Namespace, config: LLMConfig) -> int:
    library = Library(_run(args))
    index = library.embed(Client(config).embed, config.embedding_model)
    print(f"{len(library.passages)} passages indexed with {index['model']} ({index['dimension']} dimensions)")
    return 0


def _place(title: str, section: str, page: int | None, last_page: int | None) -> str:
    return ", ".join(part for part in (title, section, pages_of(page, last_page)) if part)


def _library_ask(args: argparse.Namespace, config: LLMConfig) -> int:
    library = Library(_run(args))
    answer = ask(library, Client(config), args.question, language=args.lang, question_id=args.for_question)
    titles = {d["id"]: d["title"] for d in library.documents}
    passages = {p.id: p for p in library.passages}
    if not answer["found"]:
        print(f"{answer['id']}  {NOT_FOUND[args.lang]} ({answer['reason']})")
        for near in answer["nearest"]:
            print(f"  nearest passage: {near['passage']}  "
                  f"{_place(near['title'], near['section'], near['page'], near['last_page'])}")
        return 0
    print(f"{answer['id']}  {len(answer['claims'])} claims, each quoted word for word"
          + (f"; {len(answer['dropped'])} dropped by the checks" if answer["dropped"] else ""))
    for claim in answer["claims"]:
        print(f"  {claim['text'] or '(in the words of the document)'}")
        for source in claim["sources"]:
            p = passages[source["passage"]]
            print(f"      “{source['quote']}”  "
                  f"[{p.id}, {_place(titles[p.document], p.section, p.page, p.last_page)}]")
    print(f"to put it before a reviewer: polisight library keep --run {args.run} --answer {answer['id']} "
          "--by NAME, then polisight run --method library.documents")
    return 0


def _library_keep(args: argparse.Namespace) -> int:
    library = Library(_run(args))
    for name in args.answer:
        library.keep(name, args.by)
    print(f"answers kept: {len(library.kept)} of {len(library.answers)}")
    return 0


# ---- contributions


def _qual_propose(args: argparse.Namespace, config: LLMConfig) -> int:
    run = _run(args)
    path, count = propose(run, Client(config), seed=_seed(run), n=args.sample)
    print(f"{count} codes proposed, written to {path}: a draft, for a person to correct and approve")
    return 0


def _qual_approve(args: argparse.Namespace) -> int:
    entry = approve(_run(args), Path(args.codebook), args.by)
    print(f"codebook approved by {entry['approved_by']}: {len(entry['codes'])} codes, hash "
          f"{entry['hash'][:16]}")
    return 0


def _qual_code(args: argparse.Namespace, config: LLMConfig) -> int:
    run = _run(args)

    def progress(done: int, total: int) -> None:
        if done % 25 == 0 or done == total:
            print(f"\r{done} of {total}", end="\n" if done == total else "", file=sys.stderr, flush=True)

    result = code_corpus(run, Client(config), seed=_seed(run), second_pass=args.second_pass,
                         progress=progress)
    print(f"contributions {result['contributions']}   coded {result['coded']}   not coded "
          f"{result['not_coded']}   read twice {result['second_pass']}")
    return 0


def _qual_sample(args: argparse.Namespace) -> int:
    run = _run(args)
    path, count = write_sample(run, seed=_seed(run), n=args.n)
    print(f"{count} contributions drawn at random, written to {path}")
    print("write 1 under each code that applies and 1 under `done` for each contribution read; it holds "
          "personal data and stays on this machine")
    if count < MIN_SAMPLE:
        print(f"agreement is assessed from {MIN_SAMPLE} contributions on: it will not be with this sample")
    return 0


def _qual_agreement(args: argparse.Namespace) -> int:
    run, pack = _run(args), load_pack(args.pack)
    if args.by:
        entry = read_sample(run, args.by)
        print(f"coded by a person: {len(entry['codes'])} of {entry['drawn']} contributions drawn")
    if still_blind(run):
        raise QualitativeError(BLIND)
    least = pack.privacy.min_cell

    def shown(value: int) -> str:
        return str(value) if value == 0 or value >= least else f"<{least}"

    print(f"{'code':<28} {'both coded':>10} {'person':>7} {'model':>6} {'kappa':>6}")
    for row in agreement(run, least):
        verdict = "not assessed" if row.kappa is None else "" if row.kappa >= MIN_KAPPA else \
            f"under {MIN_KAPPA:.2f}: not credible"
        value = "-" if row.kappa is None else f"{row.kappa:.2f}"
        print(f"{row.code:<28} {row.n:>10} {shown(row.person):>7} {shown(row.model):>6} {value:>6}  "
              f"{verdict}")
        for language, (n, by_language) in row.by_language.items():
            value = "not assessed" if by_language is None else f"{by_language:.2f}"
            print(f"    {language}: {shown(n)} contributions, kappa {value}")
    return 0


def _qual_read(args: argparse.Namespace) -> int:
    """Contributions under a code, for the analyst: in a file of the run, and noted."""
    run = _run(args)
    if not args.by.strip():
        raise QualitativeError("say who reads the contributions")
    found = approved(run)
    if found is None or args.code not in {c.id for c in found[0].codes}:
        raise QualitativeError(f"no code `{args.code}` in the approved codebook")
    if still_blind(run):
        raise QualitativeError(BLIND)
    _, first, _ = load_coding(run)
    chosen = [c for c in load_contributions(run) if args.code in (first.get(c.id) or [])]
    path = folder(run) / f"read_{args.code}.txt"
    path.write_text("\n\n".join(f"[{c.id}] {c.text}" for c in chosen) + "\n", encoding="utf-8")
    entry = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "by": args.by.strip(), "code": args.code,
             "contributions": len(chosen)}
    with (folder(run) / "read.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
    print(f"written to {path}; the reading is noted. These texts are personal data: quote none of them")
    return 0


def add_text_commands(commands: Any, server: Callable[[argparse.ArgumentParser], None],
                      config_of: ConfigOf) -> None:
    library = commands.add_parser("library", help="evidence library: policy documents, search, cited answers")
    qual = commands.add_parser("qual", help="qualitative material: codebook, coding, agreement")
    documents = library.add_subparsers(dest="library_command", required=True)
    voices = qual.add_subparsers(dest="qual_command", required=True)

    def command(where: Any, name: str, what: str, run: Callable[..., int], *,
                model: bool = False) -> argparse.ArgumentParser:
        parser: argparse.ArgumentParser = where.add_parser(name, help=what)
        parser.add_argument("--run", required=True, help="run directory written by `prepare`")
        if model:
            server(parser)
            parser.set_defaults(run_command=lambda args: run(args, config_of(args)))
        else:
            parser.set_defaults(run_command=run)
        return parser

    command(documents, "list", "list the documents", _library_list)
    add = command(documents, "add", "add documents to those that the pack declares", _library_add)
    add.add_argument("--file", nargs="+", required=True,
                     help="PDF with a text layer, Word, HTML or text; never a file that holds personal data")
    add.add_argument("--title", default="")
    add.add_argument("--language", default="")
    add.add_argument("--source", default="", help="where the document comes from")
    command(documents, "index", "index the passages by meaning (needs --embedding-model)", _library_index,
            model=True)
    question = command(documents, "ask", "ask a question; the answer quotes the documents", _library_ask,
                       model=True)
    question.add_argument("--question", required=True)
    question.add_argument("--for", dest="for_question", default="", metavar="EQ",
                          help="evaluation question that the answer serves")
    question.add_argument("--lang", choices=sorted(NOT_FOUND), default="en")
    keep = command(documents, "keep", "keep answers: their claims go before a reviewer", _library_keep)
    keep.add_argument("--answer", nargs="+", required=True)
    keep.add_argument("--by", required=True)

    draft = command(voices, "propose", "a draft codebook written by the model from a sample", _qual_propose,
                    model=True)
    draft.add_argument("--sample", type=int, default=40)
    yes = command(voices, "approve", "approve a codebook that a person wrote or corrected", _qual_approve)
    yes.add_argument("--codebook", required=True, help="codebook (YAML)")
    yes.add_argument("--by", required=True)
    code = command(voices, "code", "code every contribution with the approved codebook", _qual_code,
                   model=True)
    code.add_argument("--second-pass", type=int, default=SECOND_PASS,
                      help="contributions coded a second time, to see whether the coding holds")
    sample = command(voices, "sample", "draw the contributions that a person codes", _qual_sample)
    sample.add_argument("--n", type=int, default=DEFAULT_SAMPLE)
    agree = command(voices, "agreement", "agreement between the model and the person", _qual_agreement)
    agree.add_argument("--pack", required=True)
    agree.add_argument("--by", default="", help="who filled in the sample: reads the sheet again")
    read = command(voices, "read", "write the contributions under a code to a file, for the analyst",
                   _qual_read)
    read.add_argument("--code", required=True)
    read.add_argument("--by", required=True)
