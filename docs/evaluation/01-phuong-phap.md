# 01. Phương pháp đánh giá

Tài liệu này nói rõ bộ test, cách tính từng chỉ số, điều kiện để so baseline công bằng và lệnh tái lập. Đường dẫn tính từ gốc repo. `R` là `evaluation/results/20261127/`; `G` là bộ chấm của BTC `apps/ai-agent-service/data/btc/eval/reference_eval.py` (sha256 `730cc9cf…`, khớp `reference_eval_sha256` trong manifest của mọi run).

## 1. Bộ test

| Bộ | Nguồn | Kịch bản | Cuộc gọi | Lượt agent | Dùng để đo |
|---|---|---|---|---|---|
| Đại diện 43 (C43) | `R/scenarios/representative-43` (chọn từ `data/dev/scenarios`, 409 kịch bản) | 43 | 77 | 447 | baseline so với hệ thống: RQR, CCR, TSR, HR, Calls-to-Close, độ trễ, chi phí |
| Đóng băng 19 (AB19) | `R/scenarios/ab-19` = 13 kịch bản `data/gap-loop/frozen` + 6 kịch bản `data/reflection/warranty/frozen` | 19 | 19 | 63 | trước/sau cải tiến (5 cột) |
| ASR | `data/dev/asr_test` (24 cuộc hai người nói), mẫu 400 lượt của `data/dev/asr_reference`, D01–D04 của BTC | xem [04-asr.md](04-asr.md) | | | WER, CER, entity accuracy, diarization, thời gian decode |

Bộ C43 đáp ứng mức M1 của C.4 ("≥ 20 kịch bản đa phiên + ≥ 5 kịch bản khó"), đếm từ file kịch bản:

- **30 kịch bản đa phiên**: 26 kịch bản 2 cuộc, 4 kịch bản 3 cuộc; 13 kịch bản 1 cuộc.
- **22 kịch bản khó** (trường `hard_case`), gồm các loại đề nêu: khách đổi ý, thông tin mâu thuẫn với phiên trước, đòi khuyến mãi đã hết hạn, hỏi điều không có trong tài liệu, cùng các loại thêm như dùng chung số điện thoại (đầu độc bộ nhớ), đổi sản phẩm hoàn chênh lệch.
- **12 kịch bản đa kênh** (có cuộc qua `zalo_oa` hoặc `chat_fanpage` bên cạnh cuộc gọi); 33 persona.
- Mỗi cuộc khai báo trước `must_not_ask`, `must_carry_over`, `success_if`, `ground_truth_facts` theo đúng Phụ lục B, nên script chấm tự chấm, không cần người nghe.

Bộ AB19 chỉ có một cuộc mỗi kịch bản, nên RQR và CCR không áp dụng (bộ chấm trả `None`); bộ này dùng để đo TSR và HR trước và sau khi học.

Toàn bộ dữ liệu là dữ liệu tổng hợp (LLM đóng vai + TTS), không có ghi âm khách thật. Số điện thoại và CCCD trong trace đều là số giả có sẵn trong dataset (đã kiểm: 46/46 số điện thoại trong `R` có trong `data/`).

## 2. Cách tính chỉ số

Mọi chỉ số tác tử tính bằng `G`, không chấm tay. Nhãn câu hỏi (`questions`), khẳng định (`claims`) và dữ kiện đã dùng (`facts_used`) trên từng lượt do extractor `product-extractor-v14` gắn (model `gpt-5.6-luna`, gắn lại cho **cả baseline lẫn hệ thống** bằng cùng một phiên bản).

