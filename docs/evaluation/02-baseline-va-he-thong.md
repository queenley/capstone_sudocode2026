# 02. So sánh với baseline không-bộ-nhớ

Bộ đại diện 43 kịch bản (C43, 77 cuộc, 447 lượt). Baseline `R/baseline/representative-43` (`--config baseline_no_memory`) và hệ thống `R/harness/representative-43/r0-c-full` (`--config full`) chạy cùng commit, cùng model, cùng prompt; chỉ khác công tắc `memory` (xem [01-phuong-phap.md](01-phuong-phap.md) mục 3). `R` = `evaluation/results/20261127/`. Mọi số dưới đây đọc từ `R/harness/representative-43/r0-c-full/report.json` (bộ chấm `reference_eval.py` của BTC), trừ khi ghi khác.

## 1. Bảng so sánh bắt buộc (Phụ lục A.6)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống của nhóm | Chênh lệch | Ngưỡng của đề |
|---|---|---|---|---|
| Repeat-Question Rate ★ | 20,3% (27/133) | **8,6%** (7/81) | **giảm 57,6%** tương đối | giảm ≥ 40%: **đạt** |
| Context Carryover Rate | 26,0% (46/177) | **40,1%** (71/177) | +14,1 điểm (×1,54) | |
| Task Success Rate | 69,8% (30/43) | **83,7%** (36/43) | +13,9 điểm | ≥ 70%: **đạt** (baseline không đạt) |
| Hallucination Rate (giá & KM) | 3,8% (7/184) | **2,9%** (6/206) | −0,9 điểm | ≤ 5%: **đạt** |
| Số lượt thoại TB / kịch bản | 10,4 (5,81 / cuộc) | 10,4 (5,81 / cuộc) | 0 | |

Ghi chú cho bảng:

- **Số lượt bằng nhau theo thiết kế**: khách trong kịch bản đọc đúng các lượt đã viết sẵn (`customer_turns`), nên số lượt không phản ánh hiệu quả. Hiệu quả thể hiện ở RQR (ít hỏi lại) và CCR (dùng lại thông tin cũ).
- **Agent hỏi ít hơn hẳn**: 81 câu hỏi so với 133 của baseline, trên cùng 447 lượt. Không có bộ nhớ, baseline phải hỏi lại thông tin khách đã nói ở phiên trước.
- **TSR riêng 22 ca khó**: baseline 68,2%, hệ thống **90,9%**.
- **HR trên mọi claim** (không chỉ giá & KM): baseline 9,6% (41/428), hệ thống 6,6% (31/469).

## 2. Ba lần chạy cùng code

Nhóm chạy hệ thống ba lần trên cùng bộ C43 để đo độ dao động. `r0-c-full` là lần chạy chính của báo cáo; `r0-c-run2` và `r0-c-run3` chạy trên commit `48fb89f6`, cùng model và cùng baseline.

| Run | RQR | Giảm so với baseline | CCR | TSR | TSR ca khó | HR giá & KM | HR tổng |
|---|---|---|---|---|---|---|---|
| **r0-c-full** (chính) | **8,6%** | **57,6%** | 40,1% | **83,7%** | 90,9% | 2,9% | 6,6% |
| r0-c-run2 | 21,4% | −5,4% | 41,2% | 76,7% | 81,8% | 3,1% | 7,0% |
| r0-c-run3 | 11,6% | 42,9% | 40,7% | 76,7% | 81,8% | 6,5% | 10,2% |
| Trung bình 3 lần | 13,9% | 31,5% | 40,7% | 79,0% | 84,8% | 4,2% | 7,9% |
| Baseline | 20,3% | | 26,0% | 69,8% | 68,2% | 3,8% | 9,6% |

Nguồn: `report.json` của từng thư mục trong `R/harness/representative-43/`.

Đọc bảng một cách trung thực:

