"""`polisight llm doctor`: what the administrator runs on the machine of the model server."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any

import numpy as np

from polisight.llm.client import CLOUD_REMEDY, TABLE_CHARS, AnswerCut, Client, LLMConfig, LLMError, room
from polisight.llm.egress import EgressError, check_model_tag, check_target
from polisight.llm.evidence import PROMPT_OVERHEAD_TOKENS, complete, render
from polisight.llm.generate import render_messages
from polisight.llm.guardrails import parse
from polisight.llm.schema import answer_format

MIN_CONTEXT = 8192
_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["ok", "n"],
           "properties": {"ok": {"type": "boolean"}, "n": {"type": "integer"}}}
_MESSAGES = [{"role": "user", "content": 'Answer with the JSON object {"ok": true, "n": 5} and nothing '
                                         "else."}]


def sample(characters: int) -> dict[str, Any]:
    """An evidence pack of the size of the largest requests, made of invented figures."""
    limits = [{"id": "L-invented", "family": "data", "limit": "Every figure of this test is invented."}]
    body: dict[str, Any] = {
        "study_id": "doctor", "run_id": "", "task": "narration", "part": "all", "language": "en",
        "policy_context": {"objectives": ["An invented policy, to test the model server"]}, "variables": [],
        "limits": limits, "rules": {"min_cell": 5, "citation": "required"}, "findings": []}
    findings: list[dict[str, Any]] = []
    while True:
        n = len(findings) + 1
        share = round(100 / (n + 1), 1)
        finding = {
            "id": f"F-{n:04d}", "kind": "segment_profile", "status": "validated",
            "functions": ["characterise"],
            "statement": f"Group S{n} holds {120 + 7 * n} units ({share} %). It departs from the population.",
            "subject": {"segment": f"S{n}"}, "filters": {}, "limits": ["L-invented"], "expert_questions": [],
            "statistics": [{"id": f"F-{n:04d}.s{k}", "name": f"characteristic_{k}", "group": f"S{n}",
                            "value": round(share * k / 3 + n, 3), "unit": "%", "numerator_n": 11 * k + n,
                            "denominator_n": 120 + 7 * n} for k in range(1, 13)]}
        trial = complete(body, [*findings, finding], {"min_cell": 5.0})
        if findings and len(render(trial)) > characters:
            return complete(body, findings, {"min_cell": 5.0})
        findings.append(finding)


def _real_size(client: Client, line: Callable[..., None]) -> bool:
    """A request as large as those of a study: a short one says nothing of the window nor of thinking."""
    config = client.config
    evidence = sample(room(config.context_tokens, PROMPT_OVERHEAD_TOKENS, TABLE_CHARS))
    messages, _ = render_messages(evidence)
    messages[0]["content"] = f"Test {time.time_ns()}. " + messages[0]["content"]     # not from a cache
    try:
        result, cut = client.chat(messages, answer_format("narration", evidence), name="narration"), ""
    except AnswerCut as exc:
        result, cut = exc.result, str(exc)
    items = [] if cut else parse(result.text, "narration")[0]
    read, written = result.usage.get("prompt_tokens") or 0, result.usage.get("completion_tokens") or 0
    line("thinking switched off", "FAIL" if result.thinking else "PASS",
         "the server returns thoughts although it is asked for none" if result.thinking else "")
    line("request of real size", "PASS" if items else "FAIL",
         cut or f"{read} tokens read, {written} written, {len(items)} texts, {result.seconds:.0f} s")
    if read:
        ratio = len(render(evidence)) / max(read - sum(len(m["content"]) for m in messages) / 4
                                            + len(render(evidence)) / 4, 1)
        line("characters by token, figures", "PASS" if ratio >= 0.9 * TABLE_CHARS else "WARN",
             f"about {ratio:.1f}; PoliSight counts {TABLE_CHARS:g}")
    if items:
        low, high = max(1, round(result.seconds / 3)), max(1, round(2 * result.seconds / 3))
        line("minutes for the texts of a study", f"{low} to {high}", "20 to 40 requests, all of this size")
    return bool(items) and not result.thinking


def diagnose(config: LLMConfig, *, offline: bool | None = None) -> tuple[list[str], bool]:
    """Lines of the report and whether the server is usable. Nothing but the server is contacted.

    `offline`: what the log of a private engine says of its online models; None when PoliSight cannot read it.
    """
    lines: list[str] = []
    ok = True

    def line(name: str, verdict: str, detail: str = "") -> None:
        lines.append(f"{name:<44} {verdict}" + (f"  {detail}" if detail else ""))

    try:
        addresses = check_target(config.base_url)
        line("target inside the organisation's network", "PASS", ", ".join(addresses))
    except EgressError as exc:
        line("target inside the organisation's network", "FAIL")
        return [*lines, f"  {exc}"], False
    try:
        check_model_tag(config.model, config.deny_tags)
        line("model tag is not a hosted route", "PASS", config.model)
    except EgressError as exc:
        line("model tag is not a hosted route", "FAIL")
        return [*lines, f"  {exc}"], False

    client = Client(config)
    try:
        version = client.ollama_version()
        tags = client.ollama_tags()
        models = client.models()
    except (LLMError, OSError) as exc:
        line("server reachable", "FAIL", str(exc))
        return lines, False
    line("server reachable", "PASS", f"Ollama {version}" if version else "OpenAI-compatible server")
    line("models served", str(len(models)))
    if tags is not None:
        for tag in tags:
            name = str(tag.get("name", ""))
            size = tag.get("size") or 0
            context = client.ollama_context_length(name)
            lines.append(f"  {name:<40} {size / 1e9:6.1f} GB  context "
                         f"{context if context else 'unknown'}")
    else:
        lines += [f"  {name}" for name in models]

    try:
        client.ensure_local()
        line("model stored on the server", "PASS" if tags is not None else "not checked",
             "" if tags is not None else "the server is not Ollama: check its model directory")
    except EgressError as exc:
        ok = False
        line("model stored on the server", "FAIL")
        lines.append(f"  {exc}")
        return lines, ok

    if tags is not None:
        context = client.ollama_context_length(config.model)
        if context is None:
            line("context length of the model", "unknown")
        else:
            line(f"context length of the model (>= {MIN_CONTEXT})", "PASS" if context >= MIN_CONTEXT
                 else "WARN", str(context))
    try:
        first = client.chat(_MESSAGES, _SCHEMA, name="doctor").text
        parsed = json.loads(first)
        good = isinstance(parsed, dict) and parsed.get("ok") is True and isinstance(parsed.get("n"), int)
        line("structured-output round trip", "PASS" if good else "FAIL")
        ok = ok and good
        second = client.chat(_MESSAGES, _SCHEMA, name="doctor").text
        line("same seed gives the same answer", "PASS" if first == second else "WARN")
    except (LLMError, json.JSONDecodeError) as exc:
        ok = False
        line("structured-output round trip", "FAIL", str(exc))
    try:
        ok = _real_size(client, line) and ok
    except LLMError as exc:
        ok = False
        line("request of real size", "FAIL", str(exc))
    if tags is not None:
        window = client.ollama_window(config.model)
        if window is None:
            line("window given by the server", "unknown")
        else:
            wide = window >= config.context_tokens
            ok = ok and wide
            line(f"window given by the server (>= {config.context_tokens})", "PASS" if wide else "FAIL",
                 str(window))
            if not wide:
                lines.append("  Set OLLAMA_CONTEXT_LENGTH in the environment of the server and restart it.")
    if not config.embedding_model:
        line("embeddings", "not checked",
             "pass --embedding-model; without one, documents are searched by words")
    else:
        try:
            vectors = client.embed(["a rule on vehicles", "a rule on vehicles", "school meals"])
            same = float(np.abs(vectors[0] - vectors[1]).max()) < 1e-3
            line("embeddings", "PASS" if same else "WARN",
                 f"{config.embedding_model}, {vectors.shape[1]} dimensions"
                 + ("" if same else "; the same text gave two vectors"))
        except (LLMError, EgressError) as exc:
            ok = False
            line("embeddings", "FAIL", str(exc))
    if offline is not None:
        ok = ok and offline
        line("online models of the engine disabled", "PASS" if offline else "FAIL", "read in its log")
    elif tags is not None:
        line("cloud features disabled", "not checked")
        lines.append(f"  {CLOUD_REMEDY}")
    return lines, ok
