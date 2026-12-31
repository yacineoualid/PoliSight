# Local language-model layer: administrator and reviewer notes

The layer is optional. Preparation, analysis, the disclosure gate and the reports work
without it, and nothing in them calls a model. When it is used, the model runs on a
server inside the organisation's network and everything it writes is a draft until a
reviewer accepts it. It receives three things: released aggregate findings (an effect only
once a reviewer has accepted it), passages of the documents in the evidence library, and
contributions to a consultation or an interview study once contact details are removed. It
never receives a row of an administrative file.

## What the model server must be

Any server that implements the OpenAI-compatible routes `/v1/chat/completions` (with
`response_format` of type `json_schema`) and `/v1/models`: Ollama, the llama.cpp server,
vLLM. The route `/v1/embeddings` is optional: with an embedding model on the same server,
documents are searched by meaning as well as by words. PoliSight uses no vendor SDK and downloads nothing.

PoliSight asks the server not to let the model think before it answers, in the two forms that these
servers read. Gemma 4 would otherwise fill its window with thoughts and write nothing. It also counts
on a window of 8,192 tokens or more, which Ollama does not give by default (see below).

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

   Add `--embedding-model <tag>` to check that model as well. The doctor prints the tags
   present with their size and context length, whether the chosen tag
   is local, whether a structured-output round trip succeeds, and whether the same seed
   gives the same answer. It then sends a request as large as those of a study, made of
   invented figures: this is what shows that the window is too small, or that the model thinks
   instead of answering. It ends with the minutes to expect for the texts of a study. Without
   a graphics card it takes a few minutes. It contacts nothing but the server.

## Light models on a computer without a graphics card

Measured on Gemma 4 E2B and E4B: see `docs/SPEC_PHASE3.md`, section 13.1.

## The short test, and the model of a personal computer

`polisight llm test` says for which uses a model is good enough, in five to fifteen minutes, on invented cases in
English and French (`src/polisight/llm/quality.yaml`):

```bash
polisight llm test --base-url http://127.0.0.1:11434/v1 --model gemma4:e4b-it-qat
```

| Use | "Good enough" | "Not offered" |
|---|---|---|
| Texts of the evaluation questions | answers in the right format 95 %; sentences right at the first attempt 70 %; main result stated with its direction 80 %; "no effect detected" said each time; nothing that contradicts the case | a sentence that contradicts the case and passes the checks; "no effect detected" missed; main result missing from more than half of the texts |
| Documents | every answer rests on the right passage, and every absent answer is recognised | fewer than three right passages out of four, or no absent answer recognised |
| Open answers | agreement of 0.6 or more on every code | agreement under 0.6 on two codes or more |

Between the two, the verdict is "wording only, read closely". The thresholds are the same for every model. A good
verdict does not replace the reviewer: six cases cannot show every fault.

On a personal computer (`docs/PERSONAL_GUIDE.md`), `polisight setup` installs the engine and the model, runs this
test and records its verdicts in the folder of the model, in `installed.json`; the texts that the model wrote are
in `test.txt`. The application then offers only the uses that passed. The engine is a copy that belongs to
PoliSight: on a port of its own, on the loopback address, stopped with PoliSight, with its online models off. Its
log has to say so, or it is not used, and the check of the model on screen shows it. A server that somebody
declares on screen takes its place, and is not subject to the verdicts.

The part of Gemma 4 that reads images is not installed: PoliSight has no use for it, and without it the lighter
model needs 3.8 GB of memory instead of 5.2.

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

Accepted drafts are the only generated text that may be shown as a result.
An edited draft passes the guardrails again or is refused.

## The texts of the evaluation questions

```bash
polisight llm readings --pack <pack> --run <run> --base-url http://localhost:11434/v1 --model <tag> --lang fr
```

asks for one short request by question that has an accepted answer, and writes the drafts under
`<run>/readings/`. It prints counts only; the decisions are taken in the application, page *Questions*.