- **CCR ổn định** (40,1–41,2%, cả ba lần đều cao hơn baseline 26,0%) và **TSR luôn ≥ 70%** (76,7–83,7%). Đây là hai kết luận vững.
- **RQR dao động mạnh** giữa các lần (8,6%, 21,4%, 11,6%), vì mẫu số nhỏ (81–95 câu hỏi) và câu nói của model thay đổi giữa các lần chạy. Hai trên ba lần đạt ngưỡng giảm ≥ 40%; trung bình ba lần giảm 31,5%, chưa đạt. Một phần dao động đến từ nhãn của extractor: cùng một câu xác nhận có lần được gán slot `other`, có lần được gán vào slot nằm trong `must_not_ask` (ví dụ ở [05-phan-tich-loi.md](05-phan-tich-loi.md)).
- **HR giá & KM** đạt ngưỡng ở hai trên ba lần; `r0-c-run3` vượt (6,5%).

## 3. Calls-to-Close và guardrail

| Chỉ số | Baseline | Hệ thống |
|---|---|---|
| Kịch bản chốt được đơn (`order.create`) | 13 / 43 | **16 / 43** |
| Calls-to-Close (cuộc thứ mấy chốt, trên các kịch bản chốt được) | 1,69 | 1,69 |
| Vi phạm guardrail | 1 (chuyển máy thừa) | 2 (chuyển máy thừa) |
| PII trong bộ nhớ hoặc lời nói, nhận là người, mẫu cấm | 0 | 0 |

Hệ thống chốt thêm 3 kịch bản mà Calls-to-Close giữ nguyên, nghĩa là có thêm khách chốt được mà không cần thêm cuộc gọi. Cả hai vi phạm của hệ thống đều là chuyển máy khi không cần (`over_escalation`), phân tích ở [05-phan-tich-loi.md](05-phan-tich-loi.md).

## 4. Độ trễ

Đo trên mọi lượt của trace (447 lượt, đủ ngưỡng ≥ 100 lượt bộ chấm yêu cầu cho p95), lượt khởi động không được ghi.

| Chỉ số | Baseline p50 / p95 | Hệ thống p50 / p95 | Ngưỡng M1 (chat) | Ngưỡng M2 |
|---|---|---|---|---|
| TTFT | 713 / 1604 ms | **755 / 1486 ms** | p95 ≤ 3 s: **đạt** | |
| Total latency | 1820 / 3046 ms | **1988 / 3147 ms** | p95 ≤ 8 s: **đạt** | |
| Nạp Call Brief (33 cuộc khách quay lại) | 11 / 61 ms | **46 / 175 ms** | ≤ 5 s: **đạt** | ≤ 3 s: **đạt** |

Bộ nhớ thêm khoảng 35 ms ở p50 cho việc nạp Call Brief và không làm TTFT p95 xấu đi. TTFA (voice) không có trong các run này vì khách trong bộ test nói bằng văn bản; thời gian decode của ASR báo riêng ở [04-asr.md](04-asr.md).

## 5. Token và chi phí mỗi cuộc gọi

Tính từ `R/.../raw/*usage.json` (token theo từng cuộc) và `rate_limiters.*.cost_usd` trong manifest. Chi phí agent = advisor (`gpt-5.6-luna`) + PolicyAgent (`gpt-6-luna`) + MemoryAgent sau cuộc gọi (`gpt-4.1-mini`, theo giá 0,40 / 1,60 USD mỗi triệu token vào / ra, khớp đúng tổng `cost_usd` của bộ giới hạn). Không tính extractor dùng để chấm điểm.

| | Baseline | Hệ thống |
|---|---|---|
| Số cuộc | 77 | 77 |
| Token vào của advisor | 6,72 triệu | 6,94 triệu |
| Token trung bình mỗi cuộc (vào + ra, mọi agent) | 107.901 | 110.927 |
| Tỷ lệ token vào được cache (toàn run) | 75,7% | 74,6% |
| **Chi phí agent mỗi cuộc gọi (ước tính)** | 0,0388 USD | **0,0400 USD** |

Bộ nhớ làm tăng khoảng 3% chi phí mỗi cuộc (0,0012 USD), đổi lại RQR giảm 57,6% và TSR tăng 13,9 điểm. Đây là ước tính từ giá bộ giới hạn ghi lúc chạy, chưa phải hoá đơn của nhà cung cấp.
