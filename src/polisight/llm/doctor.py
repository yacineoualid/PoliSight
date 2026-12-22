"""`polisight llm doctor`: what the administrator runs on the machine of the model server."""

from __future__ import annotations

import json

import numpy as np

from polisight.llm.client import CLOUD_REMEDY, Client, LLMConfig, LLMError
from polisight.llm.egress import EgressError, check_model_tag, check_target

MIN_CONTEXT = 8192
_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["ok", "n"],
           "properties": {"ok": {"type": "boolean"}, "n": {"type": "integer"}}}
_MESSAGES = [{"role": "user", "content": 'Answer with the JSON object {"ok": true, "n": 5} and nothing '
                                         "else."}]


def diagnose(config: LLMConfig) -> tuple[list[str], bool]:
    """Lines of the report and whether the server is usable. Nothing but the server is contacted."""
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
        lines.append("  The window the server actually uses is set by OLLAMA_CONTEXT_LENGTH (default "
                     f"4096): set it to {MIN_CONTEXT} or more.")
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
    if tags is not None:
        line("cloud features disabled", "not checked")
        lines.append(f"  {CLOUD_REMEDY}")
    return lines, ok
