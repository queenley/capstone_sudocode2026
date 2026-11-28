# 06. Hạn chế của phép đo và việc tiếp theo

Phần này liệt kê những gì báo cáo **chưa** chứng minh được, để người đọc đặt các con số ở mục 00–05 vào đúng mức tin cậy.

## 1. Độ dao động giữa các lần chạy

- Trên bộ 43 kịch bản, ba lần chạy hệ thống cùng code cho RQR 8,6% / 21,4% / 11,6% và TSR 83,7% / 76,7% / 76,7% ([02-baseline-va-he-thong.md](02-baseline-va-he-thong.md) mục 2).
  - Số chính `r0-c-full` là lần tốt nhất trong ba lần.
  - Trung bình ba lần, RQR giảm 31,5% so với baseline, **chưa đạt** ngưỡng 40% của đề. TSR (79,0%) và HR giá (4,2%) vẫn đạt.
- **Baseline chỉ chạy một lần.** Dao động của chính baseline chưa được đo, nên chưa có khoảng tin cậy cho mức chênh.
- **Mỗi cột cải tiến của bộ 19 kịch bản chạy một lần.** Chênh 1–2 ca có thể là dao động. Repo đã có công cụ chạy k lần và tính khoảng bootstrap 95% (`scripts/evaluation/ablation_verdict.py`, `improve round --r0-runs k --r1-runs k`), nhưng chưa chạy cho ngày 27/11.

## 2. Nhãn do extractor gắn

- RQR, CCR và HR dựa trên nhãn `questions`, `claims`, `facts_used` do extractor `product-extractor-v14` (model `gpt-5.6-luna`) gắn trên từng lượt. Extractor có thể gán sai slot. Ví dụ ở [05-phan-tich-loi.md](05-phan-tich-loi.md): cùng một câu xác nhận có lần được gán `other`, có lần được gán vào slot nằm trong `must_not_ask`.
- Hai vòng học `r1-gap` và `r2-warranty` gắn nhãn bằng `product-extractor-v13`, nên không so trực tiếp với bảng 5 cột (v14) ([03-truoc-sau-cai-tien.md](03-truoc-sau-cai-tien.md) mục 4).
- **LLM-as-judge đã được đối chiếu với ba người chấm tay** trên 160 ô của bộ dev-30 ([07-llm-judge.md](07-llm-judge.md)). Judge Claude Opus đạt κ 0,896 so với đa số người. Còn ba giới hạn:
  - Trace của lần chạy dev-30 không nằm trong repo, chỉ có verdict và trích dẫn.
  - Lượt judge trên dev-30 được chạy trước khi repo có judge Claude. Lệnh của repo (`run_eval.py --judge-run`, dùng `ANTHROPIC_API_KEY`) chạy lại được cùng judge và rubric trên một run có trong repo, nhưng không tái tạo đúng transcript dev-30.
  - Các tiêu chí ít mẫu (J03, J04, J09–J12) chưa có kappa ổn định.

  Mọi TSR trong báo cáo vẫn là assertion; không con số nào ở trang 00–05 phụ thuộc judge.

## 3. Bộ chấm và dữ liệu

- Một số ca trượt là do **bộ chấm hoặc nhãn dữ liệu** chứ không phải lỗi của agent. Ví dụ: đơn nhiều dòng `lines[]` không khớp `args_match` dạng phẳng; một kịch bản có mã đơn trong nhãn mâu thuẫn với fixture của chính nó; claim không gắn SKU nên một câu đúng về sản phẩm khác bị tính sai. Nhóm vẫn báo số đúng như bộ chấm trả ra, không sửa bộ chấm hay nhãn để làm đẹp số; phân tích ở [05-phan-tich-loi.md](05-phan-tich-loi.md).
- Toàn bộ khách trong bộ test là tổng hợp, nói theo lượt viết sẵn (`customer_turns`). Hội thoại thật sẽ dài và lệch hơn. Customer simulator có mức kiên nhẫn giảm dần đã có (`apps/ai-agent-service/src/ai_agent_service/pipeline/eval/simulate.py`) nhưng không dùng trong các run này.
- Bộ test ASR do TTS đọc. Kết quả trên giọng người thật có thể kém hơn ([04-asr.md](04-asr.md)).

## 4. Chỉ số chưa có hoặc còn thiếu

| Chỉ số | Trạng thái |
|---|---|
| Tool-Call Accuracy (M2) | Chưa có bộ đếm riêng; phần gần nhất là `args_match` trong TSR |
| TTFA voice p95 (M2) | Không có trong các run 27/11 (khách nói bằng văn bản); thời gian decode ASR báo riêng ở [04-asr.md](04-asr.md) |
| Số phiên đồng thời ≥ 2 (M2) | Lệnh đo có sẵn (`run_eval.py --performance --sessions 1,3,5`) nhưng chưa có kết quả ngày 27/11 |
| Recall@k của knowledge base đầy đủ (BM25 + embedding) | Số trong báo cáo (Recall@3 89,8%, Recall@5 94,9%) là **chỉ từ khoá**, tái lập bằng `EMBEDDING_MODELS_DIR=/tmp/empty HF_HUB_OFFLINE=1 python evaluation/rag_offline.py` (`evaluation/results/20261127/rag/rag_offline.json`). Chế độ lai, đúng cấu hình hệ thống dùng thật, chưa được đo lại ngày 28/11; chạy `python evaluation/rag_offline.py` khi có mạng sẽ tự tải embedding và đo chế độ này |
| Chi phí theo hoá đơn | Chi phí mỗi cuộc là ước tính từ bộ giới hạn tốc độ, chưa đối chiếu hoá đơn nhà cung cấp |

## 5. Tái lập

- Trace và kết quả chấm được lưu trong repo ở `evaluation/results/20261127/`; chấm lại không cần mạng (`reference_eval.py` chỉ dùng thư viện chuẩn).
- Manifest của các run ghi `git.dirty: true`: code lúc chạy có thay đổi chưa commit (commit `195c1d63` cho baseline và `r0-c-full`, `48fb89f6` cho `r0-c-run2` / `r0-c-run3` và các run sau). Hash của prompt (`prompts_sha256`) được ghi trong manifest để đối chiếu.
- Chạy lại agent cần API của model, nên số mới sẽ dao động như mục 1.
