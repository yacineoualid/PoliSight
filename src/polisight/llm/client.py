"""Client of a local model server, over the OpenAI-compatible routes.

No vendor SDK: plain JSON over HTTP through the egress guard, so that Ollama, the
llama.cpp server and vLLM work by changing the base URL and the model name.
The native Ollama routes are used only to check that a model is stored locally.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray

from polisight.llm.egress import EgressError, check_model_tag, check_target, request

CLOUD_REMEDY = (
    "Whether Ollama cloud features are disabled cannot be read over its API. Set OLLAMA_NO_CLOUD=1 "
    "in the environment of the server (or \"disable_ollama_cloud\": true in ~/.ollama/server.json), "
    "restart it, and check that its log shows `Ollama cloud disabled: true`.")


# Characters by token, measured on real Gemma 4 requests (docs/SPEC_PHASE3.md, section 1.1). A table of
# figures costs far more tokens than prose: counting it as prose left no room for the answer.
TABLE_CHARS, PROSE_CHARS = 2.0, 3.0
ANSWER_TOKENS = 2048
# Ways to ask a server not to let the model think before it answers: Ollama reads the first field, vLLM and
# the llama.cpp server the second. A server that refuses one is asked with the next.
NO_THINKING: tuple[dict[str, Any], ...] = (
    {"reasoning_effort": "none", "chat_template_kwargs": {"enable_thinking": False}},
    {"chat_template_kwargs": {"enable_thinking": False}},
    {})


def room(context_tokens: int, instructions: int, chars_per_token: float) -> int:
    """Characters of material that a request may hold, once the instructions and the answer have theirs."""
    return int(max(context_tokens - ANSWER_TOKENS - instructions, 0) * chars_per_token)


class LLMError(RuntimeError):
    """The model server did not give a usable answer."""


class AnswerCut(LLMError):
    """The model stopped because its window was full, or its answer too long: nothing in it can be used."""

    def __init__(self, result: ChatResult) -> None:
        self.result = result
        read, written = result.usage.get("prompt_tokens", "?"), result.usage.get("completion_tokens", "?")
        spent = "; it was spent thinking and no text was written" if result.thinking and not result.text \
            else ""
        super().__init__(f"the answer was cut ({read} tokens read, {written} written){spent}")


@dataclass(frozen=True)
class LLMConfig:
    base_url: str
    model: str
    temperature: float = 0.1
    seed: int = 42
    timeout: float = 1200.0       # a light model on a processor may need several minutes
    max_tokens: int = ANSWER_TOKENS
    context_tokens: int = 8192
    deny_tags: tuple[str, ...] = ()
    embedding_model: str = ""  # without one, the evidence library is searched by words alone


@dataclass
class ChatResult:
    text: str
    model: str
    usage: dict[str, Any] = field(default_factory=dict)
    thinking: bool = False         # the server returned thoughts, although it was asked for none
    seconds: float = 0.0


class Client:
    def __init__(self, config: LLMConfig) -> None:
        check_model_tag(config.model, config.deny_tags)
        if config.embedding_model:
            check_model_tag(config.embedding_model, config.deny_tags)
        check_target(config.base_url)
        self.config = config
        self.base = config.base_url.rstrip("/")
        self.root = self.base[:-3] if self.base.endswith("/v1") else self.base
        self._local_checked: set[str] = set()
        self.thinking_fields = 0       # which entry of NO_THINKING this server accepts

    # ---- transport -----------------------------------------------------------------

    def _json(self, method: str, url: str, payload: dict[str, Any] | None = None) -> tuple[int, Any]:
        body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        try:
            reply = request(method, url, body, timeout=self.config.timeout)
        except EgressError:
            raise
        except OSError as exc:
            raise LLMError(f"the model server at {self.base} cannot be reached: {exc}") from exc
        try:
            return reply.status, json.loads(reply.body.decode("utf-8")) if reply.body else None
        except (UnicodeDecodeError, json.JSONDecodeError):
            return reply.status, None

    # ---- OpenAI-compatible routes ----------------------------------------------------

    def models(self) -> list[str]:
        status, data = self._json("GET", f"{self.base}/models")
        if status != 200 or not isinstance(data, dict):
            raise LLMError(f"GET /models answered {status}")
        return sorted(str(item.get("id", "")) for item in data.get("data", []))

    def chat(self, messages: list[dict[str, str]], schema: dict[str, Any] | None = None,
             name: str = "answer") -> ChatResult:
        self.ensure_local()
        payload: dict[str, Any] = {
            "model": self.config.model, "messages": messages, "stream": False,
            "temperature": self.config.temperature, "seed": self.config.seed,
            "max_tokens": self.config.max_tokens,
        }
        if schema is not None:
            payload["response_format"] = {
                "type": "json_schema", "json_schema": {"name": name, "schema": schema, "strict": True}}
        started = time.monotonic()
        for number in range(self.thinking_fields, len(NO_THINKING)):
            status, data = self._json("POST", f"{self.base}/chat/completions",
                                      {**payload, **NO_THINKING[number]})
            if status not in (400, 422):       # those two may only mean that a field is unknown
                self.thinking_fields = number
                break
        if status != 200 or not isinstance(data, dict):
            raise LLMError(f"POST /chat/completions answered {status}")
        try:
            choice = data["choices"][0]
            text = choice["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("the answer of the server has no message content") from exc
        said = choice["message"]
        result = ChatResult(
            text=str(text), model=str(data.get("model", self.config.model)),
            usage=dict(data.get("usage") or {}), seconds=time.monotonic() - started,
            thinking=bool(said.get("reasoning") or said.get("reasoning_content")))
        if choice.get("finish_reason") == "length":
            raise AnswerCut(result)
        return result

    def embed(self, texts: list[str]) -> NDArray[np.float32]:
        """One vector per text, from the embedding model of the same server."""
        model = self.config.embedding_model
        if not model:
            raise LLMError("no embedding model is configured")
        self.ensure_local(model)
        status, data = self._json("POST", f"{self.base}/embeddings", {"model": model, "input": texts})
        if status != 200 or not isinstance(data, dict):
            raise LLMError(f"POST /embeddings answered {status}")
        try:
            items = sorted(data["data"], key=lambda item: int(item["index"]))
            vectors = np.asarray([item["embedding"] for item in items], dtype=np.float32)
        except (KeyError, TypeError, ValueError) as exc:
            raise LLMError("the server did not answer with vectors") from exc
        if vectors.ndim != 2 or len(vectors) != len(texts) or not np.isfinite(vectors).all():
            raise LLMError("the server did not answer with one vector per text")
        return vectors

    # ---- Ollama: is the model stored on this server? ---------------------------------

    def ollama_window(self, model: str) -> int | None:
        """The window that Ollama gave to a loaded model: what its settings say, not what the model can do."""
        status, data = self._json("GET", f"{self.root}/api/ps")
        if status != 200 or not isinstance(data, dict):
            return None
        for entry in data.get("models") or []:
            if model in (entry.get("name"), entry.get("model")) and entry.get("context_length"):
                return int(entry["context_length"])
        return None

    def ollama_version(self) -> str | None:
        status, data = self._json("GET", f"{self.root}/api/version")
        return str(data["version"]) if status == 200 and isinstance(data, dict) and "version" in data \
            else None

    def ollama_tags(self) -> list[dict[str, Any]] | None:
        """Models stored on an Ollama server; None when the server is not Ollama."""
        status, data = self._json("GET", f"{self.root}/api/tags")
        if status != 200 or not isinstance(data, dict) or "models" not in data:
            return None
        return [m for m in data["models"] if isinstance(m, dict)]

    def ollama_context_length(self, model: str) -> int | None:
        status, data = self._json("POST", f"{self.root}/api/show", {"model": model})
        if status != 200 or not isinstance(data, dict):
            return None
        for key, value in (data.get("model_info") or {}).items():
            if key.endswith(".context_length") and isinstance(value, int):
                return value
        return None

    def ensure_local(self, model: str = "") -> None:
        """On Ollama, refuse a model that is not stored on the server itself."""
        wanted = model or self.config.model
        if wanted in self._local_checked:
            return
        tags = self.ollama_tags()
        if tags is not None:
            names = {str(m.get("name", "")) for m in tags} | {str(m.get("model", "")) for m in tags}
            match = next((m for m in tags if wanted in {m.get("name"), m.get("model")}
                          or f"{wanted}:latest" in {m.get("name"), m.get("model")}), None)
            if match is None:
                raise EgressError(
                    f"model `{wanted}` is not stored on the server ({len(names)} local tags). "
                    "A model that is not local is refused; weights are installed by the "
                    "administrator (docs/LLM.md).")
            if any(str(key).startswith("remote") and match.get(key) for key in match) \
                    or not match.get("size"):
                raise EgressError(f"model `{wanted}` is a pointer to a remote model, not local weights")
        self._local_checked.add(wanted)
