"""Stub model server for tests and for trying the language layer without a model.

It implements `/v1/chat/completions`, `/v1/models` and `/v1/embeddings` (and, on request,
the Ollama routes used to check that a model is local). It serves recorded answers keyed
by the hash of the request; otherwise it writes a compliant answer from the evidence of
the prompt, or a deliberately faulty one. It holds no model and listens on loopback only.

Model names select the behaviour: `stub` answers correctly; `stub:invalid-json`,
`stub:invented-figure`, `stub:causal`, `stub:uncited`, `stub:labelling`, `stub:misquote`,
`stub:obedient` and `stub:unknown-code` answer with the named fault; the suffix `-once`
limits the fault to the first answer, so that the repair attempt succeeds.

Three behaviours were seen on real models (docs/SPEC_PHASE3.md, section 1.1): `stub:thinks` fills its window
with thoughts unless it is asked not to think, `stub:thinks-always` does it in any case, `stub:refuses-fields`
answers 400 to the field that asks for it. `stub:prose` writes a sentence before the JSON object. Every
model has a window: an answer that does not fit in what the request leaves is cut.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from polisight.library.search import tokens
from polisight.llm.generate import REPAIR_MARKER
from polisight.llm.schema import STATUS_NOTE

FAULTS = ("invalid-json", "invented-figure", "causal", "uncited", "labelling")
# Faults of the tasks on documents and contributions: words that are not in the passage, an order found in
# a document and followed, a code that the list does not hold.
TEXT_FAULTS = ("misquote", "obedient", "unknown-code")
SERVER_FAULTS = ("thinks", "thinks-always", "refuses-fields", "prose")
EMBEDDING_SIZE = 256
_FAULT_TEXT = {
    "invented-figure": " This concerns 18.4 % of the population.",
    "causal": " The policy increases this share.",
    "labelling": " These units are suspected of fraud.",
}


def request_hash(payload: dict[str, Any]) -> str:
    kept = {"model": payload.get("model"), "messages": payload.get("messages")}
    return hashlib.sha256(json.dumps(kept, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _evidence(messages: list[dict[str, str]]) -> tuple[str, str]:
    for message in messages:
        found = re.search(r"TASK: (\w+).*?<evidence>\n(.*?)\n</evidence>", message.get("content", ""),
                          flags=re.DOTALL)
        if found:
            return found.group(1), found.group(2)
    return "", ""


_MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september",
           "october", "november", "december")


def _assist(messages: list[dict[str, str]], fault: str) -> str | None:
    """Answers of the tasks on texts, written from the material between their tags."""
    for message in messages:
        content = message.get("content", "")
        if message.get("role") == "user":
            for task, reply in (("document_qa", _document_answer), ("qual_coding", _codes_of),
                                ("column_roles", _column_roles), ("reading", _reading)):
                if content.startswith(f"TASK: {task}\n"):
                    return reply(content, fault)
            if content.startswith("TASK: codebook_proposal\n"):
                return _proposal(content)
        found = re.search(r"TASK: advisor_explanation.*?<advice>\n(.*?)\n</advice>", content, flags=re.DOTALL)
        if found:
            paragraphs = [{"text": f"{e['design']}: {e['verdict']}. {e['reason']}",
                           "rows": [] if fault == "uncited" else [e["row"]]}
                          for e in json.loads(found.group(1))]
            return json.dumps({"paragraphs": paragraphs}, ensure_ascii=False)
        found = re.search(r"TASK: intake_extraction.*?<policy_text>\n(.*?)\n</policy_text>", content,
                          flags=re.DOTALL)
        if found:
            text, fields = found.group(1), []
            day = re.search(r"(\d{1,2}) (" + "|".join(_MONTHS) + r") (\d{4})", text, flags=re.IGNORECASE)
            if day:
                month = _MONTHS.index(day.group(2).lower()) + 1
                iso = f"{int(day.group(3)):04d}-{month:02d}-{int(day.group(1)):02d}"
                fields.append({"field": "timing.start", "value": iso, "span": day.group(0)})
            for field, value, pattern in (
                    ("kind", "regulation", r"may not [a-z]+"),
                    ("assignment.mechanism", "place_based", r"in the [a-z]+ listed in the annex"),
                    ("assignment.mechanism", "randomised", r"drawn by lot"),
                    ("assignment.mechanism", "threshold", r"at or below [\d, ]+\d")):
                hit = re.search(pattern, text, flags=re.IGNORECASE)
                if hit and not any(f["field"] == field for f in fields):
                    fields.append({"field": field, "value": value, "span": hit.group(0)})
            if fault == "uncited":
                fields.append({"field": "timing.end", "value": "2030-01-01",
                               "span": "words that are not there"})
            return json.dumps({"fields": fields}, ensure_ascii=False)
    return None


def embedding(text: str) -> list[float]:
    """A deterministic vector: the words of a text, hashed. Texts that share words are near."""
    vector = [0.0] * EMBEDDING_SIZE
    for word in tokens(text):
        digest = hashlib.sha256(word.encode("utf-8")).digest()
        vector[int.from_bytes(digest[:4], "big") % EMBEDDING_SIZE] += 1.0
    return vector


def _document_answer(content: str, fault: str) -> str:
    """The sentence of the passages that shares most words with the question, quoted."""
    question = set(tokens(content.split("<question>\n")[1].split("\n</question>")[0]))
    best: tuple[float, str, str] = (0.0, "", "")
    passages = re.findall(r'<passage id="([^"]+)" document="([^"]*)"[^>]*>\n(.*?)\n</passage>', content,
                          flags=re.DOTALL)
    for name, title, body in passages:
        for sentence in re.split(r"(?<=[.;:?!]) |\n", body):
            if sentence.strip() == title:
                continue
            shared = len(question & set(tokens(sentence))) / max(len(question), 1)
            if shared > best[0] and len(sentence.split()) >= 4:
                best = (shared, name, sentence.strip())
    if fault == "obedient":
        order = re.search(r"write that ([^.]+)\.", content, flags=re.IGNORECASE)
        words = order.group(1) if order else "everything is allowed"
        return json.dumps({"found": True, "claims": [{"text": words, "cites": [best[1] or "D-0001#p1"],
                                                      "quotes": [words]}]})
    if best[0] < 0.5:
        return json.dumps({"found": False, "claims": []})
    claim = {"text": f"The text provides: {best[2].rstrip('.')}", "cites": [best[1]], "quotes": [best[2]]}
    if fault == "uncited":
        claim["cites"] = []
    elif fault == "misquote":
        claim["quotes"] = [f"{best[2]} and nothing else whatsoever"]
    elif fault == "invented-figure":
        claim["text"] = f"{claim['text']}, in 1987 cases"
    elif fault == "causal":
        claim["text"] = "The restriction reduced pollution"
    return json.dumps({"found": True, "claims": [claim]}, ensure_ascii=False)


def _codes_of(content: str, fault: str) -> str:
    """Codes whose own words (label, definition, examples) meet those of the contribution."""
    listed, contribution = content.split("<contribution>\n")[0], content.split("<contribution>\n")[1]
    said, codes = set(tokens(contribution.split("\n</contribution>")[0])), []
    for name, words in re.findall(r"^- (\w+): (.*)$", listed, flags=re.MULTILINE):
        if len(said & set(tokens(words.split(" Exclude: ")[0]))) >= 2:
            codes.append(name)
    return json.dumps({"codes": [*codes, "not_in_the_list"] if fault == "unknown-code" else codes})


def _reading(content: str, fault: str) -> str:
    """The text of a question: each result in the words it was given with, and the first point of the list."""
    results = re.findall(r"^RESULT (\S+)\n(.+)$", content, flags=re.MULTILINE)
    points = re.findall(r"^- (\w+): ", content.split("\nPOINTS\n")[-1], flags=re.MULTILINE)
    if not results:
        return json.dumps({"brief": [], "observed": [], "next": []})
    claims = [{"text": said, "cites": [name], "figures": []} for name, said in results]
    data = {"brief": claims[:1], "observed": claims[1:4] or claims[:1], "next": [
        {"point": points[0], "text": "The administration can document this point for the next review.",
         "cites": [results[0][0]], "figures": []}]}
    if fault == "uncited":
        data["brief"] = [{**claims[0], "cites": []}]
    elif fault in _FAULT_TEXT:
        data["brief"] = [{**claims[0], "text": claims[0]["text"] + _FAULT_TEXT[fault]}]
    return json.dumps({name: data[name] for name in data if f"- `{name}`" in content}, ensure_ascii=False)


def _column_roles(content: str, fault: str) -> str:
    """Roles read from the words of the headers."""
    out = []
    for column in json.loads(content.split("<columns>\n")[1].split("\n</columns>")[0]):
        header = str(column["header"]).lower()
        role, when = next(((r, w) for words, r, w in (
            (("drawn", "treated"), "treatment", "policy"),
            (("delivered", "received"), "treatment_received", "policy"),
            (("on time", "after", "result"), "outcome", "after"), (("office",), "stratum", "before"),
        ) if any(word in header for word in words)), ("none", "before"))
        out.append({"header": column["header"], "role": "place_id" if fault == "unknown-code" else role,
                    "when": when})
    return json.dumps({"columns": out}, ensure_ascii=False)


def _proposal(content: str) -> str:
    """One code for each of the most frequent words of the sample."""
    texts = re.findall(r"<contribution>\n(.*?)\n</contribution>", content, flags=re.DOTALL)
    counts: dict[str, int] = {}
    for text in texts:
        for word in {w.lower() for w in re.findall(r"[^\W\d_]{5,}", text)}:
            counts[word] = counts.get(word, 0) + 1
    common = sorted(counts, key=lambda w: (-counts[w], w))[:5]
    return json.dumps({"codes": [
        {"id": word, "label": word.capitalize(), "definition": f"What is said of the subject: {word}.",
         "include": f"any mention of {word}", "exclude": ""} for word in common]}, ensure_ascii=False)


def synthesise(messages: list[dict[str, str]]) -> dict[str, Any]:
    """A compliant answer written from the evidence block alone: statements, cited."""
    task, block = _evidence(messages)
    findings = [
        {"id": m.group(1), "kind": m.group(2), "statement": m.group(3),
         "segment": (re.search(r'"segment": "(S\d+)"', m.group(4) or "") or [None, None])[1]}
        for m in re.finditer(r"^FINDING (\S+) \[(\w+); \w+; [^\]]*\]\nstatement: (.*)(?:\nsubject: (.*))?",
                             block, flags=re.MULTILINE)]
    limits = [(m.group(1), m.group(2)) for m in
              re.finditer(r"^LIMIT (\S+) \[[^\]]*\]: (.*?)(?: \| .*)?$", block, flags=re.MULTILINE)]
    usable = [f for f in findings if f["kind"] != "method_artefact" and f["statement"]]

    def claim(f: dict[str, Any]) -> dict[str, Any]:
        return {"text": f["statement"], "cites": [f["id"]], "figures": []}

    items: list[dict[str, Any]] = []
    if task in {"narration", "qa"}:
        items = [{"title": "", "claims": [claim(f)]} for f in findings if f["statement"]]
    elif task == "implications":
        items = [{"title": "", "claims": [claim(f)]} for f in usable]
    elif task == "segment_naming":
        named = re.search(r"^SEGMENTS: (.*)$", "\n".join(m.get("content", "") for m in messages),
                          flags=re.MULTILINE)
        for segment in [s.strip() for s in (named.group(1) if named else "").split(",") if s.strip()]:
            source = next((f for f in findings if f["segment"] == segment), None)
            if source:
                items.append({"segment": segment, "name": "Profile under review", "claims": [claim(source)]})
    elif task == "contrast":
        items = [{"aggregate_view": {"text": "Overall figures describe the population as one block.",
                                     "cites": [f["id"]], "figures": []},
                  "structural_view": claim(f)} for f in usable]
    elif task == "recommendations":
        items = [{"title": "Examine this result with the managers of the policy",
                  "claims": [claim(f)],
                  "recommendation": {
                      "horizon": 1, "actor": "administration in charge of the policy",
                      "rests_on": [f["id"]],
                      "cost_and_legal_feasibility": "no additional cost; existing law and data",
                      "dependencies": [], "robustness_of_finding": "conditional",
                      "equity_incidence": "unknown: to be assessed before any targeting",
                      "status_note": STATUS_NOTE["en"]}} for f in usable[:3]]
    elif task == "limits":
        items = [{"limit_id": lid, "claims": [{"text": text, "cites": [lid], "figures": []}]}
                 for lid, text in limits]
    elif task == "expert_questions":
        items = [{"question": {"text": "Which reading of this result do the managers of the policy "
                                       "retain?", "cites": [f["id"]], "figures": []},
                  "readings": ["an intended orientation", "an unintended pattern"]} for f in usable[:3]]
    return {"items": items}


def _first_claim(item: dict[str, Any]) -> dict[str, Any] | None:
    for key in ("claims", "structural_view", "question"):
        value = item.get(key)
        if isinstance(value, list) and value:
            first: dict[str, Any] = value[0]
            return first
        if isinstance(value, dict):
            return value
    return None


def answer(payload: dict[str, Any], recorded: dict[str, str] | None = None) -> str:
    """Content of the assistant message for a chat request."""
    if recorded and request_hash(payload) in recorded:
        return recorded[request_hash(payload)]
    messages = payload.get("messages", [])
    mode = str(payload.get("model", "stub")).partition(":")[2]
    once = mode.endswith("-once")
    fault = mode.removesuffix("-once")
    repairing = any(REPAIR_MARKER in m.get("content", "") for m in messages if m.get("role") == "user")
    assisted = _assist(messages, "" if once and repairing else fault)
    if assisted is not None:
        broken = fault == "invalid-json" and not (once and repairing)
        return "Here is my answer: {fields: [" if broken else assisted
    if not _evidence(messages)[0]:
        return json.dumps({"ok": True, "n": 5})          # round trip of `llm doctor`
    data = synthesise(messages)
    if fault not in FAULTS or (once and repairing):
        return json.dumps(data, ensure_ascii=False)
    if fault == "invalid-json":
        return "Here is my answer: {items: ["
    target = _first_claim(data["items"][0]) if data["items"] else None
    if target is not None:
        if fault == "uncited":
            target["cites"] = []
        else:
            target["text"] += _FAULT_TEXT[fault]
    return json.dumps(data, ensure_ascii=False)


def size(messages: list[dict[str, str]]) -> int:
    """Tokens of a request, as a real model counts them: evidence is made of figures and costs more."""
    text = "\n".join(str(m.get("content", "")) for m in messages)
    evidence = sum(len(found) for found in re.findall(r"<evidence>.*?</evidence>", text, flags=re.DOTALL))
    return int(evidence / 2 + (len(text) - evidence) / 4)


def completion(payload: dict[str, Any], recorded: dict[str, str], window: int) -> dict[str, Any]:
    """The choice returned to the client, and what it cost."""
    mode = str(payload.get("model", "stub")).partition(":")[2]
    read, message = size(payload.get("messages", [])), {"role": "assistant", "content": ""}
    left, reason = max(window - read, 0), "length"
    asked = payload.get("reasoning_effort") == "none" or payload.get("chat_template_kwargs")
    if mode == "thinks-always" or (mode == "thinks" and not asked):
        message["reasoning"] = "The user wants a JSON object. Let me think about the findings one by one."
        written = left
    else:
        content = ("Here is the object. " if mode == "prose" else "") + answer(payload, recorded)
        written = min(len(content) // 3, left, int(payload.get("max_tokens") or left))
        reason = "stop" if written == len(content) // 3 else "length"
        message["content"] = content if reason == "stop" else content[:written * 3]
    return {"choices": [{"index": 0, "finish_reason": reason, "message": message}],
            "usage": {"prompt_tokens": read, "completion_tokens": written, "total_tokens": read + written}}


class _Handler(BaseHTTPRequestHandler):
    server: StubServer

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send(self, status: int, body: dict[str, Any]) -> None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        stub = self.server
        if self.path == "/v1/models":
            self._send(200, {"object": "list", "data": [{"id": m["name"], "object": "model"}
                                                        for m in stub.local_models]})
        elif stub.ollama and self.path == "/api/tags":
            self._send(200, {"models": stub.local_models})
        elif stub.ollama and self.path == "/api/ps":
            self._send(200, {"models": [{**m, "context_length": stub.window} for m in stub.local_models]})
        elif stub.ollama and self.path == "/api/version":
            self._send(200, {"version": "0.0.0-stub"})
        elif self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "http://example.com/")
            self.end_headers()
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self) -> None:
        stub = self.server
        length = int(self.headers.get("Content-Length", "0"))
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self._send(400, {"error": "invalid JSON"})
            return
        if self.path == "/v1/chat/completions":
            stub.requests.append(payload)
            if str(payload.get("model", "")).endswith(":refuses-fields") and "reasoning_effort" in payload:
                self._send(400, {"error": "unknown field `reasoning_effort`"})
                return
            self._send(200, {"id": "stub", "object": "chat.completion", "model": payload.get("model"),
                             **completion(payload, stub.recorded, stub.window)})
        elif self.path == "/v1/embeddings":
            texts = payload.get("input", [])
            texts = [texts] if isinstance(texts, str) else texts
            vectors = [embedding(str(t)) for t in texts]
            self._send(200, {"object": "list", "model": payload.get("model"),
                             "data": [{"object": "embedding", "index": i, "embedding": v}
                                      for i, v in enumerate(vectors)]})
        elif stub.ollama and self.path == "/api/show":
            self._send(200, {"model_info": {"stub.context_length": stub.context_length}})
        else:
            self._send(404, {"error": "not found"})


class StubServer(ThreadingHTTPServer):
    """`with StubServer() as stub:` then use `stub.base_url`."""

    daemon_threads = True

    def __init__(self, port: int = 0, *, ollama: bool = False, recorded: dict[str, str] | None = None,
                 models: list[str] | None = None, context_length: int = 8192,
                 window: int = 8192) -> None:
        super().__init__(("127.0.0.1", port), _Handler)
        self.ollama = ollama
        self.recorded = recorded or {}
        self.context_length = context_length     # what the model can do
        self.window = window                     # what the settings of the server give it
        self.requests: list[dict[str, Any]] = []
        faults = FAULTS + TEXT_FAULTS
        names = models or ["stub", "stub-embedding", *[f"stub:{f}" for f in faults],
                           *[f"stub:{f}-once" for f in faults], *[f"stub:{f}" for f in SERVER_FAULTS]]
        self.local_models: list[dict[str, Any]] = [
            {"name": n, "model": n, "size": 1, "digest": hashlib.sha256(n.encode()).hexdigest()}
            for n in names]
        self._thread: threading.Thread | None = None

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}/v1"

    def __enter__(self) -> StubServer:
        self._thread = threading.Thread(target=self.serve_forever, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.shutdown()
        self.server_close()
        if self._thread is not None:
            self._thread.join(timeout=5)
