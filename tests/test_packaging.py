"""Packaging (milestone 6): single-machine demonstration, database schema version,
container secret for the database password, Compose file and open-source files."""

from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from sqlalchemy import select

from polisight import cli
from polisight.api.app import Settings, create_app
from polisight.core.pack import PackError
from polisight.store import db as store
from tests.conftest import REPO

pytestmark = pytest.mark.packaging
HEADERS = {"X-Requested-With": "polisight"}


@pytest.fixture(scope="module")
def demo_home(tmp_path_factory: pytest.TempPathFactory) -> Path:
    home = tmp_path_factory.mktemp("demo")
    patch = pytest.MonkeyPatch()
    patch.setenv("POLISIGHT_PASSWORD", "demonstration-only")
    patch.delenv("POLISIGHT_DATABASE_URL", raising=False)
    try:
        assert cli.main(["demo", "--home", str(home), "--packs", str(REPO / "packs"), "--units", "400",
                         "--prepare-only"]) == 0
    finally:
        patch.undo()
    return home


def test_demo_prepares_a_working_instance(demo_home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    database = store.Database(f"sqlite:///{demo_home / 'polisight.db'}")
    with database.session() as session:
        users = {user.username: user.role for user in session.scalars(select(store.User))}
        runs = [run.status for run in session.scalars(select(store.Run))]
    database.engine.dispose()
    assert users == dict(cli.DEMO_ACCOUNTS)
    assert runs == ["done"]
    assert sorted(p.name for p in (demo_home / "demo-data").iterdir()) == sorted(
        p.name for p in (REPO / "packs").iterdir() if (p / "pack.yaml").exists())

    # A second call keeps the accounts and the data.
    capsys.readouterr()
    assert cli.main(["demo", "--home", str(demo_home), "--packs", str(REPO / "packs"),
                     "--prepare-only"]) == 0
    assert "already set up" in capsys.readouterr().out

    app = create_app(Settings(home=demo_home, packs_dirs=[REPO / "packs"],
                              data_roots=[demo_home / "demo-data"], start_worker=False))
    with TestClient(app) as client:
        assert client.get("/api/health").json()["status"] == "ok"
        assert client.get("/api/studies").status_code == 401
        seen = {}
        for name in ("analyst", "decider"):
            signed = client.post("/api/auth/login", headers=HEADERS,
                                 json={"username": name, "password": "demonstration-only"})
            assert signed.status_code == 200
            seen[name] = sum(len(study["runs"]) for study in client.get("/api/studies").json())
            client.post("/api/auth/logout", headers=HEADERS)
        # The first run awaits its reviewer: a decision-maker sees nothing of it yet.
        assert seen == {"analyst": 1, "decider": 0}


def test_demo_password_is_random_and_shown_once(tmp_path: Path, capsys: pytest.CaptureFixture[str],
                                                monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("POLISIGHT_PASSWORD", raising=False)
    monkeypatch.delenv("POLISIGHT_DATABASE_URL", raising=False)
    args = ["demo", "--home", str(tmp_path), "--packs", str(REPO / "packs"), "--units", "300",
            "--no-run", "--prepare-only"]
    assert cli.main(args) == 0
    first = capsys.readouterr().out
    shown = re.search(r"shown once\): (\S+)", first)
    assert shown and len(shown.group(1)) >= 12
    assert cli.main(args) == 0
    assert shown.group(1) not in capsys.readouterr().out
    assert shown.group(1).encode() not in (tmp_path / "polisight.db").read_bytes()


def test_schema_version_is_recorded_and_a_newer_database_is_refused(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'p.db'}"
    database = store.Database(url)
    with database.session() as session:
        row = session.get(store.Setting, store.SCHEMA_KEY)
        assert row is not None and int(row.value) == store.SCHEMA_VERSION
        row.value = str(store.SCHEMA_VERSION + 1)
    database.engine.dispose()
    with pytest.raises(store.SchemaError, match="schema"):
        store.Database(url)


def test_schema_steps_are_applied_in_order(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    url = f"sqlite:///{tmp_path / 'p.db'}"
    store.Database(url).engine.dispose()
    monkeypatch.setattr(store, "SCHEMA_VERSION", store.SCHEMA_VERSION + 2)
    monkeypatch.setitem(store.MIGRATIONS, store.SCHEMA_VERSION - 1,
                        ["CREATE TABLE step_one (id INTEGER)"])
    monkeypatch.setitem(store.MIGRATIONS, store.SCHEMA_VERSION,
                        ["ALTER TABLE step_one ADD COLUMN note TEXT"])
    database = store.Database(url)
    with database.session() as session:
        session.execute(store.text("INSERT INTO step_one (id, note) VALUES (1, 'x')"))
        row = session.get(store.Setting, store.SCHEMA_KEY)
        assert row is not None and int(row.value) == store.SCHEMA_VERSION
    database.engine.dispose()


def test_database_password_comes_from_a_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    args = argparse.Namespace(home=str(tmp_path))
    monkeypatch.delenv("POLISIGHT_DATABASE_URL", raising=False)
    monkeypatch.delenv("POLISIGHT_DATABASE_PASSWORD_FILE", raising=False)
    assert cli._database_url(args) == f"sqlite:///{tmp_path / 'polisight.db'}"
    monkeypatch.setenv("POLISIGHT_DATABASE_URL", "postgresql+psycopg://u:{password}@db:5432/p")
    with pytest.raises(PackError, match="POLISIGHT_DATABASE_PASSWORD_FILE"):
        cli._database_url(args)
    secret = tmp_path / "pw"
    secret.write_text("p@ss/word:1\n", encoding="utf-8")
    monkeypatch.setenv("POLISIGHT_DATABASE_PASSWORD_FILE", str(secret))
    assert cli._database_url(args) == "postgresql+psycopg://u:p%40ss%2Fword%3A1@db:5432/p"


def test_compose_file_keeps_the_stack_closed() -> None:
    compose = yaml.safe_load((REPO / "compose.yaml").read_text(encoding="utf-8"))
    services = compose["services"]
    assert set(services) == {"app", "db"}, "a model server is never part of the default stack"
    assert compose["networks"]["backend"]["internal"] is True
    assert services["db"]["networks"] == ["backend"] and "ports" not in services["db"]
    assert services["app"]["ports"] == ["${POLISIGHT_BIND:-127.0.0.1}:${POLISIGHT_PORT:-8000}:8000"]
    assert services["app"]["read_only"] is True and services["app"]["cap_drop"] == ["ALL"]
    # No password in the file: both services read the secret.
    text = (REPO / "compose.yaml").read_text(encoding="utf-8")
    assert "{password}" in services["app"]["environment"]["POLISIGHT_DATABASE_URL"]
    assert "POSTGRES_PASSWORD:" not in text
    assert any(line.strip() == "secrets/" for line in (REPO / ".gitignore").read_text().splitlines())


def test_image_holds_locked_dependencies_and_no_weights() -> None:
    dockerfile = (REPO / "Dockerfile").read_text(encoding="utf-8")
    assert "pip install --require-hashes -r requirements-runtime.lock" in dockerfile
    assert "npm ci" in dockerfile and "USER polisight" in dockerfile
    for word in ("ollama", "gguf", "safetensors", "huggingface", "curl ", "wget "):
        assert word not in dockerfile.lower()
    runtime = (REPO / "requirements-runtime.lock").read_text(encoding="utf-8")
    full = (REPO / "requirements.lock").read_text(encoding="utf-8")
    pins = lambda text: set(re.findall(r"^([a-z0-9_.\-]+==[^\s\\]+)", text, flags=re.M | re.I))  # noqa: E731
    assert pins(runtime) and pins(runtime) <= pins(full), "the runtime lock is a subset of the full lock"
    assert not {"pytest", "ruff", "mypy"} & {pin.split("==")[0] for pin in pins(runtime)}


def test_open_source_files_are_present_and_hold_no_address() -> None:
    names = ["README.md", "README.fr.md", "LICENSE", "CONTRIBUTING.md", "CODE_OF_CONDUCT.md",
             "SECURITY.md", "CITATION.cff", "CHANGELOG.md", "docs/ADMIN_GUIDE.md", "docs/USER_GUIDE.md",
             "docs/ADMIN_GUIDE.fr.md", "docs/USER_GUIDE.fr.md",
             ".github/PULL_REQUEST_TEMPLATE.md", ".github/ISSUE_TEMPLATE/bug_report.md",
             ".github/ISSUE_TEMPLATE/feature_request.md", ".github/ISSUE_TEMPLATE/config.yml"]
    for name in names:
        path = REPO / name
        assert path.is_file() and path.stat().st_size > 200, name
        assert not re.search(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", path.read_text(encoding="utf-8")), (
            f"{name}: no e-mail address in the repository; reports go through the private channel")
    french = (REPO / "README.fr.md").read_text(encoding="utf-8")
    english = (REPO / "README.md").read_text(encoding="utf-8")
    assert "README.fr.md" in english and "README.md" in french


@pytest.mark.parametrize("name", ["ADMIN_GUIDE", "USER_GUIDE", "PERSONAL_GUIDE"])
def test_french_guides_follow_the_english_ones(name: str) -> None:
    """Same commands, same settings, same sections: a change to one guide must reach the other."""
    english = (REPO / "docs" / f"{name}.md").read_text(encoding="utf-8")
    french = (REPO / "docs" / f"{name}.fr.md").read_text(encoding="utf-8")
    blocks = lambda text: re.findall(r"```\w*\n(.*?)```", text, flags=re.S)  # noqa: E731
    assert blocks(french) == blocks(english)
    code = lambda text: sorted(set(re.findall(r"`([^`\n]+)`", re.sub(r"```.*?```", "", text, flags=re.S))))  # noqa: E731
    assert code(french) == code(english)
    levels = lambda text: [line.split(" ")[0] for line in text.splitlines() if line.startswith("#")]  # noqa: E731
    assert levels(french) == levels(english)
    numbered = lambda text: re.findall(r"^## (\d+)\.", text, flags=re.M)  # noqa: E731
    assert numbered(french) == numbered(english)
    assert f"{name}.fr.md" in english and f"{name}.md" in french
    # A name in italics is a tab of the interface: it is written as the interface shows it.
    interface = (REPO / "web" / "src" / "i18n.tsx").read_text(encoding="utf-8")
    for text in (english, french):
        tabs = re.findall(r"(?<!\*)\*([^*\n]+)\*(?!\*)", text)
        assert tabs or name == "ADMIN_GUIDE"
        for quoted in tabs:
            assert f'"{quoted}"' in interface, quoted


# ------------------------------------------------------------------ a version, and what is said of it


def _unfinished(root: Path) -> list[str]:
    """What still says that nothing is published, or that two files do not agree on the number."""
    read = lambda name: (root / name).read_text(encoding="utf-8")                              # noqa: E731
    number = re.search(r'^version = "([^"]+)"', read("pyproject.toml"), flags=re.M)
    shown = re.search(r'__version__ = "([^"]+)"', read("src/polisight/__init__.py"))
    assert number and shown
    version, problems = number.group(1), []
    if shown.group(1) != version:
        problems.append(f"pyproject.toml says {version}, the application {shown.group(1)}")
    published = "dev" not in version
    plain = version.split(".dev")[0]
    for name, draft in (("docs/RELEASE_NOTES.md", "*Draft:"), ("docs/RELEASE_NOTES.fr.md", "*Brouillon :")):
        notes = read(name)
        if not notes.startswith(f"# PoliSight {plain}\n"):
            problems.append(f"{name} is not about {plain}")
        if (draft in notes) is published:
            problems.append(f"{name}: the line on the draft")
        if set(re.findall(r"blob/(v[^/]+)/", notes)) != {f"v{plain}"}:
            problems.append(f"{name}: links to another version")
        if set(re.findall(r"(?:PoliSight|polisight)-(\d[\d.]*\d)-", notes)) != {plain}:
            problems.append(f"{name}: files of another version")
    if published:
        said = [("README.md", "No version is released yet"), ("README.md", "No version is published yet"),
                ("README.fr.md", "Aucune version n'est encore publiée"),
                ("SECURITY.md", "Until the first release")]
        problems += [f"{name}: \"{words}\"" for name, words in said if words in " ".join(read(name).split())]
        # From the second version on: the installer of this one, and notes that are no longer a draft.
        for name, draft in (("README.md", "in draft"), ("README.fr.md", "en brouillon")):
            if set(re.findall(r"PoliSight-(\d[\d.]*\d)-windows", read(name))) != {plain}:
                problems.append(f"{name}: the installer of another version")
            if draft in read(name):
                problems.append(f"{name}: \"{draft}\"")
        if f"## {plain} (" not in read("CHANGELOG.md"):
            problems.append(f"CHANGELOG.md has no section {plain}")
        if not re.search(rf"^version: \"?{re.escape(plain)}\"?$", read("CITATION.cff"), flags=re.M):
            problems.append("CITATION.cff has not this version")
    return problems


def test_a_version_is_the_same_everywhere_and_is_not_announced_by_halves(tmp_path: Path) -> None:
    """Before a release: `docs/RELEASING.md`, step 2."""
    assert _unfinished(REPO) == []
    # The same files with a published number and nothing else done: each omission is named.
    names = ["pyproject.toml", "src/polisight/__init__.py", "docs/RELEASE_NOTES.md",
             "docs/RELEASE_NOTES.fr.md", "README.md", "README.fr.md", "SECURITY.md", "CHANGELOG.md",
             "CITATION.cff"]
    for name in names:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / name, tmp_path / name)
    if "dev" not in (REPO / "src/polisight/__init__.py").read_text(encoding="utf-8"):
        return
    file = tmp_path / "pyproject.toml"
    file.write_text(re.sub(r"\.dev\d+", "", file.read_text(encoding="utf-8"), count=1), encoding="utf-8")
    found = " | ".join(_unfinished(tmp_path))
    for name in [n for n in names[1:] if n != "SECURITY.md"]:       # it names no version
        assert name.split("/")[-1].split(".")[0] in found or name.endswith("__init__.py"), (name, found)
    assert "the application" in found


@pytest.mark.parametrize("name", ["RELEASE_NOTES"])
def test_the_french_release_notes_say_the_same(name: str) -> None:
    english = (REPO / "docs" / f"{name}.md").read_text(encoding="utf-8")
    french = (REPO / "docs" / f"{name}.fr.md").read_text(encoding="utf-8")
    shape = lambda text: [re.match(r"#+|- |\|", line).group(0) for line in text.splitlines()   # noqa: E731
                          if re.match(r"#+ |- |\|", line)]                                     # type: ignore[union-attr]
    assert shape(french) == shape(english)
    assert set(re.findall(r"`([^`\n]+)`", french)) == set(re.findall(r"`([^`\n]+)`", english))
    assert f"{name}.fr.md" in english and f"{name}.md" in french
