<div align="center">

**English** · [Tiếng Việt](docs/README.vi.md)

<img src="docs/image/quivo-banner.jpg" alt="Quivo: Chatbot Call Center" width="100%" />

# Quivo

**An AI sales assistant that remembers customers across every call: web chat, voice calls, Zalo**

[Live demo](#live-demo) · [Demo video](#demo-video) · [Results](#evaluation-results) · [Install](#3-install-and-run-the-whole-system-docker-compose) · [Run the evaluation](#6-run-the-evaluation) · [Docs](#8-documentation)

</div>

---

## Introduction

Quivo is an **online shop** (a Next.js web app and FastAPI services) with an **AI sales assistant** that answers customers in web chat, voice calls in the browser, and Zalo OA.

- **Remembers customers between calls.** At the start of each call the assistant builds a Call Brief from its memory, so it does not ask again for what the customer already said. The memory is append-only and is written after the call, through a gate checked in code.
- **Prices and stock always come from tools.** 6 MCP servers (memory, catalog, crm, order, knowledge, account), with role-based permissions. Every reply goes through a guardrail before it is said.
- **The model never sees raw personal data.** Phone numbers and addresses are replaced by tokens; the real values live in a vault encrypted with AES-GCM.
- **Improves itself without retraining.** The Knowledge Gap Loop adds FAQs and Reflection fixes skills; a person approves every change, and every change can be rolled back.
- **Hands over to a human consultant when needed.** After the handover, the assistant only suggests replies to the staff member.

<img src="docs/image/introduction.png" alt="Quivo: four key features and the weekly improvement loop" width="100%" />

### Architecture

<img src="docs/image/system-overview.png" alt="Quivo system architecture on AWS EKS" width="100%" />

- **Entry:** customers chat or call through the web; Route53 and an ALB (ACM certificate) send requests into the EKS cluster, which runs the Next.js web app, the API Gateway (rate limit on ElastiCache), the identity, commerce and sales services, the ASR/TTS services and the AI Agent Service.
- **Agent system:** AdvisorAgent answers customers; PolicyAgent checks replies and intent; MemoryAgent writes the memory after a call; QaAgent, ReflectionAgent and ApprovalAgent run the improvement loop; SimulatorAgent plays the customer during evaluation. The Model Factory picks a model per role (OpenAI, Gemini).
- **Tools:** agents look things up and act through 6 MCP servers (memory, catalog, crm, order, knowledge, account); the inventory, pricing and schedule tool groups live in catalog and crm. Knowledge search is hybrid RAG: BM25 + embeddings, fused with RRF.
- **Learning loop:** Reflection fixes skills and the Gap Loop adds FAQs, both approved by a person and versioned.
- **Storage:** Aurora PostgreSQL for business data and memory, EFS for skills and knowledge, SQS for the `after_call` queue.
- **Operations:** CI/CD from GitHub through Terraform, GitHub Actions and Docker Build to ECR; observability with Langfuse and CloudWatch; keys in Secrets Manager.

Details (in Vietnamese): [docs/architecture/00-tong-quan.md](docs/architecture/00-tong-quan.md). One customer turn:

```mermaid
flowchart LR
  K["Customer speaks or types"] --> P["perceive"]
  P --> L["load_context: identity, Call Brief, knowledge"]
  L --> R["route: choose a lane"]
  R --> A["advisor: model + MCP tools"]
  A --> G["guard: check"]
  G -->|blocked| A
  G --> S["respond: sentence by sentence"]
  S --> D["persist"]
  D -. "call ends" .-> C["after_call: write memory"]
```

#### Agent

<img src="docs/image/agent-overview.png" alt="Agent flow: during the call, after hang-up, weekly improvement" width="100%" />

- **During the call:** each turn goes through the hot graph above. Skills sit in AdvisorAgent's prompt. The guard may rewrite a reply once. PolicyAgent checks the customer's consent before an order or a transfer.
- **After hang-up:** MemoryAgent extracts facts, passes them through the write gate and writes them to memory. The next call's Call Brief is built from this memory, with prices checked again.
- **Weekly:** Signals → Triage → QaAgent → market research → ReflectionAgent (a lesson only when it recurs for 3 or more customers) → PolicyAgent → a person approves. A new skill version is measured on a frozen test set before an admin activates it. An approved FAQ is live within seconds.

#### Memory

<img src="docs/image/memory.png" alt="Three memory layers: read as the call starts, written after hang-up" width="100%" />

Three layers: **working** (this call only, survives a pod restart), **long-term** (each customer's facts, episodes and identities, append-only, with validity periods) and **shared knowledge** (kb_chunks, vectors). When a call starts, the caller's keys are hashed with HMAC and placed in an identity tier (verified, probable, ambiguous, unknown); if the caller is not verified, the assistant asks first. The Call Brief is built from a template, with no model call. After hang-up there is a single write path, `memory_writer`, through the write gate (noise filter, cap, type check, who wins) and one lock per customer.

#### MCP servers

<img src="docs/image/mcp.png" alt="MCP servers: read tools, write tools, the roles allowed to call them, and data sources" width="100%" />

Each MCP server is a separate process, reached over stdio or HTTP, and checks the caller's role (advisor, harness, memory_writer, admin, researcher) on every call. Read tools have a 2 s timeout and one retry. Write tools are never retried and carry an idempotency key. Writing to the knowledge base (`kb_upsert`) always needs a person's approval.

#### ASR and RAG

<img src="docs/image/asr-rag.png" alt="ASR pipeline, ASR scoring, and the RAG pipeline" width="100%" />

- **ASR:** segmentation (where the speech is) → Zipformer 30M transducer → post-processing into the text the agent reads. Scored offline with WER, CER, entity accuracy (money, phone, product), diarization and speed. Errors found become new lexicon rules.
- **RAG:** BM25 and e5 embeddings → RRF fusion → date and internal-document filter → the top 5 passages go into the prompt, or the assistant abstains when no passage is good enough.

## Live demo

| Page | URL | Sign-in |
|---|---|---|
| Shop (customer) | https://quivo.io.vn | None; open the chat with the assistant |
| Admin | https://quivo.io.vn/admin | Account `admin`, password `adminadminadmin` |
| Zalo channel (chat as a Zalo user) | https://quivo.io.vn/admin/zalo | The admin account above |
| Sales staff | https://quivo.io.vn/ban-hang | Create an account in the admin page, "Nhân sự & kho" (Staff & stock) |
| Developer: trace of each turn | https://quivo.io.vn/developer | Token `dev` |

Things to try:

1. Open the shop and chat with the assistant: ask about products, prices, promotions, and place an order.
2. Open the developer page in another tab to watch each turn as it is saved: the tools called, whether the guardrail blocked anything, latency against the organisers' thresholds, model cost.
3. In the admin page, create a staff account and sign in to `/ban-hang` to take the chat when the assistant hands over to a person.
4. In the admin page, "Kiến thức" (Knowledge) lists questions customers asked that the documents do not cover and FAQs awaiting approval (Knowledge Gap Loop); "Cải tiến hằng tuần" (Weekly improvement) lists Reflection's skill changes awaiting approval.

## Demo video

A 2 min 30 s screen recording on https://quivo.io.vn. Click the image to open the video ([docs/demo/quivo-demo.mp4](docs/demo/quivo-demo.mp4), 720p, 39 MB).

<a href="docs/demo/quivo-demo.mp4"><img src="docs/demo/quivo-demo.jpg" alt="Watch the Quivo demo video" width="720" /></a>

## Dataset

<img src="docs/image/dataset.png" alt="Dataset: 409 scenarios, 807 calls, 3,793 customer turns" width="100%" />

409 scenarios, 807 calls, 3,793 customer turns, 49 personas (16 provided by the organisers), 3.6 hours of audio with 48 voices. Scenarios are spread across three regions and three product categories, and include repeat callers, customers switching channels, internet slang, text without diacritics and ASR errors. Details (in Vietnamese): [docs/dataset/dataset-telesales.md](docs/dataset/dataset-telesales.md).

## Evaluation results

Measured with the organisers' scorer `reference_eval.py` on 43 scenarios (30 multi-session scenarios, 22 hard cases), with the same model and the same prompt; the only difference is whether memory is on.

| Metric | Baseline (no memory) | Quivo | Target |
|---|---|---|---|
| Repeat-Question Rate | 20.3% | **8.6%** (57.6% lower) | ≥ 40% lower |
| Context Carryover Rate | 26.0% | **40.1%** | |
| Task Success Rate | 69.8% | **83.7%** | ≥ 70% |
| Hallucination Rate (prices and promotions) | 3.8% | **2.9%** | ≤ 5% |
| TTFT p95 / total latency p95 | | 1.49 s / 3.15 s | ≤ 3 s / ≤ 8 s |
| ASR WER / CER | | 4.9% / 2.6% | |

- Before and after improvement, on 19 frozen scenarios: Task Success Rate rose from 31.6% to **73.7%** with both the Knowledge Gap Loop and Reflection on.
- Three runs of the same code gave an RQR of 8.6%, 21.4% and 11.6%; the three-run average is 31.5% lower. Analysis (in Vietnamese): [docs/evaluation/06-han-che.md](docs/evaluation/06-han-che.md).
- Full report, including 17 cases the system got wrong (in Vietnamese): [docs/evaluation/00-tong-quan.md](docs/evaluation/00-tong-quan.md). To print the table above again without calling a model: [section 6.3](#63-re-score-the-results-in-the-report-no-model-calls-no-network).

<img src="docs/image/evaluation-agent.png" alt="Evaluation: main metrics, ASR, LLM grader agreement, performance and cost" width="100%" />

<img src="docs/image/evaluation-performance.png" alt="Performance at p50 and p95, concurrent sessions, and the ASR table" width="100%" />

---

## Guide

1. [Repository layout](#1-repository-layout)
2. [Requirements](#2-requirements)
3. [Install and run the whole system](#3-install-and-run-the-whole-system-docker-compose)
4. [Seed the data](#4-seed-the-data)
5. [Use it on your machine](#5-use-it-on-your-machine)
6. [Run the evaluation](#6-run-the-evaluation)
7. [Run the tests](#7-run-the-tests)
8. [Documentation](#8-documentation)

## 1. Repository layout

| Folder | Contents |
|---|---|
| `apps/web` | Next.js web app: the shop, the sales staff screen `/ban-hang`, the admin page `/admin`, the developer page |
| `apps/api-gateway` | The single entry point (`:8000`): routing, rate limit, voice WebSocket proxy |
| `apps/commerce-service`, `apps/identity-service`, `apps/sales-service` | Platform services; the logic lives in `packages/backend-common` |
| `apps/ai-agent-service` | The AI assistant: a 7-node LangGraph hot graph, 6 MCP servers, memory, guardrails, the improvement loop, the evaluation runner |
| `apps/asr-service` | Speech recognition (Zipformer, on CPU) |
| `apps/hotline-bridge` | Phone switchboard bridge over LiveKit (optional) |
| `apps/ai-agent-service/data/btc` | The organisers' data pack: catalog, CRM, policies, `mock_tools.py`, the scorer `reference_eval.py` |
| `data/btc-test` | An empty folder where the organisers put their own scenarios to run the evaluation ([section 6.2](#62-run-on-the-organisers-scenarios)) |
| `data/dev` | The team's dataset: 409 scenarios, 807 calls, with audio |
| `data/gap-loop`, `data/reflection`, `data/hard-cases`, `data/policy-regression` | Subsets for the improvement loop and hard cases |
| `data/seed` | Shop seed data (SKUs, policies, promotions, images) |
| `evaluation/results/20261127` | Traces and reports of the evaluation runs cited in the docs |
| `evaluation/data-generation` | The dataset generation pipeline |
| `scripts/` | Scripts for seeding, administration and evaluation |
| `infra/` | Deployment: Terraform for AWS EKS, Kubernetes, Airflow, compose for the cloud |
| `docs/` | Architecture, dataset and evaluation docs (in Vietnamese) |
| `tests/` | Python tests (no network, no model calls) |

## 2. Requirements

| For | You need |
|---|---|
| Running the whole system | Docker and Docker Compose v2 |
| An assistant that answers | `OPENAI_API_KEY` (every default model is OpenAI's, see `apps/ai-agent-service/config/models.yaml`) |
| Running the evaluation, running tests outside Docker | Python 3.12, PostgreSQL 16 (the Docker Compose Postgres works) |
| Running or testing the web app on its own | Node.js 22 |
| LLM-as-a-judge (optional) | `ANTHROPIC_API_KEY` |

### 2.1. API keys and the model of each component

Every key and endpoint is read from environment variables (the `.env` file, copied from [`.env.example`](.env.example)); neither the code nor the repository holds a key. With the default configuration, **one `OPENAI_API_KEY` runs the whole system**; `ANTHROPIC_API_KEY` is only needed for LLM-as-a-judge.

| Component | Provider | Exact model | Runs on |
|---|---|---|---|
| LLM: advisor (answers customers) | OpenAI | `gpt-5.6-luna` (reasoning none) | API |
| LLM: extractor (labels questions and claims when scoring) | OpenAI | `gpt-5.6-luna` (reasoning low) | API |
| LLM: knowledge (rewrites search queries) | OpenAI | `gpt-5.6-luna` (reasoning low) | API |
| LLM: memory (writes memory after a call), compactor | OpenAI | `gpt-4.1-mini` | API |
| LLM: qa (improvement loop, error diagnosis) | OpenAI | `gpt-5.6-luna` (reasoning medium) | API |
| LLM: reflection, approval (improvement loop) | OpenAI | `gpt-6.1-terra` (reasoning low) | API |
| LLM: simulator (only `run_eval.py --simulate`) | OpenAI | `gpt-4.1-mini` | API |
| LLM: judge (only `run_eval.py --judge`) | Anthropic | `claude-opus-5-5` | API |
| Policy guard (customer intent, policy checks) | OpenAI Decisions API | `gpt-6-luna` | API |
| Embedding (knowledge search) | self-hosted | `Xenova/multilingual-e5-small`, int8 ONNX | CPU |
| ASR (speech to text) | self-hosted | `sherpa-onnx-zipformer-vi-30M-int8-2026-02-09` | CPU |
| ASR: speaker diarization (only `run_eval.py --asr`) | self-hosted | `sherpa-onnx-pyannote-segmentation-3-0` + 3D-Speaker ERes2Net | CPU |
| Turn detection (voice calls only) | self-hosted | `silero_vad.onnx`, `smart-turn-v3.2-cpu.onnx` | CPU |
| TTS (voice calls only) | OpenAI | `gpt-4o-mini-tts`, voice `coral` | API |

Source: `apps/ai-agent-service/config/models.yaml` and `config/knowledge.yaml`. Changing a model needs no code change:

| Variable | Effect |
|---|---|
| `LLM_PROVIDER` + `LLM_MODEL` | One model for every LLM agent except the judge, for example `LLM_PROVIDER=openai`, `LLM_MODEL=gpt-4.1-mini`. Set both or neither. Providers: `openai`, `google_genai`, `anthropic`, `groq`, `nvidia`, with the matching key. The policy guard still uses the OpenAI Decisions API |
| `OPENAI_BASE_URL` | Another OpenAI-compatible endpoint. If empty, **leave the line out** (an empty `OPENAI_BASE_URL=` breaks every call) |
| `JUDGE_MODEL` | Another model from the same provider for the judge, for example `claude-haiku-5-5` |
| `AGENT_PROFILE=local` | Runs the main agents on Gemini `gemini-3.5-flash-lite` with `GOOGLE_API_KEY` |
| `VOICE_TTS` | Voice: `openai:<voice>`, `gemini:<voice>`, `elevenlabs`, `vieneu:` (self-hosted) |
| `ASR_URL`, `ASR_API_KEY`, `ASR_LOCAL` | Use an ASR on another machine (for example a GPU machine) instead of the container on this one |

### 2.2. Self-hosted models: hardware and downloading weights

No self-hosted model needs a GPU. The team runs the whole stack on one machine (web, services, Postgres, ASR on CPU) with **4 vCPU, 16 GB RAM** (`infra/terraform/aws/variables.tf`, `instance_type = t3.xlarge`). `ai-agent-service` alone uses up to about 3 GB RAM, plus about 1.5 GB with voice on; on Kubernetes this pod requests 0.5 CPU / 1 GiB, with a limit of 2 CPU / 3 GiB (`infra/kubernetes/base/workloads.yaml`). Running the chat evaluation (`run_eval.py`) needs only the embedding model, not ASR or TTS.

| Model | Size | Downloaded automatically | Download ahead (from the repository root) |
|---|---|---|---|
| Embedding `multilingual-e5-small` | 118 MB | on the first knowledge search, into `apps/ai-agent-service/models/embedding/` | `PYTHONPATH=apps/ai-agent-service/src:packages/backend-common python -m ai_agent_service.components.knowledge.semantic` |
| ASR Zipformer 30M int8 | 33 MB | when the `asr-service` container starts (`ASR_FETCH_MODELS`) | `PYTHONPATH=apps/asr-service/src python -m asr_service.fetch --model zipformer-30m` |
| Speaker diarization | 46 MB | no | add `--diarization` to the command above; files are checked against sha256 hashes pinned in `apps/asr-service/src/asr_service/fetch.py` |
| Silero VAD, Smart Turn | | when `ai-agent-service` starts with voice on | `PYTHONPATH=apps/ai-agent-service/src:packages/backend-common python -m ai_agent_service.components.voice.fetch` |
| TTS `vieneu:` (optional) | about 1.4 GB | on the first sentence spoken with `VOICE_TTS=vieneu:` | |

Weights come from Hugging Face (`Xenova/multilingual-e5-small`, `pipecat-ai/smart-turn-v3`) and from the `k2-fsa/sherpa-onnx` releases on GitHub.

## 3. Install and run the whole system (Docker Compose)

```bash
git clone https://github.com/queenley/capstone_sudocode2026.git
cd capstone_sudocode2026
cp .env.example .env
```

Open `.env` and fill in at least `OPENAI_API_KEY`. The other passwords and tokens have defaults that work on a local machine; change all of them before a real deployment.

```bash
docker compose up -d --build
```

The first run can take more than 10 minutes: building images, downloading the embedding and ASR models. This command also runs the seeding steps in [section 4](#4-seed-the-data). Watch until every service is `healthy`:

```bash
docker compose ps
```

| Address | Service |
|---|---|
| http://localhost:3000 | Web: shop, `/login` for staff, `/admin`, `/ban-hang`, `/developer` |
| http://localhost:8000 | API gateway (`/health/ready`) |
| `localhost:5432` | Postgres `app_db`, user `postgres`, password is `POSTGRES_PASSWORD` in `.env` |
| http://localhost:8500 | ASR service |

Every port is opened on `127.0.0.1` only (`docker-compose.override.yml`).

| Command | Effect |
|---|---|
| `make up` | Build and run everything |
| `make down` | Stop (keeps data) |
| `docker compose down -v` | Stop and delete all data (Postgres, downloaded models, knowledge, skills) |
| `docker compose logs -f ai-agent-service` | Follow the assistant's log |

<details>
<summary><b>Optional features</b>: voice calls, mock Zalo, phone switchboard, Kafka</summary>

| Feature | How to turn it on |
|---|---|
| Voice calls in the browser | `.env`: `AGENT_WITH_VOICE=1`, `VOICE_TTS=openai:coral`, then `docker compose up -d --build` |
| Mock Zalo OA (no OA account needed) | `.env`: `ZALO_OA_ID=mock-oa`, `ZALO_APP_ID=mock-app`, `ZALO_OA_SECRET_KEY=mock-oa-secret`, `ZALO_ACCESS_TOKEN=mock-access-token`, `ZALO_OPENAPI_URL=http://host.docker.internal:8090`, `ZALO_OAUTH_URL=http://host.docker.internal:8090`; then `docker compose --profile zalo-mock up -d` and open http://127.0.0.1:8090 |
| Phone switchboard (LiveKit SIP) | `docker compose --profile hotline up -d` |
| Kafka instead of outbox polling | `docker compose --profile async up -d`, set `KAFKA_BROKERS=kafka:9092` |

</details>

## 4. Seed the data

`docker compose up` runs the first two steps by itself. Every step is safe to run again: data already there is skipped, not duplicated.

### 4.1. Schema and shop data: the `seed` service

```bash
make seed
```

This is the same as `docker compose run --rm seed`. The script `scripts/seed/catalog.py`:

- runs the migrations in `packages/backend-common/migrations/` (creating the `commerce`, `identity`, `conversation`, `memory`, `improvement` and `evaluation` schemas);
- loads the organisers' catalog, stock, promotions and policies (`apps/ai-agent-service/data/btc/catalog/`), with the team's SKU variants, policies and product images (`data/seed/catalog/`);
- loads the organisers' CRM customers with their order history, and gives each customer the demo password `DEMO_CUSTOMER_PASSWORD` (skipped when `ENVIRONMENT=production`).

The assistant's `agent` schema is created when `ai-agent-service` starts.

### 4.2. Initial customer memory: the `agent-seed` service

```bash
docker compose run --rm agent-seed
```

The script `ai_agent_service.runtime.seed_prior_calls` writes each organiser customer's previous calls (taken from `data/dev/scenarios`) into the assistant's memory. So when Ms Hoa (`0984726714`) calls back, the assistant already knows what she asked last time. This step makes no model calls.

### 4.3. Admin account

On a local machine the web app has no default admin account. Create one (password of 12 characters or more, typed hidden):

```bash
docker compose run --rm identity-service python /app/scripts/admin/create_admin.py
```

Sign in at http://localhost:3000/login. Sales staff, consultant and developer accounts are created in `/admin`, under "Nhân sự & kho" (Staff & stock).

### 4.4. Regenerate the evaluation dataset (optional, costs model and ElevenLabs fees)

`data/dev` is already in the repository. Run this only to generate a new set, from `evaluation/data-generation`:

```bash
cd evaluation/data-generation
pip install -r requirements.txt
cp config/.env.example .env
python -m src.pipeline.run_all --plan-only
python -m src.pipeline.run_all --fresh --output ../runs/<new-set-name>
```

`--plan-only` plans and checks the labels without calling a model. **Always pass `--output` with `--fresh`**: without it, `--fresh` deletes `data/dev`. The detailed process (in Vietnamese): [docs/dataset/dataset-telesales.md](docs/dataset/dataset-telesales.md).

## 5. Use it on your machine

| Role | How to get in |
|---|---|
| Customer | http://localhost:3000, open the chat with the assistant. Sign in at `/dang-nhap` with the phone number of one of the organisers' CRM customers (for example `0984726714`) and the password `DEMO_CUSTOMER_PASSWORD` (default `quivo-demo-2026`) so the assistant recognises the customer |
| Sales staff, consultant | `/login`, then `/ban-hang`: conversations, orders, callbacks, taking handovers from the assistant |
| Admin | `/login`, then `/admin`: products, policies, knowledge, skills, improvement proposals awaiting approval, evaluation |
| Developer | `/developer`: each assistant turn, latency against the thresholds, model cost; the token is `DEVELOPER_TOKEN` in `.env` |

## 6. Run the evaluation

The evaluation runner runs directly on the machine (not in Docker) and uses the organisers' scorer `reference_eval.py`.

**One command, from a bare machine to traces and a metrics table** (macOS / Linux, needs Docker and Python 3.12):

```bash
cp .env.example .env
scripts/evaluation/full.sh --scenarios data/btc-test --only main
```

Fill in `OPENAI_API_KEY` in `.env` before the second command. The script:

1. Setup: creates `.venv` and installs `requirements-dev.txt` if Python does not have the project's libraries yet.
2. Starts Postgres with `docker compose up -d postgres` and sets `DATABASE_URL` if `.env` does not have it.
3. Loads the catalog: the catalog, CRM, promotions and `mock_tools.py` are read from the organisers' pack (`apps/ai-agent-service/data/btc`, or `BTC_DATA_DIR`) and loaded again into the `_eval` database before each scenario.
4. Runs the scenarios in both configurations (`full` and `baseline_no_memory`) and prints the metrics table.
5. Writes traces following the organisers' `schemas/trace_log.schema.json`: `evaluation/runs/<name>/trace.jsonl` (the system) and `trace_baseline.jsonl` (the baseline).

The sections below are the same steps by hand, plus running the improvement loop in [section 6.5](#65-run-everything-including-the-improvement-loop).

### 6.1. Setup (once)

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

You need a Postgres. The simplest is the Docker Compose one:

```bash
docker compose up -d postgres
```

Add to `.env` (change the password if you changed `POSTGRES_PASSWORD`):

```bash
DATABASE_URL=postgresql+psycopg://postgres:local-postgres-change-me@127.0.0.1:5432/app_db
```

An evaluation run uses its own database named `app_db_eval` (or `EVAL_DATABASE_URL`, whose name must end in `_eval`). It is created on the first run and wiped before each scenario, so the shop's data is never touched.

### 6.2. Run on the organisers' scenarios

Copy the scenario files (`*.json`, in the format of `apps/ai-agent-service/data/btc/schemas/scenario_format.md`) into [`data/btc-test/`](data/btc-test/), then run:

```bash
python run_eval.py --scenarios data/btc-test
```

The command runs both the `full` and `baseline_no_memory` configurations and prints the metrics table with the organisers' `reference_eval.py`. Results go to `evaluation/runs/<run id>/` (not in git).

- A single malformed file stops the command before any model call, printing `Rejected <file name>: <reason>`. Files whose names start with `_` are skipped.
- `--scenarios` takes any folder, not only `data/btc-test`. Without `--scenarios` the command runs the public sample `apps/ai-agent-service/data/btc/test_set/public_sample`.
- To run each configuration separately, one trace file each, as in the organisers' cross-scoring process:

```bash
python run_eval.py --scenarios data/btc-test --config full --out full.jsonl
python run_eval.py --scenarios data/btc-test --config baseline_no_memory --out baseline.jsonl
```

| Option | Effect |
|---|---|
| `--only SCN-GEN-0001` | Run one scenario (repeat to pick several) |
| `--resume <run folder>` | Continue a run that stopped halfway |
| `--judge` | Also score with LLM-as-a-judge on the organisers' rubric (needs `ANTHROPIC_API_KEY`) |
| `--asr <folder with ground_truth.json>` | Measure ASR WER, CER and entity accuracy; audio goes in an `audio/` subfolder |
| `--performance <run folder>` | Latency and cost table of a finished run, no model calls |
| `--help` | Every other option |

**A new organisers' pack.** If the organisers ship a new catalog, CRM, policies or `mock_tools.py`, set the environment variable `BTC_DATA_DIR=/path/to/pack` instead of copying over `apps/ai-agent-service/data/btc` (the test `tests/agent/test_btc_pack.py` pins the hash of every file of the current pack).

### 6.3. Re-score the results in the report (no model calls, no network)

The traces of the 27/11 runs are in `evaluation/results/20261127/`. This command prints the system-versus-baseline table again on the 43-scenario set:

```bash
python apps/ai-agent-service/data/btc/eval/reference_eval.py \
  --scenarios evaluation/results/20261127/scenarios/representative-43 \
  --trace evaluation/results/20261127/harness/representative-43/r0-c-full/full.jsonl \
  --baseline evaluation/results/20261127/baseline/representative-43/baseline.jsonl
```

The result matches the table in [Evaluation results](#evaluation-results). The scorer also writes `report.json` into the current folder. Commands for every other column: [evaluation/results/20261127/README.md](evaluation/results/20261127/README.md).

### 6.4. Check knowledge retrieval (no LLM, no database)

```bash
make eval
```

This runs `evaluation/rag_offline.py`: the assistant's knowledge base answers the organisers' 60 labelled questions, scored with Recall@3 and Recall@5. The first run downloads the `multilingual-e5-small` embedding model.

### 6.5. Run everything, including the improvement loop

```bash
scripts/evaluation/full.sh --scenarios data/btc-test
```

Without `--only`, the script runs three parts after the setup step above. The ASR evaluation is a separate command in [section 6.6](#66-asr-evaluation-separate-command). Every part calls real models; the script prints what it will do and asks for confirmation first (skip with `--yes`).

| Part | What it does | Output |
|---|---|---|
| `main` | Baseline and system on the `--scenarios` set, prints the metrics table | `evaluation/runs/<name>/trace.jsonl`, `trace_baseline.jsonl`, `main/report.json` |
| `ablation` | A 5-column table on 19 frozen scenarios (`evaluation/results/20261127/scenarios/ab-19`): Baseline, Harness, +GapLoop, +Reflection, Combined, using the two learned and approved versions in the repository (knowledge v9, skills v1) | `evaluation/runs/<name>/ablation-table.md` |
| `learning` | Two real improvement rounds from the base agent with `improve round`: the Knowledge Gap Loop on `data/gap-loop`, Reflection on `data/reflection/warranty`. Each round measures R0 on the frozen set, learns on the learning set, publishes, measures R1, compares case by case, then returns the agent to version 0 | `evaluation/runs/<name>-gap/`, `evaluation/runs/<name>-reflection/` (comparison in the log, learned versions in `learned/`) |

| Option | Effect |
|---|---|
| `--only main,ablation,learning` | Run only these parts |
| `--name <name>` | Run name (default `full-<date time>`) |
| `--reflection-set warranty\|budget\|conduct` | Reflection's learning set |
| `--kb-version N`, `--skills-version N` | Versions used for the `ablation` columns |
| `--dry-run` | Print the commands only, no model calls |
| `--no-setup` | Skip the setup step when the environment is ready |

- In the `learning` part, changes are approved automatically (`--scripted`) and recorded as approved automatically. In the product, every change waits for an admin's approval in `/admin`.
- `improve round` only runs from the base agent (version 0) and moves the learned versions into the round's folder when it finishes. So the script sets aside `data/kb/v9.jsonl`, `data/skills/v1.yaml` and `config/knowledge.yaml` before running, and always puts them back at the end, even when a round stops halfway.
- The whole log is in `evaluation/runs/<name>/full.log`. To print the 5-column table again from saved results, without calling a model:

```bash
python run_eval.py --report agent --run router=evaluation/results/20261127/harness/ab-19 --run gaploop=evaluation/results/20261127/gaploop/ab-19 --run reflection=evaluation/results/20261127/reflection/ab-19 --run combined=evaluation/results/20261127/combined/ab-19
```

### 6.6. ASR evaluation (separate command)

The ASR evaluation is kept out of `full.sh`: it takes audio instead of chat scenarios, runs entirely on the machine's CPU, and calls no paid model. The scorer is `wer_cer` in the organisers' `reference_eval.py`.

Install the ASR libraries and download the weights (once, 79 MB, checked against pinned sha256 hashes; stored in `apps/asr-service/models/`, or `ASR_MODELS_DIR`):

```bash
pip install -r apps/asr-service/requirements.txt
PYTHONPATH=apps/asr-service/src python -m asr_service.fetch --model zipformer-30m --diarization
```

Run on the set of 24 two-speaker calls in the repository:

```bash
python run_eval.py --asr data/dev/asr_test --asr-transcribe --asr-turns --out evaluation/runs/asr-test
```

For the organisers' audio set, put `ground_truth.json` (in the format of `apps/ai-agent-service/data/btc/asr/ground_truth.json`) next to an `audio/` folder of wav files, then point `--asr` at that folder. The command prints WER, CER, entity accuracy (amounts of money, phone numbers) and diarization accuracy for three layers: `raw` (ASR output), `corrected` (after the product-name lexicon), `agent_input` (the text the agent receives). Results go to `report.json` in the `--out` folder. How text is normalised before scoring, and the measured results (in Vietnamese): [docs/evaluation/04-asr.md](docs/evaluation/04-asr.md).

## 7. Run the tests

```bash
make test
```

This runs `python -m pytest -q` (needs the environment from [section 6.1](#61-setup-once)) and then type-checks the web app's TypeScript (needs `npm ci` in `apps/web` first). The Python tests call no model and need no network. The web app's own tests:

```bash
cd apps/web
npm ci
npm run test:unit
```

## 8. Documentation

The detailed docs are in Vietnamese. This README in Vietnamese: [docs/README.vi.md](docs/README.vi.md).

| Document | Contents |
|---|---|
| [docs/architecture/00-tong-quan.md](docs/architecture/00-tong-quan.md) | Architecture: system diagram, harness loop, memory, tools, deployment, design decisions |
| [docs/dataset/dataset-telesales.md](docs/dataset/dataset-telesales.md) | Dataset: generation, distribution, limits, handling of personal data |
| [docs/evaluation/00-tong-quan.md](docs/evaluation/00-tong-quan.md) | Evaluation report: metrics table, comparison with the baseline, before and after improvement, error analysis |
| [docs/architecture/05-trien-khai.md](docs/architecture/05-trien-khai.md) | Deploying to AWS EKS |
| [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES) | Licences of third-party code |
