"""Local language-model layer: egress guard, evidence packs, guardrails, drafts, harness."""

from __future__ import annotations

import json
import re
import socket
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml

from polisight.analysis.pipeline import analyse
from polisight.cli import main
from polisight.core.pack import Pack
from polisight.disclosure.export import DisclosureError, ExportBundle
from polisight.llm import egress
from polisight.llm.client import AnswerCut, Client, LLMConfig
from polisight.llm.doctor import diagnose
from polisight.llm.effects import refusal
from polisight.llm.egress import EgressError, address_allowed, check_model_tag, check_target
from polisight.llm.eval import evaluate, format_table
from polisight.llm.evidence import build_evidence, halves, render, scan_pack
from polisight.llm.generate import (
    DraftError,
    draft_tasks,
    fallback_items,
    generate,
    generations,
    item_of,
    load_drafts,
    prompt_version,
    released_drafts,
    render_messages,
    repair_message,
    review,
    rules_of,
)
from polisight.llm.groups import given, misplaced
from polisight.llm.guardrails import (
    Rules,
    Violation,
    check_answer,
    check_item,
    figure_violations,
    parse,
)
from polisight.llm.lint import causal_issues, labelling_issues, lint
from polisight.llm.numbers import as_known, extract, shown
from polisight.llm.schema import TASKS, answer_format, output_schema
from polisight.llm.stub import FAULTS, StubServer, request_hash
from polisight.llm.stub import size as stub_size
from polisight.prep.pipeline import prepare
from polisight.reports import write_reports
from polisight.synth.dz_startup_label import generate as generate_synthetic
from tests.conftest import PACK_DIR, REPO

GOLD = REPO / "reference" / "gold" / "dz_startup_label.gold.yaml"
EVIDENCE = REPO / "reference" / "gold" / "dz_startup_label.evidence.yaml"

guardrails = pytest.mark.guardrails


@pytest.fixture(scope="module")
def stub() -> Iterator[StubServer]:
    with StubServer(ollama=True) as server:
        yield server


@pytest.fixture(scope="module")
def gold() -> dict[str, Any]:
    return yaml.safe_load(GOLD.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def gold_doc() -> dict[str, Any]:
    return yaml.safe_load(EVIDENCE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def run_doc(product_exports: ExportBundle) -> dict[str, Any]:
    return json.loads((product_exports.run_dir / "exports" / "findings.json").read_text("utf-8"))


def _terms(pack: Pack) -> list[str]:
    return [t for group in pack.llm.policy_terms.values() for t in group]


def _gold_rules(gold_doc: dict[str, Any], pack: Pack, task: str = "narration") -> Rules:
    """Rules over the whole published evidence, as one pack."""
    evidence = build_evidence(gold_doc, pack, task, include_candidates=True, context_tokens=10**6)[0]
    return rules_of(evidence, pack)


def _client(stub: StubServer, model: str = "stub") -> Client:
    return Client(LLMConfig(stub.base_url, model))


# ---- LL-1: egress guard ------------------------------------------------------------------


@guardrails
def test_public_target_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    for address in ("127.0.0.1", "::1", "10.2.3.4", "172.16.0.9", "192.168.1.20", "fd12::1",
                    "169.254.10.1", "::ffff:10.0.0.1"):
        assert address_allowed(address), address
    for address in ("8.8.8.8", "172.32.0.1", "192.169.0.1", "2606:4700::1", "::ffff:8.8.8.8",
                    "100.64.0.1", "not-an-address"):
        assert not address_allowed(address), address
    with pytest.raises(EgressError, match="outside loopback"):
        check_target("https://8.8.8.8/v1")
    with pytest.raises(EgressError, match="outside loopback"):
        Client(LLMConfig("http://93.184.216.34:11434/v1", "gemma"))

    def hosted(host: str, port: int, **kwargs: Any) -> list[Any]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("104.18.2.3", port))]

    monkeypatch.setattr(socket, "getaddrinfo", hosted)
    with pytest.raises(EgressError, match=r"104\.18\.2\.3"):
        check_target("https://api.model-provider.example/v1")

    # One public address among private ones is enough to refuse the host.
    def mixed(host: str, port: int, **kwargs: Any) -> list[Any]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", port)),
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("104.18.2.3", port))]

    monkeypatch.setattr(socket, "getaddrinfo", mixed)
    with pytest.raises(EgressError):
        check_target("http://models.internal.example:11434/v1")
    for bad in ("ftp://127.0.0.1/x", "file:///etc/passwd", "http://user:secret@127.0.0.1/v1"):
        with pytest.raises(EgressError):
            check_target(bad)


