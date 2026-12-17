# Pulse Fitness reply engine

A reply engine for a multilingual gym support bot. Customers write in English, Nepali (Devanagari) and romanized Nepali, often mixed. For every message the engine does two things at once:

1. **Answers** strictly from a 25-document knowledge base, and says plainly when the answer isn't there.
2. **Captures lead details**: name, phone number and preferred branch.

It uses **at most one model call per message** (0.88 on average across the 60 labelled messages) where the original `baseline.py` uses 4–5. An evaluation harness measures both systems with the same command.

- **Decisions, measured results, label flaws, limitations:** [`NOTES.md`](NOTES.md)
- **Self-hosted model guide (full detail and troubleshooting):** [`docs/local-model-ollama.md`](docs/local-model-ollama.md)
- `baseline.py` is the system being replaced. It is kept unmodified so the before/after comparison stands.

---

## Results at a glance

| | Baseline | Engine | Run |
|---|---|---|---|
| Model calls per message | 4.00 | **0.88** | all 60 messages (mock) |
| Retrieval finds a correct doc, held-out queries | 33/45 | **42/45** | deterministic |
| Reference-answer numbers present in the model's context | 84% | **100%** | all 60 messages (mock) |
| Lead capture precision / recall, all 3 fields (corrected labels) | needs a live model | **100% / 100%** | all 60 messages (mock) |
| Says "I don't know" when the KB can't answer | 0/4 | **3/4** | first 20 messages, live, local qwen2.5:7b |
| Replies containing a number not in the KB | 3 of 11 | **0 of 13** | first 20 messages, live, local qwen2.5:7b |
| Latency, mean / p95 | 6.6 s / 11.6 s | **2.6 s / 3.8 s** | first 20 messages, live, local qwen2.5:7b |

The first 20 messages are all English, so Nepali and romanized-Nepali reply quality still needs the full live run. The live rows come from a local 7B model; they compare the two pipelines on the same model, not production quality. See `NOTES.md` for the caveats behind every number.

---

## System architecture

![System architecture](docs/architecture.png)

*Zoomable vector version: [`docs/architecture.svg`](docs/architecture.svg).*

The engine is a straight pipeline. Every step is plain Python except step 5:

| Step | File | What it does | Model calls |
|---|---|---|---|
| 1 · Language & script | `engine/text.py` | Devanagari-character ratio plus a romanized-Nepali grammar-word list. Picks the reply register: English, Devanagari Nepali or romanized Nepali. Agrees with the labels on 60/60 messages. | 0 |
| 2 · Lead extraction | `engine/leads.py` | Regex over normalised text, which handles Devanagari numerals, digits spelled out in words, separators and emoji. A phone must pass the business's own rule (97/98 mobile or 01 landline) and is rejected if it follows an ID cue ("order id", "PAN"), is the business's own number, or echoes a bot turn. Precision over recall: two candidate numbers give nothing. | 0 |
| 3 · Router | `engine/router.py` | Prompt injections, lead-only messages and thank-yous get a fixed reply (`engine/templates.py`). Everything else, including implicit questions with no "?", goes on. | 0 |
| 4 · Retrieval | `engine/retrieval.py` | BM25 over KB sections, with a cross-lingual concept glossary (`config/glossary.json`) that maps English, romanized and Devanagari words to one tag. Returns the top 4 **whole** documents. | 0 |
| 5 · Generation | `engine/pipeline.py` → `engine/llm.py` | The only model call: system rules + KNOWLEDGE + the last 2 turns, answered in the customer's register as JSON `{answerable, reply}`. | **1** |
| 6 · Guard | `engine/guard.py` | Every number in the reply must appear in the context or the conversation, and a total must show its parts ("8,500 + 500 = 9,000"). Otherwise the reply becomes "I don't have that information" + contact details. | 0 |
| Ledger | `engine/ledger.py` | Records every step: provider call or not, model, input/output tokens, latency. This is what makes per-step cost reporting possible. | 0 |

The **model provider** is chosen with one environment variable, `PROVIDER`. `engine/llm.py` speaks the Anthropic API or the OpenAI API. The OpenAI path also reaches any OpenAI-compatible server, which is how the local Ollama model is used (next sections).

### What happens to one message

![Per-message flow](docs/message-flow.png)

*Vector version: [`docs/message-flow.svg`](docs/message-flow.svg).*

Blue boxes cost **0** model calls and red is the **only** model call. Across the 60 labelled messages, 7 take a blue route, so the engine makes 53 calls in total against the baseline's 240.

---

## Running the model locally with Ollama