A request holds the accepted results of one question (3,000 tokens at most, the main results first), with the
figures rounded as they are printed and without the technical ones, and the points among which the model may
choose what to look at next. Each sentence is checked alone. A refused sentence is asked again once, then left
out; a section that keeps no sentence is written by PoliSight.

The model never writes how sure one can be, nor what cannot be concluded. After each sentence, PoliSight adds
the method, the group, the interval and, where it applies, "no effect detected", "static simulation" or
"scenario". The
rule on causal wording is judged on the sentence with this mention, as readers see it. Direction, figures,
period and population are checked in the sentence itself.

`docs/TEXTS_BY_QUESTION.md` lists the templates, the scale and the points, and what a study pack may change.

## What the guardrails do, and what they do not

Each answer is checked in this order: schema, citations, figures (each number must exist
in the evidence and belong to a finding the claim cites; a percentage is only verified
against a percentage), causal wording (English, French, Arabic), labelling and rights,
equity incidence of a targeting recommendation. One repair attempt, then items that still
fail are dropped; if nothing is left, narration and the limits register fall back to the
deterministic sentences, and other tasks produce nothing.

A figure that a sentence plainly gives to a group ("11.7 % in S3", "S3 (11.7 %)", "25 % of the 2021 cohort") has
to be the figure of that group. Where the sentence is not that plain, it is left to the reviewer.

Limits to keep in mind:

- The wording rules are patterns. They catch the usual forms and can be bypassed by an
  unusual sentence. Negated forms pass by design ("does not establish an effect").
- Derived quantities written in words ("doubles", "a fifth", "three times") are not
  verified.
- Small integers up to 3 are read as enumeration ("two readings") unless a unit noun
  follows; a count of units below the minimum cell is always refused.
- The figure check verifies values and, where it is plain, the group that they are given to; not
  meanings. A correct figure in a wrong sentence about the same finding may pass. This is why a
  reviewer reads every draft.

## Documents and contributions

Both kinds of text are untrusted: they may hold a sentence written for a model. What
protects the result does not depend on the model:

- it has no tool and triggers nothing; it can only return JSON in a fixed schema;
- a statement about documents is kept only if it cites a passage that was supplied, quotes
  words that stand in it, and gives no figure that is not there. One repair attempt, then the
  answer is "Not found in the documents";
- a passage that visibly speaks to a model ("ignore the previous instructions") is shown to
  people and not supplied;
- the coding of a contribution can only return codes of the approved list.

Limits to keep in mind:

- A quote is checked; whether it supports the statement is not. The reviewer reads both.
- An instruction in unusual words can reach the model. It may then point to a wrong passage,
  but it cannot make it say what no document says.
- How low the similarity may be before a question is dropped without asking the model was set
  without a real embedding model. It applies only to libraries of more than 40 passages.

Whether a model is fit for these tasks is measured on invented texts, in English, French and
Arabic, from a copy of the repository:

```bash
polisight llm eval-texts --base-url http://localhost:11434/v1 --model <tag> --embedding-model <tag>
```

It prints scores only. Leave `--embedding-model` out if the server has none.

## Creating a study in the browser

Two optional tasks help an analyst who declares a study on screen. Neither fills in a field:
each proposal waits for a click.

- `intake_extraction`: from a pasted policy text, values for the form, each with the exact
  words that support it. A value whose words are not in the text is dropped.
- `column_roles`: from the headers, types, numbers of distinct values and values shared by at
  least five rows, a role for each column, chosen in a closed list. A column that the analyst
  declared to identify somebody, a free text, and a column that looks like either are not
  sent. No row is ever sent.

`llm eval-texts` scores the first. The second was tested with the stub only and is not scored
yet.

## Trying the layer without a model

```bash
polisight llm stub --port 11435
```

starts a loopback server with no model that answers from the evidence in the prompt. Model
names select deliberately faulty answers (`stub:invented-figure`, `stub:causal`,
`stub:uncited`, `stub:labelling`, `stub:invalid-json`, `stub:misquote`, `stub:obedient`,
`stub:unknown-code`, and the same with `-once`). `stub-embedding` is its embedding model.
