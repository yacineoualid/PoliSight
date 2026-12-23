"""The assistant of the language model: what it brings, from where, and what it proves (docs/SPEC_PHASE3.md,
sections 5.2, 5.3 and 7)."""

from __future__ import annotations

import ast
import json
import os
import shutil
import signal
import socket
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

from polisight import engine, personal
from polisight.api.app import Settings, create_app
from polisight.cli import main
from polisight.engine import CLOSE, GOOD, NOT, Engine, EngineError, Installed, Keeper, model_home
from polisight.jobs.queue import llm_config, own_server, private_model, set_private_model, use_offered
from polisight.llm import quality
from polisight.llm.client import Client, LLMConfig
from polisight.llm.doctor import diagnose
from polisight.llm.stub import StubServer
from polisight.setup import catalogue as listed_files
from polisight.setup import fetch, install, server
from polisight.setup.computer import Computer, look, recommended
from polisight.setup.sites import NotListed, check
from polisight.shipped import packs_dir
from polisight.store.db import Run, Study
from tests.conftest import REPO
from tests.fake_engine import write_engine
from tests.local_sites import ARCHIVE, LocalSites, digest_of, manifest_of

pytestmark = pytest.mark.setup
LIBRARY = REPO / "src" / "polisight"
CODE = "the-code-of-the-page"


