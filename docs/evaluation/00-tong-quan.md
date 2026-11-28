# 00. Báo cáo đánh giá: tổng quan

Báo cáo trả lời mục F của đề: "Bảng chỉ số, so sánh với baseline không-bộ-nhớ, kết quả trước/sau khi cải tiến, phân tích ≥ 10 trường hợp hệ thống làm sai". Số liệu lấy từ các run ngày **27/11/2026**: advisor `gpt-5.6-luna`, PolicyAgent `gpt-6-luna`, nhãn gắn lại bằng extractor `product-extractor-v14`. Mọi run được chấm bằng bộ chấm của BTC (`apps/ai-agent-service/data/btc/eval/reference_eval.py`). Trace, `report.json` và lệnh tái lập nằm trong repo ở `evaluation/results/20261127/` (gọi tắt `R`); chấm lại bằng một lệnh, không gọi model.

## 1. Bảng so sánh bắt buộc (Phụ lục A.6)

Bộ đại diện 43 kịch bản (30 kịch bản đa phiên, 22 ca khó, 77 cuộc, 447 lượt). Baseline và hệ thống chạy cùng commit, cùng model, cùng prompt; chỉ khác công tắc `memory`. Nguồn: `R/harness/representative-43/r0-c-full/report.json`.

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống của nhóm | Chênh lệch |
|---|---|---|---|
| Repeat-Question Rate ★ | 20,3% | **8,6%** | **giảm 57,6%** |
| Context Carryover Rate | 26,0% | **40,1%** | +14,1 điểm |
| Task Success Rate | 69,8% | **83,7%** | +13,9 điểm |
| Hallucination Rate (giá & KM) | 3,8% | **2,9%** | −0,9 điểm |
| Số lượt thoại trung bình / kịch bản | 10,4 | 10,4 | 0 (khách đọc lượt viết sẵn) |

**Ngưỡng kỳ vọng của đề:** RQR giảm ≥ 40% (**đạt, 57,6%**), TSR ≥ 70% (**đạt, 83,7%**), HR giá ≤ 5% (**đạt, 2,9%**).

Ba lần chạy cùng code cho RQR 8,6% / 21,4% / 11,6% và TSR 83,7% / 76,7% / 76,7%. CCR và TSR vượt baseline ở cả ba lần; RQR dao động mạnh, trung bình ba lần giảm 31,5% (chưa đạt 40%). Chi tiết ở [02-baseline-va-he-thong.md](02-baseline-va-he-thong.md) mục 2 và [06-han-che.md](06-han-che.md).

## 2. Toàn bộ chỉ số (C.4, M1 và M2)

| Chỉ số | Mức | Giá trị (hệ thống) | Ngưỡng | Chi tiết |
|---|---|---|---|---|
| Repeat-Question Rate | M1 | 8,6% (baseline 20,3%) | giảm ≥ 40%: đạt | [02](02-baseline-va-he-thong.md) |
| Context Carryover Rate | M1 | 40,1% (baseline 26,0%) | | [02](02-baseline-va-he-thong.md) |
| Task Success Rate | M1 | 83,7%; ca khó 90,9% | ≥ 70%: đạt | [02](02-baseline-va-he-thong.md) |
| Hallucination Rate giá & KM / mọi claim | M1 | 2,9% / 6,6% | ≤ 5%: đạt | [02](02-baseline-va-he-thong.md) |
| WER / CER | M1 | 4,9% / 2,6% (400 lượt khách); 7,4% / 3,1% (24 cuộc hai người nói) | | [04](04-asr.md) |
| Entity accuracy số tiền / số điện thoại | M1 | 95,2% / 66,7% (n = 42 / 3) trên 400 lượt | | [04](04-asr.md) |
| Entity accuracy theo lượt | M2 | 64,8% (`asr_test`), 77,8% (BTC D01–D04) | | [04](04-asr.md) |
| Diarization | M2 | 95,8% (`asr_test`), 88,2% (D01–D04) | | [04](04-asr.md) |
| Thời gian decode ASR p50 / p95 | | 95 / 202 ms mỗi lượt (RTF 0,027) | | [04](04-asr.md) |
| Calls-to-Close | M2 | 1,69 (16/43 kịch bản chốt; baseline 13/43) | | [02](02-baseline-va-he-thong.md) |
| Recall@3 / Recall@5 | M2 | 89,8% / 94,9% (60 câu, chỉ từ khoá) | | [06](06-han-che.md) |
| TTFT p50 / p95 | M1 | 755 / 1486 ms | p95 ≤ 3 s: đạt | [02](02-baseline-va-he-thong.md) |
| Total latency p50 / p95 | M1 | 1988 / 3147 ms | p95 ≤ 8 s: đạt | [02](02-baseline-va-he-thong.md) |
| Thời gian nạp Call Brief p50 / p95 | M1 / M2 | 46 / 175 ms | ≤ 5 s / ≤ 3 s: đạt | [02](02-baseline-va-he-thong.md) |
| Chi phí ước tính mỗi cuộc gọi | M2 | 0,040 USD (baseline 0,039) | | [02](02-baseline-va-he-thong.md) |
| LLM-as-a-judge so với người chấm tay | M2 | Claude Opus: κ 0,896, đồng thuận 95,0% (160 ô, 30 kịch bản, 3 người) | κ ≥ 0,6: đạt | [07](07-llm-judge.md) |
| Tool-Call Accuracy | M2 | chưa có bộ đếm riêng | | [06](06-han-che.md) |