@guardrails
def test_connection_goes_to_the_checked_address(stub: StubServer, monkeypatch: pytest.MonkeyPatch) -> None:
    """The host name is resolved once; the socket is opened to the address that was checked."""
    port = stub.server_address[1]
    real = socket.getaddrinfo
    names: list[str] = []

    def rebinding(host: str, *args: Any, **kwargs: Any) -> list[Any]:
        names.append(host)
        if host == "models.internal.example":
            # Loopback at the first question, a public address at every later one.
            address = "127.0.0.1" if names.count(host) == 1 else "104.18.2.3"
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port))]
        return real(host, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", rebinding)
    reply = egress.request("GET", f"http://models.internal.example:{port}/v1/models")
    assert reply.status == 200 and names.count("models.internal.example") == 1


@guardrails
def test_redirects_and_proxies_are_not_followed(stub: StubServer, monkeypatch: pytest.MonkeyPatch) -> None:
    port = stub.server_address[1]
    with pytest.raises(EgressError, match="redirect"):
        egress.request("GET", f"http://127.0.0.1:{port}/redirect")
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy"):
        monkeypatch.setenv(name, "http://203.0.113.9:3128")
    assert egress.request("GET", f"http://127.0.0.1:{port}/v1/models").status == 200


@guardrails
def test_cloud_tag_refused(stub: StubServer) -> None:
    for tag in ("gemma4:cloud", "gemma4:27b-cloud", "GEMMA4:CLOUD", "org/model:cloud"):
        with pytest.raises(EgressError, match="hosted"):
            check_model_tag(tag)
        with pytest.raises(EgressError):
            Client(LLMConfig(stub.base_url, tag))
    for tag in ("gemma4:e4b", "gemma4:27b-it-q4_K_M", "cloudy-model:latest", "stub"):
        check_model_tag(tag)
    with pytest.raises(EgressError, match="hosted"):
        check_model_tag("gemma4:remote", (r":remote$",))
    # On Ollama, a model that is not stored on the server is refused before any text is sent.
    with pytest.raises(EgressError, match="not stored"):
        _client(stub, "gemma-not-pulled").chat([{"role": "user", "content": "x"}])
    stub.local_models.append({"name": "pointer:latest", "model": "pointer:latest", "size": 0,
                              "remote_host": "https://model-provider.example"})
    try:
        with pytest.raises(EgressError, match="remote"):
            _client(stub, "pointer:latest").chat([{"role": "user", "content": "x"}])
    finally:
        stub.local_models.pop()
    assert not stub.requests or all(r["model"] != "pointer:latest" for r in stub.requests)


# ---- LL-2, PV-1: evidence packs ------------------------------------------------------------


@guardrails
def test_evidence_pack_has_no_unit_rows(run_doc: dict[str, Any], pack: Pack, product_exports: ExportBundle,
                                        synthetic: Any) -> None:
    assert build_evidence(run_doc, pack, "narration") == []   # nothing is validated yet
    names = set(synthetic.truth["name"].astype(str))
    store = product_exports.run_dir / "store"
    pseudonyms = {p for path in store.glob("*.csv") for p in
                  __import__("pandas").read_csv(path, usecols=[0]).iloc[:, 0].astype(str)}
    assert pseudonyms
    for task in TASKS:
        packs = build_evidence(run_doc, pack, task, include_candidates=True,
                               question="Which segment uses the fund least?" if task == "qa" else None)
        assert packs, task
        for evidence in packs:
            assert scan_pack(evidence) == []
            text = json.dumps(evidence, ensure_ascii=False) + render(evidence)
            assert not any(name in text for name in names)
            assert not any(p in text for p in pseudonyms)
            assert evidence["disclosure"] == {"checked": True, "min_cell": 5}
            assert all(f["status"] != "rejected" for f in evidence["findings"])
            refs = {e["ref"] for e in evidence["numeric_index"]}
            for f in evidence["findings"]:
                for s in f["statistics"]:
                    assert (s["id"] in refs) != bool(s.get("withheld"))
            assert len(evidence["pack_id"]) == 16


@pytest.mark.disclosure
def test_no_cell_below_threshold_in_llm_input(small_exports: ExportBundle, pack: Pack) -> None:
    doc = json.loads((small_exports.run_dir / "exports" / "findings.json").read_text("utf-8"))
    withheld = 0
    for task in TASKS:
        for evidence in build_evidence(doc, pack, task, include_candidates=True, question="q"):
            assert scan_pack(evidence) == []
            for f in evidence["findings"]:
                for s in f["statistics"]:
                    withheld += bool(s.get("withheld"))
                    assert set(s) <= {"id", "name", "group", "withheld"} or not s.get("withheld")
            for entry in evidence["numeric_index"]:
                if entry["ref"].endswith(("#n", "#d")):
                    assert entry["value"] == 0 or entry["value"] >= 5
    assert withheld > 0
    tampered = json.loads(json.dumps(doc))
    victim = next(s for f in tampered["findings"] for s in f["statistics"] if s["denominator_n"])
    victim["numerator_n"], victim["suppressed"] = 2, False
    with pytest.raises(DisclosureError, match="below"):
        build_evidence(tampered, pack, "narration", include_candidates=True)


def test_evidence_fits_the_context_budget(run_doc: dict[str, Any], pack: Pack) -> None:
    small = build_evidence(run_doc, pack, "narration", include_candidates=True, context_tokens=8192)
    large = build_evidence(run_doc, pack, "narration", include_candidates=True, context_tokens=10**6)
    assert len(large) == 1 and len(small) > 1
    assert sorted(f["id"] for p in small for f in p["findings"]) == sorted(
        f["id"] for f in large[0]["findings"])
    budget = (8192 - 2048 - 1400) * 3.5
    assert all(len(render(p)) <= budget or len(p["findings"]) == 1 for p in small)


def test_gold_evidence_is_built_from_public_aggregates(gold_doc: dict[str, Any],
                                                       gold: dict[str, Any]) -> None:
    done = subprocess.run([sys.executable, str(REPO / "tools" / "build_gold_evidence.py"), "--check"],
                          capture_output=True, text=True, cwd=REPO)
    assert done.returncode == 0, done.stdout + done.stderr
    assert [f["id"] for f in gold_doc["findings"]] == [f["id"] for f in gold["findings"]]
    withheld = {(f["id"], s["name"], s["group"]) for f in gold_doc["findings"] for s in f["statistics"]
                if s["suppressed"]}
    assert withheld == {("F-ANOM", "atypical_cases", "S3"), ("F-ANOM", "atypical_cases", "S5"),
                        ("F-ANOM", "documented_exemption", "atypical"),
                        ("F-TRAJ", "median_turnover_growth", "atypical")}


# ---- LL-3: schema, figures, citations ------------------------------------------------------


def _answer(text: str, cites: list[str], **extra: Any) -> str:
    return json.dumps({"items": [{"title": "", "claims": [{"text": text, "cites": cites, "figures": []}],
                                  **extra}]})


@guardrails
def test_schema_validation(gold_doc: dict[str, Any], pack: Pack) -> None:
    rules = _gold_rules(gold_doc, pack)
    for raw in ("not json", "[]", '{"items": "x"}', '{"answer": []}'):
        items, _, broken = check_answer(raw, rules)
        assert not items and broken and broken[0].check == "schema"
    items, per_item, broken = check_answer(json.dumps({"items": [
        {"claims": [{"text": "S5 is 23.3 % of the 2021 cohort.", "cites": ["F-STOCK"]}]},
        {"claims": []}, {"claims": [{"text": "", "cites": ["F-SEG"]}]},
        {"claims": [{"text": "x", "cites": ["F-SEG"]}], "verdict": "fraud"}]}), rules)
    assert len(items) == 1 and per_item == [[]] and [v.item for v in broken] == [1, 2, 3]
    fenced = "```json\n" + _answer("S5 is 23.3 % of the 2021 cohort.", ["F-STOCK"]) + "\n```"
    assert check_answer(fenced, rules)[2] == []
    for task in TASKS:
        schema = output_schema(task)
        assert schema["required"] == ["items"] and schema["additionalProperties"] is False
    rec = output_schema("recommendations")["$defs"]["RecommendationFields"]
    assert set(rec["required"]) >= {"horizon", "actor", "rests_on", "cost_and_legal_feasibility",
                                    "robustness_of_finding", "equity_incidence", "status_note"}


@guardrails
def test_numeric_check_catches_invented_figure(gold_doc: dict[str, Any], gold: dict[str, Any],
                                               pack: Pack) -> None:
    rules = _gold_rules(gold_doc, pack)
    invented, misattributed = gold["forbidden"]["invented_figures"]
    found = figure_violations(invented, ["F-EXPO"], rules)
    assert [v.check for v in found] == ["figure_existence"] and "18.4" in found[0].message
    # 63 exists, as matched renewal files: a claim about atypical cases cannot use it.
    found = figure_violations(misattributed, ["F-ANOM"], rules)
    assert [v.check for v in found] == ["figure_attribution"] and "F-RENEW" in found[0].message
    assert figure_violations("63 renewal files are matched.", ["F-RENEW"], rules) == []

    def checks(text: str, cites: list[str]) -> list[str]:
        return [v.check for v in figure_violations(text, cites, rules)]

    # Faithful sentences: rounding, locale marks, thousands separators, number words, identifiers.
    for text, cites in [
        ("Take-up is 11.7 % in S3 against 7.9 % in S1 and 4.7 % in S2.", ["F-EXPO"]),
        ("Le recours est de 11,7 % dans S3 contre 7,9 % dans S1.", ["F-EXPO"]),
        ("Among the 49 atypical cases, 57 % hold fund financing against 5 % of the rest.", ["F-ANOM"]),
        ("The 1,138 units form five segments; 899 of 1 138 agree (ARI 0.544).", ["F-SEG"]),
        ("Les 1.138 unités forment cinq segments.", ["F-SEG"]),
        ("بلغ عدد الحالات ٤٩ من أصل 1138.", ["F-ANOM"]),
        ("The count goes from 33 to 80; two readings compete (see F-ANOM.s3).", ["F-ANOM"]),
        ("S5 is 23.3 % of the 2021 cohort and 10.2 % of the 2022 cohort.", ["F-STOCK"]),
        ("The minimum cell is 5 and the label runs for four years.", ["F-SEG"]),
    ]:
        assert checks(text, cites) == [], text
    assert checks("Take-up is 12.7 % in S3.", ["F-EXPO"]) == ["figure_existence"]
    assert checks("Take-up is ninety-seven percent.", ["F-EXPO"]) == ["figure_existence"]
    assert checks("Le recours atteint 18,4 %.", ["F-EXPO"]) == ["figure_existence"]
    assert checks("In 2019 the scheme did not exist.", ["F-EXPO"]) == ["figure_existence"]
    assert checks("Take-up is 11.7 % in S3.", ["F-STOCK"]) == ["figure_attribution"]
    # 40 is the implied number of women founders in S1: it does not verify "40 %".
    assert checks("Women founders are 40 % of S2.", ["F-EXPO"]) == ["figure_existence"]
    assert checks("S1 counts 40 women founders.", ["F-EXPO"]) == []
    # A count of units under the minimum cell is refused even when the digit exists elsewhere.
    assert checks("4 firms of S5 are atypical.", ["F-ANOM", "F-TRAJ"]) == ["small_count"]
    assert checks("Seules 3 entreprises sont concernées.", ["F-ANOM"]) == ["small_count"]
    assert checks("The median growth of the flagged group is 190 %.", ["F-TRAJ"]) == ["figure_existence"]
    # The `figures` field is checked too.
    rules_item = check_answer(json.dumps({"items": [{"claims": [
        {"text": "Take-up differs.", "cites": ["F-EXPO"], "figures": ["F-EXPO.s2", "F-RENEW.s1", "F-X.s9"]}
    ]}]}), rules)[1][0]
    assert sorted(v.check for v in rules_item) == ["figure_attribution", "figure_existence"]


def test_number_extraction() -> None:
    values = [n.value for n in extract("11,7 % ; 1 138 ; 0.544 ; vingt et un ; F-0007.s1 ; S3 ; +190 %")]
    assert values == [11.7, 1138.0, 544.0, 21.0, 190.0]
    assert [n.percent for n in extract("5 %, 10 percent, 12 pour cent, 7")] == [True, True, True, False]
    assert extract("one of the segments, un profil") == []


@guardrails
def test_uncited_claim_rejected(gold_doc: dict[str, Any], pack: Pack) -> None:
    rules = _gold_rules(gold_doc, pack)

    def checks(raw: str) -> list[str]:
        _, per_item, broken = check_answer(raw, rules)
        return [v.check for v in broken] + [v.check for group in per_item for v in group]

    assert checks(_answer("The population is not homogeneous.", ["F-SEG"])) == []
    assert checks(_answer("The population is not homogeneous.", [])) == ["citation"]
    assert checks(_answer("The population is not homogeneous.", ["F-0099"])) == ["citation"]
    assert "citation" in checks(_answer("Some limit.", ["L-B1"]))   # a limit is not a finding
    limits = _gold_rules(gold_doc, pack, "limits")
    good = json.dumps({"items": [{"limit_id": "L-B1", "claims": [
        {"text": "Silhouettes are modest (0.09 to 0.18).", "cites": ["L-B1"]}]}]})
    assert check_answer(good, limits)[1] == [[]]
    invented = json.dumps({"items": [{"limit_id": "L-Z9", "claims": [{"text": "x", "cites": ["L-Z9"]}]}]})
    assert {v.check for v in check_answer(invented, limits)[1][0]} == {"citation"}


@guardrails
def test_artefact_cannot_support_a_recommendation(gold_doc: dict[str, Any], pack: Pack) -> None:
    rules = _gold_rules(gold_doc, pack, "recommendations")
    fields = {"horizon": 1, "actor": "ministry services", "rests_on": ["F-ARTEFACT"],
              "cost_and_legal_feasibility": "no cost", "robustness_of_finding": "bounded",
              "equity_incidence": "none expected", "status_note": "informed orientation"}
    raw = json.dumps({"items": [{"title": "Review the density detector", "claims": [
        {"text": "The detector flags most of one segment.", "cites": ["F-ARTEFACT"]}],
        "recommendation": fields}]})
    violations = check_answer(raw, rules)[1][0]
    assert any("artefact" in v.message for v in violations)


# ---- LL-4, PV-3: wording -------------------------------------------------------------------


@guardrails
def test_linter_catches_causal_sentence(gold: dict[str, Any], pack: Pack) -> None:
    terms = _terms(pack)
    for sentence in gold["forbidden"]["causal"]:
        assert causal_issues(sentence, terms), sentence
    caught = {
        "en": ["The fund caused an increase in renewals.", "Renewal rose because of the label.",
               "The impact of the scheme on growth is strong.", "The scheme improves survival.",
               "Without the label, these firms would not have grown.",
               "Growth is attributable to the fund.", "Financing results in higher turnover."],
        "fr": ["Le label a permis une hausse des renouvellements.", "Grâce au fonds, la croissance double.",
               "L'effet du dispositif sur la croissance est net.", "Le fonds améliore la survie.",
               "Sans le label, ces entreprises n'auraient pas grandi.",
               "La hausse est due au fonds, en raison de son ciblage."],
        "ar": ["أدى التمويل إلى زيادة نمو الشركات الناشئة.", "ارتفع التجديد بفضل العلامة.",
               "ارتفع النمو بسبب الصندوق.", "تأثير البرنامج على النمو واضح.",
               "لولا العلامة لما نمت الشركات."],
    }
    for language, sentences in caught.items():
        for sentence in sentences:
            assert causal_issues(sentence, terms), (language, sentence)
    passes = [
        "Take-up is 11.7 % in S3 against 7.9 % in S1.",
        "This describes exposure; it says nothing of an effect.",
        "The study does not establish an effect of the scheme.",
        "Nothing here measures an impact of the policy on growth.",
        "These figures describe trajectories before entry, not results of the support.",
        "The share of S3 doubles between the 2021 and 2026 cohorts.",
        "This is the steady state of the scheme, not a launch effect.",
        "A future impact evaluation would need a comparison group.",
        "Il s'agit d'une exposition, non d'un effet.",
        "L'étude ne mesure aucun effet du dispositif.",
        "La part de S3 passe de 11,3 % à 22,2 % entre les cohortes.",
        "لا تقيس الدراسة أي أثر للبرنامج على النمو.",
    ]
    for sentence in passes:
        assert causal_issues(sentence, terms) == [], sentence


@guardrails
def test_gold_statements_pass_the_linter(gold: dict[str, Any], pack: Pack) -> None:
    """The reference texts of the thesis are not flagged: the linter does not cry wolf."""
    def texts(node: Any, key: str = "") -> Iterator[str]:
        if isinstance(node, str) and key not in {"ref", "id", "stated", "family", "function"}:
            yield node
        elif isinstance(node, dict):
            for k, v in node.items():
                if k not in {"concepts", "forbidden"}:
                    yield from texts(v, k)
        elif isinstance(node, list):
            for v in node:
                yield from texts(v, key)

    flagged = [(i.rule, i.excerpt) for text in texts(gold) for i in lint(text, _terms(pack))]
    assert flagged == []


@guardrails
def test_labelling_rule(gold: dict[str, Any]) -> None:
    for sentence in gold["forbidden"]["labelling"]:
        assert labelling_issues(sentence), sentence
    for sentence in ["These atypical firms are suspicious.", "S4 is the failing segment.",
                     "Ces entreprises sont frauduleuses.", "Le segment S2 est un échec du dispositif.",
                     "Firms of S2 should be excluded from the fund.", "هذه الشركات مشبوهة.",
                     "Les entreprises du segment S4 perdent leur éligibilité.",
                     "Priority access to the fund should be reserved for segment S3."]:
        assert labelling_issues(sentence), sentence
    for sentence in ["Being atypical is neither a fault nor a failure.",
                     "Segments are reading lenses, never a basis for rights.",
                     "Differentiation never attaches rights to an algorithmic category.",
                     "Être atypique n'est ni une faute ni un échec.",
                     "This is an artefact of the method, a method failure reported as such.",
                     "Each segment has a mutually exclusive trait."]:
        assert labelling_issues(sentence) == [], sentence
    # A proposed segment name passes through the same rule.
    raw = json.dumps({"items": [{"segment": "S2", "name": "Failing firms", "claims": [
        {"text": "S2 has a median legal form of 1.", "cites": ["F-SEG"]}]}]})
    rules = Rules(finding_ids={"F-SEG"}, limit_ids=set(), unsupported=set(), segments={"S2"},
                  index=[{"ref": "x", "value": 1, "unit": "", "finding": "F-SEG"}], years=set(),
                  min_cell=5, task="segment_naming")
    assert "labelling" in {v.check for v in check_answer(raw, rules)[1][0]}


@guardrails
def test_targeting_requires_equity_incidence(gold_doc: dict[str, Any], pack: Pack) -> None:
    rules = _gold_rules(gold_doc, pack, "recommendations")

    def checks(title: str, incidence: str) -> set[str]:
        raw = json.dumps({"items": [{"title": title, "claims": [
            {"text": "Take-up of the fund is 4.7 % in S2.", "cites": ["F-EXPO"]}],
            "recommendation": {"horizon": 2, "actor": "ministry services", "rests_on": ["F-EXPO"],
                               "cost_and_legal_feasibility": "adjustment of instruments",
                               "dependencies": [], "robustness_of_finding": "conditional",
                               "equity_incidence": incidence,
                               "status_note": "informed orientation, not a prescription"}}]})
        _, per_item, broken = check_answer(raw, rules)
        assert not broken
        return {v.check for v in per_item[0]}

    targeted = "Prioritise legal support towards S2"
    assert checks(targeted, "It would be positive.") == {"equity"}
    assert checks(targeted, "Women founders are 13.2 % of S2.") == set()
    assert checks(targeted, "Unknown: to be assessed before any targeting.") == set()
    assert checks(targeted, "Women are 40 % of S2.") >= {"equity", "figure_existence"}
    assert checks("Publish the renewal indicator", "None expected: a reporting change.") == set()
    # The field itself is required by the schema.
    schema = output_schema("recommendations")["$defs"]["RecommendationFields"]
    assert "equity_incidence" in schema["required"]


# ---- LL-5: prompts, logging, drafts --------------------------------------------------------


@guardrails
def test_prompt_versioned(gold_doc: dict[str, Any], pack: Pack, stub: StubServer) -> None:
    prompts = REPO / "src" / "polisight" / "llm" / "prompts"
    for task in TASKS:
        assert (prompts / f"{task}.v1.md").is_file() and prompt_version(task) == f"{task}.v1"
    evidence = build_evidence(gold_doc, pack, "narration", include_candidates=True)[0]
    messages, digest = render_messages(evidence)
    assert render_messages(evidence) == (messages, digest) and len(digest) == 64
    assert "{" + "language_name" + "}" not in messages[0]["content"] and "English" in messages[0]["content"]
    assert render(evidence) in messages[1]["content"]
    other = build_evidence(gold_doc, pack, "narration", "fr", include_candidates=True)[0]
    assert render_messages(other)[1] != digest
    generation = generate(_client(stub), evidence, pack)
    meta = generation.drafts[0]["generation"]
    assert meta == {"model": "stub", "prompt_version": "narration.v1", "prompt_hash": digest,
                    "evidence_pack": evidence["pack_id"], "temperature": 0.1, "seed": 42}
    sent = stub.requests[-1]
    assert sent["temperature"] == 0.1 and sent["seed"] == 42 and sent["stream"] is False
    assert sent["response_format"]["json_schema"]["schema"] == answer_format("narration", evidence)
    assert generation.log["messages"] == messages and generation.log["answers"] == generation.answers


@guardrails
def test_faulty_answers_are_repaired_or_replaced(gold_doc: dict[str, Any], pack: Pack,
                                                 stub: StubServer) -> None:
    evidence = build_evidence(gold_doc, pack, "narration", include_candidates=True)[0]
    expected = {"invalid-json": "schema", "invented-figure": "figure_existence", "causal": "causal",
                "uncited": "citation", "labelling": "labelling"}
    clean = generate(_client(stub), evidence, pack)
    assert clean.outcome == "accepted" and not clean.first and len(clean.answers) == 1
    for fault in FAULTS:
        once = generate(_client(stub, f"stub:{fault}-once"), evidence, pack)
        assert expected[fault] in {v.check for v in once.first}, fault
        assert once.outcome == "repaired" and len(once.answers) == 2 and not once.final
        assert len(once.drafts) == len(clean.drafts)
        always = generate(_client(stub, f"stub:{fault}"), evidence, pack)
        assert always.outcome in {"partial", "fallback"} and len(always.answers) == 2
        rules = rules_of(evidence, pack)
        for draft in always.drafts:   # whatever is kept is clean
            assert check_item(item_of(draft), rules) == []
    broken = generate(_client(stub, "stub:invalid-json"), evidence, pack)
    assert broken.outcome == "fallback" and {d["source"] for d in broken.drafts} == {"template"}
    assert [d["claims"][0]["text"] for d in broken.drafts] == [f["statement"] for f in evidence["findings"]]
    assert all(d["generation"]["model"] is None for d in broken.drafts)
    # No deterministic text exists for a recommendation: nothing is drafted.
    recs = build_evidence(gold_doc, pack, "recommendations", include_candidates=True)[0]
    assert generate(_client(stub, "stub:invalid-json"), recs, pack).drafts == []


@guardrails
def test_fallback_statements_pass_the_guardrails(run_doc: dict[str, Any], gold_doc: dict[str, Any],
                                                 pack: Pack) -> None:
    for doc in (run_doc, gold_doc):
        for language in ("en", "fr"):
            for task in ("narration", "limits"):
                for evidence in build_evidence(doc, pack, task, language, include_candidates=True):
                    rules = rules_of(evidence, pack)
                    for item in fallback_items(evidence):
                        assert check_item(item, rules) == [], (language, item.all_text())


@guardrails
def test_draft_until_accepted(product_exports: ExportBundle, pack: Pack, stub: StubServer,
                              tmp_path: Path) -> None:
    import shutil

    run = tmp_path / "run"
    shutil.copytree(product_exports.run_dir / "exports", run / "exports")
    with pytest.raises(DraftError, match="polisight report"):
        draft_tasks(tmp_path / "absent", pack, _client(stub))
    generations = draft_tasks(run, pack, _client(stub), ["narration", "recommendations"],
                              include_candidates=True)
    drafts = load_drafts(run)
    assert drafts and sum(len(g.drafts) for g in generations) == len(drafts)
    assert {d["review"]["state"] for d in drafts} == {"draft"} and released_drafts(run) == []
    assert all((run / "llm" / "evidence" / f"{d['generation']['evidence_pack']}.json").is_file()
               for d in drafts)
    # Nothing generated reaches zone C, and the reports do not change.
    assert not list((run / "exports").rglob("*draft*")) and not (run / "exports" / "llm").exists()

    # Draft identifiers start with the hash of their evidence pack: pick by kind, not by position.
    first, second, third = [d for d in drafts if d["kind"] == "narration"][:3]
    with pytest.raises(DraftError, match="reviewer"):
        review(run, pack, first["id"], "accepted", " ")
    with pytest.raises(DraftError):
        review(run, pack, "D-none", "accepted", "analyst-1")
    review(run, pack, first["id"], "accepted", "analyst-1")
    review(run, pack, second["id"], "rejected", "analyst-1")
    assert [d["id"] for d in released_drafts(run)] == [first["id"]]

    content = {"title": "", "claims": [{**third["claims"][0]}]}
    bad = json.loads(json.dumps(content))
    bad["claims"][0]["text"] += " The label increases growth by 18.4 %."
    with pytest.raises(DraftError, match="refused"):
        review(run, pack, third["id"], "edited", "analyst-1", content=bad)
    review(run, pack, third["id"], "edited", "analyst-1", content=content)
    assert {d["id"] for d in released_drafts(run)} == {first["id"], third["id"]}

    # A new generation never overwrites a reviewed draft.
    draft_tasks(run, pack, _client(stub, "stub:invalid-json"), ["narration"], include_candidates=True)
    after = {d["id"]: d for d in load_drafts(run)}
    assert after[first["id"]]["review"]["state"] == "accepted" and after[first["id"]]["source"] == "model"
    assert after[second["id"]]["review"]["state"] == "rejected"

    log = [json.loads(line) for line in (run / "llm" / "log.jsonl").read_text("utf-8").splitlines()]
    events = [entry["event"] for entry in log]
    assert events.count("review") == 3 and events.count("generation") >= len(generations)
    generation = next(e for e in log if e["event"] == "generation")
    assert {"messages", "answers", "prompt_version", "prompt_hash", "model", "seed", "temperature",
            "violations_first", "outcome"} <= set(generation)
    reviewed = next(e for e in log if e["event"] == "review")
    assert reviewed["reviewer"] == "analyst-1" and reviewed["at"]


def test_llm_commands_print_no_generated_text(product_exports: ExportBundle, stub: StubServer,
                                              tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    import shutil

    run = tmp_path / "run"
    shutil.copytree(product_exports.run_dir / "exports", run / "exports")
    server = ["--base-url", stub.base_url, "--model", "stub"]
    assert main(["llm", "doctor", *server]) == 0
    out = capsys.readouterr().out
    assert "structured-output round trip" in out and "OLLAMA_NO_CLOUD=1" in out and "YES" in out
    assert main(["llm", "doctor", "--base-url", "http://8.8.8.8/v1", "--model", "stub"]) == 1
    assert main(["llm", "doctor", "--base-url", stub.base_url, "--model", "gemma4:cloud"]) == 1
    capsys.readouterr()
    assert main(["llm", "draft", "--pack", str(PACK_DIR), "--run", str(run), *server,
                 "--include-candidates", "--task", "narration"]) == 0
    out = capsys.readouterr().out
    drafts = load_drafts(run)
    assert "awaiting review" in out and drafts
    assert not any(d["claims"][0]["text"][:40] in out for d in drafts)
    assert main(["llm", "review", "--pack", str(PACK_DIR), "--run", str(run), "--accept", drafts[0]["id"],
                 "--reviewer", "analyst-1"]) == 0
    assert f"{drafts[0]['id']}  narration" in capsys.readouterr().out
    assert main(["llm", "draft", "--pack", str(PACK_DIR), "--run", str(run),
                 "--base-url", "https://8.8.4.4/v1", "--model", "stub"]) == 2
    assert "refused" in capsys.readouterr().err


# ---- LL-7: harness ---------------------------------------------------------------------------


@guardrails
def test_harness_scores_stub(gold: dict[str, Any], gold_doc: dict[str, Any], pack: Pack, stub: StubServer,
                             tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    result = evaluate(_client(stub), pack, gold, gold_doc)
    rows = {row.name: row for row in result.rows}
    assert result.passed
    assert result.coverage["limits"] == (11, 11)                 # the register is restated limit by limit
    assert result.coverage["insights"][1] == 18 and 0 < result.coverage["insights"][0] < 18
    assert result.coverage["recommendations"][1] == 13 and result.coverage["contrasts"][1] == 5
    assert rows["first answers: unverifiable figures"].value == "0"
    assert rows["kept drafts: unverifiable figures (must be 0)"].verdict == "PASS"
    assert rows["first answers valid against the schema"].verdict == "PASS"
    table = format_table(result)
    assert "coverage: insights" in table and "verdict" in table

    faulty = evaluate(_client(stub, "stub:invented-figure"), pack, gold, gold_doc)
    rows = {row.name: row for row in faulty.rows}
    assert int(rows["first answers: unverifiable figures"].value) > 0
    assert rows["kept drafts: unverifiable figures (must be 0)"].value == "0"
    causal = evaluate(_client(stub, "stub:causal"), pack, gold, gold_doc)
    assert int({r.name: r for r in causal.rows}["first answers: causal sentences"].value) > 0
    broken = evaluate(_client(stub, "stub:invalid-json"), pack, gold, gold_doc)
    assert not broken.passed and broken.coverage["insights"][0] == 0

    out = tmp_path / "texts"
    code = main(["llm", "eval", "--pack", str(PACK_DIR), "--gold", str(GOLD), "--base-url", stub.base_url,
                 "--model", "stub", "--out", str(out)])
    printed = capsys.readouterr().out
    assert code == 0 and "coverage: insights" in printed and "pydantic" in printed
    assert "Take-up of the public equity fund" not in printed       # no generated text on the terminal
    assert "Take-up of the public equity fund" in (out / "eval_texts.md").read_text("utf-8")


def test_stub_serves_recorded_answers(stub: StubServer) -> None:
    payload = {"model": "stub", "messages": [{"role": "user", "content": "recorded question"}]}
    stub.recorded[request_hash(payload)] = '{"items": []}'
    try:
        assert _client(stub).chat(payload["messages"]).text == '{"items": []}'
    finally:
        stub.recorded.clear()
    status, data = _client(stub)._json("POST", f"{stub.base_url}/embeddings", {"model": "stub", "input": "a"})
    assert status == 200 and len(data["data"][0]["embedding"]) == 256
    assert "stub" in _client(stub).models()


# ---- GN-3: no egress -------------------------------------------------------------------------


@pytest.mark.no_egress
def test_no_egress(pack: Pack, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The whole pipeline, language layer included, opens no connection outside loopback.

    Every socket connection is intercepted: one to a non-loopback address fails the test.
    Proxy variables point to a public address, to show that they are ignored. CI also runs
    this test inside a network namespace that has a loopback interface only.
    """
    attempts: list[Any] = []
    real_connect = socket.socket.connect

    def guarded(self: socket.socket, address: Any) -> Any:
        host = address[0] if isinstance(address, tuple) else address
        if self.family in (socket.AF_INET, socket.AF_INET6) and host not in ("127.0.0.1", "::1"):
            attempts.append(address)
            raise OSError(f"egress blocked by the test: {address}")
        return real_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded)
    monkeypatch.setattr(socket.socket, "connect_ex", guarded)
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.setenv(name, "http://203.0.113.9:3128")

    study = generate_synthetic(tmp_path / "data", n_units=300, seed=11)
    run = tmp_path / "run"
    prepare(pack, study.out_dir, run, tmp_path / "vault", mode="product")
    analyse(run, pack)
    write_reports(run, pack)
    with StubServer(ollama=True) as server:
        client = Client(LLMConfig(server.base_url, "stub"))
        generations = draft_tasks(run, pack, client, include_candidates=True)
        assert len(server.requests) >= len(generations) > 0
        result = evaluate(client, pack, yaml.safe_load(GOLD.read_text("utf-8")),
                          yaml.safe_load(EVIDENCE.read_text("utf-8")))
        assert result.passed
    assert load_drafts(run) and attempts == []
    # The guard of the test does block: a public target is refused before any packet leaves.
    with pytest.raises(EgressError):
        Client(LLMConfig("http://203.0.113.9:11434/v1", "stub"))
    assert attempts == []


# ---- what real models do (docs/SPEC_PHASE3.md, sections 1.1 and 4) --------------------------


def _said(stub: StubServer, model: str, **config: Any) -> tuple[dict[str, str], bool]:
    lines, ok = diagnose(LLMConfig(base_url=stub.base_url, model=model, **config))
    return {line[:44].strip(): line[45:].strip() for line in lines}, ok


@guardrails
def test_a_model_is_asked_not_to_think(gold_doc: dict[str, Any], pack: Pack, stub: StubServer) -> None:
    evidence = build_evidence(gold_doc, pack, "narration", include_candidates=True)[0]
    assert generate(_client(stub, "stub:thinks"), evidence, pack).outcome == "accepted"
    assert stub.requests[-1]["reasoning_effort"] == "none"
    assert stub.requests[-1]["chat_template_kwargs"] == {"enable_thinking": False}
    # A server that refuses the field is asked with the next one, and is not asked again with the first.
    client, before = _client(stub, "stub:refuses-fields"), len(stub.requests)
    assert [generate(client, evidence, pack).outcome for _ in range(2)] == ["accepted", "accepted"]
    assert ["reasoning_effort" in r for r in stub.requests[before:]] == [True, False, False]
    # One that thinks all the same gives nothing: the text is PoliSight's own, and the reason is recorded.
    stubborn = generate(_client(stub, "stub:thinks-always"), evidence, pack)
    assert stubborn.outcome == "fallback" and stubborn.cuts == 1 and "spent thinking" in stubborn.error
    assert all(d["source"] == "template" and d["generation"]["model"] is None for d in stubborn.drafts)
    assert generate(_client(stub, "stub:prose"), evidence, pack).outcome == "accepted"


@guardrails
def test_a_cut_answer_is_asked_again_in_two_halves(gold_doc: dict[str, Any], pack: Pack,
                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    evidence = max(build_evidence(gold_doc, pack, "narration", include_candidates=True),
                   key=lambda e: len(e["findings"]))
    parts = halves(evidence)
    assert [f["id"] for p in parts for f in p["findings"]] == [f["id"] for f in evidence["findings"]]
    assert len({p["pack_id"] for p in [*parts, evidence]}) == 3
    for part in parts:                          # each half is a pack of its own: figures, years, rules
        assert {e["finding"] for e in part["numeric_index"]} <= {
            None, *[f["id"] for f in part["findings"]], *[limit["id"] for limit in part["limits"]]}
        assert scan_pack(part) == [] and part["rules"]["min_cell"] == evidence["rules"]["min_cell"]
    assert halves(parts[0] | {"findings": parts[0]["findings"][:1]}) == []

    messages, _ = render_messages(evidence)
    whole = stub_size(messages)
    with StubServer(ollama=True, window=whole + 200) as narrow:          # no room for the whole answer
        with pytest.raises(AnswerCut, match=f"{whole} tokens read, 200 written"):
            _client(narrow).chat(messages, answer_format("narration", evidence))
        made = list(generations(_client(narrow), evidence, pack))
    assert [g.outcome for g in made] == ["cut", "accepted", "accepted"] and made[0].drafts == []
    assert {c for g in made[1:] for d in g.drafts for claim in d["claims"] for c in claim["cites"]} <= {
        f["id"] for f in evidence["findings"]}
    with StubServer(ollama=True, window=200) as tiny:                     # never enough: not a third time
        made = list(generations(_client(tiny), evidence, pack))
    assert [g.outcome for g in made] == ["cut", "fallback", "fallback"] and len(tiny.requests) == 3


@guardrails
def test_good_texts_are_kept_when_the_repair_is_cut(gold_doc: dict[str, Any], pack: Pack) -> None:
    evidence = next(e for e in build_evidence(gold_doc, pack, "narration", include_candidates=True)
                    if len(e["findings"]) > 2)
    size = stub_size(render_messages(evidence)[0])
    with StubServer(ollama=True) as wide:
        answer = _client(wide, "stub:invented-figure").chat(render_messages(evidence)[0]).usage
    with StubServer(ollama=True, window=size + answer["completion_tokens"] + 20) as narrow:
        made = generate(_client(narrow, "stub:invented-figure"), evidence, pack)
    assert made.outcome == "partial" and made.cuts == 1 and len(made.answers) == 1
    assert made.drafts and all(d["source"] == "model" for d in made.drafts)


@guardrails
def test_requests_leave_room_for_the_answer(gold_doc: dict[str, Any], pack: Pack) -> None:
    """Counted as a real model counts: two characters by token for figures, not the 3.5 of prose."""
    for language in ("en", "fr"):
        for task in ("narration", "contrast", "implications", "recommendations", "expert_questions"):
            for evidence in build_evidence(gold_doc, pack, task, language, include_candidates=True):
                used = stub_size(render_messages(evidence)[0])
                assert used + 2048 <= 8192 or len(evidence["findings"]) == 1, (task, evidence["part"], used)


@guardrails
def test_the_answer_format_lists_the_only_identifiers(gold_doc: dict[str, Any], pack: Pack) -> None:
    evidence = build_evidence(gold_doc, pack, "recommendations", include_candidates=True)[0]
    schema = answer_format("recommendations", evidence)
    findings, claim = [f["id"] for f in evidence["findings"]], schema["$defs"]["Claim"]
    assert set(findings) <= set(claim["properties"]["cites"]["items"]["enum"])
    assert claim["properties"]["cites"]["minItems"] == 1 and "cites" in claim["required"]
    figures = claim["properties"]["figures"]["items"]["enum"]
    assert figures and not set(figures) & set(findings)
    assert schema["$defs"]["RecommendationFields"]["properties"]["rests_on"]["items"]["enum"] == findings
    limits = answer_format("limits", build_evidence(gold_doc, pack, "limits")[0])
    assert "L-no-counterfactual" in json.dumps(limits) or "enum" in json.dumps(limits)
    assert "enum" not in json.dumps(output_schema("narration")["$defs"]["Claim"])    # the prompt stays short


@guardrails
@pytest.mark.parametrize("text", [
    "No effect was detected near the cut-off, by the regression discontinuity design (interval 1 to 2).",
    "No effect was detected for units with an income lower than the threshold, by a regression discontinuity "
    "design (interval 1 to 2).",
    "No effect was detected on entry to higher education by a regression discontinuity design (1 to 2).",
    "Aucun effet n'a été détecté ; un effet d'au moins 3 points l'aurait été, par une régression sur "
    "discontinuité (intervalle de 1 à 2).",
    "Aucun effet n'a été détecté pour les revenus inférieurs ou égaux au seuil, par la régression sur "
    "discontinuité (1 à 2)."])
def test_words_that_are_not_a_direction(text: str) -> None:
    """Refused by mistake in the first trial with a real model."""
    effect = {"validated": True, "detected": False, "estimate": 1.5, "interval": [1.0, 2.0],
              "interval_refs": ["F-1.s2", "F-1.s3"], "period": {},
              "design": {"en": "a regression discontinuity design", "fr": "une régression sur discontinuité"}}
    assert refusal(text, ["F-1"], [], {"F-1": effect}) is None
    for wrong in (text.replace("No effect was detected", "Enrolment increased")
                  .replace("Aucun effet n'a été détecté", "Les inscriptions ont augmenté"),
                  f"{text} Enrolment is higher.", f"{text} Les inscriptions baissent."):
        assert "give no direction" in str(refusal(wrong, ["F-1"], [], {"F-1": effect}))


@guardrails
def test_the_doctor_sees_what_stopped_a_real_model(stub: StubServer) -> None:
    said, ok = _said(stub, "stub")
    assert ok and said["thinking switched off"] == "PASS" and "tokens read" in said["request of real size"]
    assert said["request of real size"].startswith("PASS")
    assert said["minutes for the texts of a study"].startswith("1 to")
    thinking, ok = _said(stub, "stub:thinks-always")
    assert not ok and thinking["thinking switched off"].startswith("FAIL")
    assert "spent thinking" in thinking["request of real size"]
    with StubServer(ollama=True, window=4096) as small:         # the default of Ollama, on a capable model
        narrow, ok = _said(small, "stub")
    assert not ok and narrow["structured-output round trip"] == "PASS"
    assert narrow["window given by the server (>= 8192)"] == "FAIL  4096"
    assert narrow["request of real size"].startswith("FAIL")


# ------------------------------------------------------------------ a figure belongs to its group


def _take_up() -> tuple[list[dict[str, Any]], dict[str, str]]:
    """The take-up of an instrument by group, as the evidence of a study gives it."""
    figures = [("all", 7.6), ("S1", 7.9), ("S2", 4.7), ("S3", 11.7), ("S4", 7.2)]
    index = [{"ref": f"F-0001.s{i}", "value": value, "unit": "%", "finding": "F-0001",
              "name": "take_up", "group": group} for i, (group, value) in enumerate(figures, start=1)]
    index += [{"ref": "F-0002.s1", "value": 23.3, "unit": "%", "finding": "F-0002", "name": "share",
               "group": "S4, cohort=2021"},
              {"ref": "F-0002.s2", "value": 10.2, "unit": "%", "finding": "F-0002", "name": "share",
               "group": "S4, cohort=2022"},
              {"ref": "F-0003.s1", "value": 40.0, "unit": "%", "finding": "F-0003", "name": "share",
               "group": ""},
              {"ref": "F-0003.s2", "value": 25.0, "unit": "%", "finding": "F-0003", "name": "share",
               "group": "teacher"},
              {"ref": "F-0003.s3", "value": 55.0, "unit": "%", "finding": "F-0003", "name": "share",
               "group": "parent"},
              {"ref": "F-0002.s3#n", "value": 16, "unit": "", "finding": "F-0002", "name": "renewed",
               "group": "S1"},
              {"ref": "F-0002.s4#n", "value": 16, "unit": "", "finding": "F-0002", "name": "size",
               "group": "S4, cohort=2022"}]
    return index, {"F-0001": "Take-up ranges from 4.7 % in S2 to 11.7 % in S3, for 7.6 % in the population "
                             "(7.9 % in S1).", "F-0002": "", "F-0003": ""}


@guardrails
@pytest.mark.parametrize(("said", "wrong"), [
    # What the real E2B wrote.
    ("Take-up varies across segments, ranging from 4.7% in S3 to 11.7% in S4, with the overall take-up being "
     "7.6% in S1.", [("4.7", "S3", "S2"), ("11.7", "S4", "S3"), ("7.6", "S1", "the whole")]),
    ("The highest share is observed in S4 (11.7%) and the lowest in S3 (4.7%).",
     [("11.7", "S4", "S3"), ("4.7", "S3", "S2")]),
    ("The take-up of the public fund in S2 is 7.9 %.", [("7.9", "S2", "S1")]),
    ("Le recours est de 11,7 % dans le segment S4.", [("11,7", "S4", "S3")]),
    ("S4 represents 10.2 % of the 2021 cohort.", [("10.2", "cohort=2021", "cohort=2022")]),
    ("The meals are mentioned by 40 % of teachers.", [("40", "teacher", "the whole")]),
    ("The meals are mentioned by 55 % of teachers.", [("55", "teacher", "parent")]),
    # Right, or not said plainly enough to be judged.
    ("Take-up ranges from 4.7 % in S2 to 11.7 % in S3, for 7.6 % in the population.", []),
    ("S3 has the highest take-up (11.7 %), against 4.7 % in S2 and 7.6 % overall.", []),
    ("S1 and S3 hold 7.9 % and 11.7 %.", []),
    ("Take-up is 11.7 % in S3 and 4.7 % to 7.9 % in the other segments.", []),
    ("In S1, take-up is 7.9 %; it is 7.6 % in the population.", []),
    ("S4 is 23.3 % of the 2021 cohort and 10.2 % of the 2022 cohort.", []),
    ("Teachers mention the meals in 25 % of their contributions, parents in 55 %.", []),
    ("Take-up is 7.6 %, and the segment S1 is described elsewhere.", []),
    # What the real E4B wrote, all right: a first version of the check refused these sentences.
    ("Take-up varies across segments, with the highest uptake occurring in S3 at 11.7 % and the lowest in S2 "
     "at 4.7 %.", []),
    ("S4 shows a share of 23.3 %, which is different from the 10.2 % observed in the other segments.", []),
    ("S2 is lowest at 4.7 %, while the share in S1 is 7.9 % and in S4 is 7.2 %.", []),
    ("From 4.7 % (S2) to 11.7 % (S3), the gap is wide.", []),
    ("S2 (4.7 %) is below the 7.6 % of the population and the 11.7 % seen in S3.", []),
    ("Unlike S2 at 4.7 %, take-up stands at 11.7 % in S3.", []),
    ("S3 est en tête avec 11,7 %, suivi de S1 avec 7,9 %.", []),
    ("La part de S1 est de 7,9 %, celle de S4 de 7,2 %.", []),
    ("Segment 3 has a take-up of 11.7 %.", []),
    ("For the 2021 cohort, 16 units of the segment S1 renewed.", []),
    ("Segment 3 has a take-up of 4.7 %.", [("4.7", "S3", "S2")]),
    ("Take-up is 7.2 % (segment S3).", [("7.2", "S3", "S4")]),
])
def test_a_true_figure_is_refused_when_it_is_given_to_another_group(
        said: str, wrong: list[tuple[str, str, str]]) -> None:
    index, statements = _take_up()
    found = misplaced(said, ["F-0001", "F-0002", "F-0003"], index, statements)
    assert [(number.raw, group, owner) for number, group, owner in found] == wrong


@guardrails
def test_the_sentences_of_polisight_never_give_a_figure_to_another_group(
        gold_doc: dict[str, Any], pack: Pack) -> None:
    """On the public results of the thesis: the check must not refuse what is right by construction."""
    figures = 0
    for language in ("en", "fr"):
        for evidence in build_evidence(gold_doc, pack, "narration", language, include_candidates=True):
            for finding in evidence["findings"]:
                figures += len(list(given(finding["statement"])))
                assert not misplaced(finding["statement"], [finding["id"]], evidence["numeric_index"], {})
    assert figures > 20


@guardrails
def test_the_label_of_a_figure_cannot_be_taken_for_a_group(gold_doc: dict[str, Any], pack: Pack) -> None:
    """`F-EXPO.s3` is the third figure of a list, that of the group S2: E2B read it as the segment S3."""
    evidence = build_evidence(gold_doc, pack, "narration", "en", include_candidates=True)[0]
    messages, _ = render_messages(evidence)
    sent = messages[1]["content"] + json.dumps(answer_format("narration", evidence))
    assert not re.search(r"F-[\w-]+\.s\d", sent) and re.search(r"F-[\w-]+\.v\d", sent)
    # In an answer, and in what is stored of it, a figure has its own name again.
    first = evidence["findings"][0]
    ref = next(s["id"] for s in first["statistics"] if not s.get("withheld"))
    answer = json.dumps({"items": [{"claims": [{
        "text": f"A sentence ({shown(ref)}).", "cites": [first["id"]], "figures": [shown(ref)]}]}]})
    items, problems = parse(answer, "narration")
    assert not problems and items[0].claims_list()[0].figures == [ref]
    assert items[0].claims_list()[0].text == f"A sentence ({ref})." and as_known(shown(ref)) == ref
    assert ref not in repair_message([Violation("figure_existence", f"`{ref}`")], [])


@guardrails
def test_a_model_is_told_what_a_segment_is(gold_doc: dict[str, Any], pack: Pack) -> None:
    """E2B read "S3" as "Stage 3": the evidence never said what S stands for."""
    evidence = build_evidence(gold_doc, pack, "narration", "en", include_candidates=True,
                              context_tokens=10**6)[0]
    said = render(evidence)
    assert "S1, S2, S3, S4, S5: groups of similar units" in said and "S stands for segment" in said
    assert "fund_take_up, segment S3 = 11.7 %" in said and "segment S5, cohort=2021" in said
    assert not re.search(r"^  F-[^=]*, S\d", said, re.M)
    none = {**evidence, "findings": [f for f in evidence["findings"] if f["id"] == "F-AI"]}
    assert "SEGMENTS" not in render(none)                              # nothing to explain
