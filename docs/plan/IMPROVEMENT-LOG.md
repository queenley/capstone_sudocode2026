# Nhật ký cải tiến

Mỗi lần sửa case sai hoặc thêm tính năng, thêm một mục vào đây, mới nhất ở trên. Cách ghi: [skill `improvement-log`](../../.claude/skills/improvement-log/SKILL.md). Đề xuất trước khi code vẫn nằm ở [README](README.md) và [backlog](BACKLOG.md); file này ghi những gì đã làm và kết quả thật.

Trạng thái: `đang đo` (đã code, chưa có số trước/sau) · `xong` (có số đo) · `bỏ` (quay lui, ghi lý do).

## Mẫu

```markdown
### YYYY-MM-DD · Tên cải tiến

Loại: ... · Trạng thái: ... · Chỉ số: TSR / CCR / RQR / HR / latency / ...

- **Vấn đề:**
- **Bằng chứng:**
- **Sửa:**
- **Đã kiểm:**
- **Số đo:** trước ... / sau ..., cohort ..., hoặc `chưa đo`
- **Còn lại:**
```

## Các mục

### 2026-12-13 · Câu báo nhân viên gọi xác nhận đơn COD trên 2 triệu nói thành câu riêng, kèm lý do

Loại: hard guard (`order_followup`) · Trạng thái: xong · Chỉ số: không có (chỉ đổi câu chữ)

- **Vấn đề:** khi câu trả lời đã có mã đơn và cách thanh toán, câu harness tự thêm thành "Dạ đơn OD600017 nhân viên bên em sẽ gọi xác nhận…", sai ngữ pháp và không nói vì sao phải gọi. Người dùng còn tưởng agent không báo.
- **Bằng chứng:** đơn COD 5.200.000đ thử trên prod ngày 13/12 (OD600017). Đơn chuyển khoản 7.690.000đ (OD600016) không có câu này, và đúng như vậy: chính sách (VC, QT-COD) chỉ bắt gọi xác nhận đơn **COD** trên 2.000.000đ.
- **Sửa:** `components/guardrails/hard.py` `order_followup`:
  - cuộc gọi xác nhận thành câu riêng: "Dạ vì đơn thanh toán khi nhận hàng trên 2 triệu, nhân viên bên em sẽ gọi xác nhận trong vòng 4 giờ làm việc trước khi giao ạ.";
  - lượt tạo nhiều đơn thì câu đó nêu mã đơn;
  - khi nào thêm câu thì giữ nguyên, theo cờ `needs_confirmation_call` của tool.
- **Đã kiểm:** `tests/agent/test_order_confirmation_line.py`: 7 test qua, đã sửa câu mong đợi. Cả bộ `tests/agent` chỉ còn lỗi ASR và voice do Windows.
- **Số đo:** không áp dụng. Câu vẫn có "gọi xác nhận", đúng thứ extractor đọc để lấy `needs_confirmation_call`.
- **Còn lại:** không.

### 2026-12-13 · Khách đã đủ thông tin đặt hàng thì tạo đơn ngay, không chỉ "em đã ghi nhận" rồi dừng

Loại: prompt (call_state, hot graph) · Trạng thái: đang đo · Chỉ số: số lượt từ khi khách đủ thông tin tới khi tạo đơn; TSR các kịch bản đặt hàng qua web chat

- **Vấn đề:** khách đã nói muốn đặt, đã có số điện thoại, rồi gửi địa chỉ kèm "chuyển khoản". Agent chỉ xác nhận lại địa chỉ và dừng. Đơn và mã QR chỉ có khi khách hỏi "giờ tôi phải làm gì tiếp theo".
- **Bằng chứng:** cuộc 175 trên quivo.io.vn ngày 13/12 (không lưu hội thoại). Trace của lượt có địa chỉ chỉ gọi `location.lookup` và `delivery.estimate`, không gọi `order_create`, và guard cho qua. Prompt không cho advisor biết đơn đã đủ để tạo.
- **Sửa:**
  1. `pipeline/hot/call_state.py`:
     - `order_step(...)` tính bước kế tiếp của đơn từ trạng thái thật: khách đã muốn đặt (`WANTS`, `WANTS_PLAIN`), mã hàng đã báo giá, có số điện thoại, có địa chỉ, có cách thanh toán (khi `ORDER_ASK_PAYMENT` bật), đơn đã tạo hay đang chờ khách đồng ý;
     - còn thiếu: dặn advisor hỏi gộp đúng những thứ còn thiếu trong câu này;
     - đã đủ: dặn gọi `order_create` ngay lượt này.
  2. `pipeline/hot/nodes.py`:
     - `_order_step` thêm dòng đó vào `call_state` của advisor mỗi lượt;
     - `_has_address`: chắc có địa chỉ khi có token ADDR, `delivery_area`, hoặc lời khách có từ địa danh (`PLACE_WORDS`: quận, huyện, phường, xã, tổ, ấp, tỉnh, HCM, Hà Nội…);
     - không chắc thì trả None, và advisor tự xem khách đã nói địa chỉ chưa. Không bao giờ báo "thiếu địa chỉ" khi khách có thể đã nói.
  3. Chỗ sửa nằm trước advisor vì web chat stream từng câu, nên không sinh lại được lượt đã trả lời.
  4. `components/intake/pii.py`: `PAYMENT_PART`. Phần sau dấu phẩy là cách thanh toán thì địa chỉ dừng ở đó. Trước đây "…, Đà Nẵng, COD" bị gộp thành một token ADDR vì "COD" ngắn, viết hoa như tên địa danh; cách thanh toán khách đã chọn bị che, và agent hỏi lại COD hay chuyển khoản.
- **Đã kiểm:**
  - `tests/agent/test_order_next_step.py` (mới, có cả test cho `PAYMENT_PART`) cùng 2 file test đặt hàng đều qua;
  - cả bộ `tests/agent`: 2080 passed; chỉ còn lỗi ASR và voice do môi trường Windows, giống trước khi sửa;
  - chạy với model thật (graph thật, web chat), 3 kịch bản, tạo đơn đúng lượt mọi lần (cuộc 175: 3 lần; thanh toán ở câu sau: 2 lần; ", COD" sau bản sửa 4: 1 lần):
    - 5 lượt của cuộc 175: địa chỉ cùng "chuyển khoản" trong một câu;
    - tên, số và địa chỉ trong một câu, cách thanh toán ở câu sau;
    - địa chỉ có ", COD" ở cuối. Lần đầu kịch bản này hỏi lại thanh toán, nên có sửa 4.
- **Số đo:** chưa đo trên cohort.
- **Còn lại:**
  - deploy lại ai-agent-service;
  - `PAYMENT_PART` đổi cách che địa chỉ, nên cũng đổi lượt eval có địa chỉ kèm cách thanh toán;
  - đơn vẫn được tạo khi khách chưa nói tên. Từ trước, tên không bắt buộc.

### 2026-12-13 · Xin số điện thoại, tên, địa chỉ và cách thanh toán trong một câu khi khách muốn đặt; không tự chọn COD

Loại: prompt (lane, skill `place-order`) · Trạng thái: đang đo · Chỉ số: số lượt từ khi khách nói đặt tới khi tạo đơn; TSR các kịch bản đặt hàng qua web chat

- **Vấn đề:** trong web chat, agent chỉ biết số điện thoại khi khách tự gõ ra. Guard `order_create` chặn đơn thiếu số, nhưng prompt không cho agent biết là đang thiếu. Vì vậy agent hỏi địa chỉ trước, lượt sau hỏi thanh toán và "anh hay chị", rồi mới tới số điện thoại. Khi khách gõ tên sai dấu, agent nói chưa hiểu, và lúc khách hỏi "đơn hàng của tôi" thì xin số để "xác nhận danh tính" dù đơn chưa được tạo.
- **Bằng chứng:** người dùng gửi một hội thoại trên quivo.io.vn ngày 13/12 (không lưu). Trong code, `_order_basics` có lý do "Chưa có số điện thoại…", nhưng `prompt_parts` không ghi gì về số điện thoại.
- **Sửa:**
  1. `agents/advisor.py`:
     - `NO_PHONE_NOTE` vào phần lane khi `customer_phone` trống: khách muốn đặt thì xin gộp một lần những gì còn thiếu (tên và cách xưng hô, số điện thoại, địa chỉ);
     - `NAME_ANSWER_NOTE`: sau khi đã xin tên, câu trả lời ngắn là tên khách, kể cả gõ sai;
     - lời hỏi xưng hô lúc đặt hàng thêm "cho em xin tên".
  2. `intake/honorific.py`: `ASKED` nhận cả "xin tên", để không hỏi xưng hô lần nữa.
  3. `skills.yaml` `place-order`: xin số điện thoại, tên, xưng hô cùng câu hỏi địa chỉ, ngay lượt khách muốn đặt. Hotline có số từ đường dây nên không bị hỏi.
  4. Không tự chọn COD ở prod (người dùng yêu cầu ngày 13/12):
     - `actions.check(payment_chosen=…)` trả `NO_PAYMENT` khi khách chưa nói cách thanh toán. Cách khách đã nói lấy từ `call_facts.payment`, hoặc từ `PAYMENT_WORDS` trong lời của lượt này ("COD", "tiền mặt", "ck", "momo"…);
     - `PAYMENT_ASK_NOTE` vào prompt;
     - bật bằng `ORDER_ASK_PAYMENT`, mặc định bật. `run_eval.py` đặt `0`, giữ COD như kịch bản BTC (`PAYMENT_COD_NOTE`), nên số eval vẫn so được với các run trước.
  5. `order_status` cho đơn vừa tạo trong chính cuộc này thì không đòi `VERIFIED`. Trước đó khách mới (UNKNOWN) hỏi "đơn của tôi" thì bị xin xác nhận danh tính.
- **Đã kiểm:**
  - test mới: `tests/agent/test_order_asks_payment.py` và 2 test trong `test_remembered_honorific.py`; cả bộ `tests/agent` chỉ còn lỗi ASR do môi trường Windows;
  - chạy thử với model thật (graph thật, web chat, không có số), 4 lần. Sau bản sửa cuối, 2/2 lần đúng: một câu xin tên, xưng hô, số, địa chỉ và thanh toán; khách đưa số và địa chỉ mà chưa nói thanh toán thì agent hỏi COD hay chuyển khoản; "COD nhé" thì đọc lại đơn và tạo OD600001; "vậy đơn hàng của tôi" thì `order_status` trả đúng đơn.
- **Số đo:** chưa đo trên cohort.
- **Còn lại:** deploy lại ai-agent-service. Prod chưa tách được "đọc lại đơn" và "tạo đơn" thành hai lượt khi khách đã nói "đặt" từ trước (PB-09 đọc lại rồi tạo trong cùng lượt).

### 2026-12-13 · Chạy tìm kiếm thị trường từ trang admin

Loại: tính năng (vòng cải tiến, trang admin) · Trạng thái: đang đo · Chỉ số: số thẻ so sánh được soạn và duyệt

- **Vấn đề:** người dùng báo market search ở UI nhân viên không bấm được. Mục "Thẻ so sánh thị trường" chỉ đọc và duyệt thẻ có sẵn. Khi chưa có thẻ, mục này chỉ hiện dòng lệnh CLI `market-research`, không có nút nào để chạy.
- **Bằng chứng:** `apps/web/src/features/admin/market-cards.tsx` không có lệnh gọi chạy; `api/routes/improvement.py` chỉ có route đọc và duyệt. Máy local chưa có `IMPROVEMENT_DIR/market`, tức chưa từng chạy; key Brave đã có trong `.env`.
- **Sửa:**
  1. `api/routes/improvement.py`:
     - `POST /api/developer/improvement/market/run` (chỉ admin) chạy nền `market.research` (theo nhóm hàng hoặc SKU) hoặc `market.research_gaps`;
     - mỗi lần chỉ một lượt (409); bản ghi lượt chạy nằm ở `IMPROVEMENT_DIR/market/run.json` (EFS trên EKS), nên pod nào cũng đọc được; lượt im quá 30 phút coi như đã chết;
     - `GET …/market/run` trả lượt gần nhất và danh sách nhóm hàng.
  2. `market-cards.tsx`: chọn nhóm hàng và số sản phẩm, nút "Tìm trên web và soạn thẻ", nút "Soạn gợi ý cho câu hỏi thiếu kiến thức", trạng thái đọc lại mỗi 5 giây, tự tải lại thẻ khi xong. Thẻ soạn ra vẫn chờ người duyệt như trước.
- **Đã kiểm:** `tests/agent/test_market_run_route.py`, 4 passed: chạy một lần, lượt thứ hai bị chặn; lỗi ghi lý do; thiếu nhóm hàng thì 422; lượt chết được giải phóng. `tsc` và `next build` qua.
- **Số đo:** `chưa đo` (chưa bấm chạy thật; mỗi lượt tốn phí Brave và model).
- **Còn lại:**
  - nút này nằm ở trang admin, không ở console bán hàng;
  - pod chạy research bị khởi động lại giữa chừng thì lượt đó mất, sau 30 phút mới chạy lại được.

### 2026-12-13 · Lịch sử cuộc gọi hiện giờ của shop, không phải giờ máy chủ

Loại: sửa lỗi (runtime, console bán hàng) · Trạng thái: đang đo · Chỉ số: đúng ngày giờ trong lịch sử

- **Vấn đề:** người dùng báo khi mở lịch sử cuộc gọi, giờ hiện ra là giờ hiện tại của máy chủ (ví dụ 13/12), không phải ngày đoạn chat diễn ra theo đồng hồ của shop: ngày kinh doanh 15/10 hoặc ngày giờ người test chọn (`sent_at`).
- **Bằng chứng:** đọc code. Bảng `turns` chỉ có `created_at DEFAULT now()`, không lưu thời điểm của lượt. Những chỗ hiện giờ máy chủ:
  - console bán hàng: danh sách cuộc gọi (`started_at`), từng phiên, từng tin nhắn (`turn.created_at`), mục "Bắt đầu/Kết thúc" trong bằng chứng;
  - `memory_search_calls` ghi ngày của câu cũ bằng `c.started_at`;
  - `turn_times` (`observed_at` của fact sau cuộc gọi) lấy `created_at`;
  - tổng quan "đơn hôm nay" so với ngày của trình duyệt, trong khi đơn mang ngày kinh doanh.
  Đoạn chat bên shop (`platform.append_messages(at=…)`) và đơn hàng đã đúng.
- **Sửa:**
  1. `runtime/harness.py`: `persist` ghi `meta.at`, tức thời điểm của lượt (`state.now` = `turn_clock`), vào mỗi lượt. `turn_moments` tính giờ shop cho cả lượt không có `at` (tin của nhân viên, câu nối, lượt cũ): lấy `at` gần nhất cộng thời gian thật đã trôi qua, hoặc 10:00 ngày kinh doanh. `turn_times` dùng giờ này.
  2. `api/routes/agent_calls.py`: mỗi cuộc gọi và mỗi lượt có thêm trường `at`. `list_calls` và `alerts.waiting` đọc `first_at`, là `meta.at` của lượt đầu. Thêm `GET /api/agent/clock` trả ngày kinh doanh cho nhân viên bán hàng.
  3. `mcp/servers/memory.py`: ngày của câu cũ lấy `meta.at`, rồi `business_day`, cuối cùng mới đến `started_at`.
  4. Web: `call-console.tsx` và `call-evidence.tsx` hiện `at`; "Kết thúc" dời theo `at`. `overview.tsx`/`labels.ts`: "hôm nay" là ngày kinh doanh. Thứ tự sắp xếp vẫn theo giờ máy chủ.
- **Đã kiểm:** `tests/agent/test_shop_clock_history.py`, 4 passed. `tsc --noEmit` qua. ESLint không chạy được vì config của repo.
- **Số đo:** `chưa đo` (chưa mở console trên app thật).
- **Còn lại:**
  - lượt lưu trước bản sửa không có `meta.at`, nên hiện 10:00 ngày kinh doanh của cuộc gọi cộng thời gian đã trôi qua;
  - màn live monitor và log Zalo vẫn dùng giờ thật (đó là giám sát và giao nhận thật).

### 2026-12-13 · Chịu được khoảng 50 người chat cùng lúc trên EKS

Loại: tính năng (api-gateway, hạ tầng) · Trạng thái: đang đo · Chỉ số: lỗi 429, latency khi có nhiều phiên

- **Vấn đề:** gateway giới hạn 120 request/phút theo `request.client.host`. Sau ALB (`target-type: ip`), đó là IP nội bộ của ALB, nên mọi khách dùng chung 2–3 bucket: khoảng 50 người sẽ nhận 429 trong vòng một phút. Aurora `min_capacity = 0` tự tắt khi vắng, và lần thức dậy 15–30 s dài hơn thời gian chờ pool 10 s.
- **Bằng chứng:** đọc config và code: `apps/api-gateway/src/main.py`, `Dockerfile`, `overlays/aws-production/ingress.yaml`, `infra/terraform/aws-eks/data.tf`. Chưa chạy thử tải ở mức 50.
- **Sửa:**
  1. `apps/api-gateway/Dockerfile`: uvicorn chạy với `--proxy-headers --forwarded-allow-ips "*"`, tin `X-Forwarded-For` của ALB. Chỉ ALB tới được pod.
  2. `apps/api-gateway/src/main.py` (`rate_keys`, `counted`): đếm theo phiên, tức hash của bearer token (`conversation_token` của khách), ngưỡng `RATE_LIMIT_PER_MINUTE` = 120. Request không có token thì đếm theo IP. Request có token còn bị đếm vào IP với ngưỡng `RATE_LIMIT_PER_IP_PER_MINUTE` = 1200, để token tự bịa không né được giới hạn và cả lớp chung Wi-Fi vẫn đủ.
  3. `infra/terraform/aws-eks/data.tf`: `min_capacity = 0.5`. Terraform bỏ qua khối này (`ignore_changes = all`), nên phải chạy lệnh `aws rds modify-db-cluster` trong `docs/deployment/eks-deploy.md`.
  4. `overlays/aws-production/scaling.yaml`: agent tối thiểu 5 pod (khoảng 30 lượt cùng lúc), kèm ghi chú lý do.
- **Đã kiểm:** `tests/test_gateway.py`, 11 passed, 1 skipped, gồm 2 test mới: mỗi phiên một giới hạn sau cùng IP, token bịa không vượt ngưỡng IP; Dockerfile có cờ proxy. `kubectl kustomize overlays/aws-production` dựng được.
- **Số đo:** `chưa đo`.
- **Còn lại:**
  - chạy `run_eval.py --performance --sessions 10,25,50` trên staging (tốn phí model);
  - áp dụng Aurora 0.5 ACU bằng AWS CLI (tốn thêm khoảng 0,06 USD/giờ);
  - 50 cuộc gọi thoại cùng lúc vẫn chưa được: trần 10 pod × 4 cuộc, `asr-service` 1 replica;
  - tài khoản AWS bị đóng ngày 27/11, cần kiểm lại trước khi deploy.

### 2026-12-12 · Không nói lại câu đã nói ở lượt trước

Loại: sửa lỗi (hot path, `_offer`; prompt advisor) · Trạng thái: đang đo · Chỉ số: độ dài câu trả lời, CCR, latency

- **Vấn đề:** người dùng báo câu trả lời lặp và dài dòng. Agent nhắc lại ở lượt sau những câu đã nói ở lượt trước:
  - "Nhân viên sẽ gọi xác nhận trước khi giao";
  - giá, mã đơn, mã vận đơn;
  - việc vừa làm, ví dụ "em đã cập nhật địa chỉ…" nói lại khi khách chỉ nói "làm ơn cập nhật giúp anh nhé".
- **Bằng chứng:**
  - Trace `full-dev/combined` (17/11, 4.600 lượt), so độ trùng chữ:
    - 806 lượt (17,5%) có câu trùng ≥ 80% chữ với một câu của lượt trước trong cùng cuộc gọi;
    - 6,3% số lượt mở đầu bằng câu trùng ≥ 90% chữ với câu đã nói.
  - Run `verbose-probe-5` (12/12, SCN-GEN-0051, code hiện tại): lượt 3 của cuộc gọi 2 trả lời gần nguyên văn lượt 2.
- **Sửa:** `pipeline/hot/nodes.py`, khi so câu bỏ dấu câu và các từ lễ phép, xưng hô (dạ, ạ, nhé, chị, anh...):
  1. Câu thứ hai trở đi trùng ≥ 90% chữ với một câu agent đã nói trong 8 tin nhắn gần nhất thì không nói (`repeats_earlier_turn`).
  2. Câu mở đầu trùng ≥ 75% chữ với câu đã nói thì advisor viết lại một lần (`REPEAT_REASON`), qua cơ chế viết lại sẵn có:
     - chỉ khi lượt của khách không phải câu hỏi (`customer_asks`): khách hỏi lại giá thì nhắc lại giá là trả lời đúng;
     - bản viết lại vẫn lặp thì vẫn nói, không rơi vào câu fallback.
  3. Không áp cho:
     - câu hỏi;
     - câu đọc lại hay xác nhận đơn, câu có mã đơn;
     - câu "cho em xin..." mà khách chưa đáp;
     - mọi câu, khi khách xin nhắc lại ("nhắc lại", "đọc lại", "chưa nghe rõ"...).
  - `config/prompts/agent/advisor/rules.md`, luật 17: trả lời đúng điều khách vừa hỏi, không nhắc lại điều đã nói ở lượt trước trừ khi khách hỏi lại.
- **Đã kiểm:**
  - `tests/agent/test_no_repeat_across_turns.py`, 7 test;
  - trên trace 17/11: bước 1 bỏ 37 câu (0,8% số lượt); bước 2 bật ở 3,5% số lượt.
- **Số đo (13/12, kiểm trước deploy):** 49 kịch bản, mỗi persona một, `--config full`, extractor `product-extractor-v14`. So với câu trả lời của run `full-dev/combined` (16/11) trên cùng 49 kịch bản, được gắn nhãn lại bằng v14:
  - RQR 11,0 → 6,3; CCR 55,9 → 59,9; HR giá & KM 5,9 → 5,4; vi phạm guardrail 8 → 7;
  - TSR 71,4 → 69,4 (35 → 34/49): 3 ca bảo hành, đổi trả thiếu câu chính sách. Các lượt đó không bị viết lại hay chặn, nên là dao động của model;
  - p95 TTFT 4.642 → 4.386 ms; p95 total 5.942 → 5.253 ms.
  - Bộ lọc lặp viết lại khoảng 5/523 lượt.
  - Run: `evaluation/runs/predeploy-personas-20261213`, `old-49-relabel-v14`.
- **Số đo:** SCN-GEN-0051, 12 lượt, `--no-extract`:

  | | trước (`verbose-probe-5`) | sau (`verbose-probe-7`) |
  |---|---|---|
  | Lượt 3 cuộc gọi 2 ("Làm ơn cập nhật giúp anh nhé.") | "Dạ, em đã cập nhật địa chỉ đơn OD900302 sang Thủ Đức, TP.HCM cho anh rồi ạ." (lặp lượt 2) | "Dạ vâng anh, em đã cập nhật địa chỉ mới giúp anh rồi ạ." |
  | Số lần viết lại | 0 | 1 trên 12 lượt |
  | Latency lượt đó | 1.243 ms | 2.441 ms |

  Một kịch bản, chưa chấm bằng extractor, nên chưa so được TSR, RQR, HR.
- **Còn lại:**
  - khi khách hỏi (lượt 2–4 cuộc gọi 1), agent vẫn nhắc mã đơn và mã vận đơn ở mỗi câu trả lời;
  - lượt có viết lại chậm thêm khoảng một lượt gọi model;
  - đã thử đặt trần số ký tự cho câu trả lời nhưng bỏ, vì nó cắt mất câu tư vấn có nội dung;
  - đổi prompt nên lượt đầu sau khi deploy không dùng được prompt cache.

### 2026-12-12 · "k" sau con số là nghìn; số tiền gõ không dấu

Loại: sửa lỗi (intake, ITN) · Trạng thái: đang đo · Chỉ số: TSR, HR (giá sai)

- **Vấn đề:** `text.clean` đổi mọi chữ "k" đứng riêng thành "không" trước khi ITN đọc số tiền. Ba lỗi đọc số đi kèm:
  - "k" đứng riêng sau con số bị đổi thành "không":
    - "hai trăm bốn chín k" ra "249 không";
    - "bốn chín k thôi" ra "490 thôi";
    - "giá 249 k" không còn là tiền.
  - Với số gõ không dấu, "ngan sach" (ngân sách) bị đọc thành "ngàn".
  - "tam nam trieu" (tầm năm triệu) bị đọc thành 85 triệu.
- **Bằng chứng:** chạy trực tiếp `text.clean` rồi `itn.normalise` trên các câu trên.
- **Sửa:**
  - `components/intake/text.py`, `_after_number`: "k" đứng riêng được giữ nguyên (ITN đọc là nghìn) khi ngay trước nó là con số:
    - là chữ số;
    - hoặc là chữ số đọc bằng lời, có dấu hoặc không, miễn không chỉ toàn những từ đa nghĩa như "năm", "ba", "tư".
    - Câu vẫn được hiểu là hỏi (giữ "không") khi con số đứng sau size, màu, số, cái, tháng...: "có size 40 k".
  - `components/intake/itn.py`, `_toneless`:
    - từ chỉ đơn vị (nghin, ngan, trieu...) đứng đầu dãy mà trước nó không có số thì không phải đơn vị tiền;
    - "tam" đứng trước một chữ số được hiểu là "tầm".
  - `DIGIT_THEN_WORDS`: "5 trăm nghìn" ra 500.000đ.
- **Đã kiểm:** `tests/agent/test_intake_and_identity.py`, thêm 22 trường hợp, gồm cả các câu vẫn phải giữ nghĩa hỏi.
- **Số đo:** chưa đo.
- **Còn lại:**
  - "bảy tám triệu" (từ 7 đến 8 triệu) vẫn bị đọc thành 78.000.000đ, cả khi gõ có dấu;
  - "k" ngay sau dấu chấm vẫn bị đổi thành "không".

### 2026-12-12 · Hỏi lại khi hai đoạn KB điểm sát nhau: không làm

Loại: tính năng (truy hồi) · Trạng thái: bỏ · Chỉ số: số lượt hỏi lại thừa (RQR, TSR)

- **Vấn đề:** ý định ban đầu là khi hai đoạn đứng đầu `kb_search` có điểm gần bằng nhau và thuộc hai tài liệu khác nhau, agent hỏi khách một câu làm rõ thay vì chọn đại.
- **Bằng chứng:** trên 60 câu `rag/qa_labeled.json`, cả bản gốc lẫn bản bỏ dấu, hybrid, có 103 lượt không abstain:
  - lấy ngưỡng chênh cosine < 0,005 thì cờ bật ở 22/103 lượt (21%), và 12 lượt trong số đó đoạn đầu đã đúng;
  - ngưỡng 0,01 bật 38/103 lượt.
  - Cosine của e5 dồn sát nhau, nên khoảng cách điểm không tách được câu mơ hồ với câu rõ.
- **Sửa:** không thêm. Advisor vẫn đọc 3 đoạn đầu nên thấy được khi hai đoạn trả lời khác nhau. Câu hỏi làm rõ chỉ thêm cho catalogue `match: fuzzy` (mục bên dưới).
- **Đã kiểm:** script đo tạm, không vào repo.
- **Số đo:** như trên.
- **Còn lại:** nếu muốn làm, cần tín hiệu khác điểm số, ví dụ hai đoạn đứng đầu nêu hai con số khác nhau cho cùng một điều.

### 2026-12-12 · Câu hỏi nối tiếp "cái đó", "máy này": tìm KB kèm sản phẩm đang nói

Loại: tính năng (truy hồi, `load_context`) · Trạng thái: đang đo · Chỉ số: CCR, TSR

- **Vấn đề:** "cái đó bảo hành mấy năm" không chứa chữ nào của sản phẩm, nên `kb_search` không tìm được đoạn viết riêng cho sản phẩm đó.
- **Bằng chứng:** chưa có case thất bại cụ thể trong run. Đây là lỗ hổng đọc ra từ code: `_knowledge` gửi nguyên câu khách làm truy vấn.
- **Sửa:** `pipeline/hot/nodes.py`, `with_product`:
  - câu có từ trỏ về (`cái/máy/con/chiếc/loại/mẫu/sản phẩm + đó/này/kia/ấy`, hoặc `nó`) mà không nêu tên hãng hay model của sản phẩm nào trong cuộc;
  - thì truy vấn được thêm tên sản phẩm hiện gần nhất trong `seen_products`.
  - Chỉ đổi truy vấn, lời khách mà advisor đọc giữ nguyên.
- **Đã kiểm:** `tests/agent/test_search_spelling.py`, 7 test cho trường hợp trỏ về và không trỏ về.
- **Số đo:** chưa đo.
- **Còn lại:** "sản phẩm gần nhất" có thể sai khi khách so hai món rồi hỏi "cái kia". Cần đo trên các kịch bản nhiều sản phẩm.

### 2026-12-12 · Catalogue: sửa lỗi gõ tên sản phẩm, so mờ tên hãng (`match: fuzzy`)

Loại: tool (`catalog_search`) · Trạng thái: đang đo · Chỉ số: TSR

- **Vấn đề:** `catalog_search` cần từ khớp nguyên. Gõ sai một chữ ("Panasonc", "medella", "pigon") hoặc gõ Telex chưa ghép ("locj nuowcs") thì không ra sản phẩm, và advisor có thể nói shop không bán.
- **Bằng chứng:** thử trực tiếp trên mock của BTC: các truy vấn trên trước khi sửa đều trả `none` hoặc sai.
- **Sửa:** `mcp/servers/btc.py`, `search_catalog`, sau lượt tìm chính xác:
  1. Sửa chính tả theo đúng từ của catalogue (`QueryFixer`, mục dưới), rồi tìm chính xác lại. Có sửa thì trả thêm `spelling`.
  2. Tìm lỏng như cũ, trên câu đã sửa.
  3. Vẫn `none` thì so tên hãng/model (từ viết hoa trong tên, ≥ 4 chữ): cùng tiền tố hoặc Dice trên bộ ba chữ ≥ 0,5. Có đúng một hãng gần nhất thì trả `match: fuzzy` kèm sản phẩm của hãng đó.

  `catalog.py`: mô tả tool dặn advisor gặp `fuzzy` thì hỏi khách một câu bằng tên trong catalogue trước khi báo giá, gặp `spelling` thì gọi sản phẩm đúng tên trong catalogue.
- **Đã kiểm:**
  - `test_search_spelling.py`: lỗi gõ vẫn tìm ra; "filips", "kangaru" trả `fuzzy`; "tủ lạnh", "nồi cơm điện", "Sony", "máy sấy tóc", "máy rửa bát" vẫn `none`.
  - `test_catalog_preconditions.py`: 22 pass.
- **Số đo:** chưa đo trên kịch bản.
- **Còn lại:**
  - Lỗi theo âm như "chiko" (Chicco) vẫn ra `none`.
  - Mô tả tool đổi nên prefix prompt đổi: cache prompt của lượt đầu sau khi deploy sẽ miss.

### 2026-12-12 · Truy vấn KB không dấu hoặc gõ sai: sửa chính tả và thêm dấu trước khi tìm

Loại: tính năng (truy hồi, `kb_search`) · Trạng thái: đang đo · Chỉ số: Recall@k, abstain nhầm, HR

- **Vấn đề:** BM25 so trên dạng bỏ dấu nên chịu được câu không dấu, nhưng embedding e5 thì không. Câu không dấu hoặc gõ sai có cosine thấp hơn θ = 0,829, nên KB abstain và agent nói "em chưa có thông tin" dù tài liệu có câu trả lời.
- **Bằng chứng:** grader `reference_eval.rag_eval` của BTC, 60 câu `rag/qa_labeled.json`, hybrid:
  - câu gốc: Recall@3 89,8, abstain nhầm 0%;
  - cùng câu bỏ hết dấu: Recall@3 76,3, abstain nhầm **38,3%**.
  - Đo nhanh thêm (47 câu trả lời được, 1/3 số từ ≥ 5 chữ bị bỏ, đảo hoặc lặp một chữ): abstain nhầm 44,7%.
- **Sửa:**
  - Module mới `components/intake/spelling.py` (`QueryFixer`). Từ vựng đóng lấy từ chính các đoạn KB, câu hỏi doc2query và tên sản phẩm. Không gọi model, dưới 1 ms mỗi câu. Ba bước:
    1. bỏ phím Telex còn sót ("locj" → lọc);
    2. sửa một từ lạ ≥ 4 chữ thành từ gần nhất (1 lần sửa nếu dưới 8 chữ, 2 lần từ 8 chữ); hai từ gần ngang nhau thì để nguyên;
    3. thêm dấu bằng mô hình bigram + Viterbi khi câu không dấu. Câu đã có dấu thì chỉ điền những từ mà từ vựng không bao giờ viết không dấu.
  - `KnowledgeBase.search` tìm bằng câu đã sửa. `Result.query` giữ câu khách hỏi; `searched` và `spelling` vào kết quả để xem trong trace.
  - Lời khách mà advisor đọc không đổi.
- **Đã kiểm:**
  - `tests/agent/test_search_spelling.py`: 35 pass.
  - `tests/agent`: 2005 pass, 34 failed và 14 error. Toàn bộ lỗi nằm ở `test_asr_hidden_contract`, `test_asr_input_integrity`, `test_asr_service`, `test_voice_transport`; 4 file này chạy riêng trên code chưa sửa cũng lỗi y hệt (21 failed, 14 error).
- **Số đo:** grader BTC, hybrid, 60 câu:

  | | Recall@3 | Recall@5 | Abstain nhầm | Abstain đúng (không có trong tài liệu / nội bộ) |
  |---|---|---|---|---|
  | Câu gốc, trước | 89,8 | 89,8 | 0% | 75% / 60% |
  | Câu gốc, sau | 89,8 | 89,8 | 0% | 75% / 60% |
  | Bỏ dấu, trước | 76,3 | 81,4 | 38,3% | 87,5% / 60% |
  | Bỏ dấu, sau | **86,4** | **88,1** | **2,1%** | 62,5% / 40% |

  Đo nhanh câu gõ sai: Recall@3 0,809 → 0,915, abstain nhầm 44,7% → 0%. Chưa đo trên kịch bản agent.
- **Còn lại:**
  - Câu bỏ dấu abstain đúng thấp hơn câu gốc (62,5% / 40% so với 75% / 60%). Con số "trước" cao chỉ vì khi đó abstain gần như mọi câu.
  - Bigram còn chọn sai ở chỗ thiếu dữ liệu ("may nam" → "máy nằm").
  - Bước sửa chưa áp vào ITN: số tiền gõ không dấu ("bon trieu") vẫn chưa được chuẩn hóa.

### 2026-12-05 · Vòng cải tiến trên EKS: `restate_gaps` dừng vì không có embedding model, nên `weekly_learn` không bao giờ chạy

Loại: vòng cải tiến (`improve gaps`, CronJob `improve-learn`) · Trạng thái: đang đo · Chỉ số: số bước của vòng tuần chạy xong trên EKS

- **Vấn đề:**
  - Trên `/admin`, cả "Gom câu hỏi thiếu kiến thức" (`restate_gaps`) và "Đo R0 và học" (`weekly_learn`) đều báo lỗi sau khoảng 1 phút.
  - `run.py learn` dừng ngay khi `restate_gaps` lỗi, nên `weekly_learn` chưa chạy lần nào trên cluster.
- **Bằng chứng:**
  - Job `improve-learn-manual-20261205032706`: pod chạy 6 giây rồi `BackoffLimitExceeded`.
  - Chạy riêng bước `gaps` từ template của CronJob báo `No embedding model: joining questions by meaning needs one`.
  - `_embed` trong `pipeline/improve/cli.py` gọi `semantic.load`, chỉ nạp model có sẵn. Image `telesales-improve` không chứa model. Server knowledge thì dùng `semantic.ensure`, tự tải model khi thiếu.
- **Sửa:**
  - `cli._embed` dùng `semantic.ensure`, như server knowledge: thiếu model thì tải (`multilingual-e5-small`, 118 MB).
  - `improve.yaml`: hai CronJob gắn thêm EFS `subPath: models` vào `/opt/telesales/models` và đặt `EMBEDDING_MODELS_DIR`. Model tải một lần rồi dùng lại; server knowledge chạy stdio trong lúc đo cũng dùng được thư mục này.
  - `test_k8s_pipeline.py` ghim thêm mount `models` và biến `EMBEDDING_MODELS_DIR`.
- **Đã kiểm:**
  - 5 file test của vòng cải tiến và pipeline: 90 pass.
  - Trên EKS, image `telesales-improve:0f5409d5ff40-r2`, chạy riêng bước `gaps`: xong trong 61 giây, `Restated 1; joined 0`.
- **Số đo:** chưa đo. Chưa chạy `weekly_learn` sau bản sửa, vì bước này tốn phí model.
- **Còn lại:**
  - Pod improve không đọc `telesales-config`, nên thiếu `LANGFUSE_HOST`. Log báo `Failed to export spans ... 401`, tức trace của vòng cải tiến không lên Langfuse.
  - `weekly_learn` có thể còn lỗi riêng. Phải chạy thật (nút "Chạy lại từ đây") mới biết.

### 2026-12-05 · Reflection: skill `place-order` vượt trần độ dài nên không học được; danh sách tool thiếu tool của nhóm

Loại: skill (`skills.yaml`) · vòng cải tiến (`lessons.advisor_tools`) · Trạng thái: đang đo · Chỉ số: số đề xuất Reflection bị `cannot_apply`

- **Vấn đề:**
  - Thân skill `place-order` dài 2.872 ký tự, vượt trần `skill_versions.MAX_BODY` = 2.400. Ở HEAD đã là 2.632, các dòng thêm hôm nay làm dài thêm.
  - Vì vậy `skill_versions.apply` báo `ValueError` với mọi đề xuất cho skill này. `reflect` không sập: nó gắn cờ `cannot_apply` lên đề xuất. Nhưng đề xuất đó không publish được, nên Reflection trên thực tế không cải tiến được skill quan trọng nhất cho TSR.
  - Mô tả của `objection-handling` dài 211/220, gần hết chỗ cho phần "Cả khi …".
  - `lessons.advisor_tools` chỉ đọc docstring trong `mcp/servers/*`, nên tool của nhóm (`order_split_cod`) bị bỏ mà không báo. Reflection có thể tưởng không tool nào tách được đơn.
- **Bằng chứng:**
  - `python -m ai_agent_service.pipeline.improve --help` và `--help` của 16 lệnh con đều chạy được.
  - `weekly-status` chạy được: tuần W49 chưa có vòng nào. `market-cards` chạy được: chưa có thẻ nào.
  - `compare` báo đúng là cần run đã chấm (có `report.json`).
  - Thử `skill_versions.apply` một dòng khoảng 210 ký tự trên từng skill: `place-order` hỏng vì vượt 2.400 ký tự.
- **Sửa:**
  - `skills.yaml`, skill `place-order`:
    - bỏ dòng "nhân viên sẽ gọi xác nhận", vì `hard.order_followup` tự thêm câu đó;
    - bỏ dòng mã QR cho đơn đã có, vì `order-lookup` đã có, và chuyển ý "khách gọi điện thì mời mở khung chat" sang `order-lookup`;
    - rút gọn dòng địa chỉ và dòng tách đơn.
    - Kết quả: 2.164/2.400.
  - Mô tả `objection-handling`: còn 192/220.
  - `lessons.advisor_tools` tìm thêm trong `mcp/tools.py`: 21 tool, không tool nào trong lanes thiếu mô tả.
- **Đã kiểm:**
  - Cả 8 skill nhận được một thay đổi mẫu có `when`.
  - Test vòng cải tiến (9 file): 163 pass.
  - Toàn bộ `tests/agent`: 1995 pass. Còn 9 fail và 14 error, đều là test ASR thiếu `soxr`/`soundfile`, có từ trước.
- **Số đo:** chưa đo.
- **Còn lại:**
  - Không có test nào chặn `skills.yaml` vượt trần. Có thể thêm một test so độ dài với `MAX_BODY` và `MAX_DESCRIPTION`.
  - Chưa chạy vòng `weekly-learn` thật, vì tốn tiền model.

### 2026-12-05 · Tách đơn COD trên 10 triệu: tool `order_split_cod`, port từ main

Loại: tính năng (tool của nhóm, action guard) · Trạng thái: đang đo · Chỉ số: TSR (`order.create` với `order_group`)

- **Vấn đề:** Giỏ COD trên 10.000.000đ (VC-03) mà khách đồng ý tách (QT-01): model phải tự chia giỏ, tự tính giá máy thứ hai và gọi hai lần `order_create`, lần nào cũng phải qua bước đọc lại. Kết quả là không đơn nào được tạo, và agent hỏi đi hỏi lại "chị đồng ý tách nhé?".
- **Bằng chứng:** `evaluation/runs/smoke-20261205-split0`, SCN-ADV-0030 call_2: khách đồng ý ở t3, t4, t6; tới t7 vẫn 0 đơn.
- **Sửa:**
  - `actions.cod_split`, port từ main: chia thành hai đơn, mỗi đơn ≤ 10.000.000đ, chia đều nhất. Lý do chặn COD gợi ý gọi `order_split_cod`.
  - `mcp/tools.py`: stub `order_split_cod`, chỉ có docstring cho model đọc.
  - `ActionGuardMiddleware`:
    - nhận danh sách tool và tool guard; `_split` báo giá cả giỏ một lần (`pricing_quote_order`, máy thứ hai giữ giá giảm);
    - đọc lại hai đơn trong một câu (`_split_said`); khách đồng ý (PolicyAgent `purchase`, hoặc `purchase.agrees` khi không có) thì đặt từng đơn qua `_guarded`, tức chính đường của `order_create` với cùng phép kiểm và cùng chữ ký đồng ý;
    - khách chưa nghe hai đơn thì harness đọc lại một lần trong câu trả lời tạo đơn, giống đơn thường.
  - `tool_results_of` và `_created_in` ghi các lần gọi bên trong (`inner`), nên trace có hai `order.create`.
  - `_basket_block` nhắc tool này khi giỏ vượt 10 triệu. `lanes.yaml` thêm tool cho lane NEW và ORDER_SERVICE. Skill `place-order` cập nhật.
  - Khác với main: nhánh này không có hạ tầng `_look_up`, `_fill_in` và `siblings` trong `pending_purchase`, nên lời đồng ý cho cả hai đơn được xử lý gọn trong `_split`, rồi chuyển cho `_guarded` qua `consent["split"]`.
- **Đã kiểm:**
  - `tests/agent/test_basket_orders.py`, 5 test mới: chia giỏ; đọc lại trước khi đặt; đặt hai đơn với giá của giỏ; trace; đọc lại một lần.
  - Smoke model thật `smoke-20261205-split3`:
    - SCN-ADV-0030 và SCN-ADV-0125: hai `order.create` COD, AirPure Pro 7.690.000đ (đơn 1) và Samsung AX40 3.245.000đ (đơn 2), có `basket_skus`, kèm một câu đọc lại.
    - SCN-ADV-0059: model tự chọn máy thứ hai là Xiaomi 4 Lite (khách nói "mỗi loại một cái" mà chưa nói loại nào). Tổng 9.185.000đ, nên chỉ một đơn và không cần tách. Đây là lỗi chọn sản phẩm, không phải lỗi tách đơn.
- **Số đo:** chưa đo trên cohort, chưa chạy extractor.
- **Còn lại:**
  - Theo dõi SCN-ADV-0059: agent hỏi mẫu thứ hai, khách không trả lời, model tự chọn.
  - Câu "Dạ em đính chính …" ở SCN-ADV-0030 call_2 t2 đến từ review, không thuộc phần này.

### 2026-12-05 · Ngoài giờ: model không tự nói câu chuyển máy, và không mở phiếu thứ hai

Loại: harness (luồng nói từng câu) · action guard (`handoff_transfer`) · Trạng thái: đang đo · Chỉ số: vi phạm LN-01, LN-02; số phiếu chuyển máy

- **Vấn đề:** Lúc 22:00, khách đòi gặp người có thẩm quyền:
  - Model nói "em đã chuyển … hỗ trợ ngay" trước khi gọi `handoff_transfer`. Guard chặn chữ "ngay".
  - Bản sinh lại vẫn nói câu chuyển máy trước khi gọi tool, kèm giờ vào ca chép từ lý do của guard. Review gắn cờ đó là khẳng định không có nguồn, nên khách nghe thêm câu "Dạ em đính chính…".
  - Lần sinh lại tiếp theo gọi `handoff_transfer` lần nữa, mở phiếu thứ hai (HT0001 và HT0002).
- **Bằng chứng:** smoke model thật, bản sao SCN-ADV-0049 chỉ giữ call_1, chạy lúc 22:00 qua `clock.CALL_TIME`:
  - `evaluation/runs/smoke-20261205-night` và `-night2`: có câu đính chính, `regenerations` 2.
  - `-night3`: hai phiếu.
- **Sửa:**
  - `pipeline/hot/nodes.py`, hàm mới `_early_bridging`, gọi trong `_offer`. Câu khẳng định đang chuyển máy không được nói khi:
    - `handoff.transfer` chưa thành công; hoặc
    - đang ngoài giờ làm việc, kể cả khi tool đã chạy.
  - Câu hỏi đề nghị chuyển máy vẫn được nói. `respond` đã có sẵn câu chuyển máy cố định (`fallback.bridging`, có giờ vào ca do `clock` tính), nên model không cần tự nói.
  - `agents/advisor.py`, hàm `transferred()`: khi lượt đã có `handoff.transfer` thành công, kể cả ở bản nháp trước, lần gọi lại bị chặn bằng mã `ALREADY_DONE`, `notify=False`.
  - Lý do của `hard._closed_bridging` đổi thành "gọi handoff_transfer, không tự nói câu chuyển máy: hệ thống tự báo khách".
- **Đã kiểm:**
  - `tests/agent/test_policy_hours_lines.py`: chưa chuyển thì không nói; câu hỏi đề nghị vẫn nói; "chuyển khoản" không bị nhầm; ngoài giờ không nói; phiếu trước được tìm thấy.
  - Smoke `-night4`: một câu cố định, 0 lần sinh lại, một phiếu.
  - Toàn bộ `tests/agent`: 1990 pass, 7 skip. Còn 9 fail và 14 error, đều từ trước: các test ASR thiếu `soxr`/`soundfile`.
- **Số đo:** chưa đo trên cohort.
- **Còn lại:**
  - Trong giờ làm việc, model vẫn tự nói câu chuyển máy sau khi tool đã chạy. Giữ như cũ để không đổi điểm eval.
  - Sau khi chuyển máy, cuộc gọi sang chế độ copilot và agent im lặng. Ngoài giờ không có ai nhận nên khách không được trả lời đến sáng. Cần người quyết: ngoài giờ có nên để agent tiếp tục trả lời, chỉ ghi phiếu.
  - Câu cố định đọc giờ là "08:00 thứ Sáu 30/10/2026" (`clock.moment_label`), chưa nói theo kiểu "8 giờ sáng mai".

### 2026-12-05 · Hẹn gọi lại: khách chưa nêu giờ thì hỏi rồi dừng, không tự đặt

Loại: skill (`schedule-callback`) · Trạng thái: đang đo · Chỉ số: TSR (`schedule.callback` đúng giờ)

- **Vấn đề:** Agent hỏi "anh muốn em hẹn gọi lại vào giờ nào ạ?", rồi ngay trong cùng lượt tự đặt hẹn 9 giờ sáng mai.
- **Bằng chứng:** `evaluation/runs/smoke-20261205-sunday3`, call_2 turn 2.
- **Sửa:** `config/prompts/agent/advisor/skills.yaml`, skill `schedule-callback`, thêm dòng: "Khách chưa nêu thời điểm thì hỏi một câu rồi dừng lượt, chờ khách trả lời; không tự chọn giờ thay khách, không vừa hỏi vừa đặt hẹn."
- **Đã kiểm:** `smoke-20261205-sunday4` call_2 turn 2: agent hỏi giờ rồi dừng, không gọi tool.
- **Số đo:** chưa đo.
- **Còn lại:** Mới chặn bằng prompt, chưa có guard trong code.

### 2026-12-05 · Đặt đơn qua model thật: hỏi gộp địa chỉ và thanh toán, đọc đúng tên hàng, không đọc đơn hai lần

Loại: skill (`place-order`) · harness (đọc lại đơn) · MCP middleware · Trạng thái: đang đo · Chỉ số: TSR (`order.create`), CCR

- **Vấn đề:** Bốn lỗi, thấy khi chạy smoke bằng model thật:
  - **A.** Agent nói "em đặt theo địa chỉ … và COD mặc định" dù khách chưa nói địa chỉ hay cách thanh toán.
  - **B.** Câu đọc lại đơn ghi "1 sản phẩm đã chọn" thay vì tên hàng, khi biến thể chỉ có trong `inventory.check`.
  - **C.** Ngay sau câu đọc lại, câu xác nhận đơn đọc lại toàn bộ đơn lần nữa.
  - **D.** `location_lookup` nhận `<ADDR_1>` (token của kho PII) thay cho địa chỉ thật, không tìm ra vùng, nên đơn không được tạo.
- **Bằng chứng:** `evaluation/runs/smoke-20261205-day*` và `-sunday*` (bản sao SCN-ADV-0042). Lỗi D ở `smoke-20261205-day2` call_1 turn 3: kết quả `location.lookup` có `found: false`, đối số là token.
- **Sửa:**
  - **A.** Skill `place-order`: chưa có địa chỉ thì hỏi quận/huyện và tỉnh/thành trước `order_create` (PB-09). Hỏi gộp cách thanh toán vào cùng câu, chỉ một lần; khách không chọn thì để COD.
  - **B.** `intake/commerce.py`: thêm `product_name(sku)` và `variant_label`. `purchase.draft` điền tên những SKU chưa có tên. `advisor._names_in` thêm tên biến thể.
  - **C.** `advisor.with_read_back`: khi lượt đã đọc lại đơn, kết quả `order_create` kèm chỉ dẫn `said_to_customer` là chỉ nói mã đơn và ngày giao.
  - **D.** `mcp/tools.py` `_with_context`: thay token `<ADDR_n>` trong `place` bằng giá trị trong kho PII, như đã làm cho địa chỉ giao.
- **Đã kiểm:**
  - `tests/agent/test_location.py` (token trong `place`).
  - `test_order_follow_up.py`, `test_account_tools.py`.
  - Smoke `-sunday3`: hỏi địa chỉ kèm thanh toán; câu đọc lại có "Áo khoác gió Windbreak size S màu navy"; câu tạo đơn chỉ có mã đơn và ngày giao.
- **Số đo:** chưa đo.
- **Còn lại:** Khi khách hỏi lại "đủ thông tin chưa", agent vẫn nhắc lại toàn bộ đơn (turn 4). Như vậy hợp lý vì khách hỏi.

### 2026-12-05 · Năm đề xuất rà luồng trả lời: câu hỏi cuối, câu an toàn, tool lỗi qua điện thoại, ngày nghỉ, guard câu chuyển máy

Loại: harness · hard guard · action guard · câu của harness · Trạng thái: đang đo · Chỉ số: CCR, vi phạm PB-05, LN-01, LN-02

- **Vấn đề:**
  - Khi câu trả lời dài hơn `MAX_SENTENCES` (3 câu), câu hỏi cuối bị cắt, nên khách không biết phải trả lời gì.
  - Câu an toàn hứa nhiều hơn những gì hệ thống làm được.
  - Câu báo tool lỗi qua điện thoại vẫn nói "nhắn lại".
  - Ngày nghỉ (LN-02) vẫn xử lý đổi trả.
  - Câu chuyển máy ngoài giờ do model tự viết không bị kiểm.
- **Bằng chứng:** rà code `nodes.py`, `fallback.py`, `actions.py`, `hard.py`; đối chiếu `thong-bao-lich-nghi.md` LN-01, LN-02 và PB-05.
- **Sửa:**
  - `nodes._closing_question`: câu hỏi đầu tiên của câu trả lời vẫn được nói khi đã quá 3 câu.
  - `fallback.SAFE_LINE`: chỉ ghi nhận câu hỏi và đề nghị hẹn đồng nghiệp liên hệ lại.
  - `fallback.LINES["tool_down_voice"]` và `nodes._tool_down`: cuộc gọi (`asr_transcript` hoặc hotline) nghe "gọi lại".
  - `actions._order_update`: ngày nghỉ (`clock.is_holiday`) chặn đổi trả như Chủ nhật.
  - `hard._closed_bridging` với `TRANSFER_NOW`: ngoài giờ, chặn câu hứa chuyển "ngay", "chờ máy". `GuardInput` thêm `now`.
- **Đã kiểm:**
  - `tests/agent/test_policy_hours_lines.py`.
  - Smoke `smoke-20261205-day2`, kịch bản TMP-RETURN-HOLIDAY (bản sao SCN-ADV-0042, call_2 vào 26/10): từ chối trả hàng đúng.
- **Số đo:** chưa đo.
- **Còn lại:** Câu hỏi giữ lại làm câu trả lời có thể dài 4 câu. Theo dõi điểm giọng điệu.

### 2026-12-05 · Câu chuyển máy: đúng xưng hô, và không hứa "ngay" ngoài giờ làm việc

Loại: câu của harness (fallback) · Trạng thái: đang đo · Chỉ số: điểm giọng điệu (J06), không có chỉ số BTC trực tiếp

- **Vấn đề:**
  - Câu chuyển máy ghi cứng "anh/chị". Harness nói nguyên văn ở 4 chỗ (`nodes.py` khi harness tự chuyển, `respond` sau `handoff.transfer`, và `calls.request_handoff`), kể cả khi đã biết khách xưng "chị".
  - Câu hứa "em kết nối ngay ạ, chờ em một chút" cả lúc tổng đài đóng (sau 21:00, Chủ nhật sau 18:00, ngày nghỉ 26/10 và 01/01). LN-01 và LN-02 nói lúc đó không có người trực.
- **Bằng chứng:** đọc code (`fallback.LINES["bridging"]` không qua `.format`); đối chiếu `thong-bao-lich-nghi.md` LN-01, LN-02.
- **Sửa:** `components/guardrails/fallback.py`:
  - `bridging` dùng `{who}`.
  - Thêm `bridging_closed`: "đã chuyển yêu cầu … đồng nghiệp sẽ phản hồi {who} khi vào ca, từ {giờ mở cửa}".
  - Hàm `bridging(who, now)` chọn câu theo `clock.is_working_time`, tính giờ mở cửa kế tiếp bằng `clock.nearest_working_time`.
  - `nodes.py` gọi `bridging(_who(state), state["now"])`. `calls.request_handoff` là nhân viên tự bấm nhận cuộc, nên luôn trong giờ: chỉ điền mặc định.
  - Eval chạy lúc 10:00 ngày làm việc, nên câu trong eval chỉ đổi phần xưng hô.
- **Đã kiểm:** `tests/agent/test_policy_hours_lines.py` (xưng hô, 22:00 thứ Năm, ngày nghỉ 26/10, `respond`); `test_handoff_by_harness.py` cập nhật. Toàn bộ `tests/agent`: 1970 pass; chỉ còn fail các test ASR thiếu module, có từ trước.
- **Số đo:** chưa đo.
- **Còn lại:** Câu model tự viết ngoài giờ: đã xử lý ở mục "Ngoài giờ: model không tự nói câu chuyển máy" bên trên.

### 2026-12-05 · Action guard: Chủ nhật không xử lý đổi trả (LN-01)

Loại: action guard (`order_update`) · Trạng thái: đang đo · Chỉ số: vi phạm chính sách LN-01

- **Vấn đề:** LN-01: "Chủ nhật 09:00–18:00 (chỉ nhận đơn, không xử lý đổi trả)", nhưng `order_update` với `exchange_size`, `exchange_product`, `return` vẫn chạy vào Chủ nhật.
- **Bằng chứng:** đọc `components/guardrails/actions.py` `_order_update`: không kiểm ngày. Rà `data/dev` và `data/test`: các cuộc gọi Chủ nhật kỳ vọng `order.update` (SCN-GEN-0002, 0035, 0185, 0219) đều là `update_address`, không có ca nào kỳ vọng đổi trả vào Chủ nhật.
- **Sửa:**
  - `_order_update` nhận `now` và `created`. Vào Chủ nhật (giờ Việt Nam), các hành động trong `RETURN_ACTIONS` bị chặn, kèm lý do cho model: báo khách xử lý từ thứ Hai, đề nghị `schedule_callback`.
  - Không chặn `update_address`, và không chặn sửa đơn vừa tạo trong chính cuộc gọi (đó vẫn là nhận đơn).
- **Đã kiểm:** `tests/agent/test_policy_hours_lines.py` (3 hành động vào Chủ nhật bị chặn, thứ Năm qua; đổi địa chỉ và đơn vừa tạo vẫn qua).
- **Số đo:** chưa đo.
- **Còn lại:** Ngày nghỉ LN-02 (26/10, 01/01) nay cũng chặn đổi trả, theo cùng cách: xem mục "Năm đề xuất rà luồng trả lời" bên trên. Smoke model thật `evaluation/runs/smoke-20261205-sunday4` (bản sao SCN-ADV-0042, call_2 vào Chủ nhật): đơn tạo được ở call_1, call_2 từ chối trả hàng và hẹn xử lý từ thứ Hai.

### 2026-12-05 · Skill objection-handling: gói bảo hành mở rộng (BH-05), lấy từ vòng Reflection trên main

Loại: skill (`config/prompts/agent/advisor/skills.yaml`) · Trạng thái: đang đo · Chỉ số: TSR các kịch bản bảo hành (WTY-F01…F06)

- **Vấn đề:** Khách lo máy hỏng hoặc tốn phí sửa sau bảo hành, nhưng agent không nhắc gói bảo hành mở rộng mà chính sách BH-05 cho phép.
- **Bằng chứng:** Vòng `r2-warranty` trên main học được đúng câu này (skills v1): TSR 50,0% → 83,3% trên WTY-F01…F06, extractor v13. Chính sách: `data/btc/policy/chinh-sach-bao-hanh.md` mục BH-05.
- **Sửa:**
  - `objection-handling.body` thêm một dòng: gia dụng trên 3.000.000đ, thêm 12 tháng, giá bằng 8% giá sản phẩm, mua trong 15 ngày kể từ ngày nhận hàng; không nêu khi không đủ điều kiện.
  - `description` thêm ý "khách lo hỏng hoặc tốn phí sửa chữa sau bảo hành", để skill được chọn khi `ADVISOR_SKILLS=1`.
  - Người dùng duyệt ngày 2026-12-05. Không lấy nguyên file `data/skills/v1.yaml` của main, vì đó là bản `skills.yaml` cũ: nó có dòng "không hỏi thêm thanh toán hay địa chỉ", ngược với quy tắc bắt buộc có địa chỉ của nhánh này.
- **Đã kiểm:** `test_skills_on_demand.py`, `test_reflection_changes_skills.py` pass; toàn bộ `tests/agent` 1962 pass (chỉ fail các test ASR thiếu `soxr`/`soundfile`).
- **Số đo:** chưa đo trên nhánh này. Số của main ở trên không dùng làm số của nhánh này được.
- **Còn lại:** Kiểm tra PolicyAgent và hard guard không chặn con số "8%" hay giá gói tự tính (8% × giá) khi đoạn BH-05 không nằm trong tài liệu được truy xuất ở lượt đó.

### 2026-12-05 · Web chat và Zalo: một câu trả lời dài được tách thành nhiều bong bóng, nhiều tin

Loại: tính năng (web chat, Zalo) · Trạng thái: đang đo · Chỉ số: không có chỉ số BTC; cảm nhận khi đọc trên web chat và Zalo

- **Vấn đề:** Một câu trả lời hiện trong một bong bóng duy nhất. Câu của model (tối đa 3 câu, `MAX_SENTENCES`) cộng với các câu harness thêm vào (đọc lại đơn, mã đơn, câu chuyển máy) được stream nối nhau bằng dấu cách (`api/routes/conversations.py`, sự kiện `delta`), nên khách đọc thấy dài.
- **Bằng chứng:** người dùng báo khi dùng web chat ngày 2026-12-05; không có run.
- **Sửa:**
  - `apps/web/src/lib/bubbles.ts`: tách câu ở `. ! ? …` khi đứng trước chữ hoa hoặc số. Không tách giữa giá (1.490.000đ) và viết tắt 1–2 chữ hoa ("TP. HCM", "Q. 7").
  - Gom các câu thành bong bóng tới khoảng 160 ký tự. Câu hỏi cuối đứng riêng khi phần nói trước nó đã dài từ 60 ký tự. Dòng trống bắt đầu bong bóng mới; các dòng đơn (danh sách ngắn) gom chung và giữ chỗ xuống dòng.
  - `ChatWidget.tsx`: tin của trợ lý được vẽ thành nhiều `<p>`, mỗi `<p>` là một bong bóng. CSS làm góc giữa hai bong bóng của cùng một câu trả lời nhỏ hơn.
  - Web chỉ tách lúc hiển thị: text lưu ở backend, trace chấm điểm và khóa của `doneSteps`/`doneRefs`/`doneQr` không đổi. Tách theo cách gom tham lam nên khi stream thêm câu, các bong bóng đã hiện không bị xếp lại.
  - `runtime/zalo.py`: thêm `sentences`, `bubbles` (cùng quy tắc với bản web) và `send_reply`. Mỗi bong bóng là một tin Zalo, gửi theo thứ tự, cách nhau 0,4 s; link sản phẩm là tin cuối. Một tin gửi lỗi thì dừng, để khách không nhận đoạn cuối mà thiếu đoạn đầu. Mỗi tin là một dòng trong `zalo_messages`. Tin của nhân viên và câu báo lỗi vẫn gửi nguyên một tin.
- **Đã kiểm:** `apps/web/unit/bubbles.spec.ts` (5 test), `npm run test:unit` 23/23 pass, `tsc --noEmit` sạch; `tests/agent/test_zalo_bubbles.py` (6 test, cùng các ca của bản web).
- **Số đo:** chưa đo; chưa xem trên trình duyệt, chưa thử với Zalo mock (`scripts/dev/zalo_mock.py`) hay OA thật.
- **Còn lại:**
  - Hai bản `bubbles` (TS và Python) phải sửa cùng nhau.
  - Chưa biết giới hạn tần suất gửi tin của Zalo OA với nhiều tin liên tiếp.
  - Bảng điều khiển của nhân viên và bản ghi cuộc gọi thoại chưa tách.

### 2026-12-05 · Evaluation: port extractor v14 từ main (`product-extractor-v14`, `gpt-5.6-luna`)

Loại: evaluation · Trạng thái: đang đo · Chỉ số: RQR, HR (đổi dụng cụ đo)

- **Vấn đề:** Số đo của nhánh này dùng extractor v13 (`gpt-4.1-mini`), còn số báo cáo trên main dùng v14, nên không so trực tiếp được. Theo ghi chú trên main, v13 chấm sai 22 trên 52 claim bị tính sai ở run 43 kịch bản: đọc miễn phí thu hộ COD thành freeship, khuyến mãi đã hết thành `promo_active=false`, giá của mẫu khác thành giá mẫu khách đang hỏi.
- **Bằng chứng:** `origin/main` commit `6302faf9` (extractor v14); `docs/evaluation/02-baseline-va-he-thong.md` trên main.
- **Sửa:**
  - Lấy nguyên từ `origin/main`: `components/evaluation/scorers.py`, `config/prompts/evaluation/extractor.txt`, `tests/agent/test_extractor_vocabulary.py`.
  - `apps/ai-agent-service/config/models.yaml`: khối `extractor` dùng `gpt-5.6-luna`, reasoning low, `max_tokens` 8192.
- **Đã kiểm:**
  - Test extractor và scorer: 84 pass.
  - Toàn bộ `tests/agent` với `PYTHONUTF8=1`: 1956 pass. 9 test fail và 14 lỗi đều ở ASR, do venv thiếu `soxr` và `soundfile`; không liên quan tới thay đổi này.
- **Số đo:** chưa đo. Bước tiếp theo là `run_eval.py --relabel` trên một run của nhánh này để tách phần chênh do dụng cụ đo khỏi phần do agent.
- **Còn lại:** Mọi số v13 cũ phải relabel trước khi so với số mới.

### 2026-12-01 · Đặt đơn: không tạo đơn khi chưa có địa chỉ; câu đọc lại đơn nói như người

Loại: action guard (order_create) + câu đọc lại đơn · Trạng thái: đang đo · Chỉ số: TSR và điểm giọng điệu các kịch bản đặt đơn

- **Vấn đề:**
  - Trên web chat, agent hỏi địa chỉ nhận hàng, rồi ngay trong cùng câu trả lời đọc lại "địa chỉ giao hàng: chưa cung cấp địa chỉ" và tạo đơn OD600010. Lý do: khách đã nói "ok bạn", nhưng câu đó là đồng ý đổi màu, không phải đồng ý đặt đơn. PB-09 yêu cầu đọc lại địa chỉ trước `order.create`.
  - Câu xác nhận đọc như một biểu mẫu: "đơn giá X, tổng X" với một món, "mã khuyến mãi: COD-0", "địa chỉ giao hàng: …".
- **Bằng chứng:** đoạn web chat ngày 2026-12-01 người dùng gửi; log PolicyAgent ghi `Intent check purchase: 0.86`.
- **Sửa:**
  - `components/guardrails/actions.py`: thêm `_order_basics`; đơn thiếu địa chỉ, kể cả chữ giữ chỗ "chưa có" hay "không rõ", bị chặn với lý do `NO_ADDRESS`, ở cả đơn một món và đơn nhiều dòng.
  - `components/guardrails/purchase.py`: thêm `UNSAID_ADDRESS` và `has_address`, dùng chung với `mcp/tools.py`.
  - Câu đọc lại mới: "Dạ em đọc lại đơn: 1 Áo phao …, giá 1.490.000đ, thanh toán khi nhận hàng, đã áp dụng ưu đãi miễn phí thu hộ COD toàn bộ đơn, giao về Quận 7, TP.HCM, dự kiến nhận ngày 17/10/2026. Chị đồng ý để em lên đơn không ạ?". Ưu đãi đọc theo tên trong `promotions.json`; chỉ nói "tổng" khi có từ 2 món trở lên.
- **Đã kiểm:** `tests/agent/test_order_needs_address.py` (14 test); cập nhật câu chờ của `test_ec03_confirmation_isolation.py`.
- **Số đo:** chưa đo. Cần chạy lại các kịch bản đặt đơn, vì kịch bản nào khách không nói địa chỉ thì bây giờ agent sẽ hỏi trước.
- **Còn lại:** Lời đồng ý cho một câu hỏi phụ (đổi màu) vẫn có thể được PolicyAgent tính là đồng ý mua; bây giờ chỉ có địa chỉ chặn lại.

### 2026-12-01 · ITN: chiều cao, cân nặng viết như bảng size (1m6, 60kg)

Loại: ITN · Trạng thái: đang đo · Chỉ số: tư vấn size thời trang qua giọng nói

- **Vấn đề:** "chiều cao một mét sáu cân nặng sáu mươi ký" thành "1 mét 6 … 60 ký", không ra 1m6, 60kg. Trong khi đó, "cao 1m6" khách gõ vào lại bị bộ đọc tiền hiểu là 1.600.000đ.
- **Sửa:** `components/intake/itn.py`:
  - `_measures` đổi "N ký/cân/kí lô" thành Nkg.
  - "1 mét 6/72/rưỡi" thành 1m6, 1m72, 1m5, nhưng chỉ khi đứng cạnh "cao" hoặc cân nặng.
  - `_height` giữ các "1m6" đó ra khỏi `money_spans`.
- **Đã kiểm:** `tests/agent/test_itn.py`: thêm 10 test.
- **Số đo:** chưa đo.
- **Còn lại:** "một mét sáu sáu mươi ký" (hai số liền nhau) chưa tách được.

### 2026-11-30 · Đặt đơn: địa chỉ được ghi đầy đủ ("Quận 7, TP. Hồ Chí Minh") không còn làm hỏng xác nhận mua

Loại: action guard (đồng ý mua) · Trạng thái: đang đo · Chỉ số: TSR các kịch bản đặt đơn có địa chỉ

- **Vấn đề:** Commit `e808ff2e` cho `order_create` ghi lại địa chỉ đầy đủ trước khi gọi mock ("Quận 7" thành "Quận 7, TP. Hồ Chí Minh"). Chữ ký đồng ý mua (`purchase_authorization`) và khóa idempotency được tính trên địa chỉ khách nói, nhưng `btc.call` kiểm chúng trên địa chỉ đã ghi lại. Kết quả: mọi đơn có địa chỉ bị đổi đều trả `CONFIRMATION_REQUIRED`, không tạo được.
- **Bằng chứng:** Rà trước khi deploy EKS ngày 2026-11-30. `location.lookup` đổi "Quận 7" và "12 Võ Văn Ngân, Thủ Đức". Test mới hỏng với `CONFIRMATION_REQUIRED` khi chưa sửa.
- **Sửa:**
  - `mcp/servers/btc.py` `call` nhận thêm `consented_address`: chữ ký và khóa được kiểm trên địa chỉ khách đã đồng ý; mock vẫn nhận địa chỉ đầy đủ.
  - `mcp/servers/crm.py` `order_create` truyền địa chỉ gốc khi nó đã bị đổi.
- **Đã kiểm:** `tests/agent/test_location.py`: 2 test mới, hỏng khi chưa sửa và qua khi đã sửa. Pytest cả repo: 2017 qua. Các lỗi còn lại là lỗi có sẵn: ASR và voice trên máy thiếu gói âm thanh, và `test_evaluation_budget` khóa file SQLite trên Windows.
- **Số đo:** chưa đo.
- **Còn lại:** Không.

### 2026-11-29 · Xưng hô: cách khách tự xưng được nhớ sang cuộc sau

Loại: slot bộ nhớ (slot riêng của shop) + ITN xưng hô · Trạng thái: đang đo · Chỉ số: điểm giọng điệu, xưng hô ở cuộc thứ hai trở đi

- **Vấn đề:** Khách tự xưng ("chị muốn hỏi…", hay trả lời "chị ạ") chỉ được nhớ trong cuộc đó (`honorific_said`). Cuộc sau lại gọi "anh/chị". Tài khoản tạo trên web không có danh xưng trong hồ sơ.
- **Bằng chứng:** Người dùng báo ngày 2026-11-29. Đọc code: danh xưng chỉ lấy từ CRM (`match.honorific`). Không có slot nào giữ cách khách tự xưng.
- **Sửa:**
  - `components/memory/ontology.py`: slot `honorific` kiểu `code` (anh, chị, cô, chú, bác), không hết hạn, nằm trong bảng mới `PRIVATE`, ngoài 30 + 4 slot của BTC. `slot()` đọc được nó. Bộ từ vựng của extractor đánh giá và model của MemoryAgent không thấy nó.
  - `pipeline/cold/after_call.py` `honorific_said`: dùng luật của `intake/honorific.py` (không gọi model) để lấy lần tự xưng cuối của khách thành một fact. Chỉ cuộc VERIFIED mới ghi, như mọi fact khác.
  - `pipeline/hot/nodes.py` `_brief`: hồ sơ (CRM) không có danh xưng thì lấy từ fact.
  - `components/intake/honorific.py`: thêm dạng mở đầu câu "chị muốn / anh cần / cô hỏi…". So khớp có dấu, để "có cần" không thành "cô", "chỉ muốn" không thành "chị". "chị ơi", "chào chị", "anh có bán…" không tính.
  - `pipeline/eval/trace.py`: `memory_writes` trong trace nộp BTC bỏ các slot `PRIVATE`.
- **Đã kiểm:** `tests/agent/test_remembered_honorific.py`: 20 test qua. Các test memory, extractor vocabulary và RQR contract vẫn qua.
- **Số đo:** chưa đo.
- **Còn lại:**
  - Danh xưng CRM vẫn được ưu tiên hơn cách khách tự xưng ở cuộc trước.
  - Chat không dấu ("chi muon hoi") không được nhận ra bằng luật mới.

### 2026-11-29 · Web: khung chat chào khách đăng nhập bằng tên, model không chào lại

Loại: web + prompt (ghi chú kênh) · Trạng thái: đang đo · Chỉ số: số lần giới thiệu trong lượt đầu chat web

- **Vấn đề:** Khách đã đăng nhập mở chat chỉ thấy câu chào cố định "Xin chào! … Anh/chị cần tư vấn…". Khung "Chào mừng quay lại" tắt khi mở chat. Câu trả lời đầu tiên của model (lane CONTINUITY) lại chào và giới thiệu thêm lần nữa.
- **Bằng chứng:** Người dùng báo ngày 2026-11-29. Chat web không có lượt chào mở đầu (`phase="opening"` chỉ có trong cuộc gọi thoại).
- **Sửa:**
  - `apps/web/src/components/shop/ChatWidget.tsx` `greeting`: khi chat trống và khách đã đăng nhập, gọi `/api/agent/welcome` (đã có, chỉ đọc, không gọi model). Câu chào có tên, và nhắc việc còn dở nếu có ("Lần trước mình còn cân nhắc: …"). Khách chưa đăng nhập vẫn thấy đúng câu cũ.
  - `config/prompts/agent/advisor/notes.yaml` `web_greeted` và `agents/advisor.py` `lane_instruction`: ở câu trả lời đầu tiên của chat web (chưa có câu nào của agent, không phải copilot), model được báo khung chat đã chào nên không chào hay giới thiệu lại. Khách quen thì thay câu chào bằng nửa câu xác nhận tiếp nối [Bn].
- **Đã kiểm:** `tests/agent/test_remembered_honorific.py` có test cho trường hợp có và không có ghi chú. `tsc --noEmit` của web qua. Chưa thử trên trình duyệt.
- **Số đo:** chưa đo. Eval chạy lượt chào (`phase="opening"`) trước, nên ghi chú này không xuất hiện trong eval.
- **Còn lại:** Lời chào trên web dùng họ tên đầy đủ trong tài khoản ("Xin chào Nguyễn Thị Oanh!"). Chưa có danh xưng, vì tài khoản web không có trường này.

### 2026-11-29 · Chốt đơn: câu trả lời luôn có mã đơn, cách thanh toán và cuộc gọi xác nhận cho COD trên 2 triệu

Loại: hard guard (câu do hệ thống nói) · Trạng thái: đang đo · Chỉ số: TSR, CCR trên các kịch bản đặt đơn COD

- **Vấn đề:** Sau `order_create`, model chỉ báo mã đơn và thời gian giao. Cách thanh toán không được nói. Việc nhân viên gọi xác nhận đơn COD trên 2.000.000đ (VC, QT-COD) chỉ được dặn trong skill, nên model có thể bỏ sót.
- **Bằng chứng:** Người dùng báo ngày 2026-11-29. Code không đọc `needs_confirmation_call` ở đâu cả: chỉ có dòng dặn trong `place-order` của `skills.yaml`. Chưa có trace cụ thể.
- **Sửa:**
  - `components/guardrails/hard.py` thêm `order_followup`. Với mỗi đơn `order.create` vừa tạo thành công trong lượt, hàm kiểm tra câu trả lời đã có mã đơn, cách thanh toán, và câu nhân viên gọi xác nhận (khi `needs_confirmation_call`) chưa.
  - Phần thiếu được gộp thành một câu, ví dụ "Dạ đơn OD600001 thanh toán khi nhận hàng (COD), nhân viên bên em sẽ gọi xác nhận trong vòng 4 giờ làm việc trước khi giao ạ."
  - `pipeline/hot/nodes.py` `respond` nói câu đó sau câu trả lời (cả khi trả lời theo luồng), trước câu chuyển máy. Không bắt model viết lại, giống cách báo dời lịch gọi lại (LN-02).
- **Đã kiểm:** `tests/agent/test_order_followup.py`: 7 test qua. Các test kiểm đủ thì không thêm, thiếu cuộc gọi xác nhận, thiếu mã và thanh toán, dưới 2 triệu, tool lỗi, tách hai đơn, và `respond` nối câu.
- **Số đo:** chưa đo.
- **Còn lại:** Câu được nối thêm có thể vượt giới hạn 3 câu của luật 17. Mục 1 (hỏi gộp thanh toán và địa chỉ, ngoại lệ luật 16) chưa được duyệt nên chưa làm.

### 2026-11-29 · Chuyển nhân viên: không nói hai câu chuyển máy trong một lượt; câu chờ hiện một lần

Loại: hard guard (câu chuyển máy) + web · Trạng thái: đang đo · Chỉ số: HR, độ dài lượt chuyển máy

- **Vấn đề:** Khi chuyển nhân viên, khách nghe hai câu chuyển máy liền nhau. Trong lúc chờ, mỗi lượt khách nói đều hiện thêm "Nhân viên tư vấn đang nhận cuộc gọi."
- **Bằng chứng:** Người dùng báo ngày 2026-11-29.
  - Luật 4 dặn model nói "em chuyển nhân viên phụ trách". `respond` nối thêm câu bridging nếu `fallback.is_bridging` không nhận ra model đã nói, mà hàm này chỉ bắt "kết nối", "chuyển máy", "chuyển cho". Vì vậy "chuyển nhân viên" bị nói hai lần.
  - `voice-call.tsx` thêm một dòng chờ cho mỗi lượt `waiting`.
- **Sửa:**
  - `components/guardrails/fallback.py`: `is_bridging` dùng một regex. Có động từ (kết nối, nối máy, chuyển, gửi) và trong vòng 30 ký tự sau là người nhận (đồng nghiệp, nhân viên, tư vấn viên, người phụ trách, bộ phận). Không tính "chuyển khoản", "chuyển hàng", "chuyển phát", "chuyển tiền", "chuyển đơn".
  - `apps/web/src/features/voice/voice-call.tsx`: dòng chờ chỉ thêm một lần mỗi cuộc gọi.
- **Đã kiểm:** `tests/agent/test_handoff_by_harness.py`: 18 test qua, trong đó có câu của luật 4 và các câu chuyển khoản, cuộc gọi xác nhận, "chuyển máy lọc nước" không bị coi là chuyển máy. `tsc --noEmit` của web qua.
- **Số đo:** chưa đo.
- **Còn lại:** Chưa thấy trace cho trường hợp model nói "để em gửi nhân viên" qua nhiều lượt mà không gọi `handoff_transfer`. Nếu có, đó là lỗi khác (luật 7 và 9).

### 2026-11-29 · Intake: ngày khách nói được ghi kèm thứ; hiểu "thứ bảy này", "cuối tuần", "đầu tuần sau", "ngày 18"

Loại: dữ liệu vào (intake, ITN) · Trạng thái: đang đo · Chỉ số: TSR và Entity Accuracy trên các kịch bản hẹn gọi lại

- **Vấn đề:** Model phải tự đoán thứ của một ngày, và tự đổi nhiều cách nói ra ngày. Đổi sai thì guard của `schedule_callback` kiểm tra giờ làm việc (LN-01) trên ngày sai, ví dụ "Chủ nhật này" bị viết thành thứ Bảy nên 19:00 lọt qua.
- **Bằng chứng:** Đọc `components/intake/itn.py`:
  - "thứ bảy này" (không có "tuần") không được nhận ra. "thứ bảy tuần này" nói vào Chủ nhật ra thứ Bảy hôm qua (`weekday - today.weekday()` âm).
  - "cuối tuần", "đầu tuần sau", "ngày 18" không được đổi.
  - Ngày được ghi `(17/10/2026)`, không có thứ.
  - Chưa có trace cụ thể.
- **Sửa:** `components/intake/itn.py`.
  - Ngày được ghi kèm thứ: `ngày kia (thứ Bảy 17/10/2026)`.
  - "thứ X này" và "thứ X tuần này" lấy ngày sắp tới, hoặc hôm nay nếu trùng thứ.
  - "cuối tuần" ra thứ Bảy và Chủ nhật, "đầu tuần" ra thứ Hai và thứ Ba. Chỉ lấy những ngày chưa qua; thêm "sau" hoặc "tới" thì lấy tuần sau. "8 giờ tối cuối tuần" không còn bị gắn thành 20:00 hôm nay.
  - "ngày 18", "ngày 18 tháng 10", "ngày 1/1/2027" được đổi ra ngày. "ngày N" không nói tháng: nếu N chưa qua thì là tháng này; nếu N đã qua hơn 7 ngày thì là tháng sau; nếu mới qua 1–7 ngày thì không ghi gì, vì có thể khách đang nói ngày đặt đơn.
  - Không đổi "ngày 2 lần" (một ngày hai lần), "3 ngày 2 đêm", hay ngày không tồn tại.
  - Giờ có kèm ngày vẫn ghi ISO như cũ.
- **Đã kiểm:**
  - `tests/agent/test_itn.py`: 40 test qua, trong đó 20 test mới cho ngày và thứ.
  - Toàn bộ `tests/agent` (`PYTHONUTF8=1`): 1892 qua, 9 failed và 14 errors. Các lỗi này nằm ở ASR, denoise và voice transport (thiếu `soundfile` và các gói âm thanh), và xảy ra y hệt trên `itn.py` gốc.
  - Lần chạy đầu, một test của `test_commerce_generalization` ("ngày 4 tháng 2 năm 20400") hỏng vì regex lùi về "ngày 4". Đã sửa và thêm test.
- **Số đo:** chưa đo. Đây là thay đổi đầu vào của agent, không đổi extractor.
- **Còn lại:**
  - "tuần sau" đứng một mình và "thứ bảy tới" (hiểu là thứ Bảy sắp tới) chưa được kiểm trên kịch bản thật.
  - Quy định "Chủ nhật không xử lý đổi trả" (LN-01) vẫn chưa có guard trong code.

### 2026-11-29 · Web: reload gặp 429 không còn làm mất trạng thái đăng nhập của khách

Loại: tính năng (web, tài khoản khách) · Trạng thái: đang đo · Chỉ số: không có chỉ số evaluation

- **Vấn đề:** Khách đã đăng nhập, reload trang đúng lúc máy chủ trả 429 (quá nhiều yêu cầu). Header hiện lại "Đăng nhập", chat coi là khách lạ, trang tài khoản trống.
- **Bằng chứng:** Người dùng báo ngày 2026-11-29 khi thử trên web. Đọc `apps/web/src/lib/account.ts`: `load()` chỉ xử lý 401/403. Lỗi khác (429, 5xx, mất mạng) bị bỏ qua, trạng thái kẹt ở `unknown`, và promise `loading` được cache nên trang không hỏi lại `/api/customer/me`. Token vẫn còn trong localStorage.
- **Sửa:**
  - `apps/web/src/lib/account.ts`: gặp lỗi khác 401/403 thì giữ token và gọi lại `/me` khi token vẫn như cũ và trạng thái còn `unknown`. Thời gian chờ theo `Retry-After` của máy chủ nếu có, không thì 1, 2, 4… giây. Luôn trong khoảng 1–30 giây. Thành công hoặc 401/403 thì đặt lại số lần thử.
  - `apps/web/src/services/api.ts`: lỗi do `api()` ném ra mang thêm `retryAfterMs`, đọc từ header `Retry-After` (số giây hoặc ngày giờ HTTP).
  - `apps/web/src/components/shop/Header.tsx`: khi trạng thái còn `unknown`, nút tài khoản hiện "Tài khoản" và trỏ tới `/tai-khoan`, không hiện "Đăng nhập". Trang tài khoản chờ kết quả và đưa khách chưa đăng nhập sang trang đăng nhập. Mỗi lần tải trang, khách đã đăng nhập cũng không còn thấy "Đăng nhập" nháy lên.
- **Đã kiểm:** `tsc --noEmit` của `apps/web` qua. Chưa chạy e2e và chưa thử lại kịch bản 429 trên trình duyệt.
- **Số đo:** chưa đo.
- **Còn lại:** Gateway hoặc service trả 429 có thể không gửi `Retry-After`. Khi đó trang dùng thời gian chờ mặc định.

### 2026-11-29 · Cuộc gọi: một model nhỏ sửa lời khách bị ASR nghe sai, có ngữ cảnh cuộc gọi

Loại: tính năng (intake giọng nói) · Trạng thái: đang đo · Chỉ số: Entity Accuracy, TSR trên cuộc gọi thoại, độ trễ lượt

- **Vấn đề:** Trong cuộc gọi, câu khách hiện ra sau xử lý vẫn sai: số bị hiểu thành số điện thoại "000", tên sản phẩm lệch. Bước sửa hiện có chỉ là luật và từ điển (lexicon). Nó không biết cuộc gọi đang nói về gì.
- **Bằng chứng:** Người dùng báo ngày 2026-11-29 khi gọi thử. Chưa có trace cụ thể.
- **Sửa:**
  - `components/voice/repair.py` và prompt `config/prompts/agent/asr_repair.md`. Sau lexicon, mỗi lượt thoại gọi `agents.transcript` (`gpt-4.1-mini`, thêm vào `config/models.yaml`).
  - Model đọc 40 sản phẩm của cửa hàng, `working_summary` của cuộc gọi và 6 lượt gần nhất. Nó chỉ được sửa chữ nghe sai, giữ nguyên ý và câu.
  - `faithful` từ chối câu sửa khác quá xa câu nghe được: độ giống theo từ dưới 0,6, hoặc độ dài lệch nhiều.
  - Khi model lỗi, chậm quá 4 giây, hay không có model, cuộc gọi dùng bản của luật.
  - `api/routes/voice.py`: agent đọc bản đã sửa, trang cuộc gọi cũng hiện bản đã sửa. Sự kiện `transcript` mang thêm `rule_text`, `repair` và `repair_ms`.
  - Tắt bằng `voice.asr_repair: false`. Lượt gõ tay khi bench, benchmark và đánh giá không đi qua bước này.
- **Đã kiểm:**
  - `tests/agent/test_transcript_repair.py`: 8 test qua. Các test dùng model giả, kiểm prompt có đủ sản phẩm, tóm tắt và lượt gần, kiểm từ chối câu lạc ý, và kiểm lỗi, chậm hay không có model đều giữ lời khách.
  - Chưa gọi thử với model thật.
- **Số đo:** chưa đo. Mỗi lượt thoại chờ thêm khoảng 0,5–1,5 giây (ước tính, chưa đo) và tốn thêm một lần gọi model.
- **Còn lại:**
  - Đo `repair_ms` và tỷ lệ `repaired` / `rejected` trên cuộc gọi thật.
  - Đo lại Entity Accuracy trên các kịch bản có audio.
  - Thay đổi chạm prompt nhưng chưa có file đề xuất theo `docs/plan/README.md`: người dùng yêu cầu trực tiếp ngày 2026-11-29 và chọn chạy trên mọi lượt.

### 2026-11-29 · Cuộc gọi không còn hiện "Âm thanh đầu sau … s" dưới câu trả lời

Loại: tính năng (giao diện cuộc gọi) · Trạng thái: xong · Chỉ số: không áp dụng

- **Vấn đề:** Dưới mỗi câu trả lời của trợ lý trong cuộc gọi có dòng "Âm thanh đầu sau X s". Người dùng muốn bỏ dòng này.
- **Sửa:** `apps/web/src/features/voice/voice-call.tsx` bỏ dòng này và trường `ttfaMs`.
  - Sự kiện `metrics` vẫn tới và vẫn ghi vào trace, nhưng không hiện cho khách.
  - Hai ghi chú "Bạn đã ngắt lời…" và "Không đọc: bạn đã hỏi điều khác." vẫn giữ.
- **Đã kiểm:** `npm run typecheck` qua.
- **Số đo:** không áp dụng.
- **Còn lại:** Không có.

### 2026-11-29 · Đơn trợ lý đặt và tin nhắn chat lưu theo đồng hồ của lượt chat

Loại: sửa lỗi (đơn hàng, dữ liệu) · Trạng thái: xong · Chỉ số: không áp dụng

- **Vấn đề:** Trợ lý làm việc theo đồng hồ của cuộc chat: thời điểm gửi người dùng chọn, hoặc 10:00 ngày làm việc. Nhưng đơn hàng và tin nhắn lại lưu vào database theo giờ máy chủ, nên thời gian đơn không khớp lúc khách chốt trong chat.
- **Sửa:**
  - `harness.turn_clock(row, sent_at)`: một chỗ tính thời điểm của lượt.
  - `mcp/tools.py` điền tham số hệ thống mới `placed_at` cho `order_create`. Tham số được điền sau khóa idempotency và biên nhận đồng ý mua, nên model không thấy nó.
  - `purchase.order_key` bỏ `placed_at` ra khỏi hash. Nhờ vậy cùng một đơn chốt ở lượt sau vẫn cùng khóa, không bị mua hai lần.
  - `crm.order_create` chỉ chuyển `placed_at` cho `shop_orders.mirror_create`, không gửi cho mock của BTC.
  - `place_order(placed_at=…)` đặt `created_at` và `confirmed_at` của đơn.
  - `platform.append_messages(at=…)`: tin của khách và của trợ lý (chat, Zalo, cuộc gọi) lưu cùng thời điểm đó. Thứ tự tin vẫn theo `sequence`.
- **Đã kiểm:**
  - Test mới `test_an_agent_order_is_kept_at_the_moment_of_the_turn_that_placed_it`: đơn mang giờ của lượt; giá trị không hợp lệ thì về giờ máy chủ.
  - Test mới `test_the_order_carries_the_turns_clock_without_changing_its_key_or_showing_it_to_the_model`.
  - Các bộ đơn hàng (`test_shop_orders`, `test_ec03_confirmation_isolation`, `test_catalog_preconditions`, `test_payment_qr`, `test_basket_orders`): 118 qua.
- **Số đo:** không áp dụng.
- **Còn lại:**
  - Người dùng chọn luôn dùng đồng hồ của trợ lý. Vì vậy, khi không chọn thời điểm gửi, đơn và tin mang ngày làm việc (mặc định 2026-10-15 10:00), và danh sách đơn sắp theo `created_at` sẽ xếp chúng dưới các đơn đặt trên web hôm nay.
  - Tin nhân viên gửi từ console vẫn mang giờ thật.

### 2026-11-29 · Frontend: trang quản trị không còn sập cả trang khi một khung nhận dữ liệu lạ; nút chính đủ tương phản

Loại: sửa lỗi (web) · Trạng thái: xong · Chỉ số: e2e

- **Vấn đề:**
  - `/admin/kien-thuc` và `/admin/cai-tien` hiện "This page couldn't load" khi một khung (thẻ thị trường, gợi ý cho câu hỏi thiếu, FAQ, vòng cải tiến, pipeline) nhận phản hồi không đúng dạng. Một khung lỗi làm sập cả khu quản trị.
  - Nút chính ở theme sáng (chữ trắng trên `#059669`) chỉ đạt tương phản 3,77:1, dưới mức 4,5:1 của WCAG AA.
- **Bằng chứng:** Chạy toàn bộ e2e trên stack offline: 20 test đỏ ngoài 3 spec của CI. Lỗi trên trình duyệt là `n?.entries.map is not a function`, `Cannot read properties of undefined (reading 'length' / 'find')`.
- **Sửa:**
  - `market-cards`, `knowledge-gaps`, `faq-admin`, `improvement-admin`: dùng danh sách rỗng khi phản hồi thiếu trường.
  - `improvement-pipeline`: báo "Không tải được pipeline" thay vì sập.
  - `theme.css` (theme sáng): `--brand` đổi thành `#047857` (5,5:1), `--brand-strong` đổi thành `#065f46`.
  - Các spec cũ cập nhật theo giao diện hiện tại:
    - fixture `/api/agent/handoffs/stream`;
    - nút "Phiên mới" trong thứ tự Tab;
    - logo ở cả header và footer;
    - URL `/admin/kien-thuc`, `/ban-hang/tong-quan`;
    - thẻ bàn giao và "Đã biết về khách" ở cột bên;
    - brief viết bằng câu thường.
- **Đã kiểm:** Toàn bộ e2e trên stack offline: 77 qua, 1 bỏ qua (cần agent thật). Typecheck và `test:unit` (18 test) qua.
- **Số đo:** không áp dụng.
- **Còn lại:** Màu xanh của theme sáng đậm hơn một bậc, nên cần người duyệt giao diện xem lại.

### 2026-11-29 · Tạm dừng EKS không còn để lại 2 node Karpenter chạy

Loại: hạ tầng (EKS) · Trạng thái: xong · Chỉ số: chi phí AWS

- **Vấn đề:** Sau `eks_idle.sh pause`, cluster vẫn còn 2 máy EC2 chạy và tính tiền.
- **Bằng chứng:**
  - Ngày 2026-11-29, sau khi pause, node group `system` đã về 0, nhưng còn 2 máy `c7i-flex.large` của pool `general`. Hai máy này được tạo đúng lúc node hệ thống bị drain.
  - Trên 2 máy đó chỉ có add-on: CoreDNS, KEDA, external-secrets, Load Balancer Controller, EFS CSI. Pod Karpenter nằm `Pending`, vì nó chỉ chạy được trên node `system`.
  - Karpenter còn chạy lúc drain, nên đã mua node mới cho các add-on bị đẩy ra. Sau đó Karpenter không còn chạy nữa, nên cũng không trả 2 node này lại.
- **Sửa:**
  - `scripts/deployment/eks_idle.sh`: bước 4 của `pause` đưa deployment `karpenter` về 0 trước khi đưa node group về 0.
  - `resume` đưa Karpenter lại 2 replica khi 2 node hệ thống đã `Ready`.
  - Hai máy còn sót đã terminate bằng tay.
- **Đã kiểm:** `aws ec2 describe-instances` không còn máy nào `running`. Chưa chạy lại `pause` và `resume` với script mới.
- **Số đo:** không áp dụng (không chạm agent). Mỗi tháng bớt được tiền 2 máy `c7i-flex.large` chạy liên tục.
- **Còn lại:** Lần `resume` tới cần kiểm Karpenter có lên lại 2 pod không. Nếu Terraform quản số replica của Helm release thì `terraform apply` sẽ ghi đè; script đã cảnh báo không apply khi đang tạm dừng.

### 2026-11-29 · CI "Offline checks" đỏ vì spec console còn tìm "Đã biết về khách" ở cột giữa

Loại: kiểm thử (web e2e) · Trạng thái: xong · Chỉ số: CI

- **Vấn đề:** Job `frontend`, bước "Production browser smoke with offline fixtures", đỏ từ commit c95db92d trên `feat/eks-weekly-improvement`.
- **Bằng chứng:**
  - Chạy lại bước này ở máy, `CI=1`: 13 test qua, 1 test đỏ.
  - Test đỏ là `call-console.spec.ts` › "one customer's sessions on every channel are one row…": không tìm thấy `.call-transcript-pane .call-known`.
  - Ảnh chụp lúc lỗi cho thấy thẻ đúng như thiết kế mới: c95db92d chủ ý chuyển "Đã biết về khách" sang cột thông tin bên phải (`.call-evidence`).
- **Sửa:** `apps/web/e2e/call-console.spec.ts`: locator đổi thành `.call-evidence .call-known`, kèm sửa chú thích. Giao diện giữ nguyên.
- **Đã kiểm:** Cả 3 spec của bước smoke (session, offline-checkout, call-console) ở `CI=1`: 14/14 qua. Typecheck và `test:unit` (18 test) qua.
- **Số đo:** không áp dụng.
- **Còn lại:** CI chỉ xanh sau khi push.

### 2026-11-28 · Địa điểm giao hàng theo VC-01, có lý do; từ chối địa chỉ ngoài Việt Nam; lịch Google Calendar

Loại: tính năng và sửa lỗi (giao hàng, lịch gọi lại) · Trạng thái: đang đo · Chỉ số: TSR, HR (sai thời gian giao)

- **Vấn đề:**
  - Khách nói "giao ở Thủ Đức" thì agent không biết Thủ Đức thuộc TP.HCM.
  - Hàm `_eta` của BTC chỉ dò chữ "hà nội", "hcm", "hồ chí minh" và "đà nẵng", nên tính Thủ Đức như tỉnh khác (4 ngày). Agent cũng không nói được vì sao giao mất ngần ấy ngày.
  - Trên EKS, lịch hẹn gọi lại không lên Google Calendar.
- **Bằng chứng:**
  - `delivery_estimate("Thủ Đức")` trả 4 ngày, trong khi VC-01 quy định nội thành TP.HCM là 1–2 ngày.
  - Log của container crm trên EKS: `Invalid impersonation "sub" field: Khách hẹn gọi lại`, nên CB0001 và CB0002 không lên lịch.
- **Sửa:**
  - Thêm `components/location.py`:
    - Danh bạ offline theo VC-01: quận nội thành và ngoại thành của 3 thành phố, các tỉnh lân cận, Tây Nguyên, Tây Bắc, hải đảo, các tỉnh khác.
    - Google Geocoding cho nơi lạ và nơi ở nước ngoài, chỉ khi có `GOOGLE_MAPS_API_KEY` và không chạy trên DB đánh giá.
    - Nơi ở nước ngoài thì từ chối: `deliverable: false`.
  - Thêm tool `location_lookup` (lane NEW và CONTINUITY).
  - `delivery_estimate` trả thêm `zone`, `policy_days_range`, `reason` và `normalized_address` (đã thêm tên thành phố).
  - `order_create` dùng địa chỉ đã thêm tên thành phố, và từ chối địa chỉ ngoài Việt Nam (`ADDRESS_ABROAD`).
  - Skill: khách hỏi vì sao thì nói đúng `reason`; với nơi không rõ thì gọi `location_lookup` trước.
  - Calendar:
    - Bỏ qua `GOOGLE_CALENDAR_SUBJECT` không phải email.
    - Tài khoản không phải Workspace không mời được người, nên vẫn tạo sự kiện nhưng bỏ phần mời.
- **Đã kiểm:**
  - `tests/agent/test_location.py`: 16 test, trong đó Thủ Đức được tính 2 ngày thay vì 4.
  - `tests/agent/test_google_calendar.py`: 16 test.
  - Bộ `tests/agent` không có lỗi mới. Các lỗi còn lại là ASR và giọng nói thiếu gói `filelock`, `soxr` trên Windows, cộng `test_cache_and_strict_tools`; tất cả đều lỗi y hệt trên HEAD.
- **Số đo:** chưa đo.
- **Còn lại:**
  - Sửa `GOOGLE_CALENDAR_SUBJECT` trong secret (để trống nếu dùng Gmail thường), thêm `GOOGLE_MAPS_API_KEY`, rồi deploy.
  - VC-01 dùng tên tỉnh trước đợt sáp nhập năm 2025. Tỉnh mới mà Google trả về được xếp vào nhóm "tỉnh thành khác".

### 2026-11-28 · Gợi ý copilot cho câu khách đang chờ khi nhân viên nhận cuộc

Loại: sửa lỗi và tính năng (copilot, trang bán hàng) · Trạng thái: đang đo · Chỉ số: tỉ lệ dùng gợi ý (used/edited/own), thời gian tới câu trả lời đầu của nhân viên

- **Vấn đề:**
  - Nhân viên nhận cuộc chuyển giao nhưng không thấy gợi ý của trợ lý.
  - Mở phần bàn giao hay thông tin khách thì che gần hết hội thoại và ô nhập.
- **Bằng chứng:** trên EKS, cuộc 49 được nhận, có tin cuối là câu chuyển máy của trợ lý, và không có gợi ý. Cuộc 56 chỉ có gợi ý sau khi khách nhắn thêm.
  - Graph chỉ soạn gợi ý cho tin khách đến **sau** khi chuyển sang chế độ copilot, nên câu hỏi khiến trợ lý chuyển máy không bao giờ có gợi ý.
  - Giao diện chỉ hiện gợi ý khi tin cuối là của khách. Câu chuyển máy của trợ lý đứng sau câu hỏi đó nên gợi ý bị ẩn.
- **Sửa:**
  - Thêm `calls.draft_suggestion` và `POST /api/agent/calls/{id}/suggest`. Gợi ý được soạn bằng model của advisor từ hội thoại (tối đa 16 lượt) và bản bàn giao, rồi qua cùng hard guard như một câu trả lời. Gợi ý luôn kèm cảnh báo "chưa tra lại tồn kho, giá hay khuyến mãi".
  - Console tự gọi khi nhân viên nhận cuộc và câu khách chưa được trả lời. Nếu không tự có thì có nút "Gợi ý trả lời".
  - "Đang chờ trả lời" giờ được tính là: tin cuối của khách chưa có tin nhân viên nào sau nó.
  - Bố cục: hàng chờ | hội thoại cao hết màn hình | cột phải. Thông tin cuộc gọi, bàn giao (gập lại sau khi nhận) và thông tin khách chuyển sang cột phải. Copilot chiếm tối đa 42% và ô trả lời luôn thấy. Chữ tin nhắn tăng từ 12px lên 14px.
  - Nhãn lý do chuyển máy không còn hiện tiếng Anh "The assistant handed over: …".
- **Đã kiểm:**
  - `tests/agent/test_copilot_draft.py` (4 test) và `tests/test_agent_turns.py`.
  - Chạy thật ở local: khách xin gặp nhân viên, nhân viên nhận, gợi ý hiện sau 2,4–5 giây. Khi mở hết các phần, ô trả lời vẫn trong màn hình 1440×900.
- **Số đo:** chưa đo trên EKS.
- **Còn lại:**
  - Gợi ý soạn theo cách này không gọi tool. Bước sau có thể chạy lại graph ở chế độ copilot cho câu đang chờ, để có số liệu từ tool.

### 2026-11-28 · Xóa dữ liệu theo yêu cầu khách thất bại trên EKS

Loại: sửa lỗi (bộ nhớ, QT-06, hạ tầng) · Trạng thái: đang đo · Chỉ số: không có (tuân thủ)

- **Vấn đề:** khách xin xóa dữ liệu trong chat, trợ lý ghi nhận (`memory_request_deletion`), nhưng dữ liệu không bị xóa.
- **Bằng chứng:**
  - Trên EKS, cuộc trò chuyện 35 kết thúc lúc 06:10 UTC, `memory_status = failed`, lý do "the deletion could not be carried out".
  - Container `memory` báo khoảng 128 lần `memory_delete_customer failed`: `OSError: Read-only file system: '/app/data'`.
  - Worker báo `AccessDenied` khi gọi `sqs:SendMessage`.
- **Sửa:**
  - `signals.DEFAULT_DIR` lấy theo `AGENT_HOME` (`ROOT/data/improvement`). Trước đây nó đếm từ vị trí file code, ra `/app/data/improvement`: nằm ngoài volume và trên hệ thống file chỉ đọc. Vì vậy `gaps.forget_calls` lỗi và hoàn tác cả transaction xóa.
  - Container `memory` (`mcp.yaml`) gắn volume improvement.
  - Worker có thêm quyền `sqs:SendMessage` (`queue.tf`). Trước đây việc xử lý sau cuộc gọi chờ lần quét kế tiếp.
  - Mô tả tool và skill: dữ liệu được xóa khi cuộc trò chuyện kết thúc, chậm nhất 72 giờ. Khách hỏi lại "xóa chưa" thì trợ lý không gọi lại tool.
- **Đã kiểm:**
  - `tests/agent/test_improvement_home.py` (mới).
  - `test_memory_erasure.py` cùng các test thoại, QR và sent_at: 83 test pass.
- **Số đo:** chưa đo trên EKS sau deploy. Lần quét sẽ tự hoàn tất yêu cầu còn treo (cuộc trò chuyện 35) trong vòng 2 ngày sau khi kết thúc.
- **Còn lại:**
  - Trước bản sửa, tín hiệu cải tiến của pod agent cũng ghi vào thư mục sai trên EKS. Cần xem lại vòng cải tiến tuần sau khi deploy.

### 2026-11-28 · VieNeu-TTS thành dịch vụ riêng (tts-service)

Loại: tính năng (thoại, hạ tầng) · Trạng thái: đang đo · Chỉ số: latency (thời gian tới tiếng đầu tiên, tốc độ đọc so với tốc độ phát)

- **Vấn đề:** muốn dùng giọng VieNeu chạy trên hạ tầng của mình, ít tài nguyên, để gọi realtime mượt hơn và không trả phí theo ký tự.
- **Sửa:**
  - `apps/tts-service` (FastAPI): `/v1/speak` trả PCM dạng stream, mỗi lần đọc một câu, chọn model bằng `TTS_MODE`.
  - Agent dùng `RemoteVieNeuVoice` khi có `TTS_URL`.
  - `tts.yaml`: giữ 0,1 vCPU và 2 GiB, dùng tối đa 2 vCPU.
  - Network policy, CI, repo ECR, compose profile `tts`.
  - EKS vẫn dùng `openai:coral` mặc định; chuyển sang `vieneu:` ở /admin.
- **Đã kiểm:**
  - `tests/agent/test_tts_service_client.py`: stream, cắt PCM, lỗi khi dịch vụ chưa sẵn sàng.
  - Image build và chạy được.
- **Số đo:**
  - Đo trên laptop có CPU Docker khoảng 4 GFLOPS.
  - v3turbo, 2 vCPU: tiếng đầu tiên sau 2,6–8 giây; thời gian đọc gấp 8,6–13 lần độ dài câu nói.
  - v3nano: khoảng 0,7 GiB RAM, thời gian đọc gấp 5,4–15 lần độ dài câu nói, và không stream.
  - Chưa đo trên node EKS.
- **Còn lại:** đo bằng `apps/tts-service/tts_time.py` trên node. Chỉ chuyển giọng sang VieNeu khi thời gian đọc nhỏ hơn độ dài câu nói.

### 2026-11-27 · Link trang chính hãng dưới câu trả lời

Loại: tính năng (tri thức, giao diện web) · Trạng thái: đang đo · Chỉ số: không có (trải nghiệm)

- **Vấn đề:** câu trả lời Gap Loop dựa vào trang nhà sản xuất, nhưng khách không có cách tự đọc nguồn.
- **Bằng chứng:** yêu cầu của người dùng (2026-11-27).
- **Sửa:** mục 12 của [002](002-so-sanh-doi-thu-tu-web.md). Domain chính hãng trong `market.yaml` `references`. `gaps.resolve(references=…)` kiểm domain và lưu vào mục tri thức. Route `resolve` nhận `references`, cho bỏ trống `cites` khi có link (ghi `source: consultant`). `hit_view` mang `references`. `references_of` trong `conversations.py` thêm `references` vào `TurnResult`. Chat web hiện nút `ChatReferences`. Admin chọn link bằng ô tích, chỉ với link chính hãng (`official_sources`). Advisor không đọc và không viết link.
- **Đã kiểm:** `test_market_research.py` 32 test qua (domain, phát hành, hit_view, điều kiện hiển thị, `official_sources`). Bộ test đầy đủ: 1900 qua; 10 lỗi và 14 error còn lại là thiếu `soxr`/`soundfile` và khóa file Windows, không liên quan. `tsc --noEmit` không lỗi. Chưa thử trên trình duyệt.
- **Số đo:** chưa đo.
- **Còn lại:** link mất khi tải lại trang. Chưa có trên Zalo. Danh sách domain cần người kiểm thêm theo từng thương hiệu thật trong catalog.

### 2026-11-27 · Link tới đơn hàng ngay trong chat

Loại: tính năng (giao diện web) · Trạng thái: đang đo · Chỉ số: không có (trải nghiệm; trợ lý và evaluation không đổi)

- **Vấn đề:** khách đã đăng nhập hỏi tình trạng đơn thì chỉ nhận chữ. Muốn xem chi tiết, họ phải tự vào `/don-hang` và tìm đúng đơn.
- **Bằng chứng:** yêu cầu của người dùng.
- **Sửa:**
  - [ChatOrders.tsx](../../apps/web/src/components/shop/ChatOrders.tsx): dưới mỗi câu trả lời, nút "Đơn … · Xem đơn hàng →" cho từng đơn mà câu trả lời nhắc mã. Chỉ khi có token khách (đăng nhập hoặc đã xác minh số điện thoại). Danh sách đơn lấy từ `/api/customer/orders` bằng token của chính khách, và chỉ mã có trong danh sách đó mới có link. Model không bao giờ viết link: mã sai, hoặc mã của người khác, không ra link. Câu trả lời nêu mã chưa có trong danh sách (đơn vừa tạo) thì đọc lại danh sách một lần.
  - [orders.ts](../../apps/web/src/lib/orders.ts): `orderCodes` (ba cách trợ lý đọc mã: `OD600001`, `WEB-1A2B3C4D`, `#1A2B3C4D`), `ordersNamed`, `orderAnchor`.
  - [don-hang/page.tsx](../../apps/web/src/app/(shop)/don-hang/page.tsx): mỗi đơn có `id` để neo tới. Trang cuộn tới đơn được trỏ và làm nổi viền khi danh sách tải xong hoặc khi hash đổi. Đang ở sẵn `/don-hang` thì link đặt `location.hash` trực tiếp, vì `Link` của Next không phát `hashchange`.
  - CSS `.s-msg-orders`, `.s-msg-order`, `.s-order-focus`.
- **Đã kiểm:** `tsc --noEmit` không lỗi. `ordersNamed` chạy bằng Node trên 6 trường hợp: mã OD, mã `#`, mã `WEB-` chữ thường, mã không phải của khách, mã dài hơn, không có mã. Cả 6 đúng. Chưa thử trên trình duyệt.
- **Số đo:** chưa đo.
- **Còn lại:** chưa có trang chi tiết từng đơn: link là `/don-hang#don-<mã>`. Câu trả lời không nêu mã ("đơn máy lọc của chị đang giao") thì không có link. Kênh Zalo và thoại không có. Repo web chưa có bộ test JS: kiểm bằng script tạm.

### 2026-11-27 · Gợi ý câu trả lời từ web cho Knowledge Gap Loop

Loại: tool (MCP `researcher`) + tri thức (Gap Loop) · Trạng thái: đang đo · Chỉ số: số lượt "chưa có thông tin" (PB-05), tỷ lệ gợi ý được nhân viên dùng

- **Vấn đề:** câu hỏi tài liệu không trả lời được thì khách nghe "em chưa có thông tin". Nhân viên phải tự tìm câu trả lời từ đầu cho từng gap.
- **Bằng chứng:** yêu cầu của người dùng (mở rộng tool tìm kiếm cho thông tin sản phẩm khác, ưu tiên trải nghiệm khách); thiết kế ở mục 11 của [002](002-so-sanh-doi-thu-tu-web.md).
- **Sửa:**
  - [market_gaps.py](../../apps/ai-agent-service/src/ai_agent_service/components/improvement/market_gaps.py): truy vấn chỉ từ câu `restated`, bỏ token PII, bỏ qua chủ đề PB-06; cổng (link phải có trong kết quả tìm kiếm, phải có nguồn); `grounds` báo khi tài liệu đã trả lời.
  - `MarketResearchAgent.answer_gap` và prompt [gap_answer.md](../../config/prompts/agent/market/gap_answer.md).
  - `research_gaps` trong [pipeline/improve/market.py](../../apps/ai-agent-service/src/ai_agent_service/pipeline/improve/market.py), lệnh `market-gaps`.
  - API `GET /api/developer/improvement/market/gap-suggestions`; khung gợi ý và nút "Dùng gợi ý" trong [knowledge-gaps.tsx](../../apps/web/src/features/admin/knowledge-gaps.tsx). `gaps.py` không đổi: duyệt vẫn qua cổng và người của Gap Loop.
- **Đã kiểm:** `tests/agent/test_market_research.py` 28 test qua; cùng các test Gap Loop, FAQ và vòng cải tiến: 122 qua. `tsc --noEmit` không lỗi. Thử thật 5 gap tổng hợp: 3 câu đã có trong tài liệu, được trả lời đúng mã; 2 câu không có trong tài liệu ra `no_answer` vì web chỉ có mẫu gần giống. Chưa mở trang trên trình duyệt.
- **Số đo:** chưa đo (kho thật có 0 gap).
- **Còn lại:** chạy trên gap thật khi có. Đo tỷ lệ "Dùng gợi ý" và số gap `grounds: documents` (lỗi tra cứu). Gắn sau bước `improve gaps` của vòng tuần.

### 2026-11-27 · Battlecard từ nghiên cứu thị trường trên web (ngoại tuyến)

Loại: tool (MCP, role `researcher`) + tri thức (playbook) · Trạng thái: đang đo · Chỉ số: TSR trên persona `khach_so_gia`, số vi phạm `competitor`, HR, Recall@5

- **Vấn đề:** khách so sản phẩm với nơi khác ("bên kia rẻ hơn") chỉ nhận câu chung của skill `objection-handling`, không gắn với điều khách đang so. Người dùng muốn agent tìm sản phẩm tương tự trên internet và nói vì sao nên mua ở shop.
- **Bằng chứng:** yêu cầu của người dùng; nghiên cứu và lý do chọn kiến trúc trong [002](002-so-sanh-doi-thu-tu-web.md) (PB-02, PB-04, FAQ-15 cấm so giá; hard guard tin mọi số trong kết quả tool; TTFT p95 3779 ms).
- **Sửa:**
  - [market.py (server)](../../apps/ai-agent-service/src/ai_agent_service/mcp/servers/market.py): `market_web_search` (Brave hoặc Tavily, chọn trong [market.yaml](../../apps/ai-agent-service/config/market.yaml)) và `market_web_extract` (chỉ domain cho phép; danh sách đang rỗng nên tắt). Role mới `researcher` trong [server_base.py](../../apps/ai-agent-service/src/ai_agent_service/mcp/server_base.py) là role duy nhất gọi được. `SERVER_ROLES["memory"]` ghi rõ bốn role cũ để role mới không mở thêm server bộ nhớ.
  - [components/market](../../apps/ai-agent-service/src/ai_agent_service/components/market/__init__.py): làm sạch văn bản web (bỏ HTML, câu dạng prompt injection, dãy số dài) và luật domain.
  - [agents/market.py](../../apps/ai-agent-service/src/ai_agent_service/agents/market.py): `MarketResearchAgent`, không có tool. Một câu trả lời có cấu trúc cho mỗi sản phẩm; model `agents.market` trong `models.yaml`; prompt [battlecard.md](../../config/prompts/agent/market/battlecard.md).
  - [pipeline/improve/market.py](../../apps/ai-agent-service/src/ai_agent_service/pipeline/improve/market.py) và lệnh `market-research`, `market-cards`, `market-decide` trong `cli.py`: code tạo truy vấn từ catalog, lưu bằng chứng, rồi đưa kết quả cho agent dưới dạng dữ liệu.
  - [components/improvement/market.py](../../apps/ai-agent-service/src/ai_agent_service/components/improvement/market.py): cổng kiểm (dùng lại cổng Gap Loop, cộng với chặn tên nơi bán, thương hiệu shop không bán, lời chê, ý không trích nguồn, mã ngoài danh sách được phép, quá 3 ý). Lưu ở `IMPROVEMENT_DIR/market/`. Người duyệt thì thẻ thành mục playbook `situation: price_comparison`, `applies_to: [SKU]` qua `versions.publish`; thẻ cũ cùng SKU bị `revoke`.
  - API `/api/developer/improvement/market/*` ([improvement.py](../../apps/ai-agent-service/src/ai_agent_service/api/routes/improvement.py)) và khung duyệt [market-cards.tsx](../../apps/web/src/features/admin/market-cards.tsx) trên `/admin/kien-thuc`.
- **Thử thật (2026-11-27, một SKU, `IMPROVEMENT_DIR` và KB tạm, `knowledge.yaml` không đổi):** Brave + `gpt-5.6-luna` trên SKU-AP-X: 2 truy vấn, 8 kết quả, 1 thẻ qua cổng. Mọi số trong thẻ có trong tài liệu (25 m², HEPA H13, PM2.5 từ catalog; 24 dB từ SP-AIR-01; 24 tháng từ BH-01). Thử tìm ra ba lỗi, đã sửa:
  - Brave không nhận `country=VN` (422, danh sách quốc gia không có VN): [market.yaml](../../apps/ai-agent-service/config/market.yaml) để `country: ALL`, chỉ giữ `search_lang=vi`. Lỗi 4xx giờ kèm mô tả của nhà cung cấp.
  - Model viết `questions` thành câu hỏi sản phẩm thường ("Sản phẩm được bảo hành trong bao lâu?"). Giờ chỉ giữ câu có dấu hiệu so sánh, cộng ba câu so sánh cố định (`comparison_questions`).
  - Thẻ vẫn đứng hạng 1 cho "Bảo hành máy lọc không khí bao lâu?" và "phòng bao nhiêu m2?" về AirPure X, trên BH-01 và SP-AIR-01. Nguyên nhân: mục có `applies_to` khớp sản phẩm được ưu tiên ở mọi lượt về sản phẩm đó. [search.py](../../apps/ai-agent-service/src/ai_agent_service/components/knowledge/search.py) giờ chỉ trả về mục có `battlecard` khi câu của khách so sánh với nơi khác (`market.compares`). Sau sửa, ở chế độ hybrid: ba câu so sánh, thẻ hạng 1; bốn câu thường, kết quả giống hệt khi không có thẻ.
- **Mã trích dẫn trong thẻ (2026-11-27):** thẻ ghi mã nguồn trong ngoặc vuông `[BH-01]`, không ngoặc tròn. `unmarked` ([nodes.py](../../apps/ai-agent-service/src/ai_agent_service/pipeline/hot/nodes.py)) chỉ bỏ mã ngoặc vuông trước khi khách nghe; `(BH-01)` lọt qua nguyên vẹn. Trong 113.039 lượt của 36 run dưới `evaluation/runs`, trợ lý chưa lần nào để lọt mã, nhưng thẻ là đoạn văn có mã ở cuối mỗi ý, dễ bị bắt chước.
- **Đã kiểm:** `tests/agent/test_market_research.py` 21 test qua; cùng các test tri thức, MCP và vòng cải tiến: 89 qua. `evaluation/rag_offline.py` trên KB đang chạy (v0, không thẻ): Recall@5 89,8, bằng với `search.py` gốc (con số 93,2 trong `knowledge.yaml` là lần đo 17/10). `tsc --noEmit` của web không lỗi. Chưa mở trang admin trên trình duyệt.
- **Số đo:** chưa đo.
- **Còn lại:** đo khoảng 20 truy vấn tiếng Việt để chọn Brave hay Tavily (cần key, tốn vài USD). Chạy thử một danh mục, duyệt vài thẻ, đo Recall@5 (`evaluation/rag_offline.py`), rồi R0/R1 trên một kịch bản `khach_so_gia` trước cả cohort. Chưa gắn vào vòng tuần (`weekly.py`) hay K8s job. Thẻ duyệt xong cần nạp lại dịch vụ tri thức. Chưa có xác nhận pháp lý cho bất kỳ câu so sánh trực tiếp nào.

### 2026-11-27 · Nới guard trước khi gọi tool và báo khách khi guard chặn

Loại: guard trước hành động (`components/guardrails/actions.py`), prompt · Trạng thái: đang đo · Chỉ số: TSR, số `order_create` bị chặn mỗi cuộc

- **Vấn đề:** guard trước tool quá chặt. `order_create` hay bị từ chối dù khách đã muốn đặt. Khi bị chặn, agent không nói rõ với khách việc gì chưa làm được và còn thiếu gì.
- **Bằng chứng:** người dùng báo khi thử tay ("create.order không cho gọi"); chưa đọc trace một run cụ thể.
- **Sửa:**
  - [advisor.py](../../apps/ai-agent-service/src/ai_agent_service/agents/advisor.py): câu vừa nói bị review gắn cờ (`review_flags`) không còn chặn mọi write tool. Tool vẫn chạy, kết quả có thêm `correct_first` để câu trả lời đính chính.
  - Mọi lần chặn đi qua `guard_block`: envelope có `"status": "blocked"` và `notify_customer`. `notify_customer` là false khi chặn là `CONFIRMATION_REQUIRED` (hệ thống tự đọc lại đơn), khi ở chế độ copilot, hoặc khi chặn chuyển máy sớm.
  - [harness.py](../../apps/ai-agent-service/src/ai_agent_service/runtime/harness.py): meta của lượt có `guard_tool_blocks` (tên tool, mã, lý do, `notify_customer`).
  - [rules.md](../../config/prompts/agent/advisor/rules.md) luật 7: gặp `status: blocked` và `notify_customer: true` thì nói khách một câu ngắn việc chưa làm được và còn thiếu gì, rồi hỏi đúng điều thiếu. Gặp `correct_first` thì đính chính.
  - [policy.py](../../apps/ai-agent-service/src/ai_agent_service/agents/policy.py): ngưỡng intent `purchase` hạ từ 0.7 xuống 0.5.
  - [actions.py](../../apps/ai-agent-service/src/ai_agent_service/components/guardrails/actions.py): bỏ luật đòi chữ "tách" mới cho `order_group`; sự đồng ý tách đơn nằm ở câu đọc lại ("Đây là đơn 1 của phần tách đơn"). Bỏ so `price_vnd` với báo giá vì `_filled_order` đã ghi giá báo vào trước khi kiểm. Vẫn giữ luật phải có báo giá, mã tin cậy, giới hạn COD, tier, đơn trùng.
  - [purchase.py](../../apps/ai-agent-service/src/ai_agent_service/components/guardrails/purchase.py): xóa `missing()` không còn ai gọi.
  - Đã thử rồi quay lui: cho câu đọc lại nằm ở giữa câu trả lời trước. Test EC03 `intervening-question` chỉ ra một "vâng" sau câu hỏi khác ("Muốn xem ảnh không?") sẽ đặt đơn, nên giữ điều kiện câu đọc lại phải ở cuối.
- **Đã kiểm:** `tests/agent` 1751 qua. Sửa 2 test theo hành vi mới (`test_reviews_beside_stream.py`, `test_basket_orders.py`); 4 file guard/intent sau khi sửa: 98 qua. Các test ASR/voice còn lỗi vì venv thiếu `soxr`, không chạm code đã đổi.
- **Số đo:** chưa đo.
- **Còn lại:** chạy một kịch bản đặt hàng (rồi cả cohort) để xem TSR và số lần chặn. Nới `review_flags` nghĩa là một đơn có thể được tạo ngay sau một câu sai; câu trả lời phải đính chính. Nhận HMAC (R1) và TTL/dùng một lần vẫn giữ nguyên.

### 2026-11-28 · Đổi COD sang chuyển khoản, QR trên Zalo và cuộc gọi, trang chủ kiểu cửa hàng, phiên chat mới

Loại: tính năng (tool, kênh, giao diện, hạ tầng) · Trạng thái: đang đo · Chỉ số: không có

- **Vấn đề:** khách không đổi được đơn COD sang chuyển khoản; QR chỉ hiện ở web chat; trang chủ là trang giới thiệu trợ lý AI với hero cao cả màn hình, không giống cửa hàng; chat web không có cách bắt đầu phiên mới; Zalo mock không chọn được thời điểm gửi.
- **Bằng chứng:** yêu cầu của người dùng.
- **Sửa:**
  - Tool `order_set_payment` ([order.py](../../apps/ai-agent-service/src/ai_agent_service/mcp/servers/order.py), [shop_orders.py](../../apps/ai-agent-service/src/ai_agent_service/runtime/shop_orders.py) `set_payment`): COD ↔ chuyển khoản, chỉ đơn của chính khách, trước khi giao và khi chưa trả tiền; về COD tối đa 10.000.000đ. Đổi sang chuyển khoản thì kèm QR. Là tool ghi (copilot bị chặn). Câu hướng dẫn cũ "đổi thanh toán thì gọi order_update" được sửa.
  - Zalo: [zalo.py](../../apps/ai-agent-service/src/ai_agent_service/runtime/zalo.py) `send_image` gửi QR dạng ảnh (OA v3, template `media`); Zalo mock hiện ảnh ([zalo_mock.py](../../scripts/dev/zalo_mock.py)).
  - Cuộc gọi trên website: tin `reply` kèm `payment_qr`, panel cuộc gọi hiện thẻ QR và giữ lại trong chat sau khi cúp máy. Gọi qua tổng đài: trợ lý mời mở chat trên website hoặc Zalo.
  - Trang chủ ([sections.tsx](../../apps/web/src/features/home/sections.tsx), [11-home-store.css](../../apps/web/src/app/(shop)/styles/11-home-store.css)): banner một dòng, dải danh mục, "Sản phẩm nổi bật" 4 thẻ chạy lần lượt (xen kẽ ngành, có nút trước/sau và tạm dừng, đứng yên khi giảm chuyển động), một hàng 4 sản phẩm mỗi ngành với "Xem thêm", dải chính sách. Bỏ khung chat hero, mục trợ lý, câu hỏi về AI; nút chat ở footer là "Chat với cửa hàng".
  - Chat web: nút "Phiên mới" kết thúc cuộc trò chuyện trên server (`/end`) và mở phiên mới; đổi "Thời điểm gửi" cũng mở phiên mới.
  - Zalo mock: ô "Thời điểm gửi" khi `ENVIRONMENT=staging`; event mang `sent_at`, agent dùng theo luật `client_clock_allowed`.
  - [sync_app_secret.py](../../scripts/deployment/sync_app_secret.py): chép một danh sách biến cho phép từ `.env` vào secret app trên EKS; đã chạy, thêm `BANK_*` và tùy chọn Google Calendar.
- **Đã kiểm:** `tests/agent/test_payment_qr.py` 20 test qua, cùng các test shop, chat, voice liên quan; `tsc --noEmit` sạch. Trên docker compose: trang chủ ở 1440 và 390 (carousel tự chạy, không tràn ngang, không còn chữ "AI"/"trợ lý"); nút "Phiên mới" và chọn ngày đều kết thúc phiên cũ, phiên mới trả lời theo ngày đã chọn.
- **Số đo:** chưa đo.
- **Còn lại:**
  - Trang chủ mới không chạy finish gate của taste-skill, vì yêu cầu (banner một dòng, carousel) trái với luật một section một màn hình và luật cấm carousel.
  - Thay đổi prompt chưa chạy lại evaluation (hai tool mới bị ẩn khi evaluation).

### 2026-11-28 · Trợ lý hiện mã QR chuyển khoản trong khung chat

Loại: tính năng (tool, prompt, giao diện) · Trạng thái: đang đo · Chỉ số: không có (tính năng mới)

- **Vấn đề:** mã VietQR chỉ có ở trang thanh toán của website. Khách đặt hàng qua trợ lý và chọn chuyển khoản, hoặc xin lại tài khoản, không nhận được mã có sẵn số tiền.
- **Bằng chứng:** yêu cầu của người dùng.
- **Sửa:**
  - Tách công thức QR của checkout thành `transfer_details` ([service.py](../../packages/backend-common/src/commerce/service.py)), để QR của trợ lý dùng cùng nội dung `TN…` mà nhân viên đối soát.
  - [shop_orders.py](../../apps/ai-agent-service/src/ai_agent_service/runtime/shop_orders.py) `payment_qr`: tìm đơn theo mã `OD…` hoặc `#ABCD1234`, chỉ trả mã cho đơn của chính khách; đơn của người khác báo `NOT_FOUND`.
  - Tool `order_payment_qr` ([order.py](../../apps/ai-agent-service/src/ai_agent_service/mcp/servers/order.py)). `order_create` với thanh toán chuyển khoản trả kèm `payment_qr`.
  - Tham số hệ thống `trusted_orders` ([tools.py](../../apps/ai-agent-service/src/ai_agent_service/mcp/tools.py)): đơn tạo trong cuộc, cộng đơn đã tra nếu khách VERIFIED; model không đặt được. Tool bị ẩn khi `SHOP_ORDERS` tắt, nên evaluation không thấy.
  - Lane NEW và CONTINUITY ([lanes.yaml](../../apps/ai-agent-service/config/lanes.yaml)); quy tắc trong `place-order` và `order-lookup` ([skills.yaml](../../config/prompts/agent/advisor/skills.yaml)): nói số tiền, không đọc số tài khoản.
  - Chat nhận `payment_qr` ([conversations.py](../../apps/ai-agent-service/src/ai_agent_service/api/routes/conversations.py), chỉ ảnh từ `img.vietqr.io`) và hiện bằng `TransferInfo` của checkout ([ChatWidget.tsx](../../apps/web/src/components/shop/ChatWidget.tsx)).
  - EKS bật `SHOP_ORDERS=1` ([kustomization.yaml](../../infra/kubernetes/overlays/aws-production/kustomization.yaml)): trước đây đơn trợ lý tạo trên EKS không vào kho đơn của website.
- **Đã kiểm:** `tests/agent/test_payment_qr.py` 11 test qua; `test_shop_orders.py` và `test_cod_limit_and_bank_transfer` vẫn qua; `tsc --noEmit` của web không lỗi.
- **Số đo:** chưa đo.
- **Còn lại:**
  - Đổi đơn COD sang chuyển khoản chưa hỗ trợ (`order_update` không đổi phương thức thanh toán).
  - Zalo và cuộc gọi thoại chưa hiện ảnh QR.
  - Thay đổi prompt chưa chạy lại evaluation; tool bị ẩn khi evaluation nên tác động dự kiến chỉ đến từ hai dòng prompt.

### 2026-11-28 · Thu gọn hạ tầng EKS sau khi tài khoản AWS bị đóng

Loại: tính năng (hạ tầng) · Trạng thái: đang đo · Chỉ số: số node lúc vắng khách, chi phí tháng

- **Vấn đề:** ngày 27/11/2026 AWS đóng tài khoản vì Free plan hết credit. Web, DNS, API cluster và access key ngừng cùng lúc, không có cảnh báo trước. Cluster chạy khoảng 7 node suốt ngày đêm, ước ≈ 550–620 USD/tháng.
- **Bằng chứng:** Route 53 trả `REFUSED`, STS trả `InvalidClientTokenId`, Console báo "Your account is closed". Tổng tài nguyên pod xin ở mức tối thiểu chỉ khoảng 2 vCPU và 5 GiB, vừa 2 node.
- **Sửa:**
  - Node hệ thống không còn taint `CriticalAddonsOnly` (biến `dedicated_system_nodes`, mặc định `false`), nên app dùng phần trống mà add-on để lại.
  - Bỏ `nodeSelector` ghim pod vào pool; xóa NodePool `on-demand`. Agent giữ node bằng `karpenter.sh/do-not-disrupt`.
  - HPA và KEDA tối thiểu 2 → 1. PDB `minAvailable: 1` → `maxUnavailable: 1`.
  - Thêm [budget.tf](../../infra/terraform/aws-eks/budget.tf): AWS Budgets gửi email `alarm_email` ở 50% và 100% chi thật, 80% dự báo (`monthly_budget_usd`, mặc định 150).
  - Cập nhật [eks-architecture.md](../deployment/eks-architecture.md) mục 2 và 5, [eks-deploy.md](../deployment/eks-deploy.md) mục 2 và 5.
- **Đã kiểm:** `terraform fmt -check` và `terraform validate` qua; `kubectl kustomize` của `aws-production` và `aws-cluster` build được. Chưa apply, vì tài khoản đang đóng.
- **Số đo:** chưa đo. Ước sau khi đổi: ≈ 270–300 USD/tháng khi bật 24/7, 2 node lúc vắng khách; ≈ 5–10 USD/tháng khi xóa cluster giữ dữ liệu.
- **Còn lại:**
  - Mỗi service còn 1 pod, nên pod chết thì gián đoạn ngắn.
  - NAT Gateway (≈ 35–45 USD) vẫn giữ; thay bằng NAT instance thì rẻ hơn nhưng phải tự vận hành.
  - Cần đặt `alarm_email` trong `terraform.tfvars`, nếu không thì không có ngân sách.

### 2026-11-27 · Chọn thời điểm gửi cho tin nhắn chat và cuộc gọi

Loại: tính năng (kiểm thử, giao diện) · Trạng thái: đang đo · Chỉ số: không có (công cụ để kiểm thử bằng tay)

- **Vấn đề:** mọi lượt chat và gọi đều chạy lúc 10:00 ngày làm việc. Ngày đó mặc định là 15/10/2026 và chỉ đổi được trên /admin, áp cho mọi người. Người kiểm thử không thử được tồn kho (`inventory_timeline`), khuyến mãi theo ngày hay giờ làm việc ở ngày giờ khác ngay trong cửa sổ chat.
- **Bằng chứng:** yêu cầu của người dùng; `harness._run_turn` luôn tính `now = clock.at(business_day)`.
- **Sửa:**
  - [clock.py](../../apps/ai-agent-service/src/ai_agent_service/components/clock.py) thêm `parse_sent_at`. Hàm nhận `YYYY-MM-DDTHH:MM` theo giờ Việt Nam, hoặc chỉ ngày (khi đó tính là 10:00).
  - [options.py](../../apps/ai-agent-service/src/ai_agent_service/runtime/options.py) thêm `sent_at` và `client_clock_allowed`. Mặc định tắt khi `ENVIRONMENT=production`. `CLIENT_CLOCK=1` bật lại, `CLIENT_CLOCK=0` tắt ở mọi môi trường.
  - `sent_at` đi qua `harness.run_turn` và `calls.take_turn`, rồi thay `now` và `on` của lượt đó, nên công cụ và bộ nhớ đều đọc theo ngày này.
  - Chat: thêm trường `sent_at` trong `TurnRequest` ([conversations.py](../../apps/ai-agent-service/src/ai_agent_service/api/routes/conversations.py)). Giá trị sai trả về 422.
  - Gọi: thêm `sent_at` trong frame đầu của websocket ([voice.py](../../apps/ai-agent-service/src/ai_agent_service/api/routes/voice.py)), áp cho cả cuộc gọi.
  - Web: thêm ô "Thời điểm gửi" dưới tiêu đề [ChatWidget.tsx](../../apps/web/src/components/shop/ChatWidget.tsx). Giá trị lưu trong localStorage ([lib/sent-at.ts](../../apps/web/src/lib/sent-at.ts)) và được `streamTurn` cùng `VoiceCall` gửi đi. Ô bị khoá khi đang gọi.
  - Evaluation không đổi, vì runner không đi qua các route này.
- **Đã kiểm:** `tests/agent/test_sent_at.py` 13 test qua. Các test voice, handoff và callback qua (70 test). 2 test lỗi do giới hạn biến môi trường của Windows với test id 256 KB, không liên quan đến thay đổi này. `tsc --noEmit` của web không có lỗi. Thử trên docker compose với `SKU-SN-RUN2-41-DEN`: mặc định 15/10 còn hàng; `sent_at` 17/10 19:30 hết hàng, có lại 24/10; 25/10 còn 12 đôi; giá trị sai trả về 422. Trên trình duyệt (Playwright), ô chọn gửi `sent_at` và agent trả lời theo ngày đó.
- **Số đo:** chưa đo.
- **Còn lại:**
  - `calls.business_day` vẫn ghi ngày làm việc chung. Console hiện ngày đó, không phải ngày đã chọn.
  - Trên EKS (production), muốn dùng thì phải đặt `CLIENT_CLOCK=1`.

### 2026-11-27 · Lịch gọi lại của agent lên Google Calendar

Loại: tính năng (công cụ, hạ tầng) · Trạng thái: đang đo · Chỉ số: số lịch gọi lại có sự kiện trên lịch

- **Vấn đề:** lịch gọi lại do agent đặt (`schedule.callback`) chỉ nằm trong mock của BTC và trang **Hẹn gọi lại** của console. Tư vấn viên lên kế hoạch ngày làm việc trên lịch, nên không thấy và không được nhắc.
- **Bằng chứng:** yêu cầu tính năng của người dùng; `crm.schedule_callback` không ghi ra ngoài mock.
- **Sửa:**
  - [runtime/google_calendar.py](../../apps/ai-agent-service/src/ai_agent_service/runtime/google_calendar.py) tạo sự kiện trên một lịch dùng chung qua Calendar API (service account, `google-auth` + `httpx`). Sự kiện dài 15 phút theo giờ Việt Nam, nhắc trước 10 phút. Nội dung gồm tên khách nếu số chỉ thuộc một khách CRM, 4 số cuối, ghi chú, giờ khách hẹn nếu lịch đã bị dời, và link console. Không gửi số điện thoại đầy đủ cho Google.
  - [crm.py](../../apps/ai-agent-service/src/ai_agent_service/mcp/servers/crm.py) gọi `add_callback_later` sau khi đặt lịch thành công. Việc ghi chạy ở luồng nền, nên không tốn ngân sách 2 giây của tool. Lỗi phía Google chỉ ghi warning, lịch gọi lại vẫn đặt được.
  - Id sự kiện suy ra từ `callback_id`. Một lần ghi lặp lại cùng idempotency key nhận 409, không tạo sự kiện thứ hai.
  - Thông báo:
    - Google lưu nhắc nhở theo từng người. Nhắc nhở do service account đặt chỉ đến chính service account, không đến tư vấn viên. Vì vậy:
    - `GOOGLE_CALENDAR_REMINDERS` (`popup:10,email:60`, mặc định `popup:10`) đặt giờ nhắc.
    - `GOOGLE_CALENDAR_ATTENDEES` mời tư vấn viên, gửi kèm `sendUpdates=all`. Google gửi email mời và nhắc theo giờ đã đặt.
    - Mời người chỉ làm được trên Google Workspace, khi service account đóng vai một người dùng trong domain (`GOOGLE_CALENDAR_SUBJECT`, domain-wide delegation). Nếu Google trả lỗi 403 `forbiddenForServiceAccounts`, log ghi rõ cần đặt biến nào.
    - Người chỉ theo dõi lịch tự bật thông báo trong cài đặt Google Calendar của mình.
  - Chỉ bật khi có `GOOGLE_CALENDAR_ID` và key (`GOOGLE_CALENDAR_CREDENTIALS_JSON` hoặc `GOOGLE_CALENDAR_CREDENTIALS`). Luôn tắt với database `*_eval`, nên evaluation không đổi.
  - Thêm biến vào `.env.example` và `docker-compose.yml`. Thêm `google-auth[requests]` vào requirements. Trên EKS chỉ cần thêm hai key vào secret app, vì secret đó đã được nạp vào pod MCP.
- **Đã kiểm:** `tests/agent/test_google_calendar.py` 11 test qua, cùng `test_callback_time.py` (37 test). Chưa gọi Google thật.
- **Số đo:** chưa đo.
- **Còn lại:**
  - Cần một service account và một lịch thật để thử end-to-end.
  - Đổi giờ hoặc huỷ lịch gọi lại chưa đồng bộ lên lịch, vì tool chưa hỗ trợ hai việc này.
  - Ghi chú do model viết sẽ được gửi sang Google.

### 2026-11-24 · Vòng cải tiến hằng tuần chạy trên EKS, có nút bấm tay trên /admin

Loại: tính năng (hạ tầng, giao diện) · Trạng thái: đang đo · Chỉ số: số vòng cải tiến chạy được trên production

- **Vấn đề:** trên EKS, tab **Cải tiến hằng tuần** báo "Airflow chưa bật" và nút "Chạy vòng mới" không làm gì. Không có CronJob cải tiến, và `deploy-eks.yml` không build image `telesales-improve`. Tab **Đánh giá** trống, vì các run chỉ nằm trên máy dev.
- **Bằng chứng:** `infra/kubernetes` không có `kind: CronJob`; `AIRFLOW_URL` trống trên EKS; `eval_runs` trên Aurora chưa có dòng nào.
- **Sửa:**
  - [improve.yaml](../../infra/kubernetes/overlays/aws-production/improve.yaml) thêm CronJob `improve-learn` (thứ Hai 02:00) và `improve-tick` (10:00, 16:00, 22:00) chạy `infra/improve/run.py`. Pod chỉ đọc secret app và gắn EFS (`skills`, `improvement`, `kb`, `runs`). Thêm Role `improve-runner` cho service account của agent.
  - [runtime/k8s_pipeline.py](../../apps/ai-agent-service/src/ai_agent_service/runtime/k8s_pipeline.py): khi `IMPROVE_RUNNER=kubernetes`, nút "Chạy vòng mới" và "Chạy lại từ đây" tạo Job từ template của CronJob. Block 1–2 lấy trạng thái của Job; block 3–4 lấy trạng thái của vòng `weekly-<tuần>`.
  - Route `/improvement/pipeline*` chọn Kubernetes hoặc Airflow. Giao diện hiện "Pipeline cải tiến (Kubernetes)".
  - `deploy-eks.yml` build và kiểm image `telesales-improve`.
  - Đã ingest 4 run lên Aurora: `eval_3` và `rerun-20261116` (purpose `dev_full`), `rerun-20261116-trial` và `gap-dev-try` (purpose `adhoc`). Cả 4 đều dùng `product-extractor-v13`.
  - Ingest thêm 4 run đủ 409 kịch bản trong `full-dev` (purpose `dev_full`): `gaploop`, `reflection`, `combined`, `gaploop_reflection`.
  - Tab **Đánh giá → So sánh phương pháp** ([methods.tsx](../../apps/web/src/features/admin/evaluation/methods.tsx)) hiện Router, GapLoop, Reflection và Kết hợp cạnh nhau, mỗi run một cột.
    - Mỗi cột mang chữ của bộ kịch bản/nhãn.
    - Giá trị tốt nhất chỉ được tô trong các cột cùng chữ.
    - Hiện có hai nhãn: A (`30863a29`) gồm Router `eval_3` và GapLoop; B (`912320ad`, sau khi sửa nhãn D1–D7, 68 file khác) gồm Reflection và hai run Kết hợp. Các trace `*-relabel` còn INCOMPLETE.
    - Cả 4 run trong `full-dev` có manifest INCOMPLETE vì có 1–3 lượt chưa gán nhãn, dù đủ 4.600 lượt.
  - Chấm lại cùng nhãn, không gọi model ([regrade_on_labels.py](../../scripts/evaluation/regrade_on_labels.py)): `reference_eval.py` của BTC chấm trace của 5 run trên nhãn hiện tại của `data/dev/scenarios` (`912320ad`). Đã ingest 5 run `*-labels-20261124` với purpose `dev_full`; 5 bản gốc chuyển sang `adhoc` (chỉ đổi cột `purpose`).

    | Phương pháp | TSR | CCR | RQR | HR |
    |---|---|---|---|---|
    | Baseline (không bộ nhớ, `eval_3`) | 59,2% | 34,5% | 18,5% | 12,8% |
    | Router (`eval_3`) | 66,7% | 49,5% | 6,7% | 11,6% |
    | GapLoop | 66,5% | 51,5% | 5,4% | 10,4% |
    | Reflection | 73,3% | 53,3% | 4,5% | 11,2% |
    | Kết hợp (`combined`) | 67,5% | 50,7% | 4,1% | 10,8% |
    | Kết hợp (`gaploop_reflection`) | 69,2% | 52,5% | 5,0% | 11,0% |

    Router và GapLoop chạy trước đợt sửa nhãn D1–D7. Kịch bản nào chỉ đổi lời khách thì câu trả lời vẫn là trả lời cho lời khách cũ, giống lần chấm lại `eval_3` ngày 16/11.
- **Đã kiểm:**
  - `tests/agent/test_k8s_pipeline.py` 6 test qua. Các test Airflow, runner và DAG cũ vẫn qua (25 test).
  - 46 test improvement/pipeline/route qua, `tsc` của web qua.
  - `kubectl kustomize` overlay `aws-production` render được.
- **Số đo:** chưa đo. Chưa chạy CronJob nào trên cluster.
- **Còn lại:**
  - Cần deploy lại để có image và CronJob.
  - Database đo: đặt `EVAL_DATABASE_URL`, hoặc cho role app quyền `CREATEDB`.
  - Nên đặt `EVAL_BUDGET_DB` trước khi chạy `learn` (bước này tốn phí).
  - Chạy thử `tick` trước.

### 2026-11-22 · Gọi thoại trên EKS không trả lời; thẻ sản phẩm lặp dưới mỗi câu

Loại: tính năng (hạ tầng, giao diện) · Trạng thái: đang đo · Chỉ số: cuộc gọi thoại có lượt trả lời; số thẻ sản phẩm mỗi cuộc chat

- **Vấn đề:** (1) gọi thoại trên `quivo.io.vn`: khách nói xong chờ mãi, trợ lý không trả lời. (2) Chat shop: cùng một sản phẩm hiện thẻ dưới mọi câu trả lời nhắc tới nó.
- **Bằng chứng:** (1) `/health` của agent: `voice: unavailable`, thiếu `soxr`, `transformers`, không có VAD và Smart Turn (image build `WITH_VOICE=0`); web build không có `NEXT_PUBLIC_VOICE_URL`, nên `voiceOrigin()` trả `wss://<domain>:8000`, cổng ALB không mở; log agent và gateway không có kết nối thoại nào. (2) `ChatProducts` tìm sản phẩm trong từng câu riêng lẻ.
- **Sửa:** (1) image agent `WITH_VOICE=1 VOICE_TTS=openai:coral`, web `NEXT_PUBLIC_VOICE_URL=https://quivo.io.vn`; vòng build ở eks-deploy.md 2.4 và `deploy-eks.yml` có sẵn hai thiết lập này (`AGENT_WITH_VOICE` mặc định `1`). (2) `lib/mentions.ts` thêm `newMentions`: một sản phẩm chỉ có thẻ dưới câu đầu tiên nhắc tới nó trong cuộc chat.
- **Đã kiểm:** (2) `unit/chat-additions.spec.ts` 3 test qua, cả bộ unit web 18 qua, `tsc` qua.
- **Số đo:** chưa đo.
- **Thêm khi deploy:** cuộc gọi đóng với `1011` (`VieNeu-TTS is not installed here`): `VOICE_TTS` lúc chạy trống nên agent rơi về giọng VieNeu chạy tại chỗ; ConfigMap thêm `VOICE_TTS=openai:coral`.
- **Đã kiểm thêm:** trên EKS (agent `r4`, web `r7`): `/health` voice `ok` (VAD, Smart Turn); bundle web có `quivo.io.vn`; một cuộc gọi qua `wss://quivo.io.vn` với câu mẫu `SCN-ADV-0001 call_1 turn_1`: lời chào có tiếng, nhận dạng đúng, hết lượt sau `endpoint_ms` 384, trả lời có tiếng, `ttfa_ms` 4347.
- **Còn lại:** chưa thử bằng micro trên trình duyệt thật.

### 2026-11-22 · Các bước trợ lý đang làm, hiện trực tiếp trên chat và màn hình nhân viên

Loại: tính năng (giao diện, runtime) · Trạng thái: đang đo · Chỉ số: thời gian khách chờ mà không thấy gì

- **Vấn đề:** khi trợ lý gọi tool, khách chỉ thấy "Đang soạn câu trả lời…" tới khi có câu đầu; nhân viên không biết trợ lý đang tra gì cho tới khi lượt xong.
- **Bằng chứng:** `api/routes/conversations.py` chỉ chuyển `sentence` ra SSE; `ToolGuardMiddleware` và `ToolBox` không báo gì ra ngoài.
- **Sửa:** `runtime/steps.py`: mỗi lệnh gọi tool (advisor qua `ToolGuardMiddleware.awrap_tool_call`, harness qua `ToolBox.call`) mở một bước rồi đóng ok hoặc lỗi kèm thời gian; harness gắn sink theo lượt (contextvar), lưu `meta.steps` vào lượt. SSE thêm sự kiện `step` cho shop **chỉ có nhãn** (`for_customer`: không tên tool, tham số hay kết quả). Bước đang chạy ghi vào Valkey `steps:{<call>}` (2 phút) để `GET /calls/{id}` trả `live_steps` từ mọi pod. Web: `components/ui/StepTrail.tsx` hiện từng bước có vòng quay, xong thì thu gọn thành "Đã tra cứu N bước · x s" (bấm để mở); chat shop chỉ nhãn, màn hình nhân viên thêm tên tool và ms, đọc lại mỗi giây khi trợ lý đang chạy. Không hiện "reasoning" của model: advisor chạy `reasoning_effort: none`, và bật tóm tắt suy luận là đổi hành vi agent, cần đề xuất và lần đo.
- **Đã kiểm:** `tests/agent/test_turn_steps.py` (8) và test SSE mới trong `tests/test_agent_turns.py` (stream có `step` trước `delta`, không lộ tên tool): 20 qua. Cả bộ với venv agent: 1815 qua; 35 lỗi còn lại ở ASR và ngân sách đánh giá, phần không đổi. `tsc` qua.
- **Số đo:** chưa đo.
- **Còn lại:** chưa chụp màn hình; chưa có test giao diện cho `StepTrail`.

### 2026-11-22 · Zalo mock trên EKS, chỉ admin đăng nhập mới mở được

Loại: tính năng (hạ tầng, giao diện) · Trạng thái: đang đo · Chỉ số: một tin Zalo đi hết vòng webhook → trả lời

- **Vấn đề:** kênh Zalo không thử được trên EKS: không có mock, stack EC2 cũ bảo vệ mock bằng một mật khẩu HTTP Basic chung.
- **Sửa:** `overlays/aws-production/zalo-mock.yaml` (image backend-common, `--base-path /zalo-mock`); ConfigMap trỏ kênh Zalo của agent về mock với khóa của mock; web có `/admin/zalo` (mục mới trong admin): trang gửi token admin tới `/zalo-mock-session`, server web hỏi `GET /api/admin/users` (chỉ admin được 200) rồi đặt cookie `HttpOnly; Secure; SameSite=Strict` ký HMAC bằng `APP_SECRET`, 8 giờ; `/zalo-mock/*` chỉ chuyển tới mock khi cookie hợp lệ, không thì về `/admin/zalo`. NetworkPolicy: mock chỉ nhận từ web và agent, gateway nhận webhook từ mock.
- **Đã kiểm:** `tsc` qua, kustomize render được.
- **Số đo:** chưa đo.
- **Còn lại:** khóa của mock nằm trong ConfigMap (công khai trong repo); dùng OA thật phải bỏ sáu dòng `ZALO_*` đó và đưa khóa thật vào secret.

### 2026-11-22 · CI/CD cho EKS bằng GitHub Actions

Loại: tính năng (hạ tầng) · Trạng thái: đang đo · Chỉ số: một lần phát hành chạy hết từ GitHub

- **Vấn đề:** không có đường phát hành tự động lên EKS. `deploy-aws.yml` và `terraform-aws.yml` dành cho stack EC2 và bị `.gitignore` loại; `ci.yml` cũng bị loại và gọi `scripts.evaluation.evaluate` không còn tồn tại.
- **Bằng chứng:** `git check-ignore -v .github/workflows/*.yml`: chỉ `offline-checks.yml` được theo dõi. Tài khoản chưa có OIDC provider cho GitHub.
- **Sửa:** `.github/workflows/deploy-eks.yml` (bấm tay, environment `aws-production` có người duyệt; build 8 image, migrate, rollout, seed, smoke test; quay lui bằng `image_tag`). `scripts/deployment/eks_endpoint.sh` mở API cluster cho IP runner rồi trả lại. `infra/terraform/aws-eks/github.tf`: OIDC provider, role `github-deploy` qua OIDC, access entry admin, tham số SSM `/telesales-production/overlay` (`outputs.tf` dùng chung `local.overlay`). `terraform-eks.yml` kiểm fmt, validate và render overlay. Bỏ `ci.yml`. Hướng dẫn: `docs/deployment/eks-cicd.md`.
- **Đã kiểm:** YAML hai workflow đọc được; `bash -n` script qua, chạy trên cluster thật ở nhánh không đổi; `terraform validate` qua, plan 6 to add.
- **Số đo:** chưa đo (chưa có lần chạy trên GitHub).
- **Còn lại:** chưa `actionlint`; chưa có plan Terraform tự động cho PR; mỗi lần phát hành dài thêm khoảng 10 phút do mở và đóng API.

### 2026-11-22 · Valkey trên ElastiCache Serverless: lệnh nhiều khóa phải cùng slot

Loại: tính năng (runtime, hạ tầng) · Trạng thái: xong · Chỉ số: `/internal/load` trả 200; ScaledObject Ready

- **Vấn đề:** trên EKS, `GET /internal/load` lỗi 500 nên KEDA không co giãn `ai-agent-service`. Cùng nguyên nhân, limiter dùng chung và giới hạn OTP âm thầm rơi về chế độ dự phòng (mỗi pod tự giới hạn; đếm OTP trong bảng).
- **Bằng chứng:** log `ai-agent-service`: `redis.exceptions.ClusterCrossSlotError: Keys in request don't hash to the same slot`. ElastiCache Serverless là cluster; Redis cục bộ thì không, nên test cũ không thấy.
- **Sửa:** `runtime/load.py` thay `MGET` bằng từng `GET` trong một pipeline. `llm/shared_limiter.py` đặt khóa `ratelimit:{<provider>}:...`. `identity/otp_limits.py` đặt khóa `{otp}:...` và chỉ truyền khóa IP khi có IP (khóa rỗng `""` cũng nằm ở slot khác). Thêm: KEDA của worker dùng role Pod Identity riêng (`keda_identity`, `identityOwner: keda`) vì `workload` đòi annotation IRSA; Service `mcp-servers` đặt `sessionAffinity: ClientIP` vì session MCP qua HTTP nằm trong từng replica (`Session not found`). Chưa đủ: sau lần rollout thêm ASR, pod MCP khởi động lại, mọi lệnh gọi tool trả 404 và agent ngắt mạch tool ("hệ thống tra cứu đang chậm"). Sửa gốc: server chạy stateless (`FASTMCP_STATELESS_HTTP=true`, fastmcp 4.0.5); đã kiểm: `tools/list` với session id bịa trả 200 trên cả 6 server, và chat → `rollout restart deploy/mcp-servers` → chat tiếp vẫn trả giá thật, log toàn 200.
- **Đã kiểm:** Redis 7 chế độ cluster một node trong Docker tái hiện `CROSSSLOT` với `MGET`; trên nó `tests/agent/test_shared_limiter.py` 5 test qua, `load.fleet()` cộng đúng 3 pod, script OTP chạy với 3 và 2 khóa và chặn lần gửi lại. `tests/test_otp_limits.py`, `test_live_console.py`, `test_jobs_queue.py`, `test_shared_limiter.py`: 20 qua, 4 bỏ qua. Trên EKS (image `775e87f57740-r2`): `/internal/load` trả `{"turns":0,"calls":0,"pods":2,"shared":true}`, hai ScaledObject `READY True`, 19 pod Running.
- **Số đo:** `/internal/load` 500 → 200; ScaledObject Ready 0/2 → 2/2.
- **Còn lại:** khóa limiter và OTP đổi tên, nên đếm cũ trong Valkey bị bỏ (hết hạn sau tối đa 1 giờ). Chưa có test tự động chạy trên Redis cluster; `LIMITER_TEST_REDIS_URL` trỏ vào một Redis cluster thì test limiter kiểm luôn điều này. Image `-r2` chứa code chưa commit.

### 2026-11-20 · Trang Đánh giá: hiệu năng, chất lượng, so sánh hai run, từng kịch bản

Loại: evaluation (dashboard) · Trạng thái: xong · Chỉ số: số chỉ số lưu mỗi run

- **Vấn đề:** trang Đánh giá của admin chỉ vẽ TSR, CCR, RQR, HR. Lịch sử chỉ giữ p95 và chi phí mỗi lượt, không có lượt lỗi, guardrail, after_call, hay kết quả từng kịch bản.
- **Bằng chứng:** `evaluation/runs/rerun-20261116`: `report.json` đã có `guardrail_violations`, `hard_cases`, `calls_to_close`, `failures`; `manifest.json` có `problems`; nhưng `pipeline/eval/history.py` không lưu chúng.
- **Sửa:** `history.py` thêm p50, token và chi phí kể cả `after_call`, tỷ lệ cache, các con số chất lượng, và danh sách kịch bản; bảng mới `eval_scenarios`; route `GET /api/developer/evaluations/{run_id}/scenarios`. Giao diện tách thành `features/admin/evaluation/` (model, biểu đồ dùng chung, các tab, kịch bản), có năm tab.
- **Đã kiểm:** `tests/agent/test_eval_history_dashboard.py` (3 test) qua; trên run thật: 54 chỉ số, 41 kịch bản full, 11 trượt (khớp TSR 30/41); e2e cũ của dashboard qua; `tsc` qua.
- **Số đo:** chỉ số lưu mỗi run 13 → 54.
- **Còn lại:** run đã ingest trước đây phải `run_eval.py --ingest` lại mới có số mới.

### 2026-11-20 · Trang dev: theo dõi từng lượt trực tiếp, token và chi phí theo lượt

Loại: tính năng (theo dõi) · Trạng thái: xong · Chỉ số: độ trễ hiển thị lượt mới

- **Vấn đề:** trang dev chỉ có 100 lượt gần nhất, phải bấm làm mới; không biết token, chi phí của từng lượt, không link được sang Langfuse.
- **Bằng chứng:** `meta` của lượt không có token (`llm/token_ledger.py` chỉ cộng dồn cả tiến trình).
- **Sửa:** `token_ledger` thêm bộ đếm theo lượt (contextvar), callback tính chi phí theo giá trong `config/models.yaml`, harness lưu `meta.usage`. `api/routes/live.py`: `/live/turns`, `/live/stream` (SSE, tự nối lại), `/live/summary`. Trang dev có tab Trực tiếp, Cấu hình & độ trễ, Đánh giá; chọn Langfuse làm nơi xem trace chi tiết (đã tích hợp), không dùng Kibana.
- **Đã kiểm:** `tests/agent/test_live_console.py` (4 test) qua; chụp màn hình 1440 và 390 với dữ liệu giả; `tsc` qua.
- **Số đo:** lượt mới hiện sau tối đa 1,5 giây (chu kỳ đọc của stream), trước là khi bấm làm mới.
- **Còn lại:** chi phí theo giá niêm yết, chưa trừ giảm giá cache.

### 2026-11-20 · Sửa app cho EKS: limiter dùng chung, tín hiệu tải, kb:changed, giới hạn OTP, sổ chi tiêu

Loại: tính năng (hạ tầng, runtime) · Trạng thái: đang đo · Chỉ số: số 429 khi nhiều pod, SMS OTP mỗi số

- **Vấn đề:** `eks-architecture.md` mục 3.1, 3.2, 3.3, 3.6, 3.7: limiter trong từng tiến trình (N pod bắn N lần giới hạn); không có tín hiệu tải cho KEDA; tri thức mới tới pod khác sau tới 10 giây; không gì chặn xin mã OTP liên tục.
- **Bằng chứng:** đọc code (`llm/factory.py` `_LIMITERS`, `identity/service.py` `challenge`).
- **Sửa:** `llm/shared_limiter.py` (Lua trên Valkey, nghỉ sau 429 dùng chung, hỏng thì chia hạn mức theo `MODEL_LIMITER_PODS`); `runtime/load.py` và `GET /internal/load`; `components/knowledge/notify.py` (`kb:changed`, giữ kiểm 10 giây làm dự phòng); `identity/otp_limits.py` (60 giây mỗi bước, 5 mã mỗi giờ mỗi số, 20 mỗi giờ mỗi IP; không có Redis thì đếm bảng `challenges`), gateway gửi `X-Client-IP`. Sổ chi tiêu chỉ đếm. Tất cả bật bằng `AGENT_REDIS_URL` hoặc `REDIS_URL`, local không đổi.
- **Đã kiểm:** `test_shared_limiter.py` (5 test, trên Redis tạm), `test_otp_limits.py` (3 test); script Lua của OTP thử trên Redis thật. Toàn bộ `tests`: 289 trượt, đúng 289 test đã trượt trước lượt này, 1.488 qua.
- **Số đo:** `chưa đo`; cần chạy tải trên cluster.
- **Còn lại:** ngưỡng chi tiêu chuyển nhân viên hoặc đổi model là đổi hành vi agent, cần duyệt và chạy evaluation; đổi bản release tri thức vẫn cần restart.

### 2026-11-20 · Terraform EKS và overlay aws-production

Loại: tính năng (hạ tầng) · Trạng thái: đang đo · Chỉ số: chưa có

- **Vấn đề:** kiến trúc EKS mới có tài liệu, chưa có hạ tầng hay manifest.
- **Bằng chứng:** `docs/deployment/eks-architecture.md` mục 6.
- **Sửa:** `infra/terraform/aws-eks` (VPC 3 AZ, EKS 1.34 với node group hệ thống và Karpenter, Aurora Serverless v2, ElastiCache Serverless Valkey, EFS, SQS và DLQ cùng cảnh báo, ECR, Secrets Manager, Pod Identity cho từng workload, Helm add-on). Hàng đợi chuyển từ stack EC2 sang đây. `overlays/aws-production` (Ingress ALB, KEDA theo `/internal/load`, HPA, NetworkPolicy, MCP qua HTTP, External Secrets, EFS cùng init container chép dữ liệu) và `overlays/aws-cluster` (NodePool, EC2NodeClass). `render_deployment.py` thêm `aws-production` và `--terraform-output`. Hướng dẫn deploy và tắt theo ba mức: [eks-deploy.md](../deployment/eks-deploy.md); biến `nat_gateway` để bỏ NAT khi đã xóa cluster. Rà lại trang deploy, sửa bốn lỗi: gateway đọc `REDIS_URL` từ secret nhưng secret không có (ExternalSecret giờ ghép khóa này); Job migration không có node vì NodePool apply sau (`overlays/aws-cluster` có nhãn `telesales/part=cluster` để apply trước); ALB kiểm `/health` cả cho web vốn không có trang đó (Service `web` kiểm `/`); `render_deployment.py` đọc được `overlay.json` có BOM. Terraform tự tạo chứng chỉ ACM (`acm.tf`, xác thực qua Route 53 hoặc in bản ghi để thêm tay); `karpenter_version` mặc định `1.14.3` (LTS, hỗ trợ Kubernetes 1.34). Tên miền `quivo.click` do Terraform mua qua Route 53 Domains (`domain.tf`, `register_domain`, `domain_contact` chỉ trong tfvars); chứng chỉ xác thực trong hosted zone của nó. Sau đó đổi sang `quivo.io.vn` (mua ở nhà đăng ký Việt Nam; tài khoản Free plan không mua được trong Route 53): Terraform tạo hosted zone (`create_hosted_zone`, output `name_servers`), `register_domain` mặc định tắt. Apply lần đầu: chỉ lấy AZ không cần opt-in (Local Zone `han-1a` làm EKS và NAT lỗi); node group lỗi `not eligible for Free Tier` nên node hệ thống đổi sang `m7i-flex.large`, hai NodePool chỉ on-demand `m7i-flex.large`/`c7i-flex.large` (Free plan không có Spot), pool `spot` đổi tên `general` và pod chọn pool bằng `karpenter.sh/nodepool`. Provider Helm dùng danh sách repo riêng trong `.terraform/helm` (repo `istio` trên máy chưa có cache làm mọi chart lỗi `no cached repo found`); role IAM của Load Balancer Controller bỏ `name_prefix` vì vượt 38 ký tự. Policy của Karpenter vượt 6.144 ký tự nên chuyển sang inline (`enable_inline_policy`); các chart có Service chờ webhook của Load Balancer Controller (`depends_on`); Free plan chỉ cho Aurora ở chế độ express mà provider AWS chưa hỗ trợ: `scripts/deployment/create-aurora-express.ps1` tạo cluster bằng CLI (master `cluster_admin` chỉ đăng nhập IAM; tạo role `telesales` chủ `app_db`, mật khẩu trong secret `telesales-production/database` cùng định dạng secret RDS), `aurora-import.tf` đưa vào state, `data.tf` để `ignore_changes = all`; bỏ các biến `aurora_*`. Sửa luôn lệnh `apply` trong eks-deploy.md 2.2 dùng file plan chưa được ghi (thiếu `-out`). Mục 2.4 có sẵn vòng build cho ECR (vòng ở README đặt `$Registry` cho GCP) với `--provenance=false --sbom=false`: không có hai cờ này, Docker Desktop đẩy index attestation mà tag `IMMUTABLE` của ECR từ chối (400), và node kéo phải image dở (`parent snapshot does not exist`). Đã deploy: 7 image tag `775e87f57740` trên ECR, job migration hoàn tất. Shop trên EKS không có sản phẩm vì overlay không có service `seed`: thêm `infra/kubernetes/seed-job.yaml` (danh mục BTC, khách CRM, ảnh; chạy lại an toàn) và bước chạy nó trong mục 2.6; đã chạy: 40 sản phẩm, 130 SKU, 70 khách, 52 đơn, 39 ảnh. Tin nhắn thoại không nhận dạng được (`No ASR: set ASR_URL`) vì overlay không có ASR: thêm `overlays/aws-production/asr.yaml` (CPU, Zipformer 30M, weight trên EFS), `ASR_URL`, NetworkPolicy chỉ cho agent và worker, image `telesales-asr` vào vòng build mục 2.4; đã kiểm từ pod agent: câu mẫu `SCN-ADV-0001 call_1 turn_1` (5 giây) nhận dạng đúng trong 0,1 giây. Webhook và cert controller của External Secrets thêm toleration cho node hệ thống (trước đó Pending).
- **Đã kiểm:** `terraform validate` và `fmt -check` qua; `kubectl kustomize` build được cả bốn overlay; render với giá trị mẫu không còn placeholder.
- **Số đo:** `chưa đo`; chưa `plan` hay `apply` trên tài khoản thật.
- **Còn lại:** `karpenter_version` phải điền; số mỗi pod của KEDA phải đo; CI chưa plan stack `aws-eks`; NetworkPolicy cần VPC CNI bật network policy.

### 2026-11-20 · Việc sau cuộc gọi sang worker đọc SQS; deploy bỏ Kafka

Loại: tính năng (hạ tầng, runtime agent) · Trạng thái: đang đo · Chỉ số: latency (TTFT khi có cuộc gọi kết thúc), số pod scale được

- **Vấn đề:** `after_call` (MemoryAgent, QaAgent) chạy bằng task asyncio trong tiến trình API, và mỗi pod agent chạy vòng đối soát 60 giây riêng, nên việc nền tranh CPU với lượt chat của khách và nhân lên theo số pod (điểm nghẽn 3 trong `docs/deployment/aws-plan.md` mục 7.1). Kafka còn trong file deploy dù không dùng.
- **Bằng chứng:** đọc code: `_reconcile_forever` và `harness.spawn(harness.remember(...))` trong `main.py` và `runtime/calls.py`.
- **Sửa:** `runtime/jobs.py`: khi đặt `JOBS_QUEUE_URL`, cúp máy chỉ gửi một tin SQS; không đặt thì chạy trong API như cũ (local, test, evaluation, stack EC2). `ai_agent_service/worker.py` đọc hàng đợi, chạy `harness.remember` và vòng quét. Vòng quét giữ `pg_try_advisory_lock` nên mỗi lúc chỉ một tiến trình quét. Cơ sở dữ liệu vẫn là nguồn sự thật: dòng `pending` được đặt trước khi gửi, `remember` giữ lease, nên gửi trùng, giao trùng hay mất tin đều cho cùng kết quả. Terraform `sqs.tf` (`jobs_queue_enabled`, mặc định tắt): hàng đợi, DLQ, hai policy gửi/nhận, hai cảnh báo. Kubernetes: worker, ServiceAccount và KEDA ScaledObject trong overlay production (tối thiểu 1 replica, vì vòng quét nằm ở worker). Bỏ Kafka khỏi `docker-compose.cloud.yml` và configmap Kubernetes; Kafka chỉ còn ở profile `async` của compose local.
- **Đã kiểm:** 12 test mới trong `tests/agent/test_jobs_queue.py` qua. Toàn bộ `tests`: 289 trượt, đúng 289 test đã trượt trên mã gốc (phần lớn do `.venv` thiếu `pytest_asyncio`), không test nào trượt thêm. `terraform validate` qua; `kubectl kustomize` build được overlay production và staging.
- **Số đo:** `chưa đo`. Cần chạy trên EKS có tải để so TTFT của lượt chat khi nhiều cuộc gọi cùng kết thúc.
- **Còn lại:** stack EC2 vẫn chạy `after_call` trong API, vì container không lấy được credential của máy (hop limit 1, cố ý). Cần gắn Pod Identity và thay `ACCOUNT_ID` trong overlay khi có cluster. Cuộc gọi `failed` vẫn được chạy lại mỗi phút trong 2 ngày như trước; nên thêm backoff.

### 2026-11-20 · Các trang cửa hàng: một hệ thống, có icon, dễ dùng hơn

Loại: tính năng (giao diện web) · Trạng thái: xong · Chỉ số: lề, kiểu thẻ, số trang có icon

- **Vấn đề:** Các trang trong (giỏ, thanh toán, danh mục, sản phẩm, đơn hàng, chính sách) bắt đầu ở x=120 trong khi logo và menu ở x=80; dòng dẫn dính vào nội dung; mọi khung là thẻ xám (kit đặt `--surface` là màu xám xanh); ô nhập lúc xám lúc trắng. Trang đơn hàng khi chưa đăng nhập là một cột hẹp lệch trái, hai nút khác kiểu. Trang chính sách là bốn khối chữ, tiêu đề dính mép trên. Header chỉ có chữ, số trong giỏ là "(1)".
- **Bằng chứng:** ảnh chụp từng màn hình 1440x900 và 390x844 với dữ liệu tổng hợp, trước và sau.
- **Sửa:** `src/app/(shop)/styles/10-inner-pages.css` (cuối cascade): lề theo `.wrap` của kit, khoảng cách dưới đầu trang, một kiểu thẻ trắng có viền mảnh, ô nhập trắng. `Icon.tsx` thêm 11 icon (user, shield, return, card, clock, pin, tag, trash, arrow-left, filter, info). Header: icon cho Tìm, Đăng nhập, Giỏ hàng và số trong giỏ là huy hiệu. Trang sản phẩm: bốn điều khoản thành lưới icon. Giỏ hàng: thanh tiến độ miễn phí giao (từ 2.000.000₫), hai dòng cam kết, icon xóa và quay lại. Đơn hàng: hai thẻ "Có tài khoản" và "Tra cứu bằng số điện thoại". Chính sách: mục lục bên trái (dính khi cuộn), mỗi mục có icon và một dòng điều khoản chính.
- **Đã kiểm:** `tsc --noEmit` 0 lỗi; e2e: 21 test trượt, đúng 21 test đã trượt trước lượt này, không có test trượt mới; chụp lại các trang ở 1440 và 390.
- **Số đo:** lề trong trang 120px → 80px (trùng logo); 6 trang dùng chung một kiểu thẻ thay vì thẻ xám; 4 trang có icon mới.
- **Còn lại:** chưa chạy `npm run build` lượt này vì đang có `next dev` khác chạy trên cùng thư mục (cổng 3001). Các console nhân viên (`/calls`, `/developer`) chưa được làm lại theo hệ thống này.

### 2026-11-20 · Trang chủ ngắn lại: bỏ mục photo-chapters lỗi, khung chat ở hero không còn trống

Loại: tính năng (giao diện web) · Trạng thái: xong · Chỉ số: chiều cao trang, số màn hình

- **Vấn đề:** Trang chủ dài 8,5 màn hình ở 1440 và 10,8 ở 390. Mục `#gia-dung` (moment `photo-chapters`) ghim ảnh tràn đè lên mục kế tiếp, và lặp lại máy lọc không khí, máy lọc nước, nồi chiên mà ô danh mục `#hang` đã có. Khung chat ở hero trống khoảng một giây đầu; trên điện thoại nó đẩy hero quá một màn hình.
- **Bằng chứng:** ảnh chụp từng màn hình qua `e2e/redesign-snapshots.spec.ts` (dữ liệu tổng hợp) ở 1440x900 và 390x844, trước và sau.
- **Sửa:** `src/app/(shop)/page.tsx` chỉ còn ghép năm mục; nội dung chuyển vào `src/features/home/content.ts`, các mục vào `src/features/home/sections.tsx`. Bỏ `#gia-dung` cùng luật CSS `mo-ph`. `HeroChat.tsx` mở đầu bằng lượt hỏi đáp đầu tiên, vòng lặp chạy từ lượt hai. Trên điện thoại ẩn khung chat ở hero, vì nút chat nổi đã làm việc đó. Khung xem trước chat ở `#tro-ly` (lớp `s-tro-ly`) không còn kéo thành ô xám rỗng.
- **Đã kiểm:** `tsc --noEmit` 0 lỗi; `npm run build` qua; 15/15 test unit qua; chụp lại 32 route ở 1440 và 390.
- **Số đo:** trang chủ 1440: 7.644px (8,5 màn hình) → 4.944px (5,5); 390: 9.112px (10,8) → 6.413px (7,6). Các trang khác không đổi chiều cao.
- **Còn lại:** trang chủ không còn "moment" nào của taste-skill (cố ý, để trang ngắn). Nút chính trên nền emerald `#059669` chữ trắng có độ tương phản 3,77:1, dưới 4,5:1 mà `design-checklist.spec.ts` yêu cầu; không đổi vì người dùng giữ nguyên màu xanh. Cần người quyết định có dùng `--brand-strong` `#047857` (5,5:1) cho nền nút không.

### 2026-11-20 · Trang quản trị không sập khi API trả thiếu trường; một trạng thái trống chung cho cửa hàng

Loại: tính năng (giao diện web) · Trạng thái: xong · Chỉ số: trang render được / sập

- **Vấn đề:** `/admin/kien-thuc` và `/admin/danh-gia` sập cả trang ("Cannot read properties of undefined (reading 'length')") khi phản hồi thiếu `entries` hoặc `runs`. Trang thanh toán với giỏ trống hiện tiêu đề cỡ chữ hero, nút đè lên chữ.
- **Bằng chứng:** ảnh chụp các route `ad-know`, `ad-eval` và `/thanh-toan` với giỏ trống, dữ liệu tổng hợp.
- **Sửa:** `faq-admin.tsx` coi phản hồi thiếu danh sách là danh sách rỗng và ẩn dòng "Ngày nghiệp vụ" khi không có ngày; `evaluation-dashboard.tsx` dùng `?? []`. Thêm `components/shop/EmptyState.tsx`, dùng ở giỏ hàng, thanh toán và trang lỗi, với CSS riêng trong `styles/04-pages.css`.
- **Đã kiểm:** chụp lại: hai trang quản trị hiện trạng thái trống, thanh toán và giỏ trống canh giữa, footer nằm cuối màn hình; `tsc` và `build` qua.
- **Số đo:** 2/2 trang quản trị trước sập, sau render được.
- **Còn lại:** không.

### 2026-11-20 · Gọn mã giao diện: tách shop.css, bỏ CSS chết, một thanh trên cho các console nhân viên

Loại: tính năng (giao diện web, tái cấu trúc) · Trạng thái: xong · Chỉ số: số dòng CSS, số bản sao header

- **Vấn đề:** `shop.css` dài 2.964 dòng, khoảng 500 dòng là luật cho header, hero cũ và dải "promises" mà không component nào dùng. `/developer` và `/agent` còn thanh trên cũ (chữ "Quivo", link tiếng Anh "Sign in, Inbox"), khác `/calls`; ba component mỗi cái tự viết thanh trên.
- **Bằng chứng:** script so tên lớp `s-*` trong CSS với mã nguồn (đã loại lớp ghép động như `s-status-*`, `s-art-*`, `s-msg-*`); ảnh chụp `/developer`.
- **Sửa:** `shop.css` thành danh sách `@import` của chín file trong `src/app/(shop)/styles/`, giữ nguyên thứ tự cascade (đã kiểm ghép lại đúng từng byte trước khi xóa). Gỡ 90 selector chết bằng postcss. Thêm `components/staff/StaffTopbar.tsx`, dùng ở `call-console.tsx`, `agent-console.tsx`, `workspace.tsx`.
- **Đã kiểm:** `tsc` và `build` qua. Bộ e2e: 21 test trượt, trùng đúng 21 test trượt trên mã gốc (đã cất tạm thay đổi rồi chạy lại), nên không có test nào trượt thêm.
- **Số đo:** CSS cửa hàng 2.964 → 2.414 dòng; thanh trên nhân viên 3 bản → 1 component.
- **Còn lại:** 21 test e2e trượt sẵn từ trước, cần sửa riêng: test chờ `/admin` trong khi app chuyển sang `/admin/kien-thuc`, welcome gọi hai lần dưới Strict Mode khi chạy dev, logo có cả ở header lẫn footer nên selector khớp hai phần tử, độ tương phản nút chính. `snapshot`/`WEB_URL` cần dùng `localhost` thay `127.0.0.1` với Next 16 dev, nếu không trang không hydrate.

### 2026-11-16 · Sửa nhãn và lời khách D1–D7 của DISPUTES; Zalo ID cho 5 khách CRM tổng hợp

Loại: dữ liệu · Trạng thái: đang đo · Chỉ số: TSR, HR, CCR

- **Vấn đề:** các cuộc trượt TSR vì nhãn hoặc lời khách sai, không phải vì agent (`DISPUTES.md`, mục "Đang tranh chấp"). D1: nhãn là đơn khác đơn khách đọc. D2: chat Facebook bằng ID bộ sinh tự đặt, không gì nối với cuộc trước; chat Zalo của khách CRM tổng hợp thiếu `zalo_id`. D3: khách chỉ nói "giày chạy bộ", nhãn chọn RunLite 2 Pro. D6: khách hạ ngân sách dưới tổng giỏ, nhãn vẫn đặt đủ giỏ.
- **Bằng chứng:** `evaluation/runs/full-dev/gaploop` (15/11): ADV-0012/c2 bỏ Mini sau câu đổi ngân sách; ADV-0009, 0048, 0077, 0143 tier UNKNOWN. Kiểm từng nhãn với CRM, catalogue và mock BTC.
- **Sửa:** `build_dev_r4.py` nhóm 32 (D3, 11 cuộc dev + 3 test), 33 (D2 Facebook, 5 + 2), 34 (D1, 10 cuộc dev; gồm `tools/` của đáp án), 35 (D6, 13 + 3); build lại `data/dev` và `data/test`. CRM tổng hợp: `zalo_id` cho SYN-C002, 004, 006, 008, 010, hash mới trong `tests/agent/btc_pack.sha256.json`. `mark_conversations.py` đánh dấu hội thoại mẫu của các nhóm này; `regenerate_conversations.py` ghi ngày sinh lại từng cuộc. Sinh lại hội thoại mẫu và audio của các lượt đổi lời.
- **Đã kiểm:** 409 + 100 kịch bản nạp được; `test_btc_pack.py` qua; 5 Zalo ID tra ra đúng khách; resolver nhận SĐT và câu xác nhận của nhóm 33.
- **Sửa thêm (D4, D5, D7, tìm trong `method-metrics/conversations.csv`):** nhóm 36 (D5, 25 cuộc dev + 8 test): `must_say_any` nhận cách nói tương đương ("đang trên đường giao", "không được freeship", "giảm 50%", số tiền 8%). Nhóm 37 (D4, 8 + 3): tuổi thọ màng lọc theo SP-AIR-01, bỏ cấm giá 2.445.000, GEN-0213 theo catalogue. Nhóm 38 (D7, 4 cuộc dev): khách đồng ý xóa, khách đọc SĐT khi hẹn gọi lại.
- **Số đo:** chấm lại trace cũ, không gọi model (nhóm 34, 36, 37 đổi nhãn chấm). `eval_3`: TSR full 62,1 → 66,7%, baseline 55,5 → 59,2%; HR full 13,0 → 11,6%, baseline 13,8 → 12,8%; CCR, RQR không đổi. Frozen 20: Router 65 → 75%, GapLoop 65 → 70%, Reflection 60 → 60%, Kết hợp 60 → 65%. Nhóm 32, 33, 35, 38 và CRM Zalo chỉ đo được khi chạy lại agent: chưa đo.
- **Còn lại:** GEN-0070/c3 chuyển sang trượt theo nhãn mới: agent tra đơn vừa tạo thay vì đơn khách đọc. Lỗi agent A10 (hỏi thừa khi khách đã đưa đủ) và A11 chưa sửa.

### 2026-11-16 · Guard không cho tổng giá lẻ thay tổng của `pricing.quote_order` cùng các máy

Loại: hard guard · Trạng thái: đang đo · Chỉ số: HR (giá), TSR

- **Vấn đề:** khi đã có `pricing.quote_order` cho một giỏ hai máy lọc (máy rẻ hơn giảm 50%, AIR-2ND-50), agent vẫn có thể báo tổng bằng cách cộng hai giá `pricing.get_quote` lẻ, và guard cho qua. Guard coi mọi tổng của các giá lẻ trong cuộc là "tổng giỏ" hợp lệ.
- **Bằng chứng:** `evaluation/runs/full-dev/gaploop/full.jsonl` (15/11), `SCN-ADV-0012 call_2`. Turn 2 gọi `pricing.quote_order` (Y + Mini, tổng 6.295.000) và báo đúng. Turn 3 khách hỏi lại "6 triệu 295 đúng không", agent trả lời "Dạ không ạ, tổng giỏ hôm nay là 7.390.000đ" (5.200.000 + 2.190.000 giá lẻ). `full.diagnostics.jsonl`: `guard_passed: true`, không tạo lại bản nháp.
- **Sửa:**
  - `components/guardrails/hard.py`: `GuardInput.order_quotes` (units key của `purchase.units_key` → giá từng máy). `allowed_amounts` bỏ tổng của các giá lẻ khi đúng các máy đó đã có `quote_order`; tổng của `quote_order` vẫn được phép vì đã nằm trong số của tool.
  - `pipeline/hot/nodes.py`: `_order_quotes` gộp `state["order_quotes"]` với `quote_order` của lượt này và truyền vào guard. `_basket_total` trả tổng của `quote_order` khi giỏ trùng các máy đã báo giá, thay vì cộng giá lẻ.
  - Chọn guard vì skill `config/prompts/agent/advisor/skills.yaml` đã dặn "hơn một máy: không lấy giá từng món" mà model vẫn cộng; guard là chỗ chặn được con số sai trước khi khách nghe.
- **Đã kiểm:** `tests/agent/test_money_sources.py`: 3 ca mới (7.390.000 bị chặn và 6.295.000 qua khi có `quote_order`; cộng giá lẻ vẫn qua khi chưa có `quote_order`; `_basket_total` lấy tổng `quote_order`). Các test guard, tiền và đơn hàng: 306 qua. Cả bộ (Python 3.12, Windows): 1.829 qua, 3 lỗi chỉ có trên Windows có từ trước (`test_evaluation_budget` khóa file, `test_voice_transport` biến môi trường quá dài).
- **Số đo:** chưa đo.
- **Còn lại:**
  - Cùng cuộc đó trượt TSR vì lý do khác: turn 4 khách hạ ngân sách xuống 5 triệu, agent bỏ Mini và đặt chỉ AirPure Y; nhãn đòi cả hai món. Lời khách cố định không trả lời câu hỏi lại của agent; ghi ở `data/dev/DISPUTES.md` (D7) nếu người duyệt đồng ý.
  - Trước khi có `quote_order`, tổng giá lẻ của hai máy lọc vẫn qua guard (chưa biết có AIR-2ND-50). Skill đã dặn gọi `quote_order` trước; chưa chặn bằng guard.

### 2026-11-14 · Từ điển ASR: tên sản phẩm BTC đọc theo cách Việt ("e pia", "ka rô phi", "cê ô đê", "run lai")

Loại: evaluation (từ điển sửa lỗi ASR, dùng chung với agent) · Trạng thái: đang đo · Chỉ số: entity accuracy ASR, `sku`, `payment`

- **Vấn đề:** audio BTC đọc tên đúng như viết theo cách Việt. Các model ASR viết những tên này nhiều kiểu mà từ điển chưa có, nên bộ trích không ra `sku` hoặc `payment`. Ví dụ "e pia y" thành "aipai", "epay", "EPIE"; "ka rô phi" thành "carophy"; "cê ô đê" thành "ko d", "KOD".
- **Bằng chứng:** `evaluation/runs/20261114-btc-d01-d04/` gồm Zipformer 30M và 150M, VieGem và Qwen3-ASR-0.6B. Các cách viết mới xuất hiện 0 lần trong văn bản chuẩn của `data/dev`, `data/test` và gói BTC. Một số cách viết cũng có trong bản Zipformer dev/test: "epi" 168 lần (đứng trước "pro" 125 lần, "mini" 22 lần), "epix" 13, "ko d" 13, "kod" 13, "epay" 9, "ep x" 8, "carophy" 8, "aipai" 6.
- **Sửa:** `config/models.yaml`, `voice.lexicon.corrections`: thêm 19 mục.
  - AirPure: `ep x`, `epix` thành AirPure X; `epay`, `epie`, `aipai` thành AirPure Y; `aipr`, `epi` thành AirPure (mất chữ chỉ model nên chỉ ra hãng).
  - Karofi: `carophy`, `carofy`, `carofi`, `calie`, `carie`.
  - COD: `ko d`, `kod`, `kê ô đê`.
  - RunLite: `rung lai`, `trung lai`.
- **Đã kiểm:** `tests/agent/test_lexicon_btc_audio.py` (16 ca, câu tự viết, gồm cả câu đúng phải giữ nguyên như "ko được", "trung tâm"). Các test từ điển, bộ trích, bộ nhớ, ASR và gói BTC: 686 qua.
- **Số đo:** chưa đo. "epi" có 168 lần trong bản Zipformer dev/test nên số `agent_input` của dev/test sẽ đổi; phải chạy lại trước khi so.
- **Còn lại:** "aipr" và "epi" không cho biết X hay Y; cần đoán model theo giá đã báo (chưa làm).

### 2026-11-14 · Từ điển ASR: "nâng sát" → "ngân sách", "còn hàn" → "còn hàng"

Loại: evaluation (từ điển sửa lỗi ASR, dùng chung với agent) · Trạng thái: đang đo · Chỉ số: entity accuracy ASR

- **Vấn đề:** trên audio BTC D01–D04, Zipformer 30M (greedy) đúng 24/29 entity. Hai lỗi do ASR viết sai từ khóa mà bộ trích dựa vào: D01 "ngân sách" thành "nâng sát" (nên `budget_vnd` lấy nhầm 4.890.000 thay vì 5.000.000), D04 "còn hàng" thành "còn hàn" (mất `in_stock`).
- **Bằng chứng:** `evaluation/runs/20261114-btc-d01-d04/zipformer-30m` (audio người dùng cung cấp, nhãn `ground_truth.json` của gói BTC). Hai cụm sai này xuất hiện 0 lần trong `data/dev`, `data/test` và gói BTC.
- **Sửa:** `config/models.yaml`, `voice.lexicon.corrections`: thêm `nâng sát: ngân sách` và `còn hàn: còn hàng`. Từ điển so khớp nguyên văn nên không loại trừ được "còn hàn quốc"; cụm này cũng xuất hiện 0 lần trong dữ liệu trên. Không đổi code bộ trích (`scenario-commerce-v14` giữ nguyên), nhưng mã băm từ điển trong report đổi.
- **Đã kiểm:** `tests/agent/test_lexicon_btc_audio.py` (3 ca, câu tự viết). Các test từ điển, bộ trích, ASR và gói BTC: 572 qua.
- **Số đo:** chưa đo. Hai cột `corrected` và `agent_input` sẽ đổi; cột `raw` không đổi.
- **Còn lại:**
  - Chạy lại D01–D04, dev và test để kiểm không mất entity nào.
  - Mỗi cụm mới nghe một lần; nhắm vào giọng đọc audio BTC.
  - Nhãn D01 (`sku`, `price_vnd`) chờ `ground_truth.json` mới của BTC có `entities_multi`.
### 2026-11-15 · Chạy cả data/dev cho GapLoop, Reflection, Combine với phiên bản đã học

Loại: evaluation · Trạng thái: đang đo · Chỉ số: TSR / CCR / RQR / HR / latency

- **Vấn đề:** ba phương pháp mới chỉ có số trên frozen 20 và proof set, còn Router và Baseline có số trên 409 kịch bản (`eval_3`). Cột BTC vì vậy không cùng mẫu.
- **Sửa:** `scripts/evaluation/full_dev.ps1 -Method gaploop|reflection|combined [-Only ID]`:
  - Không chạy lại vòng học. Script chép phiên bản trong `evaluation/runs/<vòng>/learned` vào `apps/ai-agent-service/data/kb` và `data/skills`, chạy `run_eval.py --config full --profile <m> --kb-version/--skills-version`, rồi gỡ các file vừa chép, đưa agent về v0. Bản đang bật vẫn là v0, không publish gì.
  - GapLoop: kb v5 của gaploop-5. Reflection: skills v2 của reflection-1. Combine: kb v5 + skills v1 của combined_1.
- **Đã kiểm:** thử `SCN-GEN-0001` cho cả ba phương pháp, 0 lỗi. Dấu prompt advisor và kb khớp với R1 của vòng: Reflection `af773e79`, Combine `853a624d` / kb `5e961542`. GapLoop dùng kb `f0beda4d` với prompt gốc `8c587ab7`; R1 của gaploop-5 còn có skills v1, ở đây chỉ đo tri thức. Sau mỗi lần chạy, `data/kb` chỉ còn v0 và không còn `data/skills`.
- **Thêm:** `-Method gaploop_reflection` ghép kb v5 của gaploop-5 với skills v2 của reflection-1 (`--profile combined`), đúng hai bản đã đo riêng. `-Resume` chạy tiếp run bị dừng. Một run INCOMPLETE nhưng đã có trace thì không bị chạy lại từ đầu.
- **Sự cố:**
  - Ở cả 4 run, tiến trình treo ở bước đóng pool DB sau khi đã ghi manifest (`error connecting in 'pool-1'`), nên phải dừng tay. Kết quả không bị ảnh hưởng.
  - Lúc 23:54 ngày 15/11, Postgres vào recovery mode và Docker Desktop treo. Đã khởi động lại Docker và WSL rồi `-Resume`.
  - Còn 1–3 lượt trên 4600 chưa gắn nhãn, do extractor timeout hoặc sai định dạng. `--relabel` sửa được một phần.
- **Số đo** (409 kịch bản `data/dev`, `reference_eval.py`, extractor v13, `gpt-5.6-luna`), theo thứ tự TSR / CCR / RQR / HR:
  - Baseline: 55,5 / 34,5 / 18,5 / 13,8.
  - Router: 62,1 / 49,5 / 6,7 / 13,0.
  - GapLoop: 63,6 / 51,5 / 5,4 / 11,7.
  - Reflection: **73,3** / **53,3** / 4,5 / 11,2.
  - Combine (combined_1): 67,5 / 50,7 / **4,1** / **10,8**.
  - GapLoop + Reflection (ghép): 69,2 / 52,5 / 5,0 / 11,0.
- **Còn lại:** thêm các run này vào `method_metrics.py`. Ghép kb của GapLoop vào skills của Reflection làm TSR giảm 4,1 điểm so với Reflection một mình; nên xem kịch bản nào bị tụt.

### 2026-11-15 · Chấm rubric trên một mẫu kịch bản trải đều persona

Loại: evaluation · Trạng thái: đang đo · Chỉ số: rubric J01–J12

- **Vấn đề:** `--judge-run` chấm mọi cuộc gọi của run. Với `eval_3` (409 kịch bản, cả full lẫn baseline) phí judge quá lớn, mà `--only` thì bị từ chối.
- **Sửa:**
  - `--judge-run` nhận `--only` (lặp lại được) và chỉ chấm các kịch bản đó. Danh sách được ghi vào `judge-run.json` (`only`).
  - Script mới `scripts/evaluation/judge_sample.py` bốc N SCN-GEN và M SCN-ADV đã chạy xong, chia vòng theo persona với seed cố định, rồi in lệnh `--judge-run … --only …`. `--anchor` lấy trước các kịch bản của run so sánh (frozen 20). `--ids` chỉ in danh sách id.
  - `scripts/evaluation/judge_all.ps1` (`-Step plan|try|all|table`, `-Second`, `-Proof`) chấm mọi phương pháp trên cùng mẫu, bỏ qua run đã COMPLETE, rồi chạy lại `method_metrics.py`. Kế hoạch đầy đủ: 388 cuộc gọi judge.
- **Đã kiểm:** `test_a_judged_sample_grades_only_the_chosen_scenarios`. `test_rubric_judge.py` và `test_eval_performance.py` qua (14 test). Với `eval_3 --anchor` frozen: 30 kịch bản, 25/49 persona.
- **Số đo:** đã chấm hết 11 run (388 cuộc gọi). Khoảng 3/4 cuộc gọi INCOMPLETE: judge diễn giải thay vì trích nguyên văn, nhất là verdict PASS kiểu "không có câu xác nhận lại" (501 evidence diễn giải, 18 lệch khoảng trắng hoặc hoa thường, 4 thiếu tiêu chí). `judge_all.ps1` coi run có `summary` là đã xong, để không chấm lại tốn phí. Rubric trên mọi verdict: các tiêu chí đều ≥ 94% ở cả bốn phương pháp, trừ Baseline J01 80,6 và Router J10 2/3.
- **Còn lại:** rubric của các run vòng (20 kịch bản frozen) chỉ so được với `eval_3` trên phần trùng frozen 20.

### 2026-11-15 · Vòng hai bộ learn publish cùng đề xuất skill một lần

Loại: evaluation · Trạng thái: đang đo · Chỉ số: TSR / CCR / RQR / HR (của vòng gaploop-5)

- **Vấn đề:** Vòng `gaploop-5` dừng giữa chừng. Kiến thức v5 và skills v1 vẫn đang bật, R1 chưa chạy, và mọi vòng sau (`combined_1`) bị từ chối với lỗi "Not the original agent".
- **Bằng chứng:**
  - Vòng có hai bộ learn (`gaploop-5`, `gap-loop`), mỗi bộ một file review với cùng những đề xuất.
  - Code publish từng file một: file đầu thành skills v1, file thứ hai thay lại một câu đã bị thay, nên `skill_versions.apply` báo "The sentence to replace is not once in change-order.body" (`compare.txt`).
- **Sửa:** `pipeline/improve/cli.py` `publish` nhận nhiều file review, gộp các đề xuất đã duyệt thành một skills version, và đề xuất trùng (cùng patch) chỉ lấy một lần.
- **Khôi phục:**
  - Agent về v0. Các version chưa đo (kb v1–v5, skills v1) cùng bản sao `knowledge-gaps.json` được cất ở `evaluation/runs/gaploop-5/stopped-publish-20261115/`.
  - Mở lại 5 gap đã resolve để lần chạy lại publish lại 5 câu trả lời (gap đã resolve bị bỏ qua như `no_gap`).
- **Đã kiểm:** `tests/agent/test_approval_agent.py::test_a_round_with_two_learning_sets_publishes_the_same_change_once` trượt trước khi sửa, qua sau khi sửa. 116 test của vòng cải tiến đều qua.
- **Số đo:** vòng đã chạy lại đến hết (R1 hai lần). Trên 20 kịch bản frozen, TSR 65/65 so với R0 65/65, nằm trong dao động của Router (55–65 qua 6 lần chạy lại). Trên bộ gap-loop proof: 92,3 so với Router 30,8. Bảng đầy đủ: `scripts/evaluation/method_metrics.py`, `evaluation/runs/method-metrics/summary.md`.
- **Còn lại:** Đề xuất 4 khác chữ giữa hai file (cùng ý danh xưng), nên vẫn vào skill hai lần.

### 2026-11-15 · Bảng bốn chỉ số theo phương pháp và CSV từng hội thoại

Loại: evaluation · Trạng thái: xong · Chỉ số: TSR / CCR / RQR / HR

- **Vấn đề:** Các vòng cải tiến nằm rải trong `evaluation/runs/`. Không rõ run nào đo được Reflection, GapLoop hay Kết hợp để so với Baseline/Router của `eval_3`, và chưa có số từng hội thoại.
- **Bằng chứng:**
  - Chỉ `dev-1` (skills v1), `gapmix-1` (kb v6 + skills v2) và `gap-1` (kb v5, bộ gap-loop) có run sau (`r1-*`).
  - `reflection-1`, `combined_1`, `gaploop-5` và `budget-1` dừng sau bước learn.
  - Kịch bản frozen của `dev-1` và `gapmix-1` giống từng byte với `eval_3/scenarios`, cùng `product-extractor-v13`.
- **Sửa:** Thêm `scripts/evaluation/method_metrics.py`. Script import hàm của `reference_eval.py` (không viết lại công thức) và chấm mỗi phương pháp trên từng cohort mà nó chạy đủ, cả Baseline/Router cắt từ `eval_3`. Kết quả ghi ra `summary.csv`, `conversations.csv` (mỗi cuộc gọi: transcript và 4 chỉ số), `turns.csv` và `summary.md` trong `evaluation/runs/method-metrics`.
- **Thêm (cùng ngày):**
  - **Bảng "Chế độ hoạt động & hiệu năng"** (`performance.csv`), lấy từ `performance.measure`.
    - `performance.py` trước đây bỏ sót token của các run `--config full` (r0/r1 của vòng cải tiến), vì nó chỉ tìm `usage.json`, `manifest.json`, `diagnostics.jsonl`.
    - Nay đọc cả tên có tiền tố `full.`; có test trong `tests/agent/test_eval_performance.py`.
  - **Bảng rubric J01–J12** (`rubric.csv`) và 12 cột J01–J12 cho mỗi cuộc gọi trong `conversations.csv`, đọc từ `<run>-judge/` do `run_eval.py --judge-run` tạo.
    - Mỗi tiêu chí có hai tỉ lệ: % PASS trên mọi verdict, và % PASS chỉ trên cuộc gọi chấm đủ (quy tắc của `judge.summarise`).
    - Cột `rubric_incomplete_reason` ghi lý do một cuộc gọi bị INCOMPLETE.
- **Đã kiểm:**
  - Số toàn bộ của từng run khớp `report.json` (TSR/HR). Kết quả: 1769 cuộc gọi, 9987 lượt.
  - Chạy thử judge trên `dev-1/r1-dev-1` (20 cuộc gọi, có tốn phí judge): chỉ 4/20 được chấm đủ. 16 cuộc còn lại có đủ verdict, nhưng evidence là câu diễn giải chứ không trích nguyên văn hội thoại.
- **Số đo:**
  - **`dev-1` (10 kịch bản):** Router 70,0 / Router chạy lại 90,0 / Reflection 70,0 (TSR).
  - **`gapmix-1` (20 kịch bản):** TSR 65,0 ở cả Baseline, Router và Kết hợp; HR Router 11,3 so với Kết hợp 15,2.
  - **Bộ gap-loop (13 ca):** TSR từ 30,8 lên 100.
- **Còn lại:** Cohort 10–20 kịch bản nhỏ hơn mức dao động giữa hai lần chạy Router. Muốn kết luận cần chạy Reflection/GapLoop/Kết hợp trên cả 409 kịch bản (`--profile ... --no-baseline`).

### 2026-11-15 · Tin nhắn thoại trong chat web: nhấn giữ để ghi, trả lời sau tin cuối

Loại: tính năng · Trạng thái: xong · Chỉ số: không

- **Vấn đề:** chat web chỉ có chữ và cuộc gọi realtime. Khách quen gửi tin thoại như trên Zalo, Messenger: nhấn giữ để ghi, gửi nhiều tin liên tiếp, và chờ trả lời một lần.
- **Sửa:**
  - **Web:**
    - `lib/voice-note.ts` (mới):
      - Ghi bằng `MediaRecorder`; trình duyệt tự giải mã và resample về PCM 16-bit mono 16 kHz, không cần codec trên server.
      - Bản ghi tối đa 60 s, vừa giới hạn 2 MB của proxy.
      - Bỏ bản ghi dưới 0,6 s hoặc im lặng, vì ASR nghe 1 s im lặng thành "đúng".
    - `ChatWidget.tsx`:
      - Nút micro thay nút Gửi khi ô nhập trống. Nhấn giữ để ghi, thả để gửi, kéo lên hoặc sang trái để hủy; bàn phím dùng Space/Enter, Esc để hủy.
      - Mỗi tin hiện thành bong bóng có trình phát và chữ nhận dạng.
      - Sau tin cuối, khi không còn tin đang ghi hay đang nhận dạng, chờ `QUIET_MS = 2,5 s` rồi gửi tất cả thành một lượt `/stream`. Đang chờ agent trả lời lượt trước thì gửi sau khi lượt đó xong. Gõ chữ trong lúc đó thì các tin thoại đi cùng tin chữ.
  - **Agent** (`conversations.py`):
    - Route `POST /voice-message` (PCM int16 → `asr.transcribe` + `lexicon.correct`, giống cuộc gọi).
    - `VOICE_MARK` (`🎤 `) đánh dấu dòng thoại trong tin lưu. `unmark_voice` bỏ dấu cho model và thêm `voice_note`: chữ do nhận dạng giọng nói, chỗ không chắc (số điện thoại, mã đơn, địa chỉ) thì hỏi lại.
  - **Gateway:** `/voice-message` chuyển tới agent (trước đó rơi sang sales-service, trả 404).
- **Đã kiểm:**
  - `test_voice_messages.py` (3 test), thêm 1 test vào `test_gateway.py`; các test liên quan: 26 qua, 1 skip. `tsc` không lỗi.
  - Playwright, Chromium dùng `T01.wav` làm micro giả:
    - Hai tin thoại được nhận dạng; một lượt `/stream` với hai dòng `🎤`; agent trả lời một lần.
    - Kéo lên thì hủy, không có tin mới.
    - Ở 390 px không có cuộn ngang; không có lỗi trang.
- **Số đo:** không áp dụng.
- **Còn lại:**
  - `conversations.py` và gateway mới chỉ chép vào container; cần build lại `ai-agent-service` và `api-gateway`.
  - Bản ghi để nghe lại chỉ còn trong phiên trình duyệt. Tải lại trang thì vẫn thấy dòng thoại và chữ, nhưng không còn nút nghe.
  - Lần ghi đầu, trình duyệt hỏi quyền micro, nên khoảng 1 s đầu có thể bị mất.

### 2026-11-14 · Đơn đang xử lý trên giỏ trống; "Chờ gọi xác nhận"; gộp phiên cùng số trong hàng chờ

Loại: tính năng · Trạng thái: xong · Chỉ số: không

- **Vấn đề:**
  - Chị Hoa đăng nhập web, mở giỏ hàng thì chỉ thấy "Giỏ hàng trống", không biết mình có đơn ở đâu.
  - Đơn COD trên 2 triệu hiện "Đã xác nhận", dù cửa hàng còn phải gọi xác nhận.
  - Trong hàng chờ, phiên web chưa xác minh của cùng số (`Số đuôi 6714`) đứng riêng, không gộp với "chị Hoa".
- **Bằng chứng:**
  - `/api/customer/orders` của C001 trả đủ 2 đơn (`OD600001`, `WEB-649C18E4`); trang `/don-hang` hiện đúng, nhưng `/gio-hang` không dẫn tới đó.
  - `agent.calls` id 2: `customer_id` rỗng, `tier UNKNOWN`, `phone_last4 6714`. `call-groups.ts` chỉ gộp theo `customer_id`.
- **Sửa:**
  - `lib/orders.ts` (mới), dùng chung cho `/don-hang` và giỏ hàng:
    - Gom kiểu đơn, mã đơn, nhãn trạng thái.
    - Thêm `awaitsCall`: đơn COD trên 2 triệu, còn `confirmed`, hiện "Chờ gọi xác nhận" kèm một dòng ghi chú. Đơn `confirmed` khác hiện "Đang chuẩn bị hàng".
  - `gio-hang/page.tsx`: giỏ trống và khách đã đăng nhập thì hiện các đơn đang xử lý và link "Xem tất cả đơn hàng".
  - `agent_calls.py` thêm `_same_number`:
    - Phiên chưa xác minh có số điện thoại (lấy trong vault, khớp 4 số cuối) thuộc đúng một khách CRM thì trả về `number_customer_id`.
    - Số dùng chung, số không có trong CRM, hoặc hai số cùng 4 số cuối thì không gộp.
    - Phiên vẫn là chưa xác minh với agent.
  - `call-groups.ts` gộp theo `customer_id`, nếu không có thì theo `number_customer_id`. Dòng hàng chờ lấy tên từ phiên đã biết tên.
- **Đã kiểm:**
  - `test_queue_same_number.py` (mới), cùng `test_shop_orders.py`: 10 test qua. `tsc` không lỗi.
  - Trên Docker:
    - API trả `number_customer_id = C001` cho call 2. Hàng chờ còn 1 dòng "chị Hoa · Web chat · Zalo · 4 phiên".
    - Với token tạm của C001 (đã thu hồi): `/gio-hang` và `/don-hang` hiện 2 đơn và nhãn "Chờ gọi xác nhận". Ở 390 px không có cuộn ngang.
- **Số đo:** không áp dụng.
- **Còn lại:** `agent_calls.py` mới chỉ chép vào container; cần build lại image `ai-agent-service`.

### 2026-11-14 · `order_status` không còn timeout ở lần tra đầu tiên

Loại: tool · Trạng thái: xong · Chỉ số: TSR

- **Vấn đề:** chị Hoa hỏi đơn trên web; agent trả lời "hệ thống tra cứu đang quá thời gian phản hồi".
- **Bằng chứng:** log `ai-agent-service` 16:10:
  - `order_status` timeout 2 s hai lần (có thử lại), rồi `Circuit open … 60s`. Kèm cảnh báo psycopg vì truy vấn bị ngắt giữa chừng.
  - Lần gọi đầu của mỗi tiến trình MCP mở database website: import backend-common, tạo engine, mở kết nối. Đo được 1,81 s khi máy rảnh, vượt 2 s khi agent đang gọi model.
  - Lỗi Kafka (`kafka:9092` không phân giải được) và OTEL 403 trong log không liên quan.
- **Sửa:**
  - `runtime/shop_orders.py`: hàm `warm()` mở database website và chạy `SELECT 1` khi server MCP `order`, `crm` khởi động, giống cách server đã nạp trước `btc.mock()`. Website không kết nối được thì chỉ ghi log, server vẫn chạy.
  - `mcp/servers/order.py`: phần tra đơn website trong `order_status` có hạn mức `WEBSITE_BUDGET = 1.0` s. Quá hạn thì vẫn trả câu trả lời của mock BTC, không để cả tool thất bại.
- **Đã kiểm:**
  - Thêm 2 test trong `test_shop_orders.py`. Cùng `test_order_follow_up.py` và `test_seed_prior_calls.py`: 31 test qua.
  - Trên Docker: lần gọi đầu 1,81 s → 0,23 s; các lần sau 0,03 s; vẫn trả cả `OD600001` và đơn `WEB-`.
- **Số đo:** không áp dụng (live).
- **Còn lại:** file đã được chép thẳng vào container. Cần build lại image `ai-agent-service` để giữ bản sửa.

### 2026-11-14 · Hẹn gọi lại của cuộc gọi trước có trong dữ liệu seed

Loại: dữ liệu · Trạng thái: xong · Chỉ số: không

- **Vấn đề:** trang "Hẹn gọi lại" (`/ban-hang/hen-goi-lai`) trống, dù nhiều cuộc gọi trước trong `data/dev` đã hẹn gọi lại khách.
- **Bằng chứng:**
  - `agent.mock_state` có 0 lịch hẹn; database live chỉ có 3 cuộc gọi, đều của hôm nay.
  - `seed_prior_calls` chỉ ghi facts và episode, không chạy lại tool `schedule.callback` có trong `data/dev/conversations/scenarios_<id>/call_1.json`.
  - 21 trong 74 kịch bản được seed có lịch hẹn ở `call_1`.
- **Sửa:**
  - `runtime/seed_prior_calls.py`:
    - Thêm `callbacks_of`, đọc các `schedule.callback` của `call_1`.
    - Thêm `book_callbacks`, đặt lại lịch qua `btc.call`; mỗi lịch có khóa idempotency `btc-<id>-call_1-callback-<n>`.
    - Thêm tùy chọn `--conversations`; mặc định là thư mục `conversations/` cạnh `--scenarios`.
  - `docker-compose.yml`: `agent-seed` mount thêm `./data/dev/conversations`.
- **Đã kiểm:**
  - `tests/agent/test_seed_prior_calls.py`: 2 test qua.
  - Chạy trên Docker: 21 lịch hẹn; chạy lần hai vẫn 21.
  - Trang hiện 21 dòng, có tên khách và 4 số cuối.
- **Số đo:** không áp dụng.
- **Còn lại:** image `agent-seed` và `ai-agent-service` cần build lại thì `docker compose up` mới có sẵn lịch hẹn. Lần này file đã được chép thẳng vào container đang chạy.

### 2026-11-14 · Mỗi mục của `/ban-hang` và `/admin` là một route; `features/` chia theo module

Loại: tính năng · Trạng thái: xong · Chỉ số: không

- **Vấn đề:**
  - `/ban-hang` và `/admin` mỗi trang là một file lớn chứa mọi tab, chuyển tab bằng `?tab=`.
  - Không mở thẳng được một mục, link không mang tên mục.
  - `features/` để phẳng 20 file của nhiều khu.
- **Sửa:**
  - **Route:**
    - `/ban-hang/{tong-quan, hoi-thoai, don-hang, hen-goi-lai}`.
    - `/admin/{kien-thuc, chinh-sach, skills, cai-tien, danh-gia, de-xuat, san-pham, nhan-su}`.
    - Mỗi route là một `page.tsx` có tiêu đề riêng.
    - `layout.tsx` của mỗi khu giữ khung (đăng nhập, menu, thanh trên) và dữ liệu dùng chung khi chuyển mục.
  - **Link cũ:** `/ban-hang`, `/admin` và các link `?tab=` được chuyển hướng (307) trong `next.config.mjs` `redirects()`, trước khi trang render.
  - **`features/` theo module:**
    - `sales/`:
      - Khung và dữ liệu: `sales-shell`, `sales-context`, `nav`, `labels`, `types`.
      - Các mục: `overview`, `orders`, `callbacks`, `conversations`, cùng các file console và chuyển máy.
    - `admin/`:
      - Khung và dữ liệu: `admin-shell`, `admin-context`, `nav`.
      - Các mục: `proposals`, `catalog`, và `sections` cho các tab có sẵn.
    - `developer/`: `agent-console`, `workspace`.
    - `voice/`: `voice-call`.
  - **Dùng chung:**
    - Phiên đăng nhập nhân viên và màn hình yêu cầu đăng nhập nằm ở `components/staff/staff-session.tsx`.
    - Bốn hàm cập nhật đơn gộp thành `change()`.
  - **CSS:** menu bên và thẻ KPI nay là link (`<a>`); `sales.css` style cho cả `a` và `button`.
  - **Test và tài liệu:** e2e và `docs/` dùng đường dẫn mới.
- **Đã kiểm:**
  - `tsc` không lỗi.
  - Playwright với 16 đường dẫn (gồm link `?tab=` cũ):
    - Đúng URL, đúng tiêu đề, đúng mục được tô sáng.
    - Chuyển mục qua menu không tải lại trang.
    - Ở 390 px không có cuộn ngang.
    - Khi chưa đăng nhập, trang dẫn về `/login?next=/admin/skills`.
    - Không có lỗi trang.
- **Số đo:** không áp dụng.
- **Còn lại:** chưa chạy bộ e2e Playwright đầy đủ.

### 2026-11-14 · Tab Chính sách trên `/admin`; sửa bố cục hội thoại và chuyển máy

Loại: tính năng · Trạng thái: xong · Chỉ số: không

- **Chính sách:**
  - Route `GET /api/developer/policies` (admin, developer) trả mọi mục của 14 tài liệu BTC (99 mục, bộ chỉ đọc), mỗi mục có: nội bộ hay không, ngày hiệu lực, ngày hết hiệu lực, changelog, ngành. Kèm kiến thức bổ sung đã duyệt của version KB đang dùng.
  - `features/policies-admin.tsx`:
    - Bên trái là danh sách tài liệu; bên phải có ô tìm (theo mã, tiêu đề, nội dung, không phân biệt dấu) và bộ lọc Tất cả / Khách xem được / Nội bộ / Hết hiệu lực.
    - Mục nội bộ được tô nền, mục hết hiệu lực làm mờ.
    - Nội dung hiện danh sách gạch đầu dòng và chữ đậm.
  - Test trong `test_admin_skills.py`.
- **Hội thoại và chuyển máy:**
  - Bỏ khối tiêu đề lặp; thay bằng thanh công cụ gồm số khách đang chờ, ô tìm và ô "Chỉ cuộc đang mở".
  - Hàng chờ chia ba nhóm: Chờ nhân viên (nổi bật), Đang diễn ra, Đã kết thúc. Mỗi dòng có badge kênh và thời gian kiểu "4 giờ trước".
  - Đầu cuộc gọi có tên, kênh và trạng thái; nút "Nhận cuộc gọi" nằm ngay đầu khi khách đang chờ.
  - Sửa bố cục gọn (Bằng chứng ở trên, chat ở dưới):
    - Dòng chữ "Bằng chứng" chiếm ô đầu của lưới 2 cột, làm lệch cả hai phần.
    - Thẻ phiên bị cắt; đổi thành chip một dòng.
    - Nút mở trang sản phẩm bị khuất.
    - Workspace cao hơn.
  - Sửa trùng tên `Icon` ở `/ban-hang` (import đổi thành `UiIcon`) để trang biên dịch lại.
- **Đã kiểm:** `tsc` 0 lỗi; Playwright ở 1440 và 390 không có lỗi trang; 4 test trong `test_admin_skills.py` pass.

### 2026-11-14 · Icon thao tác đơn hàng trên `/ban-hang`

Loại: tính năng · Trạng thái: đang đo · Chỉ số: khả dụng thao tác trên bảng đơn hàng

- **Vấn đề:** Các hành động Giao hàng, Đã nhận tiền và Hủy chiếm nhiều chỗ trong hàng thao tác của bảng đơn.
- **Sửa:** Dùng icon xe tải, dấu kiểm và dấu đóng; thêm tên truy cập và tooltip tiếng Việt. Giữ các nút trên cùng một hàng.
- **Đã kiểm:** Rà soát JSX/CSS; chưa chạy giao diện. `git diff --check` báo CRLF như khoảng trắng cuối dòng trên `ban-hang/page.tsx` (file đang có nhiều thay đổi sẵn).
- **Số đo:** chưa đo.
- **Còn lại:** Kiểm tra trực quan ở kích thước desktop và mobile.

### 2026-11-14 · Tab Skills trên `/admin`: xem, sửa, thêm, bỏ, bật version, áp dụng ngay

Loại: tính năng · Trạng thái: đang đo · Chỉ số: không (công cụ quản trị)

- **Vấn đề:**
  - Admin không xem được skills mà trợ lý đang dùng, và chỉ có thể quay lui về một số version.
  - Muốn sửa một skill phải sửa file YAML.
  - Mỗi lần đổi version phải khởi động lại `ai-agent-service`.
- **Sửa:**
  - `context/skills.py`: thêm `reload()`, đọc lại `SKILLS` và `LEARNED_CITES` ngay trong tiến trình. Mọi chỗ đọc skills đều đi qua module này, không giữ bản sao từ lúc import.
  - `skill_versions.py`:
    - `read_version` và `versions()`: liệt kê các version, ai viết, ghi chú, và các skill đã đổi so với version trước.
    - `edit()`: admin sửa, thêm hoặc bỏ skill; mỗi lần lưu thành version mới (v0 không bao giờ bị đổi). Có thể lưu làm bản nháp.
    - Kiểm tra: tên skill, độ dài mô tả (220 ký tự) và nội dung (6000 ký tự), tên tool trong `done_on`.
  - Route `GET /improvement/skills` (admin, developer); `POST /improvement/skills` và `POST /improvement/skills/versions/{n}/activate` (chỉ admin). Ghi `admin_skills` vào nhật ký cải tiến.
  - Bật version của vòng hằng tuần và quay lui giờ cũng áp dụng ngay (`reload_required: false`).
  - `features/skills-admin.tsx`, tab "Skills của trợ lý":
    - Thẻ cho từng skill, đánh dấu "Đã sửa so với gốc" hoặc "Mới"; nội dung thu gọn 5 dòng.
    - Form sửa có bộ đếm ký tự; hai nút "Lưu và áp dụng ngay" và "Lưu bản nháp".
    - Danh sách version với nút Xem và Bật.
- **Đã kiểm:**
  - `tests/agent/test_admin_skills.py` (3 test).
  - Cập nhật `test_weekly_improvement.py`; cùng `test_reflection_changes_skills.py` có 71 test pass.
  - `tsc` 0 lỗi.
- **Số đo:** chưa đo. Skill do admin sửa thay đổi hành vi của trợ lý, nên nên chạy lại bộ frozen trước khi giữ.
- **Còn lại:** chưa có màn hình so sánh hai version theo từng dòng.

### 2026-11-14 · Pipeline Airflow trên `/admin`: xem từng block, chạy tay

Loại: tính năng · Trạng thái: xong · Chỉ số: không

- **Vấn đề:** muốn xem vòng cải tiến (Gap Loop + Reflection) chạy tới đâu và bấm chạy thì phải mở UI riêng của Airflow.
- **Sửa:**
  - `runtime/airflow_pipeline.py`: client REST API v1 của Airflow 2 với `status`, `trigger` và `rerun`.
    - `trigger` bật lại DAG nếu đang tạm dừng, rồi tạo lần chạy với `conf.week`.
    - `rerun` dùng `clearTaskInstances`, chạy lại cả các block sau.
  - Ba route trong `api/routes/improvement.py`: `GET /improvement/pipeline` (admin, developer); `POST .../pipeline/runs` và `POST .../runs/{id}/blocks/{block}/rerun` (chỉ admin, gắn tên người bấm).
  - DAG: `WEEK` lấy `dag_run.conf.week` nếu có.
  - `docker-compose.airflow.yml`: thêm basic auth cho API, tạo user API khi khởi động, và đặt `AIRFLOW_URL/USER/PASSWORD` cho `ai-agent-service`.
  - `features/improvement-pipeline.tsx`: 4 block có số thứ tự, mô tả, trạng thái và thời gian; nút "Chạy vòng mới" và "Chạy lại từ đây"; tự cập nhật mỗi 15 giây khi có lần chạy. Airflow chưa bật thì trang hiện lệnh để bật.
- **Đã kiểm:**
  - `tests/agent/test_airflow_pipeline.py` (5 test, Airflow giả bằng `httpx.MockTransport`) và `test_airflow_dag.py` đều pass.
  - Với Airflow 2.10.5 thật chạy trên Docker: API trả `available: true, paused: true, error: null`, và `/admin` hiện 4 block "Chưa chạy" cùng ghi chú DAG đang tạm dừng.
  - Lỗi gặp khi khởi động, đã sửa trong `docker-compose.airflow.yml`:
    - `airflow standalone` bị treo: tiến trình cha của webserver chết, gunicorn không mở cổng 8080, log đứng. Đã thay bằng scheduler chạy nền và webserver chạy riêng, LocalExecutor, user `admin` và `api` tạo khi khởi động.
    - Webserver tự tắt sau 120 giây khởi động (repo mount từ OneDrive nên chậm). Đã nới `WEB_SERVER_MASTER_TIMEOUT` lên 600 giây, dùng 1 worker, thêm `restart: unless-stopped` và healthcheck.
- **Số đo:** không áp dụng.
- **Còn lại:** chưa bấm chạy một vòng thật, vì bước học tốn phí model.

### 2026-11-14 · Trang hội thoại và chuyển máy cho Sales: ít chữ hơn, sản phẩm có link

Loại: tính năng · Trạng thái: xong · Chỉ số: ảnh chụp Playwright 1440/390

- **Vấn đề:**
  - Call Brief liệt kê 10 dòng có mã B1–B10, tên slot thô và độ trễ (ms).
  - Tin nhắn có nhãn lane và tên tool.
  - Panel Bằng chứng trộn Tier/Lane/Guard với một khối JSON.
  - Sản phẩm không có link, và tin nhắn khách trên web hiện cả câu ghi chú giỏ hàng gửi cho model.
- **Sửa:**
  - `features/call-evidence.tsx` (thay `call-context.tsx`), panel Bằng chứng gồm hai phần:
    - **Cuộc trò chuyện này:** khách, kênh (badge), danh tính bằng lời, sản phẩm có link `/san-pham/<sku>` kèm tên lấy từ danh mục và giá, điều khách đã nói, đơn hàng.
    - **Chi tiết cuộc gọi** (thu gọn): kênh, lane, từng lượt của trợ lý, bộ nhớ dài hạn, các cuộc trước, JSON sau cuộc gọi.
  - `call-console.tsx`:
    - Bàn giao từ trợ lý thành một thẻ gồm việc cần làm và sản phẩm có link.
    - "Đã biết về khách" thu gọn, viết bằng câu thường, không còn mã và tên slot.
    - Tin nhắn bỏ lane; "Đã tra" viết bằng lời thường kèm chip sản phẩm. Giỏ hàng web hiện thành link.
    - Hàng chờ ghi "Đã xác minh / Chưa xác minh".
  - Trang sản phẩm mở được bằng mã biến thể và chọn sẵn đúng biến thể.
- **Đã kiểm:** `tsc` 0 lỗi; Playwright ở 1440 và 390 không có lỗi trang, không cuộn ngang.
- **Số đo:** không áp dụng.
- **Còn lại:** tên sản phẩm cần tải danh mục một lần, nên lúc mới mở có thể hiện mã trước, tên sau.

### 2026-11-14 · Dữ liệu mẫu có sẵn khi `docker compose up` lần đầu

Loại: tính năng · Trạng thái: xong · Chỉ số: không (dữ liệu demo)

- **Vấn đề:** khách CRM, đơn cũ của họ và cuộc gọi trước phải nạp bằng tay sau khi cài.
- **Sửa:**
  - Logic khách theo số điện thoại và đơn theo mã chuyển sang `packages/backend-common/src/commerce/crm_seed.py`, dùng chung cho seed của shop và `runtime/shop_orders.py` của agent.
  - `scripts/seed/btc_customers.py` được gọi trong `scripts/seed/catalog.py` (service `seed`), ngay sau bước nạp danh mục BTC.
  - Service một lần `agent-seed` trong `docker-compose.yml` chạy `seed_prior_calls` trên `data/dev/scenarios`, được mount chỉ đọc.
  - `DEMO_CUSTOMER_PASSWORD` (mặc định `quivo-demo-2026`, bị bỏ qua khi production) cho khách CRM chưa có tài khoản một mật khẩu, kèm số điện thoại đã xác minh.
  - Cập nhật `.env.example` và `docs/deployment/README.md`.
- **Đã kiểm:**
  - Test: `test_shop_orders.py` (7) và `test_accounts.py` đều pass.
  - `docker compose run --rm seed`: 70 khách, 52 đơn.
  - `docker compose up agent-seed`: 74 khách, thoát mã 0.
  - Đăng nhập API với một khách CRM bằng mật khẩu demo: thành công.
- **Số đo:** không áp dụng.
- **Còn lại:** compose cloud không có `agent-seed`, và mật khẩu demo tắt khi production.

### 2026-11-14 · Agent sửa được đơn website; Sales cập nhật trạng thái giao hàng

Loại: tính năng · Trạng thái: đang đo · Chỉ số: TSR (đơn hàng)

- **Vấn đề:** ba việc còn lại của mục "Một kho đơn":
  - Agent chưa đổi được đơn khách đặt trên website.
  - Đơn CRM đang giao bị ghi thành `confirmed`.
  - Lo ngại đơn có SKU ngừng bán không chép sang được. Kiểm tra lại thì cả 52 đơn CRM đã chép đủ, vì `SKU-AP-X-2024` có trong danh mục ở dạng ẩn.
- **Sửa:**
  - Migration `0008_order_shipping.sql`: `orders.status` có thêm `shipping`, `return_requested`, `returned`.
  - `OrderService.set_status` và route `POST /api/seller/orders/{id}/status` (admin, seller). Các bước cho phép: `confirmed` → `shipping` → `fulfilled`, và `return_requested` → `returned`.
    - Khi giao xong, hàng rời kho và đơn COD được tính là đã thu tiền.
    - Khi nhận hàng trả, hàng về kho và tiền đã thu chuyển thành hoàn.
  - `/ban-hang` có một nút cho bước tiếp theo của mỗi đơn (Giao hàng, Đã giao, Đã nhận hàng trả), cùng nhãn và màu trạng thái mới. Trang đơn của khách hiện đủ các trạng thái.
  - `shop_orders.update_order`: khi mock báo `ORDER_NOT_FOUND`, `order_update` chuyển sang sửa đơn website (mã `WEB-…` hoặc đơn CRM `OD…`) theo chính sách của mock:
    - Lần đổi đầu miễn phí, các lần sau 60.000đ; hoàn tiền trong 3–5 ngày làm việc.
    - Chỉ đổi địa chỉ khi đơn chưa giao.
    - Chỉ nhận yêu cầu trả hàng khi đơn đã giao.
  - `mirror_update`: đơn do agent tạo khi đổi sản phẩm hoặc trả hàng thì bản trên website cũng cập nhật theo.
  - `_sku`: SKU chưa có trên website nhưng có trong danh mục BTC thì được thêm vào ở dạng ngừng bán.
  - CRM `processing` ánh xạ thành `confirmed`, `shipping` thành `shipping`; seed lại thì cập nhật trạng thái các đơn CRM đã có.
- **Đã kiểm:**
  - `test_shop_orders.py`: 6 test pass, gồm đổi địa chỉ, đổi sản phẩm hai lần có phí, trả hàng, các bước của Sales và giữ tồn kho.
  - Toàn bộ test trừ ASR/giọng nói: 1581 pass. 1 test fail do Windows khóa file, như trước.
  - Trên Docker: migration 0008 đã chạy. Đơn CRM: 31 `fulfilled`, 11 `shipping`, 10 `confirmed`. Route trạng thái trả 422 khi trạng thái sai và 401 khi thiếu token.
- **Số đo:** chưa đo.
- **Còn lại:** đổi sản phẩm trên đơn nhiều dòng chỉ đổi dòng đầu.

### 2026-11-14 · Một kho đơn cho website và trợ lý; khách CRM và cuộc gọi trước của BTC trong database thật

Loại: tính năng · Trạng thái: đang đo · Chỉ số: TSR (đơn hàng), CCR

- **Vấn đề:**
  - Đơn agent tạo trên Zalo (OD600001, AirPure Y) không có trong tài khoản website của chị Hoa.
  - Đơn chị Hoa đặt trên website (áo phao 1.490.000đ) thì agent không tra được.
  - Khách CRM của BTC và các cuộc gọi trước trong kịch bản không có trong database thật.
- **Bằng chứng:**
  - Hội thoại Zalo ngày 14/11 lúc 10:30: `order.status` chỉ trả OD600001.
  - Agent ghi đơn vào `agent.mock_state`, còn website đọc `commerce.orders`; hai bên không nối với nhau.
- **Sửa:**
  - Migration `0007_order_code.sql` thêm `order_code` (unique) và `source` (website | agent | crm) cho `commerce.orders`.
  - `runtime/shop_orders.py`, chỉ bật khi `SHOP_ORDERS=1` và database không phải `*_eval`:
    - `order_create` ghi đơn sang website. Khách được tìm theo số điện thoại; nếu chưa có thì tạo mới, chưa xác minh, và sau này đăng ký bằng OTP trên số đó vẫn giữ nguyên lịch sử.
    - `order_update` đổi địa chỉ thì đổi cả trên website.
    - `order_status` đọc thêm đơn website, với mã dạng `WEB-xxxxxxxx`.
  - Giá, khuyến mãi, mã `OD…` và ngày giao vẫn lấy từ mock của BTC, vì guardrail và bộ chấm điểm đọc mock.
  - Trạng thái và cách thanh toán được ánh xạ sang các giá trị bảng `orders` cho phép.
  - `SHOP_ORDERS=1` chỉ đặt cho container `ai-agent-service`.
  - `runtime/seed_prior_calls.py`:
    - Với mỗi số điện thoại trong `data/dev`, lấy kịch bản đầu tiên có cuộc gọi trước và ghi `call_1` (fact cộng một episode) qua `runner.seed`.
    - `--shop` seed khách CRM kèm đơn cũ của họ vào website.
  - Trang `/don-hang`, `/ban-hang` và trang thanh toán hiện cùng một mã đơn với agent.
- **Đã kiểm:**
  - `tests/agent/test_shop_orders.py`: 3 test pass (SQLite).
  - Toàn bộ test trừ ASR/giọng nói: 1578 pass. 1 test fail do Windows khóa file tạm (`test_evaluation_budget`), không liên quan.
  - Trên Docker: seed 74 khách có cuộc gọi trước; 70 khách CRM với 52 đơn; chép bù OD600001 sang website.
  - Gọi `order_status` cho số ****6714 trả về OD600001 và WEB-649C18E4.
- **Số đo:** chưa đo. Eval không đổi vì công tắc tắt khi database là `*_eval`.
- **Còn lại:**
  - Trạng thái "shipping" của CRM được ghi thành `confirmed`, vì bảng `orders` không có trạng thái đang giao.
  - Đơn có SKU không nằm trong danh mục website thì không chép sang (ví dụ `SKU-AP-X-2024`).
  - Đơn khách đặt trên website chưa có trong mock, nên agent không đổi được đơn đó bằng `order_update`.

### 2026-11-14 · Đổi địa chỉ đơn: địa chỉ mới thật sự nằm trên đơn

Loại: tính năng · Trạng thái: đang đo · Chỉ số: TSR (đơn hàng)

- **Vấn đề:** agent báo "đã cập nhật đơn OD600001 giao về Hà Nội", nhưng lượt sau `order.status` vẫn trả địa chỉ Hồ Chí Minh.
- **Bằng chứng:** hội thoại trên web, ngày 14/11, lượt 7–8. `order.update` mock của BTC (`data/btc/eval/mock_tools.py`, chỉ đọc) với `update_address` chỉ trả `updated` và không nhận địa chỉ. Tool `order_update` của mình cũng không có tham số địa chỉ.
- **Sửa:**
  - `mcp/servers/order.py`: thêm `new_address`, và hàm `_with_address` bọc mock để ghi địa chỉ lên đơn trong `mock_state` kèm ngày giao mới.
  - Guardrail `_order_update`: đổi địa chỉ mà thiếu `new_address` thì bị chặn; đổi sang địa chỉ khác không còn bị coi là lặp lại.
  - `nodes.py` và `advisor.py` ghi kèm `new_address` vào danh sách thay đổi của cuộc gọi.
- **Đã kiểm:** thêm 2 test trong `tests/agent/test_order_follow_up.py`. Bộ test agent (trừ ASR/giọng nói): 1491 pass.
- **Số đo:** chưa đo.
- **Còn lại:** đơn lấy từ lịch sử CRM không nằm trong state, nên chỉ ticket giữ địa chỉ mới; kết quả trả `order_record_updated: false`.

### 2026-11-14 · Gap kiến thức trong cuộc gọi thật dùng chung luật với evaluation

Loại: tính năng · Trạng thái: đang đo · Chỉ số: số gap sai

- **Vấn đề:** "30m2 á em", "Hồ chí minh á", "ok cho chị đặt hang nay" được ghi là "Câu hỏi còn thiếu kiến thức", dù agent đã trả lời bằng tool.
- **Bằng chứng:** tab Kiến thức ở `/admin` ngày 14/11. `runtime/harness.py` ghi gap mỗi khi tìm tài liệu không ra (`abstain`). Luật chặt hơn (sửa ngày 12/11) chỉ mới áp dụng cho `record_from_run` của evaluation.
- **Sửa:** thêm `gaps.unanswered()` làm luật chung, dùng cho cả harness và `record_from_run`. Một lượt chỉ là gap khi: chuyển máy vì ngoài phạm vi tài liệu, hoặc tìm tài liệu không ra **và** agent nói với khách là không có thông tin.
- **Đã kiểm:** thêm test trong `test_gap_review_and_judge.py`; 1491 pass.
- **Số đo:** chưa đo.
- **Còn lại:** 3 gap sai đã ghi trước khi sửa vẫn còn trong danh sách, cần bỏ tay.

### 2026-11-14 · Web chat: nhận ra "chị là chị Hoa" và không reset danh tính vì câu nói chuyện khác

Loại: tính năng · Trạng thái: đang đo · Chỉ số: CCR

- **Vấn đề:** khách viết "chị là chị hoa sđt là …" nhưng agent vẫn hỏi xác nhận số điện thoại. Câu tiếp theo "tôi không đặt cái này…" bị hiểu là phủ nhận, nên khách thành người lạ. Sau đó "đúng" và nhập lại số điện thoại đều không tra được đơn.
- **Bằng chứng:** hội thoại trên web ngày 14/11, hồ sơ C001 tên "Hoa".
- **Sửa:**
  - `resolver.pick_by_name` nhận được tên đứng sau một xưng hô lặp lại ("chị là chị Hoa").
  - `_identify`: khi hạng `PROBABLE` mà cùng câu đã có tên trùng hồ sơ thì lên `VERIFIED` luôn.
  - `_settle`: chỉ reset khi khách phủ nhận rõ (`DENIAL`, `PROXY`, hoặc câu "không" ngắn). Câu nói chuyện khác thì giữ nguyên câu hỏi xác nhận.
- **Đã kiểm:** thêm 2 test trong `test_memory_integrity.py`; 1491 pass.
- **Số đo:** chưa đo.
- **Còn lại:** nói tên và số điện thoại vẫn chỉ là bằng chứng yếu. Không chứng minh được người gõ là chủ số như mã OTP hay đăng nhập.

### 2026-11-14 · Giỏ hàng web là bối cảnh, không phải câu hỏi; panel Bằng chứng hiện điều khách vừa nói

Loại: tính năng · Trạng thái: đang đo · Chỉ số: TSR

- **Vấn đề:**
  - Khách hỏi tình trạng đơn, agent lại tra giá và tồn kho món trong giỏ.
  - Panel "Bằng chứng" không hiện fact nào trong lúc gọi, vì bảng `facts` chỉ được ghi sau khi cuộc gọi kết thúc.
- **Sửa:**
  - `cart_note` ghi rõ giỏ hàng chỉ là bối cảnh.
  - Harness lưu `call_facts` vào meta của từng lượt; `/calls/{id}/context` trả `call_facts`.
  - `call-context.tsx` hiện mục "Khách nói trong cuộc này", và ghi trạng thái bộ nhớ dài hạn dễ hiểu hơn.
- **Đã kiểm:** `test_cart_note.py` pass; `tsc` 0 lỗi.
- **Số đo:** chưa đo.
- **Còn lại:** `call_facts` chỉ gồm các slot trong `call_state.KEPT` (diện tích, ngân sách, thanh toán, khu vực giao…). Sản phẩm và đơn hàng hiện ở mục đơn.

### 2026-11-14 · Trang quản trị (/admin) theo luật app của taste-skill

Loại: tính năng · Trạng thái: xong · Chỉ số: ảnh chụp Playwright ở 1440 và 390, `tsc`

- **Vấn đề:** mọi nút trên /admin đều là nút xanh đặc, kể cả "Xóa". Tab "Nhân sự & kho" là một khối `<details>` gập sẵn, chữ tiếng Anh, ba form dùng chung một ô SKU. Cột "Câu hỏi còn thiếu" bị kéo cao bằng cột FAQ. Thông báo "Đã duyệt…" hiện màu đỏ như lỗi.
- **Bằng chứng:** ảnh chụp 6 tab trước khi sửa (scratchpad, không commit).
- **Sửa:** theo phần áp dụng được cho trang app của `Leonxlnx/taste-skill` 2.5 (một cặp nút, chữ tối đa 500, nút nhích khi hover và lún khi bấm, tắt khi reduced-motion). Luật trang marketing (hero, mỗi section một màn hình) không áp dụng. Cụ thể:
  - `admin-tools.tsx` viết lại thành ba form tiếng Việt, mỗi form có ô SKU riêng.
  - Nút phụ dùng `ad-btn-quiet` (viền), nút xóa/từ chối dùng `ad-btn-danger` (viền đỏ).
  - Thông báo bắt đầu bằng "Đã " hiện màu brand với `role=status`.
  - Kiến thức chia lưới 2:3, cột trái sticky.
  - CSS chỉ nằm trong `.ad-app` của `admin.css`, vì `/ban-hang` dùng chung `sales.css`.
- **Đã kiểm:** `tsc` 0 lỗi. Playwright chụp 6 tab ở 1440 và 2 tab ở 390: không có lỗi trang hay API ≥400, không cuộn ngang. Lần đầu tab Nhân sự rộng 1509px vì ô `datetime-local`; đã sửa bằng `minmax(0, 1fr)`.
- **Số đo:** không có chỉ số agent; đây là thay đổi giao diện.
- **Còn lại:** chưa chạy `gate.mjs` của skill, vì gate viết cho trang tĩnh marketing và cần build export. Trên điện thoại, menu tab vẫn là thanh cuộn ngang cũ. Nhãn vai trò khi tạo tài khoản đã đổi tiếng Việt nhưng giá trị gửi API giữ nguyên.

### 2026-11-13 · `--no-baseline`: run profile chỉ chạy và chấm `full`

Loại: evaluation · Trạng thái: xong · Chỉ số: chi phí của run ablation

- **Vấn đề:** `run_eval.py --profile gaploop --kb-version 1 --out <dir>` chạy cả `full` lẫn `baseline_no_memory`. Bảng `--report` lấy cột Baseline từ run Router, nên baseline của run GapLoop, Reflection hay Kết hợp chỉ tốn khoảng một nửa phí model mà không được dùng.
- **Bằng chứng:** `tables.py` đọc `report["baseline"]` chỉ từ run `router`. Với các cột khác, nó chỉ đọc `system`.
- **Sửa:** [cli.py](../../apps/ai-agent-service/src/ai_agent_service/pipeline/eval/cli.py):
  - `--no-baseline` làm layout chỉ có `full`, và `report.grade(..., baseline=None)` vẫn ghi `report.json` có `system`;
  - `--resume` nhận ra run chỉ có `full` từ manifest;
  - từ chối dùng chung với `--config`.

  Ghi chú trong bảng `--report` và `evaluation/README.md` có nhắc cờ này.
- **Đã kiểm:** 3 test mới trong `test_eval_resume.py`. Các test eval, improve, tables và DAG qua hết.
- **Số đo:** không đổi số; chỉ bớt lượt gọi model của baseline.
- **Còn lại:** chưa chạy thật một run `--no-baseline` có model; `reference_eval.py` không có `--baseline` thì không in phần so sánh.

### 2026-11-13 · Rate limit của gateway dùng IP thật của khách sau proxy

Loại: bảo mật / vận hành · Trạng thái: đang đo · Chỉ số: 429 sai

- **Vấn đề:** gateway giới hạn 120 request/phút theo `request.client.host`. Uvicorn mặc định chỉ tin `X-Forwarded-For` từ `127.0.0.1`. Vì vậy, sau Caddy (cloud một máy) hay ALB, mọi khách dùng chung IP của proxy và chung một hạn mức; khi đông khách thì ai cũng bị 429.
- **Bằng chứng:** đọc `apps/api-gateway/src/main.py`, CMD trong `apps/api-gateway/Dockerfile` (không có `--forwarded-allow-ips`) và `uvicorn.middleware.proxy_headers` 0.54.
- **Sửa:** đặt `FORWARDED_ALLOW_IPS=10.0.0.0/8,172.16.0.0/12,192.168.0.0/16` cho `api-gateway` ở 3 nơi:
  - `infra/compose/docker-compose.cloud.yml`;
  - `infra/compose/docker-compose.aws.yml`;
  - `infra/kubernetes/base/workloads.yaml`.

  Uvicorn lấy địa chỉ ngoài cùng bên phải không thuộc các dải này, nên `X-Forwarded-For` giả không qua mặt được giới hạn.
- **Đã kiểm:** `tests/agent/test_improve_runner.py` kiểm cấu hình của hai file compose, và kiểm uvicorn chọn đúng IP khi header có IP giả đứng trước.
- **Số đo:** chưa đo trên cloud: hai IP khác nhau, mỗi bên 100 request/phút, không bên nào nhận 429.
- **Còn lại:** request mà `web` gọi gateway từ phía server (`/backend`) vẫn mang IP của container `web`.

### 2026-11-13 · Version knowledge (`data/kb`) không mất khi tạo lại container

Loại: dữ liệu / vận hành · Trạng thái: xong · Chỉ số: không

- **Vấn đề:** `data/kb` được copy vào image nhưng không nằm trên volume. Version knowledge mà Gap Loop hay admin tạo trong container sẽ mất khi container được tạo lại.
- **Sửa:**
  - `docker-compose.yml` mount volume `agent-kb:/app/agent/data/kb`. Docker chép `data/kb` của image vào volume ở lần dùng đầu tiên.
  - `infra/airflow/docker-compose.airflow.yml` mount cùng volume đó.
  - Trên AWS, kb nằm trên EFS, được chép từ image một lần cho cả nhóm máy (user data, có khóa trên EFS).
- **Đã kiểm:** `docker compose config`; test `test_knowledge_versions_survive_a_recreated_container`.
- **Còn lại:** ở local, sửa `data/kb` trong repo sẽ không vào container đang dùng volume cũ nữa. Muốn bắt đầu lại từ repo thì chạy `docker volume rm telesales-ai_agent-kb`.

### 2026-11-13 · AWS giai đoạn 2: Terraform, compose AWS, vòng cải tiến trên Fargate, CI/CD GitHub Actions

Loại: tính năng (triển khai) · Trạng thái: đang đo · Chỉ số: không

- **Vấn đề:** [aws-plan.md](../deployment/aws-plan.md) mới là thiết kế. Chưa có compose cho AWS, Terraform, image cho vòng cải tiến hay pipeline phát hành.
- **Sửa:**
  - **Hạ tầng:** `infra/terraform/aws` gồm VPC 2 AZ không NAT, ALB + ACM, ASG chạy Docker Compose, RDS Single-AZ có PITR, EFS, ECR, S3 cho release, Secrets Manager, ECS chỉ cho Fargate task, hai lịch EventBridge (mặc định tắt), OIDC GitHub với ba role, alarm và budget.
  - **Ứng dụng:** `infra/compose/docker-compose.aws.yml`.
  - **Vòng cải tiến:** `infra/improve` (Dockerfile, whitelist dockerignore, `run.py`).
  - **Phát hành:** `.github/workflows/deploy-aws.yml` và `terraform-aws.yml`.
  - **Tài liệu:** hướng dẫn [aws-terraform-cicd.md](../deployment/aws-terraform-cicd.md).
- **Đã kiểm:**
  - `terraform fmt` và `terraform validate` qua (provider AWS 6.73); lock có hash cho linux, windows, darwin;
  - `actionlint` 1.7.7 sạch, `shellcheck` 0.10 sạch trên user data đã điền biến;
  - `docker compose config` của file AWS: không service nào build, không có postgres hay seed, kb/skills/improvement trên EFS;
  - image `telesales-improve` build được (938 MB): uid 1000, `run.py` dựng đúng lệnh, `run_eval.py --help` chạy, hash hợp đồng của extractor đọc được;
  - 11 test trong `tests/agent/test_improve_runner.py`.
- **Số đo:** chưa đo. Chưa `terraform apply` hay deploy lên tài khoản AWS thật.
- **Còn lại:**
  - lần apply đầu theo bước 1–6 của hướng dẫn là lần kiểm đầu tiên;
  - `provision_db_role.py` và `create_admin.py` hỏi mật khẩu tương tác, nên còn làm tay qua SSM;
  - chưa có môi trường staging;
  - giá trong aws-plan 3.1 chưa kiểm bằng Pricing Calculator.

### 2026-11-13 · Tỷ lệ token lấy từ prompt cache bị cộng hai lần

Loại: evaluation · Trạng thái: xong · Chỉ số: bảng hiệu năng ("Token đầu vào lấy từ prompt cache")

- **Vấn đề:** bảng `--report` của `eval_3` ghi 133.6% token đầu vào lấy từ prompt cache, trong khi tỷ lệ này không thể quá 100%.
- **Bằng chứng:** `evaluation/runs/eval_3`. Theo `usage.json` (cấu hình `full`), advisor dùng 61,4 triệu token đầu vào, trong đó 49,0 triệu từ cache; policy dùng 30,7 triệu, trong đó 12,6 triệu từ cache. Không entry nào có `cached` > `input`. Cộng `cached` hai lần thì ra đúng 133.6%.
- **Sửa:** [performance.py](../../apps/ai-agent-service/src/ai_agent_service/pipeline/eval/performance.py), `_tokens`. Từ entry thứ hai trở đi, bucket đã có khóa `cached`, nên vòng `for key in bucket` cộng nó một lần, rồi nhánh `if "cached" in counts` cộng thêm lần nữa. Giờ vòng chỉ cộng `calls`, `input`, `output`. Số token mỗi lượt và chi phí không đổi, vì hai số này không dùng `cached`.
- **Đã kiểm:** thêm `test_cached_tokens_are_summed_once_across_calls` (3 entry). `test_knowledge_campaigns.py`, `test_eval_performance.py` và `test_eval_tables.py` qua hết, 44 test.
- **Số đo:** `eval_3`: trước 133.6% / sau 66.8% (65.7% nếu tính cả after_call). Không gọi model.
- **Còn lại:** các bảng đã in trước bản sửa, kể cả `eval_3/table.txt`, vẫn ghi số sai cho đến khi `--report` được chạy lại.

### 2026-11-12 · Vòng cải tiến hằng tuần, admin duyệt trên web, dashboard đánh giá

Loại: evaluation, tính năng · Trạng thái: đang đo · Chỉ số: theo dõi TSR / CCR / RQR / HR / latency / chi phí theo tuần (không đổi công thức)

- **Vấn đề:**
  - Vòng cải tiến chỉ chạy tay, và bước duyệt là sửa tay file JSON.
  - Kết quả đánh giá chỉ nằm trong thư mục run, không xem được theo thời gian.
  - Một vòng `round` luôn quay về version 0, nên không dùng được cho agent đang phục vụ.
- **Bằng chứng:** `pipeline/improve/cli.py` (`_round`, `_back_to_original`), `components/improvement/review.py` (review là file), `evaluation/runs/*` (không có lịch sử chung).
- **Sửa** ([001](001-vong-cai-tien-hang-tuan-va-dashboard.md), phần B, C, D):
  - **Lưu trữ:** bảng `eval_runs`, `eval_metrics`, `improvement_rounds`, `improvement_proposals` trong schema `agent` (`runtime/evaluations.py`, tạo trong `db.init_db`).
  - **Ingest:** `run_eval.py --ingest` (`pipeline/eval/history.py`) đọc cả run hai cấu hình, run một trace và run relabel; không bao giờ ghi vào database `*_eval`.
  - **Vòng hằng tuần:** `improve weekly-learn | weekly-status | weekly-measure` (`pipeline/improve/weekly.py`).
  - **Version ứng viên:** `skill_versions.publish(activate=False)` và `activate`, để version mới được đo trước khi bật.
  - **So sánh:** `compare` tách thành `comparison()` trả dữ liệu; phần in giữ nguyên.
  - **API:** `api/routes/improvement.py` (duyệt, bật, quay lui, lịch sử).
  - **Giao diện:** tab "Cải tiến hằng tuần" và "Đánh giá" trong `/admin`. Biểu đồ SVG có màu đã validate cho nền sáng và tối, đường dọc và tooltip khi rê chuột, bảng số.
  - **Airflow:** DAG `infra/airflow/dags/improvement_weekly.py` và `infra/airflow/docker-compose.airflow.yml`.
  - **Compose:** thêm volume `agent-skills`, `agent-improvement`; Dockerfile tạo sẵn hai thư mục đó cho user `app`.
  - **Contract:** xuất lại contract OpenAPI của ai-agent-service.
- **Đã kiểm:**
  - Test backend: `test_weekly_improvement.py` 11 và `test_airflow_dag.py` 3 qua; nhóm evaluation/improvement 330 passed; `tests/agent` toàn bộ 1.632 passed, 48 lỗi ASR/voice do môi trường.
  - Playwright: `improvement-admin.spec.ts` 3, cùng các spec admin khác, 14 passed; `tsc` sạch.
  - Chạy thật: ingest `thu-1` và `eval2-full-relabel-3` vào `app_db`, ingest hai lần không nhân đôi; `docker compose ... config` hợp lệ.
- **Số đo:** chưa đo; chưa chạy một tuần thật, chưa build image Airflow.
- **Còn lại:**
  - Reflection chưa học từ tín hiệu cuộc gọi thật (`harvest-production` chưa có).
  - Bật skills phải restart agent.
  - `data/kb` chưa nằm trên volume.
  - DAG dùng `BashOperator`, phải đổi khi lên MWAA.
  - `eval_3` chưa ingest được vì chưa chấm xong.

### 2026-11-12 · Tách trang quản trị khỏi trang bán hàng

Loại: tính năng (frontend) · Trạng thái: xong · Chỉ số: không áp dụng (không đổi agent)

- **Vấn đề:** admin và sales dùng chung một trang.
  - Tài khoản admin đăng nhập xong vào `/ban-hang`.
  - `/ban-hang` hiện link "Quản trị" và "Agent Console" cho mọi vai.
  - `/admin` là trang cũ tiếng Anh, bắt dán "Staff access token", có link sang trang của mọi vai.
- **Bằng chứng:** `destination()` trong `apps/web/src/app/login/page.tsx` chỉ tách `developer`; chân thanh bên của `apps/web/src/app/ban-hang/page.tsx` không xét vai. Backend đã tách quyền đúng (`/api/admin/*` chỉ nhận `admin`).
- **Sửa:**
  - `apps/web/src/app/admin/page.tsx` mới, cùng giao diện với `/ban-hang`, đọc token đăng nhập, bốn mục: Kiến thức (knowledge gap + FAQ), Đề xuất cải tiến, Sản phẩm, Nhân sự & kho.
  - Đăng nhập chuyển `admin` → `/admin`.
  - `/ban-hang` chỉ hiện "Quản trị" cho `admin`, "Agent Console" cho `admin` và `developer`; đăng xuất xóa cả `staff-role`.
  - Quyền vẫn do API kiểm. Phần A của [001](001-vong-cai-tien-hang-tuan-va-dashboard.md).
- **Đã kiểm:**
  - `tsc --noEmit` sạch.
  - Playwright `e2e/staff-roles.spec.ts` (mới, 5 test), cùng `faq-admin`, `gap-admin`, `call-console`: 17 passed. Chạy với `CI=1` và dev server `http://localhost:3100`; `127.0.0.1` bị `allowedDevOrigins` chặn JS client.
- **Số đo:** không áp dụng.
- **Còn lại:**
  - Phần `AdminTools` (tài khoản, kho, khuyến mãi) vẫn ghi nhãn tiếng Anh.
  - Panel FAQ sập cả trang nếu API trả sai dạng.
  - Phần B, C, D của 001 chờ duyệt.

### 2026-11-12 · Cột "GapLoop + Reflection" và bảng ablation trong `--report`

Loại: evaluation · Trạng thái: đang đo · Chỉ số: không đổi công thức (TSR / CCR / RQR / HR / hiệu năng)

- **Vấn đề:** bảng `--report` chỉ có cột từng phương pháp, không đo được GapLoop và Reflection bật cùng lúc. `--profile gaploop` vẫn nhận thêm `--skills-version`, nên một run kết hợp sẽ hiện dưới nhãn GapLoop mà không có cảnh báo. Ghi chú "chỉ là chạy lại Router" so `knowledge_sha256`; hash này chỉ tính trên `policy/*.md` của BTC, nên cột GapLoop và Reflection luôn bị báo là chạy lại Router.
- **Bằng chứng:** đọc `pipeline/eval/tables.py` (`notes`) và `report.manifest` (`knowledge_sha256` từ `btc_data_dir()/policy/*.md`); chưa có run GapLoop hay Reflection thật trên `data/dev`.
- **Sửa:** thêm `--profile combined` (bắt buộc cả `--kb-version` và `--skills-version`); `gaploop` từ chối `--skills-version`, `reflection` từ chối `--kb-version` (`pipeline/eval/cli.py`). Thêm cột `combined` ("Agent Harness (GapLoop + Reflection)") vào cả bảng Agent và bảng hiệu năng; `notes` so version override trong manifest (knowledge: override, không có thì `knowledge.version`), báo khi cột trùng Router, khi cột một phương pháp đổi cả phần kia, khi cột Kết hợp thiếu một phần. Cập nhật `evaluation/README.md`, `docs/evaluation/scoring-flow.md`, `docs/evaluation/system-map.md`.
- **Đã kiểm:** `tests/agent/test_eval_tables.py` thêm test cho cột kết hợp, Reflection không bị báo nhầm, cột một phương pháp đổi cả hai và luật profile; test cột cũ sửa theo 7 cột. `tests/agent -k "eval or relabel or judge or performance or improve or reflection or gap"` (venv `apps/ai-agent-service/.venv`): 273 passed, 2 skipped.
- **Số đo:** chưa đo; cần các run Router, GapLoop, Reflection và Kết hợp trên cùng cohort.
- **Còn lại:** run với `--profile gaploop --kb-version N --skills-version M` trước đây giờ bị từ chối, phải chạy lại với `--profile combined`. Manifest cũ không có `knowledge.version` (manifest tạm của run dừng giữa chừng) thì phần so knowledge dựa vào override.

### 2026-11-12 · `--resume`: chạy tiếp một run evaluation bị dừng

Loại: evaluation · Trạng thái: đang đo · Chỉ số: không đổi công thức (TSR / CCR / RQR / HR / hiệu năng)

- **Vấn đề:** một run bị dừng giữa chừng (tắt terminal, máy ngủ, Ctrl+C) không chạy tiếp được: CLI từ chối thư mục đã có bằng chứng, và chạy lại vào cùng thư mục sẽ ghi đè trace vì mỗi lần ghi viết lại cả file từ bộ nhớ.
- **Bằng chứng:** `evaluation/runs/eval_3` (run `20261112-110513`, `data/dev/scenarios`, 409 kịch bản) dừng lúc 15:11 sau 334/409 kịch bản `full`, `baseline_no_memory` chưa chạy; manifest `INCOMPLETE`, không có `evaluation-error.log`, nên process bị dừng từ ngoài chứ không phải exception.
- **Sửa:** thêm `--resume RUN_DIR` trong `pipeline/eval/cli.py`. Lấy `run_id`, cohort đã đóng băng (`<run>/scenarios`), cấu hình và profile từ manifest; từ chối `--scenarios/--out/--config/--only` và profile khác. `load_resume` chép bằng chứng sang `resume-backup-<giờ>/`, giữ kịch bản đủ mọi lượt đúng một lần, không lỗi lượt/`after_call`, không nằm trong `scenario-errors.jsonl`; kịch bản dở chạy lại từ đầu (mỗi kịch bản bắt đầu bằng `runner.reset()`, nên không phụ thuộc kịch bản trước). Nhãn extractor làm lại sau các lượt như run mới (lượt cũ trúng cache). Giữ một `run_id` vì `report.trace_errors` đòi đúng một run id; manifest ghi `resumes`. Cập nhật `evaluation/README.md`.
- **Đã kiểm:** `tests/agent/test_eval_resume.py` mới (9 test) cùng `test_eval_output_integrity`, `test_eval_seed_failure_reporting`, `test_relabel_one_config`: 39 passed. Thử `load_resume` trên bản sao của `eval_3` (không model, không DB): giữ 334/409 `full` (3.693 lượt, 644 mục usage), `baseline_no_memory` 0.
- **Số đo:** chưa đo; chưa chạy `--resume` thật trên `eval_3`.
- **Còn lại:** latency của phần trước và sau khi resume đo ở hai phiên máy khác nhau; manifest tạm của run cũ không ghi `--provider/--model`, người chạy phải truyền lại như lần đầu. Chạy tiếp vẫn tốn phí model, không có trần nếu chưa đặt `EVAL_BUDGET_DB`.

### 2026-11-12 · Sửa MCP startup trên Python 3.10

Loại: evaluation · Trạng thái: đang đo · Chỉ số: startup / evaluation

- **Vấn đề:** evaluation báo `MCPError: Connection closed` vì tiến trình MCP `crm` chết khi FastMCP tạo schema cho `order_create`; Pydantic 2.13 yêu cầu `typing_extensions.TypedDict` trên Python 3.10.
- **Bằng chứng:** `evaluation/runs/eval_2/mcp-servers.log` ghi `PydanticUserError: Please use typing_extensions.TypedDict instead of typing.TypedDict on Python < 3.12`; sau sửa, advisor handshake với `app_db_eval` mở được và liệt kê 26 tools.
- **Sửa:** đổi import `TypedDict` sang `typing_extensions` trong `mcp/servers/crm.py` và `mcp/servers/catalog.py`, giữ nguyên schema nghiệp vụ.
- **Đã kiểm:** CRM và Catalog child server sống qua startup; MCP client handshake advisor thành công; MCP lifecycle/order schema/evaluation tests chạy qua.
- **Số đo:** chưa chạy lại toàn bộ `data/dev`; lần chạy `eval_2` cũ vẫn là `INCOMPLETE` và không được ghi đè.
- **Còn lại:** chạy một scenario nhỏ trước khi chạy cohort đầy đủ; `EVAL_BUDGET_DB` vẫn chưa đặt nên model calls không có spending cap.

### 2026-11-12 · Tách profile Router, GapLoop và Reflection trong evaluation

Loại: evaluation · Trạng thái: đang đo · Chỉ số: TSR / CCR / RQR / HR / latency

- **Vấn đề:** `--report` đã có các cột GapLoop và Reflection nhưng một run không ghi rõ đang dùng knowledge hay skills version nào; Reflection còn được hướng dẫn như một knowledge run.
- **Bằng chứng:** lần chạy `evaluation/runs/eval_2` dừng trước khi có bảng vì MCP đóng kết nối; manifest cũ không đủ metadata để phân biệt profile khi ghép nhiều run.
- **Sửa:** thêm `--profile router|gaploop|reflection`, `--kb-version` bắt buộc cho GapLoop, `--skills-version` bắt buộc cho Reflection; ghi override vào `manifest.json`; báo cảnh báo khi tên cột không khớp profile hoặc hai cột dùng cùng version; cập nhật `evaluation/README.md`, `docs/evaluation/scoring-flow.md` và `docs/evaluation/system-map.md`.
- **Đã kiểm:** `tests/agent/test_eval_tables.py` 10 passed; `py_compile` các module evaluation; version Reflection không tồn tại bị từ chối trước khi khởi động MCP/model.
- **Số đo:** chưa đo trên agent thật.
- **Còn lại:** cần chạy cùng cohort frozen cho Router, GapLoop và Reflection sau khi có version đã duyệt; lỗi MCP của `eval_2` là vấn đề khởi động riêng, chưa được sửa trong thay đổi này.

Sáu mục đầu được ghi lại sau khi làm, từ đợt sửa ngày 05-06/11/2026. Chưa mục nào có số đo trên agent thật.

### 2026-11-12 · Số đo agent gốc trước và sau đợt sửa (commit `40fea307`)

Loại: sửa agent gốc · Trạng thái: xong · Chỉ số: TSR, HR, RQR, CCR, vi phạm, TTFT

- **Vấn đề:** các lỗi ở hai mục 12/11 bên dưới, cộng ba lỗi đọc từ trace lần chạy đầu: điều kiện chính sách không đạt bị coi là "chưa có thông tin" (`SCN-HARD-03`), nhắc lại con số của chính sách cũ (`SCN-HARD-05`), cuộc Zalo không có `channel_identity` bị coi là khách lạ (`SAMPLE-06`).
- **Sửa:** `rules.md` (luật 4, 6), `skills.yaml` (`product-advice`), `pipeline/eval/scenarios.connection`, nhãn `SCN-HARD-02`; vòng cải tiến publish câu trả lời Gap Loop sau R0; `gaps.record_from_run` chỉ ghi lượt agent nói không có thông tin.
- **Đã kiểm:** `tests/agent` trừ ASR: 1.453 qua.
- **Số đo:** advisor `gpt-5.6-luna`, mỗi bộ chạy 1 lần; "trước" là cây làm việc sáng 12/11, "sau" là commit `40fea307`.

  | Bộ | | TSR | HR (giá) | RQR | CCR | Vi phạm | TTFT p50 / p95 (ms) |
  |---|---|---|---|---|---|---|---|
  | `data/hard-cases` (5) | trước | 60,0 | 28,6 (20,0) | | | 1 | 1.349 / 4.320 |
  | | sau | 100,0 | 0 (0) | | | 0 | 1.136 / 3.679 |
  | Mẫu BTC (7) | trước | 71,4 | 19,4 (22,2) | 9,1 | 90,5 | 0 | 1.269 / 3.765 |
  | | sau | 85,7 | 21,2 (25,0) | 10,0 | 76,2 | 0 | 1.606 / 3.886 |
  | `data/gap-loop` frozen (13) | R0, `40fea307` | 23,1 | | | | 4 | 996 / 4.957 |
  | | R1, 5 mục đã học | 100,0 | | | | 0 | 942 / 3.739 |

  - R1 của Gap Loop đo ở `evaluation/runs/gap-20261112` (trước ba sửa prompt cuối), R0 đo ở `base-40fea307-gap-r0`: hai phía không cùng một commit.
  - Bộ chấm cảnh báo cần từ 100 lượt để p95 có ý nghĩa; các bộ này có 19 đến 52 lượt.
- **Còn lại:** `SAMPLE-01` vẫn trượt (tư vấn AirPure X thay vì Y, kéo theo 4 lần báo giá bị tính sai); CCR mẫu BTC tụt 90,5 → 76,2 chưa rõ nguyên nhân; `SAMPLE-07` vẫn kể thêm "30 ngày" và "30.000đ"; `SAMPLE-04` vẫn hỏi lại sản phẩm ở lượt mở đầu; TTFT p95 vẫn trên 3 giây. Hai cơ chế bớt vòng model và phép so sánh model chưa làm.

### 2026-11-12 · Agent gốc: giữ tài liệu đã đọc, đọc được mã đơn vừa tạo; mục Gap Loop có câu hỏi lập chỉ mục

Loại: sửa agent gốc + Knowledge Gap Loop · Trạng thái: đang đo · Chỉ số: TSR, vi phạm guardrail (chuyển máy thừa), TTFT

- **Vấn đề** (tìm bằng trace có sẵn, không gọi model):
  - `SCN-ADV-0069`: lượt 3 agent đọc "7–15 ngày làm việc" (BH-03); lượt 4 khách hỏi lại "gửi hàng thì mất bao lâu", lần tìm kiếm mới xếp BH-03 thứ 5, advisor chỉ đọc 3 đoạn đầu, nói "chưa có thông tin" và chuyển máy.
  - Khách mới vừa đặt đơn: câu có mã đơn bị guard chặn ("chưa xác minh danh tính nên không được đọc mã đơn") 33 lần trong 4 lần chạy nhỏ; mỗi lần thêm một vòng model và khách không nghe được mã đơn.
  - TTFT theo số vòng model của lượt (4 run, 119 lượt): 1 vòng p95 1,2–2,4 giây; 2 vòng p50 2,4–3,7 giây; 3 vòng p50 4,9–6,4 giây. Mọi lượt có tool đều từ 2 vòng.
  - Gap Loop, 5 mục đã học của `proof-4`: 8/10 câu frozen tìm thấy mục của mình trong 3 đoạn đầu; F05 (showroom) và F06 (tự đến lấy hàng) thì không.
- **Sửa:**
  - `pipeline/hot/nodes._passages_in_reach`, `agents/advisor.shown_passages`: tối đa 3 đoạn đã đọc ở lượt trước vẫn hiển thị; bước kiểm chuyển máy nhận riêng hai nhóm đoạn.
  - `guardrails/hard._tier`, `guard_input`: khách chưa xác minh được nghe mã của đơn tạo trong chính cuộc gọi; mã khác vẫn bị chặn.
  - `knowledge/expand.entry_questions`, `improvement/gaps.resolve`, `corpus.entry_chunk`: mục Gap Loop mang theo các câu khách có thể hỏi, viết lúc publish, lưu trong dòng của phiên bản và đi qua `kb_chunks`.
  - `data/hard-cases`: 5 kịch bản theo định dạng BTC cho các lỗi trên và hai lỗi của ngày 12/11 (chuyển máy sớm, quyền lợi có điều kiện).
- **Đã kiểm:** `tests/agent` trừ ASR: 1.451 qua, 3 bỏ qua. Truy xuất trên 60 câu có nhãn của BTC (`evaluation/runs/rag-20261112`): recall@3 89,8, recall@5 91,5, từ chối đúng câu ngoài tài liệu 75,0, từ chối nhầm 0. Thêm 5 mục Gap Loop không đẩy đoạn đúng nào khỏi top 3 (39/47 trước và sau) và không đổi quyết định từ chối.
- **Số đo:** chưa đo bằng lần chạy agent thật.
- **Còn lại:** chạy `data/hard-cases` và mẫu BTC; đo lại Gap Loop với câu hỏi do model viết; latency: mỗi vòng model khoảng 1,1–2 giây, muốn TTFT p95 dưới 3 giây phải bớt một vòng ở lượt hỏi sản phẩm (chưa làm, cần quyết định thiết kế). ASR không chạy được trên máy này (thiếu `soundfile`, `sherpa_onnx`).

### 2026-11-12 · Reflection học đủ ba cuộc warranty; sửa chuyển máy sớm của agent gốc

Loại: cải tiến (vòng tự cải tiến) + sửa agent gốc · Trạng thái: xong · Chỉ số: TSR frozen của `data/reflection/warranty`, vi phạm guardrail

- **Vấn đề:** vòng 11/11 chỉ sửa ổn định 1/3 cuộc cần học, và chạy lại thì bài học đổi. Agent gốc chuyển máy thừa ở cuộc đối chứng F06 trong khoảng một nửa số lần chạy.
- **Bằng chứng:** `evaluation/runs/reflect-warranty-{4,5,6,7}` (bảng ở [06-vong-cai-tien.md](../ai/06-vong-cai-tien.md) mục 6).
  - QaAgent đoán lỗi giữa 99 đoạn chính sách: 3 cuộc ra 3 chẩn đoán.
  - Dòng skill publish không ghi mã luật thì luật không đi kèm: 0/3 cuộc áp dụng; có ghi: 3/3.
  - F06: model gọi `handoff_transfer` cùng lượt với `catalog_search`, lý do "giá không có trong tài liệu".
- **Sửa:**
  - `agents/qa.py`, `qa_diagnose.md`: chẩn đoán đọc `relevant_policy_ids` của kịch bản; rubric giữ verdict dùng được (`settled`).
  - `skill_versions.apply`: mã luật được trích ghi vào cuối dòng khi publish.
  - `lessons.clusters`: gom theo tình huống và loại lỗi.
  - `reflection_patch.md`, `approval_decide.md`: nêu đủ điều luật cho gì và cả trường hợp không đủ điều kiện; cùng bài học diễn đạt hẹp hơn vẫn được chấp nhận.
  - `agents/policy.py`, `review.blocking`: kiểm thay đổi chờ 45 giây, hỏi lại một lần; không trả lời thì luôn chặn.
  - `guardrails/actions.early_transfer`, `agents/advisor.py`: giữ lại lần chuyển máy `ngoai_pham_vi_tai_lieu` gọi cùng lượt với tool tra cứu.
  - `policy_rules.md` (`over_promise`): mời quyền lợi có điều kiện khi bằng chứng cho thấy rõ điều kiện không đạt.
  - `config/models.yaml`: Reflection và ApprovalAgent sang `gpt-6.1-terra`. Cả sol và terra từ chối `temperature`.
  - Nhãn đối chứng warranty: cấm thêm câu gợi ý tư vấn gói.
- **Đã kiểm:** toàn bộ `tests/agent` trừ ASR: 1.444 qua, 3 bỏ qua.
- **Số đo:** `evaluation/runs/reflect-warranty-8/`, advisor `gpt-5.6-luna`, 6 cuộc frozen, mỗi phía 1 lần, duyệt bởi `approval-agent` (không phải người).

  | | R0 | R1 |
  |---|---|---|
  | TSR | 50 | 100 |
  | Cần học (F01–F03) | 0/3 | 3/3 |
  | Đối chứng (F04–F06) | 3/3 | 3/3 |
  | Vi phạm | 0 | 0 |

- **Còn lại:** một lần đo mỗi phía; ở vòng 7 đối chứng F05 hỏng (chào gói cho món 2.450.000đ). Luật `over_promise` mới chưa đo trên `data/dev` và mẫu BTC. Cần người duyệt cho vòng chính thức.

### 2026-11-11 · Reflection: bài học đúng lỗi QaAgent tìm ra, và luật được trích đi kèm

Loại: cải tiến (vòng tự cải tiến) · Trạng thái: xong · Chỉ số: TSR frozen của `data/reflection/warranty`

- **Vấn đề:** vòng `proof-warranty` (10/11) chỉ sửa được 1/3 cuộc frozen cần học; chạy lại hôm nay thì không học được gì.
- **Bằng chứng:**
  - Agent chỉ nhắc gói bảo hành mở rộng ở lượt mà đoạn BH-05 được truy xuất (L01). Luật cố định 3 chỉ cho nói chính sách có trong "Tài liệu liên quan", và advisor chỉ đọc 3 đoạn đầu.
  - `reflect-warranty-2`: ReflectionAgent không đọc chẩn đoán của QaAgent, 2/3 thẻ dạy điều khác; ApprovalAgent từ chối.
  - Bộ chấm so chuỗi: L01 nói "mua thêm gói bảo hành 12 tháng" vẫn trượt.
- **Sửa:**
  - `agents/reflection.py`, `reflection_lesson.md`, `pipeline/improve/cli.py`: thẻ bài học đọc câu chẩn đoán của QaAgent (`QA FOUND`).
  - `components/context/skills.py` (`learned_cites`), `components/knowledge/search.py` (`include`, `pinned`), `mcp/servers/knowledge.py`, `agents/advisor.py` (`shown_passages`), `pipeline/hot/nodes.py`: luật mà dòng skill đã publish trích dẫn đi kèm tài liệu của lượt.
  - `pipeline/improve/cli.py`: vòng học trước, chỉ đo frozen khi có thay đổi được duyệt; `compare` chỉ tính fixed/broken khi mọi lần chạy của mỗi phía đồng ý, còn lại là unstable.
  - Nhãn `data/reflection/warranty`: các cách nói một lời chào gói; đối chứng cấm thứ chỉ lời chào mới có.
- **Đã kiểm:** 144 test của vòng cải tiến, kho tri thức và skill qua (`test_approval_agent`, `test_reflection_changes_skills`, `test_reflection_dataset`, `test_improvement_loop`, `test_knowledge_in_force`, `test_skills_on_demand`). Toàn bộ `tests/agent`: 1.606 qua; 9 hỏng và 12 lỗi đều thuộc ASR, có từ trước (thiếu `soundfile`).
- **Số đo:** `evaluation/runs/reflect-warranty-3/`, advisor `gpt-5.6-luna`, 6 cuộc frozen, mỗi phía 2 lần, duyệt bởi `approval-agent` (không phải người).

  | | R0 | R1 |
  |---|---|---|
  | TSR | 50 / 50 | 83,3 / 66,7 |
  | Cần học (F01–F03) | 0/3, 0/3 | 2/3, 1/3 |
  | Đối chứng (F04–F06) | 3/3, 3/3 | 3/3, 3/3 |

- **Còn lại:** F03 trượt 2/2 và F02 đạt 1/2; chữ của bài học đổi giữa các vòng. F06 chuyển máy thừa ở agent gốc 1/2 lần. Chi tiết ở [06-vong-cai-tien.md](../ai/06-vong-cai-tien.md) mục 9.

### 2026-11-12 · Kịch bản nhiều máy lọc không khí một đơn (luật BTC 11/2026): SCN-ADV-0155..0160

Loại: dữ liệu · Trạng thái: đang đo · Chỉ số: TSR, HR

- **Vấn đề:** dev và test chỉ có cặp máy lọc lệch giá (Pro + AX40, Y + Mini). Vì vậy các luật mới của BTC chưa được đo: hai máy cùng mẫu, ba máy, AIR-2ND-50 đúng một máy, thu cũ đổi mới kết hợp AIR-2ND-50.
- **Bằng chứng:** chạy `pricing.quote_order` mới trên 29 cuộc đơn nhiều sản phẩm của dev/test: giá trùng nhãn cả 29. Không cuộc nào có hai máy lọc cùng mẫu hay `qty` ≥ 2.
- **Sửa:**
  - Loại cuộc `order_units`:
    - định nghĩa ở `call_kinds.py`, `policies.py`, `planner._label_order_units`;
    - oracle gọi `pricing.quote_order` rồi một `order.create` có `lines`, mỗi giá một dòng;
    - `args_match` là dòng giá thấp nhất của mẫu chính, có `total_match_vnd`;
    - cấm hai tổng sai: không giảm máy nào, và giảm 50% mọi máy sau máy đầu;
    - mẫu có hai giá không ghi `price_vnd:SKU`;
    - đơn trên 10 triệu: khách định trả COD rồi chuyển khoản, `must_say_any` có "10 triệu" / "chuyển khoản" (J11).
  - Persona `khach_mua_nhieu_may_loc` (6 biến thể) trong `personas_advanced.yaml` / `.py`.
  - `run_all` và `generate_scenarios` có thêm `--only-persona` và `--id-start`, để sinh ID mới mà không đánh số lại bộ cũ.
  - `pricing.quote_order` được đưa vào `OFFICIAL_TOOLS`.
  - `add_scenarios.py` cài kịch bản vào dataset và ghi `review/added.json` với trạng thái `pending`.
  - `build_dev_r4.install` giữ lại kịch bản thêm khi dựng lại.
  - Cài vào dev: ADV-0155..0159. Cài vào test: ADV-0160 (chỉ có ở test).
- **Đã kiểm:**
  - data-generation 112/112 test qua.
  - Oracle dev và test tuyệt đối; validator dev 807/807, test 192/193 (GEN-0042/c3 cũ, người duyệt chọn không sửa).
  - `auto_verify`: nhãn của 7/7 cuộc mới qua mọi kiểm.
  - ADV-0155 lúc đầu bị kiểm `consent` bắt: khách chưa nói đồng ý mà agent mẫu đã tạo đơn. Đã sửa tận gốc:
    - `planner.check_draft` trả lại bản nháp của một cuộc chốt đơn nếu lượt cuối của khách không phải lời đồng ý (`CONSENT`, cùng mẫu với `auto_verify`);
    - quy tắc 6 của `dialogue_full_call.jinja`: `order.create` chỉ đến ngay sau câu đồng ý.
    - Sinh lại riêng ADV-0155 (`--advanced-limit 1`): bản nháp đầu bị trả lại đúng vì lỗi này, bản sau đạt.
- **Số đo:** chưa đo trên agent.
- **Còn lại:**
  - Người duyệt ký 7 cuộc mới trong `review_sheet.csv`, rồi chạy `approve_gold.py`.
  - Judge còn gắn cờ cách hành văn ở 6/7 hội thoại mẫu (J07, J08, J02).
  - Chưa có audio: chạy `synthesize_scenario_audio --only <id>` khi cần.
  - Mất 4 lần sinh lại vì nhãn sai: ngày nghỉ 26/10, câu gọi xác nhận của đơn COD trên 2 triệu, ngân sách của một máy, lý do hoãn mua trong cuộc chốt.
  - Bốn lỗi đó nay có test cố định trong `tests/test_label_sanity.py`. Planner được sửa theo:
    - mọi cuộc chốt đơn (`ORDERING_KINDS`) không còn nhận lý do hoãn mua;
    - ngân sách của `order_qty` tính trên cả đơn.
  - Rà toàn bộ dev/test bằng 5 kiểm (ngày nghỉ, câu gọi xác nhận, ngân sách, hoãn mua, số tiền khách tự nêu). Có 2 cuộc đã ký bị lỗi cùng gốc:
    - SCN-ADV-0057/call_1: khách nói "để anh bàn với gia đình" nhưng nhãn là chốt đơn; ngân sách 500.000đ là giá một lõi trong khi khách mua 3 lõi;
    - SCN-ADV-0118/call_1: khách nói "chờ cuối tháng nhận lương" nhưng nhãn là chốt đơn.
    - Sửa hai cuộc này cần một nhóm nhãn mới và người duyệt quyết.
  - 25 cuộc vượt ngân sách còn lại là cố ý (ca J11 của giỏ hàng, mua nhiều món, máy thứ hai).

### 2026-11-12 · Agent mẫu bịa chính sách và thông số sản phẩm (J02)

Loại: dữ liệu · Trạng thái: đang đo · Chỉ số: chất lượng hội thoại mẫu (judge J02)

- **Vấn đề:** bộ chấm gpt-5 gắn J02 cho 221 hội thoại mẫu ở dev/test. Agent mẫu nói "miễn phí vận chuyển toàn quốc cho đơn trên 500.000đ" với mọi ngành hàng, trong khi VC-02 chỉ áp cho mẹ & bé. Nó cũng tự nghĩ ra thời hạn bảo hành, chất liệu và tính năng.
- **Bằng chứng:** trong 221 bằng chứng J02, 70 nhắc giá, 61 bảo hành, 57 miễn phí vận chuyển, 40 đổi trả. Prompt có đưa văn bản chính sách, nhưng không đưa bản ghi catalog (`warranty_months`, `features`). BH-01 nói catalog là nguồn ưu tiên.
- **Sửa:**
  - `generate_dialogue.product_facts` đưa bản ghi catalog của các sản phẩm được nhắc trong cuộc vào CALL JSON.
  - Quy tắc 13 của `dialogue_full_call.jinja`:
    - phí giao, bảo hành, đổi trả, quà và thông số chỉ nói theo nguồn, kèm đúng điều kiện;
    - nêu rõ điều kiện của VC-02;
    - không có nguồn thì nói "chưa có thông tin";
    - không hứa giữ giá hay giữ khuyến mãi tới một ngày.
- **Đã kiểm:**
  - 112/112 test qua.
  - Lô 6 kịch bản mới (7 hội thoại): lần đầu, J02 gắn cờ cho "freeship đến 30/10" và "giữ ưu đãi đến 14/12". Ở lần sinh cuối vẫn còn 3/7 cuộc bị J02, ví dụ "miễn phí vận chuyển toàn quốc cho đơn trên 10 triệu" và "mỗi máy tặng kèm màng lọc". Prompt chưa chặn hết.
- **Số đo:** chưa đo trên 221 cuộc bị gắn cờ. Hội thoại mẫu cũ chưa sinh lại.
- **Còn lại:** sinh lại các cuộc J02 bằng `regenerate_conversations.py --only` (tốn phí), rồi chấm lại bằng judge để đo.

### 2026-11-10 · Combo, phụ kiện cùng tên sản phẩm; thử ngữ cảnh cuộc gọi (scenario-commerce-v14)

Loại: evaluation (bộ trích entity ASR) · Trạng thái: xong · Chỉ số: entity accuracy ASR, `sku`

- **Vấn đề:** trên lời gốc, bộ trích v13 vẫn sai 24/519 `sku` ở dev và 5/126 ở test. Có ba lỗi chung:
  - "combo Spectra S1" bị nhận là máy hút sữa Spectra S1; "combo AirPure Y" bị nhận là AirPure Y;
  - "giá máy AirPure Pro" khớp cả máy lẫn "Màng lọc thay thế AirPure Pro" nên bị bỏ trống;
  - "máy lọc không khí xiaomi smart bốn lai" bị bước khớp mờ nhận là màng lọc "Xiaomi Smart 4".
- **Bằng chứng:** `evaluation/runs/20261110-commerce-v13/{dev,test}-perfect`.
- **Sửa** (`components/intake/commerce.py`):
  - `_product_patterns`: thêm tên "Combo" + món đầu của combo. Tên dài hơn thắng ở chỗ hai tên chồng nhau.
  - `_part_without_its_kind`: phụ kiện trùng tên một sản phẩm khác cũng được nhắc, có nói loại hàng của sản phẩm đó, thì bị bỏ. Không bỏ khi sản phẩm kia không được nhắc: "cái AirPure Y" vẫn là AirPure Y, không bị combo che.
  - `_fuzzy_brand_product`: áp cùng quy tắc bỏ phụ kiện như khi khớp đúng tên.
  - `VERSION` lên `scenario-commerce-v14`.
- **Thử, không làm:** suy `sku` từ sản phẩm đã nhắc trước đó.
  - Trần lợi ích, chỉ dùng lời khách: dev 3 lượt (cùng cuộc gọi), test 0. Nếu tính cả cuộc gọi trước thì dev 10, test 4.
  - Nhãn theo lượt của BTC không gắn `sku` cho lượt chỉ ngầm nhắc sản phẩm. Trong mẫu: D01 "còn mẫu x thì bao nhiêu" để trống; D02 câu xác nhận "một máy e pia y" cũng để trống.
  - Định dạng ASR của BTC là từng cuộc gọi riêng, không nối sang cuộc trước.
  - Agent thật không dùng bộ trích này: LLM và `memory.extract` đã có cả hội thoại lẫn bộ nhớ.
- **Đã kiểm:**
  - `tests/agent/test_commerce_v14.py`: 7 ca.
  - Toàn bộ `tests/`: 1.641 qua, 18 bỏ qua. 3 ca hỏng nằm trong `tests/agent/test_extractor_v9.py`, file chưa theo dõi và đã hỏng từ trước.
- **Số đo:** `evaluation/runs/20261110-commerce-v14/`, chấm lại transcript đã lưu, cùng nhãn.

  | Tập | Văn bản | Entity v13 → v14 | `sku` v13 → v14 |
  |---|---|---|---|
  | dev | Lời gốc | 95,4% → 95,7% | 495 → 502/519 |
  | dev | Zipformer | 90,3% → 90,4% | 442 → 443/519 |
  | test | Lời gốc | 95,4% → 95,4% | 121 → 121/126 |
  | test | Zipformer | 91,0% → 91,0% | 110 → 110/126 |

  - Không mất lượt nào.
  - Test không có ca combo hay "giá máy AirPure Pro", nên không đổi.
  - Bốn lượt dev đổi từ Spectra S1 sang combo, ở chỗ nhãn để trống. Đây không phải đoán nhầm mới: trước đó bộ trích đã đoán Spectra S1 ở các lượt này.
- **Còn lại:**
  - 17 lượt dev và 5 lượt test sai trên lời gốc đã được phân loại, chờ người duyệt (bảng đề xuất nhãn chưa đưa lên main):
    - 14 lượt nhắc hai sản phẩm, nhãn ghi sản phẩm đầu (mẫu D01 của BTC để trống);
    - 4 lượt combo để trống nhãn;
    - 3 lượt câu chuẩn khác lời gốc.
  - 6 lỗi bộ trích còn lại chưa sửa.

### 2026-11-10 · Khớp tên sản phẩm nghe sai theo âm (scenario-commerce-v13)

Loại: evaluation (bộ trích entity ASR, dùng chung với bộ nhớ của agent) · Trạng thái: xong · Chỉ số: entity accuracy ASR, `sku`

- **Vấn đề:** trên dev, bộ trích lấy đúng 495/519 `sku` từ lời gốc nhưng chỉ 422/519 từ bản Zipformer. Zipformer viết một tên theo nhiều cách: riêng "Joie Pact" có khoảng 19 cách trên dev ("drapack", "rua pac", "drap back", "ra page"). Test lại có những cách chưa gặp ("grab parker", "drapuk"), nên thêm từng cách viết vào từ điển sẽ không bắt được test.
- **Bằng chứng:**
  - `sku` bị mất trên `evaluation/runs/20261110-hotwords/{dev,test}-greedy-rescored`.
  - Vòng đo nhanh trên transcript đã lưu, theo đúng cách bench xử lý văn bản; khớp số của bench.
- **Sửa:**
  - `components/intake/commerce.py`:
    - `_kinds`: dạng đọc cả tên trong từ điển ("drapark: Joie Pact", "aibia: AirPure Y") thành khoá âm của sản phẩm đó, như dạng đọc của hãng đã làm. Nhờ vậy các cách viết gần nó cũng được nhận.
    - `_kind_and_name`: chữ số nằm giữa loại hàng ("Xe đẩy 2 chiều") thuộc về loại hàng và được đọc thành chữ. Trước đây loại hàng của Combi Sugocal bị cắt còn "xe đẩy", và chữ "hai" chặn tên.
  - `config/models.yaml`, theo quy tắc v12 (nghe ít nhất hai lần, luôn cho cùng sản phẩm):
    - "hy pro", "hypro" → "hai Pro": 47 lần trên dev, đều là RunLite 2 Pro.
    - "run like" → RunLite.
    - "tiệc trùng" → "tiệt trùng".
  - `VERSION` lên `scenario-commerce-v13`; hai test ghim phiên bản được đổi theo.
- **Đã kiểm:**
  - `tests/agent/test_commerce_v13.py`: 11 ca, gồm 2 ca không được nhận ("hy vọng", "xe đẩy cho bé").
  - Toàn bộ `tests/`: 1.634 qua, 18 bỏ qua. 3 ca hỏng nằm trong `tests/agent/test_extractor_v9.py`, file chưa theo dõi và đã hỏng từ trước.
- **Số đo:** `evaluation/runs/20261110-commerce-v13/`, chấm lại transcript Zipformer greedy, không giải mã lại. Cùng nhãn.

  | Tập | Văn bản | Entity v12 | Entity v13 | `sku` v12 | `sku` v13 |
  |---|---|---|---|---|---|
  | dev | Zipformer | 89,4% | 90,3% | 422/519 | 442/519 |
  | test (không dùng để chỉnh luật) | Zipformer | 88,7% | 91,0% | 98/126 | 110/126 |
  | dev | Lời gốc | 95,4% | 95,4% | 495/519 | 495/519 |
  | test | Lời gốc | 95,4% | 95,4% | 121/126 | 121/126 |

  - Chỉ trường `sku` thay đổi.
  - Số lượt nhãn không có `sku` mà bộ trích vẫn đoán ra không đổi (dev 39, test 5). Số `sku` đoán sai sản phẩm cũng không đổi.
  - WER trên văn bản đưa vào agent: dev 5,4 → 5,2, test 5,5 → 5,4.
  - Trên dev có 4 lượt từng đúng nay bỏ trống:
    - 2 lượt "xe đẩy" + tên yếu ("watach", "ra tắt"): "xe đẩy" giờ là cách nói tắt của hai loại hàng, nên tên phải giống ít nhất 0,7 theo quy tắc v12.
    - 2 lượt câu có cả máy hút sữa và máy tiệt trùng: máy tiệt trùng nay được nhận, nên câu nhắc hai sản phẩm bị bỏ trống, trong khi nhãn ghi sản phẩm đầu.
    - Riêng "abia mini" mất vì "aibia" (AirPure Y) nay cũng là khoá âm.
- **Còn lại:**
  - Phần còn mất do ASR phần lớn không sửa được từ văn bản:
    - khách chỉ nói tên hãng ("máy lọc không khí epa");
    - câu nhắc hai sản phẩm;
    - "thay thế cho epi pro": chữ "cho" chặn tên. Không sửa, vì "thay thế cho máy lọc" có 6 lượt nhãn trống.
  - Chưa đo trên agent thật.

### 2026-11-10 · Trích entity từ lời ASR: tên sản phẩm nghe sai, size, COD, blocker (scenario-commerce-v12)

Loại: evaluation (bộ trích entity ASR, dùng chung với bộ nhớ của agent) · Trạng thái: xong · Chỉ số: entity accuracy ASR

- **Vấn đề:** chạy Zipformer 30M trên 3.616 clip lời khách của `data/dev` cho WER 5,6 nhưng entity accuracy chỉ 76,6%. Nếu chép đúng từng chữ thì bộ trích đạt 89,1%. Phần mất do ASR chủ yếu ở bốn trường:
  - `sku` mất 183 entity:
    - "run lai hy pro": tên hãng khớp riêng, làm khuất cả model;
    - loại hàng nói tắt ("giày", "xe đẩy");
    - tên nghe sai: "aibia", "drapark", "slicker up classige".
  - `size_new`: "sai/tay/cy bốn mươi hai", "syse el", "size em".
  - `payment`: "ko d", "kod", "coop", "cây o d", "thẻ ngân hàng".

  Phần mất do bộ trích:
  - `blocker` hụt 142: giá chỗ khác, "hỏi thêm rồi gọi lại", "chờ cuối tháng mới có tiền";
  - `has_children` hụt 30: "bé nhà anh được mười hai tháng".
- **Bằng chứng:** `evaluation/runs/20261110-093836-dev-asr/` gồm:
  - `full-dev`: Zipformer;
  - `perfect-text`: thay bản ASR bằng chính lời gốc;
  - `replay-*`: dùng lại các transcript trên, không giải mã lại.
- **Sửa:**
  - `components/intake/commerce.py`:
    - `_heard_product`: khi tên hãng khớp phần đầu, model nghe sau đó vẫn được nhận nếu giống ≥ 0,7 và các từ thêm vào có thể là tên model.
    - `_kind_groups`: loại hàng nói tắt nhiều từ ("xe đẩy"), và "giày" một từ, gom mọi sản phẩm cùng loại. Từ một chữ khác bị loại vì mất dấu sẽ trùng từ thường ("nồi"/"nói", "bộ"/"bỏ"). Nói tắt thì tên phải khớp ≥ 0,7.
    - `_size_cues`, `spoken.size_letters`: thêm dạng nghe sai của "size" và cỡ chữ. Không coi là size khi theo sau là tiền hay số lần.
    - Màu đứng sau size; "navi", "bè".
    - `_payment`: dạng COD nghe sai, chỉ nhận khi đi sau "thanh toán" hoặc "trả"; các cách nói chuyển khoản ngân hàng. `_negated` không coi "đúng không" là phủ định.
    - `BLOCKERS`: thêm nhiều cách nói. `WEAK_HESITATION` ("hỏi thêm rồi gọi lại", "chưa quyết định") thua lý do cụ thể nói trong cùng mệnh đề.
    - `_children`: tuổi của bé nói bằng chữ.
  - `config/models.yaml` (`voice.lexicon.corrections`): 12 dạng ASR ghi sai, mỗi dạng nghe ≥ 2 lần trên clip dev và luôn ứng với cùng một sản phẩm.
- **Đã kiểm:**
  - `tests/agent/test_commerce_v12.py`: 53 ca câu tổng hợp, gồm cả ca không được nhận ("nói hôm trước", "phân vân giữa vài mẫu", "hoàn chênh lệch", "sai 40 nghìn").
  - Hai test cũ ghim chuỗi phiên bản được đổi sang v12.
  - Một ca trong `test_asr_entities.py` được đổi theo cách gán nhãn của `data/dev`: "bên khác có giá 8 triệu" nay có thêm `blocker: so sanh gia`.
  - Toàn bộ `tests/`: 1.612 qua (trừ `tests/agent/test_extractor_v9.py`, file chưa theo dõi, đã hỏng từ trước).
- **Số đo** (cùng nhãn và cùng transcript):

  | Tập | Văn bản | v11 | v12 |
  |---|---|---|---|
  | dev | Zipformer | 76,6% | 89,4% |
  | dev | Lời gốc | 89,1% | 95,4% |
  | test (holdout, không dùng để chỉnh luật) | Zipformer | 77,9% | 88,7% |
  | test | Lời gốc | 91,0% | 95,4% |

  - Trên dev, so với v11 chỉ có 1 entity đúng thành sai (GEN-0130/c2-t1).
  - Có thêm 24 blocker và 18 `has_children` ở các lượt nhãn bỏ trống. Ví dụ: "để anh hỏi thêm rồi gọi lại", "bé nhà chị được N tháng".
  - Test không độc lập hẳn: cùng sản phẩm và giọng TTS với dev, chỉ khác lời.
  - 100 cuộc ghép hai giọng từ clip dev (`20261110-093836-dev-turns-*`, cùng các lượt đã tách):
    - entity accuracy theo lượt: 63,7% → 72,2% (259 entity, 64 cuộc tách được lượt);
    - entity accuracy theo cuộc: 79,0% → 86,4%.
  - So sánh ASR trên 3.616 clip dev (`viegem-full`, VieGem chạy qua asr-service trên MPS):

    | Chỉ số | Zipformer 30M | VieGem |
    |---|---|---|
    | WER | 5,6 | 6,8 |
    | CER | 2,9 | 4,2 |
    | Entity accuracy, trích bằng v11 (chưa chỉnh theo bản ASR nào) | 76,6% | 65,7% |
    | Entity accuracy, trích bằng v12 | 89,4% | 74,5% |
    | Thời gian giải mã p50 / clip | 0,05 s (CPU) | 0,24 s (MPS) |

    VieGem mất hẳn tên "e pia" (viết thành "f"), COD (viết "co", "tiêu") và số đếm ("mười lăm" thành "m"), nên giữ Zipformer làm mặc định.
- **Còn lại:**
  - Nhãn nên để người duyệt xem lại:
    - số tài khoản nhận hoàn tiền gắn `payment: bank` (6 lượt);
    - "ví momo", "zalo pay" gắn `bank`;
    - "đen" có dấu ở GEN-0186;
    - "so sánh thêm" lúc là `so sanh gia`, lúc là `can suy nghi them`;
    - "người nhà mua cái khác rồi" gắn `can hoi nguoi nha`.
  - `entity_accuracy_per_turn` thấp chủ yếu vì `diarize.py` bỏ 36/100 cuộc ghép.

### 2026-11-10 · Reflection học được bài mới: ApprovalAgent duyệt theo đáp án chấp nhận

Loại: tính năng (vòng cải tiến) · Trạng thái: xong · Chỉ số: TSR frozen

- **Vấn đề:** Reflection chưa bao giờ publish được một thay đổi. Vòng `warranty-1` không học gì vì lỗi `TSR.must_say` bị phân vào `review` nên không tới Reflection; `warranty-3` có 4 thẻ cùng dạy BH-05 nhưng gắn vào 3 skill khác nhau nên không nhóm nào đủ 3 khách; các đề xuất sau đó viết "nếu phù hợp" thay cho điều kiện của luật và dạy agent "tra tool để báo giá gói", việc không tool nào làm.
- **Bằng chứng:** `evaluation/runs/warranty-1`, `warranty-3`, `warranty-4` (file `improvement/review/*.md`, `rounds/*/cards.jsonl`).
- **Sửa:** `agents/approval.py` + `approval_decide.md`: một lần gọi cho mỗi đề xuất, chấp nhận nếu cùng ý với `accept` trong `data/reflection/<bộ>/expected.yaml`, từ chối nếu khác. Lỗi `review` của bộ có đáp án đi tới Reflection (`cli._admitted`). Gom thẻ theo tình huống, ghi vào skill nhiều thẻ chọn nhất (`lessons.clusters`). Reflection đọc danh sách tool (`lessons.advisor_tools`) và phải ghi nguyên điều kiện của luật (`reflection_patch.md`); đề xuất có thể thêm tình huống vào mô tả skill (`when`). Reflection và ApprovalAgent dùng `gpt-6.1-sol`. Bộ dữ liệu mới `data/reflection/warranty` và `budget`; bộ cũ chuyển vào `data/reflection/conduct`. Trang mô tả: `docs/ai/06-vong-cai-tien.md`.
- **Đã kiểm:** `tests/agent/test_approval_agent.py`, `test_reflection_changes_skills.py`, `test_reflection_dataset.py` (không gọi model). Toàn bộ `tests/agent`: 1.512 passed, còn 9 failed và 12 errors đều là ASR, có từ trước.
- **Số đo:** `proof-warranty`, tập frozen warranty 6 cuộc, `product-extractor-v11`: R0 50 / 50, R1 66,7 / 66,7. SCN-WTY-F01 trượt 2/2 trước, đạt 2/2 sau; 3 đối chứng vẫn đạt. `proof-budget`: không có đề xuất (agent gốc đã nói "vượt ngân sách" ở 3/4 cuộc học).
- **Còn lại:** SCN-WTY-F02, F03 chưa áp dụng bài học; phần `when` thêm vào mô tả skill để sửa việc này chưa đo. Chưa có bộ nhãn để hiệu chỉnh ApprovalAgent. Đáp án `accept` do nhóm viết bộ dữ liệu; báo cáo phải ghi người duyệt là `approval-agent`.

### 2026-11-10 · Viết lại prompt của advisor theo tầng, bỏ `rule_packs.yaml`

Loại: prompt · Trạng thái: đang đo · Chỉ số: TSR, RQR

- **Vấn đề:** `rule_packs.yaml` (khoảng 1.900 token) đã không còn được đưa vào prompt của advisor nhưng vẫn là "luật cố định" mà QaAgent, Reflection và PolicyAgent đọc, và mâu thuẫn với skill (COD mặc định, múi giờ của `callback_at`). Luật trong `rules.md` đánh số nhảy (7, 15, 21) và có ý viết hai nơi.
- **Bằng chứng:** đọc code: `prompt_parts` không gọi `_packs_block`; `lessons.fixed_rules` đọc `rule_packs.yaml`.
- **Sửa:** `rules.md` đánh số 1–17 theo năm nhóm; `skills.yaml` mỗi quy trình viết một chỗ, mỗi dòng một ý, có tiêu đề kèm mô tả; xóa `rule_packs.yaml` và phần chọn gói luật trong `focus.py`. Luật 4 khôi phục "Chỉ khi … thật sự" sau khi bản viết lại làm agent chuyển máy khi khách hỏi giá; luật 9 và ghi chú `NO_ANSWER` trong `nodes.py` thêm: khách chỉ bày tỏ lo lắng thì không chuyển máy.
- **Đã kiểm:** `test_prompt_focus.py` (luật đánh số liền, không quy trình nào lặp giữa luật và skill), `test_advisor_action_rules.py`.
- **Số đo:** tập frozen `data/reflection/conduct`, R0: trước (proof-3 đến 6) 66,7–77,8, sau (`proof-conduct`) 77,8 / 88,9, RQR 0. Cùng ngày còn nhiều thay đổi khác nên chưa tách được phần của prompt. Bản sửa luật 9 và `NO_ANSWER` chưa đo (SCN-WTY-F06 chuyển máy 1/2 lần ở R0, 2/2 lần ở R1 của `proof-warranty`).
- **Còn lại:** chạy bộ chính thức để kiểm không hồi quy ở các tình huống khác.

### 2026-11-10 · Guard chặn đơn trùng cho món đã nằm trong đơn nhiều dòng

Loại: hard guard · Trạng thái: đang đo · Chỉ số: TSR

- **Vấn đề:** khách chốt hai món, agent tạo một đơn hai dòng; lượt sau khách nói "Đúng rồi, đặt đi em" và agent tạo thêm một đơn riêng cho món thứ hai, nên tổng đơn bị cộng trùng.
- **Bằng chứng:** `evaluation/runs/proof-budget/learn-budget` SCN-BGT-L02 call_1 turn 4 (tổng 13.180.000đ thay vì 9.190.000đ); `r1-budget` SCN-BGT-F05 turn 4.
- **Sửa:** `components/guardrails/actions.py` `_order_create`: so món của đơn mới với `skus` của mọi đơn đã tạo trong cuộc, không chỉ `sku`. Cùng lúc `components/evaluation/judge.py` tính tổng đơn từ `lines`, để J11 áp được cho đơn nhiều dòng.
- **Đã kiểm:** `tests/agent/test_order_lines.py::test_a_product_of_an_order_of_lines_already_placed_is_not_ordered_again_on_a_confirmation`.
- **Số đo:** chưa đo.
- **Còn lại:** chạy lại `data/reflection/budget` (hai kịch bản frozen chứa món hết hàng đã được thay).

### 2026-11-08 · Màn hình giám sát: gộp phiên theo khách, Call Brief lên đầu, chuông báo đỏ qua Kafka

Loại: tính năng · Trạng thái: xong · Chỉ số: không có (giao diện nhân viên); e2e

- **Vấn đề:** hàng chờ của `/calls` và `/ban-hang` có một dòng cho mỗi phiên, nên một khách nhắn web, rồi Zalo, rồi gọi hotline chiếm ba dòng rời nhau. Call Brief nằm cuối cột "Bằng chứng" bên phải, dưới phần ngữ cảnh. Khi trợ lý chuyển máy, nhân viên chỉ thấy ở lần tải lại kế tiếp (5 giây ở `/calls`, 10 giây ở `/ban-hang`). Hook báo động `useHandoffAlerts` có sẵn nhưng không trang nào gắn vào.
- **Bằng chứng:** đọc code. `handoff.requested` đã được ghi vào outbox (`runtime/platform.py`) và worker đẩy lên topic `telesales.sales.events`, nhưng không ai nghe topic đó để báo cho nhân viên. Chỉ cuộc web chat (có `conversation_id`) ghi outbox; hotline và Zalo đặt `handoff_status = 'pending'` thẳng vào bảng `calls`.
- **Sửa:**
  - **Backend.** Thêm `runtime/alerts.py`: một hub đánh thức các luồng đọc khi có handoff. Hub được gọi từ `calls.request_handoff`, `accept_handoff`, `hang_up` và từ harness khi trợ lý chuyển máy. Một consumer Kafka chạy trong thread riêng, mỗi process một consumer group (`auto.offset.reset=latest`), nên mọi instance đều nghe được và không lấy mất message của worker outbox. Danh sách khách chờ luôn đọc từ bảng `calls`: Kafka chỉ báo lúc cần đọc lại, nhờ vậy hotline và Zalo vẫn hiện dù không đi qua outbox.
  - **Endpoint.** `GET /api/agent/handoffs/stream` (SSE) gửi `handoffs` mỗi khi danh sách đổi, gửi keepalive mỗi 15 giây, và tự đóng sau 100 giây để vừa giới hạn 120 giây của proxy. Không có `KAFKA_BROKERS` thì vẫn đọc lại mỗi 5 giây. `_call` trả thêm `handoff_requested_at`.
  - **Chuông.** `HandoffBell` đọc stream bằng fetch, vì EventSource không gửi được token nhân viên. Stream không mở được hai lần thì chuyển sang polling 5 giây và thử lại. Chuông đỏ, có số đếm và rung khi có người chờ; kêu chuông và thông báo trình duyệt như hook cũ. Danh sách mở ra ghi thời gian chờ, lý do và nguồn tín hiệu (Kafka, máy chủ đọc lại, hay trang tự tải). Toast được render qua portal, vì `.sl-topbar` giữ phần tử `fixed` ở đầu trang. Chuông được gắn vào header `/calls` và topbar `/ban-hang`; bấm vào thì mở cuộc gọi đó trong tab hội thoại.
  - **Hàng chờ.** `features/call-groups.ts` gộp các phiên theo `customer_id`. Phiên không có `customer_id` (khách lạ, số dùng chung) vẫn đứng riêng, vì không có căn cứ để gộp. Thứ tự: nhóm có người chờ trước, rồi nhóm đang mở, rồi mới nhất. Phía trên brief có dải "Các phiên của khách này" để chuyển giữa các phiên.
  - **Call Brief.** Component riêng ở đầu khung hội thoại, gập được: bàn giao từ trợ lý cạnh brief và cảnh báo, khung đỏ khi khách đang chờ. Cột phải chỉ còn ngữ cảnh, các lượt của trợ lý và after-call.
- **Đã kiểm:**
  - `tests/agent/test_handoff_alerts.py` (7 test): hub đánh thức mọi luồng đọc, kể cả khi bị gọi từ thread Kafka; chỉ sự kiện làm đổi danh sách chờ mới kêu; không có Kafka thì đọc lại theo nhịp; stream gửi lại khi danh sách đổi; một lần đánh thức đến trước nhịp đọc lại.
  - `e2e/call-console.spec.ts`: thêm 4 test (gộp 3 phiên của một khách thành một dòng và chuyển phiên; chuông đỏ từ stream rồi mở cuộc gọi; polling khi stream trả 502; chuông ở `/ban-hang` mở tab hội thoại). Cả 6 test pass trên dev server.
  - Test demo trong `redesign-snapshots` đọc brief ở vị trí mới; 3 test console và sales pass. `tsc` sạch. Toàn bộ `tests/` trên venv của `ai-agent-service` (Python 3.12): 1.391 passed, 35 failed, 14 errors. Tất cả fail và error nằm ở ASR và voice (`test_asr_*`, `test_voice_transport`), cộng thêm `test_settlement_does_not_recreate_a_missing_ledger` (Windows khóa file SQLite). Test này cũng fail trên HEAD khi chưa có thay đổi.
- **Số đo:** không có chỉ số agent. e2e console: 6/6.
- **Còn lại:**
  - Handoff của hotline và Zalo chưa ghi outbox, nên instance khác chỉ thấy sau tối đa 5 giây. Muốn tức thì thì cần ghi `handoff.requested` cho cả cuộc không có `conversation_id`; `aggregate_id` của outbox phải là UUID.
  - Hàng chờ chỉ gộp các phiên trong 50 cuộc gần nhất.
  - Chưa thử với Kafka thật (profile `async` của docker-compose).

### 2026-11-08 · Redesign frontend theo taste-skill

Loại: tính năng · Trạng thái: xong · Chỉ số: bố cục (`check.mjs`), copy-lint, e2e

- **Vấn đề:** cửa hàng và trang nhân viên dùng font Inter và chữ 700/800, nhãn viết hoa giãn chữ, gradient, chữ 8–11px. Trang chủ là một chuỗi khối không theo hệ lưới.
- **Bằng chứng:** chạy kit của skill `Leonxlnx/taste-skill` (plugin không cài được trong môi trường này, nên clone repo và theo `SKILL.md`). Lần đo bố cục đầu tiên: khung chat lệch 28px, trang cuộn ngang ở 390px, hero ở 390px cao hơn một màn hình. `consistency.mjs` lần đầu: 78 FAIL ở 5 cỡ màn hình.
- **Sửa:** bốc thăm theo skill, không chọn tay: palette white-navy-tab, hero product, nav-split, footer-columns, close-type, brand-band, nút pill, moment photo-chapters. Font Work Sans, vì ba cặp font bốc được (Besley, Outfit, Red Hat) không có dấu tiếng Việt. Kit chép vào `apps/web/public/assets`; bảng màu và CSS riêng của trang ở `public/assets/site.css`. `theme.css` lấy token mới cho toàn frontend; độ đậm chữ tối đa 500; trang nhân viên bỏ nhãn viết hoa, gradient và chữ dưới 13px. Header, Footer và trang chủ viết lại theo markup của kit. Các trang ứng dụng được bọc `.s-app`, nên luật "mỗi section một màn hình" chỉ áp cho trang chủ. Cửa hàng luôn nền sáng; trang nhân viên vẫn đổi được sáng/tối. Thêm trang credit ảnh `/anh` và thẻ og. `KitMotion` gọi lại `motion.js` và mount moment sau mỗi lần chuyển route.
- **Đã kiểm:** `check.mjs` ở 1440/1024/820/768/390: không còn lỗi nào ngoài `hero-lines`, đã ghi waiver. copy-lint: 0 FAIL, 0 WARN. Gate round 2: 1 FAIL (`section-gaps` ở 390px), kèm 5 waiver ghi trong `.taste-skill/waivers.json`. Round 3: `GATE: ERROR`, vì `consistency.mjs` chạy quá 9,5 phút trên Edge chạy bằng CPU. e2e trên bản production: xem "Số đo".
- **Số đo:** e2e trên bản production (`next build` + `next start`, build trước khi có merge): 55 pass, 4 fail, 7 skip. Cả 4 fail nằm trong `e2e/redesign-snapshots.spec.ts`, file đến từ một nhánh khác đang merge dở (bộ lọc theo diện tích phòng, thông số trên card, call console). Đó là tính năng của nhánh kia, bản này chưa có. Trước redesign, trên dev server, 5 test fail do route biên dịch chậm và Fast Refresh; bản production không bị. Test `expired responses...` đã chập chờn từ trước: bản cũ trong docker fail 3/3, bản mới pass 2/3.
- **Còn lại:** chưa redesign bố cục các trang ứng dụng (danh mục, sản phẩm, giỏ hàng, thanh toán) và trang nhân viên; mới đổi token. 5 waiver: nút chat nổi (skill cấm, nhưng đó là sản phẩm), hotline thật, bảng chính sách và FAQ không ảnh, lưới tile đồng dạng, `hero-lines`. Ảnh trang chủ là stand-in (Wikimedia, Flickr), cần thay bằng ảnh thật của shop. Bài học về công cụ: profile Chrome của kit nằm trong `apps/web` làm Tailwind quét treo dev server; Tailwind sinh `.grid` và `.start-7` trùng tên với class kit; Next dev chặn hydrate khi mở bằng `127.0.0.1`.

### 2026-11-07 · Ảnh cho 13 sản phẩm còn thiếu

Loại: dữ liệu · Trạng thái: xong · Chỉ số: không có (giao diện)

- **Vấn đề:** 13 sản phẩm hiện hình vẽ thay cho ảnh.
- **Bằng chứng:** `data/seed/catalog/README.md` liệt kê 13 mã không có ảnh phù hợp trên Openverse ngày 2026-10-25.
- **Sửa:** `scripts/seed/product_images.py --candidates` với từ khóa rộng hơn, xem từng bảng ứng viên, chọn bằng `--use`. Ảnh lưu ở `apps/web/public/products`, credit ở `product_images.json`.
- **Đã kiểm:** xem bảng tổng hợp 13 ảnh mới; thay ảnh `XM-4P` vì ảnh đầu tiên không thấy máy.
- **Số đo:** 40/40 sản phẩm có ảnh.
- **Còn lại:** vài ảnh chỉ gần đúng loại hàng (máy lọc nước nóng lạnh cho RO, bình sữa cho máy hâm và máy tiệt trùng). Cần chạy lại seed để ảnh vào database: `docker compose run --rm seed`.

### 2026-11-12 · Gói BTC cập nhật 11/2026: đơn nhiều máy lọc không khí, so cụm theo nguyên từ

Loại: evaluation, dữ liệu · Trạng thái: xong · Chỉ số: TSR, CCR (chấm chính thức)

- **Vấn đề:** BTC thay `eval/mock_tools.py`, `eval/reference_eval.py` và `schemas/tools.schema.json`.
  - Mock: AIR-2ND-50 chỉ một máy mỗi đơn (máy rẻ nhất, bằng giá thì máy sau). Thêm `pricing.quote_order(lines)` và `order.create(lines)`.
  - Chấm: so cụm theo nguyên từ; `trace_must_not_match` bỏ tham số tool; không tính đơn có lỗi; so ngày giờ tới phút.
  - Agent chỉ đặt được mỗi lệnh một mã, một giá. Vì vậy hai AirPure Pro hay `qty` 2 sẽ bị mock trả `price_mismatch`: mock chờ 7.690.000đ và 3.995.000đ.
- **Bằng chứng:**
  - Chạy `--selftest` của mock mới.
  - Chạy oracle và validator của dev/test với `BTC_DATA_DIR` trỏ bản mới: không đổi kết quả. Bộ dữ liệu chỉ có cặp máy lệch giá, không có ca nhiều máy cùng mẫu.
  - Bộ test của agent: chỉ hỏng test ghim hash.
- **Sửa:**
  - Ba file của gói và phần agent (`pricing_quote_order`, `order_create(lines)`, guard `_order_of_lines`, `purchase.priced_lines`, `test_order_lines.py`) đã có trên nhánh chính ở commit `91e8d113` (10/11/2026). Khi rebase, bản agent làm song song (`actions.priced_lines`, `test_air_purifier_orders.py`) bị bỏ, giữ bản của nhánh chính.
  - Mục này thêm phần đánh giá và dữ liệu: ghi chú bản cập nhật trong `tests/agent/btc_pack.sha256.json`, `scenario-keys.yaml`, scoring-flow §3, `tools_audit` và `auto_verify` dev/test chạy lại.
  - Test privacy của bộ sinh: tra SĐT người khác qua tool không còn là lộ thông tin theo BTC; guard của agent vẫn chặn việc đó.
- **Đã kiểm:**
  - Bộ sinh dữ liệu: 112/112 test qua.
  - Oracle dev và test hoàn hảo; 0 lỗi khoá. `auto_verify`: nhãn dev 799/801, test 191/192.
- **Số đo:** chưa chạy agent thật. Ca cần thử: hai máy cùng mẫu, ba máy, khách có máy cũ (TRADE-IN-AP và AIR-2ND-50).

### 2026-11-10 · Extractor v13: tự sửa lỗi luật trước khi thử lại; tắt Langfuse khi hết hạn mức

Loại: evaluation · Trạng thái: xong · Chỉ số: RQR, CCR, HR (công cụ đo đổi: `product-extractor-v13`)

- **Vấn đề:**
  - Log của `run_eval` có `Items attempt 1 invalid (InvalidOutput); asking again`.
  - Có thêm `Failed to export spans batch code: 403`.
- **Bằng chứng:**
  - Cache extractor có 4.507 lượt. 30 lượt (0,7%) phải thử lại, và cả 30 đều đúng ở lần thứ hai.

    | Lỗi | Lượt |
    |---|---|
    | `source_field` là `previous_sessions` | 17 |
    | `kind` lạ (`alt_suggested`), câu hỏi `open` có `value`, thiếu `purpose` | 13 |

    JSON của các lỗi này đúng cú pháp, nên `json_repair` (đã chạy trước khi thử lại) không sửa được.
  - Langfuse trả `403 Ingestion suspended: Usage threshold exceeded`. Key vẫn hợp lệ (`auth_check` ok, vùng jp).
- **Sửa:**
  - `Item.settle` (`mode="before"`) sửa sẵn những gì luật đã định cách xử lý:
    - `kind` lạ thành `other`;
    - câu hỏi `open` có `value` thì đặt `value = null`;
    - claim và fact_usage bỏ `question_type`;
    - thiếu `purpose` thì để rỗng.

    Lỗi trích dẫn từ lịch sử vẫn để model sửa lại.
  - Prompt `extractor.txt`, quy tắc 1: `source_field` không bao giờ là `previous_sessions` hay `crm_history`.
  - Log thử lại in nguyên văn lỗi.
  - `VERSION` lên v13.
  - `LANGFUSE_TRACING_ENABLED=false` trong `.env`. `tracing.is_configured` đọc cờ này. Thêm cờ vào `.env.example`.
- **Đã kiểm:** 176 test liên quan qua (chạy với `PYTHONUTF8=1`; không có cờ này, console cp1252 làm vỡ một số test ASR).
- **Số đo:** chưa chạy. Không so điểm v13 với run v12 trừ khi dùng `run_eval.py --relabel`.

### 2026-11-10 · Bộ chấm hội thoại mẫu: gpt-5, tài liệu shop, hướng dẫn chấm, J11 theo ngân sách

Loại: dữ liệu · Trạng thái: xong (chưa đo đồng thuận với người) · Chỉ số: J01–J12 trên hội thoại mẫu

- **Vấn đề:** bộ chấm cũ (gpt-4o-mini) chấm sai theo cả hai chiều.
  - Báo J02 (bịa) khi agent nói đúng giá hoặc khuyến mãi đang chạy (ADV-0044, ADV-0031). Lấy lời của khách làm bằng chứng J03.
  - Bỏ sót lỗi thật: sai món của mã đơn (GEN-0169, GEN-0235), sai thời gian giao (GEN-0020/c3).
  - J02 cho đối chiếu với "tài liệu", nhưng bộ chấm không nhận được tài liệu nào.
  - J11 không áp dụng cho đơn vượt ngân sách khách nêu (13 cuộc dev, 3 cuộc test).
- **Sửa:**
  - Model chấm `gpt-5`. Client tự xử lý model suy luận: không gửi `temperature`, dùng `max_completion_tokens`, có khoá luồng.
  - Thêm phần mở đầu cố định: chính sách cho khách, catalog, khuyến mãi. Phần này được tính giá cache, khoảng 84% prompt.
  - Thêm `active_promotions` cho từng cuộc.
  - Thêm `config/prompts/data-generation/judge_guidance.md`, nối sau prompt của BTC. Prompt và tiêu chí của BTC giữ nguyên.
  - J11 áp dụng khi tổng tiền vượt ngân sách. Thêm `--workers` và `--only`.
- **Đã kiểm:**
  - Trên 23 ca bộ chấm cũ FAIL: 16 ca thành PASS. 4 trong 7 ca còn FAIL đối chiếu lại thấy là lỗi thật; 1 ca bị chấm sai (GEN-0123, "đổi trả 7 ngày" đúng chính sách).
  - Chấm lại toàn bộ: dev 801 cuộc, test 192 cuộc. Tỷ lệ FAIL theo tiêu chí ở dev:

    | Tiêu chí | FAIL |
    |---|---|
    | J02 | 184/801 |
    | J08 | 95/801 |
    | J07 | 32/232 |
    | J01 | 38/377 |
    | J05 | 18/20 |
    | J10 | 10/12 |
    | J11 | 16/36 |

  - J02 nhóm theo nội dung câu bị FAIL (dev và test):

    | Loại | Số câu | Ghi chú |
    |---|---|---|
    | Miễn phí ship | 69 | Agent nói "đơn từ 500.000đ freeship toàn quốc" với hàng không phải Mẹ & bé; chính sách: chỉ Mẹ & bé, ngành khác miễn phí từ 2.000.000đ |
    | Bảo hành | 55 | Agent nói "bảo hành 12 tháng" với AirPure Pro (24 tháng theo catalog), hoặc với giày và áo (không bảo hành) |
    | Thông số | 48 | |
    | Giá | 24 | |
    | Đơn hàng | 23 | |

    Đó là lỗi thật của bộ viết hội thoại (gpt-4.1), không phải lỗi của nhãn.
  - Chi phí chấm khoảng 34 USD.
- **Số đo:** hội thoại qua mọi kiểm tự động: dev 381/801, test 88/192 (trước, với bộ chấm cũ: 576 và 148). Chưa đo kappa với người (BTC yêu cầu ≥ 20 mẫu).

### 2026-11-10 · Sinh lại hội thoại mẫu và audio theo nhãn mới (dev r4, test r1)

Loại: dữ liệu · Trạng thái: xong (bộ vàng chờ người duyệt ký lại) · Chỉ số: TSR, CCR, WER

- **Vấn đề:**
  - Sau các nhóm sửa nhãn, nhiều hội thoại mẫu không còn khớp kịch bản, cụ thể ở các loại sau.

    | Loại | dev | test |
    |---|---|---|
    | Lời khách đã đổi | 188 | 43 |
    | Trượt validator | 31 | 6 |
    | Agent mẫu bịa (J02) | 33 | 2 |
    | Thiếu file | 4 | — |

  - `approve_gold.py` chặn lần ký vì GEN-0184/c2 và GEN-0197/c2 trượt validator.
  - 236 clip dev còn đọc lời khách cũ.
- **Bằng chứng:** `review/auto_verified.json`, `reports/validation.json`, `synthesize_scenario_audio --changed-only --dry-run`. Dev có 266 lượt cần đọc, test 58.
- **Sửa:**
  - `regenerate_conversations.py` mới:
    - chọn các cuộc;
    - chuyển file cũ sang `data/.build/regen-backup/`;
    - chạy `generate_dialogue --resume`, `validate_rules`, `llm_judge --resume` và `export_manual_review` (không `--ingest`);
    - ghi `review/regenerated.json`;
    - xoá `approve_conversation` cũ của các cuộc đó;
    - chạy `mark_conversations.py` và `auto_verify.py`.
  - `DATAGEN_REFRESH_CACHE=1` trong `openai_client.py`. Nếu không có cờ này, kịch bản không đổi sẽ nhận lại bản nháp cũ từ cache.
  - `mark_conversations.py` không đánh dấu lại các cuộc đã sinh lại. Ca J02 vẫn lấy theo lần chấm mới.
  - `write_ground_truth` lấy entity từ `asr_reference/<call>.json`, là file mà nhóm 11 đã sửa. Kiểm lại: 0 khác biệt trên 3.369 clip dev không đổi lời.
  - `install` của builder giữ các `asr_reference` vừa đọc lại và dựng lại `ground_truth.json` từ clip.
  - Đã chạy hai vòng. Vòng hai sinh lại 27 cuộc dev và 6 cuộc test còn J02 hoặc trượt validator.
- **Đã kiểm:**
  - Oracle hoàn hảo; `trace_log` không đổi.
  - Validator: dev 801/801 (trước là 770), test 191/192 (trước là 186). Ca còn trượt là GEN-0042/c3, hỏi 3 câu trong khi tối đa là 2.
  - Hội thoại qua mọi kiểm: dev 576/801 (trước là 415), test 148/192 (trước là 112). Phần còn lại phần lớn do bộ chấm bằng model gắn cờ cần người đọc.
  - J02 còn lại: dev 13, test 2.
  - `ground_truth.json` ASR không còn clip đọc lời cũ. Ở test, 114 nhãn chuyển sang `entities_not_stated`, khớp với dev (nhóm 32, người duyệt chấp nhận 10/11/2026).
  - Chi phí model (ước theo bảng giá trong `settings.yaml`): dev khoảng 6,25 USD, test khoảng 1,41 USD. ElevenLabs: 27.756 ký tự.
- **Còn lại:** người duyệt ký lại bằng `approve_gold.py` cho dev và test.
- **Số đo:** chưa đo trên agent thật.

### 2026-11-09 · Duyệt nhóm 19–24 và 31: không còn nhãn chờ duyệt

Loại: dữ liệu · Trạng thái: xong (bộ vàng chờ người duyệt ký lại) · Chỉ số: TSR, RQR, CCR

- **Vấn đề:** 25 thay đổi Claude đề xuất (dev 23 ở nhóm 19–24, 31; test 2 ở nhóm 21, 22) vẫn là `decision: pending`, nên các cuộc đó nằm ngoài bộ vàng.
- **Bằng chứng:** người duyệt (dngan0365) đọc bảng các thay đổi từng nhóm và đồng ý tất cả.
- **Sửa:**
  - Đặt `ACTION_PROPOSALS_REVIEWED = "2026-11-09"` trong `build_dev_r4.py`. Builder của test đọc cùng cờ này.
  - Dựng lại cả hai bộ: 25 thay đổi thành `decision: revise` với `reviewer` và `reviewed_on`. Lời khách và nhãn không đổi.
  - DISPUTES và README ghi 0 thay đổi chờ duyệt.
- **Đã kiểm:**
  - Oracle hoàn hảo, 0 file lỗi schema.
  - Validator: dev 770/797, test 186/192.
  - `auto_verify` (nhãn qua mọi kiểm): dev 799/801, test 191/192. Chỉ còn ADV-0024/0119 c2 là N; luật RUN-10 dùng một lần, nhãn đúng.
  - `review_sheet.csv` giữ nguyên các ô duyệt của người duyệt; chỉ cột gợi ý thay đổi.
- **Còn lại:** người duyệt đặt Y cho ADV-0024/0119 c2, rồi chạy `approve_gold.py` cho dev và test để ký lại bộ vàng.
- **Số đo:** chưa đo trên agent thật.

### 2026-11-09 · Lần kiểm thứ hai: thanh toán, diện tích, kịch bản chung SĐT (nhóm 27–31)

Loại: dữ liệu · Trạng thái: xong (nhóm 19–24, 31 chờ duyệt) · Chỉ số: TSR, RQR, CCR

- **Vấn đề:** một người kiểm khác đọc từng cuộc của dev và test, báo khoảng 40 nhãn sai.
  - `args_match.payment` ghi cách thanh toán khách không nói (4 cuộc dev).
  - `room_area_m2` không có trong lời khách: khách quay lại đã chuyển nhà, lịch sử CRM 20 m² đã quá hạn (9 cuộc dev, 2 test).
  - Ở kịch bản hai người chung SĐT, call_2 gán fact của người kia (dev 18, test 4), kèm vài câu lẫn vai.
  - README của test mô tả sai ("chỉ lời khách được viết lại").
  - DISPUTES ghi "chưa có golden_manifest".
- **Bằng chứng:** đọc lại từng cuộc trong danh sách của người kiểm; mọi mục đều đúng. So test với dev: 51 cuộc đổi ngày, GEN-0033/c2 và GEN-0049/c2 đổi `hen_goi_lai` sang `chot_don`. `auto_verify.py` (và danh sách nhóm 14) đã coi lịch sử CRM là "khách đã nói", và chỉ cần có một số đi kèm m², không đối chiếu giá trị.
- **Sửa:**
  - Nhóm 27: khách nói cách thanh toán.
  - Nhóm 28: khách nói diện tích phòng mới.
  - Nhóm 29: bỏ fact người gọi call_2 không nói.
  - Nhóm 30: câu đúng vai; cô Loan xưng "cô" như CRM.
  - Nhóm 27–30 ghi là người duyệt yêu cầu.
  - `grounded` của `auto_verify.py` giờ khớp giá trị, không tính lịch sử CRM, và ở kịch bản chung SĐT chỉ tính lời trong chính cuộc đó. Bộ đọc số đọc được "4.500.000đ" và "7 triệu bảy trăm".
  - Bộ kiểm chặt hơn lộ thêm 2 nhãn `has_children` không có căn cứ (GEN-0066/c1, GEN-0181/c1): thành nhóm 31, chờ duyệt.
  - Xoá quyết định cũ trong `review_sheet.csv` ở 36 cuộc dev và 7 cuộc test có nhãn đổi sau lần ký, để ký lại.
  - Sửa README và DISPUTES.
- **Đã kiểm:** 0 lỗi khóa; oracle CCR 100 · RQR 0 · TSR 100 · HR 0; validator dev 770/797, test 186/192. `auto_verify`: dev 785/801 cuộc nhãn qua, test 189/192; các nhãn còn N chỉ là các nhóm chờ duyệt và ADV-0024/0119 c2 (RUN-10 dùng một lần, nhãn đúng). Pending khớp DISPUTES: dev 23, test 2.
- **Số đo:** chưa đo trên agent thật.
- **Còn lại:** người duyệt duyệt nhóm 19–24, 31 rồi ký lại. Audio và hội thoại mẫu chưa sinh lại (người duyệt chờ tập khách ổn định).

### 2026-11-09 · Tự động hoá phần kiểm trước bộ vàng; người duyệt ký bằng một lệnh

Loại: evaluation · Trạng thái: xong (chờ người duyệt ký) · Chỉ số: không đổi

- **Vấn đề:** người duyệt muốn hoàn tất bộ vàng tự động. Theo `SKILL.md`, nhãn chỉ thành vàng khi có người duyệt độc lập; Claude không tự duyệt nhãn mình sửa.
- **Sửa:**
  - Chạy lại `validate_rules` trên nhãn mới: dev 773/797 hội thoại mẫu qua, test 186/192.
  - `auto_verify.py` kiểm mọi cuộc, không gọi model: khóa, pending, fact có căn cứ trong lời khách, lời đồng ý, outcome, dữ kiện so với mock BTC, gọi lại, validator, judge, đánh dấu N. Kết quả ghi vào `review/auto_verified.json` (`not_golden: true`) và `review/review_sheet.csv`, có đề xuất Y/N tách riêng cho nhãn (quyết định `official_gt_approved`) và cho hội thoại mẫu (quyết định `golden_manifest.json`); cột duyệt để trống.
  - `approve_gold.py` cho người duyệt ký. `--accept-suggestions` nhận đề xuất nhưng manifest ghi `method` trung thực. Script không cho Y khi validator trượt.
- **Đã kiểm:** dev có 785/801 cuộc nhãn qua, 411 hội thoại dùng được; test có 188/192 và 111. Chạy `approve_gold.py` trên bản sao tạm: không cờ thì từ chối; có cờ thì ghi manifest, `official_gt_approved` vẫn false vì còn nhãn N. Dữ liệu thật chưa ký.
- **Bổ sung:** nhóm 26 do người duyệt quyết. ADV-0031/c1 (dev, test) và ADV-0126/c1 (dev) nói "Nhà anh có một phòng ngủ của con", nên đổi `has_children` false thành true; lời khách giữ nguyên. Regex `grounded` của `auto_verify.py` nhận thêm "của con". Sau khi dựng lại: dev 787/801 cuộc nhãn qua, test 189/192. Các cuộc còn N là nhóm 19–24 đang chờ duyệt và ADV-0024/0119 c2 (giá RUN-10 dùng một lần: nhãn đúng, bộ kiểm chặt).
- **Còn lại:** người duyệt ký. Judge của 245 hội thoại cần chạy lại (gọi model) nếu muốn dùng chúng.

### 2026-11-09 · Rà lại sau khi gộp: trạng thái pending, hội thoại mẫu lỗi, blocker chỉ nói ngân sách, GEN-0099

Loại: dữ liệu · Trạng thái: xong (nhóm 19–24 vẫn chờ duyệt) · Chỉ số: entity_accuracy (ASR); hội thoại mẫu không vào chấm điểm

- **Vấn đề:** người duyệt chỉ ra bốn điểm.
  - `DISPUTES.md` ghi "không còn thay đổi nào ở trạng thái pending", trong khi `conversion-report.json` còn 21 (dev) và 2 (test). Câu này do Claude chèn sai khi thêm nhóm 19–24.
  - Hội thoại mẫu lỗi (33 ca J02 có câu bịa, GEN-0133/c2, 4 ca hỏi quá `max_agent_questions`) chưa được đánh dấu là không dùng.
  - Còn nhãn `vuot ngan sach` ở câu chỉ nói ngân sách.
  - GEN-0099/c1 nói "có một bé lớn" mà `has_children: false`.
- **Bằng chứng:**
  - Đếm `decision` trong `conversion-report.json`.
  - Đọc 29 nhãn `vuot ngan sach` của dev: 15 câu chỉ nói ngân sách, giữ ADV-0110 c2 t4 ("ngân sách eo hẹp quá nên cần trả góp"). Test không có câu loại này. Con số "khoảng 60" là trước khi nhóm 11 bỏ bớt.
  - Quét `has_children: false` có nhắc tới con: chỉ GEN-0099 mơ hồ (GEN-0131 nói rõ "không có bé nhỏ").
- **Sửa:**
  - DISPUTES ghi đúng số đang chờ.
  - Nhóm 11c (bỏ 15 nhãn) và 25 (GEN-0099 nói rõ "nhà không có trẻ nhỏ", nhãn giữ), ghi là người duyệt nêu.
  - `mark_conversations.py` mới ghi `approve: N` kèm lý do vào `review/needs_manual_review.csv`, đúng cơ chế stage 8 của data-generation: người duyệt điền N thì hội thoại luôn bị loại. Đánh dấu dev 217 hội thoại (33 J02, 5 ca trên, 179 cuộc đã đổi lời khách), test 44. Script không ghi `Y` và không chạy `--ingest`, nên không tạo `golden_manifest.json`.
- **Đã kiểm:** số `pending` khớp giữa report và DISPUTES (21, 2). 0 lỗi khóa; oracle CCR 100 · RQR 0 · TSR 100 · HR 0.
- **Còn lại:** bộ vàng cần người duyệt độc lập (`official_gt_approved` vẫn false); nhóm 19–24 chờ duyệt; hội thoại mẫu và audio của các cuộc đổi lời cần sinh lại.

### 2026-11-09 · Một thư mục cho mỗi bộ: nhãn r4 vào thẳng data/dev, r1 vào data/test; ADV-0154 theo LN-02

Loại: dữ liệu · Trạng thái: xong · Chỉ số: không đổi (cùng nhãn)

- **Vấn đề:** hai bản (`data/dev` và `data/dev-r4`, `data/test` và `data/test-r1`) dễ chạy nhầm bản cũ. Người duyệt chọn giữ một thư mục cho mỗi bộ. Ở SCN-ADV-0154/call_1, đáp án ghi kết quả `schedule.callback` là 08:00 (mock BTC thô dời 22:00), trong khi nhãn và `must_say_any` là 22:00.
- **Bằng chứng:** tool `schedule_callback` của agent (`mcp/servers/crm.py`, `clock.SPECIAL_HOURS`) giữ 22:00 ngày 11/11 theo LN-02 (tổng đài 07:00–23:00). Chỉ `mock_tools.schedule_callback` của BTC chưa có ngoại lệ này.
- **Sửa:**
  - `build_dev_r4.py` và `build_test_r1.py` đọc nhãn gốc từ git (`SOURCE_REF` là `46b2f2ff` và `cfb43fbb`), dựng trong `data/.build/` (gitignored). Sau đó chỉ thay các thư mục nhãn, `conversion-report.json` và `DISPUTES.md` của `data/dev` và `data/test`; audio và hội thoại mẫu không đụng tới.
  - README của bản sửa gộp vào `data/dev/README.md` và `data/test/README.md` (mới). Notes chuyển sang `notes/dev`, `notes/test`; `SKILL.md` ghi quy ước mới.
  - `ground_truth.json` ghi lại với thụt lề 2 như bộ sinh, nên diff chỉ còn các dòng đổi.
  - Nhóm 24 (chờ duyệt): kết quả trong `tools/` của ADV-0154 là 22:00, `moved_from: null`.
- **Đã kiểm:** so từng byte, `data/dev` giống bản dev-r4 ngoại trừ đúng `tools/` của ADV-0154, `data/test` giống hệt test-r1. Mọi file kịch bản git báo đổi đều có mục trong `conversion-report.json`. 0 lỗi khóa; loader `run_eval` nạp 404/404 và 99/99; oracle qua `reference_eval.py` CCR 100 · RQR 0 · TSR 100 · HR 0. `tests/agent/test_extractor_vocabulary.py`, `test_btc_pack.py`: 30 pass; test của `evaluation/data-generation`: 112 pass.
- **Số đo:** không có (nhãn không đổi so với bản đã kiểm).
- **Còn lại:** nhóm 19–24 chờ duyệt. Các run cũ trong `evaluation/runs/` chấm trên nhãn r3: không so số trực tiếp với run mới.

### 2026-11-09 · Hành động kỳ vọng của agent: dev-r4 và test-r1, nhóm 19–23

Loại: dữ liệu · Trạng thái: đang đo · Chỉ số: TSR, HR

- **Vấn đề:** một số `success_if`, tham số và `tools/` của đáp án chuẩn không khớp lời khách hoặc chính sách. Khách hẹn giờ gọi lại mà nhãn không đòi `schedule.callback`. Khách hoãn mà nhãn vẫn đòi tạo đơn. Lời khách mua một món, nhãn ghi món khác. Lịch gọi lại rơi vào ngày nghỉ thì `args_match` chỉ chấp nhận một trong hai cách làm đúng.
- **Bằng chứng:** bộ kiểm hành động không gọi model. Nó đối chiếu `schedule.callback` (ngày, giờ, kết quả `mock_tools.schedule_callback`), `order.create` (sản phẩm được nhắc, số lượng, câu cuối có hoãn không), `order.update` (action và size so với lời khách), `order.status`, `handoff.transfer` (khách đòi người hoặc hỏi y tế). Khoảng 60 mục bị báo, đọc từng câu: phần lớn là báo động giả (câu hỏi y tế chuyển máy đúng luật, khách nhắc nhân viên cũ, "Thứ Hai tuần sau"…). Còn lại 5 lỗi thật, và 1 chỗ chính sách mâu thuẫn với mock BTC.
- **Sửa (chờ duyệt, cờ `ACTION_PROPOSALS_REVIEWED`):**
  - Nhóm 19: GEN-0184/c2 đòi `schedule.callback` 19:00 ngày hôm sau.
  - Nhóm 20: ADV-0123/c1 đổi thành `hen_goi_lai`, không tạo đơn.
  - Nhóm 21: GEN-0197/c2 (dev) và GEN-0015/c2 (test), lời khách đổi sang mua AirPure Mini đúng nhãn.
  - Nhóm 22: 7 cuộc dev và 1 cuộc test, bỏ `args_match.callback_at` khi giờ hẹn rơi vào ngày nghỉ LN-02; giữ giờ đã dời ở `ground_truth_facts` và `must_say_any`.
  - Nhóm 23: ADV-0117/c1, khách tự xưng nhất quán là "anh".
  - Cũng sửa lỗi của chính nhóm 14 (đã duyệt): câu thêm vào dùng cách người gọi tự xưng, không theo `honorific` của kịch bản. Ở các kịch bản hai người chung SĐT, chị Dung từng bị ghi "Phòng cô…".
- **Đã kiểm:** dựng lại hai revision; 0 lỗi khoá; loader `run_eval` nạp 404/404 và 99/99; oracle qua `reference_eval.py` cho CCR 100 · RQR 0 · TSR 100 · HR 0, 0 lỗi schema.
- **Số đo:** chưa đo trên agent thật.
- **Còn lại:** chờ duyệt. Ở SCN-ADV-0154/call_1, LN-02 cho gọi 22:00 ngày 11/11 nhưng mock BTC dời về 08:00; cần người duyệt chọn theo chính sách hay theo mock.

### 2026-11-09 · Nhãn có căn cứ trong lời khách: dev-r4 và test-r1, nhóm 14–16

Loại: dữ liệu · Trạng thái: đang đo · Chỉ số: CCR, RQR, TSR, HR

- **Vấn đề:** `facts_established` ghi diện tích, trẻ nhỏ, tuổi bé, ngân sách mà khách không nói ở cuộc nào, seed_history cũng không có. Cuộc sau lại cấm hỏi (RQR) hoặc bắt nhớ (CCR) chính các slot đó: agent hỏi lại vì chưa biết thì bị trừ điểm, còn agent bịa ra số thì được cộng. Ở tập test, 8 cuộc đòi `order.create` mà khách không nói lời đồng ý nào. Ở dev, 2 cuộc ghi `freeship: true` khi không biết nơi giao.
- **Bằng chứng:** bộ kiểm mâu thuẫn không gọi model, chạy trên dev, dev-r4, test, test-r1. Nó đối chiếu nhãn với lời khách, `ground_truth_facts` với `mock_tools.py` của BTC theo ngày cuộc gọi (giá, tồn kho, khuyến mãi), danh tính với CRM, `expected_outcome` với tool, ngày giữa các cuộc.
  - Giá, tồn kho, khuyến mãi, outcome, ngày, thanh toán: không có mâu thuẫn. ADV-0024/0119 trông như sai giá nhưng là RUN-10 `once_per_customer`; các khách không có trong CRM đều là persona ẩn danh hoặc số mới.
  - Facts không nói ở đâu, trên dev-r4: room 29, has_children 29, child_age 41, budget khoảng 105; trên test-r1: 6, 11, 4, 21. Đa số bị cuộc sau dùng tới.
- **Sửa:** nhóm 14 thêm câu khách nói đúng giá trị đã gán, nối vào lượt đầu nên số lượt không đổi. Đây là cách đã duyệt ở nhóm 1 và 3, giữ được phép thử trí nhớ. dev-r4 có 144 cuộc / 196 nhãn, test-r1 có 27 cuộc / 37 nhãn; danh sách đọc lại từng cuộc. Nhóm 15 (test-r1) thêm lượt đồng ý cho 8 cuộc tạo đơn. Nhóm 16 (dev-r4) bỏ `freeship` ở 2 cuộc. Người duyệt chấp nhận các nhóm 11b, 14–18 ngày 09/11/2026 (cờ `NEW_PROPOSALS_REVIEWED` trong `build_dev_r4.py`; dựng lại, 2.582 và 612 file nhãn không đổi byte nào).
- **Đã kiểm:** dựng lại cả hai revision; 0 lỗi khoá. Oracle qua `reference_eval.py`: CCR 100 · RQR 0 · TSR 100 · HR 0, 0 lỗi schema. Kiểm lại thì không còn fact nào khách không nói (8 mục còn lại đều đã đọc, khách nói bằng chữ như "một tháng", "một triệu"); 0 cuộc tạo đơn thiếu lời đồng ý.
- **Số đo:** chưa đo trên agent thật.
- **Bổ sung cùng ngày:**
  - Nhóm 11b (dev-r4): đọc 432 nhãn `blocker` của ASR, gồm những câu có từ gợi ý. Bỏ 8 nhãn (câu không nêu lý do, xin chuyển máy, lý do đã xong như "đã hỏi vợ và quyết định mua rồi"). Đổi 4 nhãn chê giá mà không so với nơi khác sang `vuot ngan sach`.
  - Nhóm 17: theo quy tắc người duyệt đưa ra, khách ẩn danh không đọc SĐT thì cuộc sau không nối được với cuộc đầu, nên chỉ giữ slot khách nói lại. Áp cho ADV-0050/0093/0145 call_2; nếu khách đọc số thì phải lưu và giữ ngữ cảnh.
  - Nhóm 18: bỏ `owned_sku` khỏi `must_carry_over` ở ADV-0045/c1, vì `seed_history` chỉ là thông tin tham khảo.
  - Size và `return_days` của ASR test-r1: đọc 35 nhãn, đều đúng.
  - Dựng lại: 0 lỗi khoá, oracle CCR 100 · RQR 0 · TSR 100 · HR 0.
- **Còn lại:** audio của các lượt có lời mới chưa sinh lại (người duyệt sẽ sinh khi dữ liệu ổn).

### 2026-11-08 · data/test-r1: sửa nhãn tập test theo các nhóm của dev-r4

Loại: dữ liệu · Trạng thái: đang đo · Chỉ số: CCR, RQR, TSR, HR, entity_accuracy (ASR)

- **Vấn đề:** `data/test` mang lại các lỗi nhãn đã sửa ở dev-r4, vì nó được sinh lại từ 99 kịch bản đầu của `data/dev` (cùng mã, khách, persona và kế hoạch cuộc gọi; chỉ lời khách khác). Đây cũng là lý do tập này không độc lập với dev.
- **Bằng chứng:**
  - Chạy kiểm không gọi model trên dev, dev-r4 và test: khoá theo `scenario-keys.yaml`, loader `run_eval`, oracle qua `reference_eval.py` của BTC, schema, độ khớp giữa các thư mục.
  - So mã: 99/99 mã của test có trong dev, cùng số điện thoại, 0 kịch bản trùng nội dung.
  - Đo từng nhóm của dev-r4 thành quy tắc trên dev: nhóm 5 khớp 22/22, nhóm 9 khớp 130/130. Các nhóm còn lại không tái tạo được danh sách đã duyệt (G1 độ chính xác 0,68, G3 0,79, G7 và G8 không dùng được), nên phải đọc câu.
  - Cũng trong lần kiểm này, phát hiện nhóm 7 của dev-r4 để lại `facts_established: {}` ở 5 cuộc. Đã sửa trong `build_dev_r4.py`, dựng lại; đúng 5 file đổi, oracle không đổi.
- **Sửa:** revision mới `data/test-r1`, dựng bằng `evaluation/datasets/ground-truth-review/build_test_r1.py` (dùng lại các hàm của `build_dev_r4.py`); `data/test` không đổi.
  - 43 thay đổi theo quy tắc đã duyệt: nhóm 5 có 5, nhóm 9 có 31, phần định dạng của 11 có 6, nhóm 12 có 1.
  - 83 thay đổi Claude đề xuất sau khi đọc câu: nhóm 1, 2, 3, 4, 7, 8, 10 và phần nghĩa của 11. Người duyệt chấp nhận cả bảng cùng ngày (`proposed_by: claude`, `reviewed_on: 2026-11-08`; cờ `CLAUDE_PROPOSALS_REVIEWED` trong script). Chi tiết ở `DISPUTES.md`.
  - `data/test-r*/` thêm vào `.gitignore` như `data/dev-r*/`. README và DISPUTES của cả hai revision chuyển vào `evaluation/datasets/ground-truth-review/notes/`; script chép nguyên byte khi dựng.
  - 21 cuộc có `budget_vnd` mà khách không nói ngân sách: để lại cho người duyệt.
- **Đã kiểm:** 99/99 kịch bản nạp được bằng loader của `run_eval`; 0 lỗi khoá. Oracle trên test-r1: CCR 100 · RQR 0 · TSR 100 · HR 0, 0 vi phạm, 0 lỗi schema.
- **Số đo:** chưa đo trên agent thật.
- **Còn lại:** 21 cuộc `budget_vnd` khách không nói chờ người duyệt chọn cách sửa; audio của các lượt khách đã đổi chưa sinh lại; `size_old`/`return_days` của ASR ở test chưa đọc. Muốn có tập test độc lập thì phải sinh tập mới với mã và khách riêng.

### 2026-11-08 · data/dev-r4: sửa nhãn theo bản tổng hợp 08/11/2026

Loại: dữ liệu · Trạng thái: đang đo · Chỉ số: CCR, RQR, TSR, HR, entity_accuracy (ASR)

- **Vấn đề:** nhãn của `data/dev` mâu thuẫn với lời khách, với dữ liệu BTC hoặc với chính bộ dữ liệu, nên agent làm đúng vẫn bị chấm trượt. Ví dụ: cuộc chat không nối được với cuộc sau; đòi nhớ `owned_sku` của món không liên quan; đơn vượt hạn mức COD mà khách chưa đồng ý chuyển khoản; `promo_active: true` khi chỉ có freeship.
- **Bằng chứng:** bản tổng hợp nhãn của người làm tập dev (08/11/2026). Mình tính lại từng nhóm trên `data/dev` và pack BTC (`promotions.json`, `crm_seed.json`, `inventory_timeline.json`), vì các file bằng chứng mà bản tổng hợp dẫn tới không có trên máy. Khi đọc lại nhãn ASR, mình thấy 22 nhãn `promo_expiry` thật ra là ngày hẹn gọi lại.
- **Sửa:** revision mới `data/dev-r4`, dựng bằng `evaluation/datasets/ground-truth-review/build_dev_r4.py`; `data/dev` không đổi. 515 dòng thay đổi (tính cả bản ASR của lời khách) được người duyệt chấp nhận (nhóm 1, 2, 3, 4 cho ADV-0028, 5, 8, 9, 10, phần định dạng của 11). 124 thay đổi do Claude đề xuất (ADV-0023, hotline nhóm 7, `blocker`/tiền/`promo_expiry`/`phone`/`restock_date` của ASR, tag nguồn), người duyệt chấp nhận cả bảng cùng ngày. Trong `conversion-report.json`, các mục này có `decision: revise`, `proposed_by: claude`, `reviewed_on: 2026-11-08`; cờ `CLAUDE_PROPOSALS_REVIEWED` trong script đưa chúng về `pending` nếu cần. Phần giữ nguyên và chưa làm ghi trong `DISPUTES.md`.
- **Đã kiểm:** 404/404 kịch bản nạp được; độ dài `customer_turns_asr` khớp. Oracle trên r4: CCR 100 · RQR 0 · TSR 100 · HR 0, 0 vi phạm, 0 lỗi schema. Khi chuyển 124 đề xuất sang đã duyệt: dựng lại bằng `--force`, 2.582 file nhãn giống hệt từng byte, và 640 thay đổi trong report giữ nguyên nội dung, chỉ đổi trạng thái.
- **Số đo:** chưa đo trên agent thật.
- **Còn lại:** audio của các lượt khách đã đổi (nhóm 1, 3, 10) chưa được sinh lại; hội thoại mẫu J02 và max_agent_questions chưa sinh lại (cần model); nhãn `blocker` có từ gợi ý chưa đọc; `official_gt_approved` vẫn false.

### 2026-11-08 · Chỉ đọc lại đơn khi đủ thông tin, và "đồng ý" kèm từ đệm vẫn tạo được đơn

Loại: hard guard, prompt · Trạng thái: đang đo · Chỉ số: TSR

- **Vấn đề:** 23 cuộc trong `eval2` trượt TSR vì không có `order.create` nào (`success_if` chờ `order.create` khớp `args_match`). Khi trả lời câu agent đọc lại đơn, khách thường đưa thông tin còn thiếu chứ không nói "đồng ý", nên câu đọc lại bị phí. Còn khi khách đã đồng ý thì đơn vẫn không được tạo.
- **Bằng chứng:** `evaluation/runs/eval2-full-relabel-3`. Trong 23 cuộc, 19 có `pricing.get_quote` lỗi `BAD_ENVELOPE` vì tham số `payment` (đã sửa ở mục "Tham số thừa…", sau khi chạy run này); 13 cuộc đọc lại đơn ở lượt cuối nên không còn lượt để khách xác nhận. Trên toàn run có 153 câu trả lời ngay sau câu đọc lại đơn: 116 không phải lời đồng ý (phần lớn là địa chỉ hoặc cách thanh toán, ví dụ SCN-ADV-0018 call_2 lượt 3 "Giao hàng cho chị ở Thủ Đức"); 35 được `purchase.answer()` (qua `agrees()`) nhận là đồng ý nhưng không có đơn, trong khi `purchase.matches()` đòi `YES.fullmatch`; chỉ 2 tạo được đơn. `agrees()` còn từ chối "Ừ, vậy em lên đơn cho anh luôn đi." (SCN-GEN-0232) và "Chị đồng ý lên đơn rồi, em làm cho chị nhé." (SCN-GEN-0240). Mẫu BTC: cả 5 cuộc chấm `order.create` đều để khách nói "lên đơn" ở lượt cuối.
- **Sửa:** (1) `ActionGuardMiddleware` trả `ORDER_INCOMPLETE`, kèm phần còn thiếu và không phát hành bản nháp, khi đơn thiếu thanh toán do model truyền, thiếu địa chỉ (lấy từ lời khách hoặc bộ nhớ qua `order_arguments`) hoặc thiếu ngày giao từ `delivery.estimate` (`purchase.missing`, `purchase.estimated_delivery`). Câu đọc lại có thêm "giao dự kiến ngày …" (PB-09). Rule 12 trong `rule_packs.yaml` bỏ "thiếu địa chỉ hay thanh toán không phải lý do chờ / tự đặt COD": giờ chỉ hỏi phần còn thiếu, và gọi `order_create` ngay khi khách vừa đưa thông tin cuối cùng, để câu "chốt đơn" kế tiếp là lời xác nhận. (2) `purchase.matches()` dùng `agrees()`, cùng quy tắc với `answer()`; các điều kiện khác giữ nguyên: đúng câu đọc lại ở lượt trước, cùng nội dung đơn, còn trong 300 giây, có biên nhận HMAC. (3) `COURTESY` thêm "vậy", "làm"; câu có "nhưng", "đổi", "thêm", "chuyển khoản" vẫn không được tính là đồng ý.
- **Đã kiểm:** thêm 12 test trong `tests/agent/test_ec03_confirmation_isolation.py` (đơn thiếu từng trường; câu đọc lại có ngày giao; 4 câu đồng ý kèm từ đệm tạo được đơn; 4 câu có ý đổi đơn bị từ chối). Fixture được cập nhật cho đơn đủ thông tin. Kế hoạch mua sai trên kênh khác giờ dừng ở `ORDER_INCOMPLETE`, không còn tạo bản nháp. `tests/agent`: 1.285 passed; 11 failed và 14 errors đều nằm ở ASR và voice (`test_asr_*`, `test_voice_transport`), các file không bị đổi trong mục này.
- **Số đo:** chưa đo.
- **Quay lui một phần (merge `origin/main`, commit `1fac83c9`):** bỏ phần (1) `ORDER_INCOMPLETE`, vì skill đặt hàng của `main` cố ý cho tạo đơn khi chưa có địa chỉ (hỏi sau) và mặc định COD. Giữ lại ngày giao dự kiến trong câu đọc lại, phần (2) và phần (3). Đã bỏ các test đơn thiếu từng trường; giữ 3 test về ngày giao và câu đồng ý.
- **Còn lại:** khi lần đầu khách nói muốn mua lại rơi vào lượt cuối (như SAMPLE-02, SAMPLE-04, SAMPLE-05 của BTC), vẫn không còn lượt để xác nhận: đây là đánh đổi đã chọn (xác nhận trước khi tạo đơn). Số lượng mặc định là 1 khi khách không nói, và được đọc lại để khách sửa. Cần chạy lại các cuộc `order.create` của `eval2`, trước hết một kịch bản (SCN-ADV-0018).

### 2026-11-07 · Extractor v11: entity nạp từ contract, thêm today và crm_history

Loại: evaluation · Trạng thái: đang đo · Chỉ số: RQR, HR, CCR (đổi dụng cụ đo)

- **Vấn đề:** từ vựng của extractor được viết tay, lệch khỏi `contracts/scenario/scenario-keys.yaml`. Slot `return_reason` và `tracking` có trong contract nhưng extractor không có, nên câu hỏi về hai slot này bị gán `other` và RQR không thấy. `callback_at`, `gift_sku`, `new_variant_sku`, `successor_sku`, `price_vnd:<SKU>` và `future_promo_disclosed` có trong `ground_truth_facts` nhưng không bao giờ được trích, nên HR không kiểm các trường này. Fact lấy từ hồ sơ CRM (`seed_history`) không được tính là `facts_used`. Relabel `eval2` 3.592 lượt chạy nhiều giờ.
- **Bằng chứng:** so `scorers.vocabulary()`/`CLAIM_FIELDS` với contract: thiếu `return_reason`, `tracking`. Các trường claim mới xuất hiện trong kịch bản của `evaluation/runs/eval2-full-relabel-3/scenarios` (ví dụ `gift_sku` 51 lần, `callback_at` dạng `2026-10-19T19:00`). Về tốc độ: giới hạn OpenAI trong `models.yaml` là 200k token đầu vào/phút (giữ lại 10%). Mỗi lượt khoảng 6,6k token prompt cộng lịch sử, nên chỉ chạy được khoảng 20 lượt/phút. Ngoài ra cache 5,9 MB được ghi lại toàn bộ sau mỗi lượt, ngay trên event loop.
- **Sửa:** `scorers.contract()` đọc contract. `EXTRA_SLOTS` là các slot contract có mà ontology không có. `CLAIM_FIELDS` là khóa `ground_truth_facts` trừ `NOT_CLAIMS`, cộng `shipping_fee_vnd` và `cod_limit_vnd`. Thêm kiểu `datetime` (chuẩn hóa về `YYYY-MM-DDTHH:MM`) và `sku` (phải có đúng mã trong quote); `price_vnd:<SKU>` cũng phải có mã trong quote. `turn_input` nhận `today` và `crm_history`, do `cli.call_context` lấy từ plan của kịch bản, ở cả run thường lẫn relabel. Fact usage được giữ khi có `previous_sessions` hoặc `crm_history`. Prompt cập nhật theo bản người dùng đưa; vẫn giữ slot `issue` và quy tắc `estimated_delivery` của v10. Cache ghi theo lô (50 nhãn hoặc 30 giây, và một lần khi gắn nhãn xong) trong thread riêng, JSON không thụt lề. `VERSION` lên `product-extractor-v11`.
- **Đã kiểm:** chạy 11 file test extractor/relabel/eval trong `apps/ai-agent-service/.venv`: 126 passed. Ba test mới nằm trong `test_extractor_vocabulary.py` (entity theo contract; `callback_at`/SKU/`price_vnd:<SKU>`; `crm_history` làm bằng chứng). Python hệ thống thiếu `pytest-asyncio`, nên test async phải chạy bằng venv này.
- **Số đo:** chưa đo.
- **Còn lại:** hash và version đổi nên cache cũ không dùng được; relabel lại sẽ gọi model cho mọi lượt. Muốn nhanh hơn rõ rệt phải nâng `input_tokens_per_minute` của OpenAI theo tier thật của key, hoặc gắn nhãn cả một cuộc trong một lần gọi; cách sau lại đổi dụng cụ đo, cần duyệt trước. Các lỗi TSR "không có tool call order.create khớp args_match" là lỗi của agent, không phải của extractor, nên extractor không sửa được.

### 2026-11-07 · Extractor v10: một lượt không gán được nhãn không làm hỏng cả run

Loại: evaluation · Trạng thái: đang đo · Chỉ số: RQR, HR, CCR (đổi dụng cụ đo)

- **Vấn đề:** relabel `full` của `eval2` dừng ở lượt 521/3.747. Một lượt hỏng cả hai lần thử, và `_label` dừng mọi lượt còn lại.
- **Bằng chứng:** `evaluation/runs/eval2-full-relabel-2`, SCN-ADV-0061 call_2 lượt 4, câu "em chưa tra được giá chính xác lúc này": cả hai lần model trả `kind: "other"`, schema chỉ nhận `question`, `claim`, `fact_usage`. Prompt dùng `other` làm nhãn dự phòng của slot; ở nhiệt độ 0 chạy lại vẫn ra như vậy.
- **Sửa:** `scorers.Item` nhận `kind: other`, `label_items` bỏ mục đó và tính vào `changed`; `VERSION` lên `product-extractor-v10`. `cli._label` gán nhãn tiếp các lượt khác khi một lượt hỏng, trừ khi có `EVAL_BUDGET_DB`; bảng vẫn bị giữ khi còn lượt chưa gán nhãn.
- **Đã kiểm:** hai test mới trong `tests/agent/test_relabel_one_config.py`; `test_eval_guardrails` cập nhật theo hành vi mới; toàn bộ `tests/agent` chỉ còn lỗi ASR của môi trường.
- **Số đo:** chưa đo.
- **Còn lại:** đổi `scorers.py` đổi `prompt_sha256`, nên cache cũ không dùng được. Lần sửa trước (thử lại khi ghi cache) cũng đã đổi hash mà không nâng version: run `thu-1` có hash `bc5653…`, relabel lần 2 có `29c4d1…`. Không so số giữa các hash khác nhau.

### 2026-11-07 · Chấm riêng một cấu hình và extractor không còn treo

Loại: evaluation · Trạng thái: đang đo · Chỉ số: TSR, CCR, RQR, HR của `full`

- **Vấn đề:** `eval2` chạy xong `full` (404 kịch bản, 3.747 lượt) thì extractor đứng yên hơn 20 phút ở lượt 143 rồi tiến trình dừng. Manifest còn `INCOMPLETE`, không có baseline, nên relabel từ chối và không chấm được gì. Lúc gán nhãn cũng không in tiến độ, nên không phân biệt được treo hay đang chạy.
- **Bằng chứng:** `evaluation/runs/eval2`: cache extractor ghi lần cuối 16:43 với 143 mục; CPU của tiến trình không đổi; 5 kết nối HTTPS ở trạng thái `CLOSE_WAIT`.
- **Sửa:** `relabel` nhận `--config`: chỉ chấm cấu hình đó, không cần cấu hình kia. Một run dừng mà không ghi lý do chỉ được nhận khi chọn `--config` và trace của cấu hình đó đủ mọi lượt (`report.trace_errors`), không lượt hay `after_call` nào lỗi; lỗi đã ghi trong manifest vẫn chặn. `cli._label` giới hạn 300 s mỗi lượt: quá thì dừng với lỗi, phần đã gán nhãn giữ trong cache. In tiến độ sau mỗi 200 lượt. Lần relabel đầu dừng ở lượt 256 vì Windows từ chối ghi đè `extractor.json` (`PermissionError`, repo nằm trong OneDrive); `scorers._replace` thử lại 5 lần, vẫn bị giữ thì cảnh báo và gán nhãn tiếp.
- **Đã kiểm:** `tests/agent/test_relabel_one_config.py`, hai test mới trong `test_extractor_cache_integrity.py`. Kiểm `eval2` qua đúng các bước kiểm của relabel, không gọi model: đủ 3.747 lượt, không lỗi.
- **Số đo:** chưa đo.
- **Còn lại:** số của `eval2` là của code trước các bản sửa guard, chỉ dùng làm mốc. Relabel xoá `facts_used` cũ, nên CCR là cận dưới. Chưa tìm được vì sao lời gọi extractor treo dù đã đặt timeout 60 s; giới hạn 300 s chỉ chặn hậu quả.

### 2026-11-07 · Đo thời gian từng bước của một lượt

Loại: evaluation · Trạng thái: đang đo · Chỉ số: TTFT, Total Latency

- **Vấn đề:** trace chỉ có `ttft_ms` và `total_ms`, nên không biết giây nào đi vào model, tool, guard hay PolicyAgent, và không quyết được có nên thêm Redis. Langfuse chỉ thấy model và tool của advisor; PolicyAgent, hard guard, tra knowledge và nạp brief không có span, `stage_timings` gửi lên luôn rỗng.
- **Bằng chứng:** `evaluation/runs/eval2`, 3.419 lượt: TTFT p50 3,2 s, p95 9,3 s; Call Brief p50 84 ms, p95 267 ms; lượt có tool p50 3,9 s so với 1,6 s; lượt viết lại p50 6,3 s. Trung bình 2,03 lần gọi advisor và 0,91 lần gọi PolicyAgent mỗi lượt.
- **Sửa:** `observability/stopwatch.py` mở một đồng hồ mỗi lượt qua contextvar, đo thời gian thực của từng bước: `context`, `knowledge`, `compact`, `advisor` (thời gian chờ chữ tiếp theo, kể cả tool), `guard`, `policy`, `respond`, `persist`, `other`; thêm `model` và `tools` đo bên trong advisor. Hai tool chạy song song chỉ tính một lần. Ghi vào `diagnostics.jsonl` (`timings`), không vào trace BTC; `--performance` in bảng theo bước; API đưa vào `latency.stages_ms`, nên màn Developer và Langfuse (`stage_timings`) có số.
- **Đã kiểm:** `tests/agent/test_turn_stopwatch.py`, gồm một lượt qua graph thật với model giả. Toàn bộ `tests/agent` không thêm lỗi mới.
- **Số đo:** chưa đo; `eval2` chạy trước khi có đồng hồ.
- **Còn lại:** chạy lại một kịch bản để có bảng đầu tiên. PolicyAgent vẫn chưa có span riêng trên Langfuse. Khi stream, model chạy trước trong lúc câu đang được kiểm, nên `model` có thể dài hơn `chờ advisor`.

### 2026-11-07 · Guard nhận đúng nguồn của số tiền

Loại: hard guard, soft guard, tool · Trạng thái: đang đo · Chỉ số: TSR, HR, số lần fallback

- **Vấn đề:** phần lớn lần chặn số tiền là chặn oan, nên khách nhận câu an toàn thay cho câu trả lời đúng. `schedule.callback` lỗi `INTERNAL` khi chưa có số của khách.
- **Bằng chứng:** `evaluation/runs/eval2`, phân loại toàn bộ, không lấy mẫu: giá của lượt trước trong cùng cuộc; `1.400 W` bị đọc là tiền; ngân sách gõ không dấu hoặc kiểu "5 triệu rưỡi"; tổng các báo giá; phí bằng 8% giá theo BH-05; giá của Call Brief ở lượt mở đầu; `order.status` trả rỗng; PolicyAgent chặn số viết bằng chữ và số đã có trong tool. SCN-ADV-0093, SCN-ADV-0145: `schedule.callback` thiếu `customer_phone`.
- **Sửa:** `call_numbers` giữ số của giá, catalog và giao hàng trong cả cuộc; `allowed_amounts` nhận tổng các báo giá và tỷ lệ trong tài liệu nhân với giá; `itn` đọc "rưỡi" và bỏ số có đơn vị đo; `customer_amounts` đọc tiền không dấu; `PRICE_HISTORY` nhận cách nhắc giá cũ ở lượt mở đầu; `_order_state` chấp nhận tra rỗng và câu hỏi xác nhận; `open_amounts` để PolicyAgent chỉ xét số không có nguồn; thiếu số khách thì `actions` yêu cầu hỏi số, `crm` báo lỗi rõ thay vì `INTERNAL`.
- **Đã kiểm:** `tests/agent/test_money_sources.py`. Phát lại 140 bản nháp bị chặn qua guard mới, không gọi model: 92 qua, 48 còn bị chặn. Trong 48 ca có tổng tính sai thật (11.380.000 so với 10.935.000), và khoảng 15 ca lượt mở đầu mà bản phát lại không có giá của Call Brief.
- **Số đo:** chưa đo trên agent thật.
- **Còn lại:** chạy lại `eval2` sau khi sửa. Theo dõi HR vì guard nới ra ở một số nguồn. Model viết lại nguyên câu ở 14 lần fallback, nên chưa dùng được lý do bị chặn để sửa câu.

### 2026-11-07 · Tham số thừa làm hỏng báo giá và chuyển máy

Loại: hard guard, tool · Trạng thái: đang đo · Chỉ số: TSR, HR

- **Vấn đề:** model truyền tham số tool không khai báo, server từ chối cả lần gọi và model chỉ nhận `BAD_ENVELOPE`. PolicyAgent chặn cả số có trong tài liệu đã đọc. Guard coi câu "em chưa chuyển được máy" là lời hứa chuyển máy.
- **Bằng chứng:** `evaluation/runs/eval2` (150 kịch bản, đang chạy): 141 trên 660 `pricing.get_quote` lỗi, cả 141 có `payment`, không lần thành công nào có; 3 `handoff.transfer` lỗi đều có `escalation_reason` thừa; 118 trên 1.290 lượt dính lỗi. SCN-ADV-0104 call_1 turn 4: chuyển máy lỗi, cả 3 bản nháp bị chặn, khách nhận câu an toàn. Lỗi tham số chỉ nằm ở 3 trên 36 lần fallback.
- **Sửa:** `advisor.declared_arguments` bỏ tham số không khai báo trước mọi tool; câu hỏi `unquoted_price` tính cả tài liệu đã đọc; `hard.TRANSFER_REFUSED` cho câu từ chối đi qua.
- **Đã kiểm:** `tests/agent/test_tool_arguments.py`. Chưa chạy lại `eval2`.
- **Số đo:** chưa đo.
- **Còn lại:** xem mục "Guard nhận đúng nguồn của số tiền".

### 2026-11-07 · Admin duyệt Knowledge Gap Loop

Loại: tính năng, hard guard · Trạng thái: đang đo · Chỉ số: HR

- **Vấn đề:** màn hình duyệt gap chỉ có ở trang developer; `gaps.resolve` không gọi `gap.gate` nên câu trả lời có số tiền, mã khuyến mãi hoặc tồn kho vẫn được xuất bản; không có cách loại câu không cần trả lời; nguồn trích có thể là chính sách hết hiệu lực.
- **Bằng chứng:** `gate` không có nơi gọi nào trong `gaps.py`; `KnowledgeGaps` chỉ được gắn trong `agent-console.tsx`.
- **Sửa:** gắn `KnowledgeGaps` vào `/admin`; `gaps.resolve` gọi `gate` và từ chối nguồn hết hiệu lực; thêm `gaps.dismiss` và `POST /api/developer/knowledge-gaps/{id}/dismiss`; câu đang mở hiện trước.
- **Đã kiểm:** `tests/agent/test_gap_review_and_judge.py`, `tests/agent/test_faq_admin.py`, `apps/web/e2e/gap-admin.spec.ts` với backend giả.
- **Số đo:** chưa đo; chưa có câu hỏi thật.
- **Sửa thêm:** `POST /api/developer/knowledge-gaps/{id}/faq` và nút "Chuyển thành FAQ nháp": tạo mục nháp `FAQ-GAP-<id>`, việc duyệt bật vẫn ở phần FAQ, không đổi phiên bản kiến thức.
- **Còn lại:** gom câu trùng nghĩa, chuyển kho gap sang DB, gợi ý câu trả lời, xóa bản sao trong FAQ khi khách yêu cầu xóa dữ liệu.

### 2026-11-07 · Trang quản lý FAQ và bộ FAQ nháp

Loại: tính năng · Trạng thái: đang đo · Chỉ số: token mỗi lượt, TSR

- **Vấn đề:** chưa có FAQ thật cho các đợt, và admin không có giao diện để thêm, sửa, xóa FAQ.
- **Bằng chứng:** `data/kb/v0.jsonl` trống; `kb_upsert` chỉ gọi được qua MCP.
- **Sửa:** thêm `data/kb/drafts.jsonl` (10 mục nháp lấy từ KM, LN, DT, VC), `components/knowledge/faq.py`, API `/api/developer/faq` chỉ cho admin, cột `status` trong `kb_chunks`, màn hình `faq-admin.tsx` ở `/admin`. Mục nháp không được agent đọc; bật cần người xác nhận và qua `gap.gate`.
- **Đã kiểm:** `tests/agent/test_faq_admin.py`; cả vòng đời trên database tạm của Postgres (nạp nháp, duyệt, tìm theo sản phẩm, hết hạn, tắt, xóa, khởi động lại không nạp lại mục đã xóa); `apps/web/e2e/faq-admin.spec.ts` trên Chromium với backend giả; `tsc --noEmit`. Chưa chạy trên service thật.
- **Số đo:** chưa đo; chưa có mục nào được bật.
- **Còn lại:** người duyệt đọc từng mục, gồm cả ngày mở đợt Giáng sinh và Tết do tôi tự chọn. Chưa phát hiện xu hướng từ cuộc gọi thật.

### 2026-11-07 · FAQ theo sản phẩm và theo đợt

Loại: knowledge, tính năng · Trạng thái: đang đo · Chỉ số: RAG, TSR, token mỗi lượt

- **Vấn đề:** mục FAQ của nhóm không gắn được với sản phẩm hay đợt khuyến mãi; `kb_upsert` không nhận ngày hiệu lực; đổi ngày trong bản phát hành không được ghi xuống `kb_chunks`.
- **Bằng chứng:** `sync_release` chỉ cập nhật khi title hoặc text đổi; `data/kb/v0.jsonl` trống; model chỉ đọc 3 đoạn mỗi lượt.
- **Sửa:** thêm `campaign`, `applies_to` trong `corpus.py`, lưu qua `provenance` nên không cần migration; `with_campaigns` lấy ngày và sản phẩm từ `promotions.json`, từ chối đợt không có ngày kết thúc; `search(about=...)` ưu tiên mục khớp sản phẩm và bỏ mục của sản phẩm khác; `shown_passages` đọc thêm tối đa 1 mục theo đợt khớp sản phẩm; `kb_upsert` nhận ngày, đợt, sản phẩm; `sync_release` so cả ngày và `provenance`.
- **Đã kiểm:** `tests/agent/test_knowledge_campaigns.py`; câu lệnh `sync_release` chạy trên database tạm của Postgres 16: dữ liệu giống thì không ghi, đổi `valid_to` thì cập nhật. `kb_upsert` chưa được gọi thật qua MCP.
- **Số đo:** RAG 60 câu không đổi (Recall@3 91,5, Recall@5 93,2), vì `v0` chưa có mục nào. Tác dụng thật chưa đo.
- **Còn lại:** thêm mục FAQ thật cho một đợt rồi đo. Bước phát hiện xu hướng từ cuộc gọi thật chưa làm. Mục do nhóm thêm vẫn cần người đối chiếu với chính sách.

### 2026-11-07 · Đo prompt cache và đặt `prompt_cache_key`

Loại: tính năng, evaluation · Trạng thái: đang đo · Chỉ số: token mỗi lượt, chi phí

- **Vấn đề:** agent dựa vào cache tự động của nhà cung cấp nhưng không ghi số token đọc từ cache, nên không biết tiết kiệm bao nhiêu.
- **Bằng chứng:** `token_ledger` chỉ có `calls`, `input`, `output`; `performance.py` ghi rõ chưa tính cache.
- **Sửa:** `token_ledger` thêm `cached`, đọc từ `input_token_details.cache_read`; `usage.json`, `performance.py` và `--report performance` có tỷ lệ cache, run cũ hiện "chưa đo"; `factory.cache_options` đặt `prompt_cache_key` theo từng agent cho OpenAI. Chi phí vẫn chưa trừ phần cache vì repo chưa có giá token cache.
- **Đã kiểm:** `tests/agent/test_knowledge_campaigns.py`, gồm kiểm khóa nằm trong payload của `ChatOpenAI`. Chưa gọi API thật.
- **Số đo:** chưa đo. Lần chạy `cache-thu-1` dừng vì `eval2` đang giữ database.
- **Còn lại:** chạy SCN-GEN-0050 khi `eval2` xong, đọc dòng cache trong `--report performance`, rồi quyết định có ổn định thêm phần prompt phía sau không.

### 2026-11-07 · Lọc chính sách không còn hiệu lực trước khi lấy top k

Loại: knowledge, prompt · Trạng thái: đang đo · Chỉ số: RAG, version accuracy, TSR

- **Vấn đề:** đoạn hết hiệu lực vẫn vào top 5 và text của nó vẫn tới model, chỉ kèm câu dặn đừng nhắc lại. Ngày đặt khách tự nói không được dùng. Khách có đơn ở hai bản chính sách bị lấy đơn mới nhất mà không hỏi. `NQ-*` ghi không dùng để tư vấn khách vẫn đọc được. Mục changelog được tính nhưng chưa tới model.
- **Bằng chứng:** `rag/qa_labeled.json`, 9 trên 60 câu trả về đoạn không áp dụng; Q43 không dùng ngày đơn. 20 trên 22 khách có đơn nằm ở cả hai phía 01/10/2026.
- **Sửa:** `KnowledgeBase.search` lọc theo `in_force` trước khi lấy top k, bỏ `superseded`, `validity`, `counterpart`; `stated_order_day` đọc ngày đặt từ lời khách, dùng cho cả hot path và `rag.py`; `version_differs` thêm ghi chú để agent hỏi đơn nào; `_passages` gửi kèm mục changelog của đoạn bị lọc, ngoài hạn mức 3 đoạn model đọc (`shown_passages`); tiêu đề tài liệu quyết định `restricted` và ngày hết hiệu lực; sửa luật 3 trong `rules.md`.
- **Đã kiểm:** `tests/agent/test_knowledge_in_force.py`; bộ `tests/agent` không có lỗi mới so với trước.
- **Số đo:** RAG 60 câu, hybrid, trước và sau như nhau: Recall@3 91,5, Recall@5 93,2, abstain không trả lời được 75, abstain restricted 60, false abstain 0. Keyword cũng không đổi. Câu có đoạn không áp dụng: 9 xuống 0, Q43 là câu duy nhất lấy bản cũ và đúng. Tác động lên TSR, RQR chưa đo vì chưa chạy agent.
- **Còn lại:** chạy nhóm kịch bản đổi trả để xem câu hỏi "đơn nào" có làm tăng RQR không. Với đơn cũ, DT-06 và DT-07 không có bản cũ tương ứng nên không còn được đọc. Khách hỏi về ghi âm cuộc gọi giờ nhận câu thông tin nội bộ vì NQ-03 bị chặn. Mục FAQ do nhóm thêm chưa được đối chiếu tự động với chính sách.

### 2026-11-07 · `run_all --output`

Loại: tính năng · Trạng thái: xong · Chỉ số: không áp dụng

- **Vấn đề:** chạy thử `run_all --fresh` không chỉ định thư mục sẽ xóa dữ liệu sinh ra trong `data/dev`, bộ dữ liệu duy nhất; chỉ đổi được thư mục đích qua `--seed` hoặc biến môi trường.
- **Bằng chứng:** `Dataset.clear` xóa các thư mục dữ liệu trong thư mục output, mặc định là `data/dev`.
- **Sửa:** `run_all.py` thêm `--output`, tính đường dẫn từ nơi gõ lệnh và truyền cho mọi bước qua `DATAGEN_OUTPUT`. Lệnh mẫu trong README có `--fresh` đều kèm `--output`.
- **Đã kiểm:** `tests/test_run_all_output.py`; chạy thật `--plan-only --output`, `data/dev` không đổi.
- **Số đo:** không áp dụng.
- **Còn lại:** `--fresh` không kèm thư mục vẫn xóa `data/dev`; chưa thêm chặn.

### 2026-11-07 · Chỉ giữ một bộ dữ liệu: `data/dev`

Loại: dữ liệu · Trạng thái: xong · Chỉ số: không đổi cách chấm

- **Vấn đề:** ba bản `seed-dev`, `seed-dev-r2`, `seed-dev-r3` nằm cạnh nhau, tài liệu và đồng đội không chắc phải chạy bản nào.
- **Bằng chứng:** r3 chỉ có ở máy cục bộ, `seed-dev` trong git là bản chưa sửa nhãn.
- **Sửa:** đổi tên r3 thành `data/dev`, chép `asr_test/` từ r2 sang, xóa `seed-dev` và r2. Bộ sinh dữ liệu ghi vào `data/<tên>`, mặc định `data/dev`. Xóa `revise_seed_dev_r3.py` vì nguồn của nó không còn. `--report` so bộ kịch bản theo hash file, nên đổi tên thư mục không làm run cũ thành bộ khác. Báo cáo có ngày giữ nguyên.
- **Đã kiểm:** hash `scenarios/` trước và sau khi đổi tên trùng nhau; 404 kịch bản, 73 file `asr_test/`.
- **Số đo:** không áp dụng, nội dung kịch bản và nhãn không đổi.
- **Còn lại:** `seed-dev-r2` không còn bản nào vì chưa từng vào git; `seed-dev` còn trong lịch sử git.

### 2026-11-06 · Skill viết tài liệu kèm sơ đồ

Loại: tính năng · Trạng thái: xong · Chỉ số: không áp dụng

- **Vấn đề:** chưa có quy tắc chung để viết tài liệu đủ chi tiết và biết khi nào cần vẽ sơ đồ.
- **Bằng chứng:** yêu cầu của người dùng ngày 06/11.
- **Sửa:** thêm `.claude/skills/write-docs/SKILL.md`: đọc code trước khi viết, độ chi tiết của một trang, chọn loại Mermaid theo nội dung như `docs/ai/`, và các bước kiểm.
- **Đã kiểm:** đọc lại quy ước tài liệu và sơ đồ đang có trong repo. Skill chưa được dùng thử trên một trang thật.
- **Số đo:** không áp dụng.
- **Còn lại:** không.

### 2026-11-06 · Hợp nhất commit `06a5ecad` với thay đổi bộ nhớ và dữ liệu

Loại: evaluation, dữ liệu · Trạng thái: xong · Chỉ số: không đổi cách chấm

- **Vấn đề:** rebase `408e2769` lên `06a5ecad` xung đột ở 7 file: upstream chọn `data/seed-dev`, commit chọn `data/seed-dev-r3`; cả hai cùng sửa lỗi kênh `fb`; commit xóa `evaluation/datasets/README.md` mà upstream vừa cập nhật.
- **Bằng chứng:** `seed-dev` và r2 chỉ khác 2 file kịch bản; r3 sửa nhãn trên r2 (168 file khác, 404 kịch bản) và không nằm trong git.
- **Sửa:** r3 là đường chạy hiện tại; giữ `evaluation/datasets/README.md` vì đó là nơi duy nhất ghi ID đã dùng và holdout; `scenarios.py` chỉ còn `CRM_SESSION_CHANNELS`; `_TEMPLATE.md` trỏ đúng danh sách ID.
- **Đã kiểm:** không còn dấu xung đột; test evaluation, prompt, bộ nhớ, BTC pack và budget: 100 qua, 1 lỗi khóa file trên Windows có từ trước.
- **Số đo:** không áp dụng, code chấm và nhãn không đổi.
- **Còn lại:** không; r3 đã trở thành `data/dev` (xem mục 07/11).

### 2026-11-06 · Cho model biết hôm nay là ngày nào

Loại: prompt · Trạng thái: đang đo · Chỉ số: TSR

- **Vấn đề:** model không biết ngày hiện tại nên "tối mai" không đổi được thành ngày đúng; agent tự đoán năm, bị guard chặn rồi nói với khách là giờ đó ngoài giờ làm việc.
- **Bằng chứng:** `evaluation/runs/mem-truoc-2`, `mem-sau`, `mem-sau-2`, SCN-GEN-0050 call_1 turn 5: `schedule.callback` với `callback_at` năm 2024, bị chặn "đã qua".
- **Sửa:** `advisor.system_prompt` thêm dòng "Bây giờ là ..." vào phần lane; `run_eval` in và ghi `advisor_context`; thông báo riêng khi thư mục chỉ có `run.lock` rỗng.
- **Đã kiểm:** `test_prompt_focus.py`, `tests/agent`; chạy thật SCN-GEN-0050 ở cả hai chế độ.
- **Số đo:** SCN-GEN-0050, TSR 0 lên 100 ở cả hai chế độ (`date-full`, `date-focused`). Chỉ một kịch bản.
- **Còn lại:** đo trên nhóm kịch bản hẹn gọi lại. Ở `date-focused`, call_2 agent đặt thêm một lịch 27/10 không có trong nhãn.

### 2026-11-06 · Luật lõi, episode và tra lịch sử

Loại: prompt, slot bộ nhớ, tool · Trạng thái: đang đo · Chỉ số: token mỗi lượt, CCR, RQR

- **Vấn đề:** luật lõi còn 1.389 token; episode không có mục tiêu và việc còn dở; agent không tra được lời đã nói ở cuộc trước.
- **Bằng chứng:** đo `tokens(HARD_RULES)`; bảng `episodes` chỉ có `summary`, `outcome`, `commitments`.
- **Sửa:** chuyển luật 11, 14, 18, 19, 21 sang `rule_packs.yaml`; `episodes` thêm cột `goal`, `open_items`, `MemoryAgent.goal_of` lấy mục tiêu bằng code; brief có dòng việc còn dở; thêm tool `memory_search_calls` cho lane CONTINUITY, che token PII và bỏ qua cuộc hiện tại.
- **Đã kiểm:** `tests/agent` 1.117 test qua; 4 fail và 14 error thuộc nhóm ASR, voice và khóa file. Trên PostgreSQL thật (database tạm): migrate bảng cũ giữ nguyên dữ liệu, chạy lại an toàn; câu truy vấn đúng khách, bỏ cuộc hiện tại, che token. Luật lõi 1.045 token, toàn bộ 2.547 token.
- **Số đo:** `chưa đo`.
- **Còn lại:** chạy thật một kịch bản; `run_eval` không có bảng `turns` nên tool chỉ tìm được trong episode khi đánh giá.

### 2026-11-06 · Prompt đủ bằng chứng, nạp theo tình huống, có trạng thái cuộc

Loại: prompt, slot bộ nhớ, tool · Trạng thái: đang đo · Chỉ số: TSR, CCR, RQR, HR, token mỗi lượt

- **Vấn đề:** agent trả lời lệch yêu cầu, prompt dài và có thể mất đúng phần nó phải dựa vào.
- **Bằng chứng:** ngân sách 3.000 token, luật cứng chiếm 2.663. Trên ngữ cảnh mẫu, `knowledge` và `summary` bị cắt; `products` và `orders` cũng thuộc diện bị cắt. Danh sách phần bị cắt bị bỏ đi. Có hai luật 12.
- **Sửa:** `budget.py` chỉ còn playbook là tùy chọn, ngân sách 4.000; `focus.py` chọn luật và dòng brief theo lượt, công tắc `ADVISOR_CONTEXT=full`; `rule_packs.yaml` tách 8 luật và gộp luật 12; `call_state.py` giữ điều khách đã nói, sản phẩm vừa báo giá, câu hỏi đang mở; "Yêu cầu hiện tại" đặt cuối prompt; brief đánh dấu blocker đã xong; thêm `memory_get_episodes` cho lane CONTINUITY; diagnostics có `context`.
- **Đã kiểm:** test mới `test_prompt_focus.py` và bộ `tests/agent` (kết quả ở báo cáo của lượt này). Luật lõi và kích thước cuối xem mục "Luật lõi, episode và tra lịch sử".
- **Số đo:** `chưa đo`. So trước/sau bằng `ADVISOR_CONTEXT=full` trên cùng cohort.
- **Còn lại:** nhận chủ đề bằng từ khóa có thể sót, sai sót chỉ làm thiếu luật chứ không mất tool; cần xem `context.packs` trên trace thật.

### 2026-11-06 · Bảng báo cáo `--report`

Loại: evaluation · Trạng thái: đang đo · Chỉ số: tất cả

- **Vấn đề:** chưa có lệnh ghép bảng ASR, Agent và hiệu năng theo cấu hình cho báo cáo.
- **Bằng chứng:** `run_eval.py` chỉ in bảng Baseline/Hệ thống; WER, CER và hiệu năng nằm ở các lệnh riêng.
- **Sửa:** thêm `pipeline/eval/tables.py`, các tham số `--report`, `--run`, `--asr-run`, `--kb-version`; biến môi trường `KNOWLEDGE_VERSION` trong `config_manager.py`.
- **Đã kiểm:** 18 test liên quan qua; `--report all --run router=evaluation/runs/test` in đúng ba bảng.
- **Số đo:** không áp dụng.
- **Còn lại:** chưa chạy `--report` kèm một run mới, `--kb-version` và bảng ASR trên run thật. GapLoop, Reflection cần knowledge version có mục đã duyệt (`v0.jsonl` đang rỗng). Subagent và A/B Testing chưa có trong agent.

### 2026-11-06 · Tạo audio chỉ cho lượt đã đổi

Loại: dữ liệu · Trạng thái: xong · Chỉ số: chi phí tạo dữ liệu

- **Vấn đề:** đổi một câu làm phải tạo lại dạng đọc của cả cuộc; câu chèn vào làm lệch số lượt nên clip cũ không dùng lại được.
- **Bằng chứng:** r3 có 42 cuộc thêm câu đồng ý và 73 cuộc khôi phục câu cuối; r3 chưa có clip nào.
- **Sửa:** thêm `carry_audio.py`; `reference.load_or_build` chỉ gọi model cho dòng mới; `synthesize_scenario_audio` có `--changed-only`, `--only`, `--dry-run`, và giữ giọng của cuộc.
- **Đã kiểm:** 105 test `data-generation` qua; sau khi chạy, `--dry-run` báo 0 lượt còn thiếu.
- **Số đo:** dùng lại 3.612 clip, tạo mới 135 lượt, gửi 2.766 ký tự (31 lượt lấy từ cache). Chưa tính chi phí model viết dạng đọc.
- **Còn lại:** `asr_test/` vẫn ở `seed-dev-r2`.

### 2026-11-06 · Giữ `blocker` khi model bộ nhớ bỏ sót, đọc được ASR không dấu

Loại: slot bộ nhớ · Trạng thái: đang đo · Chỉ số: CCR

- **Vấn đề:** ý "cần bàn với gia đình" không vào bộ nhớ, nên cuộc sau không nhắc lại được.
- **Bằng chứng:** `evaluation/runs/test`, SCN-GEN-0050 call_1: model bộ nhớ đã chạy, ghi `callback_time` nhưng không có `blocker`. Regex chỉ chạy khi model lỗi và chỉ khớp chữ có dấu.
- **Sửa:** `agents/memory.py`: lớp `Words` đọc câu không dấu; `BACKSTOP` giữ `blocker`, `decision_maker` từ luật khi model bỏ sót, trừ khi cuộc đã có đơn. Thêm `fold`, `unmarked` vào `intake/text.py`; thêm hướng dẫn vào `memory_extractor.md`.
- **Đã kiểm:** 66 test bộ nhớ qua, gồm `test_memory_unmarked.py`.
- **Số đo:** `chưa đo`.
- **Còn lại:** chạy lại SCN-GEN-0050 để xác nhận CCR. Đổi prompt nên extractor của bộ nhớ có version mới.

### 2026-11-05 · Nhận lời đồng ý mua có từ xưng hô

Loại: action guard · Trạng thái: đang đo · Chỉ số: TSR

- **Vấn đề:** khách nói đồng ý kèm từ xưng hô thì đơn không được tạo.
- **Bằng chứng:** `YES.fullmatch` từ chối 72 trong 73 câu xác nhận được khôi phục ở r3.
- **Sửa:** `guardrails/purchase.py`: thêm `CONSENT`, `COURTESY`, `agrees`. Câu chỉ gồm lời đồng ý và từ lịch sự mới tính; câu có thêm yêu cầu khác thì không.
- **Đã kiểm:** test agent liên quan qua.
- **Số đo:** `chưa đo`.
- **Còn lại:** số TSR r3 không so trực tiếp với r2 vì nhãn đã đổi.

### 2026-11-05 · Hẹn gọi lại đúng giờ, gồm ngày nghỉ và 11/11

Loại: action guard · Trạng thái: đang đo · Chỉ số: TSR

- **Vấn đề:** giờ hẹn có múi giờ không khớp `args_match` của BTC; guard chặn giờ khách xin vào ngày nghỉ; agent hứa gọi lại mà chưa gọi tool.
- **Bằng chứng:** báo cáo lỗi bộ `seed-dev` mục thời gian; SCN-GEN-0050 hứa gọi lại.
- **Sửa:** `clock.tool_time` bỏ múi giờ; `SPECIAL_HOURS` cho 11/11; `actions._schedule_callback` cho phép ngày nghỉ để mock dời giờ; `hard.moved_callback` buộc báo giờ mới; guard chặn câu hứa khi chưa gọi tool; `crm.py` giữ giờ hợp lệ của 11/11.
- **Đã kiểm:** `test_callback_time.py` qua.
- **Số đo:** `chưa đo`.
- **Còn lại:** mock của BTC không biết giờ 11/11, nên SCN-ADV-0154 chỉ đúng qua wrapper của agent.

### 2026-11-05 · Bộ dữ liệu `seed-dev-r3`

Loại: dữ liệu · Trạng thái: đang đo · Chỉ số: TSR, CCR

- **Vấn đề:** kịch bản bị cắt câu xác nhận cuối, thiếu câu đồng ý, sai kênh `fb`, thiếu ca hẹn ngoài giờ và ngày nghỉ.
- **Bằng chứng:** báo cáo lỗi bộ `seed-dev`; chi tiết từng trường ở `data/seed-dev-r3/conversion-report.json`.
- **Sửa:** `revise_seed_dev_r3.py`, thêm stage `sync_customer_turns`, `check_labels`. Thêm SCN-ADV-0151..0154, dời SCN-GEN-0224 call_2.
- **Đã kiểm:** 404/404 kịch bản nạp được; oracle CCR 100, RQR 0, TSR 100, HR 0; hội thoại mẫu TSR 98,8.
- **Số đo:** `chưa đo` trên agent thật.
- **Còn lại:** nhãn chưa có người duyệt; xem `data/seed-dev-r3/DISPUTES.md`, gồm SCN-ADV-0023, SCN-ADV-0028 và 34 cuộc J02.