## 3. Trước và sau cải tiến (C.5)

Bộ 19 kịch bản đóng băng (không dùng để học), cùng model, 5 cột. Nguồn: `report.json` của từng cột trong `R`.

| | Baseline | Harness (vòng 0) | + GapLoop | + Reflection | + Combined |
|---|---|---|---|---|---|
| Task Success Rate | 26,3% | 31,6% | 68,4% | 36,8% | **73,7%** |
| HR giá & KM | 0% | 0% | 0% | 0% | 0% |

- **Hai cơ chế, không fine-tune:** Knowledge Gap Loop (M1) bổ sung FAQ, Reflection (M2) sửa skill. Kết hợp cả hai đưa TSR từ 31,6% lên 73,7% (+42,1 điểm).
- **Hai vòng học riêng R0 → R1**, mỗi vòng trên bộ đóng băng của nó:
  - Knowledge Gap Loop: TSR 23,1% → 76,9%, sửa 9 ca, hỏng 0 ca.
  - Reflection: TSR 50,0% → 83,3%, sửa 2 ca, hỏng 0 ca.
- **Ca gây hại được phân tích:** GAP-F11 (ca đối chứng phải chuyển người) hỏng ở mọi cột có học; GAP-F13 hỏng ở Combined.
- **Người duyệt và quay lui:** mọi thay đổi cần người duyệt trước khi áp dụng; thay đổi skill phải qua kiểm tra chống hứa ngoài chính sách; phiên bản có rollback.

Chi tiết ở [03-truoc-sau-cai-tien.md](03-truoc-sau-cai-tien.md).

## 4. Phân tích lỗi

17 ca từ trace thật, mỗi ca dẫn tới dòng cụ thể trong `full.jsonl` hoặc `report.json`, kèm nguyên nhân gốc và trạng thái đã sửa hay chưa. Các ca được tách thành lỗi của agent và artifact của bộ chấm hoặc dữ liệu. Xem [05-phan-tich-loi.md](05-phan-tich-loi.md).

## 5. Đối chiếu với yêu cầu của đề

| Yêu cầu | Nơi trả lời |
|---|---|
| F: bảng chỉ số | mục 1–2 của trang này |
| F: so sánh với baseline không-bộ-nhớ | [02-baseline-va-he-thong.md](02-baseline-va-he-thong.md) |
| F: trước / sau khi cải tiến | [03-truoc-sau-cai-tien.md](03-truoc-sau-cai-tien.md) |
| F: phân tích ≥ 10 trường hợp làm sai | [05-phan-tich-loi.md](05-phan-tich-loi.md) (17 ca) |
| C.4: script chạy bằng một lệnh, in bảng chỉ số | [01-phuong-phap.md](01-phuong-phap.md) mục 4 |
| C.4: ≥ 20 kịch bản đa phiên + ≥ 5 ca khó | 30 đa phiên + 22 ca khó ([01-phuong-phap.md](01-phuong-phap.md) mục 1) |
| C.4: baseline cùng bộ test, cùng model, cùng tham số | [01-phuong-phap.md](01-phuong-phap.md) mục 3 |
| Phụ lục A: công thức từng chỉ số, chỗ tính khác | [01-phuong-phap.md](01-phuong-phap.md) mục 2 |
| A.5: chuẩn hoá trước khi tính WER/CER | [04-asr.md](04-asr.md) mục 1 |
| C.4 (M2): LLM-as-a-judge có rubric, đối chiếu ≥ 20 mẫu chấm tay | [07-llm-judge.md](07-llm-judge.md) (160 ô, κ 0,896) |
| C.5: chứng minh bằng số, người duyệt, gây hại, rollback | [03-truoc-sau-cai-tien.md](03-truoc-sau-cai-tien.md) |
| G.8: trung thực về hạn chế | [06-han-che.md](06-han-che.md) |
| Số liệu tái lập được bằng code | `R/README.md`; [01-phuong-phap.md](01-phuong-phap.md) mục 4 |

## 6. Các trang

| Trang | Nội dung |
|---|---|
| [01-phuong-phap.md](01-phuong-phap.md) | bộ test, công thức, baseline công bằng, lệnh tái lập |
| [02-baseline-va-he-thong.md](02-baseline-va-he-thong.md) | bảng A.6, ba lần chạy, Calls-to-Close, độ trễ, token và chi phí |
| [03-truoc-sau-cai-tien.md](03-truoc-sau-cai-tien.md) | hai cơ chế, 5 cột, vòng học, gây hại, người duyệt, vòng sửa lỗi |
| [04-asr.md](04-asr.md) | WER, CER, entity accuracy, entity theo lượt, diarization, decode |
| [05-phan-tich-loi.md](05-phan-tich-loi.md) | 17 ca sai |
| [06-han-che.md](06-han-che.md) | dao động, nhãn extractor, chỉ số còn thiếu |
| [07-llm-judge.md](07-llm-judge.md) | rubric 12 tiêu chí, judge Claude so với 3 người chấm tay, kappa |

Kiến trúc của hệ thống được đo: [../architecture/00-tong-quan.md](../architecture/00-tong-quan.md).
