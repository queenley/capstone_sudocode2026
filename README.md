<div align="center">

<img src="docs/image/quivo-banner.jpg" alt="Quivo: Chatbot Call Center" width="100%" />

# Quivo

**Trợ lý bán hàng AI nhớ khách hàng qua mọi cuộc gọi: chat web, gọi thoại, Zalo**

[Demo trực tuyến](#demo-trực-tuyến) · [Video demo](#video-demo) · [Kết quả](#kết-quả-đánh-giá) · [Cài đặt](#3-cài-đặt-và-chạy-toàn-bộ-hệ-thống-docker-compose) · [Chạy đánh giá](#6-chạy-đánh-giá) · [Tài liệu](#8-tài-liệu)

</div>

---

## Giới thiệu

Quivo gồm một **cửa hàng trực tuyến** (web Next.js, các service FastAPI) và một **trợ lý bán hàng AI** trả lời khách qua chat web, cuộc gọi thoại trong trình duyệt và Zalo OA.

- **Nhớ khách giữa các cuộc gọi.** Đầu mỗi cuộc gọi, trợ lý dựng Call Brief từ sổ nhớ nên không hỏi lại điều khách đã nói. Sổ nhớ chỉ ghi thêm, được viết sau cuộc gọi qua cổng kiểm tra bằng code.
- **Giá và tồn kho luôn lấy từ tool.** 6 MCP server (memory, catalog, crm, order, knowledge, account), phân quyền theo vai trò. Câu trả lời qua guardrail trước khi nói ra.
- **Không để model thấy dữ liệu cá nhân thô.** Số điện thoại, địa chỉ được thay bằng token; giá trị thật nằm trong vault mã hoá AES-GCM.
- **Tự cải tiến không cần huấn luyện lại.** Knowledge Gap Loop bổ sung FAQ, Reflection sửa skill; mọi thay đổi có người duyệt và có thể quay lui.
- **Chuyển cho tư vấn viên khi cần.** Sau khi chuyển, trợ lý chỉ gợi ý câu trả lời cho nhân viên.

<img src="docs/image/introduction.png" alt="Quivo: bốn tính năng chính và vòng cải tiến hằng tuần" width="100%" />

### Kiến trúc

<img src="docs/image/system-overview.png" alt="Kiến trúc hệ thống Quivo trên AWS EKS" width="100%" />

- **Lối vào:** khách chat hoặc gọi qua web; Route53 và ALB (chứng chỉ ACM) đưa yêu cầu vào cụm EKS, nơi chạy web Next.js, API Gateway (rate limit trên ElastiCache), các service identity, commerce, sales, dịch vụ ASR/TTS và AI Agent Service.
- **Agent system:** AdvisorAgent trả lời khách; PolicyAgent kiểm tra câu trả lời và ý định; MemoryAgent ghi sổ nhớ sau cuộc gọi; QaAgent, ReflectionAgent, ApprovalAgent lo vòng cải tiến; SimulatorAgent đóng vai khách khi đánh giá. Model Factory chọn model theo vai trò (OpenAI, Gemini).
- **Tools:** agent tra cứu và hành động qua 6 MCP server (memory, catalog, crm, order, knowledge, account); các nhóm tool inventory, pricing, schedule nằm trong catalog và crm. Tìm kiến thức là RAG lai BM25 + embedding, gộp bằng RRF.
- **Learning loop:** Reflection sửa skill, Gap Loop bổ sung FAQ, đều có người duyệt và có phiên bản.
- **Lưu trữ:** Aurora PostgreSQL cho dữ liệu nghiệp vụ và bộ nhớ, EFS cho skill và kiến thức, SQS cho hàng đợi `after_call`.
- **Vận hành:** CI/CD từ GitHub qua Terraform, GitHub Actions, Docker Build tới ECR; quan sát bằng Langfuse và CloudWatch; key nằm trong Secrets Manager.

Chi tiết: [docs/architecture/00-tong-quan.md](docs/architecture/00-tong-quan.md). Vòng xử lý một lượt của khách:

```mermaid
flowchart LR
  K["Khách nói hoặc gõ"] --> P["perceive"]
  P --> L["load_context: định danh, Call Brief, kiến thức"]
  L --> R["route: chọn lane"]
  R --> A["advisor: model + MCP tools"]
  A --> G["guard: kiểm tra"]
  G -->|bị chặn| A
  G --> S["respond: nói từng câu"]
  S --> D["persist"]
  D -. "kết thúc cuộc gọi" .-> C["after_call: ghi sổ nhớ"]
```

#### Agent

<img src="docs/image/agent-overview.png" alt="Luồng agent: trong cuộc gọi, sau khi gác máy, cải tiến hằng tuần" width="100%" />

- **Trong cuộc gọi:** mỗi lượt đi qua hot graph ở trên. Skill nằm sẵn trong prompt của AdvisorAgent. Guard được viết lại câu trả lời một lần. PolicyAgent kiểm tra khách đã đồng ý chưa trước khi đặt đơn hoặc chuyển máy.
- **Sau khi gác máy:** MemoryAgent rút thông tin, đưa qua write gate rồi ghi vào sổ nhớ. Call Brief của cuộc gọi sau dựng từ sổ nhớ này, và giá được kiểm tra lại.
- **Hằng tuần:** Signals → Triage → QaAgent → nghiên cứu thị trường → ReflectionAgent (chỉ rút bài học khi lặp lại ở từ 3 khách trở lên) → PolicyAgent → người duyệt. Skill mới được đo trên bộ test đóng băng trước khi admin bật. FAQ đã duyệt có hiệu lực sau vài giây.

#### Bộ nhớ

<img src="docs/image/memory.png" alt="Ba lớp bộ nhớ: đọc khi bắt đầu cuộc gọi, ghi sau khi gác máy" width="100%" />

Ba lớp: **working** (riêng cuộc gọi đang diễn ra, giữ được khi pod khởi động lại), **long-term** (facts, episodes, identities của từng khách, chỉ ghi thêm, có thời hạn hiệu lực) và **shared knowledge** (kb_chunks, vector). Khi cuộc gọi bắt đầu, khóa người gọi được băm HMAC rồi xếp vào một mức nhận dạng (verified, probable, ambiguous, unknown). Chưa xác minh thì trợ lý hỏi lại trước. Call Brief dựng bằng template, không gọi model. Sau khi gác máy chỉ có một đường ghi là `memory_writer`, qua write gate (lọc nhiễu, giới hạn số lượng, kiểm loại, quyết định bản nào thắng) và một lock cho mỗi khách.

#### MCP server

<img src="docs/image/mcp.png" alt="MCP server: tool đọc, tool ghi, vai trò được gọi và nguồn dữ liệu" width="100%" />

Mỗi MCP server là một process riêng, kết nối qua stdio hoặc HTTP, và kiểm tra vai trò người gọi (advisor, harness, memory_writer, admin, researcher) ở mỗi lần gọi. Tool đọc có timeout 2 giây và được thử lại một lần. Tool ghi không bao giờ thử lại và mang idempotency key. Ghi vào knowledge base (`kb_upsert`) luôn cần người duyệt.

#### ASR và RAG

<img src="docs/image/asr-rag.png" alt="Pipeline ASR, cách chấm ASR, và pipeline RAG" width="100%" />

- **ASR:** tách đoạn có tiếng nói → Zipformer 30M (transducer) → hậu xử lý ra văn bản cho agent. Chấm offline bằng WER, CER, độ chính xác thực thể (tiền, số điện thoại, sản phẩm), phân vai người nói và tốc độ. Lỗi tìm được biến thành luật lexicon mới.
- **RAG:** BM25 và embedding e5 → gộp bằng RRF → lọc theo ngày, bỏ tài liệu nội bộ → 5 đoạn tốt nhất vào prompt, hoặc trợ lý từ chối trả lời khi không có đoạn nào đủ tốt.

## Demo trực tuyến

| Trang | Đường dẫn | Đăng nhập |
|---|---|---|
| Cửa hàng (khách hàng) | https://quivo.io.vn | Không cần; bấm chat với trợ lý |
| Quản trị | https://quivo.io.vn/admin | Tài khoản `admin`, mật khẩu `adminadminadmin` |
| Kênh Zalo (chat như người dùng Zalo) | https://quivo.io.vn/admin/zalo | Tài khoản quản trị ở trên |
| Nhân viên bán hàng | https://quivo.io.vn/ban-hang | Tạo tài khoản trong trang quản trị, mục "Nhân sự & kho" |
| Developer: trace từng lượt | https://quivo.io.vn/developer | Token `dev` |

Gợi ý trải nghiệm:

1. Mở cửa hàng, chat với trợ lý: hỏi sản phẩm, giá, khuyến mãi, đặt hàng.
2. Mở trang developer ở tab khác để xem từng lượt ngay khi lưu: tool đã gọi, guardrail có chặn không, độ trễ so với ngưỡng của BTC, chi phí model.
3. Vào quản trị, tạo một tài khoản nhân viên, đăng nhập `/ban-hang` để nhận cuộc chat khi trợ lý chuyển cho người.
4. Trong quản trị, mục "Kiến thức" có câu khách hỏi mà tài liệu chưa có và FAQ chờ duyệt (Knowledge Gap Loop); mục "Cải tiến hằng tuần" có các sửa đổi skill của Reflection chờ duyệt.

## Video demo

Bản ghi màn hình 2 phút 30 giây trên https://quivo.io.vn. Bấm vào ảnh để mở video ([docs/demo/quivo-demo.mp4](docs/demo/quivo-demo.mp4), 720p, 39 MB).

<a href="docs/demo/quivo-demo.mp4"><img src="docs/demo/quivo-demo.jpg" alt="Xem video demo Quivo" width="720" /></a>

## Bộ dữ liệu

<img src="docs/image/dataset.png" alt="Bộ dữ liệu: 409 kịch bản, 807 cuộc gọi, 3.793 lượt khách" width="100%" />

409 kịch bản, 807 cuộc gọi, 3.793 lượt khách, 49 persona (16 do BTC cung cấp), 3,6 giờ audio với 48 giọng. Kịch bản trải đều ba miền và ba nhóm hàng, có khách gọi nhiều lần, khách đổi kênh, tiếng lóng, gõ không dấu và lỗi ASR. Chi tiết: [docs/dataset/dataset-telesales.md](docs/dataset/dataset-telesales.md).

## Kết quả đánh giá

Đo bằng bộ chấm `reference_eval.py` của BTC trên 43 kịch bản (30 kịch bản đa phiên, 22 ca khó), cùng model và cùng prompt, chỉ khác việc bật hay tắt bộ nhớ.

| Chỉ số | Baseline (không bộ nhớ) | Quivo | Ngưỡng của đề |
|---|---|---|---|
| Repeat-Question Rate | 20,3% | **8,6%** (giảm 57,6%) | giảm ≥ 40% |
| Context Carryover Rate | 26,0% | **40,1%** | |
| Task Success Rate | 69,8% | **83,7%** | ≥ 70% |
| Hallucination Rate (giá và khuyến mãi) | 3,8% | **2,9%** | ≤ 5% |
| TTFT p95 / tổng độ trễ p95 | | 1,49 s / 3,15 s | ≤ 3 s / ≤ 8 s |
| WER / CER của ASR | | 4,9% / 2,6% | |

- Trước và sau cải tiến, trên 19 kịch bản đóng băng: Task Success Rate từ 31,6% lên **73,7%** khi bật cả Knowledge Gap Loop và Reflection.
- Ba lần chạy cùng code cho RQR 8,6%, 21,4% và 11,6%; trung bình ba lần giảm 31,5%. Phân tích ở [docs/evaluation/06-han-che.md](docs/evaluation/06-han-che.md).
- Báo cáo đầy đủ, kèm 17 ca hệ thống làm sai: [docs/evaluation/00-tong-quan.md](docs/evaluation/00-tong-quan.md). Lệnh in lại bảng trên mà không gọi model: [mục 6.3](#63-chấm-lại-kết-quả-trong-báo-cáo-không-gọi-model-không-cần-mạng).

<img src="docs/image/evaluation-agent.png" alt="Đánh giá: chỉ số chính, ASR, độ khớp của LLM grader, hiệu năng và chi phí" width="100%" />

<img src="docs/image/evaluation-performance.png" alt="Hiệu năng ở p50 và p95, số phiên đồng thời, và bảng ASR" width="100%" />

---

## Hướng dẫn

1. [Cấu trúc repo](#1-cấu-trúc-repo)
2. [Yêu cầu](#2-yêu-cầu)
3. [Cài đặt và chạy toàn bộ hệ thống](#3-cài-đặt-và-chạy-toàn-bộ-hệ-thống-docker-compose)
4. [Khởi tạo dữ liệu](#4-khởi-tạo-dữ-liệu)
5. [Sử dụng trên máy cá nhân](#5-sử-dụng-trên-máy-cá-nhân)
6. [Chạy đánh giá](#6-chạy-đánh-giá)
7. [Chạy test](#7-chạy-test)
8. [Tài liệu](#8-tài-liệu)

## 1. Cấu trúc repo

| Thư mục | Nội dung |
|---|---|
| `apps/web` | Web Next.js: trang shop, màn hình nhân viên bán hàng `/ban-hang`, trang quản trị `/admin`, trang developer |
| `apps/api-gateway` | Cổng vào duy nhất (`:8000`): định tuyến, rate limit, proxy WebSocket thoại |
| `apps/commerce-service`, `apps/identity-service`, `apps/sales-service` | Service nền tảng; logic nằm trong `packages/backend-common` |
| `apps/ai-agent-service` | Trợ lý AI: hot graph LangGraph 7 node, 6 MCP server, bộ nhớ, guardrail, vòng cải tiến, bộ chạy đánh giá |
| `apps/asr-service` | Nhận dạng giọng nói (Zipformer, chạy CPU) |
| `apps/hotline-bridge` | Cầu nối tổng đài điện thoại qua LiveKit (tuỳ chọn) |
| `apps/ai-agent-service/data/btc` | Gói dữ liệu của BTC: catalog, CRM, chính sách, `mock_tools.py`, bộ chấm `reference_eval.py` |
| `data/btc-test` | Thư mục trống để BTC đặt bộ kịch bản của mình khi chạy đánh giá ([mục 6.2](#62-chạy-trên-bộ-kịch-bản-của-btc)) |
| `data/dev` | Bộ dữ liệu của nhóm: 409 kịch bản, 807 cuộc gọi, kèm audio |
| `data/gap-loop`, `data/reflection`, `data/hard-cases`, `data/policy-regression` | Tập con cho vòng cải tiến và ca khó |
| `data/seed` | Dữ liệu khởi tạo cửa hàng (SKU, chính sách, khuyến mãi, ảnh) |
| `evaluation/results/20261127` | Trace và báo cáo của các lần đánh giá được trích trong tài liệu |
| `evaluation/data-generation` | Pipeline sinh bộ dữ liệu |
| `scripts/` | Script khởi tạo dữ liệu, quản trị, đánh giá |
| `infra/` | Triển khai: Terraform AWS EKS, Kubernetes, Airflow, compose cho cloud |
| `docs/` | Tài liệu kiến trúc, bộ dữ liệu, báo cáo đánh giá |
| `tests/` | Test Python (chạy không cần mạng, không gọi model) |

## 2. Yêu cầu

| Để làm gì | Cần có |
|---|---|
| Chạy toàn bộ hệ thống | Docker và Docker Compose v2 |
| Trợ lý AI trả lời được | `OPENAI_API_KEY` (mọi model mặc định đều của OpenAI, xem `apps/ai-agent-service/config/models.yaml`) |
| Chạy đánh giá, chạy test ngoài Docker | Python 3.12, PostgreSQL 16 (dùng luôn Postgres của Docker Compose cũng được) |
| Chạy riêng web, test web | Node.js 22 |
| LLM-as-a-judge (tuỳ chọn) | `ANTHROPIC_API_KEY` |

### 2.1. API key và model của từng thành phần

Mọi key và endpoint đều đọc từ biến môi trường (file `.env`, chép từ [`.env.example`](.env.example)); code và repo không chứa key nào. Với cấu hình mặc định, **một `OPENAI_API_KEY` chạy được toàn bộ hệ thống**; `ANTHROPIC_API_KEY` chỉ cần cho LLM-as-a-judge.

| Thành phần | Nhà cung cấp | Model chính xác | Chạy ở |
|---|---|---|---|
| LLM: advisor (trả lời khách) | OpenAI | `gpt-5.6-luna` (reasoning none) | API |
| LLM: extractor (gắn nhãn câu hỏi, claim khi chấm) | OpenAI | `gpt-5.6-luna` (reasoning low) | API |
| LLM: knowledge (viết lại câu tìm kiếm) | OpenAI | `gpt-5.6-luna` (reasoning low) | API |
| LLM: memory (ghi sổ nhớ sau cuộc gọi), compactor | OpenAI | `gpt-4.1-mini` | API |
| LLM: qa (vòng cải tiến, chẩn đoán lỗi) | OpenAI | `gpt-5.6-luna` (reasoning medium) | API |
| LLM: reflection, approval (vòng cải tiến) | OpenAI | `gpt-6.1-terra` (reasoning low) | API |
| LLM: simulator (chỉ `run_eval.py --simulate`) | OpenAI | `gpt-4.1-mini` | API |
| LLM: judge (chỉ `run_eval.py --judge`) | Anthropic | `claude-opus-5-5` | API |
| Policy guard (ý định khách, kiểm tra chính sách) | OpenAI Decisions API | `gpt-6-luna` | API |
| Embedding (tìm kiến thức) | tự host | `Xenova/multilingual-e5-small`, int8 ONNX | CPU |
| ASR (giọng nói sang chữ) | tự host | `sherpa-onnx-zipformer-vi-30M-int8-2026-02-09` | CPU |
| ASR: phân vai người nói (chỉ `run_eval.py --asr`) | tự host | `sherpa-onnx-pyannote-segmentation-3-0` + 3D-Speaker ERes2Net | CPU |
| Nhận biết lượt nói (chỉ cuộc gọi thoại) | tự host | `silero_vad.onnx`, `smart-turn-v3.2-cpu.onnx` | CPU |
| TTS (chỉ cuộc gọi thoại) | OpenAI | `gpt-4o-mini-tts`, giọng `coral` | API |

Nguồn: `apps/ai-agent-service/config/models.yaml` và `config/knowledge.yaml`. Đổi model không cần sửa code:

| Biến | Tác dụng |
|---|---|
| `LLM_PROVIDER` + `LLM_MODEL` | Một model cho mọi agent LLM trừ judge, ví dụ `LLM_PROVIDER=openai`, `LLM_MODEL=gpt-4.1-mini`. Đặt cả hai hoặc không đặt. Nhà cung cấp: `openai`, `google_genai`, `anthropic`, `groq`, `nvidia`, kèm key tương ứng. Policy guard vẫn dùng OpenAI Decisions API |
| `OPENAI_BASE_URL` | Endpoint tương thích OpenAI khác. Để trống thì **không ghi dòng này** (một `OPENAI_BASE_URL=` rỗng làm mọi lệnh gọi hỏng) |
| `JUDGE_MODEL` | Model khác của cùng nhà cung cấp cho judge, ví dụ `claude-haiku-5-5` |
| `AGENT_PROFILE=local` | Chạy các agent chính trên Gemini `gemini-3.5-flash-lite` bằng `GOOGLE_API_KEY` |
| `VOICE_TTS` | Giọng đọc: `openai:<giọng>`, `gemini:<giọng>`, `elevenlabs`, `vieneu:` (tự host) |
| `ASR_URL`, `ASR_API_KEY`, `ASR_LOCAL` | Dùng ASR ở máy khác (ví dụ máy GPU) thay cho container trên máy này |

### 2.2. Model tự host: phần cứng và cách tải trọng số

Không model tự host nào cần GPU. Cấu hình nhóm dùng để chạy cả stack trên một máy (web, các service, Postgres, ASR trên CPU) là **4 vCPU, 16 GB RAM** (`infra/terraform/aws/variables.tf`, `instance_type = t3.xlarge`). Riêng `ai-agent-service` dùng tối đa khoảng 3 GB RAM, thêm khoảng 1,5 GB khi bật thoại; trên Kubernetes pod này đặt request 0,5 CPU / 1 GiB, limit 2 CPU / 3 GiB (`infra/kubernetes/base/workloads.yaml`). Chạy đánh giá bằng chat (`run_eval.py`) chỉ cần embedding, không cần ASR hay TTS.

| Model | Dung lượng | Tải tự động | Tải trước bằng lệnh (ở gốc repo) |
|---|---|---|---|
| Embedding `multilingual-e5-small` | 118 MB | lần đầu tìm kiến thức, vào `apps/ai-agent-service/models/embedding/` | `PYTHONPATH=apps/ai-agent-service/src:packages/backend-common python -m ai_agent_service.components.knowledge.semantic` |
| ASR Zipformer 30M int8 | 33 MB | khi container `asr-service` khởi động (`ASR_FETCH_MODELS`) | `PYTHONPATH=apps/asr-service/src python -m asr_service.fetch --model zipformer-30m` |
| Phân vai người nói | 46 MB | không | thêm `--diarization` vào lệnh trên; file được kiểm sha256 đã ghim trong `apps/asr-service/src/asr_service/fetch.py` |
| Silero VAD, Smart Turn | | khi `ai-agent-service` bật thoại khởi động | `PYTHONPATH=apps/ai-agent-service/src:packages/backend-common python -m ai_agent_service.components.voice.fetch` |
| TTS `vieneu:` (tuỳ chọn) | khoảng 1,4 GB | lần đầu đọc câu khi `VOICE_TTS=vieneu:` | |

Trọng số được tải từ Hugging Face (`Xenova/multilingual-e5-small`, `pipecat-ai/smart-turn-v3`) và từ release của `k2-fsa/sherpa-onnx` trên GitHub.

## 3. Cài đặt và chạy toàn bộ hệ thống (Docker Compose)

```bash
git clone https://github.com/queenley/capstone_sudocode2026.git
cd capstone_sudocode2026
cp .env.example .env
```

Mở `.env` và điền ít nhất `OPENAI_API_KEY`. Các mật khẩu và token còn lại có giá trị mặc định dùng được khi chạy trên máy cá nhân; phải đổi hết trước khi triển khai thật.

```bash
docker compose up -d --build
```

Lần đầu có thể mất hơn 10 phút: build image, tải model embedding và model ASR. Lệnh này tự chạy luôn các bước khởi tạo dữ liệu ở [mục 4](#4-khởi-tạo-dữ-liệu). Theo dõi đến khi mọi service ở trạng thái `healthy`:

```bash
docker compose ps
```

| Địa chỉ | Dịch vụ |
|---|---|
| http://localhost:3000 | Web: shop, `/login` cho nhân viên, `/admin`, `/ban-hang`, `/developer` |
| http://localhost:8000 | API gateway (`/health/ready`) |
| `localhost:5432` | Postgres `app_db`, user `postgres`, mật khẩu là `POSTGRES_PASSWORD` trong `.env` |
| http://localhost:8500 | ASR service |

Mọi cổng chỉ mở trên `127.0.0.1` (`docker-compose.override.yml`).

| Lệnh | Tác dụng |
|---|---|
| `make up` | Build và chạy toàn bộ |
| `make down` | Dừng (giữ dữ liệu) |
| `docker compose down -v` | Dừng và xoá toàn bộ dữ liệu (Postgres, model đã tải, kiến thức, skill) |
| `docker compose logs -f ai-agent-service` | Xem log của trợ lý |

<details>
<summary><b>Tính năng tuỳ chọn</b>: gọi thoại, Zalo giả lập, tổng đài, Kafka</summary>

| Tính năng | Cách bật |
|---|---|
| Gọi thoại trong trình duyệt | `.env`: `AGENT_WITH_VOICE=1`, `VOICE_TTS=openai:coral`, rồi `docker compose up -d --build` |
| Zalo OA giả lập (không cần tài khoản OA) | `.env`: `ZALO_OA_ID=mock-oa`, `ZALO_APP_ID=mock-app`, `ZALO_OA_SECRET_KEY=mock-oa-secret`, `ZALO_ACCESS_TOKEN=mock-access-token`, `ZALO_OPENAPI_URL=http://host.docker.internal:8090`, `ZALO_OAUTH_URL=http://host.docker.internal:8090`; rồi `docker compose --profile zalo-mock up -d` và mở http://127.0.0.1:8090 |
| Tổng đài điện thoại (LiveKit SIP) | `docker compose --profile hotline up -d` |
| Kafka thay cho polling outbox | `docker compose --profile async up -d`, đặt `KAFKA_BROKERS=kafka:9092` |

</details>

## 4. Khởi tạo dữ liệu

`docker compose up` tự chạy hai bước đầu. Mỗi bước chạy lại an toàn: dữ liệu đã có thì bỏ qua, không nhân đôi.

### 4.1. Schema và dữ liệu cửa hàng: service `seed`

```bash
make seed
```

Lệnh trên tương đương `docker compose run --rm seed`. Script `scripts/seed/catalog.py`:

- chạy migration trong `packages/backend-common/migrations/` (tạo các schema `commerce`, `identity`, `conversation`, `memory`, `improvement`, `evaluation`);
- nạp catalog, tồn kho, khuyến mãi và chính sách của BTC (`apps/ai-agent-service/data/btc/catalog/`), cùng biến thể SKU, chính sách và ảnh sản phẩm của nhóm (`data/seed/catalog/`);
- nạp khách hàng CRM của BTC kèm lịch sử đơn hàng, đặt cho mỗi khách mật khẩu demo `DEMO_CUSTOMER_PASSWORD` (bị bỏ qua khi `ENVIRONMENT=production`).

Schema `agent` của trợ lý được tạo khi `ai-agent-service` khởi động.

### 4.2. Bộ nhớ khách hàng ban đầu: service `agent-seed`

```bash
docker compose run --rm agent-seed
```

Script `ai_agent_service.runtime.seed_prior_calls` ghi cuộc gọi trước của mỗi khách BTC (lấy từ `data/dev/scenarios`) vào sổ nhớ của trợ lý. Nhờ đó, khi chị Hoa (`0984726714`) gọi lại, trợ lý đã biết lần trước chị hỏi gì. Bước này không gọi model.

### 4.3. Tài khoản quản trị

Khi chạy trên máy, web không có tài khoản quản trị mặc định. Tạo một tài khoản (mật khẩu từ 12 ký tự, nhập ẩn):

```bash
docker compose run --rm identity-service python /app/scripts/admin/create_admin.py
```

Đăng nhập tại http://localhost:3000/login. Tài khoản nhân viên bán hàng, tư vấn viên và developer được tạo trong trang `/admin`, mục "Nhân sự & kho".

### 4.4. Sinh lại bộ dữ liệu đánh giá (tuỳ chọn, tốn phí model và ElevenLabs)

`data/dev` đã có sẵn trong repo. Chỉ chạy bước này khi muốn sinh bộ mới, từ thư mục `evaluation/data-generation`:

```bash
cd evaluation/data-generation
pip install -r requirements.txt
cp config/.env.example .env
python -m src.pipeline.run_all --plan-only
python -m src.pipeline.run_all --fresh --output ../runs/<ten-bo-moi>
```

`--plan-only` lập kế hoạch và kiểm nhãn mà không gọi model. **Luôn kèm `--output` khi dùng `--fresh`**: thiếu nó, `--fresh` xoá `data/dev`. Quy trình chi tiết ở [docs/dataset/dataset-telesales.md](docs/dataset/dataset-telesales.md).

## 5. Sử dụng trên máy cá nhân

| Vai trò | Cách vào |
|---|---|
| Khách hàng | http://localhost:3000, bấm chat với trợ lý. Đăng nhập tại `/dang-nhap` bằng số điện thoại của một khách CRM của BTC (ví dụ `0984726714`) và mật khẩu `DEMO_CUSTOMER_PASSWORD` (mặc định `quivo-demo-2026`) để trợ lý nhận ra khách |
| Nhân viên bán hàng, tư vấn viên | `/login`, rồi `/ban-hang`: hội thoại, đơn hàng, hẹn gọi lại, nhận cuộc chuyển từ trợ lý |
| Quản trị | `/login`, rồi `/admin`: sản phẩm, chính sách, kiến thức, skill, đề xuất cải tiến chờ duyệt, đánh giá |
| Developer | `/developer`: từng lượt của trợ lý, độ trễ so với ngưỡng, chi phí model; token là `DEVELOPER_TOKEN` trong `.env` |

## 6. Chạy đánh giá

Bộ chạy đánh giá chạy trực tiếp trên máy (không trong Docker) và dùng bộ chấm `reference_eval.py` của BTC.

**Một lệnh, từ máy chưa cài gì tới trace và bảng chỉ số** (macOS / Linux, cần Docker và Python 3.12):

```bash
cp .env.example .env
scripts/evaluation/full.sh --scenarios data/btc-test --only main
```

Điền `OPENAI_API_KEY` vào `.env` trước khi chạy lệnh thứ hai. Script làm lần lượt:

1. Cài đặt: tạo `.venv` và cài `requirements-dev.txt` nếu Python chưa có thư viện của dự án.
2. Bật Postgres bằng `docker compose up -d postgres` và đặt `DATABASE_URL` nếu `.env` chưa có.
3. Nạp catalog: catalog, CRM, khuyến mãi và `mock_tools.py` được đọc từ gói của BTC (`apps/ai-agent-service/data/btc`, hoặc `BTC_DATA_DIR`) và nạp lại vào database `_eval` trước mỗi kịch bản.
4. Chạy bộ kịch bản ở cả hai cấu hình (`full` và `baseline_no_memory`), in bảng chỉ số.
5. Xuất trace theo `schemas/trace_log.schema.json` của BTC: `evaluation/runs/<tên>/trace.jsonl` (hệ thống) và `trace_baseline.jsonl` (baseline).

Các mục dưới đây là từng bước làm tay, và phần chạy thêm vòng cải tiến ở [mục 6.5](#65-chạy-trọn-gói-kể-cả-vòng-cải-tiến).

### 6.1. Chuẩn bị (một lần)

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

Cần một Postgres. Cách đơn giản nhất là bật Postgres của Docker Compose:

```bash
docker compose up -d postgres
```

Thêm vào `.env` (đổi mật khẩu nếu đã sửa `POSTGRES_PASSWORD`):

```bash
DATABASE_URL=postgresql+psycopg://postgres:local-postgres-change-me@127.0.0.1:5432/app_db
```

Lần chạy đánh giá dùng database riêng tên `app_db_eval` (hoặc `EVAL_DATABASE_URL`, tên phải kết thúc bằng `_eval`). Database này được tạo ở lần chạy đầu và xoá sạch trước mỗi kịch bản, nên không động tới dữ liệu của cửa hàng.

### 6.2. Chạy trên bộ kịch bản của BTC

Chép các file kịch bản (`*.json`, định dạng `apps/ai-agent-service/data/btc/schemas/scenario_format.md`) vào thư mục [`data/btc-test/`](data/btc-test/), rồi chạy:

```bash
python run_eval.py --scenarios data/btc-test
```

Lệnh chạy cả hai cấu hình `full` và `baseline_no_memory` rồi in bảng chỉ số bằng `reference_eval.py` của BTC. Kết quả ghi vào `evaluation/runs/<mã run>/` (không nằm trong git).

- Chỉ cần một file sai định dạng là lệnh dừng trước khi gọi model, in `Rejected <tên file>: <lý do>`. File có tên bắt đầu bằng `_` được bỏ qua.
- `--scenarios` nhận thư mục bất kỳ, không bắt buộc là `data/btc-test`. Không truyền `--scenarios` thì lệnh chạy bộ mẫu công khai `apps/ai-agent-service/data/btc/test_set/public_sample`.
- Chạy riêng từng cấu hình, mỗi cấu hình ra một file trace, theo đúng quy trình chấm chéo của BTC:

```bash
python run_eval.py --scenarios data/btc-test --config full --out full.jsonl
python run_eval.py --scenarios data/btc-test --config baseline_no_memory --out baseline.jsonl
```

| Tuỳ chọn | Tác dụng |
|---|---|
| `--only SCN-GEN-0001` | Chỉ chạy một kịch bản (lặp lại để chọn nhiều) |
| `--resume <thư mục run>` | Chạy tiếp một run bị dừng giữa chừng |
| `--judge` | Chấm thêm bằng LLM-as-a-judge theo rubric BTC (cần `ANTHROPIC_API_KEY`) |
| `--asr <thư mục chứa ground_truth.json>` | Đo WER, CER, entity accuracy của ASR; audio đặt trong thư mục con `audio/` |
| `--performance <thư mục run>` | Bảng độ trễ và chi phí của một run đã xong, không gọi model |
| `--help` | Mọi tuỳ chọn khác |

**Gói BTC bản mới.** Nếu BTC có catalog, CRM, chính sách hoặc `mock_tools.py` mới, đặt biến môi trường `BTC_DATA_DIR=/duong-dan/goi-btc` thay vì chép đè vào `apps/ai-agent-service/data/btc` (test `tests/agent/test_btc_pack.py` ghim hash từng file của gói hiện tại).

### 6.3. Chấm lại kết quả trong báo cáo (không gọi model, không cần mạng)

Trace của các lần chạy ngày 27/11 nằm trong `evaluation/results/20261127/`. Lệnh sau in lại bảng chỉ số của hệ thống so với baseline trên bộ 43 kịch bản:

```bash
python apps/ai-agent-service/data/btc/eval/reference_eval.py \
  --scenarios evaluation/results/20261127/scenarios/representative-43 \
  --trace evaluation/results/20261127/harness/representative-43/r0-c-full/full.jsonl \
  --baseline evaluation/results/20261127/baseline/representative-43/baseline.jsonl
```

Kết quả trùng với bảng ở [Kết quả đánh giá](#kết-quả-đánh-giá). Bộ chấm ghi thêm `report.json` vào thư mục đang đứng. Lệnh cho mọi cột khác ở [evaluation/results/20261127/README.md](evaluation/results/20261127/README.md).

### 6.4. Kiểm tra truy hồi kiến thức (không gọi LLM, không cần database)

```bash
make eval
```

Lệnh này chạy `evaluation/rag_offline.py`: knowledge base của trợ lý trả lời 60 câu hỏi có nhãn của BTC, chấm Recall@3 và Recall@5. Lần chạy đầu tải model embedding `multilingual-e5-small` về máy.

### 6.5. Chạy trọn gói, kể cả vòng cải tiến

```bash
scripts/evaluation/full.sh --scenarios data/btc-test
```

Không có `--only`, script chạy ba phần sau bước chuẩn bị ở trên. Đánh giá ASR là lệnh riêng ở [mục 6.6](#66-đánh-giá-asr-lệnh-riêng). Mỗi phần gọi model thật; script in danh sách việc sẽ làm và hỏi xác nhận trước (bỏ hỏi bằng `--yes`).

| Phần | Làm gì | Kết quả |
|---|---|---|
| `main` | Baseline và hệ thống trên bộ kịch bản `--scenarios`, in bảng chỉ số | `evaluation/runs/<tên>/trace.jsonl`, `trace_baseline.jsonl`, `main/report.json` |
| `ablation` | Bảng 5 cột trên 19 kịch bản đóng băng (`evaluation/results/20261127/scenarios/ab-19`): Baseline, Harness, +GapLoop, +Reflection, Combined, dùng hai phiên bản đã học và đã duyệt có trong repo (kiến thức v9, skill v1) | `evaluation/runs/<tên>/ablation-table.md` |
| `learning` | Hai vòng cải tiến chạy thật từ agent gốc bằng `improve round`: Knowledge Gap Loop trên `data/gap-loop`, Reflection trên `data/reflection/warranty`. Mỗi vòng đo R0 trên bộ đóng băng, học trên bộ học, công bố, đo R1, so sánh từng ca rồi quay agent về phiên bản 0 | `evaluation/runs/<tên>-gap/`, `evaluation/runs/<tên>-reflection/` (so sánh in ra log, phần đã học trong `learned/`) |

| Tuỳ chọn | Tác dụng |
|---|---|
| `--only main,ablation,learning` | Chỉ chạy các phần này |
| `--name <tên>` | Tên lần chạy (mặc định `full-<ngày giờ>`) |
| `--reflection-set warranty\|budget\|conduct` | Bộ học của Reflection |
| `--kb-version N`, `--skills-version N` | Phiên bản dùng cho các cột của phần `ablation` |
| `--dry-run` | Chỉ in các lệnh sẽ chạy, không gọi model |
| `--no-setup` | Bỏ bước chuẩn bị khi môi trường đã sẵn sàng |

- Trong vòng `learning`, thay đổi được duyệt tự động (`--scripted`) và được ghi lại là duyệt tự động. Trong sản phẩm, mọi thay đổi chờ admin duyệt ở trang `/admin`.
- `improve round` chỉ chạy từ agent gốc (phiên bản 0) và khi xong thì chuyển các phiên bản đã học sang thư mục của vòng. Vì vậy script cất tạm `data/kb/v9.jsonl`, `data/skills/v1.yaml` và `config/knowledge.yaml` trước khi chạy, và luôn trả lại khi kết thúc, kể cả khi một vòng dừng giữa chừng.
- Toàn bộ log ở `evaluation/runs/<tên>/full.log`. In lại bảng 5 cột từ kết quả đã lưu, không gọi model:

```bash
python run_eval.py --report agent --run router=evaluation/results/20261127/harness/ab-19 --run gaploop=evaluation/results/20261127/gaploop/ab-19 --run reflection=evaluation/results/20261127/reflection/ab-19 --run combined=evaluation/results/20261127/combined/ab-19
```

### 6.6. Đánh giá ASR (lệnh riêng)

Đánh giá ASR tách riêng khỏi `full.sh`: nó nhận audio thay vì kịch bản chat, chạy hoàn toàn trên CPU của máy và không gọi model trả phí nào. Bộ chấm là `wer_cer` trong `reference_eval.py` của BTC.

Cài thư viện ASR và tải trọng số (một lần, 79 MB, có kiểm sha256 đã ghim; lưu vào `apps/asr-service/models/`, hoặc `ASR_MODELS_DIR`):

```bash
pip install -r apps/asr-service/requirements.txt
PYTHONPATH=apps/asr-service/src python -m asr_service.fetch --model zipformer-30m --diarization
```

Chạy trên bộ 24 cuộc gọi hai người nói có sẵn trong repo:

```bash
python run_eval.py --asr data/dev/asr_test --asr-transcribe --asr-turns --out evaluation/runs/asr-test
```

Với bộ audio của BTC, đặt `ground_truth.json` (định dạng `apps/ai-agent-service/data/btc/asr/ground_truth.json`) cạnh thư mục `audio/` chứa các file wav, rồi trỏ `--asr` vào thư mục đó. Lệnh in WER, CER, entity accuracy (số tiền, số điện thoại) và độ chính xác phân vai người nói cho ba lớp: `raw` (đầu ra ASR), `corrected` (sau từ điển tên sản phẩm), `agent_input` (văn bản agent nhận). Kết quả ghi vào `report.json` trong thư mục `--out`. Cách chuẩn hoá trước khi tính và các kết quả đã đo: [docs/evaluation/04-asr.md](docs/evaluation/04-asr.md).

## 7. Chạy test

```bash
make test
```

Lệnh trên chạy `python -m pytest -q` (cần môi trường ở [mục 6.1](#61-chuẩn-bị-một-lần)) rồi kiểm tra kiểu TypeScript của web (cần `npm ci` trong `apps/web` trước). Test Python không gọi model và không cần mạng. Test riêng của web:

```bash
cd apps/web
npm ci
npm run test:unit
```

## 8. Tài liệu

| Tài liệu | Nội dung |
|---|---|
| [docs/architecture/00-tong-quan.md](docs/architecture/00-tong-quan.md) | Kiến trúc: sơ đồ hệ thống, vòng lặp harness, bộ nhớ, tools, triển khai, quyết định thiết kế |
| [docs/dataset/dataset-telesales.md](docs/dataset/dataset-telesales.md) | Bộ dữ liệu: cách sinh, phân bố, hạn chế, xử lý dữ liệu cá nhân |
| [docs/evaluation/00-tong-quan.md](docs/evaluation/00-tong-quan.md) | Báo cáo đánh giá: bảng chỉ số, so với baseline, trước và sau cải tiến, phân tích lỗi |
| [docs/architecture/05-trien-khai.md](docs/architecture/05-trien-khai.md) | Triển khai lên AWS EKS |
| [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES) | Giấy phép của mã nguồn bên thứ ba |