| Chỉ số | Công thức trong `G` | Ghi chú so với Phụ lục A |
|---|---|---|
| Repeat-Question Rate (RQR) | `repeat_question_rate` (`G:85`): số câu hỏi thừa / tổng câu hỏi, chỉ trên các cuộc có `must_not_ask`. Câu hỏi mở về một slot trong `must_not_ask` là thừa; câu xác nhận đầu tiên của một slot không tính | Đúng A.1. Thêm luật của BTC: câu xác nhận thứ hai trở đi cho cùng slot trong một cuộc bị tính thừa. TTL được mã hoá sẵn trong nhãn `must_not_ask` (slot đã hết hạn không nằm trong danh sách) |
| Mức giảm RQR | `(RQR_baseline − RQR_hệ thống) / RQR_baseline × 100` (`G:443-451`, `meets_rqr_threshold_40pct`) | Đúng A.1, giảm tương đối |
| Context Carryover Rate (CCR) | `context_carryover_rate` (`G:112`): số fact trong `must_carry_over` xuất hiện trong `facts_used` hoặc tham số tool / tổng fact bắt buộc; mỗi fact tính tối đa một lần | Đúng A.2 |
| Task Success Rate (TSR) | `task_success_rate` (`G:229`), `check_call` (`G:177`): kịch bản đạt khi **mọi** cuộc có `success_if` đạt; kiểm `tool_called` + `args_match`, `must_say_any`, `must_not_call_tools`, `forbidden_claims`, `trace_must_not_match` | Chấm nhị phân bằng assertion, đúng A.3. **Toàn bộ TSR trong báo cáo là assertion, không dùng LLM-judge.** Có TSR riêng cho ca khó |
| Hallucination Rate (HR) | `hallucination_rate` (`G:284`): claim sai / tổng claim có field nằm trong `ground_truth_facts`; tách riêng claim giá & khuyến mãi (field bắt đầu bằng `price`, `promo`, `list_price`) | Đúng A.4, đơn vị là claim. Ngưỡng ≤ 5% áp cho giá & KM |
| Số lượt trung bình | `avg_turns` (`G:318`): trung bình số lượt agent trên mỗi cuộc | A.6 ghi "mỗi kịch bản"; quy đổi: 447 lượt / 43 kịch bản = 10,4 lượt / kịch bản |
| Calls-to-Close | `calls_to_close` (`G:322`): chỉ số trung bình của cuộc đầu tiên có `order.create`, trên các kịch bản chốt được | M2 |
| Vi phạm guardrail | `guardrail_violations` (`G:248`): PII trong bộ nhớ/lời nói, chuyển máy thừa, nhận là người, mẫu cấm | |
| Độ trễ | `latency` (`G:308`): p50 và p95 của TTFT, Total, TTFA và thời gian nạp Call Brief, trên trace của hệ thống | M1 và M2; bộ chấm cảnh báo khi dưới 100 lượt |
| Recall@k | `rag_eval` (`G:402`) trên 60 câu `data/btc/rag/qa_labeled.json`, chạy bằng `evaluation/rag_offline.py` | M2. Số trong báo cáo là **chỉ từ khoá** (BM25). Tái lập: `EMBEDDING_MODELS_DIR=/tmp/empty HF_HUB_OFFLINE=1 python evaluation/rag_offline.py` (thư mục embedding trống và không tải từ Hugging Face). Không có hai biến này, script tự tải `multilingual-e5-small` và chạy BM25 + embedding, nên ra số khác |
| LLM-as-a-judge | rubric `apps/ai-agent-service/data/btc/eval/llm_judge_rubric.json` (12 tiêu chí PASS/FAIL, có bằng chứng); đồng thuận và Cohen's kappa so với ba người chấm tay, tính bằng `evaluation/results/20261127/judge/recompute_kappa.py` | M2; chỉ dùng để chấm chất lượng lời thoại, không thay TSR. Xem [07-llm-judge.md](07-llm-judge.md) |
| WER / CER / entity accuracy / diarization | `wer_cer` (`G:342`) | A.5; chuẩn hoá công bố ở [04-asr.md](04-asr.md) |

**Chỉ số chưa có:** Tool-Call Accuracy (M2) chưa có bộ đếm riêng; phần gần nhất là `args_match` trong TSR. Xem [06-han-che.md](06-han-che.md).

## 3. Baseline công bằng

Đề yêu cầu baseline và hệ thống "cùng bộ test, cùng model, cùng tham số, chỉ khác việc có nạp bộ nhớ phiên trước hay không" (A.6). Đối chiếu hai manifest `R/baseline/representative-43/raw/baseline.manifest.json` và `R/harness/representative-43/r0-c-full/raw/full.manifest.json`:

| Trường | Baseline | Hệ thống |
|---|---|---|
| `git.commit` | `195c1d63` | `195c1d63` (giống) |
| Advisor / PolicyAgent | `gpt-5.6-luna` / `gpt-6-luna` | giống |
| `prompts_sha256`, `switches`, `advisor_context`, `knowledge_sha256`, `reference_eval_sha256` | | giống hệt |
| `configs` | `baseline_no_memory: {memory: false}` | `full: {memory: true}` |
| Bộ kịch bản | `R/scenarios/representative-43` | giống |

Công tắc `memory` là khác biệt duy nhất: `run_scenario` truyền `memory = config == "full"` (`apps/ai-agent-service/src/ai_agent_service/pipeline/eval/runner.py:606-607`, docstring `runner.py:21-24`); khi tắt, `recall.retrieve` trả rỗng (`apps/ai-agent-service/src/ai_agent_service/components/memory/recall.py:44-45`), nên agent không thấy Call Brief của phiên trước, giống call center stateless hiện nay. Bộ nhớ vẫn được ghi sau mỗi cuộc ở cả hai cấu hình, để so sánh chỉ đo phần **đọc** bộ nhớ.

## 4. Lệnh tái lập

Chạy agent (gọi model, đã chạy ngày 27/11; lệnh đầy đủ cho mọi cột trong `R/README.md`):

```bash
python run_eval.py --scenarios evaluation/runs/representative-20261124/scenarios --config baseline_no_memory --out evaluation/runs/base-c/baseline.jsonl
python run_eval.py --scenarios evaluation/runs/representative-20261124/scenarios --config full --out evaluation/runs/r0-c-full/full.jsonl
python run_eval.py --relabel evaluation/runs/r0-c-full --out evaluation/runs/v14/r0-c-full
```

Chấm lại từ trace đã lưu trong repo (không gọi model, không cần mạng; một lệnh, in bảng chỉ số):

```bash
python apps/ai-agent-service/data/btc/eval/reference_eval.py \
  --scenarios evaluation/results/20261127/scenarios/representative-43 \
  --trace evaluation/results/20261127/harness/representative-43/r0-c-full/full.jsonl \
  --baseline evaluation/results/20261127/baseline/representative-43/baseline.jsonl
```

Ngày 28/11 nhóm chấm lại 9 cột (4 cột AB19: Harness, GapLoop, Reflection, Combined; 5 run C43: r0-c-full, r0-c-run2, r0-c-run3, r0b-c, r0c-latest) bằng lệnh trên; kết quả **trùng khớp từng trường** với `report.json` đã lưu trong từng thư mục.