Both cloud accounts available while building this (Anthropic and OpenAI) had no credits. So the live runs use a model **hosted on the laptop itself**: [Ollama](https://ollama.com) serving `qwen2.5:7b`. Nothing in the code is Ollama-specific. Ollama exposes an OpenAI-compatible HTTP API, and the project already speaks that protocol, so switching to it is configuration only.

### How it fits together

![Local hosting with Ollama](docs/ollama-topology.png)

*Vector version: [`docs/ollama-topology.svg`](docs/ollama-topology.svg).*

The setup uses two terminals on one machine:

- **Terminal 1** runs the model server: `OLLAMA_CONTEXT_LENGTH=8192 ollama serve`. It listens on `127.0.0.1:11434`, which is localhost only, so nothing is reachable from outside the machine. It stays open for the whole run because, installed without root, there is no background service.
- **Terminal 2** runs the eval from the project's virtual environment, with six environment variables set:

  | Variable | Value | Why |
  |---|---|---|
  | `PROVIDER` | `openai` | Use the OpenAI-compatible code path in both systems. |
  | `OPENAI_BASE_URL` | `http://localhost:11434/v1` | The OpenAI Python SDK reads this and sends every request to Ollama instead of api.openai.com. |
  | `OPENAI_API_KEY` | `ollama` | The SDK refuses to start without a key; Ollama ignores its value. |
  | `OPENAI_MODEL` | `qwen2.5:7b` | Model name for the baseline. |
  | `ENGINE_MODEL` | `qwen2.5:7b` | Model name for the engine. Same model, so the comparison is fair. |
  | `REQUEST_TIMEOUT_S` | `180` (optional) | Per-request timeout; one retry. |

- **Files on disk:** the `ollama` binary lives in `~/.local/bin` (manual install, no sudo), and the model weights (4.7 GB) in `~/.ollama/models`.
- **Hardware:** Ollama loads the weights into GPU memory on the first request (about 4.8 GB). `ollama ps` shows `PROCESSOR 100% GPU` when the whole model fits on the GPU. It unloads the model 5 minutes after the last request.
- **Internet is needed only for setup:** once to download the binary, once for `ollama pull qwen2.5:7b`. During the eval no request leaves the laptop.

### One request, step by step

![Request sequence through Ollama](docs/ollama-sequence.png)

*Vector version: [`docs/ollama-sequence.svg`](docs/ollama-sequence.svg).*

1. `run_eval.py` hands a message to the engine.
2. The engine does language detection, lead extraction, routing and retrieval locally, in under 1 ms.
3. It calls `chat.completions.create(model="qwen2.5:7b", temperature=0, max_tokens=600, response_format={"type": "json_object"})`.
4. The SDK turns that into `POST http://localhost:11434/v1/chat/completions`.
5. Ollama passes the prompt to its llama.cpp runner, which generates the reply on the GPU.
6. Ollama returns the reply text plus token counts (`usage.prompt_tokens`, `usage.completion_tokens`). The ledger records those, so per-step token counts in a local run are real, not estimates.
7. The engine parses the JSON, runs the number guard, and returns the reply, lead fields and ledger.

The baseline goes through the same path 3–5 times per message (lead extraction, generation, language detection, plus translation and shortening when they fire), at its own `temperature=0.7` with a 1,024-token output cap.

### Setup commands (Linux, no sudo)

```bash
# 1. Install Ollama into your home folder (the official script needs root)
mkdir -p ~/.local && cd ~/.local
curl -fL -o ollama.tar.zst https://ollama.com/download/ollama-linux-amd64.tar.zst
tar --zstd -xf ollama.tar.zst && rm ollama.tar.zst     # → ~/.local/bin/ollama, ~/.local/lib/ollama
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc && source ~/.bashrc

# 2. Terminal 1: start the server with an 8,192-token context window, and leave it open
OLLAMA_CONTEXT_LENGTH=8192 ollama serve

# 3. Terminal 2: download the model (one-time, 4.7 GB), then run the eval
ollama pull qwen2.5:7b
cd pulse && source .venv/bin/activate
export PROVIDER=openai OPENAI_BASE_URL=http://localhost:11434/v1 OPENAI_API_KEY=ollama
export OPENAI_MODEL=qwen2.5:7b ENGINE_MODEL=qwen2.5:7b
unset ANTHROPIC_API_KEY
python -m eval.run_eval --limit 5        # smoke test
python -m eval.run_eval                  # all 60; add --resume to continue an interrupted run

# Check the model is loaded, on the GPU, with the right context size
ollama ps
```

**Why 8,192 tokens:** Ollama's default context window is 4,096 tokens. The engine sends four whole documents, and Devanagari text costs many tokens, so a Nepali prompt can approach that limit. Context size can't be set through the OpenAI-compatible API, which is why it's a server setting.

### What a local run can and can't tell you

| Metric | On a local model |
|---|---|
| Calls per message, lead capture, retrieval, context coverage | **Fully valid**: properties of the pipeline, not the model. |
| Tokens per step | **Real counts** from Ollama (Qwen's tokenizer, so absolute numbers differ from Claude's). |
| Latency | **Relative only**: the engine-vs-baseline ratio carries over; the seconds depend on your GPU. |
| Cost | **$0**. The report's "priced as Sonnet 5.5" row is a hypothetical cloud cost for the same tokens. |
| Refusals, groundedness, fact recall, reply language | **A fair comparison** (same model for both), but low in absolute terms: a 7B model is much weaker than Claude Haiku/Sonnet, especially at Nepali. |
| LLM-judge groundedness | **Not available**: the judge uses Anthropic. |

Problems such as the port already being in use, the model unloading, or slow CPU inference are covered in [`docs/local-model-ollama.md`](docs/local-model-ollama.md#troubleshooting).

---

## Repository layout

```
baseline.py                 the original system (unchanged)
conversations.jsonl         60 labelled messages (the eval set)
business_profile.json       tenant config: lead fields, phone rules, contact numbers
kb/                         25 knowledge-base docs (English + Nepali twins)
config/glossary.json        cross-lingual concept glossary (per tenant)
config/prices.json          USD per million tokens, for cost reporting

engine/                     the replacement (see the architecture table above)
eval/                       the harness
  run_eval.py               ONE command: both systems, both label sets, full report
  baseline_adapter.py       runs baseline.py and attributes each call to its step
  metrics.py, textcheck.py  metrics, written independently of the engine code
  label_fixes.json          corrections to 4 flawed labels, applied as an overlay
  audit_labels.py           how the label flaws were found
  retrieval_bench.py        labelled vs held-out vs spelling-perturbation retrieval
  heldout_retrieval.jsonl   45 queries committed before they were scored
  validate_metrics.py       tests the metrics themselves (and the LLM judge)
  judge.py                  claim-level groundedness judge (Anthropic, live only)
tests/                      17 unit tests: lead extraction, number guard
results/                    committed eval outputs
docs/                       diagrams (PNG + SVG) and the local-model guide
docs/diagrams/              diagram sources and render.sh
```

---

## Setup and running

Requires Python 3.10+.

```bash
cd pulse
python3 -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**Offline (no model, no key):**
```bash
python -m unittest discover tests      # 17 tests
python -m eval.audit_labels            # label audit
python -m eval.retrieval_bench         # retrieval benchmark
python -m eval.validate_metrics        # metric validation
python -m eval.run_eval --mock         # full baseline-vs-engine report
```
In `--mock` mode the deterministic parts are measured for real: call counts, lead capture, retrieval, routing and templated replies. Token counts are estimated, and replies a model would have written are left out of the reply-quality metrics.

**Live:** pick one provider and set `PROVIDER` explicitly. The harness refuses to run if both API keys are set without it, because the two systems would otherwise default to different providers.

| Provider | Environment | Baseline model | Engine model |
|---|---|---|---|
| Ollama (local) | see [the section above](#running-the-model-locally-with-ollama) | `OPENAI_MODEL=qwen2.5:7b` | `ENGINE_MODEL=qwen2.5:7b` |
| Anthropic | `PROVIDER=anthropic`, `ANTHROPIC_API_KEY=…` | `ANTHROPIC_MODEL` (default `claude-sonnet-5-5`) | `ENGINE_MODEL` (default `claude-haiku-5-5`) |
| OpenAI | `PROVIDER=openai`, `OPENAI_API_KEY=…` | `OPENAI_MODEL` (default `gpt-4o`) | `ENGINE_MODEL` (default `gpt-4o-mini`) |

```bash
python -m eval.run_eval                     # both systems, all 60 messages
python -m eval.run_eval --limit 5           # quick smoke test
python -m eval.run_eval --systems engine    # one system only
python -m eval.run_eval --resume            # keep finished results, rerun missing/failed ones
python -m eval.validate_metrics --judge     # validate the LLM judge (Anthropic only)
```

### Outputs

| File | Contents |
|---|---|
| `results/report_<mock\|live>.md` | Side-by-side report: calls, tokens, cost and latency per step; lead precision/recall per field; retrieval; context coverage; refusals; script/register match; groundedness |
| `results/report_<mode>.json` | The same, machine-readable |
| `results/<system>_<mode>_outputs.jsonl` | Every reply with its lead fields, retrieved docs, context, route and per-step ledger |
| `results/retrieval_bench.md`, `metric_validation.md`, `label_audit.txt` | Supporting measurements |

Every reply-quality metric is reported twice: against the original labels and against the corrected labels (`eval/label_fixes.json`).

### Rebuilding the diagrams

The PNG and SVG files in `docs/` are generated from the sources in `docs/diagrams/` (Graphviz `.dot` files and one Python script):

```bash
sudo apt install graphviz librsvg2-bin fonts-inter    # one-time
docs/diagrams/render.sh
```

---

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `credit balance is too low` / `no credits remaining` | Provider billing, not code. Add credits, or run locally with Ollama. |
| `Messages.create() got an unexpected keyword argument 'temperature'` | Fixed: anthropic SDK 2.x removed `temperature`, and `engine.llm.anthropic_create` drops arguments the installed SDK doesn't accept. |
| `Request timed out` partway through a run | Rerun with `--resume`: finished messages are kept, failed ones rerun. Raise `REQUEST_TIMEOUT_S` on slow hardware. |
| Report shows "Failed messages" | Those messages errored. They're left out of reply metrics and count as misses in lead recall. Rerun with `--resume`. |
| `bind: address already in use` when starting Ollama | A server is already running: Ctrl+C it, or `pkill -f "ollama serve"`, then start again. |
| `ollama ps` shows `Stopping...` | No requests for 5 minutes, so the eval has finished or crashed. Check its terminal. |
