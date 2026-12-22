# Local language-model layer: administrator and reviewer notes

The layer is optional. Preparation, analysis, the disclosure gate and the reports work
without it, and nothing in them calls a model. When it is used, the model runs on a
server inside the organisation's network, receives released aggregate findings only (an effect only once a reviewer has accepted it), and
everything it writes is a draft until a reviewer accepts it.

## What the model server must be

Any server that implements the OpenAI-compatible routes `/v1/chat/completions` (with
`response_format` of type `json_schema`) and `/v1/models`: Ollama, the llama.cpp server,
vLLM. PoliSight uses no vendor SDK and downloads nothing.

PoliSight refuses:

- a base URL whose host resolves to any address outside loopback, private (RFC 1918,
  RFC 4193) and link-local networks;
- a redirect;
- a model tag that routes to a hosted service (`...:cloud`, `...-cloud`), and any pattern
  added with `--deny-tag`;
- on Ollama, a model that `/api/tags` does not list as stored on the server.

Proxy environment variables are ignored for this traffic.

## Installing model weights without internet access

Weights are never bundled with PoliSight and never fetched by it. The administrator
installs them:

1. On a machine that is allowed to download, pull the model with the server's own tool
   (for Ollama: `ollama pull <tag>`), and check the licence of the model.
2. Copy the model directory to the model server by the organisation's usual transfer
   procedure. For Ollama the directory is the one named by `OLLAMA_MODELS`
   (default `~/.ollama/models`); copy it whole, `blobs/` and `manifests/`.
3. On the model server, set before starting Ollama:

   ```bash
   export OLLAMA_NO_CLOUD=1          # disables hosted models and sign-in
   export OLLAMA_CONTEXT_LENGTH=8192 # or more; the default of 4096 is too small
   export OLLAMA_HOST=127.0.0.1:11434
   ```

   and check that the server log shows `Ollama cloud disabled: true`. PoliSight cannot read
   that setting over the API (docs/SPEC.md, M4-3), so this check is the administrator's.
4. Run the doctor on that machine:

   ```bash
   polisight llm doctor --base-url http://localhost:11434/v1 --model <tag>
   ```

   It prints the tags present with their size and context length, whether the chosen tag
   is local, whether a structured-output round trip succeeds, and whether the same seed
   gives the same answer. It contacts nothing but the server.

## Drafting and reviewing

```bash
polisight llm draft --pack <pack> --run <run> --base-url http://localhost:11434/v1 --model <tag> --lang fr
```

reads `exports/findings.json` of the run (written by `polisight report`), builds one or
more evidence packs per task, calls the model, applies the guardrails, and writes under
`<run>/llm/`: `evidence/` (the packs), `drafts.json`, `log.jsonl` (every prompt, every
answer, every violation, every review). It prints counts only.

Only validated findings are sent. Before expert validation nothing is validated; add
`--include-candidates` to draft text for the review itself.

```bash
polisight llm review --pack <pack> --run <run> --accept <draft id> --reviewer <name>
```

Accepted drafts are the only generated text that later milestones may show as a result.
An edited draft passes the guardrails again or is refused.

## What the guardrails do, and what they do not

Each answer is checked in this order: schema, citations, figures (each number must exist
in the evidence and belong to a finding the claim cites; a percentage is only verified
against a percentage), causal wording (English, French, Arabic), labelling and rights,
equity incidence of a targeting recommendation. One repair attempt, then items that still
fail are dropped; if nothing is left, narration and the limits register fall back to the
deterministic sentences, and other tasks produce nothing.

Limits to keep in mind:

- The wording rules are patterns. They catch the usual forms and can be bypassed by an
  unusual sentence. Negated forms pass by design ("does not establish an effect").
- Derived quantities written in words ("doubles", "a fifth", "three times") are not
  verified.
- Small integers up to 3 are read as enumeration ("two readings") unless a unit noun
  follows; a count of units below the minimum cell is always refused.
- The figure check verifies values, not meanings: a correct figure in a wrong sentence
  about the same finding is not caught. This is why a reviewer reads every draft.

## Trying the layer without a model

```bash
polisight llm stub --port 11435
```

starts a loopback server with no model that answers from the evidence in the prompt. Model
names select deliberately faulty answers (`stub:invented-figure`, `stub:causal`,
`stub:uncited`, `stub:labelling`, `stub:invalid-json`, and the same with `-once`).
