"""Command line output, pack validation and standing rules of the repository."""

from __future__ import annotations

import ast
import copy
import re
from pathlib import Path

import pandas as pd
import pytest
import yaml

from polisight.cli import main
from polisight.core.pack import Pack, PackError, load_pack
from polisight.replicate import mask
from polisight.synth.dz_startup_label import SyntheticStudy
from tests.conftest import PACK_DIR, REPO

LIBRARY = REPO / "src" / "polisight"


def _names(synthetic: SyntheticStudy) -> list[str]:
    frame = pd.read_excel(synthetic.files["b1"], sheet_name="liste des startups", usecols=[2])
    return frame.iloc[:, 0].dropna().astype(str).tolist()


def test_prepare_prints_aggregates_only(synthetic: SyntheticStudy, tmp_path: Path,
                                        capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["prepare", "--pack", str(PACK_DIR), "--data", str(synthetic.out_dir),
                 "--out", str(tmp_path / "run"), "--vault", str(tmp_path / "vault"), "--audit"])
    out = capsys.readouterr().out
    assert code == 0
    assert "space `full`: 700 x 32" in out
    for name in _names(synthetic):
        assert name not in out
    assert "exemple-synthetique" not in out and "SU0" not in out


def test_analyse_prints_aggregates_only(synthetic: SyntheticStudy, tmp_path: Path,
                                        capsys: pytest.CaptureFixture[str]) -> None:
    run = tmp_path / "run"
    assert main(["prepare", "--pack", str(PACK_DIR), "--data", str(synthetic.out_dir),
                 "--out", str(run), "--vault", str(tmp_path / "vault")]) == 0
    capsys.readouterr()
    code = main(["analyse", "--pack", str(PACK_DIR), "--run", str(run)])
    out = capsys.readouterr().out
    assert code == 0
    assert re.search(r"retained k: \d+", out) and "stability k=" in out and "findings:" in out
    assert "validated" not in out  # nothing is validated before a reviewer decides
    for name in _names(synthetic):
        assert name not in out
    assert "exemple-synthetique" not in out and not re.search(r"SU\d{4}", out)
    assert main(["analyse", "--pack", str(PACK_DIR), "--run", str(tmp_path / "absent")]) == 2


def test_replicate_prints_pass_fail_table(synthetic: SyntheticStudy,
                                          capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["replicate", "--pack", str(PACK_DIR), "--data", str(synthetic.out_dir),
                 "--preparation-only"])
    short = capsys.readouterr().out
    assert code == 1 and "k-selection" not in short and "segment" not in short
    code = main(["replicate", "--pack", str(PACK_DIR), "--data", str(synthetic.out_dir)])
    out = capsys.readouterr().out
    assert len(out.splitlines()) > len(short.splitlines()) + 100
    assert not re.search(r"SU\d{4}", out)
    assert code == 1  # synthetic data are not the real data: some targets fail
    assert re.search(r"space `full`: columns\s+33\s+33\s+PASS", out)
    assert re.search(r"audit: B2 / dossiers\s+1142\s+\d+\s+FAIL", out)
    assert "targets pass" in out and "pandas" in out
    for name in _names(synthetic):
        assert name not in out


def test_small_counts_are_masked() -> None:
    assert mask(4, 5) == "<5" and mask(1, 5) == "<5"
    assert mask(0, 5) == "0" and mask(5, 5) == "5" and mask(None, 5) == "n/a"


def test_errors_do_not_print_rows(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "data").mkdir()
    code = main(["prepare", "--pack", str(PACK_DIR), "--data", str(tmp_path / "data"),
                 "--out", str(tmp_path / "run"), "--vault", str(tmp_path / "vault")])
    assert code == 2
    assert "expected exactly one file" in capsys.readouterr().err


def _raw_pack() -> dict[str, object]:
    return yaml.safe_load((PACK_DIR / "pack.yaml").read_text(encoding="utf-8"))


def test_min_cell_cannot_go_below_five() -> None:
    raw = copy.deepcopy(_raw_pack())
    raw["privacy"]["min_cell"] = 3  # type: ignore[index]
    with pytest.raises(ValueError, match="min_cell"):
        Pack.model_validate(raw)
    raw["privacy"]["min_cell"] = 10  # type: ignore[index]
    assert Pack.model_validate(raw).privacy.min_cell == 10


def test_pack_rejects_unknown_fields_and_undocumented_variables(tmp_path: Path) -> None:
    raw = copy.deepcopy(_raw_pack())
    raw["python_code"] = "import os"
    with pytest.raises(ValueError):
        Pack.model_validate(raw)
    raw = copy.deepcopy(_raw_pack())
    raw["dictionary"] = raw["dictionary"][1:]  # type: ignore[index]
    with pytest.raises(ValueError, match="dictionary"):
        Pack.model_validate(raw)
    with pytest.raises(PackError):
        load_pack(tmp_path)


def test_engine_has_no_case_specific_strings() -> None:
    """Case vocabulary belongs to study packs (and to synthetic generators), not to the engine."""
    words = re.compile(r"wilaya|\basf\b|startup|start-up|\balger|dz_|labellis", re.IGNORECASE)
    for path in LIBRARY.rglob("*.py"):
        if "synth" in path.parts:
            continue
        hits = [line for line in path.read_text(encoding="utf-8").splitlines() if words.search(line)]
        assert not hits, f"{path.relative_to(REPO)}: {hits[:3]}"


def test_library_layering_and_no_network_client() -> None:
    """The analytics library imports no web or database dependency, and one module owns the network."""
    web = {"fastapi", "starlette", "sqlalchemy", "uvicorn"}
    web_layer = {"api", "jobs", "store"}           # the application around the library
    forbidden = {"requests", "httpx", "urllib3", "aiohttp",
                 "openai", "ollama", "anthropic", "huggingface_hub", "transformers"}
    network = {"urllib", "socket", "http", "ssl", "ftplib", "smtplib", "asyncio", "socketserver"}
    # The egress guard opens connections; the stub is a loopback server used by tests.
    owners = {"egress.py": network, "stub.py": {"http"}}
    # The program for one computer looks for a free port of that computer. It connects to nothing by itself.
    program = LIBRARY / "personal.py"
    # The assistant of the language model is another program: it downloads from a closed list of addresses
    # (tests/test_setup.py), and has a page of its own.
    assistant = LIBRARY / "setup"
    for path in LIBRARY.rglob("*.py"):
        allowed = owners.get(path.name, set()) if path.parent.name == "llm" else set()
        allowed = {"socket"} if path == program else allowed
        allowed = {"urllib"} if path in (assistant / "sites.py", assistant / "fetch.py") else allowed
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            modules = []
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                modules = [node.module]
            for module in modules:
                top = module.split(".")[0]
                assert top not in forbidden, f"{path.name} imports {module}"
                in_web = path.parent.name in web_layer or path.name == "cli.py" or path == program \
                    or path == assistant / "server.py"
                if not in_web:
                    assert top not in web, f"{path.name} imports {module}"
                    assert not any(module.startswith(f"polisight.{layer}") for layer in web_layer), \
                        f"{path.name} imports {module}"
                assert top not in network - allowed, f"{path.name} imports {module}"


def test_no_data_file_is_tracked() -> None:
    import subprocess
    import sys

    done = subprocess.run([sys.executable, str(REPO / "tools" / "check_data_files.py")],
                          capture_output=True, text=True, cwd=REPO)
    assert done.returncode == 0, done.stdout