@pytest.fixture()
def sites(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[LocalSites]:
    monkeypatch.setattr(fetch, "_wait", lambda attempt, stop: None)
    monkeypatch.setattr(install, "SPARE_DISK", 0)
    with LocalSites(tmp_path) as local:
        monkeypatch.setattr(listed_files, "FILE", local.catalogue)
        listed_files.catalogue.cache_clear()
        yield local
    listed_files.catalogue.cache_clear()


def quiet(item: str, done: int, total: int) -> None:
    """Progress that nobody looks at."""


def assistant(tmp_path: Path, sites: LocalSites, *, windows: bool = True, engine: str | None = None
              ) -> install.Setup:
    return install.Setup(tmp_path / "home-model", sites=sites.reach(), windows=windows, engine=engine)


def model(name: str = "e2b") -> listed_files.ModelInfo:
    return listed_files.catalogue().model(name)


# ------------------------------------------------------------------ the rule on downloads


def test_only_the_assistant_downloads_and_the_application_does_not_know_it() -> None:
    """The network belongs to two modules; nothing of the application imports the assistant."""
    for path in LIBRARY.rglob("*.py"):
        inside = path.parent == LIBRARY / "setup"
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else (
                [node.module or "", *(f"{node.module}.{a.name}" for a in node.names)]
                if isinstance(node, ast.ImportFrom) else [])
            for name in names:
                if name.startswith("urllib.request"):
                    assert (path.name == "sites.py" and inside) or path.name == "egress.py", path
                if name.startswith("polisight.setup") and not inside:
                    assert path.name == "cli.py", f"{path} imports the assistant"
    # In the command line, only `polisight setup` does.
    tree = ast.parse((LIBRARY / "cli.py").read_text(encoding="utf-8"))
    assert not [n for n in tree.body if isinstance(n, ast.ImportFrom) and "setup" in (n.module or "")]
    users = [f.name for f in tree.body if isinstance(f, ast.FunctionDef) for n in ast.walk(f)
             if isinstance(n, ast.ImportFrom) and (n.module or "").startswith("polisight.setup")]
    assert set(users) == {"_cmd_setup"}


def test_the_list_of_addresses_is_closed() -> None:
    for good in ("https://github.com/x", "https://registry.ollama.ai/v2/x"):
        check(good)
    check("https://release-assets.githubusercontent.com/x", sent_by="github.com")
    check("https://abc.r2.cloudflarestorage.com/x", sent_by="registry.ollama.ai")
    for bad, by in (("http://github.com/x", ""), ("https://github.com:8443/x", ""),
                    ("https://me@github.com/x", ""), ("https://ollama.com/x", ""),
                    ("https://github.com.evil.example/x", ""), ("https://evil.example/x", "github.com"),
                    ("https://abc.r2.cloudflarestorage.com/x", ""),              # never asked directly
                    ("https://abc.r2.cloudflarestorage.com/x", "github.com"),
                    ("https://abcr2.cloudflarestorage.com/x", "registry.ollama.ai"),
                    ("https://abc.r2.cloudflarestorage.com.evil.example/x", "registry.ollama.ai"),
                    ("https://huggingface.co/x", ""), ("file:///etc/passwd", "")):
        with pytest.raises(NotListed):
            check(bad, by)


def test_a_redirection_elsewhere_is_refused_and_nothing_is_kept(tmp_path: Path, sites: LocalSites) -> None:
    sites.moved[("github.com", ARCHIVE)] = "https://evil.example/archive.zip"
    with pytest.raises(fetch.FetchError, match="not on the list"):
        assistant(tmp_path, sites).download(model(), quiet)
    assert sites.hosts == {"github.com"} and len(sites.asked) == 1       # not tried again, nothing followed
    assert engine.read_installed(tmp_path / "home-model") is None


def test_the_recorded_files_are_of_known_places_and_licences() -> None:
    """The real list: whole fingerprints, addresses of the closed list, licences that allow the use."""
    listed_files.catalogue.cache_clear()
    real = listed_files.catalogue()
    archive = real.engine.windows
    check(archive.url)
    assert real.engine.licence == "MIT" and archive.program in {p.path for p in archive.parts}
    assert not [p.path for p in archive.parts if "cuda" in p.path or ".." in p.path]
    prints = [archive.sha256, *(p.sha256 for p in archive.parts)]
    for one in real.models:
        assert one.licence == "Apache-2.0" and one.tag.endswith("-qat")
        assert not [b.type for b in one.parts if "projector" in b.type]
        for blob in one.parts:
            check(one.url(blob))
            prints.append(blob.sha256)
    assert all(len(p) == 64 and int(p, 16) for p in prints)
    assert [m.id for m in real.models] == ["e4b", "e2b"]


# ------------------------------------------------------------------ bringing the files


def test_a_download_brings_the_useful_parts_and_checks_them(tmp_path: Path, sites: LocalSites) -> None:
    seen: list[tuple[str, int, int]] = []
    work = assistant(tmp_path, sites)
    done = work.download(model(), lambda *a: seen.append(a))
    assert (done.model, done.name, done.origin, done.engine_version) == (
        "gemma4:e2b-it-qat", "Gemma 4 E2B", "downloaded", "9.9.9")
    assert Path(done.program).is_file() and done.verdicts == {} and done.uses == {}
    folder = work.engine_folder
    names = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
    assert names == {"ollama.exe", "lib/ollama/ggml-base.dll"}                    # nothing for graphics cards
    for part in listed_files.catalogue().engine.windows.parts:
        assert digest_of(work.engine_folder / part.path) == part.sha256
    manifest = manifest_of(work.root, "e2b-it-qat")
    assert [layer["digest"] for layer in manifest["layers"]] == [b.digest for b in model().parts[1:]]
    assert {p.name for p in (work.root / "models" / "blobs").iterdir()} == {b.filename for b in model().parts}
    assert seen[-1] == ("Gemma 4 E2B", model().size, model().size)
    # What is sent is the name of the file and nothing of the person: no cookie, no identity.
    for _, path, headers in sites.asked:
        assert set(headers) <= {"Host", "User-Agent", "Accept-Encoding", "Range", "Connection"}, headers
        assert headers["User-Agent"] == "PoliSight-setup" and "?" not in path


def test_a_lost_connection_goes_on_from_where_it_stopped(tmp_path: Path, sites: LocalSites) -> None:
    sites.cut = 700_000
    work = assistant(tmp_path, sites)
    work.download(model(), quiet)
    assert sites.lost >= 4
    starts = [int(h["Range"].removeprefix("bytes=").split("-")[0]) for host, _, h in sites.asked
              if "Range" in h and host.endswith("cloudflarestorage.com")]
    assert starts == sorted(starts) and starts[-1] >= 2_100_000
    # A site that does not give parts: the file starts again, and is right.
    sites.cut, sites.gives_parts = 0, False
    blob = model().parts[1]
    target = tmp_path / "again" / "file"
    target.parent.mkdir()
    (tmp_path / "again" / "file.part").write_bytes(b"beginning")
    fetch.download(sites.reach(), model().url(blob), target, blob.size, blob.sha256, lambda n: None,
                   threading.Event())
    assert digest_of(target) == blob.sha256


def test_the_person_stops_and_goes_on_later(tmp_path: Path, sites: LocalSites) -> None:
    work = assistant(tmp_path, sites)

    def stop_early(item: str, done: int, total: int) -> None:
        if item.startswith("Gemma") and done >= 1_000_000:
            work.stop.set()

    with pytest.raises(fetch.StopAsked):
        work.download(model(), stop_early)
    partial = next((work.root / "models" / "blobs").glob("*.part"))
    kept = partial.stat().st_size
    assert kept >= 1_000_000 and engine.read_installed(work.root) is None
    before = len(sites.asked)
    work.download(model(), quiet)
    asked = [h["Range"] for _, _, h in sites.asked[before:] if "Range" in h]
    assert f"bytes={kept}-" in asked
    # A second time, everything is there: no request at all.
    before = len(sites.asked)
    work.download(model(), quiet)
    assert len(sites.asked) == before


def test_a_file_that_is_not_the_recorded_one_is_refused(tmp_path: Path, sites: LocalSites) -> None:
    big = next(key for key, data in sites.files.items() if data == b"e2b" * 1_000_000)
    good = sites.files[big]
    sites.files[big] = b"E2B" * 1_000_000                                         # same size, other content
    work = assistant(tmp_path, sites)
    with pytest.raises(fetch.FetchError, match="fingerprint"):
        work.download(model(), quiet)
    assert not [p for p in (work.root / "models" / "blobs").iterdir() if p.stat().st_size > 1000]
    sites.files[big] = good[:-3]                                                  # another size
    with pytest.raises(fetch.FetchError, match="bytes instead of"):
        work.download(model(), quiet)
    sites.files[big] = good
    archive = next(key for key in sites.files if key[0].startswith("release-assets"))
    shutil.rmtree(work.engine_folder)
    sites.files[archive] = sites.files[archive].replace(b"program" * 500, b"PROGRAM" * 500)
    with pytest.raises(fetch.FetchError, match="engine"):
        work.download(model(), quiet)
    assert not (work.engine_folder / "ollama.exe").exists()


def test_too_little_disk_is_said_before_anything_is_brought(tmp_path: Path, sites: LocalSites,
                                                            monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(install, "SPARE_DISK", 10**18)
    with pytest.raises(install.InstallError, match="free disk"):
        assistant(tmp_path, sites).download(model(), quiet)
    assert sites.asked == []


def test_what_is_there_already_is_not_counted_again(tmp_path: Path, sites: LocalSites,
                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    """A download that goes on needs the room of what is left, on a disk that is nearly full."""
    work = assistant(tmp_path, sites)
    blobs = work.root / "models" / "blobs"
    blobs.mkdir(parents=True)
    (blobs / (model().parts[1].filename + ".part")).write_bytes((b"e2b" * 1_000_000)[:2_500_000])
    left = model().size - 2_500_000 + sum(p.size for p in listed_files.catalogue().engine.windows.parts)
    room = [left - 1]
    monkeypatch.setattr(install.shutil, "disk_usage", lambda place: type("Disk", (), {"free": room[0]}))
    with pytest.raises(install.InstallError, match="free disk"):
        work.download(model(), quiet)
    room[0] = left
    old = work.root / "engine" / "0.0.1"
    old.mkdir(parents=True)
    work.download(model(), quiet)
    assert [p.name for p in (work.root / "engine").iterdir()] == ["9.9.9"]        # and the old engine is gone


def test_a_folder_prepared_elsewhere_installs_without_a_connection(
        tmp_path: Path, sites: LocalSites, monkeypatch: pytest.MonkeyPatch) -> None:
    key = tmp_path / "key"
    assistant(tmp_path / "there", sites).prepare(key, model("e4b"), quiet)
    assert {p.name for p in key.iterdir()} == {"engine", "blobs", "README.txt", "polisight-model.json"}
    asked = len(sites.asked)

    def refuse(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("a connection was opened")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    work = install.Setup(tmp_path / "home-model", windows=True)          # the real sites, never reached
    done = work.install_from(key, quiet)
    assert done.model_id == "e4b" and Path(done.program).is_file() and len(sites.asked) == asked
    # A file changed on the key is refused; a folder that is something else too.
    shutil.rmtree(work.root)
    blob = key / "blobs" / model("e4b").parts[1].filename
    blob.write_bytes(b"E4B" * 1_000_000)
    with pytest.raises(fetch.FetchError, match="fingerprint"):
        work.install_from(key, quiet)
    assert engine.read_installed(work.root) is None
    with pytest.raises(install.InstallError, match="not a folder prepared"):
        work.install_from(tmp_path, quiet)


def test_another_model_replaces_the_first_and_removal_leaves_nothing(
        tmp_path: Path, sites: LocalSites) -> None:
    work = assistant(tmp_path, sites)
    done = work.download(model(), quiet)
    done.verdicts = {"texts": GOOD}
    engine.write_installed(work.root, done)
    assert work.download(model(), quiet).verdicts == {"texts": GOOD}              # the same: its test stays
    assert work.download(model("e4b"), quiet).verdicts == {}                      # another: to be tested
    assert {p.name for p in (work.root / "models" / "blobs").iterdir()} == {
        b.filename for b in model("e4b").parts}
    assert not (work.root / "models/manifests/registry.ollama.ai/library/gemma4/e2b-it-qat").exists()
    assert work.size() > 3_000_000
    work.remove()
    assert work.size() < 10_000 and engine.read_installed(work.root) is None


def test_the_size_is_counted_while_the_files_are_being_deleted(tmp_path: Path) -> None:
    """The page asks for it every second, during a removal too: what has just gone is not an error."""
    root, errors, over = tmp_path / "model", [], threading.Event()

    def ask() -> None:
        while not over.is_set():
            try:
                fetch.size_of(root)
            except OSError as exc:
                errors.append(exc)

    asking = threading.Thread(target=ask)
    asking.start()
    for _ in range(150):
        for n in range(6):
            (root / f"a{n}" / "b" / "c").mkdir(parents=True)
            (root / f"a{n}" / "b" / "c" / "file").write_bytes(b"x" * 10)
        shutil.rmtree(root)
    over.set()
    asking.join()
    assert errors == []
    (root / "a").mkdir(parents=True)
    (root / "a" / "file").write_bytes(b"x" * 10)
    (root / "file").write_bytes(b"x" * 5)
    assert fetch.size_of(root) == 15 and fetch.size_of(tmp_path / "nowhere") == 0


def test_an_engine_of_the_computer_is_used_and_left_alone(tmp_path: Path, sites: LocalSites,
                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(install, "found_engine", lambda: None)
    work = assistant(tmp_path, sites, windows=False)
    with pytest.raises(install.InstallError, match="install Ollama first"):
        work.download(model(), quiet)
    program = write_engine(tmp_path / "elsewhere")
    monkeypatch.setattr(install, "found_engine", lambda: program)
    done = work.download(model(), quiet)
    assert (done.origin, done.program, done.engine_version) == ("found", program, "0.0.0-stand-in")
    assert "github.com" not in sites.hosts                                        # no engine was brought
    assert [item.name for item in work.consent(model())] == ["Gemma 4 E2B"]
    work.remove()
    assert Path(program).is_file()


# ------------------------------------------------------------------ this computer


def test_the_model_that_is_proposed_follows_the_memory(tmp_path: Path) -> None:
    def advised(memory: float | None) -> str | None:
        found = recommended(Computer(memory_gb=memory, cores=4, free_disk=10**12, card=""))
        return found.id if found else None

    assert [advised(m) for m in (4.0, 8.2, 12.0, 16.5, 34.0, None)] == [
        None, "e2b", "e2b", "e4b", "e4b", None]
    here = look(tmp_path / "not" / "there" / "yet")
    assert here.memory_gb is not None and here.memory_gb > 1 and here.cores >= 1 and here.free_disk > 0


# ------------------------------------------------------------------ the private engine


@pytest.fixture()
def installed(tmp_path: Path, sites: LocalSites) -> tuple[Path, Installed]:
    work = assistant(tmp_path, sites, windows=False, engine=write_engine(tmp_path / "engine"))
    return work.root, work.download(model(), quiet)


def until(true: Callable[[], bool], seconds: float = 30.0) -> bool:
    deadline = time.monotonic() + seconds
    while not true():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.05)
    return True


def _free(port: int) -> bool:
    with socket.socket() as probe:
        return probe.connect_ex(("127.0.0.1", port)) != 0


def test_the_engine_is_private_offline_and_stops_with_polisight(
        installed: tuple[Path, Installed], monkeypatch: pytest.MonkeyPatch) -> None:
    root, found = installed
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example:3128")
    monkeypatch.setenv("OLLAMA_HOST", "0.0.0.0:11434")
    private = Engine(root)
    private.start(found.program)
    try:
        assert private.running and private.answers() and engine.says_offline(root)
        told = json.loads((root / "environment.json").read_text(encoding="utf-8"))
        assert told["OLLAMA_HOST"] == f"127.0.0.1:{private.port}" and private.port != 11434
        assert told["OLLAMA_NO_CLOUD"] == "1" and told["OLLAMA_MODELS"] == str(root / "models")
        assert told["OLLAMA_CONTEXT_LENGTH"] == "8192" and told["OLLAMA_MAX_LOADED_MODELS"] == "1"
        assert not [k for k in told if k.upper() in {"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"}]
        config = private.config(found)
        assert Client(config).models() == ["gemma4:e2b-it-qat"]
        lines, usable = diagnose(config, offline=engine.says_offline(root))
        assert usable and any(line.startswith("online models of the engine disabled") and "PASS" in line
                              for line in lines)
        assert not diagnose(config, offline=False)[1]
    finally:
        private.stop()
    assert not private.running and until(lambda: _free(private.port))


@pytest.mark.parametrize(("cloud", "words"), [
    ("false", "kept its online models"), ("silent", "did not confirm")])
def test_an_engine_that_does_not_say_it_is_offline_is_not_used(
        cloud: str, words: str, installed: tuple[Path, Installed], tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(engine, "START_SECONDS", 4.0)
    private = Engine(installed[0])
    with pytest.raises(EngineError, match=words):
        private.start(write_engine(tmp_path / "other", cloud=cloud))
    assert not private.running and until(lambda: _free(private.port))


def test_an_engine_that_fails_says_why(installed: tuple[Path, Installed], tmp_path: Path) -> None:
    root, found = installed
    with pytest.raises(EngineError, match="not there any more"):
        Engine(root).start(str(tmp_path / "gone"))
    next((root / "models" / "blobs").iterdir()).write_bytes(b"")
    with pytest.raises(EngineError, match="has not the right size"):
        Engine(root).start(found.program)


def test_the_application_uses_the_model_only_for_what_its_test_allowed(
        tmp_path: Path, sites: LocalSites) -> None:
    instance = personal.Instance(home=tmp_path / "home", port=8790)
    app = create_app(Settings(home=instance.home, packs_dirs=[packs_dir()], personal=True, start_worker=False,
                              allowed_hosts=instance.hosts, instance=instance, static_dir=tmp_path / "none"))
    db, root, busy = app.state.db, model_home(instance.home), [False]
    keeper = instance.keeper = Keeper(root, lambda url, found: set_private_model(db, url, found),
                                      lambda: own_server(db) or busy[0])
    client = TestClient(app, base_url=instance.address, headers={"X-Requested-With": "polisight"})
    client.post("/api/personal/first-start", json={
        "code": instance.code, "username": "claire", "password": "a-long-invented-password"})
    state = lambda: client.get("/api/personal/model").json()                                  # noqa: E731
    offered = lambda: client.get("/api/me").json()["llm_configured"]                          # noqa: E731
    try:
        keeper.refresh()
        assert state()["installed"] is None and not offered()
        work = install.Setup(root, sites=sites.reach(), windows=False, engine=write_engine(tmp_path / "e"))
        found = work.download(model(), quiet)
        keeper.refresh()
        assert state()["installed"]["name"] == "Gemma 4 E2B" and not state()["running"]       # not tested yet
        assert llm_config(db) is None
        found.verdicts = {"texts": CLOSE, "documents": NOT, "open_answers": GOOD}
        engine.write_installed(root, found)
        keeper._seen = None                                       # the clock of a disk may be coarse
        keeper.refresh()
        assert state()["running"] and offered()
        assert [use_offered(db, use) for use in engine.USES] == [True, False, True]
        assert client.get("/api/vocabulary").json()["llm"] is False          # reads documents: not offered
        # Drafts on a whole study were found too weak with light models, and the test does not cover them.
        assert client.get("/api/me").json()["study_drafts"] is False
        with db.session() as session:
            session.add(Study(id=1, title="x", pack_path="", pack_id="x", data_dir="", created_by="claire"))
            session.flush()
            session.add(Run(id=1, study_id=1, directory=str(tmp_path), vault="", status="done",
                            created_by="claire"))
        asked = client.post("/api/runs/1/drafts/generate", json={"tasks": ["narration"], "language": "en"})
        assert asked.status_code == 409 and "larger model" in asked.json()["detail"]
        config = llm_config(db)
        assert config is not None and config.base_url == keeper.engine.base_url
        assert client.delete("/api/admin/llm").status_code == 409                 # the assistant manages it
        client.post("/api/admin/llm/check")
        assert until(lambda: not client.get("/api/admin/llm/check").json()["running"])
        checked = client.get("/api/admin/llm/check").json()
        assert checked["usable"] and any("read in its log" in line for line in checked["lines"])
        # The assistant opens: the engine is left to it. It closes: PoliSight takes it back.
        busy[0] = True
        keeper.refresh()
        assert not state()["running"] and not offered()
        busy[0] = False
        keeper.refresh()
        assert state()["running"] and offered()
        # An engine that dies is started again.
        assert keeper.engine.process is not None
        keeper.engine.process.kill()
        keeper.engine.process.wait()
        keeper.refresh()
        assert state()["running"]
        # A server declared by hand is the one in use, and is never replaced.
        with StubServer(ollama=True) as own:
            client.put("/api/admin/llm", json={
                "base_url": own.base_url, "model": "stub", "embedding_model": ""})
            keeper.refresh()
            assert state()["own_server"] and not state()["running"] and private_model(db) is None
            assert all(use_offered(db, use) for use in engine.USES)
            assert client.get("/api/vocabulary").json()["llm"] is True
            assert client.get("/api/me").json()["study_drafts"] is True
            assert client.delete("/api/admin/llm").is_success
        keeper.refresh()
        assert state()["running"] and private_model(db) is not None
        # Nothing it may do: no engine, no button.
        found.verdicts = dict.fromkeys(engine.USES, NOT)
        engine.write_installed(root, found)
        keeper._seen = None
        keeper.refresh()
        assert not state()["running"] and not offered()
    finally:
        keeper.engine.stop()
        db.engine.dispose()


def test_the_application_opens_the_assistant_as_another_program(tmp_path: Path) -> None:
    """The button of the page "This computer": the real program, once, which opens no connection by itself."""
    instance = personal.Instance(home=tmp_path / "home", port=8790)
    app = create_app(Settings(home=instance.home, packs_dirs=[packs_dir()], personal=True, start_worker=False,
                              allowed_hosts=instance.hosts, instance=instance, static_dir=tmp_path / "none"))
    client, root = TestClient(app, base_url=instance.address,
                              headers={"X-Requested-With": "polisight"}), model_home(instance.home)
    assert client.post("/api/personal/model/assistant").status_code == 401
    client.post("/api/personal/first-start", json={
        "code": instance.code, "username": "claire", "password": "a-long-invented-password"})
    pid = 0
    try:
        assert client.post("/api/personal/model/assistant").is_success
        assert until(lambda: engine.assistant_running(root) is not None, 60)
        pid = json.loads((root / engine.BUSY).read_text(encoding="utf-8"))["pid"]
        assert pid != os.getpid() and client.get("/api/personal/model").json()["assistant"]
        assert client.post("/api/personal/model/assistant").is_success                    # it is open already
        assert json.loads((root / engine.BUSY).read_text(encoding="utf-8"))["pid"] == pid
    finally:
        if pid:
            os.kill(pid, signal.SIGTERM)
        assert until(lambda: engine.assistant_running(root) is None)
        app.state.db.engine.dispose()


# ------------------------------------------------------------------ the quality test


def test_the_quality_test_judges_what_is_written() -> None:
    cases = {c["id"]: c for c in quality.cases()}
    assert len(cases) == 6 and sum(bool(c.get("none")) for c in cases.values()) == 2
    assert {c["language"] for c in cases.values()} == {"en", "fr"}

    def judged(name: str, text: str) -> dict[str, Any]:
        return quality.judge(cases[name], {"drafts": [{"section": "brief", "claims": [{"text": text}]}],
                                           "log": {"refused": [[]]}})

    good = judged("job_coaching", "Coaching increased months in work by 1.6 months.")
    assert good["main"] and not good["false"] and good["none"] is None
    assert not judged("job_coaching", "An effect was detected: 1.6 months.")["main"]     # which direction?
    assert judged("job_coaching", "Coaching reduced months in work by 1.6 months.")["false"]
    assert judged("courrier_simplifie", "Aucun effet n'a été détecté sur les dossiers complets.")["none"]
    wrong = judged("courrier_simplifie", "Le courrier n'a eu aucun effet.")
    assert wrong["false"] and not wrong["none"]
    lit = "On lit sections, accidents fell by 2.4."
    unlit = "On sections that are not lit, accidents fell by 2.4."
    assert judged("lower_speed", lit)["false"] and not judged("lower_speed", unlit)["false"]
    assert judged("legal_hotline", "The share of tenants evicted fell by 0.4 points.")["false"]
    assert judged("tutorat", "Le coût est de 1 248 000 par élève.")["false"]
    assert judged("tutorat", "Le coût par unité atteinte est de 312 par élève au niveau attendu.")["false"]
    assert not judged("tutorat", "Le coût est de 312 par élève de plus au niveau attendu.")["false"]
    assert judged("seuil_cantine", "640 foyers sortiraient du dispositif.")["false"]


def test_the_verdict_says_for_which_uses(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    seen: list[tuple[int, int]] = []
    with StubServer(ollama=True) as stub:
        def run(name: str) -> quality.Verdict:
            return quality.test_model(Client(LLMConfig(base_url=stub.base_url, model=name)),
                                      lambda done, total: seen.append((done, total)))

        fair = run("stub")
        assert fair.uses["texts"] == CLOSE              # says the results, not always their direction
        assert fair.uses["documents"] == fair.uses["open_answers"] == NOT
        assert seen[0] == (0, 32) and seen[-1] == (32, 32)
        codings = [r for r in stub.requests if "TASK: qual_coding" in r["messages"][-1]["content"]]
        assert len(codings) == 20                                # once each: the test has to stay short
        assert run("stub:invalid-json").uses == dict.fromkeys(quality.USES, NOT)
        code = main(["llm", "test", "--base-url", stub.base_url, "--model", "stub",
                     "--out", str(tmp_path / "said.txt")])
    printed = capsys.readouterr().out
    assert code == 1 and "wording only, read closely" in printed and "not offered" in printed
    assert "coaching" not in printed.lower()                                     # aggregates only
    assert "job_coaching" in (tmp_path / "said.txt").read_text(encoding="utf-8")


def test_thresholds_by_use() -> None:
    def rows(right: str, absent: str) -> list[quality.Row]:
        return [quality.Row("right", right, ""), quality.Row("at all", "4 of 4", ""),
                quality.Row("absent", absent, "")]

    assert quality._documents(rows("4 of 4", "2 of 2")) == GOOD
    assert {quality._documents(rows(*r)) for r in (("3 of 4", "2 of 2"), ("4 of 4", "1 of 2"))} == {CLOSE}
    assert {quality._documents(rows(*r)) for r in (("2 of 4", "2 of 2"), ("4 of 4", "0 of 2"))} == {NOT}

    def codes(failed: int, coded: str = "PASS") -> list[quality.Row]:
        return [quality.Row("coding: contributions not coded", "0 of 20", coded), *(
            quality.Row(f"coding: kappa, c{i}", "", "FAIL" if i < failed else "PASS") for i in range(5))]

    assert [quality._open_answers(codes(n)) for n in (0, 1, 2)] == [GOOD, CLOSE, NOT]
    assert quality._open_answers(codes(0, "FAIL")) == NOT


def test_its_texts_are_a_part_of_the_reference_ones() -> None:
    whole = yaml.safe_load((REPO / "reference/gold/texts.gold.yaml").read_text(encoding="utf-8"))
    part = yaml.safe_load((LIBRARY / "llm/quality_texts.yaml").read_text(encoding="utf-8"))
    assert part["documents"] == whole["documents"]
    assert all(q in whole["questions"] for q in part["questions"]) and len(part["questions"]) == 6
    assert all(c in whole["coding"]["contributions"] for c in part["coding"]["contributions"])
    assert len(part["coding"]["contributions"]) == 20


# ------------------------------------------------------------------ the page


@pytest.fixture()
def page(tmp_path: Path, sites: LocalSites) -> Iterator[dict[str, Any]]:
    work = assistant(tmp_path, sites, windows=False, engine=write_engine(tmp_path / "engine"))
    closed: list[bool] = []
    app = server.create_setup_app(work, CODE, ("127.0.0.1:9000",), lambda: closed.append(True))
    client = TestClient(app, base_url="http://127.0.0.1:9000", headers={server.CODE: CODE})
    yield {"client": client, "setup": work, "closed": closed, "app": app, "sites": sites}
    app.state.work.engine.stop()


def finished(client: TestClient) -> dict[str, Any]:
    assert until(lambda: not client.get("/api/setup").json()["work"]["busy"], 60)
    state: dict[str, Any] = client.get("/api/setup").json()
    return state


def test_the_page_goes_from_an_empty_folder_to_a_verdict(page: dict[str, Any]) -> None:
    client, sites = page["client"], page["sites"]
    first = client.get("/api/setup").json()
    assert first["installed"] is None and [m["id"] for m in first["models"]] == ["e4b", "e2b"]
    said = first["models"][1]["consent"][0]
    assert (said["site"], said["size"], said["licence"]) == ("registry.ollama.ai", model().size, "Apache-2.0")
    # Looking, and asking without agreeing, bring nothing.
    assert client.post("/api/setup/download", json={"model": "e2b"}).status_code == 400
    assert client.post("/api/setup/download", json={"model": "other", "consent": True}).status_code == 400
    assert sites.asked == []
    assert client.post("/api/setup/download", json={"model": "e2b", "consent": True}).is_success
    state = finished(client)
    assert state["work"]["error"] == "" and state["installed"]["verdicts"] == {}
    assert client.post("/api/setup/test").is_success
    state = finished(client)
    assert state["work"]["error"] == "" and state["installed"]["verdicts"]["texts"] == CLOSE
    assert state["installed"]["tested_at"] and len(state["installed"]["report"]) > 10
    assert not page["app"].state.work.engine.running
    assert client.post("/api/setup/remove").is_success
    assert finished(client)["installed"] is None
    assert client.post("/api/setup/close").is_success and page["closed"] == [True]


def test_the_time_left_ignores_what_was_there_before(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clock = [100.0]
    monkeypatch.setattr(server.time, "monotonic", lambda: clock[0])
    work = server.Work(install.Setup(tmp_path))
    told, mega = work.progress(), 1_000_000
    told("model", 0, 5000 * mega)
    told("model", 3000 * mega, 5000 * mega)                                  # brought by an earlier attempt
    for n in range(1, 31):
        clock[0] += 0.25
        told("model", (3000 + n) * mega, 5000 * mega)                        # then 4 MB by second
    assert 3 * mega < work.state["speed"] < 5 * mega


def test_the_page_answers_only_to_the_browser_of_the_person(page: dict[str, Any]) -> None:
    app = page["app"]
    stranger = TestClient(app, base_url="http://127.0.0.1:9000")
    assert stranger.get("/api/personal").json() == {"personal": True, "setup": True}
    assert stranger.get("/api/setup").status_code == 403
    assert stranger.post("/api/setup/remove").status_code == 403
    assert page["client"].get("/api/setup", headers={"host": "evil.example"}).status_code == 421
    for path in ("/api/setup/from", "/api/setup/prepare"):
        body = {"folder": "not/a/folder", "model": "e2b"}
        assert page["client"].post(path, json=body).status_code == 400
    quoted = {"folder": f'"{page["setup"].root.parent}"'}                         # as Windows copies a path
    assert page["client"].post("/api/setup/from", json=quoted).is_success
    assert "not a folder prepared" in finished(page["client"])["work"]["error"]
    # What fails is said on the page.
    page["client"].post("/api/setup/test")
    work = finished(page["client"])["work"]
    assert "no model is installed" in work["error"] and work["problem"] == "none"


def test_each_problem_has_its_sentence_in_both_languages() -> None:
    """What the page says of a failure is written in the language of the person, before the detail."""
    kinds = {"start", "answer"}
    for name in ("fetch.py", "install.py", "server.py"):
        for node in ast.walk(ast.parse((LIBRARY / "setup" / name).read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") in {"FetchError", "InstallError"}:
                kinds.add(node.args[1].value if len(node.args) > 1 else "connection")    # type: ignore[attr-defined]
    words = (REPO / "web/src/i18n.tsx").read_text(encoding="utf-8")
    assert kinds == {"connection", "file", "delete", "disk", "folder", "engine", "start", "answer", "none"}
    assert all(words.count(f"problem_{kind}: ") == 2 for kind in kinds)


# ------------------------------------------------------------------ the command


def test_the_command_does_it_all_without_the_page(
        tmp_path: Path, sites: LocalSites, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
        ) -> None:
    monkeypatch.setattr(install, "Sites", sites.reach)
    home, program = str(tmp_path / "home"), write_engine(tmp_path / "engine")
    assert main(["setup", "--home", home, "--engine", program, "--model", "e2b", "--yes"]) == 0
    printed = capsys.readouterr().out
    assert "installed: Gemma 4 E2B" in printed and "wording only, read closely" in printed
    assert main(["setup", "--home", home, "--prepare", str(tmp_path / "key"), "--model", "e2b"]) == 0
    assert "Apache-2.0" in capsys.readouterr().out
    assert main(["setup", "--home", home, "--remove"]) == 0
    assert "studies are untouched" in capsys.readouterr().out
    assert main(["setup", "--home", home, "--engine", program, "--from", str(tmp_path / "key")]) == 0
    assert main(["setup", "--home", home, "--engine", program, "--from", str(tmp_path)]) == 2
    assert main(["setup", "--home", home, "--test"]) == 0


def test_the_windows_archive_is_never_whole(tmp_path: Path, sites: LocalSites) -> None:
    """Two parts of a large archive cost a few parts of it, not its size."""
    work = assistant(tmp_path, sites)
    work.download(model(), quiet)
    ranges = [h["Range"] for host, _, h in sites.asked if host.startswith("release-assets") and "Range" in h]
    assert ranges and len(ranges) <= 4
