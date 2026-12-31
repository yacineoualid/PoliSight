"""A review from another computer (docs/SPEC_PHASE4.md, section 6).

Two installations exchange a file and an answer. What the file holds is a closed list, scanned for small
cells when it is written and when it is opened; an answer is recorded whole or refused, and each refusal says
why.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import zipfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

from polisight import personal
from polisight.api.app import Settings, create_app
from polisight.api.exchange import ALLOWED
from polisight.core.pack import Pack, PackError, load_pack
from polisight.evaluation.theory import place, theory_view
from polisight.evaluation.theory import withdraw as withdraw_evidence
from polisight.exchange.answer import decided_here, read_answer, record_answer, write_answer
from polisight.exchange.keys import code_of, own, private_key, public_key, sign
from polisight.exchange.package import (
    ALWAYS,
    HEAD,
    PLACES,
    STAYS,
    TABLE,
    ExchangeError,
    canonical,
    install,
    read_request,
    write_request,
)
from polisight.reports import write_reviewed_reports
from polisight.store.db import EVALUATOR, Colleague, Received, Study, create_user
from polisight.store.db import Run as RunRow
from polisight.validation.checklist import CHECKLIST
from polisight.validation.review import content_digest, record_review, reviewed_findings, sign_off
from tests.conftest import REPO
from tests.test_web import HEADERS

pytestmark = pytest.mark.exchange
TRIAL, AIR, REGISTER = "reminder_letter_trial", "clean_air_regulation", "training_jobseekers"
YES = {item: {"answer": "yes"} for item in CHECKLIST}
NOON = datetime(2027, 1, 15, 12, tzinfo=UTC)
PASSWORD = "synthetic-password-1"
Desk = dict[str, Any]


@pytest.fixture()
def sent(studies: dict[str, dict[str, Any]], tmp_path: Path) -> Desk:
    """The run of an analyst, and the file written from it."""
    pack = studies[TRIAL]["pack"]
    shutil.copytree(studies[TRIAL]["run"], tmp_path / "run")
    entry, content = write_request(tmp_path / "run", pack, "Reminder letters (fictional)", "ada", at=NOON)
    return {"pack": pack, "run": tmp_path / "run", "entry": entry, "file": content, "root": tmp_path,
            "analyst": tmp_path / "home-a", "colleague": tmp_path / "home-b"}


def _open(desk: Desk, name: str = "opened", content: bytes | None = None, **options: Any) -> Path:
    return install(read_request(content or desk["file"]), desk["root"] / name, "grace", **options)


def _decide(run: Path, by: str = "grace", decision: str = "accepted", sign: bool = True) -> None:
    for finding in reviewed_findings(run)["findings"]:
        if finding["status"] == "candidate":
            effect = finding.get("family") == "impact" and decision != "rejected"
            record_review(run, finding["id"], decision, by, comment="read", checklist=YES if effect else None)
    if sign:
        sign_off(run, by)


def _repack(content: bytes, change: Callable[[dict[str, bytes]], None], listed: bool = True) -> bytes:
    """The file as somebody could rewrite it; with `listed`, its list of parts is rewritten too."""
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        parts = {name: archive.read(name) for name in archive.namelist()}
    change(parts)
    if listed:
        head = json.loads(parts[HEAD])
        head["parts"] = {n: {"sha256": hashlib.sha256(c).hexdigest(), "size": len(c)}
                         for n, c in parts.items() if n != HEAD}
        parts[HEAD] = canonical(head)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, part in parts.items():
            archive.writestr(name, part)
    return out.getvalue()


def _parts(content: bytes) -> dict[str, str]:
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        return {name: archive.read(name).decode("utf-8") for name in archive.namelist()}


# ---------------------------------------------------------------------------------------- what the file holds


@pytest.mark.disclosure
@pytest.mark.parametrize("name", [TRIAL, AIR, REGISTER])
def test_the_file_holds_a_closed_list_and_no_name_of_a_column(studies: dict[str, dict[str, Any]], name: str,
                                                              tmp_path: Path) -> None:
    pack: Pack = studies[name]["pack"]
    shutil.copytree(studies[name]["run"], tmp_path / "run")
    _, content = write_request(tmp_path / "run", pack, "A study", "ada")
    parts = _parts(content)
    assert set(ALWAYS) <= set(parts)
    assert all(part in PLACES or part == HEAD or TABLE.fullmatch(part) for part in parts)
    assert not any(f"tables/{table}.csv" in parts for table in STAYS)
    # The headers of the source files, and the names of these files, stay where the data are. A variable that
    # the study itself names in the same way may be in the plan or in a result.
    kept = {variable for source in pack.sources.values() for variable in source.columns}
    headers = {column.source for source in pack.sources.values() for column in source.columns.values()
               if column.source} | {h for spec in pack.datasets.values() for h in spec.columns.values()}
    patterns = {pattern for source in pack.sources.values() for pattern in source.file.patterns}
    said = "\n".join(parts.values())
    found = [h for h in headers - kept if len(h) > 3 and re.search(rf"\b{re.escape(h)}\b", said)]
    assert found == [] and not [p for p in patterns if p in said]
    declared = json.loads(parts["declared.json"])["declared"]
    assert not {"sources", "datasets", "dictionary", "linkage", "features", "corpus"} & set(declared)
    assert "facts" not in json.loads(parts.get("advice.json", "{}"))
    assert "provenance" not in json.loads(parts["findings.json"])["findings"][0]
    assert "data_hash" not in parts["run.json"] and "platform" not in parts["run.json"]


@pytest.mark.determinism
def test_the_same_content_gives_the_same_file(sent: Desk) -> None:
    again = sent["root"] / "again"
    shutil.copytree(sent["run"], again, ignore=shutil.ignore_patterns("exchange"))
    thread = json.loads((sent["run"] / "exchange" / "sent.json").read_text("utf-8"))["thread"]
    entry, content = write_request(again, sent["pack"], "Reminder letters (fictional)", "ada", at=NOON,
                                   thread=thread)
    assert content == sent["file"] and entry["id"] == sent["entry"]["id"]


def test_quotes_of_documents_stay_when_asked(sent: Desk) -> None:
    path = sent["run"] / "exports" / "findings.json"
    doc = json.loads(path.read_text("utf-8"))
    first = doc["findings"][0]
    quoted = {**first, "id": "F-9001", "kind": "document_evidence", "family": "document", "impact": None,
              "schema_version": 2, "questions": ["EQ1"], "subject": {}, "statistics": [],
              "statement": {"text": {"en": "Their words: \"an internal sentence\""}},
              "document": {"wording": "quotation", "sources": []}}
    doc["findings"].append(quoted)
    path.write_text(json.dumps(doc), encoding="utf-8")
    from polisight.exchange.package import parts_of, summary

    assert summary(sent["run"])["quotes"] == ["F-9001"]
    with_them = parts_of(sent["run"], sent["pack"])
    without = parts_of(sent["run"], sent["pack"], quotes=False)
    assert b"an internal sentence" in with_them["findings.json"]
    assert not any(b"an internal sentence" in part or b"F-9001" in part for part in without.values())


def test_a_study_opens_by_its_declarations_alone(sent: Desk) -> None:
    run = _open(sent)
    pack = load_pack(run.parent / "study")
    assert pack.received and not pack.sources and not pack.datasets
    assert pack.content_hash == sent["pack"].content_hash
    assert [q.id for q in pack.evaluation.questions] == [q.id for q in sent["pack"].evaluation.questions]
    assert (run / "evaluation" / "plan.lock.json").is_file() and not list(run.parent.rglob("*.html"))
    # A pack of a study cannot say of itself that it was received.
    folder = sent["root"] / "pack"
    folder.mkdir()
    raw = yaml.safe_load((REPO / "packs" / TRIAL / "pack.yaml").read_text("utf-8")) | {"received": True}
    (folder / "pack.yaml").write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(PackError, match="is not declared"):
        load_pack(folder)


# ---------------------------------------------------------------------------------- what is refused: the file


def _small(parts: dict[str, bytes]) -> None:
    doc = json.loads(parts["findings.json"])
    doc["findings"][0]["statistics"][0] |= {"numerator_n": 2, "denominator_n": 40}
    parts["findings.json"] = json.dumps(doc).encode()


def _floor(parts: dict[str, bytes]) -> None:
    """A file that chooses its own minimum, so that small cells go through."""
    _small(parts)
    for name in ("findings.json", "manifest.json"):
        parts[name] = json.dumps({**json.loads(parts[name]), "min_cell": 1}).encode()


def _head(**change: Any) -> Callable[[dict[str, bytes]], None]:
    def apply(parts: dict[str, bytes]) -> None:
        parts[HEAD] = canonical({**json.loads(parts[HEAD]), **change})
    return apply


@pytest.mark.parametrize(("change", "listed", "reason"), [
    (lambda p: p.update({"extra.json": b"{}"}), False, "does not hold what its list says"),
    (lambda p: p.update({"extra.json": b"{}"}), True, "does not hold what its list says"),
    (lambda p: p.update({"../../outside.json": b"{}"}), True, "does not hold what its list says"),
    (lambda p: p.update({"tables/../x.csv": b"a\n1\n"}), True, "does not hold what its list says"),
    (lambda p: p.pop("matrix.json"), False, "does not hold what its list says"),
    (lambda p: p.pop("matrix.json"), True, "is not complete"),
    (lambda p: p.update({"people.json": b'{"names": ["eve"]}'}), False, "was changed after the file"),
    (lambda p: p.update({"findings.json": b"{}"}), True, "cannot be read|scan"),
    (lambda p: p.update({"declared.json": b"{}"}), True, "cannot be read"),
    (_small, True, "small cells"),
    (_floor, True, "its minimum is under 5"),
    (_head(version=2), False, "newer PoliSight"),
    (_head(format="other"), False, "not a review file"),
    (_head(thread=3), False, "not a review file"),
    (lambda p: p.pop(HEAD), False, "not a review file"),
])
def test_each_refusal_of_a_file_says_which(sent: Desk, change: Any, listed: bool, reason: str) -> None:
    with pytest.raises(ExchangeError, match=reason):
        _open(sent, content=_repack(sent["file"], change, listed))
    assert not (sent["root"] / "opened").exists() and not (sent["root"].parent / "outside.json").exists()


def test_a_file_that_is_too_large_or_is_something_else(sent: Desk,
                                                       monkeypatch: pytest.MonkeyPatch) -> None:
    for content in (b"", b"PK\x03\x04", b"%PDF-1.7", sent["file"][:-40]):
        with pytest.raises(ExchangeError, match="not a review file"):
            read_request(content)
    # What is read is counted, whatever the archive announces.
    monkeypatch.setattr("polisight.exchange.package.MAX_PART", 50_000)
    with pytest.raises(ExchangeError, match="larger than this version accepts"):
        read_request(_repack(sent["file"], lambda p: p.update({"matrix.json": b" " * 60_000}), True))
    monkeypatch.setattr("polisight.exchange.package.MAX_FILE", 100)
    with pytest.raises(ExchangeError, match="larger than"):
        read_request(sent["file"])


@pytest.mark.disclosure
def test_small_cells_are_refused_when_the_file_is_written_too(sent: Desk) -> None:
    path = sent["run"] / "exports" / "findings.json"
    parts = {"findings.json": path.read_bytes()}
    _small(parts)
    path.write_bytes(parts["findings.json"])
    with pytest.raises(ExchangeError, match="small cells"):
        write_request(sent["run"], sent["pack"], "A study", "ada")
    assert len(json.loads((sent["run"] / "exchange" / "sent.json").read_text("utf-8"))["sent"]) == 1


# ------------------------------------------------------------------------------- the answer, and who reviewed


def test_the_decisions_come_back_and_the_mention_goes(sent: Desk) -> None:
    run, pack, home = sent["run"], sent["pack"], sent["analyst"]
    _decide(run, by="analyst")                              # the analyst had accepted their own results
    assert reviewed_findings(run)["same_person"]
    _, content = write_request(run, pack, "Reminder letters (fictional)", "ada")
    opened = _open(sent, content=content)
    with pytest.raises(ExchangeError, match="nothing was decided"):
        write_answer(opened, sent["colleague"], "Grace")
    for finding in reviewed_findings(opened)["findings"]:
        if finding["status"] == "validated":
            record_review(opened, finding["id"], "accepted", "grace", checklist=YES)
    sign_off(opened, "grace")
    answer = read_answer(write_answer(opened, sent["colleague"], "Claire  Dupont"), run, home)
    assert not answer.own and answer.code == code_of(public_key(sent["colleague"]))
    assert re.fullmatch(r"([A-Z2-7]{4}-){3}[A-Z2-7]{4}", answer.code)
    before = {p: (run / p).read_bytes() for p in ("reviews.json",)}
    assert before == {p: (run / p).read_bytes() for p in before}            # reading records nothing
    entry = record_answer(answer, run, pack, "ada")
    assert entry["signed_off"] and entry["waiting"] == 0
    doc = reviewed_findings(run)
    assert doc["same_person"] is None and doc["signoff"]["reviewer"] == "Claire Dupont"
    assert doc["elsewhere"] == [{"name": "Claire Dupont", "code": answer.code, "results": entry["decisions"]}]
    # The same status for every result, here and there.
    assert {f["id"]: f["status"] for f in doc["findings"]} == {
        f["id"]: f["status"] for f in reviewed_findings(opened)["findings"]}
    write_reviewed_reports(run, pack, formats=["html"])
    for lang, words in (("en", "from another computer"), ("fr", "depuis un autre ordinateur")):
        page = (run / "reviewed" / f"report_{lang}.html").read_text("utf-8")
        assert words in page and answer.code in page
        assert "same person" not in page and "la même personne" not in page
    with pytest.raises(ExchangeError, match="recorded already"):
        record_answer(answer, run, pack, "ada")                     # a second click
    with pytest.raises(ExchangeError, match="recorded already"):
        read_answer((opened / "exchange" / "answer.json").read_bytes(), run, home)


def test_an_answer_of_the_same_computer_keeps_the_mention(sent: Desk) -> None:
    opened = _open(sent)
    _decide(opened)
    answer = read_answer(write_answer(opened, sent["analyst"], "Somebody Else"), sent["run"], sent["analyst"])
    assert answer.own
    record_answer(answer, sent["run"], sent["pack"], "ada")
    doc = reviewed_findings(sent["run"])
    assert doc["same_person"]["people"] == ["Somebody Else"] and doc["elsewhere"] == []
    write_reviewed_reports(sent["run"], sent["pack"], formats=["html"])
    page = (sent["run"] / "reviewed" / "report_en.html").read_text("utf-8")
    assert "same person" in page and "from another computer" not in page


def test_a_colleague_of_the_same_name_is_not_told_apart(sent: Desk) -> None:
    """Two people of one name, or one person with two computers: PoliSight does not know."""
    opened = _open(sent)
    _decide(opened)
    answer = read_answer(write_answer(opened, sent["colleague"], "Analyst"), sent["run"], sent["analyst"])
    record_answer(answer, sent["run"], sent["pack"], "ada")
    assert not answer.own and reviewed_findings(sent["run"])["same_person"]["people"] == ["Analyst"]


def _altered(content: bytes, home: Path | None, **change: Any) -> bytes:
    """An answer changed after it was written; with `home`, signed again by that computer."""
    doc = json.loads(content)
    doc["payload"] |= change
    if home is not None:
        doc |= {"key": public_key(home), "signature": sign(home, canonical(doc["payload"]))}
    return json.dumps(doc).encode()


def test_each_refusal_of_an_answer_says_which_and_records_nothing(sent: Desk) -> None:
    run, pack, home, theirs = sent["run"], sent["pack"], sent["analyst"], sent["colleague"]
    opened = _open(sent)
    _decide(opened)
    content = write_answer(opened, theirs, "Grace")
    first = json.loads(content)["payload"]["decisions"][0]
    unread = [{**first, "content": "0" * 16}]
    effect = next(d for d in json.loads(content)["payload"]["decisions"] if d["checklist"])
    naked = [{**effect, "checklist": {}}]
    before = (run / "reviews.json").read_bytes() if (run / "reviews.json").is_file() else None

    def refused(answer: bytes) -> str:
        with pytest.raises(ExchangeError) as caught:
            record_answer(read_answer(answer, run, home), run, pack, "ada")
        after = (run / "reviews.json").read_bytes() if (run / "reviews.json").is_file() else None
        assert after == before and not (run / "exchange" / "answers.json").exists()
        return str(caught.value)

    assert "not an answer" in refused(b"{}") and "not an answer" in refused(b"\x00")
    assert "not an answer" in refused(sent["file"])
    assert "signature" in refused(_altered(content, None, name="Eve"))
    assert "newer PoliSight" in refused(_altered(content, theirs, version=2))
    assert "another file" in refused(_altered(content, theirs, request="0" * 64))
    assert "not in the file" in refused(_altered(content, theirs, decisions=unread))
    assert "cannot be read" in refused(_altered(content, theirs, name="<b>Eve</b>"))
    assert "cannot be read" in refused(_altered(content, theirs, more="x"))
    # A decision that the rules refuse: an effect without its checklist. The ones before it are taken back.
    assert "nothing was recorded" in refused(_altered(
        content, theirs, decisions=[*json.loads(content)["payload"]["decisions"], *naked]))
    # A result that changed after the file was written.
    path = run / "exports" / "findings.json"
    doc = json.loads(path.read_text("utf-8"))
    changed = next(f for f in doc["findings"] if f["id"] == first["finding"])
    changed["statement"]["text"]["en"] = "Another text"
    path.write_text(json.dumps(doc), encoding="utf-8")
    assert f"`{first['finding']}` changed after the file" in refused(content)


def test_reports_that_cannot_be_written_take_the_decisions_back(sent: Desk) -> None:
    opened = _open(sent)
    _decide(opened)
    answer = read_answer(write_answer(opened, sent["colleague"], "Claire"), sent["run"], sent["analyst"])
    calls = []

    def fails() -> None:
        calls.append(reviewed_findings(sent["run"])["signoff"])
        raise OSError("no space left")

    with pytest.raises(OSError, match="no space"):
        record_answer(answer, sent["run"], sent["pack"], "ada", after=fails)
    assert calls[0] is not None and calls[1] is None            # written, then taken back
    assert not (sent["run"] / "reviews.json").exists()
    assert record_answer(answer, sent["run"], sent["pack"], "ada")["signed_off"]


def test_a_new_file_keeps_what_did_not_change(sent: Desk) -> None:
    opened = _open(sent)
    _decide(opened, sign=False)
    made = decided_here(opened)["decisions"]
    assert len(made) >= 2
    path = sent["run"] / "exports" / "findings.json"
    doc = json.loads(path.read_text("utf-8"))
    changed = next(f for f in doc["findings"] if f["id"] == made[0]["finding"])
    changed["statement"]["text"]["en"] += " Corrected."
    path.write_text(json.dumps(doc), encoding="utf-8")
    _, second = write_request(sent["run"], sent["pack"], "Reminder letters (fictional)", "ada")
    from polisight.exchange.answer import carry_over

    again = _open(sent, "second", second, carry=lambda run: carry_over(opened, run))
    status = {f["id"]: f["status"] for f in reviewed_findings(again)["findings"]}
    assert status[made[0]["finding"]] == "candidate"
    assert [d["finding"] for d in decided_here(again)["decisions"]] == [d["finding"] for d in made[1:]]
    _decide(again)
    answer = read_answer(write_answer(again, sent["colleague"], "Grace"), sent["run"], sent["analyst"])
    record_answer(answer, sent["run"], sent["pack"], "ada")
    # Once recorded, the decisions travel with the next file and are not answered a second time.
    _, third = write_request(sent["run"], sent["pack"], "Reminder letters (fictional)", "ada")
    last = _open(sent, "third", third, carry=lambda run: carry_over(again, run))
    assert decided_here(last)["decisions"] == []
    assert not [f for f in reviewed_findings(last)["findings"] if f["status"] == "candidate"]


def test_evidence_is_decided_on_elsewhere_too(studies: dict[str, dict[str, Any]], tmp_path: Path) -> None:
    pack, run = studies[AIR]["pack"], tmp_path / "run"
    shutil.copytree(studies[AIR]["run"], run)
    _decide(run, by="analyst", sign=False)
    findings = reviewed_findings(run)["findings"]
    accepted = next(f["id"] for f in findings if f["status"] == "validated")
    link = [f"{k.source}>{k.target}" for k in pack.evaluation.theory_of_change.links]
    why = {"en": "What is known at the end of the path"}
    names = [place(run, pack, findings, target=target, finding=accepted, says="unsettled", why=why, by="ada")
             for target in link[:2]]
    _, content = write_request(run, pack, "Clean air", "ada")
    opened = install(read_request(content), tmp_path / "opened", "grace")
    from polisight.evaluation.theory import decide

    theirs = reviewed_findings(opened)["findings"]
    for name in names:
        decide(opened, theirs, name, "accepted", "grace")
    withdraw_evidence(run, findings, names[1], "ada")
    answer = read_answer(write_answer(opened, tmp_path / "b", "Grace"), run, tmp_path / "a")
    entry = record_answer(answer, run, pack, "ada")
    assert entry["evidence"] == 2 and entry["skipped"] == [names[1]]    # withdrawn since: said, not hidden
    view = theory_view(pack, run, reviewed_findings(run)["findings"])
    assert view.links[link[0]] == "unsettled" and view.links[link[1]] == "unexamined" and view.alone == []
    assert view.evidence[0].reviewer == "Grace" and view.evidence[0].code == answer.code


def test_the_key_is_made_once_and_stays_on_the_computer(tmp_path: Path, sent: Desk) -> None:
    key = public_key(tmp_path)
    assert key == public_key(tmp_path) and own(tmp_path, key) and not own(tmp_path / "other", key)
    assert not (tmp_path / "other").exists()
    path = tmp_path / "identity" / "review.pem"
    if path.stat().st_mode & 0o777 != 0o666:                # Windows has no such rights
        assert path.stat().st_mode & 0o077 == 0
    secret = private_key(tmp_path).private_bytes_raw()
    assert secret not in sent["file"]
    assert code_of(key) != code_of(public_key(tmp_path / "third"))


# -------------------------------------------------------------------------------------- two installations


@pytest.fixture()
def two(studies: dict[str, dict[str, Any]], tmp_path: Path) -> Desk:
    out: Desk = {"root": tmp_path}
    shutil.copytree(studies[TRIAL]["run"], tmp_path / "run")
    for name, person in (("a", "ada"), ("b", "grace")):
        home = tmp_path / f"home-{name}"
        here = personal.Instance(home=home, port=8790)
        app = create_app(Settings(home=home, packs_dirs=[REPO / "packs"], personal=True, instance=here,
                                  start_worker=False, static_dir=tmp_path / "none"))
        create_user(app.state.db, person, EVALUATOR, PASSWORD, personal=True)
        client = TestClient(app, headers=HEADERS)
        assert client.post("/api/auth/login", json={"username": person, "password": PASSWORD}).is_success
        out |= {name: client, f"db-{name}": app.state.db, f"app-{name}": app}
    with out["db-a"].session() as session:
        session.add(Study(id=1, title="Reminder letters", pack_path=str(REPO / "packs" / TRIAL),
                          pack_id=TRIAL, data_dir=str(tmp_path), created_by="ada"))
        session.flush()
        session.add(RunRow(id=1, study_id=1, directory=str(tmp_path / "run"), vault="", status="done",
                           created_by="ada"))
    return out


def test_a_file_and_an_answer_between_two_installations(two: Desk) -> None:
    ada, grace = two["a"], two["b"]
    state = ada.get("/api/runs/1/exchange").json()
    assert state["received"] is None and state["holds"]["findings"] > 0 and state["sent"] == []
    assert ada.post("/api/runs/1/exchange/requests", json={}).json()["round"] == 1
    file = ada.get("/api/runs/1/exchange/requests/1")
    assert file.headers["content-disposition"].endswith(f'"polisight_review_{TRIAL}_1.zip"')
    assert ada.get("/api/runs/1/exchange/requests/2").status_code == 404
    refused = grace.post("/api/exchange/received", content=file.content[:-9])
    assert refused.status_code == 400 and grace.get("/api/studies").json() == []

    opened = grace.post("/api/exchange/received", content=file.content).json()
    assert grace.post("/api/exchange/received", content=file.content).json() == {**opened, "again": True}
    run = f"/api/runs/{opened['run']}"
    assert grace.get("/api/studies").json()[0]["received"] == {"by": "ada", "round": 1}
    assert grace.get(run).json()["received"] is True
    for page in ("", "/findings", "/plan", "/advice", "/questions", "/readings?lang=fr", "/theory", "/drafts",
                 "/exchange"):
        assert grace.get(f"{run}{page}").status_code == 200, page
    assert grace.post(f"{run}/exchange/answer", json={"name": "Grace"}).status_code == 400      # nothing yet
    for finding in grace.get(f"{run}/findings").json()["findings"]:
        if finding["status"] == "candidate":
            body = {"decision": "accepted", "checklist": YES if finding.get("impact") else None}
            assert grace.post(f"{run}/findings/{finding['id']}/review", json=body).is_success
    assert grace.post(f"{run}/signoff").is_success
    assert grace.get(run).json()["reviewed_reports"] == []         # written where the tables are
    assert grace.post(f"{run}/exchange/answer", json={"name": "Claire Dupont"}).is_success
    mine = grace.get(f"{run}/exchange").json()
    answer = grace.get(f"{run}/exchange/answer").content

    shown = ada.post("/api/runs/1/exchange/answers", content=answer).json()
    assert shown["name"] == "Claire Dupont" and shown["code"] == mine["code"] and shown["known"] == []
    assert all(d["statement"]["en"] for d in shown["decisions"]) and not shown["own"]
    assert ada.get("/api/runs/1").json()["signoff"] is None                 # shown, not recorded
    done = ada.post("/api/runs/1/exchange/answers?record=true", content=answer).json()
    assert done["signed_off"] and "key" not in done
    overview = ada.get("/api/runs/1").json()
    assert overview["same_person"] is None and overview["elsewhere"][0]["name"] == "Claire Dupont"
    page = ada.get("/api/runs/1/reviewed-reports/report_en.html").text
    assert "from another computer" in page and "same person" not in page
    again = ada.post("/api/runs/1/exchange/answers", content=answer)
    assert again.status_code == 400 and "recorded already" in again.json()["detail"]
    with two["db-a"].session() as session:
        assert session.query(Colleague).one().name == "Claire Dupont"
    with two["db-b"].session() as session:
        assert session.query(Received).one().sender == "ada"
    said = [e["action"] for e in ada.get("/api/admin/audit").json()["events"]]
    assert {"review_file_written", "answer_recorded", "answer_refused"} <= set(said)


def test_nothing_can_be_run_on_a_received_study(two: Desk) -> None:
    """Every route on a run is tried: only those of the closed list answer, those to come included."""
    ada, grace = two["a"], two["b"]
    ada.post("/api/runs/1/exchange/requests", json={})
    file = ada.get("/api/runs/1/exchange/requests/1").content
    opened = grace.post("/api/exchange/received", content=file).json()
    tried = 0
    for route in two["app-b"].routes:
        path, methods = getattr(route, "path", ""), getattr(route, "methods", None) or set()
        if not path.startswith("/api/runs/{run_pk}"):
            continue
        for method in methods - {"HEAD"}:
            asked = re.sub(r"\{\w+\}", "x", path.removeprefix("/api/runs/{run_pk}"))
            named = asked.replace("/theory/x/x", "/theory/x/accept")
            if method in ALLOWED and ALLOWED[method].fullmatch(named):
                continue
            answer = grace.request(method, f"/api/runs/{opened['run']}{asked}", json={})
            assert answer.status_code == 409, (method, path)
            assert "received for review" in answer.json()["detail"], (method, path)
            tried += 1
    assert tried >= 25
    assert grace.post(f"/api/studies/{opened['study']}/runs", json={}).status_code == 409
    assert grace.get(f"/api/compare?a={opened['run']}&b={opened['run']}").status_code == 409


def test_a_server_has_no_such_route(tmp_path: Path) -> None:
    app = create_app(Settings(home=tmp_path / "home", start_worker=False, static_dir=tmp_path / "none"))
    assert not [r for r in app.routes if "exchange" in getattr(r, "path", "")]
    client = TestClient(app, headers=HEADERS)
    assert client.post("/api/exchange/received", content=b"x").status_code in (404, 405)


def test_a_decision_is_tied_to_what_was_read(sent: Desk) -> None:
    held = sent["entry"]["holds"]["findings"]
    findings = reviewed_findings(sent["run"])["findings"]
    assert held == {f["id"]: content_digest(f) for f in findings}
